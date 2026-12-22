"""Ba kiểu bàn mới: ly độc, gỡ bom, rương quỷ."""
import asyncio
import io
import random
import re

import pytest
from PIL import Image

import bot.session as sess
from bot.cog import WEAPONS, weapon_kwargs
from bot.prefix import WEAPON_ALIASES
from game.dealer import DEALER_ID
from game.engine import Player
from game.skins import SKINS, THEMED
from render import art, theme_art
from tests.test_session_sim import FakeChannel, drive, fast_sleep, make_cog  # noqa: F401  (fixture)

LEAKS = ["xấp bài", "lá ĐỎ", "lá ĐEN", "Lật cho mình", "lá úp", "🎴", "**ĐỎ!**", "**ĐEN.**"]


@pytest.mark.parametrize("key", THEMED)
def test_skin_text_has_no_card_words(key):
    sk = SKINS[key]
    for src in ["Lá kế tiếp sẽ là **ĐỎ**.", "Còn **3** đỏ / **2** đen trong xấp bài.", "Đốt lá trên cùng: lật ngửa cho cả bàn xem rồi bỏ đi.",
                "Hết bài — xáo lại!", "Lá bài bí ẩn"]:
        out = sk.dress(sk.tr(src))
        assert "ĐỎ" not in out and "ĐEN" not in out and "xấp bài" not in out, out
    assert "Lá bài bí ẩn" in sk.tr("Lá bài bí ẩn")  # tên vật phẩm giữ nguyên
    assert sk.red in sk.result(True, "A", "B") and sk.result(False, "A", "B")
    assert "{" not in sk.round_text(2, 3, 2, False, lambda n: n) + sk.round_text(2, 3, 2, True, lambda n: n)
    assert sk.lead("A", "B", "x", False) and sk.lead("A", "B", "x", True)


@pytest.mark.parametrize("key", THEMED)
def test_weapon_options(key):
    assert key in WEAPONS and weapon_kwargs(key) == {"skin": key}
    assert WEAPON_ALIASES[key] == key


@pytest.mark.parametrize("key", THEMED)
def test_assets_and_emojis_exist(key):
    gifs = art.ROOT / "assets" / "gifs"
    for name in ["suspense.gif"] + [f"reveal_{c}{v}.gif" for c in ("red", "black") for v in ("", "_tease", "_inverted")]:
        assert (gifs / f"{key}_{name}").exists(), name
    sk = SKINS[key]
    for e in (sk.red_emoji, sk.black_emoji, sk.deck_emoji):
        assert e in art.EMOJI_BUILDERS


@pytest.mark.parametrize("key", THEMED)
def test_round_gif_and_board(key):
    meta: dict = {}
    data = theme_art.gif_theme_round(key, 3, 2, 1, meta=meta, hidden=False, event="Sương mù")
    assert Image.open(io.BytesIO(data)).n_frames > 10 and meta["total"] > 2000
    seats = [art.SeatView("Mai", 3, 3, ["lens"], True, True, False), art.SeatView("NHÀ CÁI", 2, 3, [], True, False, True)]
    view = art.BoardView(round_no=2, seats=seats, deck_left=4, last_card="red", double=False, invert=False, skin=key)
    assert art.render_board(view)[:4] == b"\x89PNG"


@pytest.mark.parametrize("key", THEMED)
def test_full_game_on_themed_table(tmp_path, key):
    async def go():
        cog = make_cog(tmp_path)
        ch = FakeChannel()
        players = [Player(9, "Mai", 3), Player(DEALER_ID, "NHÀ CÁI", 3, is_ai=True)]
        s = sess.GameSession(cog, ch, players, {}, mode="solo", skin=key)
        assert s.gif("suspense.gif") == f"{key}_suspense.gif" and s.gif("reveal_red.gif") == f"{key}_reveal_red.gif"
        cog.sessions[ch.id] = s
        await drive(s, random.Random(5))
        assert cog.stats.get(9)["games"] == 1
        files = [e["attachments"][0].filename if e.get("attachments") else getattr(e.get("file"), "filename", "")
                 for e in ch.log]
        assert "reveal.gif" in files and "round.gif" in files
        text = " ".join((e.get("content") or "") + ((e["embed"].description or "") if e.get("embed") else "")
                        for e in ch.log)
        sk = SKINS[key]
        assert sk.red in text or sk.black in text
        for bad in LEAKS:
            assert bad not in text, (bad, re.findall(rf".{{0,40}}{re.escape(bad)}.{{0,40}}", text)[:3])
    asyncio.run(go())
