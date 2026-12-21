"""GIF quay số giveaway: tên người tham gia chạy như cuộn máy xèng, chậm dần rồi dừng ở người thắng."""
from __future__ import annotations

import random

from PIL import Image, ImageDraw, ImageFilter

from .art import BLOOD, BONE, EMBER, H, W, background, body_font, caption, emoji_coin, encode_gif, subcaption

GOLD = (240, 195, 70)


def _fit(name: str, font, width: float) -> str:
    while font.getlength(name) > width and len(name) > 3:
        name = name[:-2] + "…"
    return name


def _reel(frame: Image.Image, names: list[str], offset: float, highlight: bool) -> None:
    """Vẽ khung cuộn ở giữa; offset = vị trí (tính theo số tên) đang ở tâm."""
    bw, bh = 300, 132
    x0, y0 = (W - bw) // 2, 92
    box = Image.new("RGBA", (bw, bh), (10, 6, 7, 255))
    d = ImageDraw.Draw(box)
    row = 44
    f = body_font(24)
    base = int(offset)
    frac = offset - base
    for k in range(-2, 3):
        idx = (base + k) % len(names)
        cy = bh / 2 + (k - frac) * row
        dist = abs(k - frac)
        col = tuple(int(c * max(0.25, 1 - dist * 0.55)) for c in (GOLD if highlight and k == 0 and frac < 0.01 else BONE))
        d.text((bw / 2, cy), _fit(names[idx], f, bw - 30), font=f, fill=col, anchor="mm")
    # bóng mờ trên/dưới như cuộn thật (phủ lên, không ghi đè)
    shade = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for i in range(36):
        a = int(230 * (1 - i / 36))
        sd.line((0, i, bw, i), fill=(10, 6, 7, a))
        sd.line((0, bh - 1 - i, bw, bh - 1 - i), fill=(10, 6, 7, a))
    box.alpha_composite(shade)
    frame.alpha_composite(box, (x0, y0))
    d2 = ImageDraw.Draw(frame)
    d2.rounded_rectangle((x0 - 4, y0 - 4, x0 + bw + 4, y0 + bh + 4), 14, outline=EMBER if not highlight else GOLD, width=3)
    d2.polygon([(x0 - 18, y0 + bh / 2 - 10), (x0 - 4, y0 + bh / 2), (x0 - 18, y0 + bh / 2 + 10)], fill=EMBER)
    d2.polygon([(x0 + bw + 18, y0 + bh / 2 - 10), (x0 + bw + 4, y0 + bh / 2), (x0 + bw + 18, y0 + bh / 2 + 10)], fill=EMBER)


def gif_giveaway_draw(names: list[str], winners: list[str], amounts: list[int], fps: int = 16,
                      meta: dict | None = None) -> bytes:
    rng = random.Random(len(names) * 7 + len(winners))
    names = names or ["?"]
    frames: list[Image.Image] = []
    durs: list[int] = []
    bg = background(W, H, 3.0)
    coin = emoji_coin().resize((34, 34), Image.LANCZOS)
    pos = rng.uniform(0, len(names))
    found: list[tuple[str, int]] = []
    for wi, (wname, amt) in enumerate(zip(winners, amounts)):
        target_idx = names.index(wname) if wname in names else 0
        # quay vài vòng rồi dừng đúng tên người thắng
        spins = 3 if wi == 0 else 2
        start = pos
        end = start + spins * len(names) + ((target_idx - start) % len(names))
        n = int(fps * (2.6 if wi == 0 else 1.8))
        for i in range(n):
            t = i / (n - 1)
            e = 1 - (1 - t) ** 3
            cur = start + (end - start) * e
            f = bg.copy()
            caption(f, "GIVEAWAY", 46, 34, BONE, BLOOD)
            subcaption(f, f"{len(names)} người tham gia · quay người thắng #{wi + 1}", 74, 14, (210, 170, 160))
            _reel(f, names, cur, highlight=False)
            _winners_strip(f, found, coin)
            frames.append(f)
            durs.append(int(1000 / fps * (1 + 2.5 * t * t)))  # chậm dần
        pos = end
        found.append((wname, amt))
        # khung loé sáng khi dừng
        for k in range(6):
            f = bg.copy()
            caption(f, "GIVEAWAY", 46, 34, BONE, BLOOD)
            subcaption(f, f"Người thắng #{wi + 1}!", 74, 15, GOLD)
            _reel(f, names, pos, highlight=True)
            if k % 2 == 0:
                g = Image.new("RGBA", f.size, (0, 0, 0, 0))
                ImageDraw.Draw(g).rounded_rectangle(((W - 300) // 2 - 10, 82, (W + 300) // 2 + 10, 234), 18,
                                                    outline=GOLD, width=10)
                f.alpha_composite(g.filter(ImageFilter.GaussianBlur(8)))
            _winners_strip(f, found, coin)
            frames.append(f)
            durs.append(140)
    if meta is not None:
        meta["total"] = sum(durs)
    # khung cuối giữ lâu
    durs[-1] = 4000
    return encode_gif(frames, durs, loop=False)


def _winners_strip(f: Image.Image, found: list[tuple[str, int]], coin: Image.Image) -> None:
    if not found:
        return
    d = ImageDraw.Draw(f)
    font = body_font(15)
    y = 246
    parts = found[-3:]
    total_w = sum(font.getlength(_fit(n, font, 110)) + 90 for n, _ in parts)
    x = (W - total_w) / 2
    for n, amt in parts:
        nm = _fit(n, font, 110)
        f.alpha_composite(coin.resize((20, 20)), (int(x), y - 10))
        d.text((x + 24, y), f"{nm} +{amt}", font=font, fill=GOLD, anchor="lm")
        x += font.getlength(nm) + 90
