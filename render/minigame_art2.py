"""GIF cho nhóm mini game mới: Bầu Cua, Xì Dách, Đua Ngựa, Máy Xèng. Vẽ hoàn toàn bằng code."""
from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw, ImageFilter

from game import minigames as mg

from .art import (ASH, BLOOD, BONE, BRASS, EMBER, H, W, _emoji_small, background, body_font, caption, card,
                  ease_in_out, ease_out, encode_gif, heartbeat, place_card, red_vignette, shake_offset, subcaption,
                  text_center, title_font, with_alpha)
from .minigame_art import _bowl, _plate, _result_flash, rank_card

GOLD = (240, 195, 70)
GREEN = (90, 200, 120)


# ------------------------------------------------------------------ Bầu Cua: biểu tượng con vật
def animal(key: str, s: int = 64) -> Image.Image:
    ss = 4
    S = s * ss
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def E(x0, y0, x1, y1, **kw):
        d.ellipse((x0 * S, y0 * S, x1 * S, y1 * S), **kw)

    def L(pts, col, w):
        d.line([(x * S, y * S) for x, y in pts], fill=col, width=int(w * S), joint="curve")

    if key == "bau":       # quả bầu hồ lô
        E(0.22, 0.38, 0.78, 0.94, fill=(214, 150, 50))
        E(0.32, 0.12, 0.68, 0.48, fill=(224, 166, 60))
        L([(0.5, 0.14), (0.56, 0.04)], (90, 60, 30), 0.05)
        E(0.30, 0.50, 0.44, 0.64, fill=(250, 210, 120))
    elif key == "cua":     # con cua
        for k in range(3):
            y = 0.52 + k * 0.1
            L([(0.3, y), (0.1, y + 0.08)], (150, 30, 20), 0.04)
            L([(0.7, y), (0.9, y + 0.08)], (150, 30, 20), 0.04)
        L([(0.3, 0.45), (0.18, 0.28)], (150, 30, 20), 0.05)
        L([(0.7, 0.45), (0.82, 0.28)], (150, 30, 20), 0.05)
        E(0.06, 0.12, 0.30, 0.34, fill=(210, 50, 30))
        E(0.70, 0.12, 0.94, 0.34, fill=(210, 50, 30))
        E(0.22, 0.38, 0.78, 0.82, fill=(220, 60, 36))
        E(0.38, 0.44, 0.46, 0.52, fill=(20, 10, 10))
        E(0.54, 0.44, 0.62, 0.52, fill=(20, 10, 10))
    elif key == "tom":     # con tôm cong
        for k in range(7):
            a = math.pi * (0.9 - k * 0.13)
            x, y = 0.5 + 0.3 * math.cos(a), 0.55 - 0.3 * math.sin(a) + 0.05
            r = 0.11 - k * 0.008
            E(x - r, y - r, x + r, y + r, fill=(240, 120 + k * 6, 70))
        d.polygon([(0.72 * S, 0.78 * S), (0.92 * S, 0.70 * S), (0.86 * S, 0.94 * S)], fill=(230, 100, 60))
        L([(0.2, 0.42), (0.08, 0.12)], (240, 150, 90), 0.02)
        L([(0.24, 0.40), (0.3, 0.06)], (240, 150, 90), 0.02)
        E(0.18, 0.40, 0.25, 0.47, fill=(20, 10, 10))
    elif key == "ca":      # con cá
        d.polygon([(0.70 * S, 0.5 * S), (0.96 * S, 0.24 * S), (0.96 * S, 0.76 * S)], fill=(50, 120, 200))
        E(0.06, 0.26, 0.80, 0.74, fill=(70, 150, 220))
        d.polygon([(0.38 * S, 0.28 * S), (0.56 * S, 0.10 * S), (0.60 * S, 0.30 * S)], fill=(50, 120, 200))
        E(0.18, 0.40, 0.28, 0.50, fill=(255, 255, 255))
        E(0.21, 0.43, 0.26, 0.48, fill=(10, 10, 20))
        for k in range(3):
            d.arc((S * (0.36 + k * 0.1), S * 0.32, S * (0.5 + k * 0.1), S * 0.68), 300, 60, fill=(40, 100, 170), width=ss * 3)
    elif key == "ga":      # con gà trống
        for k, col in enumerate([(30, 90, 50), (190, 40, 30), (30, 60, 140)]):
            d.pieslice((S * 0.5, S * (0.08 + k * 0.08), S * 1.02, S * (0.6 + k * 0.08)), 200, 320, fill=col)
        E(0.18, 0.36, 0.76, 0.92, fill=(240, 232, 214))
        E(0.12, 0.12, 0.44, 0.44, fill=(240, 232, 214))
        d.polygon([(0.16 * S, 0.16 * S), (0.22 * S, 0.02 * S), (0.30 * S, 0.12 * S), (0.36 * S, 0.02 * S),
                   (0.40 * S, 0.16 * S)], fill=(210, 30, 30))
        d.polygon([(0.12 * S, 0.26 * S), (0.0, 0.31 * S), (0.12 * S, 0.34 * S)], fill=(240, 180, 40))
        E(0.12, 0.34, 0.2, 0.46, fill=(210, 30, 30))
        E(0.22, 0.22, 0.28, 0.28, fill=(20, 10, 10))
    else:                  # con nai (đầu nai)
        for side in (-1, 1):
            x0 = 0.5 + side * 0.12
            L([(x0, 0.32), (x0 + side * 0.2, 0.04)], (120, 80, 40), 0.045)
            L([(x0 + side * 0.1, 0.18), (x0 + side * 0.28, 0.16)], (120, 80, 40), 0.04)
            L([(x0 + side * 0.15, 0.1), (x0 + side * 0.08, 0.0)], (120, 80, 40), 0.035)
            d.polygon([(S * (0.5 + side * 0.16), S * 0.4), (S * (0.5 + side * 0.38), S * 0.3),
                       (S * (0.5 + side * 0.22), S * 0.5)], fill=(170, 110, 60))
        E(0.30, 0.30, 0.70, 0.80, fill=(180, 120, 66))
        E(0.38, 0.62, 0.62, 0.92, fill=(210, 170, 120))
        E(0.45, 0.80, 0.55, 0.88, fill=(30, 20, 20))
        E(0.37, 0.46, 0.44, 0.53, fill=(20, 10, 10))
        E(0.56, 0.46, 0.63, 0.53, fill=(20, 10, 10))
    return im.resize((s, s), Image.LANCZOS)


def die_face(key: str, s: int = 70, hi: bool = False) -> Image.Image:
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((2, 2, s - 3, s - 3), int(s * 0.18), fill=(240, 232, 214),
                        outline=GOLD if hi else (150, 120, 80), width=4 if hi else 2)
    im.alpha_composite(animal(key, int(s * 0.78)), (int(s * 0.11), int(s * 0.11)))
    return im


def gif_baucua(faces: list[str], pick: str, fps: int = 15) -> bytes:
    rng = random.Random(hash(tuple(faces)) & 0xFFFF)
    frames, durs = [], []
    cx, cy = W / 2, H * 0.62
    bowl = _bowl(210)
    name, _ = mg.BAUCUA[pick]
    hits = faces.count(pick)

    def scene(lift: float, shake: float, reveal: bool, flash: float = 0) -> Image.Image:
        f = background().copy()
        _plate(f, cx, cy)
        if reveal:
            for i, k in enumerate(faces):
                df = die_face(k, 64, hi=k == pick)
                f.alpha_composite(df, (int(cx - 104 + i * 72), int(cy - 40)))
        dx, dy = shake_offset(rng, shake)
        by = cy - 90 - lift * 150
        if lift < 1:
            f.alpha_composite(bowl, (int(cx - 105 + dx), int(by + dy)))
        caption(f, "BẦU CUA", 32, 30, BONE, BLOOD)
        subcaption(f, f"Bạn đặt: {name}", 58, 15, (230, 180, 150))
        if flash:
            _result_flash(f, flash, GOLD if hits else BLOOD)
        return f

    for i in range(22):  # lắc bát
        frames.append(scene(0, 6 * math.sin(i * 1.3) ** 2 + 2, False))
        durs.append(60)
    for i in range(10):  # chờ
        frames.append(scene(0, heartbeat(i / fps, 130) * 2, False))
        durs.append(90)
    for i in range(10):  # mở bát
        frames.append(scene(ease_out(i / 9), 0, True))
        durs.append(60)
    res = f"RA {hits} CON {name.upper()}!" if hits else "KHÔNG CÓ CON NÀO"
    for i in range(10):
        f = scene(1, 0, True, flash=max(0, 1 - i / 6))
        caption(f, res, H - 30, 24, GOLD if hits else (230, 120, 110), BLOOD if not hits else None)
        frames.append(f)
        durs.append(90)
    durs[-1] = 2000
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Xì Dách
def png_xidach(player: list[int], dealer: list[int], hide_hole: bool, note: str = "") -> Image.Image:
    f = background().copy()
    d = ImageDraw.Draw(f)

    def row(cards: list[int], y: int, hide: bool) -> None:
        cw = 56
        x0 = W / 2 - (len(cards) * (cw + 8)) / 2
        for i, c in enumerate(cards):
            img = card("back", cw) if hide and i == 1 else rank_card(c, cw)
            f.alpha_composite(img, (int(x0 + i * (cw + 8)), y))

    row(dealer, 34, hide_hole)
    row(player, 156, False)
    dt = "?" if hide_hole else str(mg.hand_total(dealer))
    d.text((14, 60), f"NHÀ CÁI\n{dt}", font=body_font(15), fill=(230, 170, 150))
    d.text((14, 182), f"BẠN\n{mg.hand_total(player)}", font=body_font(15), fill=BONE)
    if note:
        caption(f, note, H - 22, 20, GOLD, BLOOD)
    return f


def gif_xidach_reveal(player: list[int], dealer: list[int], result: str, win: bool, fps: int = 12) -> bytes:
    """Nhà Cái lật lá úp rồi rút thêm từng lá."""
    frames, durs = [], []
    frames.append(png_xidach(player, dealer[:2], True))
    durs.append(700)
    for k in range(2, len(dealer) + 1):
        frames.append(png_xidach(player, dealer[:k], False))
        durs.append(800)
    f = png_xidach(player, dealer, False, result)
    _result_flash(f, 0.6, GOLD if win else BLOOD)
    frames.append(f)
    durs.append(300)
    frames.append(png_xidach(player, dealer, False, result))
    durs.append(2200)
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Đua ngựa
def horse(col, phase: float, s: int = 54, number: int = 1) -> Image.Image:
    ss = 3
    S = s * ss
    im = Image.new("RGBA", (int(S * 1.3), S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    dark = tuple(max(0, c - 50) for c in col)
    for k, off in enumerate((0.0, 0.5, 0.25, 0.75)):  # 4 chân, so le
        a = math.sin((phase + off) * math.tau) * 0.5
        hx = S * (0.36 if k < 2 else 0.86)
        d.line((hx, S * 0.6, hx + math.sin(a) * S * 0.22, S * 0.95), fill=dark, width=int(S * 0.06))
    d.ellipse((S * 0.22, S * 0.34, S * 1.0, S * 0.7), fill=col)
    d.polygon([(S * 0.9, S * 0.45), (S * 1.12, S * 0.12), (S * 1.2, S * 0.2), (S * 1.04, S * 0.55)], fill=col)
    d.ellipse((S * 1.04, S * 0.06, S * 1.28, S * 0.26), fill=col)
    d.line((S * 0.24, S * 0.42, S * 0.04, S * (0.6 + 0.08 * math.sin(phase * math.tau))), fill=dark, width=int(S * 0.07))
    d.line((S * 0.96, S * 0.16, S * 1.06, S * 0.4), fill=dark, width=int(S * 0.05))  # bờm
    d.rounded_rectangle((S * 0.5, S * 0.32, S * 0.76, S * 0.52), int(S * 0.04), fill=(240, 230, 210))
    text_center(d, (S * 0.63, S * 0.42), str(number), title_font(int(S * 0.2)), (30, 20, 20))
    return im.resize((int(s * 1.3), s), Image.LANCZOS)


def gif_race(winner: int, paths: list[list[float]], pick: int, fps: int = 14) -> bytes:
    frames, durs = [], []
    n = len(mg.HORSES)
    top, lane = 52, (H - 70) / n
    x0, x1 = 40, W - 70
    steps = len(paths[0])

    def scene(k: int, done: bool) -> Image.Image:
        f = background().copy()
        d = ImageDraw.Draw(f)
        for i in range(n):
            y = top + i * lane
            d.rectangle((x0 - 10, y, W - 10, y + lane - 2), fill=(52, 30, 22) if i % 2 else (60, 36, 26))
            if i == pick:
                d.rectangle((x0 - 10, y, x0 - 4, y + lane - 2), fill=GOLD)
        for j in range(12):  # vạch đích ca-rô
            d.rectangle((x1 + 46, top + j * (n * lane / 12), x1 + 52, top + (j + 1) * (n * lane / 12)),
                        fill=(240, 240, 240) if j % 2 else (20, 20, 20))
        for i, (name, col) in enumerate(mg.HORSES):
            pos = paths[i][min(k, steps - 1)]
            hx = x0 + pos * (x1 - x0)
            hy = top + i * lane + 2
            f.alpha_composite(horse(col, k * 0.18 + i * 0.3, int(lane - 6), i + 1), (int(hx - 10), int(hy)))
        caption(f, "ĐUA NGỰA", 26, 26, BONE, BLOOD)
        if done:
            name = mg.HORSES[winner][0]
            caption(f, f"SỐ {winner + 1} · {name.upper()} VỀ NHẤT!", H - 14, 18, GOLD if winner == pick else (230, 130, 120))
        else:
            subcaption(f, f"Bạn chọn số {pick + 1} · {mg.HORSES[pick][0]}", H - 12, 14, (230, 190, 160))
        return f

    for c in ("3", "2", "1"):
        f = scene(0, False)
        caption(f, c, H // 2, 60, BONE, BLOOD)
        frames.append(f)
        durs.append(450)
    for k in range(steps):
        frames.append(scene(k, False))
        durs.append(int(1000 / fps) + (40 if k > steps - 6 else 0))
    f = scene(steps - 1, True)
    _result_flash(f, 0.7, GOLD if winner == pick else BLOOD)
    frames.append(f)
    durs.append(250)
    frames.append(scene(steps - 1, True))
    durs.append(2200)
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Máy xèng
SLOT_ICONS = {"dealer": "br_dealer", "crown": "br_crown", "coin": "br_coin", "dice": "br_dice",
              "candle": "br_candle", "skull": "br_skull"}


def _reel_strip(rng: random.Random, n: int) -> list[str]:
    keys = list(mg.SLOT)
    return [rng.choice(keys) for _ in range(n)]


def gif_slot(reels: list[str], fps: int = 16) -> bytes:
    rng = random.Random(hash(tuple(reels)) & 0xFFFF)
    cell = 70
    strips = []
    for i, final in enumerate(reels):
        s = _reel_strip(rng, 14 + i * 7)
        s.append(final)
        s.append(rng.choice(list(mg.SLOT)))
        strips.append(s)
    stop_at = [len(s) - 2 for s in strips]
    frames, durs = [], []
    total_frames = 40 + 2 * 12
    mult = mg.slot_mult(reels)
    bx, by = W / 2 - 3 * cell / 2 - 14, 64

    def scene(offsets: list[float], done: bool, flash: float = 0) -> Image.Image:
        f = background().copy()
        d = ImageDraw.Draw(f)
        d.rounded_rectangle((bx - 10, by - 14, bx + 3 * cell + 38, by + cell * 1.6 + 14), 18, fill=(60, 16, 20),
                            outline=GOLD if done and mult > 1 else BRASS, width=4)
        for i in range(3):
            x = bx + 6 + i * (cell + 10)
            win = Image.new("RGBA", (cell, int(cell * 1.6)), (236, 226, 206, 255))
            off = offsets[i]
            base = int(off)
            frac = off - base
            for k in (-1, 0, 1):
                idx = base + k
                if 0 <= idx < len(strips[i]):
                    icon = _emoji_small(SLOT_ICONS[strips[i][idx]], cell - 16)
                    yy = int(cell * 0.3 + (k - frac) * cell + 8)
                    win.alpha_composite(icon, (8, yy))
            if off != stop_at[i]:
                win = win.filter(ImageFilter.GaussianBlur(1.6))
            f.alpha_composite(win, (int(x), int(by)))
        d.line((bx - 4, by + cell * 0.8, bx + 3 * cell + 32, by + cell * 0.8), fill=(220, 30, 40), width=2)
        caption(f, "NỔ HŨ", 30, 28, BONE, BLOOD)
        if done:
            t = (f"NỔ HŨ x{mult:g}!!!" if reels[0] == "dealer" and mult > 1 else f"x{mult:g}!") if mult > 1 else \
                ("x1.5 — hai hình giống" if mult == mg.SLOT_PAIR else "TRƯỢT")
            caption(f, t, H - 24, 24, GOLD if mult else (230, 120, 110), BLOOD if mult >= 10 else None)
        if flash:
            _result_flash(f, flash, GOLD if mult else BLOOD)
        return f

    for fr in range(total_frames):
        offs = []
        for i in range(3):
            end_f = 26 + i * 12
            t = min(1.0, fr / end_f)
            offs.append(stop_at[i] if t >= 1 else stop_at[i] * ease_out(t))
        frames.append(scene(offs, False))
        durs.append(int(1000 / fps) + (60 if fr > total_frames - 10 else 0))
    for i in range(8):
        frames.append(scene(stop_at, True, flash=max(0, 1 - i / 5)))
        durs.append(90)
    durs[-1] = 2200
    return encode_gif(frames, durs, loop=False)


_ = (ASH, EMBER, ease_in_out, red_vignette, with_alpha, GREEN)


# ------------------------------------------------------------------ Oẳn tù tì
def rps_hand(key: str, s: int = 110) -> Image.Image:
    ss = 3
    S = s * ss
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if key == "bua":    # hòn đá
        d.polygon([(S * 0.18, S * 0.6), (S * 0.3, S * 0.3), (S * 0.6, S * 0.2), (S * 0.84, S * 0.4), (S * 0.86, S * 0.72),
                   (S * 0.6, S * 0.86), (S * 0.3, S * 0.82)], fill=(130, 128, 132), outline=(70, 68, 72))
        d.line((S * 0.4, S * 0.4, S * 0.55, S * 0.55), fill=(90, 88, 92), width=ss * 4)
        d.ellipse((S * 0.32, S * 0.3, S * 0.46, S * 0.4), fill=(170, 168, 172))
    elif key == "bao":  # tờ giấy
        d.polygon([(S * 0.22, S * 0.14), (S * 0.68, S * 0.14), (S * 0.8, S * 0.28), (S * 0.8, S * 0.88), (S * 0.22, S * 0.88)],
                  fill=(240, 234, 220), outline=(150, 140, 120))
        d.polygon([(S * 0.68, S * 0.14), (S * 0.68, S * 0.28), (S * 0.8, S * 0.28)], fill=(200, 190, 170))
        for k in range(5):
            y = S * (0.36 + k * 0.1)
            d.line((S * 0.3, y, S * 0.72, y), fill=(170, 160, 140), width=ss * 2)
    else:               # cây kéo
        for sgn in (-1, 1):
            d.line((S * 0.5, S * 0.52, S * 0.5 + sgn * S * 0.3, S * 0.08), fill=(200, 205, 215), width=ss * 9)
            d.ellipse((S * (0.5 + sgn * 0.2) - S * 0.13, S * 0.6, S * (0.5 + sgn * 0.2) + S * 0.13, S * 0.88),
                      outline=(200, 40, 40), width=ss * 7)
        d.ellipse((S * 0.46, S * 0.48, S * 0.54, S * 0.56), fill=(80, 80, 90))
    return im.resize((s, s), Image.LANCZOS)


def gif_rps(pick: str, dealer: str, mult: float, fps: int = 14) -> bytes:
    frames, durs = [], []
    rng = random.Random(len(pick) * 7 + len(dealer))
    stone = rps_hand("bua", 100)
    for word in ("OẲN", "TÙ", "TÌ!"):
        for i in range(5):
            f = background().copy()
            bob = -18 * math.sin(i / 4 * math.pi)
            f.alpha_composite(stone, (60, int(110 + bob)))
            f.alpha_composite(stone, (W - 160, int(110 + bob)))
            caption(f, word, 46, 40, BONE, BLOOD)
            frames.append(f)
            durs.append(70)
    res = "THẮNG!" if mult > 1 else ("HOÀ" if mult == 1 else "THUA")
    col = GOLD if mult > 1 else (BONE if mult == 1 else (230, 120, 110))
    for i in range(10):
        f = background().copy()
        sc = ease_out(min(1, (i + 1) / 4))
        a, b = rps_hand(pick, int(110 * sc) or 1), rps_hand(dealer, int(110 * sc) or 1)
        f.alpha_composite(a, (int(110 - a.width / 2), int(150 - a.height / 2)))
        f.alpha_composite(b, (int(W - 110 - b.width / 2), int(150 - b.height / 2)))
        d = ImageDraw.Draw(f)
        text_center(d, (110, 228), f"BẠN · {mg.RPS[pick][0].upper()}", body_font(15), BONE)
        text_center(d, (W - 110, 228), f"NHÀ CÁI · {mg.RPS[dealer][0].upper()}", body_font(15), BONE)
        caption(f, res if i > 2 else "RA CÁI NÀY!", 46, 40, col, BLOOD if mult < 1 and i > 2 else None)
        if i == 3:
            _result_flash(f, 0.8, GOLD if mult > 1 else BLOOD)
        frames.append(f)
        durs.append(90)
    durs[-1] = 2000
    _ = rng
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Rồng Hổ
def gif_dragon_tiger(rong: int, ho: int, side: str, mult: float, fps: int = 14) -> bytes:
    frames, durs = [], []
    lx, rx, cy = W * 0.28, W * 0.72, H * 0.56
    back = card("back", 84)

    def scene(show_r: float, show_h: float, done: bool = False) -> Image.Image:
        f = background().copy()
        d = ImageDraw.Draw(f)
        text_center(d, (lx, 66), "RỒNG", title_font(26), (230, 80, 70))
        text_center(d, (rx, 66), "HỔ", title_font(26), (240, 180, 70))
        for x, n, t in ((lx, rong, show_r), (rx, ho, show_h)):
            if t < 0.5:
                place_card(f, back, x, cy, scale_x=max(0.05, 1 - t * 2))
            else:
                place_card(f, rank_card(n, 84), x, cy, scale_x=max(0.05, (t - 0.5) * 2))
        caption(f, "VS", int(cy), 28, BONE, BLOOD)
        if done:
            win = "HOÀ" if rong == ho else ("RỒNG THẮNG" if rong > ho else "HỔ THẮNG")
            caption(f, win, H - 22, 24, GOLD if mult > 1 else (230, 130, 120), None)
        return f

    for i in range(8):
        frames.append(scene(0, 0))
        durs.append(80)
    for i in range(8):
        frames.append(scene(ease_in_out(i / 7), 0))
        durs.append(60)
    for i in range(8):
        frames.append(scene(1, 0))
        durs.append(110)
    for i in range(8):
        frames.append(scene(1, ease_in_out(i / 7)))
        durs.append(70)
    f = scene(1, 1, True)
    _result_flash(f, 0.7, GOLD if mult > 1 else BLOOD)
    frames.append(f)
    durs.append(250)
    frames.append(scene(1, 1, True))
    durs.append(2200)
    _ = side
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Đoán số
def gif_guess(pick: int, result: int, fps: int = 16) -> bytes:
    frames, durs = [], []
    rng = random.Random(pick * 13 + result)
    seq = [rng.randint(1, mg.GUESS_MAX) for _ in range(26)] + [result]
    for i, n in enumerate(seq):
        f = background().copy()
        d = ImageDraw.Draw(f)
        d.rounded_rectangle((W / 2 - 70, 70, W / 2 + 70, 200), 20, fill=(20, 10, 12), outline=BRASS, width=4)
        last = i == len(seq) - 1
        col = GOLD if last and n == pick else (BONE if not last else (230, 120, 110))
        text_center(d, (W / 2, 136), str(n), title_font(84), col)
        caption(f, "ĐOÁN SỐ", 34, 28, BONE, BLOOD)
        subcaption(f, f"Bạn đoán: {pick}", 222, 16, (230, 190, 160))
        if last:
            caption(f, "TRÚNG!" if n == pick else "TRƯỢT", H - 18, 24, GOLD if n == pick else (230, 120, 110))
            flash = f.copy()
            _result_flash(flash, 0.7, GOLD if n == pick else BLOOD)
            frames.append(flash)
            durs.append(250)
        frames.append(f)
        durs.append(int(45 + 220 * (i / len(seq)) ** 3))
    durs[-1] = 2000
    return encode_gif(frames, durs, loop=False)
