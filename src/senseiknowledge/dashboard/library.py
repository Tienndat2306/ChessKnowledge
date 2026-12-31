"""Read models and transactional revision editing for the private dashboard."""
import json
from uuid import uuid4

import chess
from sqlalchemy import text

from senseiknowledge import review
from senseiknowledge.contracts import Hit
from senseiknowledge.retrieval.evidence import preview
from senseiknowledge.review import advice, publication, quality
from senseiknowledge.ingest import Manifest, digest, store
from senseiknowledge.retrieval.lexical import rank_rows

PAGE = 24


def rows(conn, sql, **values):
    return [dict(r) for r in conn.execute(text(sql), values).mappings()]


def summary(conn):
    library = rows(conn, """
        SELECT count(*) AS total, coalesce(sum(n),0)::bigint AS editions,
               count(*) FILTER (WHERE n=2) AS bilingual,
               count(*) FILTER (WHERE n=1) AS missing,
               count(*) FILTER (WHERE en) AS en, count(*) FILTER (WHERE vi) AS vi
        FROM (
            SELECT concept_id, count(*) AS n, bool_or(language='en') AS en, bool_or(language='vi') AS vi
            FROM documents GROUP BY concept_id
        ) coverage
    """)[0]
    return dict(library=library,
                counts=dict(conn.execute(text("SELECT status,count(*) FROM revisions GROUP BY status")).all()),
                active=conn.scalar(text("SELECT release_id FROM releases WHERE active")),
                sources=conn.scalar(text("SELECT count(*) FROM sources")),
                schedules=conn.scalar(text("SELECT count(*) FROM collection_schedules WHERE enabled")))


def lessons(conn, status, language, query, offset, preferred="vi", quality_filter=""):
    # Select one latest revision per language, then one row per concept. A match
    # in the other language must not replace the title in the interface language.
    return rows(conn, """
        WITH latest AS (
            SELECT d.*, r.revision, r.title, r.source_id, r.status, r.normalized_digest,
                   CASE r.status WHEN 'validated' THEN 1 WHEN 'draft' THEN 2 WHEN 'approved' THEN 3
                       WHEN 'quarantined' THEN 4 WHEN 'published' THEN 5 ELSE 6 END AS priority
            FROM documents d
            JOIN LATERAL (
                SELECT revision, title, source_id, status, normalized_digest FROM revisions
                WHERE document_id=d.document_id ORDER BY revision DESC LIMIT 1
            ) r ON true
        )
        SELECT r.document_id,r.revision,r.title,r.status,r.source_id,r.language,r.domain,r.topic,r.concept_id,
               p.document_id IS NOT NULL AS has_peer, p.document_id AS peer_id, p.status AS peer_status,
               q.priority AS urgent,q.outcome,
               (a.release_id IS NOT NULL AND r.status='published') AS active,count(*) OVER() AS total
        FROM latest r LEFT JOIN latest p ON p.concept_id=r.concept_id AND p.language<>r.language
        LEFT JOIN (SELECT t.* FROM teaching_queue t JOIN eligible_sources USING(source_id)) q
            ON q.concept_id=r.concept_id
        LEFT JOIN (SELECT m.* FROM release_members m JOIN releases USING(release_id) WHERE active) a
            ON (a.document_id,a.revision)=(r.document_id,r.revision)
        WHERE (r.language=:preferred OR p.document_id IS NULL)
          AND (:state='' OR :state IN (r.status,p.status))
          AND (:quality='' OR q.outcome=:quality OR (:quality='tracked' AND q.outcome IS NOT NULL)
               OR (:quality='annotated' AND q.outcome IS NOT NULL
                   AND r.normalized_digest=ANY(CAST(:notes AS text[]))
                   AND p.normalized_digest=ANY(CAST(:notes AS text[])))
               OR (:quality='priority' AND q.priority AND q.outcome<>'ready'))
          AND (:lang='' OR :lang IN (r.language,p.language)
               OR (:lang='bilingual' AND p.document_id IS NOT NULL)
               OR (:lang='missing' AND p.document_id IS NULL))
          AND (:q='' OR strpos(lower(concat_ws(' ',r.title,r.document_id,r.source_id,
                                                     p.title,p.document_id,p.source_id)),lower(:q))>0)
        ORDER BY CASE WHEN :quality<>'' AND q.outcome='revise' THEN 0
                      WHEN :quality<>'' AND q.priority THEN 1 ELSE 2 END,
                 least(r.priority,p.priority),r.concept_id LIMIT :limit OFFSET :offset
    """, state=status, lang=language, preferred=preferred, quality=quality_filter,
         notes=advice.annotated_digests() if quality_filter == "annotated" else [],
         q=query, limit=PAGE, offset=offset)


def detail(conn, doc, rev):
    data = rows(conn, """
        SELECT r.*,d.language,d.domain,d.topic,d.concept_id,s.owner_name,s.attribution,s.permission_evidence,s.expires_at,
               s.revoked_at,es.source_id IS NOT NULL AS eligible,
               s.permitted_uses @> '{"embedding": true}' AS embedding,
               s.revoked_at IS NULL AND (s.expires_at IS NULL OR s.expires_at>now())
                  AND s.permitted_uses @> '{"storage": true}' AS readable,
               e.moves_san, e.final_fen, b.batch_id, b.raw_digest,b.acquired_at,b.parser_revision,
               b.stage, b.run_id
        FROM revisions r JOIN documents d USING(document_id)
        JOIN sources s USING(source_id) LEFT JOIN eligible_sources es USING(source_id)
        LEFT JOIN examples e USING(document_id,revision)
        JOIN LATERAL (
            SELECT bi.batch_id,i.* FROM batch_items bi JOIN imports i USING(run_id)
            WHERE (bi.document_id,bi.revision)=(r.document_id,r.revision)
            ORDER BY i.acquired_at,bi.batch_id LIMIT 1
        ) b ON true
        WHERE r.document_id=:doc AND r.revision=:rev
    """, doc=doc, rev=rev)
    if not data:
        raise ValueError("unknown_revision")
    item = data[0]
    item["versions"] = rows(conn, """
        SELECT r.document_id,r.revision,r.status,d.language,r.title,es.source_id IS NOT NULL AS eligible,
               (r.status='published' AND es.source_id IS NOT NULL AND EXISTS (
                   SELECT 1 FROM release_members m JOIN releases l USING(release_id)
                   WHERE l.active AND (m.document_id,m.revision)=(r.document_id,r.revision)
               )) AS live
        FROM revisions r JOIN documents d USING(document_id)
        LEFT JOIN eligible_sources es USING(source_id) WHERE d.concept_id=:concept
        ORDER BY d.language,r.revision DESC
    """, concept=item["concept_id"])
    if not item["readable"] or item["stage"] == "collecting":
        for name in ("payload", "moves_san", "final_fen"):
            item[name] = None
    if item["payload"] and item["eligible"]:
        state = quality.case(conn,item["concept_id"])
        if state:
            item["teaching"] = dict(state)
            if rev == state[item["language"] + "_revision"]:
                item["teaching"]["advice"] = advice.screen(conn, state)
            if state["en_status"] == state["vi_status"] == "validated":
                pair = publication.editions(conn, item["concept_id"])
                if len(pair) == 2:
                    item["teaching"]["token"] = publication.stamp(state, pair)
    if item["payload"] and item["moves_san"]:
        item["puzzle"] = conn.scalar(text("""
            SELECT p.evidence FROM puzzle_evidence p
            WHERE p.concept_id=:concept AND :doc IN (p.en_doc,p.vi_doc)
              AND (p.revision=:rev OR EXISTS (
                  SELECT 1 FROM teaching_cases c WHERE c.concept_id=p.concept_id AND c.base_revision=:rev
              ))
        """), dict(concept=item["concept_id"], rev=rev, doc=doc))
        example = item["payload"]["example"]
        board = chess.Board(example["start_fen"])
        item["positions"] = [board.board_fen()]
        for move in example["moves_uci"]:
            board.push_uci(move)
            item["positions"].append(board.board_fen())
    if item["payload"] and item["status"] == "validated":
        item["hints"] = review.review_hints(conn, item)
    return item


def correct(conn, current, changes, *, translate=False):
    if not current["payload"] or not current["readable"]:
        raise ValueError("unavailable")
    doc, rev = current["document_id"], current["revision"]
    if conn.scalar(text("SELECT max(revision) FROM revisions WHERE document_id=:d"), dict(d=doc)) != rev:
        raise ValueError("stale_revision")
    previous = {"intents": [], "example": None} | current["payload"]
    changed = previous | changes
    changed["intents"] = sorted(changed["intents"])
    if translate:
        if any(v["language"] != current["language"] for v in current["versions"]):
            raise ValueError("translation_exists")
        if current["status"] == "withdrawn":
            raise ValueError("unavailable")
        language = "en" if current["language"] == "vi" else "vi"
        changed.update(document_id=current["concept_id"] + "." + language, language=language)
    if changed == previous or (translate and changed["text"] == previous["text"]):
        raise ValueError("unchanged")
    batch = "edit-" + uuid4().hex
    name = "lesson.json"
    changed.update(revision=1 if translate else rev+1, status="draft")
    original = json.dumps(changed, ensure_ascii=False, sort_keys=True).encode()
    sha = digest(original)
    source = current["source_id"]
    manifest = Manifest(batch_id=batch, source_id=source, owner=current["owner_name"],
                        attribution=current["attribution"], locator="dashboard", storage=True, files=[name])
    new_doc, new_rev = store(conn, manifest, name, original, locator=current["locator"])
    run = digest(f"{source}:{sha}:editor-1".encode())
    conn.execute(text("""
        INSERT INTO imports(run_id,source_id,raw_digest,original,parser_revision,stage,checkpoint,counts)
        VALUES (:id,:s,:digest,:data,'editor-1','parsed',jsonb_build_object('parent',CAST(:parent AS text)),
                '{"parsed": 1,"rejected": 0}')
    """), dict(id=run, s=source, digest=sha, data=original, parent=current["run_id"]))
    conn.execute(text("INSERT INTO batch_items VALUES (:b,:n,:id,:doc,:rev)"),
                 dict(b=batch, n=name, id=run, doc=new_doc, rev=new_rev))
    return f"{new_doc}/{new_rev}" if translate else str(new_rev)


def publish_pair(conn, current, peer_revision):
    # The client specifies only a revision. Derive the other document from this concept.
    latest = {}
    for row in current["versions"]:
        latest.setdefault(row["language"], row)
    lang = current["language"]
    peer = latest.get("vi" if lang == "en" else "en")
    if (not peer or peer["revision"] != peer_revision or latest[lang]["revision"] != current["revision"]
            or current["status"] != "approved" or peer["status"] != "approved"):
        raise ValueError("stale_revision")
    other = detail(conn, peer["document_id"], peer_revision)
    review.require_complete(conn, other["batch_id"])
    pair = [(item["document_id"], item["revision"]) for item in (current, other)]
    return review.publish_pair(conn, pair, current["concept_id"])


def inspect(conn, lookup, address="em"):
    params, found = rank_rows(conn, lookup)
    if not found:
        raise ValueError("no_release")
    evidence = []
    for row in found:
        if not row["chunk_id"]:
            continue
        trace = rows(conn, """
            SELECT c.document_id,c.section_path,c.keywords,r.locator,r.normalized_digest,
                   r.reviewer,r.reviewed_at,r.reason,s.expires_at,s.permission_evidence
            FROM chunks c JOIN revisions r USING(document_id,revision)
            JOIN eligible_sources s USING(source_id) WHERE c.chunk_id=:id
        """, id=row["chunk_id"])
        if not trace:
            raise ValueError("unavailable")
        evidence.append(dict(row) | trace[0])
    hits = [Hit.model_validate({k: row[k] for k in Hit.model_fields}) for row in evidence]
    return dict(preview=preview(lookup, hits, address), squares=params["squares"],
                release_id=found[0]["release_id"], intent=params["intent"], terms=params["terms"],
                labels=params["labels"], allowed=params["allowed"], hits=evidence)


CATALOGS = {
    "sources": """
        SELECT s.source_id,s.owner_name,s.locator,s.attribution,s.permitted_uses,s.expires_at,
               s.revoked_at,s.permission_evidence,e.source_id IS NOT NULL AS eligible,
               c.policy->>'format' AS format, c.policy->>'evidence' AS storage_evidence,
               (SELECT count(*) FROM revisions r WHERE r.source_id=s.source_id) AS lessons
        FROM sources s LEFT JOIN eligible_sources e USING(source_id) LEFT JOIN collectors c USING(source_id)
        ORDER BY s.source_id""",
    "feeds": """
        SELECT c.source_id,c.policy->'feed'->>'kind' AS kind, s.locator,s.expires_at,
               sc.enabled,sc.once_only,sc.every_minutes,sc.next_at,sc.last_at,sc.last_batch,sc.last_result,
               s.revoked_at IS NULL AND (s.expires_at IS NULL OR s.expires_at>now())
                 AND s.permitted_uses @> '{"storage": true}' AS available,
               b.batch_id,i.stage,i.counts,i.checkpoint,b.size_bytes
        FROM collectors c JOIN sources s USING(source_id)
        JOIN collection_schedules sc USING(source_id)
        LEFT JOIN collections b ON b.batch_id=sc.last_batch
        LEFT JOIN imports i USING(run_id)
        WHERE c.policy ? 'feed'
        ORDER BY c.registered_at DESC,c.source_id""",
    "schedules": """
        SELECT c.source_id,c.policy->>'format' AS format,c.policy->>'locator' AS locator,
               sc.enabled,sc.every_minutes,sc.next_at,sc.last_at,sc.last_batch,sc.last_result,
               sc.once_only,c.policy->'feed'->>'kind' AS kind,
               s.revoked_at IS NULL AND (s.expires_at IS NULL OR s.expires_at>now())
                 AND s.permitted_uses @> '{"storage": true}' AS available
        FROM collectors c JOIN sources s USING(source_id) LEFT JOIN collection_schedules sc USING(source_id)
        WHERE s.locator NOT LIKE 'upload/%'
        ORDER BY c.source_id""",
    "batches": """
        SELECT c.batch_id,c.release_id,c.source_id,c.size_bytes,c.finished_at,i.acquired_at,i.stage,
               i.counts,i.checkpoint FROM collections c JOIN imports i USING(run_id)
        ORDER BY i.acquired_at DESC,c.batch_id""",
    "releases": """
        SELECT release_id,active,published_at,manifest->>'batch' AS batch,
          (SELECT count(*) FROM release_members m WHERE m.release_id=l.release_id) AS members,
          (SELECT count(*) FROM release_members m JOIN revisions r USING(document_id,revision)
           JOIN eligible_sources s USING(source_id) WHERE m.release_id=l.release_id
           AND r.status='published') AS eligible FROM releases l ORDER BY published_at DESC,release_id""",
    "history": "SELECT * FROM review_events ORDER BY event_id DESC",
}
