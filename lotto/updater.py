"""Finding, fetching and checking a newer FoX Lottary.exe.

Updates are GitHub releases.  A release is tagged with the version
("v2026.12.10") and carries the one-file program as an asset named
FoX-Lottary.exe, made by tools/make_release.py.

Nothing is installed without the person pressing the button, and nothing
downloaded is started until it has been checked:

  * it came over https from GitHub (a test may point at its own machine);
  * it is the size the release says;
  * its SHA-256 matches the one GitHub records for the asset (or the
    FoX-Lottary.exe.sha256 file published beside it) - a release without
    either is refused;
  * it is a Windows program at all.

Installing is the one-file launcher's job: it is started with
"--after <this process>", waits for this window to close, and unpacks
itself over the old program, keeping data, logs and out.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import paths
from .version import VERSION

log = logging.getLogger(__name__)

ASSET_NAME = "FoX-Lottary.exe"
LATEST_API = "https://api.github.com/repos/{repo}/releases/latest"
API_ENV = "FOX_LOTTARY_UPDATE_API"      # a test points this at a server of its own
GITHUB_HOSTS = {
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
DOWNLOAD_DIR = paths.DATA_DIR / "updates"
MAX_SIZE = 600 * 1024 * 1024
TIMEOUT = 30
_CHUNK = 256 * 1024
_SHA256 = re.compile(r"\b([0-9a-fA-F]{64})\b")
_VERSION = re.compile(r"[0-9]{1,5}(\.[0-9]{1,5}){1,3}")


class UpdateError(RuntimeError):
    """Why there is no update to offer, or why one was not installed."""


@dataclass(frozen=True)
class Release:
    version: str
    url: str                    # where FoX-Lottary.exe is downloaded from
    size: int
    sha256: str | None          # as GitHub records it, when it does
    sha256_url: str | None      # the published .sha256 file, when there is one
    notes: str


# ---- versions ------------------------------------------------------------

_DATE_ERA_FROM = 1000      # a first number this big is a year: the old date versions


def version_key(text: str) -> tuple[int, ...]:
    """'v1.2.3' -> (2, 1, 2, 3), for comparing - the launcher counts the same way.

    The first number says which numbering a version belongs to: 0 for none
    at all, 1 for the first builds, numbered by date (2026.12.05), 2 for the
    plain numbers used since (1.0.0).  So 1.0.0 comes after 2026.12.05.
    Trailing zeros are dropped, so 1.0 is the same as 1.0.0.
    """
    parts = [int(part) for part in re.findall(r"\d+", text or "")]
    while parts and parts[-1] == 0:
        parts.pop()
    if not parts:
        return (0,)
    era = 1 if parts[0] >= _DATE_ERA_FROM else 2
    return (era, *parts)


def is_newer(candidate: str, current: str = VERSION) -> bool:
    return version_key(candidate) > version_key(current)


# ---- finding the newest release -------------------------------------------

def _test_source() -> str:
    """The address a test has pointed the check at - only ever this machine,
    and never in the packaged program, so a changed setting on a PC cannot
    make it install something from elsewhere."""
    override = os.environ.get(API_ENV, "").strip()
    if not override or paths.FROZEN or urlparse(override).hostname not in LOCAL_HOSTS:
        return ""
    return override


def latest_url(repo: str) -> str:
    override = _test_source()
    if override:
        return override
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        raise UpdateError("No update source is set (updates: repo in config.yaml).")
    return LATEST_API.format(repo=repo)


def _trusted(url: str) -> bool:
    """Only GitHub over https - or this machine, when a test has asked for it."""
    parsed = urlparse(url)
    if parsed.scheme == "https" and parsed.hostname in GITHUB_HOSTS:
        return True
    return bool(_test_source()) and parsed.hostname in LOCAL_HOSTS


def _check_hops(answer: requests.Response) -> None:
    """GitHub sends downloads on to its file servers.  Every step of the way
    has to stay on GitHub over https, not only the first address."""
    for hop in [*answer.history, answer]:
        if not _trusted(hop.url):
            raise UpdateError("The download was sent somewhere other than GitHub, so it "
                              "was stopped.")


def read_release(data: dict) -> Release:
    """GitHub's description of a release -> Release.  UpdateError if it
    does not carry a program this can install."""
    if not isinstance(data, dict):
        raise UpdateError("GitHub sent something that is not a release.")
    version = str(data.get("tag_name") or "").lstrip("vV")
    if not _VERSION.fullmatch(version):
        # Also keeps the tag out of the download's file name unless it is
        # plain numbers and dots.
        raise UpdateError("The newest release has no proper version number in its tag.")
    assets = {a.get("name"): a for a in data.get("assets") or [] if isinstance(a, dict)}
    program = assets.get(ASSET_NAME)
    if not program:
        raise UpdateError("The newest release ({}) has no {} in it.".format(version, ASSET_NAME))
    url = str(program.get("browser_download_url") or "")
    if not _trusted(url):
        raise UpdateError("The newest release points somewhere other than GitHub.")
    digest = str(program.get("digest") or "")
    checksum_file = assets.get(ASSET_NAME + ".sha256") or {}
    checksum_url = str(checksum_file.get("browser_download_url") or "") or None
    if checksum_url and not _trusted(checksum_url):
        checksum_url = None
    return Release(
        version=version,
        url=url,
        size=int(program.get("size") or 0),
        sha256=digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else None,
        sha256_url=checksum_url,
        notes=str(data.get("body") or "").strip(),
    )


def find_latest(repo: str, session: requests.Session | None = None) -> Release:
    """The newest published release.  UpdateError with a plain reason when
    there is none to be had."""
    url = latest_url(repo)
    http = session or requests.Session()
    try:
        answer = http.get(url, timeout=TIMEOUT,
                          headers={"Accept": "application/vnd.github+json"})
    except requests.RequestException as exc:
        raise UpdateError("Could not reach GitHub to check for updates. Is the internet "
                          "on?") from exc
    _check_hops(answer)
    if answer.status_code == 404:
        raise UpdateError("No published version was found on GitHub. Updates can only be "
                          "found once a release is published there, in a public place.")
    if answer.status_code != 200:
        raise UpdateError("GitHub did not answer the update check (HTTP {}).".format(
            answer.status_code))
    try:
        return read_release(answer.json())
    except ValueError as exc:
        raise UpdateError("GitHub sent an answer that could not be read.") from exc


# ---- downloading -----------------------------------------------------------

def _expected_sha256(release: Release, http: requests.Session) -> str:
    if release.sha256:
        return release.sha256
    if release.sha256_url:
        try:
            answer = http.get(release.sha256_url, timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise UpdateError("The update's checksum could not be fetched.") from exc
        _check_hops(answer)
        text = answer.text
        found = _SHA256.search(text)
        if found:
            return found.group(1).lower()
    raise UpdateError("The release carries no checksum, so it was not installed.")


def download(release: Release, progress: Callable[[int, int], None] | None = None,
             stop: threading.Event | None = None,
             session: requests.Session | None = None) -> tuple[Path, str]:
    """Fetch and check the new program -> (where it was saved, its SHA-256).
    A file that fails any check is deleted and UpdateError says why."""
    http = session or requests.Session()
    want = _expected_sha256(release, http)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    part = DOWNLOAD_DIR / "{}.part".format(ASSET_NAME)
    final = DOWNLOAD_DIR / "FoX Lottary {}.exe".format(release.version)
    digest = hashlib.sha256()
    got = 0
    try:
        with http.get(release.url, stream=True, timeout=TIMEOUT) as answer:
            _check_hops(answer)
            if answer.status_code != 200:
                raise UpdateError("The download failed (HTTP {}).".format(answer.status_code))
            total = int(answer.headers.get("Content-Length") or release.size or 0)
            if total > MAX_SIZE:
                raise UpdateError("The download is far larger than FoX Lottary is.")
            with part.open("wb") as out:
                for block in answer.iter_content(_CHUNK):
                    if stop is not None and stop.is_set():
                        raise UpdateError("The download was stopped.")
                    got += len(block)
                    if got > MAX_SIZE:
                        raise UpdateError("The download is far larger than FoX Lottary is.")
                    digest.update(block)
                    out.write(block)
                    if progress:
                        progress(got, total)
        _check_download(part, got, release.size, digest.hexdigest(), want)
        final.unlink(missing_ok=True)
        part.replace(final)
    except requests.RequestException as exc:
        part.unlink(missing_ok=True)
        raise UpdateError("The download was cut off. Try again.") from exc
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    _drop_older(final)
    log.info("downloaded and checked %s (%d bytes)", final, got)
    return final, want


def _check_download(part: Path, got: int, size: int, sha256: str, want: str) -> None:
    if size and got != size:
        raise UpdateError("The download is incomplete ({} of {} bytes).".format(got, size))
    if sha256 != want:
        raise UpdateError("The download does not match its checksum, so it was not "
                          "installed.")
    with part.open("rb") as handle:
        if handle.read(2) != b"MZ":
            raise UpdateError("The download is not a Windows program.")


def _drop_older(keep: Path) -> None:
    for old in DOWNLOAD_DIR.glob("FoX Lottary *.exe"):
        if old != keep:
            try:
                old.unlink()
            except OSError as exc:
                log.info("could not remove the older download %s: %s", old, exc)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def install(program: Path, sha256: str, tries: int = 20) -> None:
    """Start the new one-file program.  It waits for this process to end,
    then replaces the unpacked program and opens the window again.

    The file is checked once more first: it has sat in the data folder since
    it was downloaded, and only the file that was checked may be started.
    A program just downloaded is often held for a few seconds by the virus
    scanner, and Windows refuses to start it until it lets go.
    """
    try:
        same = sha256_of(program) == sha256
    except OSError as exc:
        raise UpdateError("The downloaded update is no longer there. Download it again.") from exc
    if not same:
        raise UpdateError("The downloaded update has changed since it was checked, so it was "
                          "not started. Download it again.")
    for attempt in range(1, tries + 1):
        try:
            subprocess.Popen([str(program), "--after", str(os.getpid())],  # noqa: S603
                             cwd=str(program.parent), close_fds=True)
            return
        except PermissionError:
            if attempt == tries:
                raise UpdateError("Windows would not start the new version yet (the virus "
                                  "scanner may still be checking it). Try again in a "
                                  "minute.") from None
            time.sleep(0.5)
        except OSError as exc:
            # A scanner that blocks the file outright ("contains a virus") or
            # has removed it.  Said in words, not as Windows' error text.
            log.warning("could not start %s: %s", program, exc)
            raise UpdateError("Windows would not start the new version - the virus scanner "
                              "may have blocked it. Download it again, or ask whoever looks "
                              "after FoX Lottary.") from exc
