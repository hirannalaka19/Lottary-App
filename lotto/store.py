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
from datetime import date, timedelta
from pathlib import Path

from .models import Draw, Sheet

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "data" / "archive"
OVERRIDE_DIR = ROOT / "data" / "overrides"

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
    raw = json.loads(p.read_text(encoding="utf-8"))
    return Sheet(
        draw_date=date.fromisoformat(raw["draw_date"]),
        sheet_code=raw.get("sheet_code", ""),
        draws=[Draw.from_dict(d) for d in raw.get("draws", [])],
        generated_at=raw.get("generated_at", ""),
    )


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
        if len(found) >= 16:
            break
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
            digits = [c for c in str(value) if c.isdigit()] if isinstance(value, str) else list(value)
            draw.bonus = [str(d) for d in digits]
            draw.bonus_source = "manual"
            draw.bonus_label = draw.bonus_label or "Special"
        elif field == "tiers":
            draw.tiers = [[str(n) for n in tier] for tier in value]
            draw.notes.append("main numbers entered by hand")
        else:
            setattr(draw, field, str(value) if value is not None else None)
            draw.notes.append(f"{field} entered by hand")
