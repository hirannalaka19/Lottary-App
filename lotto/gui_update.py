"""The update banner at the top of the window.

Hidden until there is something to say.  An automatic check stays silent
unless it finds a newer version; a check the person asked for always says
how it went.  Nothing is downloaded or installed until they press the
button, and the window is only closed for the install once they press
"Restart now" - never in the middle of a run.

The network work runs on a thread of its own and reports back through a
queue, read on the window's thread, as the main window does.
"""
from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from pathlib import Path

import customtkinter as ctk

from . import config, paths, theme, updater
from .gui_support import ui_font
from .version import VERSION

log = logging.getLogger(__name__)

_POLL_MS = 150
_FADE_MS = 8000


class UpdateBar(ctk.CTkFrame):
    """Offers a newer FoX Lottary and installs it when asked."""

    def __init__(self, master, cfg: config.Config, is_busy: Callable[[], bool],
                 close_window: Callable[[], None]):
        super().__init__(master, corner_radius=theme.RADIUS, fg_color=theme.ACCENT_SOFT)
        settings = cfg.updates
        self._repo = str(settings.get("repo") or "")
        self._is_busy = is_busy
        self._close_window = close_window
        self._events: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._working = False
        self._release: updater.Release | None = None
        self._program: tuple[Path, str] | None = None     # (file, its SHA-256)
        self._program_version = ""
        self._fade: str | None = None

        self.grid_columnconfigure(0, weight=1)
        self._text = ctk.CTkLabel(self, text="", font=ui_font(13), text_color=theme.TEXT,
                                  anchor="w", justify="left")
        self._text.grid(row=0, column=0, sticky="ew", padx=(18, 12), pady=12)
        self._bar = ctk.CTkProgressBar(self, height=4, corner_radius=2, fg_color=theme.SURFACE,
                                       progress_color=theme.ACCENT)
        self._button = ctk.CTkButton(
            self, text="", width=150, height=34, corner_radius=10, font=ui_font(13, "bold"),
            fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER, text_color=theme.ON_ACCENT,
            command=self._pressed,
        )
        self._close = ctk.CTkButton(
            self, text="✕", width=30, height=30, corner_radius=8, font=ui_font(13),
            fg_color="transparent", hover_color=theme.SURFACE, text_color=theme.MUTED,
            command=self.hide,
        )
        self._close.grid(row=0, column=2, padx=(0, 10))
        self.bind("<Configure>", self._wrap)
        self.after(_POLL_MS, self._drain)

    # ---- asked from the window -------------------------------------

    def check(self, *, asked: bool) -> None:
        """Look for a newer version.  *asked*: the person pressed the link,
        so say how it went even when there is nothing new."""
        if self._working:
            return
        if not paths.FROZEN and not asked:
            return                      # running from the source folder: nothing to replace
        self._working = True
        if asked:
            self._say("Looking for a newer version…", None)
        threading.Thread(target=self._look, args=(asked,), daemon=True).start()

    def hide(self) -> None:
        if self._working and self._release is not None:
            self._stop.set()            # a download in progress is given up
        self.grid_remove()

    # ---- on the second thread --------------------------------------

    def _look(self, asked: bool) -> None:
        try:
            release = updater.find_latest(self._repo)
            self._events.put(("found", release, asked))
        except updater.UpdateError as exc:
            log.info("update check: %s", exc)
            self._events.put(("unreachable", str(exc), asked))
        except Exception as exc:  # noqa: BLE001 - an update check must never break the window
            log.exception("the update check failed")
            self._events.put(("unreachable", "The update check failed: {}".format(exc), asked))

    def _fetch(self, release: updater.Release) -> None:
        try:
            program = updater.download(
                release, progress=lambda got, total: self._events.put(("progress", got, total)),
                stop=self._stop)
            self._events.put(("downloaded", program))
        except updater.UpdateError as exc:
            log.warning("update download: %s", exc)
            self._events.put(("failed", str(exc)))
        except Exception as exc:  # noqa: BLE001
            log.exception("the update download failed")
            self._events.put(("failed", "The download failed: {}".format(exc)))

    # ---- back on the window's thread -------------------------------

    def _drain(self) -> None:
        try:
            while True:
                event = self._events.get_nowait()
                try:
                    self._handle(event)
                except Exception:  # noqa: BLE001
                    log.exception("the update banner could not show a result")
        except queue.Empty:
            pass
        finally:
            self.after(_POLL_MS, self._drain)

    def _handle(self, event: tuple) -> None:
        kind = event[0]
        if kind == "found":
            self._working = False
            release, asked = event[1], event[2]
            if updater.is_newer(release.version):
                if self._program and self._program_version != release.version:
                    self._program = None        # an older download must not be installed
                self._release = release
                note = release.notes.splitlines()[0] if release.notes else ""
                self._say("{} {} is ready to install (you have {}).{}".format(
                    theme.APP_NAME, release.version, VERSION,
                    "  " + note if note else ""), "Download and install")
            elif asked:
                self._say("You have the newest version, {}.".format(VERSION), None, fade=True)
        elif kind == "unreachable":
            self._working = False
            if event[2]:
                self._say(event[1], None, colour=theme.WARN)
        elif kind == "progress":
            got, total = event[1], event[2]
            if total:
                self._bar.set(min(1.0, got / total))
            self._text.configure(text="Downloading {} {}…  {:.0f} of {:.0f} MB".format(
                theme.APP_NAME, self._release.version if self._release else "",
                got / 1e6, total / 1e6))
        elif kind == "downloaded":
            self._working = False
            self._program = event[1]
            self._program_version = self._release.version if self._release else ""
            self._bar.grid_remove()
            self._say("{} {} is downloaded and checked. The window will close and open "
                      "again with the new version.".format(
                          theme.APP_NAME, self._release.version if self._release else ""),
                      "Restart now")
        elif kind == "failed":
            self._working = False
            self._bar.grid_remove()
            if self._stop.is_set():         # closed by the person: say nothing
                return
            self._say(event[1], "Try again", colour=theme.BAD)

    def _pressed(self) -> None:
        if self._program is not None:
            self._restart()
        elif self._release is not None and not self._working:
            self._download()

    def _download(self) -> None:
        self._working = True
        self._stop.clear()
        self._say("Downloading {} {}…".format(theme.APP_NAME, self._release.version), None)
        self._bar.set(0)
        self._bar.grid(row=1, column=0, columnspan=3, sticky="ew", padx=18, pady=(0, 12))
        threading.Thread(target=self._fetch, args=(self._release,), daemon=True).start()

    def _restart(self) -> None:
        if self._is_busy():
            self._say("Wait for the current run to finish, then press Restart now.",
                      "Restart now", colour=theme.WARN)
            return
        try:
            updater.install(*self._program)
        except (OSError, updater.UpdateError) as exc:
            log.warning("could not start the new version: %s", exc)
            # The file is gone, changed or blocked: offer a fresh download.
            self._program = None
            self._say(str(exc), "Download and install" if self._release else None,
                      colour=theme.BAD)
            return
        log.info("closing for the update to %s", self._program[0])
        self._close_window()

    # ---- drawing ---------------------------------------------------

    def _say(self, text: str, button: str | None, *, colour=theme.TEXT,
             fade: bool = False) -> None:
        if self._fade:
            self.after_cancel(self._fade)
            self._fade = None
        self._text.configure(text=text, text_color=colour)
        if button:
            self._button.configure(text=button)
            self._button.grid(row=0, column=1, padx=(0, 6), pady=10)
        else:
            self._button.grid_remove()
        self.grid()
        self._wrap()
        if fade:
            self._fade = self.after(_FADE_MS, self.hide)

    def _wrap(self, _event=None) -> None:
        scale = ctk.ScalingTracker.get_window_scaling(self)
        room = int(self.winfo_width() / scale) - (230 if self._button.winfo_ismapped() else 70)
        self._text.configure(wraplength=max(260, room))
