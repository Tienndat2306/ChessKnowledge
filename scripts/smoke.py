"""Check an empty local installation without sending any user data."""
import os
from uuid import uuid4

import httpx
from dotenv import load_dotenv

load_dotenv()
port = int(os.getenv("SK_HTTP_PORT", "8091"))
with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5, trust_env=False) as client:
    live = client.get("/health/live")
    if (live.status_code != 200 or live.json() != {"status": "live"}
            or live.headers.get("cache-control") != "no-store"):
        raise SystemExit("Unexpected liveness response")
    print("/health/live 200 live")
    query = dict(request_id=uuid4().hex, domain="chess", language="vi", query="bẫy khai cuộc")
    path = "/v1/retrieve"
    checks = [
        (client.get("/health/ready"), 503, "not_ready"),
        (client.post(path, json=query), 401, "unauthorized"),
        (client.post(path, json=query, headers={"Authorization": "Bearer " + os.environ["SK_READ_TOKEN"]}),
         503, "not_ready"),
    ]
    for response, status, code in checks:
        if (response.status_code != status or response.headers.get("cache-control") != "no-store"
                or response.json() != {"error": {"code": code}}):
            raise SystemExit(f"Unexpected {response.status_code} for {response.request.url.path}")
        print(response.request.url.path, status, code)
