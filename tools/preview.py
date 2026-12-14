#!/usr/bin/env python3
"""Render index.html in a headless browser and save screenshots for review.

    python3 -m pip install playwright && python3 -m playwright install chromium
    python3 tools/preview.py out_dir            # phone, light + dark
    python3 tools/preview.py out_dir --wide     # also a desktop width

Only for looking at the page while working on it: the game itself needs no
browser automation.
"""
import argparse
import os
import pathlib
import sys

DEBLIBS = os.environ.get("CHROME_LIBS", "/workspace/.deblibs/root/usr/lib/x86_64-linux-gnu")
if pathlib.Path(DEBLIBS).is_dir():   # the headless shell needs a few system libs on a bare box
    os.environ["LD_LIBRARY_PATH"] = DEBLIBS + ":" + os.environ.get("LD_LIBRARY_PATH", "")

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "index.html"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="/workspace/.shots")
    ap.add_argument("--wide", action="store_true")
    ap.add_argument("--script", default="", help="JS to run after load")
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    url = PAGE.as_uri()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for scheme in ("light", "dark"):
            page = browser.new_page(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
                color_scheme=scheme,
                has_touch=True,
                is_mobile=True,
            )
            page.goto(url)
            page.wait_for_timeout(900)
            if args.script:
                page.evaluate(args.script)
                page.wait_for_timeout(900)
            page.screenshot(path=str(out / f"phone-{scheme}.png"))
            if args.wide:
                page.set_viewport_size({"width": 900, "height": 900})
                page.wait_for_timeout(500)
                page.screenshot(path=str(out / f"wide-{scheme}.png"))
            page.close()
        browser.close()
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
