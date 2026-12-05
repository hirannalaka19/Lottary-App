"""Make the pictures the GitHub page shows: docs/images/*.png.

    .venv\\Scripts\\python tools\\readme_images.py [--archive DIR] [--pdf FILE]

* banner.png and social-preview.png - the logo, the name and one line.
* window-light.png, window-dark.png, history.png - the real window showing
  real saved days (from data\\archive, or --archive).  The window is drawn
  off-screen and never takes the focus: nothing appears on the screen.
* sheet.png - the first page of a printed sheet (--pdf, or the newest PDF in out\\).

Run it again after the window changes, so the page shows the program as it is.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

OUT = ROOT / "docs" / "images"
FONTS = Path(r"C:\Windows\Fonts")
INK, CREAM, ORANGE, GREY = "#15171C", "#F4F0EA", "#F26B1D", "#8D929B"
WINDOW_SIZE = "1120x760"
SETTLE_SECONDS = 1.5            # customtkinter draws its rounded parts late
WINDOW_RADIUS = 12
TWO_DIGITS = 10                 # the search picture uses numbers like 12, not 2


def _rounded(image: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.width - 1, image.height - 1),
                                           radius=radius, fill=255)
    rounded = image.convert("RGBA")
    rounded.putalpha(mask)
    return rounded


# ---- the window, drawn off-screen ------------------------------------------

def _win32():
    from ctypes import wintypes as w
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    user32.GetParent.restype = w.HWND
    user32.GetParent.argtypes = [w.HWND]
    user32.GetWindowDC.restype = w.HDC
    user32.GetWindowDC.argtypes = [w.HWND]
    user32.ReleaseDC.argtypes = [w.HWND, w.HDC]
    user32.PrintWindow.argtypes = [w.HWND, w.HDC, w.UINT]
    user32.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    user32.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int]
    user32.SetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_ssize_t]
    gdi32.CreateCompatibleDC.restype = w.HDC
    gdi32.CreateCompatibleDC.argtypes = [w.HDC]
    gdi32.CreateCompatibleBitmap.restype = w.HBITMAP
    gdi32.CreateCompatibleBitmap.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
    gdi32.SelectObject.restype = w.HGDIOBJ
    gdi32.DeleteObject.argtypes = [w.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [w.HDC]
    gdi32.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p,
                                ctypes.c_void_p, w.UINT]
    return user32, gdi32


class _Bitmap(ctypes.Structure):
    from ctypes import wintypes as _w
    _fields_ = [("biSize", _w.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", _w.WORD), ("biBitCount", _w.WORD), ("biCompression", _w.DWORD),
                ("biSizeImage", _w.DWORD), ("x", ctypes.c_long), ("y", ctypes.c_long),
                ("used", _w.DWORD), ("important", _w.DWORD)]


def _place_off_screen(app, user32) -> int:
    app.withdraw()
    app.update_idletasks()
    hwnd = user32.GetParent(app.winfo_id())
    no_activate, tool_window = 0x08000000, 0x00000080
    user32.SetWindowLongPtrW(hwnd, -20, user32.GetWindowLongPtrW(hwnd, -20) | no_activate | tool_window)
    app.geometry(WINDOW_SIZE + "+30000+30000")
    user32.ShowWindow(hwnd, 4)          # SW_SHOWNOACTIVATE
    return hwnd


def _settle(app, seconds: float = SETTLE_SECONDS) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        time.sleep(0.02)


def _capture(app, hwnd, user32, gdi32, path: Path) -> None:
    from ctypes import wintypes
    _settle(app)
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    screen_dc = user32.GetWindowDC(hwnd)
    memory_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    gdi32.SelectObject(memory_dc, bitmap)
    user32.PrintWindow(hwnd, memory_dc, 2)          # PW_RENDERFULLCONTENT
    info = _Bitmap(biSize=ctypes.sizeof(_Bitmap), biWidth=width, biHeight=-height,
                   biPlanes=1, biBitCount=32)
    pixels = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(memory_dc, bitmap, 0, height, pixels, ctypes.byref(info), 0)
    whole = Image.frombuffer("RGBA", (width, height), pixels, "raw", "BGRA", 0, 1).convert("RGB")
    # Only the window's own area: no caption, no frame.
    left, top = app.winfo_rootx() - rect.left, app.winfo_rooty() - rect.top
    inside = whole.crop((left, top, left + app.winfo_width(), top + app.winfo_height()))
    _rounded(inside, WINDOW_RADIUS).save(path)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory_dc)
    user32.ReleaseDC(hwnd, screen_dc)
    print("  wrote", path.relative_to(ROOT))


def _search_example(archive: Path) -> str:
    """Two-digit numbers that came up together in more than one saved draw -
    or, failing that, the two-digit number that came up most - for the
    search picture."""
    from lotto import history
    pairs: Counter = Counter()
    singles: Counter = Counter()
    for sheet in history.load_all(archive):
        for draw in sheet.draws:
            numbers = sorted({int(n) for n in history.winning_numbers(draw)
                              if n.isdigit() and int(n) >= TWO_DIGITS})
            singles.update(numbers)
            pairs.update(combinations(numbers, 2))
    if pairs and pairs.most_common(1)[0][1] > 1:
        (first, second), _ = pairs.most_common(1)[0]
        return "{:02d} {:02d}".format(first, second)
    return "{:02d}".format(singles.most_common(1)[0][0]) if singles else "12"


def window_pictures(mode: str, archive: Path) -> None:
    """Run in its own process for each look: customtkinter keeps one look per process."""
    import customtkinter as ctk
    from lotto import gui, history, paths, store
    from lotto.config import load
    paths.ARCHIVE_DIR = store.ARCHIVE_DIR = archive
    user32, gdi32 = _win32()
    ctk.set_appearance_mode(mode)
    app = gui.App(load(), check_updates=False)
    hwnd = _place_off_screen(app, user32)
    _settle(app, 0.5)
    app._show_day(max(history.saved_days(archive)))
    _capture(app, hwnd, user32, gdi32, OUT / "window-{}.png".format(mode))
    if mode == "light":
        app._show_tab("History")
        app._history._query.insert(0, _search_example(archive))
        app._history.search()
        _capture(app, hwnd, user32, gdi32, OUT / "history.png")
    app.destroy()


# ---- the printed sheet ------------------------------------------------------

def sheet_picture(pdf: Path) -> None:
    import pymupdf
    with pymupdf.open(pdf) as document:
        page = document[0].get_pixmap(dpi=110)
        page.save(OUT / "sheet.png")
    print("  wrote", (OUT / "sheet.png").relative_to(ROOT), "from", pdf.name)


# ---- banner and social preview ---------------------------------------------

def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


BANNER_LINES = ("Sri Lanka's NLB and DLB lottery results,", "checked and printed on one A4 sheet.")
BANNER_FOOT = "Windows  ·  one exe  ·  updates itself"
TEXT_GAP = 48                   # between the words and the screenshot


def _glow(size: tuple[int, int], centre: tuple[int, int], radius: int) -> Image.Image:
    from PIL import ImageFilter
    mask = Image.new("L", size, 0)
    x, y = centre
    ImageDraw.Draw(mask).ellipse((x - radius, y - radius, x + radius, y + radius), fill=70)
    return mask.filter(ImageFilter.GaussianBlur(radius // 2))


def _fitting(title_px: int, line_px: int, room: int) -> tuple:
    """The biggest fonts, no bigger than asked, whose widest line fits in *room*."""
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    scale = 1.0
    while True:
        title = _font("seguibl.ttf", int(title_px * scale))
        line = _font("segoeui.ttf", int(line_px * scale))
        foot = _font("seguisb.ttf", int(line_px * 0.8 * scale))
        widest = max([measure.textlength("FoX Lottary", font=title)]
                     + [measure.textlength(text, font=line) for text in BANNER_LINES]
                     + [measure.textlength(BANNER_FOOT, font=foot)])
        if widest <= room or scale < 0.4:
            return title, line, foot
        scale -= 0.04


def _brand(size: tuple[int, int], logo_px: int, title_px: int, line_px: int,
           window: Path | None) -> Image.Image:
    width, height = size
    margin = int(height * 0.13)
    image = Image.new("RGBA", size, INK)
    # the screenshot first, on the right: the words get the room that is left
    shot_left = width
    if window and window.exists():
        shot = Image.open(window).convert("RGBA")
        shot.thumbnail((int(width * 0.40), int(height * 0.80)), Image.LANCZOS)
        shot_left = width - shot.width - margin // 2
        image.alpha_composite(shot, (shot_left, (height - shot.height) // 2))
    logo = Image.open(ROOT / "assets" / "logo" / "fox.png").convert("RGBA")
    logo.thumbnail((logo_px, logo_px), Image.LANCZOS)
    logo_xy = (margin, (height - logo.height) // 2)
    centre = (logo_xy[0] + logo.width // 2, height // 2)
    image.paste(ORANGE, (0, 0), _glow(size, centre, int(logo.width * 0.9)))
    image.alpha_composite(logo, logo_xy)
    text_x = margin + logo.width + int(margin * 0.6)
    title, line, foot = _fitting(title_px, line_px, shot_left - TEXT_GAP - text_x)
    draw = ImageDraw.Draw(image)
    gap = int(line.size * 0.35)
    block = title.size + gap * 2 + line.size * 2 + int(line.size * 0.4) + foot.size + gap
    y = (height - block) // 2 - int(title.size * 0.12)
    draw.text((text_x, y), "FoX", font=title, fill=ORANGE)
    draw.text((text_x + draw.textlength("FoX ", font=title), y), "Lottary", font=title, fill=CREAM)
    y += title.size + gap * 2
    for text in BANNER_LINES:
        draw.text((text_x, y), text, font=line, fill=CREAM)
        y += int(line.size * 1.25)
    draw.text((text_x, y + gap), BANNER_FOOT, font=foot, fill=GREY)
    return image.convert("RGB")


def brand_pictures() -> None:
    window = OUT / "window-dark.png"
    _brand((1280, 400), 170, 76, 28, window).save(OUT / "banner.png")
    _brand((1280, 640), 220, 88, 32, window).save(OUT / "social-preview.png")
    print("  wrote docs/images/banner.png and social-preview.png")


# ---- putting it together -----------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, default=ROOT / "data" / "archive")
    parser.add_argument("--pdf", type=Path, help="the printed sheet to show (default: newest in out\\)")
    parser.add_argument("--window", choices=("light", "dark"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.window:
        window_pictures(args.window, args.archive)
        return 0
    if not any(args.archive.glob("*.json")):
        raise SystemExit("no saved days in {} - make a sheet first, or pass --archive".format(args.archive))
    # A copy, so nothing the window does can touch the real archive.
    with tempfile.TemporaryDirectory() as scratch:
        archive = Path(scratch) / "archive"
        shutil.copytree(args.archive, archive)
        for mode in ("light", "dark"):
            subprocess.run([sys.executable, __file__, "--window", mode, "--archive", str(archive)],
                           check=True)
    pdf = args.pdf or max((ROOT / "out").glob("*.pdf"), key=lambda p: p.stat().st_mtime, default=None)
    if pdf:
        sheet_picture(pdf)
    else:
        print("  no printed sheet found: sheet.png not made (pass --pdf)")
    brand_pictures()
    return 0


if __name__ == "__main__":
    sys.exit(main())
