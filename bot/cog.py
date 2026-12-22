"""Lệnh /br: tạo phòng, vào phòng, bắt đầu, kho đồ, trạng thái, đầu hàng, thống kê."""
from __future__ import annotations

import asyncio
import io
import logging
import random
import re
from dataclasses import dataclass, field

import discord
from discord import app_commands
from discord.ext import commands

from game import progress, quests
from game.dealer import ALERT_NAMES, DEALER_ID, DEALER_NAME, DIFFICULTY, OPPONENT_NAMES, alert_level, line, training_info
from game.engine import ITEM_INFO, MYSTERY_TEXT, ROUND_EVENTS, Player
from game.skins import THEMED
from game.minigames import MAX_BET, MIN_BET, POT_FEE, pot_after_fee
from PIL import Image

from render import cards_art, music
from game.tournament import Tournament
from storage.stats import StatsDB

from .backup import BackupError, BackupInfo, DiscordBackup
from .emojis import EmojiBank
from .session import AFK_LIMIT, COLOR, COLOR_DARK, HURRY_AFTER, TURN_SECONDS, GameSession, send_inventory
from .voice import VoiceFx

log = logging.getLogger("banrui.cog")

# chế độ: (tối thiểu, tối đa, máu mặc định, tên hiển thị)
MODES = {
    "pvp": (2, 2, 4, "⚔️ PvP 1 đấu 1"),
    "multi": (2, 4, 3, "👥 Nhiều người (2–4)"),
    "solo": (1, 1, 4, "🎩 Solo với Nhà Cái"),
    "tournament": (2, 8, 3, "🏆 Giải đấu loại trực tiếp"),
}
LOBBY_TIMEOUT = 600


WEAPONS = {"bai": "🎴 Xấp bài", "sung6": "🔫 Ổ quay 6 viên", "sung5": "🔫 Ổ quay 5 viên",
           "ly": "🍷 Khay ly độc", "bom": "💣 Gỡ bom", "hop": "📦 Rương quỷ", "bong": "🎈 Chùm bóng bay",
           "banh": "🥠 Bánh may rủi"}


def weapon_kwargs(weapon: str) -> dict:
    if weapon.startswith("sung"):
        return {"skin": "sung", "chambers": int(weapon[4:] or 6)}
    if weapon in THEMED:
        return {"skin": weapon}
    return {"skin": "bai"}


@dataclass
class Lobby:
    channel_id: int
    host: discord.abc.User
    mode: str
    hp: int
    sound: bool
    players: list[discord.abc.User] = field(default_factory=list)
    difficulty: str = "thuong"
    bet: int = 0              # mỗi người góp bao nhiêu xu vào hũ (0 = không cược)
    weapon: str = "bai"       # "bai" | "sung6" | "sung5" | "ly" | "bom" | "hop"
    message: discord.Message | None = None
    expire_task: asyncio.Task | None = None

    @property
    def limits(self) -> tuple[int, int]:
        lo, hi, _, _ = MODES[self.mode]
        return lo, hi


class TournamentRun:
    def __init__(self, cog: "TableCog", channel: discord.abc.Messageable, members: dict[int, discord.abc.User],
                 hp: int, voice: VoiceFx | None, stakes: dict[int, int] | None = None, weapon: str = "bai") -> None:
        self.cog = cog
        self.weapon = weapon
        self.channel = channel
        self.members = members
        self.hp = hp
        self.voice = voice
        self.tour = Tournament([(uid, m.display_name) for uid, m in members.items()])
        self.match = None
        self.session: GameSession | None = None
        self.stakes = dict(stakes or {})

    def bracket_embed(self, title: str) -> discord.Embed:
        e = discord.Embed(title=f"🏆 {title}", description=self.tour.bracket_text()[:4000], color=COLOR_DARK)
        e.set_thumbnail(url="attachment://crown.png")
        return e

    async def advance(self) -> None:
        m = self.tour.next_match()
        if m is None:
            await self.crown()
            return
        self.match = m
        e = self.bracket_embed("BẢNG ĐẤU")
        e.add_field(name="Trận kế tiếp", value=f"**{m.a[1]}** ⚔️ **{m.b[1]}**  — bắt đầu sau vài giây...")
        await self.channel.send(embed=e, file=self.cog.emoji_file("br_crown", "crown.png"))
        await asyncio.sleep(5)
        players = [Player(m.a[0], m.a[1], self.hp), Player(m.b[0], m.b[1], self.hp)]  # type: ignore[index]
        rnd_no = len(self.tour.rounds)
        names = {1: "Chung kết", 2: "Bán kết", 4: "Tứ kết"}
        sub = names.get(len(self.tour.current_round), f"Vòng {rnd_no}")
        self.session = GameSession(self.cog, self.channel, players, self.members, mode="tournament",
                                   voice=self.voice, on_end=self.match_done, subtitle=sub,
                                   **weapon_kwargs(self.weapon))
        self.cog.sessions[self.channel.id] = self.session  # type: ignore[attr-defined]
        await self.session.start()

    async def match_done(self, winner: Player | None) -> None:
        if self.match is not None:
            wid = winner.id if winner else self.match.a[0]
            self.tour.report(self.match, wid)
        self.session = None
        await asyncio.sleep(4)
        await self.advance()

    async def crown(self) -> None:
        champ = self.tour.champion
        self.cog.tournaments.pop(self.channel.id, None)  # type: ignore[attr-defined]
        if self.voice:
            await self.voice.close()
        e = self.bracket_embed("GIẢI ĐẤU KẾT THÚC")
        if champ:
            stats = self.cog.stats
            stats.record_tournament(champ[0], champ[1], coins=progress.TOURNAMENT_PRIZE)
            quests.track(stats, champ[0], champ[1], getattr(getattr(self.channel, "guild", None), "id", None),
                         "tournament_won")
            got = stats.grant_title(champ[0], champ[1], "vo_dich")
            prize = f"{self.cog.emojis('br_coin')} +{progress.TOURNAMENT_PRIZE} xu"
            if got:
                t = progress.TITLES["vo_dich"]
                prize += f" · {self.cog.emojis(progress.TIERS[t.tier][1])} danh hiệu **{t.name}**"
            e.add_field(name="Nhà vô địch", value=f"{self.cog.emojis('br_crown')} <@{champ[0]}> — người duy nhất Nhà Cái phải cúi chào.\n{prize}")
        else:
            e.add_field(name="Nhà vô địch", value="Không ai. Bàn thắng tất cả.")
        pot_line = settle_pot(self.cog, self.stakes, champ[0] if champ else None,
                              self.members.get(champ[0]).display_name if champ and self.members.get(champ[0]) else "",
                              getattr(getattr(self.channel, "guild", None), "id", None))
        self.stakes = {}
        if pot_line:
            e.add_field(name="💰 Hũ cược", value=pot_line, inline=False)
        await self.channel.send(embed=e, file=self.cog.emoji_file("br_crown", "crown.png"))


def settle_pot(cog: "TableCog", stakes: dict[int, int], winner_id: int | None, winner_name: str,
               guild_id: int | None = None) -> str | None:
    """Trả hũ cược cho người thắng (trừ phí bàn). Không có người thắng là người -> trả lại xu cho mọi người."""
    pot = sum(stakes.values())
    if not pot:
        return None
    C = cog.emojis("br_coin")
    if winner_id is None or winner_id not in stakes:
        for uid, amt in stakes.items():
            cog.stats.add_coins(uid, "", amt)
        return f"{C} Không có người thắng — trả lại xu cược cho mọi người."
    net, fee = pot_after_fee(pot)
    cog.stats.win_pot(winner_id, winner_name, net)
    line = f"{C} <@{winner_id}> ăn trọn hũ **{net}** xu (hũ {pot}, phí bàn {fee})."
    done = quests.track(cog.stats, winner_id, winner_name, guild_id, "pot_won")
    if done:
        line += "\n" + quests.notice(done, cog.prefix_hint)
    for t in cog.unlock_titles(winner_id, winner_name):
        line += f"\n🎖️ Danh hiệu mới: {cog.title_label(t.id)}"
    return line


class LobbyView(discord.ui.View):
    def __init__(self, cog: "TableCog", lobby: Lobby) -> None:
        super().__init__(timeout=LOBBY_TIMEOUT)
        self.cog = cog
        self.lobby = lobby

    @discord.ui.button(label="Vào bàn", emoji="🪑", style=discord.ButtonStyle.success)
    async def join(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        msg = await self.cog.lobby_join(self.lobby, it.user)
        await it.response.send_message(msg, ephemeral=True)

    @discord.ui.button(label="Rời bàn", emoji="🚪", style=discord.ButtonStyle.secondary)
    async def leave(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        msg = await self.cog.lobby_leave(self.lobby, it.user)
        await it.response.send_message(msg, ephemeral=True)

    @discord.ui.button(label="Bắt đầu", emoji="🩸", style=discord.ButtonStyle.danger)
    async def start(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        err = await self.cog.lobby_start(self.lobby, it.user)
        if err:
            await it.response.send_message(err, ephemeral=True)
        else:
            await it.response.send_message("Cửa đã khoá. Ván đấu bắt đầu.", ephemeral=True)


class RestoreConfirm(discord.ui.View):
    def __init__(self, cog: "TableCog", target: BackupInfo, uid: int) -> None:
        super().__init__(timeout=60)
        self.cog = cog
        self.target = target
        self.uid = uid

    @discord.ui.button(label="Khôi phục", emoji="♻️", style=discord.ButtonStyle.danger)
    async def confirm(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        if it.user.id != self.uid:
            await it.response.send_message("Không phải nút của bạn.", ephemeral=True)
            return
        await it.response.edit_message(content="⏳ Đang sao lưu dữ liệu hiện tại rồi khôi phục...", view=None)
        bk = self.cog.backup
        assert bk is not None
        try:
            if self.cog.stats.row_count():
                await bk.backup("tự động trước khi khôi phục", skip_if_unchanged=True)
            rows = await bk.restore(self.target)
            await it.edit_original_response(content=f"✅ Đã khôi phục **{rows}** người chơi.")
        except BackupError as exc:
            await it.edit_original_response(content=f"❌ {exc}")
        self.stop()

    @discord.ui.button(label="Huỷ", style=discord.ButtonStyle.secondary)
    async def cancel(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        await it.response.edit_message(content="Đã huỷ.", view=None)
        self.stop()


class TableCog(commands.Cog):
    br = app_commands.Group(name="br", description="BÀN RỦI — trò chơi xác suất với Nhà Cái")

    def __init__(self, bot: commands.Bot, emojis: EmojiBank, stats: StatsDB,
                 backup: DiscordBackup | None = None) -> None:
        self.bot = bot
        self.emojis = emojis
        self.stats = stats
        self.backup = backup
        self.lobbies: dict[int, Lobby] = {}
        self.sessions: dict[int, GameSession] = {}
        self.tournaments: dict[int, TournamentRun] = {}

    # ------------------------------------------------------------ helpers
    def emoji_file(self, name: str, filename: str) -> discord.File:
        from bot.emojis import EMOJI_DIR
        return discord.File(EMOJI_DIR / f"{name}.png", filename=filename)

    def busy_here(self, channel_id: int) -> str | None:
        if channel_id in self.sessions or channel_id in self.tournaments:
            return "Kênh này đang có ván đấu. Dùng `/br status` để xem."
        if channel_id in self.lobbies:
            return "Kênh này đã có phòng chờ. Dùng `/br join` để vào."
        return None

    def session_closed(self, s: GameSession) -> None:
        for cid, sess in list(self.sessions.items()):
            if sess is s:
                del self.sessions[cid]

    def lobby_embed(self, lobby: Lobby) -> discord.Embed:
        lo, hi = lobby.limits
        name = MODES[lobby.mode][3]
        seats = "\n".join(f"🪑 {u.mention}" + (" *(chủ phòng)*" if u.id == lobby.host.id else "") for u in lobby.players)
        e = discord.Embed(
            title="🩸 BÀN RỦI — Phòng chờ",
            description=(f"{self.emojis('br_dealer')} *“{line('greet')}”*\n\n"
                         f"**Chế độ:** {name}\n**Sinh lực:** {self.emojis('br_hp') * lobby.hp}\n"
                         + (f"**Độ khó Nhà Cái:** {DIFFICULTY[lobby.difficulty][0]} — {DIFFICULTY[lobby.difficulty][1]}\n"
                            if lobby.mode == "solo" else "")
                         + (f"**💰 Cược:** {self.emojis('br_coin')} **{lobby.bet}** xu mỗi người · hũ hiện tại "
                            f"**{lobby.bet * len(lobby.players)}** xu (người thắng ăn hết, trừ {int(POT_FEE * 100)}% phí bàn)\n"
                            if lobby.bet else "")
                         + f"**Bàn chơi:** {WEAPONS[lobby.weapon]}\n"
                         + f"**Âm thanh voice:** {'bật 🔊' if lobby.sound else 'tắt'}\n\n"
                         f"**Ghế ({len(lobby.players)}/{hi}):**\n{seats or '—'}"),
            color=COLOR,
        )
        e.set_thumbnail(url="attachment://dealer.png")
        e.set_footer(text=f"Cần tối thiểu {lo} người • Chủ phòng bấm Bắt đầu • Phòng tự huỷ sau 10 phút")
        return e

    async def refresh_lobby(self, lobby: Lobby) -> None:
        if lobby.message:
            try:
                await lobby.message.edit(embed=self.lobby_embed(lobby))
            except discord.HTTPException:
                pass

    async def lobby_join(self, lobby: Lobby, user: discord.abc.User) -> str:
        if self.lobbies.get(lobby.channel_id) is not lobby:
            return "Phòng này không còn nữa."
        if any(u.id == user.id for u in lobby.players):
            return "Bạn đã ngồi sẵn rồi."
        if len(lobby.players) >= lobby.limits[1]:
            return "Bàn đã kín ghế."
        if lobby.bet and self.stats.coins(user.id) < lobby.bet:
            return f"Bàn này cược {lobby.bet} xu mỗi người, bạn chỉ có {self.stats.coins(user.id)}. `/br daily` để nhận xu."
        lobby.players.append(user)
        await self.refresh_lobby(lobby)
        return "🪑 Bạn đã ngồi vào bàn. Đừng nhìn vào mắt Nhà Cái."

    async def lobby_leave(self, lobby: Lobby, user: discord.abc.User) -> str:
        if self.lobbies.get(lobby.channel_id) is not lobby:
            return "Phòng này không còn nữa."
        if user.id == lobby.host.id:
            await self.cancel_lobby(lobby, "Chủ phòng đã rời đi. Phòng bị huỷ.")
            return "Bạn đã huỷ phòng."
        lobby.players = [u for u in lobby.players if u.id != user.id]
        await self.refresh_lobby(lobby)
        return "🚪 Bạn đã rời bàn."

    async def cancel_lobby(self, lobby: Lobby, reason: str) -> None:
        self.lobbies.pop(lobby.channel_id, None)
        if lobby.expire_task and lobby.expire_task is not asyncio.current_task():
            lobby.expire_task.cancel()
        if lobby.message:
            try:
                await lobby.message.edit(content=f"🕯️ {reason}", embed=None, view=None, attachments=[])
            except discord.HTTPException:
                pass

    async def _expire(self, lobby: Lobby) -> None:
        await asyncio.sleep(LOBBY_TIMEOUT)
        if self.lobbies.get(lobby.channel_id) is lobby:
            await self.cancel_lobby(lobby, "Không ai đến. Ngọn nến đã tắt, phòng bị huỷ.")

    async def lobby_start(self, lobby: Lobby, user: discord.abc.User) -> str | None:
        if self.lobbies.get(lobby.channel_id) is not lobby:
            return "Phòng này không còn nữa."
        if user.id != lobby.host.id:
            return "Chỉ chủ phòng mới được bắt đầu."
        lo, _ = lobby.limits
        if len(lobby.players) < lo:
            return f"Cần ít nhất {lo} người để bắt đầu."
        stakes: dict[int, int] = {}
        if lobby.bet:  # giữ xu cược của mọi người trước khi chia bài
            broke = []
            for u in lobby.players:
                if self.stats.spend(u.id, lobby.bet):
                    stakes[u.id] = lobby.bet
                else:
                    broke.append(u)
            if broke:
                for uid, amt in stakes.items():
                    self.stats.add_coins(uid, "", amt)
                lobby.players = [u for u in lobby.players if u not in broke]
                await self.refresh_lobby(lobby)
                return (f"{', '.join(u.display_name for u in broke)} không còn đủ {lobby.bet} xu nên bị mời khỏi bàn. "
                        "Bấm Bắt đầu lại nhé.")
        self.lobbies.pop(lobby.channel_id, None)
        if lobby.expire_task:
            lobby.expire_task.cancel()
        if lobby.message:
            try:
                await lobby.message.edit(view=None)
            except discord.HTTPException:
                pass
        channel = self.bot.get_channel(lobby.channel_id) or await self.bot.fetch_channel(lobby.channel_id)
        voice = await VoiceFx.connect(lobby.host) if lobby.sound else None
        members = {u.id: u for u in lobby.players}
        if lobby.mode == "tournament":
            run = TournamentRun(self, channel, members, lobby.hp, voice, stakes, lobby.weapon)  # type: ignore[arg-type]
            self.tournaments[lobby.channel_id] = run
            asyncio.create_task(self._safe(run.advance(), lobby.channel_id))
            return None
        players = [Player(u.id, u.display_name, lobby.hp) for u in lobby.players]
        if lobby.mode == "solo":
            players.append(Player(DEALER_ID, DEALER_NAME, lobby.hp, is_ai=True))
        random.shuffle(players)
        s = GameSession(self, channel, players, members, mode=lobby.mode, voice=voice,  # type: ignore[arg-type]
                        difficulty=lobby.difficulty, stakes=stakes, **weapon_kwargs(lobby.weapon))
        self.sessions[lobby.channel_id] = s
        asyncio.create_task(self._safe(s.start(), lobby.channel_id))
        return None

    async def _safe(self, coro, channel_id: int) -> None:
        try:
            await coro
        except Exception:
            log.exception("Ván đấu ở kênh %s gặp lỗi", channel_id)
            s = self.sessions.pop(channel_id, None)
            t = self.tournaments.pop(channel_id, None)
            for holder in (s, t):  # ván hỏng -> trả lại xu cược
                if holder is not None and getattr(holder, "stakes", None):
                    for uid, amt in holder.stakes.items():
                        self.stats.add_coins(uid, "", amt)
                    holder.stakes = {}

    @property
    def prefix_hint(self) -> str:
        p = getattr(self.bot, "prefix", "t")
        return f"{p}br" if p else "/br"

    def find_session(self, it: discord.Interaction) -> GameSession | None:
        return self.sessions.get(it.channel_id or 0)

    # ------------------------------------------------------------ commands
    @br.command(name="create", description="Tạo phòng chơi mới trong kênh này")
    @app_commands.describe(che_do="Chế độ chơi", mau="Số sinh lực mỗi người (2–6)",
                           am_thanh="Bot vào kênh voice của bạn để phát nhạc nền + hiệu ứng",
                           do_kho="Độ khó Nhà Cái (chỉ chế độ solo) — khó hơn thưởng nhiều xu hơn",
                           cuoc="Mỗi người góp bao nhiêu xu vào hũ — người thắng ăn hết (không dùng cho solo)",
                           ban="Kiểu bàn: xấp bài, ổ quay 5/6 viên, ly độc, gỡ bom, rương quỷ, bóng bay, bánh may rủi")
    @app_commands.choices(che_do=[app_commands.Choice(name=v[3], value=k) for k, v in MODES.items()],
                          do_kho=[app_commands.Choice(name=f"{v[0]} (xu x{v[2]:g})", value=k) for k, v in DIFFICULTY.items()],
                          ban=[app_commands.Choice(name=v, value=k) for k, v in WEAPONS.items()])
    async def create(self, it: discord.Interaction, che_do: app_commands.Choice[str], mau: app_commands.Range[int, 2, 6] | None = None,
                     am_thanh: bool = False, do_kho: app_commands.Choice[str] | None = None,
                     cuoc: app_commands.Range[int, 0, MAX_BET] = 0, ban: app_commands.Choice[str] | None = None) -> None:
        if it.channel_id is None:
            return
        err = self.busy_here(it.channel_id)
        if err:
            await it.response.send_message(err, ephemeral=True)
            return
        mode = che_do.value
        if cuoc and mode == "solo":
            await it.response.send_message("Cược xu là giữa người chơi với nhau — chế độ solo không cược được. "
                                           "Muốn chơi với Nhà Cái thì thử `/mg` (mini game).", ephemeral=True)
            return
        if cuoc and cuoc < MIN_BET:
            await it.response.send_message(f"Cược tối thiểu {MIN_BET} xu.", ephemeral=True)
            return
        if cuoc and self.stats.coins(it.user.id) < cuoc:
            await it.response.send_message(f"Bạn chỉ có {self.stats.coins(it.user.id)} xu, không đủ cược {cuoc}.", ephemeral=True)
            return
        lobby = Lobby(it.channel_id, it.user, mode, mau or MODES[mode][2], am_thanh, [it.user],
                      difficulty=do_kho.value if do_kho else "thuong", bet=cuoc or 0,
                      weapon=ban.value if ban else "bai")
        self.lobbies[it.channel_id] = lobby
        if mode == "solo":
            await it.response.send_message(f"{self.emojis('br_dealer')} *Nhà Cái kéo ghế đối diện cho bạn...* "
                                           f"(độ khó {DIFFICULTY[lobby.difficulty][0]})")
            lobby.message = None
            err2 = await self.lobby_start(lobby, it.user)
            if err2:
                await it.followup.send(err2, ephemeral=True)
            return
        await it.response.send_message(embed=self.lobby_embed(lobby), view=LobbyView(self, lobby),
                                       file=self.emoji_file("br_dealer", "dealer.png"))
        msg = await it.original_response()
        # tin nhắn webhook của interaction hết hạn sau 15 phút -> lấy bản tin nhắn kênh để sửa lâu dài
        try:
            lobby.message = await it.channel.fetch_message(msg.id)  # type: ignore[union-attr]
        except discord.HTTPException:
            lobby.message = msg
        lobby.expire_task = asyncio.create_task(self._expire(lobby))

    @br.command(name="join", description="Vào phòng chờ trong kênh này")
    async def join(self, it: discord.Interaction) -> None:
        lobby = self.lobbies.get(it.channel_id or 0)
        if not lobby:
            await it.response.send_message("Kênh này chưa có phòng. Tạo bằng `/br create`.", ephemeral=True)
            return
        await it.response.send_message(await self.lobby_join(lobby, it.user), ephemeral=True)

    @br.command(name="leave", description="Rời phòng chờ (chủ phòng rời = huỷ phòng)")
    async def leave(self, it: discord.Interaction) -> None:
        lobby = self.lobbies.get(it.channel_id or 0)
        if not lobby:
            await it.response.send_message("Không có phòng chờ nào ở đây.", ephemeral=True)
            return
        await it.response.send_message(await self.lobby_leave(lobby, it.user), ephemeral=True)

    @br.command(name="start", description="Bắt đầu ván (chỉ chủ phòng)")
    async def start(self, it: discord.Interaction) -> None:
        lobby = self.lobbies.get(it.channel_id or 0)
        if not lobby:
            await it.response.send_message("Không có phòng chờ nào ở đây.", ephemeral=True)
            return
        await it.response.defer(ephemeral=True)
        err = await self.lobby_start(lobby, it.user)
        await it.followup.send(err or "🩸 Cửa đã khoá. Ván đấu bắt đầu.", ephemeral=True)

    @br.command(name="inventory", description="Xem và dùng vật phẩm của bạn")
    async def inventory(self, it: discord.Interaction) -> None:
        s = self.find_session(it)
        if not s or not s.is_player(it.user.id):
            await it.response.send_message("Bạn không ở trong ván nào tại kênh này.", ephemeral=True)
            return
        await send_inventory(it, s)

    @br.command(name="status", description="Xem trạng thái bàn chơi")
    async def status(self, it: discord.Interaction) -> None:
        cid = it.channel_id or 0
        s = self.sessions.get(cid)
        if s:
            await it.response.defer(ephemeral=True)
            f = await s.board_file()
            e = s.build_embed(s.banner or "Ván đang diễn ra.", "board.png", show_timer=True)
            await it.followup.send(embed=e, file=f, ephemeral=True)
            return
        run = self.tournaments.get(cid)
        if run:
            await it.response.send_message(embed=run.bracket_embed("BẢNG ĐẤU"), file=self.emoji_file("br_crown", "crown.png"), ephemeral=True)
            return
        lobby = self.lobbies.get(cid)
        if lobby:
            await it.response.send_message(embed=self.lobby_embed(lobby), file=self.emoji_file("br_dealer", "dealer.png"), ephemeral=True)
            return
        await it.response.send_message("Bàn trống. Tạo ván bằng `/br create`.", ephemeral=True)

    @br.command(name="surrender", description="Đầu hàng ván hiện tại")
    async def surrender(self, it: discord.Interaction) -> None:
        cid = it.channel_id or 0
        s = self.sessions.get(cid)
        run = self.tournaments.get(cid)
        if s and s.is_player(it.user.id):
            await it.response.send_message("🏳️ Bạn đặt lá bài xuống và đứng dậy...", ephemeral=True)
            if not await s.surrender(it.user.id):
                await it.followup.send("Bạn đã rời bàn từ trước rồi.", ephemeral=True)
            return
        if run and it.user.id in run.members:
            run.tour.withdraw(it.user.id)
            await it.response.send_message("🏳️ Bạn đã rút khỏi giải. Trận tiếp theo của bạn sẽ bị xử thua.", ephemeral=True)
            return
        await it.response.send_message("Bạn không ở trong ván nào tại kênh này.", ephemeral=True)

    @br.command(name="stats", description="Thống kê người chơi + bảng xếp hạng")
    @app_commands.describe(nguoi_choi="Xem thống kê của ai (bỏ trống = bạn)", bang="Xếp hạng theo")
    @app_commands.choices(bang=[app_commands.Choice(name="🏆 Số trận thắng", value="wins"),
                                app_commands.Choice(name="🪙 Xu", value="coins")])
    async def stats_cmd(self, it: discord.Interaction, nguoi_choi: discord.User | None = None,
                        bang: app_commands.Choice[str] | None = None) -> None:
        user = nguoi_choi or it.user
        st = self.stats.get(user.id)
        e = discord.Embed(title=f"📊 Hồ sơ của {user.display_name}", color=COLOR)
        card: discord.File | None = None
        if not st:
            e.description = "Chưa từng ngồi vào bàn. Nhà Cái vẫn đang chờ."
            e.set_thumbnail(url=user.display_avatar.url)
        else:
            await it.response.defer(thinking=True)
            card = await self.profile_card(user, st)
            e.set_image(url="attachment://profile.png")
            e.description = (f"Thua {st['reds_taken']} lá đỏ · dùng {st['items_used']} vật phẩm · "
                             f"{st.get('surrenders', 0)} lần đầu hàng")
        top = self.stats.top(5, by=bang.value if bang else "wins")
        if top:
            medals = ["🥇", "🥈", "🥉", "4.", "5."]
            if bang and bang.value == "coins":
                rows = [f"{medals[i]} **{r['name']}** — {self.emojis('br_coin')} {r['coins']} xu" for i, r in enumerate(top)]
            else:
                rows = [f"{medals[i]} **{r['name']}** — {r['wins']} thắng / {r['games']} ván" for i, r in enumerate(top)]
            e.add_field(name="🏆 Bảng xếp hạng" + (" (giàu nhất)" if bang and bang.value == "coins" else ""),
                        inline=False, value="\n".join(rows))
        if card is not None:
            await it.followup.send(embed=e, file=card)
        else:
            await it.response.send_message(embed=e)

    async def profile_card(self, user: discord.abc.User, st: dict) -> discord.File:
        avatar = None
        try:
            data = await user.display_avatar.replace(size=128, static_format="png").read()
            avatar = Image.open(io.BytesIO(data)).convert("RGBA")
        except Exception:  # noqa: BLE001 — avatar chỉ để trang trí
            pass
        t = progress.TITLES.get(st.get("title") or "")
        rank = next((i + 1 for i, r in enumerate(self.stats.top(10, by="coins")) if r.get("user_id") == user.id), None)
        pd = cards_art.ProfileData(user.display_name, avatar, t.name if t else "", t.tier if t else "", st,
                                   len(self.stats.owned_titles(user.id)), len(progress.TITLES), rank)
        png = await asyncio.to_thread(cards_art.render_profile, pd)
        return discord.File(io.BytesIO(png), filename="profile.png")

    @br.command(name="backupdb", description="Sao lưu / khôi phục dữ liệu thống kê qua kênh Discord (admin)")
    @app_commands.describe(hanh_dong="Việc cần làm", ma_tin_nhan="ID tin nhắn sao lưu muốn khôi phục (bỏ trống = bản mới nhất)")
    @app_commands.choices(hanh_dong=[
        app_commands.Choice(name="💾 Sao lưu ngay", value="backup"),
        app_commands.Choice(name="📋 Danh sách bản sao lưu", value="list"),
        app_commands.Choice(name="♻️ Khôi phục (chỉ chủ bot)", value="restore"),
    ])
    async def backupdb(self, it: discord.Interaction, hanh_dong: app_commands.Choice[str], ma_tin_nhan: str | None = None) -> None:
        is_owner = await self.bot.is_owner(it.user)
        perms = getattr(it.user, "guild_permissions", None)
        if not (is_owner or (perms and perms.administrator)):
            await it.response.send_message("Chỉ admin server hoặc chủ bot mới dùng được lệnh này.", ephemeral=True)
            return
        if not self.backup:
            await it.response.send_message("Chưa bật sao lưu. Đặt `BACKUP_CHANNEL_ID` trong file `.env` rồi khởi động lại bot.", ephemeral=True)
            return
        await it.response.defer(ephemeral=True, thinking=True)
        try:
            if hanh_dong.value == "backup":
                info = await self.backup.backup(f"thủ công bởi {it.user}")
                assert info is not None
                await it.followup.send(f"💾 Đã sao lưu **{info.rows}** người chơi → {info.message.jump_url}", ephemeral=True)
            elif hanh_dong.value == "list":
                items = await self.backup.list_backups()
                if not items:
                    await it.followup.send("Chưa có bản sao lưu nào trong kênh.", ephemeral=True)
                    return
                lines = [f"`{b.message.id}` · <t:{int(b.when.timestamp())}:f> · {b.rows} người chơi · [mở]({b.message.jump_url})"
                         for b in items[:15]]
                e = discord.Embed(title="💾 Bản sao lưu (mới nhất trước)", description="\n".join(lines), color=COLOR_DARK)
                e.set_footer(text=f"Tự động mỗi {self.backup._loop.minutes:g} phút khi có thay đổi • Giữ {self.backup.keep} bản")
                await it.followup.send(embed=e, ephemeral=True)
            else:
                if not is_owner:
                    await it.followup.send("Khôi phục sẽ ghi đè toàn bộ dữ liệu — chỉ chủ bot được làm.", ephemeral=True)
                    return
                items = await self.backup.list_backups()
                target = items[0] if items and not ma_tin_nhan else next((b for b in items if str(b.message.id) == (ma_tin_nhan or "").strip()), None)
                if not target:
                    await it.followup.send("Không tìm thấy bản sao lưu đó.", ephemeral=True)
                    return
                await it.followup.send(
                    f"⚠️ Khôi phục bản <t:{int(target.when.timestamp())}:f> ({target.rows} người chơi)?\n"
                    f"Dữ liệu hiện tại ({self.stats.row_count()} người chơi) sẽ bị **ghi đè**. "
                    "Bot sẽ tự sao lưu dữ liệu hiện tại trước khi khôi phục.",
                    view=RestoreConfirm(self, target, it.user.id), ephemeral=True)
        except BackupError as exc:
            await it.followup.send(f"❌ {exc}", ephemeral=True)

    # ------------------------------------------------------------ xu, danh hiệu, cửa hàng, nhạc
    def title_label(self, title_id: str) -> str:
        t = progress.TITLES.get(title_id)
        return f"{self.emojis(progress.TIERS[t.tier][1])} **{t.name}**" if t else ""

    def unlock_titles(self, uid: int, name: str) -> list[progress.Title]:
        st = self.stats.get(uid)
        if not st:
            return []
        got = progress.new_unlocks(st, self.stats.owned_titles(uid))
        for t in got:
            self.stats.grant_title(uid, name, t.id)
        return got

    def item_fields(self) -> list[tuple[str, str]]:
        E = self.emojis
        rows = [f"{E(f'br_{k.value}')} **{name}** — {desc}" for k, (_, name, desc) in ITEM_INFO.items()]
        half = (len(rows) + 1) // 2
        return [("🎒 Vật phẩm", "\n".join(rows[:half])[:1024]), ("🎒 Vật phẩm (tiếp)", "\n".join(rows[half:])[:1024])]

    @staticmethod
    def find_title(query: str) -> progress.Title | None:
        q = query.strip().lower()
        for t in progress.TITLES.values():
            if q in (t.id, t.name.lower()):
                return t
        return None

    @br.command(name="daily", description="Điểm danh mỗi ngày nhận xu (liên tiếp nhiều ngày thưởng càng lớn)")
    async def daily(self, it: discord.Interaction) -> None:
        ok, gain, streak = self.stats.claim_daily(it.user.id, it.user.display_name,
                                                  progress.DAILY_COINS, progress.DAILY_STREAK_BONUS)
        C = self.emojis("br_coin")
        if not ok:
            await it.response.send_message(f"Hôm nay bạn đã điểm danh rồi ({streak} ngày liên tiếp). Mai quay lại nhé — Nhà Cái nhớ mặt bạn.",
                                           ephemeral=True)
            return
        done = quests.track(self.stats, it.user.id, it.user.display_name, it.guild_id, "daily")
        extra = ("\n" + quests.notice(done, self.prefix_hint)) if done else \
            f"\n📜 Nhiệm vụ hôm nay: `{self.prefix_hint} nv`"
        await it.response.send_message(
            f"{C} {it.user.mention} nhận **{gain}** xu · chuỗi điểm danh **{streak}** ngày · "
            f"ví: **{self.stats.coins(it.user.id)}** xu{extra}")

    @br.command(name="danhhieu", description="Xem / đeo danh hiệu")
    @app_commands.describe(deo="Mã hoặc tên danh hiệu muốn đeo (bỏ trống = xem danh sách)")
    async def titles(self, it: discord.Interaction, deo: str | None = None) -> None:
        owned = self.stats.owned_titles(it.user.id)
        if deo:
            t = self.find_title(deo)
            if not t:
                await it.response.send_message("Không có danh hiệu đó. Gõ lệnh không kèm tên để xem danh sách.", ephemeral=True)
                return
            if t.id not in owned:
                await it.response.send_message(f"Bạn chưa có **{t.name}** — {t.how}.", ephemeral=True)
                return
            self.stats.set_title(it.user.id, t.id)
            await it.response.send_message(f"Đã đeo {self.title_label(t.id)}. Nó sẽ hiện cạnh tên bạn trên bàn chơi.")
            return
        cur = self.stats.title(it.user.id)
        e = discord.Embed(title=f"🎖️ Danh hiệu — {it.user.display_name}", color=COLOR_DARK,
                          description=f"Đang đeo: {self.title_label(cur) or '—'}\nĐã có **{len(owned)}/{len(progress.TITLES)}**")
        for tier, (tname, emo) in progress.TIERS.items():
            rows = []
            for t in progress.TITLES.values():
                if t.tier != tier:
                    continue
                mark = "✅" if t.id in owned else "🔒"
                cost = f" · {self.emojis('br_coin')} {t.price}" if t.price else ""
                rows.append(f"{mark} **{t.name}** `{t.id}` — {t.how}{cost}")
            if rows:
                e.add_field(name=f"{self.emojis(emo)} {tname}", value="\n".join(rows)[:1024], inline=False)
        e.set_footer(text="Đeo: /br danhhieu deo:<mã> • tbr danhhieu <mã>")
        await it.response.send_message(embed=e, ephemeral=True)

    @br.command(name="shop", description="Cửa hàng danh hiệu — tiêu xu thắng được")
    @app_commands.describe(mua="Mã danh hiệu muốn mua (bỏ trống = xem hàng)")
    async def shop(self, it: discord.Interaction, mua: str | None = None) -> None:
        C = self.emojis("br_coin")
        if mua:
            t = self.find_title(mua)
            if not t or not t.price:
                await it.response.send_message("Món đó không bán. Gõ lệnh không kèm tên để xem hàng.", ephemeral=True)
                return
            if t.id in self.stats.owned_titles(it.user.id):
                await it.response.send_message(f"Bạn đã có **{t.name}** rồi.", ephemeral=True)
                return
            if not self.stats.spend(it.user.id, t.price):
                await it.response.send_message(f"Không đủ xu: cần {C} {t.price}, bạn có {self.stats.coins(it.user.id)}.", ephemeral=True)
                return
            self.stats.grant_title(it.user.id, it.user.display_name, t.id)
            self.stats.set_title(it.user.id, t.id)
            await it.response.send_message(f"🛒 {it.user.mention} đã mua và đeo {self.title_label(t.id)}. "
                                           f"Nhà Cái gật đầu, đếm tiền chậm rãi.")
            return
        e = discord.Embed(title="🛒 Cửa hàng của Nhà Cái", color=0xD4A017,
                          description=f"Ví của bạn: {C} **{self.stats.coins(it.user.id)}** xu")
        owned = self.stats.owned_titles(it.user.id)
        for t in progress.shop_items():
            e.add_field(name=f"{self.emojis(progress.TIERS[t.tier][1])} {t.name}",
                        value=f"{C} {t.price} · mã `{t.id}`" + (" · ✅ đã có" if t.id in owned else ""), inline=False)
        e.set_footer(text="Mua: /br shop mua:<mã> • tbr mua <mã> • Kiếm xu: thắng ván, /br daily")
        await it.response.send_message(embed=e)

    @br.command(name="nhacai", description="Hồ sơ Nhà Cái: đã huấn luyện bao nhiêu ván, và nó nhớ gì về bạn")
    async def nhacai(self, it: discord.Interaction) -> None:
        info = training_info()
        E = self.emojis
        e = discord.Embed(title="🎩 Hồ sơ Nhà Cái", color=COLOR_DARK,
                          description=f"{E('br_dealer')} *“{line('greet')}”*")
        games = info.get("games_played", 0)
        rates = info.get("win_rates", {})
        if rates:
            rows = [f"{OPPONENT_NAMES.get(k, k)}: **{v:.0%}**" for k, v in rates.items()]
            e.add_field(name=f"🧠 Đã tự đấu {games:,} ván".replace(",", "."), inline=False,
                        value="Tỉ lệ thắng (độ khó Thường) khi gặp:\n" + "\n".join(rows))
        prof = self.stats.dealer_profile(it.user.id)
        recent = prof.recent[-10:]
        if recent:
            marks = "".join("🟩" if c == "W" else "🟥" for c in recent)
            lvl = alert_level(recent)
            mood = ALERT_NAMES[lvl] or "😐 Bình thường"
            e.add_field(name=f"👁 Nó nhớ về {it.user.display_name}", inline=False, value=(
                f"10 ván gần nhất (🟩 bạn thắng): {marks}\n"
                f"Thái độ với bạn: **{mood}**\n"
                f"Khi chưa chắc màu, bạn ném về nó **{prof.aggression:.0%}** số lần"
                + (" — nó sẽ đeo bùa sớm hơn." if prof.aggression >= 0.6 else ".")))
        else:
            e.add_field(name="👁 Nó nhớ về bạn", value="Chưa đấu với Nhà Cái lần nào. `tbr tao solo` để ngồi vào bàn.", inline=False)
        e.add_field(name="Độ khó", inline=False,
                    value="\n".join(f"{v[0]} — {v[1]}" for v in DIFFICULTY.values()))
        e.set_thumbnail(url="attachment://dealer.png")
        await it.response.send_message(embed=e, file=self.emoji_file("br_dealer", "dealer.png"))

    @br.command(name="nhac", description="Nghe nhạc nền của BÀN RỦI (bot tự soạn)")
    @app_commands.describe(bai="Bản nhạc")
    @app_commands.choices(bai=[app_commands.Choice(name=v, value=k) for k, v in music.TRACKS.items()])
    async def nhac(self, it: discord.Interaction, bai: app_commands.Choice[str] | None = None) -> None:
        name = bai.value if bai else "theme"
        await it.response.defer(thinking=True)
        data = await asyncio.to_thread(music.wav_bytes, name, 22050)
        await it.followup.send(f"🎵 **{music.TRACKS[name]}** — nhạc tự soạn bằng code. "
                               "Bật `am_thanh` khi tạo phòng để nghe trong kênh voice suốt ván.",
                               file=discord.File(io.BytesIO(data), filename=f"banrui_{name}.wav"))

    @br.command(name="help", description="Luật chơi BÀN RỦI")
    async def help(self, it: discord.Interaction) -> None:
        E = self.emojis
        e = discord.Embed(title="🩸 BÀN RỦI — Luật chơi", color=COLOR, description=(
            f"Mỗi vòng, Nhà Cái nạp một xấp bài úp gồm {E('br_red')} **ĐỎ** (lời nguyền) và {E('br_black')} **ĐEN** (lá trống). "
            "Số lượng mỗi màu được cho biết lúc nạp — rồi bài bị xáo.\n\n"
            "Tới lượt, bạn lật lá trên cùng và **chọn hướng nó về ai**:\n"
            f"• Về **đối thủ**: ĐỎ → họ mất {E('br_hp')}. ĐEN → không gì xảy ra, hết lượt.\n"
            f"• Về **chính mình**: ĐỎ → bạn mất {E('br_hp')}. ĐEN → an toàn **và được đi tiếp**.\n\n"
            "Hết bài → vòng mới, mỗi người nhận thêm 2 vật phẩm. Người cuối cùng còn sinh lực thắng.\n"
            f"Mỗi lượt có {TURN_SECONDS}s. Không quyết định thì **lượt bị huỷ**, bài chuyển cho người kế tiếp; "
            f"sau {HURRY_AFTER}s người đang chờ cũng có thể bấm **⏭️ Bỏ lượt người đang treo**. "
            f"Treo {AFK_LIMIT} lượt liền sẽ bị **xử THUA**.\n"
            "Nhà Cái **nhớ mặt** người chơi: ai hay thắng nó thì lần sau nó cảnh giác hơn (ít sơ suất, thêm đồ, thêm máu) "
            "— nhưng thắng được thì nhiều xu hơn."))
        for name_, part in self.item_fields():
            e.add_field(name=name_, inline=False, value=part)
        e.add_field(name="🃏 Hiệu ứng lá bí ẩn", inline=False, value=" · ".join(
            m.group(0) for v in MYSTERY_TEXT.values() if (m := re.match(r"\S+ \*\*[^*]+\*\*", v))))
        e.add_field(name="🌒 Sự kiện vòng (từ vòng 2)", inline=False, value="\n".join(
            f"**{v[0]}** — {v[1]}" for v in ROUND_EVENTS.values())[:1024])
        e.add_field(name="🪙 Thắng được gì?", inline=False, value=(
            "Mỗi ván: xu, chuỗi thắng, thưởng thắng tuyệt đối / ngàn cân treo sợi tóc. "
            "Đấu Nhà Cái độ khó cao được nhân xu. Mở khoá **danh hiệu** hiện trên bàn chơi, "
            "mua danh hiệu hiếm ở cửa hàng. Lệnh: `/br daily`, `/br danhhieu`, `/br shop`, `/br nhac`."))
        e.set_thumbnail(url="attachment://dealer.png")
        e.set_footer(text="Trò chơi xác suất giả tưởng. Không có tiền cược thật.")
        await it.response.send_message(embed=e, file=self.emoji_file("br_dealer", "dealer.png"), ephemeral=True)


__all__ = ["TableCog", "MODES"]
