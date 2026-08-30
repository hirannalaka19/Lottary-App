"""Entry point for the packaged LotteryResultsSheet.exe.

Double-clicking the .exe should just build today's sheet and open it, and the
window should stay put afterwards so any message can be read.  Running it from
a command prompt or from Task Scheduler with arguments behaves exactly like
"python -m lotto ...".
"""
from __future__ import annotations

import sys

from lotto.cli import main


def run() -> int:
    argv = sys.argv[1:]
    double_clicked = not argv

    if double_clicked:
        argv = ["run", "--open", "--ask"]

    try:
        code = main(argv)
    except Exception:                       # noqa: BLE001 - last resort
        import traceback

        traceback.print_exc()
        code = 1

    if double_clicked:
        if code != 0:
            print()
            print("  Nothing was printed - see the messages above.")
        print()
        try:
            input("  Press Enter to close this window...")
        except (EOFError, KeyboardInterrupt):
            pass
    return code


if __name__ == "__main__":
    sys.exit(run())
