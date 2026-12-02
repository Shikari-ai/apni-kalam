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


# Hands-free turn control (docs/ONE_KEY_SPEC.md): "Kalam, ruko" pauses, "Kalam, suno" resumes,
# "Kalam, likho" sends. Each list = her first phrasing, then what she says if it did not work.
TURN_PHRASES = {
    "hi": {"think_pause": ["कलम, रुको", "कलम, रुकिए"], "think_resume": ["कलम, सुनो", "कलम, चलो"],
           "send": ["कलम, लिखो", "कलम, भेजो", "कलम, लिख दो"]},
    "en": {"think_pause": ["Kalam, wait", "Kalam, pause"], "think_resume": ["Kalam, continue", "Kalam, resume"],
           "send": ["Kalam, send", "Kalam, likho"]},
}
# The first phrasing of each is the one docs/ONE_KEY_SPEC.md teaches ("Kalam, ruko / likho";
# "suno" for resume): a run fails if a documented phrasing never worked.
TURN_LOG = {"think_pause": "think_paused", "think_resume": "think_resumed", "send": "turn_sent"}


def turn_mode(sc: dict) -> str:
    """'key' (the app's default: tap Space = pause, hold = send) or 'auto' (pause to finish)."""
    return "auto" if (sc.get("setup") or {}).get("turnMode") == "auto" else "key"


def auto_send_s(sc: dict) -> int:
    """The setup's "Auto-send after silence" in seconds (docs/ONE_KEY_V2.md): a scenario's
    setup "autoSend" (10 / 15 / 20 / 30, or 0 / "off"), else the app's default 15 s. 0 = off."""
    v = (sc.get("setup") or {}).get("autoSend", 15)
    return 0 if v in (0, "0", "off", False, None) else int(v)


def turn_phrases_of(sc: dict) -> dict:
    voice = sc.get("voice", "hi")
    base = {k: list(v) for k, v in TURN_PHRASES[voice].items()}
    for k, v in (sc.get("turn_phrases") or {}).items():
        base[k] = list(v) if isinstance(v, list) else [v]
    return base


def answer_text(st: dict) -> str:
    """The whole sentence of an answer step (its parts joined, when she says it in parts)."""
    return " ".join(st["parts"]) if st.get("parts") else st.get("text", "")


def uses_voice_controls(sc: dict) -> bool:
    return bool(sc.get("hands_free")) or any(
        (st.get("pause") or {}).get("via") == "voice" or st.get("send") == "voice" for st in sc.get("steps", []))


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
            if st.get("parts"):
                for part in st["parts"]:
                    add(part, "answer", st)
            else:
                add(st.get("text"), "answer", st)
        elif do in ("command", "finish", "ctrl"):
            add(st.get("text"), "command", st, st.get("expect"))
            add(st.get("before"), "answer", st)          # ctrl: her unsent words before the command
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
    if uses_voice_controls(sc):
        for cmd, lst in turn_phrases_of(sc).items():
            for t in lst:
                add(t, "turn_cmd", expect=cmd)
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
        # one-key turn commands, transcribed by the app as short segments (mode=command)
        ("कलम, रुको", "hi", "turn_cmd", "think_pause", "hi"), ("कलम, सुनो", "hi", "turn_cmd", "think_resume", "hi"),
        ("कलम, लिखो", "hi", "turn_cmd", "send", "hi"), ("कलम, रुकिए", "hi", "turn_cmd", "think_pause", "hi"),
        ("कलम, चलो", "hi", "turn_cmd", "think_resume", "hi"), ("कलम, लिख दो", "hi", "turn_cmd", "send", "hi"),
        ("Kalam, wait", "en", "turn_cmd", "think_pause", "en"), ("Kalam, continue", "en", "turn_cmd", "think_resume", "en"),
        ("Kalam, send", "en", "turn_cmd", "send", "en"),
    ]
]
for _u in BENCH_UTTERANCES:
    _u["key"] = clip_key(_u["text"], _u["voice"], _u["speed"])
