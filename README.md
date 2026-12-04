# Université M'hamed Bougara Boumerdes (UMBB) — Information & Announcement Portal

A lightweight, dynamic university web application built with **FastAPI**, **Jinja2**, and **PostgreSQL 16** using fictional sample departments, announcements, and `@umbb-demo.dz` contact addresses, engineered to study and compare two distinct cloud hosting architectures:

1. **Environment 1 — Self-Managed Virtualized Infrastructure (IaaS-style):** An Ubuntu 24.04 LTS Server ARM64 VM running inside **UTM** (Apple Silicon equivalent of VirtualBox), hosting **Docker Engine** with separate web application and PostgreSQL containers connected over an isolated internal bridge network (`umbb-internal-net`) and backed by a persistent Docker named volume (`umbb_pgdata`).
2. **Environment 2 — Platform as a Service (PaaS):** The exact same codebase deployed on **Render** using a Declarative Blueprint (`render.yaml`) connecting a managed Python Web Service (`umbb-web`) to a managed PostgreSQL database (`umbb-db`).

---

## Video Demonstration & Live Deployment

- **Project Demo Video (`1080p`):** [`final video.mp4`](final%20video.mp4) — End-to-end walkthrough demonstrating:
  1. **Ubuntu 24.04.3 LTS ARM64 VM & Virtual Networking (UTM):** Guest OS inspection, vertical resource scaling (`3 → 4 vCPUs`, `2 → 3 GB RAM`), and Host ↔ VM connectivity (`ping`, `ssh`).
  2. **Containerized Two-Tier Stack & Isolation:** `umbb-web` and `umbb-db` (`postgres:16-alpine`) running on `umbb-internal-net` with port `5432` unexposed to the host.
  3. **Host Browser Access, Admin CRUD & Volume Persistence:** Accessing the portal from the physical host browser, performing authenticated admin updates, and verifying data survival after stopping, removing, and recreating `umbb-db` (`umbb_pgdata`).
  4. **Render PaaS Live Deployment & Architectural Comparison:** Declarative Blueprint (`render.yaml`), live public HTTPS portal ([`https://umbb-web.onrender.com`](https://umbb-web.onrender.com)), `/health` check, free-tier constraints, and cloud model comparison.
- **Live Render PaaS URL:** [`https://umbb-web.onrender.com`](https://umbb-web.onrender.com) *(Free tier spins down after 15 minutes of inactivity; allow ~25–60 s on cold start).*
- **Team Members:** Abdelhamid Menia · Ayoub Ahmed Nacer · Yakoub Daamouch

---

## Core Features

- **Public University Portal:**
  - **Home (`/`):** UMBB overview, pinned & recent announcements, and featured academic departments.
  - **Departments (`/departments`):** Dynamic directory of academic departments stored in PostgreSQL (`INFO`, `MATH`, `ELEC`, `PHYS`, `CHEM`, `ECON`) with live announcement counts and filter links.
  - **News & Announcements (`/announcements` & `/announcements/{id}`):** Search, department filter, category filter (`Academic`, `Event`, `Research`, `Administrative`), pinned badges, copy-link action, and clean detail view.
- **Protected Administration Console (`/admin`):**
  - Signed HTTP-only session cookie authentication (`itsdangerous.URLSafeTimedSerializer`, `SameSite=Lax`, constant-time `hmac.compare_digest` verification).
  - Full announcement CRUD (Create, Edit, Delete with native HTML `<dialog>` confirmation modal) with floating toast notifications on every action, persisting directly to PostgreSQL.
- **JSON API & Observability:**
  - `GET /health` — Live application and PostgreSQL `SELECT 1` connectivity check with latency reporting.
  - `GET /api/departments`, `GET /api/announcements`, `GET /api/announcements/{id}` — Public read endpoints.
  - `POST /api/announcements`, `PUT /api/announcements/{id}`, `DELETE /api/announcements/{id}` — Protected via admin session cookie **or** HTTP Basic Auth.
  - Interactive OpenAPI documentation at `/docs`.
- **Idempotent Database Initialization:**
  - `db/schema.sql` creates tables safely with `CREATE TABLE IF NOT EXISTS`.
  - `db/seed.sql` seeds 6 fictional UMBB sample departments and 8 initial announcements **only when the database is empty**, guaranteeing container restarts and recreations never overwrite admin changes.

---

## Architecture Comparison at a Glance

| Aspect | Environment 1 (Ubuntu VM + Docker) | Environment 2 (Render PaaS) |
| :--- | :--- | :--- |
| **Cloud Model** | Self-managed virtualized / IaaS-style | Platform as a Service (PaaS) |
| **Compute Layer** | UTM Ubuntu 24.04 ARM64 VM → `umbb-web` container | Render Managed Python Web Service (`umbb-web`) |
| **Database Layer** | `umbb-db` (`postgres:16-alpine`) container | Render Managed PostgreSQL (`umbb-db`) |
| **DB Network Isolation** | Internal bridge `umbb-internal-net` (port `5432` **not** published) | Render private internal network (`DATABASE_URL` injected) |
| **Data Persistence** | Named Docker volume `umbb_pgdata:/var/lib/postgresql/data` | Render managed persistent disk (Free Tier: 1 GB, 30-day TTL) |
| **Access Endpoint** | `http://<VM-IP>:8000` (from physical host over `vmnet`) | Public HTTPS URL (`https://<service>.onrender.com`, Auto-TLS) |
| **Footer Badge** | `Ubuntu VM + Docker (Self-Managed)` | `Render PaaS` |

---

## Repository Structure

```text
umbb-university-portal/
├── app/
│   ├── __init__.py
│   ├── config.py                  # Env config & postgres:// URL normalization
│   ├── database.py                # psycopg v3 queries & idempotent init_db()
│   ├── auth.py                    # Signed session cookies & Basic Auth
│   ├── main.py                    # FastAPI routes (HTML + JSON API + /health)
│   ├── templates/                 # Jinja2 HTML5 templates (public + admin)
│   └── static/                    # Self-contained CSS, JS, and favicon SVG
├── db/
│   ├── schema.sql                 # PostgreSQL relational schema & indexes
│   └── seed.sql                   # Fictional UMBB sample departments & announcements
├── tests/
│   └── test_app.py                # Automated pytest suite (DB, auth, CRUD, API)
├── infra/
│   ├── UTM_Ubuntu_Setup_Guide.md  # Click-by-click UTM VM setup, scaling & deployment guide
│   ├── install-docker-ubuntu.sh   # Installs Docker Engine + Compose v2 inside Ubuntu 24.04 VM
│   ├── vm-inspect.sh              # Part B/C/D OS, network, Lab 2 CPU benchmark & Docker report
│   └── verify-persistence.sh      # Automated Part D DB container recreation persistence check
├── Dockerfile                     # Non-root python:3.12-slim image with /health check
├── docker-compose.yml             # Isolated web + db containers + umbb_pgdata volume
├── render.yaml                    # Render Blueprint (Web Service + Managed PostgreSQL)
├── requirements.txt               # Production Python dependencies
├── requirements-dev.txt           # Testing dependencies (pytest, httpx)
├── .env.example                   # Environment variable template
├── .dockerignore
├── .gitignore
├── final video.mp4                # Full 1080p project demonstration video
└── README.md
```

---

## 1. Local Development & Testing

Requires Python 3.12+ and a running PostgreSQL instance.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

# Point to your local PostgreSQL database
export DATABASE_URL="postgresql://umbb_user:umbb_pass@127.0.0.1:5432/umbb_portal"
export ADMIN_USERNAME="admin"
export ADMIN_PASSWORD="umbb-admin-2026"
export APP_ENV_LABEL="Local Development"

# Run automated test suite
pytest -v

# Start local development server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

---

## 2. Environment 1 — Ubuntu 24.04 VM + Docker (Self-Managed)

> **Important:** Both the web and PostgreSQL containers run **inside the Ubuntu Server VM**, never directly on the physical host. See [`infra/UTM_Ubuntu_Setup_Guide.md`](infra/UTM_Ubuntu_Setup_Guide.md) for the complete VM creation, networking (Part C), and hardware scaling (Part B) walkthrough.

Inside the Ubuntu 24.04 Server VM:

```bash
# 1. Install Docker Engine & Docker Compose v2
./infra/install-docker-ubuntu.sh
newgrp docker

# 2. Prepare environment file and launch containers
cp .env.example .env
docker compose up -d --build
docker compose ps

# 3. Inspect VM OS, networking, CPU benchmark, container stats, and port isolation
./infra/vm-inspect.sh --label "Ubuntu VM Active"

# 4. Run end-to-end PostgreSQL persistence verification across container recreation
./infra/verify-persistence.sh
```

Access the application from your physical host browser at `http://<VM_IP>:8000`.

### Security & Persistence Guarantees in `docker-compose.yml`
- **Non-Root Container:** `umbb-web` runs as unprivileged `appuser` inside `python:3.12-slim`.
- **Database Isolation:** `umbb-db` (`postgres:16-alpine`) has **no `ports:` mapping** — port `5432` is never bound on the VM host and is reachable exclusively over the user-defined bridge network `umbb-internal-net`.
- **Startup Ordering:** `web` waits for `db` to pass its `pg_isready` health check (`condition: service_healthy`), paired with an application-level retry loop in `init_db()`.
- **Persistent Storage:** PostgreSQL data is stored in the named volume `umbb_pgdata:/var/lib/postgresql/data`, surviving `docker compose rm -sf db && docker compose up -d --wait db`.

---

## 3. Environment 2 — Render PaaS Deployment

`render.yaml` defines the complete Render Blueprint:

1. Push this repository (`Midou-Mni/umbb-university-portal`) to GitHub.
2. In the [Render Dashboard](https://dashboard.render.com/), click **New → Blueprint** and select the repository.
3. Review the two resources defined in `render.yaml`:
   - **PostgreSQL Database (`umbb-db`):** `plan: free`, `region: frankfurt`, database `umbb_portal`.
   - **Web Service (`umbb-web`):** `runtime: python`, `plan: free`, `region: frankfurt`, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/health`.
4. Click **Apply**. Render provisions PostgreSQL, auto-generates `SESSION_SECRET`, injects the private `DATABASE_URL`, deploys the web service behind automatic HTTPS/TLS, and enables automatic redeployment on Git pushes.

### Render Free Tier Limitations to Keep in Mind
- **Web Service:** 750 free instance hours/month; spins down after 15 minutes of inactivity (~50–60 s cold start on the next request).
- **Managed PostgreSQL:** 1 GB storage cap, 30-day database retention (+14-day grace period), 1 free PostgreSQL database per workspace, no automated backups or high availability.

---

## Environment Variables Reference

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | *(constructed from `DB_*`)* | PostgreSQL connection string (`postgres://` auto-normalized to `postgresql://`) |
| `POSTGRES_DB` | `umbb_portal` | Database name used by Docker Compose `db` service |
| `POSTGRES_USER` | `umbb_user` | Database user used by Docker Compose `db` service |
| `POSTGRES_PASSWORD` | `umbb_pass` | Database password used by Docker Compose `db` service |
| `ADMIN_USERNAME` | `admin` | Administrator username for `/admin/login` and HTTP Basic Auth API |
| `ADMIN_PASSWORD` | `umbb-admin-2026` | Administrator password (override in `.env` / Render Dashboard) |
| `SESSION_SECRET` | *(dev fallback)* | Secret key signing admin session cookies (`generateValue: true` on Render) |
| `APP_ENV_LABEL` | `Local Development` | Environment label displayed in the UI footer & `/health` JSON |
| `PORT` | `8000` | HTTP port bound by Uvicorn (`$PORT` injected automatically by Render) |
