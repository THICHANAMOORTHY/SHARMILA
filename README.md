# BatteryChain AI

**Intelligent Battery Lifecycle Management**  
*AI-Enabled EV Battery Lifecycle Tracking and Secure Monitoring System Using IoT and Blockchain*

---

## Overview

BatteryChain AI is a full-stack, modular platform that monitors the complete lifecycle of an EV battery—from manufacturing and distribution to vehicle operation, maintenance, second-life assessment, and recycling.

- **Physical Prototype Target:** Protected 7.4V 2200mAh 2S Li-ion pack + ESP32 WROOM-32 + DC motor load.
- **Simulator-First Architecture:** All software modules operate end-to-end with the built-in 16-scenario physics simulator and historical replay engine without requiring physical hardware.
- **Future Blockchain Readiness:** Uses `LifecycleIntegrityService` (`HashOutboxIntegrityService`) with canonical SHA-256 hashing and `integrity_outbox` staging. Blockchain anchoring (`EthereumLifecycleIntegrityService`) is reserved for Phase 11 (`BLOCKCHAIN_ENABLED=false`).

---

## Tech Stack

- **Frontend PWA:** React 18, TypeScript, Vite, Tailwind CSS, Recharts, TanStack Query, React Router, React Hook Form + Zod, Sonner, `qrcode.react`, `html5-qrcode`, `vite-plugin-pwa` + Workbox.
- **Backend API:** FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL / Supabase Auth & RLS (with explicit `local_dev` SQLite/JWT fallback when Supabase credentials are unconfigured), WebSockets, ReportLab PDF + CSV exports.
- **Machine Learning:** NumPy, Pandas, SciPy, Scikit-learn, XGBoost, Joblib, Matplotlib, Seaborn, KaggleHub, Kaggle CLI, Google Colab workflow.
- **IoT & Simulation:** ESP32 Arduino/PlatformIO firmware + Python 16-scenario battery simulator.

---

## Quick Start (Windows PowerShell)

```powershell
# 1. Install Python & Node dependencies and copy .env templates
.\scripts\setup.ps1

# 2. Start FastAPI Backend (http://localhost:8000, OpenAPI at /docs)
.\scripts\start_backend.ps1

# 3. Start React PWA Frontend (http://localhost:5173)
.\scripts\start_frontend.ps1

# 4. Optional: Run standalone simulator CLI
.\scripts\start_simulator.ps1 -Scenario normal_operation -Steps 60
```

---

## Key Documentation

| Document | Purpose |
|---|---|
| [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) | Phased engineering plan and environment compatibility |
| [TASKS.md](TASKS.md) | Development task checklist |
| [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) | Verified progress log |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System architecture, module boundaries, security model |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | Versioned REST & WebSocket API reference |
| [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) | Step-by-step Supabase setup, local run, cloud deployment |
| [HARDWARE_INTEGRATION.md](HARDWARE_INTEGRATION.md) | ESP32 pin mapping, sensor wiring, electrical safety |
| [ML_REPORT.md](ML_REPORT.md) | Kaggle NASA dataset, reference notebooks, model metrics |
| [TEST_REPORT.md](TEST_REPORT.md) | Executed backend, ML, and frontend test results |
| [BLOCKCHAIN_INTEGRATION_PLAN.md](BLOCKCHAIN_INTEGRATION_PLAN.md) | Phase 11 smart contracts and outbox sync design |
