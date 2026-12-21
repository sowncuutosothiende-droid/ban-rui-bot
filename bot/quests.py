"""Lệnh /nv: xem bảng nhiệm vụ, nhận thưởng, admin tạo / xoá nhiệm vụ server."""
from __future__ import annotations

import asyncio
import io
from datetime import timedelta
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from game import quests as q
from render import cards_art

if TYPE_CHECKING:
    from .cog import TableCog

GOLD = 0xD4A017


class ClaimView(discord.ui.View):
    def __init__(self, cog: "QuestCog", owner_id: int, ready: bool) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.owner_id = owner_id
        self.claim.disabled = not ready

    @discord.ui.button(label="Nhận tất cả", emoji="🪙", style=discord.ButtonStyle.success)
    async def claim(self, it: discord.Interaction, button: discord.ui.Button) -> None:
        if it.user.id != self.owner_id:
            await it.response.send_message("Đây là bảng nhiệm vụ của người khác — gõ lệnh để xem của bạn.", ephemeral=True)
            return
        text = self.cog.do_claim(it.user, it.guild_id)
        button.disabled = True
        await it.response.send_message(text)
        try:
            if it.message:
                await it.message.edit(view=self)
        except discord.HTTPException:
            pass


class QuestCog(commands.Cog, name="BànRủiNhiệmVụ"):
    nv = app_commands.Group(name="nv", description="Nhiệm vụ: cày xu mỗi ngày / tuần, nhiệm vụ server")

    def __init__(self, bot: commands.Bot, table: "TableCog") -> None:
        self.bot = bot
        self.table = table

    @property
    def stats(self):
        return self.table.stats

    @property
    def hint(self) -> str:
        return self.table.prefix_hint

    # ------------------------------------------------------------ logic dùng chung
    def board_png(self, user: discord.abc.User, guild_id: int | None) -> tuple[bytes, bool]:
        states = q.board(self.stats, user.id, guild_id)
        rows = [cards_art.QuestRow(s.kind, s.text, s.progress, s.target, s.reward, s.claimed, s.ends) for s in states]
        st = self.stats.get(user.id) or {}
        bonus_ready = q.all_daily_bonus_ready(self.stats, user.id)
        png = cards_art.render_quest_board(user.display_name, rows, bonus_ready=bonus_ready, bonus=q.ALL_DAILY_BONUS,
                                           done_total=st.get("quests_done", 0))
        return png, bonus_ready or any(s.claimable for s in states)

    def do_claim(self, user: discord.abc.User, guild_id: int | None) -> str:
        total, got, bonus = q.claim_all(self.stats, user.id, user.display_name, guild_id)
        C = self.table.emojis("br_coin")
        if not total:
            return "Chưa có nhiệm vụ nào xong để nhận. Đi cày tiếp đi!"
        lines = [f"{C} {user.mention} nhận **{total}** xu từ nhiệm vụ:"]
        lines += [f"• {s.text} (+{s.reward})" for s in got]
        if bonus:
            lines.append(f"• 🎉 Xong cả nhiệm vụ ngày (+{q.ALL_DAILY_BONUS})")
        lines.append(f"Ví: **{self.stats.coins(user.id)}** xu")
        for t in self.table.unlock_titles(user.id, user.display_name):
            lines.append(f"🎖️ Danh hiệu mới: {self.table.title_label(t.id)} — *{t.how}*")
        return "\n".join(lines)

    async def _is_admin(self, it: discord.Interaction) -> bool:
        if await self.bot.is_owner(it.user):
            return True
        perms = getattr(it.user, "guild_permissions", None)
        return bool(perms and (perms.administrator or perms.manage_guild))

    # ------------------------------------------------------------ lệnh
    @nv.command(name="xem", description="Xem bảng nhiệm vụ của bạn")
    async def view(self, it: discord.Interaction) -> None:
        png, ready = await asyncio.to_thread(self.board_png, it.user, it.guild_id)
        e = discord.Embed(title="📜 Nhiệm vụ", color=GOLD,
                          description=("Có phần thưởng đang chờ — bấm **Nhận tất cả**!" if ready else
                                       "Nhiệm vụ ngày đổi lúc 0h, nhiệm vụ tuần đổi tối Chủ nhật. Tiến độ tự cộng khi bạn chơi."))
        e.set_image(url="attachment://quests.png")
        e.set_footer(text=f"Nhận thưởng: {self.hint} nv nhan • Admin tạo nhiệm vụ: {self.hint} nv tao")
        await it.response.send_message(embed=e, file=discord.File(io.BytesIO(png), filename="quests.png"),
                                       view=ClaimView(self, it.user.id, ready))

    @nv.command(name="nhan", description="Nhận thưởng mọi nhiệm vụ đã xong")
    async def claim(self, it: discord.Interaction) -> None:
        await it.response.send_message(self.do_claim(it.user, it.guild_id))

    @nv.command(name="tao", description="(Admin) Tạo nhiệm vụ cho cả server")
    @app_commands.describe(tieu_de="Tên nhiệm vụ", su_kien="Người chơi phải làm gì", muc_tieu="Bao nhiêu lần",
                           thuong=f"Xu thưởng mỗi người (tối đa {q.SERVER_MAX_REWARD})",
                           so_ngay=f"Kéo dài bao nhiêu ngày (1–{q.SERVER_MAX_DAYS})")
    @app_commands.choices(su_kien=[app_commands.Choice(name=v[0], value=k) for k, v in q.EVENTS.items()])
    async def create(self, it: discord.Interaction, tieu_de: app_commands.Range[str, 2, 60],
                     su_kien: app_commands.Choice[str], muc_tieu: app_commands.Range[int, 1, 100000],
                     thuong: app_commands.Range[int, 10, q.SERVER_MAX_REWARD],
                     so_ngay: app_commands.Range[int, 1, q.SERVER_MAX_DAYS] = 7) -> None:
        err = await self.check_create(it, tieu_de, su_kien.value, muc_tieu, thuong, so_ngay)
        if err:
            await it.response.send_message(err, ephemeral=True)
            return
        expires = (q.today() + timedelta(days=so_ngay - 1)).isoformat()
        qid = self.stats.add_server_quest(it.guild_id, tieu_de.strip(), su_kien.value, muc_tieu, thuong, expires, it.user.id)
        e = discord.Embed(title=f"📜 NHIỆM VỤ SERVER MỚI #{qid}", color=GOLD,
                          description=(f"**{tieu_de.strip()}**\n{q.EVENTS[su_kien.value][1].format(n=muc_tieu)}\n\n"
                                       f"{self.table.emojis('br_coin')} Thưởng **{thuong}** xu cho **mỗi** người hoàn thành\n"
                                       f"⏳ Hết hạn sau {so_ngay} ngày\n\nXem tiến độ: `{self.hint} nv`"))
        await it.response.send_message(embed=e)

    async def check_create(self, it: discord.Interaction, title: str, event: str, target: int, reward: int, days: int) -> str | None:
        if not it.guild_id:
            return "Nhiệm vụ server chỉ tạo được trong server."
        if not await self._is_admin(it):
            return "Chỉ admin (quyền Quản lý server) mới tạo được nhiệm vụ server."
        if event not in q.EVENTS:
            return f"Không có sự kiện `{event}`. Gõ `{self.hint} nv sukien` để xem danh sách."
        if not (1 <= target <= 100000 and 10 <= reward <= q.SERVER_MAX_REWARD and 1 <= days <= q.SERVER_MAX_DAYS):
            return (f"Mục tiêu 1–100000, thưởng 10–{q.SERVER_MAX_REWARD} xu, thời hạn 1–{q.SERVER_MAX_DAYS} ngày.")
        if not 2 <= len(title.strip()) <= 60:
            return "Tên nhiệm vụ dài 2–60 ký tự."
        if len(self.stats.server_quests(it.guild_id, q.today().isoformat())) >= q.SERVER_MAX_ACTIVE:
            return f"Server đã có {q.SERVER_MAX_ACTIVE} nhiệm vụ đang chạy. Xoá bớt bằng `{self.hint} nv xoa <số>`."
        return None

    @nv.command(name="xoa", description="(Admin) Xoá một nhiệm vụ server")
    @app_commands.describe(so="Số nhiệm vụ (#) — xem bằng /nv server")
    async def delete(self, it: discord.Interaction, so: int) -> None:
        if not it.guild_id or not await self._is_admin(it):
            await it.response.send_message("Chỉ admin server mới xoá được nhiệm vụ server.", ephemeral=True)
            return
        ok = self.stats.delete_server_quest(it.guild_id, so)
        await it.response.send_message(f"🗑️ Đã xoá nhiệm vụ #{so}." if ok else f"Không có nhiệm vụ #{so} ở server này.")

    @nv.command(name="server", description="Danh sách nhiệm vụ server đang chạy")
    async def list_server(self, it: discord.Interaction) -> None:
        rows = self.stats.server_quests(it.guild_id or 0, q.today().isoformat()) if it.guild_id else []
        if not rows:
            await it.response.send_message(f"Server chưa có nhiệm vụ nào. Admin tạo bằng `{self.hint} nv tao`.")
            return
        C = self.table.emojis("br_coin")
        lines = [f"**#{r['id']} {r['title']}** — {q.EVENTS[r['event']][1].format(n=r['target'])} · {C} {r['reward']} · "
                 f"hết hạn {r['expires'][8:10]}/{r['expires'][5:7]}" for r in rows]
        await it.response.send_message(embed=discord.Embed(title="🏛 Nhiệm vụ server", color=GOLD, description="\n".join(lines)))

    @nv.command(name="sukien", description="Các loại việc có thể đặt làm nhiệm vụ")
    async def events(self, it: discord.Interaction) -> None:
        short = {v: k for k, v in q.EVENT_ALIASES.items()}
        lines = [f"`{short.get(k, k)}` — {v[0]}" for k, v in q.EVENTS.items()]
        lines.append(f"\nVí dụ: `{self.hint} nv tao thang 10 500 7 Đêm Trăng Máu` — thắng 10 ván, thưởng 500 xu, 7 ngày")
        await it.response.send_message(embed=discord.Embed(title="📜 Sự kiện nhiệm vụ", color=GOLD,
                                                           description="\n".join(lines)), ephemeral=True)

