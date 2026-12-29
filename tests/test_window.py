"""Checks for the window (FoX Lottary) and the steps it shares with the
console program.  They run offline and never show a window.

    python tests/test_window.py
"""
from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lotto import build, nlb, session, theme, validate            # noqa: E402
from lotto.config import load                                     # noqa: E402
from lotto.models import Draw, Sheet                              # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"

failures: list[str] = []


def check(label: str, got, want) -> None:
    if got != want:
        failures.append("{}\n      expected {!r}\n      but got  {!r}".format(label, want, got))


def test_typed_number_rules() -> None:
    """The window applies the console's rules to a typed special number."""
    unchecked = Draw(key="super_ball", source="DLB", draw_no="3362")
    good, why = session.check_typed(unchecked, [5], "3362", ["11817"], ["11817"])
    check("typed: a matching pair with the right draw number is taken", (good, why), ("11817", ""))
    check("typed: spaces are ignored",
          session.check_typed(unchecked, [5], " 3362 ", ["1 1 8 1 7"], ["11817"])[0], "11817")
    check("typed: the draw number is required when the reader did not check it",
          session.check_typed(unchecked, [5], "", ["11817"], ["11817"])[0], None)
    check("typed: the big digits in the draw-number box are refused",
          session.check_typed(unchecked, [5], "11817", ["11817"], ["11817"])[0], None)
    check("typed: the two entries must agree",
          session.check_typed(unchecked, [5], "3362", ["11817"], ["11871"])[0], None)
    check("typed: the wrong length is refused",
          session.check_typed(unchecked, [5], "3362", ["1181"], ["1181"])[0], None)
    check("typed: a full-width digit is not a digit",
          session.check_typed(unchecked, [5], "3362", ["1181\uff17"], ["1181\uff17"])[0], None)
    check("typed: a blank is refused",
          session.check_typed(unchecked, [5], "3362", [""], [""])[0], None)

    checked = Draw(key="waasi", source="DLB", draw_no="1", bonus_checked=True)
    check("typed: a picture already checked is not asked for its draw number",
          session.check_typed(checked, [6, 5], "", ["615749", "94299"], ["615749", "94299"])[0],
          "615749+94299")
    check("typed: two numbers the wrong way round are refused",
          session.check_typed(checked, [6, 5], "", ["94299", "615749"], ["94299", "615749"])[0],
          None)
    check("typed: a missing second number is refused",
          session.check_typed(checked, [6, 5], "", ["615749"], ["615749"])[0], None)


def test_rows_match_the_sheet() -> None:
    """What the window lists is what the sheet prints, in the same order."""
    cfg = load()
    _, rows = nlb.parse((FIXTURES / "nlb-2026-12-04.html").read_text(encoding="utf-8"))
    # Lagna-Waasi had not begun yet on that page; its row comes from its first day.
    _, later = nlb.parse((FIXTURES / "nlb-2026-12-29.html").read_text(encoding="utf-8"))
    rows["Lagna-Waasi"] = later["Lagna-Waasi"]
    nlb_specs = [s for s in cfg.lotteries if s["source"] == "NLB"]
    draws = build._match({"NLB": rows}, nlb_specs)
    for spec in nlb_specs:
        groups, _ = validate._expected_bonus(spec["expect"].get("bonus", 0))
        build._keep_groups(draws[spec["key"]], groups)
        build._pad(draws[spec["key"]], int(spec.get("pad", 1)))
    draws["kapruka"] = Draw(key="kapruka", source="DLB", name_si="x", draw_no="2541",
                            tiers=[["13", "34", "60", "69"]], letter="K", super_number="32")
    sheet = Sheet(date(2026, 12, 4), "SK",
                  [draws[s["key"]] for s in cfg.lotteries if s["key"] in draws])
    shown = {row.key: row for row in session.table_rows(sheet, cfg)}

    check("rows: in the sheet's order", [r for r in shown][:3],
          ["mahajana_sampatha", "govisetha", "mega_power"])
    first = shown["mahajana_sampatha"]
    check("rows: main numbers", first.tiers, (("4", "2", "3", "3", "2", "9"),))
    check("rows: the four small numbers, the 18 whole", [items for _, items in first.small],
          [("18", "9", "1", "8", "4", "6"), tuple("211891"), tuple("478861"), tuple("29696")])
    check("rows: where the small numbers came from", first.small_from, "html")
    check("rows: a letter", first.extras, (("letter", "P"),))
    check("rows: Mega Power is letter then number",
          shown["mega_power"].extras, (("letter", "T"), ("super", "26")))
    check("rows: Kapruka is number then letter",
          shown["kapruka"].extras, (("super", "32"), ("letter", "K")))
    check("rows: a zodiac sign is named in Sinhala",
          shown["handahana"].extras, (("zodiac", "මීන"),))
    check("rows: Lagna-Waasi is the sign, then its separate number",
          (shown["lagna_waasi"].tiers, shown["lagna_waasi"].extras),
          ((("20", "39"),), (("zodiac", "වෘෂභ"), ("super", "24"))))
    check("rows: Lagna-Waasi's small numbers carry their names",
          (shown["lagna_waasi"].small_named, [n for n, _ in shown["lagna_waasi"].small][:2]),
          (True, ["BYD Motor Car Lucky Number", "iPhone Lucky Number"]))
    check("rows: the others do not", first.small_named, False)
    check("rows: without names they take two lines beside the sign and number",
          [len(line) for line in session.small_lines(shown["lagna_waasi"])], [2, 2])
    check("rows: ... and none is lost",
          sum(session.small_lines(shown["lagna_waasi"]), ()), shown["lagna_waasi"].small)
    check("rows: other small numbers stay on one line",
          [len(line) for line in session.small_lines(first)], [4])
    check("rows: numbers are padded as printed", shown["dhana_nidhanaya"].tiers[0][0], "01")
    check("rows: no small numbers, none shown", shown["govisetha"].small, ())


def test_waiting_for_the_sites() -> None:
    """The retry loop both front ends use: it waits only while the day is
    not published, gives up after its tries, and can be stopped."""
    cfg = load()
    day = date(2026, 12, 4)
    calls = {"scrape": 0, "sleep": []}
    # The checker's own words for a site still showing another day.
    stale = validate.check_sheet({}, [], day, {"nlb.lk": "2026-12-03"}, {}).errors[0]
    check("wait: a site showing another day counts as not published",
          session.is_not_published(validate.Report(errors=[stale])), True)
    check("wait: a draw number that has not moved counts too",
          session.is_not_published(validate.Report(errors=[
              "govisetha: draw number 4633 is the same as on 2026-12-03 - the website has "
              "not updated yet."])), True)
    check("wait: any other problem does not",
          session.is_not_published(validate.Report(errors=["kapruka: no letter"])), False)

    def fake_scrape(_cfg, _target, double_check=True):
        calls["scrape"] += 1
        return {}, {}, validate.Report()

    def fake_assemble(_cfg, target, _dates, _draws, _scraped, read_special=True):
        report = validate.Report()
        if calls["scrape"] < calls.get("ready_on", 99):
            report.error(stale)
        return Sheet(target, "SK", []), report

    real = build.scrape, build.assemble
    build.scrape, build.assemble = fake_scrape, fake_assemble
    try:
        calls["ready_on"] = 3
        got = session.fetch_until_published(cfg, day, attempts=5, wait=7,
                                            sleep=calls["sleep"].append)
        check("wait: stops as soon as the day is up", (calls["scrape"], calls["sleep"]),
              (3, [7, 7]))
        check("wait: and reports it published", (got.not_published, got.report.ok), (False, True))

        calls.update(scrape=0, sleep=[], ready_on=99)
        got = session.fetch_until_published(cfg, day, attempts=2, wait=7,
                                            sleep=calls["sleep"].append)
        check("wait: gives up after its tries", (calls["scrape"], len(calls["sleep"])), (2, 1))
        check("wait: and says it is not published", got.not_published, True)

        calls.update(scrape=0, sleep=[])
        got = session.fetch_until_published(cfg, day, sleep=calls["sleep"].append)
        check("wait: one try by default, no waiting", (calls["scrape"], calls["sleep"]), (1, []))

        def stop(_seconds):
            raise session.Cancelled()

        calls.update(scrape=0)
        try:
            session.fetch_until_published(cfg, day, attempts=5, sleep=stop)
            failures.append("wait: pressing Stop should end the wait")
        except session.Cancelled:
            check("wait: Stop ends it after the try in hand", calls["scrape"], 1)

        try:
            session.publish(cfg, got)
            failures.append("publish: a sheet with problems must not be printed")
        except ValueError:
            pass
    finally:
        build.scrape, build.assemble = real


def test_window_wording() -> None:
    """Log lines become progress the operator can read; the rest stay in the log."""
    from lotto import gui

    info = logging.INFO
    check("progress: second read",
          gui.progress_text(info, "second read for verification"),
          "Reading both websites a second time, to be sure…")
    check("progress: a special number",
          gui.progress_text(info, "reading special number for super_ball from https://x/y.jpg"),
          "Reading the special number picture for Super Ball…")
    check("progress: waiting",
          gui.progress_text(info, "results for 2026-12-04 are not up yet (attempt 3/60); waiting 120s"),
          "Not published yet. Waiting, then trying again (try 3 of 60).")
    check("progress: the PDF", gui.progress_text(info, "printing with msedge.exe"), "Making the PDF…")
    check("progress: a site that did not answer",
          gui.progress_text(logging.WARNING, "fetch https://www.nlb.lk/ failed (attempt 1/4): x"),
          "A website did not answer. Trying again…")
    check("progress: everything else stays in the log",
          gui.progress_text(info, "archived C:\\x\\2026-12-04.json"), None)

    problem = ("super_ball (Super Ball): this draw published a special-number graphic but the "
               "digits could not be read. Enter them by hand with:  LotteryResultsSheet.exe fix "
               "super_ball bonus <digits> --date 2026-12-04")
    shown = gui.for_window(problem)
    check("wording: no command line in the window", ".exe" in shown or "--date" in shown, False)
    check("wording: says what to press instead", shown.endswith("again to type them in."), True)
    check("wording: other problems are left alone",
          gui.for_window("kapruka: draw number went backwards"), "kapruka: draw number went backwards")


def test_logo_and_colours_match() -> None:
    """The logo exists in every size Windows asks for, in the window's colours."""
    from PIL import Image

    sys.path.insert(0, str(ROOT / "tools"))
    import make_logo

    check("logo: its orange is the window's accent", make_logo.ORANGE, theme.ACCENT[0])
    check("logo: its ink is the window's text", make_logo.INK, theme.TEXT[0])
    png, ico = ROOT / "assets" / "logo" / "fox.png", ROOT / "assets" / "logo" / "fox.ico"
    if not (png.exists() and ico.exists()):
        failures.append("logo: assets/logo/fox.png and fox.ico must exist - run tools/make_logo.py")
        return
    with Image.open(png) as picture:
        check("logo: the picture is square, 512px", picture.size, (512, 512))
        check("logo: the corners are see-through", picture.convert("RGBA").getpixel((0, 0))[3], 0)
    with Image.open(ico) as icon:
        sizes = set(icon.info.get("sizes", ()))
    for size in (16, 32, 48, 256):
        if (size, size) not in sizes:
            failures.append("logo: fox.ico has no {}px picture".format(size))
    check("name: as the owner wrote it", theme.APP_NAME, "FoX Lottary")


def test_one_file_launcher_agrees_with_the_program() -> None:
    """The single FoX Lottary.exe unpacks the program and starts it.  It is a
    separate small program (tools/launcher/Launcher.cs), so the names it
    relies on are held to the ones the build and the window use."""
    import re

    sys.path.insert(0, str(ROOT / "tools"))
    import make_portable

    source = (ROOT / "tools" / "launcher" / "Launcher.cs").read_text(encoding="utf-8")
    kept = re.search(r"KeptOnThePc = \{([^}]*)\}", source)
    check("launcher: keeps the same folders the build leaves out",
          set(re.findall(r'"([^"]+)"', kept.group(1))) if kept else None,
          make_portable.KEPT_ON_THE_PC)
    check("launcher: carries the window's name",
          'AppName = "{}"'.format(theme.APP_NAME) in source, True)
    check("launcher: starts the windowed program the build makes",
          'WindowProgram = "{}.exe"'.format(theme.APP_NAME) in source, True)
    spec = (ROOT / "LotteryResultsSheet.spec").read_text(encoding="utf-8")
    check("build: makes a program of that name", 'name="{}"'.format(theme.APP_NAME) in spec, True)


def test_window_builds_without_showing() -> None:
    """The whole window is built, filled and taken down, hidden throughout."""
    try:
        import customtkinter as ctk
        from lotto import gui
    except ImportError as exc:
        print("  note: window toolkit not installed, skipping ({})".format(exc))
        return
    cfg = load()
    try:
        app = gui.App(cfg)
    except Exception as exc:  # noqa: BLE001 - no screen on this machine
        print("  note: no screen to build a window on, skipping ({})".format(exc))
        return
    try:
        app.withdraw()
        app.update()
        app._show_day(date(2026, 12, 4))
        draws = [
            Draw(key="mega_power", source="NLB", name_si="මෙගා පවර්", draw_no="2739",
                 tiers=[["21", "31", "70", "75"]], letter="T", super_number="26"),
            Draw(key="super_ball", source="DLB", name_si="සුපර් බෝල්", draw_no="3365",
                 tiers=[["43", "46", "47", "50"]], letter="V", bonus=list("11817"),
                 bonus_source="manual"),
        ]
        sheet = Sheet(date(2026, 12, 4), "SK", draws)
        report = validate.Report(errors=["kapruka: draw number went backwards"],
                                 warnings=["a warning"])
        fetched = session.Fetched(date(2026, 12, 4), sheet, report, {}, {}, report, False)
        app._finished(fetched, None, "")
        app.update()
        check("window: both rows listed", app._has_rows, True)
        check("window: the problem is on show", len(app._message_labels), 3)
        check("window: nothing to open when nothing was printed", app._pdf, None)
        check("window: says so", app._chip.cget("text"), "1 problem  ·  nothing printed")
        # A result the window cannot show must not stop it looking for the next.
        app._events.put(("done", None, None, ""))
        app._events.put(("stopped",))
        app._drain()
        check("window: a bad message does not stop the ones after it",
              app._chip.cget("text"), "Stopped")
        for mode in ("dark", "light"):
            ctk.set_appearance_mode(mode)
            app.update()
    finally:
        app.destroy()


def main() -> int:
    tests = [
        test_typed_number_rules,
        test_rows_match_the_sheet,
        test_waiting_for_the_sites,
        test_window_wording,
        test_logo_and_colours_match,
        test_one_file_launcher_agrees_with_the_program,
        test_window_builds_without_showing,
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
