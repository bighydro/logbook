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
    page = _page(_site(lb), f"/people/{ASTRID['id']}")
    assert "<h2>Journeys together</h2>" in page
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
    assert gated.respond(RELIVE, f"with={PER['id']}").status == 404
    for path, query in ((f"/people/{ASTRID['id']}", ""), (RELIVE, f"with={ASTRID['id']}")):
        assert "Hemmelig" not in _page(gated, path, query)
    every = _site(lb)
    assert every.respond(RELIVE, f"with={PER['id']}").status == 200, "the owner's own reading, every tier"
