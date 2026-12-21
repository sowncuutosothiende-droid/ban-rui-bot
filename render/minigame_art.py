"""GIF cho mini game: bát xóc Tài Xỉu, vòng quay, rương, lật bài Cao Thấp, đấu xúc xắc.
Tất cả đều vẽ bằng code, kéo dài vài giây để hồi hộp rồi mới lộ kết quả."""
from __future__ import annotations

import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

from game.minigames import RANKS, WHEEL

from .art import (ASH, BLOOD, BONE, BRASS, EMBER, SOOT, WINE, H, W, background, body_font, caption, card,
                  clamp, dice_image, ease_in_out, ease_out, encode_gif, heartbeat, place_card, red_vignette,
                  shadow_text, shake_offset, subcaption, text_center, title_font, with_alpha)

GOLD = (255, 214, 120)
DARK_GOLD = (180, 120, 20)


@lru_cache(maxsize=64)
def _die(n: int, size: int, rot: int = 0) -> Image.Image:
    im = dice_image(n, size * 2).resize((size, size), Image.LANCZOS)
    return im.rotate(rot, resample=Image.BICUBIC, expand=True) if rot else im


def _result_flash(f: Image.Image, a: float, color) -> None:
    if a <= 0:
        return
    layer = Image.new("RGBA", f.size, (*color, int(90 * a)))
    f.alpha_composite(layer)


# ------------------------------------------------------------------ Tài Xỉu
@lru_cache(maxsize=2)
def _bowl(w: int = 190) -> Image.Image:
    ss = 4
    cw, ch = w * ss, int(w * 0.62) * ss
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rim_h = int(ch * 0.2)
    d.ellipse((0, 0, cw, ch * 2 - rim_h * 2), fill=(70, 34, 26))                  # vòm bát
    d.rectangle((0, ch - rim_h - 2, cw, ch), fill=(0, 0, 0, 0))
    d.ellipse((0, ch - rim_h * 2, cw, ch), fill=(120, 78, 40))                    # vành
    d.ellipse((cw * 0.04, ch - rim_h * 1.8, cw * 0.96, ch - rim_h * 0.25), fill=(96, 52, 30))
    d.arc((cw * 0.12, ch * 0.08, cw * 0.88, ch * 1.4), 200, 250, fill=(190, 140, 90), width=ss * 6)  # ánh sáng
    for k in range(3):                                                             # hoa văn
        y = ch * (0.38 + k * 0.13)
        d.arc((cw * 0.06, y - ch * 0.4, cw * 0.94, y + ch * 0.1), 15, 165, fill=BRASS, width=ss * 2)
    d.ellipse((cw / 2 - ss * 14, ch * 0.02, cw / 2 + ss * 14, ch * 0.02 + ss * 18), fill=BRASS)    # núm
    return im.resize((w, int(w * 0.62)), Image.LANCZOS)


def _plate(f: Image.Image, cx: float, cy: float) -> None:
    d = ImageDraw.Draw(f)
    d.ellipse((cx - 120, cy - 34, cx + 120, cy + 34), fill=(30, 18, 16))
    d.ellipse((cx - 112, cy - 30, cx + 112, cy + 26), fill=(206, 194, 172))
    d.ellipse((cx - 90, cy - 22, cx + 90, cy + 16), fill=(226, 216, 196))


def gif_taixiu(dice: list[int], result: str, fps: int = 15) -> bytes:
    """Bát úp xóc theo nhịp tim -> nhấc lên từ từ -> lộ 3 xúc xắc -> TÀI / XỈU / BÃO."""
    rng = random.Random(sum(d * 7 ** i for i, d in enumerate(dice)))
    bowl = _bowl()
    rots = [rng.randint(-25, 25) for _ in dice]
    pos = [(-46, 4), (0, -6), (46, 6)]
    cx, cy = W / 2, H * 0.64
    total = sum(dice)
    label = {"tai": "TÀI", "xiu": "XỈU", "bao": "BÃO!"}[result]
    color = {"tai": (255, 120, 100), "xiu": (150, 200, 255), "bao": GOLD}[result]
    frames, durs = [], []
    step = int(1000 / fps)
    # 1) xóc
    n1 = int(1.9 * fps)
    for i in range(n1):
        t = i / fps
        f = background().copy()
        hb = heartbeat(t, 110)
        f.alpha_composite(with_alpha(red_vignette(W, H), 0.25 + 0.5 * hb))
        _plate(f, cx, cy + 10)
        shake = 9 * math.sin(t * 38) * (1 - t / 2.2)
        dx, dy = shake_offset(rng, 2)
        f.alpha_composite(bowl, (int(cx - bowl.width / 2 + shake + dx), int(cy - bowl.height + 18 + dy)))
        caption(f, "XÓC... XÓC..." if i % 8 < 5 else "XÓC...", 34, 28, BONE, BLOOD if hb > 0.6 else None)
        frames.append(f)
        durs.append(step)
    # 2) đặt xuống, im lặng
    for i in range(int(0.7 * fps)):
        f = background().copy()
        _plate(f, cx, cy + 10)
        f.alpha_composite(bowl, (int(cx - bowl.width / 2), int(cy - bowl.height + 18)))
        caption(f, "MỞ BÁT...", 34, 28, BONE)
        frames.append(f)
        durs.append(step)

    def table(lift: float, reveal: float, flash: float) -> Image.Image:
        f = background().copy()
        _plate(f, cx, cy + 10)
        for (ox, oy), n, r in zip(pos, dice, rots):
            die = _die(n, 46, r)
            f.alpha_composite(die, (int(cx + ox - die.width / 2), int(cy + oy - die.height / 2)))
        if lift < 1:
            y = cy - bowl.height + 18 - ease_in_out(lift) * 170
            tilt = bowl.rotate(-14 * ease_in_out(lift), resample=Image.BICUBIC, expand=True)
            f.alpha_composite(tilt, (int(cx - tilt.width / 2 + 30 * lift), int(y)))
        _result_flash(f, flash, color if result != "xiu" else (60, 110, 200))
        if reveal > 0:
            sc = ease_out(clamp(reveal * 1.6))
            shadow_text(f, (W // 2, 52), f"{total}  ·  {label}", title_font(max(8, int(46 * sc))), color, BLOOD)
            subcaption(f, " + ".join(str(d) for d in dice), H - 18, 15, BONE)
        return f

    # 3) nhấc bát chậm (có lúc khựng lại cho thót tim)
    n3 = int(1.6 * fps)
    for i in range(n3):
        t = i / (n3 - 1)
        lift = t * 0.25 if t < 0.45 else 0.25 + (t - 0.45) / 0.55 * 0.75
        frames.append(table(lift, 0, 0))
        durs.append(step if not 0.4 < t < 0.5 else step * 4)
    # 4) kết quả
    for i in range(int(0.9 * fps)):
        t = i / (0.9 * fps)
        frames.append(table(1, t, max(0, 1 - t * 2.5)))
        durs.append(step)
    durs[-1] = 2600
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Vòng quay
SEG_COLORS = {0: (34, 22, 24), 0.5: (88, 30, 34), 1: (120, 36, 40), 1.5: (150, 44, 46), 2: (176, 14, 24),
              3: (200, 90, 30), 5: (212, 160, 40)}


@lru_cache(maxsize=1)
def _wheel(r: int = 104) -> Image.Image:
    ss = 3
    R = r * ss
    im = Image.new("RGBA", (R * 2 + 8, R * 2 + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = R + 4
    n = len(WHEEL)
    seg = 360 / n
    d.ellipse((c - R - 4, c - R - 4, c + R + 4, c + R + 4), fill=BRASS)
    for i, m in enumerate(WHEEL):
        # ô i có tâm ở góc i*seg theo chiều kim đồng hồ tính từ đỉnh
        a0 = -90 + i * seg - seg / 2
        d.pieslice((c - R, c - R, c + R, c + R), a0, a0 + seg, fill=SEG_COLORS[m], outline=(20, 10, 10), width=ss)
    font = title_font(15 * ss)
    for i, m in enumerate(WHEEL):
        label = "0" if m == 0 else f"x{m:g}"
        tw = Image.new("RGBA", (60 * ss, 24 * ss), (0, 0, 0, 0))
        text_center(ImageDraw.Draw(tw), (tw.width // 2, tw.height // 2), label, font,
                    GOLD if m >= 3 else (BONE if m else ASH), stroke=ss, stroke_fill=(0, 0, 0))
        tw = tw.rotate(-i * seg, resample=Image.BICUBIC, expand=True)
        ang = math.radians(-90 + i * seg)
        px, py = c + math.cos(ang) * R * 0.72, c + math.sin(ang) * R * 0.72
        im.alpha_composite(tw, (int(px - tw.width / 2), int(py - tw.height / 2)))
    d.ellipse((c - R * 0.2, c - R * 0.2, c + R * 0.2, c + R * 0.2), fill=SOOT, outline=BRASS, width=ss * 3)
    d.ellipse((c - R * 0.07, c - R * 0.07, c + R * 0.07, c + R * 0.07), fill=BLOOD)
    return im.resize((im.width // ss, im.height // ss), Image.LANCZOS)


def gif_wheel(index: int, fps: int = 16) -> bytes:
    """Bánh xe quay nhanh rồi chậm dần, khựng ở vài ô trước khi dừng hẳn."""
    rng = random.Random(index * 31 + 7)
    wheel = _wheel()
    seg = 360 / len(WHEEL)
    final = 360 * 5 + index * seg + rng.uniform(-seg * 0.3, seg * 0.3)
    m = WHEEL[index]
    cx, cy = W * 0.64, H / 2 + 12
    lx = W * 0.2
    frames, durs = [], []
    n = int(4.2 * fps)
    for i in range(n):
        t = i / (n - 1)
        ang = final * (1 - (1 - t) ** 3.2)
        f = background().copy()
        rot = wheel.rotate(ang, resample=Image.BICUBIC)
        f.alpha_composite(rot, (int(cx - rot.width / 2), int(cy - rot.height / 2)))
        # kim chỉ, rung khi lướt qua vạch
        wob = 6 * math.sin((ang % seg) / seg * math.pi) * (1 - t)
        d = ImageDraw.Draw(f)
        top = cy - wheel.height / 2 - 2
        d.polygon([(cx - 11 + wob, top - 14), (cx + 11 + wob, top - 14), (cx + wob * 0.3, top + 14)], fill=GOLD, outline=(60, 30, 10))
        shadow_text(f, (int(lx), 70), "VÒNG QUAY", title_font(28), BONE, BLOOD if t < 0.9 else None)
        shadow_text(f, (int(lx), 102), "VẬN MỆNH", title_font(28), BONE, BLOOD if t < 0.9 else None)
        frames.append(f)
        durs.append(int(1000 / fps) if t < 0.85 else int(1000 / fps * (1 + (t - 0.85) * 25)))
    last = frames[-1]
    for i in range(10):
        f = last.copy()
        a = ease_out(i / 9)
        good = m >= 1
        _result_flash(f, (1 - a) * 0.8, (220, 170, 40) if good else (120, 0, 0))
        shadow_text(f, (int(lx), 170), ("TRẮNG TAY" if m == 0 else f"x{m:g}"), title_font(max(8, int((30 if m == 0 else 52) * a))),
                    GOLD if good else (255, 150, 140), DARK_GOLD if good else BLOOD)
        frames.append(f)
        durs.append(int(1000 / fps))
    durs[-1] = 2600
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Rương
def _chest(open_: float, glow, w: int = 96) -> Image.Image:
    ss = 3
    cw, ch = w * ss, int(w * 1.05) * ss
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    body_top = ch * 0.45
    if open_ > 0 and glow is not None:
        g = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(g).ellipse((cw * 0.1, body_top - ch * 0.35 * open_, cw * 0.9, body_top + ch * 0.1), fill=(*glow, int(200 * open_)))
        im.alpha_composite(g.filter(ImageFilter.GaussianBlur(ss * 10)))
    d.rounded_rectangle((cw * 0.06, body_top, cw * 0.94, ch * 0.98), ss * 6, fill=(92, 52, 28), outline=(40, 20, 10), width=ss * 2)
    for x in (0.2, 0.8):
        d.rectangle((cw * (x - 0.04), body_top, cw * (x + 0.04), ch * 0.98), fill=BRASS)
    d.rectangle((cw * 0.06, body_top + ch * 0.08, cw * 0.94, body_top + ch * 0.13), fill=(70, 38, 20))
    lid_h = ch * 0.2
    lift = open_ * ch * 0.22
    top = body_top - lid_h - lift
    d.rounded_rectangle((cw * 0.04, top, cw * 0.96, body_top - lift), ss * 10, fill=(110, 62, 32) if open_ < 0.5 else (70, 40, 22),
                        outline=(40, 20, 10), width=ss * 2)
    for x in (0.2, 0.8):
        d.rectangle((cw * (x - 0.04), top, cw * (x + 0.04), body_top - lift), fill=BRASS)
    d.rounded_rectangle((cw * 0.43, body_top - ss * 6, cw * 0.57, body_top + ch * 0.1), ss * 3, fill=GOLD, outline=(80, 50, 10), width=ss)
    return im.resize((w, int(w * 1.05)), Image.LANCZOS)


def _chest_label(m: float) -> tuple[str, tuple]:
    if m >= 2:
        return f"x{m:g}", GOLD
    if m > 0:
        return f"x{m:g}", BONE
    return "TRỐNG", ASH


def gif_chests(pick: int, contents: list[float], fps: int = 15) -> bytes:
    rng = random.Random(pick * 13 + int(contents[0] * 10))
    xs = [W * 0.22, W * 0.5, W * 0.78]
    cy = H * 0.6
    glows = [(255, 200, 80) if m >= 2 else (180, 170, 160) if m > 0 else None for m in contents]
    frames, durs = [], []

    def scene(open_amt: list[float], t: float, labels: list[float]) -> Image.Image:
        f = background().copy()
        for i, x in enumerate(xs):
            dx, dy = (0, 0)
            if i == pick and open_amt[i] == 0:
                hb = heartbeat(t, 120)
                dx, dy = shake_offset(rng, 1 + 3 * hb)
            c = _chest(open_amt[i], glows[i])
            if i != pick:
                c = with_alpha(c, 0.75)
            f.alpha_composite(c, (int(x - c.width / 2 + dx), int(cy - c.height / 2 + dy)))
            if labels[i] > 0:
                txt, col = _chest_label(contents[i])
                sz = int((34 if i == pick else 22) * ease_out(clamp(labels[i])))
                if sz > 6:
                    shadow_text(f, (int(x), int(cy - 70)), txt, title_font(sz), col, BLOOD if i == pick else None)
        if open_amt[pick] == 0:
            caption(f, "RƯƠNG NÀO CỦA BẠN?", 26, 24, BONE)
        return f

    step = int(1000 / fps)
    for i in range(int(1.8 * fps)):
        frames.append(scene([0, 0, 0], i / fps, [0, 0, 0]))
        durs.append(step)
    for i in range(12):
        o = [0.0, 0.0, 0.0]
        o[pick] = ease_out(i / 11)
        lab = [0.0, 0.0, 0.0]
        lab[pick] = clamp((i - 4) / 6)
        frames.append(scene(o, 0, lab))
        durs.append(step)
    durs[-1] = 900
    for i in range(10):
        o = [ease_out(i / 9)] * 3
        o[pick] = 1
        lab = [clamp(i / 7)] * 3
        lab[pick] = 1
        frames.append(scene(o, 0, lab))
        durs.append(step)
    durs[-1] = 2600
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Cao Thấp
@lru_cache(maxsize=32)
def rank_card(n: int, w: int = 92) -> Image.Image:
    base = card("black", w).copy()
    d = ImageDraw.Draw(base)
    d.rounded_rectangle((3, 3, base.width - 4, base.height - 4), int(w * 0.08), fill=(234, 224, 204), outline=BRASS, width=3)
    col = BLOOD if n in (1, 11, 12, 13) else (30, 20, 22)
    r = RANKS[n - 1]
    text_center(d, (base.width // 2, base.height // 2), r, title_font(int(w * 0.5)), col)
    small = title_font(int(w * 0.2))
    d.text((8, 4), r, font=small, fill=col)
    d.text((base.width - 8, base.height - 6), r, font=small, fill=col, anchor="rd")
    return base


def _hilo_bg(history: list[int], mult: float, upto: int) -> Image.Image:
    f = background().copy()
    prev = history[max(0, upto - 5):max(0, upto)]
    for k, n in enumerate(prev):
        c = with_alpha(rank_card(n, 40), 0.75)
        f.alpha_composite(c, (16 + k * 30, H - c.height - 12))
    shadow_text(f, (W - 70, 40), f"x{mult:.2f}", title_font(30), GOLD, DARK_GOLD)
    return f


def png_hilo(history: list[int], mult: float) -> Image.Image:
    f = _hilo_bg(history, mult, len(history) - 1)
    place_card(f, rank_card(history[-1]), W / 2, H / 2 + 6)
    caption(f, "CAO HAY THẤP?", 30, 26, BONE)
    return f


def gif_hilo(history: list[int], up: bool, ok: bool, mult: float, fps: int = 16) -> bytes:
    """Lá cũ -> lá mới úp rung rinh -> lật -> ĐÚNG / SAI."""
    rng = random.Random(len(history) * 97 + history[-1])
    prev, nxt = history[-2], history[-1]
    back = card("back", 92)
    face = rank_card(nxt)
    frames, durs = [], []
    step = int(1000 / fps)
    for i in range(int(1.4 * fps)):
        t = i / fps
        f = _hilo_bg(history, mult if ok else 0, len(history) - 2)
        place_card(f, with_alpha(rank_card(prev), 0.6), W / 2 - 90, H / 2 + 6, scale=0.8)
        hb = heartbeat(t, 115)
        f.alpha_composite(with_alpha(red_vignette(W, H), 0.2 + 0.5 * hb))
        dx, dy = shake_offset(rng, 1 + 2.5 * hb)
        place_card(f, back, W / 2 + 50 + dx, H / 2 + 6 + dy, lift=6 + 4 * hb)
        caption(f, ("CAO HƠN " if up else "THẤP HƠN ") + RANKS[prev - 1] + "?", 30, 26, BONE)
        frames.append(f)
        durs.append(step)
    for i in range(10):
        t = i / 9
        f = _hilo_bg(history, mult if ok else 0, len(history) - 2)
        place_card(f, with_alpha(rank_card(prev), 0.6), W / 2 - 90, H / 2 + 6, scale=0.8)
        sx = math.cos(t * math.pi)
        place_card(f, back if sx > 0 else face, W / 2 + 50, H / 2 + 6, scale_x=max(0.02, abs(sx)), lift=10 * (1 - t))
        frames.append(f)
        durs.append(step)
    for i in range(10):
        a = ease_out(i / 9)
        f = _hilo_bg(history, mult if ok else 0, len(history) - 2)
        place_card(f, with_alpha(rank_card(prev), 0.6), W / 2 - 90, H / 2 + 6, scale=0.8)
        place_card(f, face, W / 2 + 50, H / 2 + 6)
        _result_flash(f, (1 - a) * 0.9, (200, 160, 40) if ok else (160, 0, 0))
        shadow_text(f, (W // 2, 34), "ĐÚNG!" if ok else "SAI RỒI", title_font(max(8, int(40 * a))),
                    GOLD if ok else (255, 140, 130), DARK_GOLD if ok else BLOOD)
        frames.append(f)
        durs.append(step)
    durs[-1] = 1800
    return encode_gif(frames, durs, loop=False)


# ------------------------------------------------------------------ Thách đấu xúc xắc
def gif_duel(name_a: str, name_b: str, rolls: list[tuple[list[int], list[int]]], fps: int = 15) -> bytes:
    rng = random.Random(sum(sum(a) * 7 + sum(b) for a, b in rolls))
    frames, durs = [], []
    step = int(1000 / fps)
    xa, xb, cy = W * 0.27, W * 0.73, H * 0.56
    font = body_font(16)

    def names(f: Image.Image) -> None:
        d = ImageDraw.Draw(f)
        for x, nm in ((xa, name_a), (xb, name_b)):
            nm = nm if len(nm) <= 16 else nm[:15] + "…"
            text_center(d, (int(x), 58), nm, font, BONE)
        shadow_text(f, (W // 2, int(cy)), "VS", title_font(30), EMBER, BLOOD)

    def dice_at(f: Image.Image, x: float, faces: list[int], wob: float) -> None:
        for k, n in enumerate(faces):
            dx, dy = shake_offset(rng, wob)
            die = _die(n, 50, rng.randint(-30, 30) if wob else (-8 if k == 0 else 10))
            f.alpha_composite(die, (int(x + (k - 0.5) * 58 - die.width / 2 + dx), int(cy - die.height / 2 + dy)))

    for ri, (a, b) in enumerate(rolls):
        tie = sum(a) == sum(b)
        last = ri == len(rolls) - 1
        n = int(1.3 * fps)
        for i in range(n):  # cả hai đang lăn
            f = background().copy()
            names(f)
            dice_at(f, xa, [rng.randint(1, 6), rng.randint(1, 6)], 6)
            dice_at(f, xb, [rng.randint(1, 6), rng.randint(1, 6)], 6)
            caption(f, "GIEO!" if ri == 0 else "GIEO LẠI!", 24, 26, BONE, BLOOD if i % 6 < 3 else None)
            frames.append(f)
            durs.append(step)
        for i in range(int(1.0 * fps)):  # bên trái dừng, bên phải còn lăn
            f = background().copy()
            names(f)
            dice_at(f, xa, a, 0)
            shadow_text(f, (int(xa), H - 36), str(sum(a)), title_font(34), BONE, BLOOD)
            dice_at(f, xb, [rng.randint(1, 6), rng.randint(1, 6)], 4 * (1 - i / fps))
            frames.append(f)
            durs.append(step if i < fps - 3 else step * 3)
        for i in range(10):
            f = background().copy()
            names(f)
            dice_at(f, xa, a, 0)
            dice_at(f, xb, b, 0)
            a_win, b_win = sum(a) > sum(b), sum(b) > sum(a)
            shadow_text(f, (int(xa), H - 36), str(sum(a)), title_font(34), GOLD if a_win else BONE, BLOOD)
            shadow_text(f, (int(xb), H - 36), str(sum(b)), title_font(max(8, int(34 * ease_out(i / 9)))),
                        GOLD if b_win else BONE, BLOOD)
            if tie:
                caption(f, "HOÀ!", 24, 30, EMBER, BLOOD)
            elif last:
                winner = name_a if a_win else name_b
                winner = winner if len(winner) <= 14 else winner[:13] + "…"
                caption(f, f"{winner.upper()} THẮNG", 24, 26, GOLD, DARK_GOLD)
            frames.append(f)
            durs.append(step)
        durs[-1] = 1200 if not last else 2600
    return encode_gif(frames, durs, loop=False)
