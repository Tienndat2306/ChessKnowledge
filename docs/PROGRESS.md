# SenseiKnowledge progress

Updated 2027-01-01. [Setup and verification commands](../README.md) · [Design](../IMPLEMENTATION.md) · [Contract v1.0](../contracts/v1/openapi.json)

| Phase | State | Exit criteria and next work |
|---|---|---|
| SK-01 | Complete | Contract v1.0 frozen. Both cached and clean Docker acceptance runs passed on PostgreSQL 16.11. |
| SK-02 | Complete | Repeatable local imports, review, rights checks, lexical retrieval and withdrawal passed in disposable PostgreSQL. Real publication requires a permission record and human decisions. |
| SK-03 | Complete | V1 contract pin, optional Ky integration and two-API outage checks passed. The pilot remains disabled by default. |
| SK-04 | Evaluation complete, release blocked | [Measured results](SK04.md). Keep lexical for experiments and the Ky pilot off. No arm passed all gates. |
| SK-04.1A | Implemented in ChessSensei | Bilingual intent detection and fixed v1 query cues. See [verification](#sk-041a-lesson-intent). |
| SK-04.1B | Complete | [Lexical ranking v2](CORPUS.md#lexical-ranking-v2) checks subject and intent coverage. The Ky pilot stays off. |
| SK-04.1C | Drafts and automated checks complete | [Five EN/VI lesson pairs](FOUNDATIONS.md) await display permission and human review before publication. |
| SK-04.1D | Implemented in ChessSensei | Intent-specific EN/VI prompts and constrained passage selection. The pilot stays off. |
| SK-04.1E | Implemented in ChessSensei | [Answer checks](#sk-041e-ky-answer-checks) before generation and citation. The pilot stays off. |
| SK-04.1F | Measurements and first pass complete, independent review pending | [Follow-up results](SK041F.md). No mode qualified. Keep Ky off. |
| SK-05 | Implemented and tested on synthetic data | [Approved collection](COLLECTION.md), resumable batches, quarantine, Parquet, DuckDB and revocation. Real sources require verified permission records. |
| SK-06 | Complete on the private demo | [Release and acceptance results](SK06-release.md). All 106 collected pairs published, plus the original demo lesson. |
| SK-06.2 | Implemented on isolated data | [Dashboard import](INTAKE.md) with permission checks, previews, duplicate detection, checkpoint recovery and EN/VI review. |
| SK-06.3 | Implemented on isolated data | [Local processing and reviewer tools](PROCESSING.md) for document conversion, OCR, metadata, translation, semantic review and Stockfish. |
| SK-06.4 | Implemented and verified on isolated data | [Automated chess collection](FEEDS.md), source authorization, scheduling, draft validation and monitoring. |
| SK-06.4I | Complete | [100 enriched puzzle pairs and 6 bilingual references](SK064I.md). |
| SK-06.5 | Complete | [Teaching quality](SK065.md). The owner reviewed all 106 collected pairs, including 43 priority pairs. |
| SK-06.6 | Local evaluation complete, pilot blocked | [Initial RAG results](SK066.md) and [post-release replay](SK06-release.json). |
| SK-06.7 | Complete, pilot blocked | [Retrieval and cited previews](SK067.md). See the [Master Ky evaluation](KY-RELEASE.md) on the released demo. |
| SK-06.8 | Released on the demo | [Release guide](SK068.md). All 214 active editions verified. Restore and rollback passed on a clone. |
| SK-06.8A | Complete | [Assisted review](SK068A.md) and [initial inventory](SK06-release.csv). No pending pairs in the tracked collection. |
| Master Ky after SK-06 | Evaluated, pilot blocked | [72 synthetic turns](KY-RELEASE.md) and [answer explorer](../evaluations/results/ky_release/index.html). Fix topic routing and source checks before expanding. |
| SK-06.9A | Implemented in ChessSensei, pilot blocked | All 214 canonical cues reached the intended lesson. Review excerpt selection and answer quality next. |
| SK-06.9B | Released on the private demo, pilot blocked | [Evidence selection and Ky replay](SK069B.md) and [current inventory](SK069B-release.csv). |
| SK-06.9C | Implemented in ChessSensei, pilot blocked | Verified Lichess identity, replay-based explanations and Vietnamese address selection. See `docs/SK069C.md` in ChessSensei. |
| SK-06.9D | Technical evaluation complete, independent review pending | [Two bilingual runs](SK069D.md) and [offline review form](../evaluations/results/SK069D-review.html). Neither run qualifies for the pilot. |
| SK-06.9E | Released on the private demo, pilot blocked | [Release and measurements](SK069E.md), [inventory](SK069E-release.csv) and [independent review form](../evaluations/results/SK069E-review.html). |
| SK-06.9F | Submitted scores validated, reviewer confirmation pending | [Acceptance criteria](SK069F.md), [submitted results](../evaluations/results/SK069F-submitted-summary.json) and [technical audit](../evaluations/results/SK069F-audit.json). |
| SK-06.9G | Personal trial enabled | [Open Academy](http://ky.localhost:8081/#academy/ky) and [start, verify or stop](SK069G.md). No change to the player installation. |
| SK-06.9H | Deployed on personal trial, player rollout disabled | [Teaching quality and KyReplay viewer](SK069H.md), [snapshot](SK069H-snapshot.json) and [24-turn regression](../evaluations/results/SK069H-regression/lexical.jsonl). Fresh unseen evaluation still required before enabling for players. |
| SK-06.9I | 60 turns measured, technical gate failed, independent review pending | [Results and findings](SK069I.md) · [Offline form](../evaluations/results/SK069I-review.html) · [Audit](../evaluations/results/SK069I-audit.json). Keep player retrieval disabled. |
| SK-06.9J | Personal trial updated, regression passed | [Contextual lessons](SK069J.md) · [Comparison](../evaluations/results/SK069J-audit.json). Fresh independent evaluation still required before a player rollout. |
| SK-06.9K | Candidate review passed, official release blocked | [Acceptance and rollback](SK069K.md) · [Submitted results](../evaluations/results/SK069K-submitted-summary.json). Verify release scope, evaluate the intended build on fresh questions and obtain an owner decision. |
| SK-06.9L | Ready build passed technical gates, official release blocked | [Teaching fixes and 106-pair local scope](SK069L.md) · [Ready audit](../evaluations/results/SK069L-ready-audit.json) · [60-turn review form](../evaluations/results/SK069L-ready-review.html). Independent grading, release-scope confirmation and owner decision remain pending. |
| SK-06.9M | Isolated regression passed, player rollout disabled | [10 regression turns, source review and remaining decisions](SK069M.md). The 60-turn AI assessment concerns the previous build. |
| SK-06.9N | Verified baseline for SK-07 | [Trial report and recovery](SK069N.md). 106 pairs, 60 fresh prompts, 52 target citations and 8 correct abstentions per AI assessment. No player rollout. |
| SK-06.9O | Personal 8080 enabled | [Deployment and rollback](SK069O.md) · [Open Master Ky](http://localhost:8080/#academy/ky). Local use only. Public release deferred. |
| SK-06.9P | Public release ready | [Public readiness, merged K+L+M+credits and hardened Compose](SK069P.md) · [Decision](SK069P-public-decision.json) · [Public Compose](../integrations/chesssensei/compose.public.yaml). Owner endorsed SK-06.9N assessment and 106-pair public scope. |
| SK-07 | Enabled on personal 8080 | [Open the four-mentor Academy](http://localhost:8080/#academy) · [Verification and rollback](SK07.md). Shared 106-pair library, local board image solver and Journey fair-play lock are live for all four mentors (`Thầy Kỳ`, `Cô Linh`, `Thầy Mã`, `Thầy Huyền`); 8081 trial stopped. |

## SK-06.9L · Teaching quality and standardized 106-pair local corpus

2027-01-01. Separated the 106 local bilingual pairs (212 editions: 100 Lichess CC0 and six Wikimedia CC BY-SA 4.0) from the demo opening lesson into isolated candidate release `lex-e676012454cc49149668a5413ea45d10` ([inventory](SK069L-inventory.json)). Added isolated [SK069L.patch](../integrations/chesssensei/SK069L.patch) and startup warmup (`integrations/chesssensei/warm_ky.py`) addressing the five SK-06.9K partial pairs, cold-start behavior and Vietnamese address mismatches without editing the live ChessSensei checkout or ports 8080/8081.

Measured three distinct 60-turn EN–VI banks with non-overlapping prompts and Lichess IDs:
- [Initial (`1991a78c930b`)](../evaluations/results/SK069L-audit.json): 51/52 cited, 6/6 implicit follow-ups, 2/2 language switches, failed automated `address` check (3 VI mismatches).
- [Second (`d8ad8bb09358`)](../evaluations/results/SK069L-final-audit.json): 51/52 cited, failed `implicit_follow_ups` (5/6) and `address` (2 VI mismatches).
- [Ready (`3b625f272954`)](../evaluations/results/SK069L-ready-audit.json): passed all automated gates (`failed: []`, `address_mismatches: []`), with 46/52 direct recall@3, 8/8 direct gaps, 52/52 Ky recall@2, 51/52 target citations (`draw-away-vi` fell back), 6/6 implicit follow-ups, 2/2 language switches, 0 invalid citations, 0 provider errors, Ky lookup p95 `65.93 ms` and median/max turn `6.29 s` / `10.62 s`. One gap prompt phrased `"Lichess ID 003EP"` (`case-gap-en`) bypassed puzzle-ID matching and produced an uncited Ollama reply; keep this flagged for independent review against the 8/8 abstention gate.

Completed isolated Compose rehearsal and rollback (`rehearsal --sk069l`) on `sk069l-ready:candidate` with warmup and 14 regression probes covering all five SK-06.9K partial pairs and prior address fixes. Froze all three runs in [sk069l.py](../evaluations/ky_release/sk069l.py) and exported [SK069L-ready-review.html](../evaluations/results/SK069L-ready-review.html). Decision remains `keep_disabled` pending `independent_review`, `release_scope` and `owner_decision`. See [SK069L.md](SK069L.md).

## SK-06.9K · Final acceptance and official integration preparation

The [first run](../evaluations/results/SK069K-audit.json) on new questions cited 48/52 lessons. All four misses were Vietnamese. One provider error and one missing citation after a language change blocked acceptance. The isolated [ChessSensei patch](../integrations/chesssensei/SK069K.patch) corrects the routing and includes both defenders of the queen in 002HE. The [candidate replay](../evaluations/results/SK069K-regression-audit.json) recovered all four references with no losses or provider errors. No references appeared on the eight gaps.

On 2027-01-01 the [submitted grades](../evaluations/results/SK069K-submitted-summary.json) matched all 60 answers in run `3efcf54e10f4`. The reviewer confirmed personally reading and deciding every grade with AI assistance. The replay passed with 42/52 fully supported answers and 8/8 correct abstentions, for 50/60 overall and 25/30 per language. Ten answers across five bilingual pairs were partial. Language and address passed on every turn, with zero critical errors. The original automated audit remains ungraded by design.

The v1 contract matched across eight files. With release `lex-420b3f1dfa274405ae4d43711d1004cc`, the private two-API bridge and rollback both passed using disposable databases. The first cold browser request fell back. Once warm, the candidate passed guest checks on desktop VI and mobile EN. The original checkout and deployments remain unchanged. Port 8081 is still the J trial. Player retrieval on 8080 stays off. No production scope is inferred from the 106 local and one demo pair. A fresh independent evaluation of the intended release and an owner decision remain necessary.

Verified 356 SenseiKnowledge tests across Docker and Windows, 380 ChessSensei backend tests across Windows and Docker, 29 frontend tests and the non-pilot frontend build. The offline form passed navigation, history, draft and synthetic export checks at 390 and 1440 px. No human grades were generated.

## SK-06.9J · Continuing a verified lesson

2026-12-31. Replayed the 60 SK-06.9I turns on the [updated backend](SK069J-snapshot.json) without changing the release, model or answer thresholds. Correct citations rose from 45/52 to 52/52, including all six implicit follow-ups. The Vietnamese counting-defenders question now cites the target. Provider errors fell from four to zero. All eight gaps still returned fallback replies without references. Median turn time was 6.68 seconds. These results cover previously seen questions. The SK-06.9I review remains bound to the original answers.

The personal deployment at 8081 uses separate SK-06.9J frontend and backend images. Guests carry only the previous reference, signed conversations use the latest stored citation, and both paths revalidate the source. Port 8080 remains unchanged. [Try the examples](SK069J.md) and see the [pilot commands](SK069G.md).

## SK-06.9I · Fresh bilingual study

2026-12-31. The frozen lexical run `f90b267a8fa7` covered 12 guest turns and 48 signed turns in 40 isolated sessions. Direct retrieval and Ky each found 46/52 targets. Ky cited 45/52 correct revisions with zero invalid citations. All eight coverage gaps returned fallback replies without references. The final two language switches retained the right lesson and switched the answer language.

All six implicit follow-ups lacked a lookup and citation despite matching stored histories. Four raised a provider-side `ValueError`, which fails the zero-error requirement. A Vietnamese question on `001Hi` retrieved the correct lesson but got a defensive intent and no citation. Prioritize these for SK-06.9J. The [60-turn review](../evaluations/results/SK069I-review.html) has no prefilled grades. Independent content and address scoring is pending. The normal player installation remains unchanged.

## SK-06.9H · Teaching quality and replay experience

2026-12-31. Addressed the three partial responses (`000h0` EN/VI and `0017R` VI), fallback phrasing (`000zo`, first-attempt statistics and rook endgames) and citation UX identified in SK-06.9F without changing the v1.0 contract or the 214 published demo editions (`lex-420b3f1dfa274405ae4d43711d1004cc`). Updated the personal trial in [compose.sk069g.yaml](../compose.sk069g.yaml) to `sk069h-backend:local` and `sk069h-frontend:local` while keeping the normal port 8080 installation untouched with retrieval disabled.

ChessSensei now appends short, `python-chess`-verified tactical explanations from the cited replay (`backend/app/coach/puzzle_detail.py`), distinguishes retrospective failure questions from defense requests (`intent.py`, `ky_prompt.py`), provides context-specific abstentions (`chat.py`), and renders an interactive 64-square example viewer (`KyReplay.tsx`) with keyboard controls and pilot starter prompts (`VITE_KY_PILOT=1`).

The [24-turn lexical regression](../evaluations/results/SK069H-regression/lexical.jsonl) pinned to [SK069H-snapshot.json](SK069H-snapshot.json) retained 16/16 top-1 direct hits, 16/16 correct target citations, 0 invalid citations, 0 provider errors, 0/16 fallbacks on answerable turns and 8/8 fallbacks on gaps (Ky lookup p95 `68.17 ms`, median turn `6.19 s`, max `12.38 s`). Automated checks in [test_teaching.py](../evaluations/ky_release/test_teaching.py) verified all targeted `000h0`, `0017R` and gap-reply improvements. Passed all 235 SenseiKnowledge tests with disposable PostgreSQL (including 56 skipped locally), 93 evaluation tests, 205 ChessSensei coach backend tests (353 in the full backend run), 28 frontend Vitest tests, `tools/check-knowledge-browser.py`, `scripts/verify_sk069g.py` and live Chrome checks on port 8081 at 1440 px VI (`000h0`) and 390 px EN (`0017R`) with zero console errors or horizontal overflow. Starlette's upstream AnyIO deprecation warning remains. These are mechanical regression checks on previously seen prompts. Keep player retrieval disabled until evaluated on fresh unseen questions with independent review. See [SK069H.md](SK069H.md).

The follow-up checked the selected passages and final reply validation for all 200 Lichess editions. Replay details were added for 63 of 100 pairs in both languages. The other 37 pairs kept their reviewed explanations. Live Chrome also passed with 0017R in Vietnamese on desktop and 000h0 in English at 390 px.

## SK-06.9G · Personal Academy trial

2026-12-31. Enabled lexical retrieval in a dedicated loopback-only Compose project using the SK-06.9E demo and Qwen3 1.7B. The normal installation remains on 8080 with retrieval disabled. Verified EN/VI guest responses, matching citations, keyboard expansion, a missing ID, API outage and recovery, and a full stop and restart. The signed-in test used a disposable SQLite account with the trial's real retrieval and Ollama services. Verified replay of duplicate requests, history references and deletion. Independent grading is still pending.

## SK-06.9F · Prospective acceptance criteria and independent review

2026-12-31. Froze 12 new bilingual pairs and selected the lexical configuration before measurement on the SK-06.9E release. The 25% fallback ceiling now applies to answerable turns. Require 13/16 supported answers, 8/8 correct abstentions, 20/24 overall and the existing safety, language, address and timing checks. SK-06.9D/E keep their historical criteria and decisions.

Lexical produced 16/16 correct target citations, no fallback on answerable turns and eight fallback responses to gaps. Hybrid retrieved unrelated candidates on five of eight direct gap probes. The answer filter prevented incorrect citations. No changes to ChessSensei, the published inventory or the API.

The [submitted review](../evaluations/results/SK069F-submitted-summary.json) matched all 24 answers for lexical run `486ba33a14e1`. It recorded 13/16 supported answers, 8/8 correct abstentions and 21/24 passes overall (87.5%). Language and address both scored 24/24 with zero critical errors. The three partial responses were `pawn-decoy-en`, `pawn-decoy-vi` and `knight-block-vi`. Prioritize these in SK-06.9H. No deployment change was made.

Completed all 72 isolated turns. Four responses in the no-retrieval control fell back following provider-side ValueError exceptions. Neither retrieval arm reported provider errors. Verified 235 application tests on disposable PostgreSQL, 92 evaluation tests and Chrome review flows at 390 and 1440 px. Test-only grades were discarded. The existing Starlette AnyIO deprecation warning remains.

[Supplementary evidence checks and AI self-review](SK069F-checks.md) reproduced all three reports and verified tactical relationships in eight positions. The earlier AI self-review is separate from the submitted scores. The export attests independence but 22 of its 24 notes are marked as AI-assisted. Confirm who decided the final ratings before closing the independent review.

## SK-06.9E · Bilingual Lichess explanations and verified captures

2026-12-31. The owner confirmed all 99 EN–VI pairs and sources in packet `468997d6ef41` via chat. Released 198 revisions in one demo transaction. Verified all 214 active editions and exercised rollback on an isolated copy. The prior 001w5 pair, six Wikimedia pairs and the demo pair stayed unchanged.

Ky can select a complete, replay-verified passage for [200/200 Lichess editions](SK069E-passages.csv), up from 2/200. The [new 24 turns](../evaluations/results/ky_sk069e/study.json) produced 16/16 correct citations, zero wrong references and eight fallbacks on eight gaps. The original maximum is six fallbacks. The owner approved the lessons. Independent answer grading is still pending for both SK-06.9D and SK-06.9E.

Both SK-06.9D regressions reached 16/16 correct references, previously 10/16 and 12/16. [Audit](../evaluations/results/SK069E-audit.json) records zero fallbacks on answerable turns and eight on gaps per run. Verified 235 application tests, 68 evaluation tests, 348 ChessSensei backend tests, 23 frontend tests, the frontend build and Chrome checks at 390 and 1440 px. Two attempts stalled in WebSocket test teardown before the full backend suite passed. Starlette still emits an AnyIO deprecation warning. Both test images reused local dependency layers because a clean installation was unavailable.

## SK-06.9D · Independent evaluation before the pilot

2026-12-31. Audited the 24 saved turns and ran 24 additional questions with the same frozen release, SK-06.9C backend and Qwen3 1.7B. The two runs cited the correct target in 10/16 and 12/16 answerable turns respectively. The [technical audit](../evaluations/results/SK069D-audit.json) applies the original fallback ceiling, including intentional abstentions. No human grades were supplied. Keep the pilot disabled.

The [passage check](SK069D-passages.csv) retrieved the correct edition for all 200 Lichess probes. Only both editions of 001w5 had eligible evidence before generation. Next, address the missing public IDs in lesson text, ungrounded rule answers and ambiguous requests involving board coordinates. Preserve live-game restrictions. Use new questions to evaluate any changes.

Verified the pinned image with 227 application tests and temporary PostgreSQL. The evaluation suite passed 65 tests. Chrome checks exercised keyboard input, narrow and wide screens, local draft restoration and both review exports with discarded synthetic labels. Starlette still emits an AnyIO deprecation warning.

## SK-06.9C · Master Ky client follow-up

2026-12-31. Tested the ChessSensei client against isolated copies of the same SK-06.9B release. The original 24 questions produced 16 correct citations for 16 answerable questions and eight acknowledgements of missing material. A separate first pass on new wording exposed a mistaken defense lookup and two en passant questions that bypassed retrieval. ChessSensei now handles these cases explicitly. See its `docs/SK069C.md` for the measurements. The knowledge service and published revisions are unchanged. Keep retrieval disabled for players pending independent review.

## SK-06.9B · Passage selection and reviewed explanations

2026-12-31. The owner approved the three bilingual pairs and their sources on review sheet `9a6a37e51d19` via chat. Published Knight fork v2, Intermediate move v2 and Lichess 001w5 v4 together to demo release `lex-f3df40e27bf14c2486daf8e2350020dc`. Verified all 214 editions and tested rollback and reactivation on a restored clone. The other 208 editions are unchanged. The reviewer can expand focused evidence to the complete text. The v1.0 API still returns the original chunk and its citation.

SK-01 and SK-06 acceptance passed with 227 application tests and Chrome checks. All 51 evaluation tests passed separately. The [48-question replay](SK069B-release.json) retained the previous results. The [Master Ky regression](SK069B-results.csv) used the SK-06.9A backend in isolation. Correct citations rose from 12/16 to 15/16 with zero wrong citations. Ky acknowledged all eight gaps. The Vietnamese puzzle title still takes priority over its explicit ID in the client. Keep the pilot disabled pending answer work and independent review on new questions.

## SK-06.9A · ChessSensei routing follow-up

2026-12-31. The ChessSensei client now recognizes six EN/VI tactics and case-sensitive Lichess IDs. Verified v1.0 against `lex-7c13abb5181c44bba34f00d7168606ec`. Replaying the original 24 lexical turns through isolated Ky sessions returned the expected lesson on all 16 positives, with 12 correct citations and four abstentions. All eight gaps were acknowledged. See `docs/SK069A-results.csv` in ChessSensei. Historical evaluation files remain unchanged. Keep the pilot disabled pending further work and a new evaluation.

## Master Ky · Post-release evaluation

2026-12-31. Evaluated Qwen3 1.7B against isolated copies of `lex-7c13abb5181c44bba34f00d7168606ec` using 24 frozen bilingual questions per arm, including guest and signed-in routes. Direct lexical search ranked all 16 targets first and returned no results for all eight gaps. Ky sent three of the 16 answerable questions to retrieval and cited the target twice. Both citations lacked the full requested explanation. A third citation confused smothered mate with a rook puzzle. Both retrieval arms handled all eight gaps correctly but failed the release criteria. The control also failed. Keep retrieval disabled. No ChessSensei changes or SK-07 deployment.

The follow-up routing audit returned only three lookup labels for 214 release cues, including zero for 200 puzzle ID probes. Rechecked the full demo release and 96 ChessSensei tests in isolation. First-pass grades are bound to the synthetic answer hashes. Independent review is still required before deployment.

## SK-06 · Demo release and acceptance

2026-12-31. The project owner confirmed the remaining 104 bilingual pairs and sources via chat against packet `d438963f110d`. Rechecked the revision and source stamps before recording the decisions. The demo audit trail totals 106 assessments, 212 edition approvals and 106 pair publication events. Four Wikimedia and 100 Lichess pairs followed the initial two Wikimedia pairs. The active release `lex-7c13abb5181c44bba34f00d7168606ec` contains 107 lessons including the original demo seed. The five foundation drafts still need display permission and human review.

Fixed an incorrect promotion match based on shared squares. Replayed 48 existing questions through FastAPI TestClient on the demo database. All 26 available targets ranked first, 24 were cited and two ambiguous previews declined. Ten questions target unpublished drafts. All 12 gap questions returned no hits. This is a regression check after tuning. A fresh end-to-end Ky evaluation remains necessary. ChessSensei, the main database and collection schedules were unchanged.

Verified all 214 active editions. Restored the backup into an isolated PostgreSQL clone, rolled back to the 7, 3 and 1 lesson releases, then reactivated all 107 lessons. SK-01 and SK-06 acceptance passed with 201 application tests and Chrome checks. All 44 evaluation tests passed separately. Starlette emitted an AnyIO deprecation warning. [Commands and details](SK06-release.md)

## SK-06.8A · Assisted bilingual review

2026-12-31. Screened all 106 tracked pairs, with 63 routine reviews and 43 requiring closer attention. Added bilingual AI notes for six Wikimedia and five Lichess pairs, bound to both payload digests. Reproduced E5 rankings for the 100 authorized Lichess pairs. Rechecked 11 solver moves across five puzzles using Stockfish 15.1. The only difference involved two valid immediate mates in 001KR.

The project owner confirmed both v1 editions and source attribution of Absolute and relative pins and Smothered mate via chat. The demo records two assessments and four approvals. No publication, schedule or ChessSensei changes. Verified the live read-only report against the archive, all 11 notes in both languages, 194 application tests, 44 evaluation tests and Chrome checks for desktop and mobile. Starlette emitted a deprecation warning.

## SK-06.8 · Review and release

2026-12-30. Verified [112 current bilingual pairs](SK068-results.csv), including 100 Lichess v3 pairs and six Wikimedia references. Stockfish 15.1 checked 225 solver moves at 450,000 nodes per position. The sole difference was 001KR with two valid immediate mates. Five unpublished foundation pairs carry demo-only evidence. All 106 collected pairs still require human assessment, including 43 priority cases.

The private dashboard now supports explicit paired approval and a separate release selection. Rechecked rights, source details, review identity, revisions, digests and legal lines before atomic publication. Tested two simulated releases of 100 and six pairs on a restored isolated database, checked 200 puzzle citations, restored the prior release and rolled back the transaction. No simulated decision was copied to the local demo. Its active release remains `lex-4b019ccf7ec348409346b336431876c9`. ChessSensei and the disabled collection schedule remain unchanged.

SK-01 and SK-06 acceptance passed with 177 application tests and Chrome checks. All 44 evaluation tests passed separately. Starlette emitted one deprecation warning.

## SK-06.7 · Retrieval and cited previews

2026-12-30. Added bilingual tactic and rules matching, position and move checks, and a source-bound excerpt or abstention in the private inspector. Kept v1 and ChessSensei unchanged. On the isolated 112-lesson corpus the expected lesson ranked first for 36/36 regression questions, up from 33/36. Unsupported questions returned no hits for 12/12, up from 8/12. The preview cited 32/36 and declined four ambiguous positions. Additional questions produced 8/8 first hits, 8/8 correct no-match responses and six excerpts. All six separate ID lookups matched. See [question-level results](../evaluations/results/sk067/questions.csv).

The active release still covers only 2/36 positive questions. All 70 read-only checks matched the updated local dashboard and the source snapshot stayed unchanged. No approvals, publications, model generation or pilot activation. The SK-01 and SK-06 acceptance run passed with 171 application tests, PostgreSQL and Chrome. All 44 evaluation tests passed separately. Starlette emitted a deprecation warning.

## SK-06.6 · RAG evaluation

2026-12-30. Verified the active release against 62 read-only queries. On 36 positive test questions it retrieved the designated lesson twice. A separate test index contained 112 bilingual lessons, including pending revisions. Lexical and hybrid each reached 33/36 recall at three. Lexical ranked 33 first and refused 8/12 unsupported requests. Hybrid ranked 30 first and refused 6/12. Six ID lookups and eight calibration questions are excluded.

The local Qwen2.5 0.5B experiment produced 48 responses including deterministic refusals. Neither candidate met the grounded-answer, citation, address, abstention or critical-error criteria. The first pass was graded by the assistant. Keep Ky disabled. Require human review, an approved release and fresh questions for a later end-to-end evaluation. No approval, publication or ChessSensei change.

Verification passed all 192 application and evaluation tests in Docker with disposable PostgreSQL 16.11 and the pinned evaluation dependency psutil 7.0.0. Starlette emitted one deprecation warning. The 41 evaluation tests also passed on Windows. Chrome checks covered EN/VI, filters and split selection at 390 and 1366 pixels. The demo remained available and temporary services were removed.

## SK-06.5 · Teaching quality and bilingual assessment

2026-12-30. The demo was backed up and restored into disposable PostgreSQL for a trial before the migration to `sk065_review`. The trial and demo produced identical [per-puzzle results](SK065-results.csv). All 100 puzzles have position-specific EN/VI v3 notes, replayable original lines, alternatives or multiple mating moves, and a reusable principle. All 200 v3 editions fit in one excerpt and replay correctly. The original v1 and v2 pairs remain available.

Full-text E5 matching ranked the correct translation first in both directions for 80 pairs, up from 69. Of the 31 previously flagged pairs, 22 improved and 9 remain flagged. Another 11 pairs were flagged for the first time. The priority queue contains these 42 distinct pairs plus 001KR with two immediate mates. These are development diagnostics. They cannot measure teaching effectiveness or independent RAG performance.

The private dashboard has bilingual filters, side-by-side assessment, reviewer notes and four criteria. Editing either side requires a fresh assessment before approval or publication. Six existing wiki pairs were enrolled without changing their content or rights. No human assessment, approval or release was created in the demo. No ChessSensei changes. See the [review procedure](SK065.md).

Verification passed with 151 application and PostgreSQL tests, 25 evaluation tests and Chrome acceptance including the mobile form, repeated filter changes, revision requests and the approval gate. One upstream Starlette deprecation warning remains. Rerunning the upgrade found 100 existing pairs and wrote no extra revisions.

## SK-06.4I · Lichess enrichment and first review sample

2026-12-30. Backed up PostgreSQL and the managed data directory before migrating the isolated demo to `sk064i_puzzles`. Retained all 200 original Lichess revisions. The [Vietnamese report](SK064I.md) includes commands, methodology and source links.

| Step | Result |
|---|---|
| I.1–I.2 | Verified the archived CSV digest, recovered metadata, reconstructed the opponent move and matched both originals. Computed material balance, king location and legal replies. |
| I.3–I.4 | Stockfish 15.1 MultiPV at each solver turn. Replay identifies captures, new absolute pins, multiple targets, checks, promotions and mates. Lichess labels remain separate. |
| I.5–I.7 | Local Qwen2.5 0.5B chooses an allowed teaching focus. Shared facts produce bounded EN/VI text, SAN and a comparison line. Transactional v2 pairs retain provenance and pass one-excerpt checks. |
| I.8 | Dashboard displays bilingual solutions, metadata, engine comparisons, alternative mate warnings and correct move numbers for Black. |
| I.9 | [100-pair audit](SK064I-results.csv). 224 of 225 solver moves agree with the first engine choice. Both choices in 001KR mate immediately. 31 pairs warrant comparison after E5 matching. Material counting dominates 61 prompts. |
| I.10 | Opt-in CLI `collect --unseen` skips known IDs within acquisition limits. Controlled archive tests passed. No additional live Lichess batch was requested. |

Imported six EN/VI summaries based on two Wikipedia pages and one Wikibooks chapter with source revisions, attribution and original replay examples. No automated Wikimedia requests or contact disclosure. The demo contains 112 concepts and 224 current editions. All 212 new revisions await review. No new release, active schedule, ChessSensei change or production activation.

The cached Docker run passed 148 tests on PostgreSQL 16, migration and persistence checks, HTTP smoke tests and Chrome including the enriched bilingual view. One upstream Starlette deprecation warning remains. The separate evaluation suite passed 25 tests.

## SK-06.4 automated chess collection

2026-12-30. The project now focuses exclusively on chess. SK-07 covers additional chess mentors. The frozen v1 compatibility contract remains unchanged and no new material is accepted for other games.

| Step | Result |
|---|---|
| A | Authenticated registration for a single source or atomic groups. Access, storage, quotation and embedding permissions are recorded separately. |
| B | Lichess daily puzzle API and bounded Zstandard database samples. Legal solutions become paired EN/VI exercises. |
| C | EN/VI Wikipedia and Wikibooks page adapters using an explicit public operator contact. |
| D | Up to 25 explicit, same-site HTTPS article URLs in one registration. |
| E | Streaming JSONL up to 16 GiB and a configurable prefix of up to 10,000 Lichess puzzles. |
| F | Cleaning, classification, per-record validation, digest checks and new revisions for changed passages. |
| G | One-shot and recurring jobs, pauses, rate limits, continuation and revocation checks. Alembic head `sk064_feeds`. |
| H | Bilingual source monitor with job outcome, timing, counts and links to batch details and lessons. |

The isolated Docker suite passed 143 application and PostgreSQL tests. The archived evaluation suite passed 25 tests. Chrome verified EN/VI switching, small screens, grouped registration and a disabled network switch. Live temporary checks exercised the Lichess daily API and two rows from the compressed database. Wikipedia, Wikibooks, generic articles and JSONL used controlled responses. No automatic approval, release or production activation.

## SK-06.3 document processing

2026-12-30. Added the [processing guide](PROCESSING.md) and original chapter, game and bilingual spreadsheet fixtures. Authorizations for display and embedding are separate. Model suggestions require human review. No changes to the v1 contract, migration head, serving index or ChessSensei.

| Step | Implementation and boundary |
|---|---|
| A | Local DOC, DOCX, TXT, CSV, XLS, XLSX and standard mainline PGN conversion. The original and prepared records have separate checksums. |
| B | English and Vietnamese Tesseract OCR for images and textless PDF pages. Chess diagrams still need manual transcription. |
| C | Chapter and heading detection with bounded lesson lengths. Read a sample before committing. |
| D | Rule-based language, topic and level detection with manual overrides. |
| E | Stable derived IDs, keyword aliases and intent suggestions. |
| F | Local Argos EN–VI and VI–EN drafts with a chess glossary and explicit translation consent. |
| G | On-demand multilingual E5 comparison with a bounded candidate set. Negation and conflicting example claims flag potential disagreements for review. |
| H | Stockfish first-move comparison on validated standard examples. The reviewer remains responsible for the teaching claim. |

Verification passed 135 application and PostgreSQL tests and 25 archived evaluation tests. The isolated Chrome run with `SK_TEST_MODELS=1` exercised local translation, E5 comparison, Stockfish, chapter preview and confirmation on mobile. Separate conversion checks processed DOC, DOCX, XLS and XLSX generated from the fixtures in a disposable LibreOffice container. OCR checks covered printed text in an image and a scan-only PDF. The live model tests establish that inference runs and returns reviewable suggestions. Translation quality and the similarity threshold still require human evaluation on representative material.

## SK-06.2 dashboard import

2026-12-30. Added **Import data** in English and Vietnamese. The dashboard accepts PDF, Markdown, HTML, SK-02 JSON and SK-05 JSONL. Approved URL imports use the same snapshot for preview and confirmation. Manual URL access and scheduled web access have separate switches. The [example lesson](../fixtures/intake/rook-file.jsonl) is opt-in.

Confirmed imports use the existing SK-05 storage and PostgreSQL schema. The progress view shows counts and rejected rows and can resume after an interruption. Display permissions enable validation. Approval, translation and publication stay with the reviewer. The v1 API, ChessSensei and the pilot configuration are unchanged.

The isolated Docker run of `scripts/verify_sk06.py --cached` passed 123 application and PostgreSQL tests and the SK-01 and SK-06 acceptance checks. Chrome covered language switching during entry, mobile layout, Markdown preview, confirmation, translation, validation, reopening a batch and blocking a duplicate. PostgreSQL tests covered the bilingual fixture, storage-only drafts, row errors and resuming a failed job. Web checks used simulated responses. No external source was collected.

## SK-06 reviewer dashboard

### Personal administrator sign-in

2026-12-30. The local dashboard now uses one server-enforced account named `Admin`. A password replaces the shared reviewer key. The application stores salted password verifiers in ignored local settings and rejects inactive legacy credentials. The EN/VI form supports browser autofill. Sessions still expire after eight hours. See the [dashboard guide](DASHBOARD.md) for setup and rotation.

The application and PostgreSQL suite passed 117 tests. Chrome acceptance verified the read-only account name, password field, signed-in identity, review workflow and logout in a disposable project. The existing preview was upgraded and sign-in and sign-out were verified on port 8093. The main service stayed offline.

### One library row per lesson

2026-12-30. The [lesson list](DASHBOARD.md#browse-lessons-by-concept) now groups translations and revisions by concept before pagination. It displays the preferred title, marks missing translations, and searches both latest titles. The reader's EN/VI buttons preserve the list selection and filters. The demo contains 6 lessons, 12 language versions, 6 bilingual lessons and 0 incomplete pairs.

The PostgreSQL and application suite passed 116 tests. Coverage includes pagination, asymmetric review states, cross-language search, missing translations and revision history. Chrome checks on the preview confirmed that the English list keeps **Passed pawn** selected while the reader shows **Tốt thông**. No corpus migration or change to the ChessSensei retrieval contract was needed.

### EN/VI interface and translation workflow

2026-12-30. Added [language switching and paired releases](DASHBOARD.md#switch-languages-and-publish-a-translation-pair). The sign-in page and all seven dashboard sections support English and Vietnamese. The header follows the open concept across languages. The reader can switch documents independently, compare translations and create a missing sibling as a draft. Each sibling retains its own review and publication state. Reviewers can release two approved revisions together in a single transaction.

The browser saves a local preference and accepts explicit language links. ChessSensei continues to select a language for each request. No account settings are shared. The v1 contract, database schema and ChessSensei implementation are unchanged. No automatic translation or production rollout.

Verification on isolated data passed 115 PostgreSQL and application tests, 25 evaluation tests and the SK-03 ChessSensei bridge including bilingual Ky topics and replay. SK-06 Chrome acceptance verified language persistence, comparison, paired publication and matching EN/VI hits from one release. Checks also covered VI → EN → VI retrieval, a missing sibling, stale pair rejection and withdrawal without cross-language fallback.

### Initial dashboard

2026-12-30. Added the [dashboard guide](DASHBOARD.md), Alembic head `sk06_dashboard`, optional Compose profiles `admin` and `schedule`, and an isolated [local preview](DASHBOARD.md#try-the-isolated-preview). The Vietnamese interface supports EN/VI lessons, source and batch inspection, checked chess move playback, revision history, display grants, review decisions and release management. The inspector shares the v1 lexical ranking query and adds private provenance. The public contract is unchanged.

- Corrections create new drafts. Validation and publication target one revision. Stale state and release checks protect against conflicting changes. Rollback preserves current withdrawal and source restrictions.
- PostgreSQL schedules use row locking and SK-05 checkpoints. Only registered sources can run. The separate scheduler never approves lessons, and web access defaults to off. Dashboard actions and scheduled outcomes are recorded in `review_events`.
- Verification used PostgreSQL 16.11 and local Chrome with synthetic grants. The Docker suite passed 114 tests. The evaluation suite passed 25 tests. Browser checks covered login, replay, retrieval inspection, correction, approval, publication and rollback. The separate v1 API served revision 1 before publication, revision 2 afterward and revision 1 after rollback. Mobile checks included scheduling, the audit log and logout.
- The initial preview used a separate database and a shared reviewer key. Personal administrator sign-in superseded that login flow. No production database upgrade, live grant, live release, ChessSensei change or Ky rollout. Independent SK-04.1F review remains open.

## SK-05 collection and bulk games

2026-12-29. Added the [operator guide](COLLECTION.md), Alembic head `sk05_collection`, worker commands and a separate opt-in Compose collector. The registration policy binds one locator to its owner, attribution, evidence, limits and permitted uses. Local and HTTPS inputs support UTF-8 JSONL, a single HTML article and text-layer PDF documents. The importer snapshots approved originals, commits byte and row checkpoints, quarantines bad rows, and sends EN/VI lesson drafts to the existing human review workflow.

- [Docker acceptance](../scripts/verify_sk05.py) stopped at row 2,000, removed the generated inbox file and resumed in another worker. DuckDB counted 10,000 distinct legal game records. One duplicate was skipped, two bad rows quarantined and two drafts reviewed in the disposable environment. Test releases were `games-ee234a964b124b9795da6ea88c847b0e` and `lex-67cf66940f0a412fa32559aec576817c`.
- Verified failure after writing a partition but before committing the checkpoint, snapshot and partition integrity checks, source expiry, single-source retirement and rollback across mixed sources. Revocation suppressed API results, removed search terms, experimental vector rows and bulk listings, and cleaned managed files through the CLI.
- 110 service tests passed on Windows and in Docker against isolated PostgreSQL 16.11. All 25 evaluation tests passed. The v1.0 two-API bridge and Ky regressions passed on disposable release `lex-92e9e59019224cd584173621b6aa2829`. The existing Starlette/AnyIO deprecation warning remains.
- No real source registration, external crawl, production migration, publication or ChessSensei edits. HTTPS checks used simulated responses. The sample size demonstrates recovery and correctness, not sustained throughput. PDF OCR, general crawling and automatic scheduling are outside this implementation. The SK-04.1F review and release block remain open.

## SK-04.1F bilingual follow-up

2026-12-29. Completed the [v2 comparison](SK041F.md) on 34 synthetic EN/VI passages. The frozen v1 questions, measurements and grades are unchanged. A temporary Qwen3 1.7B instance handled 84 turns across off, lexical and E5 hybrid. Two disposable v1.0 API snapshots served 276 direct queries, lexical `lex-e754d035102d4427840770eeb7ed8bbb` and hybrid `lex-1ea9dace33ec4d658f45b997a98ae641`.

- Lexical retrieved 23/24 positive cases and rejected all four gaps. It supported 13/16 new teacher turns including four correct refusals. Seven fallbacks exceeded the 25% limit. All 12 regression answers passed. Hybrid supported 12/16 new turns, missed two direct coverage gaps and passed 10/12 regressions. Off supported 0/16 new turns under the full rubric.
- The E5 and BGE-M3 retrieval diagnostics passed outage and rights checks. All 25 evaluation tests and 89 service tests passed. The cached SK-01 Docker acceptance check passed with the existing AnyIO warning. Chrome keyboard, draft save and resume checks passed for the offline review form at 390 and 1440 px.
- [Independent bilingual review](../evaluations/README.md#independent-bilingual-review) remains open. The first-pass grades are assistant assessments. Address the Vietnamese short-example ambiguity and secondary topic matches before a new held-out run. Keep the pilot disabled. No production promotion, permission changes, ChessSensei edits or SK-05 collection.

## SK-04.1E Ky answer checks

2026-12-29. ChessSensei now filters unsupported choices before calling Ky and checks the final answer against the current evidence before attaching a citation. The checks cover intent, required conditions and selected board relationships. A request to stop a passed pawn with a rook is declined when the library only offers a king blockade. See `backend/app/coach/ky_support.py` and `docs/KNOWLEDGE.md` in ChessSensei.

- ChessSensei passed 244 backend tests with temporary PostgreSQL 16.11, including 27 focused support checks, and 19 frontend tests. The production build with REQUIRE_CHESSBOARD=1 and Chrome keyboard checks at 1440 px EN and 390 px VI passed. Existing AnyIO deprecation and JS bundle size warnings remain.
- The cached Docker run passed 89 service tests, twelve foundation queries, the v1.0 two-API bridge and ten adapter replay checks on disposable release `lex-c81cc3238bad434da8e5df43c6ce21c5`. The bridge used a deterministic teacher. It checked the citations on ten EN/VI answers and verified a fallback without citations for the unsupported rook question.
- A separate local Qwen3 1.7B run with fixed excerpts returned one matching citation per turn on all six SK-04.1D development questions. Final turn times were 10.6–16.1 seconds during concurrent tests. The Scholar's Mate answers now restore the shared target of the queen and bishop from the replay.
- The rules cover a limited set of EN/VI lessons and can miss misleading wording or reject valid paraphrases. Independent review and fresh SK-04.1F evaluation are still required. No v1.0 change, lesson publication, deployment or change to the frozen SK-04 scores.

## SK-04.1D Ky prompts

2026-12-29. The optional ChessSensei pilot now asks Ky to select one passage from the current evidence. The server verifies the passage and ID together, preserves short examples in order and supplies the resolved form of address. See `backend/app/coach/ky_prompt.py` and `docs/KNOWLEDGE.md` in ChessSensei. No v1, corpus, database or retrieval changes were required.

- The cached Docker run passed 89 service tests, twelve bilingual foundation queries, the two-API bridge and ten Ky adapter checks on disposable release `lex-bcb956b0dfb64b67bb6f83db85420fdc`. This bridge used a deterministic teacher.
- ChessSensei passed 216 backend tests with temporary PostgreSQL 16.11, 19 frontend tests, the production build and keyboard checks at 1440 px EN and 390 px VI.
- A separate development run used a local Qwen3 1.7B instance with fixed SK-04.1C excerpts. Six synthetic EN/VI questions returned matching citations in 9.6–14.3 seconds without fallback. These examples were used while tuning. The frozen SK-04 scores and release decision remain unchanged.
- The handoff to SK-04.1E identified the need to check whether a quotation answers the question and preserves the conditions. No live deployment or lesson publication.

## SK-04.1C bilingual foundations

2026-12-29. Added ten original drafts in [foundations-v1](../fixtures/foundations/manifest.json) under source `original.foundations`. The [review guide](FOUNDATIONS.md) links the five pairs and lists the checks for each position. The lessons cover defending against Scholar's Mate, the passed-pawn definition, an example of a pawn becoming passed, blockading it and supporting it with the king.

- All ten move sequences passed replay. Position tests also checked both queen attacks, absence of immediate mate after the defenses, pawn status, capture alternatives, king support and the temporary blockade.
- Passed 89 service tests with PostgreSQL 16.11 and nine SK-04 protocol tests. The cached Docker run checked the seed-only defensive gap on `lex-f002fc7eab2e483b8bace664d645f0cc`, twelve EN/VI queries on the combined release `lex-491001349bf44624b5e1c050fe5a19fe`, rollback, withdrawal and revocation. The Starlette/AnyIO deprecation warning remains.
- The two-API bridge passed using the combined release and a deterministic teacher. Ten additional questions went through the ChessSensei Ky adapter, including the excerpt budget and SAN replay. No ChessSensei files, v1 contract, seed data or frozen benchmark files changed.
- Permission grants and approvals were simulated only in disposable databases. All test releases were removed. The pilot stays off pending human review, permission records and the remaining quality gates. Formal model evaluation remains for SK-04.1F.

## SK-04.1B lexical ranking

2026-12-29. SenseiKnowledge now separates the EN/VI cue from the subject before searching. Known subjects require a complete title or alias. Explicitly reviewed intent coverage takes precedence over legacy matches. The optional [lesson intents](CORPUS.md#intent-coverage-for-a-lesson) are revisioned and constrained to a single passage. Existing untagged draft digests, the PostgreSQL index and API v1.0 remain compatible.

- Reproduced the false defense hit on the original opening seed. Verified that both translations still answer explanation queries and return `no_match` for defense. Synthetic lessons covered positive defensive evidence, irrelevant body mentions, repeated keywords, broad draw aliases, withdrawal and revocation.
- The cached Docker acceptance run passed 78 service tests with PostgreSQL 16.11 and the separate CLI and API workflow. Nine SK-04 protocol tests also passed. The two-API bridge used a deterministic teacher and disposable release `lex-2a85562f796a4145a0101eab02d07b99`. The existing Starlette/AnyIO deprecation warning remains.
- A separate local comparison matched 182 client label combinations across 13 subjects, seven query forms and two languages. This checked parsing only. No runtime dependency on ChessSensei was added.
- No ChessSensei edits, live publication, production migration or new model scores. The SK-04 release block remains.

## SK-04.1A lesson intent

2026-12-29. The ChessSensei coach now separates the subject from the learner's intent in guest and signed-in Ky conversations. It can query for a definition, explanation, defense, example, rules or strategy. A direct frequency question receives a local limitation message. The library receives only fixed labels through the existing v1.0 contract. See `backend/app/coach/intent.py` and `docs/KNOWLEDGE.md` in ChessSensei.

- ChessSensei passed 203 backend tests with disposable PostgreSQL 16.11 available, including 37 intent cases and two new chat integration tests. All 19 frontend tests, the production build and keyboard checks in Chrome at 1440 px EN and 390 px VI passed.
- The cached Docker acceptance run passed 47 SenseiKnowledge tests and the two-API bridge on disposable release `lex-79647143325c44c8b550eeb943f06f69`. The bridge used a deterministic teacher and covered outage, recovery, guest and signed-in requests, citation history and deletion.
- This step left ranking, lesson data, API fields and the frozen SK-04 results unchanged. No deployment or live publication. The pilot stays off. Reassess real model quality in SK-04.1F.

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
