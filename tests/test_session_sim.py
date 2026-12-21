"""Giả lập Discord để chạy trọn ván qua GameSession (không cần token)."""
import asyncio
import random

import time

import pytest

import bot.session as sess
from bot.cog import TableCog
from bot.emojis import EmojiBank
from game.dealer import DEALER_ID
from game.engine import Item, Player
from storage.stats import StatsDB


REAL_SLEEP = asyncio.sleep


async def tick():
    await REAL_SLEEP(0.002)


class FakeMsg:
    def __init__(self, log):
        self.log = log
        self.id = 1

    async def edit(self, **kw):
        self.log.append(kw)
        return self


class FakeChannel:
    id = 42

    def __init__(self):
        self.log = []

    async def send(self, **kw):
        self.log.append(kw)
        return FakeMsg(self.log)


class FakeBot:
    def get_channel(self, _):
        return None


@pytest.fixture(autouse=True)
def fast_sleep(monkeypatch):
    real = asyncio.sleep

    async def quick(t, *a, **k):
        await real(0)
    monkeypatch.setattr(sess.asyncio, "sleep", quick)
    monkeypatch.setattr(sess, "TURN_SECONDS", 30)


def make_cog(tmp_path):
    return TableCog(FakeBot(), EmojiBank(), StatsDB(tmp_path / "s.db"))


async def drive(s: sess.GameSession, rng: random.Random):
    """Người chơi bấm nút ngẫu nhiên cho tới khi hết ván."""
    task = asyncio.create_task(s.start())
    end = time.time() + 120
    while time.time() < end:
        await tick()
        if s.closed:
            break
        g = s.game
        if s.busy or g.ended or g.current.is_ai:
            continue
        me = g.current
        if me.items and rng.random() < 0.3:
            await s.use_item(me.id, rng.choice(me.items))
            continue
        target = rng.choice([me] + g.opponents(me.id))
        await s.do_flip(me.id, target.id)
    await task
    while time.time() < end and s in s.cog.sessions.values():
        await tick()
    assert s.closed, "ván không kết thúc"


@pytest.mark.parametrize("n", [2, 3, 4])
def test_pvp_and_multi_games(tmp_path, n):
    async def run():
        cog = make_cog(tmp_path)
        ch = FakeChannel()
        players = [Player(100 + i, f"Người {i}", 3) for i in range(n)]
        s = sess.GameSession(cog, ch, players, {}, mode="multi")
        cog.sessions[ch.id] = s
        await drive(s, random.Random(n))
        assert ch.id not in cog.sessions
        names = [f.filename for e in ch.log for f in (e.get("attachments") or [])] + [e["file"].filename for e in ch.log if "file" in e]
        for needed in ("round.gif", "suspense.gif", "reveal.gif", "board.png", "end.gif"):
            assert needed in names, needed
        assert all(len(e["embed"].description or "") <= 4096 for e in ch.log if e.get("embed"))
        total = sum(cog.stats.get(p.id)["games"] for p in players)
        assert total == n
    asyncio.run(run())


def test_solo_vs_dealer(tmp_path):
    async def run():
        cog = make_cog(tmp_path)
        ch = FakeChannel()
        players = [Player(7, "Lan", 3), Player(DEALER_ID, "NHÀ CÁI", 3, is_ai=True)]
        for p in players:
            p.items = [Item.MYSTERY, Item.LENS, Item.RADAR]
        s = sess.GameSession(cog, ch, players, {}, mode="solo")
        await drive(s, random.Random(5))
        assert s.game.winner is not None
        assert cog.stats.get(DEALER_ID) is None  # AI không được ghi thống kê
    asyncio.run(run())


def test_timeout_skips_turn_then_forfeits(tmp_path, monkeypatch):
    monkeypatch.setattr(sess, "TURN_SECONDS", 0)

    async def run():
        cog = make_cog(tmp_path)
        ch = FakeChannel()
        players = [Player(1, "A", 6), Player(2, "B", 6)]
        s = sess.GameSession(cog, ch, players, {}, mode="pvp")
        cog.sessions[ch.id] = s
        first = None
        task = asyncio.create_task(s.start())
        end = time.time() + 60
        while time.time() < end and not s.closed:
            await tick()
            if first is None and s.game.turn_count >= 0 and not s.busy and s.game.round_no:
                first = s.game.current.id
        await task
        while time.time() < end and s in cog.sessions.values():
            await tick()
        g = s.game
        assert s.closed and g.ended
        skips = [h for h in g.history if "mất lượt" in h]
        assert len(skips) >= 2, g.history                      # lượt bị huỷ, không tự lật bài
        assert not any("lật về" in h for h in g.history)        # không có lá nào bị lật hộ
        assert any("xử thua" in h for h in g.history)
        loser = next(p for p in players if p.surrendered)
        assert loser.id == first and g.winner is not loser
        assert all(p.hp == 6 for p in players)
    asyncio.run(run())


class FakeResp:
    def __init__(self):
        self.msgs = []

    async def send_message(self, content=None, **kw):
        self.msgs.append(content)

    async def defer(self, **kw):
        self.msgs.append("defer")


class FakeIt:
    def __init__(self, uid):
        self.user = type("U", (), {"id": uid})()
        self.response = FakeResp()


def test_waiting_player_can_skip_stalled_turn(tmp_path, monkeypatch):
    async def run():
        monkeypatch.setattr(sess, "TURN_SECONDS", 999)
        monkeypatch.setattr(sess, "HURRY_AFTER", 30)
        cog = make_cog(tmp_path)
        ch = FakeChannel()
        players = [Player(1, "A", 3), Player(2, "B", 3)]
        s = sess.GameSession(cog, ch, players, {}, mode="pvp")
        cog.sessions[ch.id] = s
        await s.start()
        cur = s.game.current
        other = s.game.opponents(cur.id)[0]
        view = sess.TurnView(s)
        it = FakeIt(other.id)
        await view.hurry.callback(it)          # quá sớm
        assert "suy nghĩ" in it.response.msgs[-1] and s.game.current is cur
        it2 = FakeIt(cur.id)
        await view.hurry.callback(it2)         # không tự bỏ lượt mình
        assert "lượt của bạn" in it2.response.msgs[-1]
        s.turn_started -= 31
        it3 = FakeIt(other.id)
        await view.hurry.callback(it3)
        for _ in range(50):
            await tick()
            if s.game.current is other:
                break
        assert s.game.current is other and s.afk[cur.id] == 1
        assert any("bị bỏ lượt vì treo" in h for h in s.game.history)
        s._stop_timer()
        s.closed = True
    asyncio.run(run())


def test_dealer_remembers_players_who_beat_it(tmp_path):
    async def run():
        cog = make_cog(tmp_path)
        for _ in range(5):
            cog.stats.remember_vs_dealer(9, True, 3, 4)
        ch = FakeChannel()
        players = [Player(9, "Mai", 3), Player(DEALER_ID, "NHÀ CÁI", 3, is_ai=True)]
        s = sess.GameSession(cog, ch, players, {}, mode="solo", difficulty="de")
        assert s.alert == 3
        dealer = s.game.player(DEALER_ID)
        assert dealer.max_hp == 4 and dealer.bonus_items == 1
        assert s.brain.blunder == 0 and s.brain.aggression > 0.6
        cog.sessions[ch.id] = s
        await drive(s, random.Random(3))
        prof = cog.stats.dealer_profile(9)
        assert len(prof.recent) == 6
    asyncio.run(run())


def test_tournament_runs_to_champion(tmp_path, monkeypatch):
    from bot import cog as cogmod

    async def run():
        c = make_cog(tmp_path)
        ch = FakeChannel()
        members = {i: type("U", (), {"display_name": f"U{i}", "id": i})() for i in range(1, 5)}
        run_ = cogmod.TournamentRun(c, ch, members, 2, None)
        c.tournaments[ch.id] = run_
        rng = random.Random(9)
        t = asyncio.create_task(run_.advance())
        end = time.time() + 240
        while time.time() < end:
            await tick()
            if ch.id not in c.tournaments:
                break
            s = run_.session
            if not s or s.busy or s.closed or s.game.ended:
                continue
            me = s.game.current
            await s.do_flip(me.id, rng.choice([me] + s.game.opponents(me.id)).id)
        await t
        assert run_.tour.champion is not None
        champ = c.stats.get(run_.tour.champion[0])
        assert champ["tournaments_won"] == 1
    asyncio.run(run())


@pytest.mark.parametrize("level", ["de", "acmong"])
def test_solo_difficulty_gives_rewards_and_titles(tmp_path, level):
    async def run():
        cog = make_cog(tmp_path)
        ch = FakeChannel()
        players = [Player(9, "Mai", 3), Player(DEALER_ID, "NHÀ CÁI", 3, is_ai=True)]
        for p in players:
            p.items = [Item.MIRROR, Item.AMULET, Item.CANDLE, Item.PACT, Item.DICE]
        s = sess.GameSession(cog, ch, players, {}, mode="solo", difficulty=level)
        if level == "acmong":
            assert s.game.player(DEALER_ID).max_hp == 4
        cog.sessions[ch.id] = s
        await drive(s, random.Random(11))
        st = cog.stats.get(9)
        assert st["games"] == 1 and st["coins"] >= 10
        assert "tan_binh" in cog.stats.owned_titles(9)
        rewards = [e for e in ch.log if e.get("embed") and "Phần thưởng" in (e["embed"].title or "")]
        assert rewards and rewards[0]["file"].filename == "reward.gif"
    asyncio.run(run())


def test_wager_pot_goes_to_winner_after_full_game(tmp_path):
    async def run():
        cog = make_cog(tmp_path)
        for uid in (1, 2, 3):
            cog.stats.add_coins(uid, f"P{uid}", 500)
            assert cog.stats.spend(uid, 100)
        ch = FakeChannel()
        players = [Player(i, f"P{i}", 2) for i in (1, 2, 3)]
        s = sess.GameSession(cog, ch, players, {}, mode="multi", stakes={1: 100, 2: 100, 3: 100})
        cog.sessions[ch.id] = s
        await drive(s, random.Random(4))
        w = s.game.winner
        assert w is not None and not s.stakes
        pot_net = 300 - 15
        for p in players:
            base = 400 + (pot_net if p is w else 0)
            assert cog.stats.coins(p.id) >= base  # + xu thưởng ván
        assert any("Hũ cược" in (e["embed"].description or "") for e in ch.log if e.get("embed"))
    asyncio.run(run())
