"""Thống kê, xu và danh hiệu người chơi lưu bằng SQLite (thư viện chuẩn, không cần cài thêm)."""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
from datetime import date, timedelta
from pathlib import Path

# cột có từ bản đầu (bản sao lưu nào cũng phải có)
BASE_FIELDS = ("games", "wins", "losses", "dealer_wins", "reds_dealt", "reds_taken",
               "items_used", "surrenders", "tournaments_won")
# cột thêm ở bản cập nhật — tự ALTER TABLE khi mở DB cũ
EXTRA_FIELDS = ("coins", "streak", "best_streak", "flawless", "clutch", "nightmare_wins", "daily_streak",
                "mg_played", "mg_profit", "best_pot", "pots_won")
FIELDS = BASE_FIELDS + EXTRA_FIELDS
TEXT_FIELDS = ("title", "daily_day")


class StatsDB:
    def __init__(self, path: str | Path) -> None:
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self._migrate()
        self.version = 0  # tăng mỗi lần ghi -> biết lúc nào cần sao lưu

    def _migrate(self) -> None:
        cols = ", ".join(f"{f} INTEGER NOT NULL DEFAULT 0" for f in BASE_FIELDS)
        self.conn.execute(f"CREATE TABLE IF NOT EXISTS stats (user_id INTEGER PRIMARY KEY, name TEXT, {cols})")
        have = {r[1] for r in self.conn.execute("PRAGMA table_info(stats)")}
        for f in EXTRA_FIELDS:
            if f not in have:
                self.conn.execute(f"ALTER TABLE stats ADD COLUMN {f} INTEGER NOT NULL DEFAULT 0")
        for f in TEXT_FIELDS:
            if f not in have:
                self.conn.execute(f"ALTER TABLE stats ADD COLUMN {f} TEXT NOT NULL DEFAULT ''")
        self.conn.execute("CREATE TABLE IF NOT EXISTS dealer_memory (user_id INTEGER PRIMARY KEY, "
                          "recent TEXT NOT NULL DEFAULT '', unsure_attack INTEGER NOT NULL DEFAULT 0, "
                          "unsure_total INTEGER NOT NULL DEFAULT 0)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS owned_titles (user_id INTEGER NOT NULL, title_id TEXT NOT NULL, "
                          "PRIMARY KEY (user_id, title_id))")
        self.conn.commit()

    def _ensure(self, user_id: int, name: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO stats (user_id, name) VALUES (?, ?)", (user_id, name))

    def _bump(self, user_id: int, name: str, **inc: int) -> None:
        with self._lock:
            self._ensure(user_id, name)
            sets = ", ".join(f"{k} = {k} + ?" for k in inc)
            self.conn.execute(f"UPDATE stats SET name = ?, {sets} WHERE user_id = ?", (name, *inc.values(), user_id))
            self.conn.commit()
            self.version += 1

    # ------------------------------------------------------------ trận đấu
    def record_game(self, user_id: int, name: str, *, won: bool, vs_dealer: bool, reds_dealt: int,
                    reds_taken: int, items_used: int, surrendered: bool, coins: int = 0,
                    flawless: bool = False, clutch: bool = False, nightmare: bool = False) -> dict:
        """Ghi kết quả 1 ván, trả về thống kê mới (đã tính chuỗi thắng)."""
        self._bump(user_id, name, games=1, wins=int(won), losses=int(not won),
                   dealer_wins=int(won and vs_dealer), reds_dealt=reds_dealt, reds_taken=reds_taken,
                   items_used=items_used, surrenders=int(surrendered), coins=coins,
                   flawless=int(won and flawless), clutch=int(won and clutch),
                   nightmare_wins=int(won and vs_dealer and nightmare))
        with self._lock:
            if won:
                self.conn.execute("UPDATE stats SET streak = streak + 1, best_streak = MAX(best_streak, streak + 1) "
                                  "WHERE user_id = ?", (user_id,))
            else:
                self.conn.execute("UPDATE stats SET streak = 0 WHERE user_id = ?", (user_id,))
            self.conn.commit()
        return self.get(user_id) or {}

    def peek_streak(self, user_id: int) -> int:
        row = self.conn.execute("SELECT streak FROM stats WHERE user_id = ?", (user_id,)).fetchone()
        return row[0] if row else 0

    def record_tournament(self, user_id: int, name: str, coins: int = 0) -> None:
        self._bump(user_id, name, tournaments_won=1, coins=coins)

    # ------------------------------------------------------------ xu
    def add_coins(self, user_id: int, name: str, amount: int) -> int:
        self._bump(user_id, name, coins=amount)
        return self.coins(user_id)

    def record_minigame(self, user_id: int, name: str, bet: int, paid: int, *, pot: bool = False) -> None:
        """Ghi 1 lần chơi mini game (xu cược đã trừ trước bằng spend, `paid` là xu trả về).
        pot=True: thắng hũ cược của người chơi khác (tính vào kỷ lục hũ)."""
        self._bump(user_id, name, coins=paid, mg_played=1, mg_profit=paid - bet)
        if pot and paid:
            with self._lock:
                self.conn.execute("UPDATE stats SET pots_won = pots_won + 1, best_pot = MAX(best_pot, ?) WHERE user_id = ?",
                                  (paid, user_id))
                self.conn.commit()

    def win_pot(self, user_id: int, name: str, amount: int) -> None:
        with self._lock:
            self._ensure(user_id, name)
            self.conn.execute("UPDATE stats SET coins = coins + ?, pots_won = pots_won + 1, "
                              "best_pot = MAX(best_pot, ?) WHERE user_id = ?", (amount, amount, user_id))
            self.conn.commit()
            self.version += 1

    def coins(self, user_id: int) -> int:
        row = self.conn.execute("SELECT coins FROM stats WHERE user_id = ?", (user_id,)).fetchone()
        return row[0] if row else 0

    def spend(self, user_id: int, amount: int) -> bool:
        with self._lock:
            cur = self.conn.execute("UPDATE stats SET coins = coins - ? WHERE user_id = ? AND coins >= ?",
                                    (amount, user_id, amount))
            self.conn.commit()
            if cur.rowcount:
                self.version += 1
            return cur.rowcount == 1

    def claim_daily(self, user_id: int, name: str, base: int, per_day: int, today: date | None = None) -> tuple[bool, int, int]:
        """Điểm danh. Trả (thành công?, xu nhận, số ngày liên tiếp)."""
        today = today or date.today()
        with self._lock:
            self._ensure(user_id, name)
            last, streak = self.conn.execute("SELECT daily_day, daily_streak FROM stats WHERE user_id = ?",
                                             (user_id,)).fetchone()
            if last == today.isoformat():
                return False, 0, streak
            streak = streak + 1 if last == (today - timedelta(days=1)).isoformat() else 1
            gain = base + per_day * (min(streak, 7) - 1)
            self.conn.execute("UPDATE stats SET name = ?, daily_day = ?, daily_streak = ?, coins = coins + ? "
                              "WHERE user_id = ?", (name, today.isoformat(), streak, gain, user_id))
            self.conn.commit()
            self.version += 1
            return True, gain, streak

    # ------------------------------------------------------------ trí nhớ của Nhà Cái
    def dealer_profile(self, user_id: int):
        from game.dealer import Profile
        row = self.conn.execute("SELECT recent, unsure_attack, unsure_total FROM dealer_memory WHERE user_id = ?",
                                (user_id,)).fetchone()
        return Profile(*row) if row else Profile()

    def remember_vs_dealer(self, user_id: int, won: bool | None, unsure_attack: int, unsure_total: int) -> None:
        """Ghi lại kết quả (won=None: không tính thắng thua) và thói quen ra quyết định khi chưa chắc màu."""
        with self._lock:
            self.conn.execute("INSERT OR IGNORE INTO dealer_memory (user_id) VALUES (?)", (user_id,))
            if won is not None:
                self.conn.execute("UPDATE dealer_memory SET recent = substr(recent || ?, -10) WHERE user_id = ?",
                                  ("W" if won else "L", user_id))
            self.conn.execute("UPDATE dealer_memory SET unsure_attack = unsure_attack + ?, unsure_total = unsure_total + ? "
                              "WHERE user_id = ?", (unsure_attack, unsure_total, user_id))
            self.conn.commit()
            self.version += 1

    # ------------------------------------------------------------ danh hiệu
    def owned_titles(self, user_id: int) -> set[str]:
        return {r[0] for r in self.conn.execute("SELECT title_id FROM owned_titles WHERE user_id = ?", (user_id,))}

    def grant_title(self, user_id: int, name: str, title_id: str) -> bool:
        with self._lock:
            self._ensure(user_id, name)
            cur = self.conn.execute("INSERT OR IGNORE INTO owned_titles (user_id, title_id) VALUES (?, ?)",
                                    (user_id, title_id))
            new = cur.rowcount == 1
            # danh hiệu đầu tiên tự động được đeo
            self.conn.execute("UPDATE stats SET title = ? WHERE user_id = ? AND title = ''", (title_id, user_id))
            self.conn.commit()
            self.version += 1
            return new

    def set_title(self, user_id: int, title_id: str) -> None:
        with self._lock:
            self.conn.execute("UPDATE stats SET title = ? WHERE user_id = ?", (title_id, user_id))
            self.conn.commit()
            self.version += 1

    def title(self, user_id: int) -> str:
        row = self.conn.execute("SELECT title FROM stats WHERE user_id = ?", (user_id,)).fetchone()
        return row[0] if row else ""

    # ------------------------------------------------------------ đọc
    def get(self, user_id: int) -> dict | None:
        cols = ("name", *FIELDS, *TEXT_FIELDS)
        row = self.conn.execute(f"SELECT {', '.join(cols)} FROM stats WHERE user_id = ?", (user_id,)).fetchone()
        return dict(zip(cols, row)) if row else None

    def top(self, n: int = 5, by: str = "wins") -> list[dict]:
        order = {"wins": "wins DESC, CAST(wins AS REAL) / games DESC", "coins": "coins DESC"}[by]
        cols = ("user_id", "name", *FIELDS, *TEXT_FIELDS)
        cur = self.conn.execute(f"SELECT {', '.join(cols)} FROM stats WHERE games > 0 OR coins > 0 "
                                f"ORDER BY {order} LIMIT ?", (n,))
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    # ------------------------------------------------------------ sao lưu
    def row_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM stats").fetchone()[0]

    def snapshot_bytes(self) -> bytes:
        """Chụp toàn bộ DB thành bytes (dùng backup API của SQLite nên luôn nhất quán)."""
        fd, tmp = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            with self._lock:
                dest = sqlite3.connect(tmp)
                self.conn.backup(dest)
                dest.close()
            return Path(tmp).read_bytes()
        finally:
            os.unlink(tmp)

    def restore_bytes(self, data: bytes) -> int:
        """Thay toàn bộ dữ liệu bằng bản sao lưu (kể cả bản cũ). Trả về số người chơi trong bản đó."""
        fd, tmp = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            Path(tmp).write_bytes(data)
            src = sqlite3.connect(tmp)
            try:
                if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Bản sao lưu bị hỏng (integrity_check thất bại).")
                cols = {r[1] for r in src.execute("PRAGMA table_info(stats)")}
                missing = {"user_id", "name", *BASE_FIELDS} - cols
                if missing:
                    raise ValueError(f"Bản sao lưu thiếu cột: {', '.join(sorted(missing))}")
                rows = src.execute("SELECT COUNT(*) FROM stats").fetchone()[0]
                with self._lock:
                    src.backup(self.conn)
                    self._migrate()  # bản sao lưu cũ -> thêm cột mới
                    self.version += 1
                return rows
            finally:
                src.close()
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"File không phải database SQLite hợp lệ: {exc}") from exc
        finally:
            os.unlink(tmp)
