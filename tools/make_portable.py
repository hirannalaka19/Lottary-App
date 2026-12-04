r"""Pack the built program into ONE file: dist\FoX Lottary.exe.

    python tools/make_portable.py

Reads dist\LotteryResultsSheet\ (made by build_exe.bat) and writes the single
file a person carries to another PC and double-clicks.  Nothing is installed
by hand: the first start unpacks the program once into
%LOCALAPPDATA%\FoX Lottary\ and every later start just opens the window.

Why not PyInstaller's own one-file mode: it unpacks all two thousand files
again on every start, which makes every start slow.  Unpacking once keeps
the two-second start.  The small program that does it is
tools\launcher\Launcher.cs, compiled here with the C# compiler that is part
of Windows.

The results, logs and PDFs a PC has collected (data\, logs\, out\) are not
packed, and the launcher leaves them alone when a newer build replaces the
program.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILT = ROOT / "dist" / "LotteryResultsSheet"
ONE_FILE = ROOT / "dist" / "FoX Lottary.exe"
WORK = ROOT / "build" / "portable"
SOURCE = ROOT / "tools" / "launcher" / "Launcher.cs"
LOGO_DIR = ROOT / "assets" / "logo"
VERSION_FILE = ROOT / "lotto" / "version.py"
KEPT_ON_THE_PC = {"data", "logs", "out"}
REFERENCES = (
    "System.dll",
    "System.Drawing.dll",
    "System.Windows.Forms.dll",
    "System.IO.Compression.dll",
    "System.IO.Compression.FileSystem.dll",
)
# Windows refuses paths past 260 characters.  The program is unpacked under
# C:\Users\<name>\AppData\Local\FoX Lottary\, so its own paths must leave
# room for a long user name.
LONGEST_PATH_INSIDE = 170


def compiler() -> Path | None:
    """The C# compiler that ships with Windows, or None."""
    windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
    for bits in ("Framework64", "Framework"):
        found = windows / "Microsoft.NET" / bits / "v4.0.30319" / "csc.exe"
        if found.exists():
            return found
    return None


def current_version() -> str:
    """The version in lotto/version.py, which the launcher carries too."""
    found = re.search(r'^VERSION = "([0-9.]+)"', VERSION_FILE.read_text(encoding="utf-8"), re.M)
    if not found:
        raise SystemExit("lotto/version.py has no VERSION line")
    return found.group(1)


def program_files(program: Path) -> list[Path]:
    """What is packed: everything but the PC's own data, logs and PDFs."""
    return [
        path for path in sorted(program.rglob("*"))
        if path.is_file() and path.relative_to(program).parts[0] not in KEPT_ON_THE_PC
    ]


def pack(program: Path, files: list[Path], packed: Path) -> str:
    """Zip the program's files -> the stamp that tells one build from another."""
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in files:
            archive.write(path, path.relative_to(program).as_posix())
    digest = hashlib.sha256()
    with packed.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build_launcher(program: Path, out: Path, version: str, work: Path) -> int:
    """Pack *program* (a folder holding "FoX Lottary.exe") into the one file
    *out* -> how many files went in.  RuntimeError says what went wrong.

    Also used by the tests, with a tiny stand-in program."""
    csc = compiler()
    if csc is None:
        raise RuntimeError("The C# compiler of Windows (.NET Framework 4, csc.exe) was not found.")
    files = program_files(program)
    longest = max(len(str(path.relative_to(program))) for path in files)
    if longest > LONGEST_PATH_INSIDE:
        raise RuntimeError("A packed file's path is {} characters long; Windows could not "
                           "unpack it under a long user name.".format(longest))

    work.mkdir(parents=True, exist_ok=True)
    packed = work / "payload.zip"
    stamp_file = work / "stamp.txt"
    version_file = work / "version.txt"
    stamp_file.write_text(pack(program, files, packed), encoding="utf-8")
    version_file.write_text(version, encoding="utf-8")

    out.unlink(missing_ok=True)
    command = [
        str(csc), "/nologo", "/target:winexe", "/optimize+", "/platform:anycpu",
        "/out:{}".format(out),
        "/win32icon:{}".format(LOGO_DIR / "fox.ico"),
        "/resource:{},payload".format(packed),
        "/resource:{},stamp".format(stamp_file),
        "/resource:{},version".format(version_file),
        "/resource:{},logo".format(LOGO_DIR / "fox.png"),
        *("/reference:{}".format(name) for name in REFERENCES),
        str(SOURCE),
    ]
    built = subprocess.run(command, capture_output=True, text=True, check=False)
    if built.returncode != 0 or not out.exists():
        raise RuntimeError("The one-file program could not be built.\n" + built.stdout + built.stderr)
    return len(files)


def main() -> int:
    if not (BUILT / "FoX Lottary.exe").exists():
        print("Build the program first (build_exe.bat) - {} is not there.".format(BUILT))
        return 1
    version = current_version()
    try:
        count = build_launcher(BUILT, ONE_FILE, version, WORK)
    except RuntimeError as exc:
        print(exc)
        return 1
    print("{}  (version {}, {} files inside, {:.0f} MB)".format(
        ONE_FILE, version, count, ONE_FILE.stat().st_size / 1e6))
    return 0


if __name__ == "__main__":
    sys.exit(main())
