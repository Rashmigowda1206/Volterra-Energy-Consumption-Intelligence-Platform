from __future__ import annotations

import csv
import io
import os
import time
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    Building,
    Dataset,
    DatasetImportHistory,
    DeviceReading,
    EnergyConsumption,
)


settings = get_settings()

UCI_ZIP_URL = "https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip"
UCI_SOURCE_PAGE = "https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption"
REFIT_SOURCE_PAGE = "https://pureportal.strath.ac.uk/en/datasets/refit-electrical-load-measurements-cleaned/"

SOURCE_CATALOG = {
    "uci_household": {
        "source_name": "UCI Individual Household Electric Power Consumption",
        "source_url": UCI_SOURCE_PAGE,
        "license_info": "CC BY 4.0 (UCI Machine Learning Repository)",
        "attribution": "Georges Hebrail & Alice Berard, EDF R&D, Clamart, France (UCI ML Repository #235).",
        "sampling_interval_desc": "1 minute",
        "default_unit_power": "kW",
    },
    "refit_electrical": {
        "source_name": "REFIT Electrical Load Measurements (Cleaned)",
        "source_url": REFIT_SOURCE_PAGE,
        "license_info": "CC BY 4.0 (University of Strathclyde)",
        "attribution": "Murray, D., Stankovic, L. & Stankovic, V. (2017) An electrical load measurements dataset of United Kingdom households from a two-year longitudinal study. Scientific Data 4, 160122.",
        "sampling_interval_desc": "8 seconds",
        "default_unit_power": "W",
    },
    "custom_csv": {
        "source_name": "User Uploaded CSV Dataset",
        "source_url": "",
        "license_info": "User Provided",
        "attribution": "Uploaded via VOLTERRA Dataset Management",
        "sampling_interval_desc": "Variable",
        "default_unit_power": "kW",
    },
    "custom_excel": {
        "source_name": "User Uploaded Excel Dataset",
        "source_url": "",
        "license_info": "User Provided",
        "attribution": "Uploaded via VOLTERRA Dataset Management",
        "sampling_interval_desc": "Variable",
        "default_unit_power": "kW",
    },
}


def _detect_csv_delimiter(file_path: Path) -> str:
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        sample = f.read(4096)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
        return dialect.delimiter
    except csv.Error:
        if ";" in sample.splitlines()[0] if sample else False:
            return ";"
        return ","


def read_dataset_dataframe(file_path: Path, nrows: Optional[int] = None) -> pd.DataFrame:
    ext = file_path.suffix.lower()
    na_vals = ["?", "NA", "N/A", "null", "NULL", "nan", "NaN", ""]
    if ext in {".xlsx", ".xls"}:
        df = pd.read_excel(file_path, nrows=nrows, na_values=na_vals)
    elif ext == ".zip":
        with zipfile.ZipFile(file_path, "r") as zf:
            candidates = [n for n in zf.namelist() if n.lower().endswith((".txt", ".csv"))]
            if not candidates:
                raise ValueError("ZIP archive does not contain a .csv or .txt data file")
            with zf.open(candidates[0]) as inner:
                raw_bytes = inner.read(8192)
                sample_text = raw_bytes.decode("utf-8", errors="replace")
                delim = ";" if ";" in sample_text.splitlines()[0] else ","
            with zf.open(candidates[0]) as inner:
                df = pd.read_csv(inner, sep=delim, nrows=nrows, na_values=na_vals, low_memory=False)
    else:
        delim = _detect_csv_delimiter(file_path)
        df = pd.read_csv(file_path, sep=delim, nrows=nrows, na_values=na_vals, low_memory=False)

    df.columns = [str(c).strip() for c in df.columns]
    return df


def detect_column_mapping(columns: list[str]) -> dict[str, Any]:
    lower_map = {c.lower(): c for c in columns}

    def pick(candidates: list[str]) -> Optional[str]:
        for cand in candidates:
            if cand in lower_map:
                return lower_map[cand]
        for cand in candidates:
            for lc, orig in lower_map.items():
                if cand in lc:
                    return orig
        return None

    date_col = lower_map.get("date")
    time_col = lower_map.get("time")
    timestamp_col = pick(["timestamp", "recorded_at", "datetime", "date_time", "unix", "time"])
    if date_col and time_col:
        timestamp_col = None

    active_power_col = pick(
        ["global_active_power", "aggregate", "active_power_w", "active_power_kw", "active_power", "power_kw", "power_w", "power", "load"]
    )
    reactive_power_col = pick(["global_reactive_power", "reactive_power_var", "reactive_power"])
    voltage_col = pick(["voltage", "voltage_v", "volts"])
    current_col = pick(["global_intensity", "current_a", "current", "intensity", "amps"])
    energy_kwh_col = pick(["energy_kwh", "consumption_kwh", "kwh"])
    power_factor_col = pick(["power_factor", "pf"])
    frequency_col = pick(["frequency_hz", "frequency", "freq"])
    sub1_col = pick(["sub_metering_1", "appliance1", "kitchen"])
    sub2_col = pick(["sub_metering_2", "appliance2", "laundry"])
    sub3_col = pick(["sub_metering_3", "appliance3", "hvac", "water_heater"])

    # Detect REFIT-style Appliance columns
    appliance_cols = [c for c in columns if c.lower().startswith("appliance") or c.lower().startswith("sub_metering")]

    unit_guess = "kW"
    if active_power_col:
        lc = active_power_col.lower()
        if lc == "aggregate" or lc.endswith("_w") or "watt" in lc:
            unit_guess = "W"

    return {
        "timestamp": timestamp_col,
        "date": date_col,
        "time": time_col,
        "active_power": active_power_col,
        "reactive_power": reactive_power_col,
        "voltage": voltage_col,
        "current": current_col,
        "energy_kwh": energy_kwh_col,
        "power_factor": power_factor_col,
        "frequency_hz": frequency_col,
        "sub_metering_1": sub1_col,
        "sub_metering_2": sub2_col,
        "sub_metering_3": sub3_col,
        "appliance_columns": appliance_cols,
        "detected_unit_power": unit_guess,
    }


def _parse_timestamps(df: pd.DataFrame, mapping: dict[str, Any], date_format: Optional[str] = None) -> pd.Series:
    date_col = mapping.get("date")
    time_col = mapping.get("time")
    ts_col = mapping.get("timestamp")

    if date_col and time_col and date_col in df.columns and time_col in df.columns:
        combined = df[date_col].astype(str).str.strip() + " " + df[time_col].astype(str).str.strip()
        if date_format:
            parsed = pd.to_datetime(combined, format=date_format, errors="coerce", utc=True)
        else:
            parsed = pd.to_datetime(combined, dayfirst=True, errors="coerce", utc=True)
        return parsed

    if ts_col and ts_col in df.columns:
        series = df[ts_col]
        if pd.api.types.is_numeric_dtype(series):
            # Handle Unix timestamps in seconds or milliseconds
            med = float(series.dropna().median()) if not series.dropna().empty else 0.0
            unit = "ms" if med > 1e12 else "s"
            return pd.to_datetime(series, unit=unit, errors="coerce", utc=True)
        if date_format:
            return pd.to_datetime(series, format=date_format, errors="coerce", utc=True)
        return pd.to_datetime(series, errors="coerce", utc=True)

    raise ValueError("Column mapping must include either 'timestamp' or both 'date' and 'time'.")


def preview_dataset(file_path: Path, max_preview_rows: int = 25) -> dict[str, Any]:
    df_sample = read_dataset_dataframe(file_path, nrows=1000)
    columns = list(df_sample.columns)
    detected = detect_column_mapping(columns)

    missing_by_col = {col: int(df_sample[col].isna().sum()) for col in columns}
    dtypes = {col: str(df_sample[col].dtype) for col in columns}
    preview_rows = (
        df_sample.head(max_preview_rows)
        .replace({np.nan: None})
        .to_dict(orient="records")
    )

    return {
        "columns": columns,
        "dtypes": dtypes,
        "sample_rows_inspected": len(df_sample),
        "missing_by_column_in_sample": missing_by_col,
        "recommended_mapping": detected,
        "preview_rows": preview_rows,
    }


def ingest_dataset(
    db: Session,
    dataset: Dataset,
    column_mapping: dict[str, Any],
    unit_power: str = "kW",
    building_id: Optional[int] = None,
    date_format: Optional[str] = None,
    household_or_site_key: Optional[str] = None,
    max_rows: Optional[int] = 50000,
    performed_by: Optional[int] = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    file_path = Path(dataset.file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Uploaded dataset file not found at {file_path}")

    df = read_dataset_dataframe(file_path, nrows=max_rows)
    total_rows = len(df)
    if total_rows == 0:
        raise ValueError("Dataset file contains 0 rows.")

    missing_total = int(df.isna().sum().sum())
    parsed_ts = _parse_timestamps(df, column_mapping, date_format=date_format)
    df = df.copy()
    df["_ts"] = parsed_ts

    # Identify active power or energy column
    p_col = column_mapping.get("active_power")
    e_col = column_mapping.get("energy_kwh")
    if not p_col and not e_col:
        raise ValueError("Column mapping must specify at least 'active_power' or 'energy_kwh'.")

    if p_col and p_col in df.columns:
        df["_power_raw"] = pd.to_numeric(df[p_col], errors="coerce")
    else:
        df["_power_raw"] = np.nan

    if e_col and e_col in df.columns:
        df["_energy_raw"] = pd.to_numeric(df[e_col], errors="coerce")
    else:
        df["_energy_raw"] = np.nan

    # Parse optional electrical parameters
    def num_col(key: str, default: float = np.nan) -> pd.Series:
        cname = column_mapping.get(key)
        if cname and cname in df.columns:
            return pd.to_numeric(df[cname], errors="coerce")
        return pd.Series(default, index=df.index, dtype="float64")

    df["_reactive"] = num_col("reactive_power", 0.0).fillna(0.0)
    df["_voltage"] = num_col("voltage", 230.0)
    df["_current"] = num_col("current", np.nan)
    df["_pf"] = num_col("power_factor", np.nan)
    df["_freq"] = num_col("frequency_hz", 50.0).fillna(50.0)
    df["_sub1"] = num_col("sub_metering_1", np.nan)
    df["_sub2"] = num_col("sub_metering_2", np.nan)
    df["_sub3"] = num_col("sub_metering_3", np.nan)

    # Validation mask
    valid_ts = df["_ts"].notna()
    valid_power = df["_power_raw"].notna() & (df["_power_raw"] >= 0) if p_col else pd.Series(True, index=df.index)
    valid_energy = df["_energy_raw"].notna() & (df["_energy_raw"] >= 0) if (e_col and not p_col) else pd.Series(True, index=df.index)
    valid_voltage = df["_voltage"].isna() | ((df["_voltage"] >= 50.0) & (df["_voltage"] <= 1000.0))
    valid_pf = df["_pf"].isna() | ((df["_pf"] >= 0.0) & (df["_pf"] <= 1.0))

    valid_mask = valid_ts & valid_power & valid_energy & valid_voltage & valid_pf
    invalid_count = int((~valid_mask).sum())

    clean_df = df.loc[valid_mask].sort_values("_ts")
    before_dedup = len(clean_df)
    clean_df = clean_df.drop_duplicates(subset=["_ts"], keep="first")
    duplicate_count = before_dedup - len(clean_df)

    if clean_df.empty:
        dataset.status = "failed"
        dataset.error_message = "No valid rows remained after timestamp parsing and measurement validation."
        db.commit()
        raise ValueError(dataset.error_message)

    # Unit normalization -> canonical Watts and kWh
    multiplier = 1000.0 if unit_power == "kW" else 1.0
    if p_col:
        active_w = clean_df["_power_raw"] * multiplier
    else:
        # Derive instantaneous Watts assuming hourly interval if only kWh given
        active_w = clean_df["_energy_raw"] * 1000.0

    # Sampling interval delta in hours
    ts_diffs_sec = clean_df["_ts"].diff().dt.total_seconds()
    median_dt_sec = float(ts_diffs_sec.dropna().median()) if not ts_diffs_sec.dropna().empty else 60.0
    median_dt_sec = max(1.0, min(median_dt_sec, 3600.0))
    dt_hours_series = (ts_diffs_sec.fillna(median_dt_sec).clip(lower=1.0, upper=3600.0)) / 3600.0

    if e_col and clean_df["_energy_raw"].notna().all():
        energy_kwh = clean_df["_energy_raw"]
    else:
        energy_kwh = (active_w / 1000.0) * dt_hours_series

    voltage_v = clean_df["_voltage"].fillna(230.0)
    current_a = clean_df["_current"]
    # Derive current if missing: I = P / (V * PF)
    estimated_current = active_w / (voltage_v * 0.95).replace(0, 230.0)
    current_a = current_a.fillna(estimated_current).clip(lower=0.0)

    # Reactive power in var (UCI Global_reactive_power is in kVAR -> *1000 if unit_power == kW)
    reactive_var = clean_df["_reactive"] * (1000.0 if unit_power == "kW" else 1.0)
    apparent_va = np.sqrt(np.square(active_w) + np.square(reactive_var))
    derived_pf = np.where(apparent_va > 1.0, np.clip(active_w / apparent_va, 0.1, 1.0), 0.95)
    pf = clean_df["_pf"].fillna(pd.Series(derived_pf, index=clean_df.index)).clip(0.0, 1.0)

    site_key = (household_or_site_key or dataset.household_or_site_key or dataset.name).strip()

    # Clear prior rows if re-ingesting same dataset_id so re-runs are idempotent
    db.execute(delete(DeviceReading).where(DeviceReading.dataset_id == dataset.id))
    db.execute(delete(EnergyConsumption).where(EnergyConsumption.dataset_id == dataset.id))
    db.flush()

    source_via = (
        "uci_import"
        if dataset.source_type == "uci_household"
        else ("refit_import" if dataset.source_type == "refit_electrical" else "csv_import")
    )

    readings_batch = []
    ts_list = [pd.Timestamp(t).to_pydatetime() for t in clean_df["_ts"]]
    for idx in range(len(clean_df)):
        row_ts = ts_list[idx]
        s1 = clean_df["_sub1"].iloc[idx]
        s2 = clean_df["_sub2"].iloc[idx]
        s3 = clean_df["_sub3"].iloc[idx]
        readings_batch.append(
            {
                "recorded_at": row_ts,
                "device_id": None,
                "building_id": building_id,
                "dataset_id": dataset.id,
                "origin_type": "HISTORICAL",
                "voltage_v": round(float(voltage_v.iloc[idx]), 2),
                "current_a": round(float(current_a.iloc[idx]), 3),
                "active_power_w": round(float(active_w.iloc[idx]), 2),
                "reactive_power_var": round(float(reactive_var.iloc[idx]), 2),
                "apparent_power_va": round(float(apparent_va.iloc[idx]), 2),
                "energy_kwh": round(float(energy_kwh.iloc[idx]), 6),
                "power_factor": round(float(pf.iloc[idx]), 4),
                "frequency_hz": round(float(clean_df["_freq"].iloc[idx]), 2),
                "sub_metering_1_wh": None if pd.isna(s1) else float(s1),
                "sub_metering_2_wh": None if pd.isna(s2) else float(s2),
                "sub_metering_3_wh": None if pd.isna(s3) else float(s3),
                "appliance_name": None,
                "household_or_site_key": site_key,
                "quality_flag": "valid",
                "ingested_via": source_via,
            }
        )

    # Bulk insert in chunks
    chunk_size = 2000
    for start in range(0, len(readings_batch), chunk_size):
        db.bulk_insert_mappings(DeviceReading, readings_batch[start : start + chunk_size])

    # Aggregate into hourly EnergyConsumption buckets for fast analytics & forecasting
    agg_df = pd.DataFrame(
        {
            "ts": clean_df["_ts"],
            "kwh": energy_kwh.values,
            "kw": (active_w / 1000.0).values,
            "v": voltage_v.values,
            "pf": pf.values,
        }
    )
    agg_df["hour_start"] = agg_df["ts"].dt.floor("h")
    hourly = agg_df.groupby("hour_start", as_index=False).agg(
        total_kwh=("kwh", "sum"),
        avg_power_kw=("kw", "mean"),
        peak_power_kw=("kw", "max"),
        min_power_kw=("kw", "min"),
        avg_voltage_v=("v", "mean"),
        avg_power_factor=("pf", "mean"),
        sample_count=("kwh", "count"),
    )

    consumption_batch = []
    for _, hrow in hourly.iterrows():
        p_start = pd.Timestamp(hrow["hour_start"]).to_pydatetime()
        p_end = p_start + timedelta(hours=1)
        consumption_batch.append(
            {
                "period_start": p_start,
                "period_end": p_end,
                "granularity": "hourly",
                "origin_type": "HISTORICAL",
                "dataset_id": dataset.id,
                "building_id": building_id,
                "device_id": None,
                "household_or_site_key": site_key,
                "device_category": "aggregate",
                "total_kwh": round(float(hrow["total_kwh"]), 5),
                "avg_power_kw": round(float(hrow["avg_power_kw"]), 4),
                "peak_power_kw": round(float(hrow["peak_power_kw"]), 4),
                "min_power_kw": round(float(hrow["min_power_kw"]), 4),
                "avg_voltage_v": round(float(hrow["avg_voltage_v"]), 2),
                "avg_power_factor": round(float(hrow["avg_power_factor"]), 4),
                "sample_count": int(hrow["sample_count"]),
            }
        )
    if consumption_batch:
        db.bulk_insert_mappings(EnergyConsumption, consumption_batch)

    # Also capture REFIT-style Appliance* hourly breakdown rows while preserving source identity
    extra_app_cols = [
        c for c in clean_df.columns
        if c.lower().startswith("appliance") and pd.api.types.is_numeric_dtype(pd.to_numeric(clean_df[c], errors="coerce"))
    ]
    if extra_app_cols:
        app_batches = []
        app_ts = clean_df["_ts"].dt.floor("h")
        for app_col in extra_app_cols:
            vals_w = pd.to_numeric(clean_df[app_col], errors="coerce").fillna(0.0).clip(lower=0.0)
            app_kwh = (vals_w / 1000.0) * dt_hours_series
            app_df = pd.DataFrame({"hour_start": app_ts, "kwh": app_kwh, "kw": vals_w / 1000.0})
            for _, arow in app_df.groupby("hour_start", as_index=False).agg(
                total_kwh=("kwh", "sum"), avg_kw=("kw", "mean"), peak_kw=("kw", "max"), min_kw=("kw", "min"), cnt=("kwh", "count")
            ).iterrows():
                p_start = pd.Timestamp(arow["hour_start"]).to_pydatetime()
                app_batches.append(
                    {
                        "period_start": p_start,
                        "period_end": p_start + timedelta(hours=1),
                        "granularity": "hourly",
                        "origin_type": "HISTORICAL",
                        "dataset_id": dataset.id,
                        "building_id": building_id,
                        "device_id": None,
                        "household_or_site_key": site_key,
                        "device_category": f"appliance:{app_col}",
                        "total_kwh": round(float(arow["total_kwh"]), 5),
                        "avg_power_kw": round(float(arow["avg_kw"]), 4),
                        "peak_power_kw": round(float(arow["peak_kw"]), 4),
                        "min_power_kw": round(float(arow["min_kw"]), 4),
                        "avg_voltage_v": 230.0,
                        "avg_power_factor": 0.95,
                        "sample_count": int(arow["cnt"]),
                    }
                )
        if app_batches:
            db.bulk_insert_mappings(EnergyConsumption, app_batches)

    dataset.row_count = total_rows
    dataset.valid_row_count = len(clean_df)
    dataset.missing_value_count = missing_total
    dataset.duplicate_count = duplicate_count
    dataset.invalid_row_count = invalid_count
    dataset.column_mapping_json = column_mapping
    dataset.household_or_site_key = site_key
    dataset.date_range_start = ts_list[0]
    dataset.date_range_end = ts_list[-1]
    dataset.sampling_interval_desc = f"{int(round(median_dt_sec))}s"
    dataset.status = "ingested"
    dataset.error_message = None

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    db.add(
        DatasetImportHistory(
            dataset_id=dataset.id,
            action="ingest",
            status="success",
            rows_processed=total_rows,
            rows_inserted=len(clean_df),
            rows_skipped=invalid_count + duplicate_count,
            duration_ms=elapsed_ms,
            details_json={
                "hourly_buckets_created": len(consumption_batch),
                "unit_power": unit_power,
                "median_interval_sec": median_dt_sec,
                "household_or_site_key": site_key,
            },
            performed_by=performed_by,
        )
    )
    db.commit()
    db.refresh(dataset)

    return {
        "dataset_id": dataset.id,
        "status": dataset.status,
        "rows_processed": total_rows,
        "rows_inserted": len(clean_df),
        "missing_values": missing_total,
        "duplicates_removed": duplicate_count,
        "invalid_rows_rejected": invalid_count,
        "hourly_buckets_created": len(consumption_batch),
        "date_range_start": dataset.date_range_start.isoformat() if dataset.date_range_start else None,
        "date_range_end": dataset.date_range_end.isoformat() if dataset.date_range_end else None,
        "duration_ms": elapsed_ms,
    }


def download_and_ingest_uci_dataset(
    db: Session,
    max_rows: int = 20000,
    building_id: Optional[int] = None,
    performed_by: Optional[int] = None,
) -> dict[str, Any]:
    """Download the authentic UCI Household Electric Power Consumption dataset and ingest a bounded window."""
    settings.ensure_directories()
    zip_target = settings.UPLOAD_DIR / "uci_household_power_consumption.zip"

    if not zip_target.exists():
        try:
            req = urllib.request.Request(
                UCI_ZIP_URL,
                headers={"User-Agent": "VOLTERRA-EnergyIntelligence/1.0"},
            )
            with urllib.request.urlopen(req, timeout=45) as resp, open(zip_target, "wb") as out:
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
        except Exception as exc:
            raise RuntimeError(
                f"Automatic download from UCI archive failed ({exc}). "
                "Please download the dataset manually from UCI and upload via CSV/ZIP upload."
            ) from exc

    meta = SOURCE_CATALOG["uci_household"]
    dataset = Dataset(
        name="UCI Household Electric Power Consumption (Authenticated Import)",
        source_type="uci_household",
        source_name=meta["source_name"],
        source_url=meta["source_url"],
        license_info=meta["license_info"],
        attribution=meta["attribution"],
        origin_type="HISTORICAL",
        sampling_interval_desc=meta["sampling_interval_desc"],
        household_or_site_key="UCI_Sceaux_Household_1",
        file_name=zip_target.name,
        file_path=str(zip_target),
        status="uploaded",
        uploaded_by=performed_by,
    )
    db.add(dataset)
    db.flush()

    mapping = {
        "date": "Date",
        "time": "Time",
        "active_power": "Global_active_power",
        "reactive_power": "Global_reactive_power",
        "voltage": "Voltage",
        "current": "Global_intensity",
        "sub_metering_1": "Sub_metering_1",
        "sub_metering_2": "Sub_metering_2",
        "sub_metering_3": "Sub_metering_3",
    }

    if building_id is None:
        res_bld = db.execute(select(Building).where(Building.code == "BLD-HELIOS")).scalar_one_or_none()
        building_id = res_bld.id if res_bld else None

    result = ingest_dataset(
        db=db,
        dataset=dataset,
        column_mapping=mapping,
        unit_power="kW",
        building_id=building_id,
        household_or_site_key="UCI_Sceaux_Household_1",
        max_rows=max_rows,
        performed_by=performed_by,
    )
    return result
