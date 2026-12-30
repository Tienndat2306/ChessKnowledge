"""SK-06.3 conversion, review aids and immutable snapshot checks."""
import json
import os
from pathlib import Path
import shutil
from zipfile import ZipFile

import pytest
from sqlalchemy import text

from senseiknowledge.collection import metadata, prepare
from senseiknowledge.dashboard import assist
from senseiknowledge.dashboard.intake import Intake
from test_dashboard import admin
from test_intake import BASE, META, PROFILE, commit, root, upload
from test_postgres import db

FIX = Path(__file__).resolve().parents[1] / "fixtures/intake"
PG = pytest.mark.skipif(os.getenv("SK_TEST_POSTGRES") != "1", reason="Disposable PostgreSQL")


def meta(fmt, **kwargs):
    return META | dict(filename="book."+fmt, format=fmt, profile=None if fmt in prepare.TABLES | {"pgn"} else PROFILE) | kwargs


def test_protect_chess_terms():
    masked, terms = assist.protect_terms("A passed pawn on e7.", assist.GLOSSARY)
    assert masked == "A 9001 on 9002."
    assert assist.restore_terms("một 9001 trên 9002.", terms) == "Một tốt thông trên e7."
    with pytest.raises(assist.HTTPException):
        assist.restore_terms("Missing terms", terms)


def test_chapters_and_metadata():
    policy = Intake(**meta("txt")).policy()
    rows = list(prepare.records(FIX/"chapters.txt", policy))
    assert [r["topic"] for r in rows] == ["middlegame", "endgame"]
    assert all(r["language"] == "vi" and "definition" in r["intents"] for r in rows)
    parts = list(metadata.lessons(policy, "Advanced tactics", "A fork is a tactic. "*160, "x"))
    assert len(parts) > 1 and all(len(p["text"]) <= 1200 for p in parts)
    assert parts[-1]["difficulty"] == "advanced" and parts[0]["language"] == "en"
    assert len({p["document_id"] for p in parts}) == len(parts)


def test_manual_metadata_and_no_normalization_of_existing_json():
    policy = Intake(**meta("txt", infer_metadata=False)).policy()
    single = next(metadata.lessons(policy, "Advanced endgame", "The pawn is on e7.", "x"))
    assert (single["language"], single["topic"], single["difficulty"]) == ("vi","tactics","beginner")
    with pytest.raises(ValueError):
        Intake(**meta("json", normalize=True, profile=None)).policy()


def test_tables_and_games(tmp_path):
    rows = list(prepare.records(FIX/"lessons.csv", Intake(**meta("csv")).policy()))
    assert [r["document_id"] for r in rows] == ["chess.skewer.vi", "chess.skewer.en"]
    path = tmp_path/"bad.csv"
    path.write_text("wrong,text\nA,B", encoding="utf8")
    with pytest.raises(ValueError, match="bad_table"):
        list(prepare.records(path, Intake(**meta("csv")).policy()))
    games = list(prepare.records(FIX/"games.pgn", Intake(**meta("pgn")).policy()))
    assert len(games) == 2 and games[1]["moves_uci"][-1] == "d8h4"
    assert set(games[0]) == {"kind", "moves_uci", "result"}
    path.write_text('[Event "Bad"]\n\n1. e4 e5 2. Bh6 *', encoding="utf8")
    assert list(prepare.games(path))[0]["_reject"] == "invalid_san"


def test_word_and_excel(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    path = tmp_path/"original"
    with ZipFile(path,"w") as z:
        z.writestr("word/document.xml", """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Open file</w:t></w:r></w:p>
            <w:p><w:r><w:t>A rook belongs on an open file.</w:t></w:r></w:p></w:body></w:document>""")
    assert next(prepare.records(path, Intake(**meta("docx")).policy()))["title"] == "Open file"
    book = openpyxl.Workbook()
    book.active.append(["title","text"])
    book.active.append(["Pawn", "A passed pawn can promote."])
    book.active.append(["Unknown", "=A1"])
    book.save(path)
    records = list(prepare.records(path, Intake(**meta("xlsx")).policy()))
    assert records[0]["topic"] == "endgame" and records[1]["_reject"] == "bad_table"


def test_local_ocr(tmp_path):
    if not shutil.which("tesseract"):
        pytest.skip("Run with processing image")
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    page = writer.add_blank_page(width=500, height=130)
    name = NameObject
    font = DictionaryObject({name("/Type"):name("/Font"), name("/Subtype"):name("/Type1"),
                             name("/BaseFont"):name("/Helvetica")})
    page[name("/Resources")] = DictionaryObject({name("/Font"):DictionaryObject({name("/F1"):font})})
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 26 Tf 18 66 Td (The king and the rook) Tj ET")
    page[name("/Contents")] = writer._add_object(content)
    writer.write(tmp_path/"text.pdf")
    assert "king" in prepare.pdf(tmp_path/"text.pdf")
    prepare.command("pdftoppm","-png","-singlefile",tmp_path/"text.pdf", tmp_path/"image")
    assert "king" in prepare.ocr(tmp_path/"image.png").lower()
    prepare.command("pdftoppm","-jpeg","-singlefile",tmp_path/"text.pdf", tmp_path/"image")
    from pypdf.generic import EncodedStreamObject, NumberObject
    image = EncodedStreamObject()
    image._data = (tmp_path/"image.jpg").read_bytes()
    image.update({name("/Type"):name("/XObject"), name("/Subtype"):name("/Image"),
                  name("/Filter"):name("/DCTDecode"), name("/Width"):NumberObject(1042),
                  name("/Height"):NumberObject(271), name("/ColorSpace"):name("/DeviceRGB"),
                  name("/BitsPerComponent"):NumberObject(8)})
    page[name("/Resources")] = DictionaryObject({name("/XObject"):DictionaryObject({name("/Img"):writer._add_object(image)})})
    content.set_data(b"q 500 0 0 130 0 0 cm /Img Do Q")
    writer.write(tmp_path/"scan.pdf")
    assert "king" in prepare.pdf(tmp_path/"scan.pdf").lower()


@PG
@pytest.mark.parametrize("file,lessons,games", [("chapters.txt",2,0),("games.pgn",0,2),("lessons.csv",2,0)])
def test_confirm_prepared(root, db, admin, file, lessons, games):
    data = (FIX/file).read_bytes()
    preview = upload(admin, meta(file.split(".")[-1]), data)
    assert preview["total"] == 2
    result = commit(admin, preview)
    assert result["outcome"] == "complete"
    assert result["counts"] == dict(lessons=lessons,games=games,rejected=0,duplicates=0)
    assert result["checkpoint"]["original_bytes"] == len(data)
    assert next(root.rglob("original")).read_bytes() == data
    assert len(next(root.rglob("prepared")).read_text(encoding="utf8").splitlines()) == 2
    assert all(r["status"]=="validated" for r in result["lessons"])
    assert not admin.get("/admin/catalog/releases").json()


@PG
def test_modified_prepared_checkpoint(root, db, admin, monkeypatch):
    from senseiknowledge import collection
    collect = collection.collect
    def fail(*a, **kw):
        raise OSError()
    monkeypatch.setattr(collection,"collect",fail)
    job = commit(admin, upload(admin, meta("txt"), (FIX/"chapters.txt").read_bytes()))
    next(root.rglob("prepared")).write_bytes(b"changed")
    monkeypatch.setattr(collection,"collect",collect)
    batch = job["batch_id"]
    admin.post(f"{BASE}/{batch}/resume", json={}).raise_for_status()
    assert admin.get(f"{BASE}/progress/{batch}").json()["outcome"] == "collection_failed"
    with db.connect() as conn:
        assert not conn.scalar(text("SELECT count(*) FROM revisions"))


@PG
def test_assist_permissions_and_review(root, db, admin, monkeypatch):
    doc = commit(admin, upload(admin, META, b"A rook is a piece."))["lessons"][0]
    def ask(action, **kwargs):
        return admin.post("/admin/assist", json=dict(action=action, document_id=doc["document_id"],
                                                      revision=1, **kwargs))
    assert ask("similarity").status_code == 403
    assert ask("machine_translation").is_client_error
    monkeypatch.setattr(assist, "translate", lambda *args:dict(title="Rook", text="A rook.", model="test"))
    assert ask("machine_translation", consent=True).json()["text"] == "A rook."
    assert ask("engine").is_client_error
    with db.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM revisions")) == 1
        conn.execute(text("UPDATE sources SET revoked_at=now()"))
    assert ask("machine_translation",consent=True).is_client_error


@PG
def test_semantic_review(root, db, admin, monkeypatch):
    class Model:
        def encode(self, value):
            return [1,0]
    monkeypatch.setattr(assist,"encoder",Model)
    for index, body in enumerate(["A rook can jump.", "A rook cannot jump."]):
        data = meta("md", embedding=True, source_id=f"notes{index}",
                    profile=PROFILE | dict(language="en",concept_id=f"concept{index}"))
        commit(admin,upload(admin,data,body.encode()))
    response = admin.post("/admin/assist",json=dict(action="similarity", document_id="concept1.en",revision=1))
    match, = response.raise_for_status().json()["matches"]
    assert match["conflict"] and match["document_id"] == "concept0.en"
