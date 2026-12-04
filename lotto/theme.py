"""The window's name, colours and type - one place, so everything matches.

The colours come from the logo (tools/make_logo.py): its ink, its fox orange
and its cream.  Each pair is (light mode, dark mode); the window follows
whichever Windows is set to.
"""
from __future__ import annotations

APP_NAME = "FoX Lottary"
APP_TAGLINE = "Daily results sheet"
APP_ID = "FoX.Lottary.ResultsSheet"     # groups the window under its own taskbar icon

# Surfaces
BG = ("#F6F3EE", "#0F1013")             # behind everything
SURFACE = ("#FFFFFF", "#17191E")        # panels and cards
SURFACE_ALT = ("#F3EFE8", "#20232A")    # quiet buttons, entry fields
LINE = ("#ECE7DF", "#262930")           # hairlines
SWITCH_OFF = ("#D3CCC1", "#3B3F48")     # a switch that is off still has to be seen

# Text
TEXT = ("#15171C", "#F4F0EA")
MUTED = ("#7B7F86", "#8D929B")

# The one accent: the fox's orange
ACCENT = ("#F26B1D", "#F57A30")
ACCENT_HOVER = ("#D95A10", "#FF8D4A")
ACCENT_SOFT = ("#FDEADB", "#3A2414")
ON_ACCENT = "#FFFFFF"

# States
GOOD = ("#17895A", "#3CCB8C")
GOOD_SOFT = ("#DFF3E9", "#143326")
BAD = ("#C9382B", "#FF6B5E")
BAD_SOFT = ("#FBE4E1", "#3A1A17")
WARN = ("#A66A12", "#F0B24A")
WARN_SOFT = ("#FBF0D9", "#3A2E14")

FONT_UI = "Segoe UI"
FONT_SI = "Nirmala UI"                  # Windows' Sinhala face; its Latin matches Segoe UI

RADIUS = 14
