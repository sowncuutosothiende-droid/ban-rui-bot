"""Bản cập nhật đa dạng: vật phẩm mới, sự kiện vòng, xu, danh hiệu, cửa hàng, nhạc."""
import asyncio
import random
import sqlite3
from datetime import date, timedelta

import numpy as np
import pytest

from game import progress
from game.engine import Card, Game, GameError, Item, Player, Slot
from storage.stats import StatsDB


def make(n=2, hp=3, seed=1, events=False):
    ps = [Player(i + 1, f"P{i + 1}", hp) for i in range(n)]
    g = Game(ps, rng=random.Random(seed), events=events)
    g.start()
    return g


def set_deck(g, colors):
    g.deck = [Slot(c) for c in colors]
    for k in g.knowledge.values():
        k.clear()


# ---------------------------------------------------------------- vật phẩm mới
def test_mirror_reflects_red_back_to_attacker():
    g = make()
    a, b = g.current, g.opponents(g.current.id)[0]
    b.mirror = True
    set_deck(g, [Card.RED, Card.BLACK])
    hp_a, hp_b = a.hp, b.hp
    r = g.flip(a.id, b.id)
    assert r.reflected and r.hurt is a
    assert a.hp == hp_a - 1 and b.hp == hp_b and not b.mirror


def test_amulet_blocks_one_hit():
    g = make()
    a, b = g.current, g.opponents(g.current.id)[0]
    b.shield = 1
    set_deck(g, [Card.RED, Card.BLACK])
    r = g.flip(a.id, b.id)
    assert r.blocked and b.hp == 3 and b.shield == 0


def test_candle_burns_top_and_can_end_round():
    g = make()
    me = g.current
    me.items = [Item.CANDLE, Item.CANDLE]
    set_deck(g, [Card.RED, Card.BLACK])
    r1 = g.use_item(me.id, Item.CANDLE)
    assert r1.effect == Card.RED.value and not r1.round_over and len(g.deck) == 1
    r2 = g.use_item(me.id, Item.CANDLE)
    assert r2.round_over and not g.deck
    with pytest.raises(GameError):
        me.items.append(Item.CANDLE)
        g.use_item(me.id, Item.CANDLE)


def test_pact_costs_hp_gives_items_and_never_kills():
    g = make(hp=3)
    me = g.current
    me.items = [Item.PACT]
    r = g.use_item(me.id, Item.PACT)
    assert me.hp == 2 and len(me.items) == 2 and r.ok
    me.hp = 1
    me.items = [Item.PACT]
    with pytest.raises(GameError):
        g.use_item(me.id, Item.PACT)
    assert me.hp == 1


def test_dice_every_face_is_safe():
    faces = set()
    for seed in range(60):
        g = make(seed=seed)
        me = g.current
        me.hp = 1
        me.items = [Item.DICE]
        r = g.use_item(me.id, Item.DICE)
        faces.add(r.effect)
        assert me.alive and not g.ended
    assert faces == {str(i) for i in range(1, 7)}


# ---------------------------------------------------------------- sự kiện vòng
def test_blood_moon_adds_damage_and_fog_hides_odds():
    g = make(hp=4)
    a, b = g.current, g.opponents(g.current.id)[0]
    g.event = "blood_moon"
    set_deck(g, [Card.RED, Card.RED])
    g.flip(a.id, b.id)
    assert b.hp == 2
    g.event = "fog"
    set_deck(g, [Card.RED, Card.RED])
    assert g.red_probability(g.current.id) == 0.5


def test_events_appear_and_games_still_finish():
    seen = set()
    for seed in range(150):
        g = make(n=3, seed=seed, events=True)
        rng = random.Random(seed)
        steps = 0
        while not g.ended:
            steps += 1
            assert steps < 3000
            me = g.current
            if me.items and rng.random() < 0.4:
                try:
                    if g.use_item(me.id, rng.choice(me.items)).round_over and not g.ended:
                        g.new_round()
                except GameError:
                    pass
                continue
            r = g.flip(me.id, rng.choice([me] + g.opponents(me.id)).id)
            if g.event:
                seen.add(g.event)
            if r.round_over:
                g.new_round()
    assert len(seen) >= 5, seen


# ---------------------------------------------------------------- xu + danh hiệu
def test_reward_math():
    lose = progress.game_reward(won=False, opponents=1, vs_dealer=False, difficulty_mult=1, hp_left=0,
                                max_hp=3, streak_after=0, surrendered=False)
    assert lose.coins == progress.PARTICIPATION
    ff = progress.game_reward(won=False, opponents=1, vs_dealer=False, difficulty_mult=1, hp_left=2,
                              max_hp=3, streak_after=0, surrendered=True)
    assert ff.coins == 0
    hard = progress.game_reward(won=True, opponents=1, vs_dealer=True, difficulty_mult=2.0, hp_left=4,
                                max_hp=4, streak_after=3, surrendered=False)
    assert hard.coins == progress.PARTICIPATION + 2 * progress.WIN_BASE + progress.FLAWLESS_BONUS + 20


def test_titles_unlock_and_shop(tmp_path):
    db = StatsDB(tmp_path / "s.db")
    st = db.record_game(1, "An", won=True, vs_dealer=True, reds_dealt=2, reds_taken=0, items_used=1,
                        surrendered=False, coins=100, flawless=True, nightmare=True)
    ids = {t.id for t in progress.new_unlocks(st, db.owned_titles(1))}
    assert {"tan_binh", "song_sot", "hoan_hao", "ac_mong"} <= ids
    for t in ids:
        db.grant_title(1, "An", t)
    assert db.title(1) in ids  # danh hiệu đầu tiên tự đeo
    assert not progress.new_unlocks(db.get(1), db.owned_titles(1))
    assert not db.spend(1, 300) and db.coins(1) == 100
    db.add_coins(1, "An", 250)
    assert db.spend(1, 300) and db.coins(1) == 50


def test_streak_and_daily(tmp_path):
    db = StatsDB(tmp_path / "s.db")
    kw = dict(vs_dealer=False, reds_dealt=0, reds_taken=0, items_used=0, surrendered=False)
    for _ in range(3):
        db.record_game(1, "An", won=True, **kw)
    st = db.record_game(1, "An", won=False, **kw)
    assert st["streak"] == 0 and st["best_streak"] == 3
    d0 = date(2026, 1, 1)
    assert db.claim_daily(1, "An", 100, 20, d0)[:2] == (True, 100)
    assert db.claim_daily(1, "An", 100, 20, d0)[0] is False
    ok, gain, streak = db.claim_daily(1, "An", 100, 20, d0 + timedelta(days=1))
    assert ok and streak == 2 and gain == 120
    ok, gain, streak = db.claim_daily(1, "An", 100, 20, d0 + timedelta(days=5))
    assert streak == 1 and gain == 100


def test_old_database_is_migrated(tmp_path):
    path = tmp_path / "old.db"
    old = ("games", "wins", "losses", "dealer_wins", "tournaments_won", "reds_dealt", "reds_taken", "items_used", "surrenders")
    c = sqlite3.connect(path)
    c.execute(f"CREATE TABLE stats (user_id INTEGER PRIMARY KEY, name TEXT, {', '.join(f + ' INTEGER NOT NULL DEFAULT 0' for f in old)})")
    c.execute("INSERT INTO stats (user_id, name, games, wins) VALUES (5, 'Cũ', 10, 6)")
    c.commit()
    data = path.read_bytes()
    c.close()
    db = StatsDB(path)
    st = db.get(5)
    assert st["wins"] == 6 and st["coins"] == 0 and st["title"] == ""
    # khôi phục bản sao lưu kiểu cũ vào DB mới
    db2 = StatsDB(tmp_path / "new.db")
    assert db2.restore_bytes(data) == 1
    assert db2.get(5)["games"] == 10
    db2.grant_title(5, "Cũ", "tan_binh")
    assert db2.title(5) == "tan_binh"


# ---------------------------------------------------------------- nhạc + âm thanh
def test_music_tracks_render_clean():
    from render import music
    for name in music.TRACKS:
        pcm = music.render(name)
        assert pcm.dtype == np.float32 and len(pcm) > music.RATE * 4
        assert np.isfinite(pcm).all() and np.abs(pcm).max() <= 1.0
    assert music.wav_bytes("victory", 22050)[:4] == b"RIFF"


def test_mixer_outputs_discord_frames():
    from bot.voice import Mixer
    from render import music
    m = Mixer()
    assert len(m.read()) == 3840  # im lặng vẫn đủ khung
    m.set_music(music.render("theme"), True)
    m.add_sfx(np.ones(5000, dtype=np.float32) * 0.5)
    for _ in range(10):
        assert len(m.read()) == 3840


# ---------------------------------------------------------------- giao diện
def test_help_embeds_fit_discord_limits(tmp_path):
    from bot.cog import TableCog
    from bot.emojis import EmojiBank
    from bot.prefix import PrefixCog

    class Bot:
        def get_channel(self, _):
            return None

    cog = TableCog(Bot(), EmojiBank(), StatsDB(tmp_path / "s.db"))
    e, _ = PrefixCog(Bot(), cog, "t").help_embed()
    assert len(e) <= 6000 and all(len(f.value) <= 1024 for f in e.fields)
    for name, part in cog.item_fields():
        assert part and len(part) <= 1024


# ---------------------------------------------------------------- huỷ lượt + Nhà Cái học
def test_skip_turn_passes_without_flipping():
    g = make()
    a = g.current
    n = len(g.deck)
    g.skip_turn(a.id)
    assert g.current is not a and len(g.deck) == n and "mất lượt" in g.history[-1]
    with pytest.raises(GameError):
        g.skip_turn(a.id)


def test_alert_levels():
    from game.dealer import alert_level
    assert alert_level("WW") == 0                 # chưa đủ ván
    assert alert_level("LLLLW") == 0
    assert alert_level("LWLWL") == 1
    assert alert_level("LLWWW") == 2              # thắng 3 liền
    assert alert_level("WWWWWWWLLL") == 3
    assert alert_level("L" * 3 + "W" * 10) == 3   # chỉ xét 10 ván gần nhất


def test_trained_weights_load_and_clamp(tmp_path):
    import json
    from game.dealer import DealerBrain, Weights
    f = tmp_path / "w.json"
    f.write_text(json.dumps({"weights": {"attack_p": 5, "self_p": 0.42}}))
    w = Weights.load(f)
    assert w.attack_p == 0.7 and w.self_p == 0.42
    assert Weights.load(tmp_path / "khong_co.json") == Weights()
    b = DealerBrain(random.Random(1), weights=w, alert=2, level="de")
    assert 0 < b.blunder < 0.35
