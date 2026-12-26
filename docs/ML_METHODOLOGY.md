# VOLTERRA Machine Learning Methodology

## 1. Time-Series Demand Forecasting (`backend/app/services/forecasting_service.py`)

### Feature Engineering (Strictly Causal — Zero Leakage)
Hourly consumption buckets are built from `energy_consumption` / `device_readings`:
- Calendar features: `hour`, `day`, `weekday`, `month`, `is_weekend`
- Autoregressive lags: `lag_1`, `lag_2`, `lag_3`, `lag_24` (previous day), `lag_168` (previous week)
- Shifted rolling statistics (computed strictly from `y_{t-1}` backward): `rolling_mean_6`, `rolling_mean_24`, `rolling_std_24`, `hist_peak_24`

### Validation & Splitting
- Uses a strict **chronological 80% train / 20% test split** (never randomized).
- Evaluates **MAE**, **RMSE**, **MAPE** (omitted when zero actuals make division ill-conditioned), **R²**, and **Skill % vs Seasonal Naive (`lag_24`)**.
- All trained models are serialized to `backend/models_store/*.joblib` and tracked in `model_registry` and `model_metrics`.
- If minimum sample thresholds (`>= 36` hourly periods) are not met or a model fails to converge, the actual failure and reason are persisted and shown in **Model Performance**.

### Models Supported
1. `SeasonalNaive` (24-hour seasonal baseline)
2. `RandomForestRegressor` (scikit-learn)
3. `XGBRegressor` (XGBoost)
4. `SARIMAX` (statsmodels `(1,1,1)x(1,0,1,24)`)

## 2. Anomaly Detection (`backend/app/services/anomaly_service.py`)
- **Real-time streaming checks**:
  - Rated envelope overload (`active_power_w > rated_power_w * 1.25`)
  - Rolling 30-sample Z-score surge (`Z >= 3.0` and `> 1.45x` mean)
  - Inactive nighttime baseline check (23:00–05:00 on lighting, HVAC, industrial circuits)
- **Batch ML scan**:
  - `IsolationForest` (`n_estimators=100`, `contamination=0.03`) combined with rolling MAD/Z-score confirmation so normal demand is never falsely labeled wastage.
