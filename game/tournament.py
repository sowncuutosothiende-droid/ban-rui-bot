"""Nhánh đấu loại trực tiếp cho chế độ Tournament."""
from __future__ import annotations

import random
from dataclasses import dataclass, field


@dataclass
class Match:
    a: tuple[int, str]
    b: tuple[int, str] | None  # None = được miễn đấu (bye)
    winner: tuple[int, str] | None = None

    @property
    def is_bye(self) -> bool:
        return self.b is None


@dataclass
class Tournament:
    entrants: list[tuple[int, str]]
    rng: random.Random = field(default_factory=random.Random)
    rounds: list[list[Match]] = field(default_factory=list)
    withdrawn: set[int] = field(default_factory=set)
    _champion: tuple[int, str] | None = None

    def __post_init__(self) -> None:
        if len(self.entrants) < 2:
            raise ValueError("Giải đấu cần ít nhất 2 người.")
        pool = list(self.entrants)
        self.rng.shuffle(pool)
        self._make_round(pool)

    def _make_round(self, pool: list[tuple[int, str]]) -> None:
        matches = []
        for i in range(0, len(pool), 2):
            a = pool[i]
            b = pool[i + 1] if i + 1 < len(pool) else None
            m = Match(a, b)
            if m.is_bye:
                m.winner = a
            matches.append(m)
        self.rounds.append(matches)

    @property
    def current_round(self) -> list[Match]:
        return self.rounds[-1]

    def next_match(self) -> Match | None:
        """Trận kế tiếp cần đấu; None khi đã có nhà vô địch."""
        while True:
            for m in self.current_round:
                if m.winner is not None:
                    continue
                a_out = m.a[0] in self.withdrawn
                b_out = m.b is not None and m.b[0] in self.withdrawn
                if a_out or b_out:  # bỏ cuộc trước trận -> xử thua
                    m.winner = m.b if a_out and not b_out else m.a
                    continue
                return m
            winners = [m.winner for m in self.current_round if m.winner and m.winner[0] not in self.withdrawn]
            if len(winners) <= 1:
                self._champion = winners[0] if winners else None
                return None
            self._make_round(winners)

    def withdraw(self, uid: int) -> None:
        self.withdrawn.add(uid)

    def report(self, match: Match, winner_id: int) -> None:
        match.winner = match.a if match.a[0] == winner_id else match.b

    @property
    def champion(self) -> tuple[int, str] | None:
        return self._champion

    def bracket_text(self) -> str:
        names = {1: "Chung kết", 2: "Bán kết", 4: "Tứ kết"}
        out = []
        for i, rnd in enumerate(self.rounds, 1):
            title = names.get(len(rnd), f"Vòng {i}")
            out.append(f"**{title}**")
            for m in rnd:
                a = m.a[1]
                b = m.b[1] if m.b else "—miễn đấu—"
                if m.winner:
                    a_won = m.winner[0] == m.a[0]
                    a = f"__{a}__" if a_won else f"~~{a}~~"
                    if m.b:
                        b = f"~~{b}~~" if a_won else f"__{b}__"
                out.append(f"`⚔` {a} vs {b}")
        return "\n".join(out)
