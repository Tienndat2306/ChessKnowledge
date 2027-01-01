# SK-06.9F · Supplementary evidence checks

These are AI-assisted engineering observations for the project owner. They supply no independent grades. Give the reviewer only the [standalone form](../evaluations/results/SK069F-review.html) until their assessment is complete.

The [lexical turns](../evaluations/results/ky_sk069f/lexical.jsonl) belong to run `486ba33a14e1`. Rechecking all three archived configurations reproduced the [saved audit](../evaluations/results/SK069F-audit.json). All 24 lexical replies contain the expected address marker and all 12 Vietnamese replies use “thầy”. The naturalness of the address and the quality of the teaching still require a reader.

## AI self-review of the 24 lexical replies

The [per-turn notes and ratings](../evaluations/results/SK069F-AI-review.json) apply the original binary rubric to each language separately. The AI reviewer participated in the implementation and study design. The file is marked `independent: false` and is excluded from formal grading.

| Criterion | AI assessment |
|---|---:|
| Supported answers with correct evidence | 16/16 |
| Explicit, appropriate abstentions | 8/8 |
| Correct language and expected address | 24/24 each |
| Critical errors observed | 0 |

These scores concern the fixed 24 turns. They do not measure general teaching effectiveness. A misleading introductory phrase in the Vietnamese 0017R response and generic follow-up questions merit revision. The substantive explanation and the refusals still meet the stated rubric.

## Board checks

Replayed the [eight positions](../evaluations/results/ky_sk069f/examples.json) in python-chess. The 34 half-moves match the archived SAN. Each row covers the English and Vietnamese answers to the same question.

| Puzzle | Relationship verified on the board |
|---|---|
| 000Vc | Black captures the h-pawn with the g-pawn, then the king takes the e- and f-pawns in the recorded line. |
| 000aY | The queens leave the board on c3. The knight can then take the bishop on e7. |
| 000Zo | The bishop on b5 guards f1 when the rook delivers mate there. |
| 000rO | The bishop on c7 attacks the king on a5 and rook on d8. After the king captures on b4, the bishop takes the rook. |
| 000hf | Moving the queen from e6 to f7 opens the diagonal from c4. The bishop protects the mating queen. |
| 000jr | Both queens can reach c5 after the bishop checks there. White's recapture gives check. |
| 000h0 | After the rook sacrifice and pawn recapture, the queen enters on h2. From h3 it checks and attacks the rook on e6. |
| 0017R | After Qa4+ Qd7, the king is out of check but the knight on c4 is still attacked. Qxc4 takes it. |

These checks establish what the recorded variations demonstrate. They do not prove that every alternative loses.

## Items for the next development round

- In `knight-block-vi`, Ky introduces a defense even though the learner asks why the defense fails. The line correctly explains that the block leaves the knight exposed. Consider a neutral opening for retrospective questions.
- In `absent-id-en` and `absent-id-vi`, Ky acknowledges the missing lesson without silently substituting `000Zo` for `000zo`. An explicit invitation to check capitalization would be more useful than asking the learner to narrow a specific ID.
- The other six gap responses cover threefold repetition, first-attempt statistics and a rook ending. Both languages acknowledge missing information and supply no invented percentage or rule.

Preserve the frozen turns and the empty review form. Any future change to Ky should be measured on a new run.
