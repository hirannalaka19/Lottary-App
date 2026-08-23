"""Turn the two websites into one validated day's sheet."""
from __future__ import annotations

import logging
from datetime import date, datetime

from . import dlb, fetcher, nlb, special, store, validate
from .config import Config
from .models import Draw, Sheet

log = logging.getLogger(__name__)


class BuildError(RuntimeError):
    def __init__(self, message: str, report: validate.Report | None = None):
        super().__init__(message)
        self.report = report


def _scrape() -> tuple[dict, dict]:
    """One full read of both websites -> ({site: iso date}, {name: Draw})."""
    nlb_date, nlb_rows = nlb.parse(fetcher.fetch_nlb())
    dlb_date, dlb_rows = dlb.parse(fetcher.fetch_dlb())
    return (
        {"nlb.lk": nlb_date, "dlb.lk": dlb_date},
        {"NLB": nlb_rows, "DLB": dlb_rows},
    )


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


def _resolve_special(draw: Draw, want: int) -> None:
    """Read the DLB special-number graphic, if this draw has one."""
    if not draw.bonus_image or draw.bonus:
        return
    log.info("reading special number for %s from %s", draw.key, draw.bonus_image)
    try:
        data = fetcher.fetch_binary(draw.bonus_image, referer="https://www.dlb.lk/")
    except Exception as exc:  # noqa: BLE001
        draw.notes.append("could not download the special-number graphic: {}".format(exc))
        return

    result = special.read(
        data, want=want, draw_no=draw.draw_no, draw_date=draw.draw_date
    )
    if result.ok:
        draw.bonus = result.digits
        draw.bonus_source = "image"
        log.info(
            "%s special number %s (confidence %.3f)",
            draw.key,
            "".join(result.digits),
            result.confidence,
        )
    else:
        draw.notes.append("special number could not be read: {}".format(result.reason))


def build(
    cfg: Config,
    target: date,
    *,
    double_check: bool = True,
    read_special: bool = True,
) -> tuple[Sheet, validate.Report]:
    """Scrape, verify, and assemble the sheet for *target*."""
    site_dates, rows = _scrape()
    draws = _match(rows, cfg.lotteries)

    report = validate.Report()

    # Read both sites a second time and insist the two reads agree.  This
    # catches a half-rendered page or a mid-update change.
    if double_check:
        log.info("second read for verification")
        try:
            site_dates2, rows2 = _scrape()
            draws2 = _match(rows2, cfg.lotteries)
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

    # Manual corrections take priority over anything scraped.
    overrides = store.load_overrides(target)

    specs = {s["key"]: s for s in cfg.lotteries}
    for key, draw in draws.items():
        spec = specs[key]
        want_bonus, _ = validate._expected_bonus(spec.get("expect", {}).get("bonus", 0))
        if read_special and want_bonus:
            _resolve_special(draw, want_bonus)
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
