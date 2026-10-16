"""Command line entry point.

    python -m lotto                     print today's sheet
    python -m lotto --date 2026-08-22   print a particular day
    python -m lotto --wait              keep retrying until the results are up
    python -m lotto show                show what was scraped, print nothing
    python -m lotto fix super_ball bonus 89512
    python -m lotto reprint 2026-08-22  rebuild a PDF from the saved archive
"""
from __future__ import annotations

import argparse
import logging
import re
import sys
import time
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import build, config, pdf, render, store, validate
from .models import Sheet

from .paths import LOG_DIR, ensure_folders


def _setup_output(verbose: bool) -> None:
    """Make sure Sinhala can be written to the console and the log file."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - older/redirected streams
            pass

    ensure_folders()
    handlers = [logging.StreamHandler(sys.stdout)]
    handlers.append(
        logging.FileHandler(LOG_DIR / "{}.log".format(date.today().isoformat()), encoding="utf-8")
    )
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
        handlers=handlers,
        force=True,
    )
    for noisy in ("urllib3", "PIL", "requests"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _today(cfg: config.Config) -> date:
    """Today in Sri Lanka, regardless of the clock on this machine."""
    try:
        return datetime.now(ZoneInfo(cfg.timezone)).date()
    except Exception:  # noqa: BLE001 - missing tz database
        return date.today()


def _describe(day: date) -> str:
    """'2026-08-24  සඳුදා' - the plain date next to its Sinhala day name."""
    from .render import SI_WEEKDAYS

    return "{}  {}".format(day.isoformat(), SI_WEEKDAYS[day.weekday()])


def _choose_date(cfg: config.Config) -> date:
    """Ask which day's results to build.

    Used when the program is started by double-clicking it, where there is no
    chance to type a date.  If nothing can be read from the keyboard - a
    scheduled run, or output piped somewhere - today is used without asking.
    """
    today = _today(cfg)
    yesterday = today - timedelta(days=1)

    if not sys.stdin or not sys.stdin.isatty():
        return today

    print()
    print("  Which day's results do you want?")
    print()
    print("    1)  Today       {}".format(_describe(today)))
    print("    2)  Yesterday   {}".format(_describe(yesterday)))
    print("    3)  Another day")
    print()

    while True:
        try:
            choice = input("  Choose 1, 2 or 3 [1]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return today

        if choice in ("", "1"):
            return today
        if choice == "2":
            return yesterday
        if choice == "3":
            while True:
                try:
                    typed = input("  Date as YYYY-MM-DD (blank to go back): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    return today
                if not typed:
                    break
                try:
                    return date.fromisoformat(typed)
                except ValueError:
                    print("  '{}' is not a date. Write it like 2026-08-24.".format(typed))
        else:
            print("  Type 1, 2 or 3.")


def _target_date(args, cfg: config.Config) -> date:
    """Work out which day to build, from the options given."""
    if getattr(args, "date", None):
        return date.fromisoformat(args.date)
    if getattr(args, "yesterday", False):
        return _today(cfg) - timedelta(days=1)
    if getattr(args, "today", False):
        return _today(cfg)
    if getattr(args, "ask", False):
        return _choose_date(cfg)
    return _today(cfg)


def _print_table(sheet: Sheet, cfg: config.Config) -> None:
    specs = {s["key"]: s for s in cfg.lotteries}
    print()
    print("  {:<24} {:>6}  {:<34} {}".format("LOTTERY", "DRAW", "NUMBERS", "EXTRA"))
    print("  " + "-" * 78)
    for d in sheet.draws:
        nums = " / ".join(" ".join(t) for t in d.tiers)
        extra = " ".join(x for x in (d.letter, d.super_number, d.zodiac) if x)
        line = "  {:<24} {:>6}  {:<34} {}".format(d.name_si, d.draw_no, nums, extra)
        print(line)
        if d.bonus:
            groups = d.bonus_parts
            if sum(groups) != len(d.bonus):
                rule = (specs.get(d.key, {}).get("expect") or {}).get("bonus", 0)
                groups, _ = validate._expected_bonus(rule)
            parts = validate.bonus_groups(d.bonus, groups)
            labels = render.bonus_labels(specs.get(d.key, {}), parts)
            shown = "   ".join(
                ("{} - ".format(label) if label else "") + " ".join(part)
                for part, label in zip(parts, labels)
            )
            print("  {:<24} {:>6}  {:<34} ({})".format("", "", shown, d.bonus_source))
    print()


def _list_problems(report) -> None:
    for w in report.warnings:
        logging.warning("check: %s", w)
    for e in report.errors:
        logging.error("PROBLEM: %s", e)


def _report(report, force: bool) -> bool:
    """Show the validation result; return True if we may print."""
    _list_problems(report)

    if report.ok:
        logging.info("all checks passed")
        return True
    if force:
        logging.warning(
            "printing anyway because --force was given - CHECK THE SHEET BY HAND"
        )
        return True
    logging.error(
        "%d problem(s) found, so nothing was printed. Fix them, or re-run with "
        "--force if you have checked the values yourself.",
        len(report.errors),
    )
    return False


def _write_outputs(sheet: Sheet, cfg: config.Config, warnings, make_pdf: bool) -> Path | None:
    out_dir = cfg.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = "lottery-results-{}".format(sheet.draw_date.isoformat())

    html_path = out_dir / (stem + ".html")
    html_path.write_text(render.render(sheet, cfg, warnings=warnings), encoding="utf-8")
    logging.info("wrote %s", html_path)

    if not make_pdf:
        return None
    pdf_path = pdf.html_to_pdf(html_path, out_dir / (stem + ".pdf"))
    return pdf_path


def _can_ask(args) -> bool:
    """May we stop and ask the person at the keyboard?

    Only when the program was double-clicked (which passes --ask) AND a
    keyboard is really there.  isatty() on its own is not enough: Task
    Scheduler gives the program it starts a console, so stdin looks like a
    terminal there and input() would sit waiting for a person who never
    comes, until the task is killed.  Scheduled runs never pass --ask, and
    that is what keeps them quiet.
    """
    return bool(getattr(args, "ask", False)) and bool(sys.stdin) and sys.stdin.isatty()


def _unread_specials(sheet: Sheet) -> tuple[list, list]:
    """Split the draws whose special-number graphic could not be read into
    those worth asking about and those that must not be typed from.

    The second kind is a graphic the reader could read but which names a
    different draw or day - the site has linked the wrong picture.  Opening
    it and inviting the operator to copy its digits would print the wrong
    draw's number, so it is left blocked and explained instead.
    """
    unread = [d for d in sheet.draws if d.bonus_image and not d.bonus]
    askable = [d for d in unread if not d.bonus_mismatch]
    wrong_picture = [d for d in unread if d.bonus_mismatch]
    return askable, wrong_picture


def _plain_digits(text: str) -> bool:
    """Only 0-9.  str.isdigit() also accepts other scripts' digits and the
    full-width ones, and those would be printed as typed."""
    return bool(text) and all(c in "0123456789" for c in text)


def _ask_special(draw, wants: int | Sequence[int], target: date) -> str | None:
    """Ask for one draw's special number, or numbers.  Returns the digits,
    first number then the next, or None to leave it.

    *wants* is the digit count of each number on the picture - [5], or
    [6, 5] for Waasi.  The operator is not told what the reader thought it
    saw, or how sure it was.  Every failure so far has been a round "0" the
    reader was unsure of, and a person primed with a guess tends to see the
    guess.  They must read the picture.
    """
    import os

    from .paths import special_graphic

    wants = [wants] if isinstance(wants, int) else list(wants)
    if not wants:
        return None            # nothing is expected of this picture, so nothing is asked
    if len(wants) == 1:
        what = "the {} large digits".format(wants[0])
    else:
        what = "the {} numbers, top to bottom - {}".format(
            len(wants), ", then ".join("{} digits".format(n) for n in wants)
        )

    picture = special_graphic(target, draw.key)
    print()
    print("  {} draw {} for {} publishes its special number{} only as a".format(
        draw.name_en or draw.key, draw.draw_no, _describe(target),
        "s" if len(wants) > 1 else ""))
    print("  picture, and the program could not read it with certainty.")
    print()
    if picture.exists():
        try:
            os.startfile(str(picture))  # noqa: S606 - the operator must see it
            print("  The picture is opening in a window now. Read {} from it.".format(what))
        except OSError:
            print("  Open this picture and read {} from it:".format(what))
        print("    {}".format(picture))
    else:
        print("  Open the picture on dlb.lk and read {} from it:".format(what))
        print("    {}".format(draw.bonus_image))
    print()
    print("  Leave any answer blank and press Enter to skip. The sheet will then not be printed.")
    print()

    # When the reader could not read the picture's own draw number and date,
    # the person is asked for the draw number first: the site has been known
    # to link the previous day's picture, and that must not be typed from.
    # When the reader DID read them and they match, asking again only gets
    # in the way - on 2026-10-16 the special number was typed there by
    # mistake and the sheet was not printed.
    if not getattr(draw, "bonus_checked", False):
        try:
            printed = input("  First, the DRAW number on the picture (the small box under the "
                            "date, not the big digits): ").replace(" ", "").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if not printed:
            return None
        if not _plain_digits(printed) or printed.lstrip("0") != str(draw.draw_no).lstrip("0"):
            print("  That is not draw {}. If you typed the big digits there, run this "
                  "again and type the draw number first.".format(draw.draw_no))
            return None
    else:
        print("  The picture's date and draw number ({}) were checked and are right.".format(
            draw.draw_no))
        print()

    ordinal = ("first", "second", "third", "fourth")
    typed = []
    for i, want in enumerate(wants):
        which = "" if len(wants) == 1 else " of the {} number".format(
            ordinal[i] if i < len(ordinal) else "next")
        while True:
            try:
                first = input("  Now the {} digits{}: ".format(want, which)).replace(" ", "").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return None
            if not first:
                return None
            if not (_plain_digits(first) and len(first) == want):
                print("  '{}' is not {} digits. Look at the picture again.".format(first, want))
                continue
            # Typed twice, blind, because a slip here prints a wrong number -
            # the one thing the reader exists to prevent.  A yes/no question
            # gets answered without looking; typing it again means reading it
            # again.
            try:
                again = input("  Type them once more, to be sure: ").replace(" ", "").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return None
            if again == first:
                typed.append(first)
                break
            print("  Those two are not the same, so neither is trusted. Start again from the picture.")
    # Two numbers are joined with "+" so the split is kept with the value.
    return "+".join(typed)


def _repair_specials(cfg, target, site_dates, draws, scraped, sheet, report):
    """Offer to type in any special number that could not be read, then
    check the sheet again from the scrape already in hand."""
    askable, wrong_picture = _unread_specials(sheet)
    for draw in wrong_picture:
        print()
        print("  {} draw {}: the picture dlb.lk has linked is not this draw's ({}).".format(
            draw.name_en or draw.key, draw.draw_no, draw.bonus_reason))
        print("  Nothing can be typed in from it. Try again later, once the site has "
              "put the right picture up.")
    if not askable:
        return sheet, report, False

    specs = {s["key"]: s for s in cfg.lotteries}
    entered = 0
    for draw in askable:
        wants, _ = validate._expected_bonus(specs[draw.key].get("expect", {}).get("bonus", 0))
        digits = _ask_special(draw, wants, target)
        if not digits:
            print("  Left blank - {} stays unread.".format(draw.name_en or draw.key))
            continue
        # Saved against the sheet's day, not today's, so a rebuild finds it.
        store.write_override(target, draw.key, "bonus", digits)
        print("  Saved for {}. The sheet will record it as typed in by hand.".format(
            target.isoformat()))
        entered += 1

    if not entered:
        return sheet, report, False
    # Everything that could be read was read on the first pass, so the
    # graphics are not fetched or read again here - a lottery the operator
    # skipped simply keeps its error.
    sheet, report = build.assemble(cfg, target, site_dates, draws, scraped, read_special=False)
    return sheet, report, True


def cmd_run(args, cfg: config.Config) -> int:
    target = _target_date(args, cfg)
    logging.info("building the sheet for %s (%s)", target.isoformat(), _describe(target))

    attempts = int(cfg.retry.get("attempts", 1)) if args.wait else 1
    wait = int(cfg.retry.get("wait_seconds", 120))

    sheet = report = None
    site_dates = draws = scraped = None
    not_published = False
    for attempt in range(1, attempts + 1):
        site_dates, draws, scraped = build.scrape(
            cfg, target, double_check=not args.no_double_check
        )
        sheet, report = build.assemble(
            cfg, target, site_dates, draws, scraped, read_special=not args.no_ocr
        )
        not_published = any(
            "not published yet" in e or "has not updated yet" in e for e in report.errors
        )
        if not not_published or attempt == attempts:
            break
        logging.info(
            "results for %s are not up yet (attempt %d/%d); waiting %ds",
            target.isoformat(),
            attempt,
            attempts,
            wait,
        )
        time.sleep(wait)

    _print_table(sheet, cfg)

    # The results are up but a special number could not be read: ask the
    # person who double-clicked, rather than send them off to type a command.
    # Never while the results are still not published - there is nothing to
    # read yet - and never on a scheduled run, where nobody is there.  What
    # went wrong is shown first, so the reason the picture was refused is in
    # front of them before they are asked for anything.
    if not report.ok and not not_published and _can_ask(args):
        _list_problems(report)
        sheet, report, entered = _repair_specials(
            cfg, target, site_dates, draws, scraped, sheet, report
        )
        if entered:
            _print_table(sheet, cfg)

    if not _report(report, args.force):
        return 2

    store.save_sheet(sheet)
    out = _write_outputs(sheet, cfg, report.warnings, make_pdf=not args.no_pdf)
    if out:
        print()
        print("  PDF ready:  {}".format(out))
        print()
        if args.open:
            import os

            os.startfile(str(out))  # noqa: S606 - user asked for it
    return 0


def cmd_show(args, cfg: config.Config) -> int:
    target = _target_date(args, cfg)
    sheet, report = build.build(
        cfg, target, double_check=False, read_special=not args.no_ocr
    )
    _print_table(sheet, cfg)
    _report(report, force=True)
    return 0


def _check_typed_bonus(spec: dict, value: str) -> str | None:
    """The value for a "fix ... bonus" command, in the form it is stored, or
    None with the reason logged.

    A lottery with two special numbers takes them with a "+" between,
    first number first - 615749+94299 - and each has to be the right length.
    Typed as one run of digits the order cannot be checked, and 94299615749
    would print the wrong two numbers, so that form is refused.
    """
    groups, _ = validate._expected_bonus((spec.get("expect") or {}).get("bonus", 0))
    if not groups:
        logging.error("%s has no special number to type in", spec["key"])
        return None
    parts = [p for p in re.split(r"[^0-9]+", str(value)) if p]
    if [len(p) for p in parts] != groups:
        example = "+".join("1" * n for n in groups)
        if len(groups) == 1:
            logging.error("%s takes %d digits, e.g. %s - not %r",
                          spec["key"], groups[0], example, value)
        else:
            logging.error("%s takes %s digits with a + between, first number first, "
                          "e.g. %s - not %r", spec["key"], validate.describe_bonus(groups),
                          example, value)
        return None
    return "+".join(parts)


def cmd_fix(args, cfg: config.Config) -> int:
    target = _target_date(args, cfg)
    specs = {s["key"]: s for s in cfg.lotteries}
    if args.key not in specs:
        logging.error("unknown lottery %r; choose one of: %s", args.key, ", ".join(sorted(specs)))
        return 2
    value = args.value
    if args.field == "bonus":
        value = _check_typed_bonus(specs[args.key], value)
        if value is None:
            return 2
    store.write_override(target, args.key, args.field, value)
    print("Saved. Now run the app again to rebuild the sheet for {}.".format(target.isoformat()))
    return 0


def cmd_reprint(args, cfg: config.Config) -> int:
    target = date.fromisoformat(args.date)
    sheet = store.load_sheet(target)
    if sheet is None:
        logging.error("no archived sheet for %s", target.isoformat())
        return 2
    sheet.sheet_code = cfg.sheet_code
    _print_table(sheet, cfg)
    out = _write_outputs(sheet, cfg, [], make_pdf=not args.no_pdf)
    if out:
        print("  PDF ready:  {}".format(out))
    return 0


def main(argv=None) -> int:
    # Shared options, accepted either before or after the sub-command so that
    # "lotto show --no-ocr" and "lotto --no-ocr show" both work.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="path to config.yaml")
    common.add_argument(
        "--date", help="draw date to build, YYYY-MM-DD (default: today in Sri Lanka)"
    )
    common.add_argument("--today", action="store_true", help="build today's draw")
    common.add_argument(
        "--yesterday", action="store_true", help="build yesterday's draw"
    )
    common.add_argument(
        "--ask",
        action="store_true",
        help="ask which day to build (used when the program is double-clicked)",
    )
    common.add_argument("--wait", action="store_true", help="keep retrying until the results are up")
    common.add_argument("--force", action="store_true", help="print even if a check failed")
    common.add_argument("--open", action="store_true", help="open the PDF when it is ready")
    common.add_argument("--no-pdf", action="store_true", help="write the HTML only")
    common.add_argument(
        "--no-ocr", action="store_true", help="skip reading the special-number graphics"
    )
    common.add_argument(
        "--no-double-check",
        action="store_true",
        help="read each website once instead of twice",
    )
    common.add_argument("-v", "--verbose", action="store_true")

    p = argparse.ArgumentParser(
        prog="lotto",
        parents=[common],
        description="Build the daily Sri Lanka lottery results sheet from nlb.lk and dlb.lk.",
    )

    sub = p.add_subparsers(dest="command")
    sub.add_parser("run", parents=[common], help="build and print today's sheet (default)")
    sub.add_parser("show", parents=[common], help="show what was scraped without printing")

    f = sub.add_parser("fix", parents=[common], help="type in a value by hand, then rebuild")
    f.add_argument("key", help="lottery key, e.g. super_ball")
    f.add_argument("field", help="letter, super_number, zodiac, draw_no, bonus or tiers")
    f.add_argument("value", help="the correct value, e.g. 89512")

    r = sub.add_parser("reprint", parents=[common], help="rebuild a PDF from the saved archive")
    r.add_argument("reprint_date", help="YYYY-MM-DD")

    args = p.parse_args(argv)
    _setup_output(args.verbose)

    try:
        cfg = config.load(args.config)
    except Exception as exc:  # noqa: BLE001
        logging.error("configuration problem: %s", exc)
        return 2

    try:
        if args.command == "fix":
            return cmd_fix(args, cfg)
        if args.command == "show":
            return cmd_show(args, cfg)
        if args.command == "reprint":
            args.date = args.reprint_date
            return cmd_reprint(args, cfg)
        return cmd_run(args, cfg)
    except KeyboardInterrupt:
        logging.warning("stopped")
        return 130
    except Exception as exc:  # noqa: BLE001
        logging.error("%s: %s", type(exc).__name__, exc)
        if args.verbose:
            raise
        logging.error("run again with -v to see the full details")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
