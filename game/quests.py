"""Nhiệm vụ: hằng ngày, hằng tuần (tự xoay vòng theo người chơi) và nhiệm vụ server do admin tạo.

Mọi tiến độ đi qua `track(stats, ...)`: mỗi chỗ trong bot xảy ra việc gì thì báo một "sự kiện".
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from storage.stats import StatsDB

VN = timezone(timedelta(hours=7))  # nhiệm vụ đổi lúc 0h giờ Việt Nam

# sự kiện -> (mô tả ngắn dùng khi admin tạo nhiệm vụ, mẫu câu với {n})
EVENTS: dict[str, tuple[str, str]] = {
    "game_played": ("🪑 Chơi ván Bàn Rủi", "Chơi {n} ván Bàn Rủi"),
    "game_won": ("🏆 Thắng ván Bàn Rủi", "Thắng {n} ván Bàn Rủi"),
    "red_dealt": ("🟥 Gây lá ĐỎ / đạn thật cho đối thủ", "Gây {n} lá ĐỎ (hoặc đạn thật) cho đối thủ"),
    "item_used": ("🎒 Dùng vật phẩm", "Dùng {n} vật phẩm"),
    "flawless": ("✨ Thắng còn nguyên máu", "Thắng {n} ván mà không mất ❤ nào"),
    "dealer_win": ("🎩 Thắng Nhà Cái", "Thắng Nhà Cái {n} lần"),
    "gun_game": ("🔫 Chơi bàn ổ quay", "Chơi {n} ván bằng ổ quay"),
    "gun_won": ("🔫 Thắng bàn ổ quay", "Thắng {n} ván bằng ổ quay"),
    "mg_played": ("🎰 Chơi mini game", "Chơi {n} lượt mini game"),
    "mg_won": ("💰 Thắng mini game", "Thắng {n} lượt mini game"),
    "mg_bet": ("🪙 Tổng xu cược mini game", "Cược tổng cộng {n} xu ở mini game"),
    "duel_won": ("⚔️ Thắng thách đấu", "Thắng {n} trận thách đấu xu"),
    "pot_won": ("🫙 Ăn hũ cược", "Ăn {n} hũ cược trong ván Bàn Rủi"),
    "tournament_won": ("👑 Vô địch giải đấu", "Vô địch {n} giải đấu"),
    "daily": ("📅 Điểm danh", "Điểm danh {n} ngày"),
}


# tên ngắn tiếng Việt dùng cho lệnh prefix: tbr nv tao thang 10 500 ...
EVENT_ALIASES = {
    "choi": "game_played", "thang": "game_won", "do": "red_dealt", "vatpham": "item_used", "hoanhao": "flawless",
    "nhacai": "dealer_win", "sung": "gun_game", "thangsung": "gun_won", "mg": "mg_played", "thangmg": "mg_won",
    "cuoc": "mg_bet", "thachdau": "duel_won", "hu": "pot_won", "giai": "tournament_won", "diemdanh": "daily",
}


def resolve_event(word: str) -> str | None:
    w = word.lower().strip()
    if w in EVENTS:
        return w
    return EVENT_ALIASES.get(w)


@dataclass(frozen=True)
class QuestDef:
    id: str
    event: str
    target: int
    reward: int

    @property
    def text(self) -> str:
        return EVENTS[self.event][1].format(n=self.target)


DAILY_POOL = [
    QuestDef("d_play3", "game_played", 3, 60),
    QuestDef("d_win1", "game_won", 1, 70),
    QuestDef("d_win2", "game_won", 2, 120),
    QuestDef("d_red4", "red_dealt", 4, 70),
    QuestDef("d_item5", "item_used", 5, 60),
    QuestDef("d_dealer1", "dealer_win", 1, 90),
    QuestDef("d_gun2", "gun_game", 2, 70),
    QuestDef("d_gunwin1", "gun_won", 1, 90),
    QuestDef("d_mg5", "mg_played", 5, 50),
    QuestDef("d_mgwin3", "mg_won", 3, 80),
    QuestDef("d_mgbet500", "mg_bet", 500, 70),
    QuestDef("d_duel1", "duel_won", 1, 90),
]
WEEKLY_POOL = [
    QuestDef("w_play15", "game_played", 15, 400),
    QuestDef("w_win8", "game_won", 8, 550),
    QuestDef("w_red25", "red_dealt", 25, 450),
    QuestDef("w_dealer5", "dealer_win", 5, 600),
    QuestDef("w_flaw2", "flawless", 2, 600),
    QuestDef("w_gunwin5", "gun_won", 5, 550),
    QuestDef("w_mg40", "mg_played", 40, 400),
    QuestDef("w_mgbet5k", "mg_bet", 5000, 500),
    QuestDef("w_pot2", "pot_won", 2, 500),
    QuestDef("w_daily5", "daily", 5, 450),
]
QUESTS = {q.id: q for q in DAILY_POOL + WEEKLY_POOL}
DAILY_COUNT = 3
WEEKLY_COUNT = 2
ALL_DAILY_BONUS = 100          # làm xong cả 3 nhiệm vụ ngày
SERVER_MAX_REWARD = 2000
SERVER_MAX_ACTIVE = 5
SERVER_MAX_DAYS = 30


def today() -> date:
    return datetime.now(VN).date()


def day_key(d: date) -> str:
    return f"d{d.isoformat()}"


def week_key(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"w{y}-W{w:02d}"


def _pick(pool: list[QuestDef], k: int, seed: str) -> list[QuestDef]:
    """Chọn k nhiệm vụ khác sự kiện, cố định theo (người chơi, ngày/tuần)."""
    ranked = sorted(pool, key=lambda q: hashlib.sha256(f"{seed}:{q.id}".encode()).digest())
    out: list[QuestDef] = []
    for q in ranked:
        if all(o.event != q.event for o in out):
            out.append(q)
        if len(out) == k:
            break
    return out


def daily_for(uid: int, d: date) -> list[QuestDef]:
    return _pick(DAILY_POOL, DAILY_COUNT, f"{uid}:{day_key(d)}")


def weekly_for(uid: int, d: date) -> list[QuestDef]:
    return _pick(WEEKLY_POOL, WEEKLY_COUNT, f"{uid}:{week_key(d)}")


@dataclass
class QuestState:
    period: str       # khoá lưu tiến độ
    qid: str
    text: str
    target: int
    reward: int
    progress: int
    claimed: bool
    kind: str         # "daily" | "weekly" | "server"
    ends: str = ""    # mô tả hạn

    @property
    def done(self) -> bool:
        return self.progress >= self.target

    @property
    def claimable(self) -> bool:
        return self.done and not self.claimed


def _ends_daily(d: date) -> str:
    return "hết hạn 0h đêm nay"


def _ends_weekly(d: date) -> str:
    left = 7 - d.isoweekday()
    return "hết hạn tối Chủ nhật" if left else "hết hạn đêm nay"


def board(stats: "StatsDB", uid: int, guild_id: int | None, d: date | None = None) -> list[QuestState]:
    d = d or today()
    out: list[QuestState] = []
    dk, wk = day_key(d), week_key(d)
    rows = stats.quest_rows(uid, [dk, wk])
    for q in daily_for(uid, d):
        p, c = rows.get((dk, q.id), (0, False))
        out.append(QuestState(dk, q.id, q.text, q.target, q.reward, min(p, q.target), c, "daily", _ends_daily(d)))
    for q in weekly_for(uid, d):
        p, c = rows.get((wk, q.id), (0, False))
        out.append(QuestState(wk, q.id, q.text, q.target, q.reward, min(p, q.target), c, "weekly", _ends_weekly(d)))
    if guild_id:
        for sq in stats.server_quests(guild_id, d.isoformat()):
            period = f"s{sq['id']}"
            p, c = stats.quest_rows(uid, [period]).get((period, "s"), (0, False))
            text = f"{sq['title']} — {EVENTS[sq['event']][1].format(n=sq['target'])}"
            out.append(QuestState(period, "s", text, sq["target"], sq["reward"], min(p, sq["target"]), c, "server",
                                  f"hết hạn {date.fromisoformat(sq['expires']).strftime('%d/%m')}"))
    return out


def all_daily_bonus_ready(stats: "StatsDB", uid: int, d: date | None = None) -> bool:
    d = d or today()
    dk = day_key(d)
    rows = stats.quest_rows(uid, [dk])
    daily = daily_for(uid, d)
    if rows.get((dk, "all"), (0, False))[1]:
        return False
    return all(rows.get((dk, q.id), (0, False))[0] >= q.target for q in daily)


def track(stats: "StatsDB", uid: int, name: str, guild_id: int | None, event: str, n: int = 1,
          d: date | None = None) -> list[QuestState]:
    """Cộng tiến độ cho mọi nhiệm vụ đang mở khớp sự kiện. Trả về các nhiệm vụ VỪA hoàn thành."""
    if n <= 0 or event not in EVENTS:
        return []
    d = d or today()
    finished: list[QuestState] = []
    for st in board(stats, uid, guild_id, d):
        q_event = QUESTS[st.qid].event if st.kind != "server" else stats.server_quest(int(st.period[1:]))["event"]
        if q_event != event or st.done:
            continue
        new = stats.quest_add(uid, name, st.period, st.qid, n)
        if new >= st.target:
            st.progress = st.target
            finished.append(st)
    return finished


def claim_all(stats: "StatsDB", uid: int, name: str, guild_id: int | None, d: date | None = None) -> tuple[int, list[QuestState], bool]:
    """Nhận thưởng mọi nhiệm vụ xong mà chưa nhận. Trả (tổng xu, danh sách, có thưởng 'xong cả ngày' không)."""
    d = d or today()
    got: list[QuestState] = []
    total = 0
    for st in board(stats, uid, guild_id, d):
        if st.claimable and stats.quest_claim(uid, st.period, st.qid):
            got.append(st)
            total += st.reward
    bonus = False
    if all_daily_bonus_ready(stats, uid, d) and stats.quest_claim(uid, day_key(d), "all", force=True):
        total += ALL_DAILY_BONUS
        bonus = True
    if total:
        stats.add_coins(uid, name, total)
        stats.bump_quests_done(uid, name, len(got))
    return total, got, bonus


def notice(done: list[QuestState], prefix: str = "tbr") -> str:
    if not done:
        return ""
    names = ", ".join(f"**{s.text}**" for s in done[:3])
    cmd = "/nv xem" if prefix.startswith("/") else f"{prefix} nv"
    return f"📜 Xong nhiệm vụ: {names} — gõ `{cmd}` để nhận thưởng."
