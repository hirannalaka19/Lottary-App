"""Tests for History, updates, and telling a changed website from a quiet one.

Run with:  python tests/test_features.py

Nothing here touches the real websites, GitHub, or this PC's saved data:
the archive, the watch file and the download folder are pointed at a
scratch folder, and the "GitHub" for the update tests is a small web server
on this machine.
"""
from __future__ import annotations

import hashlib
import http.server
import json
import logging
import os
import shutil
import sys
import tempfile
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lotto import build, cli, dlb, fetcher, history, nlb, paths, sitewatch, store, updater  # noqa: E402
from lotto.config import load  # noqa: E402
from lotto.fetcher import FetchError, PageNotRecognised  # noqa: E402
from lotto.models import Draw, Sheet  # noqa: E402
from lotto.version import VERSION  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
failures: list[str] = []


def check(label: str, got, want) -> None:
    if got != want:
        failures.append("{}\n      expected {!r}\n      but got  {!r}".format(label, want, got))


def raises(label: str, kind, call) -> Exception | None:
    try:
        call()
    except kind as exc:
        return exc
    except Exception as exc:  # noqa: BLE001
        failures.append("{}: raised {} instead of {}: {}".format(
            label, type(exc).__name__, kind.__name__, exc))
        return None
    failures.append("{}: nothing was raised".format(label))
    return None


def _draw(key: str, tiers, letter=None, super_number=None, source="NLB", draw_no="100") -> Draw:
    return Draw(key=key, source=source, name_en=key.replace("_", " ").title(), name_si=key,
                draw_no=draw_no, tiers=[list(t) for t in tiers], letter=letter,
                super_number=super_number)


def _sheets() -> list[Sheet]:
    return [
        Sheet(date(2026, 12, 4), "SK", [
            _draw("mega_power", [["07", "18", "33", "41"]], "K", "05"),
            _draw("kapruka", [["02", "07", "09", "60"]], "B", source="DLB"),
        ]),
        Sheet(date(2026, 12, 1), "SK", [
            _draw("mega_power", [["01", "18", "22", "07"]], "M"),
            _draw("jaya", [["18"], ["07", "11"]], source="DLB"),
        ]),
    ]


# ---- History ------------------------------------------------------------

def test_reading_what_was_typed() -> None:
    check("query: two numbers", history.parse_query("07 18"), history.Query((7, 18), None))
    check("query: commas, one digit, a letter",
          history.parse_query(" 7,18  k "), history.Query((7, 18), "K"))
    check("query: a number typed twice counts once", history.parse_query("7 07").numbers, (7,))
    check("query: a letter alone", history.parse_query("b"), history.Query((), "B"))
    raises("query: three digits", ValueError, lambda: history.parse_query("123"))
    raises("query: nothing", ValueError, lambda: history.parse_query("   "))
    raises("query: two letters", ValueError, lambda: history.parse_query("A B"))
    raises("query: a word", ValueError, lambda: history.parse_query("seven"))
    check("describe", history.Query((7, 18), "K").describe(), "07, 18 and letter K")


def test_searching_saved_sheets() -> None:
    sheets = _sheets()
    hits = history.search(sheets, history.parse_query("07 18"))
    check("search: every draw with both numbers, newest first",
          [(h.day.isoformat(), h.key) for h in hits],
          [("2026-12-04", "mega_power"), ("2026-12-01", "mega_power"), ("2026-12-01", "jaya")])
    check("search: numbers across a lottery's tiers count",
          hits[-1].numbers, ("18", "07", "11"))
    check("search: the super number counts",
          [h.key for h in history.search(sheets, history.parse_query("5"))], ["mega_power"])
    check("search: with a letter",
          [h.day.day for h in history.search(sheets, history.parse_query("18 m"))], [1])
    check("search: one lottery only",
          [h.key for h in history.search(sheets, history.parse_query("07"), "kapruka")], ["kapruka"])
    check("search: nothing matches", history.search(sheets, history.parse_query("99")), [])

    days = [s.draw_date for s in sheets]
    query = history.parse_query("07 18")
    text = history.summary(hits, query, days, date(2026, 12, 5))
    check("summary: found", text,
          "07 and 18 came up together 3 times in the 2 saved days (2026-12-01 to 2026-12-04). "
          "Last: Mega Power, draw 100, on 2026-12-04 - yesterday.")
    check("summary: not found",
          history.summary([], history.parse_query("99"), days, date(2026, 12, 5), "Kapruka"),
          "99 did not come up in Kapruka in the 2 saved days (2026-12-01 to 2026-12-04).")
    check("summary: nothing saved",
          history.summary([], query, [], date(2026, 12, 5)),
          "No sheets are saved on this PC yet, so there is nothing to search.")


def test_saved_days_on_disk(scratch: Path) -> None:
    archive = scratch / "archive"
    archive.mkdir()
    for sheet in _sheets():
        (archive / "{}.json".format(sheet.draw_date.isoformat())).write_text(
            json.dumps(sheet.to_dict()), encoding="utf-8")
    (archive / "2026-11-30.json").write_text("{ not json", encoding="utf-8")
    (archive / "notes.json").write_text("{}", encoding="utf-8")
    check("days: newest first, other files ignored",
          [d.isoformat() for d in history.saved_days(archive)],
          ["2026-12-04", "2026-12-01", "2026-11-30"])
    logging.disable(logging.WARNING)
    try:
        loaded = history.load_all(archive)
    finally:
        logging.disable(logging.NOTSET)
    check("load: a damaged day is skipped, the rest are read",
          [s.draw_date.isoformat() for s in loaded], ["2026-12-04", "2026-12-01"])
    check("load: the numbers come back", loaded[0].draws[0].tiers, [["07", "18", "33", "41"]])


# ---- a website that has changed ------------------------------------------

def test_page_not_recognised(scratch: Path) -> None:
    sitewatch.PAGES_DIR = scratch / "pages"
    sitewatch.WATCH_FILE = scratch / "site_watch.json"

    def unrecognised() -> str:
        raise PageNotRecognised("no results table", "<html>maintenance</html>")

    first = raises("fetch: a page that is not the results page", sitewatch.SiteChanged,
                   lambda: sitewatch.read("nlb.lk", unrecognised, nlb.parse))
    if first:
        check("first time: not yet called a change", first.confirmed, False)
        check("first time: the page is kept", first.saved.read_text(encoding="utf-8"),
              "<html>maintenance</html>")
        check("first time: says to try again", "try again in a few minutes" in str(first), True)
        check("first time: names the site", str(first).startswith("nlb.lk sent a page"), True)

    later = sitewatch.noticed("nlb.lk", "still not", "<html/>",
                              now=datetime.now() + timedelta(hours=2))
    check("an hour on: called a change", later.confirmed, True)
    check("an hour on: says an update is needed", "needs an update" in str(later), True)

    stale = sitewatch.noticed("nlb.lk", "days later", "<html/>",
                              now=datetime.now() + timedelta(days=3))
    check("a glitch days after the last one starts the clock again", stale.confirmed, False)

    sitewatch.forget("nlb.lk")
    check("read normally again: forgotten",
          json.loads(sitewatch.WATCH_FILE.read_text(encoding="utf-8")), {})
    again = sitewatch.noticed("nlb.lk", "once more", "")
    check("after a good read the clock starts again", again.confirmed, False)
    check("no page, nothing kept", again.saved, None)

    for n in range(sitewatch.KEEP_PAGES + 3):
        sitewatch._keep_page("dlb.lk", "<p>{}</p>".format(n), datetime(2026, 12, 5, 10, 0, n))
    check("only the newest copies are kept",
          len(list(sitewatch.PAGES_DIR.glob("dlb.lk-*.html"))), sitewatch.KEEP_PAGES)


def test_parser_failures_and_passing_faults(scratch: Path) -> None:
    sitewatch.PAGES_DIR = scratch / "pages2"
    sitewatch.WATCH_FILE = scratch / "site_watch2.json"
    page = (FIXTURES / "nlb-2026-12-04.html").read_text(encoding="utf-8")
    rebuilt = page.replace("hdash", "dashboard").replace("Latest Results", "Today")
    raises("parse: a rebuilt nlb.lk page", sitewatch.SiteChanged,
           lambda: sitewatch.read("nlb.lk", lambda: rebuilt, nlb.parse))
    (date_found, rows), html = sitewatch.read("nlb.lk", lambda: page, nlb.parse)
    check("parse: the real page still reads", (date_found, html is page), ("2026-12-04", True))

    def mixed(_html: str):
        raise dlb.DlbMixedDates("half updated")

    raises("a page caught mid-update is not a layout change", dlb.DlbMixedDates,
           lambda: sitewatch.read("dlb.lk", lambda: "<html/>", mixed))

    def offline() -> str:
        raise FetchError("Could not fetch https://www.dlb.lk/: timed out")

    raises("a site that did not answer is not a layout change", FetchError,
           lambda: sitewatch.read("dlb.lk", offline, dlb.parse))
    check("the network error did not count as a change",
          sitewatch.WATCH_FILE.exists() and "dlb.lk" in sitewatch._load(), False)


def test_most_lotteries_missing(scratch: Path) -> None:
    sitewatch.PAGES_DIR = scratch / "pages3"
    sitewatch.WATCH_FILE = scratch / "site_watch3.json"
    cfg = load()
    nlb_keys = [s["key"] for s in cfg.lotteries if s["source"] == "NLB" and not s.get("optional")]
    found = {key: _draw(key, [["01"]]) for key in nlb_keys}
    sitewatch.check_found("nlb.lk", "NLB", "<html/>", found, cfg.lotteries)
    one_gone = {k: v for k, v in found.items() if k != nlb_keys[0]}
    sitewatch.check_found("nlb.lk", "NLB", "<html/>", one_gone, cfg.lotteries)
    check("one missing lottery is left to the checker", sitewatch._load(), {})
    half = dict(list(found.items())[: len(found) // 2])
    raises("half the lotteries missing", sitewatch.SiteChanged,
           lambda: sitewatch.check_found("nlb.lk", "NLB", "<html/>", half, cfg.lotteries))
    empty = {k: _draw(k, []) for k in nlb_keys}
    raises("lotteries found with no numbers", sitewatch.SiteChanged,
           lambda: sitewatch.check_found("nlb.lk", "NLB", "<html/>", empty, cfg.lotteries))


def test_nlb_bot_check_asked_twice() -> None:
    """nlb.lk sometimes answers its "human" check with another check.  Seen
    live on 2026-12-05: the second read of a run got the check page back."""
    stub = "<script>setCookie('human','0310e5c2',1); location.reload();</script>"
    page = (FIXTURES / "nlb-2026-12-04.html").read_text(encoding="utf-8")

    class Answer:
        def __init__(self, text: str):
            self.text = text

    real = fetcher._get
    try:
        answers = iter([stub, stub, page])
        fetcher._get = lambda _session, _url, **_kw: Answer(next(answers))
        check("bot check asked twice: the results still arrive", fetcher.fetch_nlb() == page, True)
        fetcher._get = lambda _session, _url, **_kw: Answer(stub)
        caught = raises("bot check that never lets go", PageNotRecognised, fetcher.fetch_nlb)
        check("... and the page is kept on the error", caught.html if caught else None, stub)
    finally:
        fetcher._get = real


def test_second_read_glitch(scratch: Path) -> None:
    """A page not recognised on the confirming second read is a passing fault:
    the first read of the same run was fine."""
    sitewatch.PAGES_DIR = scratch / "pages4"
    sitewatch.WATCH_FILE = scratch / "site_watch4.json"
    calls = []

    def flaky(_cfg):
        calls.append(1)
        if len(calls) == 1:
            return {"nlb.lk": "2026-12-04", "dlb.lk": "2026-12-04"}, {}
        raise sitewatch.noticed("nlb.lk", "check page", "<script/>")

    real = build._scrape
    build._scrape = flaky
    logging.disable(logging.WARNING)
    try:
        _, _, report = build.scrape(load(), date(2026, 12, 4))
    finally:
        logging.disable(logging.NOTSET)
        build._scrape = real
    check("second read: a short warning, not the 'nothing was printed' message",
          [w.split(" (kept in")[0] for w in report.warnings],
          ["second verification read failed: nlb.lk sent a page that was not its results page"])
    check("second read: not counted towards 'the site has changed'", sitewatch._load(), {})


def test_console_says_it_plainly(scratch: Path) -> None:
    changed = sitewatch.SiteChanged("dlb.lk", "x", None, datetime.now(), True)

    def fake_scrape(*_args, **_kwargs):
        raise changed

    real = build.scrape
    build.scrape = fake_scrape
    logging.disable(logging.CRITICAL)
    try:
        code = cli.main(["run", "--no-pdf", "--date", "2026-12-04"])
    finally:
        logging.disable(logging.NOTSET)
        build.scrape = real
    check("console: a changed site ends the run with exit code 1", code, 1)


# ---- updates -------------------------------------------------------------

class _FakeGitHub(http.server.BaseHTTPRequestHandler):
    files: dict[str, tuple[int, bytes]] = {}

    def do_GET(self) -> None:  # noqa: N802 - the name http.server calls
        status, body = self.files.get(self.path, (404, b'{"message": "Not Found"}'))
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args) -> None:
        pass


def _release(base: str, version: str, program: bytes, *, digest: bool,
             checksum: str | None = None) -> bytes:
    asset = {"name": updater.ASSET_NAME, "size": len(program),
             "browser_download_url": base + "/download/FoX-Lottary.exe"}
    if digest:
        asset["digest"] = "sha256:" + hashlib.sha256(program).hexdigest()
    assets = [asset]
    if checksum is not None:
        assets.append({"name": updater.ASSET_NAME + ".sha256",
                       "browser_download_url": base + "/download/FoX-Lottary.exe.sha256"})
    return json.dumps({"tag_name": "v" + version, "body": "Faster start\nmore", "assets": assets}).encode()


def test_versions() -> None:
    check("versions: later date is newer", updater.is_newer("2026.12.10", "2026.12.05"), True)
    check("versions: same is not newer", updater.is_newer("v2026.12.05", "2026.12.05"), False)
    check("versions: a second build that day", updater.is_newer("2026.12.05.2", "2026.12.05"), True)
    check("versions: not by text order", updater.is_newer("2026.12.9", "2026.12.10"), False)
    check("versions: this build has one", bool(updater.version_key(VERSION)), True)
    check("versions: a trailing .0 changes nothing, as in the launcher",
          updater.is_newer("2026.12.05.0", "2026.12.05"), False)
    check("versions: 1.0.0 comes after the date builds", updater.is_newer("1.0.0", "2026.12.05"), True)
    check("versions: ... and a date build never after 1.0.0",
          updater.is_newer("2026.12.31", "1.0.0"), False)
    check("versions: a fix is newer", updater.is_newer("v1.0.1", "1.0.0"), True)
    check("versions: 1.10.0 after 1.9.0", updater.is_newer("1.10.0", "1.9.0"), True)
    check("versions: 1.0 is 1.0.0", updater.is_newer("1.0", "1.0.0"), False)
    check("versions: none at all is oldest", updater.is_newer("0.0.1", ""), True)
    check("versions: this build is a plain number", updater.version_key(VERSION)[0], 2)


def test_release_descriptions() -> None:
    good = json.loads(_release("https://github.com/o/r/releases", "99.1.1", b"MZ", digest=True))
    release = updater.read_release(good)
    check("release: version from the tag", release.version, "99.1.1")
    check("release: checksum from GitHub", release.sha256, hashlib.sha256(b"MZ").hexdigest())
    check("release: first line of notes kept", release.notes.splitlines()[0], "Faster start")
    elsewhere = json.loads(_release("https://example.com", "99.1.1", b"MZ", digest=True))
    raises("release: a download outside GitHub is refused", updater.UpdateError,
           lambda: updater.read_release(elsewhere))
    raises("release: without the program", updater.UpdateError,
           lambda: updater.read_release({"tag_name": "v99.1.1", "assets": []}))
    raises("release: without a version", updater.UpdateError,
           lambda: updater.read_release({"tag_name": "latest", "assets": []}))
    raises("no update source set", updater.UpdateError, lambda: updater.latest_url(""))


def test_download_and_checks(scratch: Path) -> None:
    updater.DOWNLOAD_DIR = scratch / "updates"
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FakeGitHub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:{}".format(server.server_address[1])
    os.environ[updater.API_ENV] = base + "/latest"
    program = b"MZ" + os.urandom(300_000)
    files = _FakeGitHub.files
    try:
        files.clear()
        raises("no release published yet", updater.UpdateError, lambda: updater.find_latest("o/r"))

        files.update({"/latest": (200, _release(base, "99.1.1", program, digest=True)),
                      "/download/FoX-Lottary.exe": (200, program)})
        release = updater.find_latest("o/r")
        seen = []
        saved, saved_sha = updater.download(
            release, progress=lambda got, total: seen.append((got, total)))
        check("download: saved under its version", saved.name, "FoX Lottary 99.1.1.exe")
        check("download: the bytes are the program", saved.read_bytes() == program, True)
        check("download: progress reached the end", seen[-1], (len(program), len(program)))
        check("download: its checksum comes back", saved_sha, hashlib.sha256(program).hexdigest())
        with saved.open("ab") as tamper:
            tamper.write(b"!")
        raises("install: a file changed after the check is not started", updater.UpdateError,
               lambda: updater.install(saved, saved_sha))

        sha = hashlib.sha256(program).hexdigest()
        files["/latest"] = (200, _release(base, "99.1.2", program, digest=False, checksum=sha))
        files["/download/FoX-Lottary.exe.sha256"] = (200, "{}  FoX-Lottary.exe\n".format(sha).encode())
        newer, _ = updater.download(updater.find_latest("o/r"))
        check("download: checked against the .sha256 file", newer.name, "FoX Lottary 99.1.2.exe")
        check("download: the older download is cleared", saved.exists(), False)

        files["/download/FoX-Lottary.exe.sha256"] = (200, ("0" * 64).encode())
        raises("download: a wrong checksum is refused", updater.UpdateError,
               lambda: updater.download(updater.find_latest("o/r")))
        files["/latest"] = (200, _release(base, "99.1.3", program, digest=False))
        raises("download: no checksum at all is refused", updater.UpdateError,
               lambda: updater.download(updater.find_latest("o/r")))
        not_a_program = b"<html>" + os.urandom(100)
        files["/latest"] = (200, _release(base, "99.1.4", not_a_program, digest=True))
        files["/download/FoX-Lottary.exe"] = (200, not_a_program)
        raises("download: something that is not a program is refused", updater.UpdateError,
               lambda: updater.download(updater.find_latest("o/r")))
        files["/latest"] = (200, json.dumps({"tag_name": "v1.2/../../x", "assets": []}).encode())
        raises("a tag that is not a plain version is refused", updater.UpdateError,
               lambda: updater.find_latest("o/r"))
        os.environ[updater.API_ENV] = "https://example.com/latest"
        check("the test address must be this machine", updater.latest_url("o/r"),
              updater.LATEST_API.format(repo="o/r"))
        os.environ[updater.API_ENV] = base + "/latest"
        check("download: nothing half-finished is left behind",
              sorted(p.name for p in updater.DOWNLOAD_DIR.iterdir()), ["FoX Lottary 99.1.2.exe"])
    finally:
        os.environ.pop(updater.API_ENV, None)
        server.shutdown()



# ---- the window ------------------------------------------------------------

def test_window_parts(scratch: Path) -> None:
    import customtkinter as ctk

    from lotto import gui, theme

    archive = scratch / "window-archive"
    archive.mkdir()
    for sheet in _sheets():
        (archive / "{}.json".format(sheet.draw_date.isoformat())).write_text(
            json.dumps(sheet.to_dict()), encoding="utf-8")
    real_archive, paths.ARCHIVE_DIR = paths.ARCHIVE_DIR, archive
    real_store, store.ARCHIVE_DIR = store.ARCHIVE_DIR, archive
    ctk.set_appearance_mode("light")
    app = gui.App(load(), check_updates=False)
    app.withdraw()
    try:
        app.update()
        check("window: the version is shown under the name", app._version.cget("text"),
              "Version {}".format(VERSION))
        app._show_tab("History")
        app.update()
        check("history tab: lists the saved days",
              app._history._summary.cget("text").startswith("2 saved days"), True)
        app._history._query.insert(0, "07 18")
        app._history.search()
        check("history tab: a search says what it found",
              app._history._summary.cget("text").startswith("07 and 18 came up together 3 times"),
              True)
        app._history._query.delete(0, "end")
        app._history._query.insert(0, "abc")
        app._history.search()
        check("history tab: a bad search is explained",
              app._history._summary.cget("text").startswith("'abc' is not a winning number"), True)

        app._open_saved_day(date(2026, 12, 1))
        app.update()
        check("open from history: the day is shown", app._day, date(2026, 12, 1))
        check("open from history: back on Results", app._history.winfo_manager(), "")
        check("open from history: its saved sheet", app._chip.cget("text"), "Saved sheet")

        changed = sitewatch.SiteChanged("nlb.lk", "x", None, datetime.now(), True)
        app._handle(("site_changed", changed))
        check("changed site: said in the chip", app._chip.cget("text"), "nlb.lk has changed")
        quiet = sitewatch.SiteChanged("dlb.lk", "x", None, datetime.now(), False)
        app._handle(("site_changed", quiet))
        check("first sighting: said more gently", app._chip.cget("text"), "dlb.lk not recognised")

        bar = app._updates
        offer = updater.Release("99.1.1", "https://github.com/x", 1, "a" * 64, None, "Faster start")
        bar._handle(("found", offer, False))
        check("update: offered", bar._text.cget("text").startswith(
            "{} 99.1.1 is ready to install (you have {}).".format(theme.APP_NAME, VERSION)), True)
        check("update: with a button", bar._button.cget("text"), "Download and install")
        bar._release = None
        same = updater.Release(VERSION, "https://github.com/x", 1, "a" * 64, None, "")
        bar._handle(("found", same, True))
        check("update: nothing newer, when asked", bar._text.cget("text"),
              "You have the newest version, {}.".format(VERSION))
        bar._handle(("unreachable", "No published version was found on GitHub.", True))
        check("update: could not check, when asked", bar._text.cget("text"),
              "No published version was found on GitHub.")
        bar._program = scratch / "new.exe"
        app._busy = True
        bar._pressed()
        check("update: never restarts during a run",
              bar._text.cget("text").startswith("Wait for the current run to finish"), True)
        app._busy = False

        bar._program, bar._program_version = (scratch / "old.exe", "x" * 64), "99.1.1"
        newer_offer = updater.Release("99.1.5", "https://github.com/x", 1, "a" * 64, None, "")
        bar._handle(("found", newer_offer, True))
        check("update: an older download is not installed once a newer one is offered",
              bar._program, None)
        bar._program = (scratch / "missing.exe", "x" * 64)
        bar._restart()
        check("update: a download that has gone is offered again",
              (bar._program, bar._button.cget("text")), (None, "Download and install"))

        app._show_messages(["something went wrong"], [])
        app._show_tab("History")
        app._show_tab("History")
        app._show_tab("Results")
        app.update()
        # The outer frame: a scrollable frame itself always reports its canvas.
        check("messages survive History being pressed twice",
              app._messages._parent_frame.winfo_manager(), "grid")

        (archive / "2026-11-20.json").write_text('{"draw_date": "2026-11-20", "draws": [5]}',
                                                encoding="utf-8")
        app._open_saved_day(date(2026, 11, 20))
        check("a damaged saved day is said to be damaged", app._chip.cget("text"),
              "Saved sheet damaged")
    finally:
        app.destroy()
        paths.ARCHIVE_DIR, store.ARCHIVE_DIR = real_archive, real_store


def test_checks_every_time_it_opens() -> None:
    """The user asked (2026-12-05) for an update check every time the app opens."""
    import time

    from lotto import gui, gui_update

    asked: list[bool] = []
    real = gui_update.UpdateBar.check
    gui_update.UpdateBar.check = lambda _self, **kw: asked.append(kw.get("asked"))
    try:
        for _ in range(2):
            app = gui.App(load())
            app.withdraw()
            end = time.time() + gui._FIRST_UPDATE_CHECK_MS / 1000 + 1.5
            while time.time() < end:
                app.update()
                time.sleep(0.05)
            app.destroy()
    finally:
        gui_update.UpdateBar.check = real
    check("each time the window opens it looks for an update, quietly", asked, [False, False])


def main() -> int:
    scratch = Path(tempfile.mkdtemp(prefix="fox-features-"))
    saved = (sitewatch.PAGES_DIR, sitewatch.WATCH_FILE, updater.DOWNLOAD_DIR)
    plain = [test_reading_what_was_typed, test_searching_saved_sheets, test_versions,
             test_release_descriptions, test_nlb_bot_check_asked_twice,
             test_checks_every_time_it_opens]
    with_scratch = [test_saved_days_on_disk, test_page_not_recognised,
                    test_parser_failures_and_passing_faults, test_most_lotteries_missing,
                    test_second_read_glitch,
                    test_console_says_it_plainly, test_download_and_checks, test_window_parts]
    try:
        for test in plain + with_scratch:
            try:
                test(scratch) if test in with_scratch else test()
                print("  ran  {}".format(test.__name__))
            except Exception as exc:  # noqa: BLE001
                failures.append("{} raised {}: {}".format(test.__name__, type(exc).__name__, exc))
    finally:
        (sitewatch.PAGES_DIR, sitewatch.WATCH_FILE,
         updater.DOWNLOAD_DIR) = saved
        shutil.rmtree(scratch, ignore_errors=True)

    print()
    if failures:
        print("  {} PROBLEM(S):".format(len(failures)))
        for f in failures:
            print("    - {}".format(f))
        return 1
    print("  All checks passed.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    sys.exit(main())
