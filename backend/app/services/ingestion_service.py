from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.prometheus_metrics import (
    ACTIVE_DEVICES_GAUGE,
    LATEST_POWER_DEMAND_KW,
    READING_INGESTION_LATENCY,
)
from app.models.entities import Device, DeviceReading, EnergyConsumption
from app.services.anomaly_service import evaluate_realtime_reading
from app.services.websocket_manager import ws_manager
from app.streaming.kafka_pipeline import kafka_pipeline
from app.streaming.topics import KAFKA_TOPICS


class IngestionService:
    """Validates, normalizes, persists, checks anomalies, and broadcasts telemetry."""

    def process_reading(self, db: Session, payload: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()

        device_code = str(payload.get("device_code", "")).strip()
        if not device_code:
            raise ValueError("Missing device_code in telemetry payload")

        device = db.execute(select(Device).where(Device.device_code == device_code)).scalar_one_or_none()
        if device is None:
            raise ValueError(f"Unknown device_code '{device_code}'")

        raw_ts = payload.get("recorded_at")
        if isinstance(raw_ts, datetime):
            recorded_at = raw_ts
        elif isinstance(raw_ts, str):
            recorded_at = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        else:
            recorded_at = datetime.now(timezone.utc)
        if recorded_at.tzinfo is None:
            recorded_at = recorded_at.replace(tzinfo=timezone.utc)

        voltage_v = float(payload.get("voltage_v", device.nominal_voltage_v))
        current_a = float(payload.get("current_a", 0.0))
        active_power_w = float(payload.get("active_power_w", 0.0))
        reactive_power_var = float(payload.get("reactive_power_var", 0.0))
        energy_kwh = float(payload.get("energy_kwh", 0.0))
        power_factor = float(payload.get("power_factor", 0.95))
        frequency_hz = float(payload.get("frequency_hz", 50.0))
        origin_type = str(payload.get("origin_type") or device.data_origin or "SIMULATED")
        ingested_via = str(payload.get("ingested_via") or "direct_simulator")

        if voltage_v <= 0 or active_power_w < 0 or current_a < 0 or not (0.0 <= power_factor <= 1.0):
            raise ValueError(f"Invalid electrical values in telemetry from {device_code}")

        apparent_va = (active_power_w ** 2 + reactive_power_var ** 2) ** 0.5

        reading = DeviceReading(
            recorded_at=recorded_at,
            device_id=device.id,
            building_id=device.building_id,
            dataset_id=None,
            origin_type=origin_type,
            voltage_v=round(voltage_v, 2),
            current_a=round(current_a, 3),
            active_power_w=round(active_power_w, 2),
            reactive_power_var=round(reactive_power_var, 2),
            apparent_power_va=round(apparent_va, 2),
            energy_kwh=round(energy_kwh, 6),
            power_factor=round(power_factor, 4),
            frequency_hz=round(frequency_hz, 2),
            household_or_site_key=f"building_{device.building_id}",
            quality_flag="valid",
            ingested_via=ingested_via,
        )
        db.add(reading)

        device.connection_status = "connected" if device.fault_mode == "none" else "warning"
        device.last_seen_at = recorded_at
        db.flush()

        # Upsert hourly EnergyConsumption bucket
        period_start = recorded_at.replace(minute=0, second=0, microsecond=0)
        period_end = period_start + timedelta(hours=1)
        bucket = db.execute(
            select(EnergyConsumption).where(
                EnergyConsumption.period_start == period_start,
                EnergyConsumption.granularity == "hourly",
                EnergyConsumption.origin_type == origin_type,
                EnergyConsumption.device_id == device.id,
            )
        ).scalar_one_or_none()

        power_kw = active_power_w / 1000.0
        if bucket is None:
            bucket = EnergyConsumption(
                period_start=period_start,
                period_end=period_end,
                granularity="hourly",
                origin_type=origin_type,
                building_id=device.building_id,
                device_id=device.id,
                household_or_site_key=f"building_{device.building_id}",
                device_category=device.category,
                total_kwh=round(energy_kwh, 6),
                avg_power_kw=round(power_kw, 4),
                peak_power_kw=round(power_kw, 4),
                min_power_kw=round(power_kw, 4),
                avg_voltage_v=round(voltage_v, 2),
                avg_power_factor=round(power_factor, 4),
                sample_count=1,
            )
            db.add(bucket)
        else:
            n = bucket.sample_count
            bucket.total_kwh = round(bucket.total_kwh + energy_kwh, 6)
            bucket.avg_power_kw = round(((bucket.avg_power_kw * n) + power_kw) / (n + 1), 4)
            bucket.peak_power_kw = round(max(bucket.peak_power_kw, power_kw), 4)
            bucket.min_power_kw = round(min(bucket.min_power_kw, power_kw), 4)
            bucket.avg_voltage_v = round(((bucket.avg_voltage_v * n) + voltage_v) / (n + 1), 2)
            bucket.avg_power_factor = round(((bucket.avg_power_factor * n) + power_factor) / (n + 1), 4)
            bucket.sample_count = n + 1

        # Anomaly evaluation
        evaluate_realtime_reading(db, device, reading)

        # Update Prometheus gauges
        active_cnt = db.execute(
            select(func.count(Device.id)).where(Device.connection_status.in_(["connected", "warning"]))
        ).scalar_one()
        ACTIVE_DEVICES_GAUGE.set(int(active_cnt))
        LATEST_POWER_DEMAND_KW.set(round(power_kw, 3))
        READING_INGESTION_LATENCY.observe(time.perf_counter() - started)

        processed_payload = {
            "id": reading.id,
            "device_id": device.id,
            "device_code": device.device_code,
            "device_name": device.name,
            "category": device.category,
            "building_id": device.building_id,
            "origin_type": reading.origin_type,
            "recorded_at": reading.recorded_at.isoformat(),
            "voltage_v": reading.voltage_v,
            "current_a": reading.current_a,
            "active_power_w": reading.active_power_w,
            "power_kw": round(power_kw, 4),
            "reactive_power_var": reading.reactive_power_var,
            "energy_kwh": reading.energy_kwh,
            "power_factor": reading.power_factor,
            "frequency_hz": reading.frequency_hz,
            "connection_status": device.connection_status,
            "ingested_via": reading.ingested_via,
        }

        kafka_pipeline.publish(KAFKA_TOPICS["PROCESSED_READINGS"], processed_payload, key=device.device_code)
        ws_manager.broadcast_sync("reading", processed_payload)
        return processed_payload


ingestion_service = IngestionService()
