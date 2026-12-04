"""Small parts of the FoX Lottary window that are not the window itself:
its fonts, how the run log is shown while waiting, how problems are worded
for it, and the Windows details a windowed program needs.
"""
from __future__ import annotations

import logging
import os
import queue
import sys
from datetime import date

import customtkinter as ctk

from . import paths, theme

_TYPE_BY_COMMAND = " Enter them by hand with:"


def ui_font(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=theme.FONT_UI, size=size, weight=weight)


def si_font(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=theme.FONT_SI, size=size, weight=weight)


class ToWindow(logging.Handler):
    """Passes log lines to the window, which shows the ones worth showing."""

    def __init__(self, events: queue.Queue):
        super().__init__(level=logging.INFO)
        self._events = events

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._events.put(("log", record.levelno, record.getMessage()))
        except Exception:  # noqa: BLE001 - logging must never break the run
            pass


def progress_text(level: int, message: str) -> str | None:
    """Turn a line from the run log into something to show while waiting,
    or None for the lines only the log file needs."""
    if message.startswith("second read"):
        return "Reading both websites a second time, to be sure…"
    if message.startswith("reading special number for "):
        name = message.split(" for ", 1)[1].split(" from ", 1)[0].replace("_", " ").title()
        return "Reading the special number picture for {}…".format(name)
    if "are not up yet" in message:
        tries = message.split("(attempt ", 1)[-1].split(")", 1)[0].replace("/", " of ")
        return "Not published yet. Waiting, then trying again (try {}).".format(tries)
    if message.startswith("printing with"):
        return "Making the PDF…"
    if level >= logging.WARNING and message.startswith("fetch "):
        return "A website did not answer. Trying again…"
    return None


def for_window(problem: str) -> str:
    """A problem as the window words it.

    The checker ends an unread special number with the command to type at a
    prompt.  In the window there is nothing to type a command into - pressing
    the button again brings up the picture and a box for the number.
    """
    if _TYPE_BY_COMMAND not in problem:
        return problem
    return problem.split(_TYPE_BY_COMMAND, 1)[0] + " Press “Get results” again to type them in."


def setup_logging(events: queue.Queue) -> None:
    """Every run goes to the day's log file, as it does for the console."""
    paths.ensure_folders()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.FileHandler(
                paths.LOG_DIR / "{}.log".format(date.today().isoformat()), encoding="utf-8"),
            ToWindow(events),
        ],
        force=True,
    )
    for noisy in ("urllib3", "PIL", "requests"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def quiet_streams() -> None:
    """A windowed .exe has no console, so Python gives it no stdout at all.
    Anything that writes there - a library's progress line - would crash."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115


def own_taskbar_icon() -> None:
    """Without this Windows files the window under Python's icon."""
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(theme.APP_ID)
    except Exception:  # noqa: BLE001 - cosmetic only
        pass
