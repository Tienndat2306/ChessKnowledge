# ChessKnowledge (SenseiKnowledge)

> **SK-07 · Live on 8080.** Shared 106-pair bilingual chess knowledge base for all four Academy mentors (`Master Ky`, `Mentor Linh`, `Master Ma`, `Master Huyen`) is running locally on [localhost:8080](http://localhost:8080/#academy) ([SK-06.9O](docs/SK069O.md) · [SK-07](docs/SK07.md)). Public release readiness, merged `K+L+M` patches, attribution UI and hardened Compose/TLS templates are recorded in [SK-06.9P](docs/SK069P.md).

**ChessKnowledge** (internal package/service name: `senseiknowledge`) is an independent, private bilingual (**English / Vietnamese**) chess knowledge base and retrieval service built for **ChessSensei**. It separates source-rights governance, document ingestion, chess move validation, human review, versioned releases, and evidence lookup from ChessSensei's gameplay engine, user accounts, and language model orchestration.

- **Stack:** Python 3.11 · FastAPI · SQLAlchemy 2 · psycopg 3 · PostgreSQL 16 · Alembic (`sk065_review`) · `python-chess` · DuckDB · Docker Compose
- **Read API Contract:** Frozen [`v1.0`](contracts/v1/openapi.json) (stateless, read-only, lexical retrieval; no text generation)
- **Scope:** Chess only (legacy `xiangqi` domain isolation is preserved in the frozen `v1` contract)

---

## Table of Contents

- [Why SenseiKnowledge](#why-senseiknowledge)
- [Architecture](#architecture)
- [Development Roadmap and Status](#development-roadmap-and-status)
- [Retrieval Contract (v1.0)](#retrieval-contract-v10)
- [Local setup on Windows](#local-setup-on-windows)
- [Core Workflows](#core-workflows)
- [Testing and Verification](#testing-and-verification)
- [Documentation Index](#documentation-index)

---

## Why SenseiKnowledge

- **Strict isolation from ChessSensei:** Independent Git history, Compose project, PostgreSQL database, volumes, migrations, and credentials. Stopping SenseiKnowledge never prevents ChessSensei from starting or running games.
- **No user data or gameplay writes:** Accepts only short, sanitized topic queries and an opaque correlation ID. Never receives user cookies, account IDs, chat transcripts, or live game states.
- **Verified chess examples:** Every standard chess line is replayed and validated with `python-chess` (and optionally analyzed with Stockfish during enrichment/review) before entering a release.
- **Rights-first publishing & instant revocation:** Storage, excerpt display, embedding, and transfer permissions are tracked per source. Withdrawn or revoked sources are suppressed immediately at query time—even after a release rollback.
- **Human-in-the-loop bilingual approval:** Automated collection, OCR, translation drafts, and engine notes produce `draft` or `validated` revisions only. Explicit human assessment and paired EN/VI approval are required before atomic publication.

---

## Architecture

```text
Approved Sources (Local files, Lichess, Wikimedia, Authorized URLs)
        │
        ▼
┌──────────────────────────────────────────────────────────────────────┐
│ Offline Pipeline (knowledge-worker / knowledge-collector / scheduler)│
│  Ingest ─▶ Normalize ─▶ Chess Replay ─▶ Enrich ─▶ Parquet/DuckDB     │
└───────────────────────────────────┬──────────────────────────────────┘
                                    │
                                    ▼
                     ┌─────────────────────────────┐
                     │  PostgreSQL 16 (private)    │
                     │  sources · revisions ·      │
                     │  chunks · examples ·        │
                     │  releases · review_events   │
                     └──────┬───────────────┬──────┘
                            │               │
         ┌──────────────────▼───┐       ┌───▼──────────────────────────┐
         │ knowledge-admin      │       │ knowledge-api (127.0.0.1:8091│
         │ (127.0.0.1:8092/8093)│       │  read-only, bearer-protected)│
         │ EN/VI Reviewer UI,   │       │  GET  /health/live           │
         │ Import, Inspector,   │       │  GET  /health/ready          │
         │ Paired Release       │       │  POST /v1/retrieve           │
         └──────────────────────┘       └───────────────┬──────────────┘
                                                        │ Optional private HTTP
                                                        ▼ (feature-flagged, OFF by default)
                                          ChessSensei FastAPI Backend
```

### Compose Services

| Service | Profile | Binding | Role |
|---|---|---|---|
| `knowledge-db` | default | internal | Dedicated PostgreSQL 16.11 instance (`knowledge_pgdata` volume) |
| `knowledge-api` | default | `127.0.0.1:8091` | Read-only private retrieval API (`v1.0`, lexical search) |
| `knowledge-worker` | `tools` | none | On-demand CLI for Alembic migrations, ingestion, validation, review, and publication |
| `knowledge-admin` | `admin` | `127.0.0.1:8092` | Private bilingual reviewer dashboard (isolated demo runs on `8093`) |
| `knowledge-scheduler` | `schedule` | none | Opt-in recurring collection runner (web access off by default; never auto-approves) |
| `knowledge-collector` | `collect` | outbound `collector` | Opt-in web acquisition worker for approved sources |

### Repository Layout

```text
SenseiKnowledge/
├── src/senseiknowledge/
│   ├── api/            # Read-only v1 FastAPI service, auth, rate limiting
│   ├── contracts/      # Frozen v1 Pydantic request/response/error schemas
│   ├── ingest/         # Bounded UTF-8 Markdown/JSON ingestion and digests
│   ├── validation/     # python-chess PGN/UCI replay and claim checks
│   ├── indexing/       # Unicode folding, chunking, lexical search config
│   ├── retrieval/      # Intent-aware query parsing, SQL ranker, cited previews
│   ├── review/         # Approval workflow, teaching queue, atomic paired publication
│   ├── collection/     # Approved connectors, document processing/OCR, feeds, Parquet/DuckDB
│   ├── dashboard/      # Bilingual Admin web UI, intake, assistant tools, scheduler
│   └── cli.py          # Operator CLI
├── contracts/v1/       # Frozen OpenAPI snapshot and JSON request/response fixtures
├── migrations/         # Alembic migrations (head: sk065_review)
├── fixtures/           # Original seed, foundations, intake, coaching notes, Wikimedia summaries
├── evaluations/        # Reproducible SK-04, SK-04.1F, SK-06.6, and SK-06.7 benchmarks
├── scripts/            # Environment setup, smoke tests, and Docker acceptance verifiers
├── tests/              # Unit, integration, dashboard, and opt-in PostgreSQL suites
└── docs/               # Operator guides, milestone reports, and CSV audit inventories
```

Bulk datasets, snapshots, checkpoints, models, and generated indexes live outside Git under `SK_DATA_ROOT` (default: `D:/Data_Mining/SenseiKnowledgeData`).

---

## Development Roadmap and Status

Detailed handoff logs are maintained in [`docs/PROGRESS.md`](docs/PROGRESS.md) against the design in [`IMPLEMENTATION.md`](IMPLEMENTATION.md).

| Milestone | Status | Summary |
|---|---|---|
| **SK-01** | Completed | Frozen `v1.0` contract, PostgreSQL 16 schema, Alembic migrations, health probes, authenticated API. |
| **SK-02** | Completed | Idempotent local Markdown/JSON import, PGN/UCI validation, rights grants, CLI review, lexical release & rollback. |
| **SK-03** | Completed | Optional two-API bridge with ChessSensei Master Ky, outage resilience, and contract pin verification (flag defaults to OFF). |
| **SK-04 / SK-04.1A–F** | Evaluated · Pilot Blocked | Compared retrieval-off, lexical, and E5/BGE-M3 hybrid; added intent-aware lexical ranking (`v2`) and 5 EN/VI foundation drafts. No LLM arm passed all gates. |
| **SK-05** | Implemented (Synthetic) | Approved JSONL/PDF/HTML collectors, resumable byte/row checkpoints, quarantine, Parquet/DuckDB bulk games, and source revocation. |
| **SK-06 / 06.2–06.4** | Implemented (Local Demo) | Bilingual EN/VI reviewer dashboard (`Admin` auth), multi-format import (DOC/DOCX/XLSX/CSV/PGN/OCR), local Argos/E5/Stockfish tools, and automated chess feeds. |
| **SK-06.4I / SK-06.5** | Complete | The project owner reviewed 100 Lichess v3 pairs and six Wikimedia v1 references, including all 43 priority cases. |
| **SK-06.6 / SK-06.7** | Evaluated · Pilot Blocked | Benchmarked RAG quality and added tactic/position matching + source-bound cited previews (36/36 rank-1 and 12/12 gap refusals on the 112-lesson regression set). |
| **SK-06.8** | Released on demo | [107 bilingual lessons](docs/SK06-release.csv). Replayed all 214 editions and tested rollback on a restored clone. |
| **SK-06.8A** | Complete | [Reviewer suggestions](docs/SK068A.md), editable notes and explicit human decisions on all 106 collected pairs. |
| **SK-06.9A** | Complete in ChessSensei | [Master Ky topic routing](docs/PROGRESS.md#sk-069a--chesssensei-routing-follow-up) for bilingual tactics and puzzle IDs. |
| **SK-06.9B** | Released on demo | [Passage selection and regression results](docs/SK069B.md) for three revised pairs. |
| **SK-06.9C** | Complete in ChessSensei | [Client verification](docs/PROGRESS.md#sk-069c--master-ky-client-follow-up) for evidence, examples and learner address. |
| **SK-06.9D** | Independent grading pending | [Evaluation](docs/SK069D.md) and [two-round reviewer form](evaluations/results/SK069D-review.html). |
| **SK-06.9E** | Released on the private demo, pilot blocked | [Bilingual introductions and Ky results](docs/SK069E.md) and [new reviewer form](evaluations/results/SK069E-review.html). |
| **SK-06.9F** | Submitted scores validated (21/24), reviewer confirmation pending | [Split acceptance criteria](docs/SK069F.md), [submitted summary](evaluations/results/SK069F-submitted-summary.json) and [audit](evaluations/results/SK069F-audit.json). |
| **SK-06.9G** | Personal trial enabled | [Separate loopback-only Academy](docs/SK069G.md) using the released demo. |
| **SK-06.9H** | Deployed on personal trial · Player rollout disabled | [Replay-grounded explanations and interactive `KyReplay` viewer](docs/SK069H.md) verified on 24 regression turns and live Chrome (`8081`). |
| **SK-06.9I** | Technical gate failed · Independent review pending | [60-turn study](docs/SK069I.md) in a disposable copy of the personal trial. Four errors on implicit follow-ups. |
| **SK-06.9J** | Personal trial only | [Continue a cited lesson across turns](docs/SK069J.md) with a fresh lookup in the requested language. |
| **SK-06.9K** | Player rollout blocked | [Acceptance and integration rehearsal](docs/SK069K.md) with separate records for the original run and the candidate. |
| **SK-06.9L** | Ready build passed technical gates · Official release blocked | [106-pair local corpus, teaching patch and 60-turn evaluation](docs/SK069L.md) · [Review form](evaluations/results/SK069L-ready-review.html). |
| **SK-06.9M** | Isolated regression passed · Player rollout disabled | [Ten bilingual regression turns, AI assessment and source review](docs/SK069M.md). |
| **SK-06.9N** | Verified baseline for the SK-07 trial | [60-turn evaluation on 106-pair corpus](docs/SK069N.md) (52/52 target citations, 8/8 abstentions, verified backups). |
| **SK-06.9O** | Personal 8080 enabled | [Local deployment and rollback on 127.0.0.1:8080](docs/SK069O.md) using dedicated read-only corpus DB (`lex-0f0dbf6f04aa40939a06b1ee47a51391`). |
| **SK-06.9P** | Public release ready | [Merged K+L+M+credits UI in ChessSensei, owner-endorsed review, hardened public Compose and TLS proxy](docs/SK069P.md). |
| **SK-07** | Local trial on 8081 | [Shared Academy library](docs/SK07.md) for Ky, Linh, Ma and Huyen. Separate mentor reviews pending. |

### Remaining Work Before Public Host Launch & Next Phase

1. **Public host deployment:** Deploy [`integrations/chesssensei/compose.public.yaml`](integrations/chesssensei/compose.public.yaml) behind TLS ([`Caddyfile.public.example`](integrations/chesssensei/Caddyfile.public.example)) on the target public server with strong secrets, automated backups, and a shared rate limiter if scaling beyond one replica.
2. **Optional corpus expansion:** Record display permissions and complete human bilingual review for the five foundation pairs ([`docs/FOUNDATIONS.md`](docs/FOUNDATIONS.md)), or collect additional unseen Lichess puzzles via SK-06.
3. **SK-07** · Review each new mentor independently before expanding the private trial to 8080 or a public host.

---

## Retrieval Contract (v1.0)

| Endpoint | Expected Behavior |
|---|---|
| `GET /health/live` | `200` while the API process responds (used by Docker Compose healthcheck). |
| `GET /health/ready` | `503` until an active lexical release has at least one readable chunk; `200` when ready. |
| `POST /v1/retrieve` | Authenticated lookup (`Authorization: Bearer <SK_READ_TOKEN>`). Returns `200` with ranked `ok` hits or `no_match`. |
| Unauthenticated / Invalid / Over-limit / Unavailable | `401 unauthorized`, `422 invalid_request`, `429 rate_limited`, or `503 not_ready`. |

- **Frozen contract & fixtures:** [`openapi.json`](contracts/v1/openapi.json) · [`request.json`](contracts/v1/request.json) · [`ok.json`](contracts/v1/ok.json) · [`no_match.json`](contracts/v1/no_match.json) · [`unauthorized.json`](contracts/v1/unauthorized.json) · [`invalid_request.json`](contracts/v1/invalid_request.json) · [`rate_limited.json`](contracts/v1/rate_limited.json) · [`not_ready.json`](contracts/v1/not_ready.json)
- **Operational bounds:** 8 KiB max request body, 32 KiB max response body, 60 requests/min per process for the single service credential, `Cache-Control: no-store`, strict UTF-8 JSON. Never expose `SK_READ_TOKEN` to a browser.
- **Ranking behavior:** Intent-aware lexical ranking ([`docs/CORPUS.md#lexical-ranking-v2`](docs/CORPUS.md#lexical-ranking-v2)) separates topic labels from intents (definition, explanation, defense, example, rules, strategy), preserves Vietnamese diacritics on homographs (e.g., *ngắn* vs. *ngăn*, *chắn* vs. *chặn*, *chồng* vs. *chống*), verifies square/move cues, and abstains (`no_match`) on unsupported requests such as frequency statistics or missing coverage.

---

## Local setup on Windows

Run from the repository root in **PowerShell** with **Docker Desktop** (Linux containers) and **Python 3.11**.

```powershell
if (!(Test-Path .venv)) { py -3.11 -m venv .venv }
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.lock
& $py -m pip check
if (!(Test-Path .env)) { & $py scripts/init_env.py }

docker compose --profile tools config --services
docker compose build knowledge-api
docker compose up -d --wait knowledge-db
docker compose run --rm knowledge-worker alembic upgrade head
docker compose run --rm knowledge-worker alembic current
docker compose up -d --wait knowledge-api
& $py scripts/smoke.py
```

**Configuration notes:**
- `scripts/init_env.py` generates distinct random secrets in `.env` and refuses to overwrite an existing file. See [`.env.example`](.env.example) for supported `SK_*` variables.
- Keep the original PostgreSQL credentials for an existing `knowledge_pgdata` volume (editing `.env` alone does not rotate an initialized Postgres password). Stop with `docker compose down` to retain the volume.
- `scripts/smoke.py` expects an unpublished installation (`live` 200, `ready` 503, anonymous `retrieve` 401, authenticated `retrieve` 503). Verify `alembic current` (`sk065_review`) separately because an unavailable database also produces `503`.

---

## Core Workflows

### Reviewer Dashboard & Paired Publication (SK-06 · SK-06.5 · SK-06.8)
- **Isolated local preview:** `http://127.0.0.1:8093/?lang=en` or `http://127.0.0.1:8093/?lang=vi` (main opt-in service binds to `127.0.0.1:8092`). Sign in as `Admin` with the password initialized via `scripts/init_admin.py`.
- Supports concept-grouped EN/VI browsing, board move replay, side-by-side 4-criterion teaching quality assessment, explicit paired approval, transactional multi-pair publication, cited retrieval inspection, and release rollback.
- Guides: [`docs/DASHBOARD.md`](docs/DASHBOARD.md) · [`docs/SK065.md`](docs/SK065.md) · [`docs/SK068.md`](docs/SK068.md) · [`docs/SK068-results.csv`](docs/SK068-results.csv)

### Import, Document Processing & Automated Chess Collection (SK-05 · SK-06.2–06.4I)
- **Dashboard intake:** Preview and confirm Markdown, PDF, HTML, SK-02 JSON, SK-05 JSONL, and approved URLs with duplicate detection and checkpoint recovery ([`docs/INTAKE.md`](docs/INTAKE.md)).
- **Local processing tools:** Optional DOC/DOCX/TXT/XLS/XLSX/CSV/PGN conversion, EN/VI Tesseract OCR, chapter splitting, Argos translation drafts, multilingual E5 comparison, and Stockfish first-move checks ([`docs/PROCESSING.md`](docs/PROCESSING.md)).
- **Automated feeds & bulk games:** Approved Lichess daily/archive puzzles, Wikipedia/Wikibooks adapters, authorized article lists, streaming JSONL, and partitioned Parquet/DuckDB storage ([`docs/COLLECTION.md`](docs/COLLECTION.md) · [`docs/FEEDS.md`](docs/FEEDS.md) · [`docs/SK064I.md`](docs/SK064I.md)). New registrations default to paused; use `scripts/demo_sk06.py --allow-feeds --allow-web` for an isolated demo.

### Retrieval Inspector & RAG Evaluations (SK-04 · SK-06.6 · SK-06.7)
- **Evaluation reports:** [`docs/SK04.md`](docs/SK04.md) · [`docs/SK041F.md`](docs/SK041F.md) · [`docs/SK066.md`](docs/SK066.md) · [`docs/SK067.md`](docs/SK067.md) · [`evaluations/README.md`](evaluations/README.md)
- **Interactive & tabular artifacts:** Open [`evaluations/results/sk066/index.html`](evaluations/results/sk066/index.html) locally for the EN/VI RAG explorer and inspect [`evaluations/results/sk067/questions.csv`](evaluations/results/sk067/questions.csv) for the 70-question retrieval & excerpt comparison.

---

## Testing and Verification

### Unit, PostgreSQL, and Evaluation Suites

```powershell
$py = '.\.venv\Scripts\python.exe'

# Application unit tests (opt-in PostgreSQL/model tests are skipped on host)
& $py -m pytest -q tests

# Opt-in PostgreSQL 16 integration tests (creates and drops an ephemeral database)
docker compose run --rm -e SK_TEST_POSTGRES=1 knowledge-worker python -m pytest -q -p no:cacheprovider tests/test_postgres.py

# Evaluation protocol and scoring tests (requires evaluation/processing dependencies)
$env:PYTHONPATH = 'src;.venv-check/eval'
& .\.venv-check\Scripts\python.exe -m pytest -q evaluations
```

### Standalone Docker Acceptance Verifiers

Each verifier spins up a disposable Compose project with random credentials, an ephemeral PostgreSQL 16 volume, and automatic cleanup:

```powershell
$py = '.\.venv\Scripts\python.exe'

# SK-01 + SK-02 end-to-end build, migration, persistence, review, publish, and rollback
& $py scripts/verify_sk02.py

# SK-05 10,000-game collection, interruption/resume, DuckDB, and revocation check
& $py scripts/verify_sk05.py --cached

# SK-06 dashboard review, paired publication, rollback, and Playwright Chrome checks
& $py scripts/verify_sk06.py --cached
```

### Optional SK-03 bridge check

This opt-in verifier exercises a trusted local **ChessSensei** checkout alongside a disposable SenseiKnowledge instance using two real HTTP APIs and a deterministic Ky stub (no Ollama required):

```powershell
& .\.venv\Scripts\python.exe scripts/verify_sk03.py --cached --chess-root D:\Game\ChessSensei --python D:\Game\ChessSensei\.venv311\Scripts\python.exe
```

It validates matching `v1` JSON contract pins, outage fallback, legal local gameplay while disconnected, recovery, and saved citation deletion. For an approved deployment only, link both repositories via `compose.knowledge.yaml` on an internal Docker network while keeping both databases isolated and the retrieval flag off until ready.

### Contract & Migration Maintenance

To regenerate the OpenAPI snapshot or inspect migration SQL offline (no database connection required):

```powershell
$env:PYTHONPATH = 'src'
& .\.venv\Scripts\python.exe -m senseiknowledge.cli openapi
& .\.venv\Scripts\python.exe -m alembic upgrade head --sql
```

Always back up PostgreSQL, source permission records, manifests, and `SK_DATA_ROOT` before migrating an existing installation, and verify restore in a disposable environment. Breaking changes to `/v1/retrieve` require a new major route.

---

## Documentation Index

| Category | Documents |
|---|---|
| **Architecture & Tracking** | [`IMPLEMENTATION.md`](IMPLEMENTATION.md) · [`docs/PROGRESS.md`](docs/PROGRESS.md) |
| **Corpus & Operations** | [`docs/CORPUS.md`](docs/CORPUS.md) · [`docs/FOUNDATIONS.md`](docs/FOUNDATIONS.md) · [`docs/COLLECTION.md`](docs/COLLECTION.md) · [`docs/INTAKE.md`](docs/INTAKE.md) · [`docs/PROCESSING.md`](docs/PROCESSING.md) · [`docs/FEEDS.md`](docs/FEEDS.md) |
| **Dashboard & Review** | [`docs/DASHBOARD.md`](docs/DASHBOARD.md) · [`docs/SK064I.md`](docs/SK064I.md) · [`docs/SK065.md`](docs/SK065.md) · [`docs/SK068.md`](docs/SK068.md) |
| **Evaluations & Audits** | [`evaluations/README.md`](evaluations/README.md) · [`docs/SK04.md`](docs/SK04.md) · [`docs/SK041F.md`](docs/SK041F.md) · [`docs/SK066.md`](docs/SK066.md) · [`docs/SK067.md`](docs/SK067.md) · [`docs/SK068-results.csv`](docs/SK068-results.csv) · [`docs/SK069F.md`](docs/SK069F.md) · [`docs/SK069G.md`](docs/SK069G.md) · [`docs/SK069H.md`](docs/SK069H.md) · [`docs/SK069K.md`](docs/SK069K.md) · [`docs/SK069L.md`](docs/SK069L.md) · [`docs/SK069M.md`](docs/SK069M.md) · [`docs/SK069N.md`](docs/SK069N.md) · [`docs/SK069O.md`](docs/SK069O.md) · [`docs/SK069P.md`](docs/SK069P.md) |
