from __future__ import annotations

import math
import random
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.entities import Alert, Building, Device
from app.services.ingestion_service import ingestion_service
from app.services.websocket_manager import ws_manager
from app.streaming.kafka_pipeline import kafka_pipeline
from app.streaming.mqtt_client import mqtt_service
from app.streaming.topics import KAFKA_TOPICS


def _diurnal_load_factor(category: str, building_type: str, hour: int, minute: int, is_weekend: bool) -> float:
    """Deterministic + gentle variation diurnal load curve (0.08 to 0.96) based on realistic occupancy & physics."""
    t = hour + minute / 60.0

    if building_type == "residential":
        # Low night (0-5), morning breakfast peak (7-9), midday moderate, evening peak (18-22)
        night = 0.18
        morning = 0.48 * math.exp(-((t - 8.0) ** 2) / 2.2)
        evening = 0.72 * math.exp(-((t - 19.8) ** 2) / 3.8)
        base = night + morning + evening
        if is_weekend:
            base += 0.14 * math.exp(-((t - 13.0) ** 2) / 10.0)
    elif building_type == "industrial":
        # Shift operation 06:00-22:00 weekdays; low standby on weekends
        if is_weekend:
            base = 0.18 + 0.06 * math.sin(t * math.pi / 12.0)
        elif 6.0 <= t <= 22.0:
            ramp = math.sin(((t - 6.0) / 16.0) * math.pi)
            base = 0.35 + 0.55 * ramp
        else:
            base = 0.12
    else:
        # Commercial campus: 07:30-20:00 peak, low overnight
        if is_weekend:
            base = 0.20 + 0.08 * math.exp(-((t - 14.0) ** 2) / 8.0)
        else:
            day_curve = math.exp(-((t - 13.5) ** 2) / 22.0)
            base = 0.14 + 0.72 * day_curve

    # Category adjustments
    if category == "hvac_sensor":
        # Thermal cycle peaks in afternoon
        thermal = 0.12 * math.sin((t - 9.0) * math.pi / 12.0)
        base = base * 0.92 + max(0.0, thermal)
    elif category == "lighting_sensor":
        if building_type == "residential":
            # Higher at dusk & night
            base = 0.12 + 0.75 * math.exp(-((t - 20.5) ** 2) / 5.0) + 0.35 * math.exp(-((t - 7.0) ** 2) / 2.0)
        else:
            base = 0.10 if (t < 6.5 or t > 21.5 or is_weekend) else (0.72 + 0.15 * math.sin(t))
    elif category == "appliance_sensor":
        # Cyclic compressor/kitchen pulses
        pulse = 0.20 if (int(t * 6) % 4 == 0) else 0.0
        base = base * 0.75 + pulse

    jitter = random.uniform(-0.03, 0.03)
    return max(0.06, min(0.98, base + jitter))


class IoTSimulatorEngine:
    """Realistic multi-device IoT telemetry simulation engine labeled SIMULATED."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._state: str = "stopped"  # running, paused, stopped
        self._speed_multiplier: float = 1.0
        self._interval_seconds: float = 3.0
        self._simulated_hour_override: Optional[int] = None
        self._weekend_override: Optional[bool] = None
        self._ticks_emitted: int = 0
        self._readings_generated: int = 0
        self._last_tick_at: Optional[datetime] = None
        self._transport_mode: str = "IDLE"
        self._sim_clock: datetime = datetime.now(timezone.utc)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self._state,
                "speed_multiplier": self._speed_multiplier,
                "interval_seconds": self._interval_seconds,
                "simulated_hour_override": self._simulated_hour_override,
                "weekend_override": self._weekend_override,
                "ticks_emitted": self._ticks_emitted,
                "readings_generated": self._readings_generated,
                "transport_mode": self._transport_mode,
                "last_tick_at": self._last_tick_at.isoformat() if self._last_tick_at else None,
                "sim_clock": self._sim_clock.isoformat(),
                "origin_label": "SIMULATED",
            }

    def start(self) -> dict[str, Any]:
        with self._lock:
            if self._state == "running" and self._thread and self._thread.is_alive():
                return self.status()
            self._stop_event.clear()
            self._state = "running"
            self._sim_clock = datetime.now(timezone.utc)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run_loop, name="volterra-iot-simulator", daemon=True)
                self._thread.start()
        ws_manager.broadcast_sync("simulator_status", self.status())
        return self.status()

    def pause(self) -> dict[str, Any]:
        with self._lock:
            if self._state == "running":
                self._state = "paused"
        ws_manager.broadcast_sync("simulator_status", self.status())
        return self.status()

    def resume(self) -> dict[str, Any]:
        with self._lock:
            if self._state == "paused":
                self._state = "running"
            elif self._state == "stopped":
                return self.start()
        ws_manager.broadcast_sync("simulator_status", self.status())
        return self.status()

    def stop(self) -> dict[str, Any]:
        self._stop_event.set()
        thread = self._thread
        with self._lock:
            self._state = "stopped"
            self._transport_mode = "IDLE"
        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=2.5)
        with SessionLocal() as db:
            sim_devices = db.execute(select(Device).where(Device.data_origin == "SIMULATED")).scalars().all()
            for dev in sim_devices:
                dev.connection_status = "disconnected"
            db.commit()
        ws_manager.broadcast_sync("simulator_status", self.status())
        return self.status()

    def update_config(
        self,
        speed_multiplier: Optional[float] = None,
        interval_seconds: Optional[float] = None,
        simulated_hour_override: Optional[int] = None,
        weekend_override: Optional[bool] = None,
    ) -> dict[str, Any]:
        with self._lock:
            if speed_multiplier is not None:
                self._speed_multiplier = speed_multiplier
            if interval_seconds is not None:
                self._interval_seconds = interval_seconds
            self._simulated_hour_override = simulated_hour_override
            self._weekend_override = weekend_override
        ws_manager.broadcast_sync("simulator_status", self.status())
        return self.status()

    def set_device_fault(self, db: Session, device_id: int, fault_mode: str) -> dict[str, Any]:
        device = db.execute(select(Device).where(Device.id == device_id)).scalar_one_or_none()
        if device is None:
            raise ValueError("Device not found")
        device.fault_mode = fault_mode
        if fault_mode == "offline":
            device.connection_status = "disconnected"
            alert = Alert(
                alert_code=f"ALT-{uuid.uuid4().hex[:8].upper()}",
                category="device_disconnected",
                severity="high",
                origin_type=device.data_origin,
                device_id=device.id,
                building_id=device.building_id,
                title=f"Device Disconnected: {device.device_code}",
                description=f"{device.name} stopped transmitting telemetry (simulated disconnection).",
                status="active",
                triggered_at=datetime.now(timezone.utc),
            )
            db.add(alert)
            db.flush()
            ws_manager.broadcast_sync(
                "alert",
                {
                    "id": alert.id,
                    "alert_code": alert.alert_code,
                    "category": alert.category,
                    "severity": alert.severity,
                    "title": alert.title,
                    "description": alert.description,
                    "triggered_at": alert.triggered_at.isoformat(),
                },
            )
        elif fault_mode == "none":
            device.connection_status = "connected" if self._state == "running" else "disconnected"
        else:
            device.connection_status = "warning"
        db.commit()
        return {"device_id": device.id, "device_code": device.device_code, "fault_mode": fault_mode, "connection_status": device.connection_status}

    def generate_single_tick(self, db: Session) -> list[dict[str, Any]]:
        """Generate one synchronized batch of realistic SIMULATED telemetry readings for all enabled simulated devices."""
        devices = db.execute(
            select(Device).where(Device.data_origin == "SIMULATED", Device.is_enabled == True)  # noqa: E712
        ).scalars().all()
        buildings = {b.id: b for b in db.execute(select(Building)).scalars().all()}

        with self._lock:
            self._sim_clock = self._sim_clock + timedelta(seconds=self._interval_seconds * self._speed_multiplier)
            sim_dt = datetime.now(timezone.utc)
            eval_hour = self._simulated_hour_override if self._simulated_hour_override is not None else sim_dt.hour
            is_weekend = (
                self._weekend_override if self._weekend_override is not None else (sim_dt.weekday() >= 5)
            )
            dt_hours = (self._interval_seconds * self._speed_multiplier) / 3600.0

        mqtt_ok = mqtt_service.probe_health()["connected"]
        kafka_ok = kafka_pipeline.probe_health()["connected"]
        use_broker_pipeline = mqtt_ok and kafka_ok

        with self._lock:
            self._transport_mode = "MQTT_KAFKA_PIPELINE" if use_broker_pipeline else "DIRECT_LOCAL_FALLBACK"

        emitted: list[dict[str, Any]] = []
        for dev in devices:
            if dev.fault_mode == "offline":
                dev.connection_status = "disconnected"
                continue

            bld = buildings.get(dev.building_id)
            b_type = bld.building_type if bld else "commercial"

            factor = _diurnal_load_factor(dev.category, b_type, eval_hour, sim_dt.minute, is_weekend)
            if dev.fault_mode == "spike":
                factor = random.uniform(1.45, 1.85)
            elif dev.fault_mode == "night_waste":
                factor = random.uniform(0.75, 0.90)

            active_w = dev.rated_power_w * factor
            voltage_v = dev.nominal_voltage_v + random.uniform(-2.2, 2.2)
            pf = 0.88 if dev.category == "industrial_meter" else random.uniform(0.92, 0.98)
            apparent_va = active_w / max(pf, 0.5)
            reactive_var = math.sqrt(max(0.0, apparent_va ** 2 - active_w ** 2))
            current_a = apparent_va / max(voltage_v, 1.0)
            frequency_hz = 50.0 + random.uniform(-0.04, 0.04)
            energy_kwh = (active_w / 1000.0) * dt_hours

            # Preserve simulated hour override on timestamp only if explicitly overriding, else real UTC timestamp
            ts = sim_dt.replace(hour=eval_hour) if self._simulated_hour_override is not None else sim_dt

            payload = {
                "device_code": dev.device_code,
                "device_name": dev.name,
                "building_id": dev.building_id,
                "category": dev.category,
                "origin_type": "SIMULATED",
                "is_simulated": True,
                "recorded_at": ts.isoformat(),
                "voltage_v": round(voltage_v, 2),
                "current_a": round(current_a, 3),
                "active_power_w": round(active_w, 2),
                "reactive_power_var": round(reactive_var, 2),
                "energy_kwh": round(energy_kwh, 6),
                "power_factor": round(pf, 4),
                "frequency_hz": round(frequency_hz, 2),
                "ingested_via": "mqtt_kafka" if use_broker_pipeline else "direct_simulator",
            }

            if use_broker_pipeline and mqtt_service.publish_reading(dev.device_code, payload):
                kafka_pipeline.publish(KAFKA_TOPICS["DEVICE_STATUS"], {"device_code": dev.device_code, "status": "online", "ts": ts.isoformat()}, key=dev.device_code)
                emitted.append(payload)
            else:
                # Direct fallback processes through canonical ingestion service without faking Kafka/MQTT connection
                res = ingestion_service.process_reading(db, payload)
                emitted.append(res)

        db.commit()
        with self._lock:
            self._ticks_emitted += 1
            self._readings_generated += len(emitted)
            self._last_tick_at = datetime.now(timezone.utc)
        return emitted

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                state = self._state
                interval = self._interval_seconds
                speed = self._speed_multiplier
            if state == "paused":
                time.sleep(0.5)
                continue
            if state == "stopped":
                break
            try:
                with SessionLocal() as db:
                    self.generate_single_tick(db)
            except Exception as exc:
                kafka_pipeline.record_error(KAFKA_TOPICS["RAW_READINGS"], f"Simulator tick error: {exc}")
            sleep_sec = max(0.4, interval / max(speed, 0.25))
            self._stop_event.wait(timeout=sleep_sec)


simulator_engine = IoTSimulatorEngine()
