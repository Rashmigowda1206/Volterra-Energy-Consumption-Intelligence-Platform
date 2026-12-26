from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import pandas as pd
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Alert,
    Anomaly,
    Building,
    Department,
    Device,
    DeviceReading,
    EnergyConsumption,
    Floor,
)


def _date_cutoff(date_range: str, anchor: datetime) -> Optional[datetime]:
    if date_range == "1h":
        return anchor - timedelta(hours=1)
    if date_range == "24h":
        return anchor - timedelta(hours=24)
    if date_range == "7d":
        return anchor - timedelta(days=7)
    if date_range == "30d":
        return anchor - timedelta(days=30)
    return None


def _base_readings_query(
    origin_type: str = "ALL",
    building_id: Optional[int] = None,
    device_id: Optional[int] = None,
    category: Optional[str] = None,
    db: Optional[Session] = None,
):
    stmt = select(DeviceReading)
    if origin_type != "ALL":
        stmt = stmt.where(DeviceReading.origin_type == origin_type)
    if building_id is not None:
        stmt = stmt.where(DeviceReading.building_id == building_id)
    if device_id is not None:
        stmt = stmt.where(DeviceReading.device_id == device_id)
    if category and db is not None:
        dev_ids = db.execute(select(Device.id).where(Device.category == category)).scalars().all()
        if dev_ids:
            stmt = stmt.where(DeviceReading.device_id.in_(dev_ids))
        else:
            stmt = stmt.where(DeviceReading.id == -1)
    return stmt


def get_dashboard_overview(
    db: Session,
    origin_type: str = "ALL",
    building_id: Optional[int] = None,
    date_range: str = "all",
) -> dict[str, Any]:
    stmt = _base_readings_query(origin_type=origin_type, building_id=building_id, db=db)

    # Find max timestamp in scope so historical ranges filter cleanly relative to dataset end
    max_ts_row = db.execute(
        select(func.max(DeviceReading.recorded_at)).select_from(DeviceReading)
    ).scalar_one()

    readings = db.execute(stmt.order_by(DeviceReading.recorded_at).limit(40000)).scalars().all()
    devices = db.execute(select(Device)).scalars().all()
    buildings = {b.id: b for b in db.execute(select(Building)).scalars().all()}
    floors = {f.id: f for f in db.execute(select(Floor)).scalars().all()}
    depts = {dp.id: dp for dp in db.execute(select(Department)).scalars().all()}

    if building_id is not None:
        devices = [d for d in devices if d.building_id == building_id]

    connected_cnt = sum(1 for d in devices if d.connection_status == "connected")
    warning_cnt = sum(1 for d in devices if d.connection_status == "warning")
    disconnected_cnt = sum(1 for d in devices if d.connection_status in {"disconnected", "not_configured"})

    open_anomalies = db.execute(
        select(func.count(Anomaly.id)).where(Anomaly.status != "resolved")
    ).scalar_one()
    recent_alerts = db.execute(select(Alert).order_by(desc(Alert.triggered_at)).limit(10)).scalars().all()

    if not readings:
        return {
            "has_data": False,
            "origin_mode": origin_type,
            "kpis": {
                "total_kwh": 0.0,
                "current_demand_kw": 0.0,
                "avg_daily_kwh": 0.0,
                "peak_demand_kw": 0.0,
                "efficiency_score": None,
                "active_devices": connected_cnt,
                "total_devices": len(devices),
                "trend_available": False,
                "kwh_trend_pct": None,
                "trend_note": "No prior baseline",
            },
            "time_series": [],
            "distribution_by_building": [],
            "distribution_by_category": [],
            "distribution_by_floor": [],
            "distribution_by_department": [],
            "hourly_pattern": [],
            "peak_demand_periods": [],
            "device_status": {
                "connected": connected_cnt,
                "warning": warning_cnt,
                "disconnected": disconnected_cnt,
                "total": len(devices),
            },
            "recent_alerts": [
                {
                    "id": a.id,
                    "alert_code": a.alert_code,
                    "category": a.category,
                    "severity": a.severity,
                    "title": a.title,
                    "description": a.description,
                    "status": a.status,
                    "triggered_at": a.triggered_at.isoformat(),
                }
                for a in recent_alerts
            ],
        }

    df = pd.DataFrame(
        [
            {
                "ts": r.recorded_at,
                "kwh": float(r.energy_kwh),
                "kw": float(r.active_power_w) / 1000.0,
                "pf": float(r.power_factor),
                "v": float(r.voltage_v),
                "device_id": r.device_id,
                "building_id": r.building_id,
                "origin_type": r.origin_type,
            }
            for r in readings
        ]
    )
    df["ts"] = pd.to_datetime(df["ts"], utc=True)

    anchor = df["ts"].max()
    cutoff = _date_cutoff(date_range, anchor.to_pydatetime())
    prev_df = pd.DataFrame()
    if cutoff is not None:
        cutoff_ts = pd.Timestamp(cutoff)
        if cutoff_ts.tzinfo is None:
            cutoff_ts = cutoff_ts.tz_localize("UTC")
        delta = anchor - cutoff_ts
        prev_start = cutoff_ts - delta
        prev_df = df[(df["ts"] >= prev_start) & (df["ts"] < cutoff_ts)]
        df = df[df["ts"] >= cutoff_ts]

    if df.empty:
        return {
            "has_data": False,
            "origin_mode": origin_type,
            "kpis": {
                "total_kwh": 0.0,
                "current_demand_kw": 0.0,
                "avg_daily_kwh": 0.0,
                "peak_demand_kw": 0.0,
                "efficiency_score": None,
                "active_devices": connected_cnt,
                "total_devices": len(devices),
                "trend_available": False,
                "kwh_trend_pct": None,
                "trend_note": "No measurements in selected range",
            },
            "time_series": [],
            "distribution_by_building": [],
            "distribution_by_category": [],
            "distribution_by_floor": [],
            "distribution_by_department": [],
            "hourly_pattern": [],
            "peak_demand_periods": [],
            "device_status": {"connected": connected_cnt, "warning": warning_cnt, "disconnected": disconnected_cnt, "total": len(devices)},
            "recent_alerts": [],
        }

    total_kwh = float(df["kwh"].sum())
    peak_kw = float(df["kw"].max())
    avg_kw = float(df["kw"].mean())
    avg_pf = float(df["pf"].mean())
    distinct_days = max(1, int(df["ts"].dt.date.nunique()))
    avg_daily_kwh = total_kwh / distinct_days

    # Current power demand: sum of latest reading per active device (or latest sample if dataset-only)
    if df["device_id"].notna().any():
        latest_per_dev = df.dropna(subset=["device_id"]).sort_values("ts").groupby("device_id").tail(1)
        current_demand_kw = float(latest_per_dev["kw"].sum())
    else:
        current_demand_kw = float(df.sort_values("ts").iloc[-1]["kw"])

    night_df = df[(df["ts"].dt.hour >= 23) | (df["ts"].dt.hour < 5)]
    night_share_pct = (float(night_df["kwh"].sum()) / total_kwh * 100.0) if total_kwh > 0 else 0.0
    pf_score = avg_pf * 40.0
    load_factor_score = min(1.0, avg_kw / max(peak_kw, 0.01)) * 35.0
    waste_penalty = min(25.0, (int(open_anomalies) * 2.0) + max(0.0, night_share_pct - 25.0) * 0.4)
    efficiency_score = round(max(0.0, min(100.0, pf_score + load_factor_score + (25.0 - waste_penalty))), 1)

    trend_available = len(prev_df) > 0 and float(prev_df["kwh"].sum()) > 0
    kwh_trend_pct = (
        round(((total_kwh - float(prev_df["kwh"].sum())) / float(prev_df["kwh"].sum())) * 100.0, 2)
        if trend_available
        else None
    )

    # Time series (bucketed dynamically so chart always stays responsive)
    span_hours = max(1.0, (df["ts"].max() - df["ts"].min()).total_seconds() / 3600.0)
    freq = "1min" if span_hours <= 2 else ("15min" if span_hours <= 24 else ("1h" if span_hours <= 168 else "1D"))
    ts_df = (
        df.set_index("ts")
        .resample(freq)
        .agg({"kw": "mean", "kwh": "sum"})
        .dropna()
        .reset_index()
        .tail(120)
    )
    time_series = [
        {
            "timestamp": row["ts"].isoformat(),
            "label": row["ts"].strftime("%H:%M" if span_hours <= 48 else "%m-%d %H:%M"),
            "power_kw": round(float(row["kw"]), 3),
            "energy_kwh": round(float(row["kwh"]), 4),
        }
        for _, row in ts_df.iterrows()
    ]

    # Distribution by Building, Category, Floor, Department
    dev_map = {d.id: d for d in db.execute(select(Device)).scalars().all()}
    df["category"] = df["device_id"].map(lambda x: dev_map[x].category if pd.notna(x) and x in dev_map else "historical_aggregate")
    df["floor_id"] = df["device_id"].map(lambda x: dev_map[x].floor_id if pd.notna(x) and x in dev_map else None)
    df["dept_id"] = df["device_id"].map(lambda x: dev_map[x].department_id if pd.notna(x) and x in dev_map else None)

    dist_building = []
    for b_id, grp in df.groupby("building_id", dropna=True):
        b = buildings.get(int(b_id))
        dist_building.append({"name": b.name if b else f"Building {b_id}", "kwh": round(float(grp["kwh"].sum()), 3), "avg_kw": round(float(grp["kw"].mean()), 3)})

    dist_category = [
        {"name": str(cat).replace("_", " ").title(), "raw_category": str(cat), "kwh": round(float(grp["kwh"].sum()), 3)}
        for cat, grp in df.groupby("category")
    ]

    dist_floor = []
    for f_id, grp in df.groupby("floor_id", dropna=True):
        fl = floors.get(int(f_id))
        dist_floor.append({"name": fl.name if fl else f"Floor {f_id}", "kwh": round(float(grp["kwh"].sum()), 3)})

    dist_dept = []
    for dp_id, grp in df.groupby("dept_id", dropna=True):
        dp = depts.get(int(dp_id))
        dist_dept.append({"name": dp.name if dp else f"Department {dp_id}", "kwh": round(float(grp["kwh"].sum()), 3)})

    # 24h Hourly pattern
    df["hour"] = df["ts"].dt.hour
    hr_grp = df.groupby("hour").agg(avg_kw=("kw", "mean"), total_kwh=("kwh", "sum"), peak_kw=("kw", "max")).reset_index()
    hourly_pattern = [
        {
            "hour": f"{int(r['hour']):02d}:00",
            "hour_num": int(r["hour"]),
            "avg_kw": round(float(r["avg_kw"]), 3),
            "peak_kw": round(float(r["peak_kw"]), 3),
            "total_kwh": round(float(r["total_kwh"]), 4),
        }
        for _, r in hr_grp.iterrows()
    ]

    peak_periods = sorted(hourly_pattern, key=lambda x: x["peak_kw"], reverse=True)[:5]

    return {
        "has_data": True,
        "origin_mode": origin_type,
        "kpis": {
            "total_kwh": round(total_kwh, 3),
            "current_demand_kw": round(current_demand_kw, 3),
            "avg_daily_kwh": round(avg_daily_kwh, 3),
            "peak_demand_kw": round(peak_kw, 3),
            "efficiency_score": efficiency_score,
            "avg_power_factor": round(avg_pf, 3),
            "night_share_pct": round(night_share_pct, 1),
            "active_devices": connected_cnt,
            "total_devices": len(devices),
            "trend_available": trend_available,
            "kwh_trend_pct": kwh_trend_pct,
            "trend_note": f"{kwh_trend_pct:+.1f}% vs prior period" if trend_available and kwh_trend_pct is not None else "No prior baseline",
        },
        "time_series": time_series,
        "distribution_by_building": sorted(dist_building, key=lambda x: x["kwh"], reverse=True),
        "distribution_by_category": sorted(dist_category, key=lambda x: x["kwh"], reverse=True),
        "distribution_by_floor": sorted(dist_floor, key=lambda x: x["kwh"], reverse=True),
        "distribution_by_department": sorted(dist_dept, key=lambda x: x["kwh"], reverse=True),
        "hourly_pattern": hourly_pattern,
        "peak_demand_periods": peak_periods,
        "device_status": {
            "connected": connected_cnt,
            "warning": warning_cnt,
            "disconnected": disconnected_cnt,
            "total": len(devices),
        },
        "recent_alerts": [
            {
                "id": a.id,
                "alert_code": a.alert_code,
                "category": a.category,
                "severity": a.severity,
                "title": a.title,
                "description": a.description,
                "status": a.status,
                "triggered_at": a.triggered_at.isoformat(),
            }
            for a in recent_alerts
        ],
    }


def get_full_analytics(
    db: Session,
    origin_type: str = "ALL",
    building_id: Optional[int] = None,
    device_id: Optional[int] = None,
    category: Optional[str] = None,
) -> dict[str, Any]:
    stmt = _base_readings_query(origin_type=origin_type, building_id=building_id, device_id=device_id, category=category, db=db)
    readings = db.execute(stmt.order_by(DeviceReading.recorded_at).limit(50000)).scalars().all()

    if not readings:
        return {"has_data": False, "message": "No readings match the selected filters."}

    devices = {d.id: d for d in db.execute(select(Device)).scalars().all()}
    buildings = {b.id: b for b in db.execute(select(Building)).scalars().all()}

    df = pd.DataFrame(
        [
            {
                "ts": r.recorded_at,
                "kwh": float(r.energy_kwh),
                "kw": float(r.active_power_w) / 1000.0,
                "v": float(r.voltage_v),
                "pf": float(r.power_factor),
                "sub1": r.sub_metering_1_wh,
                "sub2": r.sub_metering_2_wh,
                "sub3": r.sub_metering_3_wh,
                "appliance": r.appliance_name,
                "device_id": r.device_id,
                "building_id": r.building_id,
                "origin_type": r.origin_type,
            }
            for r in readings
        ]
    )
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    df["hour"] = df["ts"].dt.hour
    df["weekday"] = df["ts"].dt.weekday
    df["is_weekend"] = df["weekday"] >= 5

    # A. Consumption summary
    daily_grp = df.groupby(df["ts"].dt.strftime("%Y-%m-%d")).agg(kwh=("kwh", "sum"), avg_kw=("kw", "mean"), peak_kw=("kw", "max"), min_kw=("kw", "min")).reset_index()
    weekly_grp = df.groupby(df["ts"].dt.strftime("%Y-W%W")).agg(kwh=("kwh", "sum"), avg_kw=("kw", "mean")).reset_index()
    monthly_grp = df.groupby(df["ts"].dt.strftime("%Y-%m")).agg(kwh=("kwh", "sum"), avg_kw=("kw", "mean")).reset_index()
    yearly_grp = df.groupby(df["ts"].dt.strftime("%Y")).agg(kwh=("kwh", "sum"), avg_kw=("kw", "mean")).reset_index()

    # B. Peak-hour & morning vs evening & weekday vs weekend
    morning_kwh = float(df[(df["hour"] >= 6) & (df["hour"] < 12)]["kwh"].sum())
    evening_kwh = float(df[(df["hour"] >= 17) & (df["hour"] < 23)]["kwh"].sum())
    wkdy_df = df[~df["is_weekend"]]
    wknd_df = df[df["is_weekend"]]
    wkdy_daily = float(wkdy_df["kwh"].sum() / max(1, wkdy_df["ts"].dt.date.nunique())) if not wkdy_df.empty else 0.0
    wknd_daily = float(wknd_df["kwh"].sum() / max(1, wknd_df["ts"].dt.date.nunique())) if not wknd_df.empty else 0.0

    hourly_prof = (
        df.groupby("hour")
        .agg(avg_kw=("kw", "mean"), max_kw=("kw", "max"), total_kwh=("kwh", "sum"))
        .reset_index()
    )
    hourly_list = [
        {"hour": f"{int(r['hour']):02d}:00", "avg_kw": round(float(r["avg_kw"]), 3), "max_kw": round(float(r["max_kw"]), 3), "total_kwh": round(float(r["total_kwh"]), 3)}
        for _, r in hourly_prof.iterrows()
    ]
    top_peak_hours = sorted(hourly_list, key=lambda x: x["avg_kw"], reverse=True)[:5]

    # C. Seasonal comparison
    def month_to_season(m: int) -> str:
        if m in {12, 1, 2}:
            return "Winter"
        if m in {3, 4, 5}:
            return "Spring"
        if m in {6, 7, 8}:
            return "Summer"
        return "Autumn"

    df["season"] = df["ts"].dt.month.map(month_to_season)
    seasonal = [
        {"season": s, "total_kwh": round(float(g["kwh"].sum()), 3), "avg_kw": round(float(g["kw"].mean()), 3)}
        for s, g in df.groupby("season")
    ]

    # E. Appliance analysis (UCI sub-metering + appliance_sensor + appliance_name)
    appliances = []
    if df["sub1"].notna().any():
        appliances.append({"appliance": "Sub-Meter 1 (Kitchen Appliances)", "total_kwh": round(float(df["sub1"].fillna(0).sum() / 1000.0), 3), "source": "UCI/Sub-metering"})
    if df["sub2"].notna().any():
        appliances.append({"appliance": "Sub-Meter 2 (Laundry & Utility)", "total_kwh": round(float(df["sub2"].fillna(0).sum() / 1000.0), 3), "source": "UCI/Sub-metering"})
    if df["sub3"].notna().any():
        appliances.append({"appliance": "Sub-Meter 3 (Climate & Water Heater)", "total_kwh": round(float(df["sub3"].fillna(0).sum() / 1000.0), 3), "source": "UCI/Sub-metering"})
    for d_id, grp in df.dropna(subset=["device_id"]).groupby("device_id"):
        d = devices.get(int(d_id))
        if d:
            appliances.append({"appliance": f"{d.name} ({d.category.replace('_', ' ')})", "total_kwh": round(float(grp["kwh"].sum()), 3), "avg_kw": round(float(grp["kw"].mean()), 3), "source": d.data_origin})

    # Include REFIT-style EnergyConsumption appliance rows
    refit_rows = db.execute(
        select(EnergyConsumption.device_category, func.sum(EnergyConsumption.total_kwh), func.avg(EnergyConsumption.avg_power_kw))
        .where(EnergyConsumption.device_category.like("appliance:%"))
        .group_by(EnergyConsumption.device_category)
    ).all()
    for cat_name, tot_kwh, avg_kw_val in refit_rows:
        appliances.append(
            {
                "appliance": cat_name.replace("appliance:", ""),
                "total_kwh": round(float(tot_kwh or 0.0), 3),
                "avg_kw": round(float(avg_kw_val or 0.0), 3),
                "source": "REFIT/Historical",
            }
        )

    return {
        "has_data": True,
        "summary": {
            "total_kwh": round(float(df["kwh"].sum()), 3),
            "average_kw": round(float(df["kw"].mean()), 3),
            "max_kw": round(float(df["kw"].max()), 3),
            "min_kw": round(float(df["kw"].min()), 3),
            "sample_count": len(df),
        },
        "daily": [{"period": r["ts"], "kwh": round(float(r["kwh"]), 3), "avg_kw": round(float(r["avg_kw"]), 3), "peak_kw": round(float(r["peak_kw"]), 3)} for _, r in daily_grp.iterrows()],
        "weekly": [{"period": r["ts"], "kwh": round(float(r["kwh"]), 3), "avg_kw": round(float(r["avg_kw"]), 3)} for _, r in weekly_grp.iterrows()],
        "monthly": [{"period": r["ts"], "kwh": round(float(r["kwh"]), 3), "avg_kw": round(float(r["avg_kw"]), 3)} for _, r in monthly_grp.iterrows()],
        "yearly": [{"period": r["ts"], "kwh": round(float(r["kwh"]), 3), "avg_kw": round(float(r["avg_kw"]), 3)} for _, r in yearly_grp.iterrows()],
        "peak_analysis": {
            "hourly_profile": hourly_list,
            "top_peak_hours": top_peak_hours,
            "morning_kwh": round(morning_kwh, 3),
            "evening_kwh": round(evening_kwh, 3),
            "weekday_avg_daily_kwh": round(wkdy_daily, 3),
            "weekend_avg_daily_kwh": round(wknd_daily, 3),
        },
        "seasonal": seasonal,
        "appliances": sorted(appliances, key=lambda x: x["total_kwh"], reverse=True),
    }


def get_building_comparison(db: Session, origin_type: str = "ALL") -> dict[str, Any]:
    buildings = db.execute(select(Building).order_by(Building.id)).scalars().all()
    devices = db.execute(select(Device)).scalars().all()

    items = []
    for b in buildings:
        stmt = select(DeviceReading).where(DeviceReading.building_id == b.id)
        if origin_type != "ALL":
            stmt = stmt.where(DeviceReading.origin_type == origin_type)
        rows = db.execute(stmt.order_by(DeviceReading.recorded_at).limit(20000)).scalars().all()

        b_devs = [d for d in devices if d.building_id == b.id]
        if rows:
            df = pd.DataFrame([{"ts": r.recorded_at, "kwh": float(r.energy_kwh), "kw": float(r.active_power_w) / 1000.0} for r in rows])
            df["ts"] = pd.to_datetime(df["ts"], utc=True)
            total_kwh = float(df["kwh"].sum())
            days = max(1, int(df["ts"].dt.date.nunique()))
            avg_daily_kwh = total_kwh / days
            peak_kw = float(df["kw"].max())
            avg_kw = float(df["kw"].mean())
            intensity = (total_kwh / b.floor_area_sqm) if (b.floor_area_sqm and b.floor_area_sqm > 0) else None
            per_capita = (total_kwh / b.occupancy_capacity) if (b.occupancy_capacity and b.occupancy_capacity > 0) else None
        else:
            total_kwh = 0.0
            avg_daily_kwh = 0.0
            peak_kw = 0.0
            avg_kw = 0.0
            intensity = None
            per_capita = None

        items.append(
            {
                "id": b.id,
                "name": b.name,
                "code": b.code,
                "building_type": b.building_type,
                "floor_area_sqm": b.floor_area_sqm,
                "occupancy_capacity": b.occupancy_capacity,
                "operating_hours": b.operating_hours,
                "device_count": len(b_devs),
                "total_kwh": round(total_kwh, 3),
                "avg_daily_kwh": round(avg_daily_kwh, 3),
                "peak_demand_kw": round(peak_kw, 3),
                "avg_power_kw": round(avg_kw, 3),
                "energy_intensity_kwh_per_sqm": round(intensity, 5) if intensity is not None else None,
                "kwh_per_occupant": round(per_capita, 4) if per_capita is not None else None,
                "reading_count": len(rows),
            }
        )

    return {
        "buildings": items,
        "normalization_note": (
            "Raw consumption differs by floor area, building type, and operating schedule. "
            "Use normalized intensity (kWh/m2) and operating context when benchmarking facilities."
        ),
    }
