"""Entry point for the packaged "FoX Lottary.exe" - the window.

The console program, LotteryResultsSheet.exe, is still built beside it for
the scheduled task and for typing commands; see app_entry.py.
"""
from __future__ import annotations

import sys

from lotto.gui_main import main

if __name__ == "__main__":
    sys.exit(main())
