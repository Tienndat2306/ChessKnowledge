# SK-02 local corpus operations

Start the private database, migrate to `sk02_corpus` and start the API using [the setup guide](../README.md). Keep the service disconnected from ChessSensei. Use a disposable acceptance run for demonstrations. Its scripted decisions are test data.

## Import and verify

From PowerShell at the repository root, run the worker with a local input directory. The image includes the original [seed manifest](../fixtures/seed/manifest.json) and two drafts. External directories under SK_DATA_ROOT are mounted as `/data` in the worker.

```powershell
function Invoke-KnowledgeWorker {
    docker compose run --rm knowledge-worker python -m senseiknowledge.cli @args
    if ($LASTEXITCODE) { throw 'Knowledge worker failed' }
}
Invoke-KnowledgeWorker ingest fixtures/seed
Invoke-KnowledgeWorker status --batch seed
```

Use one source per directory. An operator must verify local retention permission before setting `storage` to true. Do not submit a manifest if retention is unknown or prohibited. Use separate, lower-case ASCII IDs for each source and batch. List up to 500 regular files directly in that directory, each at most 256 KiB. Repeating an unchanged import reuses the original identifiers. Give changed files a new batch ID and increment the revision of each changed lesson. Keep the concept, document ID, topic and difficulty stable. Use one file per document per batch.

The worker stores originals in PostgreSQL for this small curated collection. It records SHA-256 digests, acquisition time, parser, filename, source and import outcome. A malformed item is quarantined. Missing or oversized files and inconsistent manifests fail the batch. Use status to inspect validation outcomes. A missing display grant can be corrected and validation repeated. Other quarantined revisions require a corrected successor.

## Input format

Use [English JSON](../fixtures/seed/en.json) or [Vietnamese JSON](../fixtures/seed/vi.json) as templates. A Markdown lesson uses JSON front matter and plain paragraphs. Save as UTF-8. Only simple ATX heading markers are stripped. Avoid HTML, code, links and embedded instructions. Keep text under 50,000 characters. Example-bearing lessons must fit in a single 1,200-character excerpt.

```markdown
---
{"source_id":"original.openings","concept_id":"chess.opening.development","document_id":"chess.opening.development.en","language":"en","revision":1,"domain":"chess","topic":"development","difficulty":"beginner","title":"Develop pieces","aliases":["piece development"]}
---
Develop knights and bishops early so they can help contest the center.
```

Keep the same concept ID for both languages. The language suffix is required. Check the declared language and teaching meaning during human review. Automatic checks cover schema, source eligibility, selected instruction patterns and legal examples. They cannot verify every factual claim or detect every malicious passage.

For standard chess, use the JSON example object or replace it with top-level `pgn` and `claim` fields. Accepted claims are `legal`, `check`, `checkmate` and `stalemate`. The PGN validator handles a single canonical SAN main line up to 40 plies, optional headers and a board-verifiable result. Use * for unfinished play. Provide SetUp "1" alongside FEN for custom starts. Comments, side variations, resignations and nonstandard variants are outside this subset. Xiangqi text is supported without move examples.

```powershell
Invoke-KnowledgeWorker validate-pgn /data/example.pgn --claim checkmate
```

## Permission, review and publication

The manifest enables storage only. Record actual evidence covering display of the excerpt, example and attribution. Use a permanent record reference. Add `--expires` with a timezone-aware timestamp for time-limited permission. Cloud transfer, training and embedding remain disabled. A source grant is recorded once. Never reuse a revoked source ID.

```powershell
$evidence = Read-Host 'Verified display permission record reference'
Invoke-KnowledgeWorker grant original.openings --evidence $evidence
Invoke-KnowledgeWorker validate --batch seed
Invoke-KnowledgeWorker status --batch seed
Invoke-KnowledgeWorker review --batch seed
Invoke-KnowledgeWorker publish --batch seed
Invoke-KnowledgeWorker releases
```

The reviewer enters their name, checks each validated item against its source, confirms accuracy, translation, example, aliases and attribution, then chooses `approve`, `quarantine` or `skip`. Each recorded decision requires a reason and commits independently. The nested payload preserves the submitted draft. The outer status records the current decision.

The reviewer sees an advisory language hint based on common words and up to five potential duplicates with at least 80% word-set overlap in the same language and domain. This comparison streams eligible candidates on the worker and is intended for a small curated corpus. Check these manually before approving. No near matches are merged automatically.

Publish selects newly approved revisions only and retains eligible documents from the active release. An empty selection fails. Index creation, membership and the active pointer commit together. Release manifests map documents to revisions and preserve the source ID, locator, digest, attribution and review timestamp for each member. Match these to the import details shown by status to trace a hit.

Search uses a GIN index over PostgreSQL simple text vectors. Accent folding is confined to lookup keys. Titles and aliases carry higher weight than body text. Exact names receive a bonus. Otherwise a two-term query needs a phrase match, and longer queries need three matching terms. The highest scoring passage per concept wins. Thresholds are provisional until SK-04 evaluation. Use the authenticated smoke example in [section 6](../IMPLEMENTATION.md#6-local-operation) after approval and publication.

## Removal and recovery

Run only the operation required. Substitute real identifiers from status and releases.

```powershell
Invoke-KnowledgeWorker withdraw chess.opening.scholars_mate.vi 1 --reason 'Translation requires correction'
Invoke-KnowledgeWorker rollback $previousReleaseId
Invoke-KnowledgeWorker revoke original.openings
```

Withdrawal suppresses one revision. Revocation suppresses the source across releases. Both are terminal for the affected record. Retrieval always checks current rights, expiry and publication state. A readable release with no eligible match returns 200 no_match. Rollback requires an eligible indexed member. These operations preserve audit data. If retention rights end, arrange removal of originals, derived data and backups under the applicable retention policy. Automated bulk retirement is scheduled for SK-05.
