# BatteryChain AI — Implementation Plan

**Project Title:** AI-Enabled EV Battery Lifecycle Tracking and Secure Monitoring System Using IoT and Blockchain  
**Application Name:** BatteryChain AI — *Intelligent Battery Lifecycle Management*  
**Physical Prototype Target:** Protected 7.4V 2200mAh 2S Li-ion battery pack + ESP32 WROOM-32 + DC motor load  
**Phase Scope:** Full software platform (simulator-first, ML-enabled, Supabase-ready, blockchain-prepared without active blockchain deployment)

---

## 1. Environment Inspection & Compatibility Findings

Inspected on host workstation (Windows):
- **Python:** 3.14.4 (`pip` 26.0.1) — confirmed PyPI availability/wheels for `fastapi`, `uvicorn`, `pydantic`, `scikit-learn`, `xgboost`, `scipy`, `pandas`, `numpy`, `kagglehub`, `kaggle`, `reportlab`, `httpx`, `pytest`.
- **Node.js & npm:** Node `v24.18.0`, npm `11.16.0`.
- **Git:** `2.55.0.windows.2`.
- **Hardware Toolchains:** `pio` (PlatformIO) and `arduino-cli` are **not** currently installed on the workstation; ESP32 firmware will be authored cleanly as a PlatformIO/Arduino project and documented with exact compilation verification instructions.
- **External Credentials:** Supabase project and Kaggle API credentials (`~/.kaggle/kaggle.json`) are not yet configured by the user.
  - Database & Auth: Production schema (`database/schema.sql`), Alembic migrations, Supabase RLS policies (`database/policies/`), and JWKS/JWT verification are built for Supabase Cloud. When `SUPABASE_URL` / `DATABASE_URL` are not configured, the backend explicitly enters `local_dev` mode using local SQLite persistence and signed local dev JWTs (`DEV_AUTH_MODE=true`), clearly surfaced via `/api/v1/system/status`.
  - Kaggle: `kagglehub` and `kaggle` CLI will be tested for public download access; if authentication is required, exact manual setup steps will be documented without fabricating dataset/model metrics.

---

## 2. Architectural Principles

1. **Vertical-Slice First:** Establish Battery Registration → Simulator Telemetry → FastAPI Ingestion → Database Storage → Analytics Calculation → Alert Generation → Live WebSocket & React Dashboard before expanding into all 31 pages and advanced modules.
2. **Strict Data Provenance:** Every telemetry point, metric, and prediction carries `data_source` (`hardware`, `simulator`, `replay`) determined server-side from authenticated device/simulator identity—never trusting client-supplied source claims.
3. **Physical Safety & Lab vs. Prototype Separation:** Never apply single-cell NASA limits blindly to the 2S 7.4V pack; mark ML predictions on prototype data appropriately (`applicable` vs `experimental` / `out_of_distribution`), and keep rule-based electrical limit monitoring independent of ML.
4. **Blockchain Preparedness (Zero Active Dependency):** Implement `LifecycleIntegrityService` with deterministic SHA-256 canonical event hashing and `integrity_outbox` persistence. Reserve `EthereumLifecycleIntegrityService` interface and transaction metadata fields without installing Web3/Hardhat or generating fake tx hashes.
5. **Security by Design:** Backend JWT verification, role-based access control (6 roles), device credential hashing, idempotent message ingestion, rate limiting, restricted public passport projection, and zero secrets in frontend Vite variables.

---

## 3. Phased Delivery Plan

### Phase 1 — Project Foundation & Design System
- Monorepo folder structure, `.gitignore`, `.env.example` templates, Git initialization.
- Python `.venv` setup with pinned compatible packages (`backend/requirements.txt`, `machine-learning/requirements.txt`, `simulator/requirements.txt`).
- React + Vite + TypeScript + Tailwind CSS + PWA shell + dark/light industrial design tokens.

### Phase 2 — Database Schema, RLS & Authentication
- Complete PostgreSQL/Supabase schema (`profiles`, `batteries`, `battery_specifications`, `devices`, `telemetry`, `battery_metrics`, `lifecycle_events`, `ownership_transfers`, `maintenance_records`, `ml_predictions`, `ml_models`, `alerts`, `second_life_assessments`, `recycling_records`, `simulation_sessions`, `notification_preferences`, `notification_deliveries`, `reports`, `audit_logs`, `integrity_outbox`).
- Alembic migrations + `database/schema.sql` + `database/policies/rls_policies.sql` + `database/seed/seed.sql`.
- Authentication service supporting Supabase JWT (JWKS / HS256) and explicit `local_dev` auth fallback with 6 RBAC roles (`administrator`, `manufacturer`, `distributor`, `ev_owner`, `service_centre`, `recycler`).

### Phase 3 — Core Application & Vertical Slice
- Battery registration, specification management, device registration & credential rotation.
- IoT ingestion endpoints (`/api/v1/iot/telemetry`, `/batch`, `/heartbeat`, `/rfid/scan`, `/config/{device_id}`), timestamp & sensor range validation, duplicate `message_id` rejection.
- Non-ML Battery Analytics Engine (power `P=V*I`, charge/discharge energy integration in Wh, Coulomb counting SOC with uncertainty tracking, measured SOH, equivalent full cycles, voltage sag, durations).
- Lifecycle state machine (10 stages) + transactional ownership transfer workflow + `LifecycleIntegrityService` hashing.
- Alert engine with deduplication, cooldown, acknowledgement, resolution.
- Authenticated WebSocket `/ws/battery/{battery_id}` with heartbeat, reconnect, and REST fallback.

### Phase 4 — Identification & Digital Battery Passport
- Unique `qr_public_token`, PNG QR code generation (`/api/v1/passport/{id}/qr`), browser camera QR scanner + manual ID fallback.
- Public Passport (`/api/v1/public/passport/{token}`) strictly filtering private/PII/device fields and showing `"Blockchain verification not enabled."`.
- Private Passport (`/api/v1/passport/{battery_id}`) for authorized roles.

### Phase 5 — Battery Simulator & Historical Replay
- Physics-informed 2S 7.4V 2200mAh Li-ion + DC motor simulator supporting all 16 scenarios (`normal`, `charging`, `discharging`, `motor_startup`, `variable_load`, `low_soc`, `voltage_sag`, `high_current`, `elevated_temp`, `sensor_failure`, `device_disconnect`, `intermittent_network`, `accelerated_degradation`, `maintenance_required`, `rfid_scan`, `second_life_demo`).
- Backend simulator controller APIs + standalone CLI simulator sending genuine HTTP requests with simulator credentials.
- Historical data replay engine (stored telemetry, NASA dataset records, validated CSV import) isolated from real alerts/history.

### Phase 6 — Machine Learning Pipeline
- `machine-learning/download_dataset.py` via `kagglehub` (`patrickfleith/nasa-battery-dataset`), checksum manifest, schema & unit inspection.
- Pull and inspect the 3 Kaggle reference notebooks (`sameerudgirkar`, `sasakitetsuya`, `vasanthkumarch`).
- Leakage-free preprocessing grouped by battery ID and chronological validation.
- Train & evaluate:
  1. Anomaly Detection (Isolation Forest + reference comparison)
  2. SOH Prediction (Random Forest + comparison)
  3. RUL Prediction (Random Forest vs XGBoost + EOL definition & censoring handling)
  4. Degradation Forecasting (Linear baseline + nonlinear comparison + insufficient-data guard)
- Google Colab workflow notebook (`machine-learning/colab/`), reproducible `train_all.py`, artifacts (`*.joblib`, `model_manifest.json`, `metrics.json`, `feature_schema.json`).

### Phase 7 — AI Integration, Predictive Maintenance & Second-Life
- Trusted model loading & manifest verification in FastAPI; explicit `unavailable` / `out_of_distribution` handling.
- Predictive maintenance advisory engine combining ML outputs + rule-based electrical safety + maintenance/alert history.
- Second-life assessment workflow with human sign-off, inspection upload, and advisory-only outcomes.

### Phase 8 — Reports, Notifications, Admin & PWA
- ReportLab PDF (branded, tables, embedded matplotlib charts, page numbers, model version, limitations) & CSV exports for all 12 report types.
- Email notification dispatcher (SMTP + local console/outbox testing mode) with retry tracking and cooldown deduplication.
- Recycling management, audit log viewer, admin user management, PWA manifest/service worker/offline indicator.

### Phase 9 — ESP32 Firmware & Hardware Docs
- PlatformIO/Arduino C++ firmware (`firmware/esp32/batterychain_node/`) implementing Wi-Fi reconnect, NTP sync, INA219, DS18B20, SHT31, EM-18 RFID, SSD1306 OLED, buzzer, TB6612FNG local PWM monitor, ring buffer, exponential backoff, watchdog, and `secrets.h.example`.
- `HARDWARE_INTEGRATION.md` covering wiring, level shifting, safety limits, and LAN testing.

### Phase 10 — Testing, Deployment & Final Documentation
- Pytest backend & ML test suites, Vitest unit tests & Playwright E2E smoke tests, security review.
- Docker / Render / Vercel deployment configs + PowerShell dev scripts.
- Complete documentation (`ML_REPORT.md`, `API_DOCUMENTATION.md`, `DEPLOYMENT_GUIDE.md`, `TEST_REPORT.md`, `BLOCKCHAIN_INTEGRATION_PLAN.md`, `README.md`).
