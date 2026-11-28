"""Apni Kalam server (scaffold). Serves the web app and a health endpoint."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

WEB = Path(__file__).resolve().parent.parent / "web"
app = FastAPI(title="Apni Kalam")


@app.get("/api/health")
def health():
    return {"ok": True, "asr": {"ready": False, "loading": False, "model": None, "error": None},
            "tts": {"ready": False, "engine": "none", "voices": {"hi": None, "en": None}}, "version": "0.0.1"}


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
