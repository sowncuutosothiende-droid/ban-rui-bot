"""Nhiệm vụ ngày/tuần/server, bàn ổ quay và thẻ ảnh."""
import asyncio
import random
from datetime import date, timedelta

import pytest

import bot.session as sess
from bot.quests import QuestCog
from game import quests as q
from game.dealer import DEALER_ID
from game.engine import Player
from game.skins import SKINS
from render import cards_art
from storage.stats import StatsDB
from tests.test_prefix import Channel, Ctx, User, env, run  # noqa: F401  (fixture)
from tests.test_session_sim import FakeChannel, drive, fast_sleep, make_cog  # noqa: F401  (fixture)

D = date(2026, 12, 21)


def test_daily_weekly_picks_are_stable_and_varied():
    a = q.daily_for(1, D)
    assert a == q.daily_for(1, D) and len(a) == q.DAILY_COUNT
    assert len({x.event for x in a}) == q.DAILY_COUNT
    assert len(q.weekly_for(1, D)) == q.WEEKLY_COUNT
    # người khác / ngày khác thường ra bộ khác
    sets = {tuple(x.id for x in q.daily_for(uid, D + timedelta(days=k))) for uid in range(5) for k in range(5)}
    assert len(sets) > 5
    assert q.week_key(D) == q.week_key(D + timedelta(days=6)) != q.week_key(D + timedelta(days=7))


def test_track_and_claim_once_with_daily_bonus(tmp_path):
    db = StatsDB(tmp_path / "s.db")
    daily = q.daily_for(7, D)
    first = daily[0]
    done = q.track(db, 7, "Bảy", None, first.event, first.target - 1, d=D)
    assert not done
    done = q.track(db, 7, "Bảy", None, first.event, 5, d=D)
    assert [s.qid for s in done if s.kind == "daily"] == [first.id]
    assert not q.track(db, 7, "Bảy", None, first.event, 1, d=D) or all(s.qid != first.id for s in
                                                                         q.track(db, 7, "Bảy", None, first.event, 1, d=D))
    total, got, bonus = q.claim_all(db, 7, "Bảy", None, d=D)
    assert total >= first.reward and first.id in {s.qid for s in got} and not bonus
    assert q.claim_all(db, 7, "Bảy", None, d=D)[0] == 0  # không nhận 2 lần
    for x in daily[1:]:
        q.track(db, 7, "Bảy", None, x.event, x.target, d=D)
    total, got, bonus = q.claim_all(db, 7, "Bảy", None, d=D)
    assert bonus and total >= q.ALL_DAILY_BONUS + sum(x.reward for x in daily[1:])
    assert db.get(7)["quests_done"] >= 3
    # sang ngày mới -> bảng ngày mới, chưa có tiến độ
    assert all(s.progress == 0 for s in q.board(db, 7, None, D + timedelta(days=1)) if s.kind == "daily")


def test_server_quest_lifecycle(tmp_path):
    db = StatsDB(tmp_path / "s.db")
    qid = db.add_server_quest(5, "Đêm Trăng Máu", "game_won", 2, 300, (D + timedelta(days=2)).isoformat(), 1)
    assert [s.kind for s in q.board(db, 9, 5, D)].count("server") == 1
    assert not any(s.kind == "server" for s in q.board(db, 9, 6, D))       # server khác
    assert not any(s.kind == "server" for s in q.board(db, 9, 5, D + timedelta(days=3)))  # hết hạn
    q.track(db, 9, "Chín", 5, "game_won", 2, d=D)
    total, got, _ = q.claim_all(db, 9, "Chín", 5, d=D)
    assert any(s.kind == "server" for s in got) and total >= 300
    assert db.delete_server_quest(5, qid) and not db.server_quests(5, D.isoformat())
    assert not db.delete_server_quest(5, qid)


def test_resolve_event_aliases():
    assert q.resolve_event("thang") == "game_won" and q.resolve_event("GUN_WON") == "gun_won"
    assert q.resolve_event("bayba") is None
    assert set(q.EVENT_ALIASES.values()) == set(q.EVENTS)


class Member(User):
    def __init__(self, uid, name, admin=False):
        super().__init__(uid, name)
        self.guild_permissions = type("P", (), {"administrator": admin, "manage_guild": admin})()


class Guild:
    id = 900


def test_prefix_nv_create_view_claim(env):
    ch, table, pc = env
    pc.quest = QuestCog(pc.bot, table)
    admin, user = Member(2, "Admin", True), Member(3, "Dân")

    def ctx(u):
        c = Ctx(ch, u)
        c.guild = Guild()
        return c

    async def flow():
        await pc.nv.callback(pc, ctx(user), "tao", "thang", "1", "200", "Thử")
        assert "Chỉ admin" in ch.sent[-1].kw["content"]
        await pc.nv.callback(pc, ctx(admin), "tao", "thang", "1", "99999", "Quá tay")
        assert "thưởng 10–" in ch.sent[-1].kw["content"]
        await pc.nv.callback(pc, ctx(admin), "tao", "thang", "1", "200", "3", "Đêm", "Trăng", "Máu")
        e = ch.sent[-1].kw["embed"]
        assert "Đêm Trăng Máu" in e.description and "200" in e.description
        rows = table.stats.server_quests(900, q.today().isoformat())
        assert rows and rows[0]["expires"] == (q.today() + timedelta(days=2)).isoformat()
        await pc.nv.callback(pc, ctx(user), "")
        m = ch.sent[-1].kw
        assert m["files"][0].filename == "quests.png" and m["view"].claim.disabled
        q.track(table.stats, 3, "Dân", 900, "game_won")
        await pc.nv.callback(pc, ctx(user), "nhan")
        assert "200" in ch.sent[-1].kw["content"] and table.stats.coins(3) >= 200
        await pc.nv.callback(pc, ctx(admin), "xoa", f"#{rows[0]['id']}")
        assert "Đã xoá" in ch.sent[-1].kw["content"]
        await pc.nv.callback(pc, ctx(user), "sukien")
    run(flow())


def test_gun_skin_text():
    g = SKINS["sung"]
    assert "đạn thật" in g.tr("Lá kế tiếp sẽ là **ĐỎ**.").lower() or "ĐẠN THẬT" in g.tr("Lá kế tiếp sẽ là **ĐỎ**.")
    assert "Lá bài bí ẩn" in g.tr("Lá bài bí ẩn")


@pytest.mark.parametrize("chambers", [5, 6])
def test_gun_table_full_game_and_quests(tmp_path, chambers):
    async def go():
        cog = make_cog(tmp_path)
        ch = FakeChannel()
        players = [Player(9, "Mai", 3), Player(DEALER_ID, "NHÀ CÁI", 3, is_ai=True)]
        s = sess.GameSession(cog, ch, players, {}, mode="solo", skin="sung", chambers=chambers)
        cog.sessions[ch.id] = s
        await drive(s, random.Random(3))
        st = cog.stats.get(9)
        assert st["gun_games"] == 1
        files = [e["attachments"][0].filename if e.get("attachments") else getattr(e.get("file"), "filename", "")
                 for e in ch.log]
        assert "reveal.gif" in files
        text = " ".join((e.get("content") or "") + ((e["embed"].description or "") if e.get("embed") else "")
                        for e in ch.log)
        assert "ổ" in text.lower() and "Ổ QUAY" not in text  # chữ đã đổi sang ổ quay
        assert "lá úp" not in text
        board = q.board(cog.stats, 9, None)
        assert any(b.progress for b in board if q.QUESTS[b.qid].event == "game_played") or \
            not any(q.QUESTS[b.qid].event == "game_played" for b in board)
    asyncio.run(go())


def test_cards_render_png():
    rows = [cards_art.QuestRow("daily", "Chơi 3 ván", 1, 3, 60, False, "hết hạn"),
            cards_art.QuestRow("weekly", "Thắng 8 ván", 8, 8, 550, True),
            cards_art.QuestRow("server", "Sự kiện — Thắng 1 ván", 1, 1, 200, False)]
    assert cards_art.render_quest_board("A", rows, bonus=100).startswith(b"\x89PNG")
    pd = cards_art.ProfileData("A" * 40, None, "Tân Binh", "bronze", {"games": 3, "wins": 1}, 1, 21)
    assert cards_art.render_profile(pd).startswith(b"\x89PNG")
