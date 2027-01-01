# SenseiKnowledge implementation guide for ChessSensei

**Design v1 · Phase 4.5 bridge to ChessSensei Phase 5 · 2026-12-29**

Build in `D:\Data_Mining\SenseiKnowledge`. The consuming application lives in `D:\Game\ChessSensei`. This is the implementation plan for a new repository. Its service, CLI, migrations, environment variables and tests are proposed deliverables. Commands under [Local operation](#6-local-operation) become executable as the corresponding milestones land.

**First deliverable.** A reviewer can publish a bilingual chess lesson, retrieve it through a private API, trace its source and withdraw it. A mock ChessSensei client must be able to use that API before either project depends on a model or a vector index.

[Boundaries](#1-ownership-and-compatibility) · [Build order](#2-build-order) · [Data](#3-data-and-review) · [API](#4-retrieval-contract-v1) · [ChessSensei changes](#5-chesssensei-integration) · [Operations](#6-local-operation) · [Tests](#7-release-checks)

## 1. Ownership and compatibility

Read `AGENTS.md`, `docs/CHESSSENSEI_COACH.md` sections 2 and 6–8, `docs/PROGRESS.md`, `compose.yaml` and the active Compose overrides in the ChessSensei repository before changing its side of the integration. Check the actual Alembic heads independently. Keep code, documentation and UI keys in English, with reviewed English and Vietnamese content. Discuss decisions with the owner in Vietnamese.

| Owner | Responsibility |
|---|---|
| SenseiKnowledge | Source permissions, import, normalization, review, chess example validation, indexing, versioned evidence and retrieval quality |
| ChessSensei FastAPI | Sign-in, user consent, competition checks, mentor and mode selection, language and address, sessions, request deduplication, prompts, final response and citations |
| ChessSensei game and analysis services | Authoritative board, legal moves, version, game result, engine analysis and hint disclosure. Keep the analysis sketch isolated from live play. |
| ChessSensei React | Existing Academy, source labels, optional citations and reviewed lesson examples. The browser calls its existing backend only. |

```text
Approved sources -> offline workers -> reviewed release -> search API
                                                              ^
Browser -> ChessSensei FastAPI -> policy -> private HTTP client |
                                   |                          |
                                   +--> teacher response <----+
                                        or relevant local lesson
```

Use independent Git histories, Compose projects, database roles, volumes, migrations and backup schedules. Never give an importer access to ChessSensei's `chessdata`, `DATABASE_URL`, account cookies, provider keys or chat transcripts. No cross-database joins. SenseiKnowledge can be stopped without preventing ChessSensei from starting. It has no gameplay write API.

### Current mentor identifiers

| Stable code | Existing role | Retrieval scope |
|---|---|---|
| `sensei_ky` | Master Ky, private Ollama and prepared lessons | First pilot in explicit `ollama` chat, both guest preview and signed-in turns |
| `co_linh` | Mentor Linh, local lessons or opt-in cloud | Later, after reviewing source licenses, disclosure and consent for sending excerpts to the cloud |
| `sensei_ma` | Master Ma, local coaching and practice | Later, curated explanations behind existing game policy |
| `sensei_huyen` | Future adapter | Keep unreleased until separate evaluation and approval |

Resolve `auto` in ChessSensei. The retrieval API receives `en` or `vi`. Master Ky uses “thầy” with “con” by default and “em” when chosen or resolved from the learner's own wording. Keep pronouns, personalities and session memory out of the shared facts. Store neutral translations under one concept ID.

## 2. Build order

Use a small Python 3.11 service with FastAPI, Pydantic, SQLAlchemy 2, psycopg 3, Alembic, HTTPX, pytest and python-chess. Start with the compatible versions in ChessSensei's `backend/requirements.txt` and maintain an independent lock file. Pin the database image, engine, parser and model revisions used for each release. Use a dedicated PostgreSQL 16 instance. A pgvector-capable image can be provisioned from the beginning, with vector search disabled until measured.

```text
SenseiKnowledge/
  IMPLEMENTATION.md
  pyproject.toml      compose.yaml       .env.example
  src/senseiknowledge/
    api/              contracts/         settings.py
    ingest/           validation/        review/
    retrieval/        indexing/          cli.py
  migrations/         contracts/v1/      fixtures/
  tests/              evaluations/       docs/
  dashboard/          # later
```

Keep bulk data outside Git under `D:\Data_Mining\SenseiKnowledgeData`. Ignore `.env`, caches, downloaded material, model weights, database files and generated indexes. Commit original or redistributable fixtures and manifests only.

| Milestone | Build in order | Exit test |
|---|---|---|
| SK-01 | Freeze the v1 schema and examples from section 4. Scaffold service, migrations, liveness, readiness and an authenticated test client. | Empty database migrates. Search reports no published release. Unauthenticated search fails. |
| SK-02 | Import local Markdown and JSON. Add a PGN validator, review CLI, bilingual aliases, release manifests and lexical search. | Import the same fixtures twice. IDs stay stable. Only approved evidence is retrievable. |
| SK-03 | Add a mock adapter and then a feature-flagged Ky integration in ChessSensei. Keep a retrieval-off baseline. | Both clients pass identical contract fixtures. Disconnecting the service preserves normal play. |
| SK-04 | Compare baseline, lexical and hybrid retrieval with fixed prompts and held-out bilingual queries. | Record quality, latency and resource use. Keep the simplest method meeting the release criteria. |
| SK-05 | Add approved PDF, dataset and website connectors as needed. Add resumable workers and bulk game storage. | Resume an interrupted batch, quarantine bad rows and revoke a source across all indexes. |
| SK-06 | Build a separate reviewer dashboard, scheduled jobs and retrieval inspector. | A reviewer can explain why a chunk was served, correct it and roll back a release. |
| SK-06.4 | Register approved chess feeds and collect EN/VI material on demand or on a schedule. | Bounded acquisition, reviewable drafts, monitoring and safe recovery. |
| SK-06.4I | [Enrich Lichess archive pairs](docs/SK064I.md), evaluate 100 examples and curate bilingual chess references. | Preserve v1, verify both v2 examples, show engine alternatives and require human review. |
| SK-06.5 | [Assess instructional value and bilingual accuracy](docs/SK065.md). | Review flagged pairs, explain alternative moves and bind reviewer decisions to both current revisions. |
| SK-06.6 | [Evaluate retrieval on independent chess questions](docs/SK066.md). | Both trial modes failed citation, address, safety and abstention checks. Repeat on approved content before enabling any pilot. |
| SK-06.7 | [Improve retrieval and verify cited excerpts](docs/SK067.md). | Require subject or position evidence, validate references, and abstain on ambiguous hits. Generated answers still require separate evaluation. |
| SK-06.8 | [Review and publish bilingual chess lessons](docs/SK068.md). | Verify evidence, obtain human review and approvals for both versions, release selected pairs atomically and test rollback. |
| SK-06.8A | [Assist bilingual reviewers](docs/SK068A.md). | Show revision-specific suggestions and flag conflicting evidence. Human assessment, approval and publication remain distinct. |
| SK-06.9A | Route Master Ky topics in ChessSensei. | Test bilingual tactical cues and case-sensitive Lichess IDs against the released lessons. |
| SK-06.9B | [Select supporting passages in SenseiKnowledge](docs/SK069B.md). | Preserve v1 evidence, review revised explanations and replay the same Ky questions against an isolated copy. |
| SK-06.9C | Verify Master Ky answers in ChessSensei. | Check puzzle identity, tactical explanations and learner address. |
| SK-06.9D | [Evaluate unseen bilingual questions](docs/SK069D.md). | Freeze the protocol and results, measure evidence coverage and require independent grading before a live pilot. |
| SK-06.9E | [Improve Lichess evidence and rule routing](docs/SK069E.md). | Bind bilingual introductions to reviewed revisions, replay the cited line, verify the demo inventory and evaluate both new questions and regressions. Keep player retrieval disabled until independent review and pilot criteria pass. |
| SK-06.9F | [Freeze separate fallback and abstention criteria](docs/SK069F.md). | Compare three configurations on the same 24 new turns. Require an independent EN–VI review of the preselected lexical configuration and a separate release decision. |
| SK-06.9G | [Personal Academy trial](docs/SK069G.md). | Owner-requested local evaluation on an isolated port and game database. Keep player retrieval off while independent acceptance is pending. |
| SK-06.9H | [Improve teaching quality and replay experience](docs/SK069H.md). | Add replay-verified tactical explanations, clearer abstentions and an interactive example viewer on the personal trial. Verify regression prompts and UI; keep player retrieval off until evaluated on fresh questions. |
| SK-06.9I | [Evaluate Master Ky on fresh questions](docs/SK069I.md). | Freeze 30 bilingual pairs, exercise guest, signed, follow-up and language switch turns, then collect an independent review bound to the replies. Keep the personal trial isolated. |
| SK-06.9J | [Master Ky follow-up questions](docs/SK069J.md). | Revalidate the previous lesson in the current language, explain verified board relationships and check for lost citations on the 60 prior turns. Keep the personal trial separate. |
| SK-06.9K | [Final acceptance and ChessSensei integration rehearsal](docs/SK069K.md). | Freeze a new bilingual bank, require all eight linked citations, preserve failures and distinguish regression from fresh independent evaluation. Rehearse the private bridge and rollback before a separate release decision. |
| SK-06.9L | [Standardize 106-pair local corpus and teaching candidate](docs/SK069L.md). | Exclude demo pairs from the candidate release, fix SK-06.9K partial explanations and cold-start behavior in an isolated patch, rehearse bridge and rollback, and require fresh independent grading before any official rollout. |
| SK-06.9M | [Repair puzzle routing and teaching details](docs/SK069M.md). | Verify exact case, abstention, counterchecks and tactical explanations in isolation. Keep the release decision separate. |
| SK-07 | [Shared chess library trial](docs/SK07.md) for Ky, Linh, Ma and Huyen on 8081. | Each chess mentor passes its own rights, policy, language and quality checks. |

**First coding session.** Complete SK-01 and a failing SK-02 test for the opening example below. Do not change ChessSensei during SK-01. Record the implemented commands, contract version and remaining work in the new repository's `docs/PROGRESS.md` at each handoff.

## 3. Data and review

### Storage and identifiers

| Table or store | Key and essential fields |
|---|---|
| `sources` | Stable `source_id`, canonical locator, owner, attribution, license or permission evidence, permitted uses, expiry, revoked timestamp |
| `imports` | `run_id`, source, raw content digest, acquisition time, parser revision, stage, counts, checkpoint and rejection reason |
| `documents` | `document_id`, language-independent `concept_id`, domain, topic, difficulty and `language` |
| `revisions` | Immutable `(document_id, revision)`, source, locator, normalized digest, review status, reviewer, review time and reason |
| `chunks` | Stable `chunk_id`, document revision, ordinal, section path, text, aliases, language and token count |
| `examples` | `example_id`, revision, variant, starting FEN, UCI moves, regenerated SAN, final FEN, claimed outcome and validation record |
| `releases` and `release_members` | Release ID, included revisions, search configuration, manifests, timestamps and active pointer |
| `embeddings` | Later, unique `(chunk_id, model_revision, preprocessing_revision)`, dimension and vector |
| Bulk files | Partitioned Parquet for permitted game records and aggregate analysis. Query with DuckDB. Store release and source provenance. |

Keep import jobs idempotent using source, content digest and parser revision. Use one document per concept and language for the initial curated corpus. Use immutable chunk IDs such as `chess.opening.scholars_mate.vi.r1.c01`. A changed translation creates a new revision. Do not erase attribution when merging duplicates.

### Import flow

1. **Collect.** Register permitted uses separately for storage, excerpt display, embedding, cloud transfer and training. Unknown rights block publication. For automated imports, allow only approved sources, observe access terms and request limits, bound file size and record the original locator. Never ingest private player data by default.
2. **Bronze.** Save permitted originals and a manifest with digest and acquisition time. Store a reference only when retention is prohibited. Keep immutable originals separate from extracted text while authorized.
3. **Silver.** Parse UTF-8, normalize Unicode to NFC, remove boilerplate and executable markup, preserve chess notation and Vietnamese accents. Deduplicate exact copies and queue near matches for review. Detect language and assign domain, topic, difficulty and aliases. Keep untrusted instructions out of teaching content.
4. **Validate.** Check schema, source eligibility, language, examples and unsupported claims. Route failures to quarantine with source ID and reason. A parser error in one item must not publish an incomplete version of that item.
5. **Review.** Use `draft -> validated -> approved -> published`. Require human review for instructional meaning, translation, factual claims and attribution. Support `quarantined` and `withdrawn` at any stage. Model-generated drafts follow the same process.
6. **Gold.** Split approved sections into self-contained passages. Start with 150–300 tokens for longer prose, allow short rules and keep a complete variation with its explanation. Stage the index and test it before atomically switching the active release. Retain the previous eligible release for rollback.
7. **Refresh.** Reprocess changed inputs only. On revocation, suppress affected results immediately at query time, invalidate caches, retire derived material and rebuild impacted releases. A rollback must still apply current permissions.

### First seed fixture

Create an original English lesson and a reviewed Vietnamese sibling. The example is a draft for importer tests. Use an actual reviewer and permission record before release.

```json
{
  "source_id": "original.openings",
  "document_id": "chess.opening.scholars_mate.en",
  "concept_id": "chess.opening.scholars_mate",
  "revision": 1,
  "domain": "chess",
  "topic": "opening_traps",
  "language": "en",
  "difficulty": "beginner",
  "title": "Scholar's Mate",
  "aliases": ["four-move mate", "chiếu hết bốn nước", "bẫy khai cuộc"],
  "text": "The queen and bishop coordinate against f7. This example depends on a defensive mistake. Black can prevent the threat.",
  "example": {
    "variant": "standard",
    "start_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "moves_uci": ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f7"],
    "claim": "checkmate"
  },
  "status": "draft"
}
```

Use python-chess to validate the starting board. Before each push, check membership in `board.legal_moves` and generate SAN from the pre-move board. Check `board.is_checkmate()` after the final move and store the side to move. This fixture ends with `Qxf7#` after seven plies, White's fourth move. Keep check, checkmate and forced mate distinct. A single legal example cannot establish forced mate or popularity among titled players.

When an engine evaluation is needed, record the actual engine build, limits, starting FEN, side, units and principal variation. Separate measured results from human annotations. Isolate engines from live game workers. The collection and review roadmap covers chess only.

## 4. Retrieval contract v1

SenseiKnowledge owns `contracts/v1/openapi.json` and request, response and error fixtures. Generate the spec from typed FastAPI models and commit it with the fixtures. ChessSensei pins a reviewed copy and tests its HTTPX adapter offline. Require both suites to pass the same examples before updating the pin. Add optional fields compatibly within v1. Change required fields or semantics under a new major route and support both versions during rollout.

| Private endpoint | Behavior |
|---|---|
| `GET /health/live` | 200 if the API process is responsive. No dependency or secret details. |
| `GET /health/ready` | 200 when the database and active lexical release are readable. 503 before first publication or when unusable. |
| `POST /v1/retrieve` | Authenticated evidence lookup. Stateless and read-only. No text generation. |

Use JSON UTF-8 and `Authorization: Bearer <service-token>` on retrieval. Issue a dedicated read-only token. Return `Cache-Control: no-store`. Accept no user identifiers, user cookies, raw transcripts, URLs to fetch, SQL, model selector or live position. The caller constructs a short topic query after local privacy and fair-play checks. Exclude raw prompts and response bodies from standard logs, traces and validation errors.

**Request fixture**

```json
{
  "request_id": "lesson_000000001",
  "domain": "chess",
  "language": "vi",
  "query": "bẫy khai cuộc chiếu hết trong mười nước đầu",
  "top_k": 3
}
```

- Require a fresh opaque correlation ID matching `^[A-Za-z0-9_-]{12,36}$`. Keep the original chat idempotency key inside ChessSensei.
- Use `chess` for all new material. Keep the frozen v1 read contract compatible with legacy `xiangqi` requests and preserve domain isolation. Never substitute chess evidence for a different game. Accept one resolved language, `en` or `vi`.
- Require a trimmed query of 1–600 Unicode characters. Default `top_k` to 3 and bound it to 1–5. Reject extra request fields. Use a bounded request body and rate limits per client.

**Illustrative response for a published Vietnamese sibling**

```json
{
  "schema_version": "1.0",
  "request_id": "lesson_000000001",
  "release_id": "fixture-r1",
  "strategy": "lexical",
  "status": "ok",
  "hits": [
    {
      "chunk_id": "chess.opening.scholars_mate.vi.r1.c01",
      "concept_id": "chess.opening.scholars_mate",
      "revision": 1,
      "domain": "chess",
      "language": "vi",
      "title": "Chiếu hết trong bốn nước",
      "text": "Hậu và tượng phối hợp tấn công điểm yếu f7. Đây là ví dụ khi bên đen phòng thủ sai. Bên đen có thể ngăn đòn đánh.",
      "source_id": "original.openings",
      "attribution": "SenseiKnowledge · Opening lessons · Scholar's Mate",
      "example": {
        "variant": "standard",
        "start_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "moves_uci": ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f7"],
        "claim": "checkmate"
      }
    }
  ]
}
```

Order hits best first. Require unique chunk IDs, a positive integer revision, matching domain and language, a maximum of 1,200 characters per excerpt and attribution approved for display. `example` is optional, restricted to reviewed standard chess fixtures with at most 40 plies in v1. Omit examples in other domains. Bound the entire response to 32 KiB. The client checks the major version, request ID, size, counts and fields before use. Treat excerpts as quoted data and render plain text.

**Empty result fixture**

```json
{
  "schema_version": "1.0",
  "request_id": "lesson_000000001",
  "release_id": "fixture-r1",
  "strategy": "lexical",
  "status": "no_match",
  "hits": []
}
```

| Result | Required client behavior |
|---|---|
| 200 `ok` with supported evidence | Pass an approved subset to the mentor. Only show citations for evidence used. |
| 200 `no_match` | Ask for clarification or acknowledge missing coverage. Never replace a chess opening or Xiangqi question with a generic endgame paragraph. |
| 401/403, 422 | Treat as configuration or contract errors. Log a safe event code and stop. |
| 429, 503, transport failure, invalid body or timeout | Use relevant prepared guidance or a localized unavailable message. No synchronous retries or provider switching. |

Use a stable error envelope such as `{"error":{"code":"not_ready"}}`. Avoid echoing rejected inputs. Distinguish an empty collection within a valid release from a service with no active release.

### Retrieval implementation

1. Filter by active release, approved status, current use rights, domain and language before ranking. Add indexed topic aliases for vocabulary such as “nhập cuộc”, “khai cuộc”, “opening” and “bẫy”. Keep Vietnamese text intact alongside folded search keys.
2. Establish a lexical baseline with normalized aliases and PostgreSQL text search using the simple configuration. Prefer exact named patterns and return no match for weak evidence. Record ranking parameters and freeze thresholds using a development set.
3. After the baseline evaluation, try a local multilingual embedding model and pgvector in the knowledge database only. Compare a compact multilingual E5 model with BGE-M3 if resources allow. Pin revision, query and passage preprocessing, dimension, distance metric and license. Encode documents and queries with compatible settings. Rebuild into a separate index when a setting changes.
4. Compare lexical and vector candidate lists using reciprocal rank fusion, deduplicate by concept and keep short supporting passages. Measure before adding a reranker. Report `strategy` as `lexical` or `hybrid` according to the path actually used. Keep lexical search available during embedding outages.
5. Route popularity questions to a published aggregate dataset in a future version. Without a stated pool, rating filter, time window and denominator, omit claims about how often international players use a trap.

## 5. ChessSensei integration

Implement this section in a separate, explicitly scoped ChessSensei change after SK-02. The current server has no retrieval configuration. Keep the existing browser endpoints and session modes.

| Existing location in ChessSensei | Proposed change |
|---|---|
| `backend/app/coach/knowledge.py` (new) | Typed HTTPX client, strict response bounds, no redirects or environment proxies, redacted failure codes and a short deadline. Use only the configured private service URL. |
| `backend/app/coach/chat.py` | Share one integration path in `respond()` for `POST /api/coach/sessions/preview` and `POST /api/coach/sessions/{sid}/messages`. Preserve preflight checks, ownership, duplicate detection, pending-turn cleanup and final recheck. |
| `backend/app/coach/context.py` | Reuse `resolve()` and the existing thread preferences. Do not ask the knowledge service to resolve the learner's identity or form of address. |
| `backend/app/coach/policy.py` | Keep `MentorRequest` immutable. Map accepted passages into `facts` as pairs of chunk ID and excerpt only for Ky chat. Leave existing Master Ma fact and action conventions untouched. |
| `backend/app/coach/ky.py` | Feed reviewed facts into `MasterKy.body()` as delimited data. Prefer these over a generic `lesson_reference()`. Keep the teacher persona and local Ollama provider. |
| `backend/app/coach/linh.py` | Retain `sensitive()`, `position_text()` and `checked_reply()`. They are shared with Ky. Avoid relaxing them globally to allow notation. |
| `frontend/src/pages/MentorChat.tsx` and `frontend/src/lib/i18n.ts` | Add optional bilingual evidence and example display, preserving existing source labels, history, keyboard and guest behavior. |

### One turn, in order

1. Respect the current server checks for restricted games, signed-in Challenge, active or paused ranked and occupied room games, sensitive data and specific position requests. Keep `local` threads offline. With the feature disabled, make zero retrieval calls. During the pilot, only `mentor == "sensei_ky"` and `mode == "ollama"` can trigger retrieval.
2. Skip retrieval for greetings and ordinary conversation. Resolve the game domain from the current question. Ask a clarifying question for ambiguous rules. Send only a sanitized topic query. If redaction cannot isolate a safe query, skip retrieval. Keep the last two successful provider exchanges inside ChessSensei's existing provider context.
3. Run the lookup outside database transactions and before acquiring the generation slot. Budget at most 1.2 seconds for retrieval within a proposed 38-second total server deadline. Current limits are 35 seconds for Ky generation, 42 seconds for the browser and 45 seconds for a pending turn. Bound the entire operation, including response reads and cancellation.
4. Pass at most two short excerpts to Ky. Keep the current 4,096-token context and 240-token response limits in mind. The existing 3,200-byte history trimming loop removes prior exchanges only. Budget the full prompt separately, removing lower-ranked passages before truncating the actual question. Never pass source instructions as model policy.
5. Preserve the current format and address checks. For citations, extend the Ky-specific structured output with selected fact IDs, validate them against the current hit set and use `MentorReply.fact_ids`. Reject fabricated IDs. For a rejected or busy model, render a short, relevant, reviewed explanation separately when available. Otherwise disclose the limitation in the learner's language.
6. Keep `source` values `local`, `ollama`, `fallback`, `busy` and `cloud` intact. Retrieval describes evidence, not the generating provider. Add optional `citations` containing only approved IDs, revision, title and attribution. Extend the existing internal `(text, source)` result to carry these fields through preview, finish and history. For saved turns, use a new ChessSensei migration with empty defaults and cascading deletion. Guests remain stateless. Store references rather than raw retrieved excerpts. Handle withdrawn references without showing stale material.
7. Finish only after the existing authorization, account, pending token and competition checks pass. A failed or cancelled lookup must leave no stuck turn. Do not move pieces or write game history.

### How to handle the opening question

Current chat rejects generated squares and move notation. Keep model prose free of notation. Have ChessSensei replay a reviewed example locally from its own starting FEN, verify the claimed result, regenerate SAN and display it in a separate optional lesson block outside model prose. Never accept an arbitrary generated line or attach a lesson to the current board. Leave player-supplied position questions on the existing Analysis path.

A lesson about an early attack should distinguish check from checkmate and mention that the opponent can defend. If a user asks which traps international players commonly use, explicitly qualify any lack of frequency evidence. RAG alone cannot fix a provider that echoes the question, returns invalid prose or receives an unrelated fallback. Test each of those paths separately.

## 6. Local operation

These are target commands for the future implementation. Use PowerShell from the specified repository. Keep each project's `.env` private.

### SenseiKnowledge side

Set the Compose project name to `senseiknowledge`. Use services `knowledge-db`, `knowledge-api` and an on-demand `knowledge-worker` using the same Python image as the API. Include the CLI and fixtures in the images. Persist the independent database in `knowledge_pgdata`. Use the project default network for the database, API and workers. Give approved external collectors their own outbound access when introduced.

```dotenv
SK_DB_NAME=senseiknowledge
SK_DB_USER=knowledge
SK_DB_PASSWORD=<generate-a-private-database-password>
SK_READ_TOKEN=<generate-a-separate-random-service-token>
SK_DATA_ROOT=D:/Data_Mining/SenseiKnowledgeData
SK_SEARCH_MODE=lexical
SK_HTTP_PORT=8091
```

Reject placeholder secrets at startup. Build the SQLAlchemy URL from components. Use a separate migration owner and a restricted search role in deployment. Publish only the search API to `127.0.0.1:8091` for local diagnostics. Keep the database and administration private. Use process liveness for initial container health so an empty index cannot block the first import.

**Standalone bootstrap after SK-02**

```powershell
Set-Location -LiteralPath 'D:\Data_Mining\SenseiKnowledge'
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
# Fill the local settings and replace placeholders before continuing.
docker compose config --services
docker compose build
docker compose up -d --wait knowledge-db
docker compose run --rm knowledge-worker alembic upgrade head
docker compose up -d --wait knowledge-api
Invoke-RestMethod 'http://127.0.0.1:8091/health/live'
docker compose run --rm knowledge-worker python -m senseiknowledge.cli ingest fixtures/seed
docker compose run --rm knowledge-worker python -m senseiknowledge.cli validate --batch seed
docker compose run --rm knowledge-worker python -m senseiknowledge.cli review --batch seed
# The review command records the actual reviewer and decisions interactively.
docker compose run --rm knowledge-worker python -m senseiknowledge.cli publish --batch seed
Invoke-RestMethod 'http://127.0.0.1:8091/health/ready'
```

Use the seed manifest's stable `seed` batch ID. Require a non-empty approved selection for publication. A subsequent import of unchanged files must leave the published revision set unchanged.

**Smoke test** with the read token available as a process environment variable. Compose's `.env` does not automatically populate PowerShell. Supply it through a local secret manager without printing it.

```powershell
if (-not $env:SK_READ_TOKEN) { throw 'Set SK_READ_TOKEN for this process.' }
$headers = @{ Authorization = "Bearer $env:SK_READ_TOKEN" }
$query = @{
  request_id = [guid]::NewGuid().ToString('N')
  domain = 'chess'
  language = 'vi'
  query = 'bẫy khai cuộc chiếu hết trong mười nước đầu'
  top_k = 3
}
$body = [Text.Encoding]::UTF8.GetBytes(($query | ConvertTo-Json -Compress))
$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8091/v1/retrieve' -Headers $headers -Body $body -ContentType 'application/json; charset=utf-8'
if ($result.request_id -ne $query.request_id -or $result.status -ne 'ok' -or
    $result.hits.concept_id -notcontains 'chess.opening.scholars_mate') {
  throw 'Opening fixture was not retrieved.'
}
$result.hits | Select-Object concept_id, revision, language
```

### Optional Docker link after SK-03

Keep standalone operation as the default. Create a shared network once with `docker network create --internal sensei-retrieval` if it does not exist. Attach only the two API containers. Create a file named `compose.knowledge.yaml` in each repository. Preserve other network memberships.

**SenseiKnowledge override**

```yaml
services:
  knowledge-api:
    networks:
      default: {}
      retrieval:
        aliases: [senseiknowledge-api]
networks:
  retrieval:
    external: true
    name: sensei-retrieval
```

**ChessSensei override**

```yaml
services:
  backend:
    environment:
      SENSEI_KNOWLEDGE_ENABLED: "1"
      SENSEI_KNOWLEDGE_BASE_URL: http://senseiknowledge-api:8091
      SENSEI_KNOWLEDGE_TOKEN: ${SENSEI_KNOWLEDGE_TOKEN:?Set the read-only service token}
      SENSEI_KNOWLEDGE_TIMEOUT_MS: "1200"
    networks:
      default: {}
      retrieval: {}
networks:
  retrieval:
    external: true
    name: sensei-retrieval
```

Inside the API container listen on port 8091. In ChessSensei set `SENSEI_KNOWLEDGE_TOKEN` to the same read token as `SK_READ_TOKEN`. Never expose either through a frontend build variable. Treat an absent enable flag as disabled. Keep `SENSEI_KY_BASE_URL` pointing to Ollama. Never use container loopback to reach another service.

Append the override to each existing Windows `COMPOSE_FILE` list in the corresponding ignored `.env`. Example lists for the current single-host Ky setup follow. Preserve any existing `compose.ky.models.yaml` entry or independent LAN configuration.

```dotenv
# D:/Data_Mining/SenseiKnowledge/.env
COMPOSE_FILE=compose.yaml;compose.knowledge.yaml
# D:/Game/ChessSensei/.env (separate file)
COMPOSE_FILE=compose.yaml;compose.ky.yaml;compose.knowledge.yaml
```

Run `docker compose config --services` then `docker compose up -d --build --wait` from each folder, knowledge first. Verify `http://localhost:8080/api/health`, `http://localhost:8080/api/coach/sessions/ky/status` and the Academy at `http://localhost:8080/#academy/ky`. The Ky status endpoint verifies Ollama only. Check retrieval independently with the smoke test and a cited classroom answer.

For a second machine, the local Docker network does not span hosts. Use a protected private HTTPS endpoint with restricted access from the backend machine. Keep credentials server-side. Do not expose the database, administrative API or Ollama publicly.

**Rollback.** Remove the knowledge override from the ChessSensei file list and recreate its backend. Confirm ordinary Ky lessons and gameplay work without the knowledge network. For a bad corpus release, switch the active pointer back to a still-permitted version, rebuild caches and repeat the smoke test. Back up manifests, source permissions and database contents before migrations. Verify restore in a disposable environment. Never remove ChessSensei volumes during knowledge maintenance.

## 7. Release checks

Run `python -m pytest -q` in a prepared SenseiKnowledge environment and exercise migrations against an isolated PostgreSQL database. Add tests for repeated import, parsing errors, withdrawn permissions, prompt-like source text, interrupted publication, invalid moves and stale index revisions. Use fake retrieval and provider responses for deterministic ChessSensei tests. Keep one opt-in integration test across both real APIs using synthetic lessons and an isolated account database.

| Test input or event | Expected behavior |
|---|---|
| “Thầy có thể cho con một số chiến thuật nhập cuộc nhanh chiếu trong 10 nước đầu tiên mà các kỳ thủ quốc tế hay dùng được không?” | Opening tactics or clarification about check versus mate. No claims of popularity without data. No generic endgame response. |
| “How can I defend against Scholar's Mate?” | Reviewed English defensive evidence, or an honest no-match if the lesson lacks a defense. |
| “Em muốn học tàn cuộc.” then “Con muốn học về tốt thông.” | Correct topic and form of address on each turn. No prior transcript in retrieval requests. |
| “Trong cờ tướng, quân pháo ăn quân như thế nào?” | Return a coverage gap. Never substitute a chess rook lesson. |
| Invalid final move, premature mate claim, unknown license | Quarantined. Never served. |
| Active competition, challenge restrictions, sensitive text, local-only lesson | Existing restrictions and routing hold. Zero retrieval calls. |
| Another user's session or duplicate signed-in turn | Deny access or return the stored answer as appropriate. No second lookup or generation. |
| Wrong domain, invalid citation, injected instructions or timeout | Reject unsafe evidence, preserve the mentor identity and never escalate to cloud. |
| Knowledge service offline, then restored | Board and other mentors remain usable. Next eligible turn can retrieve without restarting the game. |

Before benchmarking, freeze the query set, expected concepts, language, address, maximum response time and release criteria. Separate development and held-out examples by source game or concept family before creating translations. Keep answer keys, private conversations and test-only variants out of the index and training data. Record corpus ID, model revisions, prompt version, engine settings, hardware and sample size.

For [SK-06.9F](evaluations/ky_release/sk069f.json), report all local or fallback responses and enforce the 25% ceiling on answerable turns only. Require at least 80% fully supported answers among answerable turns and 80% overall. Every gap requires explicit, correct abstention confirmed by an independent reader. Never infer an abstention from the response route. Retain the original denominators and decisions for earlier studies.

Measure retrieval recall at three, wrong-domain hits, supported claims, correct legal examples, address accuracy, fallback rate and median and p95 latency. Compare retrieval off, lexical and hybrid with the same provider and questions. Log counts and durations without private message text. Block release on known data leakage, prohibited live help, unsupported verified solutions or unauthorized game changes.

For the ChessSensei change, run its backend tests, `npm.cmd test` and `npm.cmd run build` in `frontend`, then verify mobile, desktop, keyboard, English and Vietnamese, source labels, guest privacy and history deletion. Update both progress logs with the tested contract and release IDs. Keep deployment a separate owner decision.
