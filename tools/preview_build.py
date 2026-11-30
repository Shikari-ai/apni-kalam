"""Build the browser preview of Apni Kalam (apni-kalam.pages.dev) from web/.

The preview is the same app with window.KALAM_PREVIEW = true in every page: with no speech server
there, it uses Chrome's online speech recognition (web/engines.js browserEarAllowed) and says so in
its banner, so a visitor can try the voice flow without installing anything. The exam app itself
(docker compose up) never has this flag and stays strictly offline.

usage: python tools/preview_build.py OUT_DIR
deploy: npx wrangler@4 pages deploy OUT_DIR --project-name apni-kalam --branch main
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLAG = '<script>window.KALAM_PREVIEW = true;</script>'


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = Path(sys.argv[1]).resolve()
    if out == ROOT or ROOT in out.parents and out.parts[len(ROOT.parts)] == "web":
        sys.exit("refusing to build into the repo's own web/ folder")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "web", out)
    pages = sorted(out.glob("*.html"))
    for page in pages:
        s = page.read_text("utf-8")
        assert s.count("<head>") == 1, page
        page.write_text(s.replace("<head>", "<head>\n" + FLAG, 1), "utf-8")
    print(f"preview: {out} ({len(pages)} pages flagged: {', '.join(p.name for p in pages)})")


if __name__ == "__main__":
    main()
