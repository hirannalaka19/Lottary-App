"""Parser for the 'Latest Results' table on nlb.lk.

The NLB markup is well labelled, e.g.

    <tr><td><strong>Mega Power</strong><br>2636</td>
      <td><div class="BB"><ol class="B">
        <li title="Letter" ...>K</li>
        <li title="Super Number" ...>17</li>
        <li title="Number-1" ...>5</li> ...
      </ol></div></td>

Groups that follow a <span> caption ("Sunday Bonus", "Promotional Draw")
are bonus rows and are printed small underneath the main numbers.  Most
lotteries have at most one; Ayubo has three - "Millionaire Number",
"Lakshapathi Number" and "Gold Coins" - so every group is kept, in order,
and the lottery's rule in config.yaml decides how many of them are printed.

Lagna-Waasi draws two numbers and then a separate one with prizes of its own.
The site titles that one plain "Number", without a count, and it is kept as
the super number so it can never be taken for one of the two.

The small numbers are kept as single digits.  Mahajana Sampatha's car number
opens with a two-digit ball ("18", class "Number-2"); that is padded to two
digits and stored as its two digits, so a "5" cannot shorten the number.
"""
from __future__ import annotations

import re
from datetime import datetime

from bs4 import Tag

from .soup import make_soup

from .models import Draw
from . import zodiac

SOURCE = "NLB"


class NlbParseError(RuntimeError):
    pass


def _text(node) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def _find_latest_block(soup) -> Tag:
    """The home page holds the day's draws in div.latest > div.hdash."""
    block = soup.select_one("div.latest div.hdash")
    if block is None:
        for h2 in soup.find_all("h2"):
            if "Latest Results" in _text(h2):
                sib = h2.find_parent().find_next("div", class_="hdash")
                if sib:
                    block = sib
                    break
    if block is None:
        raise NlbParseError("Could not locate the 'Latest Results' block on nlb.lk")
    return block


def parse_date(block: Tag) -> str:
    """Read 'Sunday August 23, 2026' -> '2026-08-23'."""
    h2 = block.find("h2")
    if h2 is None:
        raise NlbParseError("nlb.lk results block has no date heading")
    raw = _text(h2)
    cleaned = re.sub(r"^[A-Za-z]+day\s*,?\s*", "", raw).strip()
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y"):
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    raise NlbParseError(f"Could not read the date from nlb.lk heading {raw!r}")


def _parse_groups(cell: Tag) -> tuple[list[list[str]], list[tuple[str, list[str]]], dict]:
    """Split a result cell into main tiers, labelled bonus groups and extras."""
    tiers: list[list[str]] = []
    bonuses: list[tuple[str, list[str]]] = []
    extra: dict = {"letter": None, "super_number": None, "zodiac": None}

    current_label: str | None = None
    container = cell.find("div", class_="BB") or cell

    for child in container.children:
        if not isinstance(child, Tag):
            continue
        if child.name == "span":
            current_label = _text(child) or None
            continue
        if child.name != "ol":
            continue

        numbers: list[str] = []
        for li in child.find_all("li", recursive=False):
            title = (li.get("title") or "").strip()
            value = _text(li)
            if title == "Letter":
                extra["letter"] = value
            elif title == "Super Number" or (
                title == "Number" and not current_label and extra["super_number"] is None
            ):
                extra["super_number"] = value
            elif title == "Zodiac":
                extra["zodiac"] = zodiac.canonical(value)
            elif title.startswith("Number"):
                if current_label and "Number-2" in (li.get("class") or []):
                    value = value.zfill(2)
                numbers.append(value)
            elif value:
                # Unlabelled item - keep it rather than lose data.
                numbers.append(value)

        if current_label:
            bonuses.append((current_label, numbers))
        else:
            tiers.append(numbers)

    return tiers, bonuses, extra


def parse(html: str) -> tuple[str, dict[str, Draw]]:
    """Return (draw date ISO, {lottery name -> Draw}) for the NLB home page."""
    soup = make_soup(html, must_find="table.tbl")
    block = _find_latest_block(soup)
    draw_date = parse_date(block)

    table = block.find("table", class_="tbl")
    if table is None:
        raise NlbParseError("nlb.lk results block has no <table class='tbl'>")

    out: dict[str, Draw] = {}
    for tr in table.find_all("tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 2:
            continue
        strong = tds[0].find("strong")
        if strong is None:
            continue
        name = _text(strong)
        # Draw number is the text after the <br> in the same cell.
        rest = _text(tds[0]).replace(name, "", 1).strip()
        m = re.search(r"\d+", rest)
        if not m:
            raise NlbParseError(f"No draw number found for NLB '{name}'")
        draw_no = m.group(0)

        tiers, bonuses, extra = _parse_groups(tds[1])

        bonus_label = bonuses[0][0] if bonuses else None
        # One entry per digit, whatever the site put in one ball.
        digits = [[c for n in group for c in n] for _, group in bonuses]
        bonus_numbers = [c for group in digits for c in group]

        out[name] = Draw(
            key="",
            source=SOURCE,
            name_en=name,
            draw_no=draw_no,
            draw_date=draw_date,
            tiers=tiers,
            letter=extra["letter"],
            super_number=extra["super_number"],
            zodiac=extra["zodiac"],
            bonus_label=bonus_label,
            bonus=bonus_numbers,
            bonus_source="html" if bonus_numbers else None,
            bonus_parts=[len(group) for group in digits] if len(digits) > 1 else [],
            bonus_labels=[lbl for lbl, _ in bonuses],
        )

    if not out:
        raise NlbParseError("nlb.lk results table contained no rows")
    return draw_date, out
