"""Lệnh tiền tố tbr ... chạy qua logic của /br (Discord giả lập)."""
import asyncio
import itertools

import pytest

from bot.cog import TableCog
from bot.emojis import EmojiBank
from bot.prefix import PrefixCog, PrefixInteraction, PrivateGate
from storage.stats import StatsDB

ids = itertools.count(500)


class Msg:
    def __init__(self, ch, kw):
        self.id = next(ids)
        self.channel = ch
        self.kw = kw

    async def edit(self, **kw):
        self.kw.update(kw)
        return self

    async def delete(self):
        pass


class Channel:
    id = 77

    def __init__(self):
        self.sent = []

    async def typing(self):
        pass

    async def fetch_message(self, mid):
        return next(m for m in self.sent if m.id == mid)

    async def send(self, content=None, **kw):
        m = Msg(self, {"content": content, **kw})
        self.sent.append(m)
        return m


class User:
    def __init__(self, uid, name):
        self.id = uid
        self.display_name = self.name = name
        self.mention = f"<@{uid}>"
        self.voice = None


class Ctx:
    def __init__(self, ch, author):
        self.channel = ch
        self.author = author
        self.guild = None

    async def reply(self, content=None, **kw):
        kw.pop("mention_author", None)
        return await self.channel.send(content, **kw)


class Bot:
    def __init__(self, ch):
        self.ch = ch

    def get_channel(self, _):
        return self.ch

    async def is_owner(self, user):
        return user.id == 1


@pytest.fixture
def env(tmp_path):
    ch = Channel()
    bot = Bot(ch)
    table = TableCog(bot, EmojiBank(), StatsDB(tmp_path / "s.db"))
    return ch, table, PrefixCog(bot, table, "t")


def run(coro):
    async def wrap():
        await coro
        for t in asyncio.all_tasks() - {asyncio.current_task()}:
            t.cancel()
    asyncio.run(wrap())


def test_thelp_and_bare_tbr_show_help(env):
    ch, table, pc = env
    for cb in (pc.help_top.callback, pc.br.callback):
        run(cb(pc, Ctx(ch, User(1, "A"))))
        e = ch.sent[-1].kw["embed"]
        text = e.description + "".join(f.value for f in e.fields)
        assert "tbr tao solo" in text and "thelp" in text and "Kính soi" in text
        assert ch.sent[-1].kw["file"].filename == "dealer.png"
        assert len(e) <= 6000 and all(len(f.value) <= 1024 for f in e.fields)
    assert pc.get_commands()  # thelp là lệnh cấp cao nhất
    assert {c.name for c in pc.get_commands()} == {"help", "br"}


def test_create_join_start_pvp(env):
    ch, table, pc = env
    a, b = User(1, "An"), User(2, "Bình")

    async def flow():
        await pc.create.callback(pc, Ctx(ch, a), "pvp", "5")
        lobby = table.lobbies[ch.id]
        assert lobby.mode == "pvp" and lobby.hp == 5 and not lobby.sound
        assert lobby.message is not None and "embed" in lobby.message.kw
        await pc.join.callback(pc, Ctx(ch, b))
        assert [u.id for u in lobby.players] == [1, 2]
        await pc.start.callback(pc, Ctx(ch, b))  # không phải chủ phòng
        assert ch.id in table.lobbies
        await pc.start.callback(pc, Ctx(ch, a))
        assert ch.id not in table.lobbies and ch.id in table.sessions
    run(flow())


@pytest.mark.parametrize("args,needle", [
    (("abc",), "Chọn chế độ"),
    ((), "Chọn chế độ"),
    (("pvp", "9"), "từ 2 đến 6"),
    (("giai", "xyz"), "Không hiểu tuỳ chọn"),
])
def test_bad_create_args(env, args, needle):
    ch, table, pc = env
    run(pc.create.callback(pc, Ctx(ch, User(1, "A")), *args))
    assert needle in ch.sent[-1].kw["content"] and ch.id not in table.lobbies


def test_aliases_and_sound_flag(env):
    ch, table, pc = env
    run(pc.create.callback(pc, Ctx(ch, User(1, "A")), "giai", "3", "on"))
    lobby = table.lobbies[ch.id]
    assert lobby.mode == "tournament" and lobby.hp == 3 and lobby.sound
    assert pc.br.get_command("tao") is pc.br.get_command("create")
    assert pc.br.get_command("ff") is pc.br.get_command("surrender")


def test_private_reply_goes_behind_button(env):
    ch, table, pc = env

    async def flow():
        it = PrefixInteraction(Ctx(ch, User(1, "A")))
        await it.followup.send("chỉ chữ", ephemeral=True)
        assert ch.sent[-1].kw.get("delete_after") == 20
        import discord
        await it.response.send_message(embed=discord.Embed(title="bí mật"), ephemeral=True,
                                       file=discord.File(__import__("io").BytesIO(b"png"), filename="board.png"))
        gate = ch.sent[-1].kw["view"]
        assert isinstance(gate, PrivateGate) and gate.owner_id == 1
        assert "bí mật" not in str(ch.sent[-1].kw)  # nội dung không lộ ra kênh
        assert gate.files == [(b"png", "board.png")]
    run(flow())


def test_help_and_inventory_without_game(env):
    ch, table, pc = env
    run(pc.help.callback(pc, Ctx(ch, User(1, "A"))))
    assert isinstance(ch.sent[-1].kw["view"], PrivateGate)
    run(pc.inventory.callback(pc, Ctx(ch, User(1, "A"))))
    assert "không ở trong ván" in ch.sent[-1].kw["content"]
