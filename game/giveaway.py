"""Giveaway xu: luật chia thưởng, chọn người thắng, đọc thời lượng."""
from __future__ import annotations

import random
import re

MIN_AMOUNT = 50
MAX_ADMIN_AMOUNT = 50_000     # admin tặng xu "từ trên trời" tối đa bao nhiêu mỗi giveaway
MAX_WINNERS = 10
MIN_MINUTES = 1
MAX_MINUTES = 7 * 24 * 60
MAX_OPEN_PER_GUILD = 5


def parse_minutes(text: str) -> int | None:
    """'30' / '30p' / '30m' / '2h' / '2g' / '1d' / '1ngay' -> số phút."""
    m = re.fullmatch(r"(\d+)\s*(p|ph|phut|phút|m|min|h|g|gio|giờ|d|ng|ngay|ngày)?", text.strip().lower())
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2) or "p"
    if unit in ("h", "g", "gio", "giờ"):
        n *= 60
    elif unit in ("d", "ng", "ngay", "ngày"):
        n *= 1440
    return n


def check(amount: int, winners: int, minutes: int, *, minted: bool, wallet: int, open_count: int) -> str | None:
    if open_count >= MAX_OPEN_PER_GUILD:
        return f"Server đang có {MAX_OPEN_PER_GUILD} giveaway chạy cùng lúc rồi — đợi bớt đã."
    if not 1 <= winners <= MAX_WINNERS:
        return f"Số người thắng từ 1 đến {MAX_WINNERS}."
    if not MIN_MINUTES <= minutes <= MAX_MINUTES:
        return "Thời gian từ 1 phút đến 7 ngày."
    if amount < max(MIN_AMOUNT, winners):
        return f"Tổng xu tối thiểu {max(MIN_AMOUNT, winners)}."
    if minted and amount > MAX_ADMIN_AMOUNT:
        return f"Admin tặng tối đa {MAX_ADMIN_AMOUNT} xu mỗi giveaway."
    if not minted and amount > wallet:
        return f"Bạn chỉ có {wallet} xu — không đủ tặng {amount}."
    return None


def split(amount: int, k: int) -> list[int]:
    """Chia đều, phần lẻ cho người thắng đầu tiên."""
    base = amount // k
    out = [base] * k
    out[0] += amount - base * k
    return out


def pick(entries: list[tuple[int, str]], k: int, rng: random.Random | None = None) -> list[tuple[int, str]]:
    rng = rng or random.SystemRandom()
    return rng.sample(entries, min(k, len(entries)))
