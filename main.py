"""Chạy bot: python main.py   (thêm --resync-emojis để upload lại emoji sau khi vẽ lại)"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

import discord
from discord.ext import commands

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bot.backup import DiscordBackup  # noqa: E402
from bot.cog import TableCog  # noqa: E402
from bot.emojis import EmojiBank, resync  # noqa: E402
from bot.minigames import MiniCog  # noqa: E402
from bot.quests import QuestCog  # noqa: E402
from bot.giveaway import GiveawayCog  # noqa: E402
from bot.trade import TradeCog  # noqa: E402
from bot.prefix import PrefixCog  # noqa: E402
from storage.stats import StatsDB  # noqa: E402


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if raw and not raw.startswith("#") and "=" in raw:
            k, v = raw.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class BanRuiBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        # PREFIX rỗng = chỉ dùng /br và @bot. Có prefix thì cần bật Message Content Intent.
        self.prefix = os.getenv("PREFIX", "t").strip()
        intents.message_content = bool(self.prefix)
        # nhận cả chữ thường và hoa (điện thoại hay tự viết hoa chữ đầu): tbr / Tbr / TBR
        variants = sorted({self.prefix, self.prefix.lower(), self.prefix.upper()}, key=len, reverse=True)
        prefix = commands.when_mentioned_or(*variants) if self.prefix else commands.when_mentioned
        shown = f"{self.prefix}br" if self.prefix else "/br"
        super().__init__(command_prefix=prefix, intents=intents, help_command=None, case_insensitive=True,
                         strip_after_prefix=True,  # cho phép cả "t br ..."
                         activity=discord.Game(f"{shown} • Nhà Cái đang chờ"))
        self.emoji_bank = EmojiBank()
        self.stats = StatsDB(os.getenv("STATS_DB", str(ROOT / "stats.db")))
        self.backup: DiscordBackup | None = None
        channel_id = os.getenv("BACKUP_CHANNEL_ID", "").strip()
        if channel_id:
            self.backup = DiscordBackup(self, self.stats, int(channel_id),
                                        interval_min=float(os.getenv("BACKUP_INTERVAL_MIN", "60")),
                                        keep=int(os.getenv("BACKUP_KEEP", "10")))

    async def setup_hook(self) -> None:
        if "--resync-emojis" in sys.argv:
            await resync(self, self.emoji_bank)
        else:
            await self.emoji_bank.sync(self)
        await self.setup_backup()
        table = TableCog(self, self.emoji_bank, self.stats, self.backup)
        await self.add_cog(table)
        mini = MiniCog(self, table)
        await self.add_cog(mini)
        quest = QuestCog(self, table)
        await self.add_cog(quest)
        gw = GiveawayCog(self, table)
        await self.add_cog(gw)
        trade = TradeCog(self, table)
        await self.add_cog(trade)
        await self.add_cog(PrefixCog(self, table, self.prefix or "@bot ", mini, quest, gw, trade))
        guild_id = os.getenv("GUILD_ID")
        if guild_id:  # đồng bộ ngay lập tức cho 1 server để test
            g = discord.Object(int(guild_id))
            self.tree.copy_global_to(guild=g)
            await self.tree.sync(guild=g)
        else:
            await self.tree.sync()

    async def setup_backup(self) -> None:
        log = logging.getLogger("banrui.backup")
        if not self.backup:
            log.info("Chưa đặt BACKUP_CHANNEL_ID — không sao lưu lên Discord.")
            return
        try:
            rows = await self.backup.restore_latest_if_empty()
            if rows is not None:
                log.info("Database trống — đã tự khôi phục %d người chơi từ Discord.", rows)
        except Exception as exc:  # noqa: BLE001 — lỗi sao lưu không được chặn bot khởi động
            log.warning("Không khôi phục được từ Discord: %s", exc)
        self.backup.start()

    async def close(self) -> None:
        if self.backup:
            await self.backup.shutdown()
        await super().close()

    async def on_ready(self) -> None:
        logging.getLogger("banrui").info("Đã đăng nhập: %s (%s)", self.user, self.user and self.user.id)


def main() -> None:
    load_env(ROOT / ".env")
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        sys.exit("Thiếu DISCORD_TOKEN. Copy .env.example thành .env rồi điền token.")
    if not (ROOT / "assets" / "gifs" / "meta.json").exists():
        print("Chưa có assets — đang vẽ emoji/GIF/âm thanh lần đầu...")
        import scripts.generate_assets as gen
        gen.main()
        gen.sounds()
    discord.utils.setup_logging(level=logging.INFO)
    bot = BanRuiBot()
    try:
        asyncio.run(bot.start(token))
    except discord.PrivilegedIntentsRequired:
        sys.exit("Lệnh prefix cần bật MESSAGE CONTENT INTENT: Discord Developer Portal -> Bot -> "
                 "Privileged Gateway Intents -> bật Message Content Intent. "
                 "(Hoặc đặt PREFIX= rỗng trong .env để chỉ dùng /br.)")


if __name__ == "__main__":
    main()
