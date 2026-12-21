"""Nhà Cái không bao giờ vứt bỏ thông tin chắc chắn (đã soi / đã dò ra màu)."""
import random

import pytest

from game.dealer import DEALER_ID, DealerBrain
from game.engine import Card, Game, GameError, Player


def play(level: str, games: int = 400):
    """Trả về các quyết định sai: (biết chắc màu, lật về đâu)."""
    bad = []
    for i in range(games):
        rng = random.Random(i)
        g = Game([Player(1, "P", 4), Player(DEALER_ID, "D", 4, is_ai=True)], rng=rng)
        b = DealerBrain(random.Random(1000 + i), level=level)
        g.new_round()
        for _ in range(400):
            if g.ended:
                break
            if not g.deck:
                g.new_round()
            me = g.current
            if not me.is_ai:
                g.flip(me.id, rng.choice([1, DEALER_ID]))
                continue
            kind, arg = b.next_action(g, me)
            if kind == "item":
                try:
                    g.use_item(me.id, arg)
                except GameError:
                    b._used.add(arg)
                continue
            known = g.known_next(me.id)
            opp = g.player(1)
            if known is Card.RED and arg == me.id and not opp.mirror:
                bad.append(("biết ĐỎ mà lật về mình", level))
            if known is Card.BLACK and arg != me.id:
                bad.append(("biết ĐEN mà ném cho đối thủ", level))
            g.flip(me.id, arg)
    return bad


@pytest.mark.parametrize("level", ["de", "thuong", "acmong"])
def test_dealer_never_wastes_known_card(level):
    assert play(level) == []


def test_dealer_finishes_low_hp_opponent():
    """Đối thủ chỉ còn 1 ❤: khả năng ĐỎ vượt kill_p là ném luôn, dù dưới attack_p."""
    from game.dealer import Weights
    w = Weights.from_dict({"attack_p": 0.7, "kill_p": 0.0, "self_p": 0.3, "danger_p": 0.7})
    checked = 0
    for seed in range(200):
        g = Game([Player(DEALER_ID, "D", 3, is_ai=True), Player(1, "P", 3)], rng=random.Random(seed))
        g.new_round()
        me, opp = g.player(DEALER_ID), g.player(1)
        if g.current is not me:
            continue
        me.items, opp.items = [], []
        p = g.red_probability(me.id)
        if g.known_next(me.id) is not None or not 0.3 <= p <= 0.7:
            continue
        b = DealerBrain(random.Random(seed), weights=w)
        opp.hp = 3
        healthy = b.next_action(g, me)
        opp.hp = 1
        assert b.next_action(g, me) == ("flip", 1)
        checked += 1
        assert healthy in (("flip", 1), ("flip", DEALER_ID))
    assert checked > 5


def test_nhacai_command(tmp_path):
    from tests.test_prefix import Channel, Ctx, User, run
    from bot.cog import TableCog
    from bot.emojis import EmojiBank
    from bot.prefix import PrefixCog
    from storage.stats import StatsDB
    from tests.test_prefix import Bot
    ch = Channel()
    table = TableCog(Bot(ch), EmojiBank(), StatsDB(tmp_path / "s.db"))
    pc = PrefixCog(table.bot, table, "t")
    run(pc.nhacai.callback(pc, Ctx(ch, User(4, "Bốn"))))
    e = ch.sent[-1].kw["embed"]
    assert "Đã tự đấu" in "".join(f.name for f in e.fields) and len(e) <= 6000
    table.stats.remember_vs_dealer(4, True, 3, 4)
    table.stats.remember_vs_dealer(4, True, 0, 0)
    table.stats.remember_vs_dealer(4, True, 0, 0)
    run(pc.nhacai.callback(pc, Ctx(ch, User(4, "Bốn"))))
    text = "".join(f.value for f in ch.sent[-1].kw["embed"].fields)
    assert "🟩🟩🟩" in text and "Thù dai" in text
