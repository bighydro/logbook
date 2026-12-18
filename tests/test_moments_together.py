"""Moments with a person (`logbook.contrib.together`, on `/people/ID`): the journeys you shared, each opening
relive mode from that person's side (`/journeys/FIRST/LAST/relive?with=ID`: only the days you were together,
with their photos), the places you have been together on a map, and the occasions ("a year ago today you
were in Bergen together"). Under the person page's gates: no number beside a name, and a page reads no
line above its tiers. On the four synthetic years (`library_record.py`): Astrid Bakke was with the owner
on every third day of the Bergen winter of 2022. Per Hemmelig is known to the record at tier 3 alone.
Nobody and nothing here exists."""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from four_years import A_DAYS, BERGEN, BY_NAME
from library_record import BERGEN_WINTER, PHOTO_A, PHOTO_B, library_record
from persona import attendee, event, utc
from persona import resolution as persona_resolution
from test_no_count_beside_a_name import beside

from logbook.contrib import door_people, relive, serve, together
from logbook.core import stars
from logbook.core.store import Logbook

ASTRID = BY_NAME["Astrid Bakke"]
FIRST, LAST = "2022-01-03", "2022-03-31"
RELIVE = f"/journeys/{FIRST}/{LAST}/relive"
NOW = datetime(2023, 1, 3, 12, 0, tzinfo=UTC)  # a year to the day after the first day with Astrid
PER = {
    "id": "019cadd3-6bc0-7dcd-9133-000000000777",
    "name": "Per Hemmelig",
    "email": "per.hemmelig@example.org",
}
NAMES = re.compile(r"Astrid Bakke|Per Hemmelig|Astrid|Hemmelig")


def _guard() -> re.Pattern[str]:
    return door_people.beside_guard(["Astrid Bakke", "Astrid", "Per Hemmelig", "Hemmelig"])


def _secret() -> list[dict[str, Any]]:
    """Per Hemmelig: named by a tier-3 resolution alone, at a tier-3 lunch in Bergen on the first day."""
    resolution = persona_resolution(("email", PER["email"]), PER["id"], PER["name"])
    resolution["at"], resolution["tier"] = "2022-01-01T08:00:00Z", 3
    lunch = event(utc(FIRST, "11:30"), utc(FIRST, "13:30"), "Lunch", [attendee(PER["email"], PER["name"])])
    lunch["tier"] = 3
    return [resolution, lunch]


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    root = tmp_path_factory.mktemp("together") / "lb"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("LOGBOOK_HOME", str(root))
        lb = library_record(root)
        lb.append_many(_secret())
        stars.star(Logbook(root), PHOTO_A)  # Bergen, the first day: Astrid was there
        stars.star(Logbook(root), PHOTO_B)  # Bergen, the first of February: she was not
    yield root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _site(lb: Logbook, **kw: Any) -> serve.Site:
    return serve.Site(lb, now=lambda: NOW, **kw)


def _page(site: serve.Site, path: str, query: str = "") -> str:
    r = site.respond(path, query)
    assert r.status == 200, (path, query, r.status, r.body[:300])
    return r.body.decode("utf-8")


# -- relive from a person's side --------------------------------------------------------------------------


def test_relive_with_a_person_plays_only_the_days_you_were_together(lb: Logbook) -> None:
    data = relive.read(lb, BERGEN_WINTER, with_=together.days_with(_site(lb), ASTRID["id"]))
    days = [d for d in A_DAYS if FIRST <= d <= LAST]
    assert data["days"] == days, "every third day of the winter, and no other"
    assert data["with"] == {"id": ASTRID["id"], "name": ASTRID["name"]}
    assert data["day"]["day"] == FIRST and data["day"]["next"] == days[1] and data["day"]["previous"] is None
    assert [p["id"] for p in data["day"]["photos"]] == [PHOTO_A], "the photos of that day"
    with pytest.raises(ValueError):
        relive.read(lb, BERGEN_WINTER, "2022-02-01", with_=together.days_with(_site(lb), ASTRID["id"]))


def test_the_relive_page_with_a_person_keeps_them_from_day_to_day(lb: Logbook) -> None:
    page = _page(_site(lb), RELIVE, f"with={ASTRID['id']}")
    following = re.search(r'<a rel="next" href="([^"]+)"', page)
    assert following is not None and f"with={ASTRID['id']}" in following[1].replace("&amp;", "&")
    assert "Astrid Bakke" in page
    assert beside(page, _guard()) == [], beside(page, _guard())
    twin = json.loads(_site(lb).respond(f"{RELIVE}.json", f"with={ASTRID['id']}&day={A_DAYS[1]}").body)
    assert twin["day"]["day"] == A_DAYS[1] and twin["with"]["id"] == ASTRID["id"]


def test_a_person_never_with_you_on_a_journey_has_no_relive_of_it(lb: Logbook) -> None:
    bjorn = BY_NAME["Bjørn Lie"]  # Trondheim, in 2023
    assert _site(lb).respond(RELIVE, f"with={bjorn['id']}").status == 404
    assert _site(lb).respond(RELIVE, "with=nobody").status == 404


def test_a_star_from_relive_with_a_person_returns_there(lb: Logbook) -> None:
    back = f"{RELIVE}?with={ASTRID['id']}&day={FIRST}"
    r = _site(lb).write(
        serve.STAR_PATH, {"act": "unstar", "line": PHOTO_A, "day": FIRST, "back": back}, "127.0.0.1", None
    )
    assert r.status == 303 and r.location == back


# -- the person's page -------------------------------------------------------------------------------------


def test_the_person_page_lists_the_journeys_you_shared_each_opening_relive_from_their_side(
    lb: Logbook,
) -> None:
    data = together.read(_site(lb), ASTRID["id"])
    assert [j["id"] for j in data["journeys"]] == [BERGEN_WINTER]
    winter = data["journeys"][0]
    assert winter["days"] == [d for d in A_DAYS if FIRST <= d <= LAST]
    assert winter["relive"] == f"{RELIVE}?with={ASTRID['id']}"
    assert [p["id"] for p in winter["photos"]] == [PHOTO_A], "its starred photos of your days together"
    person = _page(_site(lb), f"/people/{ASTRID['id']}")
    assert "<h2>Journeys together</h2>" in person
    assert f'href="/people/{ASTRID["id"]}/journeys"' in person, "their own page: the person's reads no line"
    page = _page(_site(lb), f"/people/{ASTRID['id']}/journeys")
    assert f'href="{RELIVE}?with={ASTRID["id"]}"' in page


def test_the_places_you_were_together_are_on_a_map(lb: Logbook) -> None:
    data = together.read(_site(lb), ASTRID["id"])
    assert [(p["lat"], p["lon"]) for p in data["places"]] == [BERGEN]
    page = _page(_site(lb), f"/people/{ASTRID['id']}")
    assert "<h2>Places together</h2>" in page
    assert re.search(r'<svg class="track canvas"', page), "no map file: a plain canvas, the place a pin"


def test_the_occasions_say_a_year_ago_today_you_were_there_together(lb: Logbook) -> None:
    data = together.read(_site(lb), ASTRID["id"])
    assert data["occasions"][0]["on"] == "2023-01-03" and data["occasions"][0]["years"] == 1
    page = _page(_site(lb), f"/people/{ASTRID['id']}")
    assert "<h2>Anniversaries" in page, "the person's page's own list, as it was: each row now said in words"
    text = re.sub(r"<[^>]+>", "", page)
    assert "A year ago today you were in Bergen together." in text


def test_the_twin_is_the_same_for_an_agent(lb: Logbook) -> None:
    r = _site(lb).respond(f"/people/{ASTRID['id']}/together.json", "")
    assert r.status == 200 and r.content_type.startswith("application/json")
    assert json.loads(r.body) == json.loads(json.dumps(together.read(_site(lb), ASTRID["id"])))


def test_no_number_stands_beside_a_name_anywhere_on_it(lb: Logbook) -> None:
    for site in (_site(lb), _site(lb, tiers=(1, 2))):
        for path, query in (
            (f"/people/{ASTRID['id']}", ""),
            (f"/people/{ASTRID['id']}/journeys", ""),
            (f"/people/{ASTRID['id']}/together.json", ""),
            (RELIVE, f"with={ASTRID['id']}"),
            (f"{RELIVE}.json", f"with={ASTRID['id']}"),
        ):
            text = _page(site, path, query)
            assert beside(text, _guard()) == [], (path, beside(text, _guard()))


# -- the tiers -----------------------------------------------------------------------------------------------


def test_a_tier_3_person_is_nowhere_on_a_page_that_reads_below_it(lb: Logbook) -> None:
    gated = _site(lb, tiers=(1, 2))
    assert gated.respond(f"/people/{PER['id']}", "").status == 404
    assert gated.respond(f"/people/{PER['id']}/together.json", "").status == 404
    assert gated.respond(f"/people/{PER['id']}/journeys", "").status == 404
    assert gated.respond(RELIVE, f"with={PER['id']}").status == 404
    for path, query in ((f"/people/{ASTRID['id']}", ""), (RELIVE, f"with={ASTRID['id']}")):
        assert "Hemmelig" not in _page(gated, path, query)
    every = _site(lb)
    assert every.respond(RELIVE, f"with={PER['id']}").status == 200, "the owner's own reading, every tier"


# -- the blind review's findings, 18 December 2026 ----------------------------------------------------------

TRONDHEIM = (63.4305, 10.3951)
TWO_PLACES = "2022-05-11"  # Oslo at breakfast with Astrid, Bergen at dinner with her
SECRET_DAY = "2022-07-01"  # Trondheim with Astrid, written at tier 3


def _with_more(lb: Logbook) -> Logbook:
    from four_years import OSLO, _together
    from persona import dwell, travel

    astrid = [attendee(ASTRID["email"], ASTRID["name"])]
    lines = [
        *_together(TWO_PLACES, OSLO, [ASTRID]),
        *travel(TWO_PLACES, "17:00", "18:00", OSLO, BERGEN, steps=6),
        *dwell(TWO_PLACES, "18:00", "23:00", BERGEN, every_min=20, noise_m=20),
        event(utc(TWO_PLACES, "19:00"), utc(TWO_PLACES, "21:00"), "Dinner", astrid),
        *dwell(SECRET_DAY, "10:00", "17:00", TRONDHEIM, every_min=20, noise_m=10),
    ]
    hidden = event(utc(SECRET_DAY, "11:00"), utc(SECRET_DAY, "14:00"), "Lunch", astrid)
    hidden["tier"] = 3
    lb.append_many([*lines, hidden])
    return Logbook(lb.root)


def test_a_day_at_two_places_together_puts_both_on_the_map(lb: Logbook) -> None:
    data = together.read(_site(_with_more(lb)), ASTRID["id"])
    at = {(round(p["lat"], 2), round(p["lon"], 2)) for p in data["places"]}
    assert (59.91, 10.75) in at and (60.39, 5.32) in at


def test_a_day_together_above_the_page_s_tiers_is_nowhere_on_it(lb: Logbook) -> None:
    lb = _with_more(lb)
    every = together.read(_site(lb), ASTRID["id"])
    assert any(p["lat"] > 63 for p in every["places"]), "the owner's own reading has Trondheim"
    gated = json.loads(_site(lb, tiers=(1, 2)).respond(f"/people/{ASTRID['id']}/together.json", "").body)
    assert not any(p["lat"] > 63 for p in gated["places"])
    assert SECRET_DAY not in json.dumps(gated)
    days = together.days_with(_site(lb, tiers=(1, 2)), ASTRID["id"])[1]
    assert SECRET_DAY not in days and SECRET_DAY in together.days_with(_site(lb), ASTRID["id"])[1]


def test_relive_asked_by_a_name_keeps_to_the_person_by_their_id(lb: Logbook) -> None:
    page = _page(_site(lb), RELIVE, "with=Astrid%20Bakke")
    following = re.search(r'<a rel="next" href="([^"]+)"', page)
    assert following is not None and f"with={ASTRID['id']}&" in following[1].replace("&amp;", "&")
    assert "with=Astrid" not in page.replace("&amp;", "&"), "no link keeps the name the address was asked by"


def test_a_star_s_way_back_is_one_line_of_this_page(lb: Logbook) -> None:
    back = f"{RELIVE}?with={ASTRID['id']}&day={FIRST}\n"
    r = _site(lb).write(
        serve.STAR_PATH, {"act": "star", "line": PHOTO_A, "day": FIRST, "back": back}, "127.0.0.1", None
    )
    assert (
        r.status == 303
        and r.location is not None
        and "\n" not in r.location
        and r.location.startswith("/day/")
    )


def test_the_places_are_drawn_on_the_map_file_when_it_holds_them(lb: Logbook, tmp_path: Path) -> None:
    import oslo_map

    from logbook import cli

    tiles = dict(oslo_map.coast_tiles())
    for z in range(3, 8):
        n = 1 << z
        (x0, y0), (x1, y1) = oslo_map.world(0.0, 66.0), oslo_map.world(20.0, 55.0)
        for x in range(int(x0 * n), int(x1 * n) + 1):
            for y in range(int(y0 * n), int(y1 * n) + 1):
                tiles[(z, x, y)] = oslo_map.encode_tile(z, x, y, [])
    path = oslo_map.write_pmtiles(tmp_path / "wide.pmtiles", tiles, bounds=(0.0, 55.0, 20.0, 66.0))
    cli.main(["setup", "map", str(path), "--yes"])
    site = _site(Logbook(lb.root))
    page = _page(site, f"/people/{ASTRID['id']}")
    assert f'<img class="map" src="/people/{ASTRID["id"]}/places.svg"' in page
    image = site.respond(f"/people/{ASTRID['id']}/places.svg", "")
    assert image.status == 200 and image.body.startswith(b"<svg")
    assert _site(Logbook(lb.root), tiers=(1, 2)).respond(f"/people/{PER['id']}/places.svg", "").status == 404


def test_the_page_reads_its_moments_once_for_the_record_as_it_stands(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = _site(lb)
    _page(site, f"/people/{ASTRID['id']}/journeys")
    calls: list[str] = []
    real = together._journeys

    def counted(*a: Any, **k: Any) -> Any:
        calls.append("read")
        return real(*a, **k)

    monkeypatch.setattr(together, "_journeys", counted)
    site.respond(f"/people/{ASTRID['id']}/together.json", "")
    site.respond(f"/people/{ASTRID['id']}/places.svg", "")
    assert calls == [], "the page's reading is shared by its twin and its map"
