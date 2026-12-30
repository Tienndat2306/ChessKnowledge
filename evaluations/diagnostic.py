"""Exploratory retrieval-only diagnostics. No teacher calls or release decisions."""
import argparse
from pathlib import Path

import psutil
from sqlalchemy import text

from .hybrid import Hybrid
from .run import HERE, api, corpus, database, lookup, measure, read, save
from .score import retrieval


def check(engine, searcher, query):
    # Exercise both vector and lexical paths even if the fitted cutoff abstains.
    searcher.threshold = 0.0
    result = searcher(engine, query)
    if not result.hits or result.strategy != "hybrid":
        raise RuntimeError("No vector candidates")
    encode = searcher.encoder.encode
    def down(*args, **kwargs):
        raise RuntimeError("Simulated offline encoder")
    searcher.encoder.encode = down
    fallback = searcher(engine, query)
    if not fallback.hits or fallback.strategy != "lexical":
        raise RuntimeError("Lexical recovery failed")
    searcher.encoder.encode = encode
    release = searcher.release
    searcher.release = "stale"
    if searcher(engine, query).strategy != "lexical":
        raise RuntimeError("Stale vectors used")
    searcher.release = release
    with engine.begin() as conn:
        conn.execute(text("UPDATE sources SET permitted_uses=permitted_uses - 'embedding'"))
    if searcher.candidates(engine, query)[1]:
        raise RuntimeError("Embedding permission regression")
    with engine.begin() as conn:
        conn.execute(text("UPDATE sources SET revoked_at=now()"))
    if searcher(engine, query).hits:
        raise RuntimeError("Revoked source returned")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bge", action="store_true")
    parser.add_argument("--followup", action="store_true", help="Use SK-04.1F inputs for a one-pass diagnostic")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    study = HERE / "v2" if args.followup else HERE
    cases = read(study/"questions.json")
    dev = [c for c in cases if c["split"]=="dev"]
    protocol = read(study/"protocol.json")
    build = corpus
    if args.followup:
        from .followup import build
        protocol["retrieval_repeats"] = 1
    # Different encoders have different score ranges. Compare on one wider development grid.
    protocol["vector_thresholds"] = [i/100 for i in range(20,97,2)]
    with database(build, protocol.get("chunks", 16)) as (engine, release, _):
        hybrid = Hybrid(engine, release, protocol, bge=args.bge)
        calibration = hybrid.calibrate([lookup(c) for c in dev],[c["expected"] for c in dev])
        with api(hybrid) as url:
            rows = measure(url,cases,"hybrid",release,protocol)
        result = retrieval(rows,{c["id"]:c for c in cases},protocol["retrieval_repeats"])
        check(engine,hybrid,lookup(dev[0]))
        save(args.output,dict(protocol=protocol["id"], repeats=protocol["retrieval_repeats"],
                              encoder=hybrid.encoder.revision, preprocessing=hybrid.encoder.preprocess,
                              release=release, calibration=calibration, retrieval=rows, summary=result,
                              rss_bytes=psutil.Process().memory_info().rss))
        print(result)


if __name__ == "__main__":
    main()
