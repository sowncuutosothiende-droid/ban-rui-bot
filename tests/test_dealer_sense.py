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
