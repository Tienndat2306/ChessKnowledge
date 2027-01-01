"""SK-06.9E. Bind bilingual introductions to immutable v3 sources before staging."""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import re

from sqlalchemy import create_engine, text

from . import review
from .dashboard import library, protected_change
from .dashboard.scheduler import event
from .indexing import chunks
from .ingest import Lesson
from .review import publication, quality
from .settings import database_url


def proposal(pair, briefs):
    en, vi = pair
    if (not en.get("example") or en["example"] != vi["example"]
            or en["source_id"] != vi["source_id"] or not en["source_id"].startswith("feed-")):
        raise ValueError("unpaired evidence")
    code = en["title"].split()[-1]
    if code not in briefs or not re.fullmatch("[a-zA-Z0-9]{5}", code):
        raise ValueError("unrecognized puzzle")
    texts = []
    for row, lang in zip(pair, ("en", "vi"), strict=True):
        if (row["revision"] != 3 or row["language"] != lang or code not in row["aliases"]
                or row["concept_id"] != "lichess.puzzle." + code.encode().hex()
                or row["title"].split()[-1] != code or "lichess " in row["text"].casefold()):
            raise ValueError("changed or previously edited puzzle")
        intro = f"Lichess {code} · " + briefs[code][lang]
        if len(intro.encode()) > 480 or "\n" in intro or not briefs[code][lang].strip():
            raise ValueError("invalid introduction")
        texts.append(intro + "\n\n" + row["text"])
    return texts


def packet(conn):
    briefs = json.loads(Path("fixtures/coaching/ky_briefs.json").read_bytes())
    members = review.active_members(conn)
    result = []
    for code, brief in sorted(briefs.items()):
        key = "lichess.puzzle." + code.encode("ascii").hex()
        pair = publication.check_pair(conn, key)
        q = quality.case(conn, key)
        if not q or q["outcome"] != "ready" or not q["same_example"]:
            raise ValueError("base assessment changed")
        texts = proposal([r["payload"] for r in pair], briefs)
        item = dict(code=code, stamp=publication.stamp(q, pair), concept=key,
                    source=pair[0]["source_id"], attribution=pair[0]["attribution"],
                    fen=pair[0]["start_fen"], moves=pair[0]["moves_san"])
        for r, body in zip(pair, texts, strict=True):
            lang = r["language"]
            if (r["status"] != "published" or members.get(r["document_id"]) != 3
                    or r["normalized_digest"] != brief[lang + "_base"]
                    or not r["locator"] or r["attribution"] != "Lichess Open Database"):
                raise ValueError("source or release changed")
            lesson = Lesson.model_validate(r["payload"] | dict(text=body, revision=4))
            if len(list(chunks(lesson))) != 1:
                raise ValueError("expected a single passage")
            item[lang + "_locator"] = r["locator"]
            item[lang] = body
        result.append(item)
    if len(result) != 99:
        raise ValueError("incomplete packet")
    fingerprint = hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return fingerprint, result


def render(fingerprint, items):
    sections = []
    for row in items:
        body = ""
        for lang in ("vi", "en"):
            intro, original = row[lang].split("\n\n", 1)
            body += (f'<div lang="{lang}"><b>{lang.upper()}</b><br><small>{escape(row[lang + "_locator"])}</small><p>{escape(intro)}</p>'
                     f'<pre>{escape(original)}</pre></div>')
        sections.append(f'<article id="{row["code"]}"><h2>{row["code"]} · v3 → v4</h2>'
                        f'<small>{escape(row["attribution"])} · {escape(row["source"])}<br>'
                        f'{escape(row["fen"])}</small>'
                        f'<p>{escape(" ".join(row["moves"]))}</p><section>{body}</section></article>')
    return ('<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width, initial-scale=1"><title>SK-06.9E · 99 bài Lichess</title>'
            '<style>body{font:16px/1.55 system-ui;max-width:1100px;margin:auto;padding:18px;color:#163b37}'
            'article{border-top:1px solid #abb;padding:12px 0;break-inside:avoid}'
            'section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:20px}'
            'section p{padding:16px;background:#e1f5ed}small,pre,code{overflow-wrap:anywhere}'
            'pre{font:inherit;white-space:pre-wrap;color:#445}</style>'
            '<h1>SK-06.9E · 99 bài Lichess song ngữ</h1>'
            f'<code>{fingerprint}</code><p>Đoạn mới có nền xanh. Phần còn lại giữ nguyên. '
            'Đối chiếu nguồn, độ chính xác, lập luận, khả năng áp dụng và bản dịch trước khi duyệt.</p>'
            + "".join(sections) + "</html>")


def stage(conn, expected):
    reason = f"SK-06.9E · Draft introductions · {expected}"
    protected_change(conn, reason)
    fingerprint, items = packet(conn)
    if expected != fingerprint:
        raise ValueError("review packet changed")
    for item in items:
        for lang in ("en", "vi"):
            doc = item["concept"] + "." + lang
            current = library.detail(conn, doc, 3)
            rev = int(library.correct(conn, current, {"text": item[lang]}))
            updated = library.detail(conn, doc, rev)
            if rev != 4 or updated["payload"]["text"] != item[lang]:
                raise ValueError("unexpected revision")
            event(conn, "SK-06.9E", "edit", doc + ".r3", reason, str(rev))
            status, = review.validate(conn, updated["batch_id"], only=(doc, rev)).values()
            if status != "validated":
                raise ValueError((doc, status))
            event(conn, "SK-06.9E", "validate", doc + ".r4", reason, status)
        if quality.case(conn, item["concept"])["outcome"] != "pending":
            raise ValueError("new bilingual assessment required")
    return len(items)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", metavar="PACKET_SHA256", help="Create validated drafts in the demo")
    args = parser.parse_args()
    db = create_engine(database_url())
    with db.begin() as conn:
        if args.stage:
            if db.url.database != "skdemo":
                raise ValueError("demo only")
            print(stage(conn, args.stage))
        else:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            print(render(*packet(conn)))
