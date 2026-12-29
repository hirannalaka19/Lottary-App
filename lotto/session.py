"""What a front end does with one day's sheet, without any screen or keyboard.

The console program (cli.py) and the window (gui.py) both build a sheet the
same way: read the sites, perhaps wait for them, perhaps take a special
number typed in by hand, then save and print.  Those steps live here so the
two cannot drift apart - a rule that holds in one holds in the other.

Nothing in this module prints, asks, or draws.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import build, config, pdf, render, store, validate, zodiac
from .models import Draw, Sheet

log = logging.getLogger(__name__)


class Cancelled(Exception):
    """The person asked for the run to stop."""


@dataclass
class Fetched:
    """One read of the two websites, checked, and everything needed to check
    it again once a value has been typed in."""

    target: date
    sheet: Sheet
    report: validate.Report
    site_dates: dict
    draws: dict
    scraped: validate.Report
    not_published: bool


def today(cfg: config.Config) -> date:
    """Today in Sri Lanka, regardless of the clock on this machine."""
    try:
        return datetime.now(ZoneInfo(cfg.timezone)).date()
    except Exception:  # noqa: BLE001 - missing tz database
        return date.today()


def describe(day: date) -> str:
    """'2026-08-24  සඳුදා' - the plain date next to its Sinhala day name."""
    return "{}  {}".format(day.isoformat(), render.SI_WEEKDAYS[day.weekday()])


def is_not_published(report: validate.Report) -> bool:
    """Do the problems say the sites are simply not showing this day yet?

    Two checks say so: a site still dated another day ("...may not be
    published yet") and a draw number that has not moved on ("...has not
    updated yet").  The first used to be looked for as "not published yet",
    which its wording never contained, so a stale site was only noticed when
    yesterday's sheet happened to be in the archive.
    """
    return any(
        "published yet" in e or "has not updated yet" in e for e in report.errors
    )


def fetch_until_published(
    cfg: config.Config,
    target: date,
    *,
    attempts: int = 1,
    wait: int = 120,
    double_check: bool = True,
    read_special: bool = True,
    sleep: Callable[[float], None] = time.sleep,
) -> Fetched:
    """Read both sites and check the sheet, trying again while the day's
    results are not up.

    *sleep* is what waits between tries.  The window passes one that raises
    Cancelled when Stop is pressed, so a two-hour wait can be given up.
    """
    attempts = max(1, attempts)
    for attempt in range(1, attempts + 1):
        site_dates, draws, scraped = build.scrape(cfg, target, double_check=double_check)
        sheet, report = build.assemble(
            cfg, target, site_dates, draws, scraped, read_special=read_special
        )
        fetched = Fetched(
            target, sheet, report, site_dates, draws, scraped, is_not_published(report)
        )
        if not fetched.not_published or attempt == attempts:
            return fetched
        log.info(
            "results for %s are not up yet (attempt %d/%d); waiting %ds",
            target.isoformat(), attempt, attempts, wait,
        )
        sleep(wait)
    raise AssertionError("unreachable: the last attempt always returns")


def write_outputs(sheet: Sheet, cfg: config.Config, warnings: Sequence[str],
                  make_pdf: bool) -> Path | None:
    """Write the sheet's HTML, and its PDF unless told not to."""
    out_dir = cfg.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = "lottery-results-{}".format(sheet.draw_date.isoformat())

    html_path = out_dir / (stem + ".html")
    html_path.write_text(render.render(sheet, cfg, warnings=list(warnings)), encoding="utf-8")
    log.info("wrote %s", html_path)

    if not make_pdf:
        return None
    return pdf.html_to_pdf(html_path, out_dir / (stem + ".pdf"))


def pdf_path(cfg: config.Config, day: date) -> Path:
    """Where a day's PDF is, or would be."""
    return cfg.output_dir / "lottery-results-{}.pdf".format(day.isoformat())


def publish(cfg: config.Config, fetched: Fetched) -> Path:
    """Archive a sheet that passed every check, and make its PDF."""
    if not fetched.report.ok:
        raise ValueError("a sheet with problems is not printed")
    store.save_sheet(fetched.sheet)
    out = write_outputs(fetched.sheet, cfg, fetched.report.warnings, make_pdf=True)
    assert out is not None
    return out


def reprint(cfg: config.Config, day: date) -> Path | None:
    """Make the PDF again from the saved archive, or None if none is saved."""
    sheet = store.load_sheet(day)
    if sheet is None:
        return None
    sheet.sheet_code = cfg.sheet_code
    return write_outputs(sheet, cfg, [], make_pdf=True)


# ---- special numbers typed in by hand ---------------------------------

def unread_specials(sheet: Sheet) -> tuple[list, list]:
    """Split the draws whose special-number graphic could not be read into
    those worth asking about and those that must not be typed from.

    The second kind is a graphic the reader could read but which names a
    different draw or day - the site has linked the wrong picture.  Opening
    it and inviting the operator to copy its digits would print the wrong
    draw's number, so it is left blocked and explained instead.
    """
    unread = [d for d in sheet.draws if d.bonus_image and not d.bonus]
    askable = [d for d in unread if not d.bonus_mismatch]
    wrong_picture = [d for d in unread if d.bonus_mismatch]
    return askable, wrong_picture


def plain_digits(text: str) -> bool:
    """Only 0-9.  str.isdigit() also accepts other scripts' digits and the
    full-width ones, and those would be printed as typed."""
    return bool(text) and all(c in "0123456789" for c in text)


def wanted_digits(cfg: config.Config, key: str) -> list[int]:
    """How many digits each of a lottery's small numbers has."""
    specs = {s["key"]: s for s in cfg.lotteries}
    groups, _ = validate._expected_bonus(specs[key].get("expect", {}).get("bonus", 0))
    return groups


def check_typed(
    draw: Draw,
    wants: Sequence[int],
    draw_no: str,
    first: Sequence[str],
    again: Sequence[str],
) -> tuple[str | None, str]:
    """Judge a special number typed into the window -> (value to store, or
    None with the reason it was refused).

    The same three rules the console applies.  The draw number printed on
    the picture is asked for unless the reader already matched it, because
    the site has linked the previous day's picture before.  Every number has
    the length its rule gives.  And each is typed twice and must agree: a
    slip here prints a wrong number, the one thing the reader exists to
    prevent.
    """
    if not draw.bonus_checked:
        typed_no = "".join(str(draw_no or "").split())
        if not plain_digits(typed_no) or typed_no.lstrip("0") != str(draw.draw_no).lstrip("0"):
            return None, (
                "That is not draw {}. Type the draw number printed on the picture - "
                "the small box, not the big digits.".format(draw.draw_no)
            )
    if not wants or len(first) != len(wants) or len(again) != len(wants):
        return None, "Every number has to be filled in."

    parts = []
    for want, one, two in zip(wants, first, again):
        one, two = "".join(str(one).split()), "".join(str(two).split())
        if not (plain_digits(one) and len(one) == want):
            return None, "'{}' is not {} digits. Look at the picture again.".format(one, want)
        if one != two:
            return None, (
                "The two entries are not the same, so neither is trusted. "
                "Read the picture again."
            )
        parts.append(one)
    # Two numbers are joined with "+" so the split is kept with the value.
    return "+".join(parts), ""


def enter_special(cfg: config.Config, fetched: Fetched, key: str, value: str) -> Fetched:
    """Record a typed special number and check the sheet again.

    Saved against the sheet's day, not today's, so a rebuild finds it.
    Nothing is fetched or read again - what could be read was read on the
    first pass.
    """
    store.write_override(fetched.target, key, "bonus", value)
    sheet, report = build.assemble(
        cfg, fetched.target, fetched.site_dates, fetched.draws, fetched.scraped,
        read_special=False,
    )
    return Fetched(
        fetched.target, sheet, report, fetched.site_dates, fetched.draws,
        fetched.scraped, is_not_published(report),
    )


# ---- a sheet as rows to show ------------------------------------------

@dataclass(frozen=True)
class Row:
    """One lottery, ready to show on a screen."""

    key: str
    name_si: str
    source: str
    draw_no: str
    tiers: tuple[tuple[str, ...], ...]
    extras: tuple[tuple[str, str], ...]     # ("letter" | "super" | "zodiac", text), in print order
    small: tuple[tuple[str, tuple[str, ...]], ...] = field(default=())   # (prize label, items)
    small_from: str = ""                    # "html", "image" or "manual"
    small_named: bool = False               # each small number is shown with its name


_SMALL_PER_LINE = 2


def small_lines(row: Row) -> list[tuple[tuple[str, tuple[str, ...]], ...]]:
    """A row's small numbers, split into the lines the window shows them on.

    One line, except where the right side is wide as well: Lagna-Waasi has a
    sign and a number there, and the last of its four small numbers was cut
    off.  Those go two to a line."""
    if len(row.extras) < 2 or len(row.small) <= _SMALL_PER_LINE:
        return [row.small]
    return [row.small[i:i + _SMALL_PER_LINE] for i in range(0, len(row.small), _SMALL_PER_LINE)]


def table_rows(sheet: Sheet, cfg: config.Config) -> list[Row]:
    """The sheet's draws as rows, in the order and shape the sheet prints."""
    specs = {s["key"]: s for s in cfg.lotteries}
    rows = []
    for draw in sheet.draws:
        spec = specs.get(draw.key, {})
        if draw.zodiac:
            extras = [("zodiac", zodiac.sinhala(draw.zodiac))]
            if draw.super_number:
                extras.append(("super", draw.super_number))
        else:
            found = {"letter": draw.letter, "super": draw.super_number}
            order = (spec.get("right") or "letter super").split()
            order += [kind for kind in ("letter", "super") if kind not in order]
            extras = [(kind, found[kind]) for kind in order if found.get(kind)]
        small = render.bonus_numbers(draw, spec) if draw.bonus else []
        rows.append(Row(
            key=draw.key,
            name_si=draw.name_si,
            source=draw.source,
            draw_no=draw.draw_no,
            tiers=tuple(tuple(tier) for tier in draw.tiers),
            extras=tuple(extras),
            small=tuple((label, tuple(items)) for label, items in small),
            small_from=draw.bonus_source or "",
            small_named=bool(small) and render.has_captions(spec, small),
        ))
    return rows
