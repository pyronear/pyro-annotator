# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Pyro-Annotator is a suite for annotating wildfire detection sequences. It combines a FastAPI backend, a React frontend, and data transfer scripts to collect, manage, and annotate fire detection data from multiple sources.

## Repository Structure

```
pyro-annotator/
├── annotation_api/      # FastAPI backend + data transfer scripts
├── frontend/            # React/TypeScript annotation UI
├── docker-compose.yml   # Full stack orchestration
└── Makefile             # Docker build/push targets
```

Each submodule has its own `CLAUDE.md` with detailed context — read those when working within a specific module.

## Quick Start

```bash
# Start all services (PostgreSQL, RustFS S3, API, Frontend)
docker compose up -d

# Services:
# Frontend:  http://localhost:3000
# API:       http://localhost:5050  (docs at /docs)
# Database:  localhost:5432
# S3:        http://localhost:4566  (RustFS console: http://localhost:9001)
```

## Backend (`annotation_api/`)

**Stack**: FastAPI, Python 3.11+, uv, PostgreSQL (SQLModel/SQLAlchemy), S3-compatible storage, JWT auth

```bash
cd annotation_api

# Dev environment via Docker
make start          # Start dev containers
make stop           # Stop (preserves data)
make clean          # Remove containers and volumes

# Local dev (requires uv: curl -LsSf https://astral.sh/uv/install.sh | sh)
uv sync --group dev
uv run uvicorn app.main:app --reload --app-dir src

# Quality
make lint           # Format check + ruff + mypy
make fix            # Auto-fix formatting/lint issues

# Tests
make test                                          # Full suite in Docker
make test-specific TEST=tests/test_foo.py::test_bar  # Single test
```

## Frontend (`frontend/`)

**Stack**: React 18, TypeScript, Vite, Tailwind CSS, Zustand, TanStack Query v5, Axios

```bash
cd frontend
npm install
npm run dev          # Dev server at http://localhost:5173

npm run build        # TypeScript compile + Vite build
npm run lint         # ESLint (strict)
npm run type-check   # TypeScript check
npm run quality      # All checks
npm run quality:fix  # Fix all issues
npm run test         # Vitest
```

## Sample data

```bash
make up && make seed-sample   # from the repo root, no credentials needed
```

Loads the pinned sample dataset (a GitHub release asset, cached in `./.sample-data/`) into the running stack through the API, each alert in the state `load_states.csv` gives it: `to_classify`, `to_localize` or `done`. Idempotent: no second download, loaded alerts are left alone. The loader is `annotation_api/src/app/cli/seed_sample.py` (under `src/app` so it ships in the image); the scripts that build a new dataset version are in `annotation_api/scripts/sample_data/`. See `annotation_api/docs/sample-data.md`.

## Data Transfer Scripts

Scripts live in `annotation_api/scripts/data_transfer/ingestion/alert_api/`. Run from `annotation_api/` with `make` targets.

### Alert API Import

Credentials live in `annotation_api/.env` (copy from `.env.example` once). Each data-transfer script loads it at startup via `python-dotenv`; Make does not parse `.env`.

```bash
# Import sequences from alert API (.env must define ALERT_API_LOGIN, ALERT_API_PASSWORD,
# ALERT_API_ADMIN_LOGIN, ALERT_API_ADMIN_PASSWORD, MAIN_ANNOTATION_LOGIN, MAIN_ANNOTATION_PASSWORD)
make import-alert-api DATE_FROM=2024-01-01 DATE_END=2024-01-02
```

The import object-splits each alert sequence from the alert API's own boxes and writes one annotation track per object client-side (no pyro-engine/pyro-dataset involved).

The range is processed **one day at a time**: a day is fetched, scored, imported and annotated before the next day starts (nothing is downloaded ahead). A failed day is logged, the run continues, and exits 1 at the end. `MAX_SEQUENCES` is a per-day cap. Only the first `FRAMES_LIMIT` images (default 20) of each sequence are scored and imported.

Before importing, each sequence's fetched frames go through the released `pyronear/temporal-model` (HF release `TEMPORAL_MODEL_VERSION`, default `v0.6.0`; torch deps in the opt-in `uv` group `temporal`), and only sequences scoring above `MIN_TEMPORAL_SCORE` (default `0.2`; empty disables) are imported.

Each detection also keeps the platform's own crop of its box (`crop_url`, 224x224, cut on the camera from the full-resolution frame) and each sequence the platform's detection count for the alert. Re-running the import over a past range backfills both on sequences that already exist.

All endpoints are configurable: `ALERT_API_URL` (source; any alert API, `SOURCE_API` required unless it is alertapi/apicenia) and `REMOTE_API` (target annotation API). Step-by-step tutorial: `annotation_api/docs/alert-import-tutorial.md`. Another alert API into a local stack (e.g. CENIA):

```bash
make import-alert-api DATE_FROM=2026-10-01 DATE_END=2026-10-07 \
  ALERT_API_URL=https://apicenia.pyronear.org REMOTE_API=http://localhost:5050
```

### Alert Export

```bash
# Pull finished annotation work into a dataset directory
make export-alerts OUTPUT_DIR=outputs/alerts_export
```

Writes `manifest.jsonl` (one line per alert) plus `images/{source_api}/{platform_alert_id}/{detection_id}.jpg`; each frame carries an `image_path` into that tree. Only alerts whose every lane reached `ANNOTATED` are exported. Re-runs are idempotent — the manifest is rewritten and only missing images are downloaded.

Each alert also carries `temporal_model_score` (plus `temporal_model_version` / `temporal_api_version`) for score-based mining: rank objects by their alert's score and filter on `record_kind` to surface hard negatives. The score is alert-level because the platform's temporal model scores an alert, not an object — the verdict rides the primary lane and object-split siblings hold NULL. `null` means **no verdict is attributed**: either never scored (alerts imported before 2026-08-10, fail-opens, risk-gated sequences) or scored but not attributable to a lane during the object split. It never means "scored low", so drop nulls when ranking rather than coalescing them to `0.0`; `0.0` itself is a real verdict. Note a score refresh does not move `last_annotated_at`, so a backfill only shows up in a full pull, not an `annotation_updated_gte` one.

**Downstream consumer**: pyro-dataset imports this export into its sequential dataset for the temporal model — see `docs/specs/2026-08-13-annotator-export-sequential-import-design.md` in `pyronear/pyro-dataset` (branch `feat/annotator-export-import` until merged), and the "Downstream consumers" section of `docs/specs/2026-08-06-export-alerts-endpoint-design.md` for the fields it depends on. Check there before reshaping the payload.

### Export QA overlays

```bash
# Draw the exported boxes onto the exported frames for visual review
make render-overlays DATASET_DIR=outputs/alerts_export
```

Writes `<dataset>/overlays/`: one contact sheet per object under `smoke/` and `false_positive/`, a combined sheet per multi-object alert under `multi_object/`, and an `index.csv`. Each cell pairs the full frame with a magnified crop of the box, since exported boxes are often ~0.05% of the frame area. Every smoke lane is rendered plus `FP_SAMPLE` false-positive lanes (round-robin across type combinations). `FP_SAMPLE` caps only the per-object sheets — the multi-object pass always covers every multi-lane alert; `--alerts` and `--mode` (script-only flags) are what bound a run.

## Key Architecture Concepts

**Backend data flow**: Alert API → ingestion scripts → annotation_api DB → frontend UI → human annotations

**Processing stages** (sequence): `IMPORTED` → `READY_TO_ANNOTATE` → `SEQ_ANNOTATION_DONE` → `ANNOTATED`. Two-lane exit: lanes owing no localization (FP-only, and industrial/other smoke since only wildfire is boxed) jump straight to `ANNOTATED` at classify submit; wildfire and missed-smoke lanes park at `SEQ_ANNOTATION_DONE`, get auto-annotated per alert once every sibling (shared `platform_alert_id`) is classified, and reach `ANNOTATED` via the Smoke Localization submit (see `docs/specs/2026-07-28-smoke-localization-entry-point-design.md`).

**Backend patterns**: CRUD modules per entity, Pydantic schemas separate from SQLModel, dependency injection, fastapi-pagination, IoU-based annotation generation service.

**Frontend patterns**: Zustand for client state, TanStack Query for server state, canvas-based bbox drawing utilities, 13+ focused utility modules in `src/utils/`.

## Pre-commit Hooks

```bash
# Hooks run: ruff (format + lint), mypy, prevents commits to main
pre-commit install   # Install hooks
pre-commit run --all-files  # Run manually
```
