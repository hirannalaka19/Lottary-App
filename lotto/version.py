"""Which FoX Lottary this is.

Raise it for every build that is published as an update: the program
compares it with the newest release on GitHub, and the one-file launcher
compares it with the copy already unpacked on a PC so an older file can
never put an older program back.  A date, so the order is plain to see;
a second build on the same day adds ".2".
"""
VERSION = "2026.12.05"
