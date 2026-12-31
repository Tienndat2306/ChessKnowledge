# SK-06 · Local reviewer dashboard

Select **Teaching quality → With AI review notes** to find the eleven annotated pairs. [Assisted review](SK068A.md) shows replay evidence and translation signals. **Use as editable draft** fills an empty note without selecting any criteria.

See [SK-06.8](SK068.md) for the optional approval of both editions after a human assessment. Open **Releases** to select previously approved pairs and confirm a single release. Saving an assessment alone leaves approvals unchanged.

Use **Retrieval inspector** to check [cited lesson excerpts](SK067.md) from the active release. Select the lesson language and the Vietnamese form of address when applicable. An ambiguous search can return ranked passages for review while withholding the suggested excerpt.

For tracked bilingual lessons, use **Teaching quality → Priority review** and **Assess EN and VI**. The [SK-06.5 guide](SK065.md) explains the four criteria, revision requests, and the separate approval and publication steps. The review is specific to both current revisions.

The dashboard supports English and Vietnamese. The admin app, scheduler and v1 retrieval service run in separate processes. The dashboard reads the same PostgreSQL release and calls the same lexical ranking function as v1. ChessSensei and model services can stay offline.

## Try the isolated preview

Run from the repository root with Docker Desktop in Linux container mode and Python 3.11. Substitute the Python path from your local environment if needed.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py scripts/demo_sk06.py
```

The first run or upgrade from key-based login prompts for a password twice in the terminal. Open the preview in [English](http://127.0.0.1:8093/?lang=en) or [Vietnamese](http://127.0.0.1:8093/?lang=vi). The reviewer name is fixed to `Admin`. Enter the password or use your browser's password manager on a private device. Check for **Demo data** or **Dữ liệu mẫu** after login. The first run loads two published seed translations, ten lessons awaiting review and a local games file with a rejected row. All permissions and seed approvals are simulated. The demo runs a scheduler with web acquisition disabled.

To change the preview password, run `& $py scripts/demo_sk06.py --set-password`. The command recreates the dashboard with the new password and keeps the existing demo corpus. The old copy-key command is retired.

```powershell
& $py scripts/demo_sk06.py --stop
```

Stopping keeps the preview volume. Restart with the first command. Keep the ignored `.env.sk06-demo` file private. It links the preview project to its credentials. Demo files live under `data/sk06demo…`. The preview uses no live database credentials and leaves the main `.env` unchanged.

### Preview data sources

The dashboard reads the preview PostgreSQL database. [The preview script](../scripts/demo_sk06.py) loads these inputs only when the source catalog is empty. Later reviews and releases persist across restarts.

| Source ID | Initial input | Initial state |
|---|---|---|
| `original.openings` | [Opening fixtures](../fixtures/seed/manifest.json) | Scholar's Mate, published in English and Vietnamese with simulated permissions. |
| `original.foundations` | [Foundation fixtures](../fixtures/foundations/manifest.json) | A defense against Scholar's Mate and four passed-pawn lessons in both languages. Validated and waiting for review. |
| `demo.games` | Generated `inbox/synthetic.jsonl` | One two-ply example and one deliberately invalid JSON row. The games batch contributes no lessons to retrieval. |

The retrieval inspector queries the active release. Pending lessons appear in the library and stay out of retrieval until approved and published. The initial preview has no scheduled jobs or web imports.

## Import data

The [SK-06.3 processing guide](PROCESSING.md) covers Word, spreadsheets, PGN, OCR, metadata suggestions, translation assistance, comparison and chess analysis. All review tools run locally.

Follow the [SK-06.2 import guide](INTAKE.md) to preview a file or an authorized URL and send lessons for review. The dashboard writes confirmed snapshots under the shared SK-05 data root. Keep that mount available to the administrator and worker. The demo leaves manual web access off unless started with `--allow-web`.

## Browse lessons by concept

Each row in **Lessons** represents one `concept_id`. The demo contains six lessons and twelve language versions. Earlier revisions remain available in the reader under **Translations and revisions**. They do not add rows or increase the version count on the dashboard.

- The interface language determines the title in the list. If that translation is missing, the original title remains visible with a missing-language label.
- In English, open **Passed pawn** and press **VI** inside the lesson. The reader displays **Tốt thông**. The list still shows **Passed pawn** and keeps the same selection, search, filters and page. Select **VI** in the header to translate the interface and the list as well.
- Search matches either language's latest title, document ID or source. The status filter matches either latest translation. Separate badges identify different review states. The coverage filter can show bilingual lessons, incomplete pairs, or lessons available in a specific language.
- **Total lessons** resets filters. **Language versions** shows the EN and VI counts separately. **Bilingual lessons** and **Missing translations** filter by translation availability. These counts include drafts. Use the live indicator in the reader to check which versions can be served.

## Switch languages and publish a translation pair

Select **EN** or **VI** on the sign-in page or in the header. An explicit `?lang=en` or `?lang=vi` link takes priority. Otherwise the dashboard uses the browser's last choice for this origin, defaulting to English. The only preference persisted by the switch is `senseiknowledge.language`. The two applications have separate origins and do not share login sessions, local storage or account preferences.

| Task | English | Tiếng Việt |
|---|---|---|
| Open a lesson | Knowledge library | Thư viện tri thức |
| Check the pair side by side | Compare translations | Đối chiếu bản dịch |
| Add the missing sibling | Add translation | Tạo bản dịch |
| Check each draft | Validate | Kiểm tra bài |
| Approve each translation | Approve | Phê duyệt |
| Release both together | Publish EN + VI | Phát hành EN + VI |
| Check serving behavior | Retrieval inspector | Kiểm tra truy xuất |

1. Select a lesson. The header switch follows its concept to the other language. For a live revision it prefers the other live revision when available. Otherwise it opens the latest sibling for review. The language buttons within the lesson change only the document. **Translations and revisions** lists older versions. **Live** indicates a currently eligible member of the active release.
2. If a translation is missing, the reviewer can still inspect the original. Check permission for translation and record the evidence in the reason. Write the target title, aliases and text or request a [local translation suggestion](PROCESSING.md#local-review-tools). Check the chess terminology, example and intent tags. The draft shares the concept, source and locator, and records its parent import. An existing sibling must be edited as a new revision. Saving a draft leaves the original text intact.
3. Compare both translations before approval. After independently approving both latest revisions, select **Publish EN + VI** to create one release. A stale revision, missing approval or lost permission prevents the pair from being published. **Publish** still handles a single revision when the other language is already current or unavailable. Release rollback works on the entire snapshot.
4. In the inspector, try `Scholar's Mate` in English and `bẫy khai cuộc` in Vietnamese on the demo seed. The language selector is independent of the interface for manual tests. Changing the interface resets the search language and clears previous results. Run the search again for the selected language.

ChessSensei resolves the mentor's language for each request and sends `language=en` or `language=vi` in the existing v1 JSON body. A shared `concept_id` links the lessons while document IDs, revisions and citations stay language-specific. A missing or withdrawn translation cannot cause an opposite-language fallback. With an active readable release, a query with no eligible hits returns `no_match`. The dashboard never enables the Ky pilot.

## Review a retrieval result

Select **VI** for the following walkthrough.

1. In **Kiểm tra truy xuất**, enter `bẫy khai cuộc`, select Vietnamese and chess, then choose **Tra cứu**. Use short public topics only. Each result shows the release, revision, chunk ID, matching signals, score, permission evidence and reviewer. The inspector recomputes up to three hits against the active release. It keeps no chat history.
2. Choose **Xem bài**. Inspect the source, sibling translation, earlier revisions and chess example. Use the arrows or select a SAN move to inspect the board. Compare the lesson's claims with the example.
3. Choose **Tạo bản sửa** on the latest revision. Correct the text, aliases, intent tags or optional standard chess example. State the reason and save. This creates a new draft linked to the original import. The active revision continues to serve. If a newer draft exists, open it under **Bản dịch và phiên bản**.
4. Run **Kiểm tra bài**. Review any quarantine reason. Verify language, accuracy, the right to display and the checked moves before selecting **Phê duyệt**. Use **Cách ly** for unsuitable material. Each language needs its own decision.
5. Choose **Phát hành** and inspect the same topic again. Only the selected revision replaces its predecessor. The release preserves other eligible members. Refresh before retrying if someone has changed the release or revision.
6. Under **Bản phát hành**, inspect the earlier release and choose **Khôi phục bản này**. Record the reason and repeat the query. Rollback switches the whole active release. **Rút bài** withdraws a revision across all releases. Rollback cannot restore withdrawn material or override current source permissions.
7. Inspect **Nhật ký** for dashboard decisions and scheduler results. CLI actions retain the existing corpus records separately.

## Enable the main local installation

Follow the [Windows setup](../README.md#local-setup-on-windows). Back up the database and external data before upgrading an existing installation. The main profile uses a separate password setting in `.env`. Set it before starting the dashboard.

```powershell
$py = '.\.venv\Scripts\python.exe'
if (!(Select-String -Path .env -Pattern '^SK_ADMIN_PASSWORD_HASH=pbkdf2_sha256:' -Quiet)) {
    & $py scripts/init_admin.py
}
docker compose --profile admin build knowledge-admin
docker compose up -d --wait knowledge-db
docker compose run --rm knowledge-worker alembic upgrade head
docker compose --profile admin up -d knowledge-admin
```

Open [the local dashboard](http://127.0.0.1:8092/) or the port in `SK_ADMIN_PORT`. The single local account is `Admin`. The server rejects other names and ignores legacy `SK_ADMIN_TOKEN` settings. The initializer writes a salted PBKDF2-SHA256 verifier to `SK_ADMIN_PASSWORD_HASH`. Keep the settings private and use a password distinct from the read token and database password.

Keep the app on loopback with one worker. All dashboard decisions are attributed to `Admin`. Use separate user accounts and access controls before sharing access. The HttpOnly session expires after eight hours, logout or an admin process restart. To reset the main password, run `& $py scripts/init_admin.py` followed by `docker compose --profile admin up -d --force-recreate knowledge-admin`.

## Auto collection

Open **Auto collection** (**Thu thập tự động**) to add chess feeds, choose one-time or recurring collection and inspect scheduled batches. Read the [SK-06.4 guide](FEEDS.md) before enabling network requests. Use `--allow-feeds` for the demo or `SK_FEED_WEB=1` for the main admin and scheduler. This is independent of manual URL preview and the older scheduler web switch.

## Schedule approved collection

Register a recurring inbox source using the [SK-05 worker](COLLECTION.md) or an approved URL through **Import data**. Single uploads are excluded from scheduling. Inspect ownership and expiry in **Nguồn dữ liệu**. Grant display only with documented permission. Use the worker for time-limited grants and revocation including managed file removal. Configure the frequency and select the next cycle, immediate queue or pause under **Lịch thu thập**.

```powershell
docker compose --profile schedule up -d knowledge-scheduler
docker compose logs --tail 40 knowledge-scheduler
docker compose --profile schedule stop knowledge-scheduler
docker compose --profile admin stop knowledge-admin
```

The last two commands stop the optional services. Schedule settings persist in PostgreSQL. A stopped scheduler leaves due work pending. The runner polls every ten seconds when idle, locks one due row, checks current rights and processes up to ten parts per turn. Incomplete batches resume from the SK-05 checkpoint. The next regular interval starts after completion. Lost authorization or a changed snapshot disables the schedule when detected. Review **Lô thu thập** for counts and rejection reasons.

Web collection by the scheduler is disabled by default. For a registered, authorized HTTPS source, set `SK_SCHEDULE_WEB=1` and recreate the scheduler. Remote source rate limits still apply. Scheduling never grants rights, approves or publishes lessons.

## Acceptance

Use a local Chrome installation and the optional Playwright Python package in a test environment with the project requirements.

```powershell
& $py -m pip install playwright
& $py scripts/verify_sk06.py --cached
```

This builds the image, runs the PostgreSQL suite, migrates an isolated database, restarts PostgreSQL, checks the read API and drives Chrome against random loopback ports. It verifies the served revision before publication, after publication and after rollback, then checks mobile navigation, scheduling, the audit trail and logout. Cleanup removes only the disposable project and its volume.
