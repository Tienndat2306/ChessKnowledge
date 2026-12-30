"""SK-04.1F study inputs. No new lessons enter a persistent database."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STUDY = HERE / "v2"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def pins(chess):
    files = [HERE / name for name in ("run.py", "ky.py", "score.py", "hybrid.py", "model.py",
                                      "followup.py", "corpus.json")]
    files += list(STUDY.glob("*.json"))
    files += list((ROOT / "src/senseiknowledge").rglob("*.py"))
    for group in ("seed", "foundations"):
        files += list((ROOT / "fixtures" / group).glob("*.json"))
    coach = chess / "backend/app/coach"
    inputs = {f.relative_to(ROOT).as_posix(): f for f in files}
    inputs.update({"coach/" + f.relative_to(coach).as_posix(): f for f in coach.rglob("*.py")})
    if "coach/ky_support.py" not in inputs:
        raise ValueError("SK-04.1E coach required")
    return {k: hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for k, f in sorted(inputs.items())}


def build(folder):
    from .run import save

    batch = read(STUDY / "protocol.json")["corpus"]
    foundation = ROOT / "fixtures/foundations"
    lessons = [read(foundation / name) for name in read(foundation / "manifest.json")["files"]]
    lessons += [read(ROOT / "fixtures/seed" / f"{lang}.json") for lang in ("en", "vi")]
    extra = read(STUDY / "corpus.json")
    for name, en, vi, body, translated, aliases in read(HERE / "corpus.json"):
        if name in ("opposition", "castling"):
            extra.append(dict(name=name, en=[en, body], vi=[vi, translated], aliases=aliases,
                              intents=["rules" if name == "castling" else "explanation"]))
    for item in extra:
        namespace = "eval" if "aliases" in item else "study"
        cid = f"chess.{namespace}." + item["name"]
        for lang in ("en", "vi"):
            title, body = item[lang]
            lessons.append(dict(concept_id=cid, document_id=f"{cid}.{lang}", revision=1, domain="chess",
                                language=lang, title=title, text=body, topic=item["name"], difficulty="beginner",
                                aliases=item.get("aliases", []), intents=item["intents"], example=item.get("example")))
    files = []
    for lesson in lessons:
        files.append(lesson["document_id"] + ".json")
        save(folder / files[-1], lesson | {"source_id": batch})
    save(folder / "manifest.json", dict(batch_id=batch, source_id=batch, files=files, storage=True,
         owner="SenseiKnowledge", locator="synthetic/sk041f", attribution="Synthetic study only"))
    return batch
