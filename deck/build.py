"""Render deck/deck.html to deck/apni-kalam-pitch.pdf (16:9, real text) and one PNG per slide.

usage: python deck/build.py [--png DIR]   (PNGs are for checking the layout; they are not shipped)
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--png", default="")
    a = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        page = b.new_page(viewport={"width": 1280, "height": 720})
        page.goto((HERE / "deck.html").as_uri())
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        # any slide whose content runs past its bottom edge is a layout bug
        over = page.evaluate("""() => [...document.querySelectorAll('.s')].map((s, i) => {
            const r = s.getBoundingClientRect(); let worst = 0;
            s.querySelectorAll('*').forEach(e => { if (e.closest('.foot')) return;
                const b = e.getBoundingClientRect().bottom - r.top; if (b > worst) worst = b; });
            return {slide: i + 1, bottom: Math.round(worst), height: Math.round(r.height)};
        }).filter(x => x.bottom > x.height - 40)""")
        for o in over:
            print(f"slide {o['slide']}: content reaches {o['bottom']}px of {o['height']}px")
        if a.png:
            out = Path(a.png)
            out.mkdir(parents=True, exist_ok=True)
            for i, el in enumerate(page.query_selector_all(".s"), 1):
                el.screenshot(path=str(out / f"slide-{i:02d}.png"))
        pdf = HERE / "apni-kalam-pitch.pdf"
        page.pdf(path=str(pdf), width="13.333in", height="7.5in", print_background=True)
        b.close()
    print(f"{pdf} {pdf.stat().st_size / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
