"""Thống kê người chơi lưu bằng SQLite (thư viện chuẩn, không cần cài thêm)."""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
from pathlib import Path

FIELDS = ("games", "wins", "losses", "dealer_wins", "reds_dealt", "reds_taken",
          "items_used", "surrenders", "tournaments_won")


class StatsDB:
    def __init__(self, path: str | Path) -> None:
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        cols = ", ".join(f"{f} INTEGER NOT NULL DEFAULT 0" for f in FIELDS)
        self.conn.execute(f"CREATE TABLE IF NOT EXISTS stats (user_id INTEGER PRIMARY KEY, name TEXT, {cols})")
        self.conn.commit()
        self.version = 0  # tăng mỗi lần ghi -> biết lúc nào cần sao lưu

    def _bump(self, user_id: int, name: str, **inc: int) -> None:
        with self._lock:
            self.conn.execute("INSERT OR IGNORE INTO stats (user_id, name) VALUES (?, ?)", (user_id, name))
            sets = ", ".join(f"{k} = {k} + ?" for k in inc)
            self.conn.execute(f"UPDATE stats SET name = ?, {sets} WHERE user_id = ?", (name, *inc.values(), user_id))
            self.conn.commit()
            self.version += 1

    def record_game(self, user_id: int, name: str, *, won: bool, vs_dealer: bool, reds_dealt: int,
                    reds_taken: int, items_used: int, surrendered: bool) -> None:
        self._bump(user_id, name, games=1, wins=int(won), losses=int(not won),
                   dealer_wins=int(won and vs_dealer), reds_dealt=reds_dealt, reds_taken=reds_taken,
                   items_used=items_used, surrenders=int(surrendered))

    def record_tournament(self, user_id: int, name: str) -> None:
        self._bump(user_id, name, tournaments_won=1)

    def get(self, user_id: int) -> dict | None:
        cur = self.conn.execute(f"SELECT name, {', '.join(FIELDS)} FROM stats WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
        return dict(zip(("name", *FIELDS), row)) if row else None

    def top(self, n: int = 5) -> list[dict]:
        cur = self.conn.execute(
            f"SELECT user_id, name, {', '.join(FIELDS)} FROM stats WHERE games > 0 "
            "ORDER BY wins DESC, CAST(wins AS REAL) / games DESC LIMIT ?", (n,))
        return [dict(zip(("user_id", "name", *FIELDS), r)) for r in cur.fetchall()]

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
        """Thay toàn bộ dữ liệu bằng bản sao lưu. Trả về số người chơi trong bản đó."""
        fd, tmp = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            Path(tmp).write_bytes(data)
            src = sqlite3.connect(tmp)
            try:
                if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Bản sao lưu bị hỏng (integrity_check thất bại).")
                cols = {r[1] for r in src.execute("PRAGMA table_info(stats)")}
                missing = {"user_id", "name", *FIELDS} - cols
                if missing:
                    raise ValueError(f"Bản sao lưu thiếu cột: {', '.join(sorted(missing))}")
                rows = src.execute("SELECT COUNT(*) FROM stats").fetchone()[0]
                with self._lock:
                    src.backup(self.conn)
                    self.version += 1
                return rows
            finally:
                src.close()
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"File không phải database SQLite hợp lệ: {exc}") from exc
        finally:
            os.unlink(tmp)
