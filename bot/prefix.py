"""Lệnh dùng tiền tố (mặc định `t` -> `tbr ...`) chạy chung logic với lệnh gạch chéo /br.

Ví dụ:  tbr create pvp 4      tbr tao solo      tbr vao      tbr batdau
        tbr do                tbr st            tbr ff       tbr tk @ai_do
        tbr backupdb list     tbr luat

Tin nhắn thường không có kiểu "chỉ mình bạn thấy" như lệnh gạch chéo, nên:
- câu trả lời riêng tư dạng chữ ngắn -> trả lời rồi tự xoá sau 20 giây;
- câu trả lời riêng tư có embed/nút/file (kho đồ, trạng thái...) -> hiện nút
  "👁 Xem (chỉ mình bạn)", chỉ người gõ lệnh bấm được, khi bấm mới gửi nội dung riêng.
"""
from __future__ import annotations

import io
import logging
import re
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from game import quests
from game.minigames import MAX_BET
from game.giveaway import parse_minutes as gw_minutes

if TYPE_CHECKING:
    from .cog import TableCog
    from .minigames import MiniCog
    from .quests import QuestCog
    from .giveaway import GiveawayCog
    from .trade import TradeCog

log = logging.getLogger("banrui.prefix")

MODE_ALIASES = {
    "pvp": "pvp", "1v1": "pvp", "doi": "pvp",
    "multi": "multi", "nhieu": "multi", "nhom": "multi",
    "solo": "solo", "ai": "solo", "nhacai": "solo", "dealer": "solo",
    "tournament": "tournament", "tour": "tournament", "giai": "tournament", "giaidau": "tournament",
}
BACKUP_ALIASES = {
    "backup": "backup", "luu": "backup", "saoluu": "backup", "now": "backup",
    "list": "list", "ds": "list", "danhsach": "list",
    "restore": "restore", "khoiphuc": "restore",
}
DIFF_ALIASES = {
    "de": "de", "dễ": "de", "easy": "de",
    "thuong": "thuong", "thường": "thuong", "normal": "thuong",
    "acmong": "acmong", "ácmộng": "acmong", "kho": "acmong", "khó": "acmong", "hard": "acmong", "nightmare": "acmong",
}
TRACK_ALIASES = {"theme": "theme", "chude": "theme", "nen": "theme", "tension": "tension", "cang": "tension",
                 "victory": "victory", "thang": "victory", "defeat": "defeat", "thua": "defeat"}
COLOR_ALIASES = {"do": "red", "đỏ": "red", "red": "red", "d": "red",
                 "den": "black", "đen": "black", "black": "black", "b": "black"}
TX_ALIASES = {"tai": "tai", "tài": "tai", "t": "tai", "xiu": "xiu", "xỉu": "xiu", "x": "xiu",
              "bao": "bao", "bão": "bao", "triple": "bao"}
WEAPON_ALIASES = {
    "sung": "sung6", "súng": "sung6", "gun": "sung6", "sung6": "sung6", "súng6": "sung6", "6vien": "sung6",
    "oquay": "sung6", "revolver": "sung6", "sung5": "sung5", "súng5": "sung5", "gun5": "sung5", "5vien": "sung5",
    "bai": "bai", "bài": "bai", "card": "bai",
    "ly": "ly", "lydoc": "ly", "lyđộc": "ly", "ruou": "ly", "rượu": "ly", "doc": "ly", "độc": "ly",
    "bom": "bom", "gobom": "bom", "day": "bom", "dây": "bom", "bomb": "bom",
    "bong": "bong", "bóng": "bong", "bongbay": "bong", "balloon": "bong",
    "banh": "banh", "bánh": "banh", "mayrui": "banh", "cookie": "banh",
    "hop": "hop", "hộp": "hop", "ruong": "hop", "rương": "hop", "ruongquy": "hop", "quy": "hop", "quỷ": "hop",
}
ON_WORDS = {"on", "bat", "co", "yes", "true", "1", "amthanh", "sound"}
OFF_WORDS = {"off", "tat", "khong", "no", "false", "0"}


class PrivateGate(discord.ui.View):
    """Nút mở nội dung riêng tư cho đúng người đã gõ lệnh."""

    def __init__(self, owner_id: int, payload: dict[str, Any], files: list[tuple[bytes, str]]) -> None:
        super().__init__(timeout=180)
        self.owner_id = owner_id
        self.payload = payload
        self.files = files
        self.message: discord.Message | None = None

    @discord.ui.button(label="Xem (chỉ mình bạn)", emoji="👁", style=discord.ButtonStyle.primary)
    async def reveal(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        if it.user.id != self.owner_id:
            await it.response.send_message("Nút này không dành cho bạn — tự gõ lệnh để xem của mình nhé.", ephemeral=True)
            return
        kw = {k: v for k, v in self.payload.items() if v is not None}
        if self.files:
            kw["files"] = [discord.File(io.BytesIO(data), filename=name) for data, name in self.files]
        await it.response.send_message(ephemeral=True, **kw)

    async def on_timeout(self) -> None:
        if self.message:
            try:
                await self.message.delete()
            except discord.HTTPException:
                pass


class _Response:
    def __init__(self, it: "PrefixInteraction") -> None:
        self._it = it
        self._done = False

    def is_done(self) -> bool:
        return self._done

    async def send_message(self, content: str | None = None, **kw: Any) -> None:
        self._done = True
        await self._it._send(content, **kw)

    async def defer(self, **_: Any) -> None:
        self._done = True
        try:
            await self._it.channel.typing()
        except discord.HTTPException:
            pass


class _Followup:
    def __init__(self, it: "PrefixInteraction") -> None:
        self._it = it

    async def send(self, content: str | None = None, **kw: Any) -> discord.Message | None:
        return await self._it._send(content, **kw)


class PrefixInteraction:
    """Giả lập đủ phần `discord.Interaction` mà các lệnh /br dùng, chạy trên một tin nhắn thường."""

    def __init__(self, ctx: commands.Context) -> None:
        self.ctx = ctx
        self.user = ctx.author
        self.channel = ctx.channel
        self.channel_id = ctx.channel.id
        self.guild = ctx.guild
        self.guild_id = ctx.guild.id if ctx.guild else None
        self.response = _Response(self)
        self.followup = _Followup(self)
        self._last: discord.Message | None = None

    async def original_response(self) -> discord.Message:
        assert self._last is not None
        return self._last

    async def _send(self, content: str | None = None, *, embed: discord.Embed | None = None,
                    view: discord.ui.View | None = None, file: discord.File | None = None,
                    files: list[discord.File] | None = None, ephemeral: bool = False, **_: Any) -> discord.Message | None:
        all_files = list(files or []) + ([file] if file else [])
        ctx = self.ctx
        if ephemeral and (embed or view or all_files):
            raw = []
            for f in all_files:
                f.fp.seek(0)
                raw.append((f.fp.read(), f.filename))
            gate = PrivateGate(self.user.id, {"content": content, "embed": embed, "view": view}, raw)
            msg = await ctx.reply(f"{self.user.mention} kết quả riêng tư của bạn đã sẵn sàng.",
                                  view=gate, mention_author=False)
            gate.message = msg
        elif ephemeral:
            msg = await ctx.reply(content or "…", delete_after=20, mention_author=False)
        else:
            kw: dict[str, Any] = {"content": content, "mention_author": False}
            if embed is not None:
                kw["embed"] = embed
            if view is not None:
                kw["view"] = view
            if all_files:
                kw["files"] = all_files
            msg = await ctx.reply(**kw)
        self._last = msg
        return msg


RPS_ALIASES = {"keo": "keo", "kéo": "keo", "k": "keo", "scissors": "keo", "bua": "bua", "búa": "bua", "b": "bua",
               "da": "bua", "đá": "bua", "rock": "bua", "bao": "bao", "giay": "bao", "giấy": "bao", "paper": "bao"}
DT_ALIASES = {"rong": "rong", "rồng": "rong", "r": "rong", "dragon": "rong", "ho": "ho", "hổ": "ho", "h": "ho",
              "tiger": "ho", "hoa": "hoa", "hoà": "hoa", "hòa": "hoa", "tie": "hoa"}
BAUCUA_ALIASES = {"bau": "bau", "bầu": "bau", "cua": "cua", "tom": "tom", "tôm": "tom", "ca": "ca", "cá": "ca",
                  "ga": "ga", "gà": "ga", "nai": "nai", "huou": "nai", "hươu": "nai"}


def _parse_amount(tok: str) -> int | None:
    m = re.fullmatch(r"(\d+)(k?)(?:xu)?", tok.lower())
    return int(m.group(1)) * (1000 if m.group(2) else 1) if m else None


def _choice(command: app_commands.Command, param: str, value: str) -> app_commands.Choice[str]:
    for p in command.parameters:
        if p.name == param:
            for c in p.choices:
                if c.value == value:
                    return c  # type: ignore[return-value]
    return app_commands.Choice(name=value, value=value)


class PrefixCog(commands.Cog, name="BànRủiPrefix"):
    def __init__(self, bot: commands.Bot, table: "TableCog", prefix: str, mini: "MiniCog | None" = None,
                 quest: "QuestCog | None" = None, gw: "GiveawayCog | None" = None,
                 trade: "TradeCog | None" = None) -> None:
        self.bot = bot
        self.table = table
        self.prefix = prefix
        self.mini = mini
        self.quest = quest
        self.gw = gw
        self.trade = trade

    async def _run_mini(self, ctx: commands.Context, name: str, *args: Any) -> None:
        if self.mini is None:
            await ctx.reply("Mini game chưa được bật.", mention_author=False)
            return
        cmd = self.mini.mg.get_command(name)
        assert isinstance(cmd, app_commands.Command)
        await cmd.callback(self.mini, PrefixInteraction(ctx), *args)  # type: ignore[arg-type]

    async def _run(self, ctx: commands.Context, name: str, *args: Any) -> None:
        cmd = self.table.br.get_command(name)
        assert isinstance(cmd, app_commands.Command)
        await cmd.callback(self.table, PrefixInteraction(ctx), *args)  # type: ignore[arg-type]

    def usage(self) -> str:
        p = self.prefix
        return (
            f"**Lệnh prefix `{p}br`** (gõ được cả `/br` như cũ)\n"
            f"`{p}br create <pvp|multi|solo|giai> [máu 2-6] [on] [de|thuong|acmong]` · bí danh: `tao`\n"
            f"`{p}br join` (`vao`) · `{p}br leave` (`roi`) · `{p}br start` (`batdau`)\n"
            f"`{p}br inventory` (`do`, `inv`) · `{p}br status` (`st`) · `{p}br surrender` (`dauhang`, `ff`)\n"
            f"`{p}br stats [@người]` (`tk`) · `{p}br top [xu]` · `{p}br help` (`luat`) · `{p}br backupdb <backup|list|restore> [id]`\n"
            f"`{p}br daily` · `{p}br xu` · `{p}br danhhieu [mã]` · `{p}br shop` · `{p}br mua <mã>` · `{p}br nhac [bài]`\n"
            f"Hướng dẫn đầy đủ: `{p}help`\n"
            f"Ví dụ: `{p}br tao solo` · `{p}br create pvp 5` · `{p}br tao giai 3 on`"
        )

    def help_embed(self) -> tuple[discord.Embed, discord.File]:
        p = self.prefix
        E = self.table.emojis
        e = discord.Embed(
            title="🩸 BÀN RỦI — Hướng dẫn",
            color=0x9B0E16,
            description=(
                f"Xấp bài úp gồm {E('br_red')} **ĐỎ** (mất 1 ❤) và {E('br_black')} **ĐEN** (lá trống). "
                "Tới lượt, lật lá trên cùng về **mình** hoặc **đối thủ**. "
                "Lật về mình mà ra ĐEN thì **được đi tiếp**. Người còn ❤ cuối cùng thắng.\n"
                f"Gõ `{p}br luat` để xem luật đầy đủ. Mọi lệnh đều gõ được bằng `/br` như nhau."
            ),
        )
        e.add_field(name="🪑 Vào bàn", inline=False, value=(
            f"`{p}br tao pvp [máu]` — đấu 1-1\n"
            f"`{p}br tao multi [máu]` — 2–4 người\n"
            f"`{p}br tao solo [máu] [de|thuong|acmong]` — đấu Nhà Cái\n"
            f"Thêm `sung` / `sung5` để chơi bằng 🔫 **ổ quay 6/5 viên** thay xấp bài, "
            f"hoặc `ly` 🍷 **ly độc** · `bom` 💣 **gỡ bom** · `ruong` 📦 **rương quỷ** · `bong` 🎈 **bóng bay** · "
            f"`banh` 🥠 **bánh may rủi**\n"
            f"`{p}br tao giai [máu]` — giải đấu 2–8 người\n"
            f"Thêm `on` để bot vào voice phát âm thanh · máu 2–6\n"
            f"`{p}br vao` · `{p}br roi` · `{p}br batdau` (chủ phòng)"))
        e.add_field(name="🎴 Trong ván", inline=False, value=(
            "Bấm nút **Lật cho mình** / **Lật cho đối thủ** / **Vật phẩm** dưới bàn chơi\n"
            f"`{p}br do` — kho đồ (chỉ mình bạn thấy)\n"
            f"`{p}br st` — trạng thái bàn\n"
            f"`{p}br ff` — đầu hàng"))
        e.add_field(name="🪙 Phần thưởng", inline=False, value=(
            f"Thắng ván được **xu**, mở khoá **danh hiệu** (hiện trên bàn chơi)\n"
            f"`{p}br daily` — điểm danh nhận xu · `{p}br xu` — xem ví\n"
            f"`{p}br danhhieu [mã]` — xem/đeo danh hiệu\n"
            f"`{p}br shop` · `{p}br mua <mã>` — cửa hàng danh hiệu\n"
            f"`{p}br nhac [chude|cang|thang|thua]` — nghe nhạc nền"))
        e.add_field(name="💸 Chuyển xu", inline=False, value=(
            f"`{p}br chuyen @người 500 [lời nhắn]` (`ck`) — từ 1000 xu phải bấm xác nhận · `{p}br lichsu` — lịch sử"))
        e.add_field(name="🎉 Giveaway xu", inline=False, value=(
            f"`{p}br gw 1000 3 30p Lời nhắn` — tặng 1000 xu cho 3 người, quay sau 30 phút\n"
            f"`{p}br gw ds` · `{p}br gw end <số>` · `{p}br gw huy <số>` · admin: `{p}br gw admin 5000 5 1d`"))
        e.add_field(name="📜 Nhiệm vụ (cày xu)", inline=False, value=(
            f"`{p}br nv` — bảng nhiệm vụ ngày/tuần/server · `{p}br nv nhan` — nhận thưởng\n"
            f"Admin: `{p}br nv tao thang 10 500 7 Tên` · `{p}br nv xoa <số>` · `{p}br nv sukien`"))
        e.add_field(name="🎰 Mini game (cược xu)", inline=False, value=(
            f"`{p}br lat do 100` Đỏ/Đen · `{p}br tx tai 100` Tài Xỉu · `{p}br ct 100` Cao Thấp\n"
            f"`{p}br dm 100 3` Bãi Bài Đỏ · `{p}br quay 100` Vòng quay · `{p}br ruong 100` Rương\n"
            f"`{p}br bc cua 100` Bầu Cua · `{p}br xd 100` Xì Dách · `{p}br dn 3 100` Đua ngựa · `{p}br nohu 100` Nổ hũ\n"
            f"`{p}br keo bua 100` Oẳn tù tì · `{p}br rh rong 100` Rồng Hổ · `{p}br so 7 100` Đoán số\n"
            f"`{p}br td @người 100` Thách đấu · `{p}br mg` xem tất cả\n"
            f"Cược trong ván: `{p}br tao pvp 4 200xu` — người thắng ăn cả hũ"))
        e.add_field(name="📊 Khác", inline=False, value=(
            f"`{p}br tk [@người]` — thống kê · `{p}br top [xu]` — bảng xếp hạng\n"
            f"`{p}br nhacai` — hồ sơ Nhà Cái (đã huấn luyện bao nhiêu, nhớ gì về bạn)\n"
            f"`{p}br backup <luu|ds|khoiphuc>` — sao lưu dữ liệu (admin)\n"
            f"`{p}help` — bảng này"))
        for name_, part in self.table.item_fields():
            e.add_field(name=name_, inline=False, value=part)
        e.set_thumbnail(url="attachment://dealer.png")
        e.set_footer(text="Bí danh: tao=create · vao=join · roi=leave · batdau=start · do=inventory · st=status · ff=surrender · tk=stats · dd=daily · dh=danhhieu · bxh=top")
        return e, self.table.emoji_file("br_dealer", "dealer.png")

    async def send_help(self, ctx: commands.Context) -> None:
        e, f = self.help_embed()
        await ctx.reply(embed=e, file=f, mention_author=False)

    @commands.command(name="help", aliases=["huongdan", "hd"])
    async def help_top(self, ctx: commands.Context) -> None:
        """thelp — bảng hướng dẫn."""
        await self.send_help(ctx)

    @commands.group(name="br", invoke_without_command=True, case_insensitive=True)
    async def br(self, ctx: commands.Context) -> None:
        await self.send_help(ctx)

    @br.command(name="create", aliases=["tao", "tạo", "new"])
    async def create(self, ctx: commands.Context, che_do: str = "", *opts: str) -> None:
        mode = MODE_ALIASES.get(che_do.lower())
        if not mode:
            await ctx.reply(f"Chọn chế độ: `pvp`, `multi`, `solo` hoặc `giai`.\n{self.usage()}", mention_author=False)
            return
        hp: int | None = None
        sound = False
        diff: str | None = None
        bet = 0
        weapon: str | None = None
        for o in opts:
            ol = o.lower()
            if ol in WEAPON_ALIASES:
                weapon = WEAPON_ALIASES[ol]
                continue
            m = re.fullmatch(r"(?:cuoc=?|cược=?|xu=?)?(\d+)(k?)(?:xu)?", ol)
            if m and (ol.startswith(("cuoc", "cược", "xu")) or ol.endswith(("xu", "k"))):
                bet = int(m.group(1)) * (1000 if m.group(2) else 1)
            elif ol in DIFF_ALIASES:
                diff = DIFF_ALIASES[ol]
            elif ol.isdigit() and int(ol) >= 10:  # số lớn = xu cược (tbr tao pvp 4 200)
                bet = int(ol)
            elif ol.isdigit():
                hp = int(ol)
                if not 2 <= hp <= 6:
                    await ctx.reply("Sinh lực phải từ 2 đến 6.", mention_author=False)
                    return
            elif ol in ON_WORDS:
                sound = True
            elif ol in OFF_WORDS:
                sound = False
            else:
                await ctx.reply(f"Không hiểu tuỳ chọn `{o}`. Dùng số máu (2–6), `on`/`off` cho âm thanh, `de`/`thuong`/`acmong` cho độ khó, `100xu` để cược, kiểu bàn `sung`/`sung5`/`ly`/`bom`/`ruong`/`bong`/`banh`.", mention_author=False)
                return
        cmd = self.table.br.get_command("create")
        if bet > MAX_BET:
            await ctx.reply(f"Cược tối đa {MAX_BET} xu.", mention_author=False)
            return
        await self._run(ctx, "create", _choice(cmd, "che_do", mode), hp, sound,  # type: ignore[arg-type]
                        _choice(cmd, "do_kho", diff) if diff else None, bet,  # type: ignore[arg-type]
                        _choice(cmd, "ban", weapon) if weapon else None)

    @br.command(name="join", aliases=["vao", "vào"])
    async def join(self, ctx: commands.Context) -> None:
        await self._run(ctx, "join")

    @br.command(name="leave", aliases=["roi", "rời"])
    async def leave(self, ctx: commands.Context) -> None:
        await self._run(ctx, "leave")

    @br.command(name="start", aliases=["batdau", "bắtđầu", "go"])
    async def start(self, ctx: commands.Context) -> None:
        await self._run(ctx, "start")

    @br.command(name="inventory", aliases=["inv", "do", "đồ", "kho"])
    async def inventory(self, ctx: commands.Context) -> None:
        await self._run(ctx, "inventory")

    @br.command(name="status", aliases=["st", "trangthai"])
    async def status(self, ctx: commands.Context) -> None:
        await self._run(ctx, "status")

    @br.command(name="surrender", aliases=["dauhang", "đầuhàng", "ff"])
    async def surrender(self, ctx: commands.Context) -> None:
        await self._run(ctx, "surrender")

    @br.command(name="stats", aliases=["tk", "thongke"])
    async def stats(self, ctx: commands.Context, nguoi_choi: discord.User | None = None) -> None:
        await self._run(ctx, "stats", nguoi_choi)

    @br.command(name="daily", aliases=["diemdanh", "dd", "nhanxu"])
    async def daily(self, ctx: commands.Context) -> None:
        await self._run(ctx, "daily")

    @br.command(name="danhhieu", aliases=["title", "titles", "dh"])
    async def titles(self, ctx: commands.Context, *ten: str) -> None:
        args = [a for a in ten if a.lower() not in ("deo", "đeo", "equip")]
        await self._run(ctx, "danhhieu", " ".join(args) or None)

    @br.command(name="shop", aliases=["cuahang", "ch"])
    async def shop(self, ctx: commands.Context, *ten: str) -> None:
        args = [a for a in ten if a.lower() not in ("mua", "buy")]
        await self._run(ctx, "shop", " ".join(args) or None)

    @br.command(name="nv", aliases=["nhiemvu", "nhiệmvụ", "quest", "q"])
    async def nv(self, ctx: commands.Context, hanh_dong: str = "", *args: str) -> None:
        if self.quest is None:
            await ctx.reply("Nhiệm vụ chưa được bật.", mention_author=False)
            return
        qc, it, act = self.quest, PrefixInteraction(ctx), hanh_dong.lower()
        if act in ("", "xem", "ds", "list"):
            await qc.view.callback(qc, it)  # type: ignore[arg-type]
        elif act in ("nhan", "nhận", "claim"):
            await qc.claim.callback(qc, it)  # type: ignore[arg-type]
        elif act in ("server", "sv"):
            await qc.list_server.callback(qc, it)  # type: ignore[arg-type]
        elif act in ("sukien", "sựkiện", "events"):
            await qc.events.callback(qc, it)  # type: ignore[arg-type]
        elif act in ("xoa", "xoá", "xóa", "del"):
            if not args or not args[0].lstrip("#").isdigit():
                await ctx.reply(f"Dùng: `{self.prefix}br nv xoa <số>`", mention_author=False)
                return
            await qc.delete.callback(qc, it, int(args[0].lstrip("#")))  # type: ignore[arg-type]
        elif act in ("tao", "tạo", "new"):
            await self._nv_create(ctx, it, list(args))
        else:
            await ctx.reply(f"`{self.prefix}br nv` · `nv nhan` · `nv server` · `nv sukien` · "
                            f"`nv tao <việc> <số lần> <xu> [ngày] <tên>` · `nv xoa <số>`", mention_author=False)

    async def _nv_create(self, ctx: commands.Context, it: "PrefixInteraction", args: list[str]) -> None:
        usage = (f"Dùng: `{self.prefix}br nv tao <việc> <số lần> <xu> [ngày] <tên nhiệm vụ>`\n"
                 f"Ví dụ: `{self.prefix}br nv tao thang 10 500 7 Đêm Trăng Máu` · xem các việc: `{self.prefix}br nv sukien`")
        if len(args) < 4 or not args[1].isdigit() or not args[2].isdigit():
            await ctx.reply(usage, mention_author=False)
            return
        event = quests.resolve_event(args[0])
        if not event:
            await ctx.reply(f"Không có việc `{args[0]}`.\n{usage}", mention_author=False)
            return
        rest = args[3:]
        days = 7
        if len(rest) > 1 and rest[0].isdigit():
            days = int(rest[0])
            rest = rest[1:]
        title = " ".join(rest)
        qc = self.quest
        assert qc is not None
        cmd = qc.create
        await cmd.callback(qc, it, title, _choice(cmd, "su_kien", event), int(args[1]), int(args[2]), days)  # type: ignore[arg-type]

    @br.command(name="gw", aliases=["giveaway", "tang", "tặng"])
    async def giveaway(self, ctx: commands.Context, *args: str) -> None:
        gc = self.gw
        if gc is None:
            await ctx.reply("Giveaway chưa được bật.", mention_author=False)
            return
        it = PrefixInteraction(ctx)
        usage = (f"🎉 **Giveaway xu**\n`{self.prefix}br gw <xu> [số người] [thời gian] [lời nhắn]` — tặng xu của bạn\n"
                 f"Ví dụ: `{self.prefix}br gw 1000 3 30p Mừng server 100 người` (1000 xu, 3 người thắng, 30 phút)\n"
                 f"Admin tặng xu server: `{self.prefix}br gw admin 5000 5 1d`\n"
                 f"`{self.prefix}br gw ds` · `{self.prefix}br gw end <số>` (quay sớm) · `{self.prefix}br gw huy <số>` (huỷ, trả xu)")
        if not args:
            await ctx.reply(usage, mention_author=False)
            return
        act = args[0].lower()
        if act in ("ds", "list"):
            await gc.list_open.callback(gc, it)  # type: ignore[arg-type]
            return
        if act in ("end", "quay", "ketthuc") or act in ("huy", "huỷ", "hủy", "cancel"):
            num = args[1].lstrip("#") if len(args) > 1 else ""
            if not num.isdigit():
                await ctx.reply(usage, mention_author=False)
                return
            cmd = gc.end if act in ("end", "quay", "ketthuc") else gc.cancel_cmd
            await cmd.callback(gc, it, int(num))  # type: ignore[arg-type]
            return
        minted = act in ("admin", "server", "sv")
        rest = list(args[1:] if minted else args)
        amount = _parse_amount(rest.pop(0)) if rest else None
        if amount is None:
            await ctx.reply(usage, mention_author=False)
            return
        winners, minutes, note = 1, 10, []
        got_w = got_t = False
        for tok in rest:
            if not got_w and not got_t and tok.isdigit() and 1 <= int(tok) <= 10:
                winners, got_w = int(tok), True
            elif not got_t and not note and gw_minutes(tok) is not None:
                minutes, got_t = gw_minutes(tok), True  # type: ignore[assignment]
            else:
                note.append(tok)
        await gc.start(it, amount, winners, minutes, " ".join(note), minted)

    @br.command(name="chuyen", aliases=["chuyển", "ck", "give", "pay", "send"])
    async def chuyen(self, ctx: commands.Context, nguoi_nhan: discord.User | None = None, so_xu: str = "",
                     *loi_nhan: str) -> None:
        if self.trade is None:
            await ctx.reply("Chuyển xu chưa được bật.", mention_author=False)
            return
        amount = _parse_amount(so_xu) if so_xu else None
        if nguoi_nhan is None or amount is None:
            await ctx.reply(f"Dùng: `{self.prefix}br chuyen @người 500 [lời nhắn]` (được viết `2k` = 2000) · "
                            f"lịch sử: `{self.prefix}br lichsu`", mention_author=False)
            return
        await self.trade.send(PrefixInteraction(ctx), nguoi_nhan, amount, " ".join(loi_nhan))

    @br.command(name="lichsu", aliases=["lịchsử", "ls", "history"])
    async def lichsu(self, ctx: commands.Context) -> None:
        if self.trade is None:
            return
        await ctx.reply(embed=self.trade.history_embed(ctx.author), mention_author=False)

    @br.command(name="mua", aliases=["buy"])
    async def buy(self, ctx: commands.Context, *ten: str) -> None:
        if not ten:
            await self._run(ctx, "shop", None)
            return
        await self._run(ctx, "shop", " ".join(ten))

    @br.command(name="nhacai", aliases=["dealer", "nc", "nhàcái"])
    async def nhacai(self, ctx: commands.Context) -> None:
        await self._run(ctx, "nhacai")

    @br.command(name="nhac", aliases=["music", "nhạc"])
    async def nhac(self, ctx: commands.Context, bai: str = "") -> None:
        name = TRACK_ALIASES.get(bai.lower(), "theme")
        cmd = self.table.br.get_command("nhac")
        await self._run(ctx, "nhac", _choice(cmd, "bai", name))  # type: ignore[arg-type]

    @br.command(name="xu", aliases=["vi", "ví", "coins", "wallet"])
    async def wallet(self, ctx: commands.Context) -> None:
        C = self.table.emojis("br_coin")
        await ctx.reply(f"{C} Ví của {ctx.author.mention}: **{self.table.stats.coins(ctx.author.id)}** xu · "
                        f"`{self.prefix}br daily` để điểm danh, `{self.prefix}br shop` để tiêu xu.", mention_author=False)

    @br.command(name="top", aliases=["bxh", "giau"])
    async def top(self, ctx: commands.Context, kieu: str = "") -> None:
        cmd = self.table.br.get_command("stats")
        by = "coins" if kieu.lower() in ("xu", "coins", "giau", "tien") or ctx.invoked_with == "giau" else "wins"
        await self._run(ctx, "stats", None, _choice(cmd, "bang", by))  # type: ignore[arg-type]

    # ------------------------------------------------------------ mini game
    def _mini_choice(self, name: str, param: str, value: str) -> app_commands.Choice[str]:
        assert self.mini is not None
        return _choice(self.mini.mg.get_command(name), param, value)  # type: ignore[arg-type]

    MG_GAMES = ("doden", "taixiu", "quay", "ruong", "caothap", "domin", "thachdau", "baucua", "xidach", "duangua",
                "noxhu", "keo", "ronghoa", "doanso")

    @br.command(name="minigame", aliases=["mg", "minigames", "game"])
    async def mg_list(self, ctx: commands.Context, *args: str) -> None:
        """`tbr mg` hiện danh sách; `tbr mg quay 100` chạy thẳng game (giống `/mg quay`)."""
        if not self.mini:
            return
        cmd = self.br.get_command(args[0].lower()) if args else None
        if cmd is None or cmd.name not in self.MG_GAMES:
            await ctx.reply(embed=self.mini.list_embed("/mg ", f"{self.prefix}br "), mention_author=False)
            return
        rest = list(args[1:])
        call: list[Any] = []
        for name, param in cmd.clean_params.items():
            if param.kind is param.VAR_POSITIONAL:
                call.extend(rest)
                rest = []
                break
            if not rest:
                break
            tok = rest.pop(0)
            if name == "nguoi" or "User" in str(param.annotation) or "Member" in str(param.annotation):
                try:
                    tok = await commands.UserConverter().convert(ctx, tok)
                except commands.BadArgument:
                    await ctx.reply(f"Không tìm thấy người `{tok}`.", mention_author=False)
                    return
            call.append(tok)
        await cmd.callback(self, ctx, *call)  # type: ignore[misc]

    @br.command(name="doden", aliases=["lat", "redblack"])
    async def doden(self, ctx: commands.Context, mau: str = "", xu: str = "") -> None:
        color = COLOR_ALIASES.get(mau.lower())
        if not color or not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br lat <do|den> <xu>` — ví dụ `{self.prefix}br lat do 100`", mention_author=False)
            return
        await self._run_mini(ctx, "doden", self._mini_choice("doden", "mau", color), xu)

    @br.command(name="taixiu", aliases=["tx"])
    async def taixiu(self, ctx: commands.Context, cua: str = "", xu: str = "") -> None:
        side = TX_ALIASES.get(cua.lower())
        if not side or not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br tx <tai|xiu|bao> <xu>` — ví dụ `{self.prefix}br tx tai 100`", mention_author=False)
            return
        await self._run_mini(ctx, "taixiu", self._mini_choice("taixiu", "cua", side), xu)

    @br.command(name="baucua", aliases=["bc", "bầucua", "baucuacaccop"])
    async def baucua(self, ctx: commands.Context, con: str = "", xu: str = "") -> None:
        key = BAUCUA_ALIASES.get(con.lower())
        if not key or not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br bc <bau|cua|tom|ca|ga|nai> <xu>` — ví dụ `{self.prefix}br bc cua 100`",
                            mention_author=False)
            return
        await self._run_mini(ctx, "baucua", self._mini_choice("baucua", "con", key), xu)

    @br.command(name="xidach", aliases=["xd", "xìdách", "blackjack", "bj", "21"])
    async def xidach(self, ctx: commands.Context, xu: str = "") -> None:
        if not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br xd <xu>`", mention_author=False)
            return
        await self._run_mini(ctx, "xidach", xu)

    @br.command(name="duangua", aliases=["dn", "ngua", "ngựa", "race"])
    async def duangua(self, ctx: commands.Context, ngua: str = "", xu: str = "") -> None:
        if not ngua.isdigit() or not 1 <= int(ngua) <= 5 or not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br dn <1-5> <xu>` — ví dụ `{self.prefix}br dn 3 100`", mention_author=False)
            return
        await self._run_mini(ctx, "duangua", int(ngua), xu)

    @br.command(name="noxhu", aliases=["nohu", "nổhũ", "slot", "xeng", "xèng"])
    async def noxhu(self, ctx: commands.Context, xu: str = "") -> None:
        if not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br nohu <xu>`", mention_author=False)
            return
        await self._run_mini(ctx, "noxhu", xu)

    @br.command(name="keo", aliases=["oantuti", "oẳntùtì", "ott", "rps", "keobuabao"])
    async def keo(self, ctx: commands.Context, ra: str = "", xu: str = "") -> None:
        key = RPS_ALIASES.get(ra.lower())
        if not key or not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br keo <keo|bua|bao> <xu>` — ví dụ `{self.prefix}br keo bua 100`",
                            mention_author=False)
            return
        await self._run_mini(ctx, "keo", self._mini_choice("keo", "ra", key), xu)

    @br.command(name="ronghoa", aliases=["rh", "ronghổ", "rồnghổ", "dragon", "rongho"])
    async def ronghoa(self, ctx: commands.Context, cua: str = "", xu: str = "") -> None:
        key = DT_ALIASES.get(cua.lower())
        if not key or not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br rh <rong|ho|hoa> <xu>` — ví dụ `{self.prefix}br rh rong 100`",
                            mention_author=False)
            return
        await self._run_mini(ctx, "ronghoa", self._mini_choice("ronghoa", "cua", key), xu)

    @br.command(name="doanso", aliases=["ds10", "so", "số", "guess", "doan"])
    async def doanso(self, ctx: commands.Context, so: str = "", xu: str = "") -> None:
        if not so.isdigit() or not 1 <= int(so) <= 10 or not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br so <1-10> <xu>` — ví dụ `{self.prefix}br so 7 100`", mention_author=False)
            return
        await self._run_mini(ctx, "doanso", int(so), xu)

    @br.command(name="quay", aliases=["spin", "vongquay"])
    async def quay(self, ctx: commands.Context, xu: str = "") -> None:
        if not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br quay <xu>`", mention_author=False)
            return
        await self._run_mini(ctx, "quay", xu)

    @br.command(name="ruong", aliases=["chest", "rương"])
    async def ruong(self, ctx: commands.Context, xu: str = "") -> None:
        if not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br ruong <xu>`", mention_author=False)
            return
        await self._run_mini(ctx, "ruong", xu)

    @br.command(name="caothap", aliases=["ct", "hilo"])
    async def caothap(self, ctx: commands.Context, xu: str = "") -> None:
        if not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br ct <xu>`", mention_author=False)
            return
        await self._run_mini(ctx, "caothap", xu)

    @br.command(name="domin", aliases=["dm", "mines", "baibai"])
    async def domin(self, ctx: commands.Context, xu: str = "", la_do: int = 3) -> None:
        if not xu or not 1 <= la_do <= 10:
            await ctx.reply(f"Dùng: `{self.prefix}br dm <xu> [số lá đỏ 1-10]` — ví dụ `{self.prefix}br dm 100 3`", mention_author=False)
            return
        await self._run_mini(ctx, "domin", xu, la_do)

    @br.command(name="thachdau", aliases=["td", "duel"])
    async def thachdau(self, ctx: commands.Context, doi_thu: discord.User | None = None, xu: str = "") -> None:
        if doi_thu is None or not xu:
            await ctx.reply(f"Dùng: `{self.prefix}br td @người <xu>`", mention_author=False)
            return
        await self._run_mini(ctx, "thachdau", doi_thu, xu)

    @br.command(name="help", aliases=["luat", "luật", "rules"])
    async def help(self, ctx: commands.Context) -> None:
        await self._run(ctx, "help")

    @br.command(name="backupdb", aliases=["backup"])
    async def backupdb(self, ctx: commands.Context, hanh_dong: str = "", ma_tin_nhan: str | None = None) -> None:
        action = BACKUP_ALIASES.get(hanh_dong.lower())
        if not action:
            await ctx.reply(f"Dùng: `{self.prefix}br backupdb <backup|list|restore> [id tin nhắn]`", mention_author=False)
            return
        cmd = self.table.br.get_command("backupdb")
        await self._run(ctx, "backupdb", _choice(cmd, "hanh_dong", action), ma_tin_nhan)  # type: ignore[arg-type]

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, (commands.UserNotFound, commands.BadArgument)):
            await ctx.reply("Không tìm thấy người đó. Hãy @nhắc tên hoặc dán ID.", mention_author=False)
            return
        log.exception("Lệnh prefix lỗi", exc_info=error)
        await ctx.reply("Có lỗi khi chạy lệnh. Thử lại hoặc dùng `/br`.", mention_author=False)
