# SK-06.4 · Automated chess collection

Use **Auto collection** (**Thu thập tự động**) for sources that allow automated access. Use [Import data](INTAKE.md) for individual files and manual URL previews. The new collectors target chess only. The frozen v1 read API retains domain isolation for compatibility. The scheduler cannot approve or publish lessons.

## Start the service

See [SK-06.4I](SK064I.md) for offline puzzle explanations, chess evidence, the first quality report, curated Wikipedia and Wikibooks summaries and the optional archive mode `collect --unseen`. Each enriched exercise has its own v2 pair. The original feed prompts remain in v1. Fetching a base prompt again cannot replace an enriched or manually edited revision.

The isolated demo keeps its own volume, account and data directory. Run from the repository root on Windows with Docker Desktop running.

```powershell
.\.venv-check\Scripts\python.exe scripts/demo_sk06.py --allow-feeds --allow-web
```

Open the [Vietnamese demo](http://127.0.0.1:8093/?lang=vi) or [English demo](http://127.0.0.1:8093/?lang=en). Sign in as `Admin`. With no flags the demo can register paused sources. `--allow-feeds` allows jobs for explicitly registered feeds. `--allow-web` enables manual URL previews separately. The existing legacy web scheduler remains disabled in the demo.

For the main installation, back up PostgreSQL and the matching data root. Set `SK_FEED_WEB=1` in the private environment only when authorized. The switch is read by both admin and scheduler at startup. Use the same data root for admin, scheduler and worker. Stop active collection before migrating.

```powershell
docker compose --profile schedule stop knowledge-scheduler
docker compose --profile admin build knowledge-admin
docker compose up -d --wait knowledge-db
docker compose run --rm --no-deps knowledge-worker alembic upgrade head
docker compose --profile admin --profile schedule up -d knowledge-admin knowledge-scheduler
```

The current schema revision is `sk065_review`. The dedicated scheduler is required for queued jobs. Check its state with `docker compose --profile schedule ps`. The online indicator shows whether the environment permits web access. It does not check scheduler liveness. To stop all new network work, pause schedules, turn off the relevant environment switches and recreate the services. Previously enabled schedules persist across restarts.

## Register an approved source

1. Open **Auto collection → Add source**. Choose a provider. Registration defaults to **Paused**.
2. Choose exactly which pages or dataset to collect. The source ID is immutable. Lists create numbered IDs such as `strategy.01` and `strategy.02`. The whole list is rejected if an ID or locator already exists. Use one owner and one permission record per group.
3. Verify chess relevance, terms, automated access, storage rights and any site-specific rules before checking the corresponding boxes. Record owner, attribution, permission evidence and optional expiry. Only confirm quote/display rights and embedding rights when covered. Use the actual attribution required by each source. A web address alone does not establish permission.
4. For a first test choose **Run once**. **Queue now and repeat** begins on the next scheduler pass. **Run after one interval** defers the first run. Review the mode and interval before registering. Unlike a single-file preview, a queued job saves the permitted snapshot and drafts without another import confirmation.
5. Inspect **Auto collection** for source, last result, timestamp, next run and counts. The list refreshes every 15 seconds when a listed schedule is active. **Progress** opens batch counts and lesson links. **Collection batches** shows rejected row numbers. Use **Schedule** to pause, change timing or queue a new attempt. A pause applies between worker passes. Check **History** for registration and run events.
6. Check the lesson text, attribution, permissions, chess content and both language versions before any publication. A validated draft still needs human approval. See the [review guide](DASHBOARD.md#switch-languages-and-publish-a-translation-pair).

## Available inputs

| Provider | What to supply | Limits and output |
|---|---|---|
| [Lichess daily puzzle](https://lichess.org/api#tag/Puzzles/operation/apiPuzzleDaily) | No URL. Use a daily interval of 1,440 minutes for regular collection. | One puzzle per fetch. Minimum interval 60 minutes. The retained JSON contains the ID, puzzle FEN, themes and solution. Player profiles and game history are discarded. |
| [Lichess puzzle database](https://database.lichess.org/#puzzles) | Choose 1 to 10,000 puzzles, default 100. | Stream the first N records of the compressed CSV, capped at 64 MiB transferred. The retained snapshot contains the selected CSV rows. Later runs recheck this same prefix. Minimum interval 24 hours. |
| [Wikipedia](https://www.wikipedia.org/) or [Wikibooks](https://www.wikibooks.org/) | Select EN or VI. Enter one exact page title per line, for example `Chess opening` or `Chess/Opening`. A matching canonical /wiki/ URL also works. | Up to 25 approved pages per registration. The operator email is stored in the private collector policy and sent in the Wikimedia User-Agent. Use a public contact you are authorized to share. |
| Website articles | Up to 25 explicit public HTTPS URLs from one host. | Each page must contain one complete HTML article. Text is extracted and split into passages. The collector does not follow discovered links. |
| JSONL dataset | One HTTPS URL. Enter the maximum transfer size in MiB. | Up to 16 GiB, 128 MiB by default. Use [SK-05 game records](COLLECTION.md) or SK-02 chess lessons with a matching source ID and explicit revision numbers. Minimum interval 60 minutes. |

The database puzzle FEN precedes the opponent's last move. The importer plays that first move before attaching the remaining solution. Daily puzzles use the puzzle position provided by the API. Each accepted puzzle produces a pair of EN and VI exercise prompts with a replayable line. They do not include a generated explanation of the tactic. The collector verifies legal moves and checks terminal mate before using a mate claim. It does not certify that a solution is unique or optimal.

The wiki adapters use [MediaWiki action=parse](https://www.mediawiki.org/wiki/API:Parsing_wikitext) and the [Wikimedia user-agent guidance](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy). The saved response preserves revision metadata. For wiki and HTML pages the transfer cap is 8 MiB, with a maximum of one million extracted characters. Pages may contain citations, menus or unrelated paragraphs. Check all extracted text. Translation of prose is a separate [review action](PROCESSING.md#local-review-tools).

## Scheduling, safeguards and recovery

- The operator grants access to each target. The connectors accept public HTTPS over port 443 and reject credentials, user query strings, fragments, redirects, compressed HTTP responses and private addresses. The Wikimedia adapter builds its own API parameters. The Lichess archive is a Zstandard file, independent of HTTP content encoding.
- Feed requests to the same host are spaced by at least ten seconds. A 429 response puts that host on a fifteen-minute cooldown. Source-specific limits also apply. Use longer intervals when a provider requires them. Each download has a 30-minute acquisition budget. An interrupted download restarts. An interrupted confirmed import resumes from its recorded checkpoint.
- PostgreSQL holds the job, digest and checkpoint. The approved input and any normalized file live in the managed SK-05 directory. Unchanged snapshots reuse the existing batch. Changed web articles create new revisions for changed passages. Review changes in section ordering, stale passages and any articles that have been edited manually. Removing a section upstream never silently unpublishes an earlier release.
- Each worker pass processes up to ten groups of 250 records. After collection, eligible lessons are validated in bounded transactions. A large batch continues on later passes. Storage-only lessons remain drafts. The game dataset stays outside retrieval. No automatic embedding, cloud transfer, translation or training is enabled.
- **Waiting for the website request interval** means another job has reserved the next host slot. **No content changes** reuses the previous batch. Invalid rows and illegal solutions are reported separately. One-shot jobs pause after a terminal result. On a permissions or snapshot failure the schedule stops. Follow [source retirement](COLLECTION.md) for revocation and deletion of managed data.
- Use `scripts/verify_sk06.py --cached` for disposable Docker, PostgreSQL and Chrome checks. The provider tests simulate network responses. Browser acceptance registers paused sources and leaves the demo untouched.
