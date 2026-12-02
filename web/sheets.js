// Answer sheets: every exam stored on this laptop (GET /api/sessions, newest first), grouped by
// day, searchable, with Open / Print links to ./?sheet=<id>. Answer counts come from
// GET /api/sessions/{id}, fetched lazily (first rows straight away, the rest as they scroll in).

const $ = (id) => document.getElementById(id);
const PAGE = 40;            // rows rendered before "Show more"
const EAGER = 20;           // rows whose answer counts load at once; later rows load on scroll
const PARALLEL = 3;         // detail requests in flight at a time

let rows = [];              // normalized sessions, newest first
let shown = PAGE;
let query = '';
const details = new Map();  // id -> { state: 'wait' | 'ok' | 'err', d }
const queue = [];
let inFlight = 0;
let observer = null;

const DEVA = /[ऀ-ॿ]/;
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const langAttr = (s) => (DEVA.test(String(s || '')) ? ' lang="hi"' : '');
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

const fmtDate = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
const fmtDay = new Intl.DateTimeFormat('en-IN', { weekday: 'long', day: 'numeric', month: 'short', year: 'numeric' });
const fmtTime = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit', hour12: true });
const fmtMonth = new Intl.DateTimeFormat('en-IN', { month: 'long' });

const LANGS = {
  hi: { name: 'हिन्दी', en: 'Hindi', lang: 'hi' },
  en: { name: 'English', en: 'English', lang: 'en' },
};

// ------------------------------------------------------------------------------------------- data
// The teacher PIN (server/access.py), shared with the exam page for this tab (sessionStorage).
function pin() { try { return sessionStorage.getItem('kalam.pin') || ''; } catch { return ''; } }
function askPin() {
  const p = (window.prompt('Answer sheets are for the teacher.\nTeacher PIN:') || '').trim();
  try { if (p) sessionStorage.setItem('kalam.pin', p); } catch { /* memory only */ }
  return p;
}
async function getJSON(url, retry = true) {
  const headers = { Accept: 'application/json' };
  if (pin()) headers['X-Kalam-Pin'] = pin();
  const r = await fetch(url, { cache: 'no-store', headers });
  if (r.status === 403 && retry && askPin()) return getJSON(url, false);   // a teacher PIN is set
  if (!r.ok) { const e = new Error(`HTTP ${r.status}${r.status === 403 ? ' (teacher PIN needed)' : ''}`); e.status = r.status; throw e; }
  const type = r.headers.get('content-type') || '';
  if (!type.includes('json')) throw new Error('not JSON (no Apni Kalam server here)');
  return r.json();
}

function dayKey(d) { return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; }

function norm(s) {
  const paper = s.paper && typeof s.paper === 'object' ? s.paper : null;
  const qs = paper && Array.isArray(paper.questions) ? paper.questions : [];
  // Marks live either in a parallel paper.marks array (questions are plain strings) or on each question.
  const marks = Array.isArray(paper?.marks)
    ? paper.marks.reduce((a, m) => a + (Number(m) || 0), 0)
    : qs.reduce((a, q) => a + (Number(q?.marks) || 0), 0);
  const ts = Number(s.created_ts) || Date.parse(s.created || '') || 0;
  const when = ts ? new Date(ts) : null;
  const title = (paper && paper.title) || s.paper_id || 'Question paper';
  const student = String(s.student || '').trim();
  const roll = String(s.roll ?? s.roll_no ?? '').trim();
  const lang = LANGS[s.lang] ? s.lang : null;
  const minutes = Number(s.minutes) || 0;
  const extra = Number(s.extra) || 0;
  const r = { id: String(s.id || ''), student, roll, title, qCount: qs.length, marks, ts, when, lang, minutes, extra };
  const code = String(s.paper?.code || '');
  const bits = [student, roll && `roll ${roll}`, roll, title, s.paper_id, r.id, code, code && `${code.slice(0, 3)} ${code.slice(3)}`, code && `code ${code}`,
    lang && LANGS[lang].name, lang && LANGS[lang].en];
  if (when) {
    bits.push(fmtDay.format(when), fmtDate.format(when), fmtTime.format(when), dayKey(when),
      `${when.getDate()} ${fmtMonth.format(when)}`, `${when.getDate()}/${when.getMonth() + 1}/${when.getFullYear()}`,
      `${when.getDate()}-${when.getMonth() + 1}-${when.getFullYear()}`, relDay(when));
  }
  r.hay = bits.filter(Boolean).join(' \u0001 ').toLowerCase();
  return r;
}

function relDay(d) {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const that = new Date(d); that.setHours(0, 0, 0, 0);
  const diff = Math.round((today - that) / 86400000);
  return diff === 0 ? 'today' : diff === 1 ? 'yesterday' : '';
}

function matches(r, q) {
  if (!q) return true;
  return q.split(/\s+/).filter(Boolean).every((w) => r.hay.includes(w));
}

// ------------------------------------------------------------------------------------------- views
function show(which) {
  for (const id of ['sheets-loading', 'sheets-card', 'sheets-empty', 'sheets-nomatch', 'sheets-error']) $(id).hidden = id !== which;
  // The search only makes sense when there is something to search.
  document.querySelector('.head-tools').hidden = which === 'sheets-empty' || which === 'sheets-error';
}

function cellStudent(r) {
  const name = r.student
    ? `<span class="s-name"${langAttr(r.student)}>${esc(r.student)}</span>`
    : '<span class="s-name s-none">Name not given</span>';
  const roll = r.roll ? `<span class="s-roll">Roll <span class="num">${esc(r.roll)}</span></span>` : '';
  return `${name}${roll}`;
}

function cellPaper(r) {
  const meta = r.qCount
    ? `<span class="p-meta">${plural(r.qCount, 'question', 'questions')}${r.marks ? ` · ${plural(r.marks, 'mark', 'marks')}` : ''}</span>`
    : '';
  return `<span class="p-title"${langAttr(r.title)}>${esc(r.title)}</span>${meta}`;
}

function cellWhen(r) {
  if (!r.when) return '<span class="w-time">Unknown</span>';
  return `<time class="w-time num" datetime="${r.when.toISOString()}">${esc(fmtTime.format(r.when))}</time><span class="w-date">${esc(fmtDate.format(r.when))}</span>`;
}

function cellTime(r) {
  if (!r.minutes) return '<span class="muted">Not set</span>';
  const total = r.minutes + r.extra;
  const extra = r.extra ? `<span class="t-split">${r.minutes} + ${r.extra} extra</span>` : '';
  return `<span class="t-total num">${total} min</span>${extra}`;
}

function cellLang(r) {
  if (!r.lang) return '<span class="muted">Not set</span>';
  const L = LANGS[r.lang];
  return `<span lang="${L.lang}">${esc(L.name)}</span>`;
}

function cellAnswers(r) {
  const it = details.get(r.id);
  if (!it || it.state === 'wait') return '<span class="a-wait"><span class="sk-line" aria-hidden="true"></span><span class="sr-only">Counting answers</span></span>';
  if (it.state === 'err') return '<span class="muted">Open to see</span>';
  const d = it.d;
  const lines = Array.isArray(d.lines) ? d.lines : [];
  const qSet = new Set(lines.map((ln) => String(ln.q)));
  const unsure = lines.filter((ln) => Array.isArray(ln.unsure) && ln.unsure.length).length;
  const main = lines.length
    ? `<span class="a-main">${r.qCount ? `${qSet.size} of ${r.qCount} answered` : plural(qSet.size, 'question', 'questions') + ' answered'}</span><span class="a-sub">${plural(lines.length, 'line', 'lines')} written</span>`
    : '<span class="a-main a-none">No lines written</span>';
  const tags = [];
  const intact = d.chain_ok !== false && d.clips_ok !== false;
  tags.push(intact
    ? '<span class="tag" data-tone="ok" title="The saved record checks out: no line was changed after it was written."><span class="ico i-shield" aria-hidden="true"></span>Record intact</span>'
    : '<span class="tag" data-tone="bad" title="The integrity check failed. Open the sheet to see which entry."><span class="ico i-warn" aria-hidden="true"></span>Check failed</span>');
  if (!d.finished) tags.push('<span class="tag" title="No end of exam is recorded: it may still be running, or it was closed early."><span class="ico i-clock" aria-hidden="true"></span>Not finished</span>');
  if (unsure) tags.push(`<span class="tag" data-tone="warn" title="Lines with words Kalam was unsure of: they are underlined on the sheet."><span class="ico i-alert" aria-hidden="true"></span>${plural(unsure, 'line', 'lines')} to check</span>`);
  return `${main}<span class="a-tags">${tags.join('')}</span>`;
}

function rowHTML(r) {
  const href = `./?sheet=${encodeURIComponent(r.id)}`;
  const who = r.student || 'this student';
  return `<tr role="row" data-id="${esc(r.id)}">
    <td role="cell" class="c-student">${cellStudent(r)}</td>
    <td role="cell" class="c-paper">${cellPaper(r)}</td>
    <td role="cell" class="c-when" data-label="Started">${cellWhen(r)}</td>
    <td role="cell" class="c-time" data-label="Time">${cellTime(r)}</td>
    <td role="cell" class="c-lang" data-label="Language">${cellLang(r)}</td>
    <td role="cell" class="c-ans" data-label="Answers">${cellAnswers(r)}</td>
    <td role="cell" class="c-act"><span class="acts">
      <a class="btn btn-sm btn-primary" href="${href}" aria-label="Open the answer sheet of ${esc(who)}">Open</a>
      <a class="btn btn-sm" href="${href}&amp;print=1" aria-label="Print the answer sheet of ${esc(who)} (opens it with its Print button)"><span class="ico i-print" aria-hidden="true"></span>Print</a>
    </span></td>
  </tr>`;
}

function groupLabel(key, d) {
  if (!d) return 'Date unknown';
  const rel = relDay(d);
  const full = fmtDay.format(d);
  return rel ? `<span class="g-rel">${rel[0].toUpperCase()}${rel.slice(1)}</span><span class="g-date">${esc(full)}</span>` : esc(full);
}

function render() {
  const table = document.querySelector('.sheets-table');
  table.querySelectorAll('tbody').forEach((b) => b.remove());
  if (observer) observer.disconnect();

  if (!rows.length) { show('sheets-empty'); setStatus(''); $('sheet-search').disabled = true; return; }
  $('sheet-search').disabled = false;

  const hits = rows.filter((r) => matches(r, query));
  if (!hits.length) {
    show('sheets-nomatch');
    $('nomatch-q').textContent = $('sheet-search').value.trim();
    setStatus(`No answer sheets match. ${plural(rows.length, 'exam', 'exams')} stored on this laptop.`);
    return;
  }
  show('sheets-card');

  const page = hits.slice(0, shown);
  const groups = [];
  for (const r of page) {
    const key = r.when ? dayKey(r.when) : 'unknown';
    let g = groups[groups.length - 1];
    if (!g || g.key !== key) { g = { key, when: r.when, rows: [] }; groups.push(g); }
    g.rows.push(r);
  }
  // Day count uses every hit of that day, not just the rendered page.
  const perDay = new Map();
  for (const r of hits) { const k = r.when ? dayKey(r.when) : 'unknown'; perDay.set(k, (perDay.get(k) || 0) + 1); }

  const html = groups.map((g, i) => `<tbody role="rowgroup" aria-labelledby="g-${i}">
    <tr role="row" class="g-head"><th role="rowheader" colspan="7" scope="rowgroup" id="g-${i}"><span class="g-label">${groupLabel(g.key, g.when)}</span><span class="g-count">${plural(perDay.get(g.key), 'exam', 'exams')}</span></th></tr>
    ${g.rows.map(rowHTML).join('')}
  </tbody>`).join('');
  table.insertAdjacentHTML('beforeend', html);

  const more = hits.length - page.length;
  $('more-btn').hidden = more <= 0;
  $('more-btn').textContent = `Show ${Math.min(more, PAGE)} more (${more} not shown)`;

  setStatus(query
    ? `${plural(hits.length, 'answer sheet matches', 'answer sheets match')} “${$('sheet-search').value.trim()}”, of ${rows.length} stored on this laptop.`
    : `${plural(rows.length, 'exam', 'exams')}, newest first.`);

  wantDetails(page);
}

function setStatus(t) { $('sheets-status').textContent = t; }

// ------------------------------------------------------------------------------------------- lazy answer counts
function wantDetails(page) {
  page.slice(0, EAGER).forEach((r) => enqueue(r.id));
  const later = page.slice(EAGER);
  if (!later.length) return;
  if (!('IntersectionObserver' in window)) { later.forEach((r) => enqueue(r.id)); return; }
  observer = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      observer.unobserve(e.target);
      enqueue(e.target.dataset.id);
    }
  }, { rootMargin: '300px 0px' });
  for (const r of later) {
    const tr = document.querySelector(`tr[data-id="${CSS.escape(r.id)}"]`);
    if (tr) observer.observe(tr);
  }
}

function enqueue(id) {
  if (!id || details.has(id)) return;
  details.set(id, { state: 'wait' });
  queue.push(id);
  pump();
}

function pump() {
  while (inFlight < PARALLEL && queue.length) {
    const id = queue.shift();
    inFlight++;
    getJSON(`/api/sessions/${encodeURIComponent(id)}`)
      .then((d) => details.set(id, { state: 'ok', d: { lines: d.lines, chain_ok: d.chain_ok, clips_ok: d.clips_ok, finished: d.finished } }))
      .catch(() => details.set(id, { state: 'err' }))
      .finally(() => { inFlight--; paint(id); pump(); });
  }
}

function paint(id) {
  const tr = document.querySelector(`tr[data-id="${CSS.escape(id)}"]`);
  const r = rows.find((x) => x.id === id);
  if (tr && r) tr.querySelector('.c-ans').innerHTML = cellAnswers(r);
}

// ------------------------------------------------------------------------------------------- load
async function load() {
  show('sheets-loading');
  setStatus('Loading answer sheets…');
  try {
    const list = await getJSON('/api/sessions');
    if (!Array.isArray(list)) throw new Error('unexpected reply');
    rows = list.filter((s) => s && s.id).map(norm).sort((a, b) => b.ts - a.ts);
    render();
  } catch (e) {
    console.warn('[kalam] answer sheets unavailable', e);
    rows = [];
    show('sheets-error');
    $('sheet-search').disabled = true;
    $('error-detail').textContent = `Technical detail: ${e.message || e}.`;
    setStatus('Answer sheets could not be loaded.');
  }
}

function init() {
  const input = $('sheet-search');
  const fromUrl = new URLSearchParams(location.search).get('q');
  if (fromUrl) input.value = fromUrl;
  query = input.value.trim().toLowerCase();
  let t = 0;
  input.addEventListener('input', () => {
    clearTimeout(t);
    t = setTimeout(() => { query = input.value.trim().toLowerCase(); shown = PAGE; render(); }, 120);
  });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && input.value) { e.preventDefault(); input.value = ''; query = ''; shown = PAGE; render(); }
  });
  $('clear-btn').addEventListener('click', () => { input.value = ''; query = ''; shown = PAGE; render(); input.focus(); });
  $('more-btn').addEventListener('click', () => {
    const before = document.querySelectorAll('.sheets-table tbody tr[data-id]').length;
    shown += PAGE; render();
    const next = document.querySelectorAll('.sheets-table tbody tr[data-id]')[before];
    next?.querySelector('a')?.focus();
  });
  $('retry-btn').addEventListener('click', load);
  load();
}

init();
