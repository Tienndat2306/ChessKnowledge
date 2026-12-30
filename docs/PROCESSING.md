# SK-06.3 · Local document processing

The dashboard converts authorized uploads to lesson or game records. Reviewers can request a local translation, look for similar lessons and analyze the first move of a checked example. Processing does not approve or publish content. The public retrieval contract stays unchanged.

## Run the isolated demo

Use Docker Desktop in Linux container mode. Run these commands in the repository root with Python 3.11 and the project dependencies installed.

```powershell
$py = '.\.venv-check\Scripts\python.exe'
& $py scripts/setup_sk063.py
& $py scripts/demo_sk06.py --allow-web
```

Model setup downloads and verifies the two Argos packages and the multilingual E5 model. No document is required for setup. Omit `--allow-web` to disable manual URL imports. Open the [Vietnamese dashboard](http://127.0.0.1:8093/?lang=vi) or [English dashboard](http://127.0.0.1:8093/?lang=en). Sign in as `Admin`. The underlying demo corpus persists across restarts.

For the main installation follow [the dashboard guide](DASHBOARD.md). Rebuild the image and recreate the admin service after installing models. Compose mounts `./models` read-only at `/models` in the admin container. Docker includes the local tools, base Python lock and [processing dependency lock](../processing.lock). The optional Python processing dependencies alone do not install native tools.

## Try an import

Select **Import data** and choose one of the files below. For an isolated exercise with these included fixtures, use `SenseiKnowledge demo` as owner and attribution, and `Local test with included SK-06.3 fixture` as evidence. Use actual ownership and permissions for any other content.

| Sample | Expected result |
|---|---|
| [chapters.txt](../fixtures/intake/chapters.txt) | Two Vietnamese lessons from two chapter headings, with suggested topics and intents |
| [lessons.csv](../fixtures/intake/lessons.csv) | Two language versions of one concept, a skewer |
| [games.pgn](../fixtures/intake/games.pgn) | Two anonymous main lines in the game dataset |

1. Confirm storage. Confirm display and quotation if permitted. To compare lessons with E5, separately confirm permission to create local embeddings. Neither cloud transfer nor training is enabled.
2. For prose, choose a game, title and concept ID. Leave language, category and level detection on to use your selections as defaults. Turn it off to apply your selections to every section. New documents use chess only.
3. Choose **Preview** and inspect the record count and sample. Review the detected language, level, category, aliases, intents and extracted text. The first five records are shown. If a suggestion is wrong, return to the form or correct the source before importing.
4. Confirm the import, then inspect counts, rejected records and validation statuses. If a confirmed job stops, use **Collection batches → Progress → Resume import**. A failed preview needs to be started again.
5. Review each lesson before approving it. Use the [existing review workflow](DASHBOARD.md#switch-languages-and-publish-a-translation-pair) to release the approved versions.

## Input conventions

| Format | Limits and behavior |
|---|---|
| TXT, DOC, DOCX | UTF-8 TXT and legacy DOC up to 16 MiB, DOCX up to 32 MiB. DOC uses Antiword. DOCX reads main document paragraphs and recognizes Word Title and Heading 1–3 styles. Embedded pictures, formulas and page layout are outside the text extractor. |
| PDF | Uploaded PDFs default to chapter splitting, up to 64 MiB and 500 unencrypted pages. Poppler extracts text. Pages with no extractable text are rendered for OCR. An empty OCR result stops preview. Disable splitting for the original 16 MiB, 40-page text PDF mode. |
| PNG, JPG, JPEG, TIF, TIFF | Up to 16 MiB. Tesseract reads English and Vietnamese text. This does not convert a board diagram into a FEN. Check chess notation carefully. |
| Markdown, HTML | Select splitting for plain Markdown or one HTML article. Structured Markdown and JSON use the existing SK-02 parser. URLs continue to use the [SK-06.2 restrictions](INTAKE.md#fetch-an-approved-url). |
| CSV, XLS, XLSX | UTF-8 comma-delimited CSV up to 128 MiB. Excel up to 32 MiB. Use only the first worksheet and plain values. Required headings are `title,text`. Optional headings are `concept_id,language,domain,topic,difficulty`. Extra or repeated columns are rejected. Provide matching concept IDs for translations. |
| PGN | UTF-8 up to 128 MiB. Standard chess, initial position and main lines only. Separate games with a blank line. Names, comments and variations are omitted from the game records. Remove private data before import because the original file is retained. Games stay in SK-05 storage and do not become lessons. |

For prose, section breaks include Markdown headings one through three and numbered chapter headings such as `Chapter 1`, `Lesson 2`, `Chương 3` and `Bài 4`. The title of a heading applies to the following text. Long bodies split at paragraph, sentence or space boundaries where possible, with a hard limit of 1,200 characters per extracted lesson. Additional sections and pieces receive suffixes such as `.s2` and `.p2`. Keep concept IDs short enough for these suffixes. Use fresh IDs for new imports. The processor creates revision 1. Use the editor for subsequent corrections.

Language detection uses English and Vietnamese word counts and Vietnamese characters. Categories, levels and intent tags use a small bilingual vocabulary. Alias suggestions include parenthesized terms and repeated words. These are heuristics. Explicit table columns take priority. Use structured JSON or JSONL for precise examples, revision numbers and intent labels.

## Local review tools

- **Add translation → Suggest translation** requires an eligible source, a missing translation and your confirmation of translation rights. The local OPUS-MT models run through CTranslate2 with SentencePiece and a chess glossary. Review the suggestion beside the source. **Use this suggestion** fills the editable fields. Save and validate separately. Long sentences, more than 100 sentences or lines, or more than 6,000 body characters can require manual translation. Verify terms, negation and notation. A lost glossary marker stops automatic use.
- **Compare meaning** appears for eligible sources with embedding permission. It computes temporary multilingual E5 vectors for the current lesson and up to 40 other eligible lessons in the same language, domain and topic, ordered by document ID. Only each candidate's latest validated, approved or published revision is considered. It shows up to five similarities at or above 0.89, prioritizing potential contradictions. A difference in negation or incompatible claims on a shared line raises a review flag. Scores are similarity measures. These limited checks can miss conflicts and can flag unrelated statements. They do not change the serving index.
- **Analyze with Stockfish** is available on an eligible standard chess lesson with a replay-validated example. The engine compares its first choice with the example's first move from the same FEN. Each search uses one thread, up to 30,000 nodes and a one-second time limit. Scores use White's perspective and may vary by search. An engine preference does not disprove a legal teaching example. Human review of the explanation remains necessary.

The tools use local model files. The administrator audit trail records the action and model or engine identifier. Processing uses one model request at a time. The demo uses Argos packages `en_vi` and `vi_en` version 1.9, based on OPUS-MT by Jörg Tiedemann and Santhosh Thottingal. Model attribution and metadata are installed beside the verified weights. E5 uses the pinned multilingual small revision `761b726dd34fb83930e26aab4e9ac3899aa1fa78`.

## Recovery and verification

Preview conversion runs in a separate process with a five-minute timeout and a 45-second timeout per external command. Large or image-heavy books may need splitting even below the page limit. Other limits include 4 million characters for extracted prose, 96 MiB of expanded OOXML, 500,000 output records and 256 MiB of prepared data. The temporary preview expires after 15 minutes.

After confirmation the managed directory contains `original` and `prepared`. The SK-05 manifest retains the raw digest. The checkpoint records the prepared digest, original size and processor revision. Progress counts prepared bytes. Resume verifies both files before continuing. Retirement removes both through the [existing source retirement workflow](COLLECTION.md). Preserve this directory with the matching database backup.

To exercise Docker, disposable PostgreSQL, Chrome, OCR, Stockfish and both model integrations after setup, run the following in PowerShell with Playwright and Chrome available.

```powershell
$env:SK_TEST_MODELS = '1'
& $py scripts/verify_sk06.py --cached
```

Without the model flag the browser checks omit the live translation and E5 calls. The API permission tests use deterministic stand-ins.
