"""Toàn bộ hình ảnh của BÀN RỦI đều được vẽ bằng code (Pillow + numpy).

- Emoji 128x128 (vẽ ở 512px rồi thu nhỏ cho mịn)
- Lá bài (úp / đỏ / đen)
- GIF hồi hộp: tim đập, nhấc bài, rung, lật, nổ đỏ / khói đen
- Bàn chơi PNG động theo trạng thái ván
"""
from __future__ import annotations

import io
import math
import random
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"

# ------------------------------------------------------------------ palette
BG = (11, 6, 7)
WINE = (46, 9, 12)
BLOOD = (176, 14, 24)
EMBER = (255, 59, 48)
BONE = (232, 220, 200)
BRASS = (176, 141, 87)
ASH = (110, 104, 100)
SOOT = (22, 20, 21)
WHITE = (255, 255, 255)

W, H = 480, 270  # khung GIF / bàn chơi


# ------------------------------------------------------------------ fonts
@lru_cache(maxsize=64)
def title_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / "Anton-Regular.ttf"), size)


@lru_cache(maxsize=64)
def body_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    name = "BeVietnamPro-Bold.ttf" if bold else "BeVietnamPro-Regular.ttf"
    return ImageFont.truetype(str(FONT_DIR / name), size)


# ------------------------------------------------------------------ helpers
def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    return 3 * t * t - 2 * t * t * t


def clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return max(a, min(b, x))


def lerp(a, b, t):
    if isinstance(a, tuple):
        return tuple(int(x + (y - x) * t) for x, y in zip(a, b))
    return a + (b - a) * t


def glow(img: Image.Image, radius: float, strength: float = 1.0) -> Image.Image:
    """Thêm quầng sáng quanh các phần không trong suốt."""
    blur = img.filter(ImageFilter.GaussianBlur(radius))
    if strength != 1.0:
        a = blur.getchannel("A").point(lambda v: min(255, int(v * strength)))
        blur.putalpha(a)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.alpha_composite(blur)
    out.alpha_composite(img)
    return out


def text_center(draw: ImageDraw.ImageDraw, xy, text, font, fill, stroke=0, stroke_fill=(0, 0, 0)):
    draw.text(xy, text, font=font, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=stroke_fill)


def shadow_text(base: Image.Image, xy, text, font, fill, glow_color=None, glow_r=6, stroke=0):
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    text_center(d, (xy[0] + 3, xy[1] + 3), text, font, (0, 0, 0, 200), stroke)
    if glow_color:
        g = Image.new("RGBA", base.size, (0, 0, 0, 0))
        text_center(ImageDraw.Draw(g), xy, text, font, glow_color, stroke + 2, glow_color)
        layer.alpha_composite(g.filter(ImageFilter.GaussianBlur(glow_r)))
    text_center(d, xy, text, font, fill, stroke, (0, 0, 0))
    base.alpha_composite(layer)


def heart_points(cx, cy, s, n=120):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * s, cy - y * s))
    return pts


def drop_points(cx, cy, r, n=60):
    """Giọt máu: nửa dưới tròn, đỉnh nhọn (2 đường cong bezier)."""
    pts = [(cx + r * math.cos(math.pi * i / n), cy + r * math.sin(math.pi * i / n)) for i in range(n + 1)]
    tip = (cx, cy - r * 2.1)

    def bez(p0, c, p1):
        return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0],
                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1]) for t in (i / 20 for i in range(1, 21))]

    pts += bez((cx - r, cy), (cx - r, cy - r * 1.1), tip)
    pts += bez(tip, (cx + r, cy - r * 1.1), (cx + r, cy))
    return pts


def eye_points(cx, cy, w, h, n=60):
    top = [(cx - w + 2 * w * i / n, cy - h * (1 - ((2 * i / n) - 1) ** 2)) for i in range(n + 1)]
    bot = [(cx + w - 2 * w * i / n, cy + h * (1 - ((2 * i / n) - 1) ** 2)) for i in range(n + 1)]
    return top + bot


# ------------------------------------------------------------------ cards
@lru_cache(maxsize=32)
def card(face: str, w: int = 120) -> Image.Image:
    """face: back | red | black | mystery. Trả RGBA kích thước w x 1.4w."""
    ss = 4
    cw, ch = w * ss, int(w * 1.4) * ss
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = int(cw * 0.09)
    bw = max(2, int(cw * 0.035))

    if face == "back":
        d.rounded_rectangle((0, 0, cw - 1, ch - 1), r, fill=(26, 18, 20), outline=BRASS, width=bw)
        inner = (bw * 3, bw * 3, cw - bw * 3, ch - bw * 3)
        pat = Image.new("RGBA", im.size, (0, 0, 0, 0))
        pd = ImageDraw.Draw(pat)
        step = cw // 7
        for k in range(-ch, cw + ch, step):
            pd.line((k, 0, k + ch, ch), fill=(84, 18, 24), width=ss * 2)
            pd.line((k + ch, 0, k, ch), fill=(84, 18, 24), width=ss * 2)
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(inner, r // 2, fill=255)
        im.paste(pat, (0, 0), ImageChops.multiply(mask, pat.getchannel("A")))
        d.rounded_rectangle(inner, r // 2, outline=(120, 94, 56), width=ss * 2)
        cx, cy = cw // 2, ch // 2
        d.ellipse((cx - cw * 0.3, cy - cw * 0.3, cx + cw * 0.3, cy + cw * 0.3), fill=(16, 10, 12), outline=BRASS, width=ss * 3)
        d.polygon(eye_points(cx, cy, cw * 0.22, cw * 0.12), fill=BONE)
        d.ellipse((cx - cw * 0.09, cy - cw * 0.09, cx + cw * 0.09, cy + cw * 0.09), fill=BLOOD)
        d.ellipse((cx - cw * 0.025, cy - cw * 0.075, cx + cw * 0.025, cy + cw * 0.075), fill=(0, 0, 0))
    elif face == "red":
        grad = Image.linear_gradient("L").resize((cw, ch))
        red = Image.new("RGBA", (cw, ch), (220, 20, 32, 255))
        dark = Image.new("RGBA", (cw, ch), (110, 6, 12, 255))
        body = Image.composite(dark, red, grad)
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), r, fill=255)
        im.paste(body, (0, 0), mask)
        d.rounded_rectangle((0, 0, cw - 1, ch - 1), r, outline=BONE, width=bw)
        d.rounded_rectangle((bw * 3, bw * 3, cw - bw * 3, ch - bw * 3), r // 2, outline=(255, 190, 170), width=ss * 2)
        # giọt máu chảy từ mép trên
        rng = random.Random(7)
        for i in range(5):
            x = cw * (0.18 + 0.16 * i)
            ln = ch * rng.uniform(0.08, 0.2)
            dw = cw * 0.035
            d.rounded_rectangle((x - dw, bw * 3, x + dw, bw * 3 + ln), int(dw), fill=(90, 0, 6))
            d.ellipse((x - dw * 1.5, bw * 3 + ln - dw, x + dw * 1.5, bw * 3 + ln + dw * 2), fill=(90, 0, 6))
        cx, cy = cw // 2, int(ch * 0.58)
        d.polygon(drop_points(cx, cy, cw * 0.22), fill=(30, 0, 4))
        d.ellipse((cx - cw * 0.09, cy - cw * 0.02, cx - cw * 0.02, cy + cw * 0.08), fill=(255, 90, 90))
        # dấu chéo nguyền ở 2 góc
        for (x, y) in ((cw * 0.16, ch * 0.88), (cw * 0.84, ch * 0.88)):
            s = cw * 0.05
            d.line((x - s, y - s, x + s, y + s), fill=BONE, width=ss * 3)
            d.line((x - s, y + s, x + s, y - s), fill=BONE, width=ss * 3)
    elif face == "black":
        d.rounded_rectangle((0, 0, cw - 1, ch - 1), r, fill=(18, 18, 19), outline=(92, 92, 96), width=bw)
        d.rounded_rectangle((bw * 3, bw * 3, cw - bw * 3, ch - bw * 3), r // 2, outline=(50, 50, 54), width=ss * 2)
        cx, cy = cw // 2, ch // 2
        rr = cw * 0.24
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(170, 170, 176), width=ss * 6)
        d.line((cx - rr * 1.15, cy + rr * 1.15, cx + rr * 1.15, cy - rr * 1.15), fill=(170, 170, 176), width=ss * 6)
        for i, y in enumerate((ch * 0.15, ch * 0.85)):
            for k in range(3):
                x0 = cw * (0.3 + 0.2 * k)
                d.arc((x0 - cw * 0.06, y - cw * 0.04, x0 + cw * 0.06, y + cw * 0.04), 180 if i else 0, 360 if i else 180, fill=(70, 70, 76), width=ss * 2)
    elif face == "mystery":
        grad = Image.linear_gradient("L").resize((cw, ch))
        body = Image.composite(Image.new("RGBA", (cw, ch), (20, 6, 30, 255)), Image.new("RGBA", (cw, ch), (74, 20, 110, 255)), grad)
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), r, fill=255)
        im.paste(body, (0, 0), mask)
        d.rounded_rectangle((0, 0, cw - 1, ch - 1), r, outline=(230, 190, 90), width=bw)
        text_center(d, (cw // 2, ch // 2 + ss * 4), "?", title_font(int(ch * 0.55)), (240, 205, 110), ss * 3, (40, 10, 50))
        for (x, y, s) in ((0.22, 0.2, 0.05), (0.78, 0.78, 0.06), (0.8, 0.22, 0.03), (0.2, 0.8, 0.035)):
            star(d, cw * x, ch * y, cw * s, (255, 230, 150))
    return im.resize((w, int(w * 1.4)), Image.LANCZOS)


def star(d: ImageDraw.ImageDraw, cx, cy, r, fill):
    pts = []
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.3
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill)


# ------------------------------------------------------------------ emoji
def _emoji_canvas():
    s = 512
    return Image.new("RGBA", (s, s), (0, 0, 0, 0)), s


def _finish(im: Image.Image, glow_r: float = 0, strength=1.0) -> Image.Image:
    if glow_r:
        im = glow(im, glow_r, strength)
    return im.resize((128, 128), Image.LANCZOS)


def emoji_card(face: str) -> Image.Image:
    im, s = _emoji_canvas()
    c = card(face, 300)
    c = c.rotate(-8, resample=Image.BICUBIC, expand=True)
    im.alpha_composite(c, ((s - c.width) // 2, (s - c.height) // 2))
    return _finish(im, 10 if face == "red" else 0, 0.6)


def emoji_hp(full: bool) -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    pts = heart_points(s / 2, s / 2 + 10, 13.5)
    if full:
        d.polygon(pts, fill=BLOOD)
        inner = heart_points(s / 2, s / 2 + 2, 10.5)
        d.polygon(inner, fill=(226, 30, 42))
        d.ellipse((150, 150, 215, 200), fill=(255, 150, 150))
        return _finish(im, 22, 1.3)
    d.polygon(pts, fill=(28, 22, 24), outline=(90, 70, 72))
    d.line(pts + [pts[0]], fill=(90, 70, 72), width=14)
    d.line((200, 170, 250, 260, 230, 300, 280, 380), fill=(60, 50, 52), width=12)
    return _finish(im)


def emoji_lens() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.line((330, 330, 455, 455), fill=(70, 40, 20), width=60)
    d.line((330, 330, 455, 455), fill=(110, 66, 34), width=36)
    d.ellipse((60, 60, 360, 360), fill=(150, 210, 230, 110), outline=BRASS, width=34)
    d.ellipse((76, 76, 344, 344), outline=(230, 200, 130), width=6)
    d.arc((110, 110, 300, 300), 200, 260, fill=(255, 255, 255, 230), width=18)
    # con mắt đỏ bên trong kính
    d.polygon(eye_points(210, 215, 70, 38), fill=BONE)
    d.ellipse((185, 190, 235, 240), fill=BLOOD)
    d.ellipse((203, 198, 217, 232), fill=(0, 0, 0))
    return _finish(im, 6, 0.5)


def emoji_pill() -> Image.Image:
    im, s = _emoji_canvas()
    cap = Image.new("RGBA", (420, 180), (0, 0, 0, 0))
    d = ImageDraw.Draw(cap)
    d.rounded_rectangle((0, 0, 419, 179), 90, fill=BONE)
    d.rounded_rectangle((0, 0, 210, 179), 90, fill=BLOOD)
    d.rectangle((120, 0, 210, 179), fill=BLOOD)
    d.rounded_rectangle((0, 0, 419, 179), 90, outline=(40, 10, 12), width=12)
    d.line((210, 6, 210, 174), fill=(40, 10, 12), width=10)
    d.rounded_rectangle((40, 30, 380, 62), 16, fill=(255, 255, 255, 150))
    cap = cap.rotate(35, resample=Image.BICUBIC, expand=True)
    im.alpha_composite(cap, ((s - cap.width) // 2, (s - cap.height) // 2))
    d2 = ImageDraw.Draw(im)
    d2.rectangle((390, 60, 420, 150), fill=EMBER)
    d2.rectangle((360, 90, 450, 120), fill=EMBER)
    return _finish(im, 8, 0.6)


def emoji_radar() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.line((360, 190, 450, 40), fill=(150, 150, 155), width=14)
    d.ellipse((436, 26, 466, 56), fill=EMBER)
    for i, rr in enumerate((50, 90, 130)):
        d.arc((451 - rr, 41 - rr, 451 + rr, 41 + rr), 200, 290, fill=(255, 80, 70, 230 - i * 60), width=14)
    d.rounded_rectangle((40, 180, 470, 450), 40, fill=(92, 52, 28), outline=(40, 20, 10), width=14)
    d.rounded_rectangle((70, 215, 290, 420), 24, fill=(40, 28, 22))
    for y in range(235, 410, 22):
        d.line((88, y, 272, y), fill=(120, 96, 70), width=8)
    d.ellipse((320, 220, 440, 340), fill=(30, 20, 16), outline=BRASS, width=10)
    d.line((380, 280, 410, 240), fill=EMBER, width=10)
    d.ellipse((335, 365, 375, 405), fill=BRASS)
    d.ellipse((390, 365, 430, 405), fill=BRASS)
    return _finish(im, 6, 0.4)


def emoji_mystery() -> Image.Image:
    im, s = _emoji_canvas()
    c = card("mystery", 300).rotate(10, resample=Image.BICUBIC, expand=True)
    im.alpha_composite(c, ((s - c.width) // 2, (s - c.height) // 2))
    return _finish(im, 12, 0.7)


def emoji_hourglass() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.polygon([(130, 90), (382, 90), (270, 256), (382, 422), (130, 422), (242, 256)], fill=(190, 220, 235, 90), outline=(220, 235, 245), width=8)
    d.polygon([(175, 130), (337, 130), (262, 238), (250, 238)], fill=(226, 180, 90))
    d.polygon([(256, 260), (330, 400), (182, 400)], fill=(226, 180, 90))
    d.line((256, 236, 256, 330), fill=(226, 180, 90), width=8)
    for y in (60, 420):
        d.rounded_rectangle((95, y, 417, y + 40), 14, fill=(70, 40, 22), outline=BRASS, width=8)
    d.line((112, 100, 112, 420), fill=BRASS, width=14)
    d.line((400, 100, 400, 420), fill=BRASS, width=14)
    return _finish(im, 5, 0.4)


def emoji_dealer() -> Image.Image:
    """Nhà Cái: mũ chóp, mặt chìm trong bóng tối, một mắt đeo kính một tròng đỏ rực, nụ cười răng cưa."""
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.ellipse((96, 150, 416, 470), fill=(26, 22, 24))
    d.ellipse((116, 170, 396, 450), fill=(14, 12, 13))
    # mũ chóp
    d.rounded_rectangle((60, 180, 452, 222), 18, fill=(10, 8, 9), outline=(50, 44, 46), width=6)
    d.rectangle((150, 30, 362, 190), fill=(10, 8, 9), outline=(50, 44, 46), width=6)
    d.rectangle((152, 140, 360, 172), fill=BLOOD)
    # mắt
    eyes = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ed = ImageDraw.Draw(eyes)
    ed.ellipse((170, 262, 226, 296), fill=(255, 245, 235))
    ed.ellipse((290, 250, 360, 306), fill=EMBER)
    ed.ellipse((316, 264, 334, 292), fill=(255, 240, 220))
    im.alpha_composite(glow(eyes, 14, 1.4))
    d.ellipse((276, 236, 374, 320), outline=BRASS, width=8)
    d.line((370, 300, 400, 420), fill=BRASS, width=5)
    # nụ cười răng cưa
    teeth = [(150, 352)]
    for i in range(11):
        x = 150 + i * 21
        teeth.append((x + 10, 372 if i % 2 == 0 else 352))
    teeth += [(380, 352), (350, 400), (256, 418), (170, 400)]
    d.polygon(teeth, fill=(236, 226, 210))
    d.line(teeth + [teeth[0]], fill=(60, 10, 14), width=6)
    return _finish(im)


def emoji_skull() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.ellipse((96, 60, 416, 360), fill=BONE)
    d.rounded_rectangle((166, 300, 346, 440), 30, fill=BONE)
    d.ellipse((150, 180, 240, 280), fill=(20, 10, 12))
    d.ellipse((272, 180, 362, 280), fill=(20, 10, 12))
    d.ellipse((182, 212, 208, 238), fill=EMBER)
    d.ellipse((304, 212, 330, 238), fill=EMBER)
    d.polygon([(256, 280), (232, 330), (280, 330)], fill=(20, 10, 12))
    for x in range(196, 330, 30):
        d.line((x, 380, x, 440), fill=(60, 40, 40), width=8)
    d.line((120, 100, 200, 170), fill=(150, 130, 110), width=8)
    return _finish(im, 8, 0.5)


def emoji_crown() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    pts = [(70, 400), (60, 160), (170, 270), (256, 100), (342, 270), (452, 160), (442, 400)]
    d.polygon(pts, fill=(226, 180, 70), outline=(120, 80, 20))
    d.line(pts + [pts[0]], fill=(120, 80, 20), width=12)
    d.rectangle((70, 380, 442, 430), fill=(200, 150, 50), outline=(120, 80, 20), width=10)
    for x, c in ((150, BLOOD), (256, (40, 40, 40)), (362, BLOOD)):
        d.ellipse((x - 28, 320, x + 28, 376), fill=c, outline=(255, 230, 150), width=6)
    for x, y in ((60, 160), (256, 100), (452, 160)):
        d.ellipse((x - 22, y - 22, x + 22, y + 22), fill=(255, 230, 150))
    return _finish(im, 14, 0.8)


def emoji_chain() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    link = Image.new("RGBA", (200, 300), (0, 0, 0, 0))
    ImageDraw.Draw(link).rounded_rectangle((10, 10, 190, 290), 90, outline=(160, 160, 168), width=40)
    for i, (x, y, rot) in enumerate(((60, 0, 40), (170, 140, 40))):
        l = link.rotate(rot, resample=Image.BICUBIC, expand=True)
        im.alpha_composite(l, (x, y))
    d.line((90, 420, 420, 90), fill=EMBER, width=26)
    return _finish(im, 6, 0.5)


def emoji_text(text: str, fg, bg) -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((30, 90, 482, 422), 80, fill=bg, outline=fg, width=20)
    text_center(d, (s // 2, s // 2 + 6), text, title_font(250), fg)
    return _finish(im, 10, 0.6)


def emoji_invert() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.arc((70, 70, 442, 442), 200, 340, fill=BLOOD, width=56)
    d.arc((70, 70, 442, 442), 20, 160, fill=(200, 200, 206), width=56)
    d.polygon([(412, 140), (470, 230), (360, 230)], fill=BLOOD)
    d.polygon([(100, 372), (42, 282), (152, 282)], fill=(200, 200, 206))
    return _finish(im, 6, 0.4)


def emoji_mirror() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.ellipse((96, 30, 416, 400), fill=(60, 40, 22), outline=BRASS, width=22)
    d.ellipse((130, 66, 382, 364), fill=(150, 175, 200))
    d.ellipse((150, 86, 362, 344), fill=(190, 210, 228))
    d.line((180, 120, 250, 230, 210, 300), fill=(90, 100, 120), width=8)
    d.line((250, 230, 330, 260), fill=(90, 100, 120), width=8)
    d.arc((170, 100, 300, 230), 200, 260, fill=(255, 255, 255), width=14)
    d.polygon([(226, 396), (286, 396), (300, 480), (212, 480)], fill=(60, 40, 22), outline=BRASS)
    d.rectangle((180, 470, 332, 496), fill=BRASS)
    return _finish(im, 8, 0.4)


def emoji_amulet() -> Image.Image:
    """Bùa mắt xanh: các vòng tròn đồng tâm."""
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.line((256, 20, 256, 90), fill=BRASS, width=12)
    d.arc((200, 0, 312, 60), 0, 180, fill=BRASS, width=10)
    for r, c in ((200, (20, 60, 160)), (150, (245, 245, 250)), (100, (60, 150, 230)), (52, (10, 10, 20))):
        d.ellipse((256 - r, 296 - r, 256 + r, 296 + r), fill=c)
    d.ellipse((222, 246, 252, 276), fill=(255, 255, 255))
    d.ellipse((56, 96, 456, 496), outline=BRASS, width=14)
    return _finish(im, 14, 0.6)


def emoji_candle() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((176, 210, 336, 470), 20, fill=(235, 225, 205))
    for x, ln in ((196, 70), (300, 110), (250, 40)):
        d.rounded_rectangle((x - 12, 200, x + 12, 200 + ln), 12, fill=(235, 225, 205))
    d.ellipse((150, 440, 362, 500), fill=(60, 40, 22), outline=BRASS, width=8)
    d.line((256, 210, 256, 170), fill=(30, 20, 20), width=8)
    flame = Image.new("RGBA", im.size, (0, 0, 0, 0))
    fd = ImageDraw.Draw(flame)
    fd.polygon(drop_points(256, 150, 42), fill=(255, 140, 30))
    fd.polygon(drop_points(256, 158, 24), fill=(255, 230, 120))
    im.alpha_composite(glow(flame, 26, 1.6))
    return _finish(im)


def emoji_pact() -> Image.Image:
    """Cuộn giấy khế ước + giọt máu."""
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((90, 80, 422, 440), 20, fill=(222, 200, 160), outline=(120, 90, 50), width=10)
    d.ellipse((60, 60, 140, 140), fill=(200, 176, 130), outline=(120, 90, 50), width=8)
    d.ellipse((372, 380, 452, 460), fill=(200, 176, 130), outline=(120, 90, 50), width=8)
    for y in range(140, 330, 34):
        d.line((140, y, 372, y), fill=(140, 110, 70), width=8)
    d.line((150, 370, 300, 360), fill=(40, 20, 20), width=6)
    d.polygon(drop_points(340, 360, 50), fill=BLOOD, outline=(80, 0, 6))
    d.ellipse((316, 350, 336, 372), fill=(255, 120, 120))
    return _finish(im, 6, 0.4)


def _dice_face(d: ImageDraw.ImageDraw, box, n: int, pip=(30, 10, 12)):
    x0, y0, x1, y1 = box
    w = x1 - x0
    pos = {1: [(0.5, 0.5)], 2: [(0.28, 0.28), (0.72, 0.72)], 3: [(0.25, 0.25), (0.5, 0.5), (0.75, 0.75)],
           4: [(0.28, 0.28), (0.72, 0.28), (0.28, 0.72), (0.72, 0.72)],
           5: [(0.25, 0.25), (0.75, 0.25), (0.5, 0.5), (0.25, 0.75), (0.75, 0.75)],
           6: [(0.28, 0.22), (0.72, 0.22), (0.28, 0.5), (0.72, 0.5), (0.28, 0.78), (0.72, 0.78)]}[n]
    r = w * 0.085
    for px, py in pos:
        c = BLOOD if n == 1 else pip
        d.ellipse((x0 + px * w - r, y0 + py * w - r, x0 + px * w + r, y0 + py * w + r), fill=c)


def dice_image(n: int, size: int = 512) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = size * 0.12
    d.rounded_rectangle((m, m, size - m, size - m), int(size * 0.14), fill=BONE, outline=(90, 70, 60), width=max(2, size // 40))
    _dice_face(d, (m, m, size - m, size - m), n)
    return im


def emoji_dice() -> Image.Image:
    im, s = _emoji_canvas()
    die = dice_image(5).rotate(-14, resample=Image.BICUBIC, expand=True)
    im.alpha_composite(die.resize((440, 440), Image.LANCZOS), (36, 36))
    return _finish(im, 6, 0.4)


def emoji_coin() -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.ellipse((50, 70, 462, 482), fill=(150, 100, 30))
    d.ellipse((50, 40, 462, 452), fill=(230, 180, 60), outline=(150, 100, 30), width=14)
    d.ellipse((110, 100, 402, 392), outline=(255, 225, 130), width=10)
    d.polygon(eye_points(256, 246, 100, 52), fill=(150, 100, 30))
    d.ellipse((226, 216, 286, 276), fill=(255, 225, 130))
    d.arc((90, 70, 300, 280), 200, 250, fill=(255, 250, 220), width=16)
    return _finish(im, 10, 0.6)


TIER_COLORS = {
    "bronze": ((205, 127, 50), (120, 70, 30)),
    "silver": ((200, 205, 215), (110, 115, 125)),
    "gold": ((240, 195, 70), (150, 100, 20)),
    "blood": ((200, 20, 30), (90, 0, 6)),
}


def emoji_tier(tier: str) -> Image.Image:
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    main, dark = TIER_COLORS[tier]
    d.polygon([(150, 20), (230, 20), (290, 200), (220, 230)], fill=(120, 14, 20))
    d.polygon([(362, 20), (282, 20), (222, 200), (292, 230)], fill=(160, 20, 28))
    pts = []
    for i in range(16):
        a = math.pi / 8 * i - math.pi / 2
        r = 200 if i % 2 == 0 else 165
        pts.append((256 + r * math.cos(a), 310 + r * math.sin(a)))
    d.polygon(pts, fill=dark)
    d.ellipse((101, 155, 411, 465), fill=main, outline=dark, width=12)
    star(d, 256, 310, 95, dark)
    star(d, 256, 300, 80, (255, 255, 255, 110) if tier != "blood" else (255, 150, 150))
    if tier == "blood":
        d.polygon(drop_points(256, 330, 34), fill=(60, 0, 4))
    return _finish(im, 12 if tier in ("gold", "blood") else 6, 0.7)


EMOJI_BUILDERS = {
    "br_red": lambda: emoji_card("red"),
    "br_black": lambda: emoji_card("black"),
    "br_back": lambda: emoji_card("back"),
    "br_hp": lambda: emoji_hp(True),
    "br_hp_empty": lambda: emoji_hp(False),
    "br_lens": emoji_lens,
    "br_pill": emoji_pill,
    "br_radar": emoji_radar,
    "br_mystery": emoji_mystery,
    "br_hourglass": emoji_hourglass,
    "br_dealer": emoji_dealer,
    "br_skull": emoji_skull,
    "br_crown": emoji_crown,
    "br_chain": emoji_chain,
    "br_x2": lambda: emoji_text("x2", (255, 220, 200), BLOOD),
    "br_invert": emoji_invert,
    "br_mirror": emoji_mirror,
    "br_amulet": emoji_amulet,
    "br_candle": emoji_candle,
    "br_pact": emoji_pact,
    "br_dice": emoji_dice,
    "br_coin": emoji_coin,
    "br_tier_bronze": lambda: emoji_tier("bronze"),
    "br_tier_silver": lambda: emoji_tier("silver"),
    "br_tier_gold": lambda: emoji_tier("gold"),
    "br_tier_blood": lambda: emoji_tier("blood"),
}


# ------------------------------------------------------------------ scene
@lru_cache(maxsize=4)
def background(w: int = W, h: int = H, grain: float = 0.0) -> Image.Image:
    """Bàn gỗ tối, đèn treo đỏ, vignette + hạt nhiễu."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w / 2, h * 0.42
    dist = np.sqrt(((xx - cx) / (w * 0.62)) ** 2 + ((yy - cy) / (h * 0.75)) ** 2)
    light = np.clip(1.0 - dist, 0, 1) ** 1.6
    base = np.zeros((h, w, 3), np.float32)
    base[..., 0] = 10 + 80 * light
    base[..., 1] = 5 + 14 * light
    base[..., 2] = 6 + 14 * light
    # mặt bàn (elip nỉ đỏ rượu)
    table = (((xx - cx) / (w * 0.47)) ** 2 + ((yy - h * 0.72) / (h * 0.42)) ** 2) < 1
    felt = np.stack([38 + 60 * light, 8 + 8 * light, 12 + 8 * light], -1)
    base[table] = felt[table]
    edge = np.abs((((xx - cx) / (w * 0.47)) ** 2 + ((yy - h * 0.72) / (h * 0.42)) ** 2) - 1) < 0.035
    base[edge] = np.array([90, 62, 34], np.float32) * (0.5 + light[edge, None])
    if grain:
        base += np.random.default_rng(13).normal(0, grain, base.shape)
    vign = np.clip(1.25 - np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) * 0.55, 0, 1)
    base *= vign[..., None]
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")


@lru_cache(maxsize=8)
def red_vignette(w: int, h: int) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    a = np.clip((d - 0.55) / 0.75, 0, 1) * 255
    img = np.zeros((h, w, 4), np.uint8)
    img[..., 0] = 200
    img[..., 3] = a.astype(np.uint8)
    return Image.fromarray(img, "RGBA")


def with_alpha(img: Image.Image, a: float) -> Image.Image:
    if a >= 1:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * clamp(a))))
    return out


def heartbeat(t: float, bpm: float = 80) -> float:
    """Đường cong 'thình-thịch' trong khoảng 0..1."""
    ph = (t * bpm / 60) % 1
    a = math.exp(-((ph - 0.05) / 0.05) ** 2)
    b = 0.7 * math.exp(-((ph - 0.25) / 0.05) ** 2)
    return a + b


def place_card(frame: Image.Image, img: Image.Image, cx: float, cy: float, *, scale_x=1.0, scale=1.0, rot=0.0, shadow=True, lift=0.0):
    w = max(1, int(img.width * scale * abs(scale_x)))
    h = max(1, int(img.height * scale))
    c = img.resize((w, h), Image.BICUBIC)
    if rot:
        c = c.rotate(rot, resample=Image.BICUBIC, expand=True)
    if shadow:
        pad = 24
        sh = Image.new("RGBA", (c.width + pad * 2, c.height + pad * 2), (0, 0, 0, 0))
        sh.paste((0, 0, 0, 255), (pad, pad), c.getchannel("A").point(lambda v: int(v * 0.5)))
        sh = sh.filter(ImageFilter.GaussianBlur(5 + lift * 0.25))
        frame.alpha_composite(sh, (int(cx - c.width / 2 - pad + 2 + lift * 0.15), int(cy - c.height / 2 - pad + 4 + lift * 0.3)))
    frame.alpha_composite(c, (int(cx - c.width / 2), int(cy - c.height / 2 - lift)))


def shake_offset(rng: random.Random, amp: float) -> tuple[int, int]:
    return int(rng.uniform(-amp, amp)), int(rng.uniform(-amp, amp))


def caption(frame: Image.Image, text: str, y: int, size: int = 30, color=BONE, glow_color=None):
    shadow_text(frame, (frame.width // 2, y), text, title_font(size), color, glow_color)


def subcaption(frame: Image.Image, text: str, y: int, size: int = 15, color=ASH):
    d = ImageDraw.Draw(frame)
    text_center(d, (frame.width // 2, y), text, body_font(size), color)


def encode_gif(frames: list[Image.Image], durations: list[int] | int, *, loop: bool,
               palette_from: list[Image.Image] | None = None) -> bytes:
    """Nén GIF bằng bảng màu chung để giữ dung lượng nhỏ. palette_from: khung nhất định phải có màu trong bảng."""
    rgb = [f.convert("RGB") for f in frames]
    # bảng màu chung từ vài khung tiêu biểu
    picks = [rgb[int(i * (len(rgb) - 1) / max(1, min(4, len(rgb)) - 1))] for i in range(min(4, len(rgb)))]
    picks += [f.convert("RGB") for f in (palette_from or [])]
    sample = Image.new("RGB", (rgb[0].width, rgb[0].height * len(picks)))
    for i, p in enumerate(picks):
        sample.paste(p, (0, i * rgb[0].height))
    pal = sample.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in rgb]
    buf = io.BytesIO()
    kw = dict(save_all=True, append_images=q[1:], duration=durations, optimize=False, disposal=1)
    if loop:
        kw["loop"] = 0
    q[0].save(buf, "GIF", **kw)
    return buf.getvalue()


# ------------------------------------------------------------------ GIF: hồi hộp
def gif_suspense(seconds: float = 2.4, fps: int = 15) -> bytes:
    """Lá bài úp run rẩy, viền đỏ đập theo nhịp tim. Lặp vô hạn."""
    n = int(seconds * fps)
    rng = random.Random(3)
    back = card("back", 96)
    frames = []
    for i in range(n):
        t = i / fps
        f = background().copy()
        hb = heartbeat(t, 100)
        f.alpha_composite(with_alpha(red_vignette(W, H), 0.35 + 0.65 * hb))
        dx, dy = shake_offset(rng, 1.2 + 2.5 * hb)
        place_card(f, back, W / 2 + dx, H * 0.56 + dy, rot=rng.uniform(-1.5, 1.5) * hb, scale=1 + 0.04 * hb, lift=4)
        dots = "." * (1 + int(t * 2.5) % 3)
        caption(f, "THÌNH THỊCH" if hb > 0.6 else dots, 34, 28, (255, 210, 200) if hb > 0.6 else BONE, BLOOD if hb > 0.6 else None)
        frames.append(f)
    return encode_gif(frames, int(1000 / fps), loop=True)


def gif_reveal(color: str, *, tease: bool = False, inverted: bool = False, fps: int = 16, meta: dict | None = None) -> bytes:
    """Nhấc bài -> rung -> (giả vờ lật) -> lật -> bùng nổ. Phát 1 lần, giữ khung cuối."""
    rng = random.Random(11 if color == "red" else 17)
    back = card("back", 86)
    face = card("red" if color == "red" else "black", 86)
    pre_face = card("black" if color == "red" else "red", 86) if inverted else None
    frames: list[Image.Image] = []
    durs: list[int] = []
    step = int(1000 / fps)

    def add(f, d=step):
        frames.append(f)
        durs.append(d)

    cx, cy = W / 2, H * 0.62
    # 1) nhấc bài lên, tim đập nhanh dần
    for i in range(14):
        t = i / 13
        f = background().copy()
        hb = heartbeat(i / fps, 110 + 40 * t)
        f.alpha_composite(with_alpha(red_vignette(W, H), 0.3 + 0.7 * hb))
        dx, dy = shake_offset(rng, 0.5 + 3.5 * t)
        place_card(f, back, cx + dx, cy + dy, lift=ease_out(t) * 26, scale=1 + 0.12 * ease_out(t))
        caption(f, "..." if i < 7 else "LẬT...", 34, 26)
        add(f)
    # 2) giả vờ: lật nửa chừng rồi đặt xuống
    if tease:
        for i in range(10):
            t = i / 9
            sx = math.cos(math.pi * 0.42 * math.sin(math.pi * t))
            f = background().copy()
            f.alpha_composite(with_alpha(red_vignette(W, H), 0.5))
            place_card(f, back, cx, cy, scale_x=sx, scale=1.12, lift=26)
            caption(f, "KHOAN ĐÃ..." if i > 4 else "...", 34, 26, BONE)
            add(f)
        for i in range(8):
            f = background().copy()
            hb = heartbeat(i / fps, 150)
            f.alpha_composite(with_alpha(red_vignette(W, H), 0.4 + 0.6 * hb))
            dx, dy = shake_offset(rng, 4)
            place_card(f, back, cx + dx, cy + dy, scale=1.12, lift=26)
            caption(f, "THÌNH THỊCH", 34, 28, (255, 210, 200), BLOOD)
            add(f, 90)
    # 3) lật (co theo trục X), lúc mở ra có thể bị đảo chiều
    flip_n = 10
    for i in range(flip_n):
        t = i / (flip_n - 1)
        sx = math.cos(math.pi * t)
        f = background().copy()
        f.alpha_composite(with_alpha(red_vignette(W, H), 0.6))
        img = back if sx > 0 else (pre_face or face)
        place_card(f, img, cx, cy, scale_x=sx, scale=1.12 + 0.1 * math.sin(math.pi * t), lift=26 + 10 * math.sin(math.pi * t))
        add(f, 45)
    if inverted:
        # lá vừa lộ ra thì đổi màu: xoáy + loé sáng
        for i in range(10):
            t = i / 9
            f = background().copy()
            img = pre_face if t < 0.5 else face
            sx = math.cos(math.pi * 2 * t)
            place_card(f, img, cx, cy, scale_x=sx, scale=1.12, lift=26, rot=360 * ease_in_out(t) * 0.0)
            caption(f, "ĐẢO CHIỀU!", 34, 30, (220, 200, 255), (120, 40, 200))
            add(f, 55)
    # 4) bùng nổ / tắt lịm
    impact = sum(durs)
    if color == "red":
        for i in range(22):
            t = i / 21
            f = background().copy()
            flash = max(0.0, 1 - t * 3)
            amp = 14 * (1 - t) ** 2
            dx, dy = shake_offset(rng, amp)
            f.alpha_composite(with_alpha(red_vignette(W, H), 1.0))
            place_card(f, face, cx + dx, cy + dy, scale=1.24 - 0.1 * ease_out(t), lift=26 * (1 - ease_out(t)))
            d = ImageDraw.Draw(f)
            # vết nứt + giọt máu bắn
            r2 = random.Random(5)
            for k in range(9):
                ang = r2.uniform(0, math.tau)
                ln = ease_out(clamp(t * 2.5)) * r2.uniform(60, 170)
                x0, y0 = cx + math.cos(ang) * 60, cy + math.sin(ang) * 75
                d.line((x0, y0, x0 + math.cos(ang) * ln, y0 + math.sin(ang) * ln), fill=(120, 0, 8, 230), width=3)
                bx, by = x0 + math.cos(ang) * ln * 1.15, y0 + math.sin(ang) * ln * 1.15 + 40 * t * t
                rr = r2.uniform(3, 7) * (1 - t * 0.5)
                d.ellipse((bx - rr, by - rr, bx + rr, by + rr), fill=(190, 10, 20))
            if flash > 0:
                f.alpha_composite(Image.new("RGBA", f.size, (255, 40, 30, int(200 * flash))))
            caption(f, "LỜI NGUYỀN", 34 + dy // 2, 40, (255, 225, 215), BLOOD)
            add(f, 45 if i < 8 else 70)
        hold = frames[-1]
        add(hold, 2600)
    else:
        for i in range(20):
            t = i / 19
            f = background().copy()
            dim = Image.new("RGBA", f.size, (0, 0, 0, int(120 * ease_out(t))))
            f.alpha_composite(dim)
            place_card(f, face, cx, cy, scale=1.24 - 0.12 * ease_out(t), lift=26 * (1 - ease_out(t)))
            smoke = Image.new("RGBA", f.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(smoke, "RGBA")
            r2 = random.Random(9)
            for k in range(14):
                ang = r2.uniform(-math.pi, 0)
                dist = 40 + 110 * ease_out(t) * r2.uniform(0.5, 1)
                x, y = cx + math.cos(ang) * dist, cy + math.sin(ang) * dist * 0.5 - 30 * t
                rr = 8 + 22 * t * r2.uniform(0.5, 1)
                d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(150, 150, 160, int(90 * (1 - t) ** 1.5)))
            f.alpha_composite(smoke.filter(ImageFilter.GaussianBlur(7)))
            caption(f, "LÁ TRỐNG", 34, 40, (205, 205, 212), (80, 80, 90))
            add(f, 60)
        add(frames[-1], 2600)
    if meta is not None:
        meta.update(impact=impact, total=sum(durs))
    return encode_gif(frames, durs, loop=False)


def gif_round(reds: int, blacks: int, round_no: int, fps: int = 14, meta: dict | None = None,
              *, hidden: bool = False, event: str | None = None) -> bytes:
    """Nạp bài: lộ màu từng lá -> úp xuống -> xáo trộn. hidden=True (sương mù): chỉ thấy mặt lưng."""
    rng = random.Random(round_no * 31 + reds * 7 + blacks)
    total = reds + blacks
    cw = 46 if total <= 6 else 38
    red, black, back = card("red", cw), card("black", cw), card("back", cw)
    colors = ["red"] * reds + ["black"] * blacks
    gap = cw + 8
    xs = [W / 2 + (i - (total - 1) / 2) * gap for i in range(total)]
    y = H * 0.6
    frames, durs = [], []

    if hidden:
        rng.shuffle(colors)

    def base(title=True):
        f = background().copy()
        if hidden:
            fog = Image.new("RGBA", f.size, (150, 150, 165, 0))
            fd = ImageDraw.Draw(fog, "RGBA")
            for k in range(14):
                fx = (k * 71 + len(frames) * 6) % (W + 120) - 60
                fy = H * 0.5 + math.sin(k * 1.7) * 60
                fd.ellipse((fx - 90, fy - 30, fx + 90, fy + 30), fill=(150, 150, 165, 55))
            f.alpha_composite(fog.filter(ImageFilter.GaussianBlur(14)))
        if title:
            caption(f, f"VÒNG {round_no}", 32, 34, BONE, BLOOD)
        if event:
            subcaption(f, event, H - 22, 15, (255, 200, 150))
        return f

    # lần lượt đặt bài ngửa (sương mù: đặt úp)
    for k in range(total + 1):
        f = base()
        for i in range(k):
            img = back if hidden else (red if colors[i] == "red" else black)
            place_card(f, img, xs[i], y)
        label = f"{total} LÁ  •  ? ĐỎ  •  ? ĐEN" if hidden else f"{reds} ĐỎ  •  {blacks} ĐEN"
        subcaption(f, label, 66, 16, (230, 120, 110))
        frames.append(f)
        durs.append(160)
    f = frames[-1]
    frames.append(f)
    durs.append(1400)
    # úp xuống (lật từng lá)
    for s in range(8):
        t = s / 7
        f = base()
        for i in range(total):
            local = clamp(t * 1.6 - i * 0.6 / total)
            sx = math.cos(math.pi * local)
            img = (red if colors[i] == "red" else black) if (sx > 0 and not hidden) else back
            place_card(f, img, xs[i], y, scale_x=sx)
        subcaption(f, "SƯƠNG MÙ CHE KÍN..." if hidden else "GHI NHỚ ĐI...", 66, 16, ASH)
        frames.append(f)
        durs.append(70)
    # xáo: gom lại giữa rồi bung ra
    for s in range(22):
        t = s / 21
        f = base()
        for i in range(total):
            phase = math.sin(math.pi * t)
            ox = lerp(xs[i], W / 2, phase)
            oy = y + math.sin(t * 9 + i) * 10 * phase
            place_card(f, back, ox + rng.uniform(-2, 2) * phase, oy, rot=math.sin(t * 7 + i * 1.3) * 18 * phase)
        subcaption(f, "XÁO BÀI", 66, 16, ASH)
        frames.append(f)
        durs.append(60)
    frames.append(frames[-1])
    durs.append(1200)
    if meta is not None:
        meta.update(total=sum(durs))
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ GIF: vật phẩm
def gif_item(kind: str, fps: int = 15, meta: dict | None = None) -> bytes:
    rng = random.Random(len(kind))
    frames, durs = [], []
    back = card("back", 90)
    kind, _, variant = kind.partition("_")  # candle_red, dice_6 ...
    names = {
        "lens": "KÍNH SOI", "pill": "THUỐC HỒI PHỤC", "radar": "MÁY DÒ",
        "mystery": "LÁ BÀI BÍ ẨN", "hourglass": "ĐỒNG HỒ CÁT", "mirror": "GƯƠNG PHẢN CHIẾU",
        "amulet": "BÙA HỘ MỆNH", "candle": "NẾN ĐỐT BÀI", "pact": "KHẾ ƯỚC MÁU", "dice": "XÚC XẮC VẬN MỆNH",
    }
    icon = {
        "lens": emoji_lens, "pill": emoji_pill, "radar": emoji_radar,
        "mystery": emoji_mystery, "hourglass": emoji_hourglass, "mirror": emoji_mirror,
        "amulet": emoji_amulet, "candle": emoji_candle, "pact": emoji_pact, "dice": emoji_dice,
    }[kind]().resize((96, 96), Image.LANCZOS)
    n = 30 if kind in ("candle", "dice") else 24
    for i in range(n):
        t = i / (n - 1)
        f = background().copy()
        cx, cy = W / 2, H * 0.58
        if kind == "lens":
            place_card(f, back, cx, cy)
            lx = cx + math.sin(t * math.pi * 2) * 60
            ly = cy - 10 + math.cos(t * math.pi * 2) * 20
            f.alpha_composite(icon, (int(lx - 30), int(ly - 40)))
            if 0.45 < t < 0.65:
                d = ImageDraw.Draw(f)
                star(d, lx - 8, ly - 20, 16, (255, 255, 255))
        elif kind == "pill":
            pulse = heartbeat(t * 1.2, 120)
            hp = emoji_hp(True).resize((int(60 + 22 * pulse), int(60 + 22 * pulse)), Image.LANCZOS)
            f.alpha_composite(hp, (int(cx - hp.width / 2), int(cy - hp.height / 2)))
            f.alpha_composite(icon.rotate(t * 360), (int(cx + 70), int(cy - 60)))
            d = ImageDraw.Draw(f)
            for k in range(6):
                bx = cx + math.sin(k * 2.1) * 90
                by = cy + 60 - ((t * 140 + k * 30) % 140)
                d.text((bx, by), "+", font=title_font(22), fill=(255, 120, 120), anchor="mm")
        elif kind == "radar":
            d = ImageDraw.Draw(f, "RGBA")
            for k in range(4):
                rr = ((t * 2 + k / 4) % 1) * 160
                d.ellipse((cx - rr, cy - rr * 0.6, cx + rr, cy + rr * 0.6), outline=(255, 60, 50, int(220 * (1 - rr / 160))), width=3)
            ang = t * math.tau * 2
            d.line((cx, cy, cx + math.cos(ang) * 150, cy + math.sin(ang) * 90), fill=(255, 90, 80, 200), width=3)
            f.alpha_composite(icon, (int(cx - 48), int(cy - 48)))
        elif kind == "mystery":
            sx = math.cos(t * math.pi * 4)
            img = card("mystery", 90) if sx < 0 else back
            place_card(f, img, cx, cy, scale_x=sx, scale=1 + 0.15 * math.sin(math.pi * t), lift=10)
            d = ImageDraw.Draw(f)
            for k in range(8):
                ang = k / 8 * math.tau + t * 3
                rr = 70 + 20 * math.sin(t * 6 + k)
                star(d, cx + math.cos(ang) * rr, cy + math.sin(ang) * rr * 0.8, 6 + 3 * math.sin(t * 9 + k), (230, 190, 255))
        elif kind == "hourglass":
            big = icon.resize((120, 120), Image.LANCZOS).rotate(180 * ease_in_out(clamp(t * 2.2)), resample=Image.BICUBIC, expand=True)
            f.alpha_composite(big, (int(cx - big.width / 2), int(cy - big.height / 2)))
            if t > 0.5:
                shadow_text(f, (cx, cy + 82), "+30s", title_font(30), (255, 220, 140), (180, 120, 20))
        elif kind == "mirror":
            big = icon.resize((120, 120), Image.LANCZOS)
            f.alpha_composite(big, (int(cx - 60), int(cy - 60)))
            d = ImageDraw.Draw(f, "RGBA")
            # tia đỏ bay tới rồi dội ngược
            k = t * 2 if t < 0.5 else 2 - t * 2
            bx = cx - 200 + 140 * k
            d.line((bx - 40, cy, bx, cy), fill=(255, 40, 40, 230), width=6)
            if t > 0.45:
                star(d, cx - 58, cy, 14 * (1 - abs(t - 0.5) * 2) + 4, (255, 255, 255))
        elif kind == "amulet":
            big = icon.resize((110, 110), Image.LANCZOS)
            pulse = 0.5 + 0.5 * math.sin(t * math.tau * 2)
            ring = Image.new("RGBA", f.size, (0, 0, 0, 0))
            rd = ImageDraw.Draw(ring)
            rr = 70 + 25 * pulse
            rd.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(90, 170, 255, int(160 + 90 * pulse)), width=6)
            f.alpha_composite(ring.filter(ImageFilter.GaussianBlur(3)))
            f.alpha_composite(big, (int(cx - 55), int(cy - 55)))
        elif kind == "candle":
            face = card(variant or "red", 90)
            burn = clamp(t * 1.4 - 0.2)
            place_card(f, back if burn < 0.35 else face, cx + 40, cy, lift=6)
            if burn > 0:  # lửa ăn dần lá bài
                fire = Image.new("RGBA", f.size, (0, 0, 0, 0))
                fd = ImageDraw.Draw(fire)
                edge = cy - 60 + min(burn, 0.85) * 70  # cháy từ mép trên xuống, chừa nửa dưới lộ màu
                for k in range(9):  # lưỡi lửa dọc mép cháy
                    fx = cx + 40 - 40 + k * 10 + rng.uniform(-3, 3)
                    h = rng.uniform(10, 22) * (1 - clamp((burn - 0.8) * 4))
                    if h <= 2:
                        continue
                    fd.polygon(drop_points(fx, edge, h * 0.45), fill=(255, 120, 20, 230))
                    fd.polygon(drop_points(fx, edge + 2, h * 0.25), fill=(255, 235, 140, 255))
                ash = Image.new("RGBA", f.size, (0, 0, 0, 0))
                ImageDraw.Draw(ash).rectangle((cx + 1, cy - 66, cx + 79, edge), fill=(18, 12, 10, 240))  # phần đã thành tro
                f.alpha_composite(ash)
                f.alpha_composite(glow(fire, 5, 1.0))
            f.alpha_composite(icon, (int(cx - 130), int(cy - 40)))
            if t > 0.75:
                lbl = "ĐỎ" if variant == "red" else "ĐEN"
                shadow_text(f, (cx + 40, cy + 92), f"ĐÃ CHÁY: {lbl}", title_font(24), BONE, BLOOD if variant == "red" else ASH)
        elif kind == "pact":
            big = icon.resize((110, 110), Image.LANCZOS).rotate(math.sin(t * 9) * 6)
            f.alpha_composite(big, (int(cx - 55), int(cy - 70)))
            d = ImageDraw.Draw(f)
            for k in range(7):
                dy = ((t * 1.6 + k / 7) % 1) * 90
                dx = cx - 30 + k * 10
                d.polygon(drop_points(dx, cy + 20 + dy, 5), fill=BLOOD)
            if t > 0.55:
                for j, nm in enumerate(("br_lens", "br_mystery")):
                    em = _emoji_small(nm, 40)
                    f.alpha_composite(em, (int(cx + 70 + j * 46), int(cy - 20 - 30 * ease_out(clamp((t - 0.55) * 3)))))
        elif kind == "dice":
            final = int(variant or 6)
            roll_t = clamp(t / 0.7)
            face_n = final if roll_t >= 1 else rng.randint(1, 6)
            sz = int(110 * (1 + 0.25 * math.sin(math.pi * roll_t)))
            die = dice_image(face_n, 256).resize((sz, sz), Image.LANCZOS)
            die = die.rotate((1 - ease_out(roll_t)) * 720, resample=Image.BICUBIC, expand=True)
            bx = cx - 160 + 160 * ease_out(roll_t)
            by = cy - abs(math.sin(roll_t * math.pi * 3)) * 60 * (1 - roll_t)
            f.alpha_composite(die, (int(bx - die.width / 2), int(by - die.height / 2)))
            if roll_t >= 1:
                shadow_text(f, (cx, cy + 92), str(final), title_font(34), (255, 225, 200) if final != 1 else EMBER, BLOOD)
        caption(f, names[kind], 30, 28, BONE, BLOOD)
        frames.append(f)
        durs.append(int(1000 / fps))
    durs[-1] = 1200
    if meta is not None:
        meta.update(total=sum(durs))
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ GIF: phần thưởng
def gif_reward(coins: int, titles: list[tuple[str, str]] | None = None, fps: int = 14,
               meta: dict | None = None) -> bytes:
    """Mưa xu + "+N XU", sau đó (nếu có) huy hiệu "DANH HIỆU MỚI" kèm tên."""
    rng = random.Random(coins)
    frames, durs = [], []
    coin = emoji_coin()
    drops = [(rng.uniform(0, W), rng.uniform(-H, 0), rng.uniform(140, 260), rng.uniform(18, 34), rng.uniform(0, 6))
             for _ in range(26)]
    for i in range(26):
        t = i / 25
        f = background().copy()
        for x0, y0, sp, sz, ph in drops:
            y = y0 + sp * t * 1.8
            if -40 < y < H + 40:
                c = coin.resize((int(sz), int(sz * (0.6 + 0.4 * abs(math.cos(ph + t * 8))))), Image.LANCZOS)
                f.alpha_composite(c, (int(x0), int(y)))
        sc = ease_out(clamp(t * 2.5))
        shadow_text(f, (W // 2, H // 2), f"+{coins} XU", title_font(max(8, int(58 * sc))), (255, 225, 130), (180, 120, 20))
        caption(f, "PHẦN THƯỞNG", 32, 26, BONE, BLOOD)
        frames.append(f)
        durs.append(int(1000 / fps))
    durs[-1] = 1300 if titles else 2600
    for name, tier in titles or []:
        badge = emoji_tier(tier).resize((110, 110), Image.LANCZOS)
        main, _ = TIER_COLORS[tier]
        for i in range(22):
            t = i / 21
            f = background().copy()
            rays = Image.new("RGBA", f.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(rays)
            for k in range(16):  # tia sáng xoay
                a = k / 16 * math.tau + t * 1.5
                d.polygon([(W / 2, H * 0.48), (W / 2 + math.cos(a) * 300, H * 0.48 + math.sin(a) * 300),
                           (W / 2 + math.cos(a + 0.12) * 300, H * 0.48 + math.sin(a + 0.12) * 300)],
                          fill=(*main, 60))
            f.alpha_composite(rays.filter(ImageFilter.GaussianBlur(2)))
            s2 = ease_out(clamp(t * 2.2))
            b = badge.resize((max(1, int(110 * s2)), max(1, int(110 * s2))), Image.LANCZOS)
            f.alpha_composite(b, (int(W / 2 - b.width / 2), int(H * 0.46 - b.height / 2)))
            caption(f, "DANH HIỆU MỚI", 32, 28, BONE, BLOOD)
            if t > 0.35:
                nf = title_font(30)
                while nf.getlength(name.upper()) > W - 30 and nf.size > 14:
                    nf = title_font(nf.size - 2)
                shadow_text(f, (W // 2, H - 38), name.upper(), nf, (255, 235, 200), main)
            frames.append(f)
            durs.append(int(1000 / fps))
        durs[-1] = 2200
    if meta is not None:
        meta.update(total=sum(durs))
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ GIF: kết thúc
def gif_ending(title: str, subtitle: str, dealer_won: bool, fps: int = 14) -> bytes:
    rng = random.Random(1)
    frames, durs = [], []
    icon = (emoji_dealer() if dealer_won else emoji_crown()).resize((120, 120), Image.LANCZOS)
    for i in range(30):
        t = i / 29
        f = background().copy()
        if dealer_won:
            f.alpha_composite(with_alpha(red_vignette(W, H), 0.6 + 0.4 * heartbeat(t * 2, 60)))
        d = ImageDraw.Draw(f, "RGBA")
        for k in range(30):
            x = (k * 53 + t * 200 * (1 + k % 3)) % W
            y = (k * 37 + t * 300 * (1 + k % 2)) % H
            c = (255, 210, 120, 180) if not dealer_won else (200, 20, 30, 150)
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=c)
        s = 0.6 + 0.4 * ease_out(clamp(t * 3))
        ic = icon.resize((int(120 * s), int(120 * s)), Image.LANCZOS)
        f.alpha_composite(ic, (int(W / 2 - ic.width / 2), int(H * 0.47 - ic.height / 2)))
        a = ease_out(clamp(t * 2.5 - 0.3))
        if a > 0:
            caption(f, title, 40, 38, (255, 230, 200) if not dealer_won else (255, 200, 190), BLOOD)
            subcaption(f, subtitle, H - 32, 17, BONE)
        frames.append(f)
        durs.append(int(1000 / fps))
    durs[-1] = 3000
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ board PNG
@dataclass
class SeatView:
    name: str
    hp: int
    max_hp: int
    items: list[str]
    alive: bool
    active: bool
    is_ai: bool
    skip: int = 0
    avatar: Image.Image | None = None
    title: str = ""
    tier: str = ""
    shield: int = 0
    mirror: bool = False


@dataclass
class BoardView:
    round_no: int
    seats: list[SeatView]
    deck_left: int
    last_card: str | None
    double: bool
    invert: bool
    banner: str = ""
    skin: str = "bai"
    chambers: int = 6


@lru_cache(maxsize=32)
def _emoji_small(name: str, size: int) -> Image.Image:
    return EMOJI_BUILDERS[name]().resize((size, size), Image.LANCZOS)


def _avatar_circle(img: Image.Image | None, name: str, size: int, is_ai: bool) -> Image.Image:
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    if is_ai:
        src = Image.new("RGBA", (size, size), (14, 12, 13, 255))
        src.alpha_composite(_emoji_small("br_dealer", size))
    elif img is not None:
        src = img.convert("RGBA").resize((size, size), Image.LANCZOS)
    else:
        src = Image.new("RGBA", (size, size), (60, 20, 24, 255))
        text_center(ImageDraw.Draw(src), (size / 2, size / 2), (name[:1] or "?").upper(), title_font(int(size * 0.55)), BONE)
    out.paste(src, (0, 0), mask)
    return out


def render_board(view: BoardView) -> bytes:
    bw, bh = 800, 450
    f = background(bw, bh, 3.0).copy()
    d = ImageDraw.Draw(f, "RGBA")
    from game.skins import SKINS  # import muộn tránh vòng lặp
    title = "Ổ QUAY" if view.skin == "sung" else SKINS[view.skin].board_title if view.skin in SKINS else "BÀN RỦI"
    shadow_text(f, (bw // 2, 34), f"{title}  ·  VÒNG {view.round_no}", title_font(34), BONE, BLOOD)
    from .theme_art import THEMES
    themed = view.skin in THEMES

    n = view.deck_left
    if themed:
        from .theme_art import board_objects
        objs, last_img, label = board_objects(view.skin, n, view.last_card)
        if objs:
            total_w = len(objs) * 50
            for i, o in enumerate(objs):
                f.alpha_composite(o, (int(bw / 2 - total_w / 2 + i * 50), 128))
        else:
            text_center(d, (bw / 2, 150), label, title_font(26), ASH)
        text_center(d, (bw / 2, 210), label if objs else "", body_font(16), (210, 160, 150))
        if last_img is not None:
            f.alpha_composite(last_img, (bw // 2 + 184, 124))
            text_center(d, (bw / 2 + 210, 190), "vừa mở", body_font(12, False), ASH)
    if view.skin == "sung":
        from .gun_art import cylinder  # import muộn: gun_art phụ thuộc art
        k = max(view.chambers, 1)
        fired = max(0, k - n)
        states = [None if i < fired else "hidden" for i in range(k)]
        f.alpha_composite(cylinder(k, states, 120, angle=fired * math.tau / k), (bw // 2 - 60, 84))
        text_center(d, (bw / 2, 214), f"{n} viên trong ổ" if n else "Ổ ĐÃ TRỐNG", body_font(16), (210, 160, 150))
        if view.last_card:
            em = _emoji_small("br_bullet" if view.last_card == "red" else "br_chamber", 52)
            f.alpha_composite(em, (bw // 2 + 184, 120))
            text_center(d, (bw / 2 + 210, 186), "phát vừa rồi", body_font(12, False), ASH)
    # xấp bài úp ở giữa
    back = card("back", 54)
    if view.skin == "sung" or themed:
        pass
    elif n:
        total_w = min(n, 8) * 22 + 54
        x0 = bw / 2 - total_w / 2 + 27
        for i in range(n):
            place_card(f, back, x0 + i * 22, 150, rot=(i - n / 2) * 1.5, shadow=True)
    else:
        text_center(d, (bw / 2, 150), "HẾT BÀI", title_font(26), ASH)
    if view.skin == "bai":
        text_center(d, (bw / 2, 210), f"{n} lá úp", body_font(16), (210, 160, 150))
    if view.last_card and view.skin == "bai":
        lc = card(view.last_card, 44)
        place_card(f, lc, bw / 2 + 210, 150, rot=12)
        text_center(d, (bw / 2 + 210, 200), "lá vừa lật", body_font(12, False), ASH)
    mods = []
    if view.double:
        mods.append("br_x2")
    if view.invert:
        mods.append("br_invert")
    for i, m in enumerate(mods):
        f.alpha_composite(_emoji_small(m, 48), (int(bw / 2 - 240 + i * 54), 126))

    # ghế ngồi
    k = len(view.seats)
    pw = min(250, (bw - 40) // k - 12)
    ph = 170
    gap = (bw - k * pw) / (k + 1)
    for i, s in enumerate(view.seats):
        x = gap + i * (pw + gap)
        y = bh - ph - 18
        panel = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        pd = ImageDraw.Draw(panel, "RGBA")
        border = EMBER if s.active else (80, 60, 56)
        pd.rounded_rectangle((0, 0, pw - 1, ph - 1), 16, fill=(12, 8, 9, 225), outline=border, width=3 if s.active else 2)
        if s.active:
            g = Image.new("RGBA", (pw + 40, ph + 40), (0, 0, 0, 0))
            ImageDraw.Draw(g).rounded_rectangle((20, 20, pw + 19, ph + 19), 16, outline=EMBER, width=8)
            f.alpha_composite(g.filter(ImageFilter.GaussianBlur(9)), (int(x - 20), int(y - 20)))
        av = _avatar_circle(s.avatar, s.name, 52, s.is_ai)
        panel.alpha_composite(av, (12, 12))
        nf = body_font(17)
        name = s.name
        while nf.getlength(name) > pw - 84 and len(name) > 2:
            name = name[:-2] + "…"
        pd.text((74, 18), name, font=nf, fill=BONE if s.alive else ASH)
        status = "ĐẾN LƯỢT" if s.active else ("NHÀ CÁI" if s.is_ai else (s.title or "người chơi"))
        if s.active and s.title:
            status = f"ĐẾN LƯỢT · {s.title}"
        if s.skip:
            status = "BỊ XIỀNG"
        sf = body_font(12)
        while sf.getlength(status) > pw - 84 and len(status) > 4:
            status = status[:-2] + "…"
        tier_col = TIER_COLORS.get(s.tier, (ASH, ASH))[0] if s.title and not s.active else None
        pd.text((74, 42), status, font=sf, fill=EMBER if s.active else (tier_col or ASH))
        # trạng thái phòng thủ ở góc phải
        guards = (["br_amulet"] if s.shield else []) + (["br_mirror"] if s.mirror else [])
        for j, g in enumerate(guards):
            panel.alpha_composite(_emoji_small(g, 26), (pw - 34 - j * 28, 78))
        # thanh HP
        hs = min(30, (pw - 24) // max(1, s.max_hp) - 2)
        for h in range(s.max_hp):
            em = _emoji_small("br_hp" if h < s.hp else "br_hp_empty", hs)
            panel.alpha_composite(em, (12 + h * (hs + 2), 78))
        # vật phẩm
        isz = min(28, (pw - 24) // 6 - 2)
        for j, it in enumerate(s.items[:6]):
            em = _emoji_small(f"br_{it}", isz)
            panel.alpha_composite(em, (12 + j * (isz + 2), 124))
        if not s.alive:
            dim = Image.new("RGBA", panel.size, (0, 0, 0, 160))
            panel.alpha_composite(dim)
            sk = _emoji_small("br_skull", 72)
            panel.alpha_composite(sk, (pw // 2 - 36, ph // 2 - 36))
        f.alpha_composite(panel, (int(x), int(y)))

    if view.banner:
        shadow_text(f, (bw // 2, 238), view.banner, body_font(18), (255, 200, 190))
    buf = io.BytesIO()
    f.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _register_gun_emojis() -> None:
    from .gun_art import GUN_EMOJIS
    EMOJI_BUILDERS.update(GUN_EMOJIS)
    try:
        from .theme_art import THEME_EMOJIS
    except ImportError:  # theme_art đang được import trước art: nó tự đăng ký ở cuối file
        return
    EMOJI_BUILDERS.update(THEME_EMOJIS)


_register_gun_emojis()
