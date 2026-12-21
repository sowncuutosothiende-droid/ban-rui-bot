"""Phần thưởng sau trận: xu 🪙, chuỗi thắng, danh hiệu (tự mở khoá hoặc mua ở cửa hàng)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

TIERS = {
    # cấp: (tên, emoji vẽ sẵn)
    "bronze": ("Đồng", "br_tier_bronze"),
    "silver": ("Bạc", "br_tier_silver"),
    "gold": ("Vàng", "br_tier_gold"),
    "blood": ("Huyết", "br_tier_blood"),
}


@dataclass(frozen=True)
class Title:
    id: str
    name: str
    tier: str
    how: str                                  # mô tả cách nhận
    check: Callable[[dict], bool] | None = None   # None = chỉ mua được
    price: int = 0


TITLES: dict[str, Title] = {t.id: t for t in [
    Title("tan_binh", "Tân Binh", "bronze", "Chơi ván đầu tiên", lambda s: s["games"] >= 1),
    Title("song_sot", "Kẻ Sống Sót", "bronze", "Thắng 1 ván", lambda s: s["wins"] >= 1),
    Title("con_bac", "Con Bạc Lì Lợm", "silver", "Chơi 25 ván", lambda s: s["games"] >= 25),
    Title("do_te", "Đồ Tể", "silver", "Gây 25 lá đỏ cho đối thủ", lambda s: s["reds_dealt"] >= 25),
    Title("gia_kim", "Nhà Giả Kim", "silver", "Dùng 50 vật phẩm", lambda s: s["items_used"] >= 50),
    Title("chiu_don", "Bao Cát", "silver", "Dính 30 lá đỏ mà vẫn quay lại", lambda s: s["reds_taken"] >= 30),
    Title("bat_bai", "Bất Bại", "gold", "Chuỗi 5 trận thắng", lambda s: s["best_streak"] >= 5),
    Title("hoan_hao", "Không Tì Vết", "gold", "Thắng khi còn nguyên máu", lambda s: s["flawless"] >= 1),
    Title("soi_toc", "Ngàn Cân Treo Sợi Tóc", "gold", "Thắng khi chỉ còn 1 ❤", lambda s: s["clutch"] >= 1),
    Title("khac_tinh", "Khắc Tinh Nhà Cái", "gold", "Thắng Nhà Cái 10 lần", lambda s: s["dealer_wins"] >= 10),
    Title("ac_mong", "Kẻ Xé Toạc Ác Mộng", "blood", "Thắng Nhà Cái độ khó Ác mộng", lambda s: s["nightmare_wins"] >= 1),
    Title("vo_dich", "Vua Giải Đấu", "blood", "Vô địch một giải đấu", lambda s: s["tournaments_won"] >= 1),
    Title("con_nghien", "Con Nghiện Lá Bài", "silver", "Chơi 100 lượt mini game", lambda s: s.get("mg_played", 0) >= 100),
    Title("than_bai", "Thần Bài", "gold", "Lãi 3000 xu từ mini game", lambda s: s.get("mg_profit", 0) >= 3000),
    Title("tat_tay", "Kẻ Tất Tay", "gold", "Ăn một hũ cược từ 1000 xu", lambda s: s.get("best_pot", 0) >= 1000),
    Title("cay_thue", "Kẻ Cày Thuê", "silver", "Hoàn thành 20 nhiệm vụ", lambda s: s.get("quests_done", 0) >= 20),
    Title("san_tien", "Thợ Săn Tiền Thưởng", "gold", "Hoàn thành 75 nhiệm vụ", lambda s: s.get("quests_done", 0) >= 75),
    Title("tay_sung", "Tay Súng Lạnh Lùng", "silver", "Thắng 10 ván bàn ổ quay", lambda s: s.get("gun_wins", 0) >= 10),
    Title("bong_toi", "Kẻ Trong Bóng Tối", "silver", "Mua ở cửa hàng", price=300),
    Title("dai_gia", "Đại Gia Sòng Bài", "gold", "Mua ở cửa hàng", price=800),
    Title("huyen_thoai", "Huyền Thoại Bàn Rủi", "blood", "Mua ở cửa hàng", price=2500),
]}

DAILY_COINS = 100
DAILY_STREAK_BONUS = 20      # mỗi ngày điểm danh liên tiếp +20 (tối đa 7 ngày)
PARTICIPATION = 10
WIN_BASE = 50
PER_OPPONENT = 15
FLAWLESS_BONUS = 25
CLUTCH_BONUS = 25
STREAK_BONUS = 10            # mỗi trận trong chuỗi, tối đa 50
TOURNAMENT_PRIZE = 200


@dataclass
class Reward:
    coins: int = 0
    lines: list[str] = field(default_factory=list)


def game_reward(*, won: bool, opponents: int, vs_dealer: bool, difficulty_mult: float,
                hp_left: int, max_hp: int, streak_after: int, surrendered: bool) -> Reward:
    r = Reward()
    if surrendered:
        r.lines.append("Đầu hàng — không có phần thưởng.")
        return r
    r.coins += PARTICIPATION
    r.lines.append(f"Ngồi vào bàn +{PARTICIPATION}")
    if not won:
        return r
    base = WIN_BASE + PER_OPPONENT * max(0, opponents - 1)
    if vs_dealer:
        base = int(base * difficulty_mult)
    r.coins += base
    r.lines.append(f"Chiến thắng +{base}")
    if hp_left == max_hp:
        r.coins += FLAWLESS_BONUS
        r.lines.append(f"Không tì vết +{FLAWLESS_BONUS}")
    elif hp_left == 1:
        r.coins += CLUTCH_BONUS
        r.lines.append(f"Sợi tóc +{CLUTCH_BONUS}")
    if streak_after >= 2:
        b = min(50, STREAK_BONUS * (streak_after - 1))
        r.coins += b
        r.lines.append(f"Chuỗi {streak_after} trận +{b}")
    return r


def new_unlocks(stats: dict, owned: set[str]) -> list[Title]:
    return [t for t in TITLES.values() if t.check and t.id not in owned and t.check(stats)]


def shop_items() -> list[Title]:
    return sorted((t for t in TITLES.values() if t.price), key=lambda t: t.price)
