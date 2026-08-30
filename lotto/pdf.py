"""Convert the sheet's HTML into a print-ready PDF.

Microsoft Edge / Google Chrome is used as the converter.  Both are already on
the machine and both lay out Sinhala correctly (they shape the text through
HarfBuzz), which ordinary Python PDF libraries do not do - they would place
the vowel signs in the wrong order.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

log = logging.getLogger(__name__)

CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Chromium\Application\chrome.exe",
]

ENV_OVERRIDE = "LOTTO_BROWSER"


class PdfError(RuntimeError):
    pass


def find_browser() -> str:
    """Locate a Chromium-based browser to print with."""
    override = os.environ.get(ENV_OVERRIDE)
    if override:
        if Path(override).exists():
            return override
        raise PdfError("{} points at {}, which does not exist".format(ENV_OVERRIDE, override))

    for path in CANDIDATES:
        if Path(path).exists():
            return path

    for name in ("msedge", "chrome", "chromium", "brave"):
        found = shutil.which(name)
        if found:
            return found

    raise PdfError(
        "No Microsoft Edge or Google Chrome installation was found. Install one, "
        "or set the {} environment variable to the browser's .exe".format(ENV_OVERRIDE)
    )


ATTEMPTS = 3


def _sweep_old_profiles() -> None:
    """Delete throwaway profiles left behind by earlier runs.

    The browser keeps a Crashpad handler alive for a moment after it exits, so
    the profile folder often cannot be removed at the time; it is left in place
    rather than failing the run, and cleared on the next one instead.
    """
    root = Path(tempfile.gettempdir())
    try:
        stale = list(root.glob("lotto-print-*"))
    except OSError:
        return
    for folder in stale:
        shutil.rmtree(folder, ignore_errors=True)
    if stale:
        log.debug("cleared %d leftover browser profile(s)", len(stale))


def _print_once(browser: str, html_path: Path, pdf_path: Path, timeout: int):
    """One attempt at driving the browser. Returns the finished process."""
    # A throwaway profile keeps the user's own browser session untouched.
    with tempfile.TemporaryDirectory(
        prefix="lotto-print-", ignore_cleanup_errors=True
    ) as profile:
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--disable-extensions",
            "--no-first-run",
            "--no-default-browser-check",
            "--user-data-dir={}".format(profile),
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=10000",
            "--no-pdf-header-footer",
            "--print-to-pdf-no-header",
            "--print-to-pdf={}".format(pdf_path),
            html_path.resolve().as_uri(),
        ]
        try:
            return subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout, check=False
            )
        except subprocess.TimeoutExpired as exc:
            raise PdfError(
                "the browser did not finish printing within {}s".format(timeout)
            ) from exc


def html_to_pdf(html_path: Path, pdf_path: Path, *, timeout: int = 120) -> Path:
    """Render *html_path* to *pdf_path* using the local browser."""
    browser = find_browser()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    _sweep_old_profiles()

    log.info("printing with %s", Path(browser).name)
    last = ""
    for attempt in range(1, ATTEMPTS + 1):
        if pdf_path.exists():
            pdf_path.unlink()

        proc = _print_once(browser, html_path, pdf_path, timeout)

        # The browser sometimes reports a non-zero code while still writing a
        # good file, so the result is judged by the file itself.
        for _ in range(20):
            if pdf_path.exists() and pdf_path.stat().st_size > 1000:
                break
            time.sleep(0.25)

        if pdf_path.exists() and pdf_path.stat().st_size > 1000:
            break

        last = "exit {}. {} {}".format(
            proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()
        ).strip()
        # Starting several browsers in quick succession occasionally produces
        # nothing at all; a second go almost always works.
        if attempt < ATTEMPTS:
            log.warning(
                "the browser produced no PDF (attempt %d/%d), trying again", attempt, ATTEMPTS
            )
            time.sleep(1.5 * attempt)
    else:
        raise PdfError("the browser did not produce a PDF after {} tries. {}".format(ATTEMPTS, last))

    with pdf_path.open("rb") as fh:
        if fh.read(5) != b"%PDF-":
            raise PdfError("{} is not a valid PDF".format(pdf_path))

    log.info("wrote %s (%.0f KB)", pdf_path, pdf_path.stat().st_size / 1024)
    return pdf_path
