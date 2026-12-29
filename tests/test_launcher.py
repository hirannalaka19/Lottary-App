"""Tests for the one-file FoX Lottary.exe (tools/launcher/Launcher.cs).

Run with:  python tests/test_launcher.py

The real program is 270 MB, so these pack a tiny stand-in instead: a
"FoX Lottary.exe" that writes down its arguments and exits with 7, and a
which.txt saying which build it came from.  Everything runs quietly
(FOX_LOTTARY_QUIET) in a scratch folder (FOX_LOTTARY_HOME), so nothing
appears on the screen and the real install is not touched.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import make_portable  # noqa: E402

failures: list[str] = []
held: list[str] = []


class HeldByAntivirus(RuntimeError):
    """The antivirus would not let a test build start.  Bitdefender does this
    to some of these tiny stand-ins - a small unknown program that unpacks
    another and starts it looks like a "dropper" to it - and quarantines the
    file a minute later.  (On 2026-12-05 it held the second build of the
    first test every time, while a chain of four similar builds ran.  The
    real 125 MB FoX Lottary.exe, upgrades included, was not touched.)  That
    says nothing about the launcher's own logic, so it is reported apart
    from a failure."""

STAND_IN = """
class StandIn {
    static int Main(string[] args) {
        System.IO.File.WriteAllText("ran.txt", string.Join(" ", args));
        return 7;
    }
}
"""


def check(label: str, got, want) -> None:
    if got != want:
        failures.append("{}\n      expected {!r}\n      but got  {!r}".format(label, want, got))


class Bench:
    """A scratch folder with stand-in builds and somewhere to unpack them."""

    def __init__(self, base: Path):
        self.base = base
        self.home = base / "home"
        self.stand_in = base / "stand_in.exe"
        source = base / "stand_in.cs"
        source.write_text(STAND_IN, encoding="utf-8")
        subprocess.run([str(make_portable.compiler()), "/nologo", "/target:winexe",
                        "/out:{}".format(self.stand_in), str(source)],
                       check=True, capture_output=True)

    def build(self, name: str, version: str, which: str) -> Path:
        program = self.base / ("program-" + name)
        program.mkdir()
        shutil.copy(self.stand_in, program / "FoX Lottary.exe")
        (program / "which.txt").write_text(which, encoding="utf-8")
        (program / "data").mkdir()
        (program / "data" / "from-the-build.txt").write_text("should not be packed")
        out = self.base / (name + ".exe")
        make_portable.build_launcher(program, out, version, self.base / ("work-" + name))
        return out

    def run(self, launcher: Path, *args: str) -> int:
        env = {**os.environ, "FOX_LOTTARY_HOME": str(self.home), "FOX_LOTTARY_QUIET": "1"}
        # A program just written is held for a moment by the virus scanner.
        for _ in range(40):
            if not launcher.exists():
                raise HeldByAntivirus("{} was removed".format(launcher.name))
            try:
                return subprocess.run([str(launcher), *args], env=env, timeout=120).returncode
            except PermissionError:
                time.sleep(0.5)
        raise HeldByAntivirus("{} was never allowed to start".format(launcher.name))

    def which(self) -> str:
        return (self.home / "which.txt").read_text(encoding="utf-8")


def test_versions_and_kept_files(bench: Bench) -> None:
    # Each build is made just before it is first run: Bitdefender has been
    # seen quarantining a build that was already waiting while another one
    # unpacked and started its program.
    old = bench.build("old", "2026.12.04", "old")
    check("first start: the stand-in ran and its exit code came back",
          bench.run(old, "--check"), 7)
    check("first start: unpacked", bench.which(), "old")
    check("first start: arguments passed through",
          (bench.home / "ran.txt").read_text(encoding="utf-8"), "--check")
    check("the PC's own folders are not packed",
          (bench.home / "data" / "from-the-build.txt").exists(), False)

    (bench.home / "data").mkdir(exist_ok=True)
    (bench.home / "data" / "mine.txt").write_text("results")
    (bench.home / "stale.txt").write_text("from the old build")
    new = bench.build("new", "2026.12.10", "new")
    bench.run(new, "--check")
    check("a newer file replaces the program", bench.which(), "new")
    check("... keeping the PC's data", (bench.home / "data" / "mine.txt").exists(), True)
    check("... and clearing the old program's files", (bench.home / "stale.txt").exists(), False)

    check("an older file still opens the program", bench.run(old, "--check"), 7)
    check("... but never puts the older one back", bench.which(), "new")

    rebuilt = bench.build("rebuilt", "2026.12.10", "rebuilt")
    bench.run(rebuilt, "--check")
    check("a rebuild with the same version replaces it", bench.which(), "rebuilt")


def test_waits_for_the_old_window(bench: Bench) -> None:
    newest = bench.build("newest", "2026.12.11", "newest")
    old_window = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"])
    started = time.monotonic()
    code = bench.run(newest, "--after", str(old_window.pid), "--check")
    waited = time.monotonic() - started
    old_window.wait()
    check("--after: the stand-in ran once the old window was gone", code, 7)
    check("--after: it waited for the old window", waited >= 2.0, True)
    check("--after: the new program is in place", bench.which(), "newest")
    check("--after: is not passed on to the window",
          (bench.home / "ran.txt").read_text(encoding="utf-8"), "--check")


def test_refuses_while_the_program_is_open(bench: Bench) -> None:
    later = bench.build("later", "2026.12.20", "later")
    # Any open handle makes the launcher's exclusive open fail, the same as
    # a running program does.
    with (bench.home / "FoX Lottary.exe").open("rb"):
        code = bench.run(later)
    check("an open program is not replaced half way", code, 1)
    check("... and is left as it was", bench.which(), "newest")


def test_plain_numbers_follow_dates(bench: Bench) -> None:
    plain = bench.build("plain", "1.0.0", "plain")
    bench.run(plain, "--check")
    check("1.0.0 replaces a date-numbered program", bench.which(), "plain")
    dated = bench.build("dated", "2026.12.31", "dated")
    bench.run(dated, "--check")
    check("... and a date-numbered file never puts itself back", bench.which(), "plain")


def _mark_read_only(path: Path) -> None:
    done = ctypes.windll.kernel32.SetFileAttributesW(
        str(path), path.stat().st_file_attributes | stat.FILE_ATTRIBUTE_READONLY)
    check("the read-only mark was set on {}".format(path.name), bool(done), True)


def test_replaces_a_program_marked_read_only(bench: Bench) -> None:
    """Something on a PC - a backup, a folder's Properties - can mark the
    unpacked program read-only.  Windows will not delete a read-only folder,
    so on 2026-12-29 an update stopped half way and could never finish."""
    signs = bench.home / "assets" / "zodiac"
    signs.mkdir(parents=True)
    (signs / "LEO.png").write_text("old")
    outside = bench.base / "someone-elses"
    outside.mkdir()
    (outside / "keep.txt").write_text("not ours")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(signs / "link"), str(outside)],
                   check=True, capture_output=True)
    for path in (outside / "keep.txt", signs / "LEO.png", signs, signs.parent,
                 bench.home / "which.txt", bench.home / "FoX Lottary.exe"):
        _mark_read_only(path)
    fixed = bench.build("fixed", "1.0.1", "fixed")
    check("read-only: the new program started", bench.run(fixed, "--check"), 7)
    check("read-only: the new program is in place", bench.which(), "fixed")
    check("read-only: the old folder is gone", signs.exists(), False)
    check("read-only: what a link pointed at is untouched",
          ((outside / "keep.txt").exists(),
           bool((outside / "keep.txt").stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY)),
          (True, True))
    os.chmod(outside / "keep.txt", stat.S_IWRITE)       # so the scratch folder can be removed


def main() -> int:
    if make_portable.compiler() is None:
        print("  skipped: the C# compiler of Windows is not on this PC")
        return 0
    # In the project's build folder, not %TEMP%: an antivirus treats a small
    # program in Temp that unpacks and starts another one as a "dropper", and
    # quarantines it part way through the test.
    scratch = ROOT / "build" / "test-launcher"
    scratch.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="run-", dir=scratch))
    try:
        bench = Bench(base)
        for test in (test_versions_and_kept_files, test_waits_for_the_old_window,
                     test_refuses_while_the_program_is_open, test_plain_numbers_follow_dates,
                     test_replaces_a_program_marked_read_only):
            try:
                test(bench)
                print("  ran  {}".format(test.__name__))
            except HeldByAntivirus as exc:
                held.append("{}: {}".format(test.__name__, exc))
            except Exception as exc:  # noqa: BLE001
                failures.append("{} raised {}: {}".format(test.__name__, type(exc).__name__, exc))
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print()
    if failures:
        print("  {} PROBLEM(S):".format(len(failures)))
        for f in failures:
            print("    - {}".format(f))
        return 1
    if held:
        print("  NOT FINISHED - the antivirus held a test build, so these were not run to the end:")
        for h in held:
            print("    - {}".format(h))
        print("  That is the antivirus, not the launcher. The full-size check is a real")
        print("  upgrade of dist/FoX Lottary.exe in a scratch FOX_LOTTARY_HOME.")
        return 2
    print("  All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
