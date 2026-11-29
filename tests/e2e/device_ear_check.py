"""The on-device ear (web/device-ear.js) in real Chrome with WebGPU: load the model, then transcribe
recorded clips and compare with what was said.

usage: PYTHONIOENCODING=utf-8 python tests/e2e/device_ear_check.py CLIPDIR [--port 8795] [--headed]
Serves web/ on localhost (no Apni Kalam server, like the online preview).
"""
import argparse
import functools
import http.server
import json
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from math_live_eval import EXPECT, notation  # noqa: E402


def serve(port):
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "web"))
    h.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clipdir")
    ap.add_argument("--port", type=int, default=8795)
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--model", default="turbo", help="turbo | small | base")
    ap.add_argument("--profile", default=str(ROOT / ".cache" / "device-ear-profile"))
    a = ap.parse_args()
    serve(a.port)
    clips = sorted(Path(a.clipdir).glob("*-answer.wav"))[:len(EXPECT)]
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(a.profile, channel="chrome", headless=not a.headed,
                                                   args=["--enable-unsafe-webgpu", "--enable-features=Vulkan"])
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        logs = []
        pg.on("console", lambda m: logs.append(m.text[:200]))
        pg.goto(f"http://127.0.0.1:{a.port}/sheets.html?ear_model={a.model}")
        gpu = pg.evaluate("async () => { const a = await navigator.gpu?.requestAdapter(); return a ? {f16: a.features.has('shader-f16'), info: (a.info && a.info.description) || ''} : null }")
        print("WebGPU adapter:", gpu, flush=True)
        if not gpu:
            print("no WebGPU here"); return
        t0 = time.time()
        pg.evaluate("""async () => { const m = await import('./device-ear.js'); window.__ear = m;
            m.onDeviceEar((i) => { window.__earInfo = i; }); }""")
        pg.evaluate("() => { window.__loadState = 'started'; window.__loadP = window.__ear.loadDeviceEar().then(() => { window.__loadState = 'ok'; }, (e) => { window.__loadState = 'ERR ' + (e && (e.stack || e.message) || e); }); }")
        last, t_print = -1, 0
        pg.on("pageerror", lambda e: logs.append("PAGEERROR " + str(e)[:300]))
        while True:
            i = pg.evaluate("() => window.__earInfo || {}")
            st = i.get("state")
            if st in ("ready", "failed"):
                break
            pct = int((i.get("progress") or 0) * 100)
            if pct // 10 != last // 10 or time.time() - t_print > 20:
                print(f"  {time.time() - t0:5.0f} s  {st} {pct}% ({i.get('loadedMB')}/{i.get('totalMB')} MB)  load: "
                      f"{pg.evaluate('() => String(window.__loadState || \"\")')}  last log: {logs[-1] if logs else ''}", flush=True)
                last, t_print = pct, time.time()
            if time.time() - t0 > 900:
                print("gave up after 900 s; logs:\n" + "\n".join(logs[-30:]), flush=True)
                return
            time.sleep(2)
        print("model:", pg.evaluate("() => window.__earInfo"), f"in {time.time() - t0:.0f} s", flush=True)
        if pg.evaluate("() => window.__earInfo.state") != "ready":
            print("\n".join(logs[-20:])); return
        texts, ms = [], []
        for c in clips:
            b64 = __import__("base64").b64encode(c.read_bytes()).decode()
            r = pg.evaluate("""async (b64) => { const bin = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
                return await window.__ear.deviceTranscribe(bin.buffer, { lang: 'hi' }); }""", b64)
            texts.append(r["text"]); ms.append(r["ms"])
            print(f"  {c.name}: {r['ms']} ms  {r['text']}", flush=True)
        nots = notation(texts)
        ok = [n == e for n, e in zip(nots, EXPECT)]
        print(f"\nnotation right {sum(ok)}/{len(ok)}; median {sorted(ms)[len(ms) // 2]} ms")
        for n, e, g in zip(nots, EXPECT, ok):
            print(("OK " if g else "-- ") + n + ("" if g else f"   (want {e})"))
        ctx.close()


if __name__ == "__main__":
    main()
