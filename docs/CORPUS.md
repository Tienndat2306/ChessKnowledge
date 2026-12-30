# SK-02 local corpus operations

Start the private database, migrate to the current head `sk065_review` and start the API using [the setup guide](../README.md). Keep the service disconnected from ChessSensei. Use a disposable acceptance run for demonstrations. Its scripted decisions are test data. The [reviewer dashboard](DASHBOARD.md) supports individual revisions.

## Import and verify

From PowerShell at the repository root, run the worker with a local input directory. The image includes the original [seed manifest](../fixtures/seed/manifest.json) and two drafts, plus the [SK-04.1C foundations batch](FOUNDATIONS.md) with its own source and ten drafts. External directories under SK_DATA_ROOT are mounted as `/data` in the worker.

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

### Intent coverage for a lesson

The optional `intents` list in a JSON draft or Markdown front matter records what the returned excerpt teaches. Choose distinct values from `definition`, `explanation`, `defense`, `example`, `rules` and `strategy`. A tagged lesson must fit in one excerpt of at most 1,200 characters. Split longer lessons into focused documents before review. Omitted and empty lists preserve the original untagged digest. Changes to coverage require a new revision and a new review.

For example, a lesson about stopping a passed pawn could use the following fields within a complete draft.

```json
{
  "title": "Blockading a passed pawn",
  "aliases": ["passed pawn", "tốt thông"],
  "intents": ["defense"]
}
```

Use a complete subject name as an alias when the title is more specific. Review each translation separately. Check that the passage actually teaches each selected intent. Mentioning that a threat can be stopped is insufficient for `defense`. A reviewed defensive lesson must explain how to respond. Verify any concrete move example separately.

For standard chess, use the JSON example object or replace it with top-level `pgn` and `claim` fields. Accepted claims are `legal`, `check`, `checkmate` and `stalemate`. The PGN validator handles a single canonical SAN main line up to 40 plies, optional headers and a board-verifiable result. Use * for unfinished play. Provide SetUp "1" alongside FEN for custom starts. Comments, side variations, resignations and nonstandard variants are outside this subset. New inputs must declare the chess domain.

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

The reviewer enters their name, checks each validated item against its source, confirms accuracy, translation, example, intent coverage, aliases and attribution, then chooses `approve`, `quarantine` or `skip`. Each recorded decision requires a reason and commits independently. The nested payload preserves the submitted draft. The outer status records the current decision.

The reviewer sees an advisory language hint based on common words and up to five potential duplicates with at least 80% word-set overlap in the same language and domain. This comparison streams eligible candidates on the worker and is intended for a small curated corpus. Check these manually before approving. No near matches are merged automatically.

Publish selects newly approved revisions only and retains eligible documents from the active release. An empty selection fails. Index creation, membership and the active pointer commit together. Release manifests map documents to revisions and preserve the source ID, locator, digest, attribution and review timestamp for each member. Match these to the import details shown by status to trace a hit.

### Lexical ranking v2

Search uses the existing PostgreSQL GIN index and v1 API. New releases record ranking version 2 in `search_config`. The running service applies the same matching rules to earlier releases, including after a corpus rollback. A rollback of the ranking code requires the earlier service image. No migration or reindex is needed.

1. Normalize query keys and separate the optional cue from the subject. The [bilingual vocabulary](../src/senseiknowledge/retrieval/query.py) mirrors Ky's fixed labels. For these subjects the title or one complete alias must match a name in the same family. A body mention alone cannot qualify a lesson. Language, domain, current rights, release membership and publication checks still apply.
2. For a requested intent, keep explicitly tagged matches. If none qualify, untagged lessons may supply a definition or explanation. An untagged example requires validated standard chess moves. Defense, strategy and rules require explicit coverage. A tagged lesson can only answer its declared intents when a cue is present. Missing coverage returns `no_match`.
3. Prefer a matching title to an alias, then use weighted text rank. Keep one passage per concept and break ties by chunk ID. A keyword repeated in the body cannot outweigh a better match on coverage or title.
4. Other free text remains a best-effort lexical search. It accepts a matching keyword, an exact two-term phrase or at least three matching terms. Broad labels such as `draw` and `hòa cờ` alone cannot establish a specific rule. Recognized frequency requests return `no_match`.

For the original seed alone, `Scholar's Mate explanation` and `chiếu hết bốn nước giải thích` retrieve the opening lesson after review and publication. Both `Scholar's Mate defense` and `chiếu hết bốn nước phòng thủ` return `no_match`. Run `python scripts/verify_sk02.py --cached` to check these cases with temporary data. Use the authenticated smoke example in [section 6](../IMPLEMENTATION.md#6-local-operation) after approval and publication.

## Removal and recovery

Run only the operation required. Substitute real identifiers from status and releases.

```powershell
Invoke-KnowledgeWorker withdraw chess.opening.scholars_mate.vi 1 --reason 'Translation requires correction'
Invoke-KnowledgeWorker rollback $previousReleaseId
Invoke-KnowledgeWorker revoke original.openings
```

Withdrawal suppresses one revision. Revocation suppresses the source across releases. Both are terminal for the affected record. Retrieval always checks current rights, expiry and publication state. A readable release with no eligible match returns 200 no_match. Rollback requires an eligible indexed member. These operations preserve audit data. See [SK-05 retirement](COLLECTION.md#storage-and-removal) for managed files. If retention rights end, arrange removal of remaining originals, derived data and backups under the applicable retention policy.
