# UMBB Information & Announcement Portal

Master 1 Cloud Computing project — Université M'hamed Bougara Boumerdes (UMBB).

Small university portal built with **FastAPI**, **Jinja2**, and **PostgreSQL 16** (using fictional department and announcement data), deployed in two environments:
1. **Ubuntu 24.04 VM + Docker** (UTM on macOS, isolated bridge network `umbb-internal-net`, persistent volume `umbb_pgdata`).
2. **Render PaaS** (`render.yaml` Blueprint with Managed PostgreSQL).

**Team:** Abdelhamid Menia · Ayoub Ahmed Nacer · Yakoub Daamouch

## Demo & Live App

<p align="center">
  <a href="https://youtu.be/4KEJd0k8UbU" target="_blank" rel="noopener noreferrer">
    <img src="docs/demo-preview.gif" alt="Watch demo on YouTube" width="100%" />
  </a>
</p>

- **Video demo (YouTube):** https://youtu.be/4KEJd0k8UbU
- **Live Render app:** https://umbb-web.onrender.com *(free tier sleeps after 15 min idle — first load takes ~30–60s)*
- **Admin login (demo):** `admin` / `umbb-admin-2026`

## Environments

| | Env 1: Ubuntu VM + Docker | Env 2: Render PaaS |
| :--- | :--- | :--- |
| **Model** | Self-managed VM (IaaS-style) | Managed PaaS |
| **Web** | `umbb-web` container (`:8000`) | Render Python Web Service |
| **Database** | `umbb-db` (`postgres:16-alpine`, port `5432` internal only) | Render Managed PostgreSQL 16 |
| **Storage** | Docker volume `umbb_pgdata` | Managed disk (Free: 1 GB, 30-day expiry) |
| **URL** | `http://192.168.64.4:8000` | `https://umbb-web.onrender.com` |

## Project Structure

```text
├── app/                  # FastAPI routes, auth, DB queries, Jinja2 templates & CSS/JS
├── db/                   # schema.sql + seed.sql (6 sample depts, 8 notices)
├── infra/                # UTM setup notes & VM helper scripts
├── tests/                # pytest suite
├── Dockerfile
├── docker-compose.yml
├── render.yaml
└── requirements.txt
```

## Run with Docker (inside Ubuntu VM)

```bash
cp .env.example .env
docker compose up -d --build
docker ps
```

Open `http://<VM_IP>:8000` from the host browser.

Test DB persistence across container recreation:
```bash
docker compose stop db && docker compose rm -f db && docker compose up -d db
```

## Run Locally (without Docker)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

export DATABASE_URL="postgresql://umbb_user:umbb_pass@127.0.0.1:5432/umbb_portal"
pytest -v
uvicorn app.main:app --reload --port 8000
```

## Deploy on Render

1. Push the repo to GitHub.
2. In Render, click **New → Blueprint** and select the repo.
3. Render reads `render.yaml` and sets up `umbb-web`, `umbb-db`, `DATABASE_URL`, and `SESSION_SECRET` automatically.
