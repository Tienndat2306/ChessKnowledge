# SK-04.1C · Bilingual lesson review

The [foundations-v1 manifest](../fixtures/foundations/manifest.json) contains five original chess studies in English and Vietnamese. Each file is a revision 1 draft. The source `original.foundations` needs its own permission record and human review. The original [Scholar's Mate attack](../fixtures/seed/en.json) remains in the separate seed batch.

## Review the examples

Set up each board from the file's `start_fen`. Only the first pair starts from the standard opening position. The last column gives the main point to verify in both translations.

| Draft pair | Coverage | Replayed line | What to check |
|---|---|---|---|
| [Scholar's Mate EN](../fixtures/foundations/scholar-defense.en.json) · [VI](../fixtures/foundations/scholar-defense.vi.json) | Defense | 1. e4 e5 2. Qh5 Nc6 3. Bc4 g6 4. Qf3 Nf6 | Black blocks the queen twice. Compare with the seed, where playing the knight move immediately allows mate. |
| [Passed pawn EN](../fixtures/foundations/pawn-definition.en.json) · [VI](../fixtures/foundations/pawn-definition.vi.json) | Definition and explanation | 1. d5 | The pawn is already passed on d4. The opposing pawn on b6 is two files away. |
| [Change of status EN](../fixtures/foundations/pawn-example.en.json) · [VI](../fixtures/foundations/pawn-example.vi.json) | Example | 1. d5 c5 | Black could capture on d5. Advancing instead brings the pawns level and leaves White with a passed pawn. |
| [Blockade EN](../fixtures/foundations/pawn-defense.en.json) · [VI](../fixtures/foundations/pawn-defense.vi.json) | Defense | 1...Kd6 | Black moves first. The king safely occupies the square ahead. White still has king moves, and the outcome remains open. |
| [Escort EN](../fixtures/foundations/pawn-support.en.json) · [VI](../fixtures/foundations/pawn-support.vi.json) | Strategy | 1. Kc5 Kf7 2. d6 | White first protects the pawn's destination. The lesson makes no promise of promotion. |

The examples claim only `legal`. The [position tests](../tests/test_foundations.py) also inspect attack maps, immediate mates, pawn files, legal captures and king support. A reviewer should check the language, instructional accuracy, intent labels, aliases and attribution independently. All ten excerpts use the same v1 format. Neither the move sequence nor the text asserts a game result, frequency or best engine line.

## Run the checks

From the project root in the prepared Python 3.11 environment, run the first command for offline chess checks. The second requires Docker Desktop and creates a disposable PostgreSQL database.

```powershell
python -m pytest -q tests/test_foundations.py
python scripts/verify_sk02.py --cached
```

The verifier first publishes the seed in its isolated project and confirms the absence of defensive evidence. It then simulates review of the new batch and checks twelve bilingual intent queries over HTTP. After rollback it verifies that the new defense disappears. The [optional bridge check](../README.md#optional-sk-03-bridge-check) also exercises Ky's own intent detection, evidence budget and SAN replay against the combined release.

## Prepare a real review

Use the [worker setup](CORPUS.md#import-and-verify) with the updated image. Confirm retention permission before importing. These commands stage the drafts and display their status.

```powershell
Invoke-KnowledgeWorker ingest fixtures/foundations
Invoke-KnowledgeWorker status --batch foundations-v1
```

Follow the [permission and review procedure](CORPUS.md#permission-review-and-publication) using source `original.foundations` and batch `foundations-v1`. Record actual display permission before validation. Each translation needs its own decision. Check both siblings before publishing because the publisher selects individually approved revisions. A code or test pass does not authorize publication.

## Check retrieval after a reviewed release

Use the authenticated [v1 request format](../contracts/v1/request.json) with the matching language. Keep the seed active as well if attack examples are required.

| English query | Vietnamese query | Expected concept |
|---|---|---|
| Scholar's Mate defense | chiếu hết bốn nước phòng thủ | `chess.opening.scholars_mate_defense` |
| passed pawn definition | tốt thông định nghĩa | `chess.passed_pawn.definition` |
| passed pawn explanation | tốt thông giải thích | `chess.passed_pawn.definition` |
| passed pawn example | tốt thông ví dụ | `chess.passed_pawn.example` |
| passed pawn defense | tốt thông phòng thủ | `chess.passed_pawn.blockade` |
| passed pawn strategy | tốt thông chiến thuật | `chess.passed_pawn.support` |

Treat these as development checks. Preserve the frozen SK-04 files and use fresh held-out concepts for a later evaluation of generated answers.
