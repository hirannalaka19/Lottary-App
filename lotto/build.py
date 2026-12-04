"""Turn the two websites into one validated day's sheet."""
from __future__ import annotations

import logging
from datetime import date, datetime

from . import dlb, fetcher, nlb, paths, sitewatch, special, store, validate
from .config import Config
from .models import Draw, Sheet

log = logging.getLogger(__name__)


class BuildError(RuntimeError):
    def __init__(self, message: str, report: validate.Report | None = None):
        super().__init__(message)
        self.report = report


def _scrape(cfg: Config) -> tuple[dict, dict]:
    """One full read of both websites -> ({site: iso date}, {key: Draw}).

    A page that arrives but cannot be read - or on which most of a site's
    lotteries are missing - raises sitewatch.SiteChanged, so the person is
    told the site has changed rather than shown a list of missing rows.
    """
    (nlb_date, nlb_rows), nlb_html = sitewatch.read("nlb.lk", fetcher.fetch_nlb, nlb.parse)
    (dlb_date, dlb_rows), dlb_html = sitewatch.read("dlb.lk", fetcher.fetch_dlb, dlb.parse)
    draws = _match({"NLB": nlb_rows, "DLB": dlb_rows}, cfg.lotteries)
    sitewatch.check_found("nlb.lk", "NLB", nlb_html, draws, cfg.lotteries)
    sitewatch.check_found("dlb.lk", "DLB", dlb_html, draws, cfg.lotteries)
    return {"nlb.lk": nlb_date, "dlb.lk": dlb_date}, draws


def _match(rows_by_source: dict, specs: list) -> dict:
    """Attach each configured lottery to the row scraped for it."""
    matched: dict = {}
    for spec in specs:
        rows = rows_by_source.get(spec["source"], {})
        row = rows.get(spec["match"])
        if row is None:
            # tolerate spacing / capitalisation drift in the site's own naming
            wanted = spec["match"].casefold().replace(" ", "").replace("-", "")
            for name, candidate in rows.items():
                if name.casefold().replace(" ", "").replace("-", "") == wanted:
                    row = candidate
                    break
        if row is None:
            continue
        row.key = spec["key"]
        row.name_si = spec["name_si"]
        row.draw_no = row.draw_no.lstrip("0") or "0"
        matched[spec["key"]] = row
    return matched


def _pad(draw: Draw, width: int) -> None:
    """Zero-pad the printed numbers the way the sheet shows them."""
    if width <= 1:
        return
    draw.tiers = [[n.zfill(width) for n in tier] for tier in draw.tiers]
    if draw.super_number:
        draw.super_number = draw.super_number.zfill(width)


def _keep_groups(draw: Draw, want_groups: list) -> None:
    """Print only as many of the site's small number groups as the rule names.

    nlb.lk now and then shows a second captioned group under a lottery that
    normally has one - a promotional draw on top of the Sunday bonus.  Those
    have always been left off with a note, and still are: the first groups,
    up to the rule's count, are kept.  Ayubo's rule names all three of its.
    """
    if draw.bonus_source != "html" or not want_groups or not draw.bonus_parts:
        return
    keep = len(want_groups)
    if len(draw.bonus_parts) <= keep:
        return
    kept = draw.bonus_parts[:keep]
    for label in draw.bonus_labels[keep:]:
        draw.notes.append("extra bonus group ignored: {}".format(label))
    draw.bonus = draw.bonus[:sum(kept)]
    draw.bonus_parts = kept if keep > 1 else []
    draw.bonus_labels = draw.bonus_labels[:keep]


def _resolve_special(draw: Draw, wants: list, target: date) -> None:
    """Read the DLB special-number graphic, if this draw has one.

    *wants* is how many digits each number on it has - [5] for Super Ball
    and Shanida, [6, 5] for Waasi's two numbers.
    """
    if not draw.bonus_image or draw.bonus:
        return
    log.info("reading special number for %s from %s", draw.key, draw.bonus_image)

    # The picture is kept where the operator can be shown it if the read
    # fails.  It is filed under the day printed on the site, not the day being
    # built: the two only differ when the site has not updated yet, and then
    # the picture must not be labelled as today's.  Any copy from an earlier
    # run goes first, so a failed download cannot leave a stale one behind.
    # Nothing ever reads the file back to decide a number - it is there for
    # people, and for the tests, only.
    try:
        day = date.fromisoformat(draw.draw_date) if draw.draw_date else target
        kept = paths.special_graphic(day, draw.key)
        kept.unlink(missing_ok=True)
    except (OSError, ValueError) as exc:
        log.warning("could not clear the old copy of the %s graphic: %s", draw.key, exc)
        kept = None

    try:
        data = fetcher.fetch_binary(draw.bonus_image, referer="https://www.dlb.lk/")
    except Exception as exc:  # noqa: BLE001
        draw.notes.append("could not download the special-number graphic: {}".format(exc))
        return

    if kept is not None:
        try:
            paths.SPECIAL_DIR.mkdir(parents=True, exist_ok=True)
            kept.write_bytes(data)
        except OSError as exc:
            # Only worth a line in the log: a disk hiccup must not end up
            # printed in red on the public sheet.
            log.warning("could not keep a copy of the %s graphic: %s", draw.key, exc)

    result = special.read(
        data, want=wants, draw_no=draw.draw_no, draw_date=draw.draw_date
    )
    if result.ok:
        draw.bonus = result.digits
        draw.bonus_parts = list(result.groups)
        draw.bonus_source = "image"
        log.info(
            "%s special number %s (confidence %.3f)",
            draw.key,
            " ".join(validate.bonus_groups(result.digits, result.groups)),
            result.confidence,
        )
    else:
        # Also logged here, because the note is dropped once a value is typed
        # in, and the run log should still say why the picture was not read.
        log.info("%s special number not read: %s", draw.key, result.reason)
        draw.notes.append("special number could not be read: {}".format(result.reason))
        # Kept on the draw as well, so that the offer to type the number in
        # can tell a picture that was hard to read from one that belongs to
        # a different draw altogether - the latter must never be typed from.
        draw.bonus_reason = result.reason
        draw.bonus_mismatch = result.mismatch
        draw.bonus_checked = result.checked


def scrape(
    cfg: Config,
    target: date,
    *,
    double_check: bool = True,
) -> tuple[dict, dict, validate.Report]:
    """Read both websites -> (site dates, matched draws, report of the read).

    This is the only part that touches the network.  Everything after it -
    reading the graphics, applying typed-in values, checking - is done by
    assemble(), which can be run again on the same scrape.
    """
    site_dates, draws = _scrape(cfg)

    report = validate.Report()

    # Read both sites a second time and insist the two reads agree.  This
    # catches a half-rendered page or a mid-update change.
    if double_check:
        log.info("second read for verification")
        try:
            site_dates2, draws2 = _scrape(cfg)
        except sitewatch.SiteChanged as exc:
            # The first read of this same run was fine, so this is a passing
            # fault, not a new layout: it must not start the "changed" clock.
            sitewatch.forget(exc.site)
            report.warn("second verification read failed: {} sent a page that was not its "
                        "results page{}".format(
                            exc.site, " (kept in {})".format(exc.saved) if exc.saved else ""))
        except Exception as exc:  # noqa: BLE001
            report.warn("second verification read failed: {}".format(exc))
        else:
            if site_dates2 != site_dates:
                report.error(
                    "the two reads reported different dates: {} then {}".format(
                        site_dates, site_dates2
                    )
                )
            for diff in validate.compare(draws, draws2):
                report.error("the website changed between two reads -> {}".format(diff))

    return site_dates, draws, report


def assemble(
    cfg: Config,
    target: date,
    site_dates: dict,
    draws: dict,
    scraped: validate.Report,
    *,
    read_special: bool = True,
) -> tuple[Sheet, validate.Report]:
    """Finish the sheet from a scrape already in hand: graphics, typed-in
    values, padding, and every check.

    Safe to run a second time on the same draws once a value has been typed
    in: nothing is fetched, a number already read is not read again, and the
    checks are simply made afresh.  That is deliberately the same path a
    rebuild the next day takes, so the two cannot come apart.
    """
    report = validate.Report(list(scraped.errors), list(scraped.warnings))

    # Manual corrections take priority over anything scraped.
    overrides = store.load_overrides(target)

    specs = {s["key"]: s for s in cfg.lotteries}
    for key, draw in draws.items():
        spec = specs[key]
        want_groups, _ = validate._expected_bonus(spec.get("expect", {}).get("bonus", 0))
        # A number the operator has already typed in wins outright, so there
        # is no point downloading the graphic and reading it again - and a
        # failed read would only add a warning about a value we already have.
        typed_in = "bonus" in overrides.get(key, {})
        _keep_groups(draw, want_groups)
        if read_special and want_groups and not typed_in:
            _resolve_special(draw, want_groups, target)
        if key in overrides:
            store.apply_overrides(draw, overrides[key])
        _pad(draw, int(spec.get("pad", 1)))

    previous = store.previous_draw_numbers(target)
    report.merge(validate.check_sheet(draws, cfg.lotteries, target, site_dates, previous))

    ordered = [draws[s["key"]] for s in cfg.lotteries if s["key"] in draws]
    sheet = Sheet(
        draw_date=target,
        sheet_code=cfg.sheet_code,
        draws=ordered,
        generated_at=datetime.now().isoformat(timespec="seconds"),
    )
    return sheet, report


def build(
    cfg: Config,
    target: date,
    *,
    double_check: bool = True,
    read_special: bool = True,
) -> tuple[Sheet, validate.Report]:
    """Scrape, verify, and assemble the sheet for *target*."""
    site_dates, draws, scraped = scrape(cfg, target, double_check=double_check)
    return assemble(cfg, target, site_dates, draws, scraped, read_special=read_special)
