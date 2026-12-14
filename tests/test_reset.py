#!/usr/bin/env python3
"""Headless checks for the ↺ 처음부터 (start over) button.

    python3 tests/test_reset.py

The page is served from this folder on a loopback port and opened in headless
Chromium (Playwright). Every check runs against a fresh browser context, so a
saved game from an earlier check cannot leak into the next one.

What it covers:
  * the button is in the top bar and reachable on a narrow phone
  * an untouched board is dealt again on the first tap
  * a board that has been played on needs a second tap, and the arming falls
    away by itself
  * a reset in the middle of a sowing (stones in the air) leaves no timer, no
    flying stone, no locked pits, and the old sowing never paints over the
    fresh board
  * the same in AI mode: the AI's pending answer never lands on the new board
  * 원격 대전: one tap only arms it, the second one asks the room for a new deal
"""

import functools
import http.server
import json
import os
import pathlib
import socketserver
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]

# a bare box needs a few system libraries for the headless shell (same trick as
# tools/preview.py)
DEBLIBS = os.environ.get("CHROME_LIBS", "/workspace/.deblibs/root/usr/lib/x86_64-linux-gnu")
DEBLIBS2 = os.environ.get("CHROME_LIBS2", "/workspace/.deblibs/root/lib/x86_64-linux-gnu")
_paths = [p for p in (DEBLIBS, DEBLIBS2) if pathlib.Path(p).is_dir()]
if _paths:
    os.environ["LD_LIBRARY_PATH"] = ":".join(_paths + [os.environ.get("LD_LIBRARY_PATH", "")])

from playwright.sync_api import sync_playwright  # noqa: E402

PASSED = []
FAILED = []


def ok(cond, name):
    if cond:
        PASSED.append(name)
    else:
        FAILED.append(name)
        print("  FAIL  " + name)


def eq(actual, expected, name):
    if actual != expected:
        print("        expected %r, got %r" % (expected, actual))
    ok(actual == expected, name)


# ---------------------------------------------------------------- server
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(ROOT))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    page = os.environ.get("MANCALA_PAGE", "index.html")   # to check an older build beside this one
    return httpd, "http://127.0.0.1:%d/%s" % (httpd.server_address[1], page)


# ---------------------------------------------------------------- page readers
BOARD_JS = """() => {
  const pits = [];
  document.querySelectorAll('.pit').forEach(function (b) { pits[+b.dataset.i] = +b.querySelector('.cnt').textContent; });
  return {
    pits: pits,
    stores: [+document.querySelector('#storeCount0').textContent,
             +document.querySelector('#storeCount1').textContent],
    seedsOnBoard: document.querySelectorAll('.pit .seed').length,
    flying: document.querySelectorAll('.flygem').length,
    pebbleOn: document.querySelector('#pebble').classList.contains('on'),
    armed: document.querySelector('#btnRestart').classList.contains('is-armed'),
    label: document.querySelector('#btnRestart .lbl').textContent,
    toast: document.querySelector('#toast').textContent,
    resultShown: document.querySelector('#overlay').classList.contains('show'),
    saved: localStorage.getItem('mancala:game'),
    chip: document.querySelector('#modeLabel').textContent
  };
}"""

FRESH = [4] * 12


def board(page):
    return page.evaluate(BOARD_JS)


def wait_plate(page, which, timeout=20000):
    """Wait until the name plate of a seat says it is that seat's turn."""
    page.wait_for_function(
        "sel => document.querySelector(sel).classList.contains('is-turn')",
        arg="#plateTop" if which == "top" else "#plateBottom",
        timeout=timeout,
    )
    page.wait_for_timeout(700)     # the last beat of the move still holds the pits


def new_page(browser, url, opts=None, viewport=None):
    ctx = browser.new_context(viewport=viewport or {"width": 390, "height": 780})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    if opts:
        page.add_init_script(
            "localStorage.setItem('mancala:opts', %s);" % json.dumps(json.dumps(opts))
        )
    page.goto(url, wait_until="load")
    page.wait_for_selector(".pit")
    page.wait_for_timeout(400)
    page.errors = errors
    return ctx, page


def main():
    httpd, url = serve()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ---------------------------------------------------- the button itself
        print("# 처음부터 button")
        ctx, page = new_page(browser, url)
        b = board(page)
        eq(b["pits"], FRESH, "a fresh page deals four seeds to every pit")
        eq(b["stores"], [0, 0], "and both stores start empty")
        ok(page.locator("#btnRestart").count() == 1, "the ↺ button is in the top bar")
        ok(page.locator("#btnRestart").is_visible(), "it is visible without opening settings")
        box = page.locator("#btnRestart").bounding_box()
        ok(box is not None and box["width"] >= 60, "it carries a word next to the arrow, not an icon alone")
        ok(page.locator("#btnRestart .lbl").inner_text().strip() == "처음부터", "its label says 처음부터")
        eq(page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"), True,
           "the header still fits the phone width (no sideways slide)")
        rt_box = page.locator("#btnRestart").bounding_box()
        ok(rt_box is not None and rt_box["x"] + rt_box["width"] <= 390, "the button sits inside the screen")

        # a narrow phone: the 도움말 word drops, the ↺ word stays
        ctx2, small = new_page(browser, url, viewport={"width": 360, "height": 720})
        eq(small.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"), True,
           "at 360px wide nothing overflows")
        ok(small.locator("#btnRestart .lbl").is_visible(), "the ↺ word is kept on a narrow phone")
        ok(not small.locator("#btnHint .lbl").is_visible(), "and the 도움말 word makes room for it")
        ctx2.close()

        # ---------------------------------------------------- untouched board
        print("# an untouched board")
        page.locator("#btnRestart").click()
        page.wait_for_timeout(250)
        b = board(page)
        eq(b["pits"], FRESH, "one tap on an untouched board deals it again at once")
        eq(b["armed"], False, "and does not ask for a second tap")
        ok("새 판" in b["toast"], "the toast says a new board was dealt")
        eq(b["flying"], 0, "nothing is left in the air")

        # ---------------------------------------------------- after a real move
        print("# after a stone has been sown")
        page.locator('.pit[data-i="0"]').click()
        page.wait_for_timeout(3600)          # 한 수(집기 380 + 4×560 + 마무리 200)가 다 끝날 때까지
        b = board(page)
        ok(b["pits"] != FRESH, "a tap sows (the board is no longer the opening position)")
        played = b["pits"]

        page.locator("#btnRestart").click()
        page.wait_for_timeout(220)
        b = board(page)
        eq(b["pits"], played, "the first tap only arms it — the board is untouched")
        eq(b["armed"], True, "the button shows it is armed")
        ok("한 번 더" in b["toast"], "the toast explains that one more tap starts over")

        page.wait_for_timeout(3400)
        b = board(page)
        eq(b["armed"], False, "the arming falls away on its own after a moment")
        eq(b["pits"], played, "and the board is still the one being played")

        page.locator("#btnRestart").click()
        page.wait_for_timeout(120)
        page.locator("#btnRestart").click()
        page.wait_for_timeout(300)
        b = board(page)
        eq(b["pits"], FRESH, "the second tap deals a fresh board")
        eq(b["stores"], [0, 0], "both stores are empty again")
        eq(b["armed"], False, "and the button is back to its quiet state")

        # ---------------------------------------------------- reset mid-flight
        # The bottom row is the human's seat in AI mode, so a tap always starts
        # a sowing there and the stones are provably in the air when the board
        # is thrown away — in two-player mode the turn may be on the far side.
        print("# reset while the stones are still in the air")
        ok(page.errors == [], "no script error while playing: %r" % (page.errors,))
        ctx.close()

        ctx, ai = new_page(browser, url, opts={"mode": "ai", "level": "easy"})
        ok("피클 AI" in ai.evaluate("() => document.querySelector('#modeLabel').textContent"),
           "the page opens in 1인 · 피클 AI")
        ai.locator('.pit[data-i="0"]').click()
        wait_plate(ai, "top")                # the human's move ended, the AI owes an answer
        wait_plate(ai, "bottom")             # ... and has given it: the turn is ours again
        b = board(ai)
        ok(b["pits"] != FRESH, "an exchange with the AI has been played")
        ok(b["pebbleOn"] is False, "the board is at rest")

        ai.locator('.pit[data-i="3"]').click()
        ai.wait_for_timeout(430)             # the first stones are in the air
        b = board(ai)
        ok(b["pebbleOn"], "a stone is in flight at the moment of the reset")
        ai.locator("#btnRestart").click()
        ai.wait_for_timeout(80)
        ok(board(ai)["armed"], "on a played board the first tap only arms it")
        ai.locator("#btnRestart").click()
        ai.wait_for_timeout(2600)            # long enough for the old sowing to have ended
        b = board(ai)
        eq(b["pits"], FRESH, "the fresh board is untouched — the old sowing never painted over it")
        eq(b["stores"], [0, 0], "no stone of the old sowing lands in a store")
        eq(b["flying"], 0, "no flying stone is left on the screen")
        eq(b["pebbleOn"], False, "the thrown stone is put away")
        eq(b["resultShown"], False, "no result card pops up from the abandoned move")
        saved = json.loads(b["saved"])
        eq(saved["pits"], FRESH, "the saved game is the fresh board too")
        eq(saved["plies"], 0, "and no move is counted")

        # the pits answer straight away (the animation lock is gone)
        ai.locator('.pit[data-i="5"]').click()
        ai.wait_for_timeout(430)
        b = board(ai)
        eq(b["pits"][5], 0, "the next tap after a mid-flight reset sows at once")
        ok(b["pebbleOn"], "and that sowing is running normally")
        ai.wait_for_timeout(3000)

        # ------------------------------------- reset while the AI is answering
        print("# reset while 피클 AI is answering")
        ai.locator('.pit[data-i="1"]').click()
        wait_plate(ai, "top")                # the AI's turn has come
        ai.locator("#btnRestart").click()
        ai.wait_for_timeout(80)
        ai.locator("#btnRestart").click()
        ai.wait_for_timeout(6000)            # every chance for a pending answer to land
        b = board(ai)
        eq(b["pits"], FRESH, "the AI's pending answer never lands on the fresh board")
        eq(b["stores"], [0, 0], "the stores stay empty")
        eq(b["resultShown"], False, "no result card appears")
        ok(ai.evaluate("() => document.querySelector('#plateBottom').classList.contains('is-turn')"),
           "it is the human's turn again")
        ok(ai.errors == [], "no script error on the page: %r" % (ai.errors,))
        ctx.close()

        # ---------------------------------------------------- 원격 대전
        print("# 원격 대전")
        ctx = browser.new_context(viewport={"width": 390, "height": 780})
        page = ctx.new_page()
        calls = []
        remote_state = {"pits": [0, 5, 5, 5, 5, 4, 0, 5, 5, 5, 5, 4], "stores": [0, 0],
                        "turn": 1, "over": False, "winner": None, "plies": 2}
        fresh_state = {"pits": [4] * 12, "stores": [0, 0], "turn": 0, "over": False,
                       "winner": None, "plies": 0}

        def room_body(state, event, seq):
            return {
                "ok": True, "event_seq": seq, "last_event": event, "last_move": None,
                "state": state, "you": {"seat": 0, "name": "나"},
                "seats": [{"seat": 0, "name": "나"}, {"seat": 1, "name": "상대"}],
                "partner_here": True, "waiting": False, "your_turn": state["turn"] == 0,
            }

        def route_handler(route):
            path = route.request.url.split("?")[0].rsplit("/api/", 1)[-1]
            calls.append((route.request.method, path))
            if path == "room/new":
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps(room_body(fresh_state, "new", 9)))
            else:
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps(room_body(remote_state, "move", 8)))

        page.route("**/api/**", route_handler)
        page.goto(url, wait_until="load")
        page.wait_for_selector(".pit")
        page.wait_for_timeout(400)
        # 원격 대전 is chosen from the sheet (a saved game never opens straight into it)
        page.locator("#btnMode").click()
        page.wait_for_timeout(420)
        page.locator('.modecard[data-mode="remote"]').click()
        page.wait_for_timeout(1000)
        page.locator("#btnCloseSettings").click()
        page.wait_for_timeout(420)
        b = board(page)
        eq(b["pits"], remote_state["pits"], "the shared board is on the screen")
        ok("원격" in b["chip"], "the chip says 원격 대전")

        page.locator("#btnRestart").click()
        page.wait_for_timeout(260)
        b = board(page)
        eq(b["pits"], remote_state["pits"], "one tap does not throw away the other player's board")
        eq(b["armed"], True, "it only arms the button")
        ok(not any(p == "room/new" for _m, p in calls), "no new deal was asked of the room yet")

        page.locator("#btnRestart").click()
        page.wait_for_timeout(600)
        b = board(page)
        ok(any(p == "room/new" for _m, p in calls), "the second tap asks the room for a new deal")
        eq(b["pits"], FRESH, "both players' board is the opening position again")
        ok("새 판" in b["toast"], "the toast says the new board started")
        ctx.close()

        browser.close()

    httpd.shutdown()

    print()
    print("✓ %d passed, %d failed" % (len(PASSED), len(FAILED)))
    if FAILED:
        print("failed checks:")
        for name in FAILED:
            print(" - " + name)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
