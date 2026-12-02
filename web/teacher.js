// Apni Kalam: the teacher's question-paper page (teacher.html).
// Paste a whole paper (web/paper.js splits it) or type questions one by one, set marks,
// hear each question exactly as the student will, and save it: it appears in the exam's
// paper list (server: POST/PUT/DELETE /api/papers, server/papers.py). Without a server
// (the static online demo) papers are kept in this browser instead.
import { parsePaper, totalMarks, trailingNumber } from './paper.js';
import { t } from './lang.js';

const $ = (id) => document.getElementById(id);
const LOCAL_KEY = 'kalam.teacherPapers';   // static demo: papers kept in this browser
const DEVANAGARI = /[ऀ-ॿ]/g;
const HAS_DEVANAGARI = /[ऀ-ॿ]/;
const LIST_SEARCH_FROM = 4;                // the search box shows once there are this many papers

let editingId = null;      // the teacher paper being edited (null: a new paper)
let editingLocal = false;  // it lives in this browser, not on the server
let dirty = false;
let savedAt = null;        // ms: when the paper in the editor was last saved
let papers = [];           // the list on the left (teacher papers: server + this browser)
let serverUp = true;
let showAll = false;       // phone: the list shows 2 papers until "Show all"
let pasteState = 'fresh';  // fresh (new paper: paste first) | split (just split) | existing (opened)

// one player for "Listen": a row, or the whole paper in order
const play = { token: 0, audio: null, done: null, all: false };

const ERRORS = {
  no_title: 'Give the paper a title.',
  no_questions: 'Add at least one question.',
  bad_marks: 'Marks must be whole numbers from 0 to 1000.',
  bad_max_marks: 'Max marks must be a whole number from 0 to 1000.',
  question_over_max: 'A question cannot have more marks than the whole paper.',
  marks_over_max: 'The questions add up to more than the paper’s max marks. Lower some marks, or raise Max marks.',
  bad_minutes: 'Time must be from 1 to 600 minutes.',
  too_many_questions: 'A paper can have at most 200 questions.',
  question_too_long: 'One question is longer than 3000 characters. Split it into two.',
  bad_lang: 'Choose Hindi or English.',
  too_large: 'This paper is too large to save.',
  not_teacher_paper: 'This paper was deleted. Save it as a new paper.',
};

// ---------------------------------------------------------------- small helpers
function say(id, text, tone = '') {
  const el = $(id);
  el.textContent = text;
  el.dataset.tone = tone;
}
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const ico = (name) => `<span class="ico i-${name}" aria-hidden="true"></span>`;
const langOf = (text, fallback = 'en') => (HAS_DEVANAGARI.test(text || '') ? 'hi' : fallback);
const intOrNull = (v) => { const s = String(v ?? '').trim(); return s === '' ? null : Number(s); };
const isWhole = (n, lo, hi) => Number.isInteger(n) && n >= lo && n <= hi;
function localPapers() {
  try { const v = JSON.parse(localStorage.getItem(LOCAL_KEY) || '[]'); return Array.isArray(v) ? v : []; } catch { return []; }
}
function setLocalPapers(list) {
  try { localStorage.setItem(LOCAL_KEY, JSON.stringify(list)); return true; } catch { return false; }
}
// Teacher PIN… (server/access.py): once set, papers can only be changed, and past exams only read,
// with it. 4 to 12 digits. Changing it needs the old one.
async function setTeacherPin() {
  const note = $('list-note');
  let st;
  try { st = await (await fetch('/api/teacher', { cache: 'no-store' })).json(); } catch { note.textContent = 'The teacher PIN needs the Apni Kalam server.'; return; }
  if (st.from_env) { note.textContent = 'The PIN is fixed on this laptop (KALAM_TEACHER_PIN) and cannot be changed here.'; return; }
  const old = st.pin_set ? (window.prompt('Current teacher PIN:') || '').trim() : '';
  if (st.pin_set && !old) return;
  const pin = (window.prompt(`${st.pin_set ? 'New' : 'Set a'} teacher PIN (4 to 12 digits). It protects papers and past exams on this laptop:`) || '').trim();
  if (!pin) return;
  if (!/^\d{4,12}$/.test(pin)) { note.textContent = 'The PIN must be 4 to 12 digits.'; return; }
  if ((window.prompt('Type the new PIN again:') || '').trim() !== pin) { note.textContent = 'The two PINs were not the same. Nothing changed.'; return; }
  const r = await fetch('/api/teacher/pin', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pin, old }) });
  const j = await r.json().catch(() => ({}));
  if (r.ok) { rememberPin(pin); note.textContent = 'Teacher PIN saved. Papers and past exams now need it.'; return; }
  note.textContent = { wrong_pin: 'The current PIN was wrong. Nothing changed.', locked: 'Too many wrong PINs: wait a minute.',
    bad_pin: 'The PIN must be 4 to 12 digits.' }[j.error] || `The PIN was not saved (${j.error || r.status}).`;
}

// The teacher PIN (server/access.py): asked when the server needs it, kept for this tab only.
function teacherPin() { try { return sessionStorage.getItem('kalam.pin') || ''; } catch { return ''; } }
function rememberPin(p) { try { if (p) sessionStorage.setItem('kalam.pin', p); else sessionStorage.removeItem('kalam.pin'); } catch { /* memory only */ } }

async function api(method, url, body, retry = true) {
  const headers = body ? { 'Content-Type': 'application/json' } : {};
  if (teacherPin()) headers['X-Kalam-Pin'] = teacherPin();
  const r = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined });
  if (r.status === 403 && retry) {        // a teacher PIN is set on this laptop: ask, then try once more
    const p = (window.prompt('Changing papers needs the teacher PIN.\nTeacher PIN:') || '').trim();
    if (p) { rememberPin(p); return api(method, url, body, false); }
  }
  let data = null;
  try { data = await r.json(); } catch { /* not JSON: a static host */ }
  if (!r.ok || !data || data.error) {
    const e = new Error(data?.error || `HTTP ${r.status}`);
    e.code = data?.error || (r.status === 404 || r.status === 405 ? 'no_server' : 'http');
    throw e;
  }
  return data;
}
function autogrow(ta) {
  if (getComputedStyle(ta).fieldSizing === 'content') return;   // the browser sizes it
  ta.style.height = 'auto';
  ta.style.height = `${Math.min(ta.scrollHeight + 2, 600)}px`;
}
function clock(ms) {
  return new Date(ms).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
}
function edited(ms) {
  if (!ms) return '';
  const d = new Date(ms);
  const now = new Date();
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((day(now) - day(d)) / 86400000);
  if (days === 0) return `edited ${clock(ms)}`;
  if (days === 1) return 'edited yesterday';
  const opts = { day: 'numeric', month: 'short' };
  if (d.getFullYear() !== now.getFullYear()) opts.year = 'numeric';
  return `edited ${d.toLocaleDateString('en-GB', opts)}`;
}

// ---------------------------------------------------------------- save state (the bar)
function markDirty() {
  dirty = true;
  say('save-msg', 'Not saved yet');
  setButtons();
}
function markSaved(ms = Date.now()) {
  dirty = false;
  savedAt = ms;
  const where = editingLocal ? 'in this browser only' : 'ready for exams';   // short: the bar has two lines for it
  const el = $('save-msg');
  const when = edited(ms).replace(/^edited /, '');
  el.innerHTML = `${ico('check')}Saved ${esc(when)} · ${where}`;
  el.dataset.tone = 'ok';
  el.title = el.textContent;
  setButtons();
}
// One primary action at a time: Save while there are changes, Start once it is saved.
function setButtons() {
  const saved = !!editingId;
  const save = $('save-btn');
  const start = $('start-link');
  save.className = dirty || !saved ? 'btn btn-primary' : 'btn secondary-on-phone';
  save.innerHTML = `${saved ? 'Save' : 'Save paper'} <span class="kbd-hint">Ctrl+S</span>`;
  start.hidden = !saved;
  start.className = saved && !dirty ? 'btn btn-primary' : 'btn secondary-on-phone';
  if (saved) start.href = `./?paper=${encodeURIComponent(editingId)}`;
  $('ed-delete').hidden = !saved;
}

// ---------------------------------------------------------------- question rows
function rows() { return [...$('q-list').children]; }

function addRow(q = { text: '', marks: null }, { focus = false, after = null } = {}) {
  const li = $('q-row').content.firstElementChild.cloneNode(true);
  const ta = li.querySelector('.q-text');
  const mk = li.querySelector('.q-marks');
  ta.value = q.text || '';
  mk.value = Number.isInteger(q.marks) ? String(q.marks) : '';
  ta.lang = $('plang').value === 'en' ? 'en' : 'hi';
  ta.addEventListener('input', () => { autogrow(ta); markDirty(); renumber(); });
  mk.addEventListener('input', () => { markDirty(); renumber(); });
  mk.addEventListener('change', () => capMarks(li));
  // a mouse wheel over a focused number box must not change the marks
  mk.addEventListener('wheel', () => { if (document.activeElement === mk) mk.blur(); }, { passive: true });
  li.querySelector('.listen').addEventListener('click', () => listen(li));
  li.querySelector('.up').addEventListener('click', () => move(li, -1));
  li.querySelector('.down').addEventListener('click', () => move(li, 1));
  li.querySelector('.del').addEventListener('click', () => remove(li));
  // Enter in the marks box adds the next question (fast typing of a paper)
  mk.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); addRow(undefined, { focus: true, after: li }); markDirty(); }
  });
  // Alt + Up / Down moves the question, focus stays where it was
  li.addEventListener('keydown', (e) => {
    if (!e.altKey || (e.key !== 'ArrowUp' && e.key !== 'ArrowDown')) return;
    e.preventDefault();
    move(li, e.key === 'ArrowUp' ? -1 : 1, document.activeElement);
  });
  if (after) after.after(li); else $('q-list').append(li);
  renumber();
  requestAnimationFrame(() => autogrow(ta));
  if (focus) ta.focus();
  return li;
}

// A row's marks can use only what the paper's maximum has left after the other rows: a bigger
// number is brought down to that when the teacher leaves the box, and she is told why.
function capMarks(li) {
  const max = intOrNull($('pmax').value);
  const mk = li.querySelector('.q-marks');
  const v = intOrNull(mk.value);
  if (max == null || v == null) return;
  const others = rows().filter((r) => r !== li).reduce((s, r) => s + (intOrNull(r.querySelector('.q-marks').value) ?? 0), 0);
  const room = Math.max(0, max - others);
  if (v <= room) return;
  mk.value = String(room);
  markDirty();
  renumber();
  const n = rows().indexOf(li) + 1;      // after markDirty, which writes "Not saved yet"
  say('save-msg', `Question ${n}: at most ${room} ${room === 1 ? 'mark' : 'marks'}. The paper has ${max} in all${others ? `, and the other questions already use ${others}` : ''}.`, 'bad');
}

function move(li, dir, keepFocus = null) {
  const list = rows();
  const i = list.indexOf(li);
  const j = i + dir;
  if (j < 0 || j >= list.length) return;
  if (dir < 0) list[j].before(li); else list[j].after(li);
  markDirty();
  renumber();
  const btn = li.querySelector(dir < 0 ? '.up' : '.down');
  (keepFocus && li.contains(keepFocus) ? keepFocus : (btn.disabled ? li.querySelector('.q-text') : btn)).focus();
}

function remove(li) {
  const text = li.querySelector('.q-text').value.trim();
  const n = rows().indexOf(li) + 1;
  if (text && !confirm(`Delete question ${n}?\n\n${text.slice(0, 200)}`)) return;
  if (li.classList.contains('playing')) stopListening();
  const next = li.nextElementSibling || li.previousElementSibling;
  li.remove();
  markDirty();
  renumber();
  (next?.querySelector('.q-text') || $('add-btn')).focus();
}

// The graft: a row whose text ends with a bare number and has no marks gets an inline check.
function flagRow(li, n) {
  const ta = li.querySelector('.q-text');
  const mk = li.querySelector('.q-marks');
  const tn = mk.value.trim() === '' ? trailingNumber(ta.value) : null;
  const need = tn && li.dataset.keep !== ta.value.trim();
  let flag = li.querySelector('.q-flag');
  if (!need) { flag?.remove(); return false; }
  if (!flag || flag.dataset.n !== String(tn.n)) {
    flag?.remove();
    flag = document.createElement('div');
    flag.className = 'q-flag';
    flag.dataset.n = String(tn.n);
    flag.setAttribute('role', 'group');
    flag.innerHTML = `${ico('info')}<span class="f-q">Ends with “<b>${tn.n}</b>”. Is that the marks?</span>
      <button type="button" class="btn btn-sm use">Use ${tn.n} as marks</button>
      <button type="button" class="btn btn-sm btn-ghost keep">Keep it in the question</button>`;
    flag.querySelector('.use').addEventListener('click', () => {
      const cur = trailingNumber(ta.value);
      if (!cur) return;
      ta.value = cur.text;
      mk.value = String(cur.n);
      autogrow(ta);
      markDirty();
      renumber();
      mk.focus();
    });
    flag.querySelector('.keep').addEventListener('click', () => {
      li.dataset.keep = ta.value.trim();
      renumber();
      ta.focus();
    });
    li.append(flag);
  }
  flag.setAttribute('aria-label', `Question ${n}: check the number at the end`);
  return true;
}

function renumber() {
  const list = rows();
  let n = 0;
  list.forEach((li, i) => {
    const q = i + 1;
    li.querySelector('.q-num').textContent = `Q${q}`;
    li.querySelector('.q-text').setAttribute('aria-label', `Question ${q} text`);
    li.querySelector('.q-marks').setAttribute('aria-label', `Marks for question ${q}`);
    li.querySelector('.listen').setAttribute('aria-label', `${li.classList.contains('playing') ? 'Stop' : 'Listen to'} question ${q}`);
    li.querySelector('.up').disabled = i === 0;
    li.querySelector('.down').disabled = i === list.length - 1;
    li.querySelector('.up').setAttribute('aria-label', `Move question ${q} up`);
    li.querySelector('.down').setAttribute('aria-label', `Move question ${q} down`);
    li.querySelector('.del').setAttribute('aria-label', `Delete question ${q}`);
    if (flagRow(li, q)) n += 1;
  });
  $('q-list').dataset.count = String(list.length);
  refresh(n);
}

const MATH_TITLE = /गणित|बीजगणित|ज्यामिति|\bmaths?\b|mathematics|algebra|geometry/i;   // as server/papers.py
let mathTouched = false;

function collect() {
  return {
    title: $('title').value.trim(),
    lang: $('plang').value === 'en' ? 'en' : 'hi',
    minutes: intOrNull($('pminutes').value),
    max_marks: intOrNull($('pmax').value),
    instructions: $('instructions').value.trim(),
    keywords: $('keywords').value.split(/[,،;\n।]+/).map((w) => w.trim()).filter(Boolean),
    math: $('pmath').checked,
    questions: rows().map((li) => ({
      text: li.querySelector('.q-text').value.trim(),
      marks: intOrNull(li.querySelector('.q-marks').value),
    })).filter((q) => q.text),
  };
}

// ---------------------------------------------------------------- the paper check (chips, bar, details line)
function marksState(p) {
  const marks = p.questions.map((q) => (Number.isInteger(q.marks) ? q.marks : null));
  const total = totalMarks(marks);
  const without = marks.filter((m) => m == null).length;
  const max = Number.isInteger(p.max_marks) ? p.max_marks : null;
  let tone = '';
  if (max != null && p.questions.length) tone = (total ?? 0) === max ? 'ok' : (total ?? 0) > max ? 'bad' : 'warn';
  return { n: p.questions.length, total, without, max, tone };
}

function refresh(flagged = $('q-list').querySelectorAll('.q-flag').length) {
  const p = collect();
  const m = marksState(p);
  const total = m.total ?? 0;

  // chips under the title
  const chips = [];
  chips.push(`<span class="chip">${ico('doc')}${m.n ? plural(m.n, 'question', 'questions') : 'No questions yet'}</span>`);
  if (m.n) {
    if (m.max != null) {
      chips.push(m.tone === 'ok'
        ? `<span class="chip" data-tone="ok">${ico('check')}${total} / ${m.max} marks · matches the paper</span>`
        : `<span class="chip" data-tone="${m.tone}">${ico('warn')}${total} / ${m.max} marks · ${total < m.max ? `${m.max - total} short` : `${total - m.max} over: lower the marks to save`}</span>`);
    } else if (m.total != null) {
      chips.push(`<span class="chip">${ico('check')}${plural(total, 'mark', 'marks')} in all</span>`);
    }
    if (m.without && m.total != null) chips.push(`<span class="chip" data-tone="warn">${ico('warn')}${plural(m.without, 'question', 'questions')} without marks</span>`);
    else if (m.total == null) chips.push(`<span class="chip" data-tone="warn">${ico('warn')}No marks set yet</span>`);
    if (flagged) chips.push(`<button type="button" class="chip look" data-tone="warn">${ico('info')}${plural(flagged, 'row', 'rows')} to look at</button>`);
  }
  if (Number.isInteger(p.minutes)) chips.push(`<span class="chip">${ico('clock')}${p.minutes} min</span>`);
  $('health').innerHTML = chips.join('');
  followSplitMsg(m, flagged);
  $('health').querySelector('.look')?.addEventListener('click', () => {
    const f = $('q-list').querySelector('.q-flag');
    f?.closest('.q-row')?.scrollIntoView({ block: 'center', behavior: 'smooth' });
    f?.querySelector('.use')?.focus({ preventScroll: true });
  });

  // the save bar: marks against the paper's maximum
  let line;
  let pct = 0;
  if (!m.n) {
    line = '<span class="s-line"><b>0</b> questions <span class="s-sub">· paste or type the first one</span></span>';
  } else if (m.max != null) {
    pct = m.max > 0 ? Math.min(100, (total / m.max) * 100) : 100;
    const st = m.tone === 'ok'
      ? `<span class="ok">${ico('check')}<span class="long">match the paper</span></span>`
      : `<span class="${m.tone}">${total < m.max ? `${m.max - total} short` : `${total - m.max} over`}</span>`;
    line = `<span class="s-line"><b>${total} / ${m.max}</b> marks ${st}<span class="s-sub long">· ${plural(m.n, 'question', 'questions')}</span></span>`;
  } else {
    line = `<span class="s-line"><b>${total}</b> marks <span class="s-sub">· ${plural(m.n, 'question', 'questions')}<span class="long"> · no max marks set</span></span></span>`;
  }
  const meter = m.max != null && m.n
    ? `<span class="mmeter" data-tone="${m.tone}" aria-hidden="true"><i style="--pct:${pct.toFixed(1)}%"></i></span>` : '';
  $('summary').innerHTML = line + meter;
  $('summary').dataset.tone = m.tone;

  // the one-line "Paper details" summary
  const bits = [];
  if (!p.title) bits.push('<span class="need">No title yet</span>');
  bits.push(`<span>${Number.isInteger(p.minutes) ? `${p.minutes} min` : 'No time set'}</span>`);
  bits.push(`<span>${m.max != null ? `Max ${m.max} marks` : 'No max marks'}</span>`);
  bits.push(p.lang === 'en' ? '<span>English</span>' : '<span lang="hi">हिन्दी</span>');
  bits.push(`<span>${p.instructions ? 'Instructions set' : 'No instructions'}</span>`);
  $('details-sum').innerHTML = bits.join('');

  // the heading follows the title
  const h = $('editor-title');
  h.textContent = p.title || (editingId ? 'Untitled paper' : 'New paper');
  h.lang = langOf(p.title);

  const any = rows().some((li) => li.querySelector('.q-text').value.trim());
  $('listen-all-btn').disabled = !any && !play.all;

  // the exam code (the server gives every saved paper one): what the room says to open it
  const code = editingId ? papers.find((x) => x.id === editingId)?.code : null;
  $('code-card').hidden = !code;
  if (code) $('code-value').textContent = `${code.slice(0, 3)} ${code.slice(3)}`;
}

// ---------------------------------------------------------------- listen (as the student hears it)
function studentLine(li) {
  const p = collect();
  const all = rows().map((r) => r.querySelector('.q-text').value.trim());
  const i = rows().indexOf(li);
  const text = all[i];
  if (!text) return '';
  const n = all.slice(0, i + 1).filter(Boolean).length;
  const m = intOrNull(li.querySelector('.q-marks').value);
  const vars = { n, total: all.filter(Boolean).length, q: text };
  return Number.isInteger(m) && m >= 0
    ? t('question_marks', p.lang, { ...vars, marks: m, markWord: m === 1 ? 'mark' : 'marks' })
    : t('question', p.lang, vars);
}

function setPlaying(li, on) {
  li.classList.toggle('playing', on);
  const b = li.querySelector('.listen');
  b.innerHTML = on ? `${ico('stop')}<span class="lbl">Stop</span>` : `${ico('speaker')}<span class="lbl">Listen</span>`;
  b.setAttribute('aria-label', `${on ? 'Stop' : 'Listen to'} question ${rows().indexOf(li) + 1}`);
}
function setPlayingAll(on) {
  play.all = on;
  const b = $('listen-all-btn');
  b.innerHTML = on ? `${ico('stop')}<span class="lbl">Stop listening</span>` : `${ico('speaker')}<span class="lbl">Listen to whole paper</span>`;
  b.setAttribute('aria-pressed', on ? 'true' : 'false');
  if (!on) refresh();
}

function stopListening() {
  play.token += 1;
  if (play.audio) { play.audio.pause(); URL.revokeObjectURL(play.audio.src); play.audio = null; }
  try { globalThis.speechSynthesis?.cancel(); } catch { /* none */ }
  play.done?.();
  play.done = null;
  document.querySelectorAll('.q-row.playing').forEach((li) => setPlaying(li, false));
  if (play.all) setPlayingAll(false);
}

// Speak one row; resolves when it has finished (or was stopped). false: no voice at all.
async function speakRow(li, token) {
  const text = studentLine(li);
  if (!text) return true;
  setPlaying(li, true);
  const lang = $('plang').value === 'en' ? 'en' : 'hi';
  const finished = new Promise((res) => { play.done = res; });
  let ok = true;
  try {
    const r = await fetch('/api/tts', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, lang: 'auto' }) });
    if (!r.ok) throw new Error(`tts ${r.status}`);
    const url = URL.createObjectURL(await r.blob());
    if (token !== play.token) { URL.revokeObjectURL(url); return true; }   // stopped meanwhile
    play.audio = new Audio(url);
    play.audio.onended = () => play.done?.();
    play.audio.onerror = () => play.done?.();
    await play.audio.play();
    await finished;
  } catch {
    if (token !== play.token) return true;
    // no offline voice (static demo): the browser's own voice
    const ss = globalThis.speechSynthesis;
    if (!ss) ok = false;
    else {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = lang === 'en' ? 'en-IN' : 'hi-IN';
      u.onend = () => play.done?.();
      u.onerror = () => play.done?.();
      ss.speak(u);
      await finished;
    }
  }
  if (play.audio) { URL.revokeObjectURL(play.audio.src); play.audio = null; }
  if (token === play.token) setPlaying(li, false);
  return ok;
}

async function listen(li) {
  const wasPlaying = li.classList.contains('playing') && !play.all;
  stopListening();
  if (wasPlaying) return;            // a second press stops it
  if (!studentLine(li)) { say('save-msg', 'Write the question first, then press Listen.', 'warn'); return; }
  const token = play.token;
  if (!(await speakRow(li, token))) say('save-msg', 'No voice is available on this computer.', 'warn');
}

// The whole paper in order, as the student will hear it; the row being read is highlighted.
async function listenAll() {
  if (play.all) { stopListening(); return; }
  stopListening();
  const token = play.token;
  setPlayingAll(true);
  for (const li of rows()) {
    if (token !== play.token) return;
    if (!li.querySelector('.q-text').value.trim()) continue;
    li.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    if (!(await speakRow(li, token))) { say('save-msg', 'No voice is available on this computer.', 'warn'); break; }
  }
  if (token === play.token) setPlayingAll(false);
}

// ---------------------------------------------------------------- paste a whole paper
function guessLang(text) {
  const letters = (text.match(/\p{L}/gu) || []).length || 1;
  return (text.match(DEVANAGARI) || []).length / letters > 0.3 ? 'hi' : 'en';
}

function setPasteState(state, info = {}) {
  pasteState = state;
  const box = $('paste-box');
  const tEl = $('paste-t');
  const dEl = $('paste-d');
  const again = $('paste-again');
  if ('fresh' in box.dataset) delete box.dataset.fresh;
  if (state === 'fresh') {
    box.dataset.fresh = '';
    tEl.textContent = 'Paste the whole paper';
    dEl.textContent = 'From Word, a PDF or WhatsApp, any length. Numbering (1. Q1 प्रश्न 1) and marks ([2] (2 marks) 2 अंक) are found for you.';
    again.className = 'btn btn-sm btn-ghost again';
    again.textContent = 'or type questions one by one';
  } else {
    if (state === 'split') {
      tEl.textContent = `Pasted text · ${plural(info.n, 'question', 'questions')} found`;
      dEl.textContent = info.taken.length
        ? `${info.taken.length > 1 ? `${info.taken.slice(0, -1).join(', ')} and ${info.taken.at(-1)}` : info.taken[0]}`.replace(/^./, (c) => c.toUpperCase())
          + ` ${info.taken.length === 1 ? 'was' : 'were'} taken from the top of the paste.`
        : 'Nothing above the questions was used: fill in the paper details.';
    } else {
      tEl.textContent = 'Have a new version of this paper?';
      dEl.textContent = 'Paste it to replace the questions below. Title and details you set stay.';
    }
    again.className = 'btn btn-sm again';
    again.innerHTML = `Paste again ${ico('chev').replace('class="ico', 'class="chev ico')}`;
  }
}

function fromPaste(id, on) {
  const lab = document.querySelector(`label[for="${id}"] .from-paper`);
  if (lab) lab.hidden = !on;
}

// The split's "Please check" line follows the edits made after it, so it never shows a problem
// the teacher has already fixed (e.g. "add up to 21, the paper says 40" after the marks were corrected).
let splitFound = 0;   // questions the last split found; 0 = no split check on screen
function splitChecks(m, flagged) {
  const withMarks = m.n - m.without;
  const checks = [];
  if (m.max != null && withMarks && (m.total ?? 0) !== m.max) checks.push(`the marks add up to ${m.total ?? 0}, the paper says ${m.max}`);
  if (m.n && !withMarks) checks.push('no marks were written: add them in the list below');
  else if (m.without) checks.push(`${plural(m.without, 'question has', 'questions have')} no marks`);
  if (flagged) checks.push(`${plural(flagged, 'question ends', 'questions end')} with a bare number (is it the marks?)`);
  return checks;
}
function followSplitMsg(m, flagged) {
  const el = $('split-msg');
  if (!splitFound || el.classList.contains('sr-only')) return;
  const checks = splitChecks(m, flagged);
  const found = `Found ${plural(splitFound, 'question', 'questions')} in the paste.`;
  if (checks.length) say('split-msg', `${found} Please check: ${checks.join('; ')}.`, 'warn');
  else say('split-msg', `${found} Checked: ${m.max != null ? `the marks add up to ${m.total ?? 0}, as the paper says` : 'every question has marks'}.`, 'ok');
}

function splitPaste() {
  splitFound = 0;
  const raw = $('paste').value;
  const r = parsePaper(raw);
  if (!r.questions.length) {
    say('split-msg', 'No questions found. Paste the paper text first.', 'warn');
    $('split-msg').classList.remove('sr-only');
    $('paste').focus();
    return;
  }
  const filled = rows().filter((li) => li.querySelector('.q-text').value.trim()).length;
  if (filled && !confirm(`Replace the ${plural(filled, 'question', 'questions')} in the list with the ${r.questions.length} found in the pasted paper?`)) return;
  stopListening();
  $('q-list').innerHTML = '';
  // only empty fields are filled: what the teacher typed stays
  const taken = [];
  const fill = (id, value, label) => {
    if (value == null || value === '' || $(id).value.trim()) return;
    $(id).value = String(value);
    taken.push(label);
    fromPaste(id, true);
  };
  fill('title', r.title, 'title');
  if (!mathTouched) $('pmath').checked = MATH_TITLE.test($('title').value);   // a pasted "गणित" paper
  fill('pminutes', r.minutes, 'time');
  fill('pmax', r.maxMarks, 'maximum marks');
  fill('instructions', r.instructions, 'instructions');
  autogrow($('instructions'));
  if (!editingId) setLang(guessLang(raw));
  for (const q of r.questions) addRow(q);
  markDirty();

  setPasteState('split', { n: r.questions.length, taken });
  $('paste-box').open = false;
  $('details-box').open = !$('title').value.trim();

  // what the teacher must check stays on screen (it is not inside the closed paste box)
  const withMarks = r.questions.filter((q) => q.marks != null).length;
  const total = totalMarks(r.questions.map((q) => q.marks));
  const flagged = $('q-list').querySelectorAll('.q-flag').length;
  const checks = [];
  const max = intOrNull($('pmax').value);
  if (Number.isInteger(max) && withMarks && total !== max) checks.push(`the marks add up to ${total}, the paper says ${max}`);
  if (!withMarks) checks.push('no marks were written: add them in the list below');
  else if (withMarks < r.questions.length) checks.push(`${plural(r.questions.length - withMarks, 'question has', 'questions have')} no marks`);
  if (flagged) checks.push(`${plural(flagged, 'question ends', 'questions end')} with a bare number (is it the marks?)`);
  let msg = `Found ${plural(r.questions.length, 'question', 'questions')}`;
  msg += withMarks ? `, ${plural(total, 'mark', 'marks')} in all.` : '.';
  if (checks.length) msg += ` Please check: ${checks.join('; ')}.`;
  say('split-msg', msg, checks.length ? 'warn' : 'ok');
  $('split-msg').classList.toggle('sr-only', !checks.length);
  splitFound = checks.length ? r.questions.length : 0;

  $('q-list').querySelector('.q-text')?.focus({ preventScroll: true });
  document.querySelector('.ed-head').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function setLang(lang) {
  $('plang').value = lang;
  rows().forEach((li) => { li.querySelector('.q-text').lang = lang; });
  $('instructions').lang = lang;
  $('paste').lang = lang;
}

// ---------------------------------------------------------------- save, list, edit
function check(p) {
  if (!p.title) return { code: 'no_title', el: $('title') };
  if (!p.questions.length) return { code: 'no_questions', el: rows()[0]?.querySelector('.q-text') || $('add-btn') };
  if (p.minutes != null && !isWhole(p.minutes, 1, 600)) return { code: 'bad_minutes', el: $('pminutes') };
  if (p.max_marks != null && !isWhole(p.max_marks, 0, 1000)) return { code: 'bad_max_marks', el: $('pmax') };
  const bad = rows().findIndex((li) => {
    const m = intOrNull(li.querySelector('.q-marks').value);
    return li.querySelector('.q-text').value.trim() && m != null && !isWhole(m, 0, 1000);
  });
  if (bad >= 0) {
    return { code: 'bad_marks', el: rows()[bad].querySelector('.q-marks'),
      text: `Question ${bad + 1}: marks must be a whole number from 0 to 1000.` };
  }
  if (p.max_marks != null) {
    const max = p.max_marks;
    const big = rows().findIndex((li) => li.querySelector('.q-text').value.trim() && (intOrNull(li.querySelector('.q-marks').value) ?? 0) > max);
    if (big >= 0) {
      return { code: 'question_over_max', el: rows()[big].querySelector('.q-marks'),
        text: `Question ${big + 1} has more marks than the whole paper (${max}). Lower it, or raise Max marks.` };
    }
    const total = p.questions.reduce((s, q) => s + (Number.isInteger(q.marks) ? q.marks : 0), 0);
    if (total > max) {
      return { code: 'marks_over_max', el: $('pmax'),
        text: `The questions add up to ${total} marks, more than the paper’s ${max}. Lower some marks, or raise Max marks.` };
    }
  }
  if (p.questions.length > 200) return { code: 'too_many_questions' };
  if (p.questions.some((q) => q.text.length > 3000)) return { code: 'question_too_long' };
  return null;
}

async function save(e) {
  e?.preventDefault();
  stopListening();
  const p = collect();
  const bad = check(p);
  if (bad) {
    say('save-msg', bad.text || ERRORS[bad.code] || bad.code, 'bad');
    $('save-msg').title = $('save-msg').textContent;
    if (bad.el && $('details-box').contains(bad.el)) $('details-box').open = true;
    bad.el?.focus();
    return false;
  }
  $('save-btn').disabled = true;
  say('save-msg', 'Saving…');
  let ok = false;
  try {
    let id;
    if (editingLocal) throw Object.assign(new Error('local'), { code: 'no_server' });
    if (editingId) id = (await api('PUT', `/api/papers/${encodeURIComponent(editingId)}`, p)).id;
    else id = (await api('POST', '/api/papers', p)).id;
    editingId = id || editingId;
    editingLocal = false;
    markSaved();
    ok = true;
  } catch (err) {
    if (err.code === 'no_server' || err.code === 'http' || err instanceof TypeError) {
      // static demo: keep it in this browser
      const list = localPapers();
      const id = editingId && editingLocal ? editingId : `local-${Date.now().toString(36)}`;
      const marks = p.questions.map((q) => q.marks);
      const entry = { ...p, id, source: 'teacher', local: true, updated: Date.now(),
        questions: p.questions.map((q) => q.text), marks, total_marks: totalMarks(marks) };
      if (!setLocalPapers([entry, ...list.filter((x) => x.id !== id)])) {
        say('save-msg', 'Could not save: this browser does not allow storage.', 'bad');
      } else {
        editingId = id; editingLocal = true;
        markSaved(entry.updated);
        ok = true;
      }
    } else {
      say('save-msg', ERRORS[err.code] || `Could not save (${err.code}).`, 'bad');
      $('save-msg').title = $('save-msg').textContent;
    }
  } finally {
    $('save-btn').disabled = false;
    await refreshList().catch(() => {});
    refresh();      // after the list, so a new paper's exam code shows the moment it is saved
  }
  return ok;
}

// ---- the list on the left
async function refreshList() {
  let server = [];
  serverUp = true;
  try { server = (await api('GET', '/api/papers')).filter((p) => p.source === 'teacher'); } catch { serverUp = false; }
  const local = localPapers().map((p) => ({ ...p, local: true }));
  papers = [...server, ...local];
  renderList();
}

function paperHealth(p) {
  const marks = Array.isArray(p.marks) ? p.marks : [];
  const total = p.total_marks ?? totalMarks(marks);
  const max = Number.isInteger(p.max_marks) ? p.max_marks : null;
  const n = (p.questions || []).length;
  const without = n - marks.filter((m) => Number.isInteger(m)).length;
  if (max != null && total != null) {
    return total === max ? { tone: 'ok', icon: 'check', text: 'marks match' } : { tone: 'warn', icon: 'warn', text: `${total} of ${max}` };
  }
  if (total != null && without > 0) return { tone: 'warn', icon: 'warn', text: `${without} without marks` };
  return null;
}

function renderList() {
  const q = $('paper-search').value.trim().toLowerCase();
  const shown = q ? papers.filter((p) => String(p.title || p.id).toLowerCase().includes(q) || (p.code && p.code.includes(q.replace(/\s+/g, '')))) : papers;
  const ul = $('paper-list');
  ul.innerHTML = '';
  $('list-empty').hidden = papers.length > 0;
  $('search-box').hidden = papers.length < LIST_SEARCH_FROM && !q;
  $('search-empty').hidden = !(q && !shown.length);
  if (q && !shown.length) $('search-empty').textContent = `No paper matches “${$('paper-search').value.trim()}”.`;
  ul.classList.toggle('show-all', showAll || !!q);
  const more = $('lib-more');
  more.hidden = showAll || !!q || shown.length <= 2;
  more.textContent = `Show all ${shown.length} papers`;
  const note = $('list-note');
  note.innerHTML = serverUp
    ? `${ico('check')} Saved on the exam server on this laptop. Exams already taken keep their own copy.`
    : `${ico('info')} No exam server here (online demo): papers are kept in this browser only.`;
  note.dataset.tone = serverUp ? 'ok' : 'warn';

  for (const p of shown) {
    const li = document.createElement('li');
    const current = p.id === editingId;
    li.className = 'paper-item' + (current ? ' current' : '');
    if (current) li.setAttribute('aria-current', 'true');
    const n = (p.questions || []).length;
    const total = p.total_marks ?? totalMarks(p.marks);
    const bits = [`${n} Q`];
    if (total != null) bits.push(plural(total, 'mark', 'marks'));
    if (Number.isInteger(p.minutes)) bits.push(`${p.minutes} min`);
    if (p.code) bits.push(`code ${p.code.slice(0, 3)} ${p.code.slice(3)}`);
    const h = paperHealth(p);
    const when = [p.local ? 'this browser' : '', edited(p.updated)].filter(Boolean).join(' · ');
    li.innerHTML = `<span class="pi-title"></span>
      <span class="pi-meta"><span class="pi-counts">${esc(bits.join(' · '))} · ${p.lang === 'en' ? 'English' : '<span lang="hi">हिन्दी</span>'}</span>${
        h ? `<span class="health" data-tone="${h.tone}">${ico(h.icon)}${esc(h.text)}</span>` : ''}${
        when ? `<span class="pi-when">${esc(when)}</span>` : ''}</span>
      <span class="pi-actions">
        <button type="button" class="btn btn-sm edit">Open</button>
        <a class="btn btn-sm go" href="./?paper=${encodeURIComponent(p.id)}">Start exam</a>
        <details class="menu"><summary class="btn btn-sm btn-icon btn-ghost">${ico('dots')}</summary>
          <div class="menu-pop">
            <button type="button" class="btn btn-sm dl">${ico('save')}Download file</button>
            <button type="button" class="btn btn-sm del danger">${ico('trash')}Delete…</button>
          </div></details>
      </span>`;
    const title = li.querySelector('.pi-title');
    title.textContent = p.title || p.id;
    title.lang = p.lang === 'en' && !HAS_DEVANAGARI.test(p.title) ? 'en' : 'hi';
    const name = p.title || p.id;
    li.querySelector('.edit').addEventListener('click', () => openPaper(p));
    li.querySelector('.edit').setAttribute('aria-label', `Open ${name}`);
    li.querySelector('.go').setAttribute('aria-label', `Start an exam with ${name}`);
    li.querySelector('.menu > summary').setAttribute('aria-label', `More for ${name}`);
    li.querySelector('.dl').addEventListener('click', (e) => { closeMenu(e.target); download(paperFile(p)); });
    li.querySelector('.del').addEventListener('click', (e) => { closeMenu(e.target); deletePaper(p); });
    li.querySelector('.dl').setAttribute('aria-label', `Download ${name} as a file`);
    li.querySelector('.del').setAttribute('aria-label', `Delete ${name}`);
    ul.append(li);
  }
}

function closeMenu(el) {
  const d = el?.closest?.('details.menu');
  if (d) d.open = false;
}

function openPaper(p, { asNew = false } = {}) {
  if (!asNew && p.id === editingId && !dirty) { $('editor').scrollIntoView({ behavior: 'smooth', block: 'start' }); return; }
  if (dirty && !confirm('The paper in the editor is not saved. Open the other one anyway?')) return;
  stopListening();
  editingId = asNew ? null : p.id;
  editingLocal = !asNew && !!p.local;
  $('title').value = p.title || '';
  setLang(p.lang === 'en' ? 'en' : 'hi');
  $('pminutes').value = Number.isInteger(p.minutes) ? String(p.minutes) : '';
  const max = p.max_marks ?? p.maxMarks;
  $('pmax').value = Number.isInteger(max) ? String(max) : '';
  $('instructions').value = p.instructions || '';
  $('keywords').value = (p.keywords || []).join(', ');
  $('pmath').checked = !!p.math; mathTouched = true;
  autogrow($('instructions'));
  for (const id of ['title', 'pminutes', 'pmax', 'instructions']) fromPaste(id, false);
  $('q-list').innerHTML = '';
  const qs = p.questions || [];
  qs.forEach((q, i) => addRow(typeof q === 'string' ? { text: q, marks: Number.isInteger(p.marks?.[i]) ? p.marks[i] : null }
    : { text: String(q?.text ?? ''), marks: Number.isInteger(q?.marks) ? q.marks : null }));
  if (!qs.length) addRow();
  $('paste').value = '';
  say('split-msg', ''); splitFound = 0;
  setPasteState('existing');
  $('paste-box').open = false;
  $('details-box').open = !p.title;
  if (asNew) { dirty = true; say('save-msg', 'Not saved yet'); setButtons(); } else markSaved(p.updated || Date.now());
  refresh();
  renderList();
  $('editor').scrollIntoView({ behavior: 'smooth', block: 'start' });
  $('editor-title').focus({ preventScroll: true });
}

function newPaper() {
  if (dirty && !confirm('The paper in the editor is not saved. Start a new one anyway?')) return;
  stopListening();
  editingId = null; editingLocal = false; savedAt = null;
  for (const id of ['title', 'pminutes', 'pmax', 'instructions', 'keywords', 'paste']) $(id).value = '';
  $('pmath').checked = false; mathTouched = false;
  for (const id of ['title', 'pminutes', 'pmax', 'instructions']) fromPaste(id, false);
  $('q-list').innerHTML = '';
  setPasteState('fresh');
  $('paste-box').open = true;
  $('details-box').open = true;
  say('split-msg', ''); splitFound = 0;
  dirty = false;
  say('save-msg', 'Not saved yet');
  setButtons();
  renumber();
  renderList();
  $('paste').focus();
}

async function deletePaper(p) {
  if (!confirm(`Delete the paper “${p.title}”?\n\nExams already taken with it keep their own copy of the questions.`)) return;
  try {
    if (p.local) setLocalPapers(localPapers().filter((x) => x.id !== p.id));
    else await api('DELETE', `/api/papers/${encodeURIComponent(p.id)}`);
    if (p.id === editingId) {
      // the questions stay in the editor: Save makes it a new paper again
      editingId = null; editingLocal = false;
      dirty = true;
      setButtons();
      refresh();
    }
    say('save-msg', `Deleted “${p.title}”.`, 'ok');
  } catch (err) {
    say('save-msg', `Could not delete (${err.code || err.message}).`, 'bad');
  }
  await refreshList();
}

// ---------------------------------------------------------------- files (share a paper between computers)
function paperFile(p) {
  const qs = (p.questions || []).map((q, i) => (typeof q === 'string'
    ? { text: q, marks: Number.isInteger(p.marks?.[i]) ? p.marks[i] : null } : q));
  return { format: 'apni-kalam-paper', version: 1, title: p.title, lang: p.lang, minutes: p.minutes ?? null,
    max_marks: Number.isInteger(p.max_marks) ? p.max_marks : null, instructions: p.instructions || '',
    keywords: Array.isArray(p.keywords) ? p.keywords : [], math: !!p.math, questions: qs };
}
function download(file) {
  const name = (file.title || 'paper').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').slice(0, 60) || 'paper';
  const url = URL.createObjectURL(new Blob([JSON.stringify(file, null, 1)], { type: 'application/json' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: `${name}.json` });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
async function importFile(file) {
  try {
    const p = JSON.parse(await file.text());
    if (!p || !Array.isArray(p.questions) || !p.questions.length) throw new Error('no questions');
    openPaper({ ...p, id: null }, { asNew: true });
    say('save-msg', `Opened “${p.title || file.name}”. Check it, then press Save paper.`, 'ok');
  } catch {
    say('save-msg', 'That file is not an Apni Kalam paper.', 'bad');
  }
}

// ---------------------------------------------------------------- wire up
function init() {
  $('editor').addEventListener('submit', save);
  $('split-btn').addEventListener('click', splitPaste);
  $('add-btn').addEventListener('click', () => { addRow(undefined, { focus: true }); markDirty(); });
  $('new-btn').addEventListener('click', newPaper);
  $('listen-all-btn').addEventListener('click', listenAll);
  $('download-btn').addEventListener('click', (e) => {
    closeMenu(e.target);
    const p = collect();
    if (!p.questions.length) { say('save-msg', ERRORS.no_questions, 'bad'); return; }
    download(paperFile(p));
  });
  $('ed-delete').addEventListener('click', (e) => {
    closeMenu(e.target);
    const p = papers.find((x) => x.id === editingId);
    if (p) deletePaper(p);
  });
  // Start = this paper as it is now: unsaved changes are saved first
  $('start-link').addEventListener('click', async (e) => {
    if (!dirty) return;
    e.preventDefault();
    if (await save()) location.href = $('start-link').href;
  });
  $('import').addEventListener('change', (e) => { const f = e.target.files?.[0]; if (f) importFile(f); e.target.value = ''; });
  for (const id of ['title', 'pminutes', 'pmax', 'instructions']) {
    $(id).addEventListener('input', () => { fromPaste(id, false); markDirty(); refresh(); });
  }
  // A title that says Maths ticks "Maths paper" until the teacher sets it by hand
  $('title').addEventListener('input', () => { if (!mathTouched) $('pmath').checked = MATH_TITLE.test($('title').value); });
  $('pmath').addEventListener('change', () => { mathTouched = true; markDirty(); refresh(); });
  $('instructions').addEventListener('input', () => autogrow($('instructions')));
  $('keywords').addEventListener('input', () => { markDirty(); refresh(); });
  $('plang').addEventListener('change', () => { setLang($('plang').value); markDirty(); refresh(); });
  $('paper-search').addEventListener('input', renderList);
  $('lib-more').addEventListener('click', () => { showAll = true; renderList(); $('paper-list').querySelector('.paper-item:nth-child(3) .edit')?.focus(); });

  // paste box: closing it on a new paper means "type questions one by one"; opening it focuses the box
  $('paste-box').addEventListener('toggle', () => {
    const open = $('paste-box').open;
    if (pasteState === 'fresh') $('paste-again').textContent = open ? 'or type questions one by one' : 'Open to paste';
    if (open) { if (pasteState !== 'fresh') $('paste').focus(); return; }
    if (pasteState === 'fresh' && !rows().length) addRow(undefined, { focus: true });
  });
  // a .txt file dropped on the paste box is pasted
  $('paste').addEventListener('dragover', (e) => { if (e.dataTransfer?.types?.includes('Files')) e.preventDefault(); });
  $('paste').addEventListener('drop', async (e) => {
    const f = e.dataTransfer?.files?.[0];
    if (!f) return;
    e.preventDefault();
    if (!/^text\/|\.txt$/i.test(f.type || f.name)) { say('split-msg', 'Only a text file can be dropped here. From Word or PDF: copy and paste.', 'warn'); $('split-msg').classList.remove('sr-only'); return; }
    $('paste').value = await f.text();
  });

  // menus close on a click outside or Esc
  document.addEventListener('click', (e) => {
    document.querySelectorAll('details.menu[open]').forEach((d) => { if (!d.contains(e.target)) d.open = false; });
  });
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); save(); }
    if (e.key === 'Escape') {
      const m = document.querySelector('details.menu[open]');
      if (m) { m.open = false; m.querySelector('summary').focus(); return; }
      stopListening();
    }
  });
  window.addEventListener('beforeunload', (e) => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });

  setPasteState('fresh');
  say('save-msg', 'Not saved yet');
  setButtons();
  renumber();
  refreshList();
  $('pin-btn')?.addEventListener('click', setTeacherPin);
  // a debug hook for the virtual-student tests and tools/shoot.py
  globalThis.kalamTeacher = {
    collect, splitPaste, save, newPaper, listenAll, stopListening,
    open: (id) => { const p = papers.find((x) => x.id === id); if (p) openPaper(p); return !!p; },
    rows: () => rows().length,
    get editingId() { return editingId; },
    get dirty() { return dirty; },
  };
}

init();
