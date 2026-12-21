"""Luật các mini game cược xu (thuần Python, không phụ thuộc Discord).

Mọi trò đều có "lợi thế nhà cái" nhỏ (kỳ vọng trả về ~95–97%) để xu không lạm phát.
Đây là xu ảo trong game, không quy đổi ra tiền thật.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

MIN_BET = 10
MAX_BET = 5000
POT_FEE = 0.05          # phí bàn khi người chơi cược với nhau

GAMES = {
    # khoá: (tên, emoji, mô tả ngắn)
    "doden": ("Đỏ hay Đen", "🟥", "Đoán màu lá bài — trúng ăn x1.9"),
    "taixiu": ("Tài Xỉu", "🎲", "3 xúc xắc: Tài 11–17 / Xỉu 4–10 ăn x2, Bão (3 mặt giống) ăn x30"),
    "caothap": ("Cao Thấp", "📈", "Đoán lá kế cao hay thấp hơn, nhân dồn, chốt lúc nào tuỳ bạn"),
    "domin": ("Bãi Bài Đỏ", "💣", "20 lá úp giấu vài lá ĐỎ — lật lá ĐEN để nhân xu, dính ĐỎ mất hết"),
    "quay": ("Vòng Quay Vận Mệnh", "🎡", "Quay bánh xe 16 ô, cao nhất x5"),
    "ruong": ("Ba Cái Rương", "🧰", "Chọn 1 trong 3 rương: x2.4 / x0.5 / trống"),
    "thachdau": ("Thách Đấu Xúc Xắc", "⚔️", "Cược với người khác, ai tổng 2 xúc xắc cao hơn ăn cả"),
}


def parse_bet(text: str, wallet: int) -> int | None:
    """'100', '1k', 'all'/'tat', 'nua'/'half' -> số xu (chưa kiểm tra giới hạn)."""
    t = text.strip().lower().replace(",", "").replace(".", "")
    if t in ("all", "tat", "tất", "tattay", "allin", "max"):
        return min(wallet, MAX_BET)
    if t in ("half", "nua", "nửa"):
        return wallet // 2
    mult = 1
    if t.endswith("k"):
        mult, t = 1000, t[:-1]
    t = t.removesuffix("xu")
    return int(t) * mult if t.isdigit() else None


def check_bet(bet: int | None, wallet: int) -> str | None:
    if bet is None:
        return "Số xu cược không hợp lệ."
    if bet < MIN_BET:
        return f"Cược tối thiểu {MIN_BET} xu."
    if bet > MAX_BET:
        return f"Cược tối đa {MAX_BET} xu."
    if bet > wallet:
        return f"Không đủ xu: bạn có {wallet}."
    return None


def payout(bet: int, mult: float) -> int:
    return int(math.floor(bet * mult + 1e-9))


# ------------------------------------------------------------------ Đỏ hay Đen
REDBLACK_MULT = 1.9


def red_black(rng: random.Random) -> str:
    return rng.choice(("red", "black"))


# ------------------------------------------------------------------ Tài Xỉu
TAIXIU_MULT = 2.0
TRIPLE_MULT = 30.0


def taixiu(rng: random.Random) -> tuple[list[int], int, str]:
    dice = [rng.randint(1, 6) for _ in range(3)]
    total = sum(dice)
    if dice[0] == dice[1] == dice[2]:
        result = "bao"
    else:
        result = "tai" if total >= 11 else "xiu"
    return dice, total, result


def taixiu_mult(choice: str, result: str) -> float:
    if choice == "bao":
        return TRIPLE_MULT if result == "bao" else 0.0
    return TAIXIU_MULT if choice == result else 0.0


# ------------------------------------------------------------------ Cao Thấp
HILO_EDGE = 0.96
HILO_MAX_STEPS = 10
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]


@dataclass
class HiLo:
    bet: int
    rng: random.Random
    current: int = 0
    mult: float = 1.0
    steps: int = 0
    history: list[int] = field(default_factory=list)
    over: bool = False
    lost: bool = False

    def __post_init__(self) -> None:
        self.current = self.rng.randint(1, 13)
        self.history.append(self.current)

    @staticmethod
    def chance(current: int, up: bool) -> float:
        return (13 - current) / 13 if up else (current - 1) / 13

    def step_mult(self, up: bool) -> float:
        p = self.chance(self.current, up)
        return HILO_EDGE / p if p > 0 else 0.0

    def guess(self, up: bool) -> bool:
        if self.over:
            raise ValueError("Ván đã xong.")
        if self.chance(self.current, up) == 0:
            raise ValueError("Không thể đoán hướng đó.")
        nxt = self.rng.randint(1, 13)
        ok = nxt > self.current if up else nxt < self.current
        sm = self.step_mult(up)
        self.current = nxt
        self.history.append(nxt)
        if ok:
            self.mult *= sm
            self.steps += 1
            if self.steps >= HILO_MAX_STEPS:
                self.over = True
        else:
            self.over = self.lost = True
            self.mult = 0.0
        return ok

    @property
    def value(self) -> int:
        return payout(self.bet, self.mult) if self.steps else self.bet


# ------------------------------------------------------------------ Bãi Bài Đỏ (dò mìn)
FIELD_SIZE = 20
MINES_EDGE = 0.97


@dataclass
class Minefield:
    bet: int
    reds: int
    rng: random.Random
    layout: list[bool] = field(default_factory=list)   # True = lá ĐỎ
    opened: set[int] = field(default_factory=set)
    over: bool = False
    lost: bool = False
    hit: int | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.reds <= 10:
            raise ValueError("Số lá đỏ phải từ 1 đến 10.")
        cells = [True] * self.reds + [False] * (FIELD_SIZE - self.reds)
        self.rng.shuffle(cells)
        self.layout = cells

    def mult_after(self, k: int) -> float:
        if k == 0:
            return 1.0
        m = 1.0
        for i in range(k):
            m *= (FIELD_SIZE - i) / (FIELD_SIZE - self.reds - i)
        return MINES_EDGE * m

    @property
    def mult(self) -> float:
        return 0.0 if self.lost else self.mult_after(len(self.opened))

    @property
    def next_mult(self) -> float:
        return self.mult_after(len(self.opened) + 1)

    def open(self, i: int) -> bool:
        """Lật ô i. Trả True nếu an toàn (ĐEN)."""
        if self.over or i in self.opened:
            raise ValueError("Ô này không lật được.")
        if self.layout[i]:
            self.over = self.lost = True
            self.hit = i
            return False
        self.opened.add(i)
        if len(self.opened) == FIELD_SIZE - self.reds:
            self.over = True
        return True

    @property
    def value(self) -> int:
        return payout(self.bet, self.mult) if self.opened else self.bet


# ------------------------------------------------------------------ Vòng quay
WHEEL = [0, 0.5, 1, 0, 2, 0.5, 0, 1.5, 0, 3, 0.5, 1, 0, 5, 0.5, 0]


def spin(rng: random.Random) -> int:
    return rng.randrange(len(WHEEL))


# ------------------------------------------------------------------ Rương
CHESTS = [2.4, 0.5, 0.0]


def chests(rng: random.Random) -> list[float]:
    c = list(CHESTS)
    rng.shuffle(c)
    return c


# ------------------------------------------------------------------ Thách đấu
def duel(rng: random.Random, max_rerolls: int = 3) -> list[tuple[list[int], list[int]]]:
    """Gieo tới khi phân thắng bại (tối đa max_rerolls lần hoà). Trả danh sách các lượt gieo."""
    rolls = []
    for _ in range(max_rerolls + 1):
        a = [rng.randint(1, 6), rng.randint(1, 6)]
        b = [rng.randint(1, 6), rng.randint(1, 6)]
        rolls.append((a, b))
        if sum(a) != sum(b):
            break
    return rolls


def pot_after_fee(pot: int) -> tuple[int, int]:
    fee = int(pot * POT_FEE)
    return pot - fee, fee


def expected_returns() -> dict[str, float]:
    """Kỳ vọng trả về của từng trò (dùng cho test và README)."""
    p_triple = 6 / 216
    p_tai = (sum(1 for a in range(1, 7) for b in range(1, 7) for c in range(1, 7)
                 if a + b + c >= 11 and not a == b == c)) / 216
    return {
        "doden": 0.5 * REDBLACK_MULT,
        "taixiu": p_tai * TAIXIU_MULT,
        "taixiu_bao": p_triple * TRIPLE_MULT,
        "caothap": HILO_EDGE,
        "domin": MINES_EDGE,
        "quay": sum(WHEEL) / len(WHEEL),
        "ruong": sum(CHESTS) / len(CHESTS),
    }
