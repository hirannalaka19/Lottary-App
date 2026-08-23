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


def html_to_pdf(html_path: Path, pdf_path: Path, *, timeout: int = 120) -> Path:
    """Render *html_path* to *pdf_path* using the local browser."""
    browser = find_browser()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if pdf_path.exists():
        pdf_path.unlink()

    # A throwaway profile keeps the user's own browser session untouched.
    with tempfile.TemporaryDirectory(prefix="lotto-print-") as profile:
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
        log.info("printing with %s", Path(browser).name)
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout, check=False
            )
        except subprocess.TimeoutExpired as exc:
            raise PdfError("the browser did not finish printing within {}s".format(timeout)) from exc

    # Edge occasionally reports a non-zero code while still writing a good file,
    # so judge the result by the file itself.
    for _ in range(20):
        if pdf_path.exists() and pdf_path.stat().st_size > 1000:
            break
        time.sleep(0.25)

    if not pdf_path.exists() or pdf_path.stat().st_size <= 1000:
        raise PdfError(
            "the browser did not produce a PDF (exit {}).\n{}\n{}".format(
                proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()
            )
        )

    with pdf_path.open("rb") as fh:
        if fh.read(5) != b"%PDF-":
            raise PdfError("{} is not a valid PDF".format(pdf_path))

    log.info("wrote %s (%.0f KB)", pdf_path, pdf_path.stat().st_size / 1024)
    return pdf_path
