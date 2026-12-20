import random

import pytest

from game.dealer import DealerBrain
from game.engine import Card, Game, GameError, Item, Player
from game.tournament import Tournament


def make(n=2, hp=3, seed=1):
    ps = [Player(i + 1, f"P{i + 1}", hp) for i in range(n)]
    g = Game(ps, rng=random.Random(seed))
    g.start()
    return g


def test_round_has_both_colors():
    for seed in range(50):
        g = make(seed=seed)
        reds, blacks = g.remaining()
        assert reds >= 1 and blacks >= 1
        assert reds + blacks == len(g.deck)


def test_black_on_self_keeps_turn_and_red_on_other_hurts():
    g = make()
    me = g.current
    other = g.opponents(me.id)[0]
    g.deck[0].color = Card.BLACK
    r = g.flip(me.id, me.id)
    assert r.extra_turn and g.current is me
    g.deck[0].color = Card.RED
    r = g.flip(me.id, other.id)
    assert r.damage == 1 and other.hp == other.max_hp - 1
    assert g.current is other


def test_cannot_act_out_of_turn():
    g = make()
    other = g.opponents(g.current.id)[0]
    with pytest.raises(GameError):
        g.flip(other.id, other.id)


def test_lens_reveals_and_invert_flips():
    g = make()
    me = g.current
    me.items = [Item.LENS]
    res = g.use_item(me.id, Item.LENS)
    assert g.deck[0].color.label in res.private
    assert g.known_next(me.id) is g.deck[0].color
    g.invert_next = True
    assert g.known_next(me.id) is g.deck[0].color.flipped()
    expected = g.deck[0].color.flipped()
    r = g.flip(me.id, me.id)
    assert r.card is expected and r.inverted


def test_pill_capped():
    g = make()
    me = g.current
    me.items = [Item.PILL]
    with pytest.raises(GameError):
        g.use_item(me.id, Item.PILL)
    me.hp -= 1
    g.use_item(me.id, Item.PILL)
    assert me.hp == me.max_hp and not me.items


def test_double_damage():
    g = make(hp=4)
    me = g.current
    other = g.opponents(me.id)[0]
    g.next_damage = 2
    g.deck[0].color = Card.RED
    g.flip(me.id, other.id)
    assert other.hp == 2 and g.next_damage == 1


def test_surrender_ends_two_player_game():
    g = make()
    loser = g.current
    g.surrender(loser.id)
    assert g.ended and g.winner is not loser


def test_chain_skips_turn():
    g = make(n=3)
    me = g.current
    victim = g._next_opponent(me)
    victim.skip_turns = 1
    g.deck[0].color = Card.BLACK
    g.flip(me.id, victim.id)  # đen về đối thủ -> chuyển lượt, nhưng nạn nhân bị xiềng
    assert g.current is not victim and g.current is not me


def test_full_random_games_terminate():
    for seed in range(200):
        rng = random.Random(seed)
        n = rng.randint(2, 4)
        g = make(n=n, hp=rng.randint(2, 5), seed=seed)
        brain = DealerBrain(rng)
        steps = 0
        while not g.ended:
            steps += 1
            assert steps < 2000
            me = g.current
            kind, arg = brain.next_action(g, me)
            if kind == "item":
                try:
                    res = g.use_item(me.id, arg)
                    if res.round_over and not g.ended:
                        g.new_round()
                except GameError:
                    pass
                continue
            r = g.flip(me.id, arg)
            if r.round_over:
                g.new_round()
            assert all(len(p.items) <= g.max_items for p in g.players)
        assert g.winner is not None and g.winner.alive


def test_dealer_beats_random_player_mostly():
    wins = 0
    for seed in range(300):
        rng = random.Random(seed)
        ps = [Player(1, "Người", 4), Player(0, "NHÀ CÁI", 4, is_ai=True)]
        g = Game(ps, rng=rng)
        g.start()
        brain = DealerBrain(rng)
        while not g.ended:
            me = g.current
            if me.is_ai:
                kind, arg = brain.next_action(g, me)
                if kind == "item":
                    if arg in me.items and g.use_item(me.id, arg).round_over:
                        g.new_round()
                    continue
                r = g.flip(me.id, arg)
            else:
                r = g.flip(me.id, rng.choice([1, 0]))
            if r.round_over:
                g.new_round()
        wins += g.winner.is_ai
    assert wins > 180, wins  # AI đếm bài phải thắng người chơi ngẫu nhiên rõ rệt


def test_tournament_bracket_with_bye_and_withdraw():
    t = Tournament([(i, f"P{i}") for i in range(1, 6)], rng=random.Random(2))
    t.withdraw(3)
    played = 0
    while (m := t.next_match()) is not None:
        assert 3 not in (m.a[0], m.b[0])
        t.report(m, m.a[0])
        played += 1
    assert t.champion is not None and t.champion[0] != 3
    assert played >= 2
    assert "Chung kết" in t.bracket_text()
