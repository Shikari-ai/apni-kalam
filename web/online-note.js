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

function relabel() {
  const note = globalThis.navigator?.gpu ? 'Web preview: speech on this laptop (WebGPU).' : 'Online demo: speech by Chrome, needs internet.';
  for (const el of document.querySelectorAll('.appbar-end')) {
    el.innerHTML = `<span class="ico i-info" aria-hidden="true"></span>${note} <a href="${REPO}" target="_blank" rel="noopener">Offline app</a>`;
    el.title = 'This preview runs in the browser. The real Apni Kalam runs fully offline on a school laptop: docker compose up.';
  }
  const foot = document.querySelector('.k-foot > span');
  if (foot) foot.innerHTML = `<span class="ico i-info" aria-hidden="true"></span>${note} The full app runs offline: <a href="${REPO}" target="_blank" rel="noopener">github.com/Shikari-ai/apni-kalam</a>`;
  document.documentElement.dataset.onlineDemo = '1';
}

serverHere().then((up) => { if (!up) relabel(); });
