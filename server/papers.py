"""Question papers: the sample papers shipped in web/papers/ plus the papers teachers make.

A paper, as the API gives it (docs/CONTRACT.md):
    {id, title, lang: "hi"|"en", questions: [text, ...], marks: [int|null, ...] (same length),
     total_marks: int|null (sum of the rows), max_marks: int|null (what the paper states, 0-1000),
     minutes: int|null, instructions: str, keywords: [str, ...] (the subject's key words, a hint for
     the ear), source: "sample"|"teacher",
     code: "472913" (the 6-digit exam code students say to open this paper), updated: ms since epoch}
`questions` stays a list of plain strings, so every older paper, session and printout reads
unchanged; marks run alongside it. Teacher papers live in DATA_DIR/papers/<id>.json (the Docker
volume), written atomically; sample papers cannot be changed or deleted through the API.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import time
from pathlib import Path

log = logging.getLogger("kalam.papers")

MAX_QUESTIONS = 200
MAX_QUESTION_CHARS = 3000
MAX_TITLE_CHARS = 200
MAX_INSTRUCTIONS_CHARS = 3000
MAX_MARKS = 1000
MAX_KEYWORDS = 60
MAX_KEYWORD_CHARS = 40
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
_CODE = re.compile(r"^[1-9][0-9]{5}$")      # 6 digits, never a leading zero (easier to say)
# The digits a NEW exam code may use: no 6 and no 8. Said alone, "छह" was heard as "चार" and "आठ"
# as "एक" (8 of 18 test clips). Without them, 192 test clips (eval/digit_lab): wrong digits 17 -> 3.
# server/asr.py CODE_DIGITS must match: the ear only listens for these.
CODE_DIGITS = "01234579"


def norm_code(code) -> str | None:
    """'482 913', '482-913', '४८२९१३' -> '482913'; anything that is not a 6-digit code -> None."""
    digits = "".join(str(int(c)) for c in str(code or "") if c.isdigit())
    return digits if _CODE.match(digits) else None


def sayable(code) -> bool:
    """True when every digit of the code is one Kalam listens for (CODE_DIGITS)."""
    c = norm_code(code)
    return bool(c) and all(d in CODE_DIGITS for d in c)


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, path)


class PaperError(ValueError):
    """Bad paper data; the message is a short code for the API ("no_questions", ...)."""


def _marks(v) -> int | None:
    if v is None or v == "":
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise PaperError("bad_marks") from None
    if n != n or n < 0 or n > MAX_MARKS or n != int(n):
        raise PaperError("bad_marks")
    return int(n)


MATH_TITLE = re.compile(r"गणित|बीजगणित|ज्यामिति|\bmaths?\b|mathematics|algebra|geometry", re.I)


def is_math(p: dict) -> bool:
    """A maths paper: the teacher ticked it, or the title says so."""
    if isinstance(p.get("math"), bool):
        return p["math"]
    return bool(MATH_TITLE.search(str(p.get("title") or "")))


def clean_keywords(v) -> list[str]:
    """The paper's key words ("भाप, आलिंद, निलय" or a list): the ear hears them as a hint, so subject
    words it would otherwise mishear ("भाप" as "भाव") come out right. Unique, in order, 60 at most."""
    parts = v if isinstance(v, list) else re.split(r"[,،;\n।]+", str(v or ""))
    out = []
    for w in parts:
        w = " ".join(str(w or "").split())[:MAX_KEYWORD_CHARS]
        if w and w not in out:
            out.append(w)
    return out[:MAX_KEYWORDS]


def clean(raw: dict) -> dict:
    """Validate and normalise a paper from the teacher page. Raises PaperError."""
    if not isinstance(raw, dict):
        raise PaperError("bad_paper")
    title = " ".join(str(raw.get("title") or "").split())[:MAX_TITLE_CHARS]
    if not title:
        raise PaperError("no_title")
    lang = raw.get("lang", "hi")
    if lang not in ("hi", "en"):
        raise PaperError("bad_lang")
    qs = raw.get("questions")
    if not isinstance(qs, list):
        raise PaperError("no_questions")
    questions, marks = [], []
    side = raw.get("marks") if isinstance(raw.get("marks"), list) else None
    for i, q in enumerate(qs):
        text = q.get("text") if isinstance(q, dict) else q
        text = str(text or "").strip()
        if not text:
            continue                      # an empty row in the editor is not a question
        if len(text) > MAX_QUESTION_CHARS:
            raise PaperError("question_too_long")
        m = q.get("marks") if isinstance(q, dict) else (side[i] if side and i < len(side) else None)
        questions.append(text)
        marks.append(_marks(m))
    if not questions:
        raise PaperError("no_questions")
    if len(questions) > MAX_QUESTIONS:
        raise PaperError("too_many_questions")
    minutes = raw.get("minutes")
    if minutes in (None, ""):
        minutes = None
    else:
        try:
            minutes = int(minutes)
        except (TypeError, ValueError):
            raise PaperError("bad_minutes") from None
        if not 1 <= minutes <= 600:
            raise PaperError("bad_minutes")
    instructions = str(raw.get("instructions") or "").strip()[:MAX_INSTRUCTIONS_CHARS]
    keywords = clean_keywords(raw.get("keywords"))
    # The maximum marks the paper itself states ("Max. Marks: 40"), optional, kept as its own number.
    # The rows may add up to less (marks not typed in yet) but never to more: no question above the
    # whole paper, and no total above it (a tester saved 300 + 100 marks on a 100-mark paper).
    mx = raw.get("max_marks", raw.get("maxMarks"))
    try:
        max_marks = _marks(mx)
    except PaperError:
        raise PaperError("bad_max_marks") from None
    if max_marks is not None:
        if any(m is not None and m > max_marks for m in marks):
            raise PaperError("question_over_max")
        if sum(m for m in marks if m is not None) > max_marks:
            raise PaperError("marks_over_max")
    return {"title": title, "lang": lang, "questions": questions, "marks": marks,
            "minutes": minutes, "instructions": instructions, "max_marks": max_marks, "keywords": keywords,
            "math": is_math({"title": title, "math": raw.get("math") if isinstance(raw.get("math"), bool) else None})}


def _view(p: dict, pid: str, source: str, updated: int | None = None) -> dict:
    qs = p.get("questions") or []
    texts = [q if isinstance(q, str) else str(q.get("text", "")) if isinstance(q, dict) else str(q) for q in qs]
    side = p.get("marks") if isinstance(p.get("marks"), list) else []
    marks = []
    for i, q in enumerate(qs):
        m = q.get("marks") if isinstance(q, dict) else (side[i] if i < len(side) else None)
        try:
            marks.append(_marks(m))
        except PaperError:
            marks.append(None)
    known = [m for m in marks if m is not None]
    try:
        max_marks = _marks(p.get("max_marks"))
    except PaperError:
        max_marks = None
    return {"id": pid, "title": str(p.get("title") or pid), "lang": p.get("lang", "hi"),
            "questions": texts, "marks": marks, "total_marks": sum(known) if known else None,
            "max_marks": max_marks,
            "minutes": p.get("minutes") if isinstance(p.get("minutes"), int) else None,
            "instructions": str(p.get("instructions") or ""), "keywords": clean_keywords(p.get("keywords")),
            "source": source,
            "code": norm_code(p.get("code")), "math": is_math(p), "updated": updated}


def _slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40]
    return s if re.search(r"[a-z]", s) else "paper"      # a Hindi title: "t-paper-1a2b3c"


class Papers:
    def __init__(self, sample_dir: Path, data_dir: Path):
        self.sample_dir = Path(sample_dir)
        self.dir = Path(data_dir) / "papers"

    # ---- reading
    def samples(self) -> list[dict]:
        out = []
        for f in sorted(self.sample_dir.glob("*.json")):
            try:
                p = json.loads(f.read_text("utf-8"))
                out.append(_view(p, str(p.get("id") or f.stem), "sample"))
            except (OSError, ValueError, AttributeError) as exc:
                log.warning("Skipping paper %s: %s", f.name, exc)
        return out

    def teacher(self) -> list[dict]:
        out = []
        if not self.dir.is_dir():
            return out
        files = []
        for f in self.dir.glob("*.json"):
            try:
                p = json.loads(f.read_text("utf-8"))
            except (OSError, ValueError) as exc:
                log.warning("Skipping teacher paper %s: %s", f.name, exc)
                continue
            if isinstance(p, dict):
                files.append((f, p))
        taken = {norm_code(p.get("code")) for _, p in files} | {p.get("code") for p in self.samples()}
        for f, p in files:
            if not sayable(p.get("code")):     # saved before exam codes, or with a 6 or 8: a new code, once
                p["code"] = self._new_code(taken)
                taken.add(p["code"])
                try:
                    _write_json(f, p)
                except OSError as exc:
                    log.warning("Could not store the exam code of %s: %s", f.name, exc)
            try:
                out.append(_view(p, f.stem, "teacher", int(p.get("updated") or f.stat().st_mtime * 1000)))
            except (OSError, ValueError, AttributeError) as exc:
                log.warning("Skipping teacher paper %s: %s", f.name, exc)
        out.sort(key=lambda p: -(p["updated"] or 0))     # newest first
        return out

    def all(self) -> list[dict]:
        """Teacher papers first (newest first), then the samples."""
        return self.teacher() + self.samples()

    def get(self, pid: str) -> dict | None:
        return next((p for p in self.all() if p["id"] == pid), None)

    def by_code(self, code) -> dict | None:
        """The paper a student opens by saying its 6-digit exam code (one code for the whole room)."""
        c = norm_code(code)
        return next((p for p in self.all() if p.get("code") == c), None) if c else None

    def _taken_codes(self) -> set:
        taken = {p.get("code") for p in self.samples()}
        if self.dir.is_dir():
            for f in self.dir.glob("*.json"):
                try:
                    taken.add(norm_code(json.loads(f.read_text("utf-8")).get("code")))
                except (OSError, ValueError, AttributeError):
                    pass
        return taken

    def _new_code(self, taken: set | None = None) -> str:
        taken = self._taken_codes() if taken is None else taken
        while True:
            code = secrets.choice(CODE_DIGITS[1:]) + "".join(secrets.choice(CODE_DIGITS) for _ in range(5))
            if code not in taken:
                return code

    # ---- writing (teacher papers only)
    def _path(self, pid: str) -> Path:
        if not _ID.match(pid or ""):
            raise PaperError("bad_id")
        return self.dir / f"{pid}.json"

    def _write(self, pid: str, paper: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        _write_json(self._path(pid), {**paper, "id": pid, "updated": int(time.time() * 1000)})

    def create(self, raw: dict) -> str:
        paper = clean(raw)
        taken = {p["id"] for p in self.all()}
        while True:
            pid = f"t-{_slug(paper['title'])}-{secrets.token_hex(3)}"
            if pid not in taken:
                break
        self._write(pid, {**paper, "code": self._new_code()})
        return pid

    def update(self, pid: str, raw: dict) -> None:
        path = self._path(pid)
        if not path.exists():
            raise KeyError(pid)
        try:     # the exam code stays the same through edits: the room may already have it
            code = norm_code(json.loads(path.read_text("utf-8")).get("code"))
        except (OSError, ValueError, AttributeError):
            code = None
        if not sayable(code):
            code = None
        self._write(pid, {**clean(raw), "code": code or self._new_code()})

    def delete(self, pid: str) -> None:
        path = self._path(pid)
        if not path.exists():
            raise KeyError(pid)
        path.unlink()
