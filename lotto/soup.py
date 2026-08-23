"""Pick an HTML parser that can actually cope with the page.

dlb.lk serves markup with <img> and <div> nested inside <ul>.  lxml gives up
part way through such a document and silently returns a truncated tree, which
would drop results without any error.  This helper tries each available parser
and keeps the first tree that still contains the markers we depend on, so a
truncated parse can never pass unnoticed.
"""
from __future__ import annotations

from bs4 import BeautifulSoup

PARSERS = ("html.parser", "lxml", "html5lib")


class SoupError(RuntimeError):
    pass


def make_soup(html: str, *, must_find: str, min_count: int = 1) -> BeautifulSoup:
    """Parse *html*, requiring the result to still contain *must_find*.

    ``must_find`` is a CSS selector that must match at least ``min_count``
    elements for the parse to be accepted.
    """
    expected = html.count(must_find.split(".")[-1].split("[")[0]) if "." in must_find else None
    best: BeautifulSoup | None = None
    best_n = -1
    errors: list[str] = []

    for name in PARSERS:
        try:
            soup = BeautifulSoup(html, name)
        except Exception as exc:                       # parser not installed
            errors.append(f"{name}: {exc}")
            continue
        n = len(soup.select(must_find))
        if n > best_n:
            best, best_n = soup, n
        if n >= min_count and (expected is None or n >= expected):
            return soup

    if best is not None and best_n >= min_count:
        return best

    raise SoupError(
        f"No available HTML parser could find {must_find!r} in the page "
        f"(best match: {best_n}). Tried {PARSERS}. {'; '.join(errors)}"
    )
