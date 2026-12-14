#!/usr/bin/env python3
"""Headless checks for the ↩ 되돌리기 (one turn back) button.

    python3 tests/test_undo.py

The page is served from this folder on a loopback port and opened in headless
Chromium (Playwright). Every check runs against a fresh browser context, so a
saved game from an earlier check cannot leak into the next one.

What it covers:
  * the button sits in the footer, is visible on a narrow phone, and is greyed
    out while there is nothing to take back
  * 2인 대전: one tap puts the board, the stores, the turn and the saved game
    back exactly where they were before the last turn — stones and their
    colours included — and a second tap goes one turn further back
  * a 한 번 더! (bonus) turn comes back whole, not half
  * 피클 AI: one tap takes back my tap *and* the AI's answer, so the board is
    mine again and the AI does not answer the undone move
  * the button is dead while a stone is in the air
  * the history survives a reload, and a fresh deal starts a new one
  * the result card offers the same undo (마지막 수 되돌리기)
  * 원격 대전: the button is not offered at all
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
    page = os.environ.get("MANCALA_PAGE", "index.html")
    return httpd, "http://127.0.0.1:%d/%s" % (httpd.server_address[1], page)


# ---------------------------------------------------------------- page readers
BOARD_JS = """() => {
  const pits = [];
  document.querySelectorAll('.pit').forEach(function (b) { pits[+b.dataset.i] = +b.querySelector('.cnt').textContent; });
  const u = document.querySelector('#btnUndo');
  const r = document.querySelector('#btnResultUndo');
  return {
    pits: pits,
    stores: [+document.querySelector('#storeCount0').textContent,
             +document.querySelector('#storeCount1').textContent],
    seedsOnBoard: document.querySelectorAll('.pit .seed').length,
    flying: document.querySelectorAll('.flygem').length,
    pebbleOn: document.querySelector('#pebble').classList.contains('on'),
    undoHidden: u.hidden,
    undoDisabled: u.disabled,
    undoTitle: u.title,
    resultUndoHidden: r.hidden,
    label: document.querySelector('#btnRestart .lbl').textContent,
    toast: document.querySelector('#toast').textContent,
    resultShown: document.querySelector('#overlay').classList.contains('show'),
    saved: localStorage.getItem('mancala:game'),
    bottomTurn: document.querySelector('#plateBottom').classList.contains('is-turn'),
    topTurn: document.querySelector('#plateTop').classList.contains('is-turn'),
    pitsHtml: [...document.querySelectorAll('.pit .seeds')].map(function (n) { return n.innerHTML; }),
    storesHtml: [document.querySelector('#storeSeeds0').innerHTML,
                 document.querySelector('#storeSeeds1').innerHTML]
  };
}"""

FRESH = [4] * 12
OPENING_HTML = None       # the opening pits, colours and all, filled in at run time


def board(page):
    return page.evaluate(BOARD_JS)


def wait_plate(page, which, timeout=20000):
    page.wait_for_function(
        "sel => document.querySelector(sel).classList.contains('is-turn')",
        arg="#plateTop" if which == "top" else "#plateBottom",
        timeout=timeout,
    )
    page.wait_for_timeout(700)


def new_page(browser, url, opts=None, viewport=None, game=None):
    ctx = browser.new_context(viewport=viewport or {"width": 390, "height": 780})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    if opts:
        page.add_init_script(
            "localStorage.setItem('mancala:opts', %s);" % json.dumps(json.dumps(opts))
        )
    if game:
        page.add_init_script(
            "localStorage.setItem('mancala:game', %s);" % json.dumps(json.dumps(game))
        )
    page.goto(url, wait_until="load")
    page.wait_for_selector(".pit")
    page.wait_for_timeout(400)
    page.errors = errors
    return ctx, page


def main():
    global OPENING_HTML
    httpd, url = serve()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])

        # ---------------------------------------------------- the button itself
        print("# ↩ 되돌리기 button")
        ctx, page = new_page(browser, url)
        b = board(page)
        eq(b["pits"], FRESH, "a fresh page deals four seeds to every pit")
        ok(page.locator("#btnUndo").count() == 1, "the ↩ button is on the page")
        ok(page.locator("#btnUndo").is_visible(), "it is visible without opening settings")
        ok(b["undoDisabled"], "...and greyed out: a fresh board has nothing to take back")
        ok(page.locator("#btnUndo .lbl").inner_text().strip() == "되돌리기", "its label says 되돌리기")
        ok(page.evaluate(
            "() => { const u = document.querySelector('#btnUndo').getBoundingClientRect();"
            " const f = document.querySelector('.footer').getBoundingClientRect();"
            " return u.top >= f.top - 1 && u.bottom <= f.bottom + 1; }"),
           "it sits in the footer row, next to the mode chip")
        eq(page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"), True,
           "the page still fits the phone width (no sideways slide)")
        OPENING_HTML = b["pitsHtml"]

        ctx2, small = new_page(browser, url, viewport={"width": 360, "height": 720})
        eq(small.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"), True,
           "at 360px wide the footer fits too")
        ok(small.locator("#btnUndo").is_visible(), "the ↩ done in the footer is still visible")
        ctx2.close()

        # ---------------------------------------------------- 2인: one turn back
        print("# 2인 대전 — 한 턴 되돌리기")
        page.locator('.pit[data-i="0"]').click()
        page.wait_for_timeout(3600)
        after1 = board(page)
        ok(after1["pits"] != FRESH, "a tap sows (the board is no longer the opening position)")
        ok(not after1["undoDisabled"], "after one turn the ↩ button is live")
        ok(after1["topTurn"] and not after1["bottomTurn"], "the second player is to move")
        saved1 = json.loads(after1["saved"])
        eq(saved1["plies"], 1, "the saved game counts one move")

        page.locator("#btnUndo").click()
        page.wait_for_timeout(400)
        b = board(page)
        eq(b["pits"], FRESH, "one tap puts every pit back where it was before the turn")
        eq(b["stores"], [0, 0], "the stores are back to nothing")
        eq(b["seedsOnBoard"], 48, "all 48 stones are back on the board")
        ok(b["bottomTurn"] and not b["topTurn"], "the turn is the first player's again")
        eq(b["pitsHtml"], OPENING_HTML, "the stones come back as the same stones (colour and all)")
        eq(b["flying"], 0, "nothing is left in the air")
        eq(b["resultShown"], False, "no result card")
        saved = json.loads(b["saved"])
        eq(saved["pits"], FRESH, "the saved game is the restored board too")
        eq(saved["plies"], 0, "and no move is counted")
        ok(b["undoDisabled"], "there is nothing further to take back")

        # two turns, two undos
        page.locator('.pit[data-i="0"]').click()
        page.wait_for_timeout(3600)
        mid = board(page)
        page.locator('.pit[data-i="6"]').click()          # top row, no bonus: the turn passes back
        page.wait_for_timeout(3600)
        b = board(page)
        eq(json.loads(b["saved"])["plies"], 2, "two moves have been played")
        ok(not b["undoDisabled"], "the ↩ button is live after two turns")

        page.locator("#btnUndo").click()
        page.wait_for_timeout(400)
        b = board(page)
        eq(b["pits"], mid["pits"], "first tap: back to where the second player was to move")
        eq(b["stores"], mid["stores"], "with the stores of that moment")
        ok(b["topTurn"] and not b["bottomTurn"], "and the second player is to move again")
        ok(not b["undoDisabled"], "an earlier turn can still be taken back")

        page.locator("#btnUndo").click()
        page.wait_for_timeout(400)
        b = board(page)
        eq(b["pits"], FRESH, "second tap: back to the opening board")
        eq(b["pitsHtml"], OPENING_HTML, "the opening stones are the ones dealt")
        ok(b["undoDisabled"], "and now there is nothing left to undo")

        # after undo, a different choice is played from the restored board
        page.locator('.pit[data-i="4"]').click()
        page.wait_for_timeout(3600)
        b = board(page)
        eq(json.loads(b["saved"])["plies"], 1, "a new move counts from the restored board")
        ok(b["pits"] != FRESH, "and the board has moved on")

        # ---------------------------------------------------- a bonus turn
        print("# 한 번 더! (bonus) 턴")
        page.locator("#btnRestart").click()                # 1탭 다시하기 (local)
        page.wait_for_timeout(300)
        eq(board(page)["pits"], FRESH, "one tap deals a fresh board — the history starts over")
        ok(board(page)["undoDisabled"], "and the fresh board has nothing to take back")

        page.locator('.pit[data-i="2"]').click()           # 4 seeds: the last one lands in my store
        page.wait_for_timeout(4000)
        b = board(page)
        ok(b["bottomTurn"], "the same player moves again (한 번 더!)")
        ok(not b["undoDisabled"], "a bonus turn can be taken back as well")
        bonus_pits = b["pits"]

        page.locator("#btnUndo").click()
        page.wait_for_timeout(400)
        b = board(page)
        eq(b["pits"], FRESH, "one tap takes back the whole bonus turn, not half of it")
        eq(b["stores"], [0, 0], "the store is empty again")
        eq(b["pitsHtml"], OPENING_HTML, "the stones are back where they were dealt")
        ok(bonus_pits != FRESH, "(the bonus move really did change the board)")

        # ---------------------------------------------------- while a stone flies
        print("# 보석이 날아가는 중")
        page.locator('.pit[data-i="3"]').click()
        page.wait_for_timeout(430)
        b = board(page)
        ok(b["pebbleOn"], "a stone is in flight")
        ok(b["undoDisabled"], "the ↩ button waits: a stone in the air is no time to undo")
        page.wait_for_timeout(3600)
        b = board(page)
        ok(not b["undoDisabled"], "the moment the turn ends it becomes live again")
        page.locator("#btnUndo").click()
        page.wait_for_timeout(400)
        eq(board(page)["pitsHtml"], OPENING_HTML, "and that turn comes back cleanly")
        ok(page.errors == [], "no script error on the page: %r" % (page.errors,))
        ctx.close()

        # ---------------------------------------------------- 피클 AI
        print("# 피클 AI — 내 차례로 되돌리기")
        ctx, ai = new_page(browser, url, opts={"mode": "ai", "level": "easy"})
        ok("피클 AI" in ai.evaluate("() => document.querySelector('#modeLabel').textContent"),
           "the page opens in 1인 · 피클 AI")
        ok(board(ai)["undoDisabled"], "a fresh AI board has nothing to take back")

        ai.locator('.pit[data-i="0"]').click()
        wait_plate(ai, "top")
        wait_plate(ai, "bottom")
        b = board(ai)
        ok(b["pits"] != FRESH, "my move and the AI's answer have been played")
        ok(json.loads(b["saved"])["plies"] >= 2, "my move and the AI's answer are both on the board")
        ok(b["bottomTurn"], "it is my turn again")
        ok(not b["undoDisabled"], "the ↩ button is live")

        ai.locator("#btnUndo").click()
        ai.wait_for_timeout(2400)             # long enough for a stray AI answer to land
        b = board(ai)
        eq(b["pits"], FRESH, "one tap puts me back at the pit I chose from — the AI's answer goes too")
        eq(b["stores"], [0, 0], "the stores are back to nothing")
        eq(b["pitsHtml"], OPENING_HTML, "the opening stones are the ones dealt")
        ok(b["bottomTurn"], "it is my turn")
        ok(b["undoDisabled"], "the opening board has nothing further to take back")
        eq(json.loads(b["saved"])["plies"], 0, "the saved game agrees")

        ai.locator('.pit[data-i="5"]').click()             # a different choice this time
        wait_plate(ai, "top")
        wait_plate(ai, "bottom")
        b = board(ai)
        eq(b["pits"][5], 0, "the new choice was played")
        ok(not b["undoDisabled"], "and the AI's answer can still be taken back")
        eq(ai.evaluate("() => document.querySelectorAll('.flygem').length"), 0, "no stray stone")
        ok(ai.errors == [], "no script error on the page: %r" % (ai.errors,))
        ctx.close()

        # ---------------------------------------------------- reload
        print("# 새로 열어도 되돌릴 수 있는가")
        ctx, page = new_page(browser, url)

        def opening_ctx_with_save():
            """a page whose saved game already carries a played turn and its history"""
            c = browser.new_context(viewport={"width": 390, "height": 780})
            p = c.new_page()
            p.add_init_script("localStorage.setItem('mancala:opts', %s);"
                              % json.dumps(json.dumps({})))
            p.goto(url, wait_until="load")
            p.wait_for_selector(".pit")
            p.wait_for_timeout(400)
            p.locator('.pit[data-i="0"]').click()
            p.wait_for_timeout(3600)
            saved = p.evaluate("() => localStorage.getItem('mancala:game')")
            c.close()
            return json.loads(saved)

        game = opening_ctx_with_save()
        ok(isinstance(game.get("hist"), list) and len(game["hist"]) == 2,
           "the saved game carries the undo history (%d places)" % len(game.get("hist") or []))
        ctx.close()

        ctx, page = new_page(browser, url, game=game)
        b = board(page)
        ok(not b["undoDisabled"], "a reloaded game can still be undone")
        eq(b["pits"], game["pits"], "the saved board is on screen")
        page.locator("#btnUndo").click()
        page.wait_for_timeout(400)
        b = board(page)
        eq(b["pits"], FRESH, "the tap comes back to the opening board, from the saved history")
        eq(b["pitsHtml"], OPENING_HTML, "with the stones it dealt")
        ok(b["undoDisabled"], "and nothing further")
        ctx.close()

        # ---------------------------------------------------- result card
        print("# 판이 끝난 뒤 — 마지막 수 되돌리기")
        near_end = {"v": 2, "pits": [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], "stores": [23, 24],
                    "turn": 0, "over": False, "winner": None, "plies": 41}
        ctx, page = new_page(browser, url, game=near_end)
        eq(board(page)["pits"], near_end["pits"], "the near-end board is on screen")
        page.locator('.pit[data-i="0"]').click()
        page.wait_for_timeout(3600)
        b = board(page)
        ok(b["resultShown"], "the last stone ends the game (result card)")
        ok(not b["resultUndoHidden"], "the result card offers ↩ 마지막 수 되돌리기")
        ok(not b["undoDisabled"], "and so does the footer")

        page.locator("#btnResultUndo").click()
        page.wait_for_timeout(400)
        b = board(page)
        eq(b["resultShown"], False, "the result card is gone")
        eq(b["pits"], near_end["pits"], "the board is the one before the last stone")
        eq(b["stores"], near_end["stores"], "the stores are back too")
        ok(b["bottomTurn"], "it is my turn again")
        eq(json.loads(b["saved"])["over"], False, "the saved game is unfinished again")
        ok(page.errors == [], "no script error on the page: %r" % (page.errors,))
        ctx.close()

        # ---------------------------------------------------- 원격 대전
        print("# 원격 대전")
        ctx = browser.new_context(viewport={"width": 390, "height": 780})
        page = ctx.new_page()
        remote_state = {"pits": [0, 5, 5, 5, 5, 4, 0, 5, 5, 5, 5, 4], "stores": [0, 0],
                        "turn": 1, "over": False, "winner": None, "plies": 2}

        def room_body(state, event, seq):
            return {
                "ok": True, "event_seq": seq, "last_event": event, "last_move": None,
                "state": state, "you": {"seat": 0, "name": "나"},
                "seats": [{"seat": 0, "name": "나"}, {"seat": 1, "name": "상대"}],
                "partner_here": True, "waiting": False, "your_turn": state["turn"] == 0,
            }

        page.route("**/api/**", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps(room_body(remote_state, "move", 8))))
        page.goto(url, wait_until="load")
        page.wait_for_selector(".pit")
        page.wait_for_timeout(400)
        page.locator("#btnMode").click()
        page.wait_for_timeout(420)
        page.locator('.modecard[data-mode="remote"]').click()
        page.wait_for_timeout(1000)
        page.locator("#btnCloseSettings").click()
        page.wait_for_timeout(420)
        b = board(page)
        ok("원격" in page.evaluate("() => document.querySelector('#modeLabel').textContent"),
           "the shared board is on the screen")
        ok(b["undoHidden"], "원격 대전에서는 ↩ 되돌리기를 내놓지 않는다 (상대의 판이라서)")
        ok(b["undoDisabled"], "and it could not be pressed even if it were shown")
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
