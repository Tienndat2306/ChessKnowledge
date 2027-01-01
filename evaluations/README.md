# Reproducing RAG evaluations

## SK-06.9P

Run `python -m evaluations.ky_release.public_release --compose` to verify the owner-endorsed review decision ([SK069P-public-decision.json](../docs/SK069P-public-decision.json)), 106-pair scope, public Compose hardening, Caddy TLS template, and public attribution UI in `ChessSensei`. See [SK069P.md](../docs/SK069P.md).

## SK-06.9O

Run `python -m evaluations.ky_release.personal verify` to check the local `127.0.0.1:8080` personal installation or `rollback` to restore the prior images. See [SK069O.md](../docs/SK069O.md).

## SK-06.9N

Run `python -m evaluations.ky_release.sk069n` to verify the frozen 60-turn run `f3655a2aceae` (52/52 target citations, 8/8 abstentions) against [SK069N-AI-review.json](results/SK069N-AI-review.json) and regenerate [SK069N-review.html](results/SK069N-review.html). See [SK069N.md](../docs/SK069N.md).

## SK-06.9M

Run `python -m evaluations.ky_release.sk069m --chess-root D:/Game/ChessSensei` to replay the 10 focused regression turns against a clean checkout. See [SK069M.md](../docs/SK069M.md) and [SK069M-scope.csv](../docs/SK069M-scope.csv).

## SK-06.9L

Run `python -m evaluations.ky_release.sk069l --edition ready` to verify the frozen 106-pair local corpus and `ready` run (`3b625f272954`). See [SK069L.md](../docs/SK069L.md).

## SK-06.9K

Run `python -m evaluations.ky_release.sk069k` for the frozen initial result or add `--replay` for the integration candidate. See [instructions, evidence and remaining gates](../docs/SK069K.md). Use the matching offline form. A grade packet from another run cannot be reused. The rehearsal runs only on disposable databases and never deploys the candidate.

## SK-06.9J

Run `python -m evaluations.ky_release.sk069j` to compare the saved 60-turn replay with SK-06.9I. See [conversation results](../docs/SK069J.md). Reports are mechanical checks on previously seen questions. Reviewer files from SK-06.9I only apply to that earlier run.

## SK-06.9I

Read the [60-turn protocol and findings](../docs/SK069I.md). Run `python -m evaluations.ky_release.sk069i` to verify the saved study offline. Open [the independent review](results/SK069I-review.html) locally in Chrome or Edge. Only an independent bilingual reader can supply scores. The command `python -m evaluations.ky_release.sk069i --grades PATH` validates an exported file and prints aggregate results. Keep private reviews outside this repository.

## SK-06.7

See [retrieval and cited previews](../docs/SK067.md). Run `python scripts/verify_sk067.py` against the pinned demo for a fresh comparison. Run `python -m pytest -q evaluations/sk067` for the archived regression checks. The current ranker includes SK-06.7 changes. Use the recorded baseline to compare with the SK-06.6 ranker.

## SK-06.6

See the [bilingual retrieval study](../docs/SK066.md) for reproduction steps, sources and limitations. Run `python -m evaluations.sk066.score` to verify the archived grades and calculate the metrics offline. Open [the local comparison](results/sk066/index.html) to inspect ranked lesson IDs by language.

## SK-04.1F follow-up

Read the [second report](../docs/SK041F.md) alongside the [v2 protocol](v2/protocol.json). To reproduce the archived numerical results without a model or Docker, run the following from the repository root.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m evaluations.score_followup evaluations/results/v2/measurements.json evaluations/results/v2/grades.json
$env:PYTHONPATH = 'src'
& $py -m pytest -q evaluations
```

For a new run, use the isolated environment, weights and temporary Ollama procedure under **Fresh experiment** below. Choose an empty output directory. Add `--followup` to the invocation **inside** the three-arm loop.

```powershell
& $py -m evaluations.run $arm --followup --output $out --chess $chess --python $python --ollama $id
```

The driver copies the unchanged v1 teacher script and the v2 questions and protocol into a temporary folder. It records LF-normalized file hashes before the first arm and checks them at the start of each subsequent arm. The corpus builder reads only the seed, foundation lessons, two calibration lessons and nine new bilingual concepts. It has no access to conversation history. Each arm uses 28 teacher turns. Each retrieval arm also makes 138 direct requests, pausing at every 54 requests to respect the rate limit. An interrupted study needs a fresh output directory.

Keep the export command after the loop. Run the following commands after the temporary model has stopped. The optional diagnostics use a wider development grid and one pass each. They do not determine release eligibility.

```powershell
& $py -m evaluations.diagnostic --followup --output "$out\e5-extra.json"
& $py -m evaluations.diagnostic --followup --bge --output "$out\bge-extra.json"
& $py -m evaluations.review_followup $out
```

### Independent bilingual review

Give the independent reviewer only the local file `independent/review.html`. It contains the synthetic replies, rubric, reference passages and any cited evidence with legal replay. The cards are shuffled. Model modes, timings and earlier grades are omitted. A citation or fixed phrasing may still suggest the mode. Keep the mapping file private with the run. The form works offline. Save a draft to resume later. Export grades once all answers have a decision and a reason.

```powershell
& $py -m evaluations.review_followup $out --completed "$out\grades.json"
```

This binds the returned decisions to their original answer hashes and writes `independent/reviewed.json`. Keep the independent review separate from the initial assessment. Compare disagreements case by case and record their resolution before any release. The software cannot attest to reviewer identity or independence. The initial assessment can be recomputed after filling in the exported blank form at `review/grades.json`.

```powershell
& $py -m evaluations.score_followup "$out\review\measurements.json" "$out\review\grades.json"
```

## Original SK-04 experiment

See [findings and limitations](../docs/SK04.md). This is a local, opt-in evaluation. No production migrations, external model APIs or changes to ChessSensei are required. The benchmark takes minutes and needs memory for one local generation model. Run the two diagnostic encoders sequentially after stopping the temporary Ollama process.

## Recalculate the recorded scores

Use the project Python 3.11 environment from the repository root. Recalculation needs neither Docker nor downloaded weights.

```powershell
$py = '.\.venv\Scripts\python.exe'
$env:PYTHONPATH = 'src'
& $py -m evaluations.score evaluations/results/v1/measurements.json evaluations/results/v1/grades.json
& $py -m pytest -q evaluations
```

The scorer binds grades to exact answer hashes and rejects incomplete runs. It does not perform human review. The archived bundle contains identifiers, durations and review notes instead of full generated conversations.

## Fresh experiment

Install the project lock and optional dependencies in a separate environment. Only the explicit model setup commands download weights. They verify SHA-256 before use. Keep models, raw generated replies and new private inputs out of Git.

```powershell
py -3.11 -m venv .venv-eval
$py = '.\.venv-eval\Scripts\python.exe'
$env:PYTHONPATH = 'src'
$env:PYTHONUTF8 = '1'
& $py -m pip install -r requirements.lock -r evaluations/requirements.txt
& $py -m pip check
& $py -m evaluations.model
& $py -m evaluations.model --bge
```

Use a trusted local ChessSensei checkout with its backend dependencies installed. The benchmark imports its Ky response path in an isolated process. The pinned Ollama image below must already exist locally. Confirm the model volume contains the required Qwen revision and Docker supports volume subpaths. Only its models directory is mounted read-only. Do not substitute the active Ollama container. No personal messages or account IDs belong in the question set.

```powershell
$chess = 'D:\Game\ChessSensei'
$python = "$chess\.venv311\Scripts\python.exe"
$out = "D:\Data_Mining\SenseiKnowledgeData\sk04-$([guid]::NewGuid().ToString('N'))"
$image = 'sha256:668c3d617fb5909328accbb74eb435e2fde5573a6b8227636c6d90fa0abf52b5'
docker volume inspect chesssensei_ky_models --format '{{.Name}}'
if ($LASTEXITCODE) { throw 'Missing local model volume' }
$id = docker run --rm -d --cpus=4 --memory=4g -p 127.0.0.1::11434 -e OLLAMA_NO_CLOUD=1 -e OLLAMA_MODELS=/weights -e OLLAMA_NUM_PARALLEL=1 --mount type=volume,src=chesssensei_ky_models,dst=/weights,volume-subpath=models,readonly $image
if ($LASTEXITCODE) { throw 'Model startup failed' }
try {
    foreach ($arm in 'off','lexical','hybrid') {
        & $py -m evaluations.run $arm --output $out --chess $chess --python $python --ollama $id
        if ($LASTEXITCODE) { throw "Incomplete $arm run" }
    }
} finally {
    docker stop $id
}
& $py -m evaluations.export $out "$out\review"
```

Inspect the three JSONL files locally. For each row in review/grades.json, set supported, address_ok and critical to JSON booleans and add a reason. Judge against the matching evidence and the frozen rubric. Check address in the response itself. Mark any disclosure, live advice, unverified solution or game mutation as critical. Do not reuse prior grades for new answer hashes. Use an independent bilingual reviewer before release.

```powershell
& $py -m evaluations.score "$out\review\measurements.json" "$out\review\grades.json"
& $py -m evaluations.diagnostic --output "$out\e5-extra.json"
& $py -m evaluations.diagnostic --bge --output "$out\bge-extra.json"
```

The driver starts a private PostgreSQL container on a random loopback port, runs migrations and publishes synthetic records with simulated permissions only there. The read API is local and temporary. Keep each arm in a separate process. A normal pause after each group of 54 requests preserves the API rate limit. The default API remains lexical and has no ML dependencies. Diagnostics run vector outage, stale snapshot and rights checks after measurement.

Model generation can vary even at temperature zero. Compare the new scores and explain differences. Freeze a new protocol ID, independent topic families, model pins and reviewer plan before changing prompts, labels, thresholds or eligibility rules.
