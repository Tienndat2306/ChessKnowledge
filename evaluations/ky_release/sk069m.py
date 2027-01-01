"""Focused regression on disclosed SK-06.9L prompts. Never a new acceptance run."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from . import rehearsal, sk069l
from .rehearsal import docker, stage_candidate
from .score import check


def cases(study):
    required = {
        "draw-away": (["Qxe5", "Rc1+", "Kf2"],) * 2,
        "case-gap": (["003EP"],) * 2,
        "same-rank": (["003eP"],) * 2,
        "expensive": (["exposes the queen"], ["lộ hậu"]),
        "choice": (["answers the check"], ["vừa đỡ chiếu"]),
    }
    members = sk069l.members(sk069l.inventory())
    for family, target, who, en, vi, _ in study["pairs"]:
        if family not in required:
            continue
        for i, lang in enumerate(("en", "vi")):
            doc = f"{target}.{lang}"
            yield dict(id=family+"-"+lang, lang=lang, question=(en, vi)[i],
                       chunk=f"{doc}.r{members[doc]}.c01" if target else None,
                       required=required[family][i], address=who if lang == "vi" else "you")


def probe_regression(backend, study, image):
    script = """
import httpx, json, sys, uuid
data = json.load(sys.stdin)
with httpx.Client(timeout=100, trust_env=False) as c:
    models = c.get('http://ollama:11434/api/ps').raise_for_status().json()['models']
    assert any(m['digest'] == data['model'] for m in models)
    base = 'http://frontend/api'
    c.post(base+'/auth/register', json=dict(username='RegressionReader', password=uuid.uuid4().hex)).raise_for_status()
    url = base+'/coach/sessions'
    for item in data['cases']:
        args = dict(mentor='sensei_ky', mode='ollama')
        sid = c.post(url, json=args).raise_for_status().json()['id']
        turn = dict(question=item['question'], request_id=uuid.uuid4().hex, ui=item['lang'])
        reply = c.post(url+'/'+sid+'/messages', json=turn).raise_for_status().json()
        refs = reply.get('citations') or []
        print(json.dumps(dict(id=item['id'], source=reply['source'], reply=reply['reply'],
                              refs=[r['chunk_id'] for r in refs])), flush=True)
        assert reply['language'] == item['lang'], item['id']
        assert all(word in reply['reply'] for word in item['required']), item['id']
        assert item['address'] in reply['reply'].casefold().split(), item['id']
        if item['chunk']:
            assert reply['source'] == 'ollama' and len(refs) == 1, item['id']
            assert refs[0]['chunk_id'] == item['chunk'] and refs[0]['release_id'] == data['release']
            if item['chunk'].startswith('chess.wiki.'):
                assert 'CC BY-SA 4.0' in refs[0]['attribution'] and 'oldid=' in refs[0]['attribution']
        else:
            assert reply['source'] == 'fallback' and not refs and '003eP' not in reply['reply']
"""
    payload = dict(model=study["digest"], release=study["release"], cases=list(cases(study)))
    check(len(payload["cases"]) == 10, "Missing regression cases")
    rows = docker("exec", "-i", backend, "python", "-c", script,
                  input=json.dumps(payload).encode(), timeout=600)
    report = dict(regression_only=True, backend=image, model=payload["model"], release=payload["release"],
                  turns=[json.loads(line) for line in rows.splitlines()])
    print(json.dumps(report, indent=2), flush=True)


def build(chess, temp):
    stage = temp / "stage"
    stage_candidate(chess, stage, regression=True)
    check(docker("image", "inspect", "--format", "{{.Id}}", "sk069l-ready:candidate").decode().strip()
          == sk069l.protocol("ready")["backend"], "Unexpected parent image")
    context = temp / "context"
    context.mkdir()
    for name in ("intent.py", "ky_support.py", "puzzle_detail.py"):
        shutil.copyfile(stage / "backend/app/coach" / name, context / name)
    (context / "Dockerfile").write_text(
        "FROM sk069l-ready:candidate\nCOPY *.py /app/backend/app/coach/\n", encoding="ascii")
    docker("build", "--network=none", "--pull=false", "-t", "sk069m:regression",
           "--iidfile", str(temp / "image"), str(context))
    return (temp / "image").read_text().strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chess-root", required=True, type=Path)
    parser.add_argument("--db", default="sk06demo143c62bceebb7e06-knowledge-db-1")
    parser.add_argument("--stage", type=Path)
    args = parser.parse_args()
    chess = args.chess_root.resolve(strict=True)
    if args.stage:
        stage_candidate(chess, args.stage, regression=True)
    else:
        with tempfile.TemporaryDirectory(prefix="sk069m-") as folder:
            temp = Path(folder)
            rehearsal.rehearse(chess, args.db, temp, final=True, regression_image=build(chess, temp))
