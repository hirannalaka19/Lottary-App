"""HTTP access to nlb.lk and dlb.lk.

nlb.lk protects itself with a small JavaScript bot check: the first request
returns a stub page that sets a cookie called ``human`` and reloads.  We read
the token out of that stub and replay it on the same session, which is exactly
what a browser does.
"""
from __future__ import annotations

import logging
import re
import time

import requests

log = logging.getLogger(__name__)

NLB_URL = "https://www.nlb.lk/"
DLB_URL = "https://www.dlb.lk/"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_HUMAN_RE = re.compile(r"setCookie\(\s*'human'\s*,\s*'([0-9a-fA-F]+)'")

TIMEOUT = 45
RETRIES = 4
HUMAN_CHECKS = 3        # nlb.lk sometimes asks again after the first answer


class FetchError(RuntimeError):
    pass


class PageNotRecognised(FetchError):
    """The site answered, but with a page that is not its results page.

    Kept apart from a site that did not answer at all: this one may mean the
    site has changed its layout (see sitewatch.py), and the page that came
    back is kept on the error so a copy can be saved for whoever fixes it.
    """

    def __init__(self, message: str, html: str = ""):
        super().__init__(message)
        self.html = html


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Connection": "keep-alive",
        }
    )
    return s


def _get(session: requests.Session, url: str, **kw) -> requests.Response:
    """GET with a few retries for transient network / 5xx problems."""
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            r = session.get(url, timeout=TIMEOUT, **kw)
            if r.status_code >= 500:
                raise FetchError(f"{url} returned HTTP {r.status_code}")
            r.raise_for_status()
            return r
        except Exception as exc:                      # noqa: BLE001 - retry anything transient
            last = exc
            log.warning("fetch %s failed (attempt %d/%d): %s", url, attempt, RETRIES, exc)
            if attempt < RETRIES:
                time.sleep(2 * attempt)
    raise FetchError(f"Could not fetch {url}: {last}")


def fetch_dlb() -> str:
    """Return the HTML of the DLB home page (no bot check)."""
    s = _session()
    html = _get(s, DLB_URL).text
    if "lottery_n_d" not in html:
        raise PageNotRecognised(
            "dlb.lk did not return the expected results markup "
            "(the site layout may have changed).",
            html,
        )
    return html


def fetch_nlb() -> str:
    """Return the HTML of the NLB home page, clearing the 'human' cookie check."""
    s = _session()
    html = _get(s, NLB_URL).text

    # The check is answered the way a browser answers it, and answered again
    # if it comes back: now and then the page after the first answer is a
    # fresh check with a new token, not the results.
    for _ in range(HUMAN_CHECKS):
        m = _HUMAN_RE.search(html)
        if not m:
            break
        log.debug("nlb.lk human token: %s", m.group(1))
        s.cookies.set("human", m.group(1), domain="www.nlb.lk", path="/")
        html = _get(s, NLB_URL, headers={"Referer": NLB_URL}).text

    if 'class="tbl"' not in html or "Latest Results" not in html:
        raise PageNotRecognised(
            "nlb.lk did not return the expected results table "
            "(bot check may have changed, or the site layout moved).",
            html,
        )
    return html


def fetch_binary(url: str, referer: str | None = None) -> bytes:
    """Download an image (zodiac sprite, DLB special-draw graphic)."""
    s = _session()
    headers = {"Referer": referer} if referer else {}
    if "nlb.lk" in url:
        first = _get(s, NLB_URL)
        m = _HUMAN_RE.search(first.text)
        if m:
            s.cookies.set("human", m.group(1), domain="www.nlb.lk", path="/")
    return _get(s, url, headers=headers).content
