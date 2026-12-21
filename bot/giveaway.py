"""Giveaway xu: người chơi tặng xu của mình (hoặc admin tặng xu mới) cho người bấm tham gia.

Mọi thứ lưu trong SQLite nên bot khởi động lại (Termux hay bị tắt) vẫn quay số đúng hạn, nút Tham gia vẫn bấm được.
"""
from __future__ import annotations

import asyncio
import io
import logging
import re
import time
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

from game import giveaway as gwr
from render import giveaway_art

if TYPE_CHECKING:
    from .cog import TableCog

log = logging.getLogger("banrui.giveaway")
GOLD = 0xD4A017
DARK = 0x1A0A0C


class JoinButton(discord.ui.DynamicItem[discord.ui.Button], template=r"gw:join:(?P<id>\d+)"):
    """Nút Tham gia — custom_id chứa số giveaway nên vẫn chạy sau khi bot khởi động lại."""

    def __init__(self, gw_id: int, count: int = 0) -> None:
        super().__init__(discord.ui.Button(label=f"Tham gia ({count})", emoji="🎉", style=discord.ButtonStyle.success,
                                           custom_id=f"gw:join:{gw_id}"))
        self.gw_id = gw_id

    @classmethod
    async def from_custom_id(cls, it: discord.Interaction, item: discord.ui.Button, match: re.Match[str]) -> "JoinButton":
        return cls(int(match["id"]))

    async def callback(self, it: discord.Interaction) -> None:
        cog: GiveawayCog | None = it.client.get_cog("BànRủiGiveaway")  # type: ignore[union-attr]
        if cog is None:
            await it.response.send_message("Giveaway đang tạm tắt.", ephemeral=True)
            return
        await cog.on_join(it, self.gw_id)


def join_view(gw_id: int, count: int) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(JoinButton(gw_id, count))
    return v


class GiveawayCog(commands.Cog, name="BànRủiGiveaway"):
    gw = app_commands.Group(name="gw", description="Giveaway xu: tặng xu cho người may mắn")

    def __init__(self, bot: commands.Bot, table: "TableCog") -> None:
        self.bot = bot
        self.table = table
        self._finishing: set[int] = set()

    @property
    def stats(self):
        return self.table.stats

    @property
    def hint(self) -> str:
        return self.table.prefix_hint

    async def cog_load(self) -> None:
        if hasattr(self.bot, "add_dynamic_items"):
            self.bot.add_dynamic_items(JoinButton)
        self.ticker.start()

    async def cog_unload(self) -> None:
        self.ticker.cancel()

    # ------------------------------------------------------------ hiển thị
    def embed(self, g: dict, count: int, *, ended: bool = False, result: str = "") -> discord.Embed:
        C = self.table.emojis("br_coin")
        each = gwr.split(g["amount"], g["winners"])
        who = "🏛 Server tặng" if g["minted"] else f"🎁 <@{g['host_id']}> tặng"
        lines = [f"{who} **{g['amount']}** xu {C}",
                 f"🏆 **{g['winners']}** người thắng · mỗi người ~**{each[-1]}** xu"]
        if g["note"]:
            lines.insert(0, f"*{g['note']}*\n")
        if ended:
            lines.append(f"\n{result}")
        else:
            lines.append(f"⏳ Quay số <t:{int(g['ends_at'])}:R> (<t:{int(g['ends_at'])}:t>)")
            lines.append(f"👥 Đang tham gia: **{count}** — bấm 🎉 để tham gia, bấm lần nữa để rút lui")
        e = discord.Embed(title=f"🎉 GIVEAWAY #{g['id']}" + (" — ĐÃ KẾT THÚC" if ended else ""),
                          description="\n".join(lines), color=DARK if ended else GOLD)
        e.set_footer(text=f"Chủ giveaway: {self.hint} gw end {g['id']} (quay sớm) · {self.hint} gw huy {g['id']} (huỷ, trả xu)")
        e.set_thumbnail(url="attachment://coin.png")
        return e

    async def _message(self, g: dict) -> discord.Message | None:
        ch = self.bot.get_channel(g["channel_id"])
        if ch is None:
            try:
                ch = await self.bot.fetch_channel(g["channel_id"])
            except discord.HTTPException:
                return None
        try:
            return await ch.fetch_message(g["message_id"])  # type: ignore[union-attr]
        except (discord.HTTPException, AttributeError):
            return None

    # ------------------------------------------------------------ tạo
    async def start(self, it: discord.Interaction, amount: int, winners: int, minutes: int, note: str, minted: bool) -> None:
        if not it.guild_id:
            await it.response.send_message("Giveaway chỉ tạo được trong server.", ephemeral=True)
            return
        if minted and not await self._is_admin(it):
            await it.response.send_message("Chỉ admin (quyền Quản lý server) mới tặng xu của server được. "
                                           "Muốn tặng xu của bạn thì bỏ phần admin đi.", ephemeral=True)
            return
        err = gwr.check(amount, winners, minutes, minted=minted, wallet=self.stats.coins(it.user.id),
                        open_count=len(self.stats.gw_open(it.guild_id)))
        if err:
            await it.response.send_message(err, ephemeral=True)
            return
        if not minted and not self.stats.spend(it.user.id, amount):  # giữ xu ngay để không tiêu 2 lần
            await it.response.send_message("Không đủ xu.", ephemeral=True)
            return
        note = (note or "").strip()[:200]
        gid = self.stats.gw_create(guild_id=it.guild_id, channel_id=it.channel_id or 0, host_id=it.user.id,
                                   host_name=it.user.display_name, amount=amount, winners=winners,
                                   ends_at=time.time() + minutes * 60, minted=minted, note=note)
        g = self.stats.gw_get(gid)
        assert g is not None
        await it.response.send_message(embed=self.embed(g, 0), view=join_view(gid, 0),
                                       file=self.table.emoji_file("br_coin", "coin.png"))
        try:
            msg = await it.original_response()
            self.stats.gw_set_message(gid, msg.id)
        except discord.HTTPException:
            log.warning("Không lấy được tin nhắn giveaway #%s", gid)

    async def _is_admin(self, it: discord.Interaction) -> bool:
        if await self.bot.is_owner(it.user):
            return True
        perms = getattr(it.user, "guild_permissions", None)
        return bool(perms and (perms.administrator or perms.manage_guild))

    # ------------------------------------------------------------ tham gia
    async def on_join(self, it: discord.Interaction, gw_id: int) -> None:
        g = self.stats.gw_get(gw_id)
        if not g or g["status"] != "open" or g["ends_at"] <= time.time():
            await it.response.send_message("Giveaway này đã kết thúc.", ephemeral=True)
            return
        if it.user.bot:
            return
        if it.user.id == g["host_id"] and not g["minted"]:
            await it.response.send_message("Bạn là người tặng — không tự tham gia được 😄", ephemeral=True)
            return
        joined, count = self.stats.gw_join(gw_id, it.user.id, it.user.display_name)
        if not joined:
            count = self.stats.gw_leave(gw_id, it.user.id)
            await it.response.send_message(f"Bạn đã rút khỏi giveaway #{gw_id}. Còn {count} người.", ephemeral=True)
        else:
            await it.response.send_message(f"🎉 Đã tham gia giveaway #{gw_id}! Hiện có {count} người. "
                                           f"Quay số <t:{int(g['ends_at'])}:R>.", ephemeral=True)
        try:
            if it.message:
                await it.message.edit(embed=self.embed(g, count), view=join_view(gw_id, count))
        except discord.HTTPException:
            pass

    # ------------------------------------------------------------ kết thúc
    @tasks.loop(seconds=15)
    async def ticker(self) -> None:
        now = time.time()
        for g in self.stats.gw_open():
            if g["ends_at"] <= now:
                await self.finish(g["id"])

    @ticker.before_loop
    async def _wait_ready(self) -> None:
        await self.bot.wait_until_ready()

    async def finish(self, gw_id: int) -> str:
        """Quay số và trả thưởng. Trả về dòng kết quả."""
        if gw_id in self._finishing:
            return "Đang quay số rồi..."
        self._finishing.add(gw_id)
        try:
            g = self.stats.gw_get(gw_id)
            if not g or not self.stats.gw_close(gw_id, "done"):
                return "Giveaway này đã kết thúc rồi."
            entries = [e for e in self.stats.gw_entries(gw_id) if g["minted"] or e[0] != g["host_id"]]
            msg = await self._message(g)
            channel = msg.channel if msg else self.bot.get_channel(g["channel_id"])
            C = self.table.emojis("br_coin")
            if not entries:
                if not g["minted"]:
                    self.stats.add_coins(g["host_id"], g["host_name"], g["amount"])
                result = "😶 Không ai tham gia" + ("" if g["minted"] else f" — trả lại {g['amount']} xu cho <@{g['host_id']}>.")
                if msg:
                    await self._safe_edit(msg, embed=self.embed(g, 0, ended=True, result=result), view=None)
                if channel:
                    await self._safe_send(channel, content=f"🎉 Giveaway #{gw_id}: {result}")
                return result
            winners = gwr.pick(entries, g["winners"])
            amounts = gwr.split(g["amount"], len(winners))
            for (uid, name), amt in zip(winners, amounts):
                self.stats.add_coins(uid, name, amt)
            result = "🏆 " + " · ".join(f"<@{uid}> +{amt} {C}" for (uid, _), amt in zip(winners, amounts))
            if msg:
                await self._safe_edit(msg, embed=self.embed(g, len(entries), ended=True, result=result), view=None)
            if channel:
                data = await asyncio.to_thread(giveaway_art.gif_giveaway_draw, [n for _, n in entries],
                                               [n for _, n in winners], amounts)
                e = discord.Embed(title=f"🎉 Kết quả giveaway #{gw_id}", color=GOLD,
                                  description=f"{len(entries)} người tham gia.\n{result}")
                e.set_image(url="attachment://giveaway.gif")
                await self._safe_send(channel, content=" ".join(f"<@{uid}>" for uid, _ in winners), embed=e,
                                      file=discord.File(io.BytesIO(data), filename="giveaway.gif"))
            return result
        finally:
            self._finishing.discard(gw_id)

    async def cancel(self, gw_id: int) -> str:
        g = self.stats.gw_get(gw_id)
        if not g or not self.stats.gw_close(gw_id, "cancelled"):
            return "Giveaway này không còn mở."
        if not g["minted"]:
            self.stats.add_coins(g["host_id"], g["host_name"], g["amount"])
        msg = await self._message(g)
        result = "🚫 Đã huỷ" + ("" if g["minted"] else f" — trả lại {g['amount']} xu cho người tặng.")
        if msg:
            await self._safe_edit(msg, embed=self.embed(g, 0, ended=True, result=result), view=None)
        return f"Giveaway #{gw_id}: {result}"

    @staticmethod
    async def _safe_edit(msg, **kw) -> None:
        try:
            await msg.edit(**kw)
        except discord.HTTPException:
            pass

    @staticmethod
    async def _safe_send(channel, **kw) -> None:
        try:
            await channel.send(**kw)
        except discord.HTTPException as exc:
            log.warning("Không gửi được kết quả giveaway: %s", exc)

    async def _owned(self, it: discord.Interaction, gw_id: int) -> dict | None:
        g = self.stats.gw_get(gw_id)
        if not g or g["guild_id"] != (it.guild_id or 0) or g["status"] != "open":
            await it.response.send_message(f"Không có giveaway #{gw_id} đang mở ở server này.", ephemeral=True)
            return None
        if it.user.id != g["host_id"] and not await self._is_admin(it):
            await it.response.send_message("Chỉ người tạo hoặc admin mới làm được.", ephemeral=True)
            return None
        return g

    # ------------------------------------------------------------ lệnh
    @gw.command(name="tao", description="Tạo giveaway: tặng xu của bạn cho người may mắn")
    @app_commands.describe(xu="Tổng số xu tặng", so_nguoi=f"Số người thắng (1–{gwr.MAX_WINNERS})",
                           thoi_gian="Bao lâu thì quay số, ví dụ 30p, 2h, 1d", loi_nhan="Lời nhắn kèm theo",
                           xu_server="(Admin) tặng xu của server thay vì xu của bạn")
    async def create(self, it: discord.Interaction, xu: app_commands.Range[int, 1, 10_000_000],
                     so_nguoi: app_commands.Range[int, 1, gwr.MAX_WINNERS] = 1, thoi_gian: str = "10p",
                     loi_nhan: str | None = None, xu_server: bool = False) -> None:
        minutes = gwr.parse_minutes(thoi_gian)
        if minutes is None:
            await it.response.send_message("Thời gian không hợp lệ. Ví dụ: `30p`, `2h`, `1d`.", ephemeral=True)
            return
        await self.start(it, xu, so_nguoi, minutes, loi_nhan or "", xu_server)

    @gw.command(name="end", description="Quay số ngay (người tạo hoặc admin)")
    async def end(self, it: discord.Interaction, so: int) -> None:
        if await self._owned(it, so) is None:
            return
        await it.response.send_message(f"🎲 Quay số giveaway #{so}...")
        await self.finish(so)

    @gw.command(name="huy", description="Huỷ giveaway, trả xu lại người tặng (người tạo hoặc admin)")
    async def cancel_cmd(self, it: discord.Interaction, so: int) -> None:
        if await self._owned(it, so) is None:
            return
        await it.response.send_message(await self.cancel(so))

    @gw.command(name="ds", description="Các giveaway đang mở ở server này")
    async def list_open(self, it: discord.Interaction) -> None:
        rows = self.stats.gw_open(it.guild_id or 0)
        if not rows:
            await it.response.send_message(f"Chưa có giveaway nào. Tạo: `{self.hint} gw 500 2 30p`")
            return
        C = self.table.emojis("br_coin")
        lines = [f"**#{g['id']}** {C} {g['amount']} xu · {g['winners']} người thắng · "
                 f"{len(self.stats.gw_entries(g['id']))} người tham gia · quay <t:{int(g['ends_at'])}:R>"
                 + (f" — <#{g['channel_id']}>" if g["channel_id"] else "") for g in rows]
        await it.response.send_message(embed=discord.Embed(title="🎉 Giveaway đang mở", color=GOLD,
                                                           description="\n".join(lines)))
