"""The typical year (`logbook.contrib.typical_year`): what an invented person's years have in common, from
photos alone. Kari Nordmann of Oslo does not exist. Kari keeps no track: seven years of phone photos, home
in Oslo, Bergen every midsummer, Nice every August but one, a work trip to Copenhagen now and then."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from logbook import cli
from logbook.contrib import serve, typical_year
from logbook.core.places import Place
from logbook.core.store import Logbook

OSLO, BERGEN, NICE = (59.91, 10.75), (60.39, 5.32), (43.70, 7.26)
COPENHAGEN, ROME, TOKYO, LISBON = (55.68, 12.57), (41.90, 12.49), (35.68, 139.69), (38.72, -9.14)
YEARS = range(2019, 2026)
NOW = datetime(2026, 1, 10, 18, 0, tzinfo=UTC)
Points = list[tuple[str, float, float, str]]


def kari() -> Points:
    days: dict[str, tuple[float, float]] = {}

    def stay(at: tuple[float, float], start: date, n: int = 1) -> None:
        for i in range(n):
            days[(start + timedelta(days=i)).isoformat()] = at

    for y in YEARS:
        for m in range(1, 13):
            for dom in (3, 9, 15, 27):
                stay(OSLO, date(y, m, dom))
        stay(BERGEN, date(y, 6, 22), 3)
        if y != 2020:
            stay(NICE, date(y, 8, 4), 9)
        stay(COPENHAGEN, date(y, 2 + (y * 5) % 9, 20), 2)
    stay(ROME, date(2022, 4, 10), 3)
    stay(TOKYO, date(2022, 10, 10), 5)
    stay(LISBON, date(2022, 11, 20), 2)
    return [(d, lat, lon, "photo") for d, (lat, lon) in sorted(days.items())]


@pytest.fixture(scope="module")
def table() -> typical_year.Table:
    return typical_year.table(kari())


def _texts(rule: list[typical_year.Finding]) -> list[str]:
    return [f.text for f in rule]


def test_the_days_around_one_date_belong_to_a_place(table: typical_year.Table) -> None:
    found = _texts(typical_year.same_days(table))
    assert "Around 23 June you are near Bergen: all 7 years." in found
    assert any("August you are near Nice: 6 of 7 years." in t for t in found)


def test_the_countries_of_every_year_are_the_exception(table: typical_year.Table) -> None:
    (one,) = _texts(typical_year.every_year(table))
    assert one == "Of the 6 countries in your record, only Denmark and Norway appear in every single year."
    home_only = typical_year.table([p for p in kari() if p[1:3] in (OSLO, COPENHAGEN)])
    assert typical_year.every_year(home_only) == [], "two countries, both every year: nothing to say"


def test_a_month_belongs_to_a_country_only_when_other_months_do_not(table: typical_year.Table) -> None:
    assert _texts(typical_year.month_abroad(table)) == ["August means France: 6 of 7 years."]
    always = [(f"{y}-{m:02d}-{d}", *NICE, "photo") for y in YEARS for m in range(1, 13) for d in (20, 21)]
    spread = typical_year.table(sorted({p[0]: p for p in [*always, *kari()]}.values()))
    assert typical_year.month_abroad(spread) == [], "France in every month: no month of its own"


def test_the_year_of_first_times_and_the_furthest_point(table: typical_year.Table) -> None:
    (first,) = _texts(typical_year.first_times(table))
    assert first == "2022 opened the most doors, 3 countries for the first time: Italy, Japan and Portugal."
    (far,) = _texts(typical_year.furthest(table))
    assert re.fullmatch(
        r"The furthest you have been from home is 8,[0-9]00 km: near Tokyo, in October 2022\.", far
    )


def _days(at: tuple[float, float], *days: str) -> Points:
    return [(d, *at, "photo") for d in days]


def _with(*more: Points) -> typical_year.Table:
    """Kari's days with these over them: a later point of one day replaces the earlier."""
    return typical_year.table(sorted({p[0]: p for part in (kari(), *more) for p in part}.values()))


def test_a_thin_year_among_full_ones_does_not_count() -> None:
    thin = [(f"2018-{m:02d}-{d:02d}", *OSLO, "photo") for m in range(1, 11) for d in (5, 25)]
    full = [
        (f"{y}-{m:02d}-{d:02d}", *OSLO, "photo") for y in YEARS for m in range(1, 13) for d in range(1, 29)
    ]
    t = typical_year.table(sorted({p[0]: p for p in [*full, *kari(), *thin]}.values()))
    assert t.years == [str(y) for y in YEARS], "20 days in ten months, beside years of 300"
    (one,) = _texts(typical_year.every_year(t))
    assert "Denmark and Norway" in one, "2018 has no Copenhagen because it has hardly a day"
    alone = typical_year.table([p for p in full if p[0][8:] in ("05", "25")] + thin)
    assert "2018" in alone.years, "where every year is that thin, it counts"


def test_one_night_does_not_give_a_country_the_month() -> None:
    nights = _with(*[_days(ROME, f"{y}-05-12") for y in YEARS])
    assert not [f for f in typical_year.month_abroad(nights) if "Italy" in f.text]
    assert typical_year.months(nights)[4]["usual"] == "home"
    stays = _with(*[_days(ROME, f"{y}-05-11", f"{y}-05-12", f"{y}-05-13") for y in YEARS])
    assert "May means Italy: all 7 years." in _texts(typical_year.month_abroad(stays))
    assert typical_year.months(stays)[4]["usual"] == "Italy"


def test_a_month_belongs_to_the_country_with_most_of_its_days() -> None:
    lisbon = [_days(LISBON, *(f"{y}-08-{d}" for d in (20, 21, 22))) for y in YEARS]
    t = _with(*lisbon)  # nine days of Nice in the same month, every year but 2020
    assert _texts(typical_year.month_abroad(t)) == ["August means France: 6 of 7 years."]
    assert typical_year.months(t)[7]["usual"] == "France"


def test_a_few_days_do_not_make_a_month_the_northernmost() -> None:
    base = [p for p in kari() if not (p[0][5:7] == "12" and p[0][:4] == "2019")]
    lone = typical_year.table(sorted([*base, *_days((-33.9, 151.2), "2019-12-09", "2019-12-10")]))
    assert _texts(typical_year.latitude(lone)) == _texts(typical_year.latitude(typical_year.table(base)))


def test_at_a_place_of_your_own_means_there() -> None:
    cabin = [Place("Cabin", *BERGEN, 200, "other")]
    (said, *_rest) = _texts(typical_year.same_days(typical_year.table(kari(), cabin)))
    assert said == "Around 23 June you are at Cabin: all 7 years."
    spread = [
        (d, lat + 0.15, lon, s) if (lat, lon) == BERGEN and d[:4] == "2021" else (d, lat, lon, s)
        for d, lat, lon, s in kari()
    ]  # one midsummer seventeen kilometres up the coast: the same spot, not the cabin
    (said, *_rest) = _texts(typical_year.same_days(typical_year.table(spread, cabin)))
    assert said == "Around 23 June you are near Cabin: all 7 years."


def test_the_furthest_is_measured_from_the_nearest_of_two_homes() -> None:
    homes = [Place("Flat", *OSLO, 200, "home"), Place("House", *TOKYO, 200, "home")]
    days = {p[0]: p for p in kari() if p[1:3] == OSLO}
    for y in YEARS:  # half of every year in each home; between them lies a point where nobody lives
        for m in range(7, 13):
            days |= {
                f"{y}-{m:02d}-{d:02d}": (f"{y}-{m:02d}-{d:02d}", *TOKYO, "photo") for d in (3, 9, 15, 27)
            }
    lived = typical_year.table(sorted(days.values()), homes)
    assert typical_year.furthest(lived) == [], "a day at either home is no distance at all"
    days |= {d: (d, *LISBON, "photo") for d in ("2023-04-20", "2023-04-21")}
    (far,) = _texts(typical_year.furthest(typical_year.table(sorted(days.values()), homes)))
    assert re.fullmatch(r"The furthest .* is 2,7[0-9]{2} km: near Lisbon, in April 2023\.", far), far


def test_a_move_in_the_middle_of_a_year_is_not_the_furthest_journey() -> None:
    days = [
        (day, *(OSLO if day < "2022-09" else TOKYO), "photo")
        for day in (f"{y}-{m:02d}-{d:02d}" for y in YEARS for m in range(1, 13) for d in (4, 14, 24))
    ]
    t = typical_year.table(days)
    assert t.homes["2022"] != t.homes["2023"], "2022 is mostly Oslo, and Tokyo is home by its end"
    assert typical_year.furthest(t) == []


def test_one_wrong_point_is_not_a_journey() -> None:
    strays = [*kari(), ("2024-03-30", -33.9, 151.2, "photo")]
    (far,) = _texts(typical_year.furthest(typical_year.table(sorted(strays))))
    assert "near Tokyo" in far


def test_a_stretch_at_home_is_not_said_over_a_silence() -> None:
    days = [p for p in kari() if p[1:3] == OSLO]
    days += [("2020-02-20", *COPENHAGEN, "photo"), ("2021-07-20", *COPENHAGEN, "photo")]
    days += [
        (f"{y}-{m:02d}-20", *COPENHAGEN, "photo")
        for y in (2019, 2022, 2023, 2024, 2025)
        for m in (1, 4, 7, 10)
    ]
    whole = typical_year.table(sorted(days))
    (said,) = _texts(typical_year.at_home(whole))
    assert said == "Your longest time without leaving the country ran from February 2020 to July 2021."
    silent = typical_year.table(sorted(d for d in days if not "2020-05" <= d[0] < "2020-10"))
    assert typical_year.at_home(silent) == []


def test_a_move_makes_two_homes_and_no_trip() -> None:
    moved = [
        (f"{y}-{m:02d}-{d:02d}", *(OSLO if y < 2022 else COPENHAGEN), "photo")
        for y in YEARS
        for m in range(1, 13)
        for d in (4, 14, 24)
    ]
    t = typical_year.table(moved)
    assert typical_year.findings(t) == []
    assert {k for y in typical_year.weeks(t) for k in y["weeks"]} == {"home", None}


def test_a_place_that_stopped_is_never_pointed_out() -> None:
    until = [p for p in kari() if not (p[1:3] == NICE and p[0] >= "2023")]
    said = " ".join(f.text for f in typical_year.findings(typical_year.table(until)))
    assert "near Nice" not in said and "France" not in said


def test_fewer_than_four_years_say_so_and_find_nothing() -> None:
    t = typical_year.table([p for p in kari() if p[0] < "2022"])
    assert len(t.years) == 3 and typical_year.findings(t) == []


def test_a_running_year_does_not_count_yet() -> None:
    t = typical_year.table([p for p in kari() if p[0] < "2025-08-01"])
    assert t.years[-1] == "2024", "August has not come: Nice is not missing from 2025"
    assert "Around 8 August you are near Nice: 5 of 6 years." in _texts(typical_year.same_days(t))


def test_a_place_seen_here_and_there_has_no_date() -> None:
    import random

    dice = random.Random(7)
    base = [p for p in kari() if p[1:3] == OSLO]
    said = 0
    for _ in range(40):
        found = {p[0]: p for p in base}
        for y in YEARS:
            for _visit in range(6):
                day = (date(y, 1, 1) + timedelta(days=dice.randrange(364))).isoformat()
                found[day] = (day, *BERGEN, "photo")
        said += bool(typical_year.same_days(typical_year.table(sorted(found.values()))))
    assert said == 0, "six visits a year at random meet around some date by luck, and nothing is said"


def test_nothing_is_said_twice(table: typical_year.Table) -> None:
    found = typical_year.findings(table)
    about = [(f.month, f.where) for f in found if f.month is not None]
    assert len(found) >= 5 and len(about) == len(set(about))


# -- the record ----------------------------------------------------------------------------------------------


def _photo(day: str, lat: float, lon: float, n: int, **more: object) -> dict[str, object]:
    payload = {
        "schema": "photo/v1",
        "raw_id": f"p{n}",
        "asset_id": f"p{n}",
        "media": "image",
        "lat": lat,
        "lon": lon,
    }
    return {
        "at": f"{day}T10:00:00Z",
        "kind": "photo",
        "source": "photo-folder",
        "tier": 1,
        "payload": {**payload, **more},
    }


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    where = tmp_path_factory.mktemp("typical") / "Kari"
    lb = Logbook.init(where, "Europe/Oslo")

    def lines() -> Iterator[dict[str, object]]:
        for n, (day, lat, lon, _source) in enumerate(kari()):
            yield _photo(day, lat, lon, n, provenance="camera")
        # a friend's picture of Sydney, sent on an ordinary day, and a screenshot
        yield _photo("2023-03-09", -33.87, 151.21, 9001, provenance="received")
        yield _photo("2023-03-10", -33.87, 151.21, 9002, provenance="screenshot")

    for line in lines():
        lb.append(**line)  # type: ignore[arg-type]
    return where


def test_photos_alone_give_a_typical_year(root: Path) -> None:
    data = typical_year.read(Logbook(root))
    assert data["from_track"] == 0 and data["from_photos"] == data["days"] == len(kari())
    assert [y for y in data["years"]] == [str(y) for y in YEARS]
    assert any("near Bergen" in f["text"] for f in data["findings"])
    assert next(m for m in data["months"] if m["month"] == "August")["usual"] == "France"
    assert next(m for m in data["months"] if m["month"] == "January")["usual"] == "home"
    assert next(m for m in data["months"] if m["month"] == "June")["usual"] == "near Bergen"


def test_a_track_wins_over_a_photo_and_the_gate_holds(root: Path, tmp_path: Path) -> None:
    import shutil

    copy = tmp_path / "Kari"
    shutil.copytree(root, copy)
    lb = Logbook(copy)
    lb.append(
        at="2023-03-09T20:00:00Z",
        kind="location",
        source="dawarich",
        tier=2,
        payload={"lat": ROME[0], "lon": ROME[1], "raw_id": "l1", "schema": "location/v1"},
    )
    of = {d: (lat, src) for d, lat, _lon, src in typical_year.points(lb)}
    assert of["2023-03-09"] == (ROME[0], "track")
    low = {d: (lat, src) for d, lat, _lon, src in typical_year.points(lb, (1,))}
    assert low["2023-03-09"] == (OSLO[0], "photo")


def test_the_page_reads_it_and_an_exported_site_has_none(root: Path) -> None:
    site = serve.Site(Logbook(root), now=lambda: NOW)
    response = site.respond(typical_year.PATH)
    text = response.body.decode("utf-8")
    assert response.status == 200 and "near Bergen" in text and "<script" not in text
    assert "59.9" not in text, "words, never coordinates"
    assert f'href="{typical_year.PATH}"' in site.respond("/life").body.decode("utf-8")
    static = serve.Site(Logbook(root), now=lambda: NOW, href=lambda path: path)
    assert static.respond(typical_year.PATH).status == 404
    assert typical_year.PATH not in static.respond("/life").body.decode("utf-8")


def test_the_command_prints_it(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    cli.main(["show", "year", "typical"])
    out = capsys.readouterr().out
    assert out.startswith("your typical year\n") and "Around 23 June you are near Bergen" in out
    cli.main(["show", "year", "typical", "--json"])
    assert json.loads(capsys.readouterr().out)["kind"] == "typical-year"
    with pytest.raises(SystemExit):
        cli.main(["show", "year", "typical", "--poster"])


def test_an_empty_record_says_what_to_add(tmp_path: Path) -> None:
    site = serve.Site(Logbook.init(tmp_path / "Empty", "Europe/Oslo"), now=lambda: NOW)
    text = site.respond(typical_year.PATH).body.decode("utf-8")
    assert "Add a folder of your photos" in text
