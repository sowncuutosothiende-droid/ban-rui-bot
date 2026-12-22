"""Ba kiểu bàn mới dùng chung luật Bàn Rủi, chỉ đổi đồ vật và hiệu ứng:
- "ly":  khay ly rượu — LY ĐỘC (lời nguyền) / LY LÀNH.
- "bom": quả bom nhiều dây — DÂY NỔ / DÂY CÂM.
- "hop": chồng rương cổ — RƯƠNG QUỶ / RƯƠNG RỖNG.
Vẽ hoàn toàn bằng code, không máu me."""
from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw, ImageFilter

from .art import (ASH, BLOOD, BONE, BRASS, H, W, _emoji_canvas, _finish, background, caption, clamp, ease_in_out,
                  ease_out, encode_gif, heartbeat, red_vignette, shadow_text, shake_offset, subcaption, title_font,
                  with_alpha)

POISON = (120, 220, 60)
POISON_DK = (60, 120, 30)
WATER = (120, 190, 240)
WINE = (120, 20, 40)
GLASS = (210, 220, 230)
WOOD = (110, 62, 32)
WOOD_DK = (66, 36, 18)
DEMON = (255, 40, 60)
PURPLE = (150, 60, 220)
GOLD = (255, 214, 120)

THEMES = ("ly", "bom", "hop", "bong", "banh")
BALLOON = (170, 60, 200)
COOKIE = (226, 170, 80)
TEXT = {
    # chủ đề: (tiêu đề bàn, chữ khi trúng, chữ khi trượt, phụ đề trượt, chữ hồi hộp, nhãn vòng)
    "ly": ("KHAY LY ĐỘC", "LY ĐỘC!", "LY LÀNH", "...chỉ là nước lã", "UỐNG ĐI...", ("LY ĐỘC", "LY LÀNH", "LY")),
    "bom": ("GỠ BOM", "BÙM!", "DÂY CÂM", "...tách. Không có gì.", "TÍCH... TẮC...", ("DÂY NỔ", "DÂY CÂM", "DÂY")),
    "hop": ("RƯƠNG QUỶ", "CÓ QUỶ!", "RƯƠNG RỖNG", "...chỉ có bụi", "CỌT KẸT...", ("RƯƠNG QUỶ", "RƯƠNG RỖNG", "RƯƠNG")),
    "bong": ("CHÙM BÓNG", "BỤP!", "BÓNG XÌ", "...xì xì xì", "CĂNG... CĂNG...", ("BÓNG NỔ", "BÓNG XÌ", "BÓNG")),
    "banh": ("BÁNH MAY RỦI", "BÁNH NGUYỀN!", "BÁNH MAY", "...tờ giấy trắng trơn", "RẮC... RẮC...",
             ("BÁNH NGUYỀN", "BÁNH MAY", "BÁNH")),
}


def balloon(s: int, scale: float = 1.0, col=BALLOON, pin: float = -1.0, wobble: float = 0.0) -> Image.Image:
    """Quả bóng bay; scale < 1 khi đang xì hơi. pin: -1 ẩn kim, 0..1 kim tiến lại gần."""
    ss = 3
    S = s * ss
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = S * 0.5 + S * 0.04 * math.sin(wobble * 9)
    rw, rh = S * 0.3 * scale, S * 0.36 * scale
    cy = S * 0.42 + (1 - scale) * S * 0.25
    d.line((cx, cy + rh, cx + S * 0.04, S * 0.75, cx - S * 0.03, S * 0.98), fill=(220, 220, 220), width=ss * 2)
    if scale > 0.05:
        d.ellipse((cx - rw, cy - rh, cx + rw, cy + rh), fill=col)
        d.polygon([(cx - S * 0.04, cy + rh + S * 0.03), (cx + S * 0.04, cy + rh + S * 0.03), (cx, cy + rh - S * 0.01)],
                  fill=col)
        d.ellipse((cx - rw * 0.6, cy - rh * 0.7, cx - rw * 0.2, cy - rh * 0.25), fill=(255, 255, 255, 150))
    if pin >= 0:
        px = S * 0.98 - S * 0.25 * ease_in_out(clamp(pin))
        d.line((px, S * 0.42, px + S * 0.3, S * 0.3), fill=(200, 205, 215), width=ss * 3)
        d.ellipse((px + S * 0.27, S * 0.27, px + S * 0.35, S * 0.35), fill=(230, 50, 50))
    return im.resize((s, s), Image.LANCZOS)


def cookie(s: int, crack: float = 0.0, paper=None) -> Image.Image:
    """Bánh may rủi hình bán nguyệt; crack 0..1 tách đôi, paper: màu tờ giấy chui ra."""
    ss = 3
    S = s * ss
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    gap = S * 0.16 * ease_out(clamp(crack))
    if paper is not None and crack > 0:
        w = S * 0.5 * clamp(crack * 1.4)
        d.rectangle((S * 0.5 - w / 2, S * 0.48, S * 0.5 + w / 2, S * 0.6), fill=paper, outline=(120, 100, 80), width=ss)
        if paper == (230, 40, 40) and crack > 0.6:
            d.line((S * 0.46, S * 0.5, S * 0.54, S * 0.58), fill=BONE, width=ss * 2)
            d.line((S * 0.54, S * 0.5, S * 0.46, S * 0.58), fill=BONE, width=ss * 2)
    for side in (-1, 1):
        ox = side * gap
        rot = side * 18 * clamp(crack)
        half = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        hd = ImageDraw.Draw(half)
        box = (S * 0.14, S * 0.24, S * 0.86, S * 0.84)
        a0, a1 = (90, 270) if side < 0 else (270, 450)
        hd.pieslice(box, a0, a1, fill=COOKIE, outline=(160, 110, 40), width=ss * 3)
        hd.arc((S * 0.24, S * 0.4, S * 0.76, S * 0.9), 200 if side < 0 else 270, 270 if side < 0 else 340,
               fill=(170, 120, 50), width=ss * 4)
        half = half.rotate(rot, resample=Image.BICUBIC, center=(S * 0.5, S * 0.54))
        im.alpha_composite(half, (int(ox), 0))
    return im.resize((s, s), Image.LANCZOS)


# ------------------------------------------------------------------ đồ vật
def goblet(s: int, liquid=None, level: float = 0.7, tilt: float = 0.0) -> Image.Image:
    ss = 3
    S = s * ss
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bowl_box = (S * 0.2, -S * 0.22, S * 0.8, S * 0.6)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).chord(bowl_box, 0, 180, fill=255)
    d.chord(bowl_box, 0, 180, fill=(*GLASS, 90))
    if liquid is not None and level > 0:
        top = S * (0.6 - 0.42 * level)
        liq = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(liq).rectangle((0, top, S, S), fill=(*liquid, 235))
        im.paste(liq, (0, 0), Image.composite(liq.getchannel("A"), Image.new("L", (S, S), 0), mask))
    d.arc(bowl_box, 0, 180, fill=(*GLASS, 255), width=ss * 3)
    d.ellipse((S * 0.2, S * 0.15, S * 0.8, S * 0.21), outline=(*GLASS, 255), width=ss * 2)
    d.arc((S * 0.28, -S * 0.12, S * 0.5, S * 0.5), 110, 160, fill=(255, 255, 255, 200), width=ss * 3)
    d.rectangle((S * 0.47, S * 0.58, S * 0.53, S * 0.86), fill=BRASS)
    d.ellipse((S * 0.3, S * 0.84, S * 0.7, S * 0.94), fill=BRASS, outline=(120, 90, 50), width=ss * 2)
    if tilt:  # thêm lề hai bên để ly nghiêng không bị cắt
        pad = Image.new("RGBA", (int(S * 1.7), S), (0, 0, 0, 0))
        pad.alpha_composite(im, (int(S * 0.35), 0))
        im = pad.rotate(tilt, resample=Image.BICUBIC, center=(S * 0.85, S * 0.9))
        return im.resize((int(s * 1.7), s), Image.LANCZOS)
    return im.resize((s, s), Image.LANCZOS)


WIRE_COLS = [(220, 40, 40), (60, 120, 230), (240, 200, 60)]


def bomb(s: int, cut: float = -1.0, spark: float = 0.0, wire=(220, 40, 40), plier: float = -1.0) -> Image.Image:
    """cut: -1 chưa cắt, 0..1 đang tách dây. plier: -1 ẩn kìm, 0 mở .. 1 kẹp."""
    ss = 3
    S = s * ss
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((S * 0.14, S * 0.3, S * 0.78, S * 0.94), fill=(28, 28, 34))
    d.ellipse((S * 0.24, S * 0.38, S * 0.42, S * 0.56), fill=(90, 92, 104))
    d.rectangle((S * 0.38, S * 0.22, S * 0.56, S * 0.34), fill=(70, 70, 80))
    d.rounded_rectangle((S * 0.28, S * 0.56, S * 0.64, S * 0.74), int(S * 0.03), fill=(20, 40, 20), outline=BRASS, width=ss * 2)
    if spark < 0.95:
        d.text((S * 0.46, S * 0.65), "00:0" + str(int(9 * (1 - spark))), anchor="mm",
               font=title_font(int(S * 0.1)), fill=(255, 60, 50))
    # dây: từ nắp bom vòng sang phải
    gap = 0 if cut < 0 else S * 0.06 * ease_out(cut)
    pts = [(S * 0.5, S * 0.24), (S * 0.62, S * 0.12), (S * 0.78, S * 0.14), (S * 0.86, S * 0.3)]
    for k, col in enumerate(WIRE_COLS if wire is None else [wire]):
        off = k * S * 0.03
        seg = [(x + off, y + off) for x, y in pts]
        if cut < 0:
            d.line(seg, fill=col, width=ss * 5, joint="curve")
        else:
            d.line(seg[:2] + [(seg[2][0] - gap, seg[2][1] - gap * 0.3)], fill=col, width=ss * 5, joint="curve")
            d.line([(seg[2][0] + gap, seg[2][1] + gap * 0.6), seg[3]], fill=col, width=ss * 5)
    if plier >= 0:
        cx, cy = S * 0.78, S * 0.14
        a = 0.5 * (1 - plier)
        for sgn in (-1, 1):
            ang = math.pi * 0.75 + sgn * a
            ex, ey = cx + math.cos(ang) * S * 0.36, cy - math.sin(ang) * S * 0.36 + S * 0.2
            d.line((cx, cy, ex, ey), fill=(170, 175, 185), width=ss * 6)
            d.line((ex, ey, ex - S * 0.05, ey + S * 0.12), fill=(200, 50, 50), width=ss * 9)
    if spark > 0:
        sp = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sp)
        r = S * 0.08 * spark
        sd.ellipse((S * 0.78 - r, S * 0.14 - r, S * 0.78 + r, S * 0.14 + r), fill=(255, 230, 120, 230))
        im.alpha_composite(sp.filter(ImageFilter.GaussianBlur(ss * 2)))
    return im.resize((s, s), Image.LANCZOS)


def chest(s: int, lid: float = 0.0, inside=None, eyes: float = 0.0) -> Image.Image:
    ss = 3
    S = s * ss
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if lid > 0:  # miệng rương lộ ra
        d.rectangle((S * 0.14, S * 0.44, S * 0.86, S * 0.52), fill=(10, 6, 8))
        if inside is not None:
            g = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            gd = ImageDraw.Draw(g)
            gd.ellipse((S * 0.2, S * (0.46 - 0.4 * lid), S * 0.8, S * 0.56), fill=(*inside, int(200 * lid)))
            im.alpha_composite(g.filter(ImageFilter.GaussianBlur(ss * 8)))
        if eyes > 0:
            for x in (0.4, 0.6):
                d.ellipse((S * (x - 0.05), S * 0.42, S * (x + 0.05), S * (0.42 + 0.05 * eyes)), fill=DEMON)
    d.rounded_rectangle((S * 0.12, S * 0.5, S * 0.88, S * 0.88), int(S * 0.04), fill=WOOD, outline=WOOD_DK, width=ss * 3)
    for x in (0.26, 0.74):
        d.rectangle((S * (x - 0.03), S * 0.5, S * (x + 0.03), S * 0.88), fill=BRASS)
    # nắp: đóng = nằm trên; mở = dựng ngược ra sau
    h = S * 0.22 * (1 - lid) + S * 0.04
    top = S * 0.5 - h
    back = S * 0.5 - S * 0.3 * lid
    d.polygon([(S * 0.12, S * 0.5), (S * 0.88, S * 0.5), (S * 0.86, top if lid < 0.5 else back),
               (S * 0.14, top if lid < 0.5 else back)], fill=(130, 74, 38), outline=WOOD_DK)
    if lid < 0.5:
        d.chord((S * 0.12, top - S * 0.1, S * 0.88, top + S * 0.12), 180, 360, fill=(130, 74, 38))
    d.rounded_rectangle((S * 0.44, S * 0.5, S * 0.56, S * 0.62), int(S * 0.02), fill=BRASS)
    d.ellipse((S * 0.48, S * 0.54, S * 0.52, S * 0.58), fill=(40, 20, 10))
    return im.resize((s, s), Image.LANCZOS)


def token(theme: str, state: str, s: int) -> Image.Image:
    """state: 'red' / 'black' / 'hidden' — đồ vật nhỏ cho bàn chơi và GIF chia vòng."""
    if theme == "ly":
        return goblet(s, {"red": POISON, "black": WATER, "hidden": WINE}[state], 0.7)
    if theme == "bom":
        col = {"red": (230, 40, 40), "black": (150, 150, 160), "hidden": (230, 190, 60)}[state]
        im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((s * 0.12, s * 0.12, s * 0.88, s * 0.88), fill=(28, 26, 30), outline=col, width=max(2, s // 14))
        d.line((s * 0.3, s * 0.62, s * 0.5, s * 0.36, s * 0.7, s * 0.62), fill=col, width=max(3, s // 9), joint="curve")
        if state == "red":
            d.ellipse((s * 0.58, s * 0.24, s * 0.78, s * 0.44), fill=(255, 210, 90))
        if state == "black":
            d.line((s * 0.44, s * 0.38, s * 0.56, s * 0.5), fill=(28, 26, 30), width=max(3, s // 9))
        return im
    if theme == "bong":
        if state == "red":  # bóng nổ: mảnh vụn hình sao
            im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            pts = []
            for k in range(16):
                r = s * (0.42 if k % 2 == 0 else 0.18)
                a = k / 16 * math.tau
                pts.append((s / 2 + math.cos(a) * r, s * 0.46 + math.sin(a) * r))
            d.polygon(pts, fill=(230, 50, 60))
            return im
        return balloon(s, 0.45 if state == "black" else 1.0, (150, 150, 160) if state == "black" else BALLOON)
    if theme == "banh":
        return cookie(s, 0.0 if state == "hidden" else 0.8, None if state == "hidden" else
                      ((230, 40, 40) if state == "red" else (245, 240, 230)))
    lid, inside, eyes = {"red": (0.8, PURPLE, 1.0), "black": (0.8, (120, 110, 100), 0.0), "hidden": (0.0, None, 0.0)}[state]
    return chest(s, lid, inside, eyes)


RING = {"red": (230, 40, 40), "black": (150, 150, 160), "hidden": (200, 160, 70)}


def badge(theme: str, state: str, s: int) -> Image.Image:
    """Đồ vật trong vòng tròn màu (đỏ = trúng, xám = trượt, vàng = còn úp) — nhìn nhỏ vẫn phân biệt được."""
    if theme == "bom":
        return token(theme, state, s)
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((s * 0.04, s * 0.04, s * 0.96, s * 0.96), fill=(28, 22, 26), outline=RING[state], width=max(2, s // 14))
    inner = token(theme, state, int(s * 0.74))
    im.alpha_composite(inner, (int(s * 0.13), int(s * 0.11)))
    if state == "red":
        d.ellipse((s * 0.62, s * 0.06, s * 0.92, s * 0.36), fill=(230, 40, 40))
        d.line((s * 0.7, s * 0.14, s * 0.84, s * 0.28), fill=BONE, width=max(2, s // 16))
        d.line((s * 0.84, s * 0.14, s * 0.7, s * 0.28), fill=BONE, width=max(2, s // 16))
    return im


# ------------------------------------------------------------------ hiệu ứng
def _burst(f: Image.Image, x: float, y: float, r: float, col, a: float) -> None:
    layer = Image.new("RGBA", f.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse((x - r, y - r, x + r, y + r), fill=(*col, int(200 * a)))
    d.ellipse((x - r * 0.5, y - r * 0.5, x + r * 0.5, y + r * 0.5), fill=(255, 250, 230, int(230 * a)))
    f.alpha_composite(layer.filter(ImageFilter.GaussianBlur(10)))


def _bubbles(f: Image.Image, x: float, y: float, t: float, col, seed: int, n: int = 14) -> None:
    rng = random.Random(seed)
    layer = Image.new("RGBA", f.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(n):
        dx, sp, r = rng.uniform(-60, 60), rng.uniform(60, 140), rng.uniform(4, 11)
        px, py = x + dx * t, y - sp * t
        a = int(220 * (1 - t))
        d.ellipse((px - r, py - r, px + r, py + r), fill=(*col, max(0, a)), outline=(255, 255, 255, max(0, a // 2)))
    f.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1)))


def _debris(f: Image.Image, x: float, y: float, t: float, seed: int) -> None:
    rng = random.Random(seed)
    d = ImageDraw.Draw(f)
    for _ in range(18):
        a, sp = rng.uniform(0, math.tau), rng.uniform(80, 220)
        px, py = x + math.cos(a) * sp * t, y + math.sin(a) * sp * t + 60 * t * t
        r = 4 * (1 - t) + 1
        d.ellipse((px - r, py - r, px + r, py + r), fill=(255, int(160 + 80 * (1 - t)), 60))


def _smoke(f: Image.Image, x: float, y: float, t: float, col, seed: int, amount: float = 1.0) -> None:
    rng = random.Random(seed)
    layer = Image.new("RGBA", f.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(12):
        dx, dy, r = rng.uniform(-70, 70), rng.uniform(-50, 0), rng.uniform(12, 26)
        px, py = x + dx * t, y + dy * t - 30 * t
        a = int(150 * amount * (1 - t))
        d.ellipse((px - r * (1 + t), py - r * (1 + t), px + r * (1 + t), py + r * (1 + t)), fill=(*col, max(0, a)))
    f.alpha_composite(layer.filter(ImageFilter.GaussianBlur(8)))


# ------------------------------------------------------------------ cảnh chính
def _place(f: Image.Image, obj: Image.Image, cx: float, cy: float, dx: int = 0, dy: int = 0) -> None:
    sh = Image.new("RGBA", (obj.width + 40, obj.height + 40), (0, 0, 0, 0))
    sh.paste((0, 0, 0, 255), (20, 20), obj.getchannel("A").point(lambda v: int(v * 0.45)))
    sh = sh.filter(ImageFilter.GaussianBlur(6))
    x0, y0 = int(cx - obj.width / 2 + dx), int(cy - obj.height / 2 + dy)
    f.alpha_composite(sh, (x0 - 16, y0 - 10))
    f.alpha_composite(obj, (x0, y0))


def _object(theme: str, p: float, red: bool | None, after: float) -> Image.Image:
    """p: tiến độ hành động 0..1 (nghiêng ly / kìm kẹp / mở nắp). red=None khi chưa biết."""
    size = 190
    if theme == "ly":
        col = WINE if red is None or after <= 0 else (POISON if red else WATER)
        return goblet(size, col, 0.75 - 0.5 * clamp(p), -38 * ease_in_out(clamp(p)))
    if theme == "bom":
        cut = -1.0 if p < 1 else clamp(after * 3)
        spark = 0.0 if not red or after <= 0 else min(1.0, after * 4)
        return bomb(size, cut, spark, WIRE_COLS[0], plier=clamp(p))
    if theme == "bong":
        if after <= 0:
            return balloon(size, 1.0 + 0.04 * clamp(p), pin=clamp(p), wobble=p)
        if red:
            return balloon(size, 0.0, pin=1.0)
        return balloon(size, 1.0 - 0.55 * ease_out(clamp(after * 1.5)), (150, 150, 160), pin=1.0, wobble=after * 3)
    if theme == "banh":
        if after <= 0:
            return cookie(size, 0.05 * clamp(p))
        return cookie(size, 0.05 + 0.95 * ease_out(clamp(after * 2)), (230, 40, 40) if red else (245, 240, 230))
    lid = 0.12 * clamp(p) if after <= 0 else 0.12 + 0.88 * ease_out(clamp(after * 2.5))
    inside = None if after <= 0 else (PURPLE if red else (130, 120, 110))
    return chest(size, lid, inside, eyes=clamp(after * 3) if red else 0)


def _confetti(f: Image.Image, x: float, y: float, t: float, seed: int) -> None:
    rng = random.Random(seed)
    d = ImageDraw.Draw(f)
    for _ in range(26):
        a, sp = rng.uniform(0, math.tau), rng.uniform(60, 200)
        px, py = x + math.cos(a) * sp * t, y + math.sin(a) * sp * t + 90 * t * t
        col = rng.choice([(230, 50, 60), BALLOON, (255, 200, 80), (240, 240, 240)])
        w = 5 * (1 - t * 0.6)
        d.polygon([(px, py), (px + w, py + w * 0.4), (px + w * 0.6, py + w * 1.4)], fill=col)


def gif_theme_suspense(theme: str, seconds: float = 2.4, fps: int = 15) -> bytes:
    n = int(seconds * fps)
    rng = random.Random(11)
    frames = []
    word = TEXT[theme][4]
    for i in range(n):
        t = i / fps
        f = background().copy()
        hb = heartbeat(t, 104)
        f.alpha_composite(with_alpha(red_vignette(W, H), 0.3 + 0.6 * hb))
        dx, dy = shake_offset(rng, 0.8 + 2.2 * hb)
        _place(f, _object(theme, 0.25 * math.sin(t * 4) ** 2, None, 0), W / 2, H * 0.6, dx, dy)
        caption(f, word if i % 10 < 6 else "...", 30, 26, BONE, BLOOD if hb > 0.6 else None)
        frames.append(f)
    return encode_gif(frames, int(1000 / fps), loop=True)


def gif_theme_reveal(theme: str, red: bool, *, tease: bool = False, inverted: bool = False, fps: int = 16,
                     meta: dict | None = None) -> bytes:
    rng = random.Random((7 if red else 13) + len(theme))
    frames: list[Image.Image] = []
    durs: list[int] = []
    step = int(1000 / fps)
    cx, cy = W / 2, H * 0.6
    _, hit, miss, miss_sub, _, _ = TEXT[theme]

    def scene(p: float, after: float = 0.0, *, shake: float = 0, text: str = "", col=BONE, glow=None, sub: str = "",
              vign: float = 0.0) -> Image.Image:
        f = background().copy()
        if vign:
            f.alpha_composite(with_alpha(red_vignette(W, H), clamp(vign)))
        dx, dy = shake_offset(rng, shake)
        _place(f, _object(theme, p, red if after > 0 else None, after), cx, cy, dx, dy)
        if after > 0 and red:
            if theme == "ly":
                _bubbles(f, cx, cy - 40, after, POISON, 3)
                _smoke(f, cx, cy - 60, after, POISON_DK, 4, 0.8)
            elif theme == "bom":
                if after < 0.45:
                    _burst(f, cx + 50, cy - 70, 60 + 260 * after, (255, 150, 40), 1 - after * 1.6)
                _debris(f, cx, cy - 30, after, 5)
                _smoke(f, cx, cy - 40, after, (90, 85, 80), 6, 1.0)
            elif theme == "bong":
                if after < 0.3:
                    _burst(f, cx, cy - 20, 40 + 200 * after, (255, 200, 200), 1 - after * 3)
                _confetti(f, cx, cy - 20, after, 12)
            elif theme == "banh":
                _burst(f, cx, cy, 20 + 90 * after, (220, 30, 40), 0.7 * (1 - after))
                _smoke(f, cx, cy - 30, after, (90, 20, 30), 14, 0.8)
            else:
                _burst(f, cx, cy - 30, 30 + 120 * after, PURPLE, 0.8 * (1 - after))
                _smoke(f, cx, cy - 40, after, (80, 30, 110), 8, 0.9)
        elif after > 0:
            if theme == "ly":
                _bubbles(f, cx, cy - 40, after, WATER, 9, 6)
            elif theme == "bong":
                _smoke(f, cx + 10, cy + 20, after, (200, 200, 210), 15, 0.25)
            else:
                _smoke(f, cx, cy - 30, after, (150, 145, 140), 10, 0.35)
        if text:
            shadow_text(f, (W // 2, 40), text, title_font(40), col, glow)
        if sub:
            subcaption(f, sub, H - 20, 15, ASH)
        return f

    def add(f: Image.Image, ms: int = step) -> None:
        frames.append(f)
        durs.append(ms)

    for i in range(10):            # bắt đầu hành động
        add(scene(0.7 * ease_in_out(i / 9), shake=1 + i * 0.15, vign=0.3))
    if tease:
        for i in range(6):
            add(scene(0.7 - 0.4 * ease_out(i / 5), shake=2, vign=0.5))
        add(scene(0.3, text="KHOAN ĐÃ...", vign=0.6), 900)
        for i in range(6):
            add(scene(0.3 + 0.4 * ease_in_out(i / 5), shake=2.5, vign=0.5))
    if inverted:
        add(scene(0.7, text="ĐẢO CHIỀU!", col=(200, 170, 255), glow=(90, 40, 160), vign=0.4), 800)
    for i in range(8):             # nín thở
        hb = heartbeat(i / fps, 140)
        add(scene(0.7 + 0.3 * (i / 7), shake=3 * hb, vign=0.4 + 0.4 * hb))
    impact = sum(durs)
    if red:
        f = scene(1, 0.02, shake=10, vign=0.9)
        f.alpha_composite(Image.new("RGBA", f.size, (255, 255, 255, 120)))
        add(f, 60)
        for i in range(18):
            a = (i + 1) / 18
            add(scene(1, a, shake=max(0, 9 - i), text=hit, col=(255, 150, 130), glow=BLOOD, vign=0.85 - i * 0.02))
    else:
        for i in range(16):
            a = (i + 1) / 16
            add(scene(1, a, shake=max(0, 2 - i * 0.4), text=miss, col=(200, 210, 220), sub=miss_sub))
    durs[-1] = 1800
    if meta is not None:
        meta.update(total=sum(durs), impact=impact)
    return encode_gif(frames, durs, loop=False)


def gif_theme_round(theme: str, reds: int, blacks: int, round_no: int, fps: int = 14, meta: dict | None = None,
                    *, hidden: bool = False, event: str | None = None) -> bytes:
    """Bày đồ vật ra cho cả bàn xem màu -> úp/che lại -> tráo chỗ."""
    n = reds + blacks
    rng = random.Random(round_no * 31 + reds * 7 + blacks)
    order = ["red"] * reds + ["black"] * blacks
    rng.shuffle(order)
    red_lbl, black_lbl, unit = TEXT[theme][5]
    size = max(34, min(64, int((W - 40) / max(n, 1)) - 6))
    gap = size + 6
    x0 = W / 2 - (n - 1) * gap / 2
    y = H * 0.6
    icons = {st: badge(theme, st, size) for st in ("red", "black", "hidden")}
    frames: list[Image.Image] = []
    durs: list[int] = []

    def base() -> Image.Image:
        f = background().copy()
        caption(f, f"VÒNG {round_no}", 30, 32, BONE, BLOOD)
        if event:
            subcaption(f, event, H - 18, 15, (255, 200, 150))
        return f

    label = f"{n} {unit}  •  ? {red_lbl}" if hidden else f"{reds} {red_lbl}  •  {blacks} {black_lbl}"
    for k in range(n + 1):
        f = base()
        for i in range(k):
            st = "hidden" if hidden else order[i]
            f.alpha_composite(icons[st], (int(x0 + i * gap - size / 2), int(y - size / 2)))
        subcaption(f, label, 62, 16, (230, 120, 110))
        frames.append(f)
        durs.append(220)
    durs[-1] = 1500
    pos = [x0 + i * gap for i in range(n)]
    for _ in range(min(4, max(1, n // 2))):  # tráo vài cặp
        a, b = rng.sample(range(n), 2) if n >= 2 else (0, 0)
        pa, pb = pos[a], pos[b]
        for j in range(8):
            t = ease_in_out(j / 7)
            f = base()
            for i in range(n):
                xx, yy = pos[i], y
                if i == a:
                    xx, yy = pa + (pb - pa) * t, y - 26 * math.sin(t * math.pi)
                elif i == b:
                    xx, yy = pb + (pa - pb) * t, y + 26 * math.sin(t * math.pi)
                f.alpha_composite(icons["hidden"], (int(xx - size / 2), int(yy - size / 2)))
            subcaption(f, "TRÁO...", 62, 16, ASH)
            frames.append(f)
            durs.append(55)
        pos[a], pos[b] = pb, pa
    frames.append(frames[-1])
    durs.append(1000)
    if meta is not None:
        meta.update(total=sum(durs))
    return encode_gif(frames, durs, loop=False, palette_from=[frames[n]])


def board_objects(theme: str, left: int, last: str | None) -> tuple[list[Image.Image], Image.Image | None, str]:
    """Cho render_board: các đồ vật còn úp, đồ vừa lộ, và dòng chữ."""
    unit = TEXT[theme][5][2]
    hidden = [badge(theme, "hidden", 46) for _ in range(min(left, 8))]
    last_img = badge(theme, last, 52) if last else None
    return hidden, last_img, (f"{left} {unit.lower()} còn lại" if left else f"HẾT {unit}")


# ------------------------------------------------------------------ emoji
def _emoji(img_fn):
    def build():
        im, _ = _emoji_canvas()
        o = img_fn(480)
        im.alpha_composite(o, (16, 16))
        return _finish(im, 6, 0.5)
    return build


THEME_EMOJIS = {
    "br_ly": _emoji(lambda s: goblet(s, WINE, 0.7)),
    "br_ly_doc": _emoji(lambda s: badge("ly", "red", s)),
    "br_ly_lanh": _emoji(lambda s: badge("ly", "black", s)),
    "br_bom": _emoji(lambda s: bomb(s, wire=None)),
    "br_day_no": _emoji(lambda s: badge("bom", "red", s)),
    "br_day_cam": _emoji(lambda s: badge("bom", "black", s)),
    "br_hop": _emoji(lambda s: chest(s)),
    "br_hop_quy": _emoji(lambda s: badge("hop", "red", s)),
    "br_hop_rong": _emoji(lambda s: badge("hop", "black", s)),
    "br_bong": _emoji(lambda s: balloon(s)),
    "br_bong_no": _emoji(lambda s: badge("bong", "red", s)),
    "br_bong_xi": _emoji(lambda s: badge("bong", "black", s)),
    "br_banh": _emoji(lambda s: cookie(s)),
    "br_banh_nguyen": _emoji(lambda s: badge("banh", "red", s)),
    "br_banh_may": _emoji(lambda s: badge("banh", "black", s)),
}


def _register() -> None:
    from .art import EMOJI_BUILDERS
    EMOJI_BUILDERS.update(THEME_EMOJIS)


_register()
