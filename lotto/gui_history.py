"""The History tab: the days saved on this PC, and a search through them.

The search answers "when did these numbers last come up?" for the winning
numbers (and letter) of every saved sheet.  Pressing Open on a day shows
that day's sheet on the Results tab.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date

import customtkinter as ctk

from . import config, history, render, theme
from .gui_support import si_font, ui_font

log = logging.getLogger(__name__)

_ALL = "All lotteries"
_MAX_ROWS = 120             # drawing many hundreds of rows makes the window sluggish


class HistoryView(ctk.CTkFrame):
    """Shows the saved days, or what a search found in them."""

    def __init__(self, master, cfg: config.Config, open_day: Callable[[date], None],
                 today: Callable[[], date]):
        super().__init__(master, fg_color="transparent")
        self.cfg = cfg
        self._open_day = open_day
        self._today = today
        self._names = {s.get("name_en") or s["match"]: s["key"] for s in cfg.lotteries}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._build_search().grid(row=0, column=0, sticky="ew")
        self._summary = ctk.CTkLabel(self, text="", font=ui_font(13), text_color=theme.MUTED,
                                     anchor="w", justify="left")
        self._summary.grid(row=1, column=0, sticky="ew", padx=6, pady=(12, 0))
        self._list = ctk.CTkScrollableFrame(
            self, corner_radius=theme.RADIUS, fg_color=theme.SURFACE,
            scrollbar_button_color=theme.LINE, scrollbar_button_hover_color=theme.MUTED,
        )
        self._list.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        self.bind("<Configure>", self._wrap)

    # ---- building --------------------------------------------------

    def _build_search(self) -> ctk.CTkFrame:
        card = ctk.CTkFrame(self, corner_radius=theme.RADIUS, fg_color=theme.SURFACE)
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(card, text="FIND NUMBERS", font=ui_font(11, "bold"),
                     text_color=theme.MUTED, height=14).grid(
            row=0, column=0, columnspan=4, sticky="w", padx=18, pady=(14, 6))
        self._query = ctk.CTkEntry(
            card, height=40, corner_radius=10, border_width=1, border_color=theme.LINE,
            fg_color=theme.SURFACE_ALT, text_color=theme.TEXT, font=ui_font(15),
            placeholder_text="Numbers, like 07 18 - add a letter if you want one",
        )
        self._query.grid(row=1, column=0, sticky="ew", padx=(18, 8), pady=(0, 16))
        self._query.bind("<Return>", lambda _event: self.search())
        self._lottery = ctk.CTkOptionMenu(
            card, values=[_ALL] + list(self._names), height=40, width=210, corner_radius=10,
            font=ui_font(13), dropdown_font=ui_font(13), fg_color=theme.SURFACE_ALT,
            button_color=theme.SURFACE_ALT, button_hover_color=theme.LINE,
            text_color=theme.TEXT, dropdown_fg_color=theme.SURFACE,
            dropdown_hover_color=theme.SURFACE_ALT, dropdown_text_color=theme.TEXT,
        )
        self._lottery.grid(row=1, column=1, padx=(0, 8), pady=(0, 16))
        ctk.CTkButton(
            card, text="Search", command=self.search, height=40, width=100, corner_radius=10,
            font=ui_font(14, "bold"), fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER,
            text_color=theme.ON_ACCENT,
        ).grid(row=1, column=2, padx=(0, 8), pady=(0, 16))
        ctk.CTkButton(
            card, text="Clear", command=self.clear, height=40, width=70, corner_radius=10,
            font=ui_font(13), fg_color=theme.SURFACE_ALT, hover_color=theme.LINE,
            text_color=theme.TEXT,
        ).grid(row=1, column=3, padx=(0, 18), pady=(0, 16))
        return card

    # ---- what is shown ---------------------------------------------

    def refresh(self) -> None:
        """Show the list again, as it is now - called each time the tab opens."""
        if self._query.get().strip():
            self.search()
        else:
            self._show_days()

    def clear(self) -> None:
        self._query.delete(0, "end")
        self._lottery.set(_ALL)
        self._show_days()

    def search(self) -> None:
        text = self._query.get()
        if not text.strip():
            self._show_days()
            return
        try:
            query = history.parse_query(text)
        except ValueError as exc:
            self._summary.configure(text=str(exc), text_color=theme.BAD)
            return
        chosen = self._lottery.get()
        key = self._names.get(chosen)
        sheets = history.load_all()
        hits = history.search(sheets, query, key)
        days = [sheet.draw_date for sheet in sheets]
        self._summary.configure(
            text=history.summary(hits, query, days, self._today(), chosen if key else ""),
            text_color=theme.TEXT)
        self._clear_list()
        if not hits:
            self._empty("Nothing found.")
            return
        for index, hit in enumerate(hits[:_MAX_ROWS]):
            self._divider(index)
            self._hit_row(hit, query)
        self._more(len(hits))

    def _show_days(self) -> None:
        days = history.saved_days()
        self._clear_list()
        if not days:
            self._summary.configure(text="", text_color=theme.MUTED)
            self._empty("No sheets are saved on this PC yet.\nEvery sheet that passes its "
                        "checks is kept here.")
            return
        self._summary.configure(
            text="{} saved day{}, newest first. Only days this PC made a sheet for are "
                 "here.".format(len(days), "" if len(days) == 1 else "s"),
            text_color=theme.MUTED)
        for index, day in enumerate(days[:_MAX_ROWS]):
            self._divider(index)
            self._day_row(day)
        self._more(len(days))

    # ---- rows ------------------------------------------------------

    def _clear_list(self) -> None:
        for child in self._list.winfo_children():
            child.destroy()

    def _empty(self, text: str) -> None:
        ctk.CTkLabel(self._list, text=text, font=ui_font(14), text_color=theme.MUTED,
                     justify="center").pack(pady=90)

    def _divider(self, index: int) -> None:
        if index:
            ctk.CTkFrame(self._list, height=1, fg_color=theme.LINE).pack(fill="x", padx=18)

    def _more(self, total: int) -> None:
        if total > _MAX_ROWS:
            ctk.CTkLabel(self._list, text="Showing the newest {} of {}.".format(_MAX_ROWS, total),
                         font=ui_font(12), text_color=theme.MUTED).pack(pady=12)

    def _line(self) -> ctk.CTkFrame:
        line = ctk.CTkFrame(self._list, fg_color="transparent")
        line.pack(fill="x", padx=18, pady=7)
        line.grid_columnconfigure(1, weight=1)
        return line

    def _when(self, line, day: date) -> None:
        when = ctk.CTkFrame(line, fg_color="transparent", width=150)
        when.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(when, text=day.isoformat(), font=ui_font(15, "bold"), text_color=theme.TEXT,
                     height=22, anchor="w").pack(anchor="w")
        ctk.CTkLabel(when, text=render.SI_WEEKDAYS[day.weekday()], font=si_font(12),
                     text_color=theme.MUTED, height=16, anchor="w").pack(anchor="w")

    def _open_button(self, line, day: date) -> None:
        ctk.CTkButton(
            line, text="Open", width=70, height=32, corner_radius=9, font=ui_font(13),
            fg_color=theme.SURFACE_ALT, hover_color=theme.LINE, text_color=theme.TEXT,
            command=lambda: self._open_day(day),
        ).grid(row=0, column=3, sticky="e")

    def _day_row(self, day: date) -> None:
        line = self._line()
        self._when(line, day)
        ago = (self._today() - day).days
        text = {0: "today", 1: "yesterday"}.get(ago, "{} days ago".format(ago))
        ctk.CTkLabel(line, text=text, font=ui_font(13), text_color=theme.MUTED,
                     anchor="w").grid(row=0, column=1, sticky="w", padx=(24, 0))
        self._open_button(line, day)

    def _hit_row(self, hit: history.Hit, query: history.Query) -> None:
        line = self._line()
        self._when(line, hit.day)
        middle = ctk.CTkFrame(line, fg_color="transparent")
        middle.grid(row=0, column=1, sticky="w", padx=(24, 8))
        ctk.CTkLabel(middle, text="{}   {} · {}".format(hit.name_si, hit.source, hit.draw_no),
                     font=si_font(13, "bold"), text_color=theme.TEXT, height=20,
                     anchor="w").pack(anchor="w")
        numbers = ctk.CTkFrame(middle, fg_color="transparent")
        numbers.pack(anchor="w", pady=(4, 0))
        for number in hit.numbers:
            self._number(numbers, number, number.isdigit() and int(number) in query.numbers)
        if hit.letter:
            self._number(numbers, hit.letter, hit.letter.upper() == query.letter)
        self._open_button(line, hit.day)

    def _number(self, parent, text: str, found: bool) -> None:
        ctk.CTkLabel(
            parent, text=text, width=34, height=28, corner_radius=8, font=ui_font(14, "bold"),
            text_color=theme.ON_ACCENT if found else theme.TEXT,
            fg_color=theme.ACCENT if found else theme.SURFACE_ALT,
        ).pack(side="left", padx=(0, 5))

    def _wrap(self, _event=None) -> None:
        scale = ctk.ScalingTracker.get_window_scaling(self)
        self._summary.configure(wraplength=max(300, int(self.winfo_width() / scale) - 20))
