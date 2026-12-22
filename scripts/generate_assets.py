"""Vẽ lại toàn bộ emoji + GIF tĩnh vào assets/. Chạy: python scripts/generate_assets.py"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from render import art  # noqa: E402

OUT = art.ROOT / "assets"


def main() -> None:
    t0 = time.time()
    (OUT / "emojis").mkdir(parents=True, exist_ok=True)
    (OUT / "gifs").mkdir(parents=True, exist_ok=True)
    for name, build in art.EMOJI_BUILDERS.items():
        build().save(OUT / "emojis" / f"{name}.png")
        print("emoji", name)
    gifs = {
        "suspense.gif": lambda m: art.gif_suspense(),
    }
    for color in ("red", "black"):
        gifs[f"reveal_{color}.gif"] = lambda m, c=color: art.gif_reveal(c, meta=m)
        gifs[f"reveal_{color}_tease.gif"] = lambda m, c=color: art.gif_reveal(c, tease=True, meta=m)
        gifs[f"reveal_{color}_inverted.gif"] = lambda m, c=color: art.gif_reveal(c, inverted=True, meta=m)
    from render import gun_art
    gifs["gun_suspense.gif"] = lambda m: gun_art.gif_gun_suspense()
    for color in ("red", "black"):
        live = color == "red"
        gifs[f"gun_reveal_{color}.gif"] = lambda m, lv=live: gun_art.gif_gun_reveal(lv, meta=m)
        gifs[f"gun_reveal_{color}_tease.gif"] = lambda m, lv=live: gun_art.gif_gun_reveal(lv, tease=True, meta=m)
        gifs[f"gun_reveal_{color}_inverted.gif"] = lambda m, lv=live: gun_art.gif_gun_reveal(lv, inverted=True, meta=m)
    gifs.update(theme_gifs())
    kinds = ["lens", "pill", "radar", "mystery", "hourglass", "mirror", "amulet", "pact"]
    kinds += ["candle_red", "candle_black"] + [f"dice_{n}" for n in range(1, 7)]
    for kind in kinds:
        gifs[f"item_{kind}.gif"] = (lambda m, k=kind: art.gif_item(k, meta=m))
    meta_all = {}
    for name, build in gifs.items():
        meta: dict = {}
        data = build(meta)
        meta_all[name] = meta
        (OUT / "gifs" / name).write_bytes(data)
        print(f"gif {name:28s} {len(data) / 1024:6.0f} KB")
    (OUT / "gifs" / "meta.json").write_text(json.dumps(meta_all, indent=1))
    print(f"xong trong {time.time() - t0:.1f}s")




def theme_gifs() -> dict:
    """GIF hồi hộp + lật cho các kiểu bàn ly / bom / hop."""
    from render import theme_art
    out = {}
    for th in theme_art.THEMES:
        out[f"{th}_suspense.gif"] = lambda m, t=th: theme_art.gif_theme_suspense(t)
        for color in ("red", "black"):
            red = color == "red"
            out[f"{th}_reveal_{color}.gif"] = lambda m, t=th, r=red: theme_art.gif_theme_reveal(t, r, meta=m)
            out[f"{th}_reveal_{color}_tease.gif"] = lambda m, t=th, r=red: theme_art.gif_theme_reveal(t, r, tease=True, meta=m)
            out[f"{th}_reveal_{color}_inverted.gif"] = lambda m, t=th, r=red: theme_art.gif_theme_reveal(
                t, r, inverted=True, meta=m)
    return out


def only_themes() -> None:
    """Chỉ vẽ GIF + emoji của kiểu bàn mới, gộp vào meta.json sẵn có."""
    meta_path = OUT / "gifs" / "meta.json"
    meta_all = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    from render.theme_art import THEME_EMOJIS
    for name, build in THEME_EMOJIS.items():
        build().save(OUT / "emojis" / f"{name}.png")
    for name, build in theme_gifs().items():
        meta: dict = {}
        data = build(meta)
        meta_all[name] = meta
        (OUT / "gifs" / name).write_bytes(data)
        print(f"gif {name:28s} {len(data) / 1024:6.0f} KB")
    meta_path.write_text(json.dumps(meta_all, indent=1))


def sounds() -> None:
    from render import sfx
    sfx.generate(OUT / "sfx")
    print("sfx xong")


if __name__ == "__main__":
    if "--themes" in sys.argv:
        only_themes()
    else:
        main()
        sounds()
