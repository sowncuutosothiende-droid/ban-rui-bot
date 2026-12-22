"""Mini game cược xu: /mg ... (và tbr ... qua lệnh tiền tố).

Xu cược bị trừ ngay khi bắt đầu, trả về khi thắng/chốt. Mỗi người chỉ chơi 1 mini game một lúc.
"""
from __future__ import annotations

import asyncio
import io
import logging
import random
from typing import TYPE_CHECKING

import discord

from game import quests
from discord import app_commands
from discord.ext import commands

from game import minigames as mg
from render import art
from render import minigame_art as mart
from render import minigame_art2 as mart2

if TYPE_CHECKING:
    from .cog import TableCog

log = logging.getLogger("banrui.minigames")
GOLD = 0xD4A017
RED = 0x9B0E16
DARK = 0x1A0A0C
GIF_DIR = art.ROOT / "assets" / "gifs"


def gif_seconds(data: bytes) -> float:
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    total = 0
    for i in range(im.n_frames):
        im.seek(i)
        total += im.info.get("duration", 60)
    return total / 1000


RPS_CHOICES = [app_commands.Choice(name=f"{e} {n}", value=k) for k, (n, e) in mg.RPS.items()]
DT_CHOICES = [app_commands.Choice(name="🐉 Rồng (x2)", value="rong"), app_commands.Choice(name="🐯 Hổ (x2)", value="ho"),
              app_commands.Choice(name="🤝 Hoà (x12.5)", value="hoa")]
DT_NAMES = {"rong": "🐉 Rồng", "ho": "🐯 Hổ", "hoa": "🤝 Hoà"}
BAUCUA_CHOICES = [app_commands.Choice(name=f"{e} {n}", value=k) for k, (n, e) in mg.BAUCUA.items()]


def _file(data: bytes, name: str) -> discord.File:
    return discord.File(io.BytesIO(data), filename=name)


class MiniCog(commands.Cog, name="BànRủiMiniGame"):
    mg = app_commands.Group(name="mg", description="Mini game cược xu của Nhà Cái")

    def __init__(self, bot: commands.Bot, table: "TableCog") -> None:
        self.bot = bot
        self.table = table
        self.playing: set[int] = set()
        self.rng = random.SystemRandom()

    @property
    def stats(self):
        return self.table.stats

    def E(self, name: str) -> str:
        return self.table.emojis(name)

    # ------------------------------------------------------------ tiện ích
    async def take_bet(self, it, raw: str | None, *, lock: bool = True) -> int | None:
        uid = it.user.id
        if lock and uid in self.playing:
            await it.response.send_message("Bạn đang chơi dở một mini game rồi — xong ván đó đã.", ephemeral=True)
            return None
        wallet = self.stats.coins(uid)
        bet = mg.parse_bet(raw or "", wallet)
        err = mg.check_bet(bet, wallet)
        if err:
            await it.response.send_message(f"{err}\n`/br daily` để nhận xu mỗi ngày.", ephemeral=True)
            return None
        assert bet is not None
        if not self.stats.spend(uid, bet):
            await it.response.send_message("Không đủ xu.", ephemeral=True)
            return None
        if lock:
            self.playing.add(uid)
        return bet

    def settle(self, user: discord.abc.User, bet: int, paid: int, *, pot: bool = False) -> str:
        """Trả xu + ghi thống kê + mở khoá danh hiệu. Trả dòng chữ báo kết quả."""
        self.stats.record_minigame(user.id, user.display_name, bet, paid, pot=pot)
        C = self.E("br_coin")
        if paid > bet:
            line = f"{C} **+{paid - bet}** xu (nhận {paid})"
        elif paid == bet:
            line = f"{C} Hoà vốn ({paid})"
        elif paid:
            line = f"{C} Lấy lại {paid} / {bet} xu"
        else:
            line = f"{C} **-{bet}** xu"
        line += f" · ví: **{self.stats.coins(user.id)}**"
        gid = getattr(getattr(user, "guild", None), "id", None)
        done = quests.track(self.stats, user.id, user.display_name, gid, "mg_played")
        done += quests.track(self.stats, user.id, user.display_name, gid, "mg_bet", bet)
        if paid > bet:
            done += quests.track(self.stats, user.id, user.display_name, gid, "duel_won" if pot else "mg_won")
        if done:
            line += "\n" + quests.notice(done, self.table.prefix_hint)
        for t in self.table.unlock_titles(user.id, user.display_name):
            line += f"\n🎖️ Danh hiệu mới: {self.table.title_label(t.id)} — *{t.how}*"
        return line

    async def animate(self, it, embed: discord.Embed, gif: bytes, name: str, result: discord.Embed) -> None:
        """Gửi GIF hồi hộp, đợi nó chạy xong mới hiện kết quả."""
        embed.set_image(url=f"attachment://{name}")
        await it.response.send_message(embed=embed, file=_file(gif, name))
        msg = await it.original_response()
        await asyncio.sleep(gif_seconds(gif) - 0.6)
        result.set_image(url=f"attachment://{name}")
        try:
            await msg.edit(embed=result)
        except discord.HTTPException:
            await it.followup.send(embed=result)

    # ------------------------------------------------------------ danh sách
    @mg.command(name="list", description="Danh sách mini game")
    async def list_cmd(self, it: discord.Interaction) -> None:
        await it.response.send_message(embed=self.list_embed("/mg ", "/mg "))

    def list_embed(self, slash: str, prefix: str | None = None) -> discord.Embed:
        p = prefix or slash
        e = discord.Embed(title="🎰 Mini game của Nhà Cái", color=GOLD, description=(
            f"Cược bằng xu trong game ({mg.MIN_BET}–{mg.MAX_BET}). Gõ số, `1k`, `nua` (nửa ví) hoặc `tat` (tất tay).\n"
            "Hết xu? `/br daily` hoặc `tbr daily` để điểm danh nhận xu."))
        usage = {
            "doden": "doden <do|den> <xu>", "taixiu": "taixiu <tai|xiu|bao> <xu>", "caothap": "caothap <xu>",
            "domin": "domin <xu> [số lá đỏ 1-10]", "quay": "quay <xu>", "ruong": "ruong <xu>",
            "thachdau": "thachdau @người <xu>",
            "baucua": "baucua <bau|cua|tom|ca|ga|nai> <xu>", "xidach": "xidach <xu>",
            "duangua": "duangua <1-5> <xu>", "noxhu": "noxhu <xu>",
            "keo": "keo <keo|bua|bao> <xu>", "ronghoa": "ronghoa <rong|ho|hoa> <xu>", "doanso": "doanso <1-10> <xu>",
        }
        for k, (name, emo, desc) in mg.GAMES.items():
            e.add_field(name=f"{emo} {name}", value=f"{desc}\n`{p}{usage[k]}`", inline=False)
        e.set_footer(text="Xu ảo trong game, không quy đổi ra tiền thật. Nhà Cái luôn có lợi thế nhỏ.")
        return e

    # ------------------------------------------------------------ Đỏ hay Đen
    @mg.command(name="doden", description="Đoán màu lá bài — trúng ăn x1.9")
    @app_commands.describe(mau="Đỏ hay Đen", xu="Số xu cược (vd 100, 1k, nua, tat)")
    @app_commands.choices(mau=[app_commands.Choice(name="🟥 Đỏ", value="red"), app_commands.Choice(name="⬛ Đen", value="black")])
    async def doden(self, it: discord.Interaction, mau: app_commands.Choice[str], xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            color = mg.red_black(self.rng)
            win = color == mau.value
            paid = mg.payout(bet, mg.REDBLACK_MULT) if win else 0
            line = self.settle(it.user, bet, paid)
            tease = self.rng.random() < 0.3
            gif = (GIF_DIR / f"reveal_{color}{'_tease' if tease else ''}.gif").read_bytes()
            pick = "ĐỎ" if mau.value == "red" else "ĐEN"
            e = discord.Embed(color=DARK, description=f"{self.E('br_back')} {it.user.mention} đặt **{bet}** xu vào **{pick}**... Nhà Cái lật bài.")
            res_name = "ĐỎ" if color == "red" else "ĐEN"
            r = discord.Embed(color=GOLD if win else RED, description=(
                f"Lá bài là {self.E('br_' + color)} **{res_name}** — {'**TRÚNG!**' if win else 'trượt.'}\n{line}"))
            await self.animate(it, e, gif, "reveal.gif", r)
        finally:
            self.playing.discard(it.user.id)

    # ------------------------------------------------------------ Tài Xỉu
    @mg.command(name="taixiu", description="Tài Xỉu 3 xúc xắc: Tài/Xỉu x2, Bão x30")
    @app_commands.describe(cua="Cửa đặt", xu="Số xu cược")
    @app_commands.choices(cua=[app_commands.Choice(name="🔺 Tài (11–17)", value="tai"),
                               app_commands.Choice(name="🔻 Xỉu (4–10)", value="xiu"),
                               app_commands.Choice(name="🌪️ Bão (3 mặt giống) x30", value="bao")])
    async def taixiu(self, it: discord.Interaction, cua: app_commands.Choice[str], xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            dice, total, result = mg.taixiu(self.rng)
            m = mg.taixiu_mult(cua.value, result)
            paid = mg.payout(bet, m)
            line = self.settle(it.user, bet, paid)
            gif = await asyncio.to_thread(mart.gif_taixiu, dice, result)
            names = {"tai": "TÀI", "xiu": "XỈU", "bao": "BÃO"}
            e = discord.Embed(color=DARK, description=f"🎲 {it.user.mention} đặt **{bet}** xu cửa **{names[cua.value]}**. Bát đã úp...")
            r = discord.Embed(color=GOLD if paid else RED, description=(
                f"{' '.join(str(d) for d in dice)} = **{total}** → **{names[result]}** — {'**TRÚNG!**' if paid else 'trượt.'}\n{line}"))
            await self.animate(it, e, gif, "taixiu.gif", r)
        finally:
            self.playing.discard(it.user.id)

    # ------------------------------------------------------------ Vòng quay
    @mg.command(name="quay", description="Vòng quay vận mệnh 16 ô, cao nhất x5")
    @app_commands.describe(xu="Số xu cược")
    async def quay(self, it: discord.Interaction, xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            idx = mg.spin(self.rng)
            m = mg.WHEEL[idx]
            paid = mg.payout(bet, m)
            line = self.settle(it.user, bet, paid)
            gif = await asyncio.to_thread(mart.gif_wheel, idx)
            e = discord.Embed(color=DARK, description=f"🎡 {it.user.mention} đặt **{bet}** xu và quay bánh xe...")
            r = discord.Embed(color=GOLD if m >= 1 else RED, description=(
                f"Kim dừng ở **{'TRẮNG TAY' if m == 0 else f'x{m:g}'}**.\n{line}"))
            await self.animate(it, e, gif, "wheel.gif", r)
        finally:
            self.playing.discard(it.user.id)

    # ------------------------------------------------------------ Rương
    @mg.command(name="ruong", description="Chọn 1 trong 3 rương: x2.4 / x0.5 / trống")
    @app_commands.describe(xu="Số xu cược")
    async def ruong(self, it: discord.Interaction, xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        view = ChestView(self, it.user, bet, mg.chests(self.rng))
        e = discord.Embed(color=DARK, description=(
            f"🧰 {it.user.mention} đặt **{bet}** xu. Ba cái rương: một cái **x2.4**, một cái **x0.5**, một cái **trống**.\n"
            "Chọn đi."))
        await it.response.send_message(embed=e, view=view)
        view.message = await it.original_response()

    # ------------------------------------------------------------ Cao Thấp
    @mg.command(name="caothap", description="Đoán lá kế cao hay thấp, nhân dồn, chốt lúc nào tuỳ bạn")
    @app_commands.describe(xu="Số xu cược")
    async def caothap(self, it: discord.Interaction, xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        game = mg.HiLo(bet, self.rng)  # type: ignore[arg-type]
        view = HiLoView(self, it.user, game)
        png = art.png_bytes(mart.png_hilo(game.history, game.mult))
        await it.response.send_message(embed=view.embed(), file=_file(png, "hilo.png"), view=view)
        view.message = await it.original_response()

    # ------------------------------------------------------------ Bãi Bài Đỏ
    @mg.command(name="domin", description="20 lá úp giấu lá ĐỎ — lật lá ĐEN để nhân xu")
    @app_commands.describe(xu="Số xu cược", la_do="Số lá ĐỎ giấu trong bãi (1–10, càng nhiều càng nhân nhanh)")
    async def domin(self, it: discord.Interaction, xu: str, la_do: app_commands.Range[int, 1, 10] = 3) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        game = mg.Minefield(bet, la_do, self.rng)  # type: ignore[arg-type]
        view = MinesView(self, it.user, game)
        await it.response.send_message(embed=view.embed(), view=view)
        view.message = await it.original_response()

    # ------------------------------------------------------------ Thách đấu
    @mg.command(name="thachdau", description="Thách người khác đấu xúc xắc, ai cao hơn ăn cả hũ")
    @app_commands.describe(doi_thu="Người bị thách", xu="Mỗi người cược bao nhiêu xu")
    async def thachdau(self, it: discord.Interaction, doi_thu: discord.User, xu: str) -> None:
        if doi_thu.id == it.user.id or doi_thu.bot:
            await it.response.send_message("Hãy thách một người thật khác.", ephemeral=True)
            return
        wallet = self.stats.coins(it.user.id)
        bet = mg.parse_bet(xu, wallet)
        err = mg.check_bet(bet, wallet)
        if err:
            await it.response.send_message(err, ephemeral=True)
            return
        assert bet is not None
        if self.stats.coins(doi_thu.id) < bet:
            await it.response.send_message(f"{doi_thu.display_name} không đủ {bet} xu để nhận kèo.", ephemeral=True)
            return
        view = DuelView(self, it.user, doi_thu, bet)
        net, fee = mg.pot_after_fee(bet * 2)
        e = discord.Embed(color=RED, title="⚔️ THÁCH ĐẤU XÚC XẮC", description=(
            f"{it.user.mention} thách {doi_thu.mention}: mỗi người **{bet}** xu.\n"
            f"Ai tổng 2 xúc xắc cao hơn ăn **{net}** xu (Nhà Cái thu {fee} xu phí bàn). Hoà thì gieo lại.\n\n"
            f"{doi_thu.mention}, nhận kèo trong 60 giây?"))
        await it.response.send_message(content=doi_thu.mention, embed=e, view=view)
        view.message = await it.original_response()


# ================================================================ views
    # ------------------------------------------------------------ Bầu Cua
    @mg.command(name="baucua", description="Bầu Cua: chọn 1 con, 3 xúc xắc — 1 con x2, 2 con x3, 3 con x10")
    @app_commands.describe(con="Con bạn đặt", xu="Số xu cược")
    @app_commands.choices(con=BAUCUA_CHOICES)
    async def baucua(self, it: discord.Interaction, con: app_commands.Choice[str], xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            pick = con.value
            faces = mg.baucua_roll(self.rng)
            paid = mg.payout(bet, mg.baucua_mult(pick, faces))
            line = self.settle(it.user, bet, paid)
            gif = await asyncio.to_thread(mart2.gif_baucua, faces, pick)
            name, emo = mg.BAUCUA[pick]
            e = discord.Embed(color=DARK, description=f"🦀 {it.user.mention} đặt **{bet}** xu vào {emo} **{name}**... lắc bát!")
            shown = " ".join(f"{mg.BAUCUA[k][1]} {mg.BAUCUA[k][0]}" for k in faces)
            r = discord.Embed(color=GOLD if paid > bet else RED, description=f"Mở bát: **{shown}**\n{line}")
            await self.animate(it, e, gif, "baucua.gif", r)
        finally:
            self.playing.discard(it.user.id)

    # ------------------------------------------------------------ Xì Dách
    @mg.command(name="xidach", description="Xì Dách (21): rút bài sát 21 hơn Nhà Cái")
    @app_commands.describe(xu="Số xu cược")
    async def xidach(self, it: discord.Interaction, xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        game = mg.XiDach(bet, self.rng)
        view = XiDachView(self, it.user, game)
        if game.over:  # Xì Dách / Xì Bàn ngay từ 2 lá đầu
            await view.reveal(it, first=True)
            return
        png = art.png_bytes(mart2.png_xidach(game.player, game.dealer, True))
        await it.response.send_message(embed=view.embed(), file=_file(png, "xidach.png"), view=view)
        view.message = await it.original_response()

    # ------------------------------------------------------------ Đua ngựa
    @mg.command(name="duangua", description="Đua ngựa: chọn 1 trong 5 con, về nhất ăn x4.75")
    @app_commands.describe(ngua="Số ngựa (1–5)", xu="Số xu cược")
    async def duangua(self, it: discord.Interaction, ngua: app_commands.Range[int, 1, 5], xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            pick = int(ngua) - 1
            winner, paths = mg.race(self.rng)
            paid = mg.payout(bet, mg.HORSE_MULT) if winner == pick else 0
            line = self.settle(it.user, bet, paid)
            gif = await asyncio.to_thread(mart2.gif_race, winner, paths, pick)
            e = discord.Embed(color=DARK, description=(
                f"🐎 {it.user.mention} đặt **{bet}** xu vào ngựa số **{pick + 1} · {mg.HORSES[pick][0]}**... xuất phát!"))
            r = discord.Embed(color=GOLD if paid else RED, description=(
                f"🏁 Ngựa số **{winner + 1} · {mg.HORSES[winner][0]}** về nhất.\n{line}"))
            await self.animate(it, e, gif, "duangua.gif", r)
        finally:
            self.playing.discard(it.user.id)

    # ------------------------------------------------------------ Máy xèng
    @mg.command(name="noxhu", description="Máy xèng nổ hũ: 3 hình giống nhau ăn tới x100")
    @app_commands.describe(xu="Số xu cược")
    async def noxhu(self, it: discord.Interaction, xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            reels = mg.slot_spin(self.rng)
            m = mg.slot_mult(reels)
            paid = mg.payout(bet, m)
            line = self.settle(it.user, bet, paid)
            gif = await asyncio.to_thread(mart2.gif_slot, reels)
            e = discord.Embed(color=DARK, description=f"🎰 {it.user.mention} đặt **{bet}** xu và kéo cần...")
            shown = " · ".join(mg.SLOT[k][0] for k in reels)
            r = discord.Embed(color=GOLD if paid > bet else (DARK if paid else RED), description=(
                f"**{shown}** → " + (f"**x{m:g}**" if m else "trượt") + f"\n{line}"))
            await self.animate(it, e, gif, "noxhu.gif", r)
        finally:
            self.playing.discard(it.user.id)


    # ------------------------------------------------------------ Oẳn tù tì
    @mg.command(name="keo", description="Oẳn tù tì với Nhà Cái: thắng x1.92, hoà trả lại")
    @app_commands.describe(ra="Bạn ra gì", xu="Số xu cược")
    @app_commands.choices(ra=RPS_CHOICES)
    async def keo(self, it: discord.Interaction, ra: app_commands.Choice[str], xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            dealer, m = mg.rps(ra.value, self.rng)
            paid = mg.payout(bet, m)
            line = self.settle(it.user, bet, paid)
            gif = await asyncio.to_thread(mart2.gif_rps, ra.value, dealer, m)
            pn, pe = mg.RPS[ra.value]
            dn, de = mg.RPS[dealer]
            e = discord.Embed(color=DARK, description=f"✂️ {it.user.mention} đặt **{bet}** xu... Oẳn tù tì!")
            res = "thắng" if m > 1 else ("hoà" if m == 1 else "thua")
            r = discord.Embed(color=GOLD if m > 1 else (DARK if m == 1 else RED), description=(
                f"Bạn {pe} **{pn}** · Nhà Cái {de} **{dn}** — bạn **{res}**.\n{line}"))
            await self.animate(it, e, gif, "keo.gif", r)
        finally:
            self.playing.discard(it.user.id)

    # ------------------------------------------------------------ Rồng Hổ
    @mg.command(name="ronghoa", description="Rồng Hổ: bên nào lá cao hơn — x2, đặt Hoà x12.5")
    @app_commands.describe(cua="Đặt cửa nào", xu="Số xu cược")
    @app_commands.choices(cua=DT_CHOICES)
    async def ronghoa(self, it: discord.Interaction, cua: app_commands.Choice[str], xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            r_, h_, m = mg.dragon_tiger(cua.value, self.rng)
            paid = mg.payout(bet, m)
            line = self.settle(it.user, bet, paid)
            gif = await asyncio.to_thread(mart2.gif_dragon_tiger, r_, h_, cua.value, m)
            e = discord.Embed(color=DARK, description=f"🐉 {it.user.mention} đặt **{bet}** xu vào **{DT_NAMES[cua.value]}**... lật bài!")
            res = "Hoà" if r_ == h_ else ("Rồng thắng" if r_ > h_ else "Hổ thắng")
            note = " (ra Hoà: trả lại nửa)" if r_ == h_ and cua.value != "hoa" else ""
            r = discord.Embed(color=GOLD if paid > bet else RED, description=(
                f"Rồng **{mg.RANKS[r_ - 1]}** · Hổ **{mg.RANKS[h_ - 1]}** — **{res}**{note}\n{line}"))
            await self.animate(it, e, gif, "ronghoa.gif", r)
        finally:
            self.playing.discard(it.user.id)

    # ------------------------------------------------------------ Đoán số
    @mg.command(name="doanso", description="Đoán số 1–10 Nhà Cái quay ra: trúng x9.5")
    @app_commands.describe(so="Số bạn đoán (1–10)", xu="Số xu cược")
    async def doanso(self, it: discord.Interaction, so: app_commands.Range[int, 1, 10], xu: str) -> None:
        bet = await self.take_bet(it, xu)
        if bet is None:
            return
        try:
            result = self.rng.randint(1, mg.GUESS_MAX)
            paid = mg.payout(bet, mg.GUESS_MULT) if result == int(so) else 0
            line = self.settle(it.user, bet, paid)
            gif = await asyncio.to_thread(mart2.gif_guess, int(so), result)
            e = discord.Embed(color=DARK, description=f"🔢 {it.user.mention} đặt **{bet}** xu vào số **{so}**... quay số!")
            r = discord.Embed(color=GOLD if paid else RED, description=f"Số ra: **{result}**\n{line}")
            await self.animate(it, e, gif, "doanso.gif", r)
        finally:
            self.playing.discard(it.user.id)


class _OwnedView(discord.ui.View):
    def __init__(self, cog: MiniCog, user: discord.abc.User, timeout: float = 120) -> None:
        super().__init__(timeout=timeout)
        self.cog = cog
        self.user = user
        self.message: discord.Message | None = None
        self.done = False
        self.lock = asyncio.Lock()

    async def interaction_check(self, it: discord.Interaction) -> bool:
        if it.user.id != self.user.id:
            await it.response.send_message("Ván này không phải của bạn — tự mở một ván đi.", ephemeral=True)
            return False
        return True

    def release(self) -> None:
        self.done = True
        self.cog.playing.discard(self.user.id)
        self.stop()


class ChestView(_OwnedView):
    def __init__(self, cog: MiniCog, user, bet: int, contents: list[float]) -> None:
        super().__init__(cog, user, timeout=90)
        self.bet = bet
        self.contents = contents
        for i, label in enumerate(("Rương trái", "Rương giữa", "Rương phải")):
            b = discord.ui.Button(label=label, emoji="🧰", style=discord.ButtonStyle.secondary)
            b.callback = self._make(i)
            self.add_item(b)

    def _make(self, i: int):
        async def cb(it: discord.Interaction) -> None:
            async with self.lock:
                if self.done:
                    await it.response.defer()
                    return
                self.done = True
            await self.open(it, i)
        return cb

    async def open(self, it: discord.Interaction, i: int) -> None:
        m = self.contents[i]
        paid = mg.payout(self.bet, m)
        line = self.cog.settle(self.user, self.bet, paid)
        gif = await asyncio.to_thread(mart.gif_chests, i, self.contents)
        e = discord.Embed(color=DARK, description=f"🧰 {self.user.mention} chọn rương số {i + 1}... nắp kẽo kẹt mở ra.")
        e.set_image(url="attachment://chests.gif")
        await it.response.edit_message(embed=e, attachments=[_file(gif, "chests.gif")], view=None)
        await asyncio.sleep(gif_seconds(gif) - 0.6)
        txt = "TRỐNG RỖNG" if m == 0 else f"x{m:g}"
        r = discord.Embed(color=GOLD if m >= 1 else RED, description=f"Trong rương: **{txt}**.\n{line}")
        r.set_image(url="attachment://chests.gif")
        try:
            await it.edit_original_response(embed=r)
        except discord.HTTPException:
            pass
        self.release()

    async def on_timeout(self) -> None:
        if not self.done:  # không chọn -> trả lại xu
            self.done = True
            self.cog.stats.add_coins(self.user.id, self.user.display_name, self.bet)
            if self.message:
                try:
                    await self.message.edit(content="⌛ Không chọn rương nào — Nhà Cái trả lại xu.", view=None)
                except discord.HTTPException:
                    pass
        self.release()


class HiLoView(_OwnedView):
    def __init__(self, cog: MiniCog, user, game: mg.HiLo) -> None:
        super().__init__(cog, user, timeout=120)
        self.game = game
        self.sync()

    def embed(self, note: str = "") -> discord.Embed:
        g = self.game
        e = discord.Embed(title="📈 CAO THẤP", color=DARK, description=(
            f"{self.user.mention} cược **{g.bet}** xu. Lá hiện tại: **{mg.RANKS[g.current - 1]}**\n"
            f"Hệ số: **x{g.mult:.2f}** · chốt bây giờ được **{g.value}** xu · bước {g.steps}/{mg.HILO_MAX_STEPS}\n"
            "Lá bằng nhau thì Nhà Cái ăn." + (f"\n\n{note}" if note else "")))
        e.set_image(url="attachment://hilo.png")
        return e

    def sync(self) -> None:
        g = self.game
        up_p, down_p = g.chance(g.current, True), g.chance(g.current, False)
        self.up.label = f"Cao hơn · x{g.step_mult(True):.2f}" if up_p else "Cao hơn · không thể"
        self.up.disabled = up_p == 0
        self.down.label = f"Thấp hơn · x{g.step_mult(False):.2f}" if down_p else "Thấp hơn · không thể"
        self.down.disabled = down_p == 0
        self.cash.label = f"Chốt {g.value} xu" if g.steps else "Rút lui (lấy lại xu)"

    @discord.ui.button(label="Cao hơn", emoji="⬆️", style=discord.ButtonStyle.success)
    async def up(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        await self.guess(it, True)

    @discord.ui.button(label="Thấp hơn", emoji="⬇️", style=discord.ButtonStyle.danger)
    async def down(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        await self.guess(it, False)

    @discord.ui.button(label="Chốt", emoji="💰", style=discord.ButtonStyle.primary)
    async def cash(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        async with self.lock:
            if self.done:
                await it.response.defer()
                return
            await self.finish(it.response.edit_message, "💰 Chốt lời!")

    async def guess(self, it: discord.Interaction, up: bool) -> None:
        async with self.lock:
            if self.done or self.game.over:
                await it.response.defer()
                return
            g = self.game
            try:
                ok = g.guess(up)
            except ValueError as exc:
                await it.response.send_message(str(exc), ephemeral=True)
                return
            gif = await asyncio.to_thread(mart.gif_hilo, g.history, up, ok, g.mult)
            e = discord.Embed(title="📈 CAO THẤP", color=DARK, description=f"{self.user.mention} đoán **{'CAO' if up else 'THẤP'}**... lá bài đang lật.")
            e.set_image(url="attachment://hilo.gif")
            await it.response.edit_message(embed=e, attachments=[_file(gif, "hilo.gif")], view=None)
            await asyncio.sleep(gif_seconds(gif) - 0.5)
            if not ok:
                line = self.cog.settle(self.user, g.bet, 0)
                r = discord.Embed(title="📈 CAO THẤP", color=RED, description=(
                    f"Lá ra **{mg.RANKS[g.current - 1]}** — sai rồi. Chuỗi dừng ở bước {g.steps}.\n{line}"))
                r.set_image(url="attachment://hilo.gif")
                await it.edit_original_response(embed=r)
                self.release()
                return
            if g.over:
                await self.finish(it.edit_original_response, f"🏆 Đủ {mg.HILO_MAX_STEPS} bước — Nhà Cái buộc phải trả!")
                return
            self.sync()
            png = art.png_bytes(mart.png_hilo(g.history, g.mult))
            await it.edit_original_response(embed=self.embed("✅ Đúng! Đi tiếp hay chốt?"),
                                            attachments=[_file(png, "hilo.png")], view=self)

    async def finish(self, edit, note: str) -> None:
        g = self.game
        paid = g.value
        line = self.cog.settle(self.user, g.bet, paid)
        e = discord.Embed(title="📈 CAO THẤP", color=GOLD if paid > g.bet else DARK, description=f"{note}\n{line}")
        e.set_image(url="attachment://hilo.png")
        png = art.png_bytes(mart.png_hilo(g.history, g.mult))
        await edit(embed=e, attachments=[_file(png, "hilo.png")], view=None)
        self.release()

    async def on_timeout(self) -> None:
        async with self.lock:
            if self.done:
                return
            if self.message:
                await self.finish(self.message.edit, "⌛ Hết giờ — tự động chốt.")
            else:
                self.cog.settle(self.user, self.game.bet, self.game.value)
                self.release()


class MinesView(_OwnedView):
    def __init__(self, cog: MiniCog, user, game: mg.Minefield) -> None:
        super().__init__(cog, user, timeout=180)
        self.game = game
        self.cells: list[discord.ui.Button] = []
        for i in range(mg.FIELD_SIZE):
            b = discord.ui.Button(emoji=cog.table.emojis.partial("br_back"), style=discord.ButtonStyle.secondary, row=i // 5)
            b.callback = self._make(i)
            self.cells.append(b)
            self.add_item(b)
        self.cash = discord.ui.Button(label="Rút lui", emoji="💰", style=discord.ButtonStyle.primary, row=4)
        self.cash.callback = self._cash
        self.add_item(self.cash)

    def embed(self, note: str = "", color: int = DARK) -> discord.Embed:
        g = self.game
        e = discord.Embed(title="💣 BÃI BÀI ĐỎ", color=color, description=(
            f"{self.user.mention} cược **{g.bet}** xu · **{g.reds}** lá ĐỎ giấu trong {mg.FIELD_SIZE} lá úp.\n"
            f"Đã lật {len(g.opened)} lá ĐEN · hệ số **x{g.mult:.2f}** · lá kế: **x{g.next_mult:.2f}**\n"
            "Lật trúng ĐỎ là mất hết. Chốt lúc nào tuỳ bạn." + (f"\n\n{note}" if note else "")))
        return e

    def reveal_all(self) -> None:
        P = self.cog.table.emojis.partial
        for i, b in enumerate(self.cells):
            b.disabled = True
            if self.game.layout[i]:
                b.emoji = P("br_red")
                b.style = discord.ButtonStyle.danger if i == self.game.hit else discord.ButtonStyle.secondary
            elif i in self.game.opened:
                b.emoji = P("br_black")
                b.style = discord.ButtonStyle.success
        self.cash.disabled = True

    def _make(self, i: int):
        async def cb(it: discord.Interaction) -> None:
            async with self.lock:
                g = self.game
                if self.done or g.over or i in g.opened:
                    await it.response.defer()
                    return
                b = self.cells[i]
                b.emoji = "⏳"
                for c in self.cells:
                    c.disabled = True
                self.cash.disabled = True
                await it.response.edit_message(embed=self.embed("*Lá bài đang được lật...*"), view=self)
                await asyncio.sleep(0.9 + self.cog.rng.random() * 0.8)
                safe = g.open(i)
                P = self.cog.table.emojis.partial
                if not safe:
                    line = self.cog.settle(self.user, g.bet, 0)
                    self.reveal_all()
                    await it.edit_original_response(embed=self.embed(f"🟥 **ĐỎ!** Lời nguyền ập xuống.\n{line}", RED), view=self)
                    self.release()
                    return
                b.emoji = P("br_black")
                b.style = discord.ButtonStyle.success
                if g.over:
                    await self._finish(it.edit_original_response, "🏆 Lật sạch mọi lá ĐEN!")
                    return
                for k, c in enumerate(self.cells):
                    c.disabled = k in g.opened
                self.cash.disabled = False
                self.cash.label = f"Chốt {g.value} xu"
                await it.edit_original_response(embed=self.embed("⬛ ĐEN — an toàn."), view=self)
        return cb

    async def _cash(self, it: discord.Interaction) -> None:
        async with self.lock:
            if self.done:
                await it.response.defer()
                return
            await self._finish(it.response.edit_message, "💰 Chốt lời!")

    async def _finish(self, edit, note: str) -> None:
        g = self.game
        g.over = True
        line = self.cog.settle(self.user, g.bet, g.value)
        self.reveal_all()
        await edit(embed=self.embed(f"{note}\n{line}", GOLD if g.value > g.bet else DARK), view=self)
        self.release()

    async def on_timeout(self) -> None:
        async with self.lock:
            if self.done:
                return
            if self.message:
                await self._finish(self.message.edit, "⌛ Hết giờ — tự động chốt.")
            else:
                self.cog.settle(self.user, self.game.bet, self.game.value)
                self.release()


class DuelView(discord.ui.View):
    def __init__(self, cog: MiniCog, challenger, target, bet: int) -> None:
        super().__init__(timeout=60)
        self.cog = cog
        self.a = challenger
        self.b = target
        self.bet = bet
        self.message: discord.Message | None = None
        self.done = False

    @discord.ui.button(label="Nhận kèo", emoji="⚔️", style=discord.ButtonStyle.danger)
    async def accept(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        if it.user.id != self.b.id:
            await it.response.send_message("Kèo này không dành cho bạn.", ephemeral=True)
            return
        if self.done:
            await it.response.defer()
            return
        self.done = True
        self.stop()
        cog, st = self.cog, self.cog.stats
        if self.a.id in cog.playing or self.b.id in cog.playing:
            await it.response.edit_message(content="Một trong hai người đang chơi dở mini game khác. Kèo huỷ.", embed=None, view=None)
            return
        if not st.spend(self.a.id, self.bet):
            await it.response.edit_message(content=f"{self.a.display_name} không còn đủ xu. Kèo huỷ.", embed=None, view=None)
            return
        if not st.spend(self.b.id, self.bet):
            st.add_coins(self.a.id, self.a.display_name, self.bet)
            await it.response.edit_message(content=f"{self.b.display_name} không còn đủ xu. Kèo huỷ.", embed=None, view=None)
            return
        cog.playing.update({self.a.id, self.b.id})
        try:
            rolls = mg.duel(cog.rng)
            a, b = rolls[-1]
            gif = await asyncio.to_thread(mart.gif_duel, self.a.display_name, self.b.display_name, rolls)
            e = discord.Embed(title="⚔️ THÁCH ĐẤU XÚC XẮC", color=DARK,
                              description=f"{self.a.mention} ⚔️ {self.b.mention} — mỗi người **{self.bet}** xu. Gieo!")
            e.set_image(url="attachment://duel.gif")
            await it.response.edit_message(content=None, embed=e, attachments=[_file(gif, "duel.gif")], view=None)
            await asyncio.sleep(gif_seconds(gif) - 0.6)
            if sum(a) == sum(b):
                for u in (self.a, self.b):
                    cog.settle(u, self.bet, self.bet)
                text = f"Hoà mãi không dứt ({sum(a)} – {sum(b)}). Nhà Cái trả lại xu cho cả hai."
                color = DARK
            else:
                win, lose = (self.a, self.b) if sum(a) > sum(b) else (self.b, self.a)
                net, fee = mg.pot_after_fee(self.bet * 2)
                lw = cog.settle(win, self.bet, net, pot=True)
                cog.settle(lose, self.bet, 0)
                text = (f"**{sum(a)}** – **{sum(b)}** → {win.mention} **ăn {net} xu** (phí bàn {fee}).\n{lw}\n"
                        f"{lose.mention} mất {self.bet} xu.")
                color = GOLD
            r = discord.Embed(title="⚔️ THÁCH ĐẤU XÚC XẮC", color=color, description=text)
            r.set_image(url="attachment://duel.gif")
            await it.edit_original_response(embed=r)
        finally:
            cog.playing.discard(self.a.id)
            cog.playing.discard(self.b.id)

    @discord.ui.button(label="Từ chối", emoji="🏳️", style=discord.ButtonStyle.secondary)
    async def decline(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        if it.user.id not in (self.a.id, self.b.id):
            await it.response.send_message("Kèo này không dành cho bạn.", ephemeral=True)
            return
        if self.done:
            await it.response.defer()
            return
        self.done = True
        self.stop()
        who = "rút kèo" if it.user.id == self.a.id else "từ chối"
        await it.response.edit_message(content=f"🏳️ {it.user.display_name} {who}. Không ai mất xu.", embed=None, view=None)

    async def on_timeout(self) -> None:
        if not self.done and self.message:
            self.done = True
            try:
                await self.message.edit(content="⌛ Kèo hết hạn. Không ai mất xu.", embed=None, view=None)
            except discord.HTTPException:
                pass


class XiDachView(_OwnedView):
    def __init__(self, cog: MiniCog, user, game: mg.XiDach) -> None:
        super().__init__(cog, user, timeout=120)
        self.game = game

    def embed(self, note: str = "") -> discord.Embed:
        g = self.game
        return discord.Embed(title="🃏 XÌ DÁCH", color=DARK, description=(
            f"{self.user.mention} cược **{g.bet}** xu. Bài bạn: **{g.total}** điểm ({len(g.player)} lá).\n"
            "Rút thêm hay dằn? Quá 21 là **quắc**. 5 lá mà ≤ 21 là **Ngũ Linh** (x3). Nhà Cái rút tới 17."
            + (f"\n\n{note}" if note else ""))).set_image(url="attachment://xidach.png")

    @discord.ui.button(label="Rút", emoji="🃏", style=discord.ButtonStyle.success)
    async def hit_btn(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        async with self.lock:
            if self.done or self.game.over:
                await it.response.defer()
                return
            c = self.game.hit()
            if self.game.over:
                await self.reveal(it)
                return
            png = art.png_bytes(mart2.png_xidach(self.game.player, self.game.dealer, True))
            await it.response.edit_message(embed=self.embed(f"Rút được **{mg.RANKS[c - 1]}**."),
                                           attachments=[_file(png, "xidach.png")], view=self)

    @discord.ui.button(label="Dằn", emoji="✋", style=discord.ButtonStyle.primary)
    async def stand_btn(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        async with self.lock:
            if self.done:
                await it.response.defer()
                return
            self.game.stand()
            await self.reveal(it)

    async def reveal(self, it: discord.Interaction | None, *, first: bool = False) -> None:
        """Nhà Cái lật bài (GIF) rồi hiện kết quả. it=None khi hết giờ."""
        g = self.game
        self.release()
        line = self.cog.settle(self.user, g.bet, g.paid)
        gif = await asyncio.to_thread(mart2.gif_xidach_reveal, g.player, g.dealer, g.result, g.paid > g.bet)
        head = discord.Embed(title="🃏 XÌ DÁCH", color=DARK,
                             description=f"{self.user.mention} dằn **{g.total}**. Nhà Cái lật bài...")
        head.set_image(url="attachment://xidach.gif")
        if it is None:
            msg = self.message
            if msg is None:
                return
            await msg.edit(embed=head, attachments=[_file(gif, "xidach.gif")], view=None)
        elif first:
            await it.response.send_message(embed=head, file=_file(gif, "xidach.gif"))
            msg = await it.original_response()
        else:
            await it.response.edit_message(embed=head, attachments=[_file(gif, "xidach.gif")], view=None)
            msg = self.message or await it.original_response()
        await asyncio.sleep(gif_seconds(gif) - 0.8)
        r = discord.Embed(title="🃏 XÌ DÁCH", color=GOLD if g.paid > g.bet else (DARK if g.paid else RED), description=(
            f"Bạn **{mg.hand_total(g.player)}** · Nhà Cái **{mg.hand_total(g.dealer)}** — **{g.result}**\n{line}"))
        r.set_image(url="attachment://xidach.gif")
        try:
            await msg.edit(embed=r)
        except discord.HTTPException:
            pass

    async def on_timeout(self) -> None:
        async with self.lock:
            if self.done:
                return
            self.game.stand()
            if self.message:
                await self.reveal(None)
            else:
                self.cog.settle(self.user, self.game.bet, self.game.paid)
                self.release()
