"""Start the server: `python -m server.run` (the Docker image's command).

Plain HTTP by default, exactly as before. APP_TLS=1: HTTPS with this laptop's own certificate
(server/tls.py), so other devices in the room get the microphone. `python -m server.run --health`
is the container's health check, over whichever of the two is on.
"""
from __future__ import annotations

import os
import ssl
import sys
import urllib.request
from pathlib import Path

from . import tls

PORT = int(os.environ.get("APP_INTERNAL_PORT", "8790"))


def health() -> int:
    scheme = "https" if tls.wanted() else "http"
    ctx = ssl._create_unverified_context() if scheme == "https" else None   # our own certificate
    urllib.request.urlopen(f"{scheme}://127.0.0.1:{PORT}/api/health", timeout=3, context=ctx)
    return 0


def main() -> int:
    if "--health" in sys.argv:
        return health()
    import uvicorn

    kw = {}
    if tls.wanted():
        cert, key = tls.ensure_cert(Path(os.environ.get("DATA_DIR", "/data")))
        kw = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
        dns, ips = tls.wanted_names()
        print(f"Apni Kalam: HTTPS room mode. Students open https://<this laptop's address>:{os.environ.get('APP_PORT', PORT)}"
              f" (certificate names: {', '.join(dns + ips)}). Each device asks once: Advanced -> Proceed.", flush=True)
    # this laptop only unless told otherwise; the Docker image sets APP_HOST=0.0.0.0 (APP_BIND outside decides)
    uvicorn.run("server.main:app", host=os.environ.get("APP_HOST", "127.0.0.1"), port=PORT, **kw)
    return 0


if __name__ == "__main__":
    sys.exit(main())
