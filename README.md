# SenseiKnowledge

[SK-06.8 · bilingual approval and release](docs/SK068.md) adds explicit paired approval and transactional publication from the dashboard. The [inventory](docs/SK068-results.csv) covers 112 lesson pairs. Human review of the 106 collected pairs is pending.

[SK-06.7 · retrieval and cited previews](docs/SK067.md) adds EN/VI lesson excerpts and abstention to the private retrieval inspector. See the [70-question comparison](evaluations/results/sk067/questions.csv). The Ky pilot remains disabled.

[SK-06.6 · RAG evaluation](docs/SK066.md) compares the active release with isolated lexical and hybrid trials. Open the [EN/VI question explorer](evaluations/results/sk066/index.html) locally. Both candidates failed the release criteria.

[SK-06.5 · teaching quality and bilingual assessment](docs/SK065.md) describes the latest v3 lessons, the priority queue and the review workflow.

[SK-06.4I · bilingual chess enrichment and quality report](docs/SK064I.md) covers the first 100 puzzles, Wikimedia reference lessons and review priorities.

Independent private retrieval service for ChessSensei. [Progress](docs/PROGRESS.md) tracks the milestones in [IMPLEMENTATION.md](IMPLEMENTATION.md). See the [SK-02 operator guide](docs/CORPUS.md) for import, chess validation, permission records, review, publication and rollback. Both seed translations are drafts. No model, game server, embedding index or ChessSensei credentials are needed.

## Local setup on Windows

Use PowerShell from the repository root with Docker Desktop running Linux containers and Python 3.11. Create a fresh virtual environment if needed. An existing 3.11 environment can be reused.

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

The initializer generates separate random credentials and refuses to overwrite an existing file. Set the host data directory and port in `.env` before starting. Use only SK-specific environment variables. Shell values override the file. Keep the original DB credentials for a persistent volume. Editing the file alone cannot rotate an initialized Postgres password.

Only the API binds to the host at `127.0.0.1:8091`. The on-demand worker shares the API image and mounts `SK_DATA_ROOT` at `/data`. Store bulk inputs, checkpoints and generated indexes outside Git. The default data root is `D:/Data_Mining/SenseiKnowledgeData`. The private database uses project volume `knowledge_pgdata`. Stop with `docker compose down` to retain it.

## Expected behavior

| Request | Result |
|---|---|
| GET /health/live | 200 while the process responds. Compose uses this probe. |
| GET /health/ready | 503 until a published active lexical release has a readable member chunk. |
| POST /v1/retrieve without a valid bearer token | 401 unauthorized |
| Valid authenticated request before publication or during DB outage | 503 not_ready |
| Invalid authenticated input or excessive requests | 422 invalid_request or 429 rate_limited |

The smoke check expects an unpublished installation. Verify `alembic current` separately because an unavailable DB also produces 503. A readable release returns 200 with ranked lexical hits or `no_match`. A withdrawn source cannot contribute hits even after rollback.

SK-04.1B adds [intent-aware lexical ranking](docs/CORPUS.md#lexical-ranking-v2) inside the existing v1 query field. With only the opening seed, a defensive request returns `no_match`. The [SK-04.1C review guide](docs/FOUNDATIONS.md) covers ten additional EN/VI drafts on defending against Scholar's Mate and identifying, stopping or supporting a passed pawn. They require separate review and publication.

See the [OpenAPI snapshot](contracts/v1/openapi.json), [request](contracts/v1/request.json), [illustrative evidence](contracts/v1/ok.json) and [empty response](contracts/v1/no_match.json). The browser must never receive the service token. Send UTF-8 JSON with a fresh opaque request ID and a short topic in English or Vietnamese. Resolve language, privacy and competition policy in the calling backend. Exclude raw messages, positions, identifiers and cookies. The server validates the request shape. It cannot determine whether arbitrary prose contains private information.

Local limits are 8 KiB per request, 32 KiB per response and 60 requests per minute for the single service credential per process. Use a shared limiter before adding replicas. The local API uses read-only sessions with the bootstrap DB account. Provision a restricted SELECT role separately from the migration owner before deployment. Keep network exposure private and use HTTPS across hosts.

## Verification and contract maintenance

### SK-06.4 automated chess collection

Follow the [automated collection guide](docs/FEEDS.md) for Lichess, Wikipedia, Wikibooks, authorized article lists and large JSONL sources. New registrations default to paused. Use `scripts/demo_sk06.py --allow-feeds --allow-web` for the isolated demo with both opt-in features available. The project and SK-07 mentor roadmap focus on chess only.

### SK-06.3 document processing and reviewer tools

Use the [processing guide](docs/PROCESSING.md) to install local models and try Word, TXT, Excel, CSV, PGN or OCR. Chapter splitting and bilingual metadata suggestions feed the SK-06.2 preview. Reviewers can request translation drafts, compare eligible lessons with multilingual E5 and inspect the first move of a chess example with Stockfish.

### SK-06.2 data import

Open **Import data** in the dashboard to preview and confirm Markdown, PDF, HTML, JSON or JSONL inputs. See the [import guide](docs/INTAKE.md) for a bilingual example, approved URL imports, rights checks, duplicate detection, checkpoints and manual translation.

### SK-06 reviewer dashboard

Switch the local preview between [English](http://127.0.0.1:8093/?lang=en) and [Vietnamese](http://127.0.0.1:8093/?lang=vi). Follow the [translation workflow](docs/DASHBOARD.md#switch-languages-and-publish-a-translation-pair) to compare sibling lessons and publish an approved pair in one release.

Use the [dashboard guide](docs/DASHBOARD.md) for the isolated preview on port 8093, the main private reviewer service on port 8092, scheduled collection and browser acceptance. Both the admin and schedule profiles are opt-in. Sign in as `Admin` with the password configured for that installation. The v1 read contract is unchanged.

Run `& $py scripts/verify_sk06.py --cached` with Chrome and the optional Playwright package to test the review, publication and rollback flow against a disposable PostgreSQL database.

### SK-05 collection

Read the [collection guide](docs/COLLECTION.md) for source approval, JSONL datasets, text PDFs, individual HTML articles, checkpoints, rejected rows, game aggregates and revocation. The worker stores managed snapshots and partitioned Parquet in the external data root. Only the optional `knowledge-collector` service enables web acquisition by default. The current Alembic head is `sk065_review`. Back up existing data before migration.

Run `& $py scripts/verify_sk05.py --cached` for an isolated 10,000-game Docker acceptance check. It uses generated inputs and simulated approvals. No external site or ChessSensei installation is needed.

### SK-04 evaluation

Read the [original results](docs/SK04.md), [SK-04.1F bilingual follow-up](docs/SK041F.md) and [reproduction and review instructions](evaluations/README.md). No tested arm passed all quality gates. Keep the Ky flag disabled. The hybrid experiment uses temporary pgvector storage and separate optional dependencies. The default API remains lexical.

### Optional SK-03 bridge check

This opt-in command runs code from a trusted local ChessSensei checkout. Prepare Python 3.11 environments in both projects and start Docker Desktop. The default service remains standalone. The verifier compares the v1 JSON fixtures, runs the SK-01 and SK-02 checks and starts two real HTTP APIs. A deterministic Ky stub replaces Ollama during this test. Use only the test script for simulated reviews.

```powershell
& .\.venv\Scripts\python.exe scripts/verify_sk03.py --cached --chess-root D:\Game\ChessSensei --python D:\Game\ChessSensei\.venv311\Scripts\python.exe
```

The temporary knowledge project uses a random loopback port, separate token and disposable PostgreSQL volume. ChessSensei uses a temporary account database. The test simulates an unreachable endpoint, plays a legal local move, restores retrieval and verifies saved reference deletion. Its release ID is not a production release.

For an approved deployment only, use the optional network overrides in both repositories following ChessSensei's docs/KNOWLEDGE.md. Leave both database services on their own project networks. The retrieval flag defaults to 0 and Ollama's existing endpoint remains unchanged.

### Standalone checks

For a self-contained SK-01 and SK-02 acceptance run from the project root, use the prepared Python 3.11 environment with Docker Desktop available.

```powershell
& .\.venv\Scripts\python.exe scripts/verify_sk02.py
```

This builds the local service image without the build cache, creates a random Compose project with its own PostgreSQL volume and temporary credentials, runs the full suite including the PostgreSQL test, migrates the database and verifies a stored marker after recreating the DB container. It then probes the API on a dynamic loopback port. Cleanup removes the disposable project's containers and volume. Only the final success message confirms all checks passed.

For individual tests, use the following commands from the local setup environment.

```powershell
& $py -m pytest -q
docker compose run --rm -e SK_TEST_POSTGRES=1 knowledge-worker python -m pytest -q -p no:cacheprovider tests/test_postgres.py
```

The opt-in tests require a dedicated PostgreSQL 16 instance and CREATEDB permission. Each creates a random test database, upgrades it, exercises the API, downgrades and drops only that database. The default suite skips these tests. The SK-02 verifier also drives interactive review with simulated answers in its disposable project and checks both languages over HTTP.

To refresh the snapshot after a reviewed contract change, run the following from the root. No DB connection is needed. Review the changes against all JSON fixtures and rerun tests. Breaking changes require a new major route.

```powershell
$env:PYTHONPATH = 'src'
& $py -m senseiknowledge.cli openapi
& $py -m alembic upgrade head --sql
```

Before migrating an existing installation, back up PostgreSQL, permission records and manifests and verify a disposable restore. Downgrading this first revision removes all corpus tables. Keep ChessSensei disconnected through SK-02.
