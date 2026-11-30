// Apni Kalam: turn a pasted question paper into questions with marks (teacher.html).
// Pure functions, no DOM: unit tested in tests/paper.test.mjs.
//
//   parsePaper(text) -> {title, minutes, maxMarks, instructions, questions: [{text, marks}], warnings: []}
//
// A question starts at "1." "1)" "(1)" "Q1" "Q.1" "Que 2" "Question 3" "प्रश्न 4" "प्र. 5" (Latin
// or Devanagari digits), when its number follows on from the last one (or restarts at 1 for a
// new section), so a "2." inside a question's own text never splits it. Lines until the next
// start belong to that question (options (a) (b) (c) (d), sub-parts). Marks are taken only
// when they are clearly marks: in brackets "[5]" "(2 marks)" "(५ अंक)" or with the word
// "marks"/"अंक" ("5 marks", "अंक: 5"), at the end of the question; a question that merely ends
// in a number ("…का वर्गमूल 625") keeps it. Lines before the first question are the header:
// title, time ("Time: 3 hours", "समय: 2 घंटे 30 मिनट"), maximum marks ("Max. Marks: 80",
// "पूर्णांक: 80") and instructions. Section headings ("Section A", "खंड क") are skipped.
// No numbering at all: blank lines separate questions, or else every line is one.

const DEV_DIGITS = '०१२३४५६७८९';
export const toAsciiDigits = (s) => String(s).replace(/[०-९]/g, (d) => String(DEV_DIGITS.indexOf(d)));

const PREFIX = String.raw`(?:q(?:ue(?:s(?:tion)?)?)?|प्रश्न(?:\s*(?:सं(?:ख्या)?)\.?)?|प्र)`;
// prefix + number (any separator), or a bare number with . ) : or in brackets
const START_PREFIXED = new RegExp(String.raw`^\s*${PREFIX}\s*[.:\-]?\s*(?:no\.?\s*)?\(?(\d{1,3})\)?\s*[.):\-–]?\s*`, 'iu');
const START_BARE = /^\s*(?:\((\d{1,3})\)|(\d{1,3})\s*[.):]|(\d{1,3})\s*[-–]\s)(?!\d)\s*/u;
const SECTION = /^\s*(?:section|part|खंड|खण्ड|भाग)\s*[-–:]?\s*([a-z]|[क-ह]|[ivx]+|\d+)\s*[.:)\-–]?\s*$/iu;

// Marks at the very end: bracketed number (with or without the word), or the word with a number.
const MARKS_WORD = String.raw`(?:marks?|mks?|m|अंक|अंको|नंबर|number)`;
const MARKS_END = [
  new RegExp(String.raw`[\s\-–—:,]*[\[(（{]\s*(?:${MARKS_WORD}\s*[:\-]?\s*)?(\d{1,3})\s*(?:${MARKS_WORD})?\s*[\])）}]\s*[.।]?\s*$`, 'iu'),
  new RegExp(String.raw`[\s\-–—:,]+(\d{1,3})\s*${MARKS_WORD}\s*[.।]?\s*$`, 'iu'),
  new RegExp(String.raw`[\s\-–—:,]+${MARKS_WORD}\s*[:\-]?\s*(\d{1,3})\s*[.।]?\s*$`, 'iu'),
];
const MAX_MARKS_PER_QUESTION = 100;

// Anywhere in a header line ("Time: 3 hours     Max. Marks: 80" is one line in most papers).
const TIME_ANY = /(?<![a-z])(?:time(?:\s*allowed)?|duration|समय|अवधि)\s*[:\-–]?\s*(.*?)(?=\s{2,}|\bmax|\btotal|\bfull|पूर्णांक|अधिकतम|कुल|$)/iu;
const MAX_ANY = /(?:max(?:imum)?\.?\s*marks?|total\s*marks?|full\s*marks?|पूर्णांक|अधिकतम\s*अंक|कुल\s*अंक)\s*[:\-–]?\s*(\d{1,4})/iu;
const INSTRUCTIONS = /instruction|निर्देश/iu;

/** "3 hours", "2 hrs 30 min", "90 minutes", "2 घंटे 30 मिनट", "डेढ़ घंटा" -> minutes, or null. */
export function parseDuration(s) {
  const t = toAsciiDigits(s).toLowerCase();
  if (/डेढ़|डेढ/.test(t)) return 90;
  if (/ढाई/.test(t)) return 150;
  const h = t.match(/(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h\b|घंटे|घंटा|घण्टे|घण्टा)/u);
  const m = t.match(/(\d+)\s*(?:minutes?|mins?|m\b|मिनट)/u);
  if (!h && !m) return null;
  const total = Math.round((h ? parseFloat(h[1]) * 60 : 0) + (m ? parseInt(m[1], 10) : 0));
  return total >= 1 && total <= 600 ? total : null;
}

/** Split marks off the end of one question's text. -> {text, marks|null} */
export function splitMarks(text) {
  const t = String(text).trim();
  const ascii = toAsciiDigits(t);
  for (const re of MARKS_END) {
    const m = ascii.match(re);
    if (m) {
      const n = parseInt(m[1], 10);
      const rest = t.slice(0, m.index).trim();
      if (n >= 0 && n <= MAX_MARKS_PER_QUESTION && rest) return { text: rest, marks: n };
    }
  }
  return { text: t, marks: null };
}

function startOf(line) {
  const ascii = toAsciiDigits(line);
  let m = ascii.match(START_PREFIXED);
  if (m && m[1]) return { n: parseInt(m[1], 10), rest: line.slice(m[0].length) };
  m = ascii.match(START_BARE);
  if (m) {
    const n = parseInt(m[1] || m[2] || m[3], 10);
    return { n, rest: line.slice(m[0].length) };
  }
  return null;
}

function finishQuestion(lines) {
  const text = lines.map((l) => l.replace(/[ \t]+/g, ' ').trim()).filter(Boolean).join('\n');
  if (!text) return null;
  const whole = splitMarks(text);
  if (whole.marks != null || !text.includes('\n')) return whole;
  // Marks on the question's own line, its parts below ("निम्नलिखित के उत्तर दीजिए: (3 अंक)" then (i), (ii)).
  const [first, ...rest] = text.split('\n');
  const head = splitMarks(first);
  return head.marks != null ? { text: [head.text, ...rest].join('\n'), marks: head.marks } : whole;
}

function scan(lines, instructionRule) {
  const header = [];
  const questions = [];
  let cur = null;
  let last = 0;
  let restartOk = true;        // numbering may (re)start at 1: at the top, or after a section heading
  let inInstructions = false;  // numbered lines under "General Instructions" are not questions
  for (const line of lines) {
    if (SECTION.test(line)) { if (cur) cur.push(''); restartOk = true; inInstructions = false; continue; }
    if (!cur && instructionRule && INSTRUCTIONS.test(line)) { inInstructions = true; header.push(line); continue; }
    const s = startOf(line);
    const prefixed = s && START_PREFIXED.test(toAsciiDigits(line));
    if (prefixed) inInstructions = false;
    if (s && s.rest.trim() && !inInstructions && (s.n === last + 1 || (restartOk && s.n === 1) || last === 0)) {
      if (cur) { const q = finishQuestion(cur); if (q) questions.push(q); }
      cur = [s.rest];
      last = s.n;
      restartOk = false;
      continue;
    }
    if (cur) cur.push(line);
    else header.push(line);
  }
  if (cur) { const q = finishQuestion(cur); if (q) questions.push(q); }
  return { header, questions };
}

/** Parse a pasted paper. Never throws; an empty paste gives no questions. */
export function parsePaper(input) {
  const raw = String(input ?? '').replace(/\r\n?/g, '\n').replace(/ /g, ' ');
  const lines = raw.split('\n');
  let { header, questions } = scan(lines, true);
  if (!questions.length) ({ header, questions } = scan(lines, false));

  // No numbering found: blank lines separate questions, or every line is one question.
  let headerLines = header;
  if (!questions.length) {
    headerLines = [];
    const blocks = raw.split(/\n\s*\n/).map((b) => b.trim()).filter(Boolean);
    const parts = blocks.length > 1 ? blocks : raw.split('\n').map((l) => l.trim()).filter(Boolean);
    for (const p of parts) {
      if (SECTION.test(p)) continue;
      const q = splitMarks(p.replace(/[ \t]+/g, ' '));
      if (q.text) questions.push(q);
    }
  }

  // Header: title, time, maximum marks; the rest are instructions.
  let title = '';
  let minutes = null;
  let maxMarks = null;
  const instructions = [];
  for (const l of headerLines.map((x) => x.trim()).filter(Boolean)) {
    const tm = toAsciiDigits(l).match(TIME_ANY);
    const dur = tm ? parseDuration(tm[1]) : null;
    const mx = toAsciiDigits(l).match(MAX_ANY);
    if (dur != null) minutes = dur;
    if (mx) maxMarks = parseInt(mx[1], 10);
    if (dur != null || mx) continue;
    if (!title && !INSTRUCTIONS.test(l)) title = l.replace(/\s+/g, ' ').slice(0, 200);
    else instructions.push(l);
  }

  const warnings = [];
  const withMarks = questions.filter((q) => q.marks != null);
  const total = withMarks.reduce((a, q) => a + q.marks, 0);
  if (questions.length && withMarks.length && withMarks.length < questions.length) {
    warnings.push({ code: 'some_without_marks', count: questions.length - withMarks.length });
  }
  if (maxMarks != null && withMarks.length && total !== maxMarks) {
    warnings.push({ code: 'total_differs', total, maxMarks });
  }
  return { title, minutes, maxMarks, instructions: instructions.join('\n'), questions, warnings };
}

/** Total of the marks that are set, or null when none are. */
export function totalMarks(marks) {
  const known = (marks || []).filter((m) => Number.isFinite(m));
  return known.length ? known.reduce((a, b) => a + b, 0) : null;
}

/** A question whose text ends in a bare number ("… अर्थ है? 1", Word's right-hand marks column)
 *  may have lost its marks into the text, or the number may belong to the question ("… का
 *  वर्गमूल 25"). Only the teacher can tell, so this only finds the case:
 *  -> {text (without the number), n} or null. Numbers above 100 are never one question's marks. */
export function trailingNumber(text) {
  const t = String(text ?? '').trim();
  const ascii = toAsciiDigits(t);
  const m = ascii.match(/[\s?।.:,;)\]](\d{1,3})$/u);
  if (!m) return null;
  const n = parseInt(m[1], 10);
  const rest = t.slice(0, ascii.length - m[1].length).trim();
  if (n > MAX_MARKS_PER_QUESTION || !/\p{L}/u.test(rest)) return null;
  return { text: rest, n };
}
