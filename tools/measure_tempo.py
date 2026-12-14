#!/usr/bin/env python3
"""Measure how the stones are sown in the real page.

    python3 tools/measure_tempo.py [--move 0] [--mode same]

Opens index.html in a headless phone-sized browser, plays one move and prints
the beat it actually ran at: when each stone left (an animate() call on the
flying gem), when it landed (a `.land` class on a pit), when its chime played,
and how long the whole move took. Only for tuning the tempo by hand.
"""
import argparse
import json
import os
import pathlib
import sys

DEBLIBS = os.environ.get("CHROME_LIBS", "")
if not DEBLIBS:   # a bare box sometimes has the headless shell's libs parked elsewhere
    for cand in ("/workspace/.deblibs/root/usr/lib/x86_64-linux-gnu",
                 "/workspace/tmp/libs/usr/lib/x86_64-linux-gnu",
                 "/workspace/tmp/sysroot/usr/lib/x86_64-linux-gnu"):
        if pathlib.Path(cand).is_dir():
            DEBLIBS = cand
            break
if DEBLIBS:
    os.environ["LD_LIBRARY_PATH"] = DEBLIBS + ":" + os.environ.get("LD_LIBRARY_PATH", "")

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "index.html"

INSTRUMENT = r"""
window.__log = { fly: [], land: [], sound: [] };
const nav = performance.now.bind(performance);
const origAnimate = Element.prototype.animate;
Element.prototype.animate = function (frames, opts) {
  const d = (opts && opts.duration) || 0;
  const delay = (opts && opts.delay) || 0;
  if (this.id === 'pebble' || this.classList.contains('flygem')) {
    window.__log.fly.push({ t: nav(), id: this.id || 'flygem', dur: d, delay: delay });
  }
  return origAnimate.call(this, frames, opts);
};
const origPlay = HTMLMediaElement.prototype.play;
HTMLMediaElement.prototype.play = function () {
  const src = this.currentSrc || this.src || '';
  window.__log.sound.push({ t: nav(), src: src.split('/').pop(), rate: this.playbackRate });
  return origPlay.call(this);
};
new MutationObserver(function (records) {
  for (const r of records) {
    if (r.target.classList && r.target.classList.contains('land')) {
      window.__log.land.push({ t: nav(), pit: r.target.dataset.i });
    }
  }
}).observe(document.documentElement, { subtree: true, attributes: true, attributeFilter: ['class'] });
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--move", type=int, default=0)
    ap.add_argument("--mode", default="same")
    ap.add_argument("--level", default="easy")
    ap.add_argument("--state", default="", help='board to start from, e.g. {\"pits\":[...],\"stores\":[0,0],\"turn\":0}')
    ap.add_argument("--wait", type=float, default=6.0)
    ap.add_argument("--raw", action="store_true", help="print every event with its time")
    args = ap.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(
            viewport={"width": 390, "height": 844},
            device_scale_factor=2,
            has_touch=True,
            is_mobile=True,
            color_scheme="light",
        )
        page.add_init_script(INSTRUMENT)
        if args.state:
            page.add_init_script(
                "try { localStorage.setItem('mancala:game', %s); } catch (e) {}"
                % json.dumps(args.state)
            )
            page.add_init_script(
                "try { localStorage.setItem('mancala:opts', %s); } catch (e) {}"
                % json.dumps({"mode": args.mode, "level": args.level})
            )
        page.goto(PAGE.as_uri())
        page.wait_for_timeout(700)

        if not args.state:
            # pick the mode from the settings sheet if it is not already the one asked for
            page.click("#btnMode")
            page.wait_for_timeout(250)
            page.click(f'#segMode .modecard[data-mode="{args.mode}"]')
            if args.mode == "ai":
                page.click(f'#segLevel button[data-level="{args.level}"]')
            page.wait_for_timeout(200)
            page.click("#btnCloseSettings")
            page.wait_for_timeout(300)

        page.evaluate("window.__log = { fly: [], land: [], sound: [] }")
        t0 = page.evaluate("performance.now()")
        page.click(f'.pit[data-i="{args.move}"]')
        page.wait_for_timeout(int(args.wait * 1000))
        log = page.evaluate("window.__log")

        fly = [f for f in log["fly"] if f["id"] == "pebble"]
        print(f"move from pit {args.move}, mode {args.mode}")
        print(f"  stones thrown: {len(fly)}")
        if len(fly) > 1:
            gaps = [round(fly[i + 1]["t"] - fly[i]["t"], 1) for i in range(len(fly) - 1)]
            print(f"  launch gaps (ms): {gaps}")
            print(f"  mean launch gap: {sum(gaps) / len(gaps):.1f} ms")
        if fly:
            print(f"  flight durations (ms): {[f['dur'] for f in fly]}")
        lands = log["land"]
        if len(lands) > 1:
            lg = [round(lands[i + 1]["t"] - lands[i]["t"], 1) for i in range(len(lands) - 1)]
            print(f"  landing gaps (ms): {lg}")
        drops = [s for s in log["sound"] if s["src"].startswith("drop")]
        if len(drops) > 1:
            dg = [round(drops[i + 1]["t"] - drops[i]["t"], 1) for i in range(len(drops) - 1)]
            print(f"  chime gaps (ms): {dg}")
        others = [s["src"] for s in log["sound"] if not s["src"].startswith("drop")]
        print(f"  other sounds: {others}")
        if args.raw:
            events = []
            for f in log["fly"]:
                events.append((f["t"], f"throw {f['id']} dur={f['dur']} delay={f['delay']}"))
            for l in log["land"]:
                events.append((l["t"], f"land pit {l['pit']}"))
            for s in log["sound"]:
                events.append((s["t"], f"sound {s['src']} rate={s['rate']}"))
            for t, what in sorted(events):
                print(f"    {t - t0:9.1f} ms  {what}")
        if fly:
            print(f"  first stone flew {round(fly[0]['t'] - t0, 1)} ms after the tap")
            print(f"  last flight began {round(fly[-1]['t'] - t0, 1)} ms after the tap")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
