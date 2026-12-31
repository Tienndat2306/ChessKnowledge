import json

import pytest
from sqlalchemy import text

from senseiknowledge import review
from senseiknowledge.coaching import key_for, notes, THEMES, score
from senseiknowledge.ingest import ingest
from senseiknowledge.teaching_batch import enroll_batch, upgrade
from senseiknowledge.enrichment import enrich
from test_dashboard import admin
from test_postgres import db
from test_feeds import META, web, tick
from test_enrichment import MATE, PG, WIKI

CHECKS = dict(accuracy=True,reasoning=True,transfer=True,translation=True)


def test_coaching_notes():
    assert len(notes())==100
    assert len({n["position"] for n in notes().values()})==100
    for item in notes().values():
        assert item["theme"] in THEMES and item["en"]!=item["vi"]
    assert "g3" in notes()["00347"]["vi"]
    assert "f2" in notes()["002Hv"]["en"]
    assert score("#+2",True)=="chiếu hết sau 2 nước"
    assert score("#-1",False)=="mated in 1"
    assert key_for({"start_fen":"a","moves_uci":["b"]})!=key_for({"start_fen":"b","moves_uci":["a"]})


@PG
def test_batch_and_assessment(db,admin,web,tmp_path):
    zstd=pytest.importorskip("zstandard")
    _,responses=web
    responses.append(("application/zstd",zstd.ZstdCompressor().compress((MATE+"\n").encode()),200))
    assert admin.post("/admin/feeds",json=META|dict(kind="lichess_archive",rows=1)).is_success
    assert tick(db,tmp_path)
    batch=admin.get("/admin/catalog/feeds").json()[0]["batch_id"]
    enrich(db,tmp_path,batch)
    with pytest.raises(ValueError,match="missing_embedding_rights"):
        upgrade(db,tmp_path,batch,semantic=True,apply=True)
    assert "result" not in upgrade(db,tmp_path,batch)[0]
    assert upgrade(db,tmp_path,batch,apply=True)[0]["result"]=="created"
    assert upgrade(db,tmp_path,batch,apply=True)[0]["result"]=="existing"
    concept="lichess.puzzle.7032"
    doc=concept+".vi"
    def current():
        return admin.get(f"/admin/lesson/{doc}/3").raise_for_status().json()
    item=current()
    assert item["puzzle"]["meta"]["id"]=="p2" and item["teaching"]["outcome"]=="pending"
    assert item["payload"]["revision"]==3 and item["moves_san"]==["Qh4#"]
    assert item["teaching"]["advice"]["engine"]["moves"] == 1
    assert item["teaching"]["advice"]["mates"] == ["Qh4#"]
    assert len(admin.get("/admin/lessons?quality_filter=priority").json())==1
    approve=dict(document_id=doc,revision=3,status="validated",action="approve",reason="test")
    assert admin.post("/admin/change",json=approve).json()["detail"]=="assessment_required"
    data=dict(concept=concept,en=3,vi=3,previous=None,checks=CHECKS,reason="Disposable review")
    assert admin.post("/admin/assessment",json=data|dict(checks={})).status_code==422
    assert admin.post("/admin/assessment",json=data|dict(en=1)).status_code==409
    assert admin.post("/admin/assessment",json=data|dict(checks=CHECKS|dict(accuracy=False))).json()=={"result":"revise"}
    assert admin.post("/admin/assessment",json=data).status_code==409
    data["previous"]=current()["teaching"]["id"]
    assert admin.post("/admin/assessment",json=data).json()=={"result":"ready"}
    assert admin.get("/admin/lessons?quality_filter=priority").json()==[]
    assert admin.post("/admin/change",json=approve).is_success
    with db.begin() as conn:
        with pytest.raises(ValueError,match="assessment_required"):
            review.decide(conn,doc,2,"Test","approved","test")
    changed=dict(title="Edited test",text="Modified example",aliases=[],intents=[],example=None)
    edit=approve|dict(document_id=concept+".en",action="edit",edit=changed)
    assert admin.post("/admin/change",json=edit).is_success
    assert current()["teaching"]["outcome"]=="pending"
    assert current()["teaching"]["advice"] is None
    assert admin.post("/admin/assessment",json=data).status_code==409
    assert admin.post("/admin/change",json=edit|dict(action="validate",status="draft",revision=4,edit=None)).is_success
    assert admin.post("/admin/assessment",json=data|dict(en=4,previous=None)).json()["detail"]=="example_mismatch"
    with db.begin() as conn:
        with pytest.raises(ValueError,match="assessment_required"):
            review.publish(conn,item["batch_id"])
        assert not conn.scalar(text("SELECT count(*) FROM releases"))
        review.revoke(conn,"daily")
        assert not conn.scalar(text("SELECT count(*) FROM teaching_reviews"))
    assert not admin.get(f"/admin/lesson/{doc}/3").json().get("teaching")


@PG
def test_reference_enrollment(db,admin):
    path=WIKI/"fork"
    m=json.loads((path/"manifest.json").read_text("utf8"))
    with db.begin() as conn:
        ingest(conn,path)
        review.grant(conn,m["source_id"],"Test only")
        review.validate(conn,m["batch_id"])
        assert enroll_batch(conn,m["batch_id"])==1
        assert enroll_batch(conn,m["batch_id"])==0
    row,=admin.get("/admin/lessons?quality_filter=tracked").json()
    assert row["outcome"]=="pending"
    data=dict(concept=row["concept_id"],en=1,vi=1,previous=None,checks=CHECKS,reason="Temporary")
    assert admin.post("/admin/assessment",json=data).is_success
    with db.begin() as conn:
        for lang in ("en","vi"):
            review.decide(conn,row["concept_id"]+"."+lang,1,"Test","approved","Temporary")
        assert review.publish(conn,m["batch_id"])
