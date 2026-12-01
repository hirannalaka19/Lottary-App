"""Data model for one lottery draw and for a whole day's sheet."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date


@dataclass
class Draw:
    """One lottery result, normalised across both websites."""

    key: str                                # canonical id, e.g. "mega_power"
    source: str                             # "NLB" or "DLB"
    name_en: str = ""                       # name as printed on the website
    name_si: str = ""                       # Sinhala name for the sheet
    draw_no: str = ""                       # draw number as text (leading zeros stripped)
    draw_date: str = ""                     # ISO date the website reported
    tiers: list[list[str]] = field(default_factory=list)   # main numbers, one list per printed row
    letter: str | None = None               # English letter, e.g. "U"
    super_number: str | None = None         # Mega Power super no / Kapruka highlighted no
    zodiac: str | None = None               # canonical English sign, e.g. "PISCES"
    bonus_label: str | None = None          # "Sunday Bonus", "Promotional Draw", "Super Cash"
    bonus: list[str] = field(default_factory=list)         # small digits printed under the numbers
    bonus_source: str | None = None         # "html", "image", "manual"
    bonus_image: str | None = None          # URL of the DLB special-draw graphic
    bonus_missing: bool = False             # the site shows the special-draw icon but no graphic
    bonus_reason: str | None = None         # why the graphic could not be read, if it could not
    bonus_mismatch: bool = False            # the graphic belongs to another draw or day
    bonus_checked: bool = False             # the graphic's own draw number and date matched
    bonus_parts: list[int] = field(default_factory=list)   # digits in each number, when known
    bonus_labels: list[str] = field(default_factory=list)  # the site's caption for each number
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Draw":
        allowed = {f for f in Draw.__dataclass_fields__}
        return Draw(**{k: v for k, v in d.items() if k in allowed})


@dataclass
class Sheet:
    """A full day's sheet: the date, the sheet code and the draws in print order."""

    draw_date: date
    sheet_code: str
    draws: list[Draw]
    generated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "draw_date": self.draw_date.isoformat(),
            "sheet_code": self.sheet_code,
            "generated_at": self.generated_at,
            "draws": [d.to_dict() for d in self.draws],
        }
