"""Chuyển xu giữa người chơi."""
import asyncio

import pytest

from bot.prefix import PrefixCog
from bot.trade import CONFIRM_FROM, DAILY_CAP, ConfirmTransfer, TradeCog
from game import quests
from storage.stats import StatsDB
from tests.test_prefix import Ctx, User, env, run  # noqa: F401


class Member(User):
    def __init__(self, uid, name, bot=False):
        super().__init__(uid, name)
        self.bot = bot


@pytest.fixture
def tenv(env):
    ch, table, _ = env
    tc = TradeCog(table.bot, table)
    return ch, table, PrefixCog(table.bot, table, "t", trade=tc), tc


def test_transfer_atomic_and_cap(tmp_path):
    db = StatsDB(tmp_path / "s.db")
    db.add_coins(1, "A", 300)
    day = "2026-12-22"
    assert db.transfer(1, "A", 2, "B", 400, note="", day=day, at=0, daily_cap=1000) == "Không đủ xu."
    assert db.coins(1) == 300 and db.coins(2) == 0
    assert db.transfer(1, "A", 2, "B", 250, note="cà phê", day=day, at=1, daily_cap=1000) is None
    assert db.coins(1) == 50 and db.coins(2) == 250
    db.add_coins(1, "A", 5000)
    assert "tối đa 1000" in db.transfer(1, "A", 2, "B", 800, note="", day=day, at=2, daily_cap=1000)
    assert db.transfer(1, "A", 2, "B", 800, note="", day="2026-12-23", at=3, daily_cap=1000) is None  # ngày mới
    h = db.transfers_of(2)
    assert [r["amount"] for r in h] == [800, 250] and h[1]["note"] == "cà phê"


def test_prefix_small_transfer_goes_through(tenv):
    ch, table, pc, tc = tenv
    a, b = Member(1, "An"), Member(2, "Bình")
    table.stats.add_coins(1, "An", 500)
    run(pc.chuyen.callback(pc, Ctx(ch, a), b, "200", "trả", "nợ"))
    assert table.stats.coins(1) == 300 and table.stats.coins(2) == 200
    assert "trả nợ" in ch.sent[-1].kw["content"]
    run(pc.lichsu.callback(pc, Ctx(ch, b)))
    assert "+200" in ch.sent[-1].kw["embed"].description


@pytest.mark.parametrize("target,amount,needle", [
    ("self", "10", "Không tự chuyển"),
    ("bot", "10", "cho bot"),
    ("b", "9999", "chỉ có"),
    ("b", "abc", "Dùng:"),
])
def test_prefix_rejects(tenv, target, amount, needle):
    ch, table, pc, tc = tenv
    a = Member(1, "An")
    table.stats.add_coins(1, "An", 500)
    t = {"self": a, "bot": Member(9, "Bot", bot=True), "b": Member(2, "Bình")}[target]
    run(pc.chuyen.callback(pc, Ctx(ch, a), t, amount))
    assert needle in ch.sent[-1].kw["content"] and table.stats.coins(1) == 500


class Resp:
    def __init__(self):
        self.edited = None

    async def edit_message(self, **kw):
        self.edited = kw

    async def send_message(self, *a, **kw):
        self.sent = (a, kw)


class Click:
    def __init__(self, user):
        self.user = user
        self.guild_id = None
        self.response = Resp()


def test_big_transfer_needs_confirm(tenv):
    ch, table, pc, tc = tenv
    a, b = Member(1, "An"), Member(2, "Bình")
    table.stats.add_coins(1, "An", 5000)

    async def flow():
        await pc.chuyen.callback(pc, Ctx(ch, a), b, "2k")
        view = ch.sent[-1].kw["view"]
        assert isinstance(view, ConfirmTransfer) and table.stats.coins(1) == 5000  # chưa trừ
        assert not await view.interaction_check(Click(b))  # người khác không bấm được
        c = Click(a)
        await view.ok.callback(c)
        assert table.stats.coins(1) == 3000 and table.stats.coins(2) == 2000
        assert "2000" in c.response.edited["content"]
        await view.ok.callback(Click(a))  # bấm lần 2 không chuyển nữa
        assert table.stats.coins(1) == 3000
    run(flow())
    assert CONFIRM_FROM <= 2000 < DAILY_CAP


def test_daily_cap_message(tenv):
    ch, table, pc, tc = tenv
    a, b = Member(1, "An"), Member(2, "Bình")
    table.stats.add_coins(1, "An", DAILY_CAP * 2)
    assert table.stats.transfer(1, "An", 2, "B", DAILY_CAP - 10, note="", day=quests.today().isoformat(),
                                at=0, daily_cap=DAILY_CAP) is None
    run(pc.chuyen.callback(pc, Ctx(ch, a), b, "50"))
    assert "còn chuyển được 10" in ch.sent[-1].kw["content"]
