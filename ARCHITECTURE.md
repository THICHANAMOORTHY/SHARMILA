# BatteryChain AI — System Architecture

**Full Title:** AI-Enabled EV Battery Lifecycle Tracking and Secure Monitoring System Using IoT and Blockchain  
**Tagline:** Intelligent Battery Lifecycle Management

---

## 1. High-Level Architecture

```mermaid
flowchart LR
  subgraph Edge["Edge & Simulation Layer"]
    ESP["ESP32 WROOM-32\n(7.4V 2S Li-Ion + DC Motor)"]
    SIM["Python Battery Simulator\n(16 Scenarios)"]
    RPL["Historical Replay Engine\n(DB / NASA / CSV)"]
  end

  subgraph Backend["FastAPI Backend (Python)"]
    API["REST API /api/v1"]
    WS["WebSocket Hub /ws/battery/{id}"]
    AUTH["Auth & RBAC\n(Supabase JWT / Local Dev JWT)"]
    ANA["Non-ML Analytics Engine\n(P, Wh, Coulomb SOC, SOH, EFC)"]
    ML["ML Inference & Maintenance\n(Anomaly, SOH, RUL, Forecast)"]
    LIFE["Lifecycle & Ownership Engine"]
    INT["LifecycleIntegrityService\n(SHA-256 + Outbox)"]
    REP["ReportLab PDF / CSV Engine"]
  end

  subgraph Data["Persistence & Auth"]
    PG["PostgreSQL / Supabase Cloud\n(+ RLS Policies)"]
    ART["ML Artifacts\n(.joblib + manifest)"]
  end

  subgraph Client["React PWA Frontend"]
    UI["31 Role-Gated Views\n(Dark/Light Industrial UI)"]
    QR["QR Scanner & Public Passport"]
  end

  ESP -->|"HTTPS + X-Device-Key"| API
  SIM -->|"HTTP + X-Simulator-Key"| API
  RPL -->|"Isolated Replay Session"| API
  API --> AUTH
  API --> ANA
  API --> ML
  API --> LIFE
  LIFE --> INT
  API --> REP
  API <--> PG
  ML --> ART
  API --> WS
  WS <-->|"Authenticated WSS"| UI
  UI <-->|"REST + JWT"| API
  QR -->|"Public Token (No Auth)"| API
```

---

## 2. Module Responsibilities & Separation of Concerns

| Directory | Responsibility |
|---|---|
| `frontend/` | React 19/18 + TypeScript + Vite + Tailwind + PWA. Role-gated routes, Recharts visualizations, browser QR scanner, dark/light tokens, WebSocket live updates with REST polling fallback. |
| `backend/app/authentication/` | Supabase JWKS/JWT verification (with explicit local dev HS256 mode when Supabase is unconfigured), 6-role RBAC enforcement, device credential verification. |
| `backend/app/iot/` | Device registration, credential rotation, telemetry ingestion validation, duplicate `message_id` idempotency, sensor range checks, server-assigned `data_source`. |
| `backend/app/analytics/` | Deterministic electrical & battery physics: instantaneous power (`V*I`), separate charge/discharge energy integration (`Wh`), Coulomb counting SOC with uncertainty tracking, measured SOH, equivalent full cycles. |
| `backend/app/lifecycle/` | 10-stage validated state machine, atomic ownership transfer workflow (`initiated -> accepted/rejected`), lifecycle timeline generation. |
| `backend/app/integrity/` | `LifecycleIntegrityService` abstract interface, `HashOutboxIntegrityService` (canonical JSON v1 + SHA-256 + `integrity_outbox`), and reserved `EthereumLifecycleIntegrityService` stub. |
| `backend/app/ml/` | Trusted `.joblib` loader with manifest/checksum/schema verification, anomaly/SOH/RUL/forecast inference, 2S pack vs. 1S NASA lab domain-shift checks, predictive maintenance advisory logic. |
| `backend/app/notifications/` | Alert evaluation, deduplication cooldowns, acknowledgement/resolution, notification preferences, SMTP / local-console email dispatcher. |
| `backend/app/reports/` | ReportLab PDF generator (branding, embedded charts, tables, disclaimers, pagination) and CSV exporter across 12 report types. |
| `machine-learning/` | KaggleHub dataset downloader, 3 inspected Kaggle reference notebooks, leakage-free preprocessing, training & evaluation scripts, Colab workflow, serialized artifacts. |
| `database/` | Authoritative PostgreSQL DDL (`schema.sql`), Supabase RLS (`policies/rls_policies.sql`), migrations, and seed data. |
| `simulator/` | 16-scenario physics-informed 2S 7.4V 2200mAh Li-ion + DC motor simulator & historical replay tool communicating exclusively via REST API. |
| `firmware/` | ESP32 WROOM-32 Arduino/PlatformIO firmware with non-blocking sensor sampling, ring-buffer retry, NTP timestamps, OLED display, and hardware safety documentation. |
| `blockchain/` | Future smart contract architecture placeholder (`README.md`) and `BLOCKCHAIN_INTEGRATION_PLAN.md` (zero active dependencies). |

---

## 3. Security Boundaries

1. **Client vs. Server Trust:** Frontend never supplies trusted roles or `data_source`. Roles are resolved from DB `profiles` keyed by verified JWT `sub`; `data_source` (`hardware`, `simulator`, `replay`) is derived from the authenticated credential/endpoint.
2. **Public vs. Private Passport:** `/api/v1/public/passport/{token}` uses an explicit allowlisted DTO excluding owner identity, email, private maintenance notes, device keys, and internal IDs.
3. **Database Protection:** Supabase RLS policies enforce row ownership and role boundaries at the database tier in addition to FastAPI dependency guards.
4. **Simulator Isolation:** Simulated telemetry and alerts are flagged (`data_source='simulator'`) and excluded from physical battery metrics, real email dispatch (unless explicitly enabled), and ML validation metrics.
5. **Model Artifact Safety:** Only artifacts matching expected directory + recorded SHA-256 checksum in `model_manifest.json` are loaded.

---

## 4. Data Provenance & Uncertainty Rules

Every numeric metric displayed in the UI distinguishes:
- **Measured:** Direct sensor or physical inspection value (e.g. `voltage_v`, `measured_soh` from service test).
- **Calculated:** Deterministic physics calculation (e.g. `power_w`, `energy_consumed_wh`, Coulomb-counted `soc_percent`).
- **Predicted:** ML model output tagged with model version, applicability (`applicable` / `experimental_2s_pack` / `out_of_distribution`), and limitations.
- **Simulated:** Generated by `simulator/` or `replay/` and visually badged in the dashboard.
