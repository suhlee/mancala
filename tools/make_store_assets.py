#!/usr/bin/env python3
"""플레이스토어 등록 그래픽 — 대표 이미지(1024×500)와 휴대전화 스크린샷 4장(1080×1920).

스크린샷은 실제 게임 화면을 그대로 찍어서 만든다(크롬 390×844, 3배). 위에 한 줄 설명을
얹고 어두운 펠트 배경 위에 폰 화면처럼 올린다. 플레이스토어 규격(가로:세로 최대 1:2)에
맞추려고 9:16 판(1080×1920)으로 낸다.

    python3 tools/make_store_assets.py
"""
import io
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import make_icons  # noqa: E402  (같은 그림을 대표 이미지에도 쓴다)

ROOT = pathlib.Path(__file__).resolve().parents[1]
STORE = ROOT / "store-assets"
RAW = STORE / "_raw"
FONTS = pathlib.Path("/workspace/.fonts/nanum")
FONT_B = str(FONTS / "NanumSquareRoundB.ttf")
FONT_R = str(FONTS / "NanumSquareRoundR.ttf")

W, H = 1080, 1920
CREAM = (247, 237, 214)
GOLD = (232, 184, 75)
FELT_TOP = (26, 52, 36)
FELT_BOTTOM = (9, 20, 14)

SHOTS = [
    ("screenshot-1.png", "3D 원목 판에 반짝이는 보석", "한 알씩 또각, 손맛 그대로"),
    ("screenshot-2.png", "규칙은 다섯 줄이면 끝", "한 번 더 되는 칸이 살짝 반짝여요"),
    ("screenshot-3.png", "피클 AI와 1:1 대전", "쉬움은 일곱 살에게 딱, 보통은 진짜 실력"),
    ("screenshot-4.png", "만칼라 하는 법, 한 장에", "설정에서 만칼라 규칙 보기"),
]


def gradient_bg(w, h, top, bottom, glow=True):
    """어두운 펠트 — 위에서 아래로 어두워지고, 가운데 뒤에 따뜻한 빛 한 줌."""
    y = np.linspace(0, 1, h)[:, None]
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for i in range(3):
        arr[:, :, i] = top[i] + (bottom[i] - top[i]) * y
    if glow:
        yy, xx = np.mgrid[0:h, 0:w]
        cx, cy, r = w * 0.5, h * 0.42, max(w, h) * 0.62
        d = (((xx - cx) ** 2 + (yy - cy) ** 2) ** 0.5) / r
        g = np.clip(1 - d, 0, 1) ** 2
        for i, c in enumerate((255, 216, 160)):
            arr[:, :, i] = np.clip(arr[:, :, i] + g * c * 0.16, 0, 255)
    # 아주 옅은 결(펠트 느낌)
    noise = np.random.default_rng(7).normal(0, 3.2, (h, w, 1))
    arr = np.clip(arr + noise, 0, 255)
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def rounded(im, radius):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.size[0] - 1, im.size[1] - 1), radius, fill=255)
    out = im.convert("RGBA")
    out.putalpha(mask)
    return out


def shadow(im, blur=34, opacity=120, offset=(0, 24)):
    pad = blur * 2
    sh = Image.new("RGBA", (im.size[0] + pad * 2, im.size[1] + pad * 2), (0, 0, 0, 0))
    solid = Image.new("RGBA", im.size, (0, 0, 0, opacity))
    solid.putalpha(Image.composite(solid.getchannel("A"), Image.new("L", im.size, 0), im.getchannel("A")))
    sh.paste(solid, (pad + offset[0], pad + offset[1]), solid)
    return sh.filter(ImageFilter.GaussianBlur(blur)), pad


def compose(name, title, sub, shot_path):
    bg = gradient_bg(W, H, FELT_TOP, FELT_BOTTOM)

    phone_w = 700
    src = Image.open(shot_path).convert("RGB")
    phone_h = int(round(src.size[1] * phone_w / src.size[0]))
    phone = rounded(src.resize((phone_w, phone_h), Image.LANCZOS), 46)

    sh, pad = shadow(phone, blur=40, opacity=150, offset=(0, 26))
    frame = Image.new("RGBA", (phone_w + pad * 2, phone_h + pad * 2), (0, 0, 0, 0))
    frame.alpha_composite(sh, (0, 0))
    frame.alpha_composite(phone, (pad, pad))
    # 폰 가장자리 얇은 테두리
    border = ImageDraw.Draw(frame)
    border.rounded_rectangle((pad, pad, pad + phone_w - 1, pad + phone_h - 1), 46,
                             outline=(255, 255, 255, 46), width=2)

    top = 340
    bg.paste(frame.convert("RGB"), ((W - frame.size[0]) // 2, top - pad), frame)

    d = ImageDraw.Draw(bg)
    f_title = ImageFont.truetype(FONT_B, 60)
    f_sub = ImageFont.truetype(FONT_R, 33)
    for text, font, y, color in ((title, f_title, 150, CREAM), (sub, f_sub, 244, GOLD)):
        box = d.textbbox((0, 0), text, font=font)
        d.text(((W - (box[2] - box[0])) // 2, y), text, font=font, fill=color)

    bg.save(STORE / name, quality=95)
    return name


def render_svg(page, svg, w, h):
    page.set_viewport_size({"width": w, "height": h})
    page.set_content(
        f"<html><body style='margin:0;padding:0;background:transparent'>"
        f"<div style='width:{w}px;height:{h}px'>{svg}</div></body></html>"
    )
    page.wait_for_timeout(150)
    return Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")


def feature_graphic(page):
    """대표 이미지 1024×500 — 왼쪽에 이름과 한 줄 소개, 오른쪽에 나무 판."""
    w, h = 1024, 500
    img = gradient_bg(w, h, (24, 48, 33), (8, 18, 12))
    d = ImageDraw.Draw(img)

    art = render_svg(page, make_icons.svg_foreground(), 512, 512)
    bbox = art.getchannel("A").getbbox()
    art = art.crop(bbox)
    target_w = 440
    art = art.resize((target_w, int(round(art.size[1] * target_w / art.size[0]))), Image.LANCZOS)
    art = art.rotate(-6, expand=True, resample=Image.BICUBIC)

    sh, pad = shadow(art, blur=30, opacity=165, offset=(0, 16))
    x = w - art.size[0] - 56
    y = (h - art.size[1]) // 2 + 8
    img.paste(sh.convert("RGB"), (x + pad, y - pad), sh)
    img.paste(art.convert("RGB"), (x, y), art)

    f_t = ImageFont.truetype(FONT_B, 104)
    f_s = ImageFont.truetype(FONT_R, 27)
    f_c = ImageFont.truetype(FONT_B, 23)
    d.text((58, 74), "만칼라", font=f_t, fill=CREAM)
    d.text((62, 210), "3D 원목 판에서 반짝이는 보석을", font=f_s, fill=(228, 216, 190))
    d.text((62, 248), "한 알씩 떨어뜨리는 보드게임", font=f_s, fill=(228, 216, 190))

    chips = ["피클 AI 1:1", "한 폰으로 2인", "오프라인"]
    cx, cy = 62, 318
    for c in chips:
        box = d.textbbox((0, 0), c, font=f_c)
        cw = box[2] - box[0] + 38
        d.rounded_rectangle((cx, cy, cx + cw, cy + 46), 23, fill=(41, 78, 55), outline=(96, 138, 102), width=2)
        d.text((cx + 19, cy + 11), c, font=f_c, fill=CREAM)
        cx += cw + 11

    img.save(STORE / "feature-1024x500.png", quality=95)


def capture(page, out):
    im = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return im


def main():
    STORE.mkdir(exist_ok=True)
    RAW.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3,
                                  is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        page.goto("file://" + str(ROOT / "index.html"))
        page.wait_for_timeout(600)
        page.evaluate("""() => {
          localStorage.clear();
          localStorage.setItem('mancala:opts', JSON.stringify({
            mode: 'face', level: 'easy', hint: true, sound: true, bgm: false,
            n1: '플레이어 1', n2: '플레이어 2', n1touched: true
          }));
        }""")
        page.reload()
        page.wait_for_timeout(900)

        # 1) 첫 판
        hero = capture(page, RAW / "s1-start.png")

        # 2) 몇 수 둔 판 — 보석이 흩어지고 도움 표시가 켜진 상태
        for _ in range(11):
            clicked = page.evaluate("""() => {
              const pits = [...document.querySelectorAll('.pit.can')];
              if (!pits.length) return false;
              pits[pits.length - 1].click();
              return true;
            }""")
            if not clicked:
                break
            page.wait_for_timeout(3600)     # 한 수가 다 놓일 때까지 (집기 380 + 4×560 + 마무리 200)
        page.wait_for_timeout(700)
        capture(page, RAW / "s2-mid.png")

        # 3) 피클 AI 와 대전
        page.click("#btnMode")
        page.wait_for_timeout(500)
        page.click('.modecard[data-mode="ai"]')
        page.wait_for_timeout(400)
        page.click('#segLevel button[data-level="normal"]')
        page.wait_for_timeout(300)
        page.click("#btnCloseSettings")
        page.wait_for_timeout(800)
        for _ in range(5):
            clicked = page.evaluate("""() => {
              const pits = [...document.querySelectorAll('.pit.can')];
              if (!pits.length) return false;
              pits[Math.floor(pits.length / 2)].click();
              return true;
            }""")
            if not clicked:
                break
            page.wait_for_timeout(3800)
        page.wait_for_timeout(600)
        capture(page, RAW / "s3-ai.png")

        # 4) 규칙 화면
        page.click("#btnMode")
        page.wait_for_timeout(500)
        page.click("#btnRules")
        page.wait_for_timeout(700)
        capture(page, RAW / "s4-rules.png")

        # 대표 이미지 — 같은 나무 판 그림을 SVG 로 다시 그려 쓴다
        feature_graphic(page)
        browser.close()

    made = []
    for i, (name, title, sub) in enumerate(SHOTS, start=1):
        src = RAW / f"s{i}-{'start' if i == 1 else 'mid' if i == 2 else 'ai' if i == 3 else 'rules'}.png"
        compose(name, title, sub, src)
        made.append("store-assets/" + name)
    made.append("store-assets/feature-1024x500.png")

    for m in made:
        print("✓", m)


if __name__ == "__main__":
    sys.exit(main())
