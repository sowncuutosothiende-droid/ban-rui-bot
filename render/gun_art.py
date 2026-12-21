"""Bàn "Ổ Quay": khẩu súng ổ quay cách điệu bắn đạn nguyền (không vẽ người, không máu me).
Ổ quay 5–6 ngăn: ĐẠN THẬT (lời nguyền) hoặc Ổ TRỐNG. Mọi hình vẽ bằng code."""
from __future__ import annotations

import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

from .art import (ASH, BLOOD, BONE, BRASS, EMBER, H, W, _emoji_canvas, _finish, background, caption, clamp,
                  ease_in_out, ease_out, encode_gif, heartbeat, red_vignette, shadow_text, shake_offset,
                  subcaption, title_font, with_alpha)

STEEL = (70, 72, 82)
STEEL_HI = (150, 154, 168)
STEEL_DK = (28, 29, 34)
WOOD = (104, 50, 28)
WOOD_DK = (66, 30, 16)
GOLD = (255, 214, 120)


# ------------------------------------------------------------------ khẩu súng (nhìn ngang, nòng hướng phải)
@lru_cache(maxsize=48)
def revolver(w: int = 260, hammer: float = 0.0, spin: int = 0) -> Image.Image:
    """hammer: 0 = búa hạ, 1 = lên cò. spin: pha xoay của rãnh ổ quay (0..5)."""
    ss = 4
    S = w * ss / 400
    im = Image.new("RGBA", (int(400 * S), int(210 * S)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def P(*pts):
        return [(x * S, y * S) for x, y in pts]

    def R(x0, y0, x1, y1):
        return (x0 * S, y0 * S, x1 * S, y1 * S)

    lw = max(1, int(2.2 * S))
    # báng gỗ
    d.polygon(P((112, 100), (150, 108), (142, 200), (88, 196), (80, 176)), fill=WOOD, outline=WOOD_DK, width=lw)
    for k in range(5):  # vân chống trượt
        y = 128 + k * 13
        d.line(P((96 + k * 1.5, y), (138 - k * 1.2, y + 8)), fill=WOOD_DK, width=lw)
        d.line(P((96 + k * 1.5, y + 8), (138 - k * 1.2, y)), fill=WOOD_DK, width=lw)
    d.ellipse(R(112, 150, 124, 162), fill=BRASS)  # đinh tán
    # khung + vòm cò
    d.polygon(P((104, 62), (208, 58), (212, 122), (176, 126), (150, 112), (112, 104)), fill=STEEL, outline=STEEL_DK, width=lw)
    d.arc(R(146, 104, 196, 154), 0, 180, fill=STEEL_DK, width=int(6 * S))
    d.arc(R(146, 104, 196, 154), 0, 180, fill=STEEL, width=int(3.5 * S))
    d.line(P((166, 112), (170, 124), (164, 136)), fill=STEEL_DK, width=int(5 * S), joint="curve")  # cò
    # nòng + ống tống vỏ
    d.rectangle(R(204, 62, 384, 84), fill=STEEL, outline=STEEL_DK, width=lw)
    d.rectangle(R(204, 58, 380, 63), fill=STEEL_HI)
    d.rectangle(R(208, 84, 330, 96), fill=STEEL_DK)
    d.rectangle(R(210, 86, 326, 92), fill=STEEL)
    d.polygon(P((364, 58), (372, 50), (378, 58)), fill=STEEL_DK)  # đầu ruồi
    d.rectangle(R(380, 64, 388, 82), fill=STEEL_DK)  # miệng nòng
    # ổ quay
    d.rounded_rectangle(R(132, 64, 204, 118), int(8 * S), fill=(88, 90, 102), outline=STEEL_DK, width=lw)
    for k in range(4):
        x = 140 + ((k * 18 + spin * 6) % 66)
        d.rounded_rectangle(R(x, 70, x + 7, 112), int(3 * S), fill=STEEL_DK)
    d.line(P((134, 74), (202, 74)), fill=STEEL_HI, width=lw)
    # búa
    ang = -35 * hammer
    cx, cy = 112 * S, 66 * S
    pts = [(0, 0), (-10, -24), (-20, -30), (-14, -16), (-6, 4)]
    rot = [(cx + (x * math.cos(math.radians(ang)) - y * math.sin(math.radians(ang))) * S,
            cy + (x * math.sin(math.radians(ang)) + y * math.cos(math.radians(ang))) * S) for x, y in pts]
    d.polygon(rot, fill=STEEL, outline=STEEL_DK, width=lw)
    # chữ khắc
    d.line(P((222, 72), (300, 72)), fill=(110, 112, 124), width=max(1, int(S)))
    out = im.resize((w, int(w * 210 / 400)), Image.LANCZOS)
    return out


def muzzle(w: int) -> tuple[float, float]:
    """Toạ độ miệng nòng trên ảnh revolver(w)."""
    return 390 * w / 400, 73 * w / 400


def _flash(f: Image.Image, x: float, y: float, s: float, rng: random.Random) -> None:
    layer = Image.new("RGBA", f.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for k in range(9):
        a = k / 9 * math.tau + rng.uniform(-0.2, 0.2)
        r = s * rng.uniform(0.6, 1.2) * (1.6 if abs(math.cos(a)) > 0.8 and math.cos(a) > 0 else 1)
        d.polygon([(x, y), (x + math.cos(a - 0.18) * r * 0.4, y + math.sin(a - 0.18) * r * 0.4),
                   (x + math.cos(a) * r, y + math.sin(a) * r),
                   (x + math.cos(a + 0.18) * r * 0.4, y + math.sin(a + 0.18) * r * 0.4)], fill=(255, 200, 90, 235))
    d.ellipse((x - s * 0.35, y - s * 0.35, x + s * 0.35, y + s * 0.35), fill=(255, 250, 220, 255))
    f.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.2)))
    f.alpha_composite(layer.filter(ImageFilter.GaussianBlur(8)))


def _smoke(f: Image.Image, x: float, y: float, t: float, amount: float, rng_seed: int) -> None:
    rng = random.Random(rng_seed)
    layer = Image.new("RGBA", f.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(10):
        dx, dy, r = rng.uniform(0, 70), rng.uniform(-30, 10), rng.uniform(8, 18)
        px, py = x + dx * t, y + dy * t - 20 * t
        a = int(120 * amount * (1 - t))
        d.ellipse((px - r * (1 + t), py - r * (1 + t), px + r * (1 + t), py + r * (1 + t)), fill=(170, 165, 160, max(0, a)))
    f.alpha_composite(layer.filter(ImageFilter.GaussianBlur(7)))


def _place_gun(f: Image.Image, gun: Image.Image, cx: float, cy: float, rot: float = 0.0, dx: int = 0, dy: int = 0) -> tuple[float, float]:
    g = gun.rotate(rot, resample=Image.BICUBIC, expand=True) if rot else gun
    sh = Image.new("RGBA", (g.width + 40, g.height + 40), (0, 0, 0, 0))
    sh.paste((0, 0, 0, 255), (20, 20), g.getchannel("A").point(lambda v: int(v * 0.5)))
    sh = sh.filter(ImageFilter.GaussianBlur(6))
    x0, y0 = int(cx - g.width / 2 + dx), int(cy - g.height / 2 + dy)
    f.alpha_composite(sh, (x0 - 20 + 4, y0 - 20 + 10))
    f.alpha_composite(g, (x0, y0))
    mx, my = muzzle(gun.width)
    # xoay toạ độ miệng nòng theo góc nghiêng
    ox, oy = mx - gun.width / 2, my - gun.height / 2
    a = math.radians(-rot)
    return (x0 + g.width / 2 + ox * math.cos(a) - oy * math.sin(a), y0 + g.height / 2 + ox * math.sin(a) + oy * math.cos(a))


# ------------------------------------------------------------------ GIF: hồi hộp (lên cò từ từ)
def gif_gun_suspense(seconds: float = 2.4, fps: int = 15) -> bytes:
    n = int(seconds * fps)
    rng = random.Random(5)
    frames = []
    for i in range(n):
        t = i / fps
        f = background().copy()
        hb = heartbeat(t, 104)
        f.alpha_composite(with_alpha(red_vignette(W, H), 0.3 + 0.6 * hb))
        cock = clamp(t / (seconds * 0.8))
        gun = revolver(290, round(ease_in_out(cock) * 8) / 8, i % 6)
        dx, dy = shake_offset(rng, 0.8 + 2.2 * hb)
        _place_gun(f, gun, W / 2, H * 0.58, rot=2 * math.sin(t * 3), dx=dx, dy=dy)
        caption(f, "CÁCH... CÁCH..." if i % 10 < 6 else "...", 30, 26, BONE, BLOOD if hb > 0.6 else None)
        frames.append(f)
    return encode_gif(frames, int(1000 / fps), loop=True)


# ------------------------------------------------------------------ GIF: bóp cò
def gif_gun_reveal(live: bool, *, tease: bool = False, inverted: bool = False, fps: int = 16,
                   meta: dict | None = None) -> bytes:
    rng = random.Random(23 if live else 29)
    frames, durs = [], []
    step = int(1000 / fps)
    cx, cy = W / 2 - 30, H * 0.6

    def scene(hammer: float, *, shake: float = 0, flash: float = 0, smoke_t: float = -1, text: str = "",
              text_col=BONE, glow=None, sub: str = "", red: float = 0.0) -> Image.Image:
        f = background().copy()
        if red:
            f.alpha_composite(with_alpha(red_vignette(W, H), red))
        dx, dy = shake_offset(rng, shake)
        mx, my = _place_gun(f, revolver(300, hammer), cx, cy, rot=-4 * flash, dx=dx, dy=dy)
        if flash > 0:
            _flash(f, mx + 8, my, 80 * flash, rng)
            ring = Image.new("RGBA", f.size, (0, 0, 0, 0))
            rr = 30 + (1 - flash) * 160
            ImageDraw.Draw(ring).ellipse((mx - rr, my - rr, mx + rr, my + rr), outline=(220, 20, 30, int(230 * flash)), width=6)
            f.alpha_composite(ring.filter(ImageFilter.GaussianBlur(2)))
        if smoke_t >= 0:
            _smoke(f, mx, my, smoke_t, 1.0 if live else 0.35, 7)
        if text:
            shadow_text(f, (W // 2, 40), text, title_font(40), text_col, glow)
        if sub:
            subcaption(f, sub, H - 20, 15, ASH)
        return f

    def add(f, dms=step):
        frames.append(f)
        durs.append(dms)

    # 1) lên cò
    for i in range(10):
        add(scene(ease_in_out(i / 9), shake=1 + i * 0.15, red=0.3))
    # 2) giả vờ (tease): ngón tay khựng lại
    if tease:
        for i in range(6):
            add(scene(1 - 0.4 * ease_out(i / 5), shake=2, red=0.5))
        add(scene(0.6, text="KHOAN ĐÃ...", red=0.6), 900)
        for i in range(6):
            add(scene(0.6 + 0.4 * ease_in_out(i / 5), shake=2.5, red=0.5))
    if inverted:
        add(scene(1, text="ĐẢO CHIỀU!", text_col=(200, 170, 255), glow=(90, 40, 160), red=0.4), 800)
    # 3) giữ cò, tim đập
    for i in range(8):
        add(scene(1, shake=3 * heartbeat(i / fps, 140), red=0.4 + 0.4 * heartbeat(i / fps, 140)))
    impact = sum(durs)
    # 4) búa sập
    if live:
        for i in range(5):
            add(scene(0, shake=10 - i * 1.5, flash=1 - i * 0.18, red=0.9, text="ĐÙNG!", text_col=(255, 220, 200), glow=BLOOD))
        f = frames[-1].copy()
        f.alpha_composite(Image.new("RGBA", f.size, (255, 255, 255, 140)))  # chớp trắng
        frames.insert(len(frames) - 5, f)
        durs.insert(len(durs) - 5, 50)
        for i in range(14):
            add(scene(0, shake=max(0, 4 - i * 0.4), smoke_t=i / 13, red=0.7 - i * 0.03, text="ĐẠN THẬT",
                      text_col=(255, 120, 110), glow=BLOOD))
    else:
        for i in range(4):
            add(scene(0, shake=2 - i * 0.5, text="CẠCH."))
        for i in range(12):
            add(scene(0, smoke_t=i / 11, text="Ổ TRỐNG", text_col=(200, 200, 210), sub="...thở ra được rồi"))
    durs[-1] = 1800
    if meta is not None:
        meta.update(total=sum(durs), impact=impact)
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ ổ quay nhìn chính diện
def cylinder(n: int, loaded: list[str | None], size: int = 150, angle: float = 0.0, blur: float = 0.0) -> Image.Image:
    """loaded[i]: 'live' (đạn thật) | 'empty' (ổ trống) | 'hidden' (đã đóng, không thấy) | None (chưa nạp)."""
    ss = 3
    s = size * ss
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = s / 2
    R = s * 0.47
    # thân ổ hình bông hoa
    for k in range(n):
        a = math.tau * (k + 0.5) / n
        d.ellipse((c + math.cos(a) * R * 0.62 - R * 0.42, c + math.sin(a) * R * 0.62 - R * 0.42,
                   c + math.cos(a) * R * 0.62 + R * 0.42, c + math.sin(a) * R * 0.62 + R * 0.42), fill=(84, 86, 98))
    d.ellipse((c - R * 0.78, c - R * 0.78, c + R * 0.78, c + R * 0.78), fill=(96, 98, 110), outline=STEEL_DK, width=ss * 2)
    d.ellipse((c - R * 0.14, c - R * 0.14, c + R * 0.14, c + R * 0.14), fill=STEEL_DK)
    hr = R * 0.2
    for k in range(n):
        a = math.tau * k / n - math.pi / 2
        x, y = c + math.cos(a) * R * 0.52, c + math.sin(a) * R * 0.52
        state = loaded[k] if k < len(loaded) else None
        d.ellipse((x - hr * 1.12, y - hr * 1.12, x + hr * 1.12, y + hr * 1.12), fill=STEEL_DK)
        if state == "live":
            d.ellipse((x - hr, y - hr, x + hr, y + hr), fill=BRASS, outline=(120, 90, 40), width=ss * 2)
            d.ellipse((x - hr * 0.4, y - hr * 0.4, x + hr * 0.4, y + hr * 0.4), fill=BLOOD)
        elif state == "empty":
            d.ellipse((x - hr * 0.8, y - hr * 0.8, x + hr * 0.8, y + hr * 0.8), fill=(10, 10, 12))
        elif state == "hidden":
            d.ellipse((x - hr, y - hr, x + hr, y + hr), fill=(60, 60, 70))
            d.ellipse((x - hr * 0.5, y - hr * 0.5, x + hr * 0.5, y + hr * 0.5), fill=(40, 40, 48))
        else:
            d.ellipse((x - hr * 0.8, y - hr * 0.8, x + hr * 0.8, y + hr * 0.8), fill=(18, 18, 22))
    d.arc((c - R * 0.78, c - R * 0.78, c + R * 0.78, c + R * 0.78), 200, 290, fill=STEEL_HI, width=ss * 3)
    out = im.resize((size, size), Image.LANCZOS)
    if angle:
        out = out.rotate(angle, resample=Image.BICUBIC)
    if blur:
        out = out.filter(ImageFilter.GaussianBlur(blur))
    return out


def gif_gun_round(live: int, empty: int, round_no: int, fps: int = 14, meta: dict | None = None,
                  *, hidden: bool = False, event: str | None = None) -> bytes:
    """Nạp từng viên vào ổ -> đóng ổ -> xoay vù vù -> dừng ở vị trí bí mật."""
    n = live + empty
    rng = random.Random(round_no * 17 + live * 5 + empty)
    order = ["live"] * live + ["empty"] * empty
    if hidden:
        rng.shuffle(order)
    frames, durs = [], []
    cx, cy = W / 2, H * 0.56

    def base():
        f = background().copy()
        caption(f, f"VÒNG {round_no}", 30, 32, BONE, BLOOD)
        if event:
            subcaption(f, event, H - 18, 15, (255, 200, 150))
        return f

    label = f"{n} Ổ  •  ? ĐẠN THẬT" if hidden else f"{live} ĐẠN THẬT  •  {empty} Ổ TRỐNG"
    for k in range(n + 1):
        f = base()
        shown = [("hidden" if hidden else order[i]) for i in range(k)] + [None] * (n - k)
        cyl = cylinder(n, shown, 150)
        f.alpha_composite(cyl, (int(cx - 75), int(cy - 75)))
        if k < n and not hidden:  # viên đạn đang bay vào
            pass
        subcaption(f, label, 62, 16, (230, 120, 110))
        frames.append(f)
        durs.append(260)
    durs[-1] = 1500
    # đóng ổ + xoay
    spins = 26
    for i in range(spins):
        t = i / (spins - 1)
        ang = 1080 * (1 - (1 - t) ** 2.4)
        f = base()
        cyl = cylinder(n, ["hidden"] * n, 150, angle=ang, blur=3.5 * (1 - t) ** 1.5)
        f.alpha_composite(cyl, (int(cx - 75), int(cy - 75)))
        subcaption(f, "XOAY Ổ...", 62, 16, ASH)
        frames.append(f)
        durs.append(55 if t < 0.8 else 90)
    frames.append(frames[-1])
    durs.append(1100)
    if meta is not None:
        meta.update(total=sum(durs))
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ emoji
def emoji_gun():
    im, s = _emoji_canvas()
    g = revolver(600, 1.0).rotate(12, resample=Image.BICUBIC, expand=True)
    g = g.resize((510, int(510 * g.height / g.width)), Image.LANCZOS)
    im.alpha_composite(g, (0, (512 - g.height) // 2 + 20))
    return _finish(im, 6, 0.4)


def emoji_bullet():
    im, s = _emoji_canvas()
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((176, 200, 336, 470), 18, fill=BRASS, outline=(110, 80, 30), width=10)
    d.rectangle((176, 430, 336, 450), fill=(140, 105, 50))
    d.pieslice((176, 40, 336, 360), 180, 360, fill=BLOOD)
    d.rectangle((176, 196, 336, 206), fill=(120, 10, 16))
    d.line((214, 230, 214, 420), fill=(255, 230, 170), width=14)
    return _finish(im, 10, 0.7)


def emoji_chamber():
    im, s = _emoji_canvas()
    c = cylinder(6, ["live", "empty", "live", "empty", "empty", "live"], 460)
    im.alpha_composite(c, (26, 26))
    return _finish(im, 6, 0.4)


GUN_EMOJIS = {"br_gun": emoji_gun, "br_bullet": emoji_bullet, "br_chamber": emoji_chamber}
