"""Luật chơi BÀN RỦI — thuần Python, không phụ thuộc Discord.

Mỗi vòng, Nhà Cái nạp một xấp bài úp gồm lá ĐỎ (lời nguyền, -1 sinh lực)
và lá ĐEN (lá trống). Mọi người được biết số đỏ/đen lúc nạp, sau đó bài
được xáo. Tới lượt, người chơi lật lá trên cùng và chọn hướng nó về
chính mình hoặc về một đối thủ:

* ĐỎ  -> người bị hướng tới mất sinh lực, lượt chuyển đi.
* ĐEN hướng về mình -> an toàn VÀ được giữ lượt.
* ĐEN hướng về đối thủ -> không ai sao, lượt chuyển đi.

Hết bài thì sang vòng mới (nạp bài + chia vật phẩm). Còn 1 người sống thì thắng.
"""
from __future__ import annotations

import itertools
import random
from dataclasses import dataclass, field
from enum import Enum


class Card(str, Enum):
    RED = "red"      # lá lời nguyền
    BLACK = "black"  # lá trống

    @property
    def label(self) -> str:
        return "ĐỎ" if self is Card.RED else "ĐEN"

    def flipped(self) -> "Card":
        return Card.BLACK if self is Card.RED else Card.RED


class Item(str, Enum):
    LENS = "lens"            # 🔍 Kính soi
    PILL = "pill"            # 💊 Thuốc hồi phục
    RADAR = "radar"          # 📻 Máy dò
    MYSTERY = "mystery"      # 🃏 Lá bài bí ẩn
    HOURGLASS = "hourglass"  # ⏳ Đồng hồ cát


ITEM_INFO: dict[Item, tuple[str, str, str]] = {
    # item: (emoji dự phòng, tên, mô tả)
    Item.LENS: ("🔍", "Kính soi", "Nhìn trộm lá bài kế tiếp (chỉ mình bạn thấy)."),
    Item.PILL: ("💊", "Thuốc hồi phục", "Hồi 1 sinh lực (không vượt tối đa)."),
    Item.RADAR: ("📻", "Máy dò", "Đếm số lá đỏ/đen còn lại + dò trộm 1 lá ngẫu nhiên phía sau."),
    Item.MYSTERY: ("🃏", "Lá bài bí ẩn", "Bẻ luật vòng đấu: một hiệu ứng ngẫu nhiên."),
    Item.HOURGLASS: ("⏳", "Đồng hồ cát", "Thêm 30 giây suy nghĩ cho lượt này."),
}

MYSTERY_EFFECTS = ("double", "invert", "shuffle", "chain", "tribute")
MYSTERY_TEXT = {
    "double": "🩸 **Lời nguyền kép** — lá ĐỎ kế tiếp gây **2** sát thương.",
    "invert": "🔄 **Đảo chiều** — lá kế tiếp sẽ **đổi màu** khi lật.",
    "shuffle": "🌀 **Xáo lại** — xấp bài còn lại bị xáo trộn, mọi thông tin soi trước bị xoá.",
    "chain": "⛓️ **Xiềng xích** — {target} bị **mất lượt** kế tiếp.",
    "tribute": "🫴 **Cống nạp** — cướp {item} của {target}.",
}

TIME_BONUS = 30
_ids = itertools.count(1)


@dataclass(eq=False)
class Slot:
    """Một lá bài vật lý trong xấp (id riêng để theo dõi ai đã soi lá nào)."""
    color: Card
    id: int = field(default_factory=lambda: next(_ids))


@dataclass(eq=False)
class Player:
    id: int
    name: str
    max_hp: int
    hp: int = -1
    is_ai: bool = False
    items: list[Item] = field(default_factory=list)
    skip_turns: int = 0
    surrendered: bool = False
    # thống kê trong trận
    reds_dealt: int = 0
    reds_taken: int = 0
    items_used: int = 0

    def __post_init__(self) -> None:
        if self.hp < 0:
            self.hp = self.max_hp

    @property
    def alive(self) -> bool:
        return self.hp > 0 and not self.surrendered


@dataclass
class RoundInfo:
    number: int
    reds: int
    blacks: int
    dealt: dict[int, list[Item]]


@dataclass
class FlipResult:
    actor: Player
    target: Player
    card: Card              # màu thực sự sau khi áp hiệu ứng
    original: Card          # màu in trên lá (trước khi đảo chiều)
    inverted: bool
    damage: int
    eliminated: bool
    extra_turn: bool
    round_over: bool
    game_over: bool
    winner: Player | None


@dataclass
class ItemResult:
    ok: bool
    public: str             # thông báo cho cả bàn
    private: str = ""       # chỉ người dùng thấy (kính soi, máy dò)
    effect: str = ""        # hiệu ứng lá bí ẩn (nếu có)


class GameError(Exception):
    pass


class Game:
    def __init__(
        self,
        players: list[Player],
        *,
        rng: random.Random | None = None,
        items_per_round: int = 2,
        max_items: int = 6,
        min_cards: int = 3,
        max_cards: int = 8,
    ) -> None:
        if len(players) < 2:
            raise GameError("Cần ít nhất 2 người chơi.")
        self.players = players
        self.rng = rng or random.Random()
        self.items_per_round = items_per_round
        self.max_items = max_items
        self.min_cards = min_cards
        self.max_cards = max_cards

        self.deck: list[Slot] = []
        self.round_no = 0
        self.turn_index = 0
        self.history: list[str] = []
        self.knowledge: dict[int, dict[int, Card]] = {p.id: {} for p in players}
        self.next_damage = 1
        self.invert_next = False
        self.time_bonus = 0
        self.turn_count = 0
        self.last_card: Card | None = None
        self.round_reds = 0
        self.round_blacks = 0
        self.ended = False
        self.winner: Player | None = None

    # ------------------------------------------------------------------ query
    @property
    def alive_players(self) -> list[Player]:
        return [p for p in self.players if p.alive]

    @property
    def current(self) -> Player:
        return self.players[self.turn_index]

    def player(self, pid: int) -> Player:
        for p in self.players:
            if p.id == pid:
                return p
        raise GameError("Người chơi không có trong bàn.")

    def opponents(self, pid: int) -> list[Player]:
        return [p for p in self.alive_players if p.id != pid]

    def remaining(self) -> tuple[int, int]:
        reds = sum(1 for s in self.deck if s.color is Card.RED)
        return reds, len(self.deck) - reds

    def known_next(self, pid: int) -> Card | None:
        """Màu lá kế tiếp mà người chơi biết chắc (đã tính hiệu ứng đảo chiều)."""
        if not self.deck:
            return None
        top = self.deck[0]
        card: Card | None = self.knowledge[pid].get(top.id)
        if card is None:
            reds, blacks = self.remaining()
            if reds == 0:
                card = Card.BLACK
            elif blacks == 0:
                card = Card.RED
        if card is not None and self.invert_next:
            card = card.flipped()
        return card

    def red_probability(self, pid: int) -> float:
        """Xác suất lá kế tiếp ra ĐỎ theo hiểu biết của người chơi."""
        known = self.known_next(pid)
        if known is not None:
            return 1.0 if known is Card.RED else 0.0
        reds, blacks = self.remaining()
        # bỏ các lá đã soi ra khỏi phép đếm (những lá đó không nằm trên cùng)
        for sid, color in self.knowledge[pid].items():
            if any(s.id == sid for s in self.deck[1:]):
                if color is Card.RED:
                    reds -= 1
                else:
                    blacks -= 1
        total = reds + blacks
        p = reds / total if total else 0.0
        return 1 - p if self.invert_next else p

    # ------------------------------------------------------------------ flow
    def log(self, text: str) -> None:
        self.history.append(text)

    def new_round(self) -> RoundInfo:
        self.round_no += 1
        total = self.rng.randint(self.min_cards, self.max_cards)
        reds = self.rng.randint(1, total - 1)
        cards = [Slot(Card.RED) for _ in range(reds)] + [Slot(Card.BLACK) for _ in range(total - reds)]
        self.rng.shuffle(cards)
        self.deck = cards
        self.round_reds, self.round_blacks = reds, total - reds
        for k in self.knowledge.values():
            k.clear()
        self.next_damage = 1
        self.invert_next = False

        dealt: dict[int, list[Item]] = {}
        for p in self.alive_players:
            got: list[Item] = []
            for _ in range(self.items_per_round):
                if len(p.items) >= self.max_items:
                    break
                it = self.rng.choice(list(Item))
                p.items.append(it)
                got.append(it)
            dealt[p.id] = got
        self.log(f"— Vòng {self.round_no}: nạp {reds} đỏ / {total - reds} đen —")
        return RoundInfo(self.round_no, reds, total - reds, dealt)

    def start(self) -> RoundInfo:
        self.turn_index = self.rng.randrange(len(self.players))
        return self.new_round()

    def _advance(self) -> None:
        self.time_bonus = 0
        self.turn_count += 1
        n = len(self.players)
        idx = self.turn_index
        for _ in range(n * 3):
            idx = (idx + 1) % n
            p = self.players[idx]
            if not p.alive:
                continue
            if p.skip_turns > 0:
                p.skip_turns -= 1
                self.log(f"⛓️ {p.name} bị xiềng, mất lượt.")
                continue
            self.turn_index = idx
            return
        # tất cả còn lại đều bị xiềng: người kế tiếp vẫn được đi
        for _ in range(n):
            idx = (idx + 1) % n
            if self.players[idx].alive:
                self.turn_index = idx
                return

    def _check_end(self) -> bool:
        alive = self.alive_players
        if len(alive) <= 1:
            self.ended = True
            self.winner = alive[0] if alive else None
            if self.winner:
                self.log(f"🏆 {self.winner.name} là người cuối cùng còn ngồi tại bàn.")
        return self.ended

    def flip(self, actor_id: int, target_id: int) -> FlipResult:
        if self.ended:
            raise GameError("Ván đã kết thúc.")
        actor = self.current
        if actor.id != actor_id:
            raise GameError("Chưa tới lượt bạn.")
        target = self.player(target_id)
        if not target.alive:
            raise GameError("Người này đã rời bàn.")
        if not self.deck:
            raise GameError("Hết bài.")

        slot = self.deck.pop(0)
        original = slot.color
        inverted = self.invert_next
        card = original.flipped() if inverted else original
        self.invert_next = False
        for k in self.knowledge.values():
            k.pop(slot.id, None)
        self.last_card = card

        damage = 0
        if card is Card.RED:
            damage = self.next_damage
            target.hp = max(0, target.hp - damage)
            target.reds_taken += 1
            if target is not actor:
                actor.reds_dealt += 1
        self.next_damage = 1

        who = "chính mình" if target is actor else target.name
        flip_note = " (đã bị đảo chiều)" if inverted else ""
        if damage:
            self.log(f"🟥 {actor.name} lật về {who}: ĐỎ{flip_note} — {target.name} -{damage} ❤")
        else:
            self.log(f"⬛ {actor.name} lật về {who}: ĐEN{flip_note}")

        eliminated = damage > 0 and not target.alive
        if eliminated:
            self.log(f"💀 {target.name} gục xuống bàn.")
        game_over = self._check_end()
        extra = card is Card.BLACK and target is actor and not game_over
        round_over = not self.deck and not game_over

        if not game_over:
            if extra:
                self.time_bonus = 0
                self.turn_count += 1
            else:
                self._advance()
        return FlipResult(actor, target, card, original, inverted, damage, eliminated,
                          extra, round_over, game_over, self.winner)

    def use_item(self, pid: int, item: Item, *, chain_target: int | None = None) -> ItemResult:
        if self.ended:
            raise GameError("Ván đã kết thúc.")
        p = self.current
        if p.id != pid:
            raise GameError("Chỉ dùng vật phẩm trong lượt của bạn.")
        if item not in p.items:
            raise GameError("Bạn không có vật phẩm này.")
        icon, name, _ = ITEM_INFO[item]
        res: ItemResult

        if item is Item.LENS:
            if not self.deck:
                raise GameError("Không còn lá nào để soi.")
            top = self.deck[0]
            self.knowledge[pid][top.id] = top.color
            seen = top.color
            extra = ""
            if self.invert_next:
                extra = f" (nhưng **Đảo chiều** đang chờ → khi lật sẽ thành **{seen.flipped().label}**)"
            res = ItemResult(True, f"{icon} {p.name} cúi xuống nhìn trộm lá bài kế tiếp...",
                             f"Lá kế tiếp là **{seen.label}**{extra}.")
        elif item is Item.PILL:
            if p.hp >= p.max_hp:
                raise GameError("Sinh lực đã đầy, thuốc không có tác dụng.")
            p.hp += 1
            res = ItemResult(True, f"{icon} {p.name} uống thuốc hồi phục: +1 ❤ ({p.hp}/{p.max_hp}).")
        elif item is Item.RADAR:
            if not self.deck:
                raise GameError("Máy dò không bắt được tín hiệu: hết bài.")
            reds, blacks = self.remaining()
            lines = [f"Còn **{reds}** đỏ / **{blacks}** đen."]
            if len(self.deck) >= 2:
                pos = self.rng.randrange(1, len(self.deck))
                slot = self.deck[pos]
                self.knowledge[pid][slot.id] = slot.color
                lines.append(f"Tín hiệu: lá thứ **{pos + 1}** tính từ trên là **{slot.color.label}**.")
            prob = self.red_probability(pid)
            lines.append(f"Xác suất lá kế tiếp ra ĐỎ: **{prob:.0%}**.")
            res = ItemResult(True, f"{icon} {p.name} bật máy dò... tiếng rè rè vang khắp bàn.", "\n".join(lines))
        elif item is Item.HOURGLASS:
            self.time_bonus += TIME_BONUS
            res = ItemResult(True, f"{icon} {p.name} lật ngược đồng hồ cát: +{TIME_BONUS}s suy nghĩ.")
        else:  # MYSTERY
            res = self._mystery(p, chain_target)

        p.items.remove(item)
        p.items_used += 1
        self.log(res.public.replace("**", ""))
        return res

    def _mystery(self, p: Player, chain_target: int | None) -> ItemResult:
        icon = ITEM_INFO[Item.MYSTERY][0]
        effects = list(MYSTERY_EFFECTS)
        opps = self.opponents(p.id)
        if not self.deck:
            effects = [e for e in effects if e not in ("invert", "shuffle", "double")]
        if not any(o.items for o in opps):
            effects.remove("tribute")
        effect = self.rng.choice(effects)
        head = f"{icon} {p.name} rút một lá bài bí ẩn... "
        if effect == "double":
            self.next_damage = 2
            text = MYSTERY_TEXT["double"]
        elif effect == "invert":
            self.invert_next = not self.invert_next
            text = MYSTERY_TEXT["invert"]
        elif effect == "shuffle":
            self.rng.shuffle(self.deck)
            for k in self.knowledge.values():
                k.clear()
            text = MYSTERY_TEXT["shuffle"]
        elif effect == "chain":
            victim = None
            if chain_target is not None:
                victim = next((o for o in opps if o.id == chain_target), None)
            victim = victim or self._next_opponent(p)
            victim.skip_turns += 1
            text = MYSTERY_TEXT["chain"].format(target=victim.name)
        else:
            victim = self.rng.choice([o for o in opps if o.items])
            stolen = self.rng.choice(victim.items)
            victim.items.remove(stolen)
            if len(p.items) <= self.max_items:  # lá bí ẩn sẽ bị bỏ ra ngay sau đây
                p.items.append(stolen)
            ic, nm, _ = ITEM_INFO[stolen]
            text = MYSTERY_TEXT["tribute"].format(item=f"{ic} {nm}", target=victim.name)
        return ItemResult(True, head + text, effect=effect)

    def _next_opponent(self, p: Player) -> Player:
        n = len(self.players)
        idx = self.players.index(p)
        for i in range(1, n + 1):
            q = self.players[(idx + i) % n]
            if q.alive and q is not p:
                return q
        raise GameError("Không có đối thủ.")

    def surrender(self, pid: int) -> bool:
        """Trả về True nếu việc đầu hàng làm thay đổi lượt hiện tại."""
        p = self.player(pid)
        if not p.alive:
            raise GameError("Bạn đã rời bàn rồi.")
        was_turn = self.current is p
        p.surrendered = True
        self.log(f"🏳️ {p.name} đầu hàng và rời bàn.")
        if not self._check_end() and was_turn:
            self._advance()
        return was_turn
