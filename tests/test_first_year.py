"""The first five minutes (`logbook.contrib.first_year`, `logbook start`): choose your photos, wait, see
your year. The photos are made here, of the invented Kari Nordmann's seven years (`test_typical_year`)."""

from __future__ import annotations

import http.client
import json
import re
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, urlencode

import pictures
import pytest
from test_typical_year import kari

from logbook import cli
from logbook.commands import start as start_command
from logbook.contrib import first_year, serve, typical_year
from logbook.core.store import Logbook

APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=UTC)
Answer = tuple[int, str, str]  # status, location, body


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "kari"
    folder.mkdir()
    monkeypatch.setattr(Path, "home", lambda: folder)
    return folder


@pytest.fixture
def lb(home: Path) -> Logbook:
    return Logbook.init(home / "Logbook", "Europe/Oslo")


def photos(folder: Path, since: str = "2019", place: bool = True) -> int:
    """Kari's photos as a phone writes them, one a day, from the year `since` on; how many."""
    folder.mkdir(parents=True, exist_ok=True)
    days = [d for d in kari() if d[0] >= since]
    for day, lat, lon, _source in days:
        meta = pictures.tiff(taken=f"{day.replace('-', ':')} 12:00:00", at=(lat, lon), place=place)
        (folder / f"IMG_{day}.jpg").write_bytes(pictures.jpeg(meta, salt=day.encode()))
    return len(days)


def library(folder: Path) -> Path:
    """An Apple photo library with the columns the reader needs, every other photo without a place."""
    root = folder / "Photos Library.photoslibrary"
    (root / "database").mkdir(parents=True)
    with closing(sqlite3.connect(root / "database" / "Photos.sqlite")) as con:
        con.execute(
            "CREATE TABLE ZASSET (Z_PK INTEGER PRIMARY KEY, ZUUID VARCHAR, ZDATECREATED TIMESTAMP,"
            " ZTRASHEDSTATE INTEGER, ZLATITUDE FLOAT, ZLONGITUDE FLOAT)"
        )
        con.execute(
            "CREATE TABLE ZADDITIONALASSETATTRIBUTES (Z_PK INTEGER PRIMARY KEY, ZASSET INTEGER,"
            " ZTIMEZONENAME VARCHAR)"
        )
        n = 0
        for day, lat, lon, _source in kari():
            noon = (datetime.fromisoformat(f"{day}T12:00:00+00:00") - APPLE_EPOCH).total_seconds()
            for where in ((lat, lon), (-180.0, -180.0)):
                n += 1
                con.execute("INSERT INTO ZASSET VALUES (?, ?, ?, 0, ?, ?)", (n, f"UUID-{n}", noon, *where))
                con.execute("INSERT INTO ZADDITIONALASSETATTRIBUTES VALUES (?, ?, 'Europe/Oslo')", (n, n))
        con.commit()
    return root


class Browser:
    """What a browser asks of the server, with the headers it sends."""

    def __init__(self, port: int) -> None:
        self.port = port

    def ask(self, method: str, path: str, form: dict[str, str] | None = None, **headers: str) -> Answer:
        sent = {"Host": f"127.0.0.1:{self.port}", **{k.replace("_", "-"): v for k, v in headers.items()}}
        body = None
        if form is not None:
            sent["Content-Type"] = "application/x-www-form-urlencoded"
            sent.setdefault("Origin", f"http://127.0.0.1:{self.port}")
            body = urlencode(form)
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)) as con:
            con.request(method, path, body, sent)
            answer = con.getresponse()
            return answer.status, answer.getheader("Location") or "", answer.read().decode("utf-8")

    def get(self, path: str, **headers: str) -> Answer:
        return self.ask("GET", path, **headers)

    def choose(self, path: Path, **headers: str) -> Answer:
        return self.ask("POST", first_year.READ_PATH, {"path": str(path)}, **headers)

    def wait(self) -> Answer:
        """The reading page asked again, as it asks itself, until it goes elsewhere or stops asking."""
        for _ in range(600):
            answer = self.get(first_year.READING_PATH)
            if 'http-equiv="refresh"' not in answer[2]:
                return answer
            time.sleep(0.05)
        raise AssertionError("still reading")


def reader(lb: Logbook) -> first_year.Reader:
    return start_command.reader(lb)


@pytest.fixture
def server(lb: Logbook) -> Iterator[serve.Server]:
    made = serve.make_server(lb, port=0)
    made.site.start = first_year.Start(made.site, reader(lb))
    thread = threading.Thread(target=made.serve_forever, daemon=True)
    thread.start()
    yield made
    made.site.start.close(30)
    made.shutdown()
    made.server_close()
    thread.join(10)


@pytest.fixture
def browser(server: serve.Server) -> Browser:
    return Browser(server.server_port)


# -- choose, wait, see -------------------------------------------------------------------------------------


def test_choose_a_folder_wait_and_the_year_is_there(home: Path, lb: Logbook, browser: Browser) -> None:
    n = photos(home / "Pictures" / "Phone")
    status, _, page = browser.get("/start")
    assert status == 200
    assert "Your Pictures folder" in page and f"{n:,} photos and videos in ~/Pictures" in page
    assert browser.choose(home / "Pictures")[:2] == (303, "/start/reading")
    assert browser.wait()[:2] == (303, "/life/typical-year")
    year = browser.get("/life/typical-year")[2]
    assert "Around 23 June you are near Bergen: all 7 years." in year
    assert 'href="/start"' in year, "more photos are one click away"
    assert lb.meta["seq"] == n
    assert lb.verify()[0]


def test_the_same_photos_chosen_again_write_nothing(home: Path, lb: Logbook, browser: Browser) -> None:
    n = photos(home / "Pictures")
    for _ in range(2):
        browser.choose(home / "Pictures")
        assert browser.wait()[1] == "/life/typical-year"
        assert lb.meta["seq"] == n


def test_apples_library_says_what_is_in_it_and_is_read(home: Path, lb: Logbook, browser: Browser) -> None:
    library(home / "Pictures")
    n = len(kari())
    page = browser.get("/start")[2]
    assert "Apple Photos" in page and f"{2 * n:,} photos and videos, {n:,} know where they were taken" in page
    assert "Your Pictures folder" not in page, "the library's own files are not offered as a folder"
    (path,) = re.findall(r'name="path" value="([^"]+)"', page)
    browser.choose(Path(path))
    assert browser.wait()[1] == "/life/typical-year"
    assert lb.meta["seq"] == 2 * n


def test_a_library_macos_keeps_closed_says_how_to_open_it(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = library(home / "Pictures")
    opened = Path.open

    def closed(self: Path, *a: object, **k: object) -> object:
        if self.name == "Photos.sqlite":
            raise PermissionError(1, "Operation not permitted")
        return opened(self, *a, **k)  # type: ignore[call-overload]

    monkeypatch.setattr(Path, "open", closed)
    page = browser.get("/start")[2]
    assert "Full Disk Access" in page and "Use these" not in page
    assert browser.choose(root)[0] == 400


def test_a_takeout_in_two_parts_is_one_choice(home: Path, lb: Logbook, browser: Browser) -> None:
    for n, (part, product) in enumerate((("Takeout", "Google Photos"), ("Takeout 2", "Google Fotos"))):
        album = home / "Downloads" / part / product / "Photos from 2024"
        album.mkdir(parents=True)
        (album / f"IMG_{n}.jpg").write_bytes(pictures.jpeg(salt=str(n).encode()))
        sidecar = {
            "title": f"IMG_{n}.jpg",
            "photoTakenTime": {"timestamp": str(1_720_000_000 + n)},
            "geoData": {"latitude": 59.91, "longitude": 10.75},
        }
        (album / f"IMG_{n}.jpg.json").write_text(json.dumps(sidecar), encoding="utf-8")
    (home / "Downloads" / "takeout-20260101.zip").write_bytes(b"PK")
    page = browser.get("/start")[2]
    assert page.count("Google Photos</h3>") == 1 and "2 photos and videos" in page
    assert "1 zip file from Google" in page
    browser.choose(home / "Downloads" / "Takeout")
    browser.wait()
    assert lb.meta["seq"] == 2


def test_a_few_years_are_no_typical_year_yet_and_the_page_says_so(home: Path, browser: Browser) -> None:
    photos(home / "Pictures", since="2024")
    browser.choose(home / "Pictures")
    status, _, page = browser.wait()
    assert status == 200 and "Not a year yet" in page
    assert "needs 4 years" in page and "this record has 2" in page and "Add more photos" in page


def test_photos_that_lost_their_place_are_named_as_the_reason(home: Path, browser: Browser) -> None:
    photos(home / "Pictures", place=False)
    browser.choose(home / "Pictures")
    page = browser.wait()[2]
    assert "0 know where they were taken" in page and "WhatsApp" in page


# -- another folder ----------------------------------------------------------------------------------------


def test_another_folder_is_found_by_clicking(home: Path, lb: Logbook, browser: Browser) -> None:
    n = photos(home / "Old, & more" / "Phone")
    (home / ".secret").mkdir()
    page = browser.get("/start/folder")[2]
    assert "Old, &amp; more" in page and ".secret" not in page
    assert "Use these" not in page, "the home folder itself is never read"
    page = browser.get(f"/start/folder?in={quote(str(home / 'Old, & more'), safe='')}")[2]
    assert f"{n:,} photos and videos, here and in the folders inside" in page
    browser.choose(home / "Old, & more")
    assert browser.wait()[1] == "/life/typical-year"
    assert lb.meta["seq"] == n


def test_a_folder_that_is_too_wide_or_gone_is_refused(home: Path, lb: Logbook, browser: Browser) -> None:
    for path, said in ((home, "much more than your photos"), (home / "gone", "not a folder")):
        status, _, page = browser.choose(path)
        assert status == 400 and said in page
    assert browser.choose(home.parent)[0] == 400
    assert browser.choose(Path("Pictures"))[0] == 400
    assert "It is not there" in browser.get(f"/start/folder?in={quote(str(home / 'gone'))}")[2]
    assert lb.meta["seq"] == 0


# -- while it reads ----------------------------------------------------------------------------------------


@pytest.fixture
def held(server: serve.Server, lb: Logbook) -> Iterator[Callable[[], None]]:
    """The reading held after its tenth photo, until the call."""
    go = threading.Event()
    real = reader(lb)

    def slow(name: str, path: Path, watch: Callable[[first_year.Drafts], first_year.Drafts]) -> object:
        def pausing(drafts: first_year.Drafts) -> first_year.Drafts:
            for n, draft in enumerate(watch(drafts)):
                if n == 10:
                    go.wait(30)
                yield draft

        return real(name, path, pausing)

    assert server.site.start is not None
    server.site.start.reader = slow
    yield go.set
    go.set()


def _until(true: Callable[[], bool]) -> None:
    for _ in range(600):
        if true():
            return
        time.sleep(0.02)
    raise AssertionError("never came")


def test_the_page_counts_and_stopping_keeps_what_was_read(
    home: Path, lb: Logbook, server: serve.Server, browser: Browser, held: Callable[[], None]
) -> None:
    n = photos(home / "Pictures")
    start = server.site.start
    assert start is not None
    browser.choose(home / "Pictures")
    _until(lambda: start.state is not None and start.state.read == 11)
    page = browser.get("/start/reading")[2]
    assert f"11 of {n:,} read. 11 know where they were taken, back to 2019." in page
    assert browser.get("/start")[:2] == (303, "/start/reading"), "one reading at a time"
    browser.choose(home / "Pictures")
    status, _, page = browser.ask("POST", "/places/review", {"id": "x"})
    assert status == 409 and "still being read" in page, "no form writes beside it"
    assert browser.ask("POST", first_year.STOP_PATH, {})[0] == 303
    held()
    assert "Not a year yet" in browser.wait()[2]
    assert 10 <= lb.meta["seq"] < n
    assert lb.verify()[0]


def test_a_reading_that_fails_says_so(home: Path, server: serve.Server, browser: Browser) -> None:
    photos(home / "Pictures", since="2025")

    def broken(*_: object) -> object:
        raise OSError("the disk went away")

    assert server.site.start is not None
    server.site.start.reader = broken
    browser.choose(home / "Pictures")
    page = browser.wait()[2]
    assert "That did not work" in page and "the disk went away" in page and "Choose again" in page


# -- who may ask -------------------------------------------------------------------------------------------


def test_only_this_machines_own_page_sees_folders_and_chooses(
    home: Path, lb: Logbook, browser: Browser
) -> None:
    photos(home / "Pictures", since="2025")
    lb.set_meta(phone={"origin": "https://box.example.ts.net", "login": "kari@example.org"})
    through = {"Tailscale_User_Login": "kari@example.org", "X_Forwarded_For": "100.64.0.7"}
    phone = {"Host": "box.example.ts.net", **through}
    assert browser.get("/people", **phone)[0] == 200, "the phone reads the Library"
    for path in ("/start", "/start/folder", "/start/reading"):
        status, _, page = browser.get(path, **phone)
        assert status == 403 and "Pictures" not in page
    assert browser.choose(home / "Pictures", Origin="https://box.example.ts.net", **phone)[0] == 403
    assert browser.choose(home / "Pictures", Origin="https://example.org")[0] == 403
    assert browser.choose(home / "Pictures", Sec_Fetch_Site="cross-site")[0] == 403
    assert browser.get("/start", Host="example.org")[0] == 421
    assert lb.meta["seq"] == 0


def test_plain_serve_has_no_first_run_pages(home: Path, lb: Logbook) -> None:
    site = serve.Site(lb)
    assert site.respond("/start").status == 404
    assert site.write(first_year.READ_PATH, {"path": str(home)}, "127.0.0.1", None).status == 404
    assert b"/start" not in site.respond("/life/typical-year").body


# -- the command -------------------------------------------------------------------------------------------


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """What the browser was opened at; the server itself is not run."""
    opened: list[str] = []

    def run(lb: Logbook, port: int, ready: Callable[[str], None], **_: object) -> None:
        ready(f"http://127.0.0.1:{port}")

    class Now(threading.Thread):
        def start(self) -> None:
            self.run()

    monkeypatch.setattr(serve, "serve", run)
    monkeypatch.setattr(start_command.service, "answering", lambda port: False)
    monkeypatch.setattr(start_command.threading, "Thread", Now)
    monkeypatch.setattr(start_command.webbrowser, "open", opened.append)
    monkeypatch.setattr(start_command, "_has_browser", lambda: True)
    monkeypatch.delenv("LOGBOOK_HOME", raising=False)
    return opened


def test_start_makes_the_record_then_opens_the_choice_then_the_year(
    home: Path, served: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(home)
    cli.main(["start"])
    assert (home / "Logbook" / "logbook.json").is_file()
    assert served == ["http://127.0.0.1:8765/start"]
    said = capsys.readouterr().out
    assert "http://127.0.0.1:8765/start" in said and "Ctrl-C" in said
    photos(home / "Pictures", since="2025")
    cli.main(["add", str(home / "Pictures")])
    cli.main(["start"])
    assert served[1:] == [f"http://127.0.0.1:8765{typical_year.PATH}"]
    cli.main(["start", "--no-browser"])
    assert len(served) == 2


def test_start_keeps_your_photos_out_of_the_demo_and_off_a_synced_folder(
    home: Path, served: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(home)
    Logbook.init(home / "Logbook", "Europe/Oslo").set_meta(demo=True)
    with pytest.raises(SystemExit) as e:
        cli.main(["start"])
    assert e.value.code == 2 and "demo" in capsys.readouterr().err
    monkeypatch.setenv("LOGBOOK_HOME", str(home / "Dropbox" / "Logbook"))
    with pytest.raises(SystemExit) as e:
        cli.main(["start"])
    assert e.value.code == 2 and "Dropbox" in capsys.readouterr().err
    assert served == [] and not (home / "Dropbox").exists()
