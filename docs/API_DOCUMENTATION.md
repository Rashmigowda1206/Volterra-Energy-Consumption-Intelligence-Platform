# VOLTERRA API Documentation

Interactive OpenAPI / Swagger documentation is automatically served at `/docs` and `/redoc` when the FastAPI server runs.

## Authentication & RBAC
All endpoints under `/api/v1/*` (except `/api/v1/health`, `/api/v1/auth/login`, `/api/v1/auth/register`, and `/api/v1/hardware/ingest` which uses `X-Volterra-Hardware-Key`) require a valid `Authorization: Bearer <jwt_token>` header.

| Role | Privileges |
|---|---|
| `Administrator` | Full access including user provisioning, settings, and audit logs |
| `Energy Manager` | Devices, simulator, analytics, anomalies, recommendations, alerts, reports |
| `Analyst` | Datasets, analytics, ML forecasting, reports |
| `Viewer` | Read-only dashboard, analytics, devices, forecasts, alerts, reports |

## Endpoint Groups
- `/api/v1/auth`: `POST /register`, `POST /login`, `POST /logout`, `GET /me`
- `/api/v1/users`: `GET /`, `GET /roles`, `POST /`, `PATCH /{user_id}`, `GET /audit-logs`
- `/api/v1/dashboard`: `GET /overview`, `GET /live-feed`
- `/api/v1/analytics`: `GET /`
- `/api/v1/buildings`: `GET /compare`
- `/api/v1/devices`: `GET /hierarchy`, `GET /`, `GET /{id}`, `POST /`, `PATCH /{id}`, `DELETE /{id}`, `POST /buildings`, `POST /floors`, `POST /departments`
- `/api/v1/datasets`: `GET /`, `GET /catalog`, `GET /history`, `POST /upload`, `GET /{id}/preview`, `POST /{id}/ingest`, `POST /import-uci`, `DELETE /{id}?confirm=true`
- `/api/v1/simulator`: `GET /status`, `POST /start`, `POST /pause`, `POST /resume`, `POST /stop`, `POST /tick`, `PATCH /config`, `POST /fault`
- `/api/v1/streaming`: `GET /status`, `GET /grafana-status`
- `/api/v1/forecasting`: `POST /train`, `GET /predict`, `GET /models`
- `/api/v1/anomalies`: `GET /`, `POST /detect`, `PATCH /{id}`
- `/api/v1/recommendations`: `GET /`, `POST /generate`, `PATCH /{id}`
- `/api/v1/alerts`: `GET /`, `PATCH /{id}`
- `/api/v1/reports`: `GET /`, `POST /generate`, `GET /{id}/download`
- `/api/v1/hardware`: `GET /status`, `POST /ingest`
- `/api/v1/settings`: `GET /`, `PUT /`
- `/ws/live`: Real-time WebSocket stream pushing `reading`, `anomaly`, `alert`, `simulator_status` events
- `/metrics`: Prometheus metrics endpoint
