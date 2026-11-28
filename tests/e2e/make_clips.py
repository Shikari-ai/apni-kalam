"""Generate the virtual student's audio: every utterance in tests/e2e/scenarios/*.json.

Output (all 16 kHz mono PCM16 WAV, gitignored, rebuilt on demand):
  clips/<key>.wav                 clean utterance, active speech at -20 dBFS RMS, 150 ms padding
  clips/noise/{pink,babble,mix}.wav  60 s noise beds at -20 dBFS RMS (the browser loops them
                                  under the voice at gain -SNR dB, so SNR = the gain)
  clips/noisy/<key>_<bed>_<snr>.wav  pre-mixed noisy copies of the answer clips, for the
                                  direct ear bench (POST /api/stt without the browser)
  clips/manifest.json             key -> {text, voice, speed, kind, file, dur}

Voices: the student's own female Piper voices (fetch_voices.py); the app's male voices
(models/piper) are only used, if present, as extra talkers inside the babble.
Speed variants use Piper's length_scale (1/speed): speed 1.25 = 25 % faster.

    python tests/e2e/make_clips.py            # only what is missing
    python tests/e2e/make_clips.py --force    # everything again
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_voices  # noqa: E402
from common import (BENCH_UTTERANCES, CLIPS_DIR, MANIFEST, NOISE_DBFS, NOISE_DIR, NOISY_DIR, ROOT,  # noqa: E402
                    SAMPLE_RATE, SPEECH_DBFS, load_scenarios, utterances_of)

_voices: dict = {}


def voice(name_or_lang: str):
    from piper import PiperVoice
    if name_or_lang in _voices:
        return _voices[name_or_lang]
    if name_or_lang in fetch_voices.STUDENT:
        onnx, js = fetch_voices.voice_paths(name_or_lang)
    else:   # an app voice, used only for babble
        onnx = ROOT / "models" / "piper" / f"{name_or_lang}.onnx"
        js = onnx.with_name(onnx.name + ".json")
    if not onnx.is_file():
        return None
    _voices[name_or_lang] = PiperVoice.load(str(onnx), config_path=str(js))
    return _voices[name_or_lang]


def resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst:
        return x.astype(np.float32)
    try:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(src, dst)
        return resample_poly(x, dst // g, src // g).astype(np.float32)
    except Exception:
        n = int(round(len(x) * dst / src))
        return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def synth(text: str, v: str, speed: float = 1.0) -> np.ndarray:
    from piper import SynthesisConfig
    pv = voice(v)
    if pv is None:
        raise RuntimeError(f"voice {v} missing: run python tests/e2e/fetch_voices.py")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        pv.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1.0 / speed))
    buf.seek(0)
    with wave.open(buf) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768.0
    return resample(x, sr, SAMPLE_RATE)


def active_rms(x: np.ndarray, frame: int = 320) -> float:
    """RMS over the frames within 35 dB of the loudest one (speech, not the gaps)."""
    n = max(1, len(x) // frame)
    f = x[: n * frame].reshape(n, -1) if len(x) >= frame else x.reshape(1, -1)
    r = np.sqrt(np.mean(f.astype(np.float64) ** 2, axis=1)) + 1e-12
    db = 20 * np.log10(r)
    act = r[db > db.max() - 35]
    return float(np.sqrt(np.mean(act ** 2)))


def to_level(x: np.ndarray, dbfs: float, active: bool = True) -> np.ndarray:
    rms = active_rms(x) if active else float(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-12)
    y = x * (10 ** (dbfs / 20) / rms)
    peak = float(np.max(np.abs(y))) if len(y) else 0
    if peak > 0.98:
        y = y * (0.98 / peak)
    return y.astype(np.float32)


def write_wav(path: Path, x: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm.tobytes())


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768.0


# ---- noise beds ---------------------------------------------------------------

def pink(seconds: float, rng: np.random.Generator) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SAMPLE_RATE)
    f[0] = f[1]
    spec /= np.sqrt(f)                    # 1/f power
    spec[f < 40] = 0                      # no sub-bass rumble
    x = np.fft.irfft(spec, n)
    return to_level(x, NOISE_DBFS, active=False)


BABBLE_LINES = [
    ("hi", "आज मौसम बहुत अच्छा है, हम शाम को बाज़ार चलेंगे।"),
    ("hi", "कल स्कूल में खेल का मैदान बंद रहेगा।"),
    ("hi", "मेरी किताब कहाँ रखी है, ज़रा देख लो।"),
    ("hi", "बस चार बजे निकलेगी, सब लोग समय पर आना।"),
    ("hi", "चाय में थोड़ी चीनी और डाल दीजिए।"),
    ("en", "Please open your books to page twenty and read quietly."),
    ("en", "The canteen will close early today because of the meeting."),
    ("en", "Has anyone seen my blue water bottle near the door?"),
    ("en", "We will practise the song again after lunch."),
    ("en", "Remember to bring your project files on Monday morning."),
]


def babble(seconds: float, rng: np.random.Generator, talkers: int = 8) -> np.ndarray:
    """Eight overlapping talkers (student and app voices, several speeds): unintelligible
    classroom chatter, as in the babble-noise literature."""
    voices = {"hi": [v for v in ("hi", "hi_IN-pratham-medium") if voice(v)],
              "en": [v for v in ("en", "en_US-hfc_male-medium") if voice(v)]}
    pool = []
    for lang, text in BABBLE_LINES:
        for v in voices[lang]:
            for sp in (0.9, 1.1):
                pool.append(to_level(synth(text, v, sp), -20))
    n = int(seconds * SAMPLE_RATE)
    out = np.zeros(n, np.float32)
    for _ in range(talkers):
        pos = int(rng.uniform(0, 2) * SAMPLE_RATE)
        while pos < n:
            c = pool[rng.integers(len(pool))]
            end = min(n, pos + len(c))
            out[pos:end] += c[: end - pos] * rng.uniform(0.6, 1.0)
            pos = end + int(rng.uniform(0.05, 0.6) * SAMPLE_RATE)
    return to_level(out, NOISE_DBFS, active=False)


def make_noise(force: bool) -> None:
    rng = np.random.default_rng(1234)
    beds = {}
    for name, fn in (("pink", lambda: pink(60, rng)), ("babble", lambda: babble(60, rng))):
        path = NOISE_DIR / f"{name}.wav"
        if force or not path.is_file():
            print(f"noise bed {name}")
            write_wav(path, fn())
        beds[name] = read_wav(path)
    mix_path = NOISE_DIR / "mix.wav"
    if force or not mix_path.is_file():
        print("noise bed mix (pink + babble, equal power)")
        n = min(len(beds["pink"]), len(beds["babble"]))
        write_wav(mix_path, to_level(beds["pink"][:n] + beds["babble"][:n], NOISE_DBFS, active=False))


def mix_noisy(clean: np.ndarray, bed: np.ndarray, snr_db: float, offset: int) -> np.ndarray:
    seg = np.resize(np.roll(bed, -offset), len(clean))
    y = clean + seg * (10 ** (-snr_db / 20))
    peak = float(np.max(np.abs(y)))
    return (y * (0.98 / peak) if peak > 0.98 else y).astype(np.float32)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if not fetch_voices.ensure():
        print("student voices missing and could not be downloaded")
        return 1
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text("utf-8")) if MANIFEST.is_file() and not args.force else {}
    utts = []
    for sc in load_scenarios():
        for u in utterances_of(sc):
            u.setdefault("scenarios", []).append(sc["id"])
            utts.append(u)
    utts += [dict(u) for u in BENCH_UTTERANCES]
    pad = np.zeros(int(0.15 * SAMPLE_RATE), np.float32)
    made = 0
    for u in utts:
        path = CLIPS_DIR / f"{u['key']}.wav"
        if path.is_file() and u["key"] in manifest and not args.force:
            continue
        x = to_level(synth(u["text"], u["voice"], u["speed"]), SPEECH_DBFS)
        x = np.concatenate([pad, x, pad])
        write_wav(path, x)
        manifest[u["key"]] = {"text": u["text"], "voice": u["voice"], "speed": u["speed"], "kind": u["kind"],
                              "file": path.name, "dur": round(len(x) / SAMPLE_RATE, 3)}
        made += 1
    make_noise(args.force)
    # Pre-mixed noisy copies of every answer clip (direct ear bench).
    beds = {b: read_wav(NOISE_DIR / f"{b}.wav") for b in ("pink", "babble")}
    rng = np.random.default_rng(99)
    for key, m in list(manifest.items()):
        if m.get("kind") != "answer" or "_" in key:
            continue
        clean = read_wav(CLIPS_DIR / m["file"])
        for b, bed in beds.items():
            for snr in (15, 5):
                p = NOISY_DIR / f"{key}_{b}_{snr}.wav"
                if not p.is_file() or args.force:
                    write_wav(p, mix_noisy(clean, bed, snr, int(rng.integers(len(bed)))))
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    print(f"clips: {made} new, {len(manifest)} in manifest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
