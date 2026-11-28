"""Apni Kalam server: serves the web app plus the offline speech and storage API.

Routes (shapes in docs/CONTRACT.md):
  GET  /api/health                                   instant, even while models load
  POST /api/stt?lang=&mode=&prompt=   audio/wav ->   {text, words, dropped, ...}
  POST /api/tts  {text, lang}                  ->    audio/wav
  GET  /api/papers                             ->    [{id, title, lang, questions}]
  POST /api/sessions  {student, paper_id, minutes, extra, lang} -> {id}
  GET  /api/sessions                           ->    [session, ...] newest first
  GET  /api/sessions/{id}                      ->    {session, lines, log, head_hash, clips, ...}
  POST /api/sessions/{id}/clips?kind=  audio/wav ->  {clip_id, sha256}
  GET  /api/sessions/{id}/clips/{clip_id}      ->    audio/wav
  POST /api/sessions/{id}/events  {type, data} ->    {seq, hash}
Everything else is a static file from web/. Run: python -m uvicorn server.main:app --port 8790
"""
from __future__ import annotations

import json
import logging
import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import asr, tts
from .store import CLIP_KINDS, SERVER_TYPES, Store

VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DATA_DIR = Path(os.environ.get("DATA_DIR") or ROOT / "data")
MAX_AUDIO_BYTES = 16 * 1024 * 1024     # 30 s of 16 kHz PCM16 is ~1 MB; generous headroom
MAX_EVENT_BYTES = 512 * 1024

# The slim image has no system MIME table entry for these; ES modules must be JavaScript.
for _ext, _type in ((".ttf", "font/ttf"), (".js", "text/javascript"), (".mjs", "text/javascript"),
                    (".json", "application/json"), (".wav", "audio/wav")):
    mimetypes.add_type(_type, _ext)

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kalam")
store = Store(DATA_DIR)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Models load in background threads; the setup screen and /api/health work at once.
    tts.start_loading()
    asr.start_loading()
    yield


app = FastAPI(title="Apni Kalam", version=VERSION, lifespan=lifespan)


def error(code: str, status: int, **extra) -> JSONResponse:
    return JSONResponse({"error": code, **extra}, status_code=status)


@app.exception_handler(RequestValidationError)
async def bad_request(_req: Request, exc: RequestValidationError):
    first = (exc.errors() or [{}])[0]
    where = ".".join(str(x) for x in first.get("loc", []))
    return error("bad_request", 422, detail=f"{where}: {first.get('msg', 'invalid')}")


@app.exception_handler(Exception)
async def server_error(_req: Request, exc: Exception):
    log.exception("Unhandled error", exc_info=exc)
    return error("server_error", 500)


@app.middleware("http")
async def no_stale_files(request: Request, call_next):
    # Judges rebuild and reload; never let the browser run yesterday's app.js.
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


async def read_body(request: Request, limit: int) -> bytes | None:
    """The raw request body, or None if it is larger than `limit`."""
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > limit:
        return None
    body = await request.body()
    return body if len(body) <= limit else None


# ---- health ------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"ok": True, "asr": asr.status(), "tts": tts.status(), "version": VERSION}


# ---- speech ------------------------------------------------------------------

@app.post("/api/stt")
async def stt(request: Request, lang: str = "hi", mode: str = "answer",
              prompt: str | None = None, echo: str | None = None):
    if lang not in asr.LANGS:
        return error("bad_lang", 400, detail=f"lang must be one of {asr.LANGS}")
    if mode not in asr.MODES:
        return error("bad_mode", 400, detail=f"mode must be one of {asr.MODES}")
    st = asr.status()
    if not st["ready"]:
        if st["loading"] or not st["error"]:
            return error("asr_loading", 503)
        return error("asr_unavailable", 503, detail=st["error"])
    body = await read_body(request, MAX_AUDIO_BYTES)
    if body is None:
        return error("too_large", 413)
    if not body:
        return error("no_audio", 400)
    try:
        return await run_in_threadpool(asr.transcribe, body, lang, mode, prompt, echo)
    except asr.BadAudio as exc:
        return error("bad_audio", 400, detail=str(exc))


class TTSIn(BaseModel):
    text: str = Field(max_length=4000)
    lang: str = "auto"
    rate: float = 1.0           # optional: 0.8 = slower, 1.4 = faster ("dheere/tez bolo")


@app.post("/api/tts")
def speak(body: TTSIn):
    if body.lang not in ("hi", "en", "auto"):
        return error("bad_lang", 400)
    if not body.text.strip():
        return error("no_text", 400)
    try:
        wav, engine = tts.speak(body.text.strip(), body.lang, body.rate)
    except tts.Unavailable:
        return error("tts_unavailable", 503)
    except ValueError as exc:
        return error("no_text", 400, detail=str(exc))
    except Exception:       # a broken voice must not stall the exam: the browser voice takes over
        log.exception("TTS failed for %r", body.text[:80])
        return error("tts_unavailable", 503)
    return Response(wav, media_type="audio/wav", headers={"X-TTS-Engine": engine})


# ---- papers ------------------------------------------------------------------

def load_papers() -> list[dict]:
    papers = []
    for f in sorted((WEB / "papers").glob("*.json")):
        try:
            p = json.loads(f.read_text("utf-8"))
            qs = p.get("questions") or []
            papers.append({
                "id": str(p.get("id") or f.stem),
                "title": str(p.get("title") or f.stem),
                "lang": p.get("lang", "hi"),
                "questions": [q if isinstance(q, str) else str(q.get("text", "")) if isinstance(q, dict)
                              else str(q) for q in qs],
            })
        except (OSError, ValueError, AttributeError) as exc:
            log.warning("Skipping paper %s: %s", f.name, exc)
    return papers


@app.get("/api/papers")
def papers():
    return load_papers()


# ---- sessions ----------------------------------------------------------------

class SessionIn(BaseModel):
    student: str = Field("", max_length=200)
    paper_id: str = Field("", max_length=200)
    minutes: int = Field(60, ge=1, le=600)
    extra: int = Field(0, ge=0, le=600)
    lang: str = "hi"


class EventIn(BaseModel):
    type: str = Field(min_length=1, max_length=64)
    data: Any = Field(default_factory=dict)


@app.post("/api/sessions")
def create_session(body: SessionIn):
    if body.lang not in ("hi", "en"):
        return error("bad_lang", 400)
    # Keep a copy of the paper in the session, so the sheet shows exactly the
    # questions she heard even if the paper file changes later.
    paper = next((p for p in load_papers() if p["id"] == body.paper_id), None)
    session = store.create_session(body.student.strip(), body.paper_id, body.minutes,
                                   body.extra, body.lang, paper)
    return {"id": session["id"]}


@app.get("/api/sessions")
def list_sessions():
    return store.list_sessions()


@app.get("/api/sessions/{sid}")
def get_session(sid: str):
    summary = store.summary(sid)
    return summary if summary is not None else error("no_session", 404)


@app.post("/api/sessions/{sid}/clips")
async def add_clip(sid: str, request: Request, kind: str = "answer"):
    if kind not in CLIP_KINDS:
        return error("bad_kind", 400, detail=f"kind must be one of {CLIP_KINDS}")
    if not store.exists(sid):
        return error("no_session", 404)
    body = await read_body(request, MAX_AUDIO_BYTES)
    if body is None:
        return error("too_large", 413)
    if len(body) < 44 or body[:4] != b"RIFF" or body[8:12] != b"WAVE":
        return error("bad_audio", 400, detail="expected a WAV file")
    clip_id, digest = await run_in_threadpool(store.add_clip, sid, kind, body)
    return {"clip_id": clip_id, "sha256": digest}


@app.get("/api/sessions/{sid}/clips/{clip_id}")
def get_clip(sid: str, clip_id: str):
    path = store.clip_path(sid, clip_id)
    if path is None:
        return error("no_clip", 404)
    return FileResponse(path, media_type="audio/wav")


@app.post("/api/sessions/{sid}/events")
async def add_event(sid: str, request: Request):
    if not store.exists(sid):
        return error("no_session", 404)
    raw = await read_body(request, MAX_EVENT_BYTES)
    if raw is None:
        return error("too_large", 413)
    try:
        body = EventIn.model_validate_json(raw)
    except ValueError as exc:
        return error("bad_request", 422, detail=str(exc)[:300])
    if body.type in SERVER_TYPES:
        return error("reserved_type", 400, detail=f"{body.type!r} is written by the server")
    return await run_in_threadpool(store.append_event, sid, body.type, body.data)


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "DELETE"])
def api_not_found(rest: str):
    return error("not_found", 404)


# Last: everything else is the web app (index.html at /).
app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
