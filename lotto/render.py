"""Build the printable HTML for a day's sheet.

The HTML is deliberately self-contained (fonts come from Windows, the zodiac
icons are inlined as data URIs) so the file can be opened, checked and printed
on its own, and so the PDF step is a straight conversion with nothing to fetch.
"""
from __future__ import annotations

import html
from datetime import date

from . import assets, validate, zodiac
from .config import Config
from .models import Draw, Sheet

SI_MONTHS = [
    "ජනවාරි", "පෙබරවාරි", "මාර්තු", "අප්‍රේල්", "මැයි", "ජූනි",
    "ජූලි", "අගෝස්තු", "සැප්තැම්බර්", "ඔක්තෝබර්", "නොවැම්බර්", "දෙසැම්බර්",
]

# Indexed the way date.weekday() counts, i.e. Monday first.
SI_WEEKDAYS = [
    "සඳුදා",            # Monday
    "අඟහරුවාදා",        # Tuesday
    "බදාදා",            # Wednesday
    "බ්‍රහස්පතින්දා",    # Thursday
    "සිකුරාදා",         # Friday
    "සෙනසුරාදා",        # Saturday
    "ඉරිදා",            # Sunday
]


def _esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


# Rough widths, in em, of the bold digits used for the winning numbers.
# Only used to work out how much space a row can spare, so approximate
# values are fine - the fit is checked with a safety margin below.
_DIGIT_EM = 0.60
_SEP_EM = 0.64          # the "/" plus the small margins either side of it


def _gap_for(draw: Draw, cfg: Config) -> float:
    """How much space to put either side of each number, in em.

    Rows with four numbers have room to spare, so they get the full spacing
    asked for in config.yaml.  The tiered rows (Ada Sampatha, Jaya Sampatha)
    print eleven digits and two separators on one line, so they get whatever
    is left once the digits are accounted for.  Without this the long rows
    would run past the edge of the column.
    """
    lay = cfg.layout
    want = float(lay.get("number_gap_em", 0.70))
    least = float(lay.get("number_gap_min_em", 0.16))

    items = sum(len(tier) for tier in draw.tiers)
    if not items:
        return want

    # Width of the middle column, in em of the number font size.
    page_w = 210.0 if str(lay.get("page", "A4")).upper() == "A4" else 216.0
    usable_mm = page_w - 2 * float(lay.get("margin_side_mm", 14))
    column_mm = usable_mm * float(lay.get("col_numbers_pct", 62.0)) / 100.0
    column_mm -= 3.0                                   # the cell's own padding
    em_mm = float(lay.get("number_pt", 21)) * 25.4 / 72.0
    available = (column_mm / em_mm) * 0.97             # leave a little slack

    digits = sum(len(n) for tier in draw.tiers for n in tier)
    separators = max(0, len(draw.tiers) - 1)
    fixed = digits * _DIGIT_EM + separators * _SEP_EM

    spare = available - fixed
    fits = spare / (2 * items)
    return round(max(least, min(want, fits)), 3)


def _numbers_cell(draw: Draw, cfg: Config, spec: dict) -> str:
    """Middle column: the winning numbers, plus any small bonus digits.

    A row with more than one small number - Waasi's E-Bike number and its
    Rs. 25,000 number - prints them on the one line with a wider space
    between, so every row keeps the same height.
    """
    tiers = []
    for tier in draw.tiers:
        tiers.append(
            "".join('<span class="n">{}</span>'.format(_esc(n)) for n in tier)
        )
    body = '<span class="sep">/</span>'.join(tiers)

    gap = _gap_for(draw, cfg)
    out = '<div class="tier" style="--gap:{}em">{}</div>'.format(gap, body)
    if draw.bonus:
        shown = bonus_numbers(draw, spec)
        if has_captions(spec, shown):
            return _captioned_cell(body, gap, shown, cfg)
        labels = [label for label, _ in shown]
        parts = ["".join(items) for _, items in shown]
        numbers = [
            ('<span class="blab">{} -</span>'.format(_esc(label)) if label else "")
            + "".join('<span class="b">{}</span>'.format(_esc(d)) for d in items)
            for label, items in shown
        ]
        gap, group_gap = _bonus_gaps_for(parts, cfg, labels)
        out += '<div class="bonus" style="--bg:{}em;--bgg:{}em">{}</div>'.format(
            gap, group_gap, '<span class="bgap"></span>'.join(numbers)
        )
    return out


def has_captions(spec: dict, shown: list) -> bool:
    """Is every small number to be shown under a name of its own?"""
    return bool(spec.get("bonus_captions")) and all(label for label, _ in shown)


_CAPTION_GAP_MM = 2.0
# Widths of bold letters in em, a little generous, for fitting the names.
_NARROW, _WIDE = frozenset(" iljI.,'-/|()!:;"), frozenset("mwMW")


def _caption_em(name: str) -> float:
    """About how wide a name is, in em of its own type."""
    return sum(
        0.30 if c in _NARROW else 0.90 if c in _WIDE else 0.40 if c in "frt"
        else 0.66 if c.isupper() else 0.58
        for c in name
    )
_CAPTION_LINE = 1.1
_CAPTION_TOP_MM = 0.2
_CAPTIONED_TIER_LINE = 0.95     # digits only, so they can sit tighter than usual


def _caption_pt(names: list, cfg: Config) -> float:
    """Type size for the names: as asked for, or smaller if they would not
    fit side by side - the cell clips rather than wraps."""
    want = float(cfg.layout.get("bonus_caption_pt", 5.5))
    room = _numbers_column_mm(cfg) - max(0, len(names) - 1) * _CAPTION_GAP_MM
    ems = sum(_caption_em(n) for n in names)
    return round(min(want, room / (ems * _PT_MM)), 2) if ems else want


def _captioned_cell(body: str, gap: float, shown: list, cfg: Config) -> str:
    """The winning numbers, and under them each small number below its name.

    The lines are set tight so the row is no taller than the others."""
    blocks = "".join(
        '<div><div class="cap">{}</div><div class="capnum">{}</div></div>'.format(
            _esc(label), "".join('<span class="b">{}</span>'.format(_esc(d)) for d in items))
        for label, items in shown
    )
    return (
        '<div class="tier tight" style="--gap:{}em">{}</div>'
        '<div class="caps" style="--cap:{}pt">{}</div>'
    ).format(gap, body, _caption_pt([label for label, _ in shown], cfg), blocks)


def bonus_numbers(draw: Draw, spec: dict) -> list[tuple[str, list[str]]]:
    """A draw's small numbers as they are shown: (prize label, items) each.

    The items are single digits, except where the lottery's bonus_lead says
    a number opens with a few digits that belong together - Mahajana
    Sampatha's car number is "18" and then five digits.  Used by the sheet,
    the console table and the window, so all three always agree.
    """
    # The draw knows its own split when the numbers were read off the
    # picture or typed in; an older archive falls back to the rule.
    groups = draw.bonus_parts
    if sum(groups) != len(draw.bonus):
        groups, _ = validate._expected_bonus((spec.get("expect") or {}).get("bonus", 0))
    parts = validate.bonus_groups(draw.bonus, groups)
    labels = bonus_labels(spec, parts)
    if spec.get("bonus_captions") and len(draw.bonus_labels) == len(parts):
        labels = list(draw.bonus_labels)        # the site's own name for each number
    leads = [int(n) for n in (spec.get("bonus_lead") or [])]
    if len(leads) != len(parts):
        leads = [0] * len(parts)
    return [(label, _lead_items(part, lead)) for part, label, lead in zip(parts, labels, leads)]


def _lead_items(part: str, lead: int) -> list[str]:
    """One number's digits, its first *lead* of them kept together as one item."""
    if not 0 < lead < len(part):
        return list(part)
    return [part[:lead]] + list(part[lead:])


def bonus_labels(spec: dict, parts: list) -> list[str]:
    """The prize to print in front of each small number, or blanks.

    Set with bonus_labels in config.yaml - Supiri Dhana Sampatha's are
    ["200", "40"], printed "200 - 5 6 7   40 - 5 2 1".  They are only used
    when there is exactly one per number, so a label can never end up in
    front of the wrong one.
    """
    labels = [str(x) for x in (spec.get("bonus_labels") or [])]
    return labels if len(labels) == len(parts) else [""] * len(parts)


def _numbers_column_mm(cfg: Config) -> float:
    """Width of the middle column's content, in mm."""
    lay = cfg.layout
    page_w = 210.0 if str(lay.get("page", "A4")).upper() == "A4" else 216.0
    usable_mm = page_w - 2 * float(lay.get("margin_side_mm", 14))
    return usable_mm * float(lay.get("col_numbers_pct", 62.0)) / 100.0 - 3.0


def _bonus_width_em(parts: list, gap: float, group_gap: float, labels=()) -> float:
    """How wide a line of small numbers is, in em of the small type."""
    digits = sum(len(p) for p in parts)
    label_em = sum((len(x) + 2) * _DIGIT_EM + 0.3 for x in labels if x)
    return digits * (_DIGIT_EM + 2 * gap) + max(0, len(parts) - 1) * group_gap + label_em


def _bonus_gaps_for(parts: list, cfg: Config, labels=()) -> tuple[float, float]:
    """Spacing for the small numbers: as asked for, unless the line is too long.

    Ayubo prints seventeen small digits in three numbers on one line, which
    at the usual spacing would run past the column - and the cell clips
    rather than wraps, so the end of the last number would simply vanish.
    The spacing is closed up just enough to fit instead.
    """
    lay = cfg.layout
    gap = float(lay.get("bonus_gap_em", 0.55))
    group_gap = float(lay.get("bonus_group_gap_em", 2.2))
    em_mm = float(lay.get("bonus_pt", 9)) * _PT_MM
    available = _numbers_column_mm(cfg) / em_mm * 0.95
    digits = sum(len(p) for p in parts)
    fixed = digits * _DIGIT_EM + _bonus_width_em([], 0, 0, labels)
    spacing = _bonus_width_em(parts, gap, group_gap, labels) - fixed
    if spacing <= 0 or _bonus_width_em(parts, gap, group_gap, labels) <= available:
        return gap, group_gap
    factor = max(0.2, (available - fixed) / spacing)
    return round(gap * factor, 3), round(group_gap * factor, 3)


# Approximate widths, in em, of the bold capitals used in the right column.
# "I" is barely a third the width of "M", so a single average would either
# waste space or overflow depending on which letter came up that day.
_LETTER_EM = {
    "I": 0.30, "J": 0.46, "L": 0.58, "F": 0.58, "T": 0.62, "Z": 0.62,
    "E": 0.63, "S": 0.64, "Y": 0.64, "P": 0.64, "A": 0.68, "B": 0.68,
    "C": 0.69, "V": 0.68, "X": 0.68, "K": 0.70, "R": 0.70, "D": 0.72,
    "U": 0.72, "G": 0.74, "H": 0.74, "N": 0.74, "O": 0.76, "Q": 0.78,
    "M": 0.92, "W": 0.92,
}
_LETTER_DEFAULT = 0.74


def _extra_gap_for(draw: Draw, cfg: Config) -> float:
    """Space between the extra number and the letter, in em.

    Only Mega Power and Kapruka print both, and they are the tightest fit on
    the sheet: "33 Z" has to sit inside a column barely three characters wide.
    So the gap is measured against what is actually left after the glyphs.
    """
    lay = cfg.layout
    want = float(lay.get("extra_gap_em", 1.10))
    least = float(lay.get("extra_gap_min_em", 0.25))

    if not (draw.letter and draw.super_number):
        return want

    page_w = 210.0 if str(lay.get("page", "A4")).upper() == "A4" else 216.0
    usable_mm = page_w - 2 * float(lay.get("margin_side_mm", 14))
    column_mm = usable_mm * float(lay.get("col_extra_pct", 15.5)) / 100.0
    column_mm -= 3.0                                   # the cell's own padding
    em_mm = float(lay.get("extra_pt", 24)) * 25.4 / 72.0
    available = (column_mm / em_mm) * 0.96

    glyphs = len(draw.super_number) * _DIGIT_EM
    glyphs += _LETTER_EM.get(draw.letter.upper(), _LETTER_DEFAULT)

    return round(max(least, min(want, available - glyphs)), 3)


def _extra_cell(draw: Draw, spec: dict, cfg: Config) -> str:
    """Right column: the letter, the extra number, or the zodiac sign.

    Lagna-Waasi has a sign and an extra number: they stand side by side.
    """
    if draw.zodiac:
        name = _esc(zodiac.sinhala(draw.zodiac))
        block = '<div class="zname">{}</div>'.format(name)
        if cfg.lay("show_zodiac_icon", True):
            uri = assets.icon_data_uri(draw.zodiac)
            if uri:
                block += '<img class="zicon" src="{}" alt="{}">'.format(uri, _esc(draw.zodiac))
        if draw.super_number:
            return (
                '<div class="zpair"><div>{}</div><span class="supernum">{}</span></div>'.format(
                    block, _esc(draw.super_number))
            )
        return block

    parts = []
    letter = '<span class="letter">{}</span>'.format(_esc(draw.letter)) if draw.letter else ""
    extra = (
        '<span class="supernum">{}</span>'.format(_esc(draw.super_number))
        if draw.super_number
        else ""
    )
    spacer = '<span class="egap" style="width:{}em"></span>'.format(
        _extra_gap_for(draw, cfg)
    )
    order = (spec.get("right") or "letter super").split()
    for token in order:
        if token == "letter" and letter:
            parts.append(letter)
        elif token == "super" and extra:
            parts.append(extra)
    # anything the order did not mention still gets printed
    if letter and letter not in parts:
        parts.insert(0, letter)
    if extra and extra not in parts:
        parts.append(extra)
    # A spacer element keeps the two apart by an exact, measured amount.
    return spacer.join(parts)


def _sinhala_date(day: date, cfg: Config | None = None) -> str:
    """The draw date written in Sinhala, e.g. '2026 අගෝස්තු 24 සඳුදා'.

    The wording can be rearranged with header_date_format in config.yaml.
    """
    template = "{year} {month} {day} {weekday}"
    if cfg is not None:
        template = cfg.lay("header_date_format", template)
    return template.format(
        year=day.year,
        month=SI_MONTHS[day.month - 1],
        day=day.day,
        weekday=SI_WEEKDAYS[day.weekday()],
        day2="{:02d}".format(day.day),
        month2="{:02d}".format(day.month),
    )


_PAGE_HEIGHT_MM = {"A4": 297.0, "LETTER": 279.4, "LEGAL": 355.6}

_PT_MM = 25.4 / 72.0
_HEAD_MIN_MM = 10.0        # matches min-height on .head in the stylesheet
_HEAD_MARGIN_MM = 3.0      # the gap between the block and the table


_NUMBERS_LINE = 1.15       # line-height of the date in numbers; digits only,
                           # so it can sit tighter than the Sinhala


def _shows_numbers(cfg: Config, where: str) -> bool:
    """The date in numbers is printed once, in the block above the table."""
    return where == "head" and bool(cfg.lay("show_header_numbers", True))


def _numbers_date(day: date, cfg: Config) -> str:
    """The draw date in plain numbers, e.g. '2026-12-01'.

    The wording can be rearranged with header_numbers_format in config.yaml.
    """
    template = cfg.lay("header_numbers_format", "{year}-{month2}-{day2}")
    return template.format(
        year=day.year,
        month=day.month,
        day=day.day,
        day2="{:02d}".format(day.day),
        month2="{:02d}".format(day.month),
    )


def _header_numbers_mm(cfg: Config) -> float:
    """The height of the line with the date in numbers."""
    return float(cfg.layout.get("header_numbers_pt", 24)) * _NUMBERS_LINE * _PT_MM


def _date_block_mm(cfg: Config, where: str) -> float:
    """How much vertical space one date block actually takes.

    The block above the table ("head") is the taller of the two: it also
    carries the date in numbers.  Worked out from the type sizes rather than
    fixed, because a block that turns out taller than reserved gets split
    across the page break - the Sinhala line stays put and the small date and
    code box slide onto a second sheet.
    """
    lay = cfg.layout
    height = float(lay.get("header_date_pt", 16)) * 1.3 * _PT_MM
    if lay.get("show_header_date_iso", True):
        height += float(lay.get("header_date_sub_pt", 8.5)) * 1.25 * _PT_MM + 0.3
    if _shows_numbers(cfg, where):
        height += _header_numbers_mm(cfg)
    return max(height, _HEAD_MIN_MM) + _HEAD_MARGIN_MM


def _date_block(sheet: Sheet, cfg: Config, *, where: str) -> str:
    """The centred Sinhala date, with the sheet code on its right.

    Above the table the same date follows underneath in plain numbers.
    """
    sub = ""
    if _shows_numbers(cfg, where):
        sub += '<div class="numdate">{}</div>'.format(
            _esc(_numbers_date(sheet.draw_date, cfg))
        )
    if cfg.lay("show_header_date_iso", True):
        sub += '<div class="sub">{}</div>'.format(_esc(sheet.draw_date.strftime("%Y-%m-%d")))
    day = '<div class="day">{}{}</div>'.format(
        _esc(_sinhala_date(sheet.draw_date, cfg)), sub
    )

    show_code = True
    if where == "below":
        show_code = bool(cfg.lay("footer_show_code", True))
    code = (
        '<div class="code">{}</div>'.format(_esc(sheet.sheet_code)) if show_code else ""
    )
    return (
        '<div class="head {}">'
        '<div class="side"></div>{}'
        '<div class="side right">{}</div>'
        "</div>"
    ).format(where, day, code)


# A warning printed under the sheet is 7.5pt type; allow two lines each, and
# print no more than two of them - the rest are on screen and in the log.
_WARN_PT = 7.5
_WARN_LINE_MM = _WARN_PT * 1.2 * _PT_MM
_WARN_MARGIN_MM = 2.0
_WARNINGS_ON_SHEET = 2
# Two lines of 7.5pt type across the page hold about 270 characters; a longer
# warning is cut short with an ellipsis rather than clipped without a sign.
_WARN_MAX_CHARS = 250


def _warnings_mm(count: int) -> float:
    """Room to leave for the warnings printed under the sheet, if any.

    Left out of the sum, a single warning line was enough to push itself
    onto a second page - the table fills the page exactly, so there was
    nowhere else for it to go.
    """
    count = min(count, _WARNINGS_ON_SHEET)
    if count <= 0:
        return 0.0
    return _WARN_MARGIN_MM + count * 2 * _WARN_LINE_MM


def _table_height_mm(cfg: Config, warnings: int = 0) -> float:
    """How tall to make the table so the sheet is exactly one page.

    The rows are stretched to fill whatever is left after the date blocks
    and any warnings, so nothing printed below the table can push the sheet
    onto a second page.  A table_height_mm set in config.yaml is honoured
    but never allowed to exceed what actually fits.
    """
    lay = cfg.layout
    page = _PAGE_HEIGHT_MM.get(str(lay.get("page", "A4")).upper(), 297.0)
    printable = page - 2 * float(lay.get("margin_top_mm", 12))

    used = 0.0
    if lay.get("show_header_date", True):
        used += _date_block_mm(cfg, "head")
    if lay.get("show_footer_date", True):
        used += _date_block_mm(cfg, "below")
    if lay.get("show_footer", False):
        used += 6.0
    used += _warnings_mm(warnings)

    fits = printable - used - 3.0          # slack for rounding and borders
    asked = lay.get("table_height_mm")
    return round(min(float(asked), fits) if asked else fits, 1)


# The cell border, and what padding adds to a cell's content top and bottom.
_BORDER_MM = 1.1 * _PT_MM
# The padding is tight because the date in numbers takes its line from the rows.
_CELL_PAD_MM = 0.7
_CELL_CHROME_MM = 2 * _CELL_PAD_MM


def _row_height_mm(cfg: Config, rows: int, warnings: int = 0) -> float:
    """Every row is the same height: the table's height shared out equally.

    Left to itself a table gives a row with more in it more room, so the
    rows with small bonus digits or a zodiac picture came out taller than
    the rest.  Setting each row's height outright keeps the sheet even.

    The borders between the rows are taken off first.  They are not part of
    a row's own height, and with seventeen of them they add up to the few
    millimetres that once pushed the last row onto a second page.
    """
    rows = max(rows, 1)
    return round((_table_height_mm(cfg, warnings) - (rows + 1) * _BORDER_MM) / rows, 2)


def _tallest_content_mm(cfg: Config) -> float:
    """The most any cell's contents can need, in mm, from the type sizes.

    Worked out the same way the stylesheet below lays them out, so the test
    that keeps the sheet on one page can see a row that would not fit before
    the browser does.  Three shapes of cell compete: a name over its draw
    number, numbers over a line of bonus digits, and a zodiac name over its
    picture.
    """
    lay = cfg.layout
    name = (float(lay.get("name_pt", 12)) * 1.3 + float(lay.get("drawno_pt", 9)) * 1.35) * _PT_MM + 0.4
    numbers = (float(lay.get("number_pt", 21)) * 1.15 + float(lay.get("bonus_pt", 9)) * 1.2) * _PT_MM + 0.6
    if any(s.get("bonus_captions") for s in cfg.lotteries):
        captioned = (float(lay.get("number_pt", 21)) * _CAPTIONED_TIER_LINE
                     + float(lay.get("bonus_caption_pt", 5.5)) * _CAPTION_LINE
                     + float(lay.get("bonus_pt", 9))) * _PT_MM + _CAPTION_TOP_MM
        numbers = max(numbers, captioned)
    zodiac = float(lay.get("zodiac_name_pt", 11)) * 1.25 * _PT_MM
    if lay.get("show_zodiac_icon", True):
        zodiac += 0.6 + float(lay.get("zodiac_icon_mm", 7))
    extra = float(lay.get("extra_pt", 24)) * 1.1 * _PT_MM
    return round(max(name, numbers, zodiac, extra) + _CELL_CHROME_MM, 2)


def _css(cfg: Config, rows: int, warnings: int = 0) -> str:
    lay = cfg.layout
    return """
@page {{
    size: {page};
    margin: {mt}mm {ms}mm {mt}mm {ms}mm;
}}
* {{ box-sizing: border-box; }}
html, body {{
    margin: 0;
    padding: 0;
    font-family: "{font}", "Iskoola Pota", "Noto Sans Sinhala", sans-serif;
    color: #000;
    background: #fff;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
}}

/* ---- header ------------------------------------------------------- */
.head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 3mm;
    min-height: 10mm;
}}
.head.below {{
    margin-bottom: 0;
    margin-top: 3mm;
}}
/* Equal side panels keep the date centred on the page while the code box
   stays hard against the right margin. */
.head .side {{ flex: 1 1 0; display: flex; min-width: 0; }}
.head .side.right {{ justify-content: flex-end; }}
.head .day {{
    flex: 0 1 auto;
    text-align: center;
    font-size: {header_pt}pt;
    font-weight: 700;
    line-height: 1.3;
    white-space: nowrap;
    padding: 0 2mm;
}}
.head .day .numdate {{
    font-size: {header_numbers_pt}pt;
    line-height: {numbers_line};
}}
.head .day .sub {{
    font-size: {header_sub_pt}pt;
    font-weight: 400;
    letter-spacing: 0.03em;
    margin-top: 0.3mm;
}}
.code {{
    border: 1.6pt solid #000;
    border-radius: 1.5mm;
    padding: 1.2mm 4mm;
    font-size: 19pt;
    font-weight: 700;
    letter-spacing: 0.02em;
    line-height: 1.15;
    white-space: nowrap;
}}

/* ---- the results table -------------------------------------------- */
table.results {{
    width: 100%;
    height: {table_h}mm;      /* stretch the rows so the sheet fills the page */
    border-collapse: collapse;
    table-layout: fixed;
}}
table.results tr {{ height: {row_h}mm; }}   /* every row the same */
table.results td {{
    border: 1.1pt solid #000;
    padding: {cell_pad}mm 1.5mm;
    vertical-align: middle;
    text-align: center;
    overflow: hidden;
}}
td.name  {{ width: {w_name}%;  }}
td.nums  {{ width: {w_nums}%;  }}
td.extra {{ width: {w_extra}%; }}

td.name .si {{
    font-size: {name_pt}pt;
    font-weight: 700;
    line-height: 1.3;
    word-break: keep-all;
}}
td.name .no {{
    font-size: {drawno_pt}pt;
    font-weight: 700;
    line-height: 1.35;
    margin-top: 0.4mm;
}}

td.nums .tier {{
    font-size: {number_pt}pt;
    font-weight: 700;
    line-height: 1.15;
    white-space: nowrap;
}}
td.nums .n {{ display: inline-block; margin: 0 var(--gap, 0.30em); }}
td.nums .sep {{ display: inline-block; margin: 0 0.16em; font-weight: 700; }}
td.nums .bonus {{
    font-size: {bonus_pt}pt;
    font-weight: 700;
    line-height: 1.2;
    margin-top: 0.6mm;
    white-space: nowrap;
}}
td.nums .tight {{ line-height: {tight_line}; }}
td.nums .caps {{
    display: flex;
    justify-content: space-between;
    margin-top: {cap_top}mm;
    font-weight: 700;
    white-space: nowrap;
}}
td.nums .cap {{ font-size: var(--cap); line-height: {cap_line}; }}
td.nums .capnum {{ --bg: 0.28em; font-size: {bonus_pt}pt; line-height: 1; }}
td.nums .b {{ display: inline-block; margin: 0 var(--bg, {bonus_gap}em); }}
td.nums .blab {{ display: inline-block; margin-right: 0.3em; }}
td.nums .bgap {{ display: inline-block; width: var(--bgg, {bonus_group_gap}em); }}

td.extra .letter {{
    font-size: {extra_pt}pt;
    font-weight: 700;
    line-height: 1.1;
}}
td.extra .supernum {{
    font-size: {extra_pt}pt;
    font-weight: 700;
    line-height: 1.1;
}}
td.extra .egap {{
    display: inline-block;
    font-size: {extra_pt}pt;
}}
td.extra .zname {{
    font-size: {zname_pt}pt;
    font-weight: 700;
    line-height: 1.25;
}}
td.extra .zicon {{
    display: block;
    margin: 0.6mm auto 0;
    height: {zicon}mm;
    width: auto;
    max-width: 92%;
    object-fit: contain;
}}
td.extra .zpair {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 1.8mm;
    white-space: nowrap;
}}

/* ---- footer ------------------------------------------------------- */
.foot {{
    margin-top: 2.5mm;
    font-size: 7pt;
    color: #444;
    display: {foot};
    justify-content: space-between;
}}
.warn {{
    margin-top: 2mm;
    font-size: {warn_pt}pt;
    line-height: 1.2;
    color: #7a0000;
    max-height: {warn_h}mm;    /* exactly the room the table left for it */
    overflow: hidden;          /* so it can never spill onto a second page */
}}
""".format(
        page=lay.get("page", "A4"),
        mt=lay.get("margin_top_mm", 12),
        ms=lay.get("margin_side_mm", 14),
        font=lay.get("font_family", "Nirmala UI"),
        w_name=lay.get("col_name_pct", 22.5),
        w_nums=lay.get("col_numbers_pct", 62.0),
        w_extra=lay.get("col_extra_pct", 15.5),
        name_pt=lay.get("name_pt", 12),
        drawno_pt=lay.get("drawno_pt", 9),
        number_pt=lay.get("number_pt", 21),
        bonus_pt=lay.get("bonus_pt", 9),
        extra_pt=lay.get("extra_pt", 24),
        zname_pt=lay.get("zodiac_name_pt", 11),
        zicon=lay.get("zodiac_icon_mm", 7),
        tight_line=_CAPTIONED_TIER_LINE,
        cap_top=_CAPTION_TOP_MM,
        cap_line=_CAPTION_LINE,
        bonus_gap=lay.get("bonus_gap_em", 0.55),
        bonus_group_gap=lay.get("bonus_group_gap_em", 2.2),
        header_pt=lay.get("header_date_pt", 15),
        header_numbers_pt=lay.get("header_numbers_pt", 24),
        numbers_line=_NUMBERS_LINE,
        cell_pad=_CELL_PAD_MM,
        header_sub_pt=lay.get("header_date_sub_pt", 8.5),
        table_h=_table_height_mm(cfg, warnings),
        row_h=_row_height_mm(cfg, rows, warnings),
        warn_pt=_WARN_PT,
        warn_h=max(_warnings_mm(warnings) - _WARN_MARGIN_MM, 0.0),
        foot="flex" if lay.get("show_footer", False) else "none",
    )


def render(sheet: Sheet, cfg: Config, *, warnings: list | None = None) -> str:
    """Return the complete HTML document for the sheet."""
    specs = {s["key"]: s for s in cfg.lotteries}

    rows = []
    for draw in sheet.draws:
        spec = specs.get(draw.key, {})
        rows.append(
            "<tr>"
            '<td class="name"><div class="si">{si}</div><div class="no">{no}</div></td>'
            '<td class="nums">{nums}</td>'
            '<td class="extra">{extra}</td>'
            "</tr>".format(
                si=_esc(draw.name_si),
                no=_esc(draw.draw_no),
                nums=_numbers_cell(draw, cfg, spec),
                extra=_extra_cell(draw, spec, cfg),
            )
        )

    top_block = (
        _date_block(sheet, cfg, where="head") if cfg.lay("show_header_date", True) else ""
    )
    bottom_block = (
        _date_block(sheet, cfg, where="below") if cfg.lay("show_footer_date", True) else ""
    )

    warn_block = ""
    if warnings:
        # Room is left for two.  Any more are in the log, and the last line
        # says so rather than letting the block grow past the page.
        shown = list(warnings[:_WARNINGS_ON_SHEET])
        if len(warnings) > _WARNINGS_ON_SHEET:
            left_out = len(warnings) - (_WARNINGS_ON_SHEET - 1)
            shown = shown[:_WARNINGS_ON_SHEET - 1] + [
                "and {} more - see the run log".format(left_out)
            ]
        shown = [
            w if len(str(w)) <= _WARN_MAX_CHARS else str(w)[:_WARN_MAX_CHARS - 1] + "\u2026"
            for w in shown
        ]
        items = "".join("<div>! {}</div>".format(_esc(w)) for w in shown)
        warn_block = '<div class="warn">{}</div>'.format(items)

    return """<!DOCTYPE html>
<html lang="si">
<head>
<meta charset="utf-8">
<title>Lottery results {day}</title>
<style>{css}</style>
</head>
<body>
{top_block}
<table class="results">
{rows}
</table>
{bottom_block}
<div class="foot">
  <span>{day}</span>
  <span>Generated {gen}</span>
</div>
{warn}
</body>
</html>
""".format(
        css=_css(cfg, rows=len(sheet.draws), warnings=len(warnings or [])),
        day=sheet.draw_date.isoformat(),
        top_block=top_block,
        bottom_block=bottom_block,
        rows="\n".join(rows),
        gen=_esc(sheet.generated_at),
        warn=warn_block,
    )
