# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe for the two programs in the dist folder, LotteryResultsSheet.

  FoX Lottary.exe           the window - what gets double-clicked
  LotteryResultsSheet.exe   the console program - the scheduled task and
                            the "fix" / "reprint" commands use it

Both share one _internal folder, so the second costs almost nothing.

Three things need collecting by hand:
  * rapidocr_onnxruntime ships the text-recognition models as data files,
  * tzdata carries the time zone database, which Windows does not have,
    and without it "Asia/Colombo" cannot be resolved,
  * customtkinter draws the window from theme files it ships as data.
"""
from PyInstaller.utils.hooks import collect_all, collect_data_files

ICON = "assets/logo/fox.ico"

datas, binaries, hiddenimports = [], [], []

for package in ("rapidocr_onnxruntime", "onnxruntime"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h

datas += collect_data_files("tzdata", include_py_files=True)
hiddenimports += ["tzdata", "zoneinfo"]

# ---- the console program ---------------------------------------------
a = Analysis(
    ["app_entry.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "customtkinter", "matplotlib", "pytest", "PyInstaller"],
    noarchive=False,
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    [],
    exclude_binaries=True,
    name="LotteryResultsSheet",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=ICON,
)

# ---- the window --------------------------------------------------------
window_datas = datas + collect_data_files("customtkinter") + [
    ("assets/logo/fox.png", "assets/logo"),
    ("assets/logo/fox.ico", "assets/logo"),
]
w = Analysis(
    ["gui_entry.py"],
    pathex=["."],
    binaries=binaries,
    datas=window_datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["matplotlib", "pytest", "PyInstaller"],
    noarchive=False,
)
window = EXE(
    PYZ(w.pure),
    w.scripts,
    [],
    exclude_binaries=True,
    name="FoX Lottary",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # a window, with no black console behind it
    icon=ICON,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    window,
    w.binaries,
    w.datas,
    strip=False,
    upx=False,
    name="LotteryResultsSheet",
)
