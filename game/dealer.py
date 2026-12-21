"""Nhà Cái — AI đếm bài + kho thoại."""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

from .engine import Card, Game, Item, Player

DEALER_ID = 0
DEALER_NAME = "NHÀ CÁI"
WEIGHTS_PATH = Path(__file__).with_name("dealer_weights.json")


DIFFICULTY = {
    # khoá: (tên, mô tả, hệ số xu khi thắng)
    "de": ("😶 Dễ", "Nhà Cái lơ đễnh, hay đoán bừa.", 0.6),
    "thuong": ("🎩 Thường", "Nhà Cái đếm bài và dùng đồ có tính toán.", 1.0),
    "acmong": ("👁️ Ác mộng", "Nhà Cái thêm 1 ❤, thêm 1 vật phẩm mỗi vòng, không bao giờ sai lầm.", 2.0),
}


@dataclass
class Weights:
    """Các ngưỡng quyết định của Nhà Cái. Giá trị mặc định là bản viết tay;
    `scripts/train_dealer.py` tự đấu hàng trăm nghìn ván để tìm bộ tốt hơn rồi lưu vào dealer_weights.json."""
    attack_p: float = 0.5       # xác suất ĐỎ > ngưỡng này -> hướng về đối thủ
    self_p: float = 0.5         # xác suất ĐỎ < ngưỡng này -> lật về mình (để được đi tiếp)
    mirror_p: float = 0.6       # đối thủ dựng gương: chỉ liều ném khi chắc ĐỎ hơn ngưỡng này
    radar_lo: float = 0.3
    radar_hi: float = 0.7
    candle_lo: float = 0.4
    candle_hi: float = 0.65
    lens_min_deck: float = 2
    pact_min_hp: float = 3
    pact_max_items: float = 3
    amulet_hp: float = 2
    mystery_greed: float = 0.175  # xác suất rút lá bí ẩn khi chưa chắc lá kế ĐỎ
    dice_min_hp: float = 1.0      # chỉ gieo xúc xắc khi máu >= tỉ lệ này * máu tối đa
    pill_missing: float = 1       # thiếu bao nhiêu ❤ mới uống thuốc
    aggr_amulet: float = 0.6      # đối thủ ưa tấn công hơn mức này -> đeo bùa sớm
    kill_p: float = 0.3           # đối thủ chỉ còn đủ máu cho 1 lá ĐỎ: ném khi xác suất ĐỎ > ngưỡng này (kết liễu)
    danger_p: float = 0.3         # Nhà Cái còn 1 ❤: ném khi xác suất ĐỎ > ngưỡng này (lật về mình mà ĐỎ là chết)

    BOUNDS = {
        "attack_p": (0.3, 0.7), "self_p": (0.3, 0.7), "mirror_p": (0.5, 1.0),
        "radar_lo": (0.0, 0.5), "radar_hi": (0.5, 1.0), "candle_lo": (0.0, 0.6), "candle_hi": (0.4, 1.0),
        "lens_min_deck": (1, 4), "pact_min_hp": (2, 6), "pact_max_items": (0, 6), "amulet_hp": (1, 6),
        "mystery_greed": (0.0, 1.0), "dice_min_hp": (0.0, 1.0), "pill_missing": (1, 3), "aggr_amulet": (0.3, 1.0),
        "kill_p": (0.0, 0.7), "danger_p": (0.0, 0.7),
    }

    def to_dict(self) -> dict[str, float]:
        return {k: round(float(getattr(self, k)), 4) for k in self.BOUNDS}

    @classmethod
    def from_dict(cls, d: dict) -> "Weights":
        w = cls()
        for k, (lo, hi) in cls.BOUNDS.items():
            if k in d:
                setattr(w, k, min(hi, max(lo, float(d[k]))))
        return w

    @classmethod
    def load(cls, path: Path = WEIGHTS_PATH) -> "Weights":
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8"))["weights"])
        except (OSError, ValueError, KeyError):
            return cls()


TRAINED: Weights | None = None


def trained_weights() -> Weights:
    global TRAINED
    if TRAINED is None:
        TRAINED = Weights.load()
    return TRAINED


# ------------------------------------------------------------------ trí nhớ về từng người chơi
ALERT_NAMES = ["", "🧐 Cảnh giác", "😠 Ghi thù", "👁️ Thù dai"]


OPPONENT_NAMES = {"cao_thu": "Cao thủ đếm bài", "ban_cu": "Chính nó (bản trước)", "dem_bai": "Người đếm bài",
                  "hung_hang": "Kẻ hung hăng", "ngau_nhien": "Người bấm bừa"}


def training_info(path: Path = WEIGHTS_PATH) -> dict:
    """Thông tin huấn luyện lưu cùng trọng số (để khoe trong /br nhacai)."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def alert_level(recent: str) -> int:
    """recent: chuỗi kết quả gần nhất của người chơi khi đấu Nhà Cái ('W' thắng / 'L' thua).
    Người chơi càng hay thắng, Nhà Cái càng nghiêm túc (0–3)."""
    recent = recent[-10:]
    if len(recent) < 3:
        return 0
    rate = recent.count("W") / len(recent)
    streak = len(recent) - len(recent.rstrip("W"))
    level = 3 if rate >= 0.7 else 2 if rate >= 0.55 else 1 if rate >= 0.4 else 0
    if streak >= 3:
        level = max(level, 2)
    return level


@dataclass
class Profile:
    """Những gì Nhà Cái nhớ về một người chơi."""
    recent: str = ""
    unsure_attack: int = 0     # số lần ném về đối thủ khi chưa chắc màu
    unsure_total: int = 0

    @property
    def aggression(self) -> float:
        # làm trơn với 4 lần giả định 50/50 để người mới không bị đoán bừa
        return (self.unsure_attack + 2) / (self.unsure_total + 4)

    @property
    def alert(self) -> int:
        return alert_level(self.recent)


class DealerBrain:
    """Mỗi lượt gọi `next_action` nhiều lần cho tới khi nhận về ("flip", target)."""

    def __init__(self, rng: random.Random | None = None, *, cheekiness: float | None = None, level: str = "thuong",
                 weights: Weights | None = None, alert: int = 0, aggression: float = 0.5) -> None:
        self.rng = rng or random.Random()
        self.level = level if level in DIFFICULTY else "thuong"
        self.w = weights or trained_weights()
        if cheekiness is not None:
            self.w = Weights.from_dict({**self.w.to_dict(), "mystery_greed": cheekiness * 0.5})
        self.alert = max(0, min(3, alert))
        self.aggression = aggression
        # càng bị người chơi thắng nhiều, Nhà Cái càng ít sơ suất
        damp = (1.0, 0.4, 0.15, 0.0)[self.alert]
        self.blunder = {"de": 0.35, "thuong": 0.0, "acmong": 0.0}[self.level] * damp
        self.item_skip = {"de": 0.5, "thuong": 0.0, "acmong": 0.0}[self.level] * damp
        self._turn_seen = -1
        self._used: set[Item] = set()

    def _target(self, game: Game, me: Player) -> Player:
        opps = game.opponents(me.id)
        # tránh kẻ đang dựng gương, nhắm kẻ yếu nhất, hoà thì nhắm kẻ nhiều đồ nhất
        return min(opps, key=lambda o: (o.mirror, o.shield, o.hp, -len(o.items)))

    def next_action(self, game: Game, me: Player) -> tuple[str, object]:
        w = self.w
        if game.turn_count != self._turn_seen:
            self._turn_seen = game.turn_count
            self._used.clear()

        def can(it: Item) -> bool:
            return it in me.items and it not in self._used and self.rng.random() >= self.item_skip

        def use(it: Item) -> tuple[str, object]:
            self._used.add(it)
            return ("item", it)

        target = self._target(game, me)
        # sơ suất (độ khó Dễ): chỉ đoán bừa khi chưa biết gì — đã soi / dò ra màu
        # hoặc vừa dùng đồ trong lượt này thì không bao giờ vứt bỏ thông tin đó
        if (self.blunder and not self._used and game.known_next(me.id) is None
                and self.rng.random() < self.blunder):
            return ("flip", self.rng.choice([me.id, target.id]))

        if me.max_hp - me.hp >= round(w.pill_missing) and can(Item.PILL):
            return use(Item.PILL)
        if me.hp >= round(w.pact_min_hp) and len(me.items) <= round(w.pact_max_items) and can(Item.PACT):
            return use(Item.PACT)
        amulet_hp = round(w.amulet_hp) + (1 if self.aggression >= w.aggr_amulet else 0)
        if not me.shield and me.hp <= amulet_hp and can(Item.AMULET):
            return use(Item.AMULET)
        if not me.mirror and can(Item.MIRROR):
            return use(Item.MIRROR)
        if me.hp >= w.dice_min_hp * me.max_hp and can(Item.DICE):
            return use(Item.DICE)

        known = game.known_next(me.id)
        if known is None and len(game.deck) >= round(w.lens_min_deck) and can(Item.LENS):
            return use(Item.LENS)

        p = game.red_probability(me.id)
        if known is None and w.radar_lo <= p <= w.radar_hi and can(Item.RADAR):
            return use(Item.RADAR)
        # không chắc mà lá trên cùng nguy hiểm -> đốt nó đi
        if known is None and w.candle_lo <= p <= w.candle_hi and len(game.deck) >= 2 and can(Item.CANDLE):
            return use(Item.CANDLE)

        # khi chắc ăn lá đỏ thì muốn nhân đôi sát thương -> liều rút lá bí ẩn
        if can(Item.MYSTERY) and game.next_damage == 1 and not game.invert_next and (
            (known is Card.RED) or self.rng.random() < w.mystery_greed
        ):
            return use(Item.MYSTERY)

        if can(Item.HOURGLASS) and self.rng.random() < 0.15:
            return use(Item.HOURGLASS)  # chỉ để doạ, Nhà Cái không cần thêm giờ

        known = game.known_next(me.id)
        p = game.red_probability(me.id)
        target = self._target(game, me)
        if target.mirror:
            # ĐỎ ném vào gương thì dội về mình — nhưng vẫn làm vỡ gương (có bùa thì bùa đỡ luôn),
            # nên khi khả năng ĐỎ cao cứ ném để phá gương; khả năng thấp thì lật về mình để được đi tiếp
            if known is Card.RED or p > w.mirror_p:
                return ("flip", target.id)
            return ("flip", me.id)
        attack_p = w.attack_p
        if target.hp + target.shield <= game.next_damage + game.red_bonus:
            attack_p = w.kill_p        # một lá ĐỎ là kết liễu
        if me.hp <= 1 and not me.shield:
            attack_p = min(attack_p, w.danger_p)  # sắp chết: lật về mình rủi ro hơn
        if known is Card.RED or p > attack_p:
            return ("flip", target.id)
        if known is Card.BLACK or p < w.self_p:
            return ("flip", me.id)
        return ("flip", target.id if self.rng.random() < 0.5 else me.id)


LINES: dict[str, list[str]] = {
    "greet": [
        "Ngồi đi. Ghế còn ấm đấy... người trước không đứng dậy được.",
        "Luật đơn giản thôi. Lật bài. Cầu nguyện. Lặp lại.",
        "Ta không gian lận. Ta chỉ... không bao giờ thua.",
        "Ký vào đây. Không, không cần đọc đâu.",
    ],
    "round": [
        "Bài đã nạp. Hãy nhớ kỹ những gì con thấy.",
        "Đỏ là đau. Đen là im lặng. Đếm cho kỹ vào.",
        "Xáo... xáo... xáo. Con còn nhớ được bao nhiêu?",
        "Một vòng mới. Một cơ hội mới để sai lầm.",
    ],
    "think": [
        "Hmm...",
        "*gõ móng tay lên mặt bàn*",
        "Để ta nghe thử xấp bài nói gì...",
        "*nghiêng đầu, nhìn con không chớp mắt*",
        "Thú vị đấy.",
    ],
    "dealer_self": [
        "Ta tin vào chính ta.",
        "Lá này... là của ta.",
        "Xem kỹ nhé.",
    ],
    "dealer_other": [
        "Lá này dành cho con.",
        "Mở to mắt ra nào.",
        "Đừng run. Run cũng chẳng thay đổi được gì.",
    ],
    "player_hit": [
        "Đau không? Ta hỏi thật đấy.",
        "Một giọt. Rồi sẽ thêm nhiều giọt nữa.",
        "*mỉm cười rất chậm*",
        "Xấp bài không bao giờ nói dối.",
    ],
    "dealer_hit": [
        "...Chỉ là một vết xước.",
        "Hừm. Con may đấy. Đừng quen.",
        "*bàn tay ngừng gõ trong một khoảnh khắc*",
        "Ta sẽ nhớ chuyện này.",
    ],
    "blank": [
        "Im lặng... đáng thất vọng.",
        "Lá trống. Lần này thôi.",
        "Thở ra đi. Chưa phải bây giờ.",
    ],
    "dealer_item": [
        "Ta có vài món đồ chơi.",
        "Công cụ của nghề.",
        "Đừng nhìn tay ta. Nhìn bài kìa.",
    ],
    "player_item": [
        "Đồ chơi không cứu được con đâu.",
        "Cứ dùng đi. Ta đợi.",
        "Ồ? Ranh mãnh đấy.",
    ],
    "low_hp": [
        "Con đang lạnh dần. Ta cảm nhận được.",
        "Ánh đèn mờ rồi, phải không?",
        "Chỉ còn một hơi thở nữa thôi.",
    ],
    "timeout": [
        "Do dự cũng là một lựa chọn. Một lựa chọn tệ.",
        "Bàn không chờ ai cả. Lượt của con bị huỷ.",
        "Im lặng lâu quá. Ta chuyển bài cho người khác.",
    ],
    "forfeit": [
        "Kẻ bỏ đi giữa ván thì thua. Luật của bàn.",
        "Ghế trống quá lâu. Ta xử thua.",
    ],
    "remember": [
        "Ta nhớ mặt con. Lần trước con gặp may. Lần này thì không.",
        "Ta đã xem lại từng nước đi của con. Từng nước một.",
        "Con thắng ta quá nhiều rồi. Ta đã học được cách con chơi.",
        "Lại là con. Lần này Nhà Cái không đùa nữa.",
    ],
    "dealer_win": [
        "Ghế này lại trống rồi. Người tiếp theo?",
        "Như mọi khi.",
        "Ta sẽ giữ chữ ký của con. Mãi mãi.",
    ],
    "dealer_lose": [
        "...Lần này thôi.",
        "Con đã thắng một ván. Không phải cả cuộc chơi.",
        "Cầm lấy phần thưởng và đi đi. Trước khi ta đổi ý.",
    ],
    "pvp_win": [
        "Một người đứng dậy. Một người ở lại với ta.",
        "Bàn đã chọn được kẻ sống sót.",
    ],
    "mirror": [
        "Gương à? Ta đã thấy bộ mặt mình trong đó... và ta không sợ.",
        "Một trò ảo thuật rẻ tiền. Nhưng hiệu quả.",
    ],
    "shield": [
        "Bùa chú không cứu được ai mãi mãi.",
        "Lá bùa ấy rồi cũng sẽ vỡ.",
    ],
    "event": [
        "Bàn đã đổi luật. Con có để ý không?",
        "Đêm nay khác lắm. Cảm nhận đi.",
        "Ngay cả ta cũng không chọn được điều này.",
    ],
    "nightmare_greet": [
        "Con chọn Ác mộng? Tốt. Ta đã chờ ai đó dám như vậy.",
        "Đèn sẽ không bật lại đâu.",
    ],
    # Nhà Cái nói khi tự dùng từng món đồ
    "use_lens": ["Để ta xem con sắp nhận được gì...", "Mắt ta thấy xuyên qua mặt lưng.", "*cúi xuống, liếc rất nhanh*"],
    "use_radar": ["Rè... rè... Xấp bài đang thì thầm với ta.", "Con số không bao giờ nói dối."],
    "use_candle": ["Lá này... không xứng có mặt ở đây.", "Đốt đi. Ta không thích nó."],
    "use_pill": ["Một viên cho tỉnh táo.", "*nuốt khan* Tiếp tục."],
    "use_amulet": ["Thử chạm vào ta xem.", "Bùa này đã sống sót qua nhiều kẻ hơn con."],
    "use_mirror": ["Ném gì vào ta, con nhận lại đúng thứ đó.", "Nhìn vào gương đi. Thấy sợ chưa?"],
    "use_mystery": ["Chút hỗn loạn cho vui.", "Luật lệ? Ta viết lại được."],
    "use_pact": ["Máu đổi đồ. Giao kèo công bằng.", "Một giọt máu của ta đáng giá hơn con nghĩ."],
    "use_dice": ["Để vận mệnh quyết định... lần này thôi.", "*tung xúc xắc, không thèm nhìn*"],
    "use_hourglass": ["Ta có cả đời để chờ.", "Thời gian đứng về phía ta."],
    "surrender": [
        "Bỏ cuộc? Khôn ngoan. Hiếm thấy.",
        "Cửa ở phía sau. Đừng quay đầu lại.",
    ],
}


def line(key: str, rng: random.Random | None = None) -> str:
    r = rng or random
    return r.choice(LINES.get(key) or ["..."])
