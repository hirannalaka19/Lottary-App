"""Draw the FoX Lottary logo and write it to assets/logo/.

A geometric fox head on a dark rounded tile.  It is drawn with Pillow from
the shapes below - no drawing program or font is needed - at eight times its
final size and scaled down, which is what gives the edges their smoothness.

Run once, or again after changing a shape or a colour:

    python tools/make_logo.py

Writes fox.png (512px, for the window) and fox.ico (16-256px, for the .exe,
the title bar and the taskbar).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets" / "logo"

# The same colours the window uses - see lotto/theme.py.
INK = "#15171C"
ORANGE = "#F26B1D"
ORANGE_DEEP = "#C24E0C"
CREAM = "#FFF3E4"

SIZE = 512
SCALE = 8                      # drawn this many times larger, then reduced
TILE_RADIUS = 23.0             # of 100

# Every shape is on a 100 x 100 grid, and only the left half is listed:
# the face is symmetrical, so the right half is the mirror image.
HEAD = [(50, 31), (40, 34), (15, 11), (10, 53), (50, 90)]
INNER_EAR = [(21, 25), (33.5, 36.5), (19.5, 43)]
CHEEK = [(10, 53), (41, 59), (50, 90)]
EYE = [(29.5, 50.5), (39.5, 52), (38, 56), (32, 55)]
NOSE = [(43, 75.5), (50, 86)]


def _mirror(points: list) -> list:
    return [(100 - x, y) for x, y in points]


def _both(points: list) -> list[list]:
    """A left-half shape and its mirror image."""
    return [points, _mirror(points)]


def _whole(points: list) -> list:
    """A shape that crosses the middle: the left half joined to its mirror."""
    return points + _mirror(points)[::-1]


def draw(size: int = SIZE) -> Image.Image:
    big = size * SCALE
    unit = big / 100.0
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)

    def poly(points: list, colour: str) -> None:
        pen.polygon([(x * unit, y * unit) for x, y in points], fill=colour)

    pen.rounded_rectangle((0, 0, big - 1, big - 1), radius=TILE_RADIUS * unit, fill=INK)
    poly(_whole(HEAD), ORANGE)
    for shape in _both(INNER_EAR):
        poly(shape, ORANGE_DEEP)
    for shape in _both(CHEEK):
        poly(shape, CREAM)
    for shape in _both(EYE):
        poly(shape, INK)
    poly(_whole(NOSE), INK)
    return image.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    logo = draw()
    logo.save(OUT / "fox.png")
    logo.save(OUT / "fox.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])


if __name__ == "__main__":
    main()
