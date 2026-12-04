"""Checks that must pass before a sheet is allowed to print.

The sheet is meant to be trusted at a glance, so anything that cannot be
verified is reported as a problem rather than quietly printed.  Problems are
split into:

  errors   - printing is blocked
  warnings - printed, but called out on screen and in the run log
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .models import Draw
from .paths import LAUNCHER

LETTER_RE = re.compile(r"^[A-Z]$")
NUMBER_RE = re.compile(r"^\d{1,2}$")


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def merge(self, other: "Report") -> None:
        self.errors += other.errors
        self.warnings += other.warnings


def _expected_bonus(spec) -> tuple[list[int], bool]:
    """Read the 'bonus' rule -> (digits in each small number, optional).

    5 or "5" is one number of five digits.  "6+5" is two numbers, six digits
    and then five, printed one after the other - that is how Waasi's E-Bike
    and Rs. 25,000 numbers come.  "optional:" in front means the row still
    prints on a day the graphic is missing.
    """
    if spec in (None, 0, "0", False):
        return [], False
    if isinstance(spec, int):
        return [spec], False
    text = str(spec).strip()
    optional = text.startswith("optional:")
    if optional:
        text = text.split(":", 1)[1]
    groups = [int(part) for part in text.split("+") if part.strip()]
    if any(g <= 0 for g in groups):
        raise ValueError("bonus rule {!r} must give positive digit counts".format(spec))
    return groups, optional


def describe_bonus(groups: list[int]) -> str:
    """"5", or "6+5" for two numbers."""
    return "+".join(str(g) for g in groups)


def bonus_groups(digits: list[str], groups: list[int]) -> list[str]:
    """Split one flat run of digits back into the numbers it came from.

    The digits are kept flat everywhere - on the draw, in the archive, in a
    typed-in override - and only pulled apart to be shown.  If the count
    does not match the rule they are shown as they are, in one run.
    """
    flat = "".join(digits)
    if not groups or sum(groups) != len(flat):
        return [flat]
    out, at = [], 0
    for n in groups:
        out.append(flat[at:at + n])
        at += n
    return out


def check_draw(draw: Draw, spec: dict, day: date | None = None) -> Report:
    """Validate one lottery against its config entry.

    *day* is the sheet being built.  It is only used to name the day in the
    "type it in by hand" message, so that the command we print corrects the
    right day's file.
    """
    r = Report()
    where = "{} ({})".format(spec["key"], draw.name_en or spec["match"])
    expect = spec.get("expect", {}) or {}

    # --- draw number -------------------------------------------------
    if not re.fullmatch(r"\d{1,7}", draw.draw_no or ""):
        r.error("{}: draw number {!r} is not a plain number".format(where, draw.draw_no))

    # --- shape of the main numbers -----------------------------------
    want_tiers = expect.get("tiers")
    if want_tiers:
        got = [len(t) for t in draw.tiers]
        if got != list(want_tiers):
            r.error(
                "{}: expected number rows {} but read {} -> {}".format(
                    where, list(want_tiers), got, draw.tiers
                )
            )
    elif not draw.tiers:
        r.error("{}: no winning numbers were found".format(where))

    for tier in draw.tiers:
        for n in tier:
            if not NUMBER_RE.fullmatch(n):
                r.error("{}: {!r} is not a 1 or 2 digit number".format(where, n))

    # Ball draws cannot repeat a number; digit draws can.
    default_distinct = len(draw.tiers) == 1 and int(spec.get("pad", 1)) == 2
    if expect.get("distinct", default_distinct):
        flat = [n.lstrip("0") or "0" for t in draw.tiers for n in t]
        dupes = sorted({n for n in flat if flat.count(n) > 1})
        if dupes:
            r.error("{}: repeated number(s) {} in a single draw".format(where, dupes))

    # --- letter ------------------------------------------------------
    if expect.get("letter"):
        if not draw.letter:
            r.error("{}: an English letter was expected but none was found".format(where))
        elif not LETTER_RE.fullmatch(draw.letter):
            r.error("{}: letter {!r} is not a single A-Z character".format(where, draw.letter))
    elif draw.letter:
        r.warn("{}: a letter ({}) appeared but none was expected".format(where, draw.letter))

    # --- zodiac ------------------------------------------------------
    if expect.get("zodiac") and not draw.zodiac:
        r.error("{}: a zodiac sign was expected but none was found".format(where))
    if draw.zodiac and not expect.get("zodiac"):
        r.warn("{}: a zodiac sign ({}) appeared but none was expected".format(where, draw.zodiac))

    # --- extra highlighted number ------------------------------------
    if expect.get("super_number") and not draw.super_number:
        r.error("{}: the extra (highlighted) number was expected but not found".format(where))
    if draw.super_number and not expect.get("super_number"):
        r.warn("{}: an extra number ({}) appeared unexpectedly".format(where, draw.super_number))
    if draw.super_number and not NUMBER_RE.fullmatch(draw.super_number):
        r.error(
            "{}: extra number {!r} is not a 1 or 2 digit number".format(where, draw.super_number)
        )

    # --- small bonus digits ------------------------------------------
    want_groups, optional = _expected_bonus(expect.get("bonus", 0))
    got_bonus = len(draw.bonus)
    if not want_groups and got_bonus:
        r.warn("{}: {} bonus digit(s) appeared but none were expected".format(where, got_bonus))
    elif want_groups and got_bonus == 0 and not optional:
        r.error(
            "{}: {} bonus digits were expected but none were found".format(
                where, describe_bonus(want_groups)
            )
        )
    elif got_bonus and got_bonus != sum(want_groups):
        r.error(
            "{}: expected {} bonus digits, read {} {}".format(
                where, describe_bonus(want_groups), got_bonus, draw.bonus
            )
        )
    for d in draw.bonus:
        # [0-9] and not \d: this is the last check before the sheet is
        # rendered, and \d would pass a full-width or other script's digit.
        if not re.fullmatch(r"[0-9]", d):
            r.error("{}: bonus value {!r} is not a single digit".format(where, d))

    # When the numbers came with their split - read off the picture, or typed
    # with a "+" between - it must match the rule, or they are the wrong way
    # round: 94299+615749 has the right eleven digits and prints the wrong
    # two numbers.
    if (draw.bonus and draw.bonus_parts and want_groups
            and len(draw.bonus) == sum(want_groups) and draw.bonus_parts != want_groups):
        r.error(
            "{}: the special numbers are {} digits but {} was expected - "
            "they may be in the wrong order".format(
                where, describe_bonus(draw.bonus_parts), describe_bonus(want_groups)
            )
        )

    if (draw.bonus_image or draw.bonus_missing) and not draw.bonus:
        # Name the day on the command.  "fix" writes the correction into the
        # file for whichever day it is given and falls back to today, so a
        # sheet being rebuilt for yesterday would otherwise be told to type
        # the number into today's file, where the rebuild never looks for it.
        when = " --date {}".format(day.isoformat()) if day else ""
        r.error(
            "{}: this draw published a special-number graphic but {}. "
            "Enter them by hand with:  {} fix {} bonus <digits>{}".format(
                where,
                "the digits could not be read" if draw.bonus_image
                else "the picture could not be found on the page",
                LAUNCHER, spec["key"], when,
            )
        )

    for note in draw.notes:
        r.warn("{}: {}".format(where, note))

    return r


def check_sheet(
    draws: dict,
    specs: list,
    target: date,
    site_dates: dict,
    previous: dict,
) -> Report:
    """Validate the whole day's sheet."""
    r = Report()
    drift: list = []
    compared: dict = {}

    # every website must be reporting the day we are printing
    for site, iso in site_dates.items():
        if iso != target.isoformat():
            r.error(
                "{} is showing results for {}, not {}. The draw may not be published "
                "yet.".format(site, iso, target.isoformat())
            )

    for spec in specs:
        key = spec["key"]
        draw = draws.get(key)
        if draw is None:
            message = (
                "{}: '{}' was not found on the {} website. It may have been renamed "
                "there; if it is still missing tomorrow, the 'match' name in config.yaml "
                "needs changing.".format(key, spec["match"], spec["source"])
            )
            # A lottery marked "optional: true" simply leaves its row off the
            # sheet when it is not drawn that day.
            (r.warn if spec.get("optional") else r.error)(message)
            continue
        if draw.draw_date and draw.draw_date != target.isoformat():
            r.error(
                "{}: this draw is dated {}, expected {}".format(
                    key, draw.draw_date, target.isoformat()
                )
            )
        r.merge(check_draw(draw, spec, target))

        # Every one of these lotteries is drawn daily, so the draw number
        # must have moved on by exactly the number of days since the last sheet.
        prev = previous.get(key)
        if prev and draw.draw_no.isdigit() and prev[0].isdigit():
            compared[spec["source"]] = compared.get(spec["source"], 0) + 1
            gap = (target - prev[1]).days
            expected = int(prev[0]) + gap
            actual = int(draw.draw_no)
            if actual == int(prev[0]):
                r.error(
                    "{}: draw number {} is the same as on {} - the website has not "
                    "updated yet.".format(key, actual, prev[1].isoformat())
                )
            elif actual < int(prev[0]):
                r.error(
                    "{}: draw number went backwards ({} on {} -> {} today)".format(
                        key, prev[0], prev[1].isoformat(), actual
                    )
                )
            elif actual != expected:
                drift.append((spec["source"], key, actual, expected, prev[0], prev[1]))

    # A draw number that has not advanced by one per day usually means a day
    # with no draw - a public holiday.  The two boards keep their own draw
    # calendars, so this is judged per site: when every lottery from one site
    # is short by the same amount, that is plainly a skipped draw day and is
    # said once instead of eight times.
    if drift:
        remaining = []
        for source in sorted({d[0] for d in drift}):
            theirs = [d for d in drift if d[0] == source]
            amounts = {exp - act for _, _, act, exp, _, _ in theirs}
            if len(amounts) == 1 and len(theirs) == compared.get(source, 0) > 1:
                gap = amounts.pop()
                since = min(d[5] for d in theirs)
                if gap > 0:
                    r.warn(
                        "all {} {} draw numbers are {} behind a draw-every-day count from "
                        "{}. That normally means {} was not drawn on {} day(s) since then "
                        "- a holiday - rather than anything wrong with today's results.".format(
                            len(theirs), source, gap, since.isoformat(), source, gap
                        )
                    )
                else:
                    # The other direction: the numbers have run on faster than
                    # the days have.  An extra draw is the usual reason, and it
                    # is as harmless as a skipped one - but it is not a holiday,
                    # so it must not be described as one.  Saying a site is
                    # "-1 behind" and "was not drawn on -1 day(s)" reads as a
                    # fault in the sheet when nothing is wrong.
                    extra = -gap
                    r.warn(
                        "all {} {} draw numbers are {} ahead of a draw-every-day count "
                        "from {}. That normally means {} held {} extra draw(s) since "
                        "then, rather than anything wrong with today's results.".format(
                            len(theirs), source, extra, since.isoformat(), source, extra
                        )
                    )
            else:
                remaining += theirs
        for _, key, actual, expected, prev_no, prev_day in remaining:
            r.warn(
                "{}: draw number is {} but {} was expected from {} on {}".format(
                    key, actual, expected, prev_no, prev_day.isoformat()
                )
            )

    extra = set(draws) - {s["key"] for s in specs}
    for key in sorted(extra):
        r.warn("{}: found on the website but not configured, so not printed".format(key))

    return r


def compare(a: dict, b: dict) -> list:
    """Differences between two independent scrapes of the same day."""
    diffs = []
    for key in sorted(set(a) | set(b)):
        da, db = a.get(key), b.get(key)
        if da is None or db is None:
            diffs.append("{}: present in only one of the two reads".format(key))
            continue
        for f in ("draw_no", "tiers", "letter", "super_number", "zodiac"):
            va, vb = getattr(da, f), getattr(db, f)
            if va != vb:
                diffs.append("{}.{}: first read {!r}, second read {!r}".format(key, f, va, vb))
    return diffs
