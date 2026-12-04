"""Starting the FoX Lottary window - what the windowed .exe runs.

    python -m lotto.gui

With --check the window is built without being shown, then closed: how a
fresh build is tested without anything appearing on screen.  With
--self-test it also runs today's sheet, still hidden.
"""
from __future__ import annotations

import logging
import queue
import sys
import time

import customtkinter as ctk

from . import config, theme
from .gui import App
from .gui_support import own_taskbar_icon, quiet_streams, setup_logging

log = logging.getLogger(__name__)


def _self_test(app: App) -> int:
    """Press "Get results" with the window hidden, wait, and say in the log
    how it ended.  A windowed .exe differs from the console one in ways only
    a real run shows - it has no stdout - so a fresh build is proved this way."""
    app._may_ask = False
    app._open.deselect()
    app._start_or_stop()
    while app._busy:
        app.update()
        time.sleep(0.05)
    outcome = app._chip.cget("text")
    log.info("self-test for %s ended: %s", app._day.isoformat(), outcome)
    return 0 if "PDF ready" in outcome else 3


def main(argv: list[str] | None = None) -> int:
    """Open the window.

    With --check the window is built without being shown, then closed: how
    a fresh build is tested without anything appearing on screen.  With
    --self-test it also runs today's sheet, still hidden.
    """
    argv = sys.argv[1:] if argv is None else argv
    quiet_streams()
    own_taskbar_icon()
    events: queue.Queue = queue.Queue()
    setup_logging(events)
    ctk.set_appearance_mode("system")
    try:
        cfg = config.load()
    except Exception as exc:  # noqa: BLE001
        log.exception("configuration problem")
        from tkinter import messagebox

        messagebox.showerror(theme.APP_NAME, "config.yaml could not be read.\n\n{}".format(exc))
        return 2
    testing = "--check" in argv or "--self-test" in argv
    # A hidden test run must not go looking for updates on the internet.
    app = App(cfg, events, check_updates=not testing)
    if testing:
        app.withdraw()
        app.update()
        code = _self_test(app) if "--self-test" in argv else 0
        app.destroy()
        log.info("window check passed" if code == 0 else "window check failed")
        return code
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
