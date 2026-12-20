"""Sao lưu database thống kê lên một kênh Discord và khôi phục từ đó.

Mỗi bản sao lưu là một tin nhắn do bot gửi, có dạng:
    BANRUI_BACKUP v1 · 2026-12-20 12:00:00 UTC · rows=12 · sha256=<64 hex> · <lý do>
kèm file `banrui-stats-YYYYmmdd-HHMMSS.db.gz`.
"""
from __future__ import annotations

import asyncio
import gzip
import hashlib
import io
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone

import discord
from discord.ext import tasks

from storage.stats import StatsDB

log = logging.getLogger("banrui.backup")

MARKER = "BANRUI_BACKUP v1"
SHA_RE = re.compile(r"sha256=([0-9a-f]{64})")
ROWS_RE = re.compile(r"rows=(\d+)")
MAX_BYTES = 8 * 1024 * 1024  # dưới giới hạn upload 10MB của Discord


@dataclass
class BackupInfo:
    message: discord.Message
    rows: int
    sha256: str

    @property
    def when(self) -> datetime:
        return self.message.created_at


class BackupError(Exception):
    pass


class DiscordBackup:
    def __init__(self, client: discord.Client, stats: StatsDB, channel_id: int, *,
                 interval_min: float = 60, keep: int = 10) -> None:
        self.client = client
        self.stats = stats
        self.channel_id = channel_id
        self.keep = max(1, keep)
        self.saved_version = -1  # chưa biết bản trên Discord có khớp dữ liệu hiện tại không
        self._lock = asyncio.Lock()
        self._loop = tasks.loop(minutes=max(1.0, interval_min))(self._auto)

    # ------------------------------------------------------------ helpers
    async def channel(self) -> discord.abc.Messageable:
        ch = self.client.get_channel(self.channel_id)
        if ch is None:
            try:
                ch = await self.client.fetch_channel(self.channel_id)
            except discord.HTTPException as exc:
                raise BackupError(f"Không mở được kênh sao lưu {self.channel_id}: {exc}") from exc
        if not (hasattr(ch, "send") and hasattr(ch, "history")):
            raise BackupError("BACKUP_CHANNEL_ID không phải kênh nhắn tin.")
        return ch

    @property
    def dirty(self) -> bool:
        return self.stats.version != self.saved_version

    def _is_backup(self, m: discord.Message) -> bool:
        me = self.client.user
        return (me is not None and m.author.id == me.id and m.content.startswith(MARKER)
                and bool(m.attachments) and SHA_RE.search(m.content) is not None)

    # ------------------------------------------------------------ backup
    async def backup(self, reason: str = "thủ công", *, skip_if_unchanged: bool = False) -> BackupInfo | None:
        async with self._lock:
            version = self.stats.version
            raw = await asyncio.to_thread(self.stats.snapshot_bytes)
            # mtime=0 -> cùng dữ liệu cho ra cùng file, so được SHA với bản cũ
            packed = await asyncio.to_thread(lambda: gzip.compress(raw, 9, mtime=0))
            if len(packed) > MAX_BYTES:
                raise BackupError(f"Bản sao lưu quá lớn ({len(packed) / 1e6:.1f} MB).")
            sha = hashlib.sha256(packed).hexdigest()
            if skip_if_unchanged:
                latest = await self.list_backups(limit=100)
                if latest and latest[0].sha256 == sha:
                    self.saved_version = version
                    return None
            rows = self.stats.row_count()
            now = datetime.now(timezone.utc)
            content = f"{MARKER} · {now:%Y-%m-%d %H:%M:%S} UTC · rows={rows} · sha256={sha} · {reason}"[:2000]
            file = discord.File(io.BytesIO(packed), filename=f"banrui-stats-{now:%Y%m%d-%H%M%S}.db.gz")
            ch = await self.channel()
            try:
                msg = await ch.send(content, file=file)
            except discord.HTTPException as exc:
                raise BackupError(f"Gửi bản sao lưu thất bại: {exc}") from exc
            self.saved_version = version
            log.info("Đã sao lưu %d người chơi (%d bytes) — %s", rows, len(packed), reason)
        await self.prune()
        return BackupInfo(msg, rows, sha)

    async def list_backups(self, limit: int = 300) -> list[BackupInfo]:
        """Các bản sao lưu trong kênh, mới nhất trước."""
        ch = await self.channel()
        out: list[BackupInfo] = []
        try:
            async for m in ch.history(limit=limit):  # type: ignore[attr-defined]
                if self._is_backup(m):
                    rows = ROWS_RE.search(m.content)
                    out.append(BackupInfo(m, int(rows.group(1)) if rows else -1, SHA_RE.search(m.content).group(1)))  # type: ignore[union-attr]
        except discord.HTTPException as exc:
            raise BackupError(f"Không đọc được lịch sử kênh sao lưu: {exc}") from exc
        return out

    async def prune(self) -> int:
        """Giữ lại `keep` bản mới nhất, xoá phần còn lại."""
        try:
            old = (await self.list_backups())[self.keep:]
        except BackupError:
            return 0
        n = 0
        for b in old:
            try:
                await b.message.delete()
                n += 1
            except discord.HTTPException:
                pass
        return n

    # ------------------------------------------------------------ restore
    async def restore(self, info: BackupInfo) -> int:
        async with self._lock:
            att = info.message.attachments[0]
            if att.size > MAX_BYTES:
                raise BackupError("File sao lưu quá lớn.")
            try:
                packed = await att.read()
            except discord.HTTPException as exc:
                raise BackupError(f"Tải file sao lưu thất bại: {exc}") from exc
            if hashlib.sha256(packed).hexdigest() != info.sha256:
                raise BackupError("Mã kiểm tra SHA-256 không khớp — file đã bị thay đổi hoặc hỏng.")
            try:
                raw = gzip.decompress(packed)
                rows = await asyncio.to_thread(self.stats.restore_bytes, raw)
            except (OSError, ValueError) as exc:
                raise BackupError(str(exc)) from exc
            self.saved_version = self.stats.version  # dữ liệu vừa khôi phục đã nằm trên Discord
            log.info("Đã khôi phục %d người chơi từ bản %s", rows, info.message.jump_url)
            return rows

    async def restore_latest_if_empty(self) -> int | None:
        """Gọi lúc khởi động: DB trống mà trên Discord có bản sao lưu thì tự khôi phục."""
        if self.stats.row_count() > 0:
            return None
        backups = await self.list_backups()
        for info in backups:  # bản mới nhất hỏng thì thử bản cũ hơn
            try:
                return await self.restore(info)
            except BackupError as exc:
                log.warning("Bỏ qua bản sao lưu %s: %s", info.message.id, exc)
        return None

    # ------------------------------------------------------------ vòng tự động
    def start(self) -> None:
        if not self._loop.is_running():
            self._loop.start()

    async def _auto(self) -> None:
        if not self.dirty:
            return
        try:
            await self.backup("tự động", skip_if_unchanged=self.saved_version < 0)
        except BackupError as exc:
            log.warning("Sao lưu tự động thất bại: %s", exc)

    async def shutdown(self) -> None:
        self._loop.cancel()
        if self.dirty:
            try:
                await self.backup("trước khi tắt bot", skip_if_unchanged=self.saved_version < 0)
            except BackupError as exc:
                log.warning("Sao lưu lúc tắt thất bại: %s", exc)
