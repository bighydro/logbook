"""The Library built ahead of time (`library_build`, RFC 0047 §8): the doors and shelves written as
files beside the index, never in the record's folder, 0600; served as built, byte for byte the page
the server renders but for one sentence in the footer, without opening the index; today's Day always
rendered; a page no build wrote rendered once and kept; an act drops the pages it changed and asks for
a rebuild. On the Oslo persona's fortnight (`persona.py`), who does not exist."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from persona import persona_record
from timing import wait_until, within

from logbook import cli
from logbook.contrib import (
    close_log,
    day_photos,
    entities,
    library_build,
    photo_library,
    places_review,
    serve,
    spend,
)
from logbook.core import index as index_module
from logbook.core.store import Logbook

JUNE = datetime(2026, 6, 21, 10, 0, tzinfo=UTC)  # the fortnight's last day, the morning
TODAY = "2026-06-21"
WEDNESDAY = "2026-06-17"
LOOPBACK = "127.0.0.1"


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    return persona_record(tmp_path, monkeypatch)


def _built(lb: Logbook) -> tuple[library_build.Library, serve.Site, library_build.Result]:
    library = library_build.Library(lb, now=lambda: JUNE)
    site = serve.Site(lb, now=lambda: JUNE)
    return library, site, library_build.build(lb, site, library)


def _served(lb: Logbook, library: library_build.Library) -> serve.Site:
    return serve.Site(lb, now=lambda: JUNE, library=library)


def test_a_build_writes_every_door_beside_the_index_never_in_the_record(lb: Logbook) -> None:
    library, _site, result = _built(lb)
    pages = library.pages()
    assert set(library_build.DOORS) <= set(pages), set(library_build.DOORS) - set(pages)
    assert result.failed == {} and result.pages == len(pages)
    assert library.folder.parent == lb.index_path.parent, "beside the index, in the cache folder"
    assert lb.root not in library.folder.parents and library.folder != lb.root
    assert not any(p.name == library_build.FOLDER for p in lb.root.rglob("*")), "nothing in the record"
    for target, page in pages.items():
        assert page.file == library_build.file_name(target)
        assert "/" not in page.file and (library.folder / page.file).is_file()
    days = [t for t in pages if t.startswith("/day/")]
    assert f"/day/{TODAY}" not in pages, "today's Day is always rendered"
    assert "/day/2026-06-20" in days and "/day/2026-06-08" in days


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no POSIX modes; the folder is the user's")
def test_the_build_is_the_record_s_user_s_alone(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    assert library.folder.stat().st_mode & 0o777 == 0o700
    for f in library.folder.iterdir():
        assert f.stat().st_mode & 0o777 == 0o600, f.name


def test_a_build_writes_nothing_to_the_record(lb: Logbook) -> None:
    seq, head = lb.meta["seq"], lb.meta["head"]
    _built(lb)
    lb = Logbook(lb.root)
    assert (lb.meta["seq"], lb.meta["head"]) == (seq, head), "no crossing line: the build is not an export"


def test_a_built_page_is_the_server_s_page_and_says_when_it_was_built(lb: Logbook) -> None:
    library, site, _result = _built(lb)
    for target in ("/", "/people", "/days", f"/day/{WEDNESDAY}"):
        path, _, query = target.partition("?")
        page, body = library.page(target) or pytest.fail(target)
        assert body == library_build.stamped(site.respond(path, query).body, "12:00"), target
        assert b'<span class="built">built 12:00</span></footer>' in body
        assert page.status == 200 and page.head == lb.meta["head"]


def test_a_built_page_is_answered_without_opening_the_index(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    library, _site, _result = _built(lb)
    served = _served(lb, library)

    def opened(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("a built page opened the index")

    monkeypatch.setattr(index_module.Index, "open", opened)
    for target in ("/", "/people", "/journeys", "/world", "/gaps", f"/day/{WEDNESDAY}"):
        path, _, query = target.partition("?")
        response = served.respond(path, query)
        assert response.status == 200 and b"built 12:00" in response.body, target
    csp = served.respond("/world").csp
    assert "script-src" in csp, "a page keeps the policy it was answered with"


def test_the_build_is_served_as_built_after_the_head_moves_but_today_is_live(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    served = _served(lb, library)
    before = served.respond("/people").body
    lb.append(
        at="2026-06-21T07:00:00Z",
        source="manual",
        kind="note",
        tier=2,
        payload={"schema": "note/v1", "text": "The harbour office opens at nine."},
    )
    after = served.respond("/people").body
    assert b"The harbour office opens at nine." not in after, "static: as of the build"
    stale = ' · <span class="built stale">the record changed at [^<]*, after this build</span>'
    note = re.search(stale.encode("utf-8"), after)
    assert note is not None, "the footer says the record changed after the build"
    assert after.replace(note.group(0), b"") == before, "the build's page, but for that sentence"
    today = served.respond(f"/day/{TODAY}").body.decode("utf-8")
    assert "The harbour office opens at nine." in today and "built 12:00" not in today


def test_a_page_no_build_wrote_is_rendered_once_and_kept(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    served = _served(lb, library)
    target = "/days?from=2026-06-09&to=2026-06-11"
    assert target not in library.pages()
    first = served.respond("/days", "from=2026-06-09&to=2026-06-11")
    assert first.status == 200
    kept = library.pages()[target]
    assert kept.asked
    again = served.respond("/days", "from=2026-06-09&to=2026-06-11")
    assert again.body == library_build.stamped(first.body, "12:00")
    rebuilt = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert target in library.pages() and rebuilt.failed == {}, "the next build builds it again"


def test_an_unchanged_page_is_a_304_by_its_built_tag(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    served = _served(lb, library)
    tag = served.respond("/people").etag
    assert tag is not None and tag.startswith('"b-')
    assert served.respond("/people", "", tag).status == 304


def test_an_act_drops_the_page_it_returns_to_and_asks_for_a_rebuild(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    asked: list[str] = []
    served = serve.Site(lb, now=lambda: JUNE, library=library, on_act=lambda: asked.append("rebuild"))
    day = "2026-06-20"
    assert f"/day/{day}" in library.pages()
    form = {"act": "reflect", "text": "We sailed home before the wind turned."}
    answered = served.write(f"/day/{day}/reflect", form, LOOPBACK, None)
    assert answered.status == 303
    assert f"/day/{day}" not in library.pages() and "/" not in library.pages()
    assert "/people" in library.pages(), "the rest is the rebuild's, in the background"
    assert asked == ["rebuild"]
    page = served.respond(f"/day/{day}").body.decode("utf-8")
    assert "We sailed home before the wind turned." in page, "the owner sees what was written"


def test_a_refused_act_drops_nothing(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    served = serve.Site(lb, now=lambda: JUNE, library=library, on_act=lambda: pytest.fail("no rebuild"))
    before = set(library.pages())
    refused = served.write("/day/2026-06-20/reflect", {"act": "reflect", "text": "x"}, "10.0.0.5", None)
    assert refused.status == 403
    assert set(library.pages()) == before


def test_a_form_refused_as_older_than_the_record_drops_its_page_so_the_reload_is_current(lb: Logbook) -> None:
    """A built Day carries its forms as the day was at the build; a sync since may make one older than
    the record (409). The reload must not be the same built page again."""
    library, _site, _result = _built(lb)
    served = serve.Site(lb, now=lambda: JUNE, library=library, on_act=lambda: pytest.fail("nothing written"))
    day = "2026-06-19"
    form = {"act": "reflect", "text": "Said aloud.", "dictation": "0190a1b2-0000-7000-8000-000000000000"}
    refused = served.write(f"/day/{day}/reflect", form, LOOPBACK, None)
    assert refused.status == 409
    assert f"/day/{day}" not in library.pages() and "/" in library.pages()
    assert "built 12:00" not in served.respond(f"/day/{day}").body.decode("utf-8")
    assert library_build.touched(
        ["/people", "/people?year=2026", "/people/x", "/peoplex"], "/people/review", 409, "", {}
    ) == [
        "/people",
        "/people?year=2026",
        "/people/x",
    ]


def test_a_full_build_removes_what_it_no_longer_names(lb: Logbook) -> None:
    library, site, _result = _built(lb)
    stray = "/days?from=2026-06-01&to=2026-06-02"
    library.put(stray, site.respond("/days", "from=2026-06-01&to=2026-06-02"), "x")
    page = library.pages()[stray]
    library_build.build(lb, site, library, full=True)
    assert stray not in library.pages() and not (library.folder / page.file).exists()


def test_two_builds_never_run_at_once_and_a_dead_builder_s_lock_is_taken_over(lb: Logbook) -> None:
    library = library_build.Library(lb, now=lambda: JUNE)
    with library.building(), pytest.raises(library_build.Busy):
        library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    lock = library.folder / library_build.LOCK
    lock.write_text(json.dumps({"pid": 2**22 + 12345, "since": "2026-06-21T03:00:00Z"}), encoding="utf-8")
    result = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert result.pages > 0 and not lock.exists()


def test_the_rebuilder_builds_once_for_many_acts(lb: Logbook) -> None:
    library = library_build.Library(lb, now=lambda: JUNE)
    site = serve.Site(lb, now=lambda: JUNE, library=library)
    rebuilder = library_build.Rebuilder(lb, site, library).start()
    try:
        for _ in range(5):
            rebuilder.kick()
        _wait_for(rebuilder, 1)
        assert "/" in library.pages()
        # every ask taken (none is left to begin), then the thread ended: the count is final
        wait_until(lambda: rebuilder.wanted() == 0, within(120), "the asks taken")
        rebuilder.stop()
        rebuilder._thread.join(within(120))
        assert not rebuilder._thread.is_alive()
        assert rebuilder.builds <= 2, "five asks while one build ran: at most one more"
    finally:
        rebuilder.stop()


def test_serve_build_builds_and_says_so_in_one_line(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["serve", "--build"])
    out = capsys.readouterr().out
    assert out.startswith("library: ") and " pages, " in out and " written, " in out
    assert library_build.Library(lb).built()["full"] is True


def test_the_server_answers_from_the_build_over_http(lb: Logbook) -> None:
    import http.client

    library, _site, _result = _built(lb)
    server = serve.Server(0, _served(lb, library))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection(LOOPBACK, server.server_address[1], timeout=within(10))
        conn.request("GET", "/people")
        answer = conn.getresponse()
        body = answer.read()
        assert answer.status == 200 and b"built 12:00" in body
        assert answer.getheader("ETag", "").startswith('"b-')
    finally:
        server.shutdown()
        server.server_close()
    assert os.environ.get("LOGBOOK_HOME")  # the conftest's, never the shell's


def test_a_build_names_its_pages_a_few_times_not_once_a_page(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(library_build, "SAVE_EVERY", 10)
    library = library_build.Library(lb, now=lambda: JUNE)
    saved: list[int] = []
    real = library_build.Library._save

    def counted(self: library_build.Library, pages: Any, built: Any) -> None:
        saved.append(len(pages))
        real(self, pages, built)

    monkeypatch.setattr(library_build.Library, "_save", counted)
    result = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert result.pages > library_build.SAVE_EVERY
    assert len(saved) <= result.pages // library_build.SAVE_EVERY + 3, saved
    assert library_build.Library(lb).pages().keys() == library.pages().keys(), (
        "what was saved is what was built"
    )


# -- incremental: what the lines since the last build touched ---------------------------------------------


def _note(lb: Logbook, at: str, text: str) -> None:
    lb.append(at=at, source="manual", kind="note", tier=2, payload={"schema": "note/v1", "text": text})


def test_a_build_after_a_day_renders_what_the_day_touched_and_every_door(lb: Logbook) -> None:
    library, _site, _first = _built(lb)
    before = library.pages()
    assert library.built()["full"] is True
    _note(lb, "2026-06-15T10:00:00Z", "The boat is back in the water.")
    second = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    built = library.built()
    assert built["full"] is False and second.pages < len(before)
    after = library.pages()
    for day in ("2026-06-15", "2026-06-14"):  # the day, and the day before (its night)
        assert (
            after[f"/day/{day}"].at != before[f"/day/{day}"].at
            or after[f"/day/{day}"].etag != before[f"/day/{day}"].etag
        )
    assert after["/day/2026-06-10"].at == before["/day/2026-06-10"].at, (
        "a day nothing touched is left as built"
    )
    page = library.page("/day/2026-06-15")
    assert page is not None and b"The boat is back in the water." in page[1]
    for door in library_build.DOORS:
        assert door in after, door
    assert set(after) >= set(before), "an incremental build removes nothing"


def test_nothing_appended_renders_the_doors_and_no_day(lb: Logbook) -> None:
    library, _site, _first = _built(lb)
    before = library.pages()
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    after = library.pages()
    assert all(after[t].at == before[t].at for t in before if t.startswith("/day/"))
    assert library.built()["full"] is False


def test_a_resolution_a_setting_or_full_builds_every_page(lb: Logbook) -> None:
    library, _site, _first = _built(lb)
    lb.append(
        at="2026-06-20T09:00:00Z",
        source="manual",
        kind="resolution",
        tier=2,
        payload={
            "schema": "resolution/v1",
            "ref": {"kind": "email", "value": "new.friend@example.org"},
            "entity": {"type": "person", "id": "019ea000-0000-7000-8000-00000000f00d", "registry": "logbook"},
            "label": "Nora Nordmann",
            "method": "owner",
        },
    )
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert library.built()["full"] is True, "who is who changed: every page"
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert library.built()["full"] is False
    (lb.root / "policy").mkdir(exist_ok=True)
    (lb.root / "policy" / "stays.json").write_text('{"stay_min_s": 900}', encoding="utf-8")
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert library.built()["full"] is True, "a setting changed: every page"
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library, full=True)
    assert library.built()["full"] is True


def test_serve_build_full_says_every_page(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["serve", "--build"])
    assert "(every page;" in capsys.readouterr().out
    cli.main(["serve", "--build"])
    assert "(what changed since the last;" in capsys.readouterr().out
    cli.main(["serve", "--build", "--full"])
    assert "(every page;" in capsys.readouterr().out


def test_a_log_names_the_kind_of_a_slow_page_and_never_its_address() -> None:
    result = library_build.Result(
        4,
        4,
        0,
        9.0,
        {},
        [("/life/chapters", 4.5), ("/people/kari-id?year=2026", 3.0), ("/search?q=kari", 1.0)],
    )
    assert result.slowest_text() == "slowest: /life/chapters 4.5 s, /people/…?year 3 s, /search?q 1 s"


def test_a_build_names_its_slowest_pages(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    library, _site, result = _built(lb)
    slowest = library.built()["slowest"]
    assert 0 < len(slowest) <= library_build.SLOWEST
    assert [s for _t, s in slowest] == sorted((s for _t, s in slowest), reverse=True)
    assert all(t in library.pages() for t, _s in slowest)
    assert result.slowest == [(t, s) for t, s in slowest]
    cli.main(["serve", "--build"])
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("library: ") and lines[1].startswith("  slowest: ")


def test_a_page_that_says_what_it_read_is_rendered_again_only_for_a_line_of_that() -> None:
    def page(reads: list[Any] | None) -> library_build.Page:
        return library_build.Page("f.html", 200, None, None, "e", "2026-06-21T10:00:00Z", "h", reads=reads)

    built = {
        "/trips?year=2024": page(["2024-01-01", "2025-01-02", []]),
        "/trips?year=2025": page(["2025-01-01", "2026-01-02", []]),
        "/trips?year=2026": page(["2026-01-01", "2026-06-23", []]),
        "/journeys?year=2024": page(["2023-12-01", "2025-02-14", ["draft"]]),
        "/journeys": page(["2025-12-01", "2026-06-23", ["draft"]]),  # the door: this year's
        "/people?year=2024": page(None),
    }

    def wanted(target: str, days: set[str], kinds: set[str], new_years: bool = False) -> bool:
        return library_build._wanted_since(target, days, kinds, built, new_years)

    june = ({"2026-06-15"}, {"note"})
    assert not wanted("/trips?year=2024", *june)
    assert wanted("/trips?year=2026", *june)
    assert wanted("/trips?year=2024", {"2024-03-01"}, {"note"}), "a backfill into the year"
    assert wanted("/trips?year=2025", {"2026-01-01"}, {"note"}), "the night after the year's last day"
    assert not wanted("/trips?year=2025", {"2026-01-05"}, {"note"})
    assert wanted("/trips?year=2024", {"2027-01-02"}, {"location"}, True), "a new year: every pager names it"
    assert wanted("/trips?year=2023", *june), "a year no build wrote"
    assert not wanted("/journeys?year=2024", *june), "this year's journeys are the door's, not a new year"
    assert wanted("/journeys?year=2024", {"2025-02-01"}, {"note"}), "a journey that ran on past the year"
    assert wanted("/journeys?year=2024", {"2026-06-15"}, {"draft"}), "a draft names any journey"
    assert wanted("/people?year=2024", *june), "a page that says nothing reads the whole record"
    assert not wanted("/trips?year=2024", {"2027-01-02"}, {"event"}), "a meeting booked ahead names no year"


def test_the_trips_and_the_journeys_say_what_they_read(lb: Logbook) -> None:
    site = serve.Site(lb, now=lambda: JUNE)
    trips = site.respond("/trips", "year=2026")
    assert trips.reads is not None and trips.reads.first == "2026-06-08" and not trips.reads.kinds
    journeys = site.respond("/journeys", "year=2026")
    assert journeys.reads is not None and "draft" in journeys.reads.kinds
    assert site.respond("/people", "").reads is None, "the People page reads the whole record"


def test_a_build_on_workers_writes_the_pages_one_process_writes(lb: Logbook, tmp_path: Path) -> None:
    one = library_build.Library(lb, now=lambda: JUNE)
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), one)
    pages = {t: one.page(t) for t in one.pages()}
    shutil.rmtree(library_build.folder_of(lb))
    two = library_build.Library(lb, now=lambda: JUNE)
    result = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), two, workers=2)
    assert result.failed == {}
    assert set(two.pages()) == set(pages)
    for target, (page, body) in ((t, two.page(t)) for t in two.pages()):  # type: ignore[misc]
        before, body_before = pages[target]  # type: ignore[misc]
        assert body == body_before, target
        assert (page.status, page.reads, page.etag) == (before.status, before.reads, before.etag), target


def test_a_small_record_builds_in_one_process_and_the_setting_says_how_many(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert library_build.workers_default(lb) == 1
    monkeypatch.setenv(library_build.WORKERS_ENV, "3")
    assert library_build.workers_default(lb) == 3
    monkeypatch.setattr(library_build, "WORKERS_FROM", 0)
    monkeypatch.delenv(library_build.WORKERS_ENV)
    assert 1 <= library_build.workers_default(lb) <= library_build.WORKERS_MOST


def _serve_given(monkeypatch: pytest.MonkeyPatch, *args: str) -> dict[str, Any]:
    """What `logbook serve <args>` hands the server: `serve.serve` caught, nothing bound."""
    given: dict[str, Any] = {}
    monkeypatch.setattr(serve, "serve", lambda lb, **kw: given.update(kw))
    cli.main(["serve", *args])
    return given


def test_serve_is_built_by_default_under_the_limit(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    given = _serve_given(monkeypatch)
    assert given["built"] is True, "built by default: a heavy page is a file, never read while you wait"
    assert given["limit_s"] == serve.LIMIT_S, "a page no build holds is read under the limit"
    assert _serve_given(monkeypatch, "--live")["built"] is False, "--live renders every page"
    assert _serve_given(monkeypatch, "--live")["limit_s"] == float("inf"), "live, a page is read to its end"
    assert _serve_given(monkeypatch, "--live", "--limit", "0")["limit_s"] == float("inf")


def test_serve_built_answers_from_the_build_under_the_limit(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = _serve_given(monkeypatch, "--built")
    assert given["built"] is True and given["limit_s"] == serve.LIMIT_S == 15.0
    assert _serve_given(monkeypatch, "--built", "--limit", "0")["limit_s"] == float("inf")


def test_serve_live_takes_a_limit_when_given(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    given = _serve_given(monkeypatch, "--live", "--limit", "15")
    assert given["built"] is False and given["limit_s"] == 15.0


# -- the lab's review (#382's list, after v1.0) -----------------------------------------------------------


def _wait_for(rebuilder: library_build.Rebuilder, builds: int) -> None:
    wait_until(lambda: rebuilder.builds >= builds, within(120), "the rebuild did not finish")


def test_the_rebuilder_renders_each_page_anew_on_a_site_of_its_own(lb: Logbook) -> None:
    """The server's own site answers from the build: a rebuild through it would keep the built bytes
    again, with a second "built" note, and mark them asked. Its own site, with no build, renders."""
    library, _site, _result = _built(lb)
    asked_before = {t for t, p in library.pages().items() if p.asked}
    served = _served(lb, library)
    _note(lb, "2026-06-20T09:00:00Z", "Kari Nordmann rowed out to the skerry.")
    rebuilder = library_build.Rebuilder(lb, served, library).start()
    try:
        rebuilder.kick()
        _wait_for(rebuilder, 1)
    finally:
        rebuilder.stop()
    page = library.page("/day/2026-06-20") or pytest.fail("the Day is built")
    assert b"Kari Nordmann rowed out to the skerry." in page[1], "rendered anew, not the build kept again"
    for target, (found, body) in ((t, library.page(t) or pytest.fail(t)) for t in library.pages()):
        assert body.count(b'class="built"') <= 1, f"{target}: one built note, never two"
        assert found.asked == (target in asked_before), f"{target}: a rebuild marks no page asked"
    assert rebuilder.site is served and rebuilder.site.library is library, "the server's site is its own"


def test_a_built_page_at_an_older_head_is_served_and_asks_for_one_rebuild_of_that_head(lb: Logbook) -> None:
    """A CLI act or a sync moves the head under a running server: the built page is still answered (its
    footer says when it was built) and one rebuild of the new head is asked for, however many pages are
    asked for meanwhile."""
    library, _site, _result = _built(lb)
    stale: list[str] = []
    served = serve.Site(lb, now=lambda: JUNE, library=library, on_stale=stale.append)
    assert b"built 12:00" in served.respond("/people").body
    assert stale == [], "the build is at the record's head: nothing to ask"
    _note(lb, "2026-06-19T09:00:00Z", "Ola Nordmann mended the jetty.")
    head = str(Logbook(lb.root).meta["head"])
    for door in ("/people", "/days", "/people"):
        answered = served.respond(door)
        assert answered.status == 200 and b"built 12:00" in answered.body, "the last built page, meanwhile"
    assert stale and set(stale) == {head}, "the page told the server which head it is older than"

    rebuilder = library_build.Rebuilder(lb, served, library)
    rebuilder.stale(str(library.built()["head"]))
    assert not rebuilder.wanted(), "the head the build is at: no rebuild"
    rebuilder.stale(head)
    rebuilder.stale(head)
    assert rebuilder.wanted() == 1, "one rebuild per head"
    rebuilder.start()
    try:
        _wait_for(rebuilder, 1)
        rebuilder.stale(head)  # asked again once it is built at that head: nothing more
        assert rebuilder.wanted() == 0 and rebuilder.builds == 1
    finally:
        rebuilder.stop()
    assert library.built()["head"] == head
    page = library.page("/day/2026-06-19") or pytest.fail("the Day is built")
    assert b"Ola Nordmann mended the jetty." in page[1]


def test_new_lines_wait_for_a_pause_between_builds_and_an_act_does_not(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sync every ten minutes moves the head as often as a build takes: with a page open the builds
    would follow each other without end. The next one for new lines alone waits `PAUSE_S` from the end
    of the last; an act on a page, and a close that ended, are built for at once."""
    library, _site, _result = _built(lb)
    began: list[str] = []
    build = library_build.build

    def counted(lb: Logbook, *args: Any, **kwargs: Any) -> library_build.Result:
        began.append(str(lb.meta["head"]))
        return build(lb, *args, **kwargs)

    monkeypatch.setattr(library_build, "build", counted)
    monkeypatch.setattr(library_build.Rebuilder, "RETRY_S", 0.05)
    rebuilder = library_build.Rebuilder(lb, _served(lb, library), library).start()

    def moved(text: str) -> str:
        _note(lb, "2026-06-19T09:00:00Z", text)
        return str(Logbook(lb.root).meta["head"])

    try:
        rebuilder.stale(moved("Ola Nordmann mended the jetty."))
        _wait_for(rebuilder, 1)  # none before it: at once
        second = moved("Ola Nordmann painted the jetty.")
        rebuilder.stale(second)
        time.sleep(0.5)
        assert len(began) == 1 and rebuilder.wanted() == 1, "it waits, and is not forgotten"
        rebuilder.kick()
        _wait_for(rebuilder, 2)
        assert began[1] == second and rebuilder.wanted() == 0, "the act's build read the new lines too"
        third = moved("Ola Nordmann left the jetty.")
        rebuilder.stale(third)
        rebuilder.stale(third, now=True)  # as when a close has ended (`_after_close`)
        _wait_for(rebuilder, 3)
        monkeypatch.setattr(library_build.Rebuilder, "PAUSE_S", 0.3)
        fourth = moved("Ola Nordmann came back to the jetty.")
        rebuilder.stale(fourth)
        _wait_for(rebuilder, 4)  # nobody asks again: the pause ends and it is built
        assert began[3] == fourth
    finally:
        rebuilder.stop()


def test_the_server_tells_its_rebuilder_of_a_page_older_than_the_head(lb: Logbook) -> None:
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE))
    server = serve.make_server(lb, port=0, built=True)
    try:
        assert server.rebuilder is not None
        assert server.site.on_stale == server.rebuilder.stale
        assert server.rebuilder.site is server.site
    finally:
        server.server_close()


def _held_by_another_process(library: library_build.Library) -> Path:
    """`building.lock` naming a live process that is not this one (this one's parent)."""
    lock = library.folder / library_build.LOCK
    lock.write_text(json.dumps({"pid": os.getppid(), "since": "2026-06-21T03:00:00Z"}), encoding="utf-8")
    return lock


def test_the_server_writes_pages_json_only_under_the_build_lock(lb: Logbook) -> None:
    """Another process building (the 06:00 close) holds the lock and writes `pages.json` whole at its
    end: the server's own additions and drops never write it meanwhile, so neither loses the other's.
    A drop is still kept in this process: the dropped page is rendered, never the build's."""
    library, _site, _result = _built(lb)
    lock = _held_by_another_process(library)
    manifest = library.folder / library_build.MANIFEST
    before = manifest.read_bytes()
    served = serve.Site(lb, now=lambda: JUNE, library=library, on_act=lambda: None)
    assert served.respond("/days", "from=2026-06-09&to=2026-06-11").status == 200
    day = "2026-06-20"
    form = {"act": "reflect", "text": "Per Hansen brought the charts back."}
    assert served.write(f"/day/{day}/reflect", form, LOOPBACK, None).status == 303
    assert manifest.read_bytes() == before, "pages.json written outside the build lock"
    page = served.respond(f"/day/{day}").body.decode("utf-8")
    assert "Per Hansen brought the charts back." in page and "built 12:00" not in page
    assert lock.exists(), "the other process's lock is left to it"
    lock.unlink()
    library.drop(["/gaps"])  # the lock free: taken for the write, and let go
    assert "/gaps" not in json.loads(manifest.read_bytes())["pages"] and not lock.exists()
    assert not list(library.folder.glob(".*.tmp")), "moved into place whole"


def test_a_drop_another_build_did_not_see_stays_dropped_after_it_writes_pages_json(lb: Logbook) -> None:
    library, site, _result = _built(lb)
    seq = int(lb.meta["seq"])  # what the other process's build read, begun before the act
    _note(lb, "2026-06-20T09:00:00Z", "The act the drops are for.")
    lock = _held_by_another_process(library)
    library.drop(["/people"])  # the lock another's: kept here only
    assert library.page("/people") is None
    lock.unlink()
    library.drop(["/days"])  # the lock free: written to pages.json, and kept here too
    # the other build, ending a while after the act on a clock of its own, writes the pages as it read them
    other = library_build.Library(lb, now=lambda: JUNE + timedelta(minutes=5))
    other.put("/people", site.respond("/people"), "x", seq=seq)
    other.put("/days", site.respond("/days"), "x", seq=seq)
    assert "/people" in other.pages() and "/days" in other.pages()
    assert library.page("/people") is None, "built before the act: still dropped here"
    assert library.page("/days") is None, "the same, whichever branch the drop took"
    later = int(Logbook(lb.root).meta["seq"])
    other.put("/people", site.respond("/people"), "y", seq=later)
    assert library.page("/people") is not None, "built after the act: served"


def test_a_built_page_records_the_tiers_it_was_built_at_and_serves_only_that_gate(lb: Logbook) -> None:
    library = library_build.Library(lb, now=lambda: JUNE)
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE, tiers=(1,)), library)
    assert library.built()["tiers"] == [1]
    assert all(p.tiers == [1] for p in library.pages().values())
    every = serve.Site(lb, now=lambda: JUNE, library=library)
    assert b"built 12:00" not in every.respond("/people").body, "a tier-1 page never answers every tier"
    assert library.pages()["/people"].tiers == [1], "and never kept over the gate it was built at"
    one = serve.Site(lb, now=lambda: JUNE, library=library, tiers=(1,))
    assert b"built 12:00" in one.respond("/people").body, "the gate it was built at"
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert library.built()["full"] is True, "another gate: every page again"
    assert all(p.tiers is None for p in library.pages().values())
    assert b"built 12:00" in every.respond("/people").body
    assert b"built 12:00" not in one.respond("/people").body, "an every-tier page never answers tier 1"


def test_a_built_page_that_names_no_tiers_is_never_served(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    manifest = library.folder / library_build.MANIFEST
    data = json.loads(manifest.read_bytes())
    for page in data["pages"].values():
        del page["tiers"]
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert b"built 12:00" not in _served(lb, library).respond("/people").body, "built before tiers were kept"


def test_a_build_of_a_few_pages_does_not_hide_that_the_rest_are_older_than_the_head(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    old = library.built()["head"]
    _note(lb, "2026-06-19T09:00:00Z", "Ines Nordmann painted the shed.")
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library, only=["/gaps"])  # a page asked for
    assert library.built()["head"] == old, "the build's head is that of its last whole build"
    stale: list[str] = []
    served = serve.Site(lb, now=lambda: JUNE, library=library, on_stale=stale.append)
    assert b"built 12:00" in served.respond("/people").body
    assert stale == [str(Logbook(lb.root).meta["head"])]


def test_a_rebuild_that_failed_is_tried_again_for_the_same_head(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    library, _site, _result = _built(lb)
    _note(lb, "2026-06-19T09:00:00Z", "Per Hansen came by with coffee.")
    head = str(Logbook(lb.root).meta["head"])
    said: list[str] = []
    heard = threading.Event()

    def say(text: str) -> None:
        said.append(text)
        heard.set()

    def full_disk(*_args: Any, **_kwargs: Any) -> library_build.Result:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(library_build, "build", full_disk)
    rebuilder = library_build.Rebuilder(lb, _served(lb, library), library, say).start()
    try:
        rebuilder.stale(head)
        assert heard.wait(within(60)) and "failed" in said[0]
        heard.clear()
        rebuilder.stale(head)
        assert heard.wait(within(60)) and len(said) == 2, "the same head, tried again"
    finally:
        rebuilder.stop()


def test_the_build_lock_is_let_go_only_while_it_is_this_library_s(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    lock = library.folder / library_build.LOCK
    with library.building():
        lock.write_text(json.dumps({"pid": os.getppid()}), encoding="utf-8")  # taken over by another
    assert lock.exists(), "another process's lock is never removed"
    lock.unlink()
    lock.write_text("", encoding="utf-8")  # another process between creating it and naming itself
    with pytest.raises(library_build.Busy):
        library.save()
    assert lock.exists()


def test_a_lock_this_library_left_behind_is_taken_back(lb: Logbook) -> None:
    """Windows may refuse to remove the lock while another process reads it: the file stays, naming
    this process; the next write takes it back rather than calling itself busy for ever."""
    library, _site, _result = _built(lb)
    with library.building():
        held = (library.folder / library_build.LOCK).read_bytes()
    (library.folder / library_build.LOCK).write_bytes(held)
    library.save()
    with library.building():
        pass
    other = library_build.Library(lb, now=lambda: JUNE)
    (library.folder / library_build.LOCK).write_bytes(held)
    with pytest.raises(library_build.Busy):
        other.save()  # another Library of this process never takes it


def test_clearing_leaves_a_build_this_process_runs(lb: Logbook) -> None:
    library, _site, _result = _built(lb)
    with library.building():
        library_build.clear(lb)
        assert (library.folder / library_build.MANIFEST).exists()


# -- served built: the note as of now, the rebuild apart (session 05 of the life review) ----------------


def test_a_built_page_says_when_it_was_built_and_when_the_record_changed_after_it(lb: Logbook) -> None:
    """The note is said as the page is served: the day too once it is another day, and a second
    sentence once the record has lines the build did not read (a sync, a CLI act), with its own tag."""
    library, _site, _result = _built(lb)
    served = _served(lb, library)
    fresh = served.respond("/people")
    assert b'<span class="built">built 12:00</span></footer>' in fresh.body
    assert b"the record changed" not in fresh.body
    assert fresh.etag == library.pages()["/people"].etag, "the page as written, its tag as written"

    later = library_build.Library(lb, now=lambda: JUNE + timedelta(days=1))
    next_day = serve.Site(lb, now=lambda: JUNE + timedelta(days=1), library=later).respond("/people")
    assert b'<span class="built">built 21 Jun 12:00</span>' in next_day.body, "another day names the day"

    _note(lb, "2026-06-21T09:30:00Z", "Ola Nordmann tied up at the jetty.")
    record = lb.root / "logbook.json"
    os.utime(record, (JUNE.timestamp() + 1800, JUNE.timestamp() + 1800))  # the sync at 12:30, local
    stale = served.respond("/people")
    assert stale.status == 200 and b"built 12:00" in stale.body, "the built page, meanwhile"
    assert b'<span class="built stale">the record changed at 12:30, after this build</span></footer>' in (
        stale.body
    )
    assert stale.body.count(b'class="built"') == 1 and stale.etag != fresh.etag, "another page to a browser"
    assert served.respond("/people", if_none_match=stale.etag).status == 304
    assert served.respond("/people", if_none_match=fresh.etag).status == 200, "the old tag is the old note"


def test_the_server_s_rebuild_renders_in_processes_of_its_own(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is rendered in the server's process: its pages are read in a process of their own, so a
    rebuild after a sync never slows the Day the phone asks for meanwhile. The worker shows the
    server's voice as the server would (here, why this machine cannot hear a recording)."""
    library, _site, _result = _built(lb)
    voice = serve.Voice(None, "the model is not on this machine")
    served = serve.Site(lb, now=lambda: JUNE, library=library, voice=voice)
    here: list[str] = []
    real = library_build._render_one

    def counted(site: serve.Site, target: str) -> Any:
        here.append(target)
        return real(site, target)

    monkeypatch.setattr(library_build, "_render_one", counted)
    _note(lb, "2026-06-20T09:00:00Z", "Kari Nordmann rowed out to the skerry.")
    rebuilder = library_build.Rebuilder(lb, served, library).start()
    try:
        rebuilder.kick()
        _wait_for(rebuilder, 1)
    finally:
        rebuilder.stop()
    assert library.built()["apart"] is True and here == [], "every page rendered in another process"
    page = library.page("/day/2026-06-20") or pytest.fail("the Day is built")
    assert b"Kari Nordmann rowed out to the skerry." in page[1]
    alone = serve.Site(lb, now=lambda: JUNE, voice=voice).respond("/day/2026-06-20")
    assert page[1] == library_build.stamped(alone.body, "12:00"), "the server's page, byte for byte"
    assert b"To reflect by voice here: the model is not on this machine." in page[1]


# -- a build that does not end (session 05 of the life review, 16 Dec 2026) --------------------------------


class _Stop(BaseException):
    """The build's process gone in the middle of a build (a restart, a crash): nothing after it runs."""


def _stopped_build(lb: Logbook, monkeypatch: pytest.MonkeyPatch, after: int) -> library_build.Library:
    """A first full build that stops after `after` pages, `pages.json` written every two, as a server
    restarted in the middle of its build leaves it: its pages kept, no last build, the lock gone."""
    library = library_build.Library(lb, now=lambda: JUNE)
    monkeypatch.setattr(library_build, "SAVE_EVERY", 2)
    real = library_build.Library.put
    count = {"n": 0}

    def put(self: library_build.Library, *args: Any, **kwargs: Any) -> Any:
        count["n"] += 1
        if count["n"] > after:
            raise _Stop()
        return real(self, *args, **kwargs)

    monkeypatch.setattr(library_build.Library, "put", put)
    with pytest.raises(_Stop):
        library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    monkeypatch.setattr(library_build.Library, "put", real)
    return library_build.Library(lb, now=lambda: JUNE)  # what the stopped process left on disk


def test_a_build_says_how_far_it_got_and_the_gear_never_says_nothing_is_built(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = _stopped_build(lb, monkeypatch, after=9)
    built = library.built()
    assert "when" not in built, "the build did not end"
    progress = built["building"]
    assert progress["done"] == 8 and progress["of"] > 8 and progress["full"] is True
    assert len(library.pages()) == 8, "the pages written so far are named, and served"
    assert not (library.folder / library_build.LOCK).exists(), "the lock goes with the build"
    found = library.underway()
    assert found is not None and found[1] is False, "stopped: no live process holds the lock"
    page = serve.Site(lb, now=lambda: JUNE, library=library).respond("/gear/build").body.decode("utf-8")
    assert "Nothing is built ahead" not in page
    assert "stopped at 8 of" in page and "the next build goes on from there" in page

    # a live process holding the lock (here, this one): being built, how far so far
    lock = library.folder / library_build.LOCK
    lock.write_text(json.dumps({"pid": os.getpid(), "since": "2026-06-21T10:00:00Z", "by": "another"}))
    try:
        page = serve.Site(lb, now=lambda: JUNE, library=library).respond("/gear/build").body.decode("utf-8")
        assert "Being built since today 12:00: 8 of" in page and "pages so far" in page
    finally:
        lock.unlink()


def test_a_build_that_stopped_goes_on_from_there_and_ends_as_a_whole_build(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The next build renders the doors and what the stopped one had not written, not every page
    again; the pages it leaves are a whole build's, byte for byte, and the build has ended."""
    whole = library_build.Library(lb, folder=tmp_path / "whole", now=lambda: JUNE)
    every = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), whole)
    library = _stopped_build(lb, monkeypatch, after=len(library_build.DOORS) + 6)
    said: list[str] = []
    resumed = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library, say=said.append)
    assert said[0] == "library: a build began at 12:00: going on from the build that stopped at" + (
        f" {len(library_build.DOORS) + 6} of {every.pages} pages"
    )
    assert resumed.failed == {} and resumed.pages == every.pages - (len(library_build.DOORS) + 6), (
        "nothing appended since it stopped: only what it had not written yet"
    )
    built = library.built()
    assert built.get("when") and "building" not in built and built["full"] is True
    assert library.underway() is None
    assert set(library.pages()) == set(whole.pages())
    for target in whole.pages():
        mine, theirs = library.page(target), whole.page(target)
        assert mine is not None and theirs is not None and mine[1] == theirs[1], target


def test_a_stopped_build_under_other_settings_is_built_whole_again(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = _stopped_build(lb, monkeypatch, after=len(library_build.DOORS) + 6)
    places = lb.root / "places.json"
    data = json.loads(places.read_text(encoding="utf-8")) if places.exists() else {}
    data["The quay"] = {"lat": 59.9, "lon": 10.74, "radius_m": 80}
    places.write_text(json.dumps(data), encoding="utf-8")
    said: list[str] = []
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library, say=said.append)
    assert said[0] == "library: a build began at 12:00: every page"


def test_the_server_starts_a_stopped_build_again_and_says_when_it_begins_and_ends(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = _stopped_build(lb, monkeypatch, after=len(library_build.DOORS) + 2)
    said: list[str] = []
    server = serve.make_server(lb, port=0, built=True, say=said.append)
    try:
        assert server.rebuilder is not None
        _wait_for(server.rebuilder, 1)
    finally:
        server.server_close()
    assert said[0].startswith("library: a build began at ") and "going on from the build" in said[0]
    assert said[-1].startswith("library: ") and " pages, " in said[-1] and " written, in " in said[-1]
    assert said[-2].startswith("library: slowest: ")
    assert library_build.Library(lb).underway() is None and library_build.Library(lb).built().get("when")
    assert library.folder == library_build.Library(lb).folder


def _never_leaves() -> None:
    """A build worker's start that leaves a thread of its own running: the process cannot exit."""
    threading.Thread(target=threading.Event().wait, daemon=False).start()


def _nothing() -> int:
    return 1


def test_a_worker_that_never_leaves_does_not_hold_the_build_open(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The build's last write and its lock come after its workers leave: one that cannot is stopped
    after `LEAVE_S`, never waited for (a build left holding its lock for hours, 16 Dec 2026)."""
    import concurrent.futures
    import multiprocessing
    import time

    monkeypatch.setattr(library_build, "LEAVE_S", 1.0)
    render = library_build._Renderer(serve.Site(lb, now=lambda: JUNE), 1, apart=False)
    render.pool = concurrent.futures.ProcessPoolExecutor(
        1, mp_context=multiprocessing.get_context("spawn"), initializer=_never_leaves
    )
    assert render.pool.submit(_nothing).result(timeout=within(60)) == 1
    processes = list(render.pool._processes.values())  # type: ignore[attr-defined]
    began = time.monotonic()
    render.__exit__(None, None, None)
    assert time.monotonic() - began < within(15)
    assert processes and not any(p.is_alive() for p in processes), "stopped, not left running"


def test_a_stopped_build_goes_on_after_a_sync_and_ends_as_a_whole_build_of_the_new_head(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    library = _stopped_build(lb, monkeypatch, after=len(library_build.DOORS) + 6)
    _note(lb, "2026-06-20T09:00:00Z", "Kari Nordmann rowed out to the skerry.")
    resumed = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    whole = library_build.Library(lb, folder=tmp_path / "whole", now=lambda: JUNE)
    every = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), whole)
    assert resumed.failed == {} and library.underway() is None
    assert set(library.pages()) == set(whole.pages())
    head = re.compile(rb"head <code>[0-9a-f]+")  # a Day no line landed on keeps the head it was read at,
    for target in whole.pages():  # as after every build that renders what changed
        mine, theirs = library.page(target), whole.page(target)
        assert mine is not None and theirs is not None, target
        assert head.sub(b"", mine[1]) == head.sub(b"", theirs[1]), target
    assert every.pages == len(whole.pages())


# -- resuming never serves a page from an older build as new (the desk's look, 17 Dec 2026) ----------------

BUILT_NOTE = re.compile(rb'<span class="built">built [^<]*</span>')
HEAD_NOTE = re.compile(rb"head <code>[0-9a-f]+")


def _cut_off(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, library: library_build.Library, stop: Any, every: int = 2
) -> None:
    """A build of `library` whose process is gone at the page `stop(n, target)` names, `pages.json`
    written every `every` pages: what it wrote so far stays, and its lock goes with it."""
    monkeypatch.setattr(library_build, "SAVE_EVERY", every)
    real = library_build.Library.put
    count = {"n": 0}

    def put(self: library_build.Library, target: str, *args: Any, **kwargs: Any) -> Any:
        count["n"] += 1
        if stop(count["n"], target):
            raise _Stop()
        return real(self, target, *args, **kwargs)

    monkeypatch.setattr(library_build.Library, "put", put)
    with pytest.raises(_Stop):
        library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    monkeypatch.setattr(library_build.Library, "put", real)


def _change_places(lb: Logbook) -> None:
    places = lb.root / "places.json"
    data = json.loads(places.read_text(encoding="utf-8")) if places.exists() else {}
    data["The quay"] = {"lat": 59.9, "lon": 10.74, "radius_m": 80}
    places.write_text(json.dumps(data), encoding="utf-8")


def _change_version(monkeypatch: pytest.MonkeyPatch) -> None:
    import logbook

    monkeypatch.setattr(logbook, "__version__", logbook.__version__ + ".post1")


@pytest.mark.parametrize("change", ["settings", "logbook version"])
def test_a_build_cut_off_after_a_change_with_no_new_lines_never_reuses_the_older_build_s_pages(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, change: str
) -> None:
    """A build ends (10:00); the settings change, or logbook is upgraded, and no line is appended; the
    build at the new stamp starts at the same seq and is cut off (11:00); the next start (12:00) goes on
    from it. No page of the 10:00 build is served or counted: each is rendered again, and the build is
    whole only when every page it names was written at its stamp."""
    first = library_build.Library(lb, now=lambda: JUNE - timedelta(hours=2))
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), first)
    assert first.built()["full"] is True
    seq = lb.meta["seq"]
    if change == "settings":
        _change_places(lb)
    else:
        _change_version(monkeypatch)
    after = len(library_build.DOORS) + 6
    cut = library_build.Library(lb, now=lambda: JUNE - timedelta(hours=1))
    _cut_off(lb, monkeypatch, cut, lambda n, _target: n > after)
    assert Logbook(lb.root).meta["seq"] == seq, "no line appended"
    progress = cut.built()["building"]
    assert progress["full"] is True and progress["done"] == after

    whole = library_build.Library(lb, folder=tmp_path / "whole", now=lambda: JUNE)
    every = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), whole)
    library = library_build.Library(lb, now=lambda: JUNE)
    resumed = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert resumed.failed == {}
    assert resumed.pages == every.pages - after, "every page the cut-off build had not written, again"
    stamp = library_build.settled(lb, serve.Site(lb, now=lambda: JUNE))
    built = library.built()
    assert built["full"] is True and built["settled"] == stamp and "building" not in built
    assert set(library.pages()) == set(whole.pages())
    served = _served(lb, library)
    for target, page in library.pages().items():
        assert page.settled == stamp, f"{target}: counted, written under another stamp"
        found = library.page(target)
        assert found is not None, target
        assert b"built 10:00" not in found[1], f"{target}: the older build's page, kept as new"
        mine, theirs = found[1], (whole.page(target) or pytest.fail(target))[1]
        assert BUILT_NOTE.sub(b"", mine) == BUILT_NOTE.sub(b"", theirs), target
        path, _, query = target.partition("?")
        assert b"built 10:00" not in served.respond(path, query).body, (
            f"{target}: served from the older build"
        )


def test_a_page_of_another_stamp_is_rendered_again_by_every_build_and_never_counted(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Logbook is upgraded, a build at the new version is cut off, and the old version comes back
    (nothing on the disk moves, so the stamp is the last ended build's again): the build that follows
    goes on from the last that ended, at its stamp, and renders again every page the cut-off one wrote
    under the other."""
    import logbook

    first = library_build.Library(lb, now=lambda: JUNE - timedelta(hours=2))
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), first)
    stamp = library_build.settled(lb, serve.Site(lb, now=lambda: JUNE))
    assert first.built()["settled"] == stamp
    was = logbook.__version__
    _change_version(monkeypatch)
    cut = library_build.Library(lb, now=lambda: JUNE - timedelta(hours=1))
    _cut_off(lb, monkeypatch, cut, lambda n, _target: n > len(library_build.DOORS) + 6)
    assert cut.built()["building"]["settled"] != stamp, "cut off under the other version"
    monkeypatch.setattr(logbook, "__version__", was)
    assert library_build.settled(lb, serve.Site(lb, now=lambda: JUNE)) == stamp, "the same stamp again"
    library = library_build.Library(lb, now=lambda: JUNE)
    said: list[str] = []
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library, say=said.append)
    assert said[0] == "library: a build began at 12:00: what changed since the last build"
    assert library.built()["settled"] == stamp
    for target, page in library.pages().items():
        assert page.settled == stamp, target
        found = library.page(target)
        assert found is not None and b"built 11:00" not in found[1], f"{target}: another stamp's page"


def test_a_page_the_server_reads_while_the_settings_change_is_not_kept(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A page the build does not hold, read for a request while the settings change, is of neither
    stamp: answered, never kept, so no build reuses it as of the new settings."""
    library = library_build.Library(lb, now=lambda: JUNE)
    site = _served(lb, library)
    real = serve.Site._page

    def page(self: serve.Site, path: str, params: Any) -> str:
        found = real(self, path, params)
        _change_places(lb)  # while it is read
        return found

    monkeypatch.setattr(serve.Site, "_page", page)
    assert site.respond("/people").status == 200
    assert "/people" not in library.pages(), "read under the old settings: never kept as the new"
    monkeypatch.setattr(serve.Site, "_page", real)
    assert site.respond("/shelves").status == 200
    kept = library.pages().get("/shelves")
    assert kept is not None and kept.settled == library_build.settled(lb, site), "kept at its stamp"


def test_an_incremental_build_cut_off_before_a_year_page_leaves_no_old_pager_after_it_goes_on(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A line in a year the track had not reached is appended after a build ends; the build that
    follows (what changed) is cut off before it reaches a year's page. The next goes on from it, and
    compares the years with those of the last build that ended: each year's pager names the new year."""
    from persona import point

    first = library_build.Library(lb, now=lambda: JUNE - timedelta(hours=2))
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), first)
    assert first.built()["years"] == ["2026", "2026"]
    lb.append(**point("2025-08-01T10:00:00Z", (59.9139, 10.7522)))
    cut = library_build.Library(lb, now=lambda: JUNE - timedelta(hours=1))
    _cut_off(
        lb, monkeypatch, cut, lambda _n, target: library_build.YEAR_PAGE.match(target) is not None, every=1
    )
    progress = cut.built()["building"]
    assert progress["full"] is False and progress["years"] == ["2025", "2026"]

    library = library_build.Library(lb, now=lambda: JUNE)
    resumed = library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    whole = library_build.Library(lb, folder=tmp_path / "whole", now=lambda: JUNE)
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), whole)
    assert resumed.failed == {} and library.underway() is None
    years = [t for t in whole.pages() if library_build.YEAR_PAGE.match(t)]
    assert "/trips?year=2026" in years
    for target in years:
        mine, theirs = library.page(target), whole.page(target)
        assert mine is not None and theirs is not None, target
        assert b"built 10:00" not in mine[1], f"{target}: its pager as the last build that ended left it"
        assert HEAD_NOTE.sub(b"", BUILT_NOTE.sub(b"", mine[1])) == HEAD_NOTE.sub(
            b"", BUILT_NOTE.sub(b"", theirs[1])
        ), target


# -- the server serves no page of another stamp, and builds when the stamp changes (the desk, 17 Dec) -------


def _ended_at_ten(lb: Logbook) -> library_build.Library:
    """A build that ended at 10:00 (`built 10:00` in each page's footer), under today's settings."""
    first = library_build.Library(lb, now=lambda: JUNE - timedelta(hours=2))
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), first)
    assert first.built()["full"] is True
    return first


def _served_none_older(
    lb: Logbook, library: library_build.Library, older: bytes, render: bool = True
) -> list[str]:
    """Every page the build names, asked of a server that answers from it: none is the `older` build's
    page; the addresses it answered from the build. With `render`, each is also asked whole
    (`respond`), which renders, and keeps, a page the build may not answer with."""
    site = _served(lb, library)
    stamp = library_build.settled(lb, site)
    from_build = []
    for target in sorted(library.pages()):
        path, _, query = target.partition("?")
        found = site.quick(path, query)
        if found is not None and found.status == 200 and b'class="built"' in found.body:
            assert older not in found.body, f"{target}: the older build's page, served as current"
            page = library.pages().get(target)
            assert page is not None and page.settled == stamp, f"{target}: served at another stamp"
            from_build.append(target)
        if render:
            body = site.respond(path, query).body
            assert older not in body, f"{target}: the older build's page, served as current"
    return from_build


@pytest.mark.parametrize("change", ["settings", "logbook version"])
def test_after_a_change_with_no_new_lines_no_page_of_the_older_stamp_is_served(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    library = _ended_at_ten(lb)
    seq = lb.meta["seq"]
    if change == "settings":
        _change_places(lb)
    else:
        _change_version(monkeypatch)
    assert Logbook(lb.root).meta["seq"] == seq, "no line appended"
    assert _served_none_older(lb, library, b"built 10:00") == [], "every page of the older stamp refused"


def test_between_a_cut_off_and_the_end_of_the_resume_no_page_of_the_older_stamp_is_served(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A build ends (10:00); the settings change; the build at the new stamp is cut off (11:00); the
    one that goes on from it is cut off too (11:30), then ends (12:00). At each step the server answers
    from the pages of the new stamp, and never from one of 10:00."""
    _ended_at_ten(lb)
    _change_places(lb)
    after = len(library_build.DOORS) + 6
    cut = library_build.Library(lb, now=lambda: JUNE - timedelta(hours=1))
    _cut_off(lb, monkeypatch, cut, lambda n, _target: n > after)
    library = library_build.Library(lb, now=lambda: JUNE)
    assert _served_none_older(lb, library, b"built 10:00", render=False), "the cut-off build's are served"
    again = library_build.Library(lb, now=lambda: JUNE - timedelta(minutes=30))
    _cut_off(lb, monkeypatch, again, lambda n, _target: n > 6)
    assert again.underway() is not None
    library = library_build.Library(lb, now=lambda: JUNE)
    assert _served_none_older(lb, library, b"built 10:00", render=False)
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert library.underway() is None and library.built()["full"] is True
    assert _served_none_older(lb, library, b"built 10:00")


def test_a_page_with_no_stamp_or_from_an_older_manifest_is_never_served(lb: Logbook) -> None:
    """A `pages.json` written before pages carried their stamp: a page that names none is rendered,
    and a manifest of the version before is not read at all."""
    library = _ended_at_ten(lb)
    manifest = library.folder / library_build.MANIFEST
    data = json.loads(manifest.read_bytes())
    for entry in data["pages"].values():
        entry.pop("settled", None)
    manifest.write_bytes(json.dumps(data).encode("utf-8"))
    assert _served_none_older(lb, library_build.Library(lb, now=lambda: JUNE), b"built 10:00") == []
    data["version"] = 1
    manifest.write_bytes(json.dumps(data).encode("utf-8"))
    older = library_build.Library(lb, now=lambda: JUNE)
    assert library_build.VERSION > 1 and older.pages() == {}, "a manifest of the version before is not read"
    assert older.built() == {}, "no build: the server starts one"
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), older)
    names = {p.file for p in older.pages().values()}
    left = [f.name for f in older.folder.glob("*.html") if f.name not in names]
    assert left == [], "the files of the manifest not read are swept by the first build"


def test_the_server_starts_a_build_when_it_finds_the_build_of_another_stamp(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    library_build.build(lb, serve.Site(lb), library_build.Library(lb))
    _change_places(lb)
    said: list[str] = []
    server = serve.make_server(lb, port=0, built=True, say=said.append)
    try:
        assert server.rebuilder is not None
        _wait_for(server.rebuilder, 1)
        stamp = library_build.settled(lb, server.site)
    finally:
        server.server_close()
    assert said[0].startswith("library: a build began at ") and said[0].endswith(": every page")
    built = library_build.Library(lb).built()
    assert built["settled"] == stamp and built["full"] is True


def test_a_running_server_starts_a_build_when_the_stamp_changes(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Built at the stamp it starts under: no build. The settings change while it runs, with no line
    appended: the next page asked of it starts one build at the new stamp, and no page of the older
    one is answered meanwhile."""
    library_build.build(lb, serve.Site(lb), library_build.Library(lb))
    server = serve.make_server(lb, port=0, built=True)
    try:
        assert server.rebuilder is not None and server.rebuilder.wanted() == 0, "built at its stamp"
        before = server.site.quick("/people")
        assert before is not None and b'class="built"' in before.body, "served from the build"
        _change_places(lb)
        assert server.site.quick("/people") is None, "the older stamp's page refused: rendered"
        for target in ("/shelves", "/days"):
            server.site.quick(target)  # one build, however many pages find the stamp changed
        _wait_for(server.rebuilder, 1)
        stamp = library_build.settled(lb, server.site)
        assert library_build.Library(lb).built()["settled"] == stamp
        after = server.site.quick("/people")
        assert after is not None and b'class="built"' in after.body, "served from the new build"
        assert server.rebuilder.builds == 1
    finally:
        server.server_close()


def test_a_record_that_may_not_keep_pages_asks_for_no_build_at_each_request(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sealed since the build (the owner turned `plaintext_cache` off): no page is answered from the
    build, and no request asks for a build at the stamp, which would only be cleared again."""
    library, _site, _result = _built(lb)
    asked: list[str] = []
    site = serve.Site(lb, now=lambda: JUNE, library=library, on_restamp=asked.append)
    _change_places(lb)
    monkeypatch.setattr(library_build, "allowed", lambda _lb: False)
    for target in ("/people", "/shelves", "/days"):
        assert site.quick(target) is None
    assert asked == [], "a build that cannot keep a page is never asked for"


def test_a_stamp_asked_for_and_overtaken_is_built_when_it_comes_back(lb: Logbook) -> None:
    """A request finds stamp A; before its build begins the settings move on, and the build is of the
    stamp then. When A is found again, it is built: the ask for A is not left standing."""
    library = library_build.Library(lb, now=lambda: JUNE)
    rebuilder = library_build.Rebuilder(lb, serve.Site(lb, now=lambda: JUNE), library)
    rebuilder.restamp("a stamp the settings moved on from")
    rebuilder.start()
    try:
        _wait_for(rebuilder, 1)
        assert library.built()["settled"] != "a stamp the settings moved on from"
        rebuilder.restamp("a stamp the settings moved on from")
        _wait_for(rebuilder, 2)
    finally:
        rebuilder.stop()


def test_a_build_that_fails_is_not_asked_again_at_each_request(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A build at a stamp fails (a full disk, a settings file that does not read): the requests that
    find the stamp ask again only after `RETRY_S`, never once each."""
    import time

    tries: list[int] = []

    def fails(*_args: Any, **_kwargs: Any) -> library_build.Result:
        tries.append(1)
        raise RuntimeError("the disk is full")

    monkeypatch.setattr(library_build, "build", fails)
    library = library_build.Library(lb, now=lambda: JUNE)
    said: list[str] = []
    rebuilder = library_build.Rebuilder(lb, serve.Site(lb, now=lambda: JUNE), library, said.append)
    stamp = library_build.settled(lb, rebuilder.builder())
    rebuilder.start()
    try:
        rebuilder.restamp(stamp)
        wait_until(lambda: any("the build failed" in s for s in said), within(60), "the build did not fail")
        for _ in range(5):
            rebuilder.restamp(stamp)
            time.sleep(0.1)
        time.sleep(1.0)
        assert len(tries) == 1, "asked again at each request"
    finally:
        rebuilder.stop()


def test_a_page_asked_reads_the_settings_stamp_once_while_nothing_changes(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stamp hashes the settings files: worked out again only when one of them changed, not on
    each request."""
    from logbook.core import kept

    library, _site, _result = _built(lb)
    site = _served(lb, library)
    real = kept.stamp
    calls: list[int] = []

    def counted(*args: Any) -> str:
        calls.append(1)
        return real(*args)

    monkeypatch.setattr(kept, "stamp", counted)
    for _ in range(3):
        for target in ("/people", "/shelves"):
            assert site.quick(target) is not None
    assert len(calls) <= 1, f"the settings hashed {len(calls)} times, nothing changed"
    _change_places(lb)
    assert site.quick("/people") is None, "a change is seen at once"


def test_a_build_that_meets_the_index_held_by_another_writer_tries_again(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server's rebuild met `database is locked` (another writer rebuilding the index) and gave up
    until a page asked again (16 Dec 2026): it says so and tries again `RETRY_S` later, as it does
    while another process builds."""
    import sqlite3

    library = library_build.Library(lb, now=lambda: JUNE)
    real, tries = library_build.build, {"n": 0}

    def build(*args: Any, **kwargs: Any) -> Any:
        tries["n"] += 1
        if tries["n"] == 1:
            raise sqlite3.OperationalError("database is locked")
        return real(*args, **kwargs)

    monkeypatch.setattr(library_build, "build", build)
    monkeypatch.setattr(library_build.Rebuilder, "RETRY_S", 0.1)
    said: list[str] = []
    rebuilder = library_build.Rebuilder(lb, _served(lb, library), library, said.append).start()
    try:
        rebuilder.kick()
        _wait_for(rebuilder, 1)
    finally:
        rebuilder.stop()
    assert tries["n"] == 2 and library.built().get("when")
    assert said[0] == (
        "library: the index is held by another writer (database is locked); the build tries again in 0.1 s"
    )
    assert not any("the build failed" in line for line in said)


def test_a_build_that_fails_on_a_sqlite_error_hands_back_its_stamp(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A build that fails on a SQLite error other than a held index (a table that is not there) is a
    failed build like any other: its stamp is not counted as built, so the next request at that stamp
    asks for it again (after `RETRY_S`), as every other failed build since #508."""
    import sqlite3

    def fails(*_args: Any, **_kwargs: Any) -> library_build.Result:
        raise sqlite3.OperationalError("no such table: lines")

    monkeypatch.setattr(library_build, "build", fails)
    library = library_build.Library(lb, now=lambda: JUNE)
    said: list[str] = []
    rebuilder = library_build.Rebuilder(lb, serve.Site(lb, now=lambda: JUNE), library, said.append)
    stamp = library_build.settled(lb, rebuilder.builder())
    rebuilder.start()
    try:
        rebuilder.restamp(stamp)
        wait_until(lambda: any("the build failed" in s for s in said), within(60), "the build did not fail")
        assert rebuilder._stamp != stamp, "a failed build's stamp is handed back"
    finally:
        rebuilder.stop()


def test_a_page_whose_file_is_not_what_the_manifest_names_is_never_served_and_is_built_again(
    lb: Logbook,
) -> None:
    """A build's process dies after it wrote a page's file and before `pages.json` named it (the manifest
    is written every `SAVE_EVERY` pages): the file holds the newer page, the manifest the older one's
    stamp and tag. Such a page is no page of the build: the server renders it, and the next build writes
    it again (the voyage's door moved where a cut-off build stops, and this showed it, 18 December 2026)."""
    library, _site, _result = _built(lb)
    target = f"/day/{(JUNE - timedelta(days=3)).date().isoformat()}"
    page = library.pages()[target]
    path = library.folder / page.file
    path.write_bytes(path.read_bytes().replace(b"</footer>", b" another build's page</footer>"))
    assert library_build.Library(lb, now=lambda: JUNE).page(target) is None, "never served as built"
    served = _served(lb, library_build.Library(lb, now=lambda: JUNE)).respond(target, "")
    assert served.status == 200 and b"another build's page" not in served.body
    again = library_build.Library(lb, now=lambda: JUNE)
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), again)
    found = again.page(target)
    assert found is not None and b"another build's page" not in found[1]


# -- what a sync and the 06:00 close write beside the chain ------------------------------------------------


def _reject_a_place(lb: Logbook) -> None:
    """The owner said no to a name once: the review keeps its cache of the noes from then on, written
    again at each head it is read at (`places_review.rejections`)."""
    lb.append(
        at="2026-06-19T09:00:00Z",
        source="review",
        kind="entity-review",
        tier=2,
        payload=entities.review_payload(
            entities.PLACE,
            ("centre", places_review.centre(59.95, 10.6)),
            label="The kiosk",
            evidence=[],
            head=str(lb.meta["head"]),
            raw_id="review:different:place:kiosk",
            extra={},
        ),
    )
    places_review.rejections(lb)
    assert places_review.state_path(lb.root).exists()


def _spend_line(lb: Logbook, at: str = "2026-06-21T04:10:00Z") -> None:
    spend.append_log(lb.root, {"at": at, "command": "dream", "calls": 1, "cost_usd": 0.01})


def test_a_build_never_changes_the_stamp_it_is_built_under(lb: Logbook) -> None:
    """The Places page brings the cache of the owner's noes to the head it reads: a sync, then a build,
    and the file is another. What it says is the same, so no page is of another stamp: the pages are
    served, and the build after the next sync renders what changed, not every page."""
    _reject_a_place(lb)
    library, site, _first = _built(lb)
    stamp = library.built()["settled"]
    for day in ("2026-06-15", "2026-06-16"):
        before = places_review.state_path(lb.root).read_bytes()
        _note(lb, f"{day}T10:00:00Z", "The boat is back in the water.")
        library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
        assert places_review.state_path(lb.root).read_bytes() != before, "the build brought the cache on"
        assert library.built()["full"] is False, "what the note touched, not every page"
        assert library_build.settled(lb, site) == library.built()["settled"] == stamp
        assert _served(lb, library).quick("/people") is not None
    _reject = {"rejected": [{"lat": 59.9, "lon": 10.7, "name": "The pier"}]}
    places_review.state_path(lb.root).write_text(json.dumps(_reject), encoding="utf-8")
    assert library_build.settled(lb, site) != stamp, "another no is another reading of every place"


def test_a_model_s_run_leaves_every_page_but_today_as_built(lb: Logbook) -> None:
    """The close writes each summary's cost to `state/spend.jsonl`, which Today alone reads: every other
    page is served from the build, nobody is told of another stamp, and the next build renders what
    changed."""
    library, _site, _first = _built(lb)
    asked: list[str] = []
    site = serve.Site(lb, now=lambda: JUNE, library=library, on_restamp=asked.append)
    assert site.quick("/") is not None
    _spend_line(lb)
    assert site.quick("/") is None, "Today says when a run was refused: rendered"
    for target in ("/people", "/life", "/places", "/day/2026-06-15"):
        assert site.quick(target) is not None, target
    assert asked == []
    assert site.respond("/").status == 200 and site.quick("/") is not None, "rendered once, and kept"
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library)
    assert library.built()["full"] is False
    assert site.quick("/") is not None


def test_a_photo_passed_over_renders_the_days_again_and_no_other_page(lb: Logbook) -> None:
    library, _site, _first = _built(lb)
    before = library.pages()
    site = _served(lb, library)
    assert site.quick("/day/2026-06-15") is not None
    day_photos.pass_over(lb, "019ea000-0000-7000-8000-0000000000aa", "2026-06-21T09:00:00Z")
    assert site.quick("/day/2026-06-15") is None, "a Day shows the photos not passed over: rendered"
    assert site.quick("/people") is not None and site.quick("/life") is not None
    later = library_build.Library(lb, now=lambda: JUNE + timedelta(hours=1))
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), later)
    after = later.pages()
    assert later.built()["full"] is False
    assert all(after[t].at != before[t].at for t in before if t.startswith("/day/")), "every Day"
    assert all(after[t].at == before[t].at for t in before if t.startswith("/journeys/2")), "no journey"


def test_a_file_written_while_its_page_is_built_is_never_missed(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What a page reads beside the chain is noted before the build reads it: a run that ends while the
    build runs leaves Today to be rendered, never a page of before served as current."""
    real = library_build._render_one

    def written_after(site: serve.Site, target: str) -> library_build.Rendered:
        found = real(site, target)
        if target == "/":
            _spend_line(lb)
        return found

    monkeypatch.setattr(library_build, "_render_one", written_after)
    library, _site, _first = _built(lb)
    assert _served(lb, library).quick("/") is None
    assert _served(lb, library).quick("/people") is not None


def test_settings_written_again_as_they_were_are_the_same_stamp(lb: Logbook) -> None:
    library, site, _first = _built(lb)
    _change_places(lb)
    changed = library_build.settled(lb, site)
    assert changed != library.built()["settled"]
    places = lb.root / "places.json"
    data = places.read_bytes()
    os.utime(places, ns=(1, 1))
    places.write_bytes(data)
    assert library_build.settled(lb, site) == changed, "the same words: the same stamp"


def test_every_bookkeeping_file_the_pages_read_is_one_page_s_or_in_the_stamp() -> None:
    """A file of `state/` a page comes to read is said where the build sees it change: the pages that read
    it alone (`PAGE_STATE`), the stamp (`Site.settings`), or a page always rendered."""
    own = {str(f) for _page, files in library_build.PAGE_STATE for f in files}
    in_the_stamp = {str(places_review.STATE_FILE)}
    always_rendered = {str(photo_library.STATE_FILE)}  # a journey's photo review (`LIVE_REVIEW`)
    assert library_build.live("/journeys/2026-06-10/2026-06-14/photos", TODAY)
    assert {str(f) for f in serve.STATE_FILES} == own | in_the_stamp | always_rendered


# -- the close comes first ------------------------------------------------------------------------------


def _close_of(lb: Logbook, pid: int, began: datetime, ended: datetime | None = None) -> None:
    """`state/close.json` as a close of process `pid` keeps it."""
    data = {
        "pid": pid,
        "began": began.strftime(close_log.STAMP),
        "ended": None if ended is None else ended.strftime(close_log.STAMP),
        "stage": None if ended else "dream",
        "stage_began": None,
        "stages": [],
        "stopped": None,
    }
    close_log._write(lb.root, data)


def test_a_close_is_running_while_its_process_lives_and_not_for_ever(lb: Logbook) -> None:
    now = datetime.now(UTC)
    assert not library_build.close_running(lb), "no close yet"
    _close_of(lb, os.getppid(), now - timedelta(minutes=20))
    assert library_build.close_running(lb)
    _close_of(lb, os.getpid(), now)
    assert not library_build.close_running(lb), "the close's own build never waits for itself"
    _close_of(lb, os.getppid(), now - library_build.CLOSE_MOST - timedelta(minutes=1))
    assert not library_build.close_running(lb), "a close that hangs holds no build back for ever"
    _close_of(lb, os.getppid(), now - timedelta(minutes=20), now)
    assert not library_build.close_running(lb)


@pytest.mark.parametrize("apart", [False, True])
def test_a_build_that_gives_way_keeps_its_pages_and_the_next_goes_on(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, apart: bool
) -> None:
    library = library_build.Library(lb, now=lambda: JUNE)
    site = serve.Site(lb, now=lambda: JUNE)
    monkeypatch.setattr(library_build, "LEAVE_S", 5.0)
    after = len(library_build.DOORS) + 3

    def give_way() -> bool:
        return len(library.pages()) >= after

    with pytest.raises(library_build.GaveWay, match="pages kept"):
        library_build.build(lb, site, library, apart=apart, give_way=give_way)
    kept = len(library_build.Library(lb).pages())
    assert kept >= after and library_build.Library(lb).built().get("building"), "kept on the disk"
    said: list[str] = []
    result = library_build.build(lb, site, library, say=said.append)
    assert "going on from the build that stopped at" in said[0]
    assert not result.failed and library.built().get("when") and "building" not in library.built()


def test_the_server_s_build_waits_for_the_close_and_follows_it_unasked(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The close and the server's build slowed each other every morning: asked for during a close, the
    build begins when it has ended; and a close that ended is built for although no page was opened."""
    monkeypatch.setattr(library_build.Rebuilder, "RETRY_S", 0.1)
    library, _site, _result = _built(lb)
    now = datetime.now(UTC)
    _close_of(lb, os.getppid(), now)
    rebuilder = library_build.Rebuilder(lb, _served(lb, library), library).start()
    try:
        rebuilder.kick()
        threading.Event().wait(1.0)
        assert rebuilder.builds == 0 and library.underway() is None, "it waits while the close runs"
        _close_of(lb, os.getppid(), now, now + timedelta(minutes=30))
        _wait_for(rebuilder, 1)
        _note(lb, "2026-06-19T09:00:00Z", "Per Hansen came by with coffee.")
        _close_of(lb, os.getppid(), now, now + timedelta(days=1))
        _wait_for(rebuilder, 2)
        assert library.built()["head"] == str(Logbook(lb.root).meta["head"])
        threading.Event().wait(0.5)
        assert rebuilder.builds == 2, "once for a close"
    finally:
        rebuilder.stop()


def test_a_server_that_builds_is_known_to_the_close(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    library, _site, _result = _built(lb)
    assert not library_build.server_builds(lb)
    rebuilder = library_build.Rebuilder(lb, _served(lb, library), library).start()
    mark = library.folder / library_build.SERVER
    assert json.loads(mark.read_text(encoding="utf-8")) == {"pid": os.getpid()}
    assert not library_build.server_builds(lb), "this process is no other server"
    rebuilder.stop()
    assert not mark.exists()
    mark.write_text(json.dumps({"pid": os.getppid()}), encoding="utf-8")
    assert library_build.server_builds(lb)
    monkeypatch.setattr(library_build, "_alive", lambda _pid: False)
    assert not library_build.server_builds(lb), "a server that is gone builds nothing"
