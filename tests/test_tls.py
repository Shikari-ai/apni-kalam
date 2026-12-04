"""Room mode over HTTPS (server/tls.py): this laptop's own certificate, made once, made again only
when a name is missing.

Run from the repo root:  python -m pytest tests/test_tls.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
pytest.importorskip("cryptography")
from cryptography import x509  # noqa: E402

from server import tls  # noqa: E402


def names(cert_file: Path) -> tuple[set, set]:
    san = x509.load_pem_x509_certificate(cert_file.read_bytes()).extensions.get_extension_for_class(
        x509.SubjectAlternativeName).value
    return set(san.get_values_for_type(x509.DNSName)), {str(a) for a in san.get_values_for_type(x509.IPAddress)}


def test_off_unless_asked(monkeypatch):
    monkeypatch.delenv("APP_TLS", raising=False)
    assert not tls.wanted()
    for v in ("1", "on", "true", "YES"):
        monkeypatch.setenv("APP_TLS", v)
        assert tls.wanted()


def test_certificate_names_this_laptop_and_app_hosts(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_HOSTS", "192.168.1.20, kalam-room.local")
    cert, key = tls.ensure_cert(tmp_path)
    assert cert.exists() and key.exists() and b"PRIVATE KEY" in key.read_bytes()
    dns, ips = names(cert)
    assert {"localhost", "kalam-room.local"} <= dns and {"127.0.0.1", "192.168.1.20"} <= ips


def test_made_once_and_again_only_for_a_new_name(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_HOSTS", "192.168.1.20")
    cert, _ = tls.ensure_cert(tmp_path)
    first = cert.read_bytes()
    assert tls.ensure_cert(tmp_path)[0].read_bytes() == first          # reused
    monkeypatch.setenv("APP_HOSTS", "192.168.1.20,10.0.0.7")
    assert tls.ensure_cert(tmp_path)[0].read_bytes() != first          # the room's new address
    assert "10.0.0.7" in names(cert)[1]
