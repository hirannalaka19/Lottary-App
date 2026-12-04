"""Looking back through the saved sheets.

Every sheet that passed its checks is archived in data/archive/, one file a
day.  This module lists those days and answers "when did these numbers last
come up?".  It reads only what this PC has saved - days the app was never
run for are not in it, and the window says so.

Nothing here draws or asks; the History tab (gui_history.py) shows it.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import paths, store
from .models import Draw, Sheet

log = logging.getLogger(__name__)

_DAY_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")
_cache: dict[Path, tuple[float, Sheet]] = {}


@dataclass(frozen=True)
class Query:
    """What to look for: winning numbers (all of them, in one draw) and,
    optionally, the English letter."""

    numbers: tuple[int, ...] = ()
    letter: str | None = None

    @property
    def empty(self) -> bool:
        return not self.numbers and not self.letter

    def describe(self) -> str:
        parts = ["{:02d}".format(n) for n in self.numbers]
        if self.letter:
            parts.append("letter {}".format(self.letter))
        if len(parts) <= 1:
            return "".join(parts)
        return ", ".join(parts[:-1]) + " and " + parts[-1]


@dataclass(frozen=True)
class Hit:
    """One draw in which every searched number came up."""

    day: date
    key: str
    name_si: str
    name_en: str
    source: str
    draw_no: str
    numbers: tuple[str, ...]            # the draw's winning numbers, in print order
    letter: str | None


def parse_query(text: str) -> Query:
    """'07 18', '7,18' or 'K 23' -> Query.  ValueError says what is wrong."""
    numbers: list[int] = []
    letter = None
    for word in re.split(r"[\s,;/+-]+", text.strip()):
        if not word:
            continue
        if re.fullmatch(r"[A-Za-z]", word):
            if letter and letter != word.upper():
                raise ValueError("Only one letter can be searched for at a time.")
            letter = word.upper()
        elif re.fullmatch(r"[0-9]{1,2}", word):
            if int(word) not in numbers:
                numbers.append(int(word))
        else:
            raise ValueError(
                "'{}' is not a winning number. Type numbers of one or two digits, like "
                "07 18 - and a letter if you want one.".format(word))
    if not numbers and not letter:
        raise ValueError("Type the numbers to look for, like 07 18.")
    return Query(tuple(numbers), letter)


# ---- the saved days ----------------------------------------------------

def saved_days(archive: Path | None = None) -> list[date]:
    """Every day with a saved sheet, newest first."""
    folder = archive or paths.ARCHIVE_DIR
    if not folder.is_dir():
        return []
    days = []
    for file in folder.iterdir():
        if _DAY_FILE.match(file.name):
            try:
                days.append(date.fromisoformat(file.stem))
            except ValueError:
                continue
    return sorted(days, reverse=True)


def load_all(archive: Path | None = None) -> list[Sheet]:
    """Every saved sheet, newest first.  A file that cannot be read is
    skipped and logged, so one damaged day does not hide the rest."""
    folder = archive or paths.ARCHIVE_DIR
    sheets = []
    for day in saved_days(folder):
        sheet = _load(folder / "{}.json".format(day.isoformat()))
        if sheet is not None:
            sheets.append(sheet)
    return sheets


def _load(file: Path) -> Sheet | None:
    """Read one day's file, from memory when it has not changed since."""
    try:
        stamp = file.stat().st_mtime
        cached = _cache.get(file)
        if cached and cached[0] == stamp:
            return cached[1]
        sheet = store.read_sheet(file)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("could not read the saved sheet %s: %s", file, exc)
        return None
    _cache[file] = (stamp, sheet)
    return sheet


# ---- searching ---------------------------------------------------------

def winning_numbers(draw: Draw) -> tuple[str, ...]:
    """A draw's winning numbers as printed: every tier, then the super number."""
    found = tuple(n for tier in draw.tiers for n in tier)
    return found + ((draw.super_number,) if draw.super_number else ())


def _as_int(text: str) -> int | None:
    return int(text) if text.isdigit() else None


def search(sheets: list[Sheet], query: Query, key: str | None = None) -> list[Hit]:
    """Every draw, newest first, in which all the searched numbers came up
    (and the letter, if one was given).  *key* keeps to one lottery."""
    hits = []
    for sheet in sheets:
        for draw in sheet.draws:
            if key and draw.key != key:
                continue
            numbers = winning_numbers(draw)
            have = {_as_int(n) for n in numbers}
            if not set(query.numbers) <= have:
                continue
            if query.letter and (draw.letter or "").upper() != query.letter:
                continue
            hits.append(Hit(sheet.draw_date, draw.key, draw.name_si, draw.name_en,
                            draw.source, draw.draw_no, numbers, draw.letter))
    return hits


def summary(hits: list[Hit], query: Query, days: list[date], today: date,
            lottery: str = "") -> str:
    """One sentence on what the search found, in plain words."""
    looked = query.describe()
    where = " in {}".format(lottery) if lottery else ""
    if not days:
        return "No sheets are saved on this PC yet, so there is nothing to search."
    span = "{} saved day{} ({} to {})".format(
        len(days), "" if len(days) == 1 else "s",
        min(days).isoformat(), max(days).isoformat())
    together = " together" if len(query.numbers) + bool(query.letter) > 1 else ""
    if not hits:
        return "{} did not come up{}{} in the {}.".format(looked, together, where, span)
    last = hits[0]
    ago = (today - last.day).days
    when = {0: "today", 1: "yesterday"}.get(ago, "{} days ago".format(ago))
    return "{} came up{}{} {} time{} in the {}. Last: {}, draw {}, on {} - {}.".format(
        looked, together, where, len(hits), "" if len(hits) == 1 else "s", span,
        last.name_en or last.key, last.draw_no, last.day.isoformat(), when)
