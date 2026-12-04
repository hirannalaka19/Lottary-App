"""Which FoX Lottary this is.

Raise it for every build that is published as an update: the program
compares it with the newest release on GitHub, and the one-file launcher
compares it with the copy already unpacked on a PC so an older file can
never put an older program back.  Plain numbers: a fix raises the last one
(1.0.1), new features the middle one (1.1.0), a big change the first (2.0.0).
The very first builds were numbered by date (2026.12.05); every plain number
counts as newer than those.
"""
VERSION = "1.0.0"
