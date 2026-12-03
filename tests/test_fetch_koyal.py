"""fetch_models.ensure_koyal from the zip on Cloudflare R2: download the parts, join, check, unpack.

A small fake zip stands in for Koyal's 566 MB one, served from a file:// folder URL."""
import hashlib
import io
import zipfile
from pathlib import Path

import pytest

from server import fetch_models as fm

FILES = {"tokens.txt": b"a 0\nb 1\n", "encoder.int8.onnx": b"int8" * 5000, "encoder.onnx": b"fp32" * 9000}


def sha(b):
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def hosted(tmp_path, monkeypatch):
    """Koyal's zip in two parts in tmp/host, pinned like the real one; models go to tmp/models."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in FILES.items():
            z.writestr(fm.KOYAL_ZIP_FOLDER + n, b)
    data = buf.getvalue()
    host = tmp_path / "host"
    host.mkdir()
    half = len(data) // 2
    parts = {"k.zip.001": data[:half], "k.zip.002": data[half:]}
    for n, b in parts.items():
        (host / n).write_bytes(b)
    models = tmp_path / "models"
    monkeypatch.setattr(fm, "MODELS", models)
    monkeypatch.setattr(fm, "KOYAL_DIR", models / "koyal-hi-120m-onnx")
    monkeypatch.setattr(fm, "KOYAL_ZIP", ("k.zip", len(data), sha(data)))
    monkeypatch.setattr(fm, "KOYAL_ZIP_PARTS", {n: (len(b), sha(b)) for n, b in parts.items()})
    pins = {n: (len(b), sha(b)) for n, b in FILES.items()}
    monkeypatch.setattr(fm, "KOYAL_FILES", {n: pins[n] for n in ("tokens.txt", "encoder.int8.onnx")})
    monkeypatch.setattr(fm, "KOYAL_GPU_FILES", {"encoder.onnx": pins["encoder.onnx"]})
    monkeypatch.setattr(fm, "_no_network", False)
    monkeypatch.delenv("KOYAL_ONNX_REPO", raising=False)
    monkeypatch.setenv("KOYAL_ZIP_URL", host.as_uri())
    return host


def test_a_cpu_build_unpacks_the_int8_files_and_cleans_up(hosted, monkeypatch):
    monkeypatch.setenv("GPU", "0")
    assert fm.ensure_koyal() is True
    got = sorted(p.name for p in fm.KOYAL_DIR.iterdir())
    assert got == ["encoder.int8.onnx", "tokens.txt"]           # no fp32 files on a CPU build
    assert (fm.KOYAL_DIR / "tokens.txt").read_bytes() == FILES["tokens.txt"]
    assert not (fm.MODELS / ".koyal-zip").exists()              # parts and zip deleted


def test_a_gpu_build_adds_only_what_is_missing(hosted, monkeypatch):
    monkeypatch.setenv("GPU", "0")
    assert fm.ensure_koyal() is True
    monkeypatch.setenv("GPU", "1")
    assert fm.ensure_koyal() is True
    assert (fm.KOYAL_DIR / "encoder.onnx").read_bytes() == FILES["encoder.onnx"]
    assert fm.ensure_koyal(allow_download=False) is True        # --verify: all there


def test_a_changed_part_is_never_used(hosted, monkeypatch):
    monkeypatch.setenv("GPU", "0")
    monkeypatch.setattr(fm, "RETRIES", 1)
    (hosted / "k.zip.002").write_bytes(b"not the zip")
    assert fm.ensure_koyal() is False
    assert not any(fm.KOYAL_DIR.glob("*.onnx"))
    assert not (fm.MODELS / ".koyal-zip").exists()


def test_without_a_link_hindi_uses_whisper(hosted, monkeypatch):
    monkeypatch.setenv("KOYAL_ZIP_URL", "")
    monkeypatch.setattr(fm, "KOYAL_ZIP_URL", "")
    assert "not hosted yet" in fm.ensure_koyal()
    monkeypatch.setenv("KOYAL_ZIP_URL", Path(hosted).as_uri())
    assert fm.ensure_koyal(allow_download=False) is False        # --verify: hosted but missing
