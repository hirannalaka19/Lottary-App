"""On-disk archive of past sheets, plus manual overrides.

data/archive/YYYY-MM-DD.json   every sheet that was successfully printed
data/overrides/YYYY-MM-DD.json values typed in by hand for that day

An override file looks like:

    {
      "super_ball":  { "bonus": "89512" },
      "shanida":     { "bonus": "56392" },
      "ada_kotipathi": { "letter": "O" }
    }

Anything set here wins over what was scraped, and the sheet records that the
value was entered manually.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta
from pathlib import Path

from .models import Draw, Sheet

log = logging.getLogger(__name__)

from .paths import ARCHIVE_DIR, OVERRIDE_DIR

OVERRIDABLE = {"letter", "super_number", "zodiac", "draw_no", "bonus", "tiers"}


def _path(directory: Path, day: date) -> Path:
    return directory / f"{day.isoformat()}.json"


def save_sheet(sheet: Sheet) -> Path:
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    p = _path(ARCHIVE_DIR, sheet.draw_date)
    p.write_text(json.dumps(sheet.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("archived %s", p)
    return p


def load_sheet(day: date) -> Sheet | None:
    p = _path(ARCHIVE_DIR, day)
    if not p.exists():
        return None
    return read_sheet(p)


def read_sheet(p: Path) -> Sheet:
    """One archived sheet from its file.  A file that cannot be read raises
    OSError; one that is damaged, of whatever shape, raises ValueError."""
    raw = json.loads(p.read_text(encoding="utf-8"))
    try:
        return Sheet(
            draw_date=date.fromisoformat(raw["draw_date"]),
            sheet_code=raw.get("sheet_code", ""),
            draws=[Draw.from_dict(d) for d in raw.get("draws", [])],
            generated_at=raw.get("generated_at", ""),
        )
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("{} is damaged: {}".format(p, exc)) from exc


def previous_draw_numbers(day: date, lookback: int = 10) -> dict[str, tuple[str, date]]:
    """Most recent archived draw number for each lottery before *day*."""
    found: dict[str, tuple[str, date]] = {}
    for back in range(1, lookback + 1):
        earlier = day - timedelta(days=back)
        sheet = load_sheet(earlier)
        if sheet is None:
            continue
        for d in sheet.draws:
            found.setdefault(d.key, (d.draw_no, earlier))
    return found


def load_overrides(day: date) -> dict[str, dict]:
    p = _path(OVERRIDE_DIR, day)
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{p}: expected a JSON object keyed by lottery")
    for key, values in data.items():
        if not isinstance(values, dict):
            raise ValueError(f"{p}: entry for {key!r} must be an object")
        bad = set(values) - OVERRIDABLE
        if bad:
            raise ValueError(f"{p}: {key!r} has unsupported field(s) {sorted(bad)}")
    log.info("loaded %d manual override(s) from %s", len(data), p)
    return data


def write_override(day: date, key: str, field: str, value) -> Path:
    """Record one hand-entered value (used by 'fix' on the command line)."""
    if field not in OVERRIDABLE:
        raise ValueError(f"{field!r} cannot be overridden; choose from {sorted(OVERRIDABLE)}")
    OVERRIDE_DIR.mkdir(parents=True, exist_ok=True)
    p = _path(OVERRIDE_DIR, day)
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data.setdefault(key, {})[field] = value
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("saved override %s.%s = %r in %s", key, field, value, p)
    return p


def apply_overrides(draw: Draw, values: dict) -> None:
    """Apply one lottery's overrides onto a scraped draw."""
    for field, value in values.items():
        if field == "bonus":
            # Plain 0-9 only.  isdigit() would also let through full-width
            # and other scripts' digits, which would then be printed.  Two
            # numbers are written "615749+94299" - the split is kept, so the
            # checker can see the numbers are the right way round.
            raw = "+".join(str(v) for v in value) if isinstance(value, (list, tuple)) else str(value or "")
            parts = [p for p in re.split(r"[^0-9]+", raw) if p]
            draw.bonus = list("".join(parts))
            draw.bonus_parts = [len(p) for p in parts] if len(parts) > 1 else []
            draw.bonus_source = "manual"
            draw.bonus_label = draw.bonus_label or "Special"
            # A failed read's note - or a failed download's - would otherwise
            # be printed in red under the table.  The typed value has replaced
            # it, and the sheet already records that the number was entered
            # by hand.
            stale = ("special number could not be read", "could not download the special-number")
            draw.notes = [n for n in draw.notes if not n.startswith(stale)]
        elif field == "tiers":
            draw.tiers = [[str(n) for n in tier] for tier in value]
            _note(draw, "main numbers entered by hand")
        else:
            setattr(draw, field, str(value) if value is not None else None)
            _note(draw, f"{field} entered by hand")


def _note(draw: Draw, text: str) -> None:
    """Add a note once.  Overrides can be applied to the same draw twice in
    one run - once on the first pass and again after a value is typed in -
    and the sheet should not say "entered by hand" twice for it."""
    if text not in draw.notes:
        draw.notes.append(text)
