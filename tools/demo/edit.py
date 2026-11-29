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
W, H, BAND, FPS = 1920, 960, 120, 30
FONT = (ROOT / "web" / "fonts" / "NotoSansDevanagari.ttf").as_uri()

CHAPTERS = [  # (mark that starts it, number, title, what happens when nobody speaks)
    ("teacher", 1, "The teacher sets the paper", "Pastes the question paper · Kalam splits questions and marks · Save → a 6-digit exam code for the room"),
    ("home", 2, "She says the exam code", "One press, then all six digits in one go. Kalam checks them against the papers on this laptop"),
    ("practice", 3, "Practice, clock stopped", "She says her name, confirms it, and tries one command"),
    ("answer1", 4, "She answers. Kalam reads it back", "Nothing is written until she says “sahi hai”. “Galat” means say it again"),
    ("read_back", 5, "Her answer, on request", "“Kalam, padh ke sunao”: any Kalam command works by voice, no key needed"),
    ("arrow", 6, "Next question: → key", "Arrow keys move between questions. Space: tap to think, hold to send"),
    ("time", 7, "Time left, then finish", "Kalam counts her extra time. Finishing asks to confirm"),
    ("sheet", 8, "The answer book", "Every line written only after “sahi hai”, unsure words underlined, her own voice behind each line, a hash-sealed record"),
]

# English for what the student says and for the values inside Kalam's lines
GLOSS = {
    "मेरा नाम प्रिया है": "My name is Priya",
    "मेरा नाम प्रिया शर्मा है": "My name is Priya Sharma",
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
      <p style="margin-top:22px">github.com/Shikari-ai/apni-kalam · Try it in the browser: apni-kalam.pages.dev</p>
      <p style="margin-top:22px; color:#F2C14E; font-weight:700">Built by voice with Wispr Flow.</p></div>""",
}

BAND_CSS = f"""
@font-face {{ font-family: N; src: url('{FONT}'); font-weight: 100 900; }}
* {{ margin: 0; box-sizing: border-box; }}
body {{ width: {W}px; height: {BAND}px; background: #0a0d22; font-family: N, 'Segoe UI', sans-serif; color: #fff; overflow: hidden; }}
.band {{ display: flex; height: {BAND}px; align-items: center; border-top: 3px solid #F2A60C; }}
.ch {{ width: 470px; padding: 0 28px; height: 100%; display: flex; flex-direction: column; justify-content: center; background: #121735; }}
.ch .n {{ color: #F2A60C; font-weight: 800; font-size: 19px; letter-spacing: .16em; }}
.ch .t {{ font-weight: 800; font-size: 27px; line-height: 1.15; }}
.sub {{ flex: 1; padding: 0 36px; display: flex; align-items: center; gap: 22px; }}
.who {{ font-weight: 800; font-size: 18px; letter-spacing: .14em; padding: 6px 12px; border-radius: 8px; flex: none; }}
.who.k {{ background: #F2A60C; color: #0a0d22; }} .who.s {{ background: #3DDC84; color: #062514; }}
.txt .hi {{ font-size: 30px; font-weight: 700; line-height: 1.25; }}
.txt .en {{ font-size: 24px; color: #c9cde6; line-height: 1.25; }}
.desc {{ font-size: 26px; color: #d9dcf0; line-height: 1.3; }}
.clip {{ display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; }}
"""


def band_html(ch, sub):
    n, title, desc = ch
    left = f'<div class="ch"><div class="n">{n:02d} / 08</div><div class="t">{html.escape(title)}</div></div>'
    if sub:
        who, hi, en = sub
        cls, label = ("k", "KALAM") if who == "kalam" else ("s", "STUDENT")
        right = (f'<div class="sub"><span class="who {cls}">{label}</span><div class="txt"><div class="hi clip">{html.escape(hi)}</div>'
                 f'{f"<div class=en clip>{html.escape(en)}</div>" if en else ""}</div></div>')
    else:
        right = f'<div class="sub"><div class="desc">{html.escape(desc)}</div></div>'
    return f'<html><head><style>{BAND_CSS}</style></head><body><div class="band">{left}{right}</div></body></html>'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--take", default=str(ROOT / "deck" / "demo-take"))
    ap.add_argument("--out", default=str(ROOT / "deck" / "apni-kalam-demo.mp4"))
    ap.add_argument("--plan", action="store_true", help="print the cut plan only")
    a = ap.parse_args()
    take = Path(a.take)
    work = take / "work"; work.mkdir(exist_ok=True)
    meta = json.loads((take / "take.json").read_text("utf-8"))
    v0 = meta["video_t0"]
    T = lambda ms: (ms - v0) / 1000.0
    marks = {m["name"]: T(m["t"]) for m in meta["marks"]}
    ev = meta["events"]
    tr = translator()

    # ---- what was said, when (source timeline)
    speech, subs = [], []
    student_text = {f"/__e2e__/{k}.wav": v.replace("...", ",") for k, v in meta["student_lines"].items()}
    help_cut = []
    for e in ev:
        if e["type"] == "app_play" and e.get("dur"):
            s0 = T(e["t"]); s1 = s0 + e["dur"] / 1000
            speech.append((s0, s1))
            if e.get("text"):
                en, keys = tr(e["text"])
                subs.append((s0, s1, "kalam", e["text"], en))
                if "help" in keys and s1 - s0 > 4:
                    help_cut.append((s0 + 3.0, s1))
        if e["type"] == "student_say_start":
            s0 = T(e["t"]); s1 = s0 + e["dur"] / 1000
            speech.append((s0, s1))
            hi = student_text.get(e["url"], "")
            subs.append((s0, s1, "student", hi, gloss(hi) if gloss(hi) != hi else ""))
    speech.sort(); subs.sort()

    # ---- the cut list: keep everything from the first mark to the end, tighten silences
    start, end = marks["teacher"] - 0.2, marks["end"] + 1.2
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
    for h0, h1 in help_cut:
        remove(h0, h1)
    # A line Kalam did not catch and asked again: keep only the second try (the video has no time
    # for it; the answer book still has both clips).
    says = sorted(T(e["t"]) for e in ev if e["type"] == "student_say_start")
    for m in meta["marks"]:
        if m["name"].endswith("_again"):
            tm = T(m["t"])
            before = [x for x in says if x < tm]; after = [x for x in says if x > tm]
            if before and after:
                remove(before[-1] - 0.3, after[0] - 0.3)
    # Kalam's long announcements: the first 4.5 s, then on (the band still shows the whole line).
    # Never her read-backs, the questions or her answer read back to her.
    keep_full = ("readback", "question", "read", "time_left", "join_digit", "join_found", "confirm_finish", "saved_hint")
    hints = 0
    for s0, s1, who, hi, en in subs:
        if who != "kalam":
            continue
        _, keys = tr(hi)
        if "read_answer" in keys and s1 - s0 > 7.0:      # her whole answer: the first line makes the point
            remove(s0 + 6.0, s1 - 0.15); continue
        if keys and keys[0] == "saved_hint":
            hints += 1
            if hints > 1:                                 # the second time, "likh liya" is enough
                remove(s0 + 1.3, s1 - 0.15)
            continue
        if s1 - s0 > 6.0 and not any(k.startswith(keep_full) for k in keys):
            remove(s0 + 4.5, s1 - 0.15)
    busy = sorted((max(start, s0 - 0.25), min(end, s1 + 0.35)) for s0, s1 in speech)
    t = start
    for s0, s1 in busy + [(end, end)]:
        if s0 - t > 1.0 and not is_prot((t + s0) / 2):
            remove(t + 0.25, s0 - 0.25)
        t = max(t, s1)
    keep = [k for k in keep if k[1] - k[0] > 0.05]
    def speed_of(k0, k1):
        if k1 <= marks["home"] + 1.5: return 1.3          # the teacher's clicks
        if k0 >= marks["sheet"] - 0.5: return 1.0         # the answer book, her own voice
        return 1.15
    segs = [(k0, k1, speed_of(k0, k1)) for k0, k1 in keep]

    def out_time(src):
        acc = 0.0
        for k0, k1, sp in segs:
            if src < k0: return acc
            if src <= k1: return acc + (src - k0) / sp
            acc += (k1 - k0) / sp
        return acc
    total = out_time(end)
    print(f"source {end - start:.1f} s -> main {total:.1f} s in {len(segs)} pieces")
    for m in meta["marks"]:
        print(f"   {out_time(marks[m['name']]):6.1f}  {m['name']}")
    if a.plan:
        return

    # ---- main: the app, cut and tightened, with the code punch-in
    zoom = (marks["say_code"] - 0.3, marks["exam_open"] + 0.6)
    a_off = (meta["audio_t0"] - v0) / 1000.0
    parts, n = [], len(segs)
    fc = [f"[0:v]fps={FPS},split={n}" + "".join(f"[v{i}]" for i in range(n)),
          f"[1:a]aresample=48000,adelay={int(a_off * 1000)}|{int(a_off * 1000)},apad,asplit={n}" + "".join(f"[a{i}]" for i in range(n))]
    for i, (k0, k1, sp) in enumerate(segs):
        z = ",crop=1440:720:0:20,scale=1920:960" if (k0 < zoom[1] and k1 > zoom[0] and k0 >= marks["code_screen"]) else ""
        fc.append(f"[v{i}]trim={k0:.3f}:{k1:.3f},setpts=(PTS-STARTPTS)/{sp}{z}[vv{i}]")
        tempo = f",atempo={sp}" if sp != 1.0 else ""
        d = (k1 - k0) / sp
        fades = f",afade=t=in:d=0.03,afade=t=out:st={max(0, d - 0.04):.3f}:d=0.04" if d > 0.2 else ""
        fc.append(f"[a{i}]atrim={k0:.3f}:{k1:.3f},asetpts=PTS-STARTPTS{tempo}{fades}[aa{i}]")
        parts.append(f"[vv{i}][aa{i}]")
    fc.append("".join(parts) + f"concat=n={n}:v=1:a=1[mv][ma]")
    main_mp4 = work / "main.mp4"
    ff("-i", str(take / "video.webm"), "-i", str(take / "audio.webm"), "-filter_complex", ";".join(fc),
       "-map", "[mv]", "-map", "[ma]", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(main_mp4))

    # ---- the band: chapter + subtitles, on the output timeline
    chap_at = sorted((out_time(marks[m]), (num, title, desc)) for m, num, title, desc in CHAPTERS if m in marks)
    osubs = [(out_time(s0), out_time(s1), who, hi, en) for s0, s1, who, hi, en in subs if s1 > start and s0 < end]
    cuts = sorted({0.0, total} | {c for c, _ in chap_at} | {x for s in osubs for x in (s[0], s[1] + 0.25)})
    cuts = [c for c in cuts if 0 <= c <= total]
    states = []
    for i in range(len(cuts) - 1):
        c0, c1 = cuts[i], cuts[i + 1]
        if c1 - c0 < 0.04: continue
        mid = (c0 + c1) / 2
        ch = [x for c, x in chap_at if c <= mid + 1e-6]
        ch = ch[-1] if ch else chap_at[0][1]
        sub = next(((w, h_, e) for s0, s1, w, h_, e in reversed(osubs) if s0 <= mid <= s1 + 0.25), None)
        states.append((c1 - c0, band_html(ch, sub)))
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
        b.close()
    with open(work / "band.txt", "w", encoding="utf-8") as f:
        for png, dur in lst:
            f.write(f"file '{png.as_posix()}'\nduration {dur:.3f}\n")
        f.write(f"file '{lst[-1][0].as_posix()}'\n")
    band_mp4 = work / "band.mp4"
    ff("-f", "concat", "-safe", "0", "-i", str(work / "band.txt"), "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-crf", "14", "-t", f"{total:.3f}", str(band_mp4))
    body = work / "body.mp4"
    ff("-i", str(main_mp4), "-i", str(band_mp4), "-filter_complex", "[0:v][1:v]vstack=inputs=2,format=yuv420p,fade=t=in:st=0:d=0.5[v]",
       "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-c:a", "copy", "-shortest", str(body))

    # ---- cards with music, then everything together
    def card(name, secs, out):
        mus = work / f"music-{name}.wav"; music(mus, secs)
        ff("-loop", "1", "-t", f"{secs}", "-i", str(work / f"card-{name}.png"), "-i", str(mus),
           "-vf", f"fps={FPS},format=yuv420p,fade=t=in:st=0:d=0.6,fade=t=out:st={secs - 0.6}:d=0.6",
           "-c:v", "libx264", "-crf", "16", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-shortest", str(out))
    card("title", 3.5, work / "c1.mp4"); card("problem", 6.0, work / "c2.mp4"); card("end", 7.0, work / "c3.mp4")
    out = Path(a.out)
    ff("-i", str(work / "c1.mp4"), "-i", str(work / "c2.mp4"), "-i", str(body), "-i", str(work / "c3.mp4"),
       "-filter_complex", "[0:v][0:a][1:v][1:a][2:v][2:a][3:v][3:a]concat=n=4:v=1:a=1[v][a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out))
    dur = float(subprocess.run([FF, "-i", str(out)], capture_output=True, text=True).stderr.split("Duration: ")[1].split(",")[0].split(":")[-1]) \
        + 60 * int(subprocess.run([FF, "-i", str(out)], capture_output=True, text=True).stderr.split("Duration: ")[1].split(":")[1])
    print(f"final: {out} ({dur:.1f} s, {out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
