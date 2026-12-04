"""Room mode over HTTPS (4 Dec 2026): one laptop serves the exam to other devices on the room's Wi-Fi.

A browser gives a page the microphone only in a secure context: https, or http on localhost. A
student's laptop or phone opening http://<this laptop>:8790 gets no microphone at all. With
APP_TLS=1 the server speaks HTTPS with a certificate made here, once, on this laptop (no internet,
no certificate authority): each device shows a warning the first time ("Advanced -> Proceed"), and
after that the page is https and the microphone works.

The certificate lives in DATA_DIR/tls/ (kalam-cert.pem, kalam-key.pem, the key readable by its owner
only) and names localhost, this machine's name and addresses, and anything in APP_HOSTS (comma
separated; in Docker the container cannot see the laptop's Wi-Fi address, so put it there,
e.g. APP_HOSTS=192.168.1.20). It is made again when a name is missing or it has under 30 days left.
"""
from __future__ import annotations

import datetime as dt
import ipaddress
import logging
import os
import socket
from pathlib import Path

log = logging.getLogger("kalam.tls")

VALID_DAYS = 397          # what browsers accept for a server certificate
RENEW_DAYS = 30


def wanted() -> bool:
    return os.environ.get("APP_TLS", "").strip().lower() in ("1", "on", "true", "yes")


def local_addresses() -> list[str]:
    """This machine's IPv4 addresses (no traffic is sent: a UDP "connect" only picks a route)."""
    found: set[str] = {"127.0.0.1"}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    for probe in ("10.255.255.255", "192.168.255.255"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((probe, 1))
                found.add(s.getsockname()[0])
        except OSError:
            pass
    return sorted(a for a in found if not a.startswith("0."))


def wanted_names() -> tuple[list[str], list[str]]:
    """(DNS names, IP addresses) the certificate must cover."""
    dns, ips = {"localhost", socket.gethostname().lower()}, set(local_addresses())
    for h in (x.strip() for x in os.environ.get("APP_HOSTS", "").split(",")):
        if not h:
            continue
        try:
            ips.add(str(ipaddress.ip_address(h)))
        except ValueError:
            dns.add(h.lower())
    return sorted(d for d in dns if d), sorted(ips)


def paths(data_dir: Path) -> tuple[Path, Path]:
    d = Path(data_dir) / "tls"
    return d / "kalam-cert.pem", d / "kalam-key.pem"


def _covers(cert_file: Path, dns: list[str], ips: list[str]) -> bool:
    from cryptography import x509
    try:
        cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except Exception:
        return False
    have_dns = {n.lower() for n in san.get_values_for_type(x509.DNSName)}
    have_ip = {str(a) for a in san.get_values_for_type(x509.IPAddress)}
    left = cert.not_valid_after_utc - dt.datetime.now(dt.timezone.utc)
    return set(dns) <= have_dns and set(ips) <= have_ip and left > dt.timedelta(days=RENEW_DAYS)


def ensure_cert(data_dir: Path) -> tuple[Path, Path]:
    """The certificate and key for this laptop, made (again) only when needed."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    cert_file, key_file = paths(data_dir)
    dns, ips = wanted_names()
    if cert_file.exists() and key_file.exists() and _covers(cert_file, dns, ips):
        return cert_file, key_file
    cert_file.parent.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Apni Kalam (this laptop)"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Apni Kalam exam room")])
    now = dt.datetime.now(dt.timezone.utc)
    san = [x509.DNSName(d) for d in dns] + [x509.IPAddress(ipaddress.ip_address(a)) for a in ips]
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=VALID_DAYS))
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    key_bytes = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption())
    tmp = key_file.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key_bytes)
    os.replace(tmp, key_file)
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    log.info("TLS: made a certificate for %s", ", ".join(dns + ips))
    return cert_file, key_file
