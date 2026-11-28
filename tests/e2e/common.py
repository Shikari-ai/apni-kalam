"""Shared bits of the virtual-student harness: paths, scenario loading, clip keys."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                 # the repo
SCEN_DIR = HERE / "scenarios"
CLIPS_DIR = HERE / "clips"                # generated, gitignored
NOISE_DIR = CLIPS_DIR / "noise"
NOISY_DIR = CLIPS_DIR / "noisy"
MANIFEST = CLIPS_DIR / "manifest.json"
EVAL_DIR = ROOT / "eval"
BASE_URL = "http://localhost:8790"

SPEECH_DBFS = -20.0       # active-speech RMS of every student clip
NOISE_DBFS = -20.0        # RMS of every noise bed before the SNR gain is applied
SAMPLE_RATE = 16000

# Default reply phrases. Single words ("हाँ", "गलत") are measured in the direct ear bench;
# the student uses short phrases that a real person also says.
PHRASES = {
    "hi": {"yes": ["सही है", "बिल्कुल सही है"], "no": ["गलत है", "नहीं, गलत है"]},
    "en": {"yes": ["yes", "yes, that is right"], "no": ["no", "no, that is wrong"]},
}


def clip_key(text: str, voice: str, speed: float) -> str:
    return hashlib.sha1(f"{voice}|{float(speed):.2f}|{text}".encode("utf-8")).hexdigest()[:16]


def load_scenarios(names: list[str] | None = None) -> list[dict]:
    out = []
    for f in sorted(SCEN_DIR.glob("*.json")):
        sc = json.loads(f.read_text("utf-8"))
        sc.setdefault("id", f.stem)
        sc["_file"] = str(f)
        if names and not any(n == sc["id"] or sc["id"].startswith(n) for n in names):
            continue
        out.append(sc)
    return out


def phrases_of(sc: dict) -> dict:
    voice = sc.get("voice", "hi")
    base = {k: list(v) for k, v in PHRASES[voice].items()}
    for k, v in (sc.get("phrases") or {}).items():
        base[k] = list(v) if isinstance(v, list) else [v]
    return base


def utterances_of(sc: dict) -> list[dict]:
    """Every (text, voice, speed, kind) the scenario's student may say, for clip generation."""
    voice = sc.get("voice", "hi")
    speed = float(sc.get("speed", 1.0))
    out: list[dict] = []

    def add(text, kind, st=None, expect=None):
        if not text:
            return
        st = st or {}
        out.append({"text": text, "voice": st.get("voice", voice), "speed": float(st.get("speed", speed)), "kind": kind,
                    "expect": expect, "lang": (sc.get("setup") or {}).get("lang", "hi")})

    ph = phrases_of(sc)
    for kind in ("yes", "no"):
        for t in ph[kind]:
            add(t, "reply", expect=kind)
    for st in sc.get("steps", []):
        do = st.get("do")
        if do == "practice":
            add(st.get("name"), "practice", st)
            add(st.get("command"), "command", st, st.get("expect_cmd"))
            for a in st.get("command_alts", []):
                add(a, "command", st, st.get("expect_cmd"))
        elif do == "answer":
            add(st.get("text"), "answer", st)
        elif do in ("command", "finish"):
            add(st.get("text"), "command", st, st.get("expect"))
            for a in st.get("alts", []):
                if isinstance(a, dict):
                    add(a.get("text"), "command", {**st, **a}, st.get("expect"))
                else:
                    add(a, "command", st, st.get("expect"))
        # phrases spoken in another voice by one step (e.g. English yes after a Hindi command)
        for k in ("confirm_voice",):
            if st.get(k):
                for kk in ("yes", "no"):
                    for t in PHRASES[st[k]][kk]:
                        add(t, "reply", {"voice": st[k], "speed": speed}, kk)
    seen, uniq = set(), []
    for u in out:
        k = clip_key(u["text"], u["voice"], u["speed"])
        if k not in seen:
            seen.add(k)
            u["key"] = k
            uniq.append(u)
    return uniq


# Extra clips for the direct ear bench only: the single-word replies and commands of the
# plan (round2-plan.md section 1), said once each, clean and at normal speed.
BENCH_UTTERANCES = [
    {"text": t, "voice": v, "speed": 1.0, "kind": k, "expect": e, "lang": l}
    for (t, v, k, e, l) in [
        ("हाँ", "hi", "reply", "yes", "hi"), ("सही", "hi", "reply", "yes", "hi"), ("हाँ जी", "hi", "reply", "yes", "hi"),
        ("गलत", "hi", "reply", "no", "hi"), ("नहीं", "hi", "reply", "no", "hi"), ("ठीक है", "hi", "reply", "yes", "hi"),
        ("yes", "en", "reply", "yes", "en"), ("no", "en", "reply", "no", "en"),
        ("कलम, फिर से बोलो", "hi", "command", "repeat", "hi"), ("कलम, कहाँ हूँ", "hi", "command", "where", "hi"),
        ("कलम, पिछला सवाल", "hi", "command", "prev", "hi"), ("कलम, सवाल तीन", "hi", "command", "goto", "hi"),
        ("कलम, सवाल दोबारा", "hi", "command", "repeat_question", "hi"), ("कलम, पढ़ के सुनाओ", "hi", "command", "read", "hi"),
        ("कलम, लास्ट लाइन हटाओ", "hi", "command", "delete", "hi"), ("कलम, कितना टाइम बचा", "hi", "command", "time", "hi"),
        ("Kalam, next question", "en", "command", "next", "en"), ("Kalam, read answer", "en", "command", "read", "en"),
    ]
]
for _u in BENCH_UTTERANCES:
    _u["key"] = clip_key(_u["text"], _u["voice"], _u["speed"])
