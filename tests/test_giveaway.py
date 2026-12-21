"""Giveaway xu: giữ xu khi tạo, tham gia/rút, quay số trả thưởng, huỷ trả xu, không trả 2 lần."""
import asyncio
import random
import time

import pytest

from bot.giveaway import GiveawayCog, JoinButton
from bot.prefix import PrefixCog
from game import giveaway as gwr
from tests.test_prefix import Channel, Ctx, User, env, run  # noqa: F401


class Guild:
    id = 321


class Member(User):
    def __init__(self, uid, name, admin=False):
        super().__init__(uid, name)
        self.bot = False
        self.guild_permissions = type("P", (), {"administrator": admin, "manage_guild": admin})()


class Resp:
    def __init__(self):
        self.sent = []

    async def send_message(self, content=None, **kw):
        self.sent.append(content)


class ClickIt:
    """Một lần bấm nút Tham gia."""
    def __init__(self, user, message):
        self.user = user
        self.message = message
        self.response = Resp()


def ctx(ch, u):
    c = Ctx(ch, u)
    c.guild = Guild()
    return c


@pytest.fixture
def gwenv(env):
    ch, table, _ = env
    gc = GiveawayCog(table.bot, table)
    pc = PrefixCog(table.bot, table, "t", gw=gc)
    return ch, table, pc, gc


def test_rules():
    assert gwr.parse_minutes("30p") == 30 and gwr.parse_minutes("2h") == 120 and gwr.parse_minutes("1d") == 1440
    assert gwr.parse_minutes("15") == 15 and gwr.parse_minutes("abc") is None
    assert gwr.split(1001, 3) == [335, 333, 333] and sum(gwr.split(999, 7)) == 999
    assert gwr.check(100, 2, 10, minted=False, wallet=50, open_count=0)
    assert gwr.check(100, 2, 10, minted=False, wallet=500, open_count=0) is None
    assert gwr.check(10 ** 6, 2, 10, minted=True, wallet=0, open_count=0)
    assert gwr.check(100, 11, 10, minted=False, wallet=500, open_count=0)
    assert len(gwr.pick([(i, str(i)) for i in range(5)], 3, random.Random(1))) == 3


def test_player_giveaway_full_flow(gwenv):
    ch, table, pc, gc = gwenv
    host = Member(1, "Chủ")
    table.stats.add_coins(1, "Chủ", 1000)

    async def flow():
        await pc.giveaway.callback(pc, ctx(ch, host), "600", "2", "30p", "Mừng", "server")
        assert table.stats.coins(1) == 400  # xu bị giữ ngay
        g = table.stats.gw_open(321)[0]
        assert g["amount"] == 600 and g["winners"] == 2 and g["note"] == "Mừng server"
        assert abs(g["ends_at"] - time.time() - 1800) < 5
        msg = ch.sent[-1]
        assert g["message_id"] == msg.id
        assert msg.kw["view"].children[0].custom_id == f"gw:join:{g['id']}"
        # chủ không tự tham gia được; người khác bấm 2 lần = rút
        it = ClickIt(host, msg)
        await gc.on_join(it, g["id"])
        assert "không tự tham gia" in it.response.sent[-1]
        for uid in (2, 3, 4):
            await gc.on_join(ClickIt(Member(uid, f"N{uid}"), msg), g["id"])
        it = ClickIt(Member(4, "N4"), msg)
        await gc.on_join(it, g["id"])
        assert "rút" in it.response.sent[-1]
        assert len(table.stats.gw_entries(g["id"])) == 2
        await gc.finish(g["id"])
        assert table.stats.coins(2) + table.stats.coins(3) == 600 and table.stats.coins(4) == 0
        res = ch.sent[-1].kw
        assert res["file"].filename == "giveaway.gif" and "Kết quả" in res["embed"].title
        # quay lần 2 không trả thưởng nữa
        assert "kết thúc" in await gc.finish(g["id"])
        assert table.stats.coins(2) + table.stats.coins(3) == 600
        it = ClickIt(Member(5, "N5"), msg)
        await gc.on_join(it, g["id"])
        assert "kết thúc" in it.response.sent[-1]
    run(flow())


def test_no_entries_and_cancel_refund(gwenv):
    ch, table, pc, gc = gwenv
    host = Member(1, "Chủ")
    table.stats.add_coins(1, "Chủ", 500)

    async def flow():
        await pc.giveaway.callback(pc, ctx(ch, host), "200")
        g1 = table.stats.gw_open(321)[0]
        await gc.finish(g1["id"])
        assert table.stats.coins(1) == 500  # không ai tham gia -> trả lại
        await pc.giveaway.callback(pc, ctx(ch, host), "300", "1", "1h")
        g2 = table.stats.gw_open(321)[0]
        assert table.stats.coins(1) == 200
        await pc.giveaway.callback(pc, ctx(ch, Member(9, "Lạ")), "huy", str(g2["id"]))
        assert "Chỉ người tạo" in ch.sent[-1].kw["content"]
        await pc.giveaway.callback(pc, ctx(ch, host), "huy", f"#{g2['id']}")
        assert table.stats.coins(1) == 500 and not table.stats.gw_open(321)
        await pc.giveaway.callback(pc, ctx(ch, host), "99999")
        assert "không đủ" in ch.sent[-1].kw["content"]
    run(flow())


def test_admin_giveaway_mints_and_ticker(gwenv):
    ch, table, pc, gc = gwenv

    async def flow():
        await pc.giveaway.callback(pc, ctx(ch, Member(7, "Thường")), "admin", "1000")
        assert "Chỉ admin" in ch.sent[-1].kw["content"]
        await pc.giveaway.callback(pc, ctx(ch, Member(8, "Admin", True)), "admin", "1000", "1", "5")
        g = table.stats.gw_open(321)[0]
        assert g["minted"] and table.stats.coins(8) == 0
        await gc.on_join(ClickIt(Member(8, "Admin", True), ch.sent[-1]), g["id"])  # admin tặng xu server được tham gia
        with table.stats._lock:
            table.stats.conn.execute("UPDATE giveaways SET ends_at = 0 WHERE id = ?", (g["id"],))
        await gc.ticker.coro(gc)  # vòng hẹn giờ quay số khi tới hạn
        assert table.stats.coins(8) == 1000 and not table.stats.gw_open(321)
    run(flow())


def test_join_button_custom_id_roundtrip():
    import re
    b = JoinButton(42, 3)
    m = re.fullmatch(JoinButton.__discord_ui_compiled_template__, b.item.custom_id)
    assert m and m["id"] == "42" and "(3)" in b.item.label
