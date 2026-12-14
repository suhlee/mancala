#!/usr/bin/env python3
"""구멍에 적힌 숫자와 실제로 보이는 보석 개수가 언제나 같은지.

    python3 tests/test_gem_count.py

구멍 안 보석은 판이 기울어진 3D 화면 안에서 그려지므로, 보석 크기는 "구멍이
내주는 칸"에 맞춰야 한다. 하나라도 칸 밖으로 넘치면 `.seeds` 가 잘라 내고,
사용자 눈에는 숫자 4 인 구멍에 보석 2개만 남는다. 그래서 여기서는

  * 구멍마다 숫자(`.cnt`) === 실제로 그려진 보석 DOM 개수(`.seed`)
  * 그리고 그 보석들이 모두 잘리지 않고 칸 안에 들어와 있는지

를 폰 세로·작은 폰·가로·태블릿 크기에서, 1개부터 20개까지 쌓인 구멍으로 확인한다.
놓는 도중(애니메이션 중간)에도 세 가지가 어긋나지 않아야 한다.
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
SHOTS = pathlib.Path("/workspace/browser/mancala_gems")


def ok(cond, name):
    (PASSED if cond else FAILED).append(name)
    print(("  ✓ " if cond else "  ✗ ") + name)


def eq(got, want, name):
    good = got == want
    (PASSED if good else FAILED).append(name)
    print(("  ✓ " if good else "  ✗ ") + name + ("" if good else f"  got={got!r} want={want!r}"))


# 구멍마다: 숫자 배지, 그려진 보석 수, 그리고 칸 안에 온전히 들어와 있는 보석 수.
# 잘림은 CSS 가 잡은 좌표(offset*)로 잰다 — drop-in 애니메이션의 변형에 흔들리지 않는다.
READ_JS = """() => {
  const pits = [];
  document.querySelectorAll('.pit').forEach(function (b) {
    const i = +b.dataset.i;
    const holder = b.querySelector('.seeds');
    const kids = [...holder.querySelectorAll('.seed')];
    const cw = holder.clientWidth, ch = holder.clientHeight;
    let inside = 0;
    kids.forEach(function (s) {
      const l = s.offsetLeft, t = s.offsetTop, r = l + s.offsetWidth, bo = t + s.offsetHeight;
      if (l >= -0.5 && t >= -0.5 && r <= cw + 0.5 && bo <= ch + 0.5) inside++;
    });
    pits[i] = {cnt: +b.querySelector('.cnt').textContent, dom: kids.length, inside: inside,
               size: kids.length ? +parseFloat(getComputedStyle(kids[0]).width).toFixed(2) : 0,
               box: [cw, ch]};
  });
  return pits;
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


def open_page(browser, url, pits, stores=(0, 0), viewport=(390, 844), saved_gems=None):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.add_init_script(
        "localStorage.setItem('mancala:opts', %s);" % json.dumps(json.dumps(
            {"mode": "face", "level": "easy", "hint": False, "sound": False, "bgm": False,
             "n1": "가", "n2": "나", "n1touched": True}))
    )
    game = {"v": 1, "pits": pits, "stores": list(stores), "turn": 0, "over": False,
            "winner": None, "plies": 3}
    if saved_gems is not None:
        game["gems"] = saved_gems
    page.add_init_script("localStorage.setItem('mancala:game', %s);" % json.dumps(json.dumps(game)))
    page.goto(url, wait_until="load")
    page.wait_for_selector(".pit")
    page.wait_for_timeout(450)
    page.errors = errors
    return ctx, page


def check_board(pits, stores, label):
    """숫자 === 그려진 보석 === 잘리지 않은 보석, 구멍마다."""
    bad = []
    for i, p in enumerate(pits):
        if not (p["cnt"] == p["dom"] == p["inside"]):
            bad.append("pit%d cnt=%d dom=%d inside=%d (seed %.1fpx, box %s)"
                       % (i, p["cnt"], p["dom"], p["inside"], p["size"], p["box"]))
    ok(not bad, label + " — 구멍마다 숫자·보석·보이는 수가 같다")
    for line in bad:
        print("      " + line)
    return not bad


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    httpd, url = serve()
    # 판은 늘 48알 — 구멍에 쌓인 모양만 다르게 해서 본다.
    boards = [
        ("처음 판 (구멍마다 4알)", [4] * 12, (0, 0)),
        ("한 알부터 열두 알까지", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 3, 0], (0, 0)),
        ("열두 알 구멍 여럿", [12, 0, 0, 0, 0, 0, 12, 0, 0, 0, 12, 12], (0, 0)),
        ("스무 알까지 한 구멍에", [20, 0, 0, 0, 0, 0, 20, 0, 0, 0, 4, 4], (0, 0)),
        ("주머니에 알이 있는 판", [4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 0, 0], (4, 4)),
        ("빈 구멍과 한 알", [1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 44], (0, 0)),
    ]
    viewports = [
        ((390, 844), "폰 세로 390x844"),
        ((320, 568), "작은 폰 320x568"),
        ((844, 390), "폰 가로 844x390"),
        ((768, 1024), "태블릿 768x1024"),
    ]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])

        for (vw, vh), vlabel in viewports:
            print("# " + vlabel)
            for name, pits, stores in boards:
                ctx, page = open_page(browser, url, pits, stores, (vw, vh))
                st = page.evaluate(READ_JS)
                eq([s["cnt"] for s in st], pits, vlabel + " · " + name + " — 숫자는 판 그대로")
                check_board(st, stores, vlabel + " · " + name)
                eq(page.errors, [], vlabel + " · " + name + " — 콘솔 오류 없음")
                if (vw, vh) == (390, 844) or name.startswith("처음 판"):
                    page.screenshot(path=str(SHOTS / ("count_%dx%d_%s.png" % (
                        vw, vh, boards.index((name, pits, stores))))))
                ctx.close()

        # ---------------------------------------------- 숫자와 그림이 다른 바로 그 경우
        print("# 네 알 — 숫자 4 에 보석 4개")
        for (vw, vh), vlabel in viewports:
            ctx, page = open_page(browser, url, [4] * 12, (0, 0), (vw, vh))
            st = page.evaluate(READ_JS)
            eq([(s["cnt"], s["dom"], s["inside"]) for s in st], [(4, 4, 4)] * 12,
               vlabel + " — 구멍마다 4 = 4 = 4")
            ctx.close()

        # ---------------------------------------------- 놓는 도중에도 어긋나지 않는다
        print("# 놓는 도중 (애니메이션 중간중간)")
        for (vw, vh), vlabel in viewports:
            ctx, page = open_page(browser, url, [4] * 12, (0, 0), (vw, vh))
            page.locator('.pit[data-i="0"]').click()
            bad = []
            for _ in range(14):
                page.wait_for_timeout(130)
                st = page.evaluate(READ_JS)
                for i, p in enumerate(st):
                    if p["cnt"] != p["dom"] or p["cnt"] != p["inside"]:
                        bad.append("pit%d cnt=%d dom=%d inside=%d" % (i, p["cnt"], p["dom"], p["inside"]))
            ok(not bad, vlabel + " — 놓는 동안에도 숫자·보석 수가 같다")
            for line in sorted(set(bad)):
                print("      " + line)
            page.wait_for_timeout(3800)
            st = page.evaluate(READ_JS)
            check_board(st, (0, 0), vlabel + " — 한 수를 다 둔 뒤")
            ctx.close()

        # ---------------------------------------------- 보석이 너무 작아지지 않았는지
        print("# 보석 크기 — 눈으로 셀 수 있는 크기")
        cases = [
            ([4] * 12, 0, 12, "네 알"),
            ([12, 0, 0, 0, 0, 0, 12, 0, 0, 0, 12, 12], 0, 7, "열두 알"),
            ([20, 0, 0, 0, 0, 0, 20, 0, 0, 0, 4, 4], 0, 5, "스무 알"),
            ([44, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 0], 0, 3, "마흔네 알"),
        ]
        for pits, stores, floor, label in cases:
            ctx, page = open_page(browser, url, pits, (stores, stores), (390, 844))
            st = page.evaluate(READ_JS)
            ok(st[0]["size"] >= floor,
               "폰에서 %s짜리 구멍의 보석은 %.0fpx 이상 (%.1fpx)" % (label, floor, st[0]["size"]))
            eq(st[0]["dom"], pits[0], "%s짜리 구멍에 보석 %d개가 모두 그려졌다" % (label, pits[0]))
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
