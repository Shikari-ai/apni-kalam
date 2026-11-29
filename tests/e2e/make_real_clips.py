"""Real human voices for the virtual student: answers spoken by real people (Google FLEURS hi_in,
CC BY 4.0, read sentences), registered in the clip manifest as voice "real", plus two full-exam
scenarios that use them (s_real_voices_a / _b). Replies and Kalam commands stay synthetic: FLEURS
has no "sahi hai".

needs tests/e2e/real/fleurs_hi (data/hi_in/test.tsv + test/*.wav, gitignored).
usage: python tests/e2e/make_real_clips.py
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import CLIPS_DIR, MANIFEST, SCEN_DIR, clip_key  # noqa: E402
import make_clips  # noqa: E402

FLEURS = HERE / "real" / "fleurs_hi"
SR = 16000


def read_float_wav(path: Path) -> np.ndarray:
    """FLEURS clips are 32-bit float WAV (format 3); the stdlib wave module cannot read them."""
    b = path.read_bytes()
    off, fmt, ch, rate, bits, data = 12, None, 1, SR, 32, None
    while off + 8 <= len(b):
        cid, size = b[off:off + 4], int.from_bytes(b[off + 4:off + 8], "little")
        body = b[off + 8:off + 8 + size]
        if cid == b"fmt ":
            fmt = int.from_bytes(body[0:2], "little"); ch = int.from_bytes(body[2:4], "little")
            rate = int.from_bytes(body[4:8], "little"); bits = int.from_bytes(body[14:16], "little")
        elif cid == b"data":
            data = body
        off += 8 + size + (size & 1)
    if fmt == 3 and bits == 32:
        x = np.frombuffer(data, "<f4").astype(np.float32)
    elif fmt == 1 and bits == 16:
        x = np.frombuffer(data, "<i2").astype(np.float32) / 32768
    else:
        raise ValueError(f"{path.name}: format {fmt}/{bits}")
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if rate != SR:
        x = np.interp(np.arange(0, len(x), rate / SR), np.arange(len(x)), x).astype(np.float32)
    return x


def main():
    rows = []
    with open(FLEURS / "data" / "hi_in" / "test.tsv", encoding="utf-8") as f:
        for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(r) >= 7 and (FLEURS / "test" / r[1]).is_file():
                rows.append({"file": r[1], "text": r[2].strip(), "secs": int(r[5]) / SR, "gender": r[6]})
    # 4-9 s sentences (one answer line each), alternating speakers' gender, a fixed order
    pick = sorted([r for r in rows if 4.0 <= r["secs"] <= 9.0 and "(" not in r["text"]], key=lambda r: r["file"])
    fem = [r for r in pick if r["gender"] == "FEMALE"]
    mal = [r for r in pick if r["gender"] != "FEMALE"]
    chosen = [x for pair in zip(fem, mal) for x in pair][:18]
    man = json.loads(MANIFEST.read_text("utf-8")) if MANIFEST.exists() else {}
    for r in chosen:
        x = make_clips.to_level(read_float_wav(FLEURS / "test" / r["file"]), make_clips.SPEECH_DBFS)
        key = clip_key(r["text"], "real", 1.0)
        make_clips.write_wav(CLIPS_DIR / f"{key}.wav", x)
        man[key] = {"text": r["text"], "voice": "real", "speed": 1.0, "kind": "answer", "file": f"{key}.wav",
                    "dur": round(len(x) / SR, 3), "source": f"FLEURS hi_in test {r['file']} ({r['gender'].lower()})"}
    MANIFEST.write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")

    for name, part in (("a", chosen[:9]), ("b", chosen[9:18])):
        steps = [{"do": "practice", "name": "मेरा नाम प्रिया शर्मा है", "command": "कलम, मदद", "command_alts": ["कलम, मदद करो"], "expect_cmd": "help"}]
        for qi in range(3):
            for r in part[qi * 3:(qi + 1) * 3]:
                steps.append({"do": "answer", "text": r["text"], "voice": "real"})
            if qi < 2:
                steps.append({"do": "command", "text": "कलम, अगला सवाल", "alts": ["कलम, नेक्स्ट सवाल", f"कलम, सवाल {'दो' if qi == 0 else 'तीन'}"], "expect": "next"})
        steps.append({"do": "finish", "text": "कलम, एग्ज़ाम ख़त्म", "alts": ["कलम, एग्ज़ाम ख़त्म करो", "कलम, परीक्षा समाप्त"], "expect": "finish", "confirm": "yes"})
        sc = {"id": f"s_real_voices_{name}",
              "title": f"Key mode, Hindi paper: every answer is a REAL human recording (FLEURS hi_in, {len(part)} sentences, "
                       "male and female speakers); replies and commands synthetic",
              "setup": {"student": "Priya Sharma", "paper": "science-hi", "minutes": 40, "extra": 10, "lang": "hi", "turnMode": "key"},
              "voice": "hi", "room": {"noise": None, "echo_db": -10, "echo_delay_ms": 50},
              "steps": steps, "deadline_s": 900,
              "expect": {"lines_per_q": {"1": 3, "2": 3, "3": 3}, "finished_reason": "student"}}
        (SCEN_DIR / f"{sc['id']}.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(chosen)} real clips ({sum(r['gender'] == 'FEMALE' for r in chosen)} female), 2 scenarios")


if __name__ == "__main__":
    main()
