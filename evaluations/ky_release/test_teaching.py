"""Mechanical regression checks on previously seen prompts. No human ratings."""
import json

from .acceptance import STUDY
from .heldout import ROOT, digest, validate_rows
from .score import measure, rows


def test_ky_teaching_regression():
    folder = ROOT / "evaluations/results/SK069H-regression"
    manifest = folder / "study.json"
    study = json.loads(manifest.read_bytes())
    pins = json.loads((ROOT / "docs/SK069H-snapshot.json").read_bytes())
    assert all(study[k] == v for k, v in pins.items())
    for key in ("pairs", "model", "digest", "gates", "release", "knowledge"):
        assert study[key] == STUDY[key]
    turns, probes = [rows(folder, "lexical", suffix, study=study, digest=digest(manifest))
                     for suffix in ("", "-direct")]
    validate_rows(study, turns, probes, "SK069E")
    stats = measure(turns, probes, study, None)
    assert stats["citations"] == stats["direct_top1"] == 16
    assert stats["invalid_citations"] == stats["provider_errors"] == 0
    assert stats["fallback_on_gaps"] == 8
    replies = {t["id"]: t["reply"] for t in turns}
    for lang in ("en", "vi"):
        sacrifice = replies[f"pawn-decoy-{lang}"]
        assert sacrifice.count("000h0") == 1
        assert all(word in sacrifice for word in ("Rxf3", "gxf3", "Qxh2+", "h2",
                                                  "knight" if lang == "en" else "mã"))
        block = replies[f"knight-block-{lang}"]
        assert block.count("0017R") == 1
        assert all(word in block for word in ("Qa4+", "Qd7", "Qxc4"))
        assert "phòng thủ" not in block and "how you can defend" not in block
        assert "Rf1#" in replies[f"two-checks-{lang}"]
        assert "Qf7#" in replies[f"protected-queen-{lang}"]
        assert "000zo" in replies[f"absent-id-{lang}"]
        assert ("first attempt" if lang == "en" else "lần đầu") in replies[f"solve-frequency-{lang}"]
        assert "Lichess" in replies[f"missing-endgame-{lang}"]
