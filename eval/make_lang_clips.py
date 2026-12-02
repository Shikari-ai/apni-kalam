"""Test clips for the language router (server/langroute.py, "the watcher"), all offline.

Sets (16 kHz mono PCM16 WAV in eval/clips/lang/<set>/, gitignored; manifest.json beside them):
  hinglish   the 3 answers of tests/e2e/scenarios/b_hinglish_galat.json + 40 school answers in
             Devanagari the way Indian students say them (one English word, or many)
  hindi_syn  every answer of the Hindi e2e scenarios (a_ d_ e_ f_ g_ h_ i_ j_ k_auto_hindi l_ m_
             n_ o_ p_ t_ u_ z_), each in both Hindi Piper voices
  english    30 English school answers (Latin script)
The 418 real FLEURS Hindi clips (C:/Users/super/koyal-try/pcm) are read where they are.

Voices: Piper hi_IN-priyamvada-medium / hi_IN-rohan-medium (tests/e2e/voices) for Hindi and
Hinglish; en_US-lessac-medium plus the Windows Indian-English voices Heera and Ravi
(tests/e2e/winvoice.ps1) for English. Every item has a `half` (A = tuning, B = held out),
fixed by a hash of its text, so the same sentence never lands in both halves.

    python eval/make_lang_clips.py          # only what is missing
    python eval/make_lang_clips.py --force
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
E2E = ROOT / "tests" / "e2e"
sys.path.insert(0, str(E2E))
from common import load_scenarios, utterances_of  # noqa: E402
from make_clips import resample, to_level, write_wav  # noqa: E402

OUT = ROOT / "eval" / "clips" / "lang"
MANIFEST = OUT / "manifest.json"
SR = 16000
VOICES = E2E / "voices"

HINDI_SCENARIOS = ("a_", "d_", "e_", "f_", "g_", "h_", "i_", "j_", "k_auto_hindi", "l_", "m_", "n_", "o_",
                   "p_", "t_", "u_", "z_")

# School answers as students say them on a Hindi paper: Hindi grammar, English subject words,
# written in Devanagari (some with one English word, some with many).
HINGLISH = [
    "न्यूटन का फर्स्ट लॉ कहता है कि हर चीज़ अपनी स्टेट में रहती है जब तक उस पर कोई फोर्स न लगे",
    "कंप्यूटर का सीपीयू सारे इंस्ट्रक्शंस को प्रोसेस करता है",
    "सेल का पावरहाउस माइटोकॉन्ड्रिया होता है",
    "पौधे अपना खाना फोटोसिंथेसिस से बनाते हैं",
    "पानी का बॉयलिंग पॉइंट सौ डिग्री सेल्सियस होता है",
    "रैम एक टेम्पररी मेमोरी है जो कंप्यूटर बंद होने पर डेटा खो देती है",
    "पृथ्वी सूरज के चारों ओर एक ऑर्बिट में घूमती है",
    "ट्रायंगल के तीनों एंगल्स का सम एक सौ अस्सी डिग्री होता है",
    "इंटरनेट एक ग्लोबल नेटवर्क है जो लाखों कंप्यूटर्स को कनेक्ट करता है",
    "हिमालय इंडिया के नॉर्थ में है और ये बहुत ऊँचे माउंटेन्स हैं",
    "एसिड ब्लू लिटमस पेपर को रेड कर देता है",
    "सर्कल का एरिया पाई आर स्क्वेयर होता है",
    "इलेक्ट्रॉन पर नेगेटिव चार्ज होता है और प्रोटॉन पर पॉज़िटिव चार्ज होता है",
    "कीबोर्ड और माउस इनपुट डिवाइसेस हैं",
    "मॉनिटर एक आउटपुट डिवाइस है",
    "गंगा नदी हिमालय के एक ग्लेशियर से निकलती है",
    "डीएनए में हमारी जेनेटिक इन्फॉर्मेशन होती है",
    "ग्रेविटी की वजह से हर चीज़ नीचे गिरती है",
    "पाइथागोरस थ्योरम कहती है कि हाइपोटेन्यूज़ का स्क्वेयर बाकी दो साइड्स के स्क्वेयर्स के सम के बराबर होता है",
    "सॉफ्टवेयर वो प्रोग्राम्स हैं जो हार्डवेयर को चलाते हैं",
    "ओज़ोन लेयर हमें अल्ट्रावायलेट रेज़ से बचाती है",
    "हमारे ब्लड में रेड ब्लड सेल्स ऑक्सीजन को ले जाती हैं",
    "स्पीड को डिस्टेंस डिवाइडेड बाय टाइम से निकालते हैं",
    "राजस्थान में थार डेज़र्ट है",
    "ऑपरेटिंग सिस्टम कंप्यूटर के सारे रिसोर्सेज़ को मैनेज करता है",
    "चाँद पृथ्वी का नेचुरल सैटेलाइट है",
    "लाइट की स्पीड साउंड की स्पीड से बहुत ज़्यादा होती है",
    "इस इक्वेशन में एक्स की वैल्यू पाँच है",
    "ग्लोबल वार्मिंग की वजह से ग्लेशियर्स पिघल रहे हैं",
    "हार्ट हमारी पूरी बॉडी में ब्लड पंप करता है",
    "प्लांट सेल में सेल वॉल होती है जो एनिमल सेल में नहीं होती",
    "मैग्नेट के दो पोल्स होते हैं नॉर्थ पोल और साउथ पोल",
    "फोर्स इक्वल्स मास इनटू एक्सेलेरेशन",
    "वायरस एक प्रोग्राम है जो कंप्यूटर की फाइल्स को खराब कर देता है",
    "भारत की कैपिटल नई दिल्ली है",
    "एनर्जी ना बनाई जा सकती है ना खत्म की जा सकती है",
    "रेक्टेंगल का पेरीमीटर दो इनटू लेंथ प्लस ब्रेड्थ होता है",
    "वॉल्केनो से लावा बाहर निकलता है",
    "क्लाइमेट और वेदर में बहुत फर्क होता है",
    "मेमोरी दो टाइप की होती है प्राइमरी और सेकेंडरी",
]

ENGLISH = [
    "Photosynthesis is the process by which plants make their food using sunlight.",
    "The heart has four chambers, two atria and two ventricles.",
    "Water evaporates from the sea and forms clouds.",
    "Newton's third law says every action has an equal and opposite reaction.",
    "The CPU is the brain of the computer.",
    "The capital of India is New Delhi.",
    "The area of a circle is pi r squared.",
    "The earth goes around the sun in three hundred and sixty five days.",
    "Mitochondria is the powerhouse of the cell.",
    "An acid turns blue litmus paper red.",
    "The Ganga starts from the Gangotri glacier.",
    "Plants need water, sunlight and carbon dioxide.",
    "A triangle has three sides and three angles.",
    "The boiling point of water is one hundred degrees Celsius.",
    "RAM is the temporary memory of the computer.",
    "Gravity pulls everything towards the earth.",
    "The Himalayas protect India from cold winds.",
    "Electrons have a negative charge.",
    "The keyboard is an input device.",
    "Rainfall in India depends on the monsoon.",
    "Speed is distance divided by time.",
    "The ozone layer protects us from ultraviolet rays.",
    "Sound travels faster in water than in air.",
    "The moon is the natural satellite of the earth.",
    "A noun is the name of a person, place or thing.",
    "Global warming is melting the glaciers.",
    "The Thar desert is in Rajasthan.",
    "An operating system manages the hardware and the software.",
    "Force equals mass times acceleration.",
    "Energy can neither be created nor destroyed.",
]

HI_VOICES = ("hi_IN-priyamvada-medium", "hi_IN-rohan-medium")
EN_VOICES = ("en_US-lessac-medium", "win:Heera", "win:Ravi")

_piper: dict = {}


def half_of(text: str) -> str:
    return "A" if int(hashlib.sha1(text.encode("utf-8")).hexdigest(), 16) % 2 == 0 else "B"


def piper_synth(text: str, name: str, speed: float = 1.0) -> np.ndarray:
    from piper import PiperVoice, SynthesisConfig
    if name not in _piper:
        onnx = VOICES / f"{name}.onnx"
        _piper[name] = PiperVoice.load(str(onnx), config_path=str(onnx.with_name(onnx.name + ".json")))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        _piper[name].synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1.0 / speed))
    buf.seek(0)
    return read_any(buf)


def read_any(f) -> np.ndarray:
    with wave.open(f) as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise ValueError(f"sample width {width}")
    x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x[: len(x) // ch * ch].reshape(-1, ch).mean(axis=1)
    return resample(x, sr, SR)


def windows_synth(items: list[tuple[str, Path]], voice: str) -> None:
    """Speak (text, wav path) pairs with a Windows OneCore voice (one PowerShell call)."""
    if not items:
        return
    with tempfile.TemporaryDirectory() as td:
        lst = Path(td) / "list.json"
        raws = [(t, Path(td) / f"{i}.wav", p) for i, (t, p) in enumerate(items)]
        lst.write_text(json.dumps([{"text": t, "file": str(r)} for t, r, _ in raws], ensure_ascii=False), "utf-8")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(E2E / "winvoice.ps1"),
                        "-Voice", voice, "-List", str(lst)], check=True, capture_output=True)
        for _t, r, p in raws:
            finish(read_any(str(r)), p)


def finish(x: np.ndarray, path: Path) -> None:
    pad = np.zeros(int(0.15 * SR), np.float32)
    write_wav(path, np.concatenate([pad, to_level(x, -20.0), pad]))


def items() -> list[dict]:
    out = []
    b = next(sc for sc in load_scenarios() if sc["id"].startswith("b_hinglish"))
    hing = [u["text"] for u in utterances_of(b) if u["kind"] == "answer"]
    hing = list(dict.fromkeys(hing)) + HINGLISH
    for i, t in enumerate(hing):
        v = HI_VOICES[i % 2] if i >= 3 else HI_VOICES[0]          # the e2e answers keep the e2e voice
        sp = (1.0, 1.0, 1.15)[i % 3] if i >= 3 else 1.0
        out.append({"id": f"hinglish_{i:02d}", "set": "hinglish", "text": t, "voice": v, "speed": sp,
                    "src": "b_hinglish_galat" if i < 3 else "new"})
    seen = []
    for sc in load_scenarios():
        if not sc["id"].startswith(HINDI_SCENARIOS):
            continue
        for u in utterances_of(sc):
            if u["kind"] == "answer" and u["text"] not in seen:
                seen.append(u["text"])
    for i, t in enumerate(seen):
        for j, v in enumerate(HI_VOICES):
            out.append({"id": f"hindi_syn_{i:02d}{'ab'[j]}", "set": "hindi_syn", "text": t, "voice": v, "speed": 1.0,
                        "src": "e2e"})
    for i, t in enumerate(ENGLISH):
        out.append({"id": f"english_{i:02d}", "set": "english", "text": t, "voice": EN_VOICES[i % 3], "speed": 1.0,
                    "src": "new"})
    for it in out:
        it["half"] = half_of(it["text"])
        it["file"] = f"{it['set']}/{it['id']}.wav"
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    its = items()
    win: dict[str, list] = {}
    made = 0
    for it in its:
        path = OUT / it["file"]
        if path.is_file() and not args.force:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if it["voice"].startswith("win:"):
            win.setdefault(it["voice"][4:], []).append((it["text"], path))
        else:
            finish(piper_synth(it["text"], it["voice"], it["speed"]), path)
        made += 1
    for v, lst in win.items():
        windows_synth(lst, v)
    for it in its:
        with wave.open(str(OUT / it["file"])) as w:
            it["dur"] = round(w.getnframes() / w.getframerate(), 2)
    MANIFEST.write_text(json.dumps(its, ensure_ascii=False, indent=1), "utf-8")
    counts = {}
    for it in its:
        counts[it["set"]] = counts.get(it["set"], 0) + 1
    print(f"clips: {made} new; {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
