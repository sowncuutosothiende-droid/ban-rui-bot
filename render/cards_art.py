"""Ảnh PNG: bảng nhiệm vụ và thẻ hồ sơ người chơi."""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFilter

from .art import (ASH, BLOOD, BONE, BRASS, EMBER, TIER_COLORS, _avatar_circle, _emoji_small, background, body_font,
                  shadow_text, title_font)

GOLD = (240, 195, 70)
GREEN = (90, 200, 120)
KIND_STYLE = {
    "daily": ("HẰNG NGÀY", EMBER),
    "weekly": ("HẰNG TUẦN", (190, 120, 255)),
    "server": ("SERVER", GOLD),
}
KIND_LABEL = {"daily": "HẰNG NGÀY", "weekly": "HẰNG TUẦN", "server": "SERVER"}


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _fit(text: str, font, width: float) -> str:
    while font.getlength(text) > width and len(text) > 3:
        text = text[:-2] + "…"
    return text


def _bar(d: ImageDraw.ImageDraw, box, frac: float, color, done: bool) -> None:
    x0, y0, x1, y1 = box
    r = (y1 - y0) // 2
    d.rounded_rectangle(box, r, fill=(28, 20, 22), outline=(70, 52, 50), width=1)
    w = (x1 - x0) * max(0.0, min(1.0, frac))
    if w >= 2 * r:
        d.rounded_rectangle((x0, y0, x0 + w, y1), r, fill=GREEN if done else color)
        d.rounded_rectangle((x0 + 3, y0 + 2, x0 + w - 3, y0 + (y1 - y0) * 0.4), r // 2, fill=(255, 255, 255, 50))


@dataclass
class QuestRow:
    kind: str
    text: str
    progress: int
    target: int
    reward: int
    claimed: bool
    ends: str = ""


def render_quest_board(name: str, rows: list[QuestRow], *, bonus_ready: bool = False, bonus: int = 0,
                       done_total: int = 0) -> bytes:
    W = 760
    row_h = 74
    kinds = [k for k in KIND_STYLE if any(r.kind == k for r in rows)]
    H = 120 + len(rows) * row_h + len(kinds) * 40 + 60
    f = background(W, H, 3.0).copy()
    d = ImageDraw.Draw(f, "RGBA")
    shadow_text(f, (W // 2, 46), "BẢNG NHIỆM VỤ", title_font(42), BONE, BLOOD)
    sub = _fit(f"{name}  ·  đã hoàn thành {done_total} nhiệm vụ", body_font(16), W - 80)
    d.text((W // 2, 86), sub, font=body_font(16), fill=(210, 170, 160), anchor="mm")
    y = 116
    coin = _emoji_small("br_coin", 26)
    for k in kinds:
        label, col = KIND_STYLE[k]
        d.text((34, y + 12), KIND_LABEL[k], font=title_font(22), fill=col, anchor="lm")
        d.line((34 + title_font(22).getlength(KIND_LABEL[k]) + 14, y + 13, W - 34, y + 13), fill=(*col, 90), width=2)
        y += 40
        for r in (r for r in rows if r.kind == k):
            done = r.progress >= r.target
            card = (24, y, W - 24, y + row_h - 10)
            fill = (18, 30, 20, 220) if r.claimed else ((40, 30, 10, 230) if done else (14, 10, 11, 220))
            outline = GREEN if r.claimed else (GOLD if done else (80, 60, 56))
            if done and not r.claimed:  # phát sáng: có thể nhận
                g = Image.new("RGBA", f.size, (0, 0, 0, 0))
                ImageDraw.Draw(g).rounded_rectangle(card, 14, outline=GOLD, width=6)
                f.alpha_composite(g.filter(ImageFilter.GaussianBlur(7)))
            d.rounded_rectangle(card, 14, fill=fill, outline=outline, width=2)
            tf = body_font(17)
            d.text((44, y + 18), _fit(r.text, tf, W - 290), font=tf, fill=BONE if not r.claimed else (170, 200, 175), anchor="lm")
            _bar(d, (44, y + 38, W - 300, y + 52), r.progress / max(1, r.target), (*col,), done)
            d.text((W - 290, y + 45), f"{min(r.progress, r.target)}/{r.target}", font=body_font(14), fill=ASH, anchor="lm")
            f.alpha_composite(coin, (W - 170, y + 8))
            d.text((W - 138, y + 21), f"{r.reward}", font=body_font(18), fill=GOLD, anchor="lm")
            state = "ĐÃ NHẬN" if r.claimed else ("NHẬN NGAY!" if done else r.ends)
            sc = GREEN if r.claimed else (GOLD if done else ASH)
            d.text((W - 44, y + 47), _fit(state, body_font(12), 140), font=body_font(12), fill=sc, anchor="rm")
            y += row_h
    foot = (f"Xong cả 3 nhiệm vụ ngày: +{bonus} xu thưởng thêm — SẴN SÀNG!" if bonus_ready
            else f"Xong cả 3 nhiệm vụ ngày để nhận thêm {bonus} xu")
    d.text((W // 2, H - 30), foot, font=body_font(15), fill=GOLD if bonus_ready else (170, 140, 130), anchor="mm")
    return _png(f)


@dataclass
class ProfileData:
    name: str
    avatar: Image.Image | None
    title: str
    tier: str
    stats: dict
    titles_owned: int
    titles_total: int
    rank: int | None = None


def _stat_box(f: Image.Image, d: ImageDraw.ImageDraw, x: int, y: int, w: int, label: str, value: str,
              emoji: str | None = None, color=BONE) -> None:
    d.rounded_rectangle((x, y, x + w, y + 70), 12, fill=(14, 10, 11, 215), outline=(80, 60, 56), width=1)
    tx = x + 14
    if emoji:
        f.alpha_composite(_emoji_small(emoji, 30), (x + 12, y + 20))
        tx = x + 50
    d.text((tx, y + 22), _fit(value, title_font(26), w - (tx - x) - 8), font=title_font(26), fill=color, anchor="lm")
    d.text((tx, y + 52), _fit(label, body_font(12, False), w - (tx - x) - 8), font=body_font(12, False), fill=ASH, anchor="lm")


def render_profile(p: ProfileData) -> bytes:
    W, H = 800, 440
    f = background(W, H, 3.0).copy()
    d = ImageDraw.Draw(f, "RGBA")
    st = p.stats
    tier_col = TIER_COLORS.get(p.tier, (BRASS, BRASS))[0] if p.title else BRASS
    # khung avatar phát sáng theo cấp danh hiệu
    g = Image.new("RGBA", f.size, (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse((30, 26, 158, 154), outline=tier_col, width=10)
    f.alpha_composite(g.filter(ImageFilter.GaussianBlur(8)))
    f.alpha_composite(_avatar_circle(p.avatar, p.name, 120, False), (34, 30))
    d.ellipse((32, 28, 156, 152), outline=tier_col, width=4)
    nf = title_font(44)
    d.text((182, 62), _fit(p.name.upper(), nf, W - 220), font=nf, fill=BONE, anchor="lm")
    if p.title:
        tier_emo = {"bronze": "br_tier_bronze", "silver": "br_tier_silver", "gold": "br_tier_gold",
                    "blood": "br_tier_blood"}.get(p.tier)
        if tier_emo:
            f.alpha_composite(_emoji_small(tier_emo, 30), (182, 92))
        d.text((220, 107), _fit(p.title, body_font(20), W - 260), font=body_font(20), fill=tier_col, anchor="lm")
    else:
        d.text((182, 107), "Chưa đeo danh hiệu", font=body_font(18, False), fill=ASH, anchor="lm")
    rank = f"#{p.rank} bảng giàu" if p.rank else ""
    d.text((182, 140), f"{p.titles_owned}/{p.titles_total} danh hiệu" + (f"   ·   {rank}" if rank else ""), font=body_font(14), fill=(200, 160, 150), anchor="lm")

    games = st.get("games", 0)
    wins = st.get("wins", 0)
    rate = wins / games if games else 0.0
    # thanh tỉ lệ thắng
    d.text((34, 190), "TỈ LỆ THẮNG", font=title_font(20), fill=EMBER, anchor="lm")
    d.text((W - 34, 190), f"{rate:.0%}  ·  {wins}W / {st.get('losses', 0)}L", font=body_font(16), fill=BONE, anchor="rm")
    _bar(d, (34, 206, W - 34, 224), rate, EMBER, False)

    bw = (W - 68 - 3 * 12) // 4
    boxes = [
        ("Xu trong ví", f"{st.get('coins', 0):,}".replace(",", "."), "br_coin", GOLD),
        ("Thắng Nhà Cái", str(st.get("dealer_wins", 0)), "br_dealer", BONE),
        ("Chuỗi thắng (kỷ lục)", f"{st.get('streak', 0)} ({st.get('best_streak', 0)})", None, EMBER),
        ("Cúp giải đấu", str(st.get("tournaments_won", 0)), "br_crown", GOLD),
        ("Lá đỏ gây ra", str(st.get("reds_dealt", 0)), "br_red", BONE),
        ("Thắng ổ quay", f"{st.get('gun_wins', 0)}/{st.get('gun_games', 0)}", "br_gun", BONE),
        ("Lãi mini game", f"{st.get('mg_profit', 0):+}", "br_dice", GREEN if st.get("mg_profit", 0) >= 0 else EMBER),
        ("Nhiệm vụ xong", str(st.get("quests_done", 0)), None, (190, 120, 255)),
    ]
    for i, (label, value, emo, col) in enumerate(boxes):
        x = 34 + (i % 4) * (bw + 12)
        y = 244 + (i // 4) * 82
        _stat_box(f, d, x, y, bw, label, value, emo, col)
    d.text((W // 2, H - 14), "BÀN RỦI", font=title_font(14), fill=(120, 60, 60), anchor="mm")
    return _png(f)
