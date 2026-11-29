"""Edit the recorded take (tools/demo/director.py) into the final demo video.

- tightens the pace: silences longer than 1 s become 0.5 s (not while the teacher works or the
  answer book is shown), Kalam's long help line is cut short
- a punch-in zoom on the exam-code digits
- a band under the app with the chapter and bilingual subtitles of every line Kalam and the
  student say (Kalam's English from web/lang.js, the student's from the take)
- title, problem and end cards with an original music bed (generated here: no licences)
usage: PYTHONIOENCODING=utf-8 python tools/demo/edit.py [--take deck/demo-take] [--out deck/apni-kalam-demo.mp4]
"""
import argparse
import html
import json
import re
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, BAND, FPS = 1920, 900, 180, 30
FONT = (ROOT / "web" / "fonts" / "NotoSansDevanagari.ttf").as_uri()

CHAPTERS = [  # (mark that starts it, title, what it shows)
    ("teacher", "The teacher sets the paper", "Pastes the paper. Kalam splits the questions and marks. Save gives a 6-digit exam code."),
    ("home", "She joins by voice", "One key press, then the whole exam code in one breath."),
    ("exam_open", "The exam starts", "The clock starts. Kalam reads the question aloud."),
    ("answer1", "She answers by speaking", "Kalam reads back every line. Nothing is written until she says “sahi hai”."),
    ("galat", "She fixes a slip", "“Galat” throws the line away. She says it again."),
    ("finish", "She finishes by voice", "Finishing always asks first."),
    ("sheet", "The answer book", "Her exact words, her own voice behind each line, a sealed record."),
    ("m_answer", "A maths paper", "Spoken maths becomes notation. Kalam writes; she does the maths."),   # the maths take
]
SHEET_CH = 1 + [c[0] for c in CHAPTERS].index("sheet")

# English for what the student says and for the values inside Kalam's lines
GLOSS = {
    "मेरा नाम प्रिया है": "My name is Priya",
    "मेरा नाम प्रिया शर्मा है": "My name is Priya Sharma",
    "प्रकाश संश्लेषण में पौधे रात में भोजन बनाते हैं": "In photosynthesis, plants make food at night",
    "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना भोजन बनाते हैं, और ऑक्सीजन छोड़ते हैं": "In photosynthesis, plants make their food from sunlight, and give out oxygen",
    "प्रिया शर्मा": "Priya Sharma",
    "नहीं, गलत है": "No, that's wrong",
    "हाँ, ख़त्म करो": "Yes, finish it",
    "इसमें पत्तियाँ धूप, पानी और हवा से भोजन बनाती हैं, और ऑक्सीजन छोड़ती हैं": "The leaves make food from sunlight, water and air, and give out oxygen",
    "सही है": "Yes, that's right",
    "कलम मदद": "Kalam, help",
    "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना भोजन बनाते हैं": "In photosynthesis, plants make their food from sunlight",
    "इसमें ऑक्सीजन बनती है": "Oxygen is made in it",
    "गलत": "Wrong",
    "इसमें पानी और कार्बन डाइऑक्साइड से ग्लूकोज़ बनता है और ऑक्सीजन निकलती है": "Water and carbon dioxide make glucose, and oxygen is released",
    "कलम, पढ़ के सुनाओ": "Kalam, read my answer",
    "मानव हृदय में चार कक्ष होते हैं": "The human heart has four chambers",
    "कलम, कितना टाइम बचा": "Kalam, how much time is left?",
    "कलम, एग्ज़ाम ख़त्म": "Kalam, finish the exam",
    "हाँ": "Yes",
    "प्रकाश संश्लेषण क्या है?": "What is photosynthesis?",
    "मानव हृदय में कितने कक्ष होते हैं?": "How many chambers does the human heart have?",
    "पानी किस तापमान पर उबलता है?": "At what temperature does water boil?",
    "विज्ञान — इकाई परीक्षा (कक्षा 10)": "Science, unit test (Class 10)",
    "एक्स का वर्ग प्लस दो एक्स माइनस आठ बराबर शून्य": "x squared plus two x minus eight equals zero",
    "एक्स का वर्ग प्लस 2 एक्स माइनस 8 बराबर 0": "x² + 2x − 8 = 0",
    "हल कीजिए: एक्स का वर्ग प्लस 2 एक्स बराबर 8": "Solve: x² + 2x = 8",
    "गणित, कक्षा 10 (नमूना प्रश्नपत्र)": "Maths, Class 10 (sample paper)",
    "लिख लिया": "Written.",
}
DIGIT_EN = {"शून्य": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पाँच": "5", "छह": "6", "सात": "7", "आठ": "8", "नौ": "9"}


def norm(s):
    return re.sub(r"[\s।.,?!“”\"']+", " ", s or "").strip()


def gloss(s):
    s = (s or "").strip()
    for k, v in GLOSS.items():
        if norm(k) == norm(s):
            return v
    words = [w for w in re.split(r"[\s,]+", s) if w]
    if words and all(w.strip("।.") in DIGIT_EN for w in words):
        return " ".join(DIGIT_EN[w.strip("।.")] for w in words)
    if re.fullmatch(r"[\d\s,]+", s):
        return s
    return s


def translator():
    """Hindi line -> English, by matching the app's own line templates (web/lang.js)."""
    lines = json.loads(subprocess.run(["node", "-e", "import('./web/lang.js').then(m => process.stdout.write(JSON.stringify({hi: m.LINES.hi, en: m.LINES.en})))"],
                                      cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    class Vals(dict):
        def __missing__(self, k):
            if k == "markWord":
                return "mark" if self.get("marks") == "1" else "marks"
            return ""
    pats = []
    for key, tpl in lines["hi"].items():
        if not isinstance(tpl, str) or key not in lines["en"]:
            continue
        literal = re.sub(r"\{\w+\}", "", tpl)
        if len(re.sub(r"[\s.,।?!:]", "", literal)) < 2:      # a template that is only a slot matches anything
            continue
        rx = re.escape(tpl.strip().rstrip("।.?! "))
        rx = re.sub(r"\\{(\w+)\\}", lambda m: f"(?P<{m.group(1)}>.+)", rx)
        pats.append((len(literal), re.compile(r"^\s*" + rx + r"[\s।.?!]*$"), lines["en"][key], key))
    pats.sort(key=lambda x: -x[0])

    def one(text):
        for _, rx, en, key in pats:
            m = rx.match(text)
            if m:
                vals = Vals({k: gloss(v.strip()) for k, v in m.groupdict().items()})
                return en.format_map(vals), key
        return None, None

    def tr(text):
        text = (text or "").strip()
        en, key = one(text)
        if en:
            return en, [key]
        sents = [x for x in re.split(r"(?<=[।?!])\s+", text) if x.strip()]
        out, keys, i = [], [], 0
        while i < len(sents):
            for j in range(len(sents), i, -1):
                en, key = one(" ".join(sents[i:j]))
                if en:
                    out.append(en); keys.append(key); i = j
                    break
            else:
                g = gloss(sents[i]); out.append(g if g != sents[i] else ""); i += 1
        return " ".join(x for x in out if x).strip(), keys
    return tr


def ff(*args):
    subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def music(path, seconds, rate=48000):
    """An original, quiet pad (D A Bm G), soft attack, a little echo."""
    t = np.arange(int(seconds * rate)) / rate
    chords = [[146.83, 220.0, 293.66, 369.99], [110.0, 220.0, 277.18, 329.63], [123.47, 246.94, 293.66, 369.99], [98.0, 196.0, 246.94, 293.66]]
    out = np.zeros_like(t)
    seg = 4.0
    for i in range(int(np.ceil(seconds / seg))):
        c = chords[i % 4]
        a, b = i * seg, min(seconds, (i + 1) * seg + 1.5)
        idx = (t >= a) & (t < b)
        tt = t[idx] - a
        env = np.minimum(1, tt / 1.2) * np.minimum(1, np.maximum(0, (b - a - tt) / 1.5))
        for k, f in enumerate(c):
            out[idx] += env * (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt)) / (1.6 + k * 0.4)
    d = int(0.35 * rate)
    echo = np.zeros_like(out); echo[d:] = out[:-d] * 0.35
    out = out + echo
    fade = np.minimum(1, np.minimum(t / 1.5, (seconds - t) / 2.0))
    out = out / np.max(np.abs(out)) * 10 ** (-17 / 20) * np.maximum(fade, 0)
    st = np.stack([out, np.roll(out, int(0.012 * rate))], 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(st, -1, 1) * 32767).astype("<i2").tobytes())


CARD_CSS = f"""
@font-face {{ font-family: N; src: url('{FONT}'); font-weight: 100 900; }}
* {{ margin: 0; box-sizing: border-box; }}
body {{ width: 1920px; height: 1080px; font-family: N, 'Segoe UI', sans-serif; color: #fff; overflow: hidden;
  background: radial-gradient(1200px 700px at 78% 30%, rgba(242,166,12,.16), transparent 60%), linear-gradient(160deg, #141a3f 0%, #0a0d22 55%, #05060f 100%); }}
.wrap {{ position: absolute; inset: 0; padding: 120px 150px; display: flex; flex-direction: column; justify-content: center; }}
.k {{ color: #F2A60C; font-weight: 800; letter-spacing: .22em; font-size: 26px; text-transform: uppercase; }}
h1 {{ font-size: 132px; font-weight: 800; line-height: 1.02; letter-spacing: -.01em; }}
.hi {{ color: #F2A60C; font-weight: 700; font-size: 64px; margin: 10px 0 34px; }}
p {{ font-size: 40px; line-height: 1.45; color: #d9dcf0; max-width: 1450px; }}
.big {{ font-size: 76px; font-weight: 800; line-height: 1.15; max-width: 1550px; }}
.row {{ display: flex; gap: 28px; margin-top: 56px; flex-wrap: wrap; }}
.pill {{ border: 2px solid rgba(242,166,12,.7); color: #F2C14E; border-radius: 999px; padding: 12px 30px; font-size: 30px; font-weight: 700; }}
.stat {{ background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.12); border-radius: 22px; padding: 26px 32px; width: 500px; }}
.stat b {{ display: block; font-size: 64px; color: #fff; }}
.stat span {{ font-size: 26px; color: #c3c7e0; line-height: 1.35; }}
.src {{ position: absolute; left: 150px; bottom: 60px; font-size: 20px; color: #8c91b4; }}
code {{ font-family: Consolas, monospace; font-size: 40px; background: rgba(255,255,255,.08); padding: 10px 22px; border-radius: 12px; color: #fff; }}
.mark {{ width: 120px; height: 120px; margin-bottom: 36px; }}
"""
MARK = """<svg class="mark" viewBox="0 0 40 40"><rect width="40" height="40" rx="11" fill="#F2A60C"/><path d="M20 34.6 11.7 21.4c-1.3-2.1-.9-4.8.9-6.4l2.6-2.3V8.3c0-.7.5-1.2 1.2-1.2h7.2c.7 0 1.2.5 1.2 1.2v4.4l2.6 2.3c1.8 1.6 2.2 4.3.9 6.4Z" fill="#0a0d22"/><path d="M20 22.6v10.6M15.2 12.6h9.6" stroke="#F2A60C" stroke-width="1.6" stroke-linecap="round" fill="none"/><circle cx="20" cy="19.3" r="2.8" fill="#F2A60C"/></svg>"""
CARDS = {
    "title": f"""<div class="wrap">{MARK}<div class="k">India Runs on Voice · Round 2</div><h1>Apni Kalam</h1><div class="hi">अपनी कलम · “my own pen”</div>
      <p>An offline voice exam scribe for blind and low-vision students. Hindi, English and Hinglish.</p></div>""",
    "problem": """<div class="wrap"><div class="k">The problem</div><div class="big">Every exam, a blind student’s marks depend on a stranger’s pen.</div>
      <div class="row"><div class="stat"><b>₹1,500</b><span>paid for a scribe, per paper (Ludhiana students, 2026)</span></div>
      <div class="stat"><b>Juniors</b><span>rules often require a scribe less qualified than her</span></div>
      <div class="stat"><b>No check</b><span>she cannot read what the scribe wrote</span></div></div>
      <p style="margin-top:46px">About 2.4 lakh students with special needs sit a Class 10 or 12 board exam every year (estimate from UDISE+ 2024-25).</p></div>
      <div class="src">Sources: The Tribune (Ludhiana, Mar 2026) · IDR · UDISE+ 2024-25. Full list in the pitch deck.</div>""",
    "end": f"""<div class="wrap">{MARK}<div class="big">Her exact words. Read back before every line. Sealed with her own voice.</div>
      <div class="row"><span class="pill">Fully offline</span><span class="pill">No API keys</span><span class="pill">Hindi · English · Hinglish</span><span class="pill">Voice-first, one key</span></div>
      <p style="margin-top:50px">Run it: <code>docker compose up</code></p>
      <p style="margin-top:22px">github.com/Shikari-ai/apni-kalam · Strictly offline: no web version</p>
      <p style="margin-top:22px; color:#F2C14E; font-weight:700">Built by voice with Wispr Flow.</p></div>""",
    "maths": """<div class="wrap"><div class="k">Another paper · Maths</div><div class="big">Spoken maths becomes notation.</div>
      <p style="margin-top:30px">Kalam has read question 1 aloud: <b style="color:#fff">“Solve x² + 2x = 8”</b>.
      She works it out and speaks each line. Kalam writes only what she says: it never solves.</p></div>""",
}

BAND_CSS = f"""
@font-face {{ font-family: N; src: url('{FONT}'); font-weight: 100 900; }}
* {{ margin: 0; box-sizing: border-box; }}
body {{ width: {W}px; height: {BAND}px; background: #0a0d22; font-family: N, 'Segoe UI', sans-serif; color: #fff; overflow: hidden; }}
.band {{ display: flex; height: {BAND}px; border-top: 3px solid #F2A60C; }}
.ch {{ width: 360px; flex: none; padding: 18px 26px; display: flex; flex-direction: column; justify-content: center; gap: 6px; background: #121735; }}
.ch .n {{ color: #F2A60C; font-weight: 800; font-size: 17px; letter-spacing: .16em; }}
.ch .t {{ font-weight: 800; font-size: 25px; line-height: 1.12; }}
.ch .d {{ font-size: 16px; color: #aab0d4; line-height: 1.3; }}
.talk {{ flex: 1; display: flex; gap: 18px; padding: 16px 20px; }}
.b {{ flex: 1; min-width: 0; border-radius: 16px; padding: 12px 18px; border: 2px solid transparent; background: rgba(255,255,255,.04);
      display: flex; flex-direction: column; gap: 4px; opacity: .55; }}
.b.on {{ opacity: 1; }}
.b.k.on {{ border-color: #F2A60C; background: rgba(242,166,12,.10); }}
.b.s.on {{ border-color: #3DDC84; background: rgba(61,220,132,.10); }}
.who {{ display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 15px; letter-spacing: .14em; }}
.b.k .who {{ color: #F2A60C; }} .b.s .who {{ color: #3DDC84; }}
.dot {{ width: 10px; height: 10px; border-radius: 50%; background: currentColor; visibility: hidden; }}
.b.on .dot {{ visibility: visible; }}
.hi {{ font-size: 25px; font-weight: 700; line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
.en {{ font-size: 18px; color: #c9cde6; line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; }}
.desc {{ flex: 1; display: flex; align-items: center; padding: 0 36px; font-size: 28px; color: #d9dcf0; }}
"""


def bubble(cls, label, line, on):
    if line:
        hi, en = line
        body = f'<div class="hi">{html.escape(hi)}</div>' + (f'<div class="en">{html.escape(en)}</div>' if en else "")
    else:
        body = '<div class="hi" style="color:#6b7095">…</div>'
    return f'<div class="b {cls}{" on" if on else ""}"><div class="who"><span class="dot"></span>{label}</div>{body}</div>'


def band_html(ch, kal, stu, who_on):
    n, title, desc = ch
    left = (f'<div class="ch"><div class="n">{n:02d} / {len(CHAPTERS):02d}</div><div class="t">{html.escape(title)}</div>'
            f'<div class="d">{html.escape(desc)}</div></div>')
    if kal is None and stu is None:
        right = f'<div class="desc">{html.escape(desc)}</div>'
    else:
        right = ('<div class="talk">' + bubble("k", "KALAM · THE APP", kal, who_on == "kalam")
                 + bubble("s", "PRIYA · THE STUDENT", stu, who_on == "student") + "</div>")
    return f'<html><head><style>{BAND_CSS}</style></head><body><div class="band">{left}{right}</div></body></html>'


def read_pcm(path, rate=48000, ch=2):
    raw = subprocess.run([FF, "-v", "error", "-i", str(path), "-ac", str(ch), "-ar", str(rate), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, ch).copy()


def write_wav(path, x, rate=48000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


# The earcons, as web/audio.js plays them (BEEPS, holdTonePlan(1000), master volume 1).
BEEPS = {
    "listen": [(0, 0.18, 600, 900, "sine", 0.3)],
    "saved": [(0, 0.15, 880, 880, "sine", 0.3)],
    "error": [(0, 0.12, 220, 220, "square", 0.1), (0.2, 0.12, 220, 220, "square", 0.1)],
    "tick": [(0, 0.03, 1000, 1000, "sine", 0.06)],
    "sent": [(0, 0.08, 880, 880, "sine", 0.3), (0.1, 0.18, 1320, 1320, "sine", 0.3)],
    "hold": [(0, 1.0, 300, 900, "sine", 0.12)],
}


def tones(plan, rate=48000):
    total = max(at + dur for at, dur, *_ in plan)
    out = np.zeros(int((total + 0.01) * rate), np.float32)
    for at, dur, f0, f1, kind, gain in plan:
        n = int(dur * rate); tt = np.arange(n) / rate
        f = f0 * (f1 / f0) ** (tt / dur)
        ph = 2 * np.pi * np.cumsum(f) / rate
        w = np.sin(ph) if kind == "sine" else np.sign(np.sin(ph)) * 0.8
        att, rel = min(0.005, dur / 6), min(0.02, dur / 3)
        envl = np.minimum(1, np.minimum(tt / att, (dur - tt) / rel)) * gain
        k = int(at * rate)
        out[k:k + n] += (w * envl).astype(np.float32)
    return np.stack([out, out], 1)


def tts_pcm(base, text, work):
    """Kalam's line, from the app's own voice (cached by text)."""
    import hashlib, urllib.request
    d = work / "tts"; d.mkdir(exist_ok=True)
    f = d / (hashlib.sha1(text.encode("utf-8")).hexdigest()[:16] + ".wav")
    if not f.exists():
        req = urllib.request.Request(base + "/api/tts", data=json.dumps({"text": text, "lang": "hi"}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        f.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    return read_pcm(f)


def fit(x, dur, work, rate=48000):
    """Stretch a line to the length it had in the take (same text, a fresh synthesis can differ a little)."""
    have = len(x) / rate
    if not dur or abs(have / dur - 1) < 0.01:
        return x
    src, dst = work / "fit_in.wav", work / "fit_out.wav"
    write_wav(src, x)
    ff("-i", str(src), "-af", f"atempo={have / dur:.5f}", "-ar", str(rate), "-ac", "2", str(dst))
    return read_pcm(dst)


CARD_SECS = {"title": 2.8, "problem": 5.0, "end": 5.0, "maths": 2.8}
TRANS = 1.6                                          # a titled scene change, where the film jumps


def maths_body(take, base, tr, out_dir):
    """The maths take (director.py --scene maths), from Kalam's listening beep after question 1 to her
    "लिख लिया" once the line is written: one continuous piece at normal speed, with the same band."""
    work = take / "work"; work.mkdir(exist_ok=True)
    meta = json.loads((take / "take.json").read_text("utf-8"))
    v0 = meta["video_t0"]
    T = lambda ms: (ms - v0) / 1000.0
    marks = {m["name"]: T(m["t"]) for m in meta["marks"]}
    ev = meta["events"]
    student_text = {f"/__e2e__/{k}.wav": v for k, v in meta["student_lines"].items()}
    R = 48000

    beeps = [(T(e["t"]), e.get("kind")) for e in ev if e["type"] == "app_beep"]
    start = max(t for t, k in beeps if k == "listen" and t <= marks["m_answer"] + 0.2) - 0.45
    saved = min(t for t, k in beeps if k == "saved" and t >= marks["m_yes"])
    question = next(e for e in ev if e["type"] == "app_play" and "सवाल 1," in (e.get("text") or ""))
    q_text = question["text"][question["text"].index("सवाल 1,"):]
    done = next(e for e in ev if e["type"] == "app_play" and (e.get("text") or "").startswith("लिख लिया") and T(e["t"]) >= saved - 0.5)
    done_text = "लिख लिया।"                         # only its first sentence: the scene ends there
    done_x = tts_pcm(base, done_text, work)
    voiced = np.where(np.abs(done_x[:, 0]) > 0.01)[0]
    end = T(done["t"]) + (voiced[-1] / R if len(voiced) else 0.8) + 0.5

    # ---- sound, rebuilt from the take's clock (as in main): Kalam's lines, the earcons, her clips
    mix = np.zeros((int((end + 2) * R), 2), np.float32)

    def place(x, t):
        at = int(t * R)
        if 0 <= at < len(mix):
            n = min(len(x), len(mix) - at); mix[at:at + n] += x[:n]
    subs, speech, kal_rms = [], [], []
    for e in ev:
        t_ = T(e["t"])
        if e["type"] == "app_play" and e.get("text") and start - 0.1 <= t_ <= end:
            text = done_text if e is done else e["text"]
            x = tts_pcm(base, text, work)
            if e is not done:
                x = fit(x, (e.get("dur") or 0) / 1000, work)
            v = x[np.abs(x[:, 0]) > 0.01]
            if len(v): kal_rms.append(float(np.sqrt(np.mean(v ** 2))))
            place(x, t_ + 0.02)
            s1 = t_ + len(x) / R
            subs.append((t_, s1, "kalam", text, tr(text)[0])); speech.append((t_, s1))
        elif e["type"] == "app_beep" and e.get("kind") in BEEPS and start - 0.1 <= t_ <= end:
            place(tones(BEEPS[e["kind"]]), t_ + 0.02); speech.append((t_, t_ + 0.3))
    target = float(np.median(kal_rms)) * 1.1
    for e in ev:
        if e["type"] != "student_say_start" or not (start <= T(e["t"]) <= end):
            continue
        key = e["url"].rsplit("/", 1)[1].split(".")[0]
        clip = read_pcm(take / "student" / f"{key}.wav")
        v = clip[np.abs(clip[:, 0]) > 0.01]
        clip *= target / max(1e-6, float(np.sqrt(np.mean(v ** 2))) if len(v) else 1.0)
        place(clip, T(e["t"]))
        hi = student_text.get(e["url"], "")
        s1 = T(e["t"]) + e["dur"] / 1000
        subs.append((T(e["t"]), s1, "student", hi, gloss(hi) if gloss(hi) != hi else "")); speech.append((T(e["t"]), s1))
    mix = mix / max(1e-6, float(np.max(np.abs(mix)))) * 0.89
    write_wav(work / "mix.wav", mix)

    # ---- the cut: one piece; only dead air longer than 2 s would shorten (the wait for Kalam has its ticks)
    keep = [[start, end]]

    def remove(r0, r1):
        nonlocal keep
        out = []
        for k0, k1 in keep:
            if r1 <= k0 or r0 >= k1:
                out.append([k0, k1]); continue
            if k0 < r0: out.append([k0, r0])
            if r1 < k1: out.append([r1, k1])
        keep = out
    t = start
    for s0, s1 in sorted(speech) + [(end, end)]:
        if s0 - t > 2.0:
            remove(t + 0.5, s0 - 0.5)
        t = max(t, s1)
    segs = [(k0, k1) for k0, k1 in keep if k1 - k0 > 0.05]

    def out_time(src):
        acc = 0.0
        for k0, k1 in segs:
            if src < k0: return acc
            if src <= k1: return acc + (src - k0)
            acc += k1 - k0
        return acc
    total = out_time(end)

    n = len(segs)
    fc = [f"[0:v]fps={FPS},split={n}" + "".join(f"[v{i}]" for i in range(n)),
          "[1:a]aresample=48000,apad,asplit=" + str(n) + "".join(f"[a{i}]" for i in range(n))]
    parts = []
    for i, (k0, k1) in enumerate(segs):
        fc.append(f"[v{i}]trim={k0:.3f}:{k1:.3f},setpts=PTS-STARTPTS,format=yuv420p[vv{i}]")
        fc.append(f"[a{i}]atrim={k0:.3f}:{k1:.3f},asetpts=PTS-STARTPTS[aa{i}]")
        parts.append(f"[vv{i}][aa{i}]")
    fc.append("".join(parts) + f"concat=n={n}:v=1:a=1[mv][ma]")
    main_mp4 = work / "main.mp4"
    ff("-i", str(take / "video.webm"), "-i", str(work / "mix.wav"), "-filter_complex", ";".join(fc),
       "-map", "[mv]", "-map", "[ma]", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(main_mp4))

    # ---- the band: the question (already read aloud) stays in Kalam's bubble until she speaks again
    ch_no = 1 + [c[0] for c in CHAPTERS].index("m_answer")
    ch = (ch_no, CHAPTERS[ch_no - 1][1], CHAPTERS[ch_no - 1][2])
    osubs = [(-5.0, -1.0, "kalam", q_text, tr(q_text)[0])]
    osubs += sorted((out_time(s0), out_time(s1), w, hi, en) for s0, s1, w, hi, en in subs)
    cuts = sorted({0.0, total} | {x for s_ in osubs for x in (s_[0], s_[1] + 0.3)})
    cuts = [c for c in cuts if 0 <= c <= total]
    states = []
    for k in range(len(cuts) - 1):
        c0, c1 = cuts[k], cuts[k + 1]
        if c1 - c0 < 0.04: continue
        mid = (c0 + c1) / 2
        last = lambda w: next(((h_, e_) for s0, s1, ww, h_, e_ in reversed(osubs) if ww == w and s0 <= mid), None)
        on = next((ww for s0, s1, ww, h_, e_ in reversed(osubs) if s0 <= mid <= s1 + 0.3), None)
        states.append((c1 - c0, band_html(ch, last("kalam"), last("student"), on)))
    pngs, lst = {}, []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": W, "height": BAND})
        for dur, page in states:
            if page not in pngs:
                f = work / f"band{len(pngs):03d}.png"
                pg.set_content(page); pg.wait_for_timeout(120)
                pg.screenshot(path=str(f)); pngs[page] = f
            lst.append((pngs[page], dur))
        b.close()
    with open(work / "band.txt", "w", encoding="utf-8") as f:
        for png, dur in lst:
            f.write(f"file '{png.as_posix()}'\nduration {dur:.3f}\n")
        f.write(f"file '{lst[-1][0].as_posix()}'\n")
    band_mp4 = work / "band.mp4"
    ff("-f", "concat", "-safe", "0", "-i", str(work / "band.txt"), "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-crf", "14",
       "-t", f"{total:.3f}", str(band_mp4))
    body = out_dir / "body-maths.mp4"
    ff("-i", str(main_mp4), "-i", str(band_mp4), "-filter_complex",
       f"[0:v][1:v]vstack=inputs=2,format=yuv420p,fade=t=in:st=0:d=0.4,fade=t=out:st={total - 0.4:.3f}:d=0.4[v];"
       f"[0:a]afade=t=out:st={total - 0.3:.3f}:d=0.3[a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-shortest", str(body))
    print(f"maths scene: {start:.1f}-{end:.1f} s of the take -> {total:.1f} s in {len(segs)} piece(s)")
    for s0, s1, w, hi, en in osubs:
        print(f"   {s0:6.1f} {w:7s} {hi[:70]} | {en[:60]}")
    return body, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--take", default=str(ROOT / "deck" / "demo-take"))
    ap.add_argument("--out", default=str(ROOT / "deck" / "apni-kalam-demo.mp4"))
    ap.add_argument("--plan", action="store_true", help="print the cut plan only")
    ap.add_argument("--base", default="http://localhost:8790", help="the app, for Kalam's voice")
    ap.add_argument("--jump", action="store_true", help="skip from 'code correct' to question 1 (a titled scene change)")
    ap.add_argument("--maths", default=None, help="the maths take (director.py --scene maths): its scene goes before the end card")
    a = ap.parse_args()
    take = Path(a.take).resolve()
    work = take / "work"; work.mkdir(exist_ok=True)
    meta = json.loads((take / "take.json").read_text("utf-8"))
    v0 = meta["video_t0"]
    T = lambda ms: (ms - v0) / 1000.0
    marks = {m["name"]: T(m["t"]) for m in meta["marks"]}
    ev = meta["events"]
    tr = translator()
    a_off = (meta["audio_t0"] - v0) / 1000.0

    # ---- what was said, when (source timeline)
    speech, subs, beeps = [], [], []
    student_text = {f"/__e2e__/{k}.wav": v.replace("...", ",") for k, v in meta["student_lines"].items()}
    q1_at = None
    for e in ev:
        if e["type"] == "app_play" and e.get("dur"):
            s0 = T(e["t"]); s1 = s0 + e["dur"] / 1000
            speech.append((s0, s1))
            if e.get("text"):
                en, keys = tr(e["text"])
                subs.append((s0, s1, "kalam", e["text"], en))
                if q1_at is None and e["text"].startswith("सवाल 1"):
                    q1_at = s0
        if e["type"] == "student_say_start":
            s0 = T(e["t"]); s1 = s0 + e["dur"] / 1000
            speech.append((s0, s1))
            hi = student_text.get(e["url"], "")
            subs.append((s0, s1, "student", hi, gloss(hi) if gloss(hi) != hi else ""))
        if e["type"] == "app_beep":
            beeps.append((T(e["t"]), T(e["t"]) + 0.3))
    speech.sort(); subs.sort()

    # ---- the soundtrack, rebuilt from the take's own clock. Chrome's recorder loses time under load
    # (2-3 s by the end), so the in-page recording drifts off the picture. Every sound is logged with
    # the moment it started: Kalam's lines (same text, same voice, fitted to the logged length), the
    # earcons (web/audio.js BEEPS), her clean clips. Only the answer book's playback of her recorded
    # voice comes from the recording, re-aligned.
    R = 48000
    end_t = marks["end"] + 3
    mix = np.zeros((int(end_t * R), 2), np.float32)

    def place(x, t):
        at = int(t * R)
        if at < 0 or at >= len(mix):
            return
        n = min(len(x), len(mix) - at)
        mix[at:at + n] += x[:n]

    kal_rms = []
    for e in ev:
        t_ = T(e["t"])
        if e["type"] == "app_play" and e.get("text"):
            x = fit(tts_pcm(a.base, e["text"], work), (e.get("dur") or 0) / 1000, work)
            voiced = x[np.abs(x[:, 0]) > 0.01]
            if len(voiced):
                kal_rms.append(float(np.sqrt(np.mean(voiced ** 2))))
            place(x, t_ + 0.02)
        elif e["type"] == "app_beep" and e.get("kind") in BEEPS:
            place(tones(BEEPS[e["kind"]]), t_ + 0.02)
    target = float(np.median(kal_rms)) * 1.1
    for e in ev:
        if e["type"] != "student_say_start":
            continue
        key = e["url"].rsplit("/", 1)[1].split(".")[0]
        clip = read_pcm(take / "student" / f"{key}.wav")
        voiced = clip[np.abs(clip[:, 0]) > 0.01]
        clip *= target / max(1e-6, float(np.sqrt(np.mean(voiced ** 2))) if len(voiced) else 1.0)
        place(clip, T(e["t"]))

    # the answer book: her recorded voice from the recording, slid back onto the clock
    rec = read_pcm(take / "audio.webm")
    env = lambda x: np.sqrt(np.mean(x[: len(x) // 480 * 480, 0].reshape(-1, 480) ** 2, axis=1) + 1e-12)   # 10 ms
    ebuilt, erec = env(mix), env(rec)

    def drift_at(t_lo, t_hi):
        b = ebuilt[int(t_lo * 100):int(t_hi * 100)]
        best, lag = -1, 0.0
        for L in range(0, 500):                                  # recording behind the clock by L * 10 ms
            r0 = int((t_lo - a_off) * 100) - L
            if r0 < 0: break
            r = erec[r0:r0 + len(b)]
            if len(r) < len(b): continue
            c = float(np.corrcoef(np.log(b + 1e-4), np.log(r + 1e-4))[0, 1])
            if c > best: best, lag = c, L / 100
        return lag, best
    checks = [(marks[m] - 6, marks[m] + 2) for m in ("exam_open", "galat", "finish") if m in marks]
    for lo, hi in checks:
        d, c = drift_at(lo, hi)
        print(f"   recording behind the clock by {d:.2f} s around {lo + 6:.0f} s (match {c:.2f})")
    d, c = drift_at(marks["finish"] - 1, marks["sheet"])
    s0 = marks["sheet"] - 0.5
    seg = rec[max(0, int((s0 - a_off - d) * R)):]           # it lost time, so its sound sits d seconds early
    fade = np.minimum(1, np.arange(len(seg)) / (0.05 * R))[:, None]
    place(seg * fade, s0)
    peak = float(np.max(np.abs(mix)))
    mix *= 0.89 / max(peak, 1e-6)
    write_wav(work / "mix.wav", mix)
    a_off = 0.0                                                  # mix.wav starts with the video

    # ---- the cut list: one continuous take, normal speed; only dead air (> 2 s) shortens
    start, end = marks["teacher"] - 0.2, marks["end"] + 1.2
    if a.maths:                                   # room for the maths scene in 3 minutes: a shorter look at the seal
        end = marks["stamp"] + 3.2
    protected = [(marks["teacher"] - 0.2, marks["home"] + 1.5), (marks["sheet"] - 0.5, end)]
    is_prot = lambda t: any(p0 <= t <= p1 for p0, p1 in protected)
    keep = [[start, end]]

    def remove(r0, r1):
        nonlocal keep
        out = []
        for k0, k1 in keep:
            if r1 <= k0 or r0 >= k1:
                out.append([k0, k1]); continue
            if k0 < r0: out.append([k0, r0])
            if r1 < k1: out.append([r1, k1])
        keep = out
    if a.maths:                                   # still frames only, no sound: the code card once shown, the answer book's header
        remove(marks["code"] + 1.6, marks["code"] + 2.6)
        remove(marks["sheet"] + 0.8, marks["sheet"] + 2.0)
    jumps = []
    if a.jump and q1_at:
        ok = [s1 for s0, s1, w, hi, _ in subs if w == "kalam" and "कोड सही है" in hi]
        if ok:
            j0, j1 = ok[0] + 0.9, q1_at - 0.5
            remove(j0, j1); jumps.append(j0)
    busy = sorted((max(start, s0 - 0.3), min(end, s1 + 0.4)) for s0, s1 in speech + beeps)
    t = start
    for s0, s1 in busy + [(end, end)]:
        if s0 - t > 2.0 and not is_prot((t + s0) / 2):
            remove(t + 0.5, s0 - 0.5)
        t = max(t, s1)
    segs = [(k0, k1) for k0, k1 in keep if k1 - k0 > 0.05]
    is_jump = lambda k1: any(abs(k1 - j) < 0.01 for j in jumps)

    def out_time(src):
        acc = 0.0
        for k0, k1 in segs:
            if src < k0: return acc
            if src <= k1: return acc + (src - k0)
            acc += (k1 - k0) + (TRANS if is_jump(k1) else 0)
        return acc
    total = out_time(end)
    cards = sum(CARD_SECS.values())
    print(f"source {end - start:.1f} s -> main {total:.1f} s in {len(segs)} pieces ({len(jumps)} scene jumps); "
          f"with cards {total + cards:.1f} s")
    for m in meta["marks"]:
        print(f"   {out_time(marks[m['name']]):6.1f}  {m['name']}")
    if a.plan:
        return

    # ---- main: the app, with the code punch-in; a dark titled card where the film jumps
    zoom = (marks["say_code"] - 0.3, marks["exam_open"] + 0.6)
    n_seg = len(segs)
    fc = [f"[0:v]fps={FPS},split={n_seg}" + "".join(f"[v{i}]" for i in range(n_seg)),
          f"[1:a]aresample=48000,adelay={int(a_off * 1000)}|{int(a_off * 1000)},apad,asplit={n_seg}" + "".join(f"[a{i}]" for i in range(n_seg))]
    parts = []
    for i, (k0, k1) in enumerate(segs):
        z = ",crop=1440:675:0:18,scale=1920:900" if (k0 < zoom[1] and k1 > zoom[0] and k0 >= marks["code_screen"]) else ""
        fc.append(f"[v{i}]trim={k0:.3f}:{k1:.3f},setpts=PTS-STARTPTS{z},format=yuv420p[vv{i}]")
        d = k1 - k0
        fades = f",afade=t=in:d=0.04,afade=t=out:st={max(0, d - 0.05):.3f}:d=0.05" if d > 0.2 else ""
        fc.append(f"[a{i}]atrim={k0:.3f}:{k1:.3f},asetpts=PTS-STARTPTS{fades}[aa{i}]")
        parts.append(f"[vv{i}][aa{i}]")
        if is_jump(k1):
            c = len(parts)
            fc.append(f"[2:v]trim=0:{TRANS},setpts=PTS-STARTPTS,fps={FPS},scale={W}:{H},format=yuv420p,"
                      f"fade=t=in:st=0:d=0.35,fade=t=out:st={TRANS - 0.35}:d=0.35[cv{c}]")
            fc.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{TRANS}[ca{c}]")
            parts.append(f"[cv{c}][ca{c}]")
    fc.append("".join(parts) + f"concat=n={len(parts)}:v=1:a=1[mv][ma]")

    # ---- the band: chapter + the two sides of the conversation, on the output timeline
    chap_list = [(m, k + 1, t_, d_) for k, (m, t_, d_) in enumerate(CHAPTERS)]
    chap_at = sorted((out_time(marks[m]), (num, title, desc)) for m, num, title, desc in chap_list if m in marks)
    osubs = [(out_time(s0), out_time(s1), who, hi, en) for s0, s1, who, hi, en in subs if s1 > start and s0 < end]
    cuts = sorted({0.0, total} | {c for c, _ in chap_at} | {x for s_ in osubs for x in (s_[0], s_[1] + 0.3)})
    cuts = [c for c in cuts if 0 <= c <= total]
    states = []
    for k in range(len(cuts) - 1):
        c0, c1 = cuts[k], cuts[k + 1]
        if c1 - c0 < 0.04: continue
        mid = (c0 + c1) / 2
        ch = [x for c, x in chap_at if c <= mid + 1e-6]
        ch = ch[-1] if ch else chap_at[0][1]
        last = lambda w: next(((h_, e_) for s0, s1, ww, h_, e_ in reversed(osubs) if ww == w and s0 <= mid), None)
        on = next((ww for s0, s1, ww, h_, e_ in reversed(osubs) if s0 <= mid <= s1 + 0.3), None)
        kal_l, stu_l = last("kalam"), last("student")
        if ch[0] == 1 or (ch[0] == SHEET_CH and on is None):
            kal_l = stu_l = None                 # the teacher's screen and the answer book: the caption only
        states.append((c1 - c0, band_html(ch, kal_l, stu_l, on)))
    pngs, lst = {}, []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": W, "height": BAND})
        for dur, page in states:
            if page not in pngs:
                f = work / f"band{len(pngs):03d}.png"
                pg.set_content(page); pg.wait_for_timeout(120)
                pg.screenshot(path=str(f)); pngs[page] = f
            lst.append((pngs[page], dur))
        cardpg = b.new_page(viewport={"width": 1920, "height": 1080})
        for name, body in CARDS.items():
            cardpg.set_content(f"<html><head><style>{CARD_CSS}</style></head><body>{body}</body></html>")
            cardpg.wait_for_timeout(300)
            cardpg.screenshot(path=str(work / f"card-{name}.png"))
        tpg = b.new_page(viewport={"width": W, "height": H})
        tpg.set_content(f"<html><head><style>{CARD_CSS} body{{width:{W}px;height:{H}px}}</style></head><body><div class=wrap>"
                        f"<div class=k>Code accepted</div><div class=big>The exam starts</div>"
                        f"<p style='margin-top:20px'>The clock starts. Kalam reads question 1 aloud.</p></div></body></html>")
        tpg.wait_for_timeout(300)
        tpg.screenshot(path=str(work / "trans.png"))
        b.close()
    main_mp4 = work / "main.mp4"
    ff("-i", str(take / "video.webm"), "-i", str(work / "mix.wav"), "-loop", "1", "-t", "5", "-i", str(work / "trans.png"),
       "-filter_complex", ";".join(fc),
       "-map", "[mv]", "-map", "[ma]", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(main_mp4))
    with open(work / "band.txt", "w", encoding="utf-8") as f:
        for png, dur in lst:
            f.write(f"file '{png.as_posix()}'\nduration {dur:.3f}\n")
        f.write(f"file '{lst[-1][0].as_posix()}'\n")
    band_mp4 = work / "band.mp4"
    ff("-f", "concat", "-safe", "0", "-i", str(work / "band.txt"), "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-crf", "14",
       "-t", f"{total:.3f}", str(band_mp4))
    body = work / "body.mp4"
    ff("-i", str(main_mp4), "-i", str(band_mp4), "-filter_complex", "[0:v][1:v]vstack=inputs=2,format=yuv420p,fade=t=in:st=0:d=0.5[v]",
       "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-c:a", "copy", "-shortest", str(body))

    # ---- cards with music, then everything together
    def card(name, secs, out):
        mus = work / f"music-{name}.wav"; music(mus, secs)
        ff("-loop", "1", "-t", f"{secs}", "-i", str(work / f"card-{name}.png"), "-i", str(mus),
           "-vf", f"fps={FPS},format=yuv420p,fade=t=in:st=0:d=0.6,fade=t=out:st={secs - 0.6}:d=0.6",
           "-c:v", "libx264", "-crf", "16", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-shortest", str(out))
    card("title", CARD_SECS["title"], work / "c1.mp4"); card("problem", CARD_SECS["problem"], work / "c2.mp4"); card("end", CARD_SECS["end"], work / "c3.mp4")
    pieces = [work / "c1.mp4", work / "c2.mp4", body]
    if a.maths:
        card("maths", CARD_SECS["maths"], work / "cm.mp4")
        body2, _ = maths_body(Path(a.maths).resolve(), a.base, tr, work)
        pieces += [work / "cm.mp4", body2]
    pieces.append(work / "c3.mp4")
    out = Path(a.out)
    ins = [x for p_ in pieces for x in ("-i", str(p_))]
    ff(*ins, "-filter_complex", "".join(f"[{i}:v][{i}:a]" for i in range(len(pieces))) + f"concat=n={len(pieces)}:v=1:a=1[v][a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out))
    info = subprocess.run([FF, "-i", str(out)], capture_output=True, text=True).stderr.split("Duration: ")[1].split(",")[0]
    hh, mm, ss = info.split(":")
    print(f"final: {out} ({int(mm) * 60 + float(ss):.1f} s, {out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
