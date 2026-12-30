# SK-06.2 · Import data

For Word, TXT, spreadsheets, PGN, scanned PDFs, images, chapter splitting and local review tools, see [SK-06.3 processing](PROCESSING.md). The limits below apply to the original single-document mode. For local PDF uploads, turn off splitting to use that mode.

Sign in as `Admin` on the [local dashboard](DASHBOARD.md). Choose **Import data** (**Nhập dữ liệu**) under **Data**. The dashboard accepts a single file or a single approved URL per import. The demo on port 8093 and the main installation on port 8092 have separate databases and storage. Use the demo for disposable exercises.

## Try a bilingual lesson

1. Select [rook-file.jsonl](../fixtures/intake/rook-file.jsonl). The first row supplies `example.rook-file` as the source ID. The two rows share the concept `chess.rook-file`.
2. In the isolated demo, enter `SenseiKnowledge demo` for owner and attribution. Use `Isolated exercise with the included rook-file fixture` for the permission evidence. Confirm storage and display for the exercise. Never reuse these values for real sources.
3. Select **Preview**. Check both titles, language codes and excerpts. **Cancel** discards the preview. **Confirm import** saves the source and starts processing.
4. Expect two accepted language versions in the progress view and one additional bilingual lesson in the library. A reviewer can open either version to inspect its evidence and validation status. Importing the example leaves the active release unchanged.

## Prepare your own source

Enter the owner, attribution and a reference to the permission record. Confirm storage authorization before submitting the data. Confirm display and quotation separately when covered. Optionally enter the local expiry time. The browser sends that time in UTC. Verify permission yourself, including any separate rights required to translate or redistribute the material. The form records your assertion. It cannot determine ownership or license terms.

Choose a fresh source ID per input. IDs begin with a lowercase ASCII letter or digit and can include lowercase ASCII letters, digits, dots, hyphens and underscores. Use at most 128 characters for the source ID and 125 for a concept ID. The local file name is retained for attribution. It must begin with a letter, a digit or an underscore and may also contain spaces, parentheses, dots and hyphens.

| Input | Structure and limits |
|---|---|
| Markdown `.md` | Plain UTF-8 lesson with heading markers removed, up to 16 MiB. Select the structured option for [SK-02 JSON metadata](CORPUS.md) delimited by two lines containing `---`. Structured lessons are limited to 256 KiB. |
| PDF `.pdf` | One lesson per unencrypted text PDF, 1–40 pages, up to 16 MiB. Every page must contain extractable text. Scans need OCR before import. |
| HTML `.html` | One complete `<article>` in UTF-8, up to 16 MiB. Only the extracted text is displayed. |
| JSON `.json` | One [SK-02 lesson](../fixtures/seed/en.json), up to 256 KiB. Use the source ID declared in the lesson. |
| JSONL `.jsonl` | Up to 128 MiB in the dashboard, one UTF-8 record per line, up to 256 KiB per line including the newline. Use SK-02 lessons with matching source IDs or [SK-05 anonymous games](COLLECTION.md). Use the SK-05 worker for larger datasets. |

For a plain lesson, select the document language, game, category and level. Enter a title and a stable concept ID. Switching the interface language leaves the original language selection intact. Keep the same concept ID for both translations. Structured inputs carry their own metadata and revision numbers. The document ID must be the concept ID followed by `.en` or `.vi`. Each lesson body has a 50,000-character limit.

## Fetch an approved URL

Web imports are disabled by default. For the isolated preview, restart it with the following command.

```powershell
.\.venv-check\Scripts\python.exe scripts/demo_sk06.py --allow-web
```

For the main service, set `SK_ADMIN_WEB=1` in its private environment and recreate `knowledge-admin` with the admin profile. The scheduler has a separate switch, `SK_SCHEDULE_WEB`. Leave it disabled unless recurring collection has been explicitly authorized.

Select **URL**, supply a public HTTPS URL, choose HTML, PDF or JSONL, and confirm permission to fetch it. Preview sends a request for that URL only. Redirects, credentials, query strings, fragments, private addresses and compressed responses are rejected. HTML requires a single article. Confirming the preview uses the same downloaded bytes. Allow at least 60 seconds before previewing that URL again. An already registered URL belongs to the existing collector. One-time local uploads cannot be scheduled.

## Review, retry and publish

- Previews are temporary, tied to the signed-in session and valid for 15 minutes. At most eight previews can be pending per admin process. The preview shows the first five JSONL records and up to 1,800 characters of each lesson. Other rows can still fail.
- A matching original SHA-256 blocks a second import. Identical lesson text in the same language and domain raises a warning in the preview. SK-05 deduplicates game records and reports rejected rows separately. A completed job may contain rejections. Check counts and row numbers.
- Confirmation creates a managed snapshot under the configured data root. The admin process runs the SK-05 collector in the background, committing checkpoints every 250 rows. After an interruption, open **Collection batches**, select the `ui-` batch, choose **Progress**, then **Resume import**. Pending previews expire across restarts. Confirmed batches persist.
- The progress view links to the first ten imported revisions. Use **Knowledge library** to find the rest by source ID. **Data sources** shows attribution, evidence and permissions. Storage-only lessons stay in draft. With display rights, automatic checks send valid lessons to review and quarantine failed checks. Game data stays in the SK-05 dataset.
- For a missing language, open the lesson and choose **Add translation**. Enter the translated title and text or review an authorized local suggestion. Review the example, save with a reason and validate the draft. Follow [paired publication](DASHBOARD.md#switch-languages-and-publish-a-translation-pair) for human approval and publication. Retrieval only serves eligible published revisions from the active release.
- See [collection operations](COLLECTION.md) for storage, revocation and retirement. The read-only v1 API and ChessSensei integration are unchanged.
