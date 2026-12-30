"""Compare rebuilt active results with the read-only demo index."""
import json
import sys

from sqlalchemy import create_engine, text

from senseiknowledge.contracts import Lookup
from senseiknowledge.retrieval.lexical import ranked
from senseiknowledge.settings import database_url


def check(inputs):
    with create_engine(database_url(), isolation_level="REPEATABLE READ").begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='5s'"))
        for row in inputs:
            request = Lookup(request_id="sk066-parity", domain="chess", language=row["lang"],
                             query=row["query"], top_k=3)
            result = ranked(conn, request)
            result.check_request(request)
            if result.release_id != row["release"] or row["chunks"] != [h.chunk_id for h in result.hits]:
                raise ValueError(row["id"])
    print(len(inputs))


if __name__ == "__main__":
    check(json.load(sys.stdin))
