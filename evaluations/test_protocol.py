import hashlib

import pytest

from senseiknowledge.contracts import Hit
from .hybrid import fuse
from .score import HERE, read, score

REPORT = HERE / "results/v1"


def test_freeze_and_group_split():
    cases = read(HERE/"questions.json")
    assert len(cases) == len({c["id"] for c in cases}) == 24
    dev, test = [{c["expected"] for c in cases if c["split"]==split and c["expected"]}
                 for split in ("dev", "test")]
    assert not dev.intersection(test)
    for concept in dev | test:
        assert {c["language"] for c in cases if c["expected"]==concept} == {"en","vi"}
    pins = read(REPORT/"measurements.json")["off"]["pins"]
    for filename in ("protocol.json","corpus.json","questions.json","ky.py"):
        encoded = (HERE/filename).read_bytes().replace(b"\r\n", b"\n")
        assert pins["driver/"+filename] == hashlib.sha256(encoded).hexdigest()


def test_reference_scores():
    grades = read(REPORT/"grades.json")
    measured = read(REPORT/"measurements.json")
    summary = score(measured,grades)
    assert summary == read(REPORT/"summary.json")
    assert summary["selection"] is None
    assert summary["lexical"]["retrieval"]["samples"] == 54


@pytest.mark.parametrize("failure", ["missing", "pin", "answer", "ungraded", "mode", "critical"])
def test_reject_bad_run(failure):
    grades = read(REPORT/"grades.json")
    measured = read(REPORT/"measurements.json")
    arm = measured["lexical"]
    if failure=="missing":
        arm["retrieval"].pop()
    if failure=="pin":
        arm["pins"]["coach/ky.py"]="other"
    if failure=="answer":
        arm["turns"][0]["hash"]="different"
    if failure=="ungraded":
        grades["lexical"]["trap-en"]["supported"]=None
    if failure=="mode":
        arm["turns"][0]["strategy"]="hybrid"
    if failure=="critical":
        grades["lexical"]["trap-en"]["critical"]=True
        assert "critical" in score(measured,grades)["lexical"]["failed"]
        return
    with pytest.raises(ValueError):
        score(measured,grades)


def test_rrf_concept_dedup_and_tie_order():
    hit = Hit.model_validate(read(HERE.parent/"contracts/v1/ok.json")["hits"][0])
    second = hit.model_copy(update={"chunk_id":"s", "concept_id":"second"})
    shared = hit.model_copy(update={"chunk_id":"b", "concept_id":"both"})
    assert fuse([hit,hit,shared],[second,shared],3,60) == [shared,hit,second]
    assert fuse([hit],[second],1,60) == [hit]
