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
    "baucua": ("Bầu Cua", "🦀", "Chọn 1 con, lắc 3 xúc xắc: ra 1 con ăn x2, 2 con x3, cả 3 con x10"),
    "xidach": ("Xì Dách", "🃏", "Rút bài sát 21 hơn Nhà Cái — Xì Dách x2.5, Xì Bàn x3, Ngũ Linh x3"),
    "duangua": ("Đua Ngựa", "🐎", "Chọn 1 trong 5 con ngựa, về nhất ăn x4.75"),
    "noxhu": ("Máy Xèng Nổ Hũ", "🎰", "3 cuộn: 2 hình giống x1.5, 3 hình giống tới x100"),
    "keo": ("Oẳn Tù Tì", "✂️", "Kéo / Búa / Bao với Nhà Cái — thắng x1.92, hoà trả lại"),
    "ronghoa": ("Rồng Hổ", "🐉", "Mỗi bên 1 lá, Rồng hay Hổ cao hơn ăn x2 — đặt Hoà ăn x12.5"),
    "doanso": ("Đoán Số", "🔢", "Đoán đúng số Nhà Cái quay ra (1–10) ăn x9.5"),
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


# ------------------------------------------------------------------ Bầu Cua
BAUCUA = {"bau": ("Bầu", "🍐"), "cua": ("Cua", "🦀"), "tom": ("Tôm", "🦐"),
          "ca": ("Cá", "🐟"), "ga": ("Gà", "🐓"), "nai": ("Nai", "🦌")}
BAUCUA_KEYS = list(BAUCUA)
BAUCUA_MULT = {0: 0, 1: 2, 2: 3, 3: 10}   # số con trùng -> nhận lại bao nhiêu lần tiền cược


def baucua_roll(rng: random.Random) -> list[str]:
    return [rng.choice(BAUCUA_KEYS) for _ in range(3)]


def baucua_mult(pick: str, faces: list[str]) -> float:
    return BAUCUA_MULT[faces.count(pick)]


# ------------------------------------------------------------------ Xì Dách (21)
XD_BLACKJACK = 2.5     # 2 lá = 21 (A + 10/J/Q/K)
XD_DOUBLE_ACE = 3.0    # Xì Bàn: 2 lá A
XD_FIVE = 3.0          # Ngũ Linh: 5 lá vẫn ≤ 21
XD_WIN = 2.0
XD_DEALER_STAND = 17


def card_value(rank: int) -> int:
    return 10 if rank >= 10 else rank


def hand_total(cards: list[int]) -> int:
    total = sum(card_value(c) for c in cards)
    aces = cards.count(1)
    while aces and total + 10 <= 21:   # A tính 11 nếu không quắc
        total += 10
        aces -= 1
    return total


def hand_kind(cards: list[int]) -> str:
    """'xiban' / 'xidach' / 'ngulinh' / 'quac' / 'thuong'."""
    if len(cards) == 2 and cards == [1, 1]:
        return "xiban"
    if len(cards) == 2 and hand_total(cards) == 21:
        return "xidach"
    t = hand_total(cards)
    if t > 21:
        return "quac"
    if len(cards) >= 5:
        return "ngulinh"
    return "thuong"


@dataclass
class XiDach:
    bet: int
    rng: random.Random
    shoe: list[int] = field(default_factory=list)
    player: list[int] = field(default_factory=list)
    dealer: list[int] = field(default_factory=list)
    over: bool = False
    result: str = ""     # lý do kết thúc
    mult: float = 0.0

    def __post_init__(self) -> None:
        self.shoe = [r for r in range(1, 14) for _ in range(4)] * 2
        self.rng.shuffle(self.shoe)
        self.player = [self.draw(), self.draw()]
        self.dealer = [self.draw(), self.draw()]
        pk, dk = hand_kind(self.player), hand_kind(self.dealer)
        if pk in ("xiban", "xidach") or dk in ("xiban", "xidach"):
            self._settle()

    def draw(self) -> int:
        return self.shoe.pop()

    @property
    def total(self) -> int:
        return hand_total(self.player)

    @property
    def can_hit(self) -> bool:
        return not self.over and self.total < 21 and len(self.player) < 5

    def hit(self) -> int:
        if not self.can_hit:
            raise ValueError("Không rút thêm được nữa.")
        c = self.draw()
        self.player.append(c)
        if self.total > 21 or len(self.player) >= 5 or self.total == 21:
            self.stand()
        return c

    def stand(self) -> None:
        if self.over:
            return
        if hand_kind(self.player) not in ("quac", "ngulinh"):
            while hand_total(self.dealer) < XD_DEALER_STAND and len(self.dealer) < 5:
                self.dealer.append(self.draw())
        self._settle()

    def _settle(self) -> None:
        self.over = True
        pk, dk = hand_kind(self.player), hand_kind(self.dealer)
        rank = {"xiban": 5, "xidach": 4, "ngulinh": 3}
        if pk == "quac":
            self.mult, self.result = 0, "Quắc (quá 21)"
        elif pk in rank or dk in rank:
            pr, dr = rank.get(pk, 0), rank.get(dk, 0)
            if pr > dr:
                self.mult = {"xiban": XD_DOUBLE_ACE, "xidach": XD_BLACKJACK, "ngulinh": XD_FIVE}[pk]
                self.result = {"xiban": "XÌ BÀN!", "xidach": "XÌ DÁCH!", "ngulinh": "NGŨ LINH!"}[pk]
            elif pr == dr:
                self.mult, self.result = 1, "Hoà"
            else:
                self.mult = 0
                self.result = {"xiban": "Nhà Cái Xì Bàn", "xidach": "Nhà Cái Xì Dách", "ngulinh": "Nhà Cái Ngũ Linh"}[dk]
        else:
            p, d = hand_total(self.player), hand_total(self.dealer)
            if d > 21 or p > d:
                self.mult, self.result = XD_WIN, "Nhà Cái quắc" if d > 21 else f"{p} hơn {d}"
            elif p == d:
                self.mult, self.result = 1, f"Hoà {p}"
            else:
                self.mult, self.result = 0, f"{p} thua {d}"

    @property
    def paid(self) -> int:
        return payout(self.bet, self.mult) if self.over else 0


# ------------------------------------------------------------------ Đua ngựa
HORSES = [("Hắc Phong", (40, 40, 48)), ("Xích Thố", (170, 40, 30)), ("Bạch Long", (225, 220, 210)),
          ("Kim Mã", (210, 170, 60)), ("Thanh Vân", (60, 110, 170))]
HORSE_MULT = 4.75


def race(rng: random.Random, steps: int = 40) -> tuple[int, list[list[float]]]:
    """Trả (ngựa thắng, vị trí từng bước 0..1). Ai về nhất do bốc thăm trước, đường chạy dựng theo kết quả."""
    n = len(HORSES)
    winner = rng.randrange(n)
    finish = [rng.uniform(0.80, 0.96) for _ in range(n)]
    finish[winner] = 1.0
    paths = []
    for h in range(n):
        speeds = [rng.uniform(0.6, 1.4) for _ in range(steps)]
        if h == winner:  # ngựa thắng hay bứt tốc cuối
            for k in range(steps * 2 // 3, steps):
                speeds[k] *= 1.35
        tot = sum(speeds)
        pos, acc = [], 0.0
        for sp in speeds:
            acc += sp
            pos.append(acc / tot * finish[h])
        paths.append(pos)
    return winner, paths


# ------------------------------------------------------------------ Máy xèng
SLOT = {  # mã: (tên, trọng số, x3 giống)
    "dealer": ("Nhà Cái", 1, 100),
    "crown": ("Vương miện", 3, 30),
    "coin": ("Xu vàng", 5, 15),
    "dice": ("Xúc xắc", 7, 10),
    "candle": ("Nến", 9, 6),
    "skull": ("Đầu lâu", 6, 0),
}
SLOT_PAIR = 1.5   # 2 hình giống nhau (không phải đầu lâu)


def slot_spin(rng: random.Random) -> list[str]:
    keys = list(SLOT)
    w = [SLOT[k][1] for k in keys]
    return [rng.choices(keys, w)[0] for _ in range(3)]


def slot_mult(reels: list[str]) -> float:
    a, b, c = reels
    if a == b == c:
        return SLOT[a][2]
    for k in set(reels):
        if reels.count(k) == 2 and k != "skull":
            return SLOT_PAIR
    return 0


def slot_ev() -> float:
    keys = list(SLOT)
    tot = sum(SLOT[k][1] for k in keys)
    ev = 0.0
    for a in keys:
        for b in keys:
            for c in keys:
                p = SLOT[a][1] * SLOT[b][1] * SLOT[c][1] / tot ** 3
                ev += p * slot_mult([a, b, c])
    return ev


# ------------------------------------------------------------------ Oẳn tù tì
RPS = {"keo": ("Kéo", "✂️"), "bua": ("Búa", "✊"), "bao": ("Bao", "✋")}
RPS_BEATS = {"keo": "bao", "bua": "keo", "bao": "bua"}
RPS_WIN = 1.92


def rps(pick: str, rng: random.Random) -> tuple[str, float]:
    """Trả (Nhà Cái ra gì, hệ số)."""
    dealer = rng.choice(list(RPS))
    if dealer == pick:
        return dealer, 1.0
    return dealer, RPS_WIN if RPS_BEATS[pick] == dealer else 0.0


# ------------------------------------------------------------------ Rồng Hổ
DT_WIN = 2.0
DT_TIE = 12.5
DT_TIE_REFUND = 0.5   # đặt Rồng/Hổ mà ra Hoà: trả lại nửa


def dragon_tiger(side: str, rng: random.Random) -> tuple[int, int, float]:
    """side: 'rong' / 'ho' / 'hoa'. Trả (lá Rồng, lá Hổ, hệ số)."""
    r, h = rng.randint(1, 13), rng.randint(1, 13)
    if r == h:
        return r, h, DT_TIE if side == "hoa" else DT_TIE_REFUND
    winner = "rong" if r > h else "ho"
    return r, h, DT_WIN if side == winner else 0.0


# ------------------------------------------------------------------ Đoán số
GUESS_MAX = 10
GUESS_MULT = 9.5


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
        "baucua": sum(m * p for m, p in zip((0, 2, 3, 10), (125 / 216, 75 / 216, 15 / 216, 1 / 216))),
        "duangua": HORSE_MULT / len(HORSES),
        "noxhu": slot_ev(),
        "keo": (RPS_WIN + 1) / 3,
        "ronghoa": (12 / 13) / 2 * DT_WIN + (1 / 13) * DT_TIE_REFUND,
        "ronghoa_hoa": DT_TIE / 13,
        "doanso": GUESS_MULT / GUESS_MAX,
    }
