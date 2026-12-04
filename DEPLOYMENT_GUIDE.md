# BatteryChain AI — Deployment & Supabase Setup Guide

---

## 1. Local Windows Development Setup (PowerShell)

1. Run setup script from repository root:
   ```powershell
   .\scripts\setup.ps1
   ```
2. Start Backend API (`http://localhost:8000`):
   ```powershell
   .\scripts\start_backend.ps1
   ```
3. Start Frontend PWA (`http://localhost:5173`):
   ```powershell
   .\scripts\start_frontend.ps1
   ```
4. Optional — Start standalone simulator:
   ```powershell
   .\scripts\start_simulator.ps1 -Scenario normal_operation -Steps 60
   ```

> **Local Dev Mode:** When `SUPABASE_URL` and `DATABASE_URL` are blank in `backend/.env`, the backend runs in `local_dev` mode using SQLite (`backend/batterychain_local.db`) and local HS256 JWTs (`DEV_AUTH_MODE=true`), automatically seeding the 6 demo role accounts and prototype battery `BAT-2026-0001`.

---

## 2. Step-by-Step Supabase Cloud Setup

The project includes complete PostgreSQL DDL (`database/schema.sql`), Row Level Security policies (`database/policies/rls_policies.sql`), and Alembic migrations (`backend/migrations/`). Follow these steps when creating your Supabase project:

1. **Create Supabase Account:** Visit https://supabase.com and sign up / sign in.
2. **Create New Project:** Click **New Project**, choose an organization, set project name (`batterychain-ai`), and generate a strong database password (save it securely).
3. **Select Region:** Choose the region closest to your deployment and users (e.g., `ap-south-1` Mumbai or `us-east-1`).
4. **Obtain Project URL:** In **Project Settings → API**, copy the **Project URL** (`https://<project-ref>.supabase.co`) -> set as `SUPABASE_URL` and `VITE_SUPABASE_URL`.
5. **Obtain Anon / Publishable Key:** In **Project Settings → API**, copy the **anon / public** key -> set as `SUPABASE_ANON_KEY` and `VITE_SUPABASE_ANON_KEY`.
6. **Obtain Database Connection String:** In **Project Settings → Database → Connection string (URI)**, select the **Transaction / Session Pooler** or Direct URI, replace `[YOUR-PASSWORD]` with your DB password -> set as `DATABASE_URL` in `backend/.env` ONLY.
7. **Configure Backend Service Role Key (Backend Only):** Copy `service_role` secret from **Project Settings → API** -> set `SUPABASE_SERVICE_ROLE_KEY` in `backend/.env` ONLY. **NEVER** place `SUPABASE_SERVICE_ROLE_KEY` or `DATABASE_URL` in `frontend/.env` or any `VITE_` variable.
8. **Apply Database Schema & Migrations:**
   - Option A (SQL Editor): Open Supabase **SQL Editor**, paste and run `database/schema.sql`.
   - Option B (Alembic): Set `DATABASE_URL` in `backend/.env` and run `.\.venv\Scripts\alembic.exe upgrade head` from `backend/`.
9. **Configure Auth Redirect URLs:** In **Authentication → URL Configuration**, set **Site URL** to your frontend URL (e.g. `http://localhost:5173` or `https://your-app.vercel.app`) and add `/reset-password` and `/**` to **Redirect URLs**.
10. **Configure Storage Buckets (Optional for attachments):** Create private buckets `maintenance-attachments` and `generated-reports` in **Storage** if storing PDFs/attachments in Supabase Storage instead of local disk.
11. **Apply Row Level Security Policies:** Run `database/policies/rls_policies.sql` in the Supabase **SQL Editor**.
12. **Create First Administrator Account:**
    - Sign up the admin email in **Authentication → Users** (copy the generated User UUID).
    - Insert the matching `profiles` row in **SQL Editor**:
      ```sql
      INSERT INTO public.profiles (auth_user_id, full_name, email, organization, role, account_status)
      VALUES ('<AUTH_USER_UUID>', 'System Administrator', 'admin@yourdomain.com', 'BatteryChain', 'administrator', 'active');
      ```
    - Set `DEV_AUTH_MODE=false` in `backend/.env` once Supabase Auth is active.

---

## 3. Cloud Deployment Preparation (Free-Tier Compatible)

1. **Database & Auth:** Supabase Free Tier (PostgreSQL + Auth + RLS).
2. **Backend (Render / Railway / Fly.io):**
   - Blueprint provided in `deployment/render/render.yaml` and `deployment/docker/Dockerfile.backend`.
   - Set environment variables: `APP_ENV=production`, `DEV_AUTH_MODE=false`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `ALLOWED_ORIGINS=https://<your-vercel-domain>`, `SIMULATOR_API_KEY`, `DEVICE_API_KEY`, `BLOCKCHAIN_ENABLED=false`.
   - Ensure WebSockets (`wss://`) are supported by the host (Render Web Services support WebSockets natively).
3. **Frontend (Vercel / Netlify):**
   - SPA rewrite config provided in `deployment/vercel/vercel.json`.
   - Build command: `npm run build`, Output directory: `dist`, Root directory: `frontend`.
   - Public env vars: `VITE_API_BASE_URL=https://<your-backend-domain>`, `VITE_WS_BASE_URL=wss://<your-backend-domain>`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.

---

## 4. Database Backup Guidance

- Enable Supabase daily automated backups (or schedule `pg_dump "$DATABASE_URL" > backup.sql` from a secure CI/admin runner).
- Keep `lifecycle_events` and `audit_logs` append-only in production.
