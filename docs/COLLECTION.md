# SK-05 · Approved collection and game analysis

Use the [setup guide](../README.md) with Python 3.11, PostgreSQL 16 and the current dependency lock. Back up the database, source records, manifests and external data directory together before migrating an existing installation. Rebuild the worker image and run `alembic upgrade head` using the setup commands. The current head is `sk065_review`. See [scheduled collection](DASHBOARD.md#schedule-approved-collection). Downgrading below `sk05_collection` drops the collection catalog and leaves external data files in place.

## Disposable acceptance

```powershell
.\.venv\Scripts\python.exe scripts/verify_sk05.py --cached
```

The script uses an isolated Compose project, temporary volume, random credentials and loopback API port. It generates 10,000 distinct legal four-ply sequences, a duplicate, malformed JSON, an illegal move and two lesson drafts. It stops at row 2,000, removes its own input fixture, resumes from the stored snapshot in another container and verifies counts with DuckDB. The simulated review and publication exercise the real v1.0 API in both languages. Revocation must remove the managed files and suppress both lessons. No external website or live account is involved.

## Register one permitted source

Use a separate registration for each approved input locator. Verify the owner's permission record, retention period, intended uses, access terms and request interval. Do not register private or identifiable game exports. The original file is copied before individual rows can be checked. Remove player names, profiles, event details, comments and other private fields upstream. Use only files authorized for this purpose.

The host folder is `SK_DATA_ROOT`, normally `D:/Data_Mining/SenseiKnowledgeData`. Compose mounts it as `/data` in workers. For the dataset example, put the UTF-8 input at `inbox/games.jsonl` below that folder and put the following policy at `source.json`. Substitute real identifiers and evidence before use.

```json
{
  "source_id": "club.anonymous",
  "owner": "Club archive",
  "attribution": "Club archive, anonymous export",
  "locator": "inbox/games.jsonl",
  "format": "jsonl",
  "evidence": "Replace with the verified permission record",
  "storage": true,
  "display": false,
  "embedding": false,
  "cloud": false,
  "training": false,
  "max_bytes": 268435456,
  "interval_seconds": 60
}
```

Add an optional `expires` timestamp with an explicit time zone. Use `storage: false` and all other uses false for a reference-only record. It cannot be collected. Display, embedding, cloud and training permissions default to false. Display can be granted later through the existing review workflow. Registration alone never publishes a lesson or triggers a download. The system records operator assertions and cannot verify a legal agreement automatically.

```powershell
function Invoke-CollectionWorker {
    docker compose run --rm knowledge-worker python -m senseiknowledge.cli @args
    if ($LASTEXITCODE) { throw 'Collection worker failed' }
}
Invoke-CollectionWorker register-source /data/source.json
Invoke-CollectionWorker collect club.anonymous --batch club-001 --rows 1000 --max-parts 2
Invoke-CollectionWorker collection-status --batch club-001
Invoke-CollectionWorker collect club.anonymous --batch club-001 --rows 1000
Invoke-CollectionWorker game-stats --batch club-001
```

## Input formats

**Dataset.** Use one JSON object per line, up to 256 KiB including newline. Each row must be either an anonymous game or a complete [SK-02 lesson](CORPUS.md) containing the registered source ID and an explicit revision. Multiple languages can share a concept ID. A single batch can include both record types.

```json
{"kind":"game","moves_uci":["e2e4","e7e5","g1f3"],"result":"*"}
```

Games start at the standard initial chess position. Use 1–1,024 legal UCI moves and a result of `1-0`, `0-1`, `1/2-1/2` or `*`. A forced terminal result must match the final position. Other finishes, including resignations, are supplied labels. Identical move sequences and results within a source count once across batches. Different games can share that sequence, so counts describe distinct records, not player frequencies. Each changed batch reports only newly accepted games. No popularity claims are derived from this store.

**PDF and HTML.** Use `format` of `pdf` or `html`, a corresponding local file or an exact approved HTTPS URL, a limit of at most 16 MiB, and an additional `profile` such as the following.

```json
{
  "concept_id": "chess.club.endgame",
  "domain": "chess",
  "language": "vi",
  "title": "Hoạt động của vua trong tàn cuộc",
  "topic": "endgame",
  "difficulty": "beginner",
  "aliases": ["tàn cuộc"]
}
```

Each document produces one draft of at most 50,000 characters. Use an unencrypted PDF with a text layer on every page, up to 40 pages. Scans need separate preparation. Use UTF-8 HTML with a single complete article element. The parser skips navigation, scripts, styles and other specified non-article elements. It does not render JavaScript, follow links or recover missing text. Verify extraction, notation, permissions, language and translation during review.

**Website collection.** Register a public HTTPS page only after verifying automated access is permitted. Use the dedicated collector for the acquisition command, replacing the example source and batch IDs.

```powershell
docker compose --profile collect run --rm knowledge-collector python -m senseiknowledge.cli collect club.article --batch article-001
```

The standard worker has web collection disabled. The collector requests only the registered locator, uses a per-source minimum interval and does not accept redirects, query strings, credentials, compressed responses or nonstandard ports. A network failure consumes the request slot. Coordinate limits across different registrations on the same site. Use outbound network restrictions appropriate to the approved sites. No credentials or tracking parameters belong in the locator. The collector does not discover terms or permission records.

## Checkpoints and review

The default limit is 16 MiB per source snapshot. JSONL can be configured up to 16 GiB. Acquisition is bounded and must finish before parsing. An interrupted download restarts. After acquisition, a retry with the same batch ID uses the immutable copy and verifies its SHA-256 digest. The PostgreSQL import stores acquisition time, parser version, digest, byte offset, row number and counts. Never edit managed files to correct a row.

Each transaction advances by 1–10,000 rows and commits its quarantine records, deduplication keys and Parquet manifest together. A crash before commit can leave an unlisted file. A retry rewrites that part. Only one unfinished batch per source is allowed. Use a fresh batch ID for a changed input. An unchanged snapshot resolves to its original batch. Use the returned ID for later commands. A fresh revision is required for a changed JSONL lesson. PDF and HTML revisions are assigned automatically.

`collection-status` returns counts and up to 100 rejected row numbers with reasons. Use `--after 100` to see rejections after row 100. Correct the input upstream and submit a new batch. After completion, run the [validation, review and publication steps](CORPUS.md) on batches containing lessons. A successful import leaves new lessons in draft. Reviewers verify claims and notation. Aggregate game data stays outside the retrieval API.

## Storage and removal

The worker places the original and numbered Zstandard Parquet parts under `sk05/<source hash prefix>/<run id>/` in the external root. Each game row records source, batch, release, run, row number, digest, sequence, outcome and ply count. `game-stats` checks current storage permission, completion, partition digests, counts and provenance before returning results. It queries listed files with DuckDB. Do not use arbitrary directory globs as an alternative to permission checks.

```powershell
Invoke-CollectionWorker revoke club.anonymous
```

Revocation is terminal. It invalidates ingestion and bulk access, removes the source's lexical terms, experimental vectors when present, game keys and partition listings, and rebuilds the active snapshot when other lessons remain. Historical releases still check current rights. The CLI commits the rights change before deleting managed originals and parts. If file removal fails, correct the mount or file lock and retry with `Invoke-CollectionWorker retire club.anonymous`. Use the same data root as acquisition.

Expiry blocks access without deleting files. Run revocation for permanent retirement. The input inbox, retained database audit and revision records, backups, and interrupted pre-registration downloads require separate retention management. The worker does not delete operator-owned inputs or schedule automatic expiry jobs.
