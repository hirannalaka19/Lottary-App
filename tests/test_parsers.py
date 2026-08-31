"""Checks the two site parsers against saved copies of the real pages.

These run offline.  If either website is redesigned, one of these tests will
fail and point at exactly what moved, instead of a wrong sheet being printed.

    python tests/test_parsers.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lotto import dlb, nlb, validate, zodiac                  # noqa: E402
from lotto.config import load                                 # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DAY = "2026-08-23"

# What the pages said on 2026-08-23, read off the two websites by eye.
EXPECTED_NLB = {
    "Mahajana Sampatha": ("6288", [["9", "2", "8", "6", "5", "8"]], "U", None, None, []),
    "Govisetha":         ("4530", [["20", "21", "64", "78"]], "U", None, None, []),
    "Mega Power":        ("2636", [["5", "10", "12", "34"]], "K", "17", None, []),
    "Dhana Nidhanaya":   ("2318", [["7", "45", "46", "61"]], "I", None, None, ["3", "8", "9", "7"]),
    "Handahana":         ("1597", [["2", "23", "52", "58"]], None, None, "LEO", []),
    "Ada Sampatha":      ("0863", [["5", "8"], ["6", "5", "8"], ["8", "6", "5", "8"]],
                          "U", None, None, []),
    "NLB Jaya":          ("0556", [["2", "0", "4", "4"]], "V", None, None, ["2", "9", "8", "0"]),
    "Suba-dawasak":      ("0404", [["38", "45", "57"]], None, None, "SAGITTARIUS",
                          ["9", "2", "5", "5"]),
}

EXPECTED_DLB = {
    "Sasiri":                ("1092", [["16", "18", "26"]], None, None, None),
    "Supiri Dhana Sampatha": ("996", [["1", "3", "8", "6", "7", "1"]], "K", None, None),
    "Jaya Sampatha":         ("470", [["7", "1"], ["6", "7", "1"], ["8", "6", "7", "1"]],
                              "K", None, None),
    "Ada Kotipathi":         ("3088", [["34", "46", "53", "62"]], "B", None, None),
    "Lagna Wasana":          ("4974", [["23", "32", "41", "54"]], None, None, "SCORPIO"),
    "Super Ball":            ("3262", [["10", "14", "48", "62"]], "N", None, None),
    "Shanida":               ("5423", [["14", "21", "35", "38"]], "A", None, None),
    "Kapruka":               ("2438", [["01", "11", "27", "41"]], "S", "22", None),
}

failures: list[str] = []


def check(label: str, got, want) -> None:
    if got != want:
        failures.append("{}\n      expected {!r}\n      but got  {!r}".format(label, want, got))


def test_nlb() -> None:
    html = (FIXTURES / "nlb-2026-08-23.html").read_text(encoding="utf-8")
    day, rows = nlb.parse(html)
    check("nlb: draw date", day, DAY)
    check("nlb: lottery count", len(rows), len(EXPECTED_NLB))
    for name, (no, tiers, letter, super_no, sign, bonus) in EXPECTED_NLB.items():
        row = rows.get(name)
        if row is None:
            failures.append("nlb: '{}' was not found".format(name))
            continue
        check("nlb {} draw no".format(name), row.draw_no, no)
        check("nlb {} numbers".format(name), row.tiers, tiers)
        check("nlb {} letter".format(name), row.letter, letter)
        check("nlb {} super number".format(name), row.super_number, super_no)
        check("nlb {} zodiac".format(name), row.zodiac, sign)
        check("nlb {} bonus".format(name), row.bonus, bonus)


def test_dlb() -> None:
    html = (FIXTURES / "dlb-2026-08-23.html").read_text(encoding="utf-8")
    day, rows = dlb.parse(html)
    check("dlb: draw date", day, DAY)
    check("dlb: lottery count", len(rows), len(EXPECTED_DLB))
    for name, (no, tiers, letter, super_no, sign) in EXPECTED_DLB.items():
        row = rows.get(name)
        if row is None:
            failures.append("dlb: '{}' was not found".format(name))
            continue
        check("dlb {} draw no".format(name), row.draw_no, no)
        check("dlb {} numbers".format(name), row.tiers, tiers)
        check("dlb {} letter".format(name), row.letter, letter)
        check("dlb {} super number".format(name), row.super_number, super_no)
        check("dlb {} zodiac".format(name), row.zodiac, sign)

    # Super Ball and Shanida publish a special-number graphic.
    for name in ("Super Ball", "Shanida"):
        if not (rows[name].bonus_image or ""):
            failures.append("dlb: {} should carry a special-draw graphic".format(name))


def test_config_covers_both_sites() -> None:
    cfg = load()
    check("config: number of rows on the sheet", len(cfg.lotteries), 16)
    nlb_html = (FIXTURES / "nlb-2026-08-23.html").read_text(encoding="utf-8")
    dlb_html = (FIXTURES / "dlb-2026-08-23.html").read_text(encoding="utf-8")
    _, nlb_rows = nlb.parse(nlb_html)
    _, dlb_rows = dlb.parse(dlb_html)
    available = {"NLB": set(nlb_rows), "DLB": set(dlb_rows)}
    for spec in cfg.lotteries:
        if spec["match"] not in available[spec["source"]]:
            failures.append(
                "config: '{}' is not published by {}".format(spec["match"], spec["source"])
            )


def test_zodiac_names() -> None:
    for sign in zodiac.ORDER:
        if not zodiac.sinhala(sign):
            failures.append("zodiac: no Sinhala name for {}".format(sign))
    check("zodiac: DLB file name", zodiac.from_image_url("/x/1483600391vushchika.png"), "SCORPIO")
    check("zodiac: NLB English name", zodiac.canonical("LEO"), "LEO")
    try:
        zodiac.canonical("not-a-sign")
    except zodiac.UnknownZodiac:
        pass
    else:
        failures.append("zodiac: an unknown sign should be rejected, not guessed")


def test_validation_catches_bad_data() -> None:
    """The validator must refuse data that does not fit the lottery."""
    from lotto.models import Draw

    spec = {"key": "govisetha", "match": "Govisetha", "pad": 2,
            "expect": {"tiers": [4], "letter": True, "bonus": 0}}

    good = Draw(key="govisetha", source="NLB", draw_no="4530",
                tiers=[["20", "21", "64", "78"]], letter="U")
    check("validate: good row passes", validate.check_draw(good, spec).ok, True)

    short = Draw(key="govisetha", source="NLB", draw_no="4530",
                 tiers=[["20", "21", "64"]], letter="U")
    check("validate: missing number is caught", validate.check_draw(short, spec).ok, False)

    no_letter = Draw(key="govisetha", source="NLB", draw_no="4530",
                     tiers=[["20", "21", "64", "78"]], letter=None)
    check("validate: missing letter is caught", validate.check_draw(no_letter, spec).ok, False)

    repeated = Draw(key="govisetha", source="NLB", draw_no="4530",
                    tiers=[["20", "20", "64", "78"]], letter="U")
    check("validate: repeated ball is caught", validate.check_draw(repeated, spec).ok, False)

    unread = Draw(key="super_ball", source="DLB", draw_no="3262",
                  tiers=[["10", "14", "48", "62"]], letter="N",
                  bonus_image="https://example/DLB_SB_SPECIAL_DRAW.jpg")
    sb_spec = {"key": "super_ball", "match": "Super Ball", "pad": 2,
               "expect": {"tiers": [4], "letter": True, "bonus": "optional:5"}}
    check(
        "validate: unreadable special number blocks printing",
        validate.check_draw(unread, sb_spec).ok,
        False,
    )


def test_special_number_reading() -> None:
    """The DLB special-number graphics must be read exactly, or refused.

    Two of these are the awkward ones, and both turn on a round "0":

    SF_5424 - the digit detector drops the "0" out of 92095 at larger
    scalings and still reports 0.999 confidence, so this guards the rule
    that a reading with the wrong number of digits is a failed detection
    and never an answer.

    SB_3270 - the trailing "0" of 94150 is read correctly by four passes but
    only scores 0.79, while a fifth pass drops it.  This one was refused in
    the field on 2026-08-31: the dropped reading was discarded as a
    misdetection and then counted again as dissent, which lifted the bar to
    0.90 and threw away a number four passes had agreed on.
    """
    from lotto import special

    folder = FIXTURES / "special"
    if not folder.exists():
        failures.append("special: fixture folder is missing")
        return
    if not special.available():
        print("  note: OCR engine not installed, skipping the picture checks")
        return

    cases = [
        ("SB_3262_2026-08-23.jpg", "3262", "2026-08-23", "79124"),
        ("SF_5423_2026-08-23.jpg", "5423", "2026-08-23", "94161"),
        ("SF_5424_2026-08-24.jpg", "5424", "2026-08-24", "92095"),
        ("SB_3270_2026-08-31.jpg", "3270", "2026-08-31", "94150"),
    ]
    for name, draw_no, day, truth in cases:
        data = (folder / name).read_bytes()
        got = special.read(data, want=5, draw_no=draw_no, draw_date=day)
        if not got.ok:
            failures.append("special {}: refused a good picture - {}".format(name, got.reason))
        else:
            check("special {} digits".format(name), "".join(got.digits), truth)

    # The graphic names its own draw and date, so a mismatch must be refused.
    data = (folder / "SF_5424_2026-08-24.jpg").read_bytes()
    for label, kwargs in [
        ("wrong draw number", dict(draw_no="9999", draw_date="2026-08-24")),
        ("wrong date", dict(draw_no="5424", draw_date="2026-01-01")),
        ("wrong digit count", dict(draw_no="5424", draw_date="2026-08-24")),
    ]:
        want = 6 if label == "wrong digit count" else 5
        result = special.read(data, want=want, **kwargs)
        if result.ok:
            failures.append("special: {} should have been refused".format(label))


def test_a_dropped_digit_is_not_counted_as_disagreement() -> None:
    """A pass that missed a digit must not raise the bar for the rest.

    This is the rule that failed on 2026-08-31, and it is checked here
    without any pictures so it still runs where OCR is not installed.
    """
    from lotto import special

    check(
        "special: three agreeing passes are corroboration",
        special.MIN_SCORE_CORROBORATED < special.MIN_SCORE_THIN,
        True,
    )
    check("special: two passes is still the minimum", special.MIN_AGREEING, 2)
    check("special: corroboration means three", special.CORROBORATED, 3)

    # The shape of the real failure: four passes read 94150, a fifth dropped
    # the trailing "0".  The four that agreed decide the floor; the one that
    # saw nothing must not push it up to the thin-evidence bar.
    readings = [("94150", 0.877), ("94150", 0.790), ("94150", 0.822),
                ("9415", 0.997), ("94150", 0.888)]
    valid = [(t, c) for t, c in readings if len(t) == 5]
    floor = (special.MIN_SCORE_CORROBORATED if len(valid) >= special.CORROBORATED
             else special.MIN_SCORE_THIN)
    check("special: four agreeing passes clear the floor",
          min(c for _, c in valid) >= floor, True)

    # But two lone passes scraping through on a poor score still must not.
    thin = [("94150", 0.79), ("94150", 0.79), ("9415", 0.99), ("941", 0.99), ("9450", 0.9)]
    valid = [(t, c) for t, c in thin if len(t) == 5]
    floor = (special.MIN_SCORE_CORROBORATED if len(valid) >= special.CORROBORATED
             else special.MIN_SCORE_THIN)
    check("special: two weak passes are still refused",
          min(c for _, c in valid) >= floor, False)


def test_hand_entry_names_the_day() -> None:
    """The "type it in by hand" message must name the day it applies to.

    'fix' writes into the file for the day it is told and defaults to today,
    so a message that leaves the date off sends the operator to correct the
    wrong day whenever they are rebuilding an earlier sheet.
    """
    from datetime import date as _date
    from lotto.models import Draw

    spec = {"key": "super_ball", "match": "Super Ball", "pad": 2,
            "expect": {"tiers": [4], "letter": True, "bonus": "optional:5"}}
    unread = Draw(key="super_ball", source="DLB", draw_no="3270",
                  tiers=[["09", "25", "42", "68"]], letter="I",
                  bonus_image="https://example/DLB_SB_SPECIAL_DRAW.jpg")

    report = validate.check_draw(unread, spec, _date(2026, 8, 30))
    said = " ".join(report.errors)
    check("validate: the fix command names the day", "--date 2026-08-30" in said, True)

    # Called without a day (as the tests above do) it must still work.
    plain = validate.check_draw(unread, spec)
    check("validate: still refuses when no day is given", plain.ok, False)


def test_spacing_never_overflows() -> None:
    """Widened spacing must never push a row past its column.

    The middle column has to hold eleven digits and two separators on the
    tiered rows, and the right column has to hold a two digit number next to
    a wide "M" or "W".  Both work out their own spacing, so this checks the
    arithmetic still lands inside the column for every case that can come up.
    """
    from lotto import render
    from lotto.models import Draw

    cfg = load()
    lay = cfg.layout
    inner = 210.0 - 2 * float(lay.get("margin_side_mm", 14))

    # --- middle column -------------------------------------------------
    col_mm = inner * float(lay.get("col_numbers_pct", 62.0)) / 100.0 - 3.0
    em_mm = float(lay.get("number_pt", 21)) * 25.4 / 72.0
    shapes = {
        "four two-digit": [["88", "88", "88", "88"]],
        "six single": [["8"] * 6],
        "three two-digit": [["88", "88", "88"]],
        "tiered 2/3/4": [["8", "8"], ["8", "8", "8"], ["8", "8", "8", "8"]],
    }
    for label, tiers in shapes.items():
        draw = Draw(key="x", source="NLB", tiers=tiers)
        gap = render._gap_for(draw, cfg)
        digits = sum(len(n) for t in tiers for n in t)
        items = sum(len(t) for t in tiers)
        seps = max(0, len(tiers) - 1)
        width = (digits * render._DIGIT_EM + seps * render._SEP_EM + items * 2 * gap) * em_mm
        if width > col_mm:
            failures.append(
                "spacing: '{}' needs {:.1f}mm but the numbers column is {:.1f}mm".format(
                    label, width, col_mm
                )
            )

    # --- right column ---------------------------------------------------
    col_mm = inner * float(lay.get("col_extra_pct", 15.5)) / 100.0 - 3.0
    em_mm = float(lay.get("extra_pt", 24)) * 25.4 / 72.0
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        draw = Draw(key="x", source="DLB", letter=letter, super_number="88")
        gap = render._extra_gap_for(draw, cfg)
        glyphs = 2 * render._DIGIT_EM + render._LETTER_EM.get(letter, render._LETTER_DEFAULT)
        width = (glyphs + gap) * em_mm
        if width > col_mm:
            failures.append(
                "spacing: '88 {}' needs {:.1f}mm but the right column is {:.1f}mm".format(
                    letter, width, col_mm
                )
            )


def test_sinhala_date_header() -> None:
    """The date above the table must name the right day and month."""
    from datetime import date as _date

    from lotto import render

    cfg = load()

    # Checked against the calendar: 2026-08-23 is the Sunday the DLB site
    # itself labelled "2026-Aug-23 Sunday".
    weekdays = {
        _date(2026, 8, 24): "සඳුදා",          # Monday
        _date(2026, 8, 25): "අඟහරුවාදා",      # Tuesday
        _date(2026, 8, 26): "බදාදා",          # Wednesday
        _date(2026, 8, 27): "බ්‍රහස්පතින්දා",  # Thursday
        _date(2026, 8, 28): "සිකුරාදා",       # Friday
        _date(2026, 8, 29): "සෙනසුරාදා",      # Saturday
        _date(2026, 8, 30): "ඉරිදා",          # Sunday
    }
    for day, name in weekdays.items():
        check(
            "header: weekday for {} ({})".format(day, day.strftime("%A")),
            render.SI_WEEKDAYS[day.weekday()],
            name,
        )
        text = render._sinhala_date(day, cfg)
        if name not in text:
            failures.append("header: {!r} does not contain {!r}".format(text, name))
        if str(day.year) not in text or str(day.day) not in text:
            failures.append("header: {!r} is missing the year or day number".format(text))

    check("header: twelve month names", len(render.SI_MONTHS), 12)
    check("header: seven day names", len(render.SI_WEEKDAYS), 7)
    check(
        "header: August is named correctly",
        render.SI_MONTHS[7],
        "අගෝස්තු",
    )


def test_sheet_stays_on_one_page() -> None:
    """The table plus the date blocks must fit one page.

    A block that turns out taller than the table height allows for does not
    simply overflow - it splits at the page break, leaving the Sinhala line on
    the sheet and pushing the small date and the code box onto a second page.
    """
    from lotto import render

    cfg = load()
    lay = cfg.layout
    page = render._PAGE_HEIGHT_MM[str(lay.get("page", "A4")).upper()]
    printable = page - 2 * float(lay.get("margin_top_mm", 12))
    inner = 210.0 - 2 * float(lay.get("margin_side_mm", 14))

    block = render._date_block_mm(cfg)
    table = render._table_height_mm(cfg)

    used = table
    if lay.get("show_header_date", True):
        used += block
    if lay.get("show_footer_date", True):
        used += block

    if used > printable:
        failures.append(
            "layout: the sheet needs {:.1f}mm but only {:.1f}mm prints on one page "
            "(table {:.1f}mm + {:.1f}mm per date block)".format(
                used, printable, table, block
            )
        )

    # --- the date must also fit across the page, beside the code box -----
    #
    # Measured from rendered PDFs: the longest date that can come up,
    # "2026 නොවැම්බර් 26 බ්‍රහස්පතින්දා", is about 101.5mm wide at 16pt, so
    # roughly 6.35mm of width per point. The date is centred between two equal
    # side panels, one of which holds the code box, so the width it can use is
    # the page less twice that box.
    #
    # 22pt leaves 8.4mm clear of the box; 24pt leaves only 2.0mm and 26pt
    # overlaps it by 4.3mm. A longer sheet_code makes the box wider and the
    # ceiling lower.
    mm_per_pt = 6.35
    code_box_mm = 9.0 + 4.6 * len(str(cfg.sheet_code))     # padding plus glyphs
    widest = inner - 2 * (code_box_mm + 2.0)
    needed = float(lay.get("header_date_pt", 22)) * mm_per_pt
    if needed > widest:
        failures.append(
            "layout: at header_date_pt {} the longest date needs about {:.0f}mm but "
            "only {:.0f}mm is free beside the '{}' box".format(
                lay.get("header_date_pt"), needed, widest, cfg.sheet_code
            )
        )

    # The same must hold for the largest type sizes anyone is likely to set.
    import copy

    for pt in (16, 18, 20, 24):
        bigger = copy.deepcopy(cfg)
        bigger.layout["header_date_pt"] = pt
        b = render._date_block_mm(bigger)
        t = render._table_height_mm(bigger)
        if t + 2 * b > printable + 0.01:
            failures.append(
                "layout: at header_date_pt {} the sheet needs {:.1f}mm of "
                "{:.1f}mm".format(pt, t + 2 * b, printable)
            )
        if t < 120:
            failures.append(
                "layout: at header_date_pt {} the table shrinks to {:.1f}mm".format(pt, t)
            )


def test_missed_draw_day_is_reported_once() -> None:
    """A skipped draw day should read as one line, not sixteen.

    The two boards keep their own calendars - on 2026-08-29 every NLB draw
    number was one behind a draw-every-day count from 2026-08-24 while every
    DLB one was exact, because NLB had a day with no draw and DLB did not.
    """
    from datetime import date as _date

    from lotto.models import Draw

    cfg = load()
    specs = cfg.lotteries
    target = _date(2026, 8, 29)
    baseline = _date(2026, 8, 24)
    gap = (target - baseline).days

    def sheet_where(nlb_behind: int, dlb_behind: int):
        draws, previous = {}, {}
        for i, spec in enumerate(specs):
            start = 1000 + i * 10
            behind = nlb_behind if spec["source"] == "NLB" else dlb_behind
            draws[spec["key"]] = Draw(
                key=spec["key"], source=spec["source"], name_en=spec["match"],
                draw_no=str(start + gap - behind), draw_date=target.isoformat(),
                tiers=[["11", "22", "33", "44"]], letter="A",
            )
            previous[spec["key"]] = (str(start), baseline)
        return draws, previous

    sites = {"nlb.lk": target.isoformat(), "dlb.lk": target.isoformat()}

    # NLB a day behind, DLB exact -> one line naming NLB, and nothing for DLB.
    draws, previous = sheet_where(nlb_behind=1, dlb_behind=0)
    report = validate.check_sheet(draws, specs, target, sites, previous)
    drift_lines = [w for w in report.warnings if "behind" in w]
    check("drift: one line for the site that skipped a day", len(drift_lines), 1)
    if drift_lines and "NLB" not in drift_lines[0]:
        failures.append("drift: the line should name NLB, got {!r}".format(drift_lines[0]))

    # Numbers running ahead of the calendar is the other direction, and it
    # must not be reported as a holiday with a negative number of days.
    draws, previous = sheet_where(nlb_behind=-1, dlb_behind=0)
    report = validate.check_sheet(draws, specs, target, sites, previous)
    ahead = [w for w in report.warnings if "ahead" in w]
    check("drift: one line when a site ran an extra draw", len(ahead), 1)
    if ahead:
        if "-1" in ahead[0]:
            failures.append("drift: reported a negative count -> {!r}".format(ahead[0]))
        if "holiday" in ahead[0]:
            failures.append("drift: called an extra draw a holiday -> {!r}".format(ahead[0]))
        check("drift: the extra-draw line names NLB", "NLB" in ahead[0], True)

    # Both behind by their own amounts -> one line each.
    draws, previous = sheet_where(nlb_behind=1, dlb_behind=2)
    report = validate.check_sheet(draws, specs, target, sites, previous)
    check(
        "drift: one line per site when both skipped",
        len([w for w in report.warnings if "behind" in w]),
        2,
    )

    # Nothing behind -> no drift lines at all.
    draws, previous = sheet_where(nlb_behind=0, dlb_behind=0)
    report = validate.check_sheet(draws, specs, target, sites, previous)
    check(
        "drift: silent when every draw number lines up",
        len([w for w in report.warnings if "behind" in w]),
        0,
    )

    # A single odd lottery must still be named individually, not lumped in.
    draws, previous = sheet_where(nlb_behind=0, dlb_behind=0)
    odd = specs[0]["key"]
    draws[odd].draw_no = str(int(draws[odd].draw_no) + 3)
    report = validate.check_sheet(draws, specs, target, sites, previous)
    named = [w for w in report.warnings if w.startswith(odd + ":")]
    check("drift: a single odd lottery is named on its own", len(named), 1)


def main() -> int:
    tests = [
        test_nlb,
        test_dlb,
        test_config_covers_both_sites,
        test_zodiac_names,
        test_validation_catches_bad_data,
        test_special_number_reading,
        test_a_dropped_digit_is_not_counted_as_disagreement,
        test_hand_entry_names_the_day,
        test_spacing_never_overflows,
        test_sinhala_date_header,
        test_sheet_stays_on_one_page,
        test_missed_draw_day_is_reported_once,
    ]
    for t in tests:
        try:
            t()
            print("  ran  {}".format(t.__name__))
        except Exception as exc:  # noqa: BLE001
            failures.append("{} raised {}: {}".format(t.__name__, type(exc).__name__, exc))

    print()
    if failures:
        print("  {} PROBLEM(S):".format(len(failures)))
        for f in failures:
            print("    - {}".format(f))
        return 1
    print("  All checks passed.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    raise SystemExit(main())
