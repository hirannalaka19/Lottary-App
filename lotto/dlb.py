"""Parser for the 'Latest Result' panel on dlb.lk.

DLB markup looks like

    <p class="lottery_n_d">Kapruka  -  2438  | 2026-Aug-23 Sunday</p>
    <ul class="result_detail">
        <li><h6 class="eng_letter">S</h6></li>
        <li><h6 class="number_circle" style="border: 2px solid #FFD700;">01</h6></li>
        ...
        <li><h6 class="number_circle" style="... background-color: #FFD700; ...">22</h6></li>
    </ul>

Notes:
  * A number whose style carries a ``background-color`` is the highlighted
    extra number (Kapruka's bonus), not one of the main numbers.
  * Lotteries drawn in tiers (Jaya Sampatha) nest each row in its own <ul>.
  * Lagna Wasana shows its zodiac sign only as a picture, so the sign is
    read from the image file name.
  * Super Ball and Shanida publish their 5-digit "Super Cash" special number
    only inside a graphic; the URL is captured here and read in special.py.
    It is found by its place - the pop-up behind the special-draw icon - and
    not by its file name, which dlb.lk has changed without notice.
"""
from __future__ import annotations

import re
from datetime import datetime

from bs4 import Tag

from .soup import make_soup

from .models import Draw
from . import zodiac

SOURCE = "DLB"

_HEAD_RE = re.compile(r"^(?P<name>.+?)\s*-\s*(?P<no>\d+)\s*\|\s*(?P<date>[\w-]+)")
_SPECIAL_ICON = "symbol_special"        # the animated icon that opens the pop-up


class DlbParseError(RuntimeError):
    pass


class DlbMixedDates(DlbParseError):
    """Part of the page shows one day and part another: the site is half way
    through updating.  Not a sign that its layout has changed."""


def _text(node) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def _parse_head(raw: str) -> tuple[str, str, str]:
    m = _HEAD_RE.match(raw.strip())
    if not m:
        raise DlbParseError(f"Could not read DLB heading {raw!r}")
    name = re.sub(r"\s+", " ", m.group("name")).strip()
    draw_no = m.group("no")
    date_txt = m.group("date")
    for fmt in ("%Y-%b-%d", "%Y-%m-%d", "%d-%b-%Y"):
        try:
            iso = datetime.strptime(date_txt, fmt).date().isoformat()
            break
        except ValueError:
            continue
    else:
        raise DlbParseError(f"Could not read the date in DLB heading {raw!r}")
    return name, draw_no, iso


def _is_highlighted(h6: Tag) -> bool:
    """A filled swatch (background-color set) marks the extra/bonus number."""
    style = (h6.get("style") or "").lower()
    return "background-color" in style


def _collect(container: Tag) -> tuple[list[str], list[str]]:
    """Return (main numbers, highlighted numbers) directly under a container."""
    main: list[str] = []
    highlighted: list[str] = []
    for h6 in container.find_all("h6", class_="number_circle"):
        # Skip anything that lives inside a pop-up modal.
        if h6.find_parent("div", class_="modal"):
            continue
        value = _text(h6)
        if not value:
            continue
        (highlighted if _is_highlighted(h6) else main).append(value)
    return main, highlighted


def _special_graphic(detail: Tag) -> tuple[str | None, bool]:
    """Find a draw's special-number picture -> (url, icon shown without one).

    The second value is True when the special-draw icon is there but no
    picture could be found behind it.  That must be reported: a number the
    site has announced would otherwise be left off the sheet unnoticed.
    """
    has_icon = False
    for img in detail.find_all("img"):
        src = (img.get("src") or "").strip()
        if _SPECIAL_ICON in src:
            has_icon = True
        elif src and img.find_parent("div", class_="modal"):
            return src, False
    return None, has_icon


def parse(html: str) -> tuple[str, dict[str, Draw]]:
    """Return (draw date ISO, {lottery name -> Draw}) for the DLB home page."""
    soup = make_soup(html, must_find="p.lottery_n_d")
    heads = soup.find_all("p", class_="lottery_n_d")
    if not heads:
        raise DlbParseError("Could not find any 'lottery_n_d' headings on dlb.lk")

    out: dict[str, Draw] = {}
    dates: set[str] = set()

    for head in heads:
        name, draw_no, iso = _parse_head(_text(head))
        if name in out:
            continue                              # home page lists each lottery once
        dates.add(iso)

        detail = head.find_next("ul", class_="result_detail")
        if detail is None:
            raise DlbParseError(f"No result list found for DLB '{name}'")

        # Tiered lotteries put each printed row in a nested <ul>.
        nested = [u for u in detail.find_all("ul") if not u.find_parent("div", class_="modal")]
        if nested:
            tiers, highlighted = [], []
            for sub in nested:
                m, h = _collect(sub)
                if m:
                    tiers.append(m)
                highlighted += h
        else:
            main, highlighted = _collect(detail)
            tiers = [main] if main else []

        letter = None
        for h6 in detail.find_all("h6", class_="eng_letter"):
            if h6.find_parent("div", class_="modal"):
                continue
            letter = _text(h6) or letter

        sign = None
        for img in detail.find_all("img"):
            classes = img.get("class") or []
            if "lot_symbol" in classes or (img.get("alt") or "") == "zodiac_sign":
                sign = zodiac.from_image_url(img.get("src") or "")
                break

        special_url, special_missing = _special_graphic(detail)

        out[name] = Draw(
            key="",
            source=SOURCE,
            name_en=name,
            draw_no=draw_no,
            draw_date=iso,
            tiers=tiers,
            letter=letter,
            super_number=highlighted[0] if highlighted else None,
            zodiac=sign,
            bonus_label="Super Cash" if special_url else None,
            bonus=[],
            bonus_source=None,
            bonus_image=special_url,
            bonus_missing=special_missing,
            notes=(["more than one highlighted number found"] if len(highlighted) > 1 else []),
        )

    if len(dates) > 1:
        # Mixed dates mean part of the page is stale; refuse to guess.
        raise DlbMixedDates(f"dlb.lk is showing more than one draw date: {sorted(dates)}")

    return dates.pop(), out
