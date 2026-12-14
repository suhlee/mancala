#!/usr/bin/env python3
"""앱 아이콘·스플래시를 그린다 — 게임 화면과 같은 3D 원목 판과 보석.

미니앱 화면(어두운 초록 펠트 위의 나무 판)을 그대로 아이콘으로 옮겼다. 벡터(SVG)로
그려서 크롬으로 렌더한 뒤 PIL 로 줄이므로, 512 아이콘부터 48dp 런처 아이콘까지
같은 그림이 흐려지지 않고 내려간다.

    python3 tools/make_icons.py            # store-assets/icon-512.png + android 리소스
"""
import io
import pathlib
import sys

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
STORE = ROOT / "store-assets"
RES = ROOT / "android/app/src/main/res"

# 게임 화면에서 그대로 가져온 색
FELT_DARK = "#0c1a13"
FELT_MID = "#25452f"
WOOD_LIGHT = "#eccd97"
WOOD_MID = "#d3a263"
WOOD_DARK = "#a3702c"
WOOD_SIDE = "#7a4c1c"
HOLE_DARK = "#2a1a0b"
CREAM = "#f7edd6"

GEMS = {
    "ruby": ("#f2637a", "#d21f3c", "#7d0c22"),
    "amber": ("#ffc46b", "#ef9a26", "#8f4d06"),
    "emerald": ("#63d9a0", "#22a565", "#0b5b36"),
    "sapphire": ("#79a9f7", "#2f6fe0", "#123a80"),
    "amethyst": ("#c79bf5", "#8646d8", "#43206f"),
    "aqua": ("#6fe0ec", "#1fb2c6", "#0a5b66"),
}

# 칸마다 어떤 보석이 들었는지 — 화면처럼 색이 섞여야 보드게임으로 읽힌다
PIT_GEMS = [
    ["ruby", "emerald", "sapphire", "amber", "emerald"],
    ["amber", "ruby", "aqua", "sapphire", "ruby"],
    ["emerald", "amethyst", "ruby", "aqua", "amber"],
    ["sapphire", "amber", "emerald", "ruby", "amethyst"],
    ["amethyst", "aqua", "ruby", "emerald", "sapphire"],
    ["amber", "emerald", "sapphire", "ruby", "aqua"],
    ["ruby", "amethyst", "amber", "emerald", "sapphire"],
    ["aqua", "sapphire", "emerald", "amber", "ruby"],
]


def gem(cx, cy, r, name):
    """유리알처럼 보이는 보석 하나 — 위쪽 하이라이트, 아래쪽 그림자, 얇은 테두리."""
    light, base, dark = GEMS[name]
    return f"""
      <g transform="translate({cx},{cy})">
        <circle r="{r}" fill="url(#gem-{name})"/>
        <circle r="{r}" fill="none" stroke="rgba(0,0,0,.30)" stroke-width="{r * 0.10:.2f}"/>
        <ellipse cx="{-r * 0.32:.2f}" cy="{-r * 0.40:.2f}" rx="{r * 0.34:.2f}" ry="{r * 0.24:.2f}"
                 fill="#fff" opacity=".78" transform="rotate(-28 {-r * 0.32:.2f} {-r * 0.40:.2f})"/>
        <circle cx="{r * 0.30:.2f}" cy="{r * 0.34:.2f}" r="{r * 0.16:.2f}" fill="{light}" opacity=".35"/>
      </g>"""


def gem_defs():
    out = []
    for name, (light, base, dark) in GEMS.items():
        out.append(f"""
    <radialGradient id="gem-{name}" cx="34%" cy="30%" r="76%">
      <stop offset="0%" stop-color="{light}"/>
      <stop offset="34%" stop-color="{base}"/>
      <stop offset="78%" stop-color="{base}"/>
      <stop offset="100%" stop-color="{dark}"/>
    </radialGradient>""")
    return "".join(out)


def board(width=444, height=300, pits=True, gems=True):
    """나무 판 한 장 — 두께(옆면) + 윗면 + 파인 구멍 + 보석."""
    x = (512 - width) / 2
    y = (512 - height) / 2
    r = 54
    thickness = 18
    inner = 20
    store_w = 50
    pit_r = 33
    row_y = [y + height * 0.30, y + height * 0.70]

    left_store = x + inner
    right_store = x + width - inner - store_w
    pits_x0 = left_store + store_w + 26
    pits_x1 = right_store - 26
    step = (pits_x1 - pits_x0) / 3.0

    parts = []
    if pits:
        cells = []
        for row in (0, 1):
            for col in range(4):
                idx = row * 4 + col
                cx = pits_x0 + step * col
                cy = row_y[row]
                cells.append((idx, cx, cy, pit_r * 0.86))
        for idx, cx, cy, pr in cells:
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{pr:.1f}" fill="url(#hole)"/>')
            parts.append(
                f'<circle cx="{cx:.1f}" cy="{cy + 1.5:.1f}" r="{pr:.1f}" fill="none" '
                f'stroke="rgba(255,235,200,.28)" stroke-width="2"/>'
            )
        for sx in (left_store, right_store):
            parts.append(
                f'<rect x="{sx}" y="{y + inner}" width="{store_w}" height="{height - inner * 2}" '
                f'rx="{store_w / 2}" fill="url(#hole)"/>'
            )
            parts.append(
                f'<rect x="{sx}" y="{y + inner + 1.5}" width="{store_w}" height="{height - inner * 2}" '
                f'rx="{store_w / 2}" fill="none" stroke="rgba(255,235,200,.26)" stroke-width="2"/>'
            )
    if gems:
        for idx, cx, cy, pr in cells:
            names = PIT_GEMS[idx % len(PIT_GEMS)]
            gr = pr * 0.355
            spots = [(0.0, -pr * 0.02), (-pr * 0.46, -pr * 0.32), (pr * 0.46, -pr * 0.32),
                     (-pr * 0.36, pr * 0.46), (pr * 0.38, pr * 0.46)]
            for name, (dx, dy) in zip(names, spots):
                parts.append(gem(cx + dx, cy + dy, gr, name))
        # 주머니에도 보석 몇 알
        for sx, names in ((left_store, ["ruby", "amber"]), (right_store, ["sapphire", "emerald", "amber"])):
            cx = sx + store_w / 2
            for i, name in enumerate(names):
                parts.append(gem(cx, y + inner + 52 + i * 46, 16, name))

    grain = "".join(
        f'<path d="M{x + 16} {y + 26 + i * 33} q {width * 0.28} {6 + (i % 3) * 4} {width * 0.5} 0 '
        f't {width * 0.34} {-2 - (i % 2) * 3}" stroke="rgba(120,74,26,{0.10 + (i % 3) * 0.035:.2f})" '
        f'stroke-width="{1.6 + (i % 2) * 0.9}" fill="none" stroke-linecap="round"/>'
        for i in range(6)
    )

    return f"""
    <g>
      <!-- 판이 놓인 자리의 그림자 -->
      <rect x="{x + 6}" y="{y + thickness + 10}" width="{width}" height="{height}" rx="{r}"
            fill="#000" opacity=".38" filter="url(#soft)"/>
      <!-- 나무 두께 -->
      <rect x="{x}" y="{y + thickness}" width="{width}" height="{height}" rx="{r}" fill="url(#side)"/>
      <!-- 윗면 -->
      <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{r}" fill="url(#top)"/>
      <rect x="{x + 1.5}" y="{y + 1.5}" width="{width - 3}" height="{height - 3}" rx="{r - 1.5}"
            fill="none" stroke="rgba(255,246,222,.55)" stroke-width="2.4"/>
      <rect x="{x + 9}" y="{y + 9}" width="{width - 18}" height="{height - 18}" rx="{r - 9}"
            fill="none" stroke="rgba(120,74,26,.22)" stroke-width="2"/>
      {grain}
      {''.join(parts)}
    </g>"""


def svg_icon():
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <defs>
    <radialGradient id="bg" cx="50%" cy="38%" r="78%">
      <stop offset="0%" stop-color="{FELT_MID}"/>
      <stop offset="55%" stop-color="#18301f"/>
      <stop offset="100%" stop-color="{FELT_DARK}"/>
    </radialGradient>
    <radialGradient id="halo" cx="50%" cy="46%" r="52%">
      <stop offset="0%" stop-color="#ffd9a0" stop-opacity=".30"/>
      <stop offset="100%" stop-color="#ffd9a0" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="top" x1="0" y1="0" x2="0.25" y2="1">
      <stop offset="0%" stop-color="{WOOD_LIGHT}"/>
      <stop offset="45%" stop-color="{WOOD_MID}"/>
      <stop offset="100%" stop-color="{WOOD_DARK}"/>
    </linearGradient>
    <linearGradient id="side" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{WOOD_SIDE}"/>
      <stop offset="100%" stop-color="#4d2d0d"/>
    </linearGradient>
    <radialGradient id="hole" cx="50%" cy="34%" r="72%">
      <stop offset="0%" stop-color="#4a3018"/>
      <stop offset="55%" stop-color="{HOLE_DARK}"/>
      <stop offset="100%" stop-color="#150c04"/>
    </radialGradient>
    {gem_defs()}
    <filter id="soft" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="12"/>
    </filter>
    <filter id="felt" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="3" result="n"/>
      <feColorMatrix in="n" type="saturate" values="0"/>
      <feComponentTransfer><feFuncA type="linear" slope="0.10"/></feComponentTransfer>
    </filter>
  </defs>
  <rect width="512" height="512" fill="url(#bg)"/>
  <rect width="512" height="512" filter="url(#felt)" opacity=".55"/>
  <rect width="512" height="512" fill="url(#halo)"/>
  {board()}
  <!-- 반짝임 -->
  <g fill="{CREAM}" opacity=".85">
    <path d="M437 92 l5 13 13 5 -13 5 -5 13 -5 -13 -13 -5 13 -5z"/>
    <path d="M78 404 l4 10 10 4 -10 4 -4 10 -4 -10 -10 -4 10 -4z" opacity=".55"/>
  </g>
</svg>"""


def svg_foreground():
    """적응형 아이콘 앞면 — 가운데 66% 안전 영역 안에 판이 들어가게 줄인다."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="top" x1="0" y1="0" x2="0.25" y2="1">
      <stop offset="0%" stop-color="{WOOD_LIGHT}"/>
      <stop offset="45%" stop-color="{WOOD_MID}"/>
      <stop offset="100%" stop-color="{WOOD_DARK}"/>
    </linearGradient>
    <linearGradient id="side" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{WOOD_SIDE}"/>
      <stop offset="100%" stop-color="#4d2d0d"/>
    </linearGradient>
    <radialGradient id="hole" cx="50%" cy="34%" r="72%">
      <stop offset="0%" stop-color="#4a3018"/>
      <stop offset="55%" stop-color="{HOLE_DARK}"/>
      <stop offset="100%" stop-color="#150c04"/>
    </radialGradient>
    {gem_defs()}
    <filter id="soft" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="12"/>
    </filter>
  </defs>
  <g transform="translate(256,256) scale(0.72) translate(-256,-256)">
    {board()}
  </g>
</svg>"""


def svg_splash(w, h):
    """세로/가로 스플래시 — 어두운 펠트 위에 판과 이름."""
    board_w = 444
    scale = (w * 0.62) / board_w if w < h else (h * 0.62) / board_w
    cx, cy = w / 2, h * 0.46 if w < h else h / 2
    font = min(w, h) * 0.092
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <defs>
    <radialGradient id="bg" cx="50%" cy="42%" r="80%">
      <stop offset="0%" stop-color="{FELT_MID}"/>
      <stop offset="58%" stop-color="#18301f"/>
      <stop offset="100%" stop-color="{FELT_DARK}"/>
    </radialGradient>
    <linearGradient id="top" x1="0" y1="0" x2="0.25" y2="1">
      <stop offset="0%" stop-color="{WOOD_LIGHT}"/>
      <stop offset="45%" stop-color="{WOOD_MID}"/>
      <stop offset="100%" stop-color="{WOOD_DARK}"/>
    </linearGradient>
    <linearGradient id="side" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{WOOD_SIDE}"/>
      <stop offset="100%" stop-color="#4d2d0d"/>
    </linearGradient>
    <radialGradient id="hole" cx="50%" cy="34%" r="72%">
      <stop offset="0%" stop-color="#4a3018"/>
      <stop offset="55%" stop-color="{HOLE_DARK}"/>
      <stop offset="100%" stop-color="#150c04"/>
    </radialGradient>
    {gem_defs()}
    <filter id="soft" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="12"/>
    </filter>
  </defs>
  <rect width="{w}" height="{h}" fill="url(#bg)"/>
  <g transform="translate({cx},{cy}) scale({scale:.4f}) translate(-256,-240)">
    {board()}
  </g>
  <text x="{cx}" y="{cy + board_w * scale * 0.40 + font * 1.30:.1f}" text-anchor="middle"
        font-family="NanumSquareRoundB, NanumSquareRound, sans-serif" font-size="{font:.1f}"
        fill="{CREAM}" letter-spacing="2">만칼라</text>
</svg>"""


def render(page, svg, w, h, out, scale=2):
    page.set_viewport_size({"width": w, "height": h})
    page.set_content(
        f"<html><body style='margin:0;padding:0;background:transparent'>"
        f"<div style='width:{w}px;height:{h}px'>{svg}</div></body></html>"
    )
    page.wait_for_timeout(120)
    im = Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")
    if im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    im.save(out)
    return im


def main():
    STORE.mkdir(exist_ok=True)
    made = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
        page = browser.new_page(device_scale_factor=1)

        # 1) 플레이스토어 아이콘 512×512
        render(page, svg_icon(), 512, 512, STORE / "icon-512.png")
        made.append("store-assets/icon-512.png")

        # 2) 안드로이드 런처 아이콘 (48~192dp) + 둥근 아이콘
        densities = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
        fg_sizes = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}
        icon_master = Image.open(STORE / "icon-512.png").convert("RGBA")
        for name, mult in densities.items():
            size = int(48 * mult)
            icon_master.resize((size, size), Image.LANCZOS).save(RES / f"mipmap-{name}/ic_launcher.png")
            # 둥근 아이콘: 원형으로 잘라 낸다
            big_side = size * 4
            round_im = Image.new("RGBA", (big_side, big_side), (0, 0, 0, 0))
            mask = Image.new("L", (big_side, big_side), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, big_side - 1, big_side - 1), fill=255)
            round_im.paste(icon_master.resize((big_side, big_side), Image.LANCZOS), (0, 0), mask)
            round_im.resize((size, size), Image.LANCZOS).save(RES / f"mipmap-{name}/ic_launcher_round.png")
        fg = render(page, svg_foreground(), 512, 512, STORE / "icon-foreground-512.png")
        for name, size in fg_sizes.items():
            fg.resize((size, size), Image.LANCZOS).save(RES / f"mipmap-{name}/ic_launcher_foreground.png")
        made.append("android .../mipmap-*/ic_launcher*.png")

        # 3) 스플래시
        splashes = {
            "drawable": (480, 320),
            "drawable-land-mdpi": (480, 320),
            "drawable-land-hdpi": (800, 480),
            "drawable-land-xhdpi": (1280, 720),
            "drawable-land-xxhdpi": (1600, 960),
            "drawable-land-xxxhdpi": (1920, 1280),
            "drawable-port-mdpi": (320, 480),
            "drawable-port-hdpi": (480, 800),
            "drawable-port-xhdpi": (720, 1280),
            "drawable-port-xxhdpi": (960, 1600),
            "drawable-port-xxxhdpi": (1280, 1920),
        }
        for rel, (w, h) in splashes.items():
            path = RES / rel / "splash.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            im = render(page, svg_splash(w, h), w, h, path)
            im.convert("RGB").save(path)
        made.append("android .../splash.png (11장)")

        browser.close()

    for m in made:
        print("✓", m)


if __name__ == "__main__":
    sys.exit(main())
