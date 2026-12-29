"""Seed the archive with the results of 2026-08-22.

Those figures are taken from the printed sheet supplied as the layout
reference, so they are the official results for that day.  Seeding them does
two things:

  1. it gives the daily "draw number must move on by one" check a starting
     point, so the very next run is already protected;
  2. it lets the sheet for that day be re-printed with
     "python -m lotto reprint 2026-08-22" and held next to the original,
     which is how the layout was verified.

Run once:  python tools/seed_reference_day.py
"""
from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lotto import config, store                              # noqa: E402
from lotto.models import Draw, Sheet                         # noqa: E402

DAY = date(2026, 8, 22)

# On the sheet that day, but no longer drawn, so no longer in config.yaml.
RETIRED = {"nlb_jaya": {"source": "NLB", "match": "NLB Jaya", "name_si": "ජය"}}

# key, draw no, number rows, letter, super number, zodiac, bonus digits
DATA = [
    ("mahajana_sampatha",     "6287", [["5", "0", "3", "9", "2", "1"]],       "U", None, None,      ""),
    ("govisetha",             "4529", [["01", "20", "42", "60"]],             "S", None, None,      ""),
    ("mega_power",            "2635", [["25", "37", "44", "52"]],             "A", "17", None,      ""),
    ("dhana_nidhanaya",       "2317", [["21", "31", "54", "77"]],             "W", None, None,      ""),
    ("handahana",             "1596", [["27", "32", "33", "48"]],             None, None, "PISCES", ""),
    ("nlb_jaya",               "555", [["2", "6", "9", "3"]],                 "G", None, None,      ""),
    ("ada_sampatha",           "862", [["2", "1"], ["9", "2", "1"],
                                       ["3", "9", "2", "1"]],                 "U", None, None,      ""),
    ("suba_dawasak",           "403", [["38", "52", "59"]],                   None, None, "PISCES", "9718"),
    ("shanida",               "5422", [["03", "16", "71", "79"]],             "M", None, None,      "56392"),
    ("lagna_wasana",          "4973", [["15", "39", "41", "47"]],             None, None, "TAURUS", ""),
    ("supiri_dhana_sampatha",  "995", [["3", "5", "8", "7", "6", "2"]],       "O", None, None,      ""),
    ("super_ball",            "3261", [["11", "23", "53", "79"]],             "M", None, None,      "89512"),
    ("kapruka",               "2437", [["38", "69", "72", "75"]],             "T", "20", None,      ""),
    ("ada_kotipathi",         "3087", [["05", "12", "13", "64"]],             "O", None, None,      ""),
    ("sasiri",                "1091", [["16", "21", "22"]],                   None, None, None,     ""),
    ("jaya_sampatha",          "469", [["6", "2"], ["7", "6", "2"],
                                       ["8", "7", "6", "2"]],                 "O", None, None,      ""),
]


def main() -> int:
    cfg = config.load()
    specs = {**RETIRED, **{s["key"]: s for s in cfg.lotteries}}

    draws = []
    for key, no, tiers, letter, super_no, sign, bonus in DATA:
        spec = specs[key]
        draws.append(
            Draw(
                key=key,
                source=spec["source"],
                name_en=spec["match"],
                name_si=spec["name_si"],
                draw_no=no,
                draw_date=DAY.isoformat(),
                tiers=tiers,
                letter=letter,
                super_number=super_no,
                zodiac=sign,
                bonus_label="Special" if bonus else None,
                bonus=list(bonus),
                bonus_source="reference sheet" if bonus else None,
                notes=["taken from the printed reference sheet"],
            )
        )

    sheet = Sheet(
        draw_date=DAY,
        sheet_code=cfg.sheet_code,
        draws=draws,
        generated_at=datetime.now().isoformat(timespec="seconds"),
    )
    path = store.save_sheet(sheet)
    print("Seeded {} with {} draws.".format(path, len(draws)))
    print("Re-print it with:  python -m lotto reprint 2026-08-22")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
