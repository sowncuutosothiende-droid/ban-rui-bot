"""Âm thanh trong kênh voice: nhạc nền lặp + hiệu ứng, trộn chung một luồng (không cần ffmpeg)."""
from __future__ import annotations

import asyncio

import logging
import threading
import wave
from functools import lru_cache

import discord
import numpy as np

from render import art, music

log = logging.getLogger("banrui.voice")
SFX_DIR = art.ROOT / "assets" / "sfx"
FRAME = 960          # 20 ms ở 48 kHz — đúng khung Discord yêu cầu
FADE = 48000 // 2    # chuyển nhạc mượt trong 0.5 s


@lru_cache(maxsize=16)
def load_sfx(name: str) -> np.ndarray | None:
    path = SFX_DIR / f"{name}.wav"
    if not path.exists():
        return None
    with wave.open(str(path), "rb") as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        if w.getnchannels() == 2:
            data = data.reshape(-1, 2).mean(axis=1)
        if w.getframerate() != 48000:
            idx = np.arange(0, len(data), w.getframerate() / 48000).astype(int)
            data = data[idx[idx < len(data)]]
    return data


class Mixer(discord.AudioSource):
    """Nguồn âm thanh liên tục: nhạc nền (lặp hoặc phát 1 lần) cộng các hiệu ứng đang phát."""

    def __init__(self, music_volume: float = 0.35, sfx_volume: float = 0.9) -> None:
        self.lock = threading.Lock()
        self.music: np.ndarray | None = None
        self.music_pos = 0
        self.music_loop = True
        self.old: np.ndarray | None = None   # bản đang tắt dần
        self.old_pos = 0
        self.fade_left = 0
        self.music_volume = music_volume
        self.sfx_volume = sfx_volume
        self.sfx: list[list] = []            # [pcm, pos]
        self.closed = False

    def set_music(self, pcm: np.ndarray | None, loop: bool = True) -> None:
        with self.lock:
            if self.music is not None:
                self.old, self.old_pos, self.fade_left = self.music, self.music_pos, FADE
            self.music, self.music_pos, self.music_loop = pcm, 0, loop

    def add_sfx(self, pcm: np.ndarray) -> None:
        with self.lock:
            self.sfx = [s for s in self.sfx if s[1] < len(s[0])][-6:]
            self.sfx.append([pcm, 0])

    @staticmethod
    def _take(pcm: np.ndarray, pos: int, loop: bool) -> tuple[np.ndarray, int]:
        if loop:
            idx = (np.arange(pos, pos + FRAME) % len(pcm))
            return pcm[idx], (pos + FRAME) % len(pcm)
        chunk = pcm[pos:pos + FRAME]
        if len(chunk) < FRAME:
            chunk = np.pad(chunk, (0, FRAME - len(chunk)))
        return chunk, pos + FRAME

    def mix_frame(self) -> np.ndarray:
        out = np.zeros(FRAME, np.float32)
        with self.lock:
            if self.music is not None:
                if not self.music_loop and self.music_pos >= len(self.music):
                    self.music = None
                else:
                    chunk, self.music_pos = self._take(self.music, self.music_pos, self.music_loop)
                    gain = 1.0
                    if self.fade_left:
                        gain = 1 - self.fade_left / FADE
                    out += chunk * self.music_volume * gain
            if self.old is not None and self.fade_left > 0:
                chunk, self.old_pos = self._take(self.old, self.old_pos, True)
                out += chunk * self.music_volume * (self.fade_left / FADE)
                self.fade_left = max(0, self.fade_left - FRAME)
                if not self.fade_left:
                    self.old = None
            for s in self.sfx:
                chunk, s[1] = self._take(s[0], s[1], False)
                out += chunk * self.sfx_volume
            self.sfx = [s for s in self.sfx if s[1] < len(s[0])]
        return out

    def read(self) -> bytes:
        if self.closed:
            return b""
        mono = np.clip(self.mix_frame(), -1, 1)
        stereo = np.repeat((mono * 32767).astype(np.int16), 2)
        return stereo.tobytes()

    def is_opus(self) -> bool:
        return False

    def cleanup(self) -> None:
        self.closed = True


class VoiceFx:
    def __init__(self, vc: discord.VoiceClient) -> None:
        self.vc = vc
        self.mixer = Mixer()
        self.current: str | None = None
        try:
            vc.play(self.mixer)
        except Exception as exc:  # noqa: BLE001 — voice không được làm hỏng ván chơi
            log.warning("Không phát được âm thanh: %s", exc)

    @classmethod
    async def connect(cls, member: discord.abc.User) -> "VoiceFx | None":
        state = getattr(member, "voice", None)
        if not state or not state.channel:
            return None
        # soạn sẵn nhạc trong luồng phụ để lần đổi nhạc đầu không làm khựng bot
        await asyncio.gather(*(asyncio.to_thread(music.render, n) for n in music.TRACKS))
        try:
            existing = state.channel.guild.voice_client
            if existing and existing.is_connected():
                existing.stop()
                return cls(existing)  # type: ignore[arg-type]
            vc = await state.channel.connect(self_deaf=True)
            return cls(vc)
        except Exception as exc:  # noqa: BLE001
            log.warning("Không vào được kênh voice: %s", exc)
            return None

    def play(self, name: str) -> None:
        pcm = load_sfx(name)
        if pcm is not None:
            self.mixer.add_sfx(pcm)

    def music(self, name: str | None, *, loop: bool = True) -> None:
        """Đổi nhạc nền (None = tắt). Gọi lại cùng bản đang phát thì bỏ qua."""
        if name == self.current:
            return
        self.current = name
        self.mixer.set_music(music.render(name) if name else None, loop)

    async def close(self) -> None:
        self.mixer.cleanup()
        try:
            await self.vc.disconnect()
        except Exception:  # noqa: BLE001
            pass
