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
        intents = discord.Intents.default()  # không cần privileged intent
        super().__init__(command_prefix=commands.when_mentioned, intents=intents,
                         activity=discord.Game("/br create • Nhà Cái đang chờ"))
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
        await self.add_cog(TableCog(self, self.emoji_bank, self.stats, self.backup))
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
    asyncio.run(bot.start(token))


if __name__ == "__main__":
    main()
