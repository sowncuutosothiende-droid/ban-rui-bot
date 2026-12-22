"""Tự upload emoji đã vẽ thành *application emoji* của bot (không cần quyền quản lý server)."""
from __future__ import annotations

import logging
from pathlib import Path

import discord

from render import art

log = logging.getLogger("banrui.emoji")
EMOJI_DIR = art.ROOT / "assets" / "emojis"

FALLBACK = {
    "br_gun": "🔫", "br_bullet": "🔴", "br_chamber": "⚪",
    "br_ly": "🍷", "br_ly_doc": "☠️", "br_ly_lanh": "💧", "br_bom": "💣", "br_day_no": "💥", "br_day_cam": "➖",
    "br_hop": "📦", "br_hop_quy": "👹", "br_hop_rong": "📭",
    "br_bong": "🎈", "br_bong_no": "💥", "br_bong_xi": "🫧", "br_banh": "🥠", "br_banh_nguyen": "📜", "br_banh_may": "🍀",
    "br_red": "🟥", "br_black": "⬛", "br_back": "🎴", "br_hp": "❤️", "br_hp_empty": "🖤",
    "br_lens": "🔍", "br_pill": "💊", "br_radar": "📻", "br_mystery": "🃏", "br_hourglass": "⏳",
    "br_dealer": "🎩", "br_skull": "💀", "br_crown": "👑", "br_chain": "⛓️", "br_x2": "✖️",
    "br_invert": "🔄", "br_mirror": "🪞", "br_amulet": "🧿", "br_candle": "🕯️", "br_pact": "🩸", "br_dice": "🎲",
    "br_coin": "🪙", "br_tier_bronze": "🥉", "br_tier_silver": "🥈", "br_tier_gold": "🥇", "br_tier_blood": "🩸",
}


class EmojiBank:
    def __init__(self) -> None:
        self.emojis: dict[str, discord.Emoji] = {}

    async def sync(self, client: discord.Client) -> None:
        try:
            existing = {e.name: e for e in await client.fetch_application_emojis()}
        except discord.HTTPException as exc:
            log.warning("Không lấy được application emoji (%s) — dùng emoji Unicode dự phòng.", exc)
            return
        for name in art.EMOJI_BUILDERS:
            if name in existing:
                self.emojis[name] = existing[name]
                continue
            path = EMOJI_DIR / f"{name}.png"
            data = path.read_bytes() if path.exists() else art.png_bytes(art.EMOJI_BUILDERS[name]())
            try:
                self.emojis[name] = await client.create_application_emoji(name=name, image=data)
                log.info("Đã upload emoji %s", name)
            except discord.HTTPException as exc:
                log.warning("Upload emoji %s thất bại: %s", name, exc)

    def __call__(self, name: str) -> str:
        e = self.emojis.get(name)
        return str(e) if e else FALLBACK.get(name, "❔")

    def partial(self, name: str) -> discord.PartialEmoji | str:
        e = self.emojis.get(name)
        return discord.PartialEmoji(name=e.name, id=e.id) if e else FALLBACK.get(name, "❔")


async def resync(client: discord.Client, bank: EmojiBank) -> None:
    """Xoá rồi upload lại toàn bộ emoji (dùng sau khi vẽ lại assets)."""
    for e in await client.fetch_application_emojis():
        if e.name in art.EMOJI_BUILDERS:
            await e.delete()
    bank.emojis.clear()
    await bank.sync(client)


__all__ = ["EmojiBank", "resync", "Path"]
