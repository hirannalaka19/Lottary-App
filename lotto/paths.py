"""Where the app keeps its files.

This has to answer two different situations:

  * running from the source folder - everything sits next to the lotto\\ package;
  * running as the packaged LotteryResultsSheet.exe - PyInstaller unpacks the
    program's own guts into an _internal\\ folder, which is no place for the
    user's settings, so config.yaml, out\\, data\\ and logs\\ live beside the
    .exe instead.

Everything in the app asks this module rather than working it out from
__file__, which would point inside the bundle once frozen.
"""
from __future__ import annotations

import sys
from pathlib import Path

#: True when running from the packaged .exe rather than from source.
FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    # The folder holding LotteryResultsSheet.exe.
    ROOT = Path(sys.executable).resolve().parent
    #: Read-only files packed into the build (unused for now, kept for clarity).
    BUNDLE = Path(getattr(sys, "_MEIPASS", ROOT))
else:
    ROOT = Path(__file__).resolve().parent.parent
    BUNDLE = ROOT

#: How the user starts the app, so messages can name the right thing.
LAUNCHER = "LotteryResultsSheet.exe" if FROZEN else "run.bat"

CONFIG_FILE = ROOT / "config.yaml"
ASSET_DIR = ROOT / "assets" / "zodiac"
DATA_DIR = ROOT / "data"
ARCHIVE_DIR = DATA_DIR / "archive"
OVERRIDE_DIR = DATA_DIR / "overrides"
OUTPUT_DIR = ROOT / "out"
LOG_DIR = ROOT / "logs"


def ensure_folders() -> None:
    """Create the folders the app writes into, first time it runs."""
    for folder in (ASSET_DIR, ARCHIVE_DIR, OVERRIDE_DIR, OUTPUT_DIR, LOG_DIR):
        folder.mkdir(parents=True, exist_ok=True)
