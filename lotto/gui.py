"""The FoX Lottary window.

A front end only: every rule about what may be printed lives in session.py
and below, shared with the console program.  This file draws the window,
runs the slow work on a second thread so the window never freezes, and
shows what came back.  The History tab is gui_history.py, the update banner
gui_update.py, and starting it all gui_main.py.

    python -m lotto.gui
"""
from __future__ import annotations

import logging
import os
import queue
import threading
from datetime import date, timedelta
from pathlib import Path

import customtkinter as ctk
from PIL import Image

from . import config, paths, render, session, sitewatch, store, theme
from .gui_dialogs import SpecialNumberDialog
from .gui_history import HistoryView
from .gui_support import for_window, progress_text
from .gui_support import si_font as _si
from .gui_support import ui_font as _ui
from .gui_update import UpdateBar
from .version import VERSION

__all__ = ["App", "for_window", "progress_text"]

log = logging.getLogger(__name__)

_SIDEBAR_WIDTH = 304
_POLL_MS = 100
_MAX_MESSAGES = 40
_DAY_CHOICES = ("Today", "Yesterday", "Other day")
_SEGMENT_SELECTED = ("#FFFFFF", "#353943")
_TABS = ("Results", "History")
_FIRST_UPDATE_CHECK_MS = 4000       # after the window is up, so it never slows the start


class App(ctk.CTk):
    def __init__(self, cfg: config.Config, events: queue.Queue | None = None, *,
                 check_updates: bool = True):
        super().__init__(fg_color=theme.BG)
        self.cfg = cfg
        self._events: queue.Queue = events if events is not None else queue.Queue()
        self._stop = threading.Event()
        self._busy = False
        self._day = session.today(cfg)
        self._pdf: Path | None = None
        self._has_rows = False
        self._saved = False             # is there an archived sheet for the day on show?
        self._may_ask = True            # off for --self-test, where nobody is there to type
        self._message_labels: list[ctk.CTkLabel] = []
        self._messages_shown = False    # are there messages for the Results tab?

        self.title(theme.APP_NAME)
        self.geometry("1120x760")
        self.minsize(1080, 640)      # narrower, and the longest rows lose their last digits
        self._icon = paths.LOGO_DIR / "fox.ico"
        if self._icon.exists():
            self.iconbitmap(str(self._icon))

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()
        self._choose_day(_DAY_CHOICES[0])
        self.after(_POLL_MS, self._drain)
        if check_updates and cfg.updates.get("check_on_start", True):
            # Every time the window opens - quietly: the banner only shows
            # when there is a newer version.
            self.after(_FIRST_UPDATE_CHECK_MS, lambda: self._updates.check(asked=False))

    # ================================================================
    # building the window
    # ================================================================

    def _build_sidebar(self) -> None:
        side = ctk.CTkFrame(self, width=_SIDEBAR_WIDTH, corner_radius=0, fg_color=theme.SURFACE)
        side.grid(row=0, column=0, sticky="nsw")
        side.grid_propagate(False)
        side.grid_columnconfigure(0, weight=1)
        side.grid_rowconfigure(8, weight=1)          # the gap above the bottom buttons
        pad = {"padx": 24}

        self._build_brand(side).grid(row=0, column=0, sticky="w", pady=(26, 26), **pad)

        self._caption(side, "DAY").grid(row=1, column=0, sticky="w", **pad)
        self._days = ctk.CTkSegmentedButton(
            side, values=list(_DAY_CHOICES), command=self._choose_day, height=36,
            corner_radius=10, border_width=3, font=_ui(13),
            fg_color=theme.SURFACE_ALT, unselected_color=theme.SURFACE_ALT,
            unselected_hover_color=theme.LINE, selected_color=_SEGMENT_SELECTED,
            selected_hover_color=_SEGMENT_SELECTED, text_color=theme.TEXT,
        )
        self._days.set(_DAY_CHOICES[0])
        self._days.grid(row=2, column=0, sticky="ew", pady=(8, 0), **pad)

        self._date_entry = ctk.CTkEntry(
            side, height=38, corner_radius=10, border_width=1, border_color=theme.LINE,
            fg_color=theme.SURFACE_ALT, text_color=theme.TEXT, font=_ui(14),
            placeholder_text="YYYY-MM-DD, then Enter",
        )
        self._date_entry.bind("<Return>", lambda _event: self._typed_date())
        self._date_entry.bind("<FocusOut>", lambda _event: self._typed_date())
        self._date_entry.grid(row=3, column=0, sticky="ew", pady=(10, 0), **pad)

        self._build_day_card(side).grid(row=4, column=0, sticky="ew", pady=(14, 0), **pad)

        switches = ctk.CTkFrame(side, fg_color="transparent")
        switches.grid(row=5, column=0, sticky="ew", pady=(18, 0), **pad)
        self._wait = self._switch(switches, "Keep trying until published", on=False)
        self._wait.pack(anchor="w")
        self._open = self._switch(switches, "Open the PDF when it is ready", on=True)
        self._open.pack(anchor="w", pady=(10, 0))

        self._go = ctk.CTkButton(
            side, text="Get results", command=self._start_or_stop, height=48,
            corner_radius=12, font=_ui(15, "bold"), fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER, text_color=theme.ON_ACCENT,
        )
        self._go.grid(row=6, column=0, sticky="ew", pady=(22, 0), **pad)

        progress = ctk.CTkFrame(side, fg_color="transparent")
        progress.grid(row=7, column=0, sticky="ew", pady=(12, 0), **pad)
        self._bar = ctk.CTkProgressBar(
            progress, mode="indeterminate", height=4, corner_radius=2,
            fg_color=theme.SURFACE_ALT, progress_color=theme.ACCENT,
        )
        self._progress = ctk.CTkLabel(
            progress, text="", font=_ui(12), text_color=theme.MUTED, anchor="w",
            justify="left", wraplength=_SIDEBAR_WIDTH - 48,
        )
        self._progress.pack(fill="x", pady=(8, 0), side="bottom")

        self._build_file_buttons(side).grid(row=9, column=0, sticky="ew", **pad)
        self._build_footer(side).grid(row=10, column=0, sticky="ew", pady=(14, 18), **pad)

    def _build_brand(self, parent) -> ctk.CTkFrame:
        brand = ctk.CTkFrame(parent, fg_color="transparent")
        logo = paths.LOGO_DIR / "fox.png"
        if logo.exists():
            with Image.open(logo) as opened:
                picture = opened.convert("RGBA")
            mark = ctk.CTkImage(light_image=picture, dark_image=picture, size=(46, 46))
            ctk.CTkLabel(brand, text="", image=mark).pack(side="left", padx=(0, 12))
        words = ctk.CTkFrame(brand, fg_color="transparent")
        words.pack(side="left")
        ctk.CTkLabel(words, text=theme.APP_NAME, font=_ui(20, "bold"),
                     text_color=theme.TEXT, height=24).pack(anchor="w")
        ctk.CTkLabel(words, text=theme.APP_TAGLINE, font=_ui(12),
                     text_color=theme.MUTED, height=16).pack(anchor="w")
        # At the top, where it is seen even when the window's foot is off the screen.
        self._version = ctk.CTkLabel(words, text="Version {}".format(VERSION),
                                     font=_ui(13, "bold"), text_color=theme.ACCENT, height=18)
        self._version.pack(anchor="w")
        return brand

    def _build_day_card(self, parent) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, corner_radius=theme.RADIUS, fg_color=theme.BG)
        self._day_big = ctk.CTkLabel(card, text="", font=_ui(24, "bold"),
                                     text_color=theme.TEXT, anchor="w")
        self._day_big.pack(fill="x", padx=16, pady=(12, 0))
        self._day_small = ctk.CTkLabel(card, text="", font=_si(13),
                                       text_color=theme.MUTED, anchor="w")
        self._day_small.pack(fill="x", padx=16, pady=(0, 12))
        return card

    def _build_file_buttons(self, parent) -> ctk.CTkFrame:
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid_columnconfigure((0, 1), weight=1, uniform="files")
        self._open_pdf = self._quiet_button(box, "Open PDF", self._show_pdf)
        self._open_pdf.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self._quiet_button(box, "Open folder", self._show_folder).grid(
            row=0, column=1, sticky="ew", padx=(5, 0))
        self._again = self._quiet_button(box, "Make the saved sheet's PDF again", self._reprint)
        self._again.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        return box

    def _build_footer(self, parent) -> ctk.CTkFrame:
        foot = ctk.CTkFrame(parent, fg_color="transparent")
        foot.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(foot, text="Sheet code  {}".format(self.cfg.sheet_code), font=_ui(12),
                     text_color=theme.MUTED).grid(row=0, column=0, sticky="w")
        self._mode = ctk.CTkButton(
            foot, text="", command=self._flip_mode, width=86, height=26, corner_radius=8,
            font=_ui(12), fg_color="transparent", hover_color=theme.SURFACE_ALT,
            text_color=theme.MUTED,
        )
        self._mode.grid(row=0, column=1, sticky="e")
        self._name_mode_button()
        ctk.CTkButton(
            foot, text="Check for updates", command=lambda: self._updates.check(asked=True),
            width=120, height=26, corner_radius=8, font=_ui(12), fg_color="transparent",
            hover_color=theme.SURFACE_ALT, text_color=theme.ACCENT,
        ).grid(row=1, column=1, sticky="e")
        return foot

    def _build_main(self) -> None:
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=28, pady=24)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(3, weight=1)

        head = ctk.CTkFrame(main, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew")
        self._tabs = {name: self._tab(head, name) for name in _TABS}
        self._chip = ctk.CTkLabel(head, text="", font=_ui(13, "bold"), corner_radius=13,
                                  height=28, padx=14)
        self._chip.pack(side="right")

        self._updates = UpdateBar(main, self.cfg, is_busy=lambda: self._busy,
                                  close_window=self.destroy)
        self._updates.grid(row=1, column=0, sticky="ew", pady=(16, 0))
        self._updates.grid_remove()

        self._history = HistoryView(main, self.cfg, open_day=self._open_saved_day,
                                    today=lambda: session.today(self.cfg))
        self._history.grid(row=2, column=0, rowspan=2, sticky="nsew", pady=(16, 0))
        self._history.grid_remove()

        self._messages = ctk.CTkScrollableFrame(
            main, height=118, corner_radius=theme.RADIUS, fg_color=theme.SURFACE,
            scrollbar_button_color=theme.LINE, scrollbar_button_hover_color=theme.MUTED,
        )
        self._messages.grid_columnconfigure(1, weight=1)
        self._messages.bind("<Configure>", self._wrap_messages)

        self._list = ctk.CTkScrollableFrame(
            main, corner_radius=theme.RADIUS, fg_color=theme.SURFACE,
            scrollbar_button_color=theme.LINE, scrollbar_button_hover_color=theme.MUTED,
        )
        self._list.grid(row=3, column=0, sticky="nsew", pady=(16, 0))
        self._show_tab(_TABS[0])

    def _tab(self, head, name: str) -> ctk.CTkButton:
        """A heading that is also a tab: the one on show is dark, the other grey."""
        tab = ctk.CTkButton(
            head, text=name, command=lambda: self._show_tab(name), width=0, height=36,
            corner_radius=8, font=_ui(26, "bold"), fg_color="transparent",
            hover_color=theme.SURFACE_ALT, text_color=theme.MUTED,
        )
        tab.pack(side="left", padx=(0, 6))
        return tab

    def _show_tab(self, name: str) -> None:
        for tab_name, tab in self._tabs.items():
            tab.configure(text_color=theme.TEXT if tab_name == name else theme.MUTED)
        if name == _TABS[1]:
            self._chip.pack_forget()
            self._messages.grid_remove()
            self._list.grid_remove()
            self._history.grid()
            self._history.refresh()
            return
        self._history.grid_remove()
        self._chip.pack(side="right")
        self._list.grid()
        if self._messages_shown:
            self._messages.grid()

    def _open_saved_day(self, day: date) -> None:
        """Open a day from the History tab on the Results tab."""
        if self._busy:
            self._progress.configure(text="Wait for the current run to finish first.",
                                     text_color=theme.WARN)
            return
        self._days.set(_DAY_CHOICES[2])
        self._date_entry.grid()
        self._date_entry.delete(0, "end")
        self._date_entry.insert(0, day.isoformat())
        self._show_day(day)
        self._show_tab(_TABS[0])

    # ---- small parts ----------------------------------------------

    def _caption(self, parent, text: str) -> ctk.CTkLabel:
        return ctk.CTkLabel(parent, text=text, font=_ui(11, "bold"), text_color=theme.MUTED,
                            height=14)

    def _switch(self, parent, text: str, *, on: bool) -> ctk.CTkSwitch:
        switch = ctk.CTkSwitch(
            parent, text=text, font=_ui(13), text_color=theme.TEXT, switch_width=38,
            switch_height=20, corner_radius=10, border_width=3, button_length=0,
            fg_color=theme.SWITCH_OFF, progress_color=theme.ACCENT,
            button_color=theme.TEXT, button_hover_color=theme.TEXT,
        )
        if on:
            switch.select()
        return switch

    def _quiet_button(self, parent, text: str, command) -> ctk.CTkButton:
        return ctk.CTkButton(
            parent, text=text, command=command, height=38, corner_radius=10, font=_ui(13),
            fg_color=theme.SURFACE_ALT, hover_color=theme.LINE, text_color=theme.TEXT,
            text_color_disabled=theme.MUTED,
        )

    def _set_chip(self, text: str, colour=theme.MUTED, soft=theme.SURFACE_ALT) -> None:
        self._chip.configure(text=text, text_color=colour, fg_color=soft)

    # ================================================================
    # choosing the day
    # ================================================================

    def _choose_day(self, choice: str) -> None:
        today = session.today(self.cfg)
        if choice == _DAY_CHOICES[2]:
            self._date_entry.grid()
            self._date_entry.delete(0, "end")
            self._date_entry.insert(0, self._day.isoformat())
            self._date_entry.focus_set()
            return
        self._date_entry.grid_remove()
        self._show_day(today if choice == _DAY_CHOICES[0] else today - timedelta(days=1))

    def _typed_date(self) -> bool:
        """Take the date typed for "Other day".  False if it is not a date."""
        # The box also reports when the keyboard leaves it - which happens as
        # "Today" is pressed, and must not put the typed day back.
        if self._busy or self._days.get() != _DAY_CHOICES[2]:
            return True
        typed = self._date_entry.get().strip()
        try:
            day = date.fromisoformat(typed)
        except ValueError:
            problem = ("'{}' is not a date. Write it like 2026-08-24.".format(typed)
                       if typed else "Type the date first, like 2026-08-24.")
            self._progress.configure(text=problem, text_color=theme.BAD)
            return False
        if day != self._day:
            self._show_day(day)
        return True

    def _show_day(self, day: date) -> None:
        """Point the window at a day, and show its saved sheet if there is one."""
        self._day = day
        self._day_big.configure(text=day.isoformat())
        self._day_small.configure(text=render._sinhala_date(day, self.cfg))
        self._progress.configure(text="", text_color=theme.MUTED)
        self._show_messages([], [])

        try:
            saved = store.load_sheet(day)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("could not read the saved sheet for %s: %s", day.isoformat(), exc)
            saved, damaged = None, True
        else:
            damaged = False
        self._saved = saved is not None
        self._set_pdf(session.pdf_path(self.cfg, day) if saved else None)
        self._again.configure(state="normal" if saved else "disabled")
        if saved:
            self._show_rows(session.table_rows(saved, self.cfg))
            self._set_chip("Saved sheet")
        elif damaged:
            self._show_empty("The saved sheet for this day is damaged and could not be read."
                             "\nPress “Get results” to read the two websites again.")
            self._set_chip("Saved sheet damaged", theme.WARN, theme.WARN_SOFT)
        else:
            self._show_empty("No sheet for this day yet.\nPress “Get results” to read the "
                             "two websites.")
            self._set_chip("Ready")

    # ================================================================
    # the results list
    # ================================================================

    def _clear_list(self) -> None:
        for child in self._list.winfo_children():
            child.destroy()

    def _show_empty(self, text: str) -> None:
        self._clear_list()
        self._has_rows = False
        ctk.CTkLabel(self._list, text=text, font=_ui(14), text_color=theme.MUTED,
                     justify="center").pack(pady=120)

    def _show_rows(self, rows: list) -> None:
        self._clear_list()
        self._has_rows = True
        for index, row in enumerate(rows):
            if index:
                ctk.CTkFrame(self._list, height=1, fg_color=theme.LINE).pack(fill="x", padx=18)
            self._add_row(row)

    def _add_row(self, row: session.Row) -> None:
        line = ctk.CTkFrame(self._list, fg_color="transparent")
        line.pack(fill="x", padx=18, pady=7)
        line.grid_columnconfigure(0, minsize=190)
        line.grid_columnconfigure(1, weight=1)

        name = ctk.CTkFrame(line, fg_color="transparent")
        name.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(name, text=row.name_si, font=_si(16, "bold"), text_color=theme.TEXT,
                     height=24, anchor="w").pack(anchor="w")
        ctk.CTkLabel(name, text="{}  ·  {}".format(row.source, row.draw_no), font=_ui(11),
                     text_color=theme.MUTED, height=14, anchor="w").pack(anchor="w")

        numbers = ctk.CTkFrame(line, fg_color="transparent")
        numbers.grid(row=0, column=1, sticky="w", padx=(8, 8))
        main_text = "    /    ".join("    ".join(tier) for tier in row.tiers)
        ctk.CTkLabel(numbers, text=main_text, font=_ui(20, "bold"), text_color=theme.TEXT,
                     height=26, anchor="w").pack(anchor="w")
        if row.small:
            self._add_small(numbers, row)

        extras = ctk.CTkFrame(line, fg_color="transparent")
        extras.grid(row=0, column=2, sticky="e")
        for kind, text in row.extras:
            self._extra_chip(extras, kind, text).pack(side="left", padx=(6, 0))

    def _add_small(self, parent, row: session.Row) -> None:
        small = ctk.CTkFrame(parent, fg_color="transparent")
        small.pack(anchor="w")
        if row.small_named:
            self._add_named(small, row)
            return
        lines = session.small_lines(row)
        text = "\n".join(
            "          ".join(
                ("{}  –  ".format(label) if label else "") + "  ".join(items)
                for label, items in line
            )
            for line in lines
        )
        ctk.CTkLabel(small, text=text, font=_ui(12, "bold"), text_color=theme.TEXT,
                     height=16 * len(lines), anchor="w", justify="left").pack(side="left")
        if row.small_from == "manual":
            ctk.CTkLabel(small, text="typed in by hand", font=_ui(11), height=16,
                         text_color=theme.ACCENT).pack(side="left", padx=(12, 0))

    def _add_named(self, parent, row: session.Row) -> None:
        """Each small number on a line of its own, after its name."""
        for at, (label, items) in enumerate(row.small):
            ctk.CTkLabel(parent, text=label, font=_ui(12), text_color=theme.MUTED, height=17,
                         anchor="w").grid(row=at, column=0, sticky="w", padx=(0, 14))
            ctk.CTkLabel(parent, text="  ".join(items), font=_ui(12, "bold"), height=17,
                         text_color=theme.TEXT, anchor="w").grid(row=at, column=1, sticky="w")
        if row.small_from == "manual":
            ctk.CTkLabel(parent, text="typed in by hand", font=_ui(11), height=16,
                         text_color=theme.ACCENT).grid(row=len(row.small), column=0, sticky="w")

    def _extra_chip(self, parent, kind: str, text: str) -> ctk.CTkLabel:
        if kind == "zodiac":
            return ctk.CTkLabel(parent, text=text, font=_si(13, "bold"), height=32,
                                corner_radius=10, padx=12, text_color=theme.TEXT,
                                fg_color=theme.SURFACE_ALT)
        if kind == "super":
            return ctk.CTkLabel(parent, text=text, font=_ui(16, "bold"), height=34, width=40,
                                corner_radius=10, text_color=theme.SURFACE, fg_color=theme.TEXT)
        return ctk.CTkLabel(parent, text=text, font=_ui(17, "bold"), height=34, width=40,
                            corner_radius=10, text_color=theme.ACCENT,
                            fg_color=theme.ACCENT_SOFT)

    # ================================================================
    # messages
    # ================================================================

    def _show_messages(self, problems: list, warnings: list, note: str = "") -> None:
        for child in self._messages.winfo_children():
            child.destroy()
        self._message_labels = []
        lines = [(theme.TEXT, note)] if note else []
        lines += [(theme.BAD, for_window(text)) for text in problems]
        lines += [(theme.WARN, text) for text in warnings]
        if not lines:
            self._messages.grid_remove()
            self._messages_shown = False
            return
        if len(lines) > _MAX_MESSAGES:
            left_out = len(lines) - _MAX_MESSAGES
            lines = lines[:_MAX_MESSAGES] + [
                (theme.MUTED, "and {} more - see the logs folder".format(left_out))]
        for index, (colour, text) in enumerate(lines):
            ctk.CTkLabel(self._messages, text="●", font=_ui(9), text_color=colour,
                         width=14, height=20).grid(row=index, column=0, sticky="n", pady=3)
            label = ctk.CTkLabel(self._messages, text=text, font=_ui(13), anchor="w",
                                 justify="left", text_color=theme.TEXT)
            label.grid(row=index, column=1, sticky="w", padx=(8, 0), pady=3)
            self._message_labels.append(label)
        self._messages.configure(height=min(132, 34 * len(lines)))
        # Kept as a flag: a scrollable frame cannot be asked whether it is
        # shown (it reports its inner canvas, never "grid").
        self._messages_shown = True
        self._messages.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        if self._history.winfo_manager() == "grid":     # the History tab is on show
            self._messages.grid_remove()
        self._wrap_messages()

    def _wrap_messages(self, _event=None) -> None:
        """Keep long messages inside the card as the window is resized."""
        scale = ctk.ScalingTracker.get_window_scaling(self)
        width = max(260, int(self._messages.winfo_width() / scale) - 60)
        for label in self._message_labels:
            label.configure(wraplength=width)

    # ================================================================
    # running
    # ================================================================

    def _start_or_stop(self) -> None:
        if self._busy:
            self._stop.set()
            self._progress.configure(text="Stopping after this step…")
            return
        # A date that cannot be read must not start a run for some other day.
        if self._days.get() == _DAY_CHOICES[2] and not self._typed_date():
            return
        self._begin("Reading nlb.lk and dlb.lk…")
        self._show_messages([], [])
        if not self._has_rows:
            self._show_empty("Reading the two websites…\nThis takes about half a minute.")
        attempts = int(self.cfg.retry.get("attempts", 1)) if self._wait.get() else 1
        wait = int(self.cfg.retry.get("wait_seconds", 120))
        self._work(self._fetch, self._day, attempts, wait)

    def _begin(self, text: str) -> None:
        self._busy = True
        self._stop.clear()
        # The day stays put while a run is on, so its result cannot arrive
        # under another day's name.
        for control in (self._days, self._date_entry, self._again):
            control.configure(state="disabled")
        self._go.configure(text="Stop", fg_color=theme.SURFACE_ALT, hover_color=theme.LINE,
                           text_color=theme.TEXT)
        self._set_chip("Working…", theme.ACCENT, theme.ACCENT_SOFT)
        self._progress.configure(text=text, text_color=theme.MUTED)
        self._bar.pack(fill="x", side="top")
        self._bar.start()

    def _end(self) -> None:
        self._busy = False
        self._days.configure(state="normal")
        self._date_entry.configure(state="normal")
        self._again.configure(state="normal" if self._saved else "disabled")
        self._bar.stop()
        self._bar.pack_forget()
        self._progress.configure(text="")
        self._go.configure(text="Get results", fg_color=theme.ACCENT,
                           hover_color=theme.ACCENT_HOVER, text_color=theme.ON_ACCENT)

    def _work(self, job, *args) -> None:
        threading.Thread(target=job, args=args, daemon=True).start()

    def _sleep(self, seconds: float) -> None:
        """Wait between tries, but give up at once when Stop is pressed."""
        if self._stop.wait(seconds):
            raise session.Cancelled()

    # ---- on the second thread: nothing here may touch the window ---

    def _fetch(self, day: date, attempts: int, wait: int) -> None:
        try:
            fetched = session.fetch_until_published(
                self.cfg, day, attempts=attempts, wait=wait, sleep=self._sleep)
            if self._stop.is_set():
                raise session.Cancelled()
        except session.Cancelled:
            self._events.put(("stopped",))
            return
        except sitewatch.SiteChanged as exc:
            self._events.put(("site_changed", exc))
            return
        except Exception as exc:  # noqa: BLE001 - shown to the person, and logged
            log.exception("the run failed")
            self._events.put(("failed", "{}: {}".format(type(exc).__name__, exc)))
            return
        self._publish(fetched)

    def _publish(self, fetched: session.Fetched) -> None:
        made, problem = None, ""
        if fetched.report.ok:
            try:
                made = session.publish(self.cfg, fetched)
            except Exception as exc:  # noqa: BLE001
                log.exception("the PDF could not be made")
                problem = "The PDF could not be made. {}: {}".format(type(exc).__name__, exc)
        self._events.put(("done", fetched, made, problem))

    def _print_again(self, day: date) -> None:
        try:
            made = session.reprint(self.cfg, day)
        except Exception as exc:  # noqa: BLE001
            log.exception("the saved sheet could not be printed again")
            self._events.put(("failed", "{}: {}".format(type(exc).__name__, exc)))
            return
        self._events.put(("reprinted", made))

    # ---- back on the window's own thread ---------------------------

    def _drain(self) -> None:
        """Deal with what the second thread has sent.  Whatever goes wrong
        with one message, the next look is always booked - otherwise the
        window would sit at "Working…" for ever."""
        try:
            while True:
                event = self._events.get_nowait()
                try:
                    self._handle(event)
                except Exception:  # noqa: BLE001
                    log.exception("the window could not show a result")
        except queue.Empty:
            pass
        finally:
            self.after(_POLL_MS, self._drain)

    def _handle(self, event: tuple) -> None:
        kind = event[0]
        if kind == "log":
            text = progress_text(event[1], event[2])
            if text and self._busy:
                self._progress.configure(text=text)
        elif kind == "stopped":
            self._end()
            self._set_chip("Stopped")
        elif kind == "failed":
            self._end()
            self._set_chip("Could not finish", theme.BAD, theme.BAD_SOFT)
            self._show_messages(
                [event[1]], [],
                note="Nothing was printed. If a website did not answer, wait a minute and "
                     "press “Get results” again.")
        elif kind == "site_changed":
            self._end()
            self._site_changed(event[1])
        elif kind == "reprinted":
            self._end()
            self._set_pdf(event[1])
            if self._pdf is None:
                self._set_chip("No saved sheet for this day", theme.WARN, theme.WARN_SOFT)
                return
            self._set_chip("PDF made again", theme.GOOD, theme.GOOD_SOFT)
            self._open_if_wanted()
        elif kind == "done":
            self._end()
            self._finished(event[1], event[2], event[3])

    def _finished(self, fetched: session.Fetched, made: Path | None, problem: str) -> None:
        self._show_rows(session.table_rows(fetched.sheet, self.cfg))
        report = fetched.report
        if made:
            self._set_pdf(made)
            self._saved = True
            self._again.configure(state="normal")
            self._set_chip("All checks passed  ·  PDF ready", theme.GOOD, theme.GOOD_SOFT)
            self._show_messages([], report.warnings)
            self._open_if_wanted()
            return
        if problem:
            self._set_chip("PDF not made", theme.BAD, theme.BAD_SOFT)
            self._show_messages([problem], report.warnings)
            return
        if fetched.not_published:
            self._set_chip("Not published yet", theme.WARN, theme.WARN_SOFT)
            self._show_messages(
                report.errors, report.warnings,
                note="The websites are not showing {} yet, so nothing was printed. Try "
                     "again later, or switch on “Keep trying until published”.".format(
                         fetched.target.isoformat()))
            return
        if self._ask_for_specials(fetched):
            return
        self._show_problems(fetched)

    def _site_changed(self, problem: sitewatch.SiteChanged) -> None:
        """A website sent a page that could not be read.  Said apart from a
        site that did not answer, because the cure is an update, not a retry -
        so an update check is made straight away."""
        if problem.confirmed:
            self._set_chip("{} has changed".format(problem.site), theme.BAD, theme.BAD_SOFT)
        else:
            self._set_chip("{} not recognised".format(problem.site), theme.WARN, theme.WARN_SOFT)
        self._show_messages([str(problem)], [])
        self._updates.check(asked=False)

    def _show_problems(self, fetched: session.Fetched) -> None:
        count = len(fetched.report.errors)
        self._set_chip("{} problem{}  ·  nothing printed".format(count, "" if count == 1 else "s"),
                       theme.BAD, theme.BAD_SOFT)
        _, wrong_picture = session.unread_specials(fetched.sheet)
        extra = [
            "{} draw {}: the picture dlb.lk has linked is not this draw's ({}). Nothing can "
            "be typed in from it. Try again later, once the site has put the right picture "
            "up.".format(d.name_en or d.key, d.draw_no, d.bonus_reason)
            for d in wrong_picture
        ]
        self._show_messages(
            fetched.report.errors + extra, fetched.report.warnings,
            note="A sheet that cannot be fully checked is not printed.")

    def _ask_for_specials(self, fetched: session.Fetched) -> bool:
        """Offer to type in each special number that could not be read.
        Returns True if one was entered and the sheet is being finished."""
        if not self._may_ask:
            return False
        askable, _ = session.unread_specials(fetched.sheet)
        askable += [d for d in fetched.sheet.draws
                    if d.bonus_missing and not d.bonus and d not in askable]
        entered = False
        for draw in askable:
            wants = session.wanted_digits(self.cfg, draw.key)
            if not wants:
                continue
            dialog = SpecialNumberDialog(
                self, draw, wants, session.describe(fetched.target),
                paths.special_graphic(fetched.target, draw.key), self._icon)
            self.wait_window(dialog)
            if not dialog.value:
                continue
            try:
                fetched = session.enter_special(self.cfg, fetched, draw.key, dialog.value)
            except Exception as exc:  # noqa: BLE001
                log.exception("the typed number could not be saved")
                self._events.put(("failed", "{}: {}".format(type(exc).__name__, exc)))
                return True
            entered = True
        if not entered:
            return False
        self._show_rows(session.table_rows(fetched.sheet, self.cfg))
        if not fetched.report.ok:
            self._show_problems(fetched)
            return True
        self._begin("Making the PDF…")
        self._work(self._publish, fetched)
        return True

    # ================================================================
    # the buttons at the bottom
    # ================================================================

    def _set_pdf(self, made: Path | None) -> None:
        self._pdf = made if made and made.exists() else None
        self._open_pdf.configure(state="normal" if self._pdf else "disabled")

    def _open_if_wanted(self) -> None:
        if self._open.get():
            self._show_pdf()

    def _show_pdf(self) -> None:
        if self._pdf and self._pdf.exists():
            self._open_in_windows(self._pdf)

    def _show_folder(self) -> None:
        self.cfg.output_dir.mkdir(parents=True, exist_ok=True)
        self._open_in_windows(self.cfg.output_dir)

    def _open_in_windows(self, target: Path) -> None:
        """Open a file or folder the way a double-click would.  A PC with no
        PDF viewer refuses; the sheet is made all the same, so say where."""
        try:
            os.startfile(str(target))  # noqa: S606 - the person asked to see it
        except OSError as exc:
            log.warning("could not open %s: %s", target, exc)
            self._progress.configure(
                text="Windows could not open it. It is here: {}".format(target),
                text_color=theme.WARN)

    def _reprint(self) -> None:
        if self._busy:
            return
        self._begin("Making the PDF…")
        self._work(self._print_again, self._day)

    def _flip_mode(self) -> None:
        ctk.set_appearance_mode("light" if ctk.get_appearance_mode() == "Dark" else "dark")
        self._name_mode_button()

    def _name_mode_button(self) -> None:
        dark = ctk.get_appearance_mode() == "Dark"
        self._mode.configure(text="Light mode" if dark else "Dark mode")


if __name__ == "__main__":
    from .gui_main import main as _main

    raise SystemExit(_main())
