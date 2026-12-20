"""Phát hiệu ứng âm thanh trong kênh voice (tuỳ chọn, cần ffmpeg)."""
from __future__ import annotations

import logging
import shutil

import discord

from render import art

log = logging.getLogger("banrui.voice")
SFX_DIR = art.ROOT / "assets" / "sfx"


class VoiceFx:
    def __init__(self, vc: discord.VoiceClient) -> None:
        self.vc = vc

    @classmethod
    async def connect(cls, member: discord.abc.User) -> "VoiceFx | None":
        if not shutil.which("ffmpeg"):
            log.warning("Không tìm thấy ffmpeg — tắt âm thanh.")
            return None
        state = getattr(member, "voice", None)
        if not state or not state.channel:
            return None
        try:
            existing = state.channel.guild.voice_client
            if existing and existing.is_connected():
                return cls(existing)  # type: ignore[arg-type]
            vc = await state.channel.connect(self_deaf=True)
            return cls(vc)
        except Exception as exc:  # noqa: BLE001 — voice không được làm hỏng ván chơi
            log.warning("Không vào được kênh voice: %s", exc)
            return None

    def play(self, name: str) -> None:
        path = SFX_DIR / f"{name}.wav"
        if not path.exists() or not self.vc.is_connected():
            return
        try:
            if self.vc.is_playing():
                self.vc.stop()
            self.vc.play(discord.FFmpegPCMAudio(str(path)))
        except Exception as exc:  # noqa: BLE001
            log.debug("Phát âm thanh lỗi: %s", exc)

    async def close(self) -> None:
        try:
            await self.vc.disconnect()
        except Exception:  # noqa: BLE001
            pass
