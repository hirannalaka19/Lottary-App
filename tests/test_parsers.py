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


def main() -> int:
    tests = [
        test_nlb,
        test_dlb,
        test_config_covers_both_sites,
        test_zodiac_names,
        test_validation_catches_bad_data,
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
