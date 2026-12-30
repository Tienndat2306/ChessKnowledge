"""Install the pinned local models for the reviewer. No source data is sent."""
from hashlib import file_digest
from pathlib import Path
import shutil
import sys
import zipfile

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluations.model import download

PACKAGES = {
    "en_vi": "86957101aa4099aa9a1a7492e41987d938d3cf0fdaf4fb684c0797a9d567dd16",
    "vi_en": "ebd51b7189b13eccb9238a5777de1d343008c4c05284a8b89610242364433953",
}


def install(pair, archive):
    name = f"translate-{pair}-1_9"
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        tmp = archive.with_suffix(".partial")
        with httpx.stream("GET", f"https://argos-net.com/v1/{name}.argosmodel",
                          timeout=90, follow_redirects=True) as response, tmp.open("wb") as output:
            response.raise_for_status()
            for block in response.iter_bytes():
                output.write(block)
        tmp.replace(archive)
    with archive.open("rb") as file:
        if file_digest(file, "sha256").hexdigest() != PACKAGES[pair]:
            raise ValueError(f"Unexpected model package {archive}")
    with zipfile.ZipFile(archive) as package:
        for part in ("sentencepiece.model", "model/config.json", "model/model.bin",
                     "model/shared_vocabulary.json", "README.md", "metadata.json"):
            path = ROOT / "models" / name / part
            path.parent.mkdir(exist_ok=True, parents=True)
            with package.open(name+"/"+part) as src, path.open("wb") as dest:
                shutil.copyfileobj(src, dest)
    print("Installed", name)


if __name__ == "__main__":
    for pair in PACKAGES:
        install(pair, ROOT / "downloads" / (pair + ".argosmodel"))
    download()
