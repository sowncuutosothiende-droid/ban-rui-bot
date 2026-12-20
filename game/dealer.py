"""Nhà Cái — AI đếm bài + kho thoại."""
from __future__ import annotations

import random

from .engine import Card, Game, Item, Player

DEALER_ID = 0
DEALER_NAME = "NHÀ CÁI"


class DealerBrain:
    """Mỗi lượt gọi `next_action` nhiều lần cho tới khi nhận về ("flip", target)."""

    def __init__(self, rng: random.Random | None = None, *, cheekiness: float = 0.35) -> None:
        self.rng = rng or random.Random()
        self.cheekiness = cheekiness
        self._turn_seen = -1
        self._used: set[Item] = set()

    def _target(self, game: Game, me: Player) -> Player:
        opps = game.opponents(me.id)
        # nhắm kẻ yếu nhất để kết liễu, hoà thì nhắm kẻ nhiều đồ nhất
        return min(opps, key=lambda o: (o.hp, -len(o.items)))

    def next_action(self, game: Game, me: Player) -> tuple[str, object]:
        if game.turn_count != self._turn_seen:
            self._turn_seen = game.turn_count
            self._used.clear()

        def can(it: Item) -> bool:
            return it in me.items and it not in self._used

        def use(it: Item) -> tuple[str, object]:
            self._used.add(it)
            return ("item", it)

        if me.hp < me.max_hp and can(Item.PILL):
            return use(Item.PILL)

        known = game.known_next(me.id)
        if known is None and len(game.deck) >= 2 and can(Item.LENS):
            return use(Item.LENS)

        p = game.red_probability(me.id)
        if known is None and 0.3 <= p <= 0.7 and can(Item.RADAR):
            return use(Item.RADAR)

        # khi chắc ăn lá đỏ thì muốn nhân đôi sát thương -> liều rút lá bí ẩn
        if can(Item.MYSTERY) and game.next_damage == 1 and not game.invert_next and (
            (known is Card.RED) or self.rng.random() < self.cheekiness * 0.5
        ):
            return use(Item.MYSTERY)

        if can(Item.HOURGLASS) and self.rng.random() < 0.15:
            return use(Item.HOURGLASS)  # chỉ để doạ, Nhà Cái không cần thêm giờ

        known = game.known_next(me.id)
        p = game.red_probability(me.id)
        target = self._target(game, me)
        if known is Card.RED or p > 0.5:
            return ("flip", target.id)
        if known is Card.BLACK or p < 0.5:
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
        "Hết giờ. Bàn tay con tự lật hộ con.",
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
    "surrender": [
        "Bỏ cuộc? Khôn ngoan. Hiếm thấy.",
        "Cửa ở phía sau. Đừng quay đầu lại.",
    ],
}


def line(key: str, rng: random.Random | None = None) -> str:
    r = rng or random
    return r.choice(LINES.get(key) or ["..."])
