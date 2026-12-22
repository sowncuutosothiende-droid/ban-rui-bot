"""Mini game cược xu + cược hũ trong ván (Discord giả lập)."""
import asyncio
import random

import pytest

import bot.minigames as mgmod
from bot.cog import TableCog, settle_pot
from bot.emojis import EmojiBank
from bot.minigames import ChestView, DuelView, HiLoView, MiniCog, MinesView
from bot.prefix import PrefixCog
from game import minigames as mg
from storage.stats import StatsDB
from tests.test_prefix import Bot, Channel, Ctx, User, run


# ---------------------------------------------------------------- luật
def test_every_game_keeps_a_small_house_edge():
    for k, v in mg.expected_returns().items():
        assert 0.8 < v < 1.0, (k, v)


def test_parse_and_check_bet():
    assert mg.parse_bet("100", 500) == 100
    assert mg.parse_bet("1k", 5000) == 1000
    assert mg.parse_bet("tat", 800) == 800
    assert mg.parse_bet("all", 99999) == mg.MAX_BET
    assert mg.parse_bet("nua", 300) == 150
    assert mg.parse_bet("abc", 300) is None
    assert mg.check_bet(5, 100) and mg.check_bet(200, 100) and mg.check_bet(None, 100)
    assert mg.check_bet(50, 100) is None


def test_hilo_rules_and_return():
    rng = random.Random(1)
    g = mg.HiLo(100, rng)
    g.current = 13
    with pytest.raises(ValueError):
        g.guess(True)
    g.current = 1
    assert g.chance(1, False) == 0 and g.step_mult(True) == pytest.approx(0.96 * 13 / 12)
    # chiến thuật đoán phía dễ hơn rồi chốt sau 1 bước: kỳ vọng ~0.96
    total = 0
    for s in range(30000):
        h = mg.HiLo(100, random.Random(s))
        if h.current == 7:
            up = s % 2 == 0
        else:
            up = h.current < 7
        if h.guess(up):
            total += h.value
    assert 0.93 < total / 30000 / 100 < 0.99


def test_minefield_multiplier_and_loss():
    f = mg.Minefield(100, 3, random.Random(2))
    assert f.layout.count(True) == 3
    safe = [i for i, red in enumerate(f.layout) if not red]
    f.open(safe[0])
    assert f.mult == pytest.approx(0.97 * 20 / 17) and f.value == int(100 * 0.97 * 20 / 17)
    with pytest.raises(ValueError):
        f.open(safe[0])
    bomb = f.layout.index(True)
    assert f.open(bomb) is False and f.lost and f.value == 0
    g = mg.Minefield(10, 1, random.Random(3))
    for i, red in enumerate(g.layout):
        if not red:
            g.open(i)
    assert g.over and not g.lost and g.mult == pytest.approx(0.97 * 20)


def test_duel_ends_or_gives_up_after_ties():
    for s in range(200):
        rolls = mg.duel(random.Random(s))
        assert 1 <= len(rolls) <= 4
        assert all(sum(a) == sum(b) for a, b in rolls[:-1])


# ---------------------------------------------------------------- bot
@pytest.fixture
def env(tmp_path, monkeypatch):
    real = asyncio.sleep

    async def quick(t, *a, **k):
        await real(0)
    monkeypatch.setattr(mgmod.asyncio, "sleep", quick)
    ch = Channel()
    bot = Bot(ch)
    table = TableCog(bot, EmojiBank(), StatsDB(tmp_path / "s.db"))
    mini = MiniCog(bot, table)
    for uid, name in ((1, "An"), (2, "Bình"), (3, "Chi")):
        table.stats.add_coins(uid, name, 1000)
    return ch, table, mini, PrefixCog(bot, table, "t", mini)


@pytest.mark.parametrize("cmd,args", [("doden", ("do", "100")), ("taixiu", ("tai", "100")), ("quay", ("100",))])
def test_instant_games_settle_coins(env, cmd, args):
    ch, table, mini, pc = env
    for _ in range(4):
        before = table.stats.coins(1)
        run(getattr(pc, cmd).callback(pc, Ctx(ch, User(1, "An")), *args))
        after = table.stats.coins(1)
        assert after - before >= -100
        assert ch.sent[-1].kw["embed"].image.url.startswith("attachment://")
    st = table.stats.get(1)
    assert st["mg_played"] == 4 and st["coins"] - 1000 == st["mg_profit"]
    assert 1 not in mini.playing


def test_bad_bets_are_refused(env):
    ch, table, mini, pc = env
    run(pc.doden.callback(pc, Ctx(ch, User(1, "An")), "do", "5"))
    assert "tối thiểu" in ch.sent[-1].kw["content"]
    run(pc.taixiu.callback(pc, Ctx(ch, User(1, "An")), "tai", "999999"))
    assert "tối đa" in ch.sent[-1].kw["content"] or "Không đủ" in ch.sent[-1].kw["content"]
    run(pc.doden.callback(pc, Ctx(ch, User(9, "Nghèo")), "den", "50"))
    assert "Không đủ" in ch.sent[-1].kw["content"]
    assert table.stats.coins(1) == 1000


class Resp:
    def __init__(self, it):
        self.it = it

    async def edit_message(self, **kw):
        self.it.edits.append(kw)

    async def send_message(self, content=None, **kw):
        self.it.msgs.append(content)

    async def defer(self, **kw):
        pass


class It:
    def __init__(self, user):
        self.user = user
        self.edits, self.msgs = [], []
        self.response = Resp(self)

    async def edit_original_response(self, **kw):
        self.edits.append(kw)


def test_chest_pays_what_is_inside(env):
    ch, table, mini, pc = env
    u = User(1, "An")

    async def flow():
        assert table.stats.spend(1, 100)
        v = ChestView(mini, u, 100, [0.5, 2.4, 0.0])
        await v.open(It(u), 1)
    run(flow())
    assert table.stats.coins(1) == 900 + 240


def test_hilo_view_cashout_and_owner_only(env):
    ch, table, mini, pc = env
    u, other = User(1, "An"), User(2, "Bình")

    async def flow():
        assert table.stats.spend(1, 100)
        g = mg.HiLo(100, random.Random(5))
        v = HiLoView(mini, u, g)
        assert not await v.interaction_check(It(other))
        it = It(u)
        await v.guess(it, g.current <= 7)
        if not g.lost:
            await v.cash.callback(It(u))
        return g
    g = run_get(flow())
    paid = 0 if g.lost else g.value
    assert table.stats.coins(1) == 900 + paid


def run_get(coro):
    box = {}

    async def wrap():
        box["v"] = await coro
    run(wrap())
    return box["v"]


def test_mines_view_flow(env):
    ch, table, mini, pc = env
    u = User(1, "An")

    async def flow():
        assert table.stats.spend(1, 100)
        g = mg.Minefield(100, 3, random.Random(9))
        v = MinesView(mini, u, g)
        safe = [i for i, r in enumerate(g.layout) if not r][:2]
        for i in safe:
            await v.cells[i].callback(It(u))
        assert len(g.opened) == 2 and not g.lost
        await v._cash(It(u))
        assert v.done
        return g
    g = run_get(flow())
    assert table.stats.coins(1) == 900 + g.value and g.value > 100


def test_duel_moves_coins_between_players(env):
    ch, table, mini, pc = env
    a, b = User(1, "An"), User(2, "Bình")

    async def flow():
        v = DuelView(mini, a, b, 200)
        await v.accept.callback(It(a))          # người thách không tự nhận được
        assert not v.done
        await v.accept.callback(It(b))
    run(flow())
    ca, cb = table.stats.coins(1), table.stats.coins(2)
    net, fee = mg.pot_after_fee(400)
    assert (ca, cb) in ((800 + net, 800), (800, 800 + net), (1000, 1000))
    if ca + cb != 2000:
        assert ca + cb == 2000 - fee


# ---------------------------------------------------------------- cược hũ trong ván
def test_wager_lobby_escrows_and_pays_winner(env):
    ch, table, mini, pc = env
    a, b, c = User(1, "An"), User(2, "Bình"), User(3, "Chi")
    table.stats.spend(3, 950)  # Chi còn 50 xu

    async def flow():
        await pc.create.callback(pc, Ctx(ch, a), "multi", "3", "200xu")
        lobby = table.lobbies[ch.id]
        assert lobby.bet == 200 and "Cược" in lobby.message.kw["embed"].description
        await pc.join.callback(pc, Ctx(ch, c))      # không đủ xu
        assert [u.id for u in lobby.players] == [1]
        await pc.join.callback(pc, Ctx(ch, b))
        await pc.start.callback(pc, Ctx(ch, a))
        s = table.sessions[ch.id]
        assert s.stakes == {1: 200, 2: 200}
        assert table.stats.coins(1) == 800 and table.stats.coins(2) == 800
        line = settle_pot(table, s.stakes, 2, "Bình")
        assert "380" in line
    run(flow())
    assert table.stats.coins(2) == 800 + 380 and table.stats.coins(1) == 800
    assert table.stats.get(2)["best_pot"] == 380


def test_solo_cannot_bet_and_pot_refunds_without_winner(env):
    ch, table, mini, pc = env
    run(pc.create.callback(pc, Ctx(ch, User(1, "An")), "solo", "300xu"))
    assert "solo không cược" in ch.sent[-1].kw["content"] and ch.id not in table.lobbies
    table.stats.spend(1, 100)
    table.stats.spend(2, 100)
    settle_pot(table, {1: 100, 2: 100}, None, "")
    assert table.stats.coins(1) == 1000 and table.stats.coins(2) == 1000


@pytest.mark.parametrize("args", [("quay", "100"), ("QUAY", "100"), ("spin", "100"), ("tx", "tai", "100"),
                                  ("lat", "do", "100")])
def test_mg_forwards_to_game(env, args):
    """`tbr mg quay 100` phải chơi luôn, không chỉ hiện danh sách."""
    ch, table, mini, pc = env
    run(pc.mg_list.callback(pc, Ctx(ch, User(1, "An")), *args))
    assert table.stats.get(1)["mg_played"] == 1
    assert ch.sent[-1].kw["embed"].image.url.startswith("attachment://")


@pytest.mark.parametrize("args", [(), ("khongco", "100"), ("daily",)])
def test_mg_without_game_shows_list(env, args):
    ch, table, mini, pc = env
    run(pc.mg_list.callback(pc, Ctx(ch, User(1, "An")), *args))
    assert "Mini game" in ch.sent[-1].kw["embed"].title and table.stats.coins(1) == 1000


def test_mg_quay_missing_bet_shows_usage(env):
    ch, table, mini, pc = env
    run(pc.mg_list.callback(pc, Ctx(ch, User(1, "An")), "quay"))
    assert "Dùng:" in ch.sent[-1].kw["content"]


# ---------------------------------------------------------------- mini game mới
def test_baucua_rules():
    assert mg.baucua_mult("cua", ["cua", "ga", "nai"]) == 2
    assert mg.baucua_mult("cua", ["cua", "cua", "cua"]) == 10
    assert mg.baucua_mult("tom", ["cua", "ga", "nai"]) == 0
    assert all(f in mg.BAUCUA for f in mg.baucua_roll(random.Random(1)))


def test_slot_rules_and_return():
    assert mg.slot_mult(["dealer"] * 3) == 100
    assert mg.slot_mult(["skull"] * 3) == 0
    assert mg.slot_mult(["coin", "coin", "dice"]) == mg.SLOT_PAIR
    assert mg.slot_mult(["skull", "skull", "dice"]) == 0
    rng, n, tot = random.Random(4), 60000, 0.0
    for _ in range(n):
        tot += mg.slot_mult(mg.slot_spin(rng))
    assert abs(tot / n - mg.slot_ev()) < 0.06


def test_race_winner_finishes_first():
    for s in range(30):
        w, paths = mg.race(random.Random(s))
        finals = [p[-1] for p in paths]
        assert finals[w] == max(finals) == pytest.approx(1.0) and all(0 <= x <= 1 + 1e-9 for p in paths for x in p)


def test_xidach_hands_and_return():
    assert mg.hand_total([1, 13]) == 21 and mg.hand_kind([1, 13]) == "xidach"
    assert mg.hand_kind([1, 1]) == "xiban" and mg.hand_total([1, 1]) == 12
    assert mg.hand_total([1, 9, 5]) == 15 and mg.hand_kind([10, 10, 5]) == "quac"
    assert mg.hand_kind([2, 3, 2, 4, 3]) == "ngulinh"
    g = mg.XiDach(100, random.Random(0))
    g.player, g.dealer, g.over = [10, 9], [10, 7], False
    g.stand()
    assert g.over and g.mult == 2 and g.paid == 200
    g = mg.XiDach(100, random.Random(0))
    g.player, g.dealer, g.over = [10, 6], [10, 10], False
    g.shoe.append(10)
    g.hit()
    assert g.over and g.mult == 0 and "Quắc" in g.result
    rng, tot, n = random.Random(7), 0, 40000
    for _ in range(n):
        h = mg.XiDach(100, rng)
        while h.can_hit and h.total < 17:
            h.hit()
        h.stand()
        tot += h.paid
    assert 0.92 < tot / n / 100 < 1.0


@pytest.mark.parametrize("cmd,args", [("baucua", ("cua", "100")), ("duangua", ("3", "100")), ("noxhu", ("100",))])
def test_new_instant_games_settle_coins(env, cmd, args):
    ch, table, mini, pc = env
    for _ in range(3):
        before = table.stats.coins(1)
        run(getattr(pc, cmd).callback(pc, Ctx(ch, User(1, "An")), *args))
        assert table.stats.coins(1) - before >= -100
        assert ch.sent[-1].kw["embed"].image.url.startswith("attachment://")
    st = table.stats.get(1)
    assert st["mg_played"] == 3 and st["coins"] - 1000 == st["mg_profit"]
    assert 1 not in mini.playing


@pytest.mark.parametrize("args,needle", [(("bc", "rong", "100"), "Dùng:"), (("dn", "9", "100"), "Dùng:"),
                                         (("nohu",), "Dùng:")])
def test_new_games_usage(env, args, needle):
    ch, table, mini, pc = env
    run(pc.mg_list.callback(pc, Ctx(ch, User(1, "An")), *args))
    assert needle in ch.sent[-1].kw["content"] and table.stats.coins(1) == 1000


class Msg:
    def __init__(self):
        self.edits = []

    async def edit(self, **kw):
        self.edits.append(kw)


class It2(It):
    def __init__(self, user):
        super().__init__(user)
        self.msg = Msg()

    async def original_response(self):
        return self.msg


def test_xidach_view_hit_and_stand_pays(env, monkeypatch):
    ch, table, mini, pc = env
    u = User(1, "An")

    async def flow():
        assert table.stats.spend(1, 100)
        g = mg.XiDach(100, random.Random(11))
        g.player, g.dealer, g.over = [2, 3], [10, 8], False
        v = mgmod.XiDachView(mini, u, g)
        mini.playing.add(1)
        it = It2(u)
        await v.hit_btn.callback(it)
        assert len(g.player) == 3 and not v.done or g.over
        if not g.over:
            await v.stand_btn.callback(It2(u))
        assert v.done and g.over and 1 not in mini.playing
        return g
    g = run_get(flow())
    assert table.stats.coins(1) == 900 + g.paid


def test_xidach_command_start(env):
    ch, table, mini, pc = env
    run(pc.xidach.callback(pc, Ctx(ch, User(1, "An")), "100"))
    assert table.stats.coins(1) <= 1000
    last = ch.sent[-1].kw
    assert "XÌ DÁCH" in last["embed"].title


def test_rps_and_dragon_tiger_and_guess_rules():
    rng = random.Random(3)
    for _ in range(50):
        d, m = mg.rps("keo", rng)
        assert m == {"keo": 1.0, "bao": mg.RPS_WIN, "bua": 0.0}[d]
    seen = set()
    for s in range(400):
        r, h, m = mg.dragon_tiger("rong", random.Random(s))
        seen.add(m)
        assert m == (mg.DT_TIE_REFUND if r == h else (mg.DT_WIN if r > h else 0))
    assert seen == {0.0, mg.DT_WIN, mg.DT_TIE_REFUND}
    r, h, m = mg.dragon_tiger("hoa", random.Random(0))
    assert m == (mg.DT_TIE if r == h else 0)


@pytest.mark.parametrize("cmd,args", [("keo", ("bua", "100")), ("ronghoa", ("rong", "100")), ("doanso", ("7", "100"))])
def test_newest_games_settle_coins(env, cmd, args):
    ch, table, mini, pc = env
    for _ in range(3):
        before = table.stats.coins(1)
        run(getattr(pc, cmd).callback(pc, Ctx(ch, User(1, "An")), *args))
        assert table.stats.coins(1) - before >= -100
        assert ch.sent[-1].kw["embed"].image.url.startswith("attachment://")
    st = table.stats.get(1)
    assert st["mg_played"] == 3 and st["coins"] - 1000 == st["mg_profit"]


@pytest.mark.parametrize("args", [("keo", "dao", "100"), ("rh", "xanh", "100"), ("so", "11", "100"), ("so", "7")])
def test_newest_games_usage(env, args):
    ch, table, mini, pc = env
    run(pc.mg_list.callback(pc, Ctx(ch, User(1, "An")), *args))
    assert "Dùng:" in ch.sent[-1].kw["content"] and table.stats.coins(1) == 1000
