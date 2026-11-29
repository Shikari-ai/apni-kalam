// The static online demo (GitHub Pages: no Apni Kalam server) must not claim to be offline:
// there, Chrome's speech recognition sends her voice to Google. When /api/health does not answer,
// the "Runs offline" lines become an honest note with a link to the full offline app.
const REPO = 'https://github.com/Shikari-ai/apni-kalam';

async function serverHere() {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 4000);
  try {
    const r = await fetch('/api/health', { signal: ctl.signal, cache: 'no-store' });
    return r.ok && !!(await r.json().catch(() => null))?.ok;
  } catch { return false; } finally { clearTimeout(timer); }
}

// Private mode (web/engines.js: banner button, or ?ear=device) keeps speech on this laptop; the
// default fast mode sends her voice over the internet to Google. The note says which one is on.
function privateOn() {
  try {
    const q = new URLSearchParams(location.search).get('ear');
    if (q === 'device') return true;
    if (q === 'chrome') return false;
    return !!globalThis.navigator?.gpu && localStorage.getItem('kalam.private_ear') === '1';
  } catch { return false; }
}

let ear = null;   // what web/engines.js reports: {kind: 'browser' | 'device', device: 'loading' | 'ready' | ...}
function relabel() {
  const on = ear ? ear.kind === 'device' : privateOn();
  const note = on ? 'Web preview, private mode: speech stays on this laptop.'
    : ear?.device === 'loading' ? 'Web preview: private mode is loading. Until then speech goes over the internet to Google.'
      : 'Web preview, fast mode: speech goes over the internet to Google.';
  for (const el of document.querySelectorAll('.appbar-end')) {
    el.innerHTML = `<span class="ico i-info" aria-hidden="true"></span>${note} <a href="${REPO}" target="_blank" rel="noopener">Offline app</a>`;
    el.title = 'This preview runs in the browser. The real Apni Kalam runs fully offline on a school laptop: docker compose up.';
  }
  const foot = document.querySelector('.k-foot > span');
  if (foot) foot.innerHTML = `<span class="ico i-info" aria-hidden="true"></span>${note} The full app runs offline: <a href="${REPO}" target="_blank" rel="noopener">github.com/Shikari-ai/apni-kalam</a>`;
  document.documentElement.dataset.onlineDemo = '1';
}

let noServer = false;
addEventListener('kalam-ear', (e) => {
  if (e.detail?.server) return;
  ear = e.detail || null;
  if (noServer) relabel();
});
serverHere().then((up) => { if (!up) { noServer = true; relabel(); } });
