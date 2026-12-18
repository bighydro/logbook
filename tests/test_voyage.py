"""The voyage (`logbook.contrib.voyage`, `/life/voyage`): the owner's whole path as one line, from the
record's first location line to today, on the Life door. A time slider and play; chapters colour it;
flights are arcs; a sea passage follows its route on the water; a stretch with a day or more and no
location is dotted, a week or more with none a marked gap; any point opens its day. Built ahead, as the
doors are, from a file kept beside the built pages: the page never reads the location lines when it is
opened. On the four synthetic years (`library_record.py`) with what the voyage needs besides: two
chapters, a flight flown in 2024 and a passage of a yacht whose MMSI is in the reserved 970 range.
Nobody and nothing here exists."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime
from html import escape
from pathlib import Path
from typing import Any

import oslo_map
import pytest
from four_years import OSLO
from library_record import library_record
from persona import dwell, utc
from phone_width import problems
from timing import within

from logbook import cli
from logbook.contrib import library_build, serve, voyage
from logbook.core.store import Logbook

PAGE, TWIN = voyage.PATH, voyage.TWIN
TODAY = "2026-01-02"  # the record's today in these tests: after the four years
NOW = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
BERGEN_AIRPORT = (60.2934, 5.2181)  # BGO, as the bundled table has it (to two decimals here)
FLIGHT_DAY = "2024-06-10"
PASSAGE_DAY = "2024-07-05"
HARBOUR = (59.9050, 10.7350)  # Oslo's inner harbour: where the passage leaves
DROBAK = (59.6600, 10.6300)  # where it arrives
ROUTE = [[10.735, 59.905], [10.700, 59.850], [10.600, 59.780], [10.630, 59.660]]  # lon, lat: down the fjord
YACHT = "019cadd3-6bc0-7dcd-9133-000000000901"
YACHT_MMSI = "970000123"
CHAPTER_WINTER = "The Bergen winter"
CHAPTER_HOME = "Home again"

# the budgets, on the four years (the numbers the pull request reports, measured by these tests); a time is
# what a quiet machine takes, asserted `within` it as every wall-clock limit of the suite is (`timing.py`)
PAGE_BYTES = 75_000  # the whole life's page, HTML: 300 KB for sixteen years, a quarter of it for four
TWIN_BYTES = 80_000  # its JSON twin
FIRST_PAINT_S = 2.0  # the whole life, cold: every day's track read, simplified and kept
BUILT_S = 0.1  # the page from the build, as the phone asks for it


def chapter(name: str, first: str, last: str, at: str) -> dict[str, Any]:
    return {
        "at": at,
        "source": "manual",
        "kind": "chapter",
        "tier": 2,
        "payload": {"schema": "chapter/v1", "name": name, "from": first, "to": last, "rules": ""},
    }


def flight_flown() -> list[dict[str, Any]]:
    """Oslo in the early morning, XY 611 to Bergen 08:00 to 08:50 UTC, a point in the air (left out of
    the line: the flight is the arc), Bergen by noon."""
    return [
        *dwell(FLIGHT_DAY, "05:00", "07:30", OSLO, every_min=30, noise_m=20),
        {
            "at": utc(FLIGHT_DAY, "10:20"),
            "source": "phone",
            "kind": "location",
            "tier": 1,
            "payload": {"schema": "location/v1", "lat": 60.9, "lon": 8.0},
        },
        {
            "at": utc(FLIGHT_DAY, "10:00"),
            "end": utc(FLIGHT_DAY, "10:50"),
            "source": "manual",
            "kind": "flight",
            "tier": 1,
            "payload": {
                "schema": "flight/v1",
                "raw_id": f"fx-{FLIGHT_DAY}-611",
                "date": FLIGHT_DAY,
                "carrier": "XY",
                "number": "611",
                "from": {"iata": "OSL"},
                "to": {"iata": "BGO"},
                "scheduled_departure": utc(FLIGHT_DAY, "10:00"),
                "scheduled_arrival": utc(FLIGHT_DAY, "10:50"),
                "role": "passenger",
                "evidence": "declared",
                "observations": [{"evidence": "declared", "source": "manual"}],
            },
        },
        *dwell(FLIGHT_DAY, "12:00", "14:00", BERGEN_AIRPORT, every_min=30, noise_m=20),
    ]


def passage() -> list[dict[str, Any]]:
    """At the harbour in the morning, a passage of the yacht down the fjord from 09:00 to 17:00 local with
    its route, and no point of the owner's under way; at Drøbak in the evening."""
    return [
        *dwell(PASSAGE_DAY, "08:00", "09:00", HARBOUR, every_min=20, noise_m=10),
        {
            "at": utc(PASSAGE_DAY, "09:00"),
            "end": utc(PASSAGE_DAY, "17:00"),
            "source": "passages",
            "kind": "journey",
            "tier": 1,
            "payload": {
                "schema": "journey/v1",
                "raw_id": f"passages:yacht:{PASSAGE_DAY}T09:00:oslo",
                "mode": "passage",
                "provider": "deck-log",
                "subject": YACHT,
                "evidence": "declared",
                "from": {"name": "Oslo", "lat": HARBOUR[0], "lon": HARBOUR[1]},
                "to": {"name": "Drøbak", "lat": DROBAK[0], "lon": DROBAK[1]},
                "geometry": {"type": "LineString", "coordinates": ROUTE},
            },
        },
        *dwell(PASSAGE_DAY, "17:00", "18:00", DROBAK, every_min=20, noise_m=10),
    ]


def voyage_record(root: Path) -> Logbook:
    lb = library_record(root)
    lb.append_many(
        [
            chapter(CHAPTER_WINTER, "2022-01-01", "2022-03-31", "2022-04-01T08:00:00Z"),
            chapter(CHAPTER_HOME, "2022-04-01", "2023-12-31", "2024-01-01T08:00:00Z"),
            *flight_flown(),
            *passage(),
        ]
    )
    assets = {"assets": [{"id": YACHT, "kind": "yacht", "name": "Nordlys", "mmsi": YACHT_MMSI}]}
    (lb.root / "assets.json").write_text(json.dumps(assets), encoding="utf-8")
    return lb


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    root = tmp_path_factory.mktemp("voyage") / "lb"
    voyage_record(root)
    yield root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _site(lb: Logbook, **kw: Any) -> serve.Site:
    return serve.Site(lb, now=lambda: NOW, **kw)


def _read(lb: Logbook, **kw: Any) -> dict[str, Any]:
    return voyage.read(lb, TODAY, **kw)


def _hash(script: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()


def _steps(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Every step of the line: two points running after each other in a run, of the run's kind and chapter,
    with the days between them that hold no point (`empty`)."""
    out = []
    for run in data["runs"]:
        for a, b in zip(run["points"], run["points"][1:], strict=False):
            empty = (date.fromisoformat(b[2]) - date.fromisoformat(a[2])).days - 1
            out.append(
                {
                    "kind": run["kind"],
                    "chapter": run["chapter"],
                    "from": a[:2],
                    "to": b[:2],
                    "from_day": a[2],
                    "to_day": b[2],
                    "empty": max(0, empty),
                }
            )
    return out


def _near(a: list[float] | tuple[float, ...], b: tuple[float, float], degrees: float = 0.01) -> bool:
    return abs(float(a[0]) - b[0]) <= degrees and abs(float(a[1]) - b[1]) <= degrees


# -- the reader ------------------------------------------------------------------------------------------


def test_the_line_runs_from_the_first_location_line_to_today(lb: Logbook) -> None:
    data = _read(lb)
    assert data["reader"] == voyage.READER
    assert data["first"] == "2022-01-03", "the first day a location line is on, not the first resolution"
    assert data["last"] == TODAY
    days = [p[2] for run in data["runs"] for p in run["points"]]
    assert days == sorted(days), "the line runs in time order"
    assert days[0] == "2022-01-03" and days[-1] <= TODAY


def test_nothing_after_today_is_drawn(lb: Logbook) -> None:
    data = voyage.read(lb, "2024-06-30")
    days = [p[2] for run in data["runs"] for p in run["points"]]
    assert max(days) <= "2024-06-30"
    assert all(f["day"] <= "2024-06-30" for f in data["flights"])
    assert not any(s["kind"] == voyage.SEA for s in _steps(data)), "the passage of July is after it"


def test_a_flight_is_an_arc_between_its_airports_and_its_points_in_the_air_are_left_out(lb: Logbook) -> None:
    data = _read(lb)
    flown = [f for f in data["flights"] if f["day"] == FLIGHT_DAY]
    assert len(flown) == 1 and flown[0]["from"] == "OSL" and flown[0]["to"] == "BGO"
    arcs = [s for s in _steps(data) if s["kind"] == voyage.FLIGHT]
    assert any(_near(s["to"], BERGEN_AIRPORT, 0.05) for s in arcs), arcs
    points = [p for run in data["runs"] for p in run["points"]]
    assert not any(_near((p[0], p[1]), (60.9, 8.0), 0.05) for p in points), "a point in the air"


def test_a_sea_passage_follows_its_route_on_the_water(lb: Logbook) -> None:
    data = _read(lb)
    sea = [s for s in _steps(data) if s["kind"] == voyage.SEA]
    assert sea, "the passage is drawn as one"
    walked = [tuple(s["from"]) for s in sea] + [tuple(s["to"]) for s in sea]
    assert any(_near(p, (59.780, 10.600)) for p in walked), (
        "through the route's waypoint, not straight across"
    )
    assert not any(
        s["kind"] == voyage.SOLID and _near(s["from"], HARBOUR) and _near(s["to"], DROBAK)
        for s in _steps(data)
    ), "never a straight line from the harbour to Drøbak"


def test_a_passage_the_owner_was_not_at_is_not_drawn_as_theirs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The owner's own track decides whether they were aboard (ADR 0018, rule 3): at home in Oslo that
    morning and evening, far from either end, the yacht's passage is not the owner's line."""
    root = tmp_path / "lb"
    lb = library_record(root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    away = [line for line in passage() if line["kind"] == "journey"]
    away += dwell(PASSAGE_DAY, "08:00", "09:00", (60.3913, 5.3221), every_min=20)  # in Bergen
    away += dwell(PASSAGE_DAY, "17:00", "18:00", (60.3913, 5.3221), every_min=20)
    lb.append_many(away)
    assert not any(s["kind"] == voyage.SEA for s in _steps(voyage.read(Logbook(root), TODAY)))


def test_a_stretch_with_a_day_and_no_location_is_dotted_and_a_week_with_none_is_a_gap(lb: Logbook) -> None:
    data = _read(lb)
    steps = _steps(data)
    assert any(s["kind"] == voyage.THIN for s in steps), "the Bergen winter's days three apart"
    assert any(s["kind"] == voyage.SOLID for s in steps), "within a day"
    for s in steps:
        empty = s["empty"]
        if s["kind"] == voyage.THIN:
            assert 1 <= empty < voyage.GAP_DAYS, s
        if s["kind"] == voyage.SOLID:
            assert empty == 0, s
    assert data["gaps"], "between the Bergen winter and the spring at home, and more"
    spring = [g for g in data["gaps"] if g["after"] <= "2022-03-31" and g["before"] >= "2022-04-01"]
    assert spring and spring[0]["days"] >= voyage.GAP_DAYS
    for g in data["gaps"]:  # a gap is never a step: no line is drawn across it
        assert not any(s["from_day"] == g["after"] and s["to_day"] == g["before"] for s in steps)


def test_the_chapters_colour_the_line_and_a_gate_without_tier_2_has_none(lb: Logbook) -> None:
    data = _read(lb)
    names = [c["name"] for c in data["chapters"]]
    assert names == [CHAPTER_WINTER, CHAPTER_HOME]
    winter = [s for s in _steps(data) if "2022-01-03" <= s["to_day"] <= "2022-03-31"]
    assert winter and all(s["chapter"] == 0 for s in winter)
    later = [s for s in _steps(data) if s["to_day"] >= "2024-01-01"]
    assert later and all(s["chapter"] is None for s in later)
    gated = _read(lb, tiers=(1,))
    assert gated["chapters"] == [] and all(s["chapter"] is None for s in _steps(gated))


def test_a_year_is_framed_on_its_own_days(lb: Logbook) -> None:
    data = _read(lb, year="2024")
    days = [p[2] for run in data["runs"] for p in run["points"]]
    assert days and all(d.startswith("2024") for d in days)
    assert data["year"] == "2024" and data["years"][0] == "2022" and data["years"][-1] == "2026"
    with pytest.raises(ValueError):
        _read(lb, year="1999")
    empty = _site(lb).respond(PAGE, "year=2026")  # a year of it with no point yet
    assert empty.status == 200 and b"Nothing places you in 2026" in empty.body
    assert _site(lb).respond(PAGE, "year=1999").status == 400


# -- kept once, read by delta ----------------------------------------------------------------------------


def test_the_tracks_are_kept_beside_the_built_pages_and_never_read_again_at_the_same_record(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _read(lb)
    kept = list((library_build.folder_of(lb).parent / voyage.FOLDER).glob("*.json"))
    assert len(kept) == 1
    assert not kept[0].is_relative_to(lb.root), "never in the record's folder"
    body = json.loads(kept[0].read_bytes())
    assert set(body["days"]["2022-01-03"]) >= {"n", voyage.LIFE, voyage.YEAR}

    def no_read(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("the location lines were read again")

    monkeypatch.setattr(voyage, "_located", no_read)
    assert _read(lb) == first


def test_a_new_location_line_reads_only_its_own_day_again(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    _read(lb)
    lb.append_many(dwell("2025-12-30", "10:00", "11:00", OSLO, every_min=30))
    asked: list[Any] = []
    real = voyage._located

    def spy(idx: Any, tiers: Any, days: Any = None) -> Any:
        asked.append(days)
        return real(idx, tiers, days)

    monkeypatch.setattr(voyage, "_located", spy)
    data = voyage.read(Logbook(lb.root), TODAY)
    assert asked == [["2025-12-30"]]
    assert "2025-12-30" in {p[2] for run in data["runs"] for p in run["points"]}


def test_a_sealed_record_keeps_no_track_on_this_disk(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(library_build, "allowed", lambda _lb: False)
    _read(lb)
    assert not (library_build.folder_of(lb).parent / voyage.FOLDER).exists()


# -- the page ----------------------------------------------------------------------------------------------


def test_its_address_is_on_the_life_door_and_leaves_a_line_s_address_alone(lb: Logbook) -> None:
    assert PAGE == "/life/voyage" and TWIN == "/life/voyage.json"
    assert serve.LINE_PATH.match(PAGE) is None
    site = _site(lb)
    page = site.respond(PAGE, "").body.decode("utf-8")
    assert 'aria-current="page">Life<' in page, "the Life door is the one marked"
    assert site.respond("/line/no-such-line", "").status == 404, "a line's address still names a line"
    life = site.respond("/life", "").body.decode("utf-8")
    assert f'href="{PAGE}"' in life, "Life links to it"


def test_the_page_carries_its_one_script_by_hash_and_fetches_nothing(lb: Logbook) -> None:
    r = _site(lb).respond(PAGE, "")
    assert r.status == 200, r.body[:400]
    page = r.body.decode("utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts == [voyage.SCRIPT]
    assert f"script-src '{_hash(voyage.SCRIPT)}'" in (r.csp or "")
    assert "connect-src" not in (r.csp or "")
    for url in re.findall(r'(?:href|src)="([^"]*)"', page):
        assert url.startswith("/") and not url.startswith("//"), url
    assert "http://" not in page.replace("http://www.w3.org/2000/svg", "") and "https://" not in page


def test_the_page_draws_without_its_script_and_the_slider_waits_for_it(lb: Logbook) -> None:
    page = _site(lb).respond(PAGE, "").body.decode("utf-8")
    assert '<svg id="voyage"' in page
    assert re.search(r'<div class="when"[^>]* hidden', page), "the slider and play only with the script"
    assert 'class="run flight' in page and " Q" in page, "a flight drawn as an arc"
    assert 'class="run thin' in page and 'class="run sea' in page
    assert 'class="gap"' in page, "a gap's ends are marked"
    assert 'class="run solid c0' in page or 'class="run thin c0' in page, "the first chapter's colour"
    assert 'href="/life/voyage?year=2024"' in page, "each year its own frame, without the script"
    data = json.loads(
        re.search(r'<script type="application/json" id="voyage-data">(.*?)</script>', page, re.S)[1]
    )
    assert data["first"] == "2022-01-03" and data["p"], "every point and its day, for the slider and a click"


def test_a_moment_in_the_address_sets_the_slider_and_lightens_what_came_after(lb: Logbook) -> None:
    page = _site(lb).respond(PAGE, "at=2023-06-15").body.decode("utf-8")
    assert re.search(r'<input id="when"[^>]* value="(\d+)"', page)
    assert 'class="run' in page and " later" in page
    assert 'href="/day/2023-06-15"' in page, "the moment opens its day"
    assert _site(lb).respond(PAGE, "at=someday").status == 400


def _wide_map(path: Path) -> Path:
    """The synthetic coast with empty tiles from zoom 3, so a box the size of a country can be drawn."""
    tiles = dict(oslo_map.coast_tiles())
    for z in range(3, 7):
        n = 1 << z
        (x0, y0), (x1, y1) = oslo_map.world(0.0, 66.0), oslo_map.world(20.0, 55.0)
        for x in range(int(x0 * n), int(x1 * n) + 1):
            for y in range(int(y0 * n), int(y1 * n) + 1):
                tiles[(z, x, y)] = oslo_map.encode_tile(z, x, y, [])
    return oslo_map.write_pmtiles(path, tiles, bounds=(0.0, 55.0, 20.0, 66.0))


def test_the_chart_is_drawn_from_the_bundled_land_and_the_map_file_when_it_holds_the_line(
    lb: Logbook, tmp_path: Path
) -> None:
    page = _site(lb).respond(PAGE, "").body.decode("utf-8")
    assert 'class="land"' in page and "<img" not in page, "no map file: the chart, from the land table"
    assert escape(voyage.CHART_SAID) in page
    narrow = oslo_map.write_pmtiles(
        tmp_path / "coast.pmtiles", oslo_map.coast_tiles(), bounds=(0.0, 55.0, 20.0, 66.0)
    )
    cli.main(["setup", "map", str(narrow), "--yes"])
    site = _site(Logbook(lb.root))
    page = site.respond(PAGE, "").body.decode("utf-8")
    assert "<img" not in page and escape(voyage.TOO_WIDE) in page, "a file only a town wide: the chart"
    assert site.respond(voyage.MAP_PATH, "").status == 404
    cli.main(["setup", "map", str(_wide_map(tmp_path / "wide.pmtiles")), "--yes"])
    site = _site(Logbook(lb.root))
    page = site.respond(PAGE, "").body.decode("utf-8")
    src = re.search(r'<img class="map" src="([^"]+)"', page)
    assert src is not None, page[:2000]
    path_, _, query = src[1].partition("?")
    image = site.respond(path_, query)
    assert image.status == 200 and image.body.startswith(b"<svg"), image.body[:200]
    chart = site.respond(PAGE, "style=chart").body.decode("utf-8")
    assert 'class="land"' in chart and "<img" not in chart


def test_the_twin_is_the_same_voyage_for_an_agent(lb: Logbook) -> None:
    r = _site(lb).respond(TWIN, "year=2024")
    assert r.status == 200 and r.content_type.startswith("application/json")
    data = json.loads(r.body)
    assert data["reader"] == voyage.READER and data["year"] == "2024"
    assert data == json.loads(json.dumps(_read(lb, year="2024")))


def test_no_count_stands_beside_a_name(lb: Logbook) -> None:
    """The chapters are the only names on the page; a chapter's days follow its name after a word."""
    page = _site(lb).respond(PAGE, "").body.decode("utf-8")
    for name in (CHAPTER_WINTER, CHAPTER_HOME):
        for m in re.finditer(re.escape(name), page):
            after = re.sub(r"<[^>]+>", "", page[m.end() : m.end() + 40])
            assert not re.match(r"\s*[(:·]?\s*\d+\s", after), after


# -- the budgets -------------------------------------------------------------------------------------------


def test_the_whole_life_fits_its_budgets(lb: Logbook) -> None:
    site = _site(lb)
    started = time.perf_counter()
    r = site.respond(PAGE, "")
    cold = time.perf_counter() - started
    assert r.status == 200
    assert cold <= within(FIRST_PAINT_S), f"the whole life took {cold:.2f} s cold"
    assert len(r.body) <= PAGE_BYTES, f"the page is {len(r.body):,} bytes"
    twin = site.respond(TWIN, "")
    assert len(twin.body) <= TWIN_BYTES, f"the twin is {len(twin.body):,} bytes"
    assert problems(r.body.decode("utf-8")) == [], "nothing a phone scrolls sideways for"


def test_it_is_built_ahead_and_opens_from_the_build_without_reading_a_line(
    lb: Logbook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert PAGE in library_build.targets(_site(lb), TODAY), "built with the doors: Life links to it"
    library = library_build.Library(lb, tmp_path / "library")
    built = library_build.build(lb, _site(lb), library, only=[PAGE])
    assert not built.failed, built.failed

    def no_read(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("the location lines were read when the page was opened")

    monkeypatch.setattr(voyage, "_located", no_read)
    monkeypatch.setattr(voyage, "read", no_read)
    site = _site(Logbook(lb.root), library=library)
    started = time.perf_counter()
    r = site.respond(PAGE, "")
    took = time.perf_counter() - started
    assert r.status == 200 and b'<svg id="voyage"' in r.body
    assert took <= within(BUILT_S), f"the built page took {took:.3f} s"


def test_an_empty_record_says_what_will_draw_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    r = _site(lb).respond(PAGE, "")
    assert r.status == 200 and escape(voyage.NOWHERE).encode() in r.body
    assert json.loads(_site(lb).respond(TWIN, "").body)["runs"] == []


# -- the blind review's findings, 18 December 2026 ----------------------------------------------------------


def _sparse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """Three mornings a month apart and nothing between: every step a gap."""
    lb = Logbook.init(tmp_path / "sparse", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    for day in ("2025-01-01", "2025-02-01", "2025-03-05"):
        lb.append_many(dwell(day, "09:00", "10:00", OSLO, every_min=30))
    return lb


def test_a_voyage_of_gaps_alone_still_draws_each_point_and_rings_its_silences(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = _sparse(tmp_path, monkeypatch)
    data = _read(lb)
    assert len(data["gaps"]) == 2
    days = {p[2] for run in data["runs"] for p in run["points"]}
    assert days == {"2025-01-01", "2025-02-01", "2025-03-05"}, "a point between two gaps is still drawn"
    page = _site(lb).respond(PAGE, "").body.decode("utf-8")
    assert "None" not in re.sub(r"<[^>]+>", " ", page)
    rings = re.findall(r'<circle class="gap"[^>]*/>', page)
    assert rings and len(rings) == len(set(rings)), "each end of a silence ringed once"


def test_a_night_flight_lands_on_the_day_after(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lb = Logbook.init(tmp_path / "night", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    day, after = "2025-06-10", "2025-06-11"
    lb.append_many(dwell(day, "20:00", "21:00", OSLO, every_min=30))
    lb.append_many(
        [
            {
                "at": utc(day, "22:30"),
                "end": utc(after, "01:30"),
                "source": "manual",
                "kind": "flight",
                "tier": 1,
                "payload": {
                    "schema": "flight/v1",
                    "raw_id": f"fx-{day}-801",
                    "date": day,
                    "carrier": "XY",
                    "number": "801",
                    "from": {"iata": "OSL"},
                    "to": {"iata": "BGO"},
                    "role": "passenger",
                    "evidence": "declared",
                    "observations": [{"evidence": "declared", "source": "manual"}],
                },
            }
        ]
    )
    lb.append_many(dwell(after, "08:00", "09:00", BERGEN_AIRPORT, every_min=30))
    arcs = [s for s in _steps(_read(lb)) if s["kind"] == voyage.FLIGHT]
    assert len(arcs) == 1 and arcs[0]["from_day"] == day and arcs[0]["to_day"] == after


def _spy(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    asked: list[Any] = []
    real = voyage._located

    def spy(idx: Any, tiers: Any, days: Any = None) -> Any:
        asked.append(days)
        return real(idx, tiers, days)

    monkeypatch.setattr(voyage, "_located", spy)
    return asked


def test_a_retraction_reads_every_day_again_and_its_point_is_gone(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    _read(lb)
    with lb.index() as idx:
        (seq,) = idx.db.execute(
            "SELECT seq FROM lines WHERE kind = 'location' AND lat > 60.85 AND lat < 60.95"
        ).fetchone()  # the point in the air over the mountains, which is no flight's here once read whole
    lb.retract(int(seq), "a test")
    asked = _spy(monkeypatch)
    _read(Logbook(lb.root))
    assert asked == [None], "a retraction may take a point from any day: every day read again"


def test_the_settings_and_the_levels_are_part_of_what_was_kept(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The record's zone moves every local day; a sealed record opened later reads points it could not
    before; a level's tolerance changes in the code: none of them keeps the same `seq`, so the kept file
    names what it was read under (`kept.stamp`) and is read whole again under another."""
    _read(lb)
    asked = _spy(monkeypatch)
    _read(Logbook(lb.root))
    assert asked == [], "nothing changed: nothing read"
    meta = json.loads(lb.meta_path.read_text(encoding="utf-8"))
    meta["voyage_test"] = "another setting"  # any change to logbook.json, the zone's among them
    lb.meta_path.write_text(json.dumps(meta), encoding="utf-8")
    _read(Logbook(lb.root))
    assert asked == [None]
    monkeypatch.setattr(voyage, "LIFE_TOLERANCE_M", voyage.LIFE_TOLERANCE_M / 2)
    _read(Logbook(lb.root))
    assert asked == [None, None]


def test_a_record_that_may_no_longer_keep_its_track_removes_the_one_it_kept(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    _read(lb)
    folder = library_build.folder_of(lb).parent / voyage.FOLDER
    assert list(folder.glob("*.json"))
    monkeypatch.setattr(library_build, "allowed", lambda _lb: False)
    _read(Logbook(lb.root))
    assert not folder.exists(), "sealed since, or plaintext_cache turned off: nothing left on the disk"


def test_a_page_of_tier_1_names_no_chapter(lb: Logbook) -> None:
    site = _site(lb, tiers=(1,))
    for path in (PAGE, TWIN):
        text = site.respond(path, "").body.decode("utf-8")
        assert CHAPTER_WINTER not in text and CHAPTER_HOME not in text, path


def test_the_built_page_keeps_its_policy(lb: Logbook, tmp_path: Path) -> None:
    library = library_build.Library(lb, tmp_path / "library")
    library_build.build(lb, _site(lb), library, only=[PAGE])
    r = _site(Logbook(lb.root), library=library).respond(PAGE, "")
    assert f"script-src '{_hash(voyage.SCRIPT)}'" in (r.csp or "")
