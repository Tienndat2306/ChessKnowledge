from copy import deepcopy

import pytest

from . import sk069l as study


def test_scope_and_evidence():
    data = study.inventory()
    assert len(data) == 107 and len(study.members(data)) == 212
    assert all("scholars_mate" not in key for key in study.members(data))
    for key, bad in (("scope", "public"), ("source", "other"), ("vi_digest", "changed")):
        changed = deepcopy(data)
        changed["chess.wiki.pin"][key] = bad
        with pytest.raises(ValueError):
            study.members(changed)


def test_bank():
    plan = study.protocol()
    assert plan["editions"] == 212
    assert len({row[1] for row in plan["pairs"] if (row[1] or "").startswith("lichess.")}) == 16
    assert len(plan["continue_from"]) == 8


@pytest.mark.parametrize("a,b", [("initial","second"),("initial","ready"),("second","ready")])
def test_final_uses_distinct_prompts_and_puzzles(a,b):
    plan, final = study.protocol(a), study.protocol(b)
    assert plan["backend"] != final["backend"] and plan["release"] == final["release"]
    for key in ("knowledge", "gates", "model", "digest", "groups", "editions"):
        assert plan[key] == final[key]
    def puzzles(bank):
        return {t for _, t, *_ in bank["pairs"] if t and t.startswith("lichess.")}
    assert len(puzzles(final)) == (9 if b == "ready" else 16)
    assert not puzzles(final).intersection(puzzles(plan))
    prompts = {text for row in plan["pairs"] for text in row[3:5]}
    assert not prompts.intersection(text for row in final["pairs"] for text in row[3:5])


def test_warmup_requires_verified_local_model():
    import httpx
    from integrations.chesssensei.warm_ky import warm

    model = study.protocol()
    tag = dict(name=model["model"], digest=model["digest"])
    loaded = []
    posts = []

    def handle(req):
        import json
        assert req.url.host == "ollama"
        if req.method == "POST":
            posts.append(json.loads(req.content))
            return httpx.Response(200, json={"done": True})
        return httpx.Response(200, json={"models": [tag] if req.url.path == "/api/tags" else loaded})

    with httpx.Client(transport=httpx.MockTransport(handle), base_url="http://ollama:11434") as client:
        tag["remote_host"] = "remote"
        with pytest.raises(ValueError):
            warm(client)
        assert not posts
        del tag["remote_host"]
        with pytest.raises(ValueError):
            warm(client)
        assert posts[0]["prompt"] == "" and posts[0]["keep_alive"] == -1
        loaded.append(tag)
        warm(client)
        assert len(posts) == 2


def test_reject_stale_data_and_missing_credit():
    import json
    from hashlib import sha256
    key = "chess.wiki.pin"
    payload = dict(document_id=key+".vi", source_id="wikipedia.pin", domain="chess", revision=2)
    fingerprint = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    source = {key: dict(vi_digest=fingerprint, vi_revision="2", source="wikipedia.pin")}
    credit = json.loads(study.INVENTORY.read_bytes())["sources"]["wikipedia.pin"]
    row = dict(**credit, doc=key+".vi", language="vi", concept=key, payload=payload,
               digest=fingerprint, revision=2, source="wikipedia.pin", locator=credit["source_url"])
    study.inspect_row(row, source, set())
    for change in (dict(credit=""), dict(uses={}), dict(payload=payload | {"text":"drift"}),
                   dict(evidence="CC BY-SA 4.0"), dict(locator="wrong")):
        with pytest.raises(ValueError):
            study.inspect_row(row | change, source, set())


def test_audit_rejects_incomplete_inventory():
    with pytest.raises(ValueError, match="Incomplete inventory"):
        study.audit_inventory([])


def test_wrong_address_cannot_pass_automatically():
    assert study.address_mismatches(study.protocol(), [
        dict(id="mate-open-vi", reply="Thầy mời con xem bài này."),
        dict(id="mate-guard-vi", reply="Thầy mời em xem bài này."),
        dict(id="mate-open-en", reply="Take a look."),
    ]) == ["mate-open-vi"]


def test_local_release_never_clears_official_deployment():
    report = study.release_status([], "pending")
    assert report["decision"] == "keep_disabled" and "independent_review" in report["blockers"]
    report = study.release_status([], "graded")
    assert report["decision"] == "keep_disabled" and report["blockers"] == ["release_scope","owner_decision"]
    assert "acceptance" in study.release_status(["provider_error"], "graded")["blockers"]


def test_rehearsal_covers_all_five_problem_pairs():
    checks = study.regression_checks()
    assert len(checks) == 14
    assert sum(bool(c["parent"]) for c in checks) == 4
    import json
    previous = json.loads((study.RESULTS.parent / "SK069K-submitted-summary.json").read_bytes())
    assert {c["id"] for c in checks if c["required"]} == set(previous["failed_turns"])
