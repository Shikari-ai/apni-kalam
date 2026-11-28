"""Download the VIRTUAL STUDENT's voices (not the app's) into tests/e2e/voices/.

The app speaks with hi_IN-pratham-medium (male) and en_US-hfc_male-medium (male).
The student must sound like somebody else, so she uses two female Piper voices
from the official rhasspy/piper-voices repo, pinned to the same commit and SHA-256
as server/fetch_models.py:

    hi_IN-priyamvada-medium   Hindi, female   (CC BY-NC-SA 4.0)
    en_US-lessac-medium       English, female (Blizzard 2013 Lessac licence)

The .onnx files are large (about 63 MB each) and gitignored; run this once:
    python tests/e2e/fetch_voices.py
Re-running is cheap: files with the right size and SHA-256 are kept.
"""
from __future__ import annotations

import hashlib
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOICES_DIR = HERE / "voices"
REV = "613b6e5ad36ddca4e70e171957291483dc244d9f"
URL = "https://huggingface.co/rhasspy/piper-voices/resolve/{rev}/{path}"

# name: (repo folder, (onnx size, sha256), (json size, sha256))
VOICES = {
    "hi_IN-priyamvada-medium": (
        "hi/hi_IN/priyamvada/medium",
        (63516050, "aa63bcf2cd493b55a450f280e23cf77f03afc9af7015e6e5acd43b652f166c88"),
        (4973, "5efc0ccf7529f3528996d46e0fac1f969f681d44a8e55bfa6236ff8841b5d52d"),
    ),
    "en_US-lessac-medium": (
        "en/en_US/lessac/medium",
        (63201294, "5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f"),
        (4885, "efe19c417bed055f2d69908248c6ba650fa135bc868b0e6abb3da181dab690a0"),
    ),
}
# Which voice the scenarios mean by "hi" / "en".
STUDENT = {"hi": "hi_IN-priyamvada-medium", "en": "en_US-lessac-medium"}


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ok(path: Path, size: int, sha: str) -> bool:
    return path.is_file() and path.stat().st_size == size and sha256_of(path) == sha


def download(url: str, dest: Path, size: int, sha: str, tries: int = 3) -> bool:
    part = dest.with_name(dest.name + ".part")
    for attempt in range(1, tries + 1):
        try:
            h, got, t0 = hashlib.sha256(), 0, time.time()
            req = urllib.request.Request(url, headers={"User-Agent": "e2e-voice-fetch/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
                for block in iter(lambda: r.read(1 << 20), b""):
                    out.write(block)
                    h.update(block)
                    got += len(block)
            if got != size or h.hexdigest() != sha:
                raise ValueError(f"checksum mismatch ({got} bytes, {h.hexdigest()[:12]})")
            part.replace(dest)
            print(f"  {dest.name}: {got / 1e6:.1f} MB in {time.time() - t0:.0f} s")
            return True
        except Exception as e:  # network or checksum: retry, then give up
            print(f"  {dest.name}: attempt {attempt}/{tries} failed: {e}")
            part.unlink(missing_ok=True)
            time.sleep(2 * attempt)
    return False


def voice_paths(lang: str) -> tuple[Path, Path]:
    name = STUDENT[lang]
    return VOICES_DIR / f"{name}.onnx", VOICES_DIR / f"{name}.onnx.json"


def ensure() -> bool:
    VOICES_DIR.mkdir(parents=True, exist_ok=True)
    good = True
    for name, (folder, onnx, js) in VOICES.items():
        for suffix, (size, sha) in ((".onnx", onnx), (".onnx.json", js)):
            dest = VOICES_DIR / (name + suffix)
            if ok(dest, size, sha):
                continue
            print(f"fetching {dest.name}")
            url = URL.format(rev=REV, path=f"{folder}/{name}{suffix}")
            good = download(url, dest, size, sha) and good
    return good


if __name__ == "__main__":
    sys.exit(0 if ensure() else 1)
