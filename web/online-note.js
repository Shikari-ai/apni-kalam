// Without the Apni Kalam server (not started yet, or the page opened from disk) the "Runs offline"
// lines would be wrong: they become a note on how to start it. Apni Kalam has no web version: it runs
// fully offline on the exam laptop (docker compose up) and sends nothing anywhere.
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
  // The browser preview (window.KALAM_PREVIEW, apni-kalam.pages.dev) says what it is instead.
  const note = globalThis.KALAM_PREVIEW
    ? 'Browser preview with Chrome’s online speech. The exam app runs fully offline: docker compose up.'
    : 'Speech server not running on this computer: start it with docker compose up.';
  for (const el of document.querySelectorAll('.appbar-end')) {
    el.innerHTML = `<span class="ico i-info" aria-hidden="true"></span>${note} <a href="${REPO}" target="_blank" rel="noopener">How to run</a>`;
    el.title = 'Apni Kalam runs fully offline on the exam laptop: docker compose up.';
  }
  const foot = document.querySelector('.k-foot > span');
  if (foot) foot.innerHTML = `<span class="ico i-info" aria-hidden="true"></span>${note} <a href="${REPO}" target="_blank" rel="noopener">github.com/Shikari-ai/apni-kalam</a>`;
  document.documentElement.dataset.onlineDemo = '1';
}

serverHere().then((up) => { if (!up) relabel(); });
