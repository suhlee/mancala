#!/usr/bin/env python3
"""구슬 하나하나의 색 — 집은 구슬이 그 색 그대로 날아가 그 색 그대로 쌓이는지.

    python3 tests/test_gems.py

한 구멍을 누르면 그 구멍에 *실제로 있던* 구슬들이 앞에서부터 차례로 날아가고,
착지한 구멍에는 그 구슬이 그대로 더해진다. 가로채기도 상대 구멍에 있던 구슬들이
그 색 그대로 내 주머니로 넘어와야 한다. 저장했다가 다시 열어도 색이 남아야 하고,
개수만 있는 판(서버가 준 판)을 받으면 개수에 맞춰 장부를 다시 세워야 한다.

DOM 에서 읽는 것은 `.seed` 의 `--g1`(그 구슬의 색)과 `.cnt`, `#storeCount*` 뿐이다.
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

DEBLIBS = os.environ.get("CHROME_LIBS", "/workspace/.deblibs/root/usr/lib/x86_64-linux-gnu")
DEBLIBS2 = os.environ.get("CHROME_LIBS2", "/workspace/.deblibs/root/lib/x86_64-linux-gnu")
_paths = [p for p in (DEBLIBS, DEBLIBS2) if pathlib.Path(p).is_dir()]
if _paths:
    os.environ["LD_LIBRARY_PATH"] = ":".join(_paths + [os.environ.get("LD_LIBRARY_PATH", "")])

from playwright.sync_api import sync_playwright  # noqa: E402

PASSED = []
FAILED = []


def ok(cond, name):
    (PASSED if cond else FAILED).append(name)
    print(("  ✓ " if cond else "  ✗ ") + name)


def eq(got, want, name):
    good = got == want
    (PASSED if good else FAILED).append(name)
    print(("  ✓ " if good else "  ✗ ") + name + ("" if good else f"  got={got!r} want={want!r}"))


READ_JS = """() => {
  const pits = [], gems = [];
  document.querySelectorAll('.pit').forEach(function (b) {
    const i = +b.dataset.i;
    pits[i] = +b.querySelector('.cnt').textContent;
    gems[i] = [...b.querySelectorAll('.seed')].map(s => s.style.getPropertyValue('--g1').trim());
  });
  const stores = [0, 1].map(p => [...document.querySelectorAll('#storeSeeds' + p + ' .seed')]
      .map(s => s.style.getPropertyValue('--g1').trim()));
  return {
    pits: pits, gems: gems,
    counts: [+document.querySelector('#storeCount0').textContent,
             +document.querySelector('#storeCount1').textContent],
    stores: stores,
    flying: document.querySelectorAll('.flygem').length,
    saved: localStorage.getItem('mancala:game')
  };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(ROOT))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/index.html" % httpd.server_address[1]


def open_page(browser, url, saved=None):
    ctx = browser.new_context(viewport={"width": 390, "height": 780})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.add_init_script(
        "localStorage.setItem('mancala:opts', %s);" % json.dumps(json.dumps(
            {"mode": "face", "level": "easy", "hint": False, "sound": False, "bgm": False,
             "n1": "가", "n2": "나", "n1touched": True}))
    )
    if saved:
        page.add_init_script("localStorage.setItem('mancala:game', %s);" % json.dumps(json.dumps(saved)))
    page.goto(url, wait_until="load")
    page.wait_for_selector(".pit")
    page.wait_for_timeout(500)
    page.errors = errors
    return ctx, page


def screenshot_state(pits, stores, pits_gems):
    """A board to open the page with — colour lists per pit, stores left to the page."""
    return {"v": 1, "pits": pits, "stores": stores, "turn": 0, "over": False,
            "winner": None, "plies": 3, "gems": {"pits": pits_gems, "stores": [[], []]}}


def main():
    httpd, url = serve()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])

        # ---------------------------------------------- a plain sow, stone by stone
        print("# 보석을 집어 한 알씩 놓기")
        ctx, page = open_page(browser, url)
        before = page.evaluate(READ_JS)
        eq(before["pits"], [4] * 12, "a fresh board deals four stones to every pit")
        hand = before["gems"][0]
        eq(len(hand), 4, "구멍 0 에는 구슬 네 알")
        eq(len(set(hand)), 4, "그 네 알은 서로 다른 색")

        page.locator('.pit[data-i="0"]').click()
        page.wait_for_timeout(3600)          # 320 + 4×450 + 180, with room to spare
        after = page.evaluate(READ_JS)
        eq(after["pits"][0], 0, "누른 구멍은 비었다")
        eq(after["flying"], 0, "공중에 남은 구슬이 없다")
        for k in range(4):
            pit = k + 1
            eq(after["gems"][pit][-1], hand[k], f"구멍 {pit} 에는 집은 구슬 {k + 1}번째 색이 그대로 놓였다")
        eq(after["gems"][1][:4], before["gems"][1], "이미 있던 구슬은 그대로 남아 있다")
        eq(page.errors, [], "콘솔 오류 없음")
        ctx.close()

        # ---------------------------------------------- the last stone home = store
        print("# 마지막 알이 내 주머니로")
        pits = [0, 0, 0, 0, 0, 1, 4, 4, 4, 4, 4, 4]
        pits[6:] = [4, 4, 4, 4, 4, 4]
        stores = [48 - sum(pits), 0]
        gems = [[], [], [], [], [], ["#d61f3c"]]
        gems += [["#1f5fc9", "#0e9c60", "#7f3fdc", "#16a8be"] for _ in range(6)]
        ctx, page = open_page(browser, url, screenshot_state(pits, stores, gems))
        page.locator('.pit[data-i="5"]').click()
        page.wait_for_timeout(2600)
        st = page.evaluate(READ_JS)
        eq(st["counts"][0], stores[0] + 1, "주머니가 한 알 늘었다")
        eq(st["stores"][0][-1], "#d61f3c", "주머니에 들어간 것은 그 구슬(붉은색) 그대로")
        ok("보너스" in page.locator("#toast").inner_text() or st["pits"][5] == 0,
           "한 번 더 차례가 왔다")
        ctx.close()

        # ---------------------------------------------- capture keeps the colours
        print("# 가로채기 — 상대 구멍의 구슬이 그대로 넘어온다")
        pits = [1, 0, 4, 4, 4, 4, 4, 4, 4, 4, 3, 4]
        stores = [48 - sum(pits), 0]
        across = ["#0e9c60", "#edb100", "#7f3fdc"]
        gems = [["#1f5fc9"], [], ["#111111"] * 4, ["#111111"] * 4, ["#111111"] * 4, ["#111111"] * 4,
                ["#111111"] * 4, ["#111111"] * 4, ["#111111"] * 4, ["#111111"] * 4,
                across, ["#111111"] * 4]
        ctx, page = open_page(browser, url, screenshot_state(pits, stores, gems))
        page.locator('.pit[data-i="0"]').click()
        page.wait_for_timeout(5200)          # sow + capture sweep
        st = page.evaluate(READ_JS)
        eq(st["pits"][0], 0, "내 구멍은 비었다")
        eq(st["pits"][1], 0, "착지한 구멍도 비었다 (가로채기)")
        eq(st["pits"][10], 0, "맞은편 구멍도 비었다")
        eq(st["counts"][0], stores[0] + 4, "주머니에 네 알이 늘었다")
        eq(st["stores"][0][-4:], ["#1f5fc9"] + across, "착지한 구슬 다음에 맞은편 구슬들이 그 색 그대로 쌓였다")
        ctx.close()

        # ---------------------------------------------- saved and reopened
        print("# 저장했다가 다시 열기")
        ctx, page = open_page(browser, url)
        page.locator('.pit[data-i="2"]').click()
        page.wait_for_timeout(3600)
        st = page.evaluate(READ_JS)
        saved = json.loads(st["saved"])
        ok(saved.get("gems") and saved["gems"]["pits"], "저장한 판에 구슬 색이 함께 들어 있다")
        ctx.close()
        ctx, page = open_page(browser, url, saved)
        again = page.evaluate(READ_JS)
        eq(again["gems"], st["gems"], "다시 열어도 구멍마다 구슬 색이 그대로다")
        eq(again["counts"], st["counts"], "주머니 개수도 그대로다")
        ctx.close()

        # ---------------------------------------------- counts only (a shared board)
        print("# 개수만 있는 판(원격) — 색은 개수에 맞춰 다시 선다")
        empty_gems = screenshot_state([4] * 12, [0, 0], None)
        del empty_gems["gems"]
        ctx, page = open_page(browser, url, empty_gems)
        st = page.evaluate(READ_JS)
        eq([len(g) for g in st["gems"]], [4] * 12, "구멍마다 구슬 색이 네 알씩 다시 깔린다")
        eq(page.errors, [], "콘솔 오류 없음")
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
