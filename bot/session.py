"""Một ván chơi đang diễn ra trong một kênh: hoạt cảnh, nút bấm, hẹn giờ, lượt của Nhà Cái."""
from __future__ import annotations

import asyncio
import functools
import io
import json
import logging
import random
import time
from typing import TYPE_CHECKING, Awaitable, Callable

import discord
from PIL import Image

from game import progress, quests
from game.dealer import ALERT_NAMES, DEALER_ID, DIFFICULTY, LINES, DealerBrain, line
from game.skins import CHAMBER_OPTIONS, SKINS
from game.engine import ITEM_INFO, ROUND_EVENTS, Card, FlipResult, Game, GameError, Item, ItemResult, Player, RoundInfo
from render import art, gun_art, theme_art

from .voice import VoiceFx

if TYPE_CHECKING:
    from .cog import TableCog

log = logging.getLogger("banrui.session")

GIF_DIR = art.ROOT / "assets" / "gifs"
GIF_META: dict[str, dict] = json.loads((GIF_DIR / "meta.json").read_text()) if (GIF_DIR / "meta.json").exists() else {}
COLOR = 0x9B0E16
COLOR_DARK = 0x1A0A0B
TURN_SECONDS = 60   # thời gian mỗi lượt
HURRY_AFTER = 30    # sau chừng này giây, người đang chờ được bấm "Bỏ lượt" người đang treo
AFK_LIMIT = 2       # treo/bị huỷ lượt chừng này lần liền -> bị xử THUA


def gif_file(name: str, as_name: str | None = None) -> discord.File:
    return discord.File(GIF_DIR / name, filename=as_name or name)


class GameSession:
    def __init__(
        self,
        cog: "TableCog",
        channel: discord.abc.Messageable,
        players: list[Player],
        members: dict[int, discord.abc.User],
        *,
        mode: str,
        voice: VoiceFx | None = None,
        on_end: Callable[[Player | None], Awaitable[None]] | None = None,
        subtitle: str = "",
        difficulty: str = "thuong",
        stakes: dict[int, int] | None = None,
        skin: str = "bai",
        chambers: int = 6,
    ) -> None:
        self.cog = cog
        self.channel = channel
        self.members = members
        self.mode = mode
        self.voice = voice
        self.on_end = on_end
        self.subtitle = subtitle
        self.rng = random.Random()
        self.difficulty = difficulty if difficulty in DIFFICULTY else "thuong"
        self.stakes = dict(stakes or {})  # xu cược đang giữ: uid -> số xu
        self.skin = SKINS.get(skin, SKINS["bai"])
        self.chambers = chambers if chambers in CHAMBER_OPTIONS else 6
        self.tiers: dict[int, str] = {}
        # Nhà Cái nhớ mặt người chơi: ai hay thắng nó thì nó nghiêm túc hơn
        self.alert = 0
        aggression = 0.5
        if any(p.is_ai for p in players):
            humans = [p for p in players if not p.is_ai]
            profiles = [cog.stats.dealer_profile(p.id) for p in humans]
            if profiles:
                self.alert = max(pr.alert for pr in profiles)
                aggression = sum(pr.aggression for pr in profiles) / len(profiles)
        self.unsure: dict[int, list[int]] = {}  # pid -> [số lần ném đối thủ, tổng] khi chưa chắc màu
        for p in players:
            if p.is_ai and self.difficulty == "acmong":
                p.max_hp += 1
                p.hp = p.max_hp
                p.bonus_items = 1
            if p.is_ai and self.alert >= 2:
                p.bonus_items += 1
            if p.is_ai and self.alert >= 3:
                p.max_hp += 1
                p.hp = p.max_hp
            if not p.is_ai:
                tid = cog.stats.title(p.id)
                if tid in progress.TITLES:
                    p.title = progress.TITLES[tid].name
                    self.tiers[p.id] = progress.TITLES[tid].tier
        if self.skin.key == "sung":  # ổ quay: mỗi vòng nạp đúng số ngăn
            self.game = Game(players, rng=self.rng, min_cards=self.chambers, max_cards=self.chambers)
        else:
            self.game = Game(players, rng=self.rng)
        self.brain = DealerBrain(self.rng, level=self.difficulty, alert=self.alert,
                                 aggression=aggression) if any(p.is_ai for p in players) else None
        self.message: discord.Message | None = None
        self.lock = asyncio.Lock()
        self.busy = False
        self.deadline = 0.0
        self.turn_started = 0.0
        self.timer: asyncio.Task | None = None
        self.ai_task: asyncio.Task | None = None
        self.banner = ""
        self.quote = ""
        self.afk: dict[int, int] = {}
        self.avatars: dict[int, Image.Image] = {}
        self.closed = False

    # ------------------------------------------------------------ helpers
    def gif(self, name: str) -> str:
        """Tên GIF theo kiểu bàn (bàn súng dùng gun_*, ly độc dùng ly_*...)."""
        pre = self.skin.gif_prefix or ("gun_" if self.skin.key == "sung" else "")
        if pre and (name == "suspense.gif" or name.startswith("reveal_")):
            alt = pre + name
            if (GIF_DIR / alt).exists():
                return alt
        return name

    @property
    def E(self):
        return self.cog.emojis

    def is_player(self, uid: int) -> bool:
        return any(p.id == uid for p in self.game.players)

    def sfx(self, name: str, delay: float = 0.0) -> None:
        if not self.voice:
            return
        if delay:
            asyncio.get_running_loop().call_later(delay, self.voice.play, name)
        else:
            self.voice.play(name)

    def set_music(self, name: str | None, *, loop: bool = True) -> None:
        if self.voice:
            self.voice.music(name, loop=loop)

    def update_music(self) -> None:
        """Nhạc căng thẳng khi có người chỉ còn 1 ❤."""
        if not self.voice or self.game.ended:
            return
        critical = any(p.hp == 1 for p in self.game.alive_players)
        self.set_music("tension" if critical else "theme")

    async def _load_avatars(self) -> None:
        for p in self.game.players:
            m = self.members.get(p.id)
            if not m or p.is_ai:
                continue
            try:
                data = await m.display_avatar.replace(size=64, static_format="png").read()
                self.avatars[p.id] = Image.open(io.BytesIO(data)).convert("RGBA")
            except Exception:  # noqa: BLE001 — avatar chỉ để trang trí
                pass

    def hp_bar(self, p: Player) -> str:
        return self.E("br_hp") * p.hp + self.E("br_hp_empty") * (p.max_hp - p.hp)

    def items_str(self, p: Player) -> str:
        return " ".join(self.E(f"br_{i.value}") for i in p.items) or "*trống*"

    def build_embed(self, desc: str, image: str | None, *, color: int = COLOR, show_timer: bool = True) -> discord.Embed:
        g = self.game
        title = f"🩸 BÀN RỦI — Vòng {g.round_no}"
        if self.subtitle:
            title += f" · {self.subtitle}"
        parts = [self.skin.dress(desc)]
        if self.quote:
            parts.append(f"\n{self.E('br_dealer')} *“{self.skin.dress(self.quote)}”*")
        if show_timer and not g.ended and not self.busy and not g.current.is_ai and self.deadline:
            parts.append(f"\n⏳ {g.current.name} phải quyết định <t:{int(self.deadline)}:R> — không thì lượt bị huỷ"
                         f" (sau <t:{int(self.turn_started + HURRY_AFTER + g.time_bonus)}:R> người khác có thể bỏ lượt)")
        e = discord.Embed(title=title, description="\n".join(parts)[:4000], color=color)
        for p in g.players:
            mark = "▶ " if (p is g.current and not g.ended) else ""
            if not p.alive:
                mark = "💀 "
            elif p.skip_turns:
                mark += "⛓️ "
            role = f" (Nhà Cái · {DIFFICULTY[self.difficulty][0]}" + (f" · {ALERT_NAMES[self.alert]}" if self.alert else "") + ")" \
                if p.is_ai else (f" · {p.title}" if p.title else "")
            guards = (self.E("br_amulet") if p.shield else "") + (self.E("br_mirror") if p.mirror else "")
            e.add_field(name=f"{mark}{p.name}{role}"[:256],
                        value=f"{self.hp_bar(p)} {guards}\n{self.items_str(p)}"[:1024], inline=True)
        reds, blacks = g.remaining()
        sk = self.skin
        state = [f"{self.E(sk.deck_emoji)} **{len(g.deck)}** {'viên trong ổ' if sk.key == 'sung' else 'lá úp'}"]
        if g.next_damage > 1:
            state.append(sk.tr(f"{self.E('br_x2')} lá ĐỎ kế tiếp x{g.next_damage}"))
        if g.invert_next:
            state.append(sk.tr(f"{self.E('br_invert')} lá kế tiếp bị đảo chiều"))
        if g.event:
            state.append(f"**{ROUND_EVENTS[g.event][0]}**")
        if self.stakes:
            state.append(f"💰 hũ **{sum(self.stakes.values())}** xu")
        e.add_field(name="Mặt bàn", value=" · ".join(state), inline=False)
        hist = sk.dress(sk.tr("\n".join(g.history[-5:]))) or "—"
        e.add_field(name="📜 Diễn biến", value=hist[-1024:], inline=False)
        if image:
            e.set_image(url=f"attachment://{image}")
        e.set_footer(text=sk.footer)
        return e

    async def board_file(self) -> discord.File:
        g = self.game
        seats = [
            art.SeatView(p.name, p.hp, p.max_hp, [i.value for i in p.items], p.alive,
                         p is g.current and not g.ended, p.is_ai, p.skip_turns, self.avatars.get(p.id),
                         title=p.title, tier=self.tiers.get(p.id, ""), shield=p.shield, mirror=p.mirror)
            for p in g.players
        ]
        view = art.BoardView(g.round_no, seats, len(g.deck), g.last_card.value if g.last_card else None,
                             g.next_damage > 1, g.invert_next, self.banner[:60],
                             skin=self.skin.key, chambers=self.chambers)
        data = await asyncio.to_thread(art.render_board, view)
        return discord.File(io.BytesIO(data), filename="board.png")

    async def show(self, desc: str, file: discord.File | None, *, view: discord.ui.View | None = None,
                   keep_files: bool = False, color: int = COLOR) -> None:
        """Cập nhật tin nhắn bàn chơi. file=None + keep_files=True -> giữ ảnh đang hiển thị."""
        image = file.filename if file else (self._current_image if keep_files else None)
        embed = self.build_embed(desc, image, color=color)
        kwargs: dict = {"embed": embed, "view": view}
        if file is not None:
            kwargs["attachments"] = [file]
        elif not keep_files:
            kwargs["attachments"] = []
        try:
            if self.message is None:
                send_kw = {k: v for k, v in kwargs.items() if k != "attachments"}
                if file is not None:
                    send_kw["file"] = file
                if view is None:
                    send_kw.pop("view", None)
                self.message = await self.channel.send(**send_kw)
            else:
                self.message = await self.message.edit(**kwargs)
        except discord.HTTPException as exc:
            log.warning("Không cập nhật được bàn chơi: %s", exc)
        if file is not None:
            self._current_image = file.filename

    _current_image: str | None = None

    # ------------------------------------------------------------ flow
    async def start(self) -> None:
        await self._load_avatars()
        if self.brain and self.alert:
            self.quote = line("remember", self.rng)
        else:
            self.quote = line("nightmare_greet" if self.difficulty == "acmong" and self.brain else "greet", self.rng)
        self.set_music("theme")
        names = ", ".join(f"**{p.name}**" for p in self.game.players if not p.is_ai)
        async with self.lock:
            self.busy = True
            await self.show(f"{self.E('br_dealer')} Nhà Cái mời {names} ngồi vào bàn...\n*Đèn treo chập chờn. Ai đó đóng cửa lại.*",
                            gif_file(self.gif("suspense.gif"), "suspense.gif"), color=COLOR_DARK)
            await asyncio.sleep(2.5)
            info = self.game.start()
            await self.round_intro(info)
            await self._begin_turn()

    async def round_intro(self, info: RoundInfo) -> None:
        self.busy = True
        self.quote = line("round", self.rng)
        meta: dict = {}
        ev_text = None
        if info.event:
            name, what = ROUND_EVENTS[info.event]
            ev_text = name.split(" ", 1)[1] if " " in name else name
            self.quote = line("event", self.rng)
        if self.skin.key == "sung":
            builder = gun_art.gif_gun_round
        elif self.skin.key in theme_art.THEMES:
            builder = functools.partial(theme_art.gif_theme_round, self.skin.key)
        else:
            builder = art.gif_round
        data = await asyncio.to_thread(lambda: builder(info.reds, info.blacks, info.number, 14, meta,
                                                       hidden=info.hidden, event=ev_text))
        dealt = []
        for p in self.game.alive_players:
            got = info.dealt.get(p.id) or []
            if got:
                dealt.append(f"{p.name}: " + " ".join(self.E(f"br_{i.value}") for i in got))
        desc = self.skin.round_text(info.number, info.reds, info.blacks, info.hidden, self.E)
        if info.event:
            name, what = ROUND_EVENTS[info.event]
            desc = f"### {name}\n{self.skin.tr(what)}\n\n" + desc
        if dealt:
            desc += "\n\n🎒 **Vật phẩm được chia:**\n" + "\n".join(dealt)
        self.sfx("spin" if self.skin.key == "sung" else self.skin.sfx[2], 1.2)
        await self.show(desc, discord.File(io.BytesIO(data), filename="round.gif"))
        await asyncio.sleep(meta.get("total", 4500) / 1000 + 0.6)

    async def begin_turn(self) -> None:
        async with self.lock:
            await self._begin_turn()

    async def _begin_turn(self) -> None:
        """Dựng lượt mới. Phải được gọi khi đang giữ self.lock."""
        if self.closed:
            return
        g = self.game
        if g.ended:
            await self.finish()
            return
        p = g.current
        self.busy = False
        self.update_music()
        if p.is_ai:
            self.deadline = 0
            if self.ai_task and not self.ai_task.done() and self.ai_task is not asyncio.current_task():
                return  # Nhà Cái đang đi rồi
            self.ai_task = asyncio.create_task(self.ai_turn())
            return
        self.turn_started = time.time()
        self.deadline = self.turn_started + TURN_SECONDS + g.time_bonus
        if p.hp == 1 and self.rng.random() < 0.6:
            self.quote = line("low_hp", self.rng)
        mention = f"<@{p.id}>"
        desc = f"{self.banner}\n\n🎴 Tới lượt {mention}. Lật cho mình, hay hướng về kẻ khác?" if self.banner else f"🎴 Tới lượt {mention}."
        self._restart_timer()
        await self.show(desc, await self.board_file(), view=TurnView(self))

    def _restart_timer(self) -> None:
        if self.timer and not self.timer.done() and self.timer is not asyncio.current_task():
            self.timer.cancel()
        self.timer = asyncio.create_task(self._timer_loop(self.game.turn_count, self.game.current.id))

    async def _timer_loop(self, turn_no: int, pid: int) -> None:
        try:
            while True:
                left = self.deadline - time.time()
                if left > 0:
                    await asyncio.sleep(min(left, 5))
                    continue
                g = self.game
                if g.turn_count != turn_no or g.current.id != pid or g.ended or self.closed:
                    return
                if self.busy:  # đang dùng vật phẩm -> đợi xong rồi xử
                    await asyncio.sleep(1)
                    continue
                if await self.skip_turn(pid, turn_no):
                    return
                if self.busy:
                    await asyncio.sleep(1)
                    continue
                return
        except asyncio.CancelledError:
            pass

    async def skip_turn(self, pid: int, turn_no: int, by: str | None = None) -> bool:
        """Huỷ lượt của người đang treo; treo AFK_LIMIT lần liền thì bị xử thua."""
        async with self.lock:
            g = self.game
            if g.ended or self.closed or self.busy or g.turn_count != turn_no or g.current.id != pid:
                return False
            p = g.current
            self.afk[pid] = self.afk.get(pid, 0) + 1
            who = f" (**{by}** bấm bỏ lượt)" if by else ""
            if self.afk[pid] >= AFK_LIMIT:
                self.banner = f"⚖️ **{p.name}** treo quá lâu ({AFK_LIMIT} lượt liền){who} — bị **xử THUA**."
                self.quote = line("forfeit", self.rng)
                idx = len(g.history)
                g.surrender(pid)
                g.history[idx] = f"⚖️ {p.name} treo quá lâu — bị xử thua."
                self._stop_timer()
                if g.ended:
                    await self.finish()
                else:
                    await self._begin_turn()
                return True
            g.skip_turn(pid, "bị bỏ lượt vì treo" if by else "không ra quyết định")
            self.banner = (f"⏭️ **{p.name}** không ra quyết định{who} — **lượt bị huỷ**, bài chuyển cho người kế tiếp.\n"
                           f"⚠️ Treo thêm {AFK_LIMIT - self.afk[pid]} lượt nữa sẽ bị xử THUA.")
            self.quote = line("timeout", self.rng)
            self._stop_timer()
            await self._begin_turn()
            return True

    def _stop_timer(self) -> None:
        if self.timer and not self.timer.done() and self.timer is not asyncio.current_task():
            self.timer.cancel()
        self.timer = None

    # ------------------------------------------------------------ flip
    async def do_flip(self, actor_id: int, target_id: int, *, from_timer: bool = False) -> None:
        async with self.lock:
            g = self.game
            if g.ended or self.busy or g.current.id != actor_id:
                return
            if not from_timer:
                self.afk[actor_id] = 0
            actor_ = g.current
            if not actor_.is_ai and not from_timer and g.known_next(actor_id) is None \
                    and 0.3 <= g.red_probability(actor_id) <= 0.7:
                u = self.unsure.setdefault(actor_id, [0, 0])
                u[0] += int(target_id != actor_id)
                u[1] += 1
            self._stop_timer()
            self.busy = True
            actor = g.current
            target = g.player(target_id)
            # đoán trước một chút để chọn giọng thoại khi hồi hộp
            if actor.is_ai:
                self.quote = line("dealer_self" if target is actor else "dealer_other", self.rng)
            elif not from_timer:
                self.quote = line("think", self.rng)
            toward = "**chính mình**" if target is actor else f"**{target.name}**"
            lead = self.skin.lead(actor.name, toward, self.E(self.skin.deck_emoji), from_timer)
            self.sfx("heartbeat")
            await self.show(lead, gif_file(self.gif("suspense.gif"), "suspense.gif"))
            await asyncio.sleep(2.0)

            try:
                res = g.flip(actor_id, target_id)
            except GameError as exc:
                self.busy = False
                log.warning("flip lỗi: %s", exc)
                await self._begin_turn()
                return

            # đoạn câu giờ thêm khi tình huống căng (đối tượng sắp chết)
            if res.target.hp + res.damage <= 1 or self.rng.random() < 0.35:
                await self.show(lead + "\n\n*Không ai dám thở...*", None, keep_files=True)
                await asyncio.sleep(1.4)

            await self.reveal(res, lead)
            self.banner = self._result_text(res)
            self._pick_reaction(res)
            if res.game_over:
                self.busy = False
                await self.finish()
                return
            if res.round_over:
                await self.round_intro(g.new_round())
            self.busy = False
            await self._begin_turn()

    async def reveal(self, res: FlipResult, lead: str) -> None:
        color = res.card.value
        if res.inverted:
            name = f"reveal_{color}_inverted.gif"
        elif self.rng.random() < (0.55 if res.target.hp <= 1 else 0.25):
            name = f"reveal_{color}_tease.gif"
        else:
            name = f"reveal_{color}.gif"
        name = self.gif(name)
        meta = GIF_META.get(name, {"impact": 1400, "total": 5000})
        gun = self.skin.key == "sung"
        hit, miss = ("bang", "click") if gun else self.skin.sfx[:2]
        self.sfx(hit if res.card is Card.RED else miss, meta["impact"] / 1000)
        await self.show(lead, gif_file(name, "reveal.gif"))
        await asyncio.sleep(meta["impact"] / 1000 + 1.9)

    def _result_text(self, r: FlipResult) -> str:
        who = "chính mình" if r.target is r.actor else r.target.name
        inv = f" {self.E('br_invert')} *(bị đảo chiều!)*" if r.inverted else ""
        sk = self.skin
        if r.card is Card.RED:
            txt = f"{self.E(sk.red_emoji)} {sk.result(True, r.actor.name, who)}{inv}"
            if r.reflected:
                txt += f"\n{self.E('br_mirror')} **Gương của {r.target.name} dội " + \
                    ("viên đạn ngược lại!**" if sk.key == "sung" else f"{sk.reflect}**")
            if r.blocked:
                victim = r.actor if r.reflected else r.target
                txt += f"\n{self.E('br_amulet')} Bùa hộ mệnh của **{victim.name}** vỡ tan — không mất máu."
            elif r.hurt:
                txt += f" — **{r.hurt.name} mất {r.damage} ❤**"
            if r.eliminated and r.hurt:
                txt += f"\n{self.E('br_skull')} **{r.hurt.name} gục xuống bàn.**"
        else:
            txt = f"{self.E(sk.black_emoji)} {sk.result(False, r.actor.name, who)}{inv} — không có gì xảy ra"
            if r.extra_turn:
                txt += f".\n🔁 **{r.actor.name} được đi tiếp!**"
        return txt

    def _pick_reaction(self, r: FlipResult) -> None:
        if r.reflected:
            self.quote = line("mirror", self.rng)
        elif r.blocked:
            self.quote = line("shield", self.rng)
        elif r.card is Card.RED and r.hurt:
            self.quote = line("dealer_hit" if r.hurt.is_ai else "player_hit", self.rng)
        else:
            self.quote = line("blank", self.rng)

    # ------------------------------------------------------------ items
    async def use_item(self, uid: int, item: Item) -> tuple[bool, str]:
        """Trả (ok, thông điệp riêng cho người dùng)."""
        async with self.lock:
            g = self.game
            if g.ended or self.busy:
                return False, "Bàn đang bận, đợi chút."
            if g.current.id != uid:
                return False, "Chưa tới lượt bạn."
            try:
                res = g.use_item(uid, item)
            except GameError as exc:
                return False, str(exc)
            self.afk[uid] = 0
            p = g.player(uid)
            if item is Item.HOURGLASS and not p.is_ai:
                self.deadline += 30
            self.quote = line("dealer_item" if p.is_ai else "player_item", self.rng)
            await self._item_anim(item, res)
            self.banner = self.skin.tr(res.public)
            if res.round_over and not g.ended:  # nến đốt lá cuối -> nạp vòng mới, vẫn lượt người này
                await self.round_intro(g.new_round())
                self.busy = False
            if not p.is_ai:
                await self.show(f"{self.banner}\n\n🎴 Vẫn là lượt của <@{uid}>.", await self.board_file(), view=TurnView(self))
            return True, self.skin.tr(res.private or res.public)

    async def _item_anim(self, item: Item, res: ItemResult) -> None:
        was_busy = self.busy
        self.busy = True
        self.sfx("item")
        name = f"item_{item.value}.gif"
        if item in (Item.CANDLE, Item.DICE) and res.effect:
            name = f"item_{item.value}_{res.effect}.gif"
        if not (GIF_DIR / name).exists():
            name = "item_mystery.gif"
        await self.show(self.skin.tr(res.public), gif_file(name, "item.gif"))
        await asyncio.sleep(min(GIF_META.get(name, {}).get("total", 2000) / 1000, 2.4))
        self.busy = was_busy

    # ------------------------------------------------------------ AI
    async def ai_turn(self) -> None:
        g = self.game
        me = g.current
        assert self.brain is not None
        await asyncio.sleep(1.0)
        async with self.lock:
            if g.ended or g.current is not me or self.closed:
                return
            self.quote = line("think", self.rng)
            self.busy = True
            await self.show(f"{self.banner}\n\n{self.E('br_dealer')} **Nhà Cái** đang nhìn xấp bài...", await self.board_file())
            await asyncio.sleep(self.rng.uniform(1.5, 2.8))
            self.busy = False
        for _ in range(10):
            if g.ended or g.current is not me or self.closed:
                return
            kind, arg = self.brain.next_action(g, me)
            if kind == "item":
                ok, _ = await self.use_item(me.id, arg)  # type: ignore[arg-type]
                if ok:
                    self.quote = line(f"use_{arg.value}", self.rng) if f"use_{arg.value}" in LINES else self.quote  # type: ignore[union-attr]
                    await self.show(f"{self.banner}\n\n{self.E('br_dealer')} *Nhà Cái mỉm cười như thể vừa biết điều gì đó...*",
                                    await self.board_file())
                    await asyncio.sleep(1.2)
                continue
            await self.do_flip(me.id, int(arg))  # type: ignore[arg-type]
            return
        # an toàn: nếu AI quẩn quanh thì tự lật về đối thủ
        if not g.ended and g.current is me:
            await self.do_flip(me.id, g.opponents(me.id)[0].id)

    # ------------------------------------------------------------ end
    async def surrender(self, uid: int, *, from_timer: bool = False) -> bool:
        async with self.lock:
            g = self.game
            if g.ended:
                return False
            try:
                was_turn = g.surrender(uid)
            except GameError:
                return False
            if not from_timer:
                self.banner = f"🏳️ **{g.player(uid).name}** đầu hàng và rời khỏi bàn."
            self.quote = line("surrender", self.rng)
            if g.ended:
                self.busy = False
                await self.finish()
                return True
            if was_turn:
                self._stop_timer()
                await self._begin_turn()
            else:
                human_turn = not g.current.is_ai
                await self.show(self.banner + (f"\n\n🎴 Vẫn là lượt của <@{g.current.id}>." if human_turn else ""),
                                await self.board_file(), view=TurnView(self) if human_turn else None)
        return True

    async def finish(self) -> None:
        if self.closed:
            return
        self.closed = True
        self._stop_timer()
        g = self.game
        w = g.winner
        dealer_won = bool(w and w.is_ai)
        if dealer_won:
            title, sub = "NHÀ CÁI THẮNG", "Ghế lại trống..."
            self.quote = line("dealer_win", self.rng)
        elif w:
            title, sub = "CHIẾN THẮNG", f"{w.name} đứng dậy khỏi bàn"
            self.quote = line("dealer_lose" if self.brain else "pvp_win", self.rng)
        else:
            title, sub = "KHÔNG AI SỐNG SÓT", "Bàn chìm vào bóng tối"
        self.sfx("win" if w and not dealer_won else "red")
        human_won = bool(w and not w.is_ai)
        if not self.on_end:
            self.set_music("victory" if human_won else "defeat", loop=False)
        data = await asyncio.to_thread(art.gif_ending, title, sub, dealer_won)
        summary = []
        for p in g.players:
            crown = self.E("br_crown") if p is w else (self.E("br_skull") if not p.alive else "")
            summary.append(f"{crown} **{p.name}** — gây {p.reds_dealt} 🟥 · trúng {p.reds_taken} 🟥 · dùng {p.items_used} 🎒")
        desc = f"{self.banner}\n\n## {title}\n" + "\n".join(summary)
        if self.stakes:
            from .cog import settle_pot
            pot_line = settle_pot(self.cog, self.stakes, w.id if w and not w.is_ai else None, w.name if w else "",
                                  guild_id_of(self.channel))
            self.stakes = {}
            if pot_line:
                desc += f"\n\n💰 **Hũ cược**\n{pot_line}"
        await self.show(desc, discord.File(io.BytesIO(data), filename="end.gif"), color=0xD4A017 if w and not dealer_won else COLOR)
        try:
            await self.give_rewards(w)
        except Exception:  # noqa: BLE001 — phần thưởng lỗi không được kẹt bàn chơi
            log.exception("Trao thưởng thất bại")
        if self.voice and not self.on_end:
            await asyncio.sleep(5)
            await self.voice.close()
        self.cog.session_closed(self)
        if self.on_end:
            await self.on_end(w)


def guild_id_of(channel) -> int | None:
    g = getattr(channel, "guild", None)
    return getattr(g, "id", None)


def track_game_quests(self: GameSession, p: Player, won: bool, vs_dealer: bool) -> list:
    """Báo tiến độ nhiệm vụ sau một ván Bàn Rủi."""
    stats, gid = self.cog.stats, guild_id_of(self.channel)
    done: list = []
    if p.surrendered:
        return done
    events = [("game_played", 1), ("red_dealt", p.reds_dealt), ("item_used", p.items_used)]
    if self.skin.key == "sung":
        events.append(("gun_game", 1))
    if won:
        events.append(("game_won", 1))
        if p.hp == p.max_hp:
            events.append(("flawless", 1))
        if vs_dealer:
            events.append(("dealer_win", 1))
        if self.skin.key == "sung":
            events.append(("gun_won", 1))
    for ev, n in events:
        done += quests.track(stats, p.id, p.name, gid, ev, n)
    return done


# phần thưởng tách riêng để test được
async def give_rewards(self: GameSession, w: Player | None) -> None:
    g = self.game
    stats = self.cog.stats
    vs_dealer = any(p.is_ai for p in g.players)
    mult = DIFFICULTY[self.difficulty][2] + 0.25 * self.alert if vs_dealer else 1.0
    humans = [p for p in g.players if not p.is_ai]
    lines: list[str] = []
    best: tuple[int, list[tuple[str, str]]] | None = None
    for p in humans:
        won = p is w
        streak_after = stats.peek_streak(p.id) + 1 if won else 0
        r = progress.game_reward(won=won, opponents=len(g.players) - 1, vs_dealer=vs_dealer,
                                 difficulty_mult=mult, hp_left=p.hp, max_hp=p.max_hp,
                                 streak_after=streak_after, surrendered=p.surrendered)
        new_stats = stats.record_game(
            p.id, p.name, won=won, vs_dealer=vs_dealer, reds_dealt=p.reds_dealt, reds_taken=p.reds_taken,
            items_used=p.items_used, surrendered=p.surrendered, coins=r.coins,
            flawless=won and p.hp == p.max_hp, clutch=won and p.hp == 1,
            nightmare=self.difficulty == "acmong", gun=self.skin.key == "sung")
        if vs_dealer:
            u = self.unsure.get(p.id, [0, 0])
            stats.remember_vs_dealer(p.id, won, u[0], u[1])
        done = track_game_quests(self, p, won, vs_dealer)
        if done:  # nhiệm vụ có thể đẩy quests_done -> lấy lại thống kê
            new_stats = stats.get(p.id) or new_stats
        unlocked = progress.new_unlocks(new_stats, stats.owned_titles(p.id))
        for t in unlocked:
            stats.grant_title(p.id, p.name, t.id)
        line_ = f"{self.E('br_coin')} **{p.name}** +{r.coins} xu  ·  " + " · ".join(r.lines)
        line_ += f"  (ví: {new_stats.get('coins', 0)})"
        if done:
            line_ += "\n  " + quests.notice(done, self.cog.prefix_hint)
        for t in unlocked:
            line_ += f"\n  {self.E(progress.TIERS[t.tier][1])} Danh hiệu mới: **{t.name}** — *{t.how}*"
        lines.append(line_)
        if won or best is None:  # GIF phần thưởng ưu tiên người thắng
            best = (r.coins, [(t.name, t.tier) for t in unlocked])
    if not humans or best is None:
        return
    data = await asyncio.to_thread(art.gif_reward, best[0], best[1])
    e = discord.Embed(title="🪙 Phần thưởng", description="\n".join(lines)[:4000], color=0xD4A017)
    e.set_image(url="attachment://reward.gif")
    e.set_footer(text="Xem danh hiệu: tbr danhhieu • Cửa hàng: tbr shop • Điểm danh: tbr daily")
    try:
        await self.channel.send(embed=e, file=discord.File(io.BytesIO(data), filename="reward.gif"))
    except discord.HTTPException as exc:
        log.warning("Không gửi được phần thưởng: %s", exc)


GameSession.give_rewards = give_rewards  # type: ignore[attr-defined]


# ================================================================ views
class TurnView(discord.ui.View):
    def __init__(self, s: GameSession) -> None:
        super().__init__(timeout=None)
        self.s = s
        E = s.cog.emojis
        self.flip_self.emoji = E.partial(s.skin.deck_emoji)
        self.flip_other.emoji = E.partial(s.skin.red_emoji)
        self.flip_self.label = s.skin.btn_self
        self.flip_other.label = s.skin.btn_other
        self.items.emoji = E.partial("br_mystery")

    async def _guard(self, it: discord.Interaction) -> bool:
        s = self.s
        if s.game.ended or s.closed:
            await it.response.send_message("Ván này đã kết thúc.", ephemeral=True)
            return False
        if not s.is_player(it.user.id):
            await it.response.send_message("Bạn không ngồi ở bàn này. Ngồi xem thôi nhé.", ephemeral=True)
            return False
        if s.busy:
            await it.response.send_message(s.skin.busy, ephemeral=True)
            return False
        if s.game.current.id != it.user.id:
            await it.response.send_message("Chưa tới lượt bạn.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Lật cho mình", style=discord.ButtonStyle.secondary, row=0)
    async def flip_self(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        if not await self._guard(it):
            return
        await it.response.defer()
        asyncio.create_task(self.s.do_flip(it.user.id, it.user.id))

    @discord.ui.button(label="Lật cho đối thủ", style=discord.ButtonStyle.danger, row=0)
    async def flip_other(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        if not await self._guard(it):
            return
        opps = self.s.game.opponents(it.user.id)
        if len(opps) == 1:
            await it.response.defer()
            asyncio.create_task(self.s.do_flip(it.user.id, opps[0].id))
            return
        await it.response.send_message(self.s.skin.ask_target, view=TargetView(self.s, it.user.id), ephemeral=True)

    @discord.ui.button(label="Vật phẩm", style=discord.ButtonStyle.primary, row=0)
    async def items(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        s = self.s
        if not s.is_player(it.user.id):
            await it.response.send_message("Bạn không ngồi ở bàn này.", ephemeral=True)
            return
        await send_inventory(it, s)

    @discord.ui.button(label="Bỏ lượt người đang treo", emoji="⏭️", style=discord.ButtonStyle.secondary, row=1)
    async def hurry(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        s = self.s
        g = s.game
        if g.ended or s.closed:
            await it.response.send_message("Ván này đã kết thúc.", ephemeral=True)
            return
        me = next((p for p in g.players if p.id == it.user.id), None)
        if me is None or not me.alive:
            await it.response.send_message("Chỉ người còn ngồi ở bàn mới bỏ lượt được.", ephemeral=True)
            return
        cur = g.current
        if cur.id == me.id:
            await it.response.send_message("Đang là lượt của bạn — hãy lật bài đi.", ephemeral=True)
            return
        if cur.is_ai or s.busy:
            await it.response.send_message("Không có ai đang treo cả.", ephemeral=True)
            return
        wait = s.turn_started + HURRY_AFTER + g.time_bonus - time.time()
        if wait > 0:
            await it.response.send_message(f"Hãy cho **{cur.name}** thêm **{int(wait) + 1}s** suy nghĩ đã.", ephemeral=True)
            return
        await it.response.defer()
        asyncio.create_task(s.skip_turn(cur.id, g.turn_count, by=me.name))

    @discord.ui.button(label="Diễn biến", emoji="📜", style=discord.ButtonStyle.secondary, row=0)
    async def history(self, it: discord.Interaction, _: discord.ui.Button) -> None:
        text = self.s.skin.dress(self.s.skin.tr("\n".join(self.s.game.history[-25:]))) or "Chưa có gì."
        await it.response.send_message(embed=discord.Embed(title="📜 Diễn biến ván đấu", description=text[-4000:], color=COLOR_DARK), ephemeral=True)


class TargetView(discord.ui.View):
    def __init__(self, s: GameSession, uid: int) -> None:
        super().__init__(timeout=45)
        self.s = s
        self.uid = uid
        opts = [discord.SelectOption(label=f"{o.name} ({o.hp}❤)", value=str(o.id)) for o in s.game.opponents(uid)]
        sel = discord.ui.Select(placeholder="Chọn đối thủ...", options=opts)
        sel.callback = self.pick  # type: ignore[method-assign]
        self.sel = sel
        self.add_item(sel)

    async def pick(self, it: discord.Interaction) -> None:
        s = self.s
        if s.game.current.id != self.uid or s.busy or s.game.ended:
            await it.response.edit_message(content="Đã quá muộn.", view=None)
            return
        await it.response.edit_message(content="🎯 Đã chọn. Nín thở...", view=None)
        asyncio.create_task(s.do_flip(self.uid, int(self.sel.values[0])))


class InventoryView(discord.ui.View):
    def __init__(self, s: GameSession, uid: int) -> None:
        super().__init__(timeout=90)
        self.s = s
        self.uid = uid
        p = s.game.player(uid)
        my_turn = s.game.current.id == uid and not s.game.ended
        counts: dict[Item, int] = {}
        for i in p.items:
            counts[i] = counts.get(i, 0) + 1
        for item, n in counts.items():
            _, name, _ = ITEM_INFO[item]
            b = discord.ui.Button(label=f"{name} x{n}", emoji=s.cog.emojis.partial(f"br_{item.value}"),
                                  style=discord.ButtonStyle.secondary, disabled=not my_turn)
            b.callback = self._make(item)  # type: ignore[method-assign]
            self.add_item(b)

    def _make(self, item: Item):
        async def cb(it: discord.Interaction) -> None:
            await it.response.defer(ephemeral=True, thinking=True)
            ok, msg = await self.s.use_item(self.uid, item)
            icon = ITEM_INFO[item][0]
            await it.followup.send(f"{icon} {msg}" if ok else f"⚠️ {msg}", ephemeral=True)
        return cb


def inventory_embed(s: GameSession, uid: int) -> discord.Embed:
    p = s.game.player(uid)
    E = s.cog.emojis
    e = discord.Embed(title="🎒 Kho vật phẩm", color=COLOR_DARK)
    if not p.items:
        e.description = "Túi trống rỗng. Vòng sau Nhà Cái sẽ chia thêm."
    for item in dict.fromkeys(p.items):
        _, name, desc = ITEM_INFO[item]
        e.add_field(name=f"{name} x{p.items.count(item)}", value=f"{E(f'br_{item.value}')} {s.skin.tr(desc)}", inline=False)
    known = s.game.known_next(uid)
    if known is not None:
        e.add_field(name="👁 Bạn biết", value=s.skin.tr(f"Lá kế tiếp sẽ là **{known.label}**."), inline=False)
    if s.game.current.id != uid:
        e.set_footer(text="Chỉ dùng được vật phẩm trong lượt của bạn.")
    return e


async def send_inventory(it: discord.Interaction, s: GameSession) -> None:
    await it.response.send_message(embed=inventory_embed(s, it.user.id), view=InventoryView(s, it.user.id), ephemeral=True)


__all__ = ["GameSession", "send_inventory", "inventory_embed", "DEALER_ID"]
