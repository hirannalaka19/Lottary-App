r"""Get a built FoX Lottary.exe ready to publish as an update.

    python tools/make_release.py

Run after build_exe.bat.  It copies dist\FoX Lottary.exe to
dist\release\FoX-Lottary.exe (the name the app looks for), writes its
SHA-256 beside it as FoX-Lottary.exe.sha256, and prints the command that
publishes both as a GitHub release tagged with the version in
lotto/version.py.  It publishes nothing itself.

Every PC running FoX Lottary then offers the update the next time it
checks - which only works if the releases can be seen without signing in:
a public repository, or a public one kept just for releases (set its name
under updates: repo in config.yaml before building).
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import make_portable  # noqa: E402

ONE_FILE = ROOT / "dist" / "FoX Lottary.exe"
RELEASE_DIR = ROOT / "dist" / "release"
ASSET = "FoX-Lottary.exe"


def main() -> int:
    version = make_portable.current_version()
    built_as = make_portable.WORK / "version.txt"
    if not ONE_FILE.exists() or not built_as.exists():
        print("Build first (build_exe.bat) - {} is not there.".format(ONE_FILE))
        return 1
    if built_as.read_text(encoding="utf-8").strip() != version:
        print("dist\\FoX Lottary.exe was built as version {}, but lotto/version.py now says {}. "
              "Rebuild it first.".format(built_as.read_text(encoding="utf-8").strip(), version))
        return 1
    settings = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    repo = (settings.get("updates") or {}).get("repo") or "<owner>/<repository>"

    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    program = RELEASE_DIR / ASSET
    shutil.copyfile(ONE_FILE, program)
    digest = hashlib.sha256(program.read_bytes()).hexdigest()
    (RELEASE_DIR / (ASSET + ".sha256")).write_text("{}  {}\n".format(digest, ASSET),
                                                   encoding="ascii")
    print("Ready: {}  (version {}, sha256 {})".format(program, version, digest))
    print()
    print("To publish it (GitHub CLI, signed in):")
    print('  gh release create v{v} "dist/release/{a}" "dist/release/{a}.sha256" '
          '--repo {r} --title "FoX Lottary {v}" --notes "What changed, in one line"'.format(
              v=version, a=ASSET, r=repo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
