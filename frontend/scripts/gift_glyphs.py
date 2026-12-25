"""Разовый сбор: подарки → клетки для живого глаза Bot Buy (src/pages/equipment/strike/eye/). Картинок на экране нет, только символы.

Обычный вид каждого подарка (cdn.changes.tg, фон прозрачный) → сетка COLS×ROWS, на клетку 4 байта: глубина (0 — пусто) и RGB.
Вышла новая коллекция — запустить ещё раз (готовые не перекачивает) и закоммитить public/glyphs:
    venv/bin/python frontend/scripts/gift_glyphs.py
"""
import json
import math
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from giftnames import candidates

CDN = "https://cdn.changes.tg/gifts"
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "frontend" / "public" / "glyphs"
COLS, ROWS = 54, 34          # клетка выше, чем шире: 34 ≈ 54 / 1.62 — те же числа в strike/eye/shapes.js
SIZE = 324
ROUND = 34                   # px от края, на которых фигура закругляется


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def key(name: str) -> str:                       # то же правило — glyphKey в strike/eye/shapes.js
    return re.sub(r"[^a-z0-9]", "", name.lower())


def collections(gifts: list[str]) -> dict[str, str]:
    """Подарок → коллекция: в приложении она во множественном числе («Heroic Helmets»)."""
    known = {key(g): g for g in gifts}
    out = {}
    for col in json.loads((ROOT / "supply_seed.json").read_text()):
        for c in candidates(col):
            if key(c) in known:
                out[known[key(c)]] = col
                break
    return out


def cells(png: bytes) -> bytes:
    im = Image.open(BytesIO(png)).convert("RGBA")
    box = im.getchannel("A").point(lambda a: 255 * (a > 90)).getbbox()
    im = im.crop(box)
    k = (SIZE - 6) / max(im.size)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    full = Image.new("RGBA", (SIZE, SIZE))
    full.paste(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2))
    mask = full.getchannel("A").point(lambda a: 255 * (a > 110))
    # глубина: чем дальше от края, тем ближе к нам
    cur, depth = mask, [0] * (SIZE * SIZE)
    for _ in range(ROUND):
        depth = [d + (v > 0) for d, v in zip(depth, cur.tobytes(), strict=True)]
        cur = cur.filter(ImageFilter.MinFilter(3))
    flat = Image.new("RGBA", full.size, (0, 0, 0, 255))
    flat.alpha_composite(full)
    px = flat.convert("RGB").filter(ImageFilter.BoxBlur(1.4)).load()
    out = bytearray()
    for j in range(ROWS):
        for i in range(COLS):
            x, y = min(SIZE - 1, int((i + .5) * SIZE / COLS)), min(SIZE - 1, int((j + .5) * SIZE / ROWS))
            d = depth[y * SIZE + x]
            z = math.sqrt(1 - (1 - d / ROUND) ** 2) if d else 0
            out += bytes((max(1, round(z * 255)), *px[x, y])) if d else bytes(4)
    return bytes(out)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    names = json.loads(get(f"{CDN}/id-to-name.json"))

    named = collections(list(names.values()))
    lost = sorted(set(names.values()) - named.keys())

    def one(item) -> str | None:
        gid, name = item
        path = OUT / f"{key(named.get(name, name))}.bin"
        if name not in named or path.exists():
            return None
        try:
            path.write_bytes(cells(get(f"{CDN}/originals/{gid}/Original.png")))
        except (OSError, HTTPException) as e:          # сеть моргнула — запустить ещё раз, докачает
            return f"{name}: {type(e).__name__} {e}"
        return None
    with ThreadPoolExecutor(6) as pool:
        bad = [b for b in pool.map(one, names.items()) if b]
    print(f"готово {len(list(OUT.glob('*.bin')))} из {len(names)}", *(f"нет коллекции: {n}" for n in lost), *bad, sep="\n")


if __name__ == "__main__":
    main()
