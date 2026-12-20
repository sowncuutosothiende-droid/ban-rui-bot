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
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

if TYPE_CHECKING:
    from .cog import TableCog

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


def _choice(command: app_commands.Command, param: str, value: str) -> app_commands.Choice[str]:
    for p in command.parameters:
        if p.name == param:
            for c in p.choices:
                if c.value == value:
                    return c  # type: ignore[return-value]
    return app_commands.Choice(name=value, value=value)


class PrefixCog(commands.Cog, name="BànRủiPrefix"):
    def __init__(self, bot: commands.Bot, table: "TableCog", prefix: str) -> None:
        self.bot = bot
        self.table = table
        self.prefix = prefix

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
        e.add_field(name="📊 Khác", inline=False, value=(
            f"`{p}br tk [@người]` — thống kê · `{p}br top [xu]` — bảng xếp hạng\n"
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
        for o in opts:
            ol = o.lower()
            if ol in DIFF_ALIASES:
                diff = DIFF_ALIASES[ol]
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
                await ctx.reply(f"Không hiểu tuỳ chọn `{o}`. Dùng số máu (2–6), `on`/`off` cho âm thanh, `de`/`thuong`/`acmong` cho độ khó.", mention_author=False)
                return
        cmd = self.table.br.get_command("create")
        await self._run(ctx, "create", _choice(cmd, "che_do", mode), hp, sound,  # type: ignore[arg-type]
                        _choice(cmd, "do_kho", diff) if diff else None)  # type: ignore[arg-type]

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

    @br.command(name="mua", aliases=["buy"])
    async def buy(self, ctx: commands.Context, *ten: str) -> None:
        if not ten:
            await self._run(ctx, "shop", None)
            return
        await self._run(ctx, "shop", " ".join(ten))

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
