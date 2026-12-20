"""Nhạc nền BÀN RỦI — sáng tác & tổng hợp hoàn toàn bằng code (numpy), không dùng file ngoài.

Bản nhạc:
- theme    : hộp nhạc La thứ trên nền trầm + tim đập, lặp liền mạch (~27s)
- tension  : nhịp gấp, tích tắc đồng hồ, dây đàn rung — khi có người chỉ còn 1 ❤ (~15s)
- victory  : hồi chuông La trưởng (~5s)
- defeat   : giai điệu rơi xuống + tiếng trầm (~5s)
"""
from __future__ import annotations

import io
import wave
from functools import lru_cache

import numpy as np

RATE = 48000
NOTE_INDEX = {"C": -9, "C#": -8, "Db": -8, "D": -7, "D#": -6, "Eb": -6, "E": -5, "F": -4,
              "F#": -3, "Gb": -3, "G": -2, "G#": -1, "Ab": -1, "A": 0, "A#": 1, "Bb": 1, "B": 2}

TRACKS = {
    "theme": "Chủ đề — Bàn Rủi",
    "tension": "Sợi tóc",
    "victory": "Đứng dậy khỏi bàn",
    "defeat": "Ghế lại trống",
}


def freq(note: str) -> float:
    name, octave = note[:-1], int(note[-1])
    return 440.0 * 2 ** ((NOTE_INDEX[name] + 12 * (octave - 4)) / 12)


def _t(n: int) -> np.ndarray:
    return np.arange(n, dtype=np.float32) / RATE


def music_box(f: float, dur: float, decay: float = 1.3) -> np.ndarray:
    t = _t(int(dur * RATE))
    env = np.minimum(1.0, t / 0.004) * np.exp(-t / decay)
    tone = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2.0 * f * t) * np.exp(-t / 0.4)
            + 0.12 * np.sin(2 * np.pi * 4.02 * f * t) * np.exp(-t / 0.15))
    return (tone * env).astype(np.float32)


def bell(f: float, dur: float) -> np.ndarray:
    t = _t(int(dur * RATE))
    parts = ((1.0, 1.0, 2.5), (2.76, 0.5, 1.2), (5.4, 0.25, 0.6), (8.9, 0.12, 0.3))
    out = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / d) for r, a, d in parts)
    return (out * np.minimum(1.0, t / 0.002)).astype(np.float32)


def lowpass(x: np.ndarray, alpha: float) -> np.ndarray:
    """Lọc thông thấp 1 cực (vector hoá bằng lfilter thủ công theo khối)."""
    y = np.empty_like(x)
    acc = 0.0
    for i in range(0, len(x), 4096):
        seg = x[i:i + 4096]
        out = np.empty_like(seg)
        for j, v in enumerate(seg):  # 4096 mẫu/khối — đủ nhanh cho vài chục giây
            acc += alpha * (v - acc)
            out[j] = acc
        y[i:i + 4096] = out
    return y


def saw(f: float, dur: float) -> np.ndarray:
    t = _t(int(dur * RATE))
    return (2 * ((t * f) % 1.0) - 1).astype(np.float32)


def kick(dur: float = 0.35, amp: float = 1.0) -> np.ndarray:
    t = _t(int(dur * RATE))
    return (amp * np.sin(2 * np.pi * (48 + 70 * np.exp(-t * 25)) * t) * np.exp(-t / 0.09)).astype(np.float32)


def tick(rng: np.random.Generator, amp: float = 0.3) -> np.ndarray:
    n = int(0.03 * RATE)
    return (amp * rng.uniform(-1, 1, n) * np.exp(-_t(n) / 0.004)).astype(np.float32)


def add(buf: np.ndarray, sig: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = int(at * RATE)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(sig))
    buf[i:j] += sig[: j - i] * gain


def echo(x: np.ndarray, delay: float, fb: float, mix: float) -> np.ndarray:
    d = int(delay * RATE)
    y = x.copy()
    for k in range(1, 6):
        g = mix * fb ** (k - 1)
        if g < 0.02:
            break
        y[d * k:] += x[: len(x) - d * k] * g
    return y


def loopify(x: np.ndarray, length: int) -> np.ndarray:
    """Gập phần đuôi (vang, ngân) vào đầu để vòng lặp không bị khựng."""
    out = x[:length].copy()
    tail = x[length:]
    out[: len(tail)] += tail[: length]
    return out


def normalize(x: np.ndarray, peak: float = 0.85) -> np.ndarray:
    m = float(np.max(np.abs(x))) or 1.0
    return (x / m * peak).astype(np.float32)


# ------------------------------------------------------------------ các bản nhạc
def theme() -> np.ndarray:
    bpm = 72
    beat = 60 / bpm
    bars = 8
    length = int(bars * 4 * beat * RATE)
    buf = np.zeros(length + 4 * RATE, np.float32)
    chords = ["A", "F", "D", "E", "A", "F", "E", "E"]
    # nền trầm: gốc + quãng năm, lọc mềm, thở chậm
    for b, root in enumerate(chords):
        dur = 4 * beat
        lo = saw(freq(root + "2"), dur + 0.4) + 0.6 * saw(freq(root + "2") * 1.4983, dur + 0.4)
        env = np.minimum(1, _t(len(lo)) / 0.4) * np.minimum(1, (dur + 0.4 - _t(len(lo))) / 0.4)
        add(buf, lowpass(lo * env, 0.02), b * dur, 0.22)
    # giai điệu hộp nhạc (nốt, phách)
    melody = [
        [("A4", 1), ("C5", .5), ("E5", .5), ("D5", 1), ("C5", 1)],
        [("C5", 1), ("A4", .5), ("F4", .5), ("G4", 1), ("A4", 1)],
        [("F4", 1), ("A4", .5), ("D5", .5), ("C5", 1.5), ("B4", .5)],
        [("G#4", 2), ("B4", 1), ("E4", 1)],
        [("A4", .5), ("B4", .5), ("C5", 1), ("E5", 1), ("A5", 1)],
        [("G5", .5), ("F5", .5), ("E5", 1), ("C5", 1), ("A4", 1)],
        [("B4", 1), ("D5", 1), ("G#4", 1), ("B4", 1)],
        [("E5", 3), (None, 1)],
    ]
    mel = np.zeros_like(buf)
    pos = 0.0
    for bar in melody:
        for note, beats in bar:
            if note:
                add(mel, music_box(freq(note), max(1.2, beats * beat + 0.8)), pos, 0.5)
            pos += beats * beat
    buf += echo(mel, beat * 0.75, 0.45, 0.35)
    # tim đập mỗi phách 1 và 3
    for b in range(bars * 2):
        add(buf, kick(amp=0.5), b * 2 * beat)
        add(buf, kick(amp=0.3), b * 2 * beat + 0.22)
    return normalize(loopify(buf, length), 0.8)


def tension() -> np.ndarray:
    bpm = 132
    beat = 60 / bpm
    bars = 8
    length = int(bars * 4 * beat * RATE)
    buf = np.zeros(length + 2 * RATE, np.float32)
    rng = np.random.default_rng(7)
    pattern = ["A2", "A2", "Bb2", "A2", "A2", "C3", "Bb2", "A2"]
    for b in range(bars):
        for k, n in enumerate(pattern):
            at = (b * 4 + k * 0.5) * beat
            pl = saw(freq(n) * (1.0 if b < 6 else 1.0595), 0.25)
            add(buf, lowpass(pl * np.exp(-_t(len(pl)) / 0.07), 0.08), at, 0.5)
            add(buf, tick(rng, 0.18 if k % 2 else 0.3), at)
        add(buf, kick(amp=0.7), b * 4 * beat)
        add(buf, kick(amp=0.45), b * 4 * beat + 0.18)
        add(buf, kick(amp=0.7), (b * 4 + 2) * beat)
        add(buf, kick(amp=0.45), (b * 4 + 2) * beat + 0.18)
    # dây đàn rung bất hoà phía trên
    t = _t(length)
    trem = 0.5 + 0.5 * np.sin(2 * np.pi * 7 * t)
    swell = 0.4 + 0.6 * (0.5 - 0.5 * np.cos(2 * np.pi * t / (length / RATE)))
    hi = (np.sin(2 * np.pi * freq("A5") * t) + 0.8 * np.sin(2 * np.pi * freq("Bb5") * t)) * trem * swell
    buf[:length] += hi.astype(np.float32) * 0.06
    return normalize(loopify(buf, length), 0.8)


def victory() -> np.ndarray:
    buf = np.zeros(int(5.5 * RATE), np.float32)
    for k, n in enumerate(["A4", "C#5", "E5", "A5", "C#6"]):
        add(buf, music_box(freq(n), 2.5), k * 0.16, 0.6)
    for n in ("A4", "C#5", "E5", "A5"):
        add(buf, bell(freq(n), 4.0), 0.95, 0.35)
    add(buf, kick(0.6, 0.6), 0.95)
    return normalize(echo(buf, 0.31, 0.4, 0.3))


def defeat() -> np.ndarray:
    buf = np.zeros(int(5.5 * RATE), np.float32)
    for k, n in enumerate(["E5", "C5", "A4", "F4", "D4"]):
        add(buf, music_box(freq(n) * (1 - 0.004 * k), 2.2, 1.6), k * 0.42, 0.55)
    low = saw(freq("A1"), 3.5)
    add(buf, lowpass(low * np.exp(-_t(len(low)) / 1.2), 0.015), 2.0, 0.9)
    add(buf, kick(0.9, 0.9), 2.0)
    return normalize(echo(buf, 0.42, 0.5, 0.4))


BUILDERS = {"theme": theme, "tension": tension, "victory": victory, "defeat": defeat}


@lru_cache(maxsize=8)
def render(name: str) -> np.ndarray:
    """PCM mono float32 [-1, 1] ở 48 kHz (được cache sau lần đầu)."""
    return BUILDERS[name]()


def to_int16(x: np.ndarray) -> np.ndarray:
    return (np.clip(x, -1, 1) * 32767).astype(np.int16)


def wav_bytes(name: str, rate: int = RATE) -> bytes:
    pcm = render(name)
    if rate != RATE:  # hạ mẫu đơn giản để file gửi lên Discord nhỏ hơn
        idx = np.arange(0, len(pcm), RATE / rate).astype(int)
        pcm = pcm[idx]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(to_int16(pcm).tobytes())
    return buf.getvalue()
