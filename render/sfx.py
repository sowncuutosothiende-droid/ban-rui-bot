"""Hiệu ứng âm thanh tự tổng hợp (không cần file ngoài). Phát qua kênh voice nếu bật."""
from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

RATE = 48000


def _write(path: Path, samples: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = max(1e-6, max(abs(s) for s in samples))
    gain = 0.9 / peak
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s * gain)) * 32767)) for s in samples))


def _env(t: float, attack: float, decay: float) -> float:
    if t < attack:
        return t / attack
    return math.exp(-(t - attack) / decay)


def heartbeat(beats: int = 4, bpm: float = 100) -> list[float]:
    out = []
    period = 60 / bpm
    total = beats * period
    for i in range(int(total * RATE)):
        t = i / RATE
        ph = t % period
        s = 0.0
        for off, amp in ((0.0, 1.0), (0.22, 0.7)):
            tt = ph - off
            if 0 <= tt < 0.25:
                s += amp * math.sin(2 * math.pi * (55 - 60 * tt) * tt) * _env(tt, 0.01, 0.06)
        out.append(s)
    return out


def sting() -> list[float]:
    """Lá ĐỎ: tiếng 'đùng' trầm + chuỗi nhiễu chói."""
    rng = random.Random(1)
    out = []
    for i in range(int(1.6 * RATE)):
        t = i / RATE
        boom = math.sin(2 * math.pi * (40 + 80 * math.exp(-t * 12)) * t) * _env(t, 0.005, 0.35)
        noise = rng.uniform(-1, 1) * _env(t, 0.002, 0.08)
        shriek = 0.35 * math.sin(2 * math.pi * 880 * t + 6 * math.sin(2 * math.pi * 7 * t)) * _env(t, 0.05, 0.4)
        out.append(boom + 0.6 * noise + shriek)
    return out


def hush() -> list[float]:
    """Lá ĐEN: tiếng 'tách' khô + hơi thở phào."""
    rng = random.Random(2)
    out = []
    prev = 0.0
    for i in range(int(1.2 * RATE)):
        t = i / RATE
        click = rng.uniform(-1, 1) * _env(t, 0.001, 0.01)
        n = rng.uniform(-1, 1)
        prev = prev * 0.97 + n * 0.03  # lọc thông thấp -> tiếng 'phù'
        breath = prev * 4 * (math.sin(math.pi * min(1, max(0, (t - 0.15) / 0.9))) ** 2)
        out.append(click + breath)
    return out


def chime() -> list[float]:
    out = []
    for i in range(int(1.0 * RATE)):
        t = i / RATE
        s = sum(math.sin(2 * math.pi * f * t) / k for k, f in enumerate((660, 990, 1320), 1))
        out.append(s * _env(t, 0.005, 0.3))
    return out


def shuffle() -> list[float]:
    rng = random.Random(3)
    out = []
    for i in range(int(1.4 * RATE)):
        t = i / RATE
        burst = (math.sin(2 * math.pi * 14 * t) > 0.6) * 1.0
        out.append(rng.uniform(-1, 1) * burst * 0.5 * (1 - t / 1.4))
    return out


def bang() -> list[float]:
    """Phát ĐẠN THẬT: tiếng nổ nhiễu dày + đuôi trầm vang."""
    rng = random.Random(7)
    out, lp = [], 0.0
    for i in range(int(1.6 * RATE)):
        t = i / RATE
        lp += (rng.uniform(-1, 1) - lp) * 0.18
        boom = math.sin(2 * math.pi * (70 - 30 * t) * t) * _env(t, 0.002, 0.35)
        out.append(lp * 3.0 * _env(t, 0.001, 0.09) + boom * 0.8)
    return out


def click() -> list[float]:
    """Ổ TRỐNG: tiếng búa gõ kim loại khô."""
    rng = random.Random(11)
    out = []
    for i in range(int(0.5 * RATE)):
        t = i / RATE
        tick = math.sin(2 * math.pi * 3200 * t) * _env(t, 0.0005, 0.006)
        ring = math.sin(2 * math.pi * 1250 * t) * _env(t, 0.001, 0.05) * 0.3
        out.append(tick + ring + rng.uniform(-1, 1) * _env(t, 0.0005, 0.004) * 0.5)
    return out


def spin() -> list[float]:
    """Xoay ổ quay: chuỗi tiếng tách chậm dần."""
    out = [0.0] * int(1.5 * RATE)
    pos, gap = 0, 0.035
    while pos < len(out) - RATE // 20:
        for j in range(RATE // 60):
            t = j / RATE
            out[pos + j] += math.sin(2 * math.pi * 2600 * t) * _env(t, 0.0005, 0.004)
        pos += int(gap * RATE)
        gap *= 1.11
    return out


SOUNDS = {
    "bang": bang,
    "click": click,
    "spin": spin,
    "heartbeat": lambda: heartbeat(),
    "red": sting,
    "black": hush,
    "item": chime,
    "shuffle": shuffle,
    "win": lambda: chime() + chime(),
}


def generate(out_dir: Path) -> None:
    for name, fn in SOUNDS.items():
        _write(out_dir / f"{name}.wav", fn())
