# SenseiKnowledge progress

Updated 2026-12-29. [Setup and verification commands](../README.md) · [Design](../IMPLEMENTATION.md) · [Contract v1.0](../contracts/v1/openapi.json)

| Phase | State | Exit criteria and next work |
|---|---|---|
| SK-01 | Complete | Contract v1.0 frozen. Both cached and clean Docker acceptance runs passed on PostgreSQL 16.11. |
| SK-02 | Complete | Repeatable local imports, review, rights checks, lexical retrieval and withdrawal passed in disposable PostgreSQL. Real publication requires a permission record and human decisions. |
| SK-03 | Complete | V1 contract pin, optional Ky integration and two-API outage checks passed. The pilot remains disabled by default. |
| SK-04 | Evaluation complete, release blocked | [Measured results](SK04.md). Keep lexical for experiments and the Ky pilot off. No arm passed all gates. |
| SK-05 | Planned | Approved collectors, resumable batches, quarantine, partitioned bulk storage and revocation. |
| SK-06 | Planned | Reviewer dashboard, schedules, evidence inspection and rollback. |
| SK-07 | Planned | Evaluate each new mentor and domain independently. |

## SK-04 handoff

Evaluated 2026-12-29. Protocol sk04-v1, synthetic corpus sk04-original-v1, contract v1.0. [Reproduction](../evaluations/README.md) and [scores](../evaluations/results/v1/summary.json).

- Ran Qwen3 1.7B locally for 36 synthetic turns across off, lexical and E5 hybrid. Lexical release lex-4e0ca9e4c2f54722b8ee06aacb65acd1 reached 14/14 recall@3 and hybrid release lex-4c5810fdfec84a27a5cb0cf1d1e38202 reached 5/14. Four coverage gaps were handled correctly by both retrievers. The separate BGE-M3 retrieval diagnostic reached 10/14.
- Assistant grading found 5/12 supported turns off, 4/12 lexical and 3/12 hybrid. No strategy qualifies for automatic use. Human bilingual review and fresh held-out cases are still needed before any deployment decision.
- Verified score reproducibility, safety checks for stale indexes and revoked permissions, 47 service tests and the two-API SK-03 regression on disposable release lex-0cc383f34ad4428aaa311a33045d708d. No production model, database, flag or network configuration changed.
- Next priorities are correcting ambiguous lesson matches, adding reviewed defensive content and verifying generated claims. SK-05 remains separate from enabling automatic replies.

## SK-03 handoff

Accepted 2026-12-29. Contract v1.0 and knowledge head sk02_corpus are unchanged. ChessSensei uses migration d91ea72b0403 after c391a8e42f10.

- Added the optional internal Compose network override and the [two-API verifier](../README.md#optional-sk-03-bridge-check). The standalone services have no cross-project startup dependency.
- Ran the verifier with --cached against the local ChessSensei checkout. V1 JSON pins matched. Temporary release lex-25edf4075b4640c38e5cb8867b852b7e passed guest VI and signed-in EN retrieval, citation checks, disconnection, a local game move, recovery and history deletion. Both API processes ran with a simulated teacher. An earlier repeat fell back on recovery. After reusing the TLS context the run passed with the 1.2-second deadline unchanged. This is a functional check, not a latency benchmark.
- SenseiKnowledge passed 47 tests. ChessSensei passed 164 backend and 19 frontend tests, the production build and EN/VI keyboard checks in desktop and mobile Chrome layouts. Existing Starlette/AnyIO and frontend bundle size warnings remain.
- All test data was disposable. No live deployment or publication. Next, freeze bilingual queries and evaluate retrieval-off, lexical and hybrid behavior in SK-04.

## SK-02 handoff

Accepted 2026-12-29. [Operator guide](CORPUS.md) · Alembic head `sk02_corpus` · Retrieval v1.0 unchanged.

- Added bounded UTF-8 JSON and Markdown imports, stable batch and revision identifiers, original digests, source grants, expiry, quarantine, review hints and recorded decisions. The PGN validator supports a single standard SAN main line. Legal UCI replay records SAN, final FEN and the side to move.
- Publication atomically updates chunks, a PostgreSQL GIN index, release membership, provenance and the active pointer. Search filters by current rights, domain, language and revision. Rollback still honors withdrawal and revocation. Ranking thresholds are provisional until SK-04.
- Ran `python scripts/verify_sk02.py --cached` with Docker and PostgreSQL 16.11. All 47 tests passed, including five PostgreSQL tests. No skips or expected failures. One upstream Starlette/AnyIO deprecation warning remains. The separate Windows run of `python -m pytest -q` passed 42 tests and skipped the five opt-in database tests.
- The disposable CLI and HTTP check imported the seed twice, simulated a display grant and two reviews, published, reimported unchanged files, matched the v1 Vietnamese fixture, checked English retrieval, withdrew only Vietnamese and revoked the full source. Additional tests covered invalid PGN, malformed content, denied storage, missing or expired rights, duplicate warnings, revision conflicts, weak queries, interrupted publication and rollback.
- Test credentials, approvals and releases were confined to ephemeral projects. The checked-in EN/VI drafts remain unpublished. No persistent database migration, live publication, deployment or ChessSensei change was performed. The next development phase is SK-03, beginning with the offline client contract.

## SK-01 handoff

### Accepted on 2026-12-29

- Both `python scripts/verify_sk01.py --cached` and `python scripts/verify_sk01.py` finished with `SK-01 acceptance checks passed`. Docker Engine 29.9.3 and Buildx 0.38.1 were available. The clean image passed pip check.
- Each container run had 27 passing tests, zero skips and one strict expected failure for SK-02 opening retrieval. Starlette emitted one AnyIO deprecation warning.
- PostgreSQL 16.11 passed upgrade from empty, synthetic release readiness, authenticated no-match and downgrade. The migration head `sk01_foundation` and a stored marker survived database container recreation.
- The live API returned 200 for liveness, 503 for readiness before publication, 401 for missing credentials and 503 not_ready for authenticated retrieval without a release. Both isolated projects cleaned up their containers, private volumes and networks.
- No corpus was published. The next milestone is SK-02. ChessSensei remains disconnected.

## Earlier attempts (resolved)

### Host retry and worker diagnostics

- The owner's Windows run built the image with pip check and started a healthy PostgreSQL 16.11 container. A KeyboardInterrupt occurred while waiting for the worker command. The temporary database, volume and network were removed. No pytest result was reported. Migration, persistence and container HTTP checks remain unverified.
- Git now recognizes the standalone repository on main with no commits. Docker Engine remains inaccessible from the agent session.
- Retry with `python scripts/verify_sk01.py --cached`. The verifier prints each Compose command, runs the worker non-interactively with a 180-second timeout and shows individual test results. Cached builds still check for changed files. Only the final success message closes the acceptance run.

### Acceptance retry on 2026-12-29

- Rechecked Docker Engine, Buildx and Git. The session denied access to the Docker Desktop Linux pipe, the Buildx lock and creation of `.git`. Sandbox approval prompts were disabled. No containers or Git metadata were created.
- Ran `.venv-check\Scripts\python.exe scripts/verify_sk01.py`. Compose configuration passed, including a loopback-only dynamic API port and a project-scoped volume. The build stopped at the Buildx lock before PostgreSQL started.
- Ran `.venv-check\Scripts\python.exe -m pytest -q -rsx`. 26 tests passed, the PostgreSQL integration test skipped and the SK-02 opening test failed as expected. Alembic reported one head (`sk01_foundation`) and generated upgrade and downgrade SQL offline.
- Strengthened the smoke check to require HTTP 200, the exact liveness body and no-store caching. With a real local Uvicorn process and an intentionally unavailable database, the HTTP checks passed (live 200, ready 503, anonymous retrieval 401, authenticated retrieval 503). This does not establish that a migrated database is readable.
- Keep SK-01 open until the isolated acceptance command completes with Docker access. Verify Git initialization separately before tagging.

### Follow-up verification

- Installed the updated lock into a fresh Windows Python 3.11 environment (`.venv-check`) from cached wheels with no network access. Updated annotated-doc, Mako and MarkupSafe and removed unused sniffio. Dependency checks passed. The suite returned 26 passed, one PostgreSQL skip and one expected SK-02 failure, with the Starlette deprecation warning. Both Alembic SQL generation directions passed again.
- Extended the PostgreSQL test with an active synthetic release to distinguish a successful empty lookup from a failed database query. Added `python scripts/verify_sk01.py` for the isolated build, migration, persistence and HTTP checks.
- The acceptance run passed Compose configuration validation and stopped at the Docker Buildx lock with access denied. Docker engine access and creation of the Git metadata directory were also denied. PostgreSQL execution, container persistence, Docker HTTP checks and Git tagging remain open. No SK-01 release has been declared.

### Initial implementation

- Python 3.11, FastAPI, SQLAlchemy 2, psycopg 3, Alembic head `sk01_foundation`, PostgreSQL 16.11 and a separate dependency lock. Eight tables cover source rights, import identity and checkpoints, bilingual documents, revisions, chunks, examples, releases and membership.
- Three routes, a private authenticated HTTPX test client, stable error fixtures and EN/VI draft lessons. No release has been published. The example release `fixture-r1` exists only in tests. No reviewer or permission record has been invented.
- Compared ChessSensei dependencies, Compose configuration, coach routing, language resolution, mentor facts and Ky lesson selection. Its Alembic head was `b279d33a121a`. No changes were made there. Its backend retains ownership of policy, prompts and sessions.
- Ran `python -m pip check`, `python -m pytest -q` (26 passed, one opt-in PostgreSQL skip, one strict expected failure), `python -m alembic heads`, offline upgrade and downgrade SQL generation and `docker compose --profile tools config --services`. Starlette emitted an AnyIO deprecation warning. Replayed the seven legal plies through Qxf7#. Confirmed the expected failure with `--runxfail`.
- A local Uvicorn HTTP smoke check with an unreachable database passed for liveness, readiness, unauthorized and authenticated requests. SQLite exercised the release selection query only. Docker engine access was denied, so no container build or live PostgreSQL migration has been verified. Local tests used independently copied package files from the existing Python 3.11 installation because package network access was unavailable. A clean lock install still needs verification.
- Git initialization was denied by workspace permissions. The snapshot and files are present locally, pending version control. No cross-project network, deployment, model calls or retrieval adapter were enabled.
