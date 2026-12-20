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
    monkeypatch.setattr(sess, "TURN_SECONDS", 0)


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


def test_timeout_autoflip_and_afk_kick(tmp_path):
    async def run():
        cog = make_cog(tmp_path)
        ch = FakeChannel()
        players = [Player(1, "A", 6), Player(2, "B", 6)]
        s = sess.GameSession(cog, ch, players, {}, mode="pvp")
        await s.start()
        end = time.time() + 60
        while time.time() < end:
            await tick()
            if s.closed:
                break
        assert s.closed
        assert any("bỏ lượt" in h or "đầu hàng" in h for h in s.game.history)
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
