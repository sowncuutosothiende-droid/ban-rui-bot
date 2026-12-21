"""Chuyển xu giữa người chơi: /xu chuyen, tbr chuyen @người 500 [lời nhắn]."""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from game import quests

if TYPE_CHECKING:
    from .cog import TableCog

GOLD = 0xD4A017
MIN_TRANSFER = 1
DAILY_CAP = 20_000          # chống "nuôi acc phụ": mỗi người chuyển tối đa bấy nhiêu xu mỗi ngày
CONFIRM_FROM = 1000         # chuyển từ mức này trở lên phải bấm xác nhận


class ConfirmTransfer(discord.ui.View):
    def __init__(self, cog: "TradeCog", sender: discord.abc.User, target: discord.abc.User, amount: int, note: str) -> None:
        super().__init__(timeout=60)
        self.cog, self.sender, self.target, self.amount, self.note = cog, sender, target, amount, note
        self.done = False

    async def interaction_check(self, it: discord.Interaction) -> bool:
        if it.user.id != self.sender.id:
            await it.response.send_message("Chỉ người chuyển mới bấm được.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Xác nhận chuyển", emoji="✅", style=discord.ButtonStyle.success)
    async def ok(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        if self.done:
            return
        self.done = True
        self.stop()
        await it.response.edit_message(content=self.cog.execute(self.sender, self.target, self.amount, self.note,
                                                                 it.guild_id), view=None)

    @discord.ui.button(label="Huỷ", emoji="✖️", style=discord.ButtonStyle.secondary)
    async def no(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        self.done = True
        self.stop()
        await it.response.edit_message(content="Đã huỷ chuyển xu.", view=None)


class TradeCog(commands.Cog, name="BànRủiChuyểnXu"):
    xu = app_commands.Group(name="xu", description="Ví xu: chuyển xu cho người khác, xem lịch sử")

    def __init__(self, bot: commands.Bot, table: "TableCog") -> None:
        self.bot = bot
        self.table = table

    @property
    def stats(self):
        return self.table.stats

    def check(self, sender: discord.abc.User, target: discord.abc.User, amount: int) -> str | None:
        if target.id == sender.id:
            return "Không tự chuyển cho mình được."
        if getattr(target, "bot", False):
            return "Không chuyển xu cho bot được."
        if amount < MIN_TRANSFER:
            return "Số xu phải lớn hơn 0."
        wallet = self.stats.coins(sender.id)
        if amount > wallet:
            return f"Bạn chỉ có {wallet} xu."
        left = DAILY_CAP - self.stats.sent_today(sender.id, quests.today().isoformat())
        if amount > left:
            return f"Mỗi ngày chỉ chuyển tối đa {DAILY_CAP} xu — hôm nay bạn còn chuyển được {max(0, left)}."
        return None

    def execute(self, sender: discord.abc.User, target: discord.abc.User, amount: int, note: str,
                guild_id: int | None = None) -> str:
        err = self.stats.transfer(sender.id, sender.display_name, target.id, target.display_name, amount,
                                  note=note, day=quests.today().isoformat(), at=time.time(), daily_cap=DAILY_CAP)
        if err:
            return f"❌ {err}"
        C = self.table.emojis("br_coin")
        msg = (f"{C} {sender.mention} đã chuyển **{amount}** xu cho {target.mention}"
               + (f" — *“{note}”*" if note else "") + f"\nVí {sender.display_name}: **{self.stats.coins(sender.id)}** · "
               f"ví {target.display_name}: **{self.stats.coins(target.id)}**")
        return msg

    async def send(self, it: discord.Interaction, target: discord.abc.User, amount: int, note: str = "") -> None:
        note = (note or "").strip()[:120]
        err = self.check(it.user, target, amount)
        if err:
            await it.response.send_message(err, ephemeral=True)
            return
        if amount >= CONFIRM_FROM:
            C = self.table.emojis("br_coin")
            await it.response.send_message(
                f"{C} Chuyển **{amount}** xu cho {target.mention}" + (f" — *“{note}”*" if note else "") + "?",
                view=ConfirmTransfer(self, it.user, target, amount, note))
            return
        await it.response.send_message(self.execute(it.user, target, amount, note, it.guild_id))

    def history_embed(self, user: discord.abc.User) -> discord.Embed:
        rows = self.stats.transfers_of(user.id, 10)
        C = self.table.emojis("br_coin")
        e = discord.Embed(title=f"📒 Lịch sử chuyển xu — {user.display_name}", color=GOLD)
        if not rows:
            e.description = "Chưa có giao dịch nào."
            return e
        lines = []
        for r in rows:
            out = r["from_id"] == user.id
            other = r["to_id"] if out else r["from_id"]
            sign = f"**-{r['amount']}** → <@{other}>" if out else f"**+{r['amount']}** ← <@{other}>"
            lines.append(f"{C} {sign} · <t:{int(r['at'])}:R>" + (f" · *{r['note']}*" if r["note"] else ""))
        sent = self.stats.sent_today(user.id, quests.today().isoformat())
        e.description = "\n".join(lines)
        e.set_footer(text=f"Hôm nay đã chuyển {sent}/{DAILY_CAP} xu")
        return e

    @xu.command(name="chuyen", description="Chuyển xu cho người khác")
    @app_commands.describe(nguoi_nhan="Chuyển cho ai", so_xu="Bao nhiêu xu", loi_nhan="Lời nhắn (tuỳ chọn)")
    async def transfer_cmd(self, it: discord.Interaction, nguoi_nhan: discord.User,
                           so_xu: app_commands.Range[int, 1, 10_000_000], loi_nhan: str | None = None) -> None:
        await self.send(it, nguoi_nhan, so_xu, loi_nhan or "")

    @xu.command(name="lichsu", description="10 giao dịch xu gần nhất của bạn")
    async def history_cmd(self, it: discord.Interaction) -> None:
        await it.response.send_message(embed=self.history_embed(it.user), ephemeral=True)
