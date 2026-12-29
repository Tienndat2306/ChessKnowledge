"""Reproducible offline multilingual E5 encoder. Only the explicit setup command downloads."""
import hashlib
from pathlib import Path

import httpx

MODEL = "Xenova/multilingual-e5-small"
REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
FILES = {
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}
ROOT = Path(__file__).resolve().parents[1] / "models" / REVISION
PREPROCESS = "e5-prefix-title-body-512-mean-l2-v1"


def verify(path, digest):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {path.name}")


def download():
    for name, digest in FILES.items():
        path = ROOT / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".partial")
            with httpx.stream("GET", f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}",
                              timeout=120, follow_redirects=True) as r:
                r.raise_for_status()
                with tmp.open("wb") as f:
                    for block in r.iter_bytes():
                        f.write(block)
            verify(tmp, digest)
            tmp.replace(path)
        verify(path, digest)
        print("Verified", name, flush=True)


class Encoder:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, digest in FILES.items():
            verify(ROOT / name, digest)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(ROOT / "onnx/model_quantized.onnx"), opts,
                                            providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)

    def encode(self, value, *, query):
        import numpy as np

        row = self.tokenizer.encode(("query: " if query else "passage: ") + value)
        inputs = dict(input_ids=row.ids, attention_mask=row.attention_mask, token_type_ids=row.type_ids)
        feeds = {v.name: np.asarray([inputs[v.name]], dtype=np.int64) for v in self.session.get_inputs()}
        hidden = self.session.run(None, feeds)[0][0]
        vector = np.average(hidden, axis=0, weights=row.attention_mask)
        vector /= np.linalg.norm(vector)
        if vector.shape != (384,) or not np.isfinite(vector).all():
            raise ValueError("Invalid embedding")
        return vector.tolist()


if __name__ == "__main__":
    download()
