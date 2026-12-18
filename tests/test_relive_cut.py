"""A cut (`logbook.contrib.relive_cut`, `/relive/cut`): relive mode as a setting, for a family to watch.
A window of days, a person or nobody, starred photos only, no message, mail or call text anywhere on the
screen; two presets, the whole life and one year with one person; full screen, playing by itself, paused
by a key. Tier 2 is in a cut only on the live page of `logbook serve` asked by the owner's own login
through Tailscale Serve (the `setup phone` path), on any of the owner's devices; every other request is
tier 1, and an export of a cut that would hold tier 2 is refused.
On the four synthetic years (`library_record.py`); nobody and nothing here exists."""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import shutil
import time
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import oslo_map
import pytest
from four_years import BERGEN, BY_NAME, OSLO, call, direct, mail, message
from library_record import PHOTO_A, PHOTO_B, PHOTO_HOME, library_record
from persona import photo, utc
from test_serve_hosts import FORWARDED, HOST, LOGIN, SETTING, Served
from timing import within

from logbook import cli
from logbook.contrib import library_build, phone, relive_cut, serve
from logbook.core import stars
from logbook.core.store import Logbook

ASTRID = BY_NAME["Astrid Bakke"]["id"]  # with the owner in Bergen from 3 January 2022
PHOTO_PRIVATE = "019cadd3-6bc0-7dcd-9133-0000000002b1"  # a tier-2 photo on 6 January 2022, in Bergen
LIFE = "/relive/cut?preset=life"
YEAR = f"/relive/cut?preset=year&year=2022&person={ASTRID}"
# the words of a message, a mail's subject and a caller's number on the first starred day: never on screen
SAID = ("Bring the red umbrella tonight", "Harbour tickets attached", "07700900101", "+447700900101")

# the budgets, on the four years (the numbers the pull request reports, measured by these tests)
PAGE_BYTES = 20_000  # the cut's page, before its slides
SLIDE_BYTES = 800  # each slide
TWIN_SLIDE_BYTES = 700  # the JSON twin, each slide
FIRST_PAINT_S = 2.0  # the whole life, cold, on a quiet machine: asserted `within` it (`timing.py`)
MANY = 200  # starred photos added for the budgets: one a week, nearly four years of them


def _private_photo() -> dict[str, Any]:
    line = photo(utc("2022-01-06", "12:00"), BERGEN)
    line["id"], line["tier"] = PHOTO_PRIVATE, 2
    return line


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """The four years with three photos starred (Bergen with Astrid, Oslo alone, and a tier-2 one in
    Bergen), one left unstarred, and a message, a mail and a call on the first starred day."""
    root = tmp_path_factory.mktemp("cut") / "lb"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("LOGBOOK_HOME", str(root))
        lb = library_record(root)
        astrid = BY_NAME["Astrid Bakke"]
        lb.append_many(
            [
                _private_photo(),
                message(utc("2022-01-03", "18:00"), direct(astrid), SAID[0]),
                mail(utc("2022-01-03", "08:00"), astrid, [BY_NAME["Camilla Strand"]], SAID[1]),
                call(utc("2022-01-03", "20:00"), astrid, 60),
            ]
        )
        for ref in (PHOTO_A, PHOTO_HOME, PHOTO_PRIVATE):
            stars.star(Logbook(root), ref)
    yield root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _ids(data: dict[str, Any]) -> list[str]:
    return [p["id"] for s in data["slides"] for p in s["photos"]]


def _hash(script: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()


# -- the reader ------------------------------------------------------------------------------------------


def test_the_whole_life_is_its_starred_photos_in_order(lb: Logbook) -> None:
    data = relive_cut.read(lb, relive_cut.preset(lb, "life"), relive_cut.OWNER)
    assert data["reader"] == relive_cut.READER and data["cut"]["preset"] == "life"
    assert _ids(data) == [PHOTO_A, PHOTO_PRIVATE, PHOTO_HOME], "starred only, in time order"
    assert PHOTO_B not in _ids(data), "an unstarred photo is in no cut"
    assert [s["day"] for s in data["slides"]] == ["2022-01-03", "2022-01-06", "2022-06-01"]
    first = data["slides"][0]
    assert "Astrid Bakke" in [p["name"] for p in first["people"]], "the people confirmed there"


def test_one_year_with_one_person_is_the_days_they_were_there(lb: Logbook) -> None:
    cut = relive_cut.preset(lb, "year", year="2022", person=ASTRID)
    assert (cut.first, cut.last, cut.person) == ("2022-01-01", "2022-12-31", ASTRID)
    data = relive_cut.read(lb, cut, relive_cut.OWNER)
    assert _ids(data) == [PHOTO_A, PHOTO_PRIVATE], "Oslo in June: Astrid was not there"
    assert data["cut"]["person_name"] == "Astrid Bakke"
    with pytest.raises(ValueError, match="person"):
        relive_cut.preset(lb, "year", year="2022")
    with pytest.raises(ValueError, match="year"):
        relive_cut.preset(lb, "year", year="twenty", person=ASTRID)


def test_a_person_on_no_slide_of_the_cut_is_not_named(lb: Logbook) -> None:
    """A name comes only from a slide the cut's gate lets through (#368): a cut asked for a person who is
    on none of its slides at its tiers says "someone the record names", never the name the record's
    people directory holds behind no gate."""
    cut = relive_cut.preset(lb, "year", year="2023", person=ASTRID)
    for tiers in ((1,), (1, 2)):
        data = relive_cut.read(lb, cut, tiers)
        assert data["slides"] == [] and data["cut"]["person_name"] is None
        assert "Astrid Bakke" not in json.dumps(data)
    asked = f"preset=year&year=2023&person={ASTRID}"
    page = serve.Site(lb).respond("/relive/cut", asked).body.decode("utf-8")
    assert "Astrid Bakke" not in page and "someone the record names" in page


def test_a_window_of_days_is_a_cut_of_its_own(lb: Logbook) -> None:
    cut = relive_cut.Cut("2022-01-05", "2022-12-31")
    assert _ids(relive_cut.read(lb, cut, relive_cut.OWNER)) == [PHOTO_PRIVATE, PHOTO_HOME]
    with pytest.raises(ValueError):
        relive_cut.Cut("2022-12-31", "2022-01-01").check()


def test_no_message_mail_or_call_text_is_in_a_cut(lb: Logbook) -> None:
    text = json.dumps(relive_cut.read(lb, relive_cut.preset(lb, "life"), relive_cut.OWNER))
    page = serve.Site(lb).respond("/relive/cut", "preset=life", owner=True).body.decode("utf-8")
    for said in SAID:
        assert said not in text and said not in page, said
    assert "draft" not in text, "no model's draft either: it is written from messages"


def _ask(served: Served, path: str, headers: list[tuple[str, str]]) -> tuple[int, str]:
    """A GET with exactly these headers: its status and its text."""
    connection = http.client.HTTPConnection("127.0.0.1", served.port, timeout=30)
    try:
        connection.putrequest("GET", path, skip_host=True, skip_accept_encoding=True)
        for name, value in headers:
            connection.putheader(name, value)
        connection.endheaders()
        reply = connection.getresponse()
        return reply.status, reply.read().decode("utf-8")
    finally:
        connection.close()


def _get(served: Served, path: str, headers: list[tuple[str, str]]) -> str:
    """A GET with exactly these headers, its page's text; a 200 or the test fails."""
    status, body = _ask(served, path, headers)
    assert status == 200, body
    return body


OWNER = [("Host", HOST), *FORWARDED, (phone.LOGIN_HEADER, LOGIN)]  # the `setup phone` path, the owner's login
NOT_THE_OWNER = {
    "another login": [("Host", HOST), *FORWARDED, (phone.LOGIN_HEADER, "astrid.bakke@example.org")],
    "no login (a tagged device)": [("Host", HOST), *FORWARDED],
    "a Funnel request": [
        ("Host", HOST),
        *FORWARDED,
        (phone.LOGIN_HEADER, LOGIN),
        (phone.FUNNEL_HEADER, "?1"),
    ],
    "another proxy": [("Host", "other.tail1234.ts.net"), *FORWARDED, (phone.LOGIN_HEADER, LOGIN)],
    "another name for the server": [("Host", "server.example.org"), ("Via", "1.1 proxy")],
}


def _asked(headers: list[tuple[str, str]]) -> phone.Asked:
    message = http.client.HTTPMessage()
    for name, value in headers:
        message[name] = value
    return phone.Asked.of(message)


# -- the tier-2 rule -------------------------------------------------------------------------------------


def test_tier_2_only_to_the_owner_s_login_and_never_in_an_export() -> None:
    assert relive_cut.gate(owner=True) == (1, 2)
    assert relive_cut.gate(owner=False) == (1,), "anyone else: tier 1"
    assert relive_cut.gate(owner=True, tiers=(1,)) == (1,), "never more than the site reads"
    assert relive_cut.gate(owner=False, export=True, tiers=(1,)) == (1,)
    for tiers in ((1, 2), (1, 2, 3), None):
        with pytest.raises(relive_cut.Refused, match="tier 2"):
            relive_cut.gate(owner=True, export=True, tiers=tiers)


def test_the_owner_s_login_through_tailscale_serve_gets_tiers_1_and_2(lb: Logbook) -> None:
    """The phone's headers (the `setup phone` path, the owner's login), from any of the owner's devices:
    the laptop at Christmas sends the same ones."""
    lb.set_meta(**{phone.KEY: SETTING})
    served = Served(Logbook(lb.root), built=False)
    try:
        page = _get(served, LIFE, OWNER)
        twin = json.loads(_get(served, "/relive/cut.json?preset=life", OWNER))
    finally:
        served.close()
    assert "tiers 1 and 2" in page and twin["tiers"] == [1, 2]
    assert PHOTO_PRIVATE in json.dumps(twin), "the tier-2 photo, to the owner"


@pytest.mark.parametrize("who", sorted(NOT_THE_OWNER))
def test_every_other_request_gets_tier_1_or_nothing(lb: Logbook, who: str) -> None:
    """Another login, a device with none, a Funnel request, another proxy: the cut's own rule says tier 1
    (`owner_asks` false), and the server's read gate refuses each before anything is read."""
    lb.set_meta(**{phone.KEY: SETTING})
    headers = NOT_THE_OWNER[who]
    assert serve.Site(Logbook(lb.root)).owner_asks(_asked(headers)) is False
    served = Served(Logbook(lb.root), built=False)
    try:
        status, body = _ask(served, "/relive/cut.json?preset=life", headers)
    finally:
        served.close()
    assert status in (403, 421) and PHOTO_PRIVATE not in body, (status, who)


def test_this_machine_s_own_browser_gets_tier_1(lb: Logbook) -> None:
    """Only the owner's login through Tailscale Serve: a page asked on the record's computer itself,
    through no proxy and with no login, is not it."""
    lb.set_meta(**{phone.KEY: SETTING})
    served = Served(Logbook(lb.root), built=False)
    try:
        here = _get(served, LIFE, [("Host", f"127.0.0.1:{served.port}")])
    finally:
        served.close()
    assert "tier 1 only" in here and PHOTO_PRIVATE not in here


def test_without_the_phone_setting_nobody_is_the_owner(lb: Logbook) -> None:
    assert serve.Site(lb).owner_asks(_asked(OWNER)) is False, "no `setup phone`: no login to match"


def test_an_export_of_a_cut_that_would_hold_tier_2_is_refused(lb: Logbook) -> None:
    def href(path: str) -> str:
        return path.lstrip("/") + ".html"

    refused = serve.Site(lb, tiers=(1, 2), href=href).respond("/relive/cut", "preset=life", owner=True)
    assert refused.status == 403 and b"tier 2" in refused.body
    everything = serve.Site(lb, tiers=None, href=href).respond("/relive/cut.json", "preset=life")
    assert everything.status == 403
    tier_1 = serve.Site(lb, tiers=(1,), href=href).respond("/relive/cut.json", "preset=life")
    assert tier_1.status == 200
    assert PHOTO_PRIVATE not in tier_1.body.decode("utf-8") and PHOTO_A in tier_1.body.decode("utf-8")


def test_a_page_asked_without_saying_where_from_is_tier_1(lb: Logbook) -> None:
    body = serve.Site(lb).respond("/relive/cut.json", "preset=life").body.decode("utf-8")
    assert PHOTO_PRIVATE not in body and json.loads(body)["tiers"] == [1]


def test_a_cut_is_never_built_ahead_nor_kept() -> None:
    """Whose asking it is decides what a cut holds: the Library never builds one, nor serves one built."""
    for path in ("/relive/cut", "/relive/cut.json", "/relive/cut/map/2022-01-03.svg"):
        assert library_build.live(path, "2026-12-16"), path


# -- the page --------------------------------------------------------------------------------------------


def test_the_page_plays_by_itself_full_screen_and_pauses_on_a_key(lb: Logbook) -> None:
    r = serve.Site(lb).respond("/relive/cut", "preset=life", owner=True)
    assert r.status == 200
    assert f"script-src '{_hash(relive_cut.SCRIPT)}'" in r.headers["Content-Security-Policy"]
    assert "connect-src" not in r.headers["Content-Security-Policy"], "it fetches nothing"
    page = r.body.decode("utf-8")
    assert '<div id="cut" class="cut"' in page
    assert page.count('<section class="slide"') == 5, "the opening, three photos, the end"
    assert page.count('<section class="slide" hidden') == 4, "one shown at a time"
    assert 'loading="lazy"' in page or "not on this machine" in page
    for word in ("requestFullscreen", "setInterval", '" "', "ArrowRight"):
        assert word in relive_cut.SCRIPT, word
    assert "Space pauses" in page


def test_the_presets_are_offered_on_the_cut_s_own_page(lb: Logbook) -> None:
    page = serve.Site(lb).respond("/relive/cut", "", owner=True).body.decode("utf-8")
    assert "The whole life" in page and 'href="/relive/cut?preset=life"' in page
    assert f'href="/relive/cut?preset=year&amp;year=2022&amp;person={ASTRID}"' in page
    assert "2022 with Astrid Bakke" in page


def test_the_presets_are_ordered_by_year_newest_first_then_by_name_never_by_a_count() -> None:
    """The people are offered by year, the newest first, then by name: never by how many photos (the
    desk, 16 December), and the presets carry no count to order or print by."""

    def day(d: str, *names: str, photos: int = 1) -> dict[str, Any]:
        people = [{"id": f"id-{n}", "name": n} for n in names]
        return {"day": d, "people": people, "photos": [{}] * photos}

    data = {
        "slides": [
            day("2022-01-03", "Per Hansen", "Astrid Bakke", photos=5),
            day("2022-02-01", "Per Hansen", photos=3),
            day("2022-06-01", "Kari Nordmann"),
            day("2024-10-14", "Ola Nordmann", "Kari Nordmann"),
        ]
    }
    assert relive_cut.offered(data) == [
        ("2024", "id-Kari Nordmann", "Kari Nordmann"),
        ("2024", "id-Ola Nordmann", "Ola Nordmann"),
        ("2022", "id-Astrid Bakke", "Astrid Bakke"),
        ("2022", "id-Kari Nordmann", "Kari Nordmann"),
        ("2022", "id-Per Hansen", "Per Hansen"),
    ]


def test_the_twin_is_the_reader_s_answer(lb: Logbook) -> None:
    r = serve.Site(lb).respond("/relive/cut.json", f"preset=year&year=2022&person={ASTRID}", owner=True)
    assert r.status == 200 and r.content_type.startswith("application/json")
    data = json.loads(r.body)
    assert data == relive_cut.read(lb, relive_cut.preset(lb, "year", year="2022", person=ASTRID), (1, 2))


def test_a_cut_that_cannot_be_is_a_404(lb: Logbook) -> None:
    site = serve.Site(lb)
    assert site.respond("/relive/cut", "preset=year&year=2022", owner=True).status == 404
    assert site.respond("/relive/cut", "from=2022-13-01&to=2022-12-31", owner=True).status == 404
    assert site.respond("/relive/cut", "preset=decade", owner=True).status == 404


def test_a_day_s_map_is_drawn_when_a_map_file_holds_it(lb: Logbook, tmp_path: Path) -> None:
    site = serve.Site(lb)
    assert site.respond("/relive/cut/map/2022-01-03.svg", "", owner=True).status == 404, "no map file"
    path = oslo_map.write_pmtiles(tmp_path / "coast.pmtiles", oslo_map.coast_tiles(), bounds=(4, 58, 12, 64))
    cli.main(["setup", "map", str(path), "--yes"])
    site = serve.Site(Logbook(lb.root))
    drawn = site.respond("/relive/cut/map/2022-01-03.svg", "", owner=True)
    assert drawn.status == 200 and drawn.content_type.startswith("image/svg+xml")
    page = site.respond("/relive/cut", "preset=life", owner=True).body.decode("utf-8")
    assert 'src="/relive/cut/map/2022-01-03.svg"' in page


# -- the budgets -----------------------------------------------------------------------------------------


def _many_starred(lb: Logbook, n: int) -> None:
    """`n` more photos, one every week from 2022 on, alternately in Bergen and Oslo, each starred."""
    day0 = date(2022, 1, 10)
    lines: list[dict[str, Any]] = []
    for k in range(n):
        line = photo(utc((day0 + timedelta(days=7 * k)).isoformat(), "13:00"), BERGEN if k % 2 else OSLO)
        line["id"] = f"019cadd3-6bc0-7dcd-9133-{k + 1:012d}"
        lines += [line, stars._keeper(line, None)]
    lb.append_many(lines)


def test_the_whole_life_is_within_its_budgets(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    _many_starred(lb, MANY)
    site = serve.Site(Logbook(lb.root))
    t0 = time.perf_counter()
    r = site.respond("/relive/cut", "preset=life", owner=True)
    cold = time.perf_counter() - t0
    assert r.status == 200
    slides = r.body.decode("utf-8").count('<section class="slide"')
    twin = site.respond("/relive/cut.json", "preset=life", owner=True)
    with capsys.disabled():
        print(
            f"\ncut, the whole life: {cold:.3f} s cold, {len(r.body):,} B, {slides} slides,"
            f" twin {len(twin.body):,} B"
        )
    assert slides >= MANY, "every starred photo's day is a slide"
    assert cold <= within(FIRST_PAINT_S), f"the whole life took {cold:.2f} s"
    assert len(r.body) <= PAGE_BYTES + SLIDE_BYTES * slides
    assert len(twin.body) <= TWIN_SLIDE_BYTES * slides
