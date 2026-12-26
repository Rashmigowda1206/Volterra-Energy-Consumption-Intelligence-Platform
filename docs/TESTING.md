# VOLTERRA Testing & Validation Guide

## Backend Test Suite (`pytest`)
Tests cover:
- Authentication, JWT lifecycle, RBAC enforcement across all 4 roles, Audit Logs
- Dataset upload, preview, column auto-detection, validation (missing/duplicate/invalid rejection), unit normalization, deletion
- IoT Simulator diurnal profiles, start/pause/resume/stop, fault injection (`spike`, `offline`), real health probe honesty when MQTT/Kafka offline
- MQTT <-> Kafka schema/topic integration tests and WebSocket live broadcast verification
- Analytics, normalized building comparisons (`kWh/m²`), ML chronological forecasting (`SeasonalNaive`, `RandomForestRegressor`, `XGBRegressor`, `SARIMAX`), Isolation Forest anomaly detection
- Evidence-based recommendations, alerts acknowledgement/resolution, PDF/Excel/CSV report generation

Run backend tests:
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

## Frontend Test Suite (`vitest`) & TypeScript Build
```powershell
cd frontend
npx tsc -b
npm run build
npm test
```
