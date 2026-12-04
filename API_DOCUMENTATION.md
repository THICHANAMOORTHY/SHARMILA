# BatteryChain AI — REST & WebSocket API Documentation

Base URL (local): `http://localhost:8000`  
Interactive OpenAPI Docs: `http://localhost:8000/docs` (Swagger UI) & `/redoc`

---

## 1. System & Health
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Liveness check |
| `GET` | `/ready` | Public | Database connectivity & backend mode readiness |
| `GET` | `/api/v1/system/status` | Public | Full system diagnostic status (DB, Auth, ML models, Blockchain notice) |

## 2. Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/login` — Email/password login (local dev JWT mode; use Supabase SDK when configured)
- `POST /api/v1/auth/register` — Self-registration (strictly assigns `ev_owner` role)
- `POST /api/v1/auth/forgot-password` / `POST /api/v1/auth/reset-password`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me` / `PATCH /api/v1/auth/me`

## 3. Batteries & Analytics (`/api/v1/batteries`)
- `GET /api/v1/batteries` — Paginated, searchable, role-filtered battery list
- `POST /api/v1/batteries` — Register battery + specifications (Admin/Manufacturer; rejects duplicate code/serial/RFID)
- `GET /api/v1/batteries/{battery_id}` — Accepts UUID or `battery_code`
- `PATCH /api/v1/batteries/{battery_id}` — Update RFID, operational status, specifications
- `GET /api/v1/batteries/{battery_id}/metrics` — Calculated energy (Wh), throughput (Ah), EFC, SOC/SOH metrics

## 4. IoT Ingestion & Devices (`/api/v1/iot`)
Device/Simulator headers: `X-Device-Code` + `X-Device-Key` (ESP32) or `X-Simulator-Key` (Simulator).
- `POST /api/v1/iot/telemetry` — Ingest single frame; idempotent on `(device_id, message_id)`; computes `P = V*I`, Coulomb SOC, and rule alerts
- `POST /api/v1/iot/telemetry/batch` — Batch ingestion (up to 200 frames)
- `POST /api/v1/iot/heartbeat` — Updates device online status & `last_seen`
- `POST /api/v1/iot/rfid/scan` — Resolves RFID UID or initiates registration check
- `GET /api/v1/iot/config/{device_id}` — Device configuration & UTC clock
- `GET /api/v1/iot/devices` / `POST /api/v1/iot/devices` / `POST /api/v1/iot/devices/{device_id}/rotate-key` / `GET /api/v1/iot/devices/{device_id}/status`

## 5. Telemetry Query (`/api/v1/telemetry`)
- `GET /api/v1/telemetry/{battery_id}/latest?data_source=all|hardware|simulator|replay`
- `GET /api/v1/telemetry/{battery_id}/history?range_preset=15m|1h|24h|7d`
- `GET /api/v1/telemetry/{battery_id}/summary` — Average/min/max voltage, peak current, voltage sag, temperature variation, motor run duration

## 6. Digital Battery Passport
- `GET /api/v1/passport/{battery_id}` — Authorized private passport
- `GET /api/v1/public/passport/{token}` — Public non-sensitive passport (no login required, excludes PII/device keys)
- `GET /api/v1/passport/{battery_id}/qr` — Download QR PNG linking to public passport

## 7. Lifecycle & Ownership
- `GET /api/v1/lifecycle/{battery_id}` / `POST /api/v1/lifecycle/{battery_id}/events`
- `GET /api/v1/ownership/transfers` / `POST /api/v1/ownership/transfer` / `POST /api/v1/ownership/{id}/accept` / `POST /api/v1/ownership/{id}/reject`

## 8. Machine Learning (`/api/v1/ml`)
- `POST /api/v1/ml/predict/anomaly` | `/soh` | `/rul`
- `GET /api/v1/ml/models` | `/metrics` | `/dataset/info` | `/model-comparison`
- `GET /api/v1/ml/predictions/{battery_id}` | `/degradation/{battery_id}`

## 9. Maintenance, Alerts, Second-Life & Recycling
- `GET /api/v1/maintenance/{battery_id}` / `POST /api/v1/maintenance/records` / `GET /api/v1/maintenance/recommendations/{battery_id}`
- `GET /api/v1/alerts` / `POST /api/v1/alerts/{id}/acknowledge` / `POST /api/v1/alerts/{id}/resolve`
- `GET /api/v1/notifications/preferences` / `PUT /api/v1/notifications/preferences`
- `GET /api/v1/second-life/{battery_id}` / `POST /api/v1/second-life/assessments`
- `GET /api/v1/recycling/{battery_id}` / `POST /api/v1/recycling/records`

## 10. Simulator, Replay, Reports & Admin
- `POST /api/v1/simulator/start|pause|resume|stop`, `GET /api/v1/simulator/status|scenarios`
- `POST /api/v1/replay/start`, `GET /api/v1/replay/status`
- `POST /api/v1/reports/generate`, `GET /api/v1/reports`, `GET /api/v1/reports/{id}/download`
- `GET /api/v1/admin/users`, `POST /api/v1/admin/users`, `PATCH /api/v1/admin/users/{id}`, `GET /api/v1/admin/audit-logs`

## 11. Authenticated WebSocket
- `WS /ws/battery/{battery_id}?token=<JWT>` — Broadcasts `telemetry_update`, `alert_created`, `connection_status`, `lifecycle_updated`, `maintenance_updated`, `simulation_state`, and periodic `heartbeat`.
