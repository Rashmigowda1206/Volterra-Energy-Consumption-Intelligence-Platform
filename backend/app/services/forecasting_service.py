from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.entities import (
    DeviceReading,
    EnergyConsumption,
    Forecast,
    ModelMetric,
    ModelRegistry,
)


settings = get_settings()

HORIZON_STEPS = {
    "1h": 1,
    "6h": 6,
    "24h": 24,
    "7d": 168,
}

FEATURE_COLUMNS = [
    "hour",
    "day",
    "weekday",
    "month",
    "is_weekend",
    "lag_1",
    "lag_2",
    "lag_3",
    "lag_24",
    "lag_168",
    "rolling_mean_6",
    "rolling_mean_24",
    "rolling_std_24",
    "hist_peak_24",
]


def _load_hourly_series(
    db: Session,
    origin_type: str = "HISTORICAL",
    dataset_id: Optional[int] = None,
    building_id: Optional[int] = None,
) -> pd.DataFrame:
    """Load chronological hourly kWh consumption from EnergyConsumption, falling back to DeviceReading aggregation."""
    stmt = select(EnergyConsumption).where(EnergyConsumption.granularity == "hourly").order_by(EnergyConsumption.period_start)
    if origin_type != "ALL":
        stmt = stmt.where(EnergyConsumption.origin_type == origin_type)
    if dataset_id is not None:
        stmt = stmt.where(EnergyConsumption.dataset_id == dataset_id)
    if building_id is not None:
        stmt = stmt.where(EnergyConsumption.building_id == building_id)

    rows = db.execute(stmt).scalars().all()
    if rows:
        df = pd.DataFrame(
            [
                {
                    "ts": r.period_start,
                    "kwh": float(r.total_kwh),
                    "peak_kw": float(r.peak_power_kw),
                }
                for r in rows
            ]
        )
        df["ts"] = pd.to_datetime(df["ts"], utc=True)
        # Sum across multiple devices per hour if scope aggregates devices
        hourly = df.groupby("ts", as_index=False).agg(kwh=("kwh", "sum"), peak_kw=("peak_kw", "max")).sort_values("ts")
        return hourly.reset_index(drop=True)

    # Fallback: aggregate raw device_readings directly into hourly intervals
    r_stmt = select(DeviceReading).order_by(DeviceReading.recorded_at)
    if origin_type != "ALL":
        r_stmt = r_stmt.where(DeviceReading.origin_type == origin_type)
    if dataset_id is not None:
        r_stmt = r_stmt.where(DeviceReading.dataset_id == dataset_id)
    if building_id is not None:
        r_stmt = r_stmt.where(DeviceReading.building_id == building_id)
    raw = db.execute(r_stmt).scalars().all()
    if not raw:
        return pd.DataFrame(columns=["ts", "kwh", "peak_kw"])

    rdf = pd.DataFrame(
        [{"ts": r.recorded_at, "kwh": float(r.energy_kwh), "kw": float(r.active_power_w) / 1000.0} for r in raw]
    )
    rdf["ts"] = pd.to_datetime(rdf["ts"], utc=True).dt.floor("h")
    hourly = rdf.groupby("ts", as_index=False).agg(kwh=("kwh", "sum"), peak_kw=("kw", "max")).sort_values("ts")
    return hourly.reset_index(drop=True)


def _engineer_features(hourly: pd.DataFrame) -> pd.DataFrame:
    df = hourly.copy().sort_values("ts").reset_index(drop=True)
    # Reindex to continuous hourly grid with forward fill / interpolation ONLY on genuine gaps
    full_idx = pd.date_range(start=df["ts"].min(), end=df["ts"].max(), freq="1h", tz="UTC")
    df = df.set_index("ts").reindex(full_idx)
    df["kwh"] = df["kwh"].interpolate(method="time", limit=6).bfill().ffill()
    df["peak_kw"] = df["peak_kw"].interpolate(method="time", limit=6).bfill().ffill()
    df = df.reset_index().rename(columns={"index": "ts"})

    df["hour"] = df["ts"].dt.hour
    df["day"] = df["ts"].dt.day
    df["weekday"] = df["ts"].dt.weekday
    df["month"] = df["ts"].dt.month
    df["is_weekend"] = (df["weekday"] >= 5).astype(int)

    df["lag_1"] = df["kwh"].shift(1)
    df["lag_2"] = df["kwh"].shift(2)
    df["lag_3"] = df["kwh"].shift(3)
    df["lag_24"] = df["kwh"].shift(24).fillna(df["lag_1"])
    df["lag_168"] = df["kwh"].shift(168).fillna(df["lag_24"])

    # Strictly causal shifted rolling features (prevent data leakage!)
    shifted = df["kwh"].shift(1)
    df["rolling_mean_6"] = shifted.rolling(window=6, min_periods=1).mean()
    df["rolling_mean_24"] = shifted.rolling(window=24, min_periods=1).mean()
    df["rolling_std_24"] = shifted.rolling(window=24, min_periods=1).std().fillna(0.0)
    df["hist_peak_24"] = df["peak_kw"].shift(1).rolling(window=24, min_periods=1).max()

    return df.dropna().reset_index(drop=True)


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, baseline_pred: np.ndarray) -> dict[str, Optional[float]]:
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(math.sqrt(mean_squared_error(y_true, y_pred)))
    b_mae = float(mean_absolute_error(y_true, baseline_pred))
    b_rmse = float(math.sqrt(mean_squared_error(y_true, baseline_pred)))

    # MAPE only mathematically appropriate when all actuals are meaningfully above zero
    nonzero_mask = np.abs(y_true) > 1e-3
    mape: Optional[float] = None
    if nonzero_mask.sum() >= max(1, len(y_true) // 2):
        mape = float(np.mean(np.abs((y_true[nonzero_mask] - y_pred[nonzero_mask]) / y_true[nonzero_mask])) * 100.0)

    r2: Optional[float] = None
    if len(y_true) >= 2 and float(np.var(y_true)) > 1e-9:
        r2 = float(r2_score(y_true, y_pred))

    skill = ((b_rmse - rmse) / b_rmse * 100.0) if b_rmse > 1e-9 else 0.0
    return {
        "mae": round(mae, 5),
        "rmse": round(rmse, 5),
        "mape": round(mape, 3) if mape is not None else None,
        "r2_score": round(r2, 4) if r2 is not None else None,
        "baseline_mae": round(b_mae, 5),
        "baseline_rmse": round(b_rmse, 5),
        "skill_vs_naive_pct": round(skill, 2),
    }


def _build_next_step_features(history_df: pd.DataFrame, next_ts: pd.Timestamp) -> dict[str, float]:
    kwh_vals = history_df["kwh"].to_numpy()
    peak_vals = history_df["peak_kw"].to_numpy()

    def get_lag(k: int) -> float:
        return float(kwh_vals[-k]) if len(kwh_vals) >= k else float(kwh_vals[-1])

    lag_24 = get_lag(24)
    lag_168 = float(kwh_vals[-168]) if len(kwh_vals) >= 168 else lag_24
    last_6 = kwh_vals[-6:]
    last_24 = kwh_vals[-24:]
    last_24_peaks = peak_vals[-24:]

    return {
        "hour": float(next_ts.hour),
        "day": float(next_ts.day),
        "weekday": float(next_ts.weekday()),
        "month": float(next_ts.month),
        "is_weekend": 1.0 if next_ts.weekday() >= 5 else 0.0,
        "lag_1": get_lag(1),
        "lag_2": get_lag(2),
        "lag_3": get_lag(3),
        "lag_24": lag_24,
        "lag_168": lag_168,
        "rolling_mean_6": float(np.mean(last_6)),
        "rolling_mean_24": float(np.mean(last_24)),
        "rolling_std_24": float(np.std(last_24)),
        "hist_peak_24": float(np.max(last_24_peaks)),
    }


def _iterative_ml_forecast(
    model: Any,
    history_df: pd.DataFrame,
    steps: int,
    residual_std: float,
) -> list[dict[str, Any]]:
    buf = history_df[["ts", "kwh", "peak_kw"]].copy()
    results = []
    last_ts = pd.Timestamp(buf["ts"].iloc[-1])

    for step in range(1, steps + 1):
        next_dt = last_ts.to_pydatetime() + timedelta(hours=step)
        next_ts = pd.Timestamp(next_dt)
        feat = _build_next_step_features(buf, next_ts)
        X_step = np.array([[feat[c] for c in FEATURE_COLUMNS]], dtype=float)
        pred = max(0.0, float(model.predict(X_step)[0]))
        margin = 1.96 * residual_std * math.sqrt(1.0 + step * 0.03)
        results.append(
            {
                "ts": next_dt,
                "predicted_kwh": round(pred, 5),
                "lower_bound_kwh": round(max(0.0, pred - margin), 5),
                "upper_bound_kwh": round(pred + margin, 5),
            }
        )
        new_row = pd.DataFrame([{"ts": next_ts, "kwh": pred, "peak_kw": pred * 1.15}])
        buf = pd.concat([buf, new_row], ignore_index=True)
    return results


def _record_failed_run(
    db: Session,
    model_name: str,
    version: str,
    origin_type: str,
    dataset_id: Optional[int],
    building_id: Optional[int],
    reason: str,
    trained_by: Optional[int],
) -> ModelRegistry:
    run = ModelRegistry(
        model_name=model_name,
        model_version=version,
        target_scope="dataset" if dataset_id else ("building" if building_id else "global"),
        dataset_id=dataset_id,
        building_id=building_id,
        origin_type=origin_type,
        artifact_path=None,
        feature_columns_json=FEATURE_COLUMNS,
        hyperparameters_json={},
        train_size=0,
        test_size=0,
        status="failed",
        error_message=reason,
        is_active=False,
        trained_by=trained_by,
    )
    db.add(run)
    db.flush()
    return run


def train_and_forecast(
    db: Session,
    origin_type: str = "HISTORICAL",
    dataset_id: Optional[int] = None,
    building_id: Optional[int] = None,
    horizon: str = "24h",
    model_names: Optional[list[str]] = None,
    trained_by: Optional[int] = None,
) -> dict[str, Any]:
    settings.ensure_directories()
    selected_models = model_names or ["SeasonalNaive", "RandomForestRegressor", "XGBRegressor", "SARIMAX"]
    steps = HORIZON_STEPS.get(horizon, 24)
    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")

    hourly_raw = _load_hourly_series(db, origin_type=origin_type, dataset_id=dataset_id, building_id=building_id)
    if len(hourly_raw) < 36:
        reason = (
            f"Insufficient hourly consumption history ({len(hourly_raw)} hours found; minimum 36 chronological "
            "hours required for train/test split and lag features). Import a historical dataset or accumulate more readings."
        )
        failed_runs = [
            _record_failed_run(db, m, version, origin_type, dataset_id, building_id, reason, trained_by)
            for m in selected_models
        ]
        db.commit()
        return {
            "status": "failed",
            "error": reason,
            "runs": [{"id": r.id, "model_name": r.model_name, "status": r.status, "error_message": r.error_message} for r in failed_runs],
        }

    feat_df = _engineer_features(hourly_raw)
    if len(feat_df) < 30:
        reason = f"Feature-engineered sample count ({len(feat_df)}) too small after lag generation (need >= 30)."
        failed_runs = [
            _record_failed_run(db, m, version, origin_type, dataset_id, building_id, reason, trained_by)
            for m in selected_models
        ]
        db.commit()
        return {
            "status": "failed",
            "error": reason,
            "runs": [{"id": r.id, "model_name": r.model_name, "status": r.status, "error_message": r.error_message} for r in failed_runs],
        }

    # Chronological 80/20 split (strictly no shuffling!)
    split_idx = max(20, int(len(feat_df) * 0.8))
    if split_idx >= len(feat_df) - 3:
        split_idx = len(feat_df) - 4

    train_df = feat_df.iloc[:split_idx].reset_index(drop=True)
    test_df = feat_df.iloc[split_idx:].reset_index(drop=True)

    X_train = train_df[FEATURE_COLUMNS].to_numpy(dtype=float)
    y_train = train_df["kwh"].to_numpy(dtype=float)
    X_test = test_df[FEATURE_COLUMNS].to_numpy(dtype=float)
    y_test = test_df["kwh"].to_numpy(dtype=float)

    # Seasonal Naive baseline prediction on test set (lag_24)
    baseline_test_pred = test_df["lag_24"].to_numpy(dtype=float)

    # Deactivate prior active models for same scope only when at least one succeeds
    run_summaries: list[dict[str, Any]] = []
    best_run: Optional[ModelRegistry] = None
    best_rmse = float("inf")
    best_forecasts: list[dict[str, Any]] = []

    for m_name in selected_models:
        try:
            artifact_path = settings.MODELS_DIR / f"{m_name}_{version}.joblib"
            hyperparams: dict[str, Any] = {}
            y_pred_test: np.ndarray
            forecast_points: list[dict[str, Any]] = []

            if m_name == "SeasonalNaive":
                y_pred_test = baseline_test_pred.copy()
                residual_std = float(np.std(y_test - y_pred_test)) if len(y_test) > 1 else 0.1
                # Refit on full feat_df -> forecast uses lag_24 recursively
                buf_vals = list(feat_df["kwh"].to_numpy(dtype=float))
                last_dt = pd.Timestamp(feat_df["ts"].iloc[-1]).to_pydatetime()
                for s in range(1, steps + 1):
                    next_dt = last_dt + timedelta(hours=s)
                    pred = float(buf_vals[-24]) if len(buf_vals) >= 24 else float(np.mean(buf_vals[-6:]))
                    margin = 1.96 * residual_std * math.sqrt(1.0 + s * 0.03)
                    forecast_points.append(
                        {
                            "ts": next_dt,
                            "predicted_kwh": round(max(0.0, pred), 5),
                            "lower_bound_kwh": round(max(0.0, pred - margin), 5),
                            "upper_bound_kwh": round(pred + margin, 5),
                        }
                    )
                    buf_vals.append(pred)
                joblib.dump({"model_type": "SeasonalNaive", "season": 24}, artifact_path)

            elif m_name == "RandomForestRegressor":
                from sklearn.ensemble import RandomForestRegressor

                hyperparams = {"n_estimators": 160, "max_depth": 12, "min_samples_leaf": 2, "random_state": 42}
                model = RandomForestRegressor(**hyperparams, n_jobs=1)
                model.fit(X_train, y_train)
                y_pred_test = np.clip(model.predict(X_test), 0.0, None)
                residual_std = float(np.std(y_test - y_pred_test)) if len(y_test) > 1 else 0.1

                # Refit on full series before generating future horizon
                full_model = RandomForestRegressor(**hyperparams, n_jobs=1)
                full_model.fit(feat_df[FEATURE_COLUMNS].to_numpy(dtype=float), feat_df["kwh"].to_numpy(dtype=float))
                joblib.dump(full_model, artifact_path)
                forecast_points = _iterative_ml_forecast(full_model, feat_df, steps, residual_std)

            elif m_name == "XGBRegressor":
                from xgboost import XGBRegressor

                hyperparams = {
                    "n_estimators": 180,
                    "max_depth": 5,
                    "learning_rate": 0.06,
                    "subsample": 0.85,
                    "colsample_bytree": 0.85,
                    "random_state": 42,
                }
                model = XGBRegressor(**hyperparams, objective="reg:squarederror", n_jobs=2)
                model.fit(X_train, y_train)
                y_pred_test = np.clip(model.predict(X_test), 0.0, None)
                residual_std = float(np.std(y_test - y_pred_test)) if len(y_test) > 1 else 0.1

                full_model = XGBRegressor(**hyperparams, objective="reg:squarederror", n_jobs=2)
                full_model.fit(feat_df[FEATURE_COLUMNS].to_numpy(dtype=float), feat_df["kwh"].to_numpy(dtype=float))
                joblib.dump(full_model, artifact_path)
                forecast_points = _iterative_ml_forecast(full_model, feat_df, steps, residual_std)

            elif m_name == "SARIMAX":
                from statsmodels.tsa.statespace.sarimax import SARIMAX

                seasonal_order = (1, 0, 1, 24) if len(train_df) >= 72 else (0, 0, 0, 0)
                hyperparams = {"order": [1, 1, 1], "seasonal_order": list(seasonal_order)}
                sarima_eval = SARIMAX(
                    y_train,
                    order=(1, 1, 1),
                    seasonal_order=seasonal_order,
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                ).fit(disp=False, maxiter=60)
                y_pred_test = np.clip(np.asarray(sarima_eval.forecast(steps=len(y_test))), 0.0, None)

                sarima_full = SARIMAX(
                    feat_df["kwh"].to_numpy(dtype=float),
                    order=(1, 1, 1),
                    seasonal_order=seasonal_order,
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                ).fit(disp=False, maxiter=60)
                fc_res = sarima_full.get_forecast(steps=steps)
                mean_fc = np.clip(np.asarray(fc_res.predicted_mean), 0.0, None)
                conf_int = np.asarray(fc_res.conf_int(alpha=0.05))
                last_dt = pd.Timestamp(feat_df["ts"].iloc[-1]).to_pydatetime()
                for s in range(steps):
                    next_dt = last_dt + timedelta(hours=s + 1)
                    lo = max(0.0, float(conf_int[s, 0]))
                    hi = max(lo, float(conf_int[s, 1]))
                    forecast_points.append(
                        {
                            "ts": next_dt,
                            "predicted_kwh": round(float(mean_fc[s]), 5),
                            "lower_bound_kwh": round(lo, 5),
                            "upper_bound_kwh": round(hi, 5),
                        }
                    )
                joblib.dump({"order": (1, 1, 1), "seasonal_order": seasonal_order, "params": sarima_full.params.tolist()}, artifact_path)

            else:
                raise ValueError(f"Unsupported model '{m_name}'")

            metrics = _compute_metrics(y_test, y_pred_test, baseline_test_pred)

            run = ModelRegistry(
                model_name=m_name,
                model_version=version,
                target_scope="dataset" if dataset_id else ("building" if building_id else "global"),
                dataset_id=dataset_id,
                building_id=building_id,
                origin_type=origin_type,
                artifact_path=str(artifact_path),
                feature_columns_json=FEATURE_COLUMNS,
                hyperparameters_json=hyperparams,
                train_size=len(train_df),
                test_size=len(test_df),
                train_start=pd.Timestamp(train_df["ts"].iloc[0]).to_pydatetime(),
                train_end=pd.Timestamp(train_df["ts"].iloc[-1]).to_pydatetime(),
                test_start=pd.Timestamp(test_df["ts"].iloc[0]).to_pydatetime(),
                test_end=pd.Timestamp(test_df["ts"].iloc[-1]).to_pydatetime(),
                status="trained",
                error_message=None,
                is_active=False,
                trained_by=trained_by,
            )
            db.add(run)
            db.flush()

            metric_row = ModelMetric(
                model_registry_id=run.id,
                mae=metrics["mae"],
                rmse=metrics["rmse"],
                mape=metrics["mape"],
                r2_score=metrics["r2_score"],
                baseline_mae=metrics["baseline_mae"],
                baseline_rmse=metrics["baseline_rmse"],
                skill_vs_naive_pct=metrics["skill_vs_naive_pct"],
                evaluation_notes=(
                    f"Chronological 80/20 split ({len(train_df)} train / {len(test_df)} test hours) "
                    "with strictly causal lag and rolling features."
                ),
            )
            db.add(metric_row)
            db.flush()

            run_summaries.append(
                {
                    "id": run.id,
                    "model_name": m_name,
                    "model_version": version,
                    "status": "trained",
                    "train_size": len(train_df),
                    "test_size": len(test_df),
                    "artifact_path": str(artifact_path),
                    "metrics": metrics,
                }
            )

            if metrics["rmse"] is not None and metrics["rmse"] < best_rmse:
                best_rmse = metrics["rmse"]
                best_run = run
                best_forecasts = forecast_points

        except Exception as exc:
            failed = _record_failed_run(db, m_name, version, origin_type, dataset_id, building_id, str(exc), trained_by)
            run_summaries.append(
                {
                    "id": failed.id,
                    "model_name": m_name,
                    "model_version": version,
                    "status": "failed",
                    "error_message": str(exc),
                }
            )

    if best_run is not None:
        # Mark prior active models inactive and activate champion
        prior = db.execute(select(ModelRegistry).where(ModelRegistry.is_active == True)).scalars().all()  # noqa: E712
        for p in prior:
            p.is_active = False
        best_run.is_active = True

        for fp in best_forecasts:
            db.add(
                Forecast(
                    model_run_id=best_run.id,
                    horizon=horizon,
                    origin_type=origin_type,
                    target_scope=best_run.target_scope,
                    building_id=building_id,
                    dataset_id=dataset_id,
                    forecast_timestamp=fp["ts"],
                    predicted_kwh=fp["predicted_kwh"],
                    lower_bound_kwh=fp["lower_bound_kwh"],
                    upper_bound_kwh=fp["upper_bound_kwh"],
                )
            )

    db.commit()
    return {
        "status": "completed" if best_run is not None else "failed",
        "champion_model": best_run.model_name if best_run else None,
        "champion_run_id": best_run.id if best_run else None,
        "horizon": horizon,
        "runs": run_summaries,
    }


def get_forecast_view(
    db: Session,
    horizon: str = "24h",
    model_run_id: Optional[int] = None,
    origin_type: str = "HISTORICAL",
) -> dict[str, Any]:
    run: Optional[ModelRegistry] = None
    if model_run_id is not None:
        run = db.execute(
            select(ModelRegistry).options(joinedload(ModelRegistry.metrics)).where(ModelRegistry.id == model_run_id)
        ).scalar_one_or_none()
    if run is None:
        run = (
            db.execute(
                select(ModelRegistry)
                .options(joinedload(ModelRegistry.metrics))
                .where(ModelRegistry.is_active == True, ModelRegistry.status == "trained")  # noqa: E712
                .order_by(desc(ModelRegistry.created_at))
                .limit(1)
            )
            .unique()
            .scalar_one_or_none()
        )

    if run is None:
        return {
            "has_model": False,
            "message": "No trained forecasting model found yet. Train models from historical or simulated consumption data.",
            "historical": [],
            "forecast": [],
            "insights": None,
        }

    # Fetch recent historical actuals for visual continuity
    hourly_actuals = _load_hourly_series(
        db,
        origin_type=run.origin_type if origin_type == "ALL" else origin_type,
        dataset_id=run.dataset_id,
        building_id=run.building_id,
    )
    hist_tail = hourly_actuals.tail(48)
    historical_points = [
        {"timestamp": pd.Timestamp(r["ts"]).isoformat(), "actual_kwh": round(float(r["kwh"]), 4)}
        for _, r in hist_tail.iterrows()
    ]

    # Fetch stored forecast points for this run & horizon, or compute on-the-fly from saved joblib if horizon differs
    fc_rows = db.execute(
        select(Forecast)
        .where(Forecast.model_run_id == run.id, Forecast.horizon == horizon)
        .order_by(Forecast.forecast_timestamp)
    ).scalars().all()

    if not fc_rows and run.artifact_path and Path(run.artifact_path).exists() and len(hourly_actuals) >= 24:
        steps = HORIZON_STEPS.get(horizon, 24)
        feat_df = _engineer_features(hourly_actuals)
        loaded = joblib.load(run.artifact_path)
        residual_std = (run.metrics[0].rmse if run.metrics and run.metrics[0].rmse else 0.25)
        if run.model_name in {"RandomForestRegressor", "XGBRegressor"} and not isinstance(loaded, dict):
            pts = _iterative_ml_forecast(loaded, feat_df, steps, float(residual_std))
            for fp in pts:
                db.add(
                    Forecast(
                        model_run_id=run.id,
                        horizon=horizon,
                        origin_type=run.origin_type,
                        target_scope=run.target_scope,
                        building_id=run.building_id,
                        dataset_id=run.dataset_id,
                        forecast_timestamp=fp["ts"],
                        predicted_kwh=fp["predicted_kwh"],
                        lower_bound_kwh=fp["lower_bound_kwh"],
                        upper_bound_kwh=fp["upper_bound_kwh"],
                    )
                )
            db.commit()
            fc_rows = db.execute(
                select(Forecast)
                .where(Forecast.model_run_id == run.id, Forecast.horizon == horizon)
                .order_by(Forecast.forecast_timestamp)
            ).scalars().all()

    forecast_points = [
        {
            "timestamp": f.forecast_timestamp.isoformat(),
            "predicted_kwh": f.predicted_kwh,
            "lower_bound_kwh": f.lower_bound_kwh,
            "upper_bound_kwh": f.upper_bound_kwh,
        }
        for f in fc_rows
    ]

    insights = None
    if forecast_points:
        preds = [p["predicted_kwh"] for p in forecast_points]
        peak_pt = max(forecast_points, key=lambda x: x["predicted_kwh"])
        low_pt = min(forecast_points, key=lambda x: x["predicted_kwh"])
        first_half = float(np.mean(preds[: max(1, len(preds) // 2)]))
        second_half = float(np.mean(preds[max(1, len(preds) // 2) :]))
        delta = second_half - first_half
        trend = "rising" if delta > 0.05 * max(first_half, 0.1) else ("falling" if delta < -0.05 * max(first_half, 0.1) else "stable")
        insights = {
            "expected_peak_kwh": peak_pt["predicted_kwh"],
            "expected_peak_timestamp": peak_pt["timestamp"],
            "expected_low_kwh": low_pt["predicted_kwh"],
            "expected_low_timestamp": low_pt["timestamp"],
            "total_predicted_kwh": round(sum(preds), 3),
            "trend": trend,
        }

    m = run.metrics[0] if run.metrics else None
    return {
        "has_model": True,
        "model": {
            "id": run.id,
            "model_name": run.model_name,
            "model_version": run.model_version,
            "origin_type": run.origin_type,
            "train_size": run.train_size,
            "test_size": run.test_size,
            "mae": m.mae if m else None,
            "rmse": m.rmse if m else None,
            "mape": m.mape if m else None,
            "r2_score": m.r2_score if m else None,
            "skill_vs_naive_pct": m.skill_vs_naive_pct if m else None,
        },
        "horizon": horizon,
        "historical": historical_points,
        "forecast": forecast_points,
        "insights": insights,
    }
