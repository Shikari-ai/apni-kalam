"""Put Koyal's ONNX files (models/koyal-hi-120m-onnx) on Hugging Face, with credit, so any Docker
build can fetch them (server/fetch_models.py ensure_koyal, KOYAL_ONNX_REPO).

The owner runs this, logged in with their own account first (`hf auth login`); it never asks for a
token. Koyal (adalat-ai/koyal-hi-120m-1.0) is CC-BY-4.0: re-sharing is allowed with credit, which
the model card below gives. The original is gated: before publishing, make sure the access terms you
accepted there do not forbid re-hosting.

    python tools/upload_koyal_onnx.py --repo <your-user>/koyal-hi-120m-onnx            # check only
    python tools/upload_koyal_onnx.py --repo <your-user>/koyal-hi-120m-onnx --publish  # upload

Then build with:  KOYAL_ONNX_REPO=<your-user>/koyal-hi-120m-onnx docker compose build
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.fetch_models import KOYAL_FILES, KOYAL_GPU_FILES  # noqa: E402  (the pinned sizes and SHA-256)

SRC = ROOT / "models" / "koyal-hi-120m-onnx"

CARD = """---
license: cc-by-4.0
language:
- hi
base_model: adalat-ai/koyal-hi-120m-1.0
pipeline_tag: automatic-speech-recognition
tags:
- onnx
- sherpa-onnx
- tdt
- transducer
---

# Koyal Hindi 120M, ONNX (for sherpa-onnx)

An ONNX export of **[Koyal Hindi ASR 120M](https://huggingface.co/adalat-ai/koyal-hi-120m-1.0)** by
**Adalat AI**, licensed **CC-BY-4.0**. All credit for the model goes to its authors; please cite their
model card and paper. Koyal's encoder is warm-started from AI4Bharat's
[MahaDhwani](https://huggingface.co/ai4bharat/MahaDhwani_pretrained_conformer).

Changes made (no retraining): the TDT transducer branch was exported to ONNX (encoder, decoder,
joiner, tokens.txt) for sherpa-onnx; the `*.int8.onnx` files are a dynamic int8 quantization of the
MatMul weights for CPUs. The fp32 files give the same word error rate as the original on the FLEURS
Hindi test set (8.6% strict, 418 clips). Made with `tools/export_koyal_onnx.py` of Apni Kalam, an
offline exam scribe for blind students, which uses it for Hindi answers.

| file | use |
|---|---|
| encoder.onnx, decoder.onnx, joiner.onnx | NVIDIA GPU (fp32) |
| encoder.int8.onnx, decoder.int8.onnx, joiner.int8.onnx | CPU (int8) |
| tokens.txt | both |
| cuda.config | onnxruntime CUDA options (memory cap) |

License: [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/), as the original.
"""


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="<your-user>/<name> on Hugging Face")
    ap.add_argument("--publish", action="store_true", help="really create the repo and upload (default: check only)")
    a = ap.parse_args()

    files = {**KOYAL_FILES, **KOYAL_GPU_FILES}
    bad = []
    for name, (size, sha) in files.items():
        p = SRC / name
        if not p.is_file() or p.stat().st_size != size or sha256(p) != sha:
            bad.append(name)
    if bad:
        print(f"These files are missing or not the pinned ones: {', '.join(bad)} (run tools/export_koyal_onnx.py)")
        return 1
    print(f"All {len(files)} files match the SHA-256 pinned in server/fetch_models.py.")

    from huggingface_hub import HfApi
    api = HfApi()
    try:
        who = api.whoami()["name"]
    except Exception:
        print("Not logged in to Hugging Face. Log in yourself first: hf auth login")
        return 1
    print(f"Logged in as {who}. Repo: {a.repo} (public, so a Docker build can download it).")
    if not a.publish:
        print("Check only. Add --publish to create the repo and upload.")
        return 0
    api.create_repo(a.repo, repo_type="model", private=False, exist_ok=True)
    api.upload_file(path_or_fileobj=CARD.encode("utf-8"), path_in_repo="README.md", repo_id=a.repo,
                    commit_message="Model card: Koyal Hindi 120M ONNX, credit to Adalat AI (CC-BY-4.0)")
    for name in files:
        print(f"uploading {name} ...")
        api.upload_file(path_or_fileobj=str(SRC / name), path_in_repo=name, repo_id=a.repo,
                        commit_message=f"Add {name}")
    print(f"Done. Build with: KOYAL_ONNX_REPO={a.repo} docker compose build")
    return 0


if __name__ == "__main__":
    sys.exit(main())
