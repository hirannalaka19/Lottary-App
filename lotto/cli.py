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
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import build, config, pdf, render, store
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


def _print_table(sheet: Sheet) -> None:
    print()
    print("  {:<24} {:>6}  {:<34} {}".format("LOTTERY", "DRAW", "NUMBERS", "EXTRA"))
    print("  " + "-" * 78)
    for d in sheet.draws:
        nums = " / ".join(" ".join(t) for t in d.tiers)
        extra = " ".join(x for x in (d.letter, d.super_number, d.zodiac) if x)
        line = "  {:<24} {:>6}  {:<34} {}".format(d.name_si, d.draw_no, nums, extra)
        print(line)
        if d.bonus:
            print("  {:<24} {:>6}  {:<34} ({})".format("", "", " ".join(d.bonus), d.bonus_source))
    print()


def _report(report, force: bool) -> bool:
    """Show the validation result; return True if we may print."""
    for w in report.warnings:
        logging.warning("check: %s", w)
    for e in report.errors:
        logging.error("PROBLEM: %s", e)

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


def cmd_run(args, cfg: config.Config) -> int:
    target = _target_date(args, cfg)
    logging.info("building the sheet for %s (%s)", target.isoformat(), _describe(target))

    attempts = int(cfg.retry.get("attempts", 1)) if args.wait else 1
    wait = int(cfg.retry.get("wait_seconds", 120))

    sheet = None
    report = None
    for attempt in range(1, attempts + 1):
        sheet, report = build.build(
            cfg,
            target,
            double_check=not args.no_double_check,
            read_special=not args.no_ocr,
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

    _print_table(sheet)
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
    _print_table(sheet)
    _report(report, force=True)
    return 0


def cmd_fix(args, cfg: config.Config) -> int:
    target = _target_date(args, cfg)
    keys = {s["key"] for s in cfg.lotteries}
    if args.key not in keys:
        logging.error("unknown lottery %r; choose one of: %s", args.key, ", ".join(sorted(keys)))
        return 2
    store.write_override(target, args.key, args.field, args.value)
    print("Saved. Now run the app again to rebuild the sheet for {}.".format(target.isoformat()))
    return 0


def cmd_reprint(args, cfg: config.Config) -> int:
    target = date.fromisoformat(args.date)
    sheet = store.load_sheet(target)
    if sheet is None:
        logging.error("no archived sheet for %s", target.isoformat())
        return 2
    sheet.sheet_code = cfg.sheet_code
    _print_table(sheet)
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
