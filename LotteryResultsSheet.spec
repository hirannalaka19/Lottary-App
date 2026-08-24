# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe for LotteryResultsSheet.exe.

Two things need collecting by hand:
  * rapidocr_onnxruntime ships the text-recognition models as data files,
  * tzdata carries the time zone database, which Windows does not have,
    and without it "Asia/Colombo" cannot be resolved.
"""
from PyInstaller.utils.hooks import collect_all, collect_data_files

datas, binaries, hiddenimports = [], [], []

for package in ("rapidocr_onnxruntime", "onnxruntime"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h

datas += collect_data_files("tzdata", include_py_files=True)
hiddenimports += ["tzdata", "zoneinfo"]

a = Analysis(
    ["app_entry.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LotteryResultsSheet",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="LotteryResultsSheet",
)
