#!/usr/bin/env python3
"""Copy the rules engine out of index.html into src/kalah.js.

The game ships as one self-contained page, so index.html is the only place the
engine is written. The tests need a plain .js file to load, so this script cuts
out the block between the KALAH_ENGINE_START / KALAH_ENGINE_END markers.

    python3 tools/extract_engine.py          # rewrite src/kalah.js
    python3 tools/extract_engine.py --check  # exit 1 if src/kalah.js is stale
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "index.html"
ENGINE = ROOT / "src" / "kalah.js"

START = "/* == KALAH_ENGINE_START == */"
END = "/* == KALAH_ENGINE_END == */"


def extract():
    text = PAGE.read_text(encoding="utf-8")
    try:
        a = text.index(START)
        b = text.index(END) + len(END)
    except ValueError:
        raise SystemExit(f"engine markers not found in {PAGE}")
    return text[a:b].rstrip() + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if src/kalah.js differs from the page")
    args = ap.parse_args()

    body = extract()
    if args.check:
        if not ENGINE.exists() or ENGINE.read_text(encoding="utf-8") != body:
            print("src/kalah.js is out of date — run tools/extract_engine.py", file=sys.stderr)
            return 1
        print("src/kalah.js matches index.html")
        return 0

    ENGINE.parent.mkdir(parents=True, exist_ok=True)
    ENGINE.write_text(body, encoding="utf-8")
    print(f"wrote {ENGINE.relative_to(ROOT)} ({len(body.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
