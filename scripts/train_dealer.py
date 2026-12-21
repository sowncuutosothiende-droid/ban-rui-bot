"""Huấn luyện Nhà Cái bằng tự đấu (chiến lược tiến hoá 1+λ).

Nhà Cái đấu hàng trăm nghìn ván với 4 kiểu người chơi giả lập:
  - "cao_thu"  : chính Nhà Cái bản viết tay (đếm bài, dùng đồ hợp lý) — đại diện người chơi giỏi
  - "dem_bai"  : đếm bài chuẩn, dùng đồ ngẫu nhiên như người thật
  - "hung_hang": gần như luôn ném lá về đối thủ
  - "ngau_nhien": bấm bừa
Mỗi thế hệ sinh vài biến thể của bộ trọng số tốt nhất, biến thể nào thắng nhiều hơn (trên cùng bộ ván)
thì thay thế. Kết quả lưu vào game/dealer_weights.json — bot tự đọc khi khởi động.

Chạy:  python scripts/train_dealer.py            (mặc định ~5 phút với 4 nhân CPU)
       python scripts/train_dealer.py --gens 60 --games 3000
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game.dealer import WEIGHTS_PATH, DealerBrain, Weights  # noqa: E402
from game.engine import Card, Game, GameError, Item, Player  # noqa: E402

# trọng số chấm điểm: "ban_cu" = chính Nhà Cái bản đang dùng (tự đấu với bản thân để vượt qua chính mình)
OPPONENTS = {"cao_thu": 0.3, "ban_cu": 0.25, "dem_bai": 0.25, "hung_hang": 0.1, "ngau_nhien": 0.1}
CURRENT: dict | None = None  # trọng số bản đang dùng, nạp lúc khởi động


class SimplePolicy:
    def __init__(self, kind: str, rng: random.Random) -> None:
        self.kind = kind
        self.rng = rng
        self.brain = None
        if kind == "cao_thu":
            self.brain = DealerBrain(rng, weights=Weights())
        elif kind == "ban_cu":
            self.brain = DealerBrain(rng, weights=Weights.from_dict(CURRENT or {}))
        self._turn = -1
        self._used = 0

    def next_action(self, g: Game, me: Player) -> tuple[str, object]:
        if self.brain:
            return self.brain.next_action(g, me)
        if g.turn_count != self._turn:
            self._turn, self._used = g.turn_count, 0
        opp = self.rng.choice(g.opponents(me.id))
        usable = [i for i in me.items if not (i is Item.PILL and me.hp >= me.max_hp)]
        if usable and self._used < 2 and self.rng.random() < (0.35 if self.kind != "ngau_nhien" else 0.3):
            self._used += 1
            return ("item", self.rng.choice(usable))
        if self.kind == "ngau_nhien":
            return ("flip", self.rng.choice([me.id, opp.id]))
        known = g.known_next(me.id)
        if self.kind == "hung_hang":
            return ("flip", me.id if known is Card.BLACK else opp.id)
        p = g.red_probability(me.id)
        if p == 0.5:
            return ("flip", self.rng.choice([me.id, opp.id]))
        return ("flip", opp.id if p > 0.5 else me.id)


def play(weights: dict, opp_kind: str, seed: int) -> int:
    """1 ván Nhà Cái (weights) vs một kiểu người chơi. Trả 1 nếu Nhà Cái thắng."""
    rng = random.Random(seed)
    hp = rng.randint(3, 5)
    dealer = Player(0, "NC", hp, is_ai=True)
    human = Player(1, "P", hp)
    players = [dealer, human] if seed % 2 else [human, dealer]
    g = Game(players, rng=rng)
    g.start()
    brain = DealerBrain(random.Random(seed * 7 + 1), weights=Weights.from_dict(weights))
    opp = SimplePolicy(opp_kind, random.Random(seed * 13 + 5))
    steps = 0
    while not g.ended and steps < 3000:
        steps += 1
        me = g.current
        kind, arg = (brain if me is dealer else opp).next_action(g, me)
        if kind == "item":
            try:
                if g.use_item(me.id, arg).round_over and not g.ended:  # type: ignore[arg-type]
                    g.new_round()
            except GameError:
                if me is not dealer:
                    opp._used = 9  # người chơi giả lập thôi dùng đồ lượt này
                else:
                    brain._used.add(arg)  # type: ignore[arg-type]
            continue
        if g.flip(me.id, arg).round_over:  # type: ignore[arg-type]
            g.new_round()
    return int(g.winner is dealer)


def _job(args: tuple[dict, str, int, int]) -> tuple[str, int]:
    weights, kind, start, n = args
    return kind, sum(play(weights, kind, start + i) for i in range(n))


def evaluate(pool: Pool, weights: dict, base_seed: int, games: int) -> tuple[float, dict[str, float]]:
    chunks = 4
    jobs = [(weights, k, base_seed + c * games // chunks, games // chunks) for k in OPPONENTS for c in range(chunks)]
    wins: dict[str, int] = {k: 0 for k in OPPONENTS}
    for kind, w in pool.map(_job, jobs):
        wins[kind] += w
    rates = {k: wins[k] / (games // chunks * chunks) for k in OPPONENTS}
    return sum(OPPONENTS[k] * rates[k] for k in OPPONENTS), rates


def mutate(w: dict, rng: random.Random, sigma: float) -> dict:
    out = dict(w)
    keys = rng.sample(list(Weights.BOUNDS), k=rng.randint(1, 4))
    for k in keys:
        lo, hi = Weights.BOUNDS[k]
        out[k] = min(hi, max(lo, out[k] + rng.gauss(0, sigma * (hi - lo))))
    return Weights.from_dict(out).to_dict()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gens", type=int, default=30)
    ap.add_argument("--pop", type=int, default=10)
    ap.add_argument("--games", type=int, default=1600, help="số ván mỗi kiểu đối thủ cho mỗi lần chấm")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", type=Path, default=WEIGHTS_PATH)
    ap.add_argument("--fresh", action="store_true", help="học lại từ bản viết tay thay vì học tiếp từ trọng số đã lưu")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    t0 = time.time()
    global CURRENT
    prev = None if args.fresh or not args.out.exists() else json.loads(args.out.read_text(encoding="utf-8"))
    CURRENT = Weights.from_dict(prev["weights"]).to_dict() if prev else Weights().to_dict()
    with Pool() as pool:  # tiến trình con được fork sau khi đã nạp CURRENT
        best = Weights.from_dict(prev["weights"]).to_dict() if prev else Weights().to_dict()
        hand_score, hand_rates = evaluate(pool, best, 10_000_000, 8000)
        print(f"{'Bản đã huấn luyện' if prev else 'Bản viết tay'}: {hand_score:.3f}  {hand_rates}")
        for gen in range(args.gens):
            seed = 100_000 + gen * 50_000
            sigma = 0.25 * (1 - gen / args.gens) + 0.05
            best_score, _ = evaluate(pool, best, seed, args.games)
            improved = False
            for _ in range(args.pop):
                cand = mutate(best, rng, sigma)
                score, _ = evaluate(pool, cand, seed, args.games)
                if score > best_score:
                    best, best_score, improved = cand, score, True
            print(f"thế hệ {gen + 1:>2}/{args.gens}  điểm {best_score:.3f}{'  ↑' if improved else ''}  ({time.time() - t0:.0f}s)")
        # chấm lại trên bộ ván mới hoàn toàn để tránh "học thuộc"
        final_score, final_rates = evaluate(pool, best, 10_000_000, 8000)
    print(f"Sau huấn luyện: {final_score:.3f}  {final_rates}")
    if final_score <= hand_score:
        print("Không tốt hơn bản đang dùng — giữ nguyên, không ghi file.")
        return
    args.out.write_text(json.dumps({
        "weights": best,
        "score": round(final_score, 4),
        "baseline_score": round(hand_score, 4),
        "win_rates": {k: round(v, 4) for k, v in final_rates.items()},
        "baseline_win_rates": {k: round(v, 4) for k, v in hand_rates.items()},
        "games_played": (args.gens * (args.pop + 1) * args.games + 16000) * len(OPPONENTS)
        + (prev.get("games_played", 0) if prev else 0),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Đã lưu {args.out}")


if __name__ == "__main__":
    main()
