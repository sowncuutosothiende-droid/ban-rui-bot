"""Luật chơi BÀN RỦI — thuần Python, không phụ thuộc Discord.

Mỗi vòng, Nhà Cái nạp một xấp bài úp gồm lá ĐỎ (lời nguyền, -1 sinh lực)
và lá ĐEN (lá trống). Mọi người được biết số đỏ/đen lúc nạp (trừ khi có
Sương mù), sau đó bài được xáo. Tới lượt, người chơi lật lá trên cùng và
chọn hướng nó về chính mình hoặc về một đối thủ:

* ĐỎ  -> người bị hướng tới mất sinh lực, lượt chuyển đi.
* ĐEN hướng về mình -> an toàn VÀ được giữ lượt.
* ĐEN hướng về đối thủ -> không ai sao, lượt chuyển đi.

Từ vòng 2, mỗi vòng có thể kèm một SỰ KIỆN (Trăng máu, Sương mù...).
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
    MIRROR = "mirror"        # 🪞 Gương phản chiếu
    AMULET = "amulet"        # 🧿 Bùa hộ mệnh
    CANDLE = "candle"        # 🕯️ Nến đốt bài
    PACT = "pact"            # 🩸 Khế ước máu
    DICE = "dice"            # 🎲 Xúc xắc vận mệnh


ITEM_INFO: dict[Item, tuple[str, str, str]] = {
    # item: (emoji dự phòng, tên, mô tả)
    Item.LENS: ("🔍", "Kính soi", "Nhìn trộm lá bài kế tiếp (chỉ mình bạn thấy)."),
    Item.PILL: ("💊", "Thuốc hồi phục", "Hồi 1 sinh lực (không vượt tối đa)."),
    Item.RADAR: ("📻", "Máy dò", "Đếm số lá đỏ/đen còn lại + dò trộm 1 lá ngẫu nhiên phía sau."),
    Item.MYSTERY: ("🃏", "Lá bài bí ẩn", "Bẻ luật vòng đấu: một hiệu ứng ngẫu nhiên."),
    Item.HOURGLASS: ("⏳", "Đồng hồ cát", "Thêm 30 giây suy nghĩ cho lượt này."),
    Item.MIRROR: ("🪞", "Gương phản chiếu", "Lá ĐỎ kế tiếp đối thủ hướng vào bạn sẽ dội ngược về họ."),
    Item.AMULET: ("🧿", "Bùa hộ mệnh", "Chặn trọn lần mất máu kế tiếp của bạn."),
    Item.CANDLE: ("🕯️", "Nến đốt bài", "Đốt lá trên cùng: lật ngửa cho cả bàn xem rồi bỏ đi."),
    Item.PACT: ("🩸", "Khế ước máu", "Hiến 1 sinh lực để nhận 2 vật phẩm ngẫu nhiên."),
    Item.DICE: ("🎲", "Xúc xắc vận mệnh", "Gieo 1–6: mất máu, thêm đồ, hồi máu hoặc lời nguyền kép."),
}

MYSTERY_EFFECTS = ("double", "invert", "shuffle", "chain", "tribute", "swap", "bless")
MYSTERY_TEXT = {
    "double": "🩸 **Lời nguyền kép** — lá ĐỎ kế tiếp gây **2** sát thương.",
    "invert": "🔄 **Đảo chiều** — lá kế tiếp sẽ **đổi màu** khi lật.",
    "shuffle": "🌀 **Xáo lại** — xấp bài còn lại bị xáo trộn, mọi thông tin soi trước bị xoá.",
    "chain": "⛓️ **Xiềng xích** — {target} bị **mất lượt** kế tiếp.",
    "tribute": "🫴 **Cống nạp** — cướp {item} của {target}.",
    "swap": "🔁 **Tráo túi** — đổi toàn bộ túi đồ với {target}.",
    "bless": "🕯️ **Ánh nến ban phước** — mọi người còn sống hồi **1 ❤**.",
}

# Sự kiện vòng: (tên, mô tả)
ROUND_EVENTS: dict[str, tuple[str, str]] = {
    "blood_moon": ("🌕 Trăng máu", "Mọi lá ĐỎ vòng này gây **thêm 1** sát thương."),
    "fog": ("🌫️ Sương mù", "Nhà Cái **giấu** số lá đỏ/đen của vòng này."),
    "generous": ("🎁 Hào phóng", "Mỗi người nhận **3** vật phẩm thay vì 2."),
    "drought": ("🏜️ Hạn hán", "Vòng này **không chia** vật phẩm."),
    "feast": ("🍷 Yến tiệc", "Mọi người hồi **1 ❤** trước khi lật bài."),
    "black_mass": ("🕳️ Lễ đen", "Bài toàn lá ĐEN nhiều hơn bình thường... hay không?"),
}
EVENT_CHANCE = 0.4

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
    shield: int = 0          # bùa hộ mệnh đang đeo
    mirror: bool = False     # gương đang dựng
    bonus_items: int = 0     # vật phẩm thêm mỗi vòng (Nhà Cái ác mộng)
    title: str = ""          # danh hiệu hiển thị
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
    event: str | None = None

    @property
    def hidden(self) -> bool:
        return self.event == "fog"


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
    hurt: Player | None = None   # người thực sự mất máu (khác target nếu bị gương dội)
    reflected: bool = False
    blocked: bool = False


@dataclass
class ItemResult:
    ok: bool
    public: str             # thông báo cho cả bàn
    private: str = ""       # chỉ người dùng thấy (kính soi, máy dò)
    effect: str = ""        # hiệu ứng lá bí ẩn / mặt xúc xắc
    round_over: bool = False  # nến đốt lá cuối cùng -> sang vòng mới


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
        events: bool = True,
    ) -> None:
        if len(players) < 2:
            raise GameError("Cần ít nhất 2 người chơi.")
        self.players = players
        self.rng = rng or random.Random()
        self.items_per_round = items_per_round
        self.max_items = max_items
        self.min_cards = min_cards
        self.max_cards = max_cards
        self.events_enabled = events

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
        self.event: str | None = None
        self.ended = False
        self.winner: Player | None = None

    # ------------------------------------------------------------------ query
    @property
    def alive_players(self) -> list[Player]:
        return [p for p in self.players if p.alive]

    @property
    def current(self) -> Player:
        return self.players[self.turn_index]

    @property
    def red_bonus(self) -> int:
        return 1 if self.event == "blood_moon" else 0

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
        if card is None and self.event != "fog":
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
        if self.event == "fog":
            return 0.5  # sương mù: không ai biết thành phần xấp bài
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

    def _give(self, p: Player, n: int) -> list[Item]:
        got: list[Item] = []
        for _ in range(n):
            if len(p.items) >= self.max_items:
                break
            it = self.rng.choice(list(Item))
            p.items.append(it)
            got.append(it)
        return got

    def new_round(self) -> RoundInfo:
        self.round_no += 1
        self.event = None
        if self.events_enabled and self.round_no >= 2 and self.rng.random() < EVENT_CHANCE:
            self.event = self.rng.choice(list(ROUND_EVENTS))
        total = self.rng.randint(self.min_cards, self.max_cards)
        if self.event == "black_mass":
            reds = self.rng.randint(1, max(1, total // 3))
        else:
            reds = self.rng.randint(1, total - 1)
        cards = [Slot(Card.RED) for _ in range(reds)] + [Slot(Card.BLACK) for _ in range(total - reds)]
        self.rng.shuffle(cards)
        self.deck = cards
        self.round_reds, self.round_blacks = reds, total - reds
        for k in self.knowledge.values():
            k.clear()
        self.next_damage = 1
        self.invert_next = False

        if self.event == "feast":
            for p in self.alive_players:
                p.hp = min(p.max_hp, p.hp + 1)
        per = {"generous": 3, "drought": 0}.get(self.event or "", self.items_per_round)
        dealt: dict[int, list[Item]] = {}
        for p in self.alive_players:
            dealt[p.id] = self._give(p, per + (p.bonus_items if per else 0))
        head = f"— Vòng {self.round_no}: "
        head += "sương mù che kín xấp bài" if self.event == "fog" else f"nạp {reds} đỏ / {total - reds} đen"
        if self.event:
            head += f" · {ROUND_EVENTS[self.event][0]}"
        self.log(head + " —")
        return RoundInfo(self.round_no, reds, total - reds, dealt, self.event)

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

    def _hurt(self, victim: Player, damage: int) -> tuple[int, bool]:
        """Áp sát thương, tính bùa hộ mệnh. Trả (sát thương thực, bị chặn?)."""
        if victim.shield > 0:
            victim.shield -= 1
            self.log(f"🧿 Bùa hộ mệnh của {victim.name} vỡ tan, chặn trọn {damage} sát thương.")
            return 0, True
        victim.hp = max(0, victim.hp - damage)
        return damage, False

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
        hurt: Player | None = None
        reflected = blocked = False
        if card is Card.RED:
            dmg = self.next_damage + self.red_bonus
            victim = target
            if target is not actor and target.mirror:
                target.mirror = False
                reflected = True
                victim = actor
                self.log(f"🪞 Gương của {target.name} dội lời nguyền ngược về {actor.name}!")
            damage, blocked = self._hurt(victim, dmg)
            if damage:
                hurt = victim
                victim.reds_taken += 1
                if victim is not actor:
                    actor.reds_dealt += 1
                elif reflected:
                    target.reds_dealt += 1
        self.next_damage = 1

        who = "chính mình" if target is actor else target.name
        flip_note = " (đã bị đảo chiều)" if inverted else ""
        if card is Card.RED and hurt is not None:
            self.log(f"🟥 {actor.name} lật về {who}: ĐỎ{flip_note} — {hurt.name} -{damage} ❤")
        elif card is Card.RED:
            self.log(f"🟥 {actor.name} lật về {who}: ĐỎ{flip_note} — nhưng không ai mất máu")
        else:
            self.log(f"⬛ {actor.name} lật về {who}: ĐEN{flip_note}")

        eliminated = hurt is not None and not hurt.alive
        if eliminated:
            self.log(f"💀 {hurt.name} gục xuống bàn.")  # type: ignore[union-attr]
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
                          extra, round_over, game_over, self.winner, hurt, reflected, blocked)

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
        consumed_first = False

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
        elif item is Item.MIRROR:
            if p.mirror:
                raise GameError("Gương đã được dựng rồi.")
            p.mirror = True
            res = ItemResult(True, f"{icon} {p.name} dựng một tấm gương nứt trước mặt. Kẻ nào nguyền rủa sẽ tự chuốc lấy.")
        elif item is Item.AMULET:
            if p.shield:
                raise GameError("Bạn đã đeo bùa rồi.")
            p.shield = 1
            res = ItemResult(True, f"{icon} {p.name} đeo bùa hộ mệnh. Lần mất máu kế tiếp sẽ bị chặn.")
        elif item is Item.CANDLE:
            if not self.deck:
                raise GameError("Không còn lá nào để đốt.")
            slot = self.deck.pop(0)
            for k in self.knowledge.values():
                k.pop(slot.id, None)
            self.last_card = slot.color
            self.invert_next = False  # lá chịu đảo chiều đã cháy
            res = ItemResult(True, f"{icon} {p.name} hơ lá trên cùng vào ngọn nến... nó cháy, lộ ra lá **{slot.color.label}**.",
                             effect=slot.color.value, round_over=not self.deck)
        elif item is Item.PACT:
            if p.hp <= 1:
                raise GameError("Bạn không còn đủ máu để ký khế ước.")
            p.items.remove(item)
            consumed_first = True
            p.hp -= 1
            got = self._give(p, 2)
            names = ", ".join(f"{ITEM_INFO[g][0]} {ITEM_INFO[g][1]}" for g in got) or "không gì cả (túi đã đầy)"
            res = ItemResult(True, f"{icon} {p.name} cắt tay ký khế ước máu: -1 ❤, nhận {names}.")
        elif item is Item.DICE:
            p.items.remove(item)
            consumed_first = True
            res = self._dice(p)
        else:  # MYSTERY
            res = self._mystery(p, chain_target)

        if not consumed_first:
            p.items.remove(item)
        p.items_used += 1
        self.log(res.public.replace("**", ""))
        return res

    def _dice(self, p: Player) -> ItemResult:
        roll = self.rng.randint(1, 6)
        face = "⚀⚁⚂⚃⚄⚅"[roll - 1]
        head = f"🎲 {p.name} gieo xúc xắc vận mệnh... {face} **{roll}**! "
        if roll == 1:
            if p.hp > 1:
                p.hp -= 1
                text = "Vận đen: **-1 ❤**."
            else:
                text = "Vận đen... nhưng số phận tha cho kẻ thoi thóp."
        elif roll in (2, 3):
            got = self._give(p, 1)
            text = f"Nhặt được {ITEM_INFO[got[0]][0]} **{ITEM_INFO[got[0]][1]}**." if got else "Túi đầy, chẳng nhặt được gì."
        elif roll in (4, 5):
            if p.hp < p.max_hp:
                p.hp += 1
                text = "Được ban phước: **+1 ❤**."
            else:
                got = self._give(p, 1)
                text = f"Máu đầy, đổi thành {ITEM_INFO[got[0]][0]} **{ITEM_INFO[got[0]][1]}**." if got else "Máu đầy, túi đầy. Chỉ là may mắn suông."
        else:
            self.next_damage = 2
            text = "Mặt sáu: **Lời nguyền kép** — lá ĐỎ kế tiếp gây 2 sát thương!"
        return ItemResult(True, head + text, effect=str(roll))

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
        elif effect == "swap":
            victim = self._next_opponent(p)
            mine = [i for i in p.items if i is not Item.MYSTERY] + [Item.MYSTERY] * (p.items.count(Item.MYSTERY) - 1)
            p.items[:] = list(victim.items) + [Item.MYSTERY]  # lá bí ẩn bị bỏ ra ngay sau đây
            victim.items[:] = mine[: self.max_items]
            text = MYSTERY_TEXT["swap"].format(target=victim.name)
        elif effect == "bless":
            for q in self.alive_players:
                q.hp = min(q.max_hp, q.hp + 1)
            text = MYSTERY_TEXT["bless"]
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

    def skip_turn(self, pid: int, reason: str = "không ra quyết định") -> None:
        """Huỷ lượt của người đang treo: không lật lá nào, lượt chuyển cho người kế tiếp."""
        if self.ended:
            raise GameError("Ván đã kết thúc.")
        p = self.current
        if p.id != pid:
            raise GameError("Không phải lượt của người này.")
        self.log(f"⏭️ {p.name} {reason} — mất lượt.")
        self._advance()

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
