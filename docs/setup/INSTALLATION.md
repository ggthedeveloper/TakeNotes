# Installation Guide

## System Prerequisites

| Component | Recommended Version | Local Dev Minimum |
|---|---|---|
| Python | 3.12+ (verified on 3.13.3) | 3.12 |
| Node.js & npm | Node 20+ / npm 10+ (verified on Node 24) | Node 20 |
| PostgreSQL | PostgreSQL 16 (`postgres:16-alpine`) | SQLite 3 (dev/test only) |
| Redis | Redis 7 (`redis:7-alpine`) | Optional (`REDIS_ENABLED=false`) |
| Docker | Docker Engine 24+ & Compose v2 | Optional |

## 1. Local Python & Backend Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Bundled fonts (`PatrickHand-Regular.ttf`, `Kalam-Regular.ttf`, `DejaVuSans.ttf`, etc.) and Python native wheels (`opencv-python-headless`, `fonttools`, `uharfbuzz`, `reportlab`, `matplotlib`, `pypdfium2`) are self-contained inside `backend/app/handwriting/assets/fonts/` and `requirements.txt`.

## 2. Frontend Setup

```bash
cd frontend
npm ci
```

## 3. Environment File

```bash
cp .env.example .env
```

For production hosts, start from `.env.production.example` and inject secrets via a secrets manager.

## 4. Database Initialization & Maintenance Worker

```bash
cd backend
.venv/bin/alembic upgrade head
.venv/bin/python -m app.worker --once
```

## 5. Docker Compose Quickstart

```bash
cp .env.example .env
docker compose up --build
```

Note: PostgreSQL (`127.0.0.1:5432`) and Redis (`127.0.0.1:6379`) bind strictly to loopback on the Docker host by default.
