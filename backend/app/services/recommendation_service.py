from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Anomaly,
    ApplicationSetting,
    Building,
    Device,
    DeviceReading,
    Recommendation,
)


def _get_tariff(db: Session) -> float:
    setting = db.execute(
        select(ApplicationSetting).where(ApplicationSetting.setting_key == "electricity_tariff_per_kwh")
    ).scalar_one_or_none()
    try:
        return float(setting.setting_value) if setting else 0.14
    except ValueError:
        return 0.14


def generate_recommendations(db: Session) -> dict[str, Any]:
    """Analyze stored energy readings, anomalies, and building intensity to generate evidence-backed recommendations."""
    tariff = _get_tariff(db)
    readings = db.execute(select(DeviceReading).order_by(desc(DeviceReading.recorded_at)).limit(25000)).scalars().all()
    if not readings:
        return {"generated": 0, "message": "No readings available yet to derive evidence-based recommendations."}

    buildings = {b.id: b for b in db.execute(select(Building)).scalars().all()}
    devices = {d.id: d for d in db.execute(select(Device)).scalars().all()}
    open_anomalies = db.execute(select(Anomaly).where(Anomaly.status != "resolved")).scalars().all()

    created_count = 0
    existing_titles = set(db.execute(select(Recommendation.title)).scalars().all())

    def add_rec(
        title: str,
        category: str,
        reason: str,
        supporting: dict[str, Any],
        priority: str,
        est_kwh_month: float,
        assumptions: str,
        building_id: Optional[int] = None,
        device_id: Optional[int] = None,
    ) -> None:
        nonlocal created_count
        if title in existing_titles or est_kwh_month <= 0.5:
            return
        est_cost = round(est_kwh_month * tariff, 2)
        db.add(
            Recommendation(
                title=title,
                category=category,
                reason=reason,
                supporting_data_json=supporting,
                building_id=building_id,
                device_id=device_id,
                priority=priority,
                estimated_kwh_savings_monthly=round(est_kwh_month, 2),
                estimated_cost_savings_monthly=est_cost,
                tariff_assumed_per_kwh=tariff,
                calculation_assumptions=assumptions,
                is_estimated=True,
                status="open",
            )
        )
        existing_titles.add(title)
        created_count += 1

    # 1. Nighttime consumption analysis per building
    by_bld: dict[int, list[DeviceReading]] = {}
    for r in readings:
        if r.building_id is not None:
            by_bld.setdefault(r.building_id, []).append(r)

    for b_id, b_rows in by_bld.items():
        bld = buildings.get(b_id)
        if not bld or bld.building_type == "residential":
            continue
        night_kw = [r.active_power_w / 1000.0 for r in b_rows if (r.recorded_at.hour >= 23 or r.recorded_at.hour < 5)]
        day_kw = [r.active_power_w / 1000.0 for r in b_rows if (8 <= r.recorded_at.hour <= 18)]
        if night_kw and day_kw:
            avg_night = sum(night_kw) / len(night_kw)
            avg_day = sum(day_kw) / len(day_kw)
            ratio = avg_night / max(avg_day, 0.05)
            if ratio > 0.35:
                excess_kw = max(0.0, avg_night - avg_day * 0.20)
                est_monthly_kwh = excess_kw * 6.0 * 30.0 * 0.65  # 6 night hours/day, 65% capture rate
                add_rec(
                    title=f"Reduce overnight base load in {bld.name}",
                    category="nighttime_waste",
                    reason=(
                        f"Nighttime average power ({avg_night:.2f} kW) is {ratio*100:.0f}% of daytime load ({avg_day:.2f} kW) "
                        f"outside operating hours ({bld.operating_hours})."
                    ),
                    supporting={
                        "avg_night_kw": round(avg_night, 3),
                        "avg_day_kw": round(avg_day, 3),
                        "night_to_day_ratio": round(ratio, 3),
                        "night_samples": len(night_kw),
                    },
                    priority="high" if ratio > 0.55 else "medium",
                    est_kwh_month=est_monthly_kwh,
                    assumptions=(
                        f"Estimated assuming target standby = 20% of daytime load ({avg_day*0.20:.2f} kW), "
                        f"6 inactive night hours/day, 30 days/month, 65% curtailment factor, at ${tariff:.2f}/kWh."
                    ),
                    building_id=b_id,
                )

    # 2. Lighting & HVAC optimization on devices
    by_dev: dict[int, list[DeviceReading]] = {}
    for r in readings:
        if r.device_id is not None:
            by_dev.setdefault(r.device_id, []).append(r)

    for d_id, d_rows in by_dev.items():
        dev = devices.get(d_id)
        if not dev:
            continue
        avg_w = sum(r.active_power_w for r in d_rows) / len(d_rows)
        night_rows = [r for r in d_rows if r.recorded_at.hour >= 22 or r.recorded_at.hour < 6]
        if dev.category == "lighting_sensor" and night_rows:
            night_avg_w = sum(r.active_power_w for r in night_rows) / len(night_rows)
            if night_avg_w > dev.rated_power_w * 0.30:
                excess_kw = (night_avg_w - dev.rated_power_w * 0.10) / 1000.0
                est_kwh = max(1.0, excess_kw * 8.0 * 30.0 * 0.80)
                add_rec(
                    title=f"Automate after-hours lighting setback on {dev.name}",
                    category="lighting_schedule",
                    reason=f"Lighting circuit averaged {night_avg_w:.0f} W during 22:00–06:00 ({(night_avg_w/dev.rated_power_w)*100:.0f}% of rated capacity).",
                    supporting={"night_avg_w": round(night_avg_w, 1), "rated_w": dev.rated_power_w},
                    priority="medium",
                    est_kwh_month=est_kwh,
                    assumptions=f"Estimated 8 night hours/day reduced to 10% safety lighting with 80% scheduling compliance at ${tariff:.2f}/kWh.",
                    building_id=dev.building_id,
                    device_id=d_id,
                )

        if dev.category == "hvac_sensor" and len(d_rows) >= 5:
            weekend_rows = [r for r in d_rows if r.recorded_at.weekday() >= 5]
            if weekend_rows:
                wknd_avg_w = sum(r.active_power_w for r in weekend_rows) / len(weekend_rows)
                if wknd_avg_w > dev.rated_power_w * 0.45:
                    excess_kw = (wknd_avg_w - dev.rated_power_w * 0.20) / 1000.0
                    est_kwh = max(2.0, excess_kw * 16.0 * 8.0)  # 8 weekend days/month
                    add_rec(
                        title=f"Apply weekend HVAC setback schedule on {dev.name}",
                        category="hvac_schedule",
                        reason=f"HVAC unit averaged {wknd_avg_w/1000.0:.2f} kW on weekends ({(wknd_avg_w/dev.rated_power_w)*100:.0f}% of rated load).",
                        supporting={"weekend_avg_w": round(wknd_avg_w, 1), "rated_w": dev.rated_power_w},
                        priority="high",
                        est_kwh_month=est_kwh,
                        assumptions=f"Estimated 16h/day across 8 weekend days/month reduced to 20% setback load at ${tariff:.2f}/kWh.",
                        building_id=dev.building_id,
                        device_id=d_id,
                    )

        # Peak load shifting for industrial/appliance loads
        peak_w = max(r.active_power_w for r in d_rows)
        if dev.category in {"industrial_meter", "appliance_sensor"} and avg_w > 0 and (peak_w / avg_w) > 1.8:
            shiftable_kw = ((peak_w - avg_w) / 1000.0) * 0.35
            est_kwh = shiftable_kw * 2.0 * 22.0
            add_rec(
                title=f"Shift flexible peak cycles on {dev.name} off-peak",
                category="load_shifting",
                reason=f"Peak-to-average demand ratio is {peak_w/avg_w:.2f}x (peak {peak_w/1000.0:.2f} kW vs avg {avg_w/1000.0:.2f} kW).",
                supporting={"peak_kw": round(peak_w / 1000.0, 2), "avg_kw": round(avg_w / 1000.0, 2)},
                priority="medium",
                est_kwh_month=est_kwh,
                assumptions=f"Estimated shifting 35% of peak excess over 2 peak hours/weekday (22 days/month) at ${tariff:.2f}/kWh.",
                building_id=dev.building_id,
                device_id=d_id,
            )

    # 3. Abnormal devices from open anomalies
    anom_by_dev: dict[int, list[Anomaly]] = {}
    for a in open_anomalies:
        if a.device_id is not None:
            anom_by_dev.setdefault(a.device_id, []).append(a)
    for d_id, a_list in anom_by_dev.items():
        dev = devices.get(d_id)
        if not dev:
            continue
        avg_excess_kw = sum(max(0.0, a.observed_value - a.expected_value) for a in a_list) / len(a_list)
        est_kwh = max(5.0, avg_excess_kw * 3.0 * 20.0)
        add_rec(
            title=f"Inspect recurring anomalies on {dev.device_code} ({dev.name})",
            category="abnormal_device",
            reason=f"{len(a_list)} unresolved anomalies averaging +{avg_excess_kw:.2f} kW above expected baseline.",
            supporting={"open_anomaly_count": len(a_list), "avg_excess_kw": round(avg_excess_kw, 3)},
            priority="critical" if any(a.severity == "critical" for a in a_list) else "high",
            est_kwh_month=est_kwh,
            assumptions=f"Estimated 3 anomalous hours/day over 20 operating days/month resolved after inspection at ${tariff:.2f}/kWh.",
            building_id=dev.building_id,
            device_id=d_id,
        )

    # 4. Building energy intensity comparison (kWh per m2)
    intensities: list[tuple[Building, float, float]] = []
    for b_id, b_rows in by_bld.items():
        bld = buildings.get(b_id)
        if bld and bld.floor_area_sqm and bld.floor_area_sqm > 0:
            tot_kwh = sum(r.energy_kwh for r in b_rows)
            intensities.append((bld, tot_kwh, tot_kwh / bld.floor_area_sqm))
    if len(intensities) >= 2:
        avg_int = sum(x[2] for x in intensities) / len(intensities)
        for bld, tot_kwh, inten in intensities:
            if inten > avg_int * 1.25 and tot_kwh > 0.1:
                est_kwh = max(10.0, (inten - avg_int) * (bld.floor_area_sqm or 1000.0) * 0.5)
                add_rec(
                    title=f"Audit high energy intensity in {bld.name}",
                    category="building_intensity",
                    reason=f"Energy intensity ({inten:.4f} kWh/m2) is {(inten/avg_int)*100 - 100:.1f}% above campus peer mean ({avg_int:.4f} kWh/m2).",
                    supporting={"kwh_per_sqm": round(inten, 5), "peer_mean_kwh_per_sqm": round(avg_int, 5), "floor_area_sqm": bld.floor_area_sqm},
                    priority="high",
                    est_kwh_month=est_kwh,
                    assumptions=f"Estimated 50% closure of intensity gap normalized over {bld.floor_area_sqm:.0f} m2 at ${tariff:.2f}/kWh.",
                    building_id=bld.id,
                )

    db.commit()
    return {"generated": created_count, "tariff_assumed_per_kwh": tariff}
