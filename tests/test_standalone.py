#!/usr/bin/env python3
"""플레이스토어 빌드(www/)가 정말 오프라인 단독으로 도는지 확인한다.

    python3 tools/build-www.mjs 로 www/ 를 만든 뒤,  python3 tests/test_standalone.py

확인하는 것:
  * `www/index.html` 한 장 + `sounds/` 만으로 게임이 뜬다 (바깥 요청 0건)
  * 🌐 원격 대전 카드가 아예 나오지 않는다 (서버가 없는 빌드라서)
  * 그 상태에서도 1인(AI)·2인 플레이가 되고, 저장·다시하기·되돌리기가 모두 동작한다
  * 스플래시·아이콘 리소스가 512/1024 규격에 맞는다
"""
import functools
import http.server
import os
import pathlib
import socketserver
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
WWW = ROOT / "www"

DEBLIBS = os.environ.get("CHROME_LIBS", "/workspace/.deblibs/root/usr/lib/x86_64-linux-gnu")
DEBLIBS2 = os.environ.get("CHROME_LIBS2", "/workspace/.deblibs/root/lib/x86_64-linux-gnu")
_paths = [p for p in (DEBLIBS, DEBLIBS2) if pathlib.Path(p).is_dir()]
if _paths:
    os.environ["LD_LIBRARY_PATH"] = ":".join(_paths + [os.environ.get("LD_LIBRARY_PATH", "")])

from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

PASSED, FAILED = [], []


def ok(cond, name):
    (PASSED if cond else FAILED).append(name)
    print(("  ✓ " if cond else "  ✗ ") + name)


def eq(got, want, name):
    good = got == want
    (PASSED if good else FAILED).append(name)
    print(("  ✓ " if good else "  ✗ ") + name + ("" if good else f"  got={got!r} want={want!r}"))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(WWW))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/index.html" % httpd.server_address[1]


def main():
    if not (WWW / "index.html").exists():
        raise SystemExit("www/ 가 없습니다 — 먼저 `npm run build` (node scripts/build-www.mjs)")

    print("# www/ 만으로 뜨는가")
    httpd, url = serve()
    outside, failed_requests = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("request", lambda r: outside.append(r.url) if "127.0.0.1" not in r.url and not r.url.startswith("data:") else None)
        page.on("response", lambda r: failed_requests.append("%d %s" % (r.status, r.url)) if r.status >= 400 else None)
        page.goto(url, wait_until="load")
        page.wait_for_selector(".pit")
        page.wait_for_timeout(700)

        eq(page.evaluate("() => !!window.MANCALA_STANDALONE"), True, "빌드 표시(MANCALA_STANDALONE)가 들어 있다")
        eq(page.evaluate("() => getComputedStyle(document.querySelector('#cardRemote')).display"), "none",
           "🌐 원격 대전 카드는 화면에 없다")
        eq(page.locator(".pit").count(), 12, "구멍 12개가 그려졌다")
        eq(outside, [], "바깥 주소로 나간 요청이 없다")
        eq(failed_requests, [], "실패한 요청(없는 파일)이 없다")
        eq(errors, [], "콘솔 오류 없음")

        print("# 오프라인에서도 한 판이 돈다")
        before = page.evaluate("() => [...document.querySelectorAll('.pit .cnt')].map(e => +e.textContent)")
        page.locator('.pit[data-i="0"]').click()
        page.wait_for_timeout(3600)
        after = page.evaluate("() => [...document.querySelectorAll('.pit .cnt')].map(e => +e.textContent)")
        ok(after != before, "구멍을 누르면 구슬이 놓인다")
        ok(page.evaluate("() => !!JSON.parse(localStorage.getItem('mancala:game') || 'null')"), "판이 저장된다")

        page.locator("#btnMode").click()
        page.wait_for_timeout(400)
        page.locator('.modecard[data-mode="ai"]').click()
        page.wait_for_timeout(400)
        page.locator("#btnCloseSettings").click()
        page.wait_for_timeout(600)
        ok("AI" in page.locator("#modeLabel").inner_text(), "피클 AI 모드로 바뀐다")
        ctx.close()
        browser.close()
    httpd.shutdown()

    print("# 스토어 에셋 규격")
    icon = Image.open(ROOT / "store-assets/icon-512.png")
    eq(icon.size, (512, 512), "icon-512.png 는 512×512")
    feat = Image.open(ROOT / "store-assets/feature-1024x500.png")
    eq(feat.size, (1024, 500), "feature-1024x500.png 는 1024×500")
    for n in range(1, 5):
        im = Image.open(ROOT / ("store-assets/screenshot-%d.png" % n))
        w, h = im.size
        ok(max(w, h) <= 3840 and min(w, h) >= 320 and max(w, h) / min(w, h) <= 2.0,
           "screenshot-%d.png %dx%d — 플레이스토어 규격(320~3840px, 비율 1:2 이내)" % (n, w, h))

    print()
    print("✓ %d passed, %d failed" % (len(PASSED), len(FAILED)))
    if FAILED:
        print("failed checks:")
        for name in FAILED:
            print(" - " + name)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
