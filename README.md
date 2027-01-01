# ChessKnowledge

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.128-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Contract v1.0](https://img.shields.io/badge/Retrieval%20API-v1.0%20Frozen-2EA44F)](contracts/v1/openapi.json)
[![Bilingual EN/VI](https://img.shields.io/badge/Corpus-Bilingual%20EN%20%2F%20VI-6F42C1)](docs/SK069M-scope.csv)
[![Status: Complete](https://img.shields.io/badge/Status-Complete%20%C2%B7%20SK--07%20Live-1F883D)](docs/SK07.md)

**ChessKnowledge** (internal package and service name: `senseiknowledge`) is an independent, private, rights-governed bilingual (**English / Vietnamese**) chess knowledge base, curation platform, and read-only retrieval service built for **[ChessSensei](integrations/chesssensei/)**.

It cleanly separates source-rights governance, document ingestion, chess move validation, human bilingual review, atomic versioned releases, and cited evidence lookup from ChessSensei's gameplay engine, user accounts, and language model orchestration.

> **Project Complete · SK-06.9P & SK-07:** The reviewed **106-pair (212-edition) bilingual corpus** is live on `localhost:8080` powering all four Academy mentors (**Master Ky**, **Mentor Linh**, **Master Ma**, **Master Huyen**), alongside merged patches (`K + L + M + P`), open-source attribution UI, hardened public Docker Compose deployment, and TLS reverse-proxy templates ([SK-06.9P](docs/SK069P.md) · [SK-07](docs/SK07.md)).

---

## Table of Contents

- [Key Capabilities](#key-capabilities)
- [System Architecture](#system-architecture)
- [Corpus Scope & Attribution](#corpus-scope--attribution)
- [Retrieval API Contract (v1.0)](#retrieval-api-contract-v10)
- [Repository Layout](#repository-layout)
- [Local Setup (Windows / Docker)](#local-setup-windows--docker)
- [Core Workflows](#core-workflows)
- [Public Production Deployment](#public-production-deployment)
- [Testing & Verification](#testing--verification)
- [Milestones & Completion Summary](#milestones--completion-summary)
- [Documentation Index](#documentation-index)

---

## Key Capabilities

- **Strict Architectural Isolation:** Independent Git history, Docker Compose stack, PostgreSQL 16 database, migrations, and credentials. Stopping ChessKnowledge never blocks ChessSensei from starting or running games.
- **Zero User Data & Read-Only Serving:** `POST /v1/retrieve` accepts only short sanitized topic queries and an opaque correlation ID. No cookies, account IDs, chat transcripts, or live game state are stored; public/live deployments run against a read-only PostgreSQL role (`ky_reader`, `default_transaction_read_only=on`).
- **Engine- & Replay-Verified Chess Content:** Every chess line is replayed and verified with `python-chess` (with optional Stockfish first-move analysis during enrichment and review) before entering a release.
- **Rights-First Governance & Instant Revocation:** Storage, display, embedding, and transfer permissions are tracked per source. Withdrawn or revoked sources are suppressed immediately at query time—even across release rollbacks.
- **Human-in-the-Loop Bilingual Publishing:** Automated ingestion, OCR, translation drafts (Argos), and semantic comparisons (E5) produce `draft` or `validated` revisions only. Explicit human review and paired EN/VI approval are required for atomic release publication.
- **Intent-Aware Bilingual Lexical Retrieval (`v2`):** Separates chess topics from user intent (definition, explanation, defense, example, rules, strategy), preserves Vietnamese diacritics on homographs (*ngắn* vs. *ngăn*, *chắn* vs. *chặn*, *chồng* vs. *chống*), verifies square/move cues, and abstains cleanly (`no_match`) on out-of-scope queries.

---

## System Architecture

```text
Approved Sources (Local files · Lichess · Wikimedia · Authorized URLs)
        │
        ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Offline Pipeline (knowledge-worker / knowledge-collector / scheduler)   │
│  Ingest ─▶ Normalize ─▶ Chess Replay ─▶ Enrich ─▶ Parquet / DuckDB      │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
                      ┌──────────────────────────────┐
                      │  PostgreSQL 16 (private)     │
                      │  sources · revisions ·       │
                      │  chunks · examples ·         │
                      │  releases · review_events    │
                      └──────┬────────────────┬──────┘
                             │                │
          ┌──────────────────▼───┐        ┌───▼───────────────────────────┐
          │ knowledge-admin      │        │ knowledge-api (127.0.0.1:8091 │
          │ (127.0.0.1:8092/8093)│        │  read-only, bearer-protected) │
          │ EN/VI Reviewer UI,   │        │  GET  /health/live            │
          │ Intake, Inspector,   │        │  GET  /health/ready           │
          │ Paired Publication   │        │  POST /v1/retrieve            │
          └──────────────────────┘        └───────────────┬───────────────┘
                                                          │ Internal HTTP (timeout 1.2s)
                                                          ▼
                                            ChessSensei Backend & Academy
                                        (Master Ky · Linh · Ma · Huyen + Ollama)
```

### Docker Compose Services

| Service | Profile | Binding | Role |
|---|---|---|---|
| `knowledge-db` | default | internal | Dedicated PostgreSQL 16.11 database (`knowledge_pgdata` volume) |
| `knowledge-api` | default | `127.0.0.1:8091` | Stateless read-only retrieval API (`v1.0`, lexical mode) |
| `knowledge-worker` | `tools` | none | On-demand CLI for Alembic migrations, import, validation, review, and release |
| `knowledge-admin` | `admin` | `127.0.0.1:8092` | Private bilingual reviewer dashboard (isolated demo binds to `8093`) |
| `knowledge-scheduler` | `schedule` | none | Opt-in recurring collection runner (web off by default; never auto-approves) |
| `knowledge-collector` | `collect` | outbound `collector` | Opt-in acquisition worker for explicitly approved sources |

---

## Corpus Scope & Attribution

The standardized production corpus contains **106 reviewed EN/VI lesson pairs (212 editions)** tracked in [`docs/SK069M-scope.csv`](docs/SK069M-scope.csv) and verified under [SK-06.9N](docs/SK069N.md) (52/52 grounded target citations, 8/8 calibrated abstentions, 60/60 language/address accuracy, 0 critical errors):

| Source | Pairs | License | Notes |
|---|---|---|---|
| **Lichess Open Database** (`database.lichess.org`) | 100 | **CC0 1.0** | Enriched with original bilingual EN/VI teaching explanations and verified SAN/FEN replays |
| **Wikibooks** — *Chess/Tactics* (`oldid=4638049`) | 2 | **CC BY-SA 4.0** | Bilingual EN/VI adaptation with new verified examples |
| **Wikipedia** — *Fork (chess)* (`oldid=1393693804`) | 2 | **CC BY-SA 4.0** | Bilingual EN/VI adaptation with new verified examples |
| **Wikipedia** — *Pin (chess)* (`oldid=1356335559`) | 2 | **CC BY-SA 4.0** | Bilingual EN/VI adaptation with new verified examples |

---

## Retrieval API Contract (v1.0)

| Endpoint | Behavior |
|---|---|
| `GET /health/live` | `200 OK` while the API process is alive (used by Docker healthchecks) |
| `GET /health/ready` | `503` until an active lexical release has at least one readable chunk; `200 OK` when ready |
| `POST /v1/retrieve` | Authenticated lookup (`Authorization: Bearer <SK_READ_TOKEN>`). Returns `200` with ranked `ok` hits or `no_match` |
| Error responses | `401 unauthorized`, `422 invalid_request`, `429 rate_limited`, or `503 not_ready` |

- **Frozen contract & fixtures:** [`openapi.json`](contracts/v1/openapi.json) · [`request.json`](contracts/v1/request.json) · [`ok.json`](contracts/v1/ok.json) · [`no_match.json`](contracts/v1/no_match.json) · [`unauthorized.json`](contracts/v1/unauthorized.json) · [`invalid_request.json`](contracts/v1/invalid_request.json) · [`rate_limited.json`](contracts/v1/rate_limited.json) · [`not_ready.json`](contracts/v1/not_ready.json)
- **Operational bounds:** 8 KiB max request body, 32 KiB max response body, 60 req/min per process, `Cache-Control: no-store`, strict UTF-8 JSON. Never expose `SK_READ_TOKEN` to browser clients.
- **Domain scope:** Chess only (legacy `xiangqi` isolation is preserved inside the frozen `v1.0` contract).

---

## Repository Layout

```text
ChessKnowledge/
├── src/senseiknowledge/
│   ├── api/            # Read-only v1 FastAPI service, bearer auth, rate limiting
│   ├── contracts/      # Frozen v1 Pydantic request, response, and error schemas
│   ├── ingest/         # Bounded UTF-8 Markdown/JSON ingestion and content digests
│   ├── validation/     # python-chess PGN/UCI replay and claim validation
│   ├── indexing/       # Unicode folding, chunking, lexical search configuration
│   ├── retrieval/      # Intent-aware query parser, SQL ranker, cited previews
│   ├── review/         # Approval workflow, teaching queue, atomic paired publication
│   ├── collection/     # Approved connectors, OCR/document processing, feeds, Parquet/DuckDB
│   ├── dashboard/      # Bilingual Admin web UI, intake, assistant tools, scheduler
│   └── cli.py          # Operator CLI
├── contracts/v1/       # Frozen OpenAPI snapshot and JSON request/response fixtures
├── migrations/         # Alembic migrations (head: sk065_review)
├── fixtures/           # Seed lessons, foundation pairs, intake samples, Wikimedia summaries
├── integrations/
│   └── chesssensei/    # Hardened public/personal Compose overlays, Caddy TLS template, patches
├── evaluations/        # Reproducible SK-04, SK-06.6, SK-06.7, and SK-06.9*/SK-07 suites
├── scripts/            # Environment setup, smoke tests, and Docker acceptance verifiers
├── tests/              # Unit, dashboard, retrieval, and opt-in PostgreSQL 16 suites
└── docs/               # Operator guides, milestone reports, and release audit inventories
```

Bulk datasets, model weights, snapshots, and generated indexes stay outside Git (ignored via `.gitignore` or stored under `SK_DATA_ROOT`).

---

## Local Setup (Windows / Docker)

**Prerequisites:** Python 3.11 (`py -3.11`), Docker Desktop (Linux containers), and PowerShell.

```powershell
# 1. Create and populate the virtual environment
if (!(Test-Path .venv)) { py -3.11 -m venv .venv }
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.lock
& $py -m pip check

# 2. Generate local secrets (.env is never overwritten if it already exists)
if (!(Test-Path .env)) { & $py scripts/init_env.py }

# 3. Build, migrate PostgreSQL 16, start the API, and run the smoke check
docker compose --profile tools config --services
docker compose build knowledge-api
docker compose up -d --wait knowledge-db
docker compose run --rm knowledge-worker alembic upgrade head
docker compose run --rm knowledge-worker alembic current
docker compose up -d --wait knowledge-api
& $py scripts/smoke.py
```

**Configuration notes:**
- See [`.env.example`](.env.example) for all supported `SK_*` environment variables.
- Keep the original PostgreSQL password for an existing `knowledge_pgdata` volume (editing `.env` does not rotate an initialized Postgres role). Use `docker compose down` without `-v` to retain data.
- `scripts/smoke.py` verifies an unpublished installation (`live` 200, `ready` 503, anonymous `retrieve` 401, authenticated `retrieve` 503). Confirm `alembic current` reports `sk065_review`.

---

## Core Workflows

### 1. Bilingual Reviewer Dashboard & Paired Publication
- Initialize an admin password via `scripts/init_admin.py` and start the `admin` profile (`127.0.0.1:8092`, or `8093` for isolated demos).
- Provides concept-grouped EN/VI browsing, interactive board move replay, 4-criterion teaching quality assessment, explicit paired approval, atomic multi-pair publication, cited retrieval inspection, and instant rollback.
- Guides: [`docs/DASHBOARD.md`](docs/DASHBOARD.md) · [`docs/SK065.md`](docs/SK065.md) · [`docs/SK068.md`](docs/SK068.md)

### 2. Document Intake, Local Processing & Automated Feeds
- **Intake:** Preview and import Markdown, PDF, HTML, SK-02 JSON, SK-05 JSONL, and authorized URLs with duplicate detection and checkpoint recovery ([`docs/INTAKE.md`](docs/INTAKE.md)).
- **Local processing tools:** Optional DOC/DOCX/TXT/XLS/XLSX/CSV/PGN conversion, EN/VI Tesseract OCR, chapter splitting, offline Argos EN↔VI translation drafts, multilingual E5 similarity review, and Stockfish verification ([`docs/PROCESSING.md`](docs/PROCESSING.md)).
- **Automated chess feeds:** Approved Lichess daily/archive puzzles, Wikipedia/Wikibooks adapters, streaming JSONL, and partitioned Parquet/DuckDB analytics ([`docs/COLLECTION.md`](docs/COLLECTION.md) · [`docs/FEEDS.md`](docs/FEEDS.md)).

### 3. Shared Four-Mentor Academy Integration (SK-07)
- Powers **Master Ky**, **Mentor Linh**, **Master Ma**, and **Master Huyen** in ChessSensei over a single shared read-only corpus while keeping each mentor's persona, prepared lessons, and user history isolated ([`docs/SK07.md`](docs/SK07.md) · [`integrations/chesssensei/compose.personal.yaml`](integrations/chesssensei/compose.personal.yaml)).

---

## Public Production Deployment

Production deployment artifacts live under [`integrations/chesssensei/`](integrations/chesssensei/) ([`docs/SK069P.md`](docs/SK069P.md)):

- **[`compose.public.yaml`](integrations/chesssensei/compose.public.yaml):** Builds ChessSensei from merged source (`K + L + M + P`), keeps `db`, `knowledge-db`, `senseiknowledge-api`, and `ollama` off host ports on three `internal: true` networks (`ky`, `corpus`, `retrieval`), enforces read-only PostgreSQL access (`ky_reader`), disables cloud Ollama (`OLLAMA_NO_CLOUD=1`), and binds `frontend` strictly to `127.0.0.1:8080`.
- **[`Caddyfile.public.example`](integrations/chesssensei/Caddyfile.public.example):** Automatic HTTPS reverse proxy with `HSTS`, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and a `2MB` request body limit.

```powershell
# Pre-flight validation from ChessKnowledge
& .\.venv-check\Scripts\python.exe -m evaluations.ky_release.public_release --compose

# Launch on the target host (from the ChessSensei directory, after setting .env secrets
# and restoring the 106-pair dump into the ky_public_knowledge volume)
docker compose -f compose.yaml -f compose.ky.yaml -f path/to/compose.public.yaml up -d --build --wait
```

---

## Testing & Verification

### Unit, PostgreSQL, and Evaluation Suites

```powershell
$py = '.\.venv\Scripts\python.exe'

# Host unit tests (opt-in PostgreSQL/model tests skip cleanly without Docker)
& $py -m pytest -q tests

# Opt-in PostgreSQL 16 integration suite (creates and drops an ephemeral DB)
docker compose run --rm -e SK_TEST_POSTGRES=1 knowledge-worker python -m pytest -q -p no:cacheprovider tests/test_postgres.py

# Evaluation protocol, scoring, and release readiness suite
$env:PYTHONPATH = 'src;.venv-check/eval'
& .\.venv-check\Scripts\python.exe -m pytest -q evaluations
```

### Standalone Docker Acceptance Verifiers

Each verifier spins up a disposable Compose project with random credentials, ephemeral PostgreSQL 16 volumes, and automatic teardown:

```powershell
$py = '.\.venv\Scripts\python.exe'

& $py scripts/verify_sk02.py            # SK-01 + SK-02 build, migration, review, publish & rollback
& $py scripts/verify_sk05.py --cached   # SK-05 10,000-game collection, resume, DuckDB & revocation
& $py scripts/verify_sk06.py --cached   # SK-06 bilingual dashboard, paired release & Playwright checks
```

### Optional Two-API Bridge Check (SK-03)

```powershell
& .\.venv\Scripts\python.exe scripts/verify_sk03.py --cached --chess-root D:\Game\ChessSensei --python D:\Game\ChessSensei\.venv311\Scripts\python.exe
```

### Contract & Migration Maintenance

```powershell
$env:PYTHONPATH = 'src'
& .\.venv\Scripts\python.exe -m senseiknowledge.cli openapi
& .\.venv\Scripts\python.exe -m alembic upgrade head --sql
```

Always back up PostgreSQL, permission records, manifests, and `SK_DATA_ROOT` before migrating an existing installation, and test restore in a disposable container. Breaking changes to `/v1/retrieve` require a new major route.

---

## Milestones & Completion Summary

Full handoff records and technical audits are maintained in [`docs/PROGRESS.md`](docs/PROGRESS.md) against [`IMPLEMENTATION.md`](IMPLEMENTATION.md).

| Phase | Status | Highlights |
|---|---|---|
| **SK-01** | Completed | Frozen `v1.0` contract, PostgreSQL 16 schema, Alembic migrations, health probes, bearer-authenticated API |
| **SK-02** | Completed | Idempotent Markdown/JSON import, PGN/UCI validation, source rights, CLI review, atomic lexical release & rollback |
| **SK-03** | Completed | Optional two-API bridge with ChessSensei, contract pin verification, outage resilience, and citation deletion |
| **SK-04 / 04.1A–F** | Completed | Benchmarked lexical vs. E5/BGE-M3 hybrid; shipped intent-aware lexical ranking (`v2`) and bilingual foundations |
| **SK-05** | Completed | Approved JSONL/PDF/HTML collectors, resumable checkpoints, quarantine, Parquet/DuckDB storage, and revocation |
| **SK-06 / 06.2–06.8A** | Completed | Bilingual Reviewer Dashboard, multi-format intake & OCR, Argos/E5/Stockfish tools, automated feeds, and 106-pair review |
| **SK-06.9A–N** | Completed | Topic routing, cited replays (`KyReplay`), cross-turn lesson continuation, standardized 106-pair corpus, and 60-turn benchmark (52/52 cited, 8/8 abstentions) |
| **SK-06.9O** | Completed | Live personal deployment on `127.0.0.1:8080` with dedicated read-only corpus DB and verified rollback |
| **SK-06.9P** | Completed | Public release readiness: merged `K + L + M` patches, attribution UI, owner-endorsed decision, hardened Compose & Caddy TLS |
| **SK-07** | Completed | Shared 106-pair bilingual library enabled across all four Academy mentors (`Ky`, `Linh`, `Ma`, `Huyen`) on `localhost:8080` |

---

## Documentation Index

| Category | Documents |
|---|---|
| **Architecture & Tracking** | [`IMPLEMENTATION.md`](IMPLEMENTATION.md) · [`docs/PROGRESS.md`](docs/PROGRESS.md) |
| **Corpus & Operations** | [`docs/CORPUS.md`](docs/CORPUS.md) · [`docs/FOUNDATIONS.md`](docs/FOUNDATIONS.md) · [`docs/COLLECTION.md`](docs/COLLECTION.md) · [`docs/INTAKE.md`](docs/INTAKE.md) · [`docs/PROCESSING.md`](docs/PROCESSING.md) · [`docs/FEEDS.md`](docs/FEEDS.md) |
| **Dashboard & Review** | [`docs/DASHBOARD.md`](docs/DASHBOARD.md) · [`docs/SK064I.md`](docs/SK064I.md) · [`docs/SK065.md`](docs/SK065.md) · [`docs/SK068.md`](docs/SK068.md) · [`docs/SK068A.md`](docs/SK068A.md) |
| **Evaluations & Releases** | [`evaluations/README.md`](evaluations/README.md) · [`docs/SK04.md`](docs/SK04.md) · [`docs/SK066.md`](docs/SK066.md) · [`docs/SK067.md`](docs/SK067.md) · [`docs/SK069N.md`](docs/SK069N.md) · [`docs/SK069O.md`](docs/SK069O.md) · [`docs/SK069P.md`](docs/SK069P.md) · [`docs/SK07.md`](docs/SK07.md) |
| **Interactive Artifacts** | [`evaluations/results/sk066/index.html`](evaluations/results/sk066/index.html) · [`evaluations/results/sk067/questions.csv`](evaluations/results/sk067/questions.csv) · [`docs/SK069M-scope.csv`](docs/SK069M-scope.csv) · [`docs/SK069P-public-decision.json`](docs/SK069P-public-decision.json) |
