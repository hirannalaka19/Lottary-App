"""The window that asks for a special number the reader could not read."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import customtkinter as ctk
from PIL import Image

from . import session, theme
from .models import Draw

_PICTURE_WIDTH = 560
_ORDINAL = ("First", "Second", "Third", "Fourth")


def _font(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=theme.FONT_UI, size=size, weight=weight)


class SpecialNumberDialog(ctk.CTkToplevel):
    """Shows the picture and takes the number, typed twice.

    The operator is not told what the reader thought it saw.  Every failure
    so far has been a digit the reader was unsure of, and a person primed
    with a guess tends to see the guess.  They must read the picture.

    After the window closes, ``value`` holds the digits in the form they are
    stored ("94150", or "615749+94299"), or None if it was skipped.
    """

    def __init__(self, master, draw: Draw, wants: Sequence[int], day_text: str,
                 picture: Path | None, icon: Path | None = None):
        super().__init__(master, fg_color=theme.SURFACE)
        self.value: str | None = None
        self._draw = draw
        self._wants = list(wants)
        self._first: list[ctk.CTkEntry] = []
        self._again: list[ctk.CTkEntry] = []
        self._draw_no: ctk.CTkEntry | None = None

        self.title("{} - special number".format(draw.name_en or draw.key))
        self.resizable(False, False)
        if icon and icon.exists():
            # customtkinter puts its own icon on a new window a moment after
            # it opens, so ours has to go on after that.
            self.after(250, lambda: self.iconbitmap(str(icon)))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(padx=28, pady=24)

        ctk.CTkLabel(
            body, text="{}  ·  draw {}".format(draw.name_en or draw.key, draw.draw_no),
            font=_font(20, "bold"), text_color=theme.TEXT, anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            body, anchor="w", justify="left", wraplength=_PICTURE_WIDTH,
            font=_font(13), text_color=theme.MUTED,
            text="The special number for {} is published only as a picture, and it could "
                 "not be read with certainty. Read it from the picture and type it "
                 "below.".format(day_text),
        ).pack(fill="x", pady=(4, 14))

        self._show_picture(body, picture)
        self._build_fields(body)

        self._problem = ctk.CTkLabel(
            body, text="", anchor="w", justify="left", wraplength=_PICTURE_WIDTH,
            font=_font(13), text_color=theme.BAD,
        )
        self._problem.pack(fill="x", pady=(10, 0))

        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(fill="x", pady=(14, 0))
        ctk.CTkButton(
            buttons, text="Save number", command=self._save, height=40, width=150,
            corner_radius=10, font=_font(14, "bold"), fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER, text_color=theme.ON_ACCENT,
        ).pack(side="right")
        ctk.CTkButton(
            buttons, text="Skip", command=self.destroy, height=40, width=90,
            corner_radius=10, font=_font(14), fg_color=theme.SURFACE_ALT,
            hover_color=theme.LINE, text_color=theme.TEXT,
        ).pack(side="right", padx=(0, 10))
        ctk.CTkLabel(
            buttons, text="Skipped, the sheet is not printed.", font=_font(12),
            text_color=theme.MUTED,
        ).pack(side="left")

        self.bind("<Return>", lambda _event: self._save())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.transient(master)
        self.after(120, self._take_focus)

    # ---- building --------------------------------------------------

    def _show_picture(self, body, picture: Path | None) -> None:
        image = None
        if picture and picture.exists():
            try:
                with Image.open(picture) as opened:
                    image = opened.convert("RGB")
            except OSError:
                image = None
        if image is None:
            ctk.CTkLabel(
                body, anchor="w", justify="left", wraplength=_PICTURE_WIDTH,
                font=_font(13), text_color=theme.WARN,
                text="The picture is not saved on this computer. Open dlb.lk, press the "
                     "special-draw icon beside {}, and read the number there.".format(
                         self._draw.name_en or self._draw.key),
            ).pack(fill="x", pady=(0, 6))
            return
        height = round(_PICTURE_WIDTH * image.height / image.width)
        shown = ctk.CTkImage(light_image=image, dark_image=image, size=(_PICTURE_WIDTH, height))
        ctk.CTkLabel(body, text="", image=shown).pack()

    def _entry(self, parent, width: int = 150) -> ctk.CTkEntry:
        return ctk.CTkEntry(
            parent, width=width, height=40, corner_radius=10, border_width=1,
            border_color=theme.LINE, fg_color=theme.SURFACE_ALT, text_color=theme.TEXT,
            font=_font(18, "bold"), justify="center",
        )

    def _caption(self, parent, text: str) -> ctk.CTkLabel:
        return ctk.CTkLabel(parent, text=text, font=_font(13), text_color=theme.TEXT, anchor="w")

    def _build_fields(self, body) -> None:
        grid = ctk.CTkFrame(body, fg_color="transparent")
        grid.pack(fill="x", pady=(16, 0))
        grid.grid_columnconfigure(0, weight=1)
        row = 0

        # When the reader could not read the picture's own draw number and
        # date, the person is asked for the draw number first: the site has
        # been known to link the previous day's picture.
        if not self._draw.bonus_checked:
            self._caption(grid, "Draw number on the picture (the small box)").grid(
                row=row, column=0, sticky="w", pady=4)
            self._draw_no = self._entry(grid)
            self._draw_no.grid(row=row, column=1, padx=(12, 0), pady=4)
            row += 1
        else:
            ctk.CTkLabel(
                grid, anchor="w", font=_font(13), text_color=theme.GOOD,
                text="The picture's date and draw number ({}) were checked and are "
                     "right.".format(self._draw.draw_no),
            ).grid(row=row, column=0, columnspan=3, sticky="w", pady=(0, 6))
            row += 1

        for index, want in enumerate(self._wants):
            which = "The {} digits".format(want)
            if len(self._wants) > 1:
                name = _ORDINAL[index] if index < len(_ORDINAL) else "Next"
                which = "{} number, top to bottom - {} digits".format(name, want)
            self._caption(grid, which).grid(row=row, column=0, sticky="w", pady=4)
            first = self._entry(grid)
            first.grid(row=row, column=1, padx=(12, 0), pady=4)
            again = self._entry(grid)
            again.grid(row=row, column=2, padx=(8, 0), pady=4)
            # Typed twice, and the first is hidden once it is left, so the
            # second is read from the picture and not copied from beside it.
            first.bind("<FocusOut>", lambda _event, box=first: box.configure(show="•"))
            first.bind("<FocusIn>", lambda _event, box=first: box.configure(show=""))
            self._first.append(first)
            self._again.append(again)
            row += 1
        ctk.CTkLabel(
            grid, text="type it", font=_font(11), text_color=theme.MUTED,
        ).grid(row=row, column=1, padx=(12, 0))
        ctk.CTkLabel(
            grid, text="and once more", font=_font(11), text_color=theme.MUTED,
        ).grid(row=row, column=2, padx=(8, 0))

    # ---- behaviour -------------------------------------------------

    def _take_focus(self) -> None:
        self.lift()
        self.grab_set()
        (self._draw_no or self._first[0]).focus_set()

    def _save(self) -> None:
        value, problem = session.check_typed(
            self._draw,
            self._wants,
            self._draw_no.get() if self._draw_no else "",
            [box.get() for box in self._first],
            [box.get() for box in self._again],
        )
        if value is None:
            self._problem.configure(text=problem)
            return
        self.value = value
        self.destroy()
