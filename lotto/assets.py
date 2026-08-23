"""Prepare the zodiac icons used on the printed sheet.

NLB publishes all twelve signs as one sprite (images/zodiacs.png, twelve
50x50 cells in zodiac order: the artwork on top, the Sinhala name in a band
underneath).  We slice out the artwork, drop the colour and keep it as black
line art on a transparent background so it prints cleanly in black and white.

The sprite is downloaded once and cached in assets/zodiac/.
"""
from __future__ import annotations

import base64
import io
import logging
from pathlib import Path

from . import zodiac
from .fetcher import fetch_binary

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
ASSET_DIR = ROOT / "assets" / "zodiac"
SPRITE_URL = "https://www.nlb.lk/images/zodiacs.png"
SPRITE_CACHE = ASSET_DIR / "_sprite.png"

CELL = 50
ART_TOP = 2              # skip the cell border
ART_HEIGHT = 36          # rows above the Sinhala name band
INSET = 2                # trim the left/right cell border
SCALE = 8                # render large so print stays sharp
INK_THRESHOLD = 175      # anything lighter than this is treated as ink


def _slice(sprite_bytes: bytes) -> dict[str, bytes]:
    from PIL import Image

    sprite = Image.open(io.BytesIO(sprite_bytes)).convert("RGB")
    if sprite.size != (CELL, CELL * 12):
        log.warning("zodiac sprite is %s, expected (50, 600)", sprite.size)

    out: dict[str, bytes] = {}
    for i, sign in enumerate(zodiac.ORDER):
        cell = sprite.crop(
            (INSET, i * CELL + ART_TOP, CELL - INSET, i * CELL + ART_HEIGHT)
        )
        big = cell.resize((cell.width * SCALE, cell.height * SCALE), Image.LANCZOS)

        # The art is drawn white on a blue field: keep the light pixels as
        # black ink and make everything else transparent.
        ink = Image.new("RGBA", big.size, (0, 0, 0, 0))
        src = big.load()
        dst = ink.load()
        for y in range(big.height):
            for x in range(big.width):
                r, g, b = src[x, y]
                lum = (r + g + b) / 3
                if lum > INK_THRESHOLD:
                    alpha = min(255, int((lum - INK_THRESHOLD) * (255 / (255 - INK_THRESHOLD))))
                    dst[x, y] = (0, 0, 0, alpha)

        buf = io.BytesIO()
        ink.save(buf, format="PNG", optimize=True)
        out[sign] = buf.getvalue()
    return out


def ensure_icons(refresh: bool = False) -> dict[str, Path]:
    """Make sure assets/zodiac/<SIGN>.png exists; return the paths."""
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    paths = {s: ASSET_DIR / f"{s}.png" for s in zodiac.ORDER}

    if not refresh and all(p.exists() for p in paths.values()):
        return paths

    if refresh or not SPRITE_CACHE.exists():
        log.info("downloading zodiac sprite from %s", SPRITE_URL)
        data = fetch_binary(SPRITE_URL, referer="https://www.nlb.lk/")
        SPRITE_CACHE.write_bytes(data)
    else:
        data = SPRITE_CACHE.read_bytes()

    for sign, png in _slice(data).items():
        paths[sign].write_bytes(png)
        log.info("wrote %s", paths[sign].name)
    return paths


def icon_data_uri(sign: str) -> str | None:
    """Inline the icon so the generated HTML is a single self-contained file."""
    try:
        path = ensure_icons()[sign]
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    except Exception as exc:                            # noqa: BLE001
        log.warning("zodiac icon for %s unavailable: %s", sign, exc)
        return None
