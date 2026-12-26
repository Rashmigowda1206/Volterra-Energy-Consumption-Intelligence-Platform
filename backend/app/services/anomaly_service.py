from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.prometheus_metrics import ANOMALIES_DETECTED_TOTAL
from app.models.entities import Alert, Anomaly, Building, Device, DeviceReading
from app.services.websocket_manager import ws_manager
from app.streaming.kafka_pipeline import kafka_pipeline
from app.streaming.topics import KAFKA_TOPICS


def _classify_severity(deviation_pct: float) -> str:
    abs_dev = abs(deviation_pct)
    if abs_dev >= 120.0:
        return "critical"
    if abs_dev >= 70.0:
        return "high"
    if abs_dev >= 35.0:
        return "medium"
    return "low"


def evaluate_realtime_reading(db: Session, device: Device, reading: DeviceReading) -> Optional[Anomaly]:
    """Evaluate a single live/simulated reading against recent device history & rated limits."""
    recent_powers = db.execute(
        select(DeviceReading.active_power_w)
        .where(DeviceReading.device_id == device.id, DeviceReading.id != reading.id)
        .order_by(desc(DeviceReading.recorded_at))
        .limit(30)
    ).scalars().all()

    observed_kw = reading.active_power_w / 1000.0
    rated_kw = device.rated_power_w / 1000.0

    expected_kw: Optional[float] = None
    method: Optional[str] = None
    anomaly_type: Optional[str] = None
    explanation: Optional[str] = None
    score: float = 0.0

    # 1. Hard overload / surge above rated capacity
    if reading.active_power_w > device.rated_power_w * 1.25:
        expected_kw = float(np.mean(recent_powers) / 1000.0) if recent_powers else rated_kw * 0.75
        method = "zscore_statistical"
        anomaly_type = "power_spike"
        score = min(1.0, (observed_kw - expected_kw) / max(rated_kw, 0.1))
        explanation = (
            f"Power demand {observed_kw:.2f} kW exceeded device rated envelope ({rated_kw:.2f} kW) "
            f"for {device.name}."
        )
    # 2. Statistical rolling-window spike when enough baseline samples exist
    elif len(recent_powers) >= 8:
        arr = np.array(recent_powers, dtype=float)
        mean_w = float(np.mean(arr))
        std_w = float(np.std(arr))
        effective_std = max(std_w, mean_w * 0.12, 50.0)
        z_score = (reading.active_power_w - mean_w) / effective_std
        if z_score >= 3.0 and reading.active_power_w > mean_w * 1.45:
            expected_kw = mean_w / 1000.0
            method = "rolling_window"
            anomaly_type = "sudden_change"
            score = min(1.0, z_score / 6.0)
            explanation = (
                f"Sudden consumption surge: observed {observed_kw:.2f} kW vs rolling baseline "
                f"{expected_kw:.2f} kW (Z={z_score:.2f})."
            )

    # 3. Inactive nighttime waste check (23:00 - 05:00)
    if anomaly_type is None and device.category in {"lighting_sensor", "industrial_meter", "hvac_sensor"}:
        hr = reading.recorded_at.hour
        if (hr >= 23 or hr < 5) and reading.active_power_w > device.rated_power_w * 0.55:
            expected_kw = rated_kw * 0.15
            method = "inactive_night_baseline"
            anomaly_type = "unusual_nighttime"
            score = min(1.0, (observed_kw - expected_kw) / max(rated_kw, 0.1))
            explanation = (
                f"High nighttime consumption ({observed_kw:.2f} kW at {hr:02d}:00 UTC) during expected "
                f"inactive period (expected ~{expected_kw:.2f} kW)."
            )

    if anomaly_type is None or expected_kw is None:
        return None

    # Deduplicate rapid consecutive anomalies for same device within 45 seconds
    last_anom = db.execute(
        select(Anomaly)
        .where(Anomaly.device_id == device.id, Anomaly.status == "open")
        .order_by(desc(Anomaly.detected_at))
        .limit(1)
    ).scalar_one_or_none()
    if last_anom is not None:
        last_dt = last_anom.detected_at
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)
        now_dt = reading.recorded_at if reading.recorded_at.tzinfo else reading.recorded_at.replace(tzinfo=timezone.utc)
        if abs((now_dt - last_dt).total_seconds()) < 45:
            return None

    dev_pct = ((observed_kw - expected_kw) / max(expected_kw, 0.05)) * 100.0
    severity = _classify_severity(dev_pct)
    anomaly_code = f"ANM-{uuid.uuid4().hex[:8].upper()}"

    anomaly = Anomaly(
        anomaly_code=anomaly_code,
        device_id=device.id,
        building_id=device.building_id,
        dataset_id=reading.dataset_id,
        origin_type=reading.origin_type,
        detected_at=datetime.now(timezone.utc),
        reading_timestamp=reading.recorded_at,
        observed_value=round(observed_kw, 4),
        expected_value=round(expected_kw, 4),
        deviation_pct=round(dev_pct, 2),
        anomaly_score=round(score, 4),
        severity=severity,
        detection_method=method or "rolling_window",
        anomaly_type=anomaly_type,
        explanation=explanation or "Abnormal consumption detected",
        status="open",
    )
    db.add(anomaly)
    db.flush()

    alert = Alert(
        alert_code=f"ALT-{uuid.uuid4().hex[:8].upper()}",
        category="anomaly_detected" if anomaly_type != "power_spike" else "demand_peak",
        severity=severity,
        origin_type=reading.origin_type,
        device_id=device.id,
        building_id=device.building_id,
        anomaly_id=anomaly.id,
        title=f"{severity.upper()}: {anomaly_type.replace('_', ' ').title()} on {device.device_code}",
        description=anomaly.explanation,
        metric_value=round(observed_kw, 4),
        threshold_value=round(expected_kw, 4),
        status="active",
        triggered_at=datetime.now(timezone.utc),
    )
    db.add(alert)
    db.flush()

    ANOMALIES_DETECTED_TOTAL.inc()

    anom_payload = {
        "id": anomaly.id,
        "anomaly_code": anomaly.anomaly_code,
        "device_id": device.id,
        "device_code": device.device_code,
        "building_id": device.building_id,
        "origin_type": anomaly.origin_type,
        "observed_value": anomaly.observed_value,
        "expected_value": anomaly.expected_value,
        "deviation_pct": anomaly.deviation_pct,
        "severity": anomaly.severity,
        "detection_method": anomaly.detection_method,
        "anomaly_type": anomaly.anomaly_type,
        "explanation": anomaly.explanation,
        "detected_at": anomaly.detected_at.isoformat(),
    }
    alert_payload = {
        "id": alert.id,
        "alert_code": alert.alert_code,
        "category": alert.category,
        "severity": alert.severity,
        "origin_type": alert.origin_type,
        "device_id": device.id,
        "device_code": device.device_code,
        "building_id": device.building_id,
        "title": alert.title,
        "description": alert.description,
        "status": alert.status,
        "triggered_at": alert.triggered_at.isoformat(),
    }

    kafka_pipeline.publish(KAFKA_TOPICS["ANOMALIES"], anom_payload, key=device.device_code)
    kafka_pipeline.publish(KAFKA_TOPICS["ALERTS"], alert_payload, key=device.device_code)
    ws_manager.broadcast_sync("anomaly", anom_payload)
    ws_manager.broadcast_sync("alert", alert_payload)
    return anomaly


def run_anomaly_detection_scan(
    db: Session,
    origin_type: str = "ALL",
    building_id: Optional[int] = None,
    dataset_id: Optional[int] = None,
    limit_points: int = 2000,
) -> dict[str, Any]:
    """Run Isolation Forest + Statistical Threshold + Rolling-Window scan on stored readings."""
    stmt = select(DeviceReading).order_by(DeviceReading.recorded_at)
    if origin_type != "ALL":
        stmt = stmt.where(DeviceReading.origin_type == origin_type)
    if building_id is not None:
        stmt = stmt.where(DeviceReading.building_id == building_id)
    if dataset_id is not None:
        stmt = stmt.where(DeviceReading.dataset_id == dataset_id)
    stmt = stmt.limit(limit_points)

    rows = db.execute(stmt).scalars().all()
    if len(rows) < 25:
        return {
            "scanned_readings": len(rows),
            "anomalies_created": 0,
            "message": "Insufficient readings (need at least 25) to fit Isolation Forest and rolling baselines.",
        }

    df = pd.DataFrame(
        [
            {
                "id": r.id,
                "ts": r.recorded_at,
                "device_id": r.device_id,
                "building_id": r.building_id,
                "dataset_id": r.dataset_id,
                "origin_type": r.origin_type,
                "kw": r.active_power_w / 1000.0,
                "pf": r.power_factor,
                "v": r.voltage_v,
            }
            for r in rows
        ]
    )
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    df = df.sort_values("ts").reset_index(drop=True)
    df["hour"] = df["ts"].dt.hour
    df["is_weekend"] = (df["ts"].dt.weekday >= 5).astype(int)
    df["rolling_mean"] = df["kw"].rolling(window=12, min_periods=3).mean().bfill()
    df["rolling_std"] = df["kw"].rolling(window=12, min_periods=3).std().fillna(0.1).clip(lower=0.05)
    df["zscore"] = (df["kw"] - df["rolling_mean"]) / df["rolling_std"]
    df["diff_1"] = df["kw"].diff().fillna(0.0)

    feature_cols = ["kw", "rolling_mean", "rolling_std", "diff_1", "pf", "hour", "is_weekend"]
    X = df[feature_cols].fillna(0.0).to_numpy()

    from sklearn.ensemble import IsolationForest

    iso = IsolationForest(n_estimators=100, contamination=0.03, random_state=42)
    preds = iso.fit_predict(X)
    decision_scores = -iso.score_samples(X)  # higher means more anomalous

    # Combine Isolation Forest outlier with statistical confirmation so normal consumption isn't flagged
    median_kw = float(df["kw"].median())
    mad_kw = float(np.median(np.abs(df["kw"] - median_kw))) or 0.1
    robust_threshold = median_kw + 3.5 * (1.4826 * mad_kw)

    created = 0
    for idx, row in df.iterrows():
        is_iso_outlier = preds[idx] == -1
        is_stat_outlier = row["zscore"] >= 3.0 or row["kw"] > robust_threshold
        is_night_excess = (row["hour"] >= 23 or row["hour"] < 5) and row["kw"] > max(median_kw * 1.8, 0.5)

        if not ((is_iso_outlier and row["kw"] > row["rolling_mean"] * 1.25) or is_stat_outlier or is_night_excess):
            continue

        expected_kw = max(float(row["rolling_mean"]), 0.05)
        observed_kw = float(row["kw"])
        dev_pct = ((observed_kw - expected_kw) / expected_kw) * 100.0
        if dev_pct < 20.0:
            continue

        # Avoid duplicate anomaly for same timestamp + origin + building
        r_ts = row["ts"].to_pydatetime()
        exists = db.execute(
            select(Anomaly.id).where(
                Anomaly.reading_timestamp == r_ts,
                Anomaly.origin_type == row["origin_type"],
                Anomaly.building_id == (None if pd.isna(row["building_id"]) else int(row["building_id"])),
            )
        ).first()
        if exists:
            continue

        if is_night_excess:
            method = "inactive_night_baseline"
            atype = "unusual_nighttime"
        elif is_iso_outlier:
            method = "isolation_forest"
            atype = "high_consumption"
        else:
            method = "zscore_statistical"
            atype = "power_spike"

        severity = _classify_severity(dev_pct)
        explanation = (
            f"{method.replace('_', ' ').title()} detected {observed_kw:.2f} kW vs expected baseline "
            f"{expected_kw:.2f} kW (+{dev_pct:.1f}%)."
        )
        anomaly = Anomaly(
            anomaly_code=f"ANM-{uuid.uuid4().hex[:8].upper()}",
            device_id=None if pd.isna(row["device_id"]) else int(row["device_id"]),
            building_id=None if pd.isna(row["building_id"]) else int(row["building_id"]),
            dataset_id=None if pd.isna(row["dataset_id"]) else int(row["dataset_id"]),
            origin_type=str(row["origin_type"]),
            detected_at=datetime.now(timezone.utc),
            reading_timestamp=r_ts,
            observed_value=round(observed_kw, 4),
            expected_value=round(expected_kw, 4),
            deviation_pct=round(dev_pct, 2),
            anomaly_score=round(float(decision_scores[idx]), 4),
            severity=severity,
            detection_method=method,
            anomaly_type=atype,
            explanation=explanation,
            status="open",
        )
        db.add(anomaly)
        created += 1
        if created >= 40:
            break

    db.commit()
    return {
        "scanned_readings": len(df),
        "anomalies_created": created,
        "methods_applied": ["isolation_forest", "zscore_statistical", "rolling_window", "inactive_night_baseline"],
    }
