"""Local SK-06.9L startup check. Run inside the candidate backend before admitting chats."""
import os
import time

import httpx

MODEL = "qwen3:1.7b"
DIGEST = "8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7"


def warm(client):
    def available(path):
        models = client.get(path).raise_for_status().json()["models"]
        return any(m.get("name") == MODEL and m.get("digest") == DIGEST
                   and not m.get("remote_host") and not m.get("remote_model") for m in models)

    if not available("/api/tags"):
        raise ValueError("Expected the pinned local model")
    payload = dict(model=MODEL, prompt="", stream=False, keep_alive=-1, options={"num_ctx":4096})
    response = client.post("/api/generate", json=payload).raise_for_status()
    if response.json().get("done") is not True or not available("/api/ps"):
        raise ValueError("Ky model is not resident")


if __name__ == "__main__":
    if (os.getenv("SENSEI_KY_BASE_URL") != "http://ollama:11434"
            or os.getenv("SENSEI_KY_MODEL") != MODEL or os.getenv("SENSEI_KY_KEEP_WARM") != "1"):
        raise SystemExit("Check the candidate's local Ollama configuration")
    start = time.monotonic()
    with httpx.Client(base_url="http://ollama:11434", trust_env=False, timeout=120) as client:
        warm(client)
    print(f"Local Ky model ready in {time.monotonic()-start:.2f}s")
