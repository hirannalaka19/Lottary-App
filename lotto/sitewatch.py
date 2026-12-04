"""Telling "the website has changed" apart from "the website did not answer".

Both stop the sheet, and both used to end in the same kind of message.  But
they ask different things of the person: a site that did not answer needs a
minute and another try, while a site that has rebuilt its page needs FoX
Lottary itself to be updated - and no number of tries will help.

A page counts as not recognised when it arrives but the parts the readers
rely on are not in it, or when most of the lotteries the sheet needs cannot
be found on it.  One such page can be a passing fault - a maintenance page,
a half-loaded one - so the first time is reported as "not recognised".  When
the same site is still not recognised an hour later, it is reported as
changed.

Each time, a copy of the page is kept in logs/pages/, so whoever fixes the
reader has the new layout to hand (and as a test fixture).
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from . import paths, theme
from .dlb import DlbMixedDates, DlbParseError
from .fetcher import PageNotRecognised
from .nlb import NlbParseError
from .soup import SoupError

log = logging.getLogger(__name__)

PAGES_DIR = paths.LOG_DIR / "pages"
WATCH_FILE = paths.DATA_DIR / "site_watch.json"
KEEP_PAGES = 10                         # per site; the oldest copies go
MAX_PAGE_CHARS = 5_000_000              # a runaway page is not kept whole
CONFIRMED_AFTER = timedelta(hours=1)
FORGOTTEN_AFTER = timedelta(hours=6)    # a sighting older than this is not the same fault
_UNREADABLE = (PageNotRecognised, NlbParseError, DlbParseError, SoupError)


class SiteChanged(RuntimeError):
    """A website sent a page its reader could not make sense of."""

    def __init__(self, site: str, detail: str, saved: Path | None,
                 since: datetime, confirmed: bool):
        self.site = site
        self.detail = detail
        self.saved = saved
        self.since = since
        self.confirmed = confirmed
        super().__init__(explain(site, saved, since, confirmed))


def explain(site: str, saved: Path | None, since: datetime, confirmed: bool,
            now: datetime | None = None) -> str:
    """The message for a person, not for a programmer."""
    kept = (" A copy of the page is saved here: {}".format(saved) if saved else "")
    if confirmed:
        return (
            "{site} has changed how its results page is laid out, so {app} cannot read it "
            "any more (first noticed {when}). Nothing was printed. {app} needs an update - "
            "check for one, or send the saved page to whoever looks after {app}.{kept}".format(
                site=site, app=theme.APP_NAME, when=_when(since, now), kept=kept)
        )
    return (
        "{site} sent a page {app} does not recognise, so nothing was printed. It may be "
        "a passing fault on the website: try again in a few minutes. If it keeps "
        "happening, {site} has changed its layout and {app} needs an update.{kept}".format(
            site=site, app=theme.APP_NAME, kept=kept)
    )


def _when(moment: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now()
    if moment.date() == now.date():
        return "today at {:%H:%M}".format(moment)
    return "on {:%Y-%m-%d} at {:%H:%M}".format(moment, moment)


# ---- reading one site ---------------------------------------------------

def read(site: str, fetch: Callable[[], str], parse: Callable[[str], tuple]) -> tuple:
    """Fetch and parse one site -> (parse result, the page).

    A page that arrives but cannot be read raises SiteChanged.  A site that
    does not answer raises the fetcher's own error, as before, and a page
    caught half way through an update raises the parser's.
    """
    try:
        html = fetch()
    except PageNotRecognised as exc:
        raise noticed(site, str(exc), exc.html) from exc
    try:
        result = parse(html)
    except DlbMixedDates:
        raise
    except _UNREADABLE as exc:
        raise noticed(site, str(exc), html) from exc
    return result, html


def check_found(site: str, source: str, html: str, found: dict, specs: Sequence[dict]) -> None:
    """Raise SiteChanged when most of a site's lotteries could not be found
    on a page that was otherwise read - or were found with no numbers.

    One missing lottery is left to the checker, which names it: that is more
    often one lottery renamed than a new layout.
    """
    wanted = [s for s in specs if s["source"] == source and not s.get("optional")]
    missing = [s["key"] for s in wanted
               if s["key"] not in found or not found[s["key"]].tiers]
    if len(missing) >= 2 and len(missing) * 2 >= len(wanted):
        raise noticed(
            site,
            "only {} of the {} {} lotteries the sheet needs could be read from the page "
            "(missing: {})".format(len(wanted) - len(missing), len(wanted), source,
                                   ", ".join(missing)),
            html,
        )
    forget(site)


# ---- remembering what was seen -----------------------------------------

def noticed(site: str, detail: str, html: str, now: datetime | None = None) -> SiteChanged:
    """Keep the page, note when the site was first seen this way, and say so."""
    now = now or datetime.now()
    log.warning("%s: page not recognised - %s", site, detail)
    saved = _keep_page(site, html, now)
    watch = _load()
    entry = watch.get(site) or {}
    try:
        since = datetime.fromisoformat(entry["first_seen"])
        last = datetime.fromisoformat(entry["last_seen"])
    except (KeyError, TypeError, ValueError):
        since = last = now
    # A glitch on Monday that nobody followed up must not make a single
    # glitch on Thursday read as "the site has changed": only sightings that
    # keep coming, with no long gap, add up to a change.
    if now - last > FORGOTTEN_AFTER:
        since = now
    _save({**watch, site: {"first_seen": since.isoformat(timespec="seconds"),
                           "last_seen": now.isoformat(timespec="seconds"),
                           "detail": detail}})
    return SiteChanged(site, detail, saved, since, now - since >= CONFIRMED_AFTER)


def forget(site: str) -> None:
    """The site was read normally: whatever was noticed before is over."""
    watch = _load()
    if site in watch:
        log.info("%s is readable again", site)
        _save({name: entry for name, entry in watch.items() if name != site})


def _keep_page(site: str, html: str, now: datetime) -> Path | None:
    if not html:
        return None
    try:
        PAGES_DIR.mkdir(parents=True, exist_ok=True)
        page = PAGES_DIR / "{}-{:%Y%m%d-%H%M%S}.html".format(site, now)
        page.write_text(html[:MAX_PAGE_CHARS], encoding="utf-8")
        for old in sorted(PAGES_DIR.glob("{}-*.html".format(site)))[:-KEEP_PAGES]:
            old.unlink(missing_ok=True)
        return page
    except OSError as exc:
        log.warning("could not keep a copy of the %s page: %s", site, exc)
        return None


def _load() -> dict:
    try:
        data = json.loads(WATCH_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        log.warning("could not read %s: %s", WATCH_FILE, exc)
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict) -> None:
    try:
        WATCH_FILE.parent.mkdir(parents=True, exist_ok=True)
        WATCH_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError as exc:
        log.warning("could not write %s: %s", WATCH_FILE, exc)
