"""Regenerates docs/screenshots/*.png. Needs the app running (python run.py) and Playwright.

    python scripts/take_screenshots.py [--base http://127.0.0.1:5000] [--chrome /usr/bin/google-chrome]
"""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"


def reveal_all(page):
    page.evaluate("document.querySelectorAll('.reveal').forEach(e => e.classList.add('in'))")
    page.wait_for_timeout(900)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:5000")
    ap.add_argument("--chrome", default=None, help="path to a Chrome binary (optional)")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chrome, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})

        # 1. Upload screen
        page.goto(args.base)
        page.wait_for_selector("#engine.ok")
        page.screenshot(path=OUT / "01-upload.png")

        # 2. Validation error (non-PDF)
        bad = ROOT / "run.py"
        page.set_input_files("#file-input", str(bad))
        page.wait_for_selector("#error:not([hidden])")
        page.screenshot(path=OUT / "02-error-invalid-file.png")

        # 3. Generate from a sample resume
        page.set_input_files("#file-input", str(ROOT / "samples" / "alex_sharma_fullstack.pdf"))
        page.click("#submit")
        page.wait_for_selector("#result-view:not([hidden])", timeout=30000)
        page.wait_for_timeout(1500)
        page.screenshot(path=OUT / "03-result-preview.png")
        page.click("[data-device=mobile]")
        page.wait_for_timeout(900)
        page.screenshot(path=OUT / "04-result-mobile-preview.png")
        page.click("[data-tab=data]")
        page.wait_for_timeout(300)
        page.screenshot(path=OUT / "05-extracted-data.png")
        site = page.get_attribute("#open-site", "href")

        # 4. The generated portfolio itself
        page.goto(args.base + site)
        reveal_all(page)
        page.screenshot(path=OUT / "06-portfolio-hero.png")
        page.screenshot(path=OUT / "07-portfolio-full.png", full_page=True)
        page.evaluate("document.documentElement.dataset.theme='dark'")
        page.locator("#projects").scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        page.screenshot(path=OUT / "08-portfolio-dark.png")

        mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        mobile.goto(args.base + site)
        reveal_all(mobile)
        mobile.screenshot(path=OUT / "09-portfolio-mobile.png")
        browser.close()
    print("Screenshots written to", OUT)


if __name__ == "__main__":
    main()
