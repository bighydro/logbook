"""Relive mode (`logbook.contrib.relive`, `/journeys/FIRST/LAST/relive`): a journey played back one day
at a time. The day's track on the map file (or on a plain canvas, said in one sentence), each photo a
numbered pin where it was taken and a thumbnail that loads only when its day is shown, the day's people
confirmed and proposed, the day's draft in pencil; arrow keys and a swipe move one day; a JSON twin.
On the four synthetic years (`library_record.py`), whose Bergen winter of 2022 is 89 days long; the map
files are the synthetic coast of `oslo_map.py`. Nobody and nothing here exists."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import oslo_map
import pytest
from library_record import BERGEN, BERGEN_WINTER, PHOTO_A, PHOTO_B, library_record
from persona import photo, utc
from timing import within

from logbook import cli
from logbook.contrib import day_photos, library_build, relive, serve
from logbook.contrib.map import NO_MAP_FILE, svg
from logbook.core import policy
from logbook.core.store import Logbook

FIRST, LAST = "2022-01-03", "2022-03-31"
PAGE = f"/journeys/{FIRST}/{LAST}/relive"
TWIN = f"{PAGE}.json"
DAYS = 89  # the third of January to the return day, the first of April

# the budgets, on the four years (the numbers the pull request reports, measured by these tests); a time is
# what a quiet machine takes, asserted `within` it as every wall-clock limit of the suite is (`timing.py`)
PAGE_BYTES = 40_000  # one day's page, HTML
TWIN_BYTES = 20_000  # one day's JSON twin
FIRST_PAINT_S = 2.0  # the first day, cold: the journey read and its track simplified and kept
NEXT_DAY_S = 0.5  # every day after it, the journey's reading shared


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    root = tmp_path_factory.mktemp("relive") / "lb"
    library_record(root)
    yield root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _west_coast(path: Path) -> Path:
    """A map file whose bounds hold Bergen (the coast's tiles, and none at Bergen: land and the track)."""
    return oslo_map.write_pmtiles(path, oslo_map.coast_tiles(), bounds=(4.0, 58.0, 12.0, 64.0))


def _set_map(lb: Logbook, path: Path) -> None:
    cli.main(["setup", "map", str(path), "--yes"])
    assert Logbook(lb.root).meta.get("map_file")


def _hash(script: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()


# -- the reader ------------------------------------------------------------------------------------------


def test_the_journey_plays_from_its_first_day_to_its_return_day(lb: Logbook) -> None:
    data = relive.read(lb, BERGEN_WINTER)
    assert data["id"] == BERGEN_WINTER and data["reader"] == relive.READER
    assert data["days"][0] == FIRST and data["days"][-1] == "2022-04-01" and len(data["days"]) == DAYS
    day = data["day"]
    assert day["day"] == FIRST and day["n"] == 1 and day["previous"] is None and day["next"] == "2022-01-04"
    last = relive.read(lb, BERGEN_WINTER, "2022-04-01")["day"]
    assert last["next"] is None and last["previous"] == LAST
    with pytest.raises(ValueError, match="not a day of"):
        relive.read(lb, BERGEN_WINTER, "2022-06-01")


def test_a_day_carries_its_track_its_photos_where_taken_and_its_lines(lb: Logbook) -> None:
    day = relive.read(lb, BERGEN_WINTER)["day"]
    track = day["track"]
    assert 2 <= len(track["points"]) <= relive.MOST_POINTS, "simplified, never every point of the day"
    assert all(len(p) == 2 for p in track["points"])
    assert abs(track["points"][0][0] - 60.39) < 0.2, "in Bergen"
    assert track["lines"] >= len(track["points"]), "how many location lines the track was made from"
    photo = day["photos"][0]
    assert photo["id"] == PHOTO_A and photo["n"] == 1
    assert (round(photo["lat"], 2), round(photo["lon"], 2)) == (60.39, 5.32), "where it was taken"
    assert photo["starred"] is False and photo["drawn"] is False, "no pixels on this machine"
    later = relive.read(lb, BERGEN_WINTER, "2022-02-01")["day"]
    assert [p["id"] for p in later["photos"]] == [PHOTO_B]


def test_the_track_is_simplified_once_and_kept_beside_the_built_pages(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = relive.read(lb, BERGEN_WINTER)["day"]["track"]
    assert first["points"]
    kept = list((library_build.folder_of(lb).parent / relive.FOLDER).glob("*.json"))
    assert len(kept) == 1, "one file for the journey, in the cache folder"
    assert not str(kept[0]).startswith(str(lb.root)), "never in the record's own folder"
    body = json.loads(kept[0].read_text(encoding="utf-8"))
    assert body["trip"] == BERGEN_WINTER and len(body["days"]) == DAYS

    def never(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("simplified again")

    monkeypatch.setattr(relive, "simplified", never)
    assert relive.read(lb, BERGEN_WINTER)["day"]["track"] == first, "read from the file"


def test_nothing_is_kept_on_a_record_that_may_keep_no_reading(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(library_build, "allowed", lambda _lb: False)
    assert relive.read(lb, BERGEN_WINTER)["day"]["track"]["points"]
    assert not (library_build.folder_of(lb).parent / relive.FOLDER).exists()


def test_the_record_is_not_changed_by_reading(lb: Logbook) -> None:
    head = lb.meta["head"]
    relive.read(lb, BERGEN_WINTER, "2022-02-01")
    assert Logbook(lb.root).meta["head"] == head


def test_without_a_map_file_the_track_is_on_a_plain_canvas_and_the_page_says_why(lb: Logbook) -> None:
    where = relive.read(lb, BERGEN_WINTER)["map"]
    assert where["drawn"] == relive.CANVAS and where["said"] == NO_MAP_FILE


def test_a_journey_outside_the_map_file_says_so_in_one_sentence(lb: Logbook, tmp_path: Path) -> None:
    _set_map(lb, oslo_map.write_coast(tmp_path / "coast.pmtiles"))
    where = relive.read(lb, BERGEN_WINTER)["map"]
    assert where["drawn"] == relive.CANVAS and where["said"] == relive.OUTSIDE
    assert relive.OUTSIDE.count(".") == 1 and relive.OUTSIDE.endswith(".")


def test_a_journey_inside_the_map_file_is_drawn_on_it(lb: Logbook, tmp_path: Path) -> None:
    _set_map(lb, _west_coast(tmp_path / "west.pmtiles"))
    data = relive.read(lb, BERGEN_WINTER)
    assert data["map"]["drawn"] == relive.MAP and data["map"]["said"] is None
    drawn = relive.map_of(lb, data["day"])
    assert len(drawn.encode("utf-8")) <= svg.BUDGET
    assert 'class="move trail"' in drawn, "the day's track"
    assert '<text class="pin"' in drawn and ">1</text>" in drawn, "the day's photo, pin 1, where it was taken"


def test_the_renderer_draws_a_trail_under_the_pins(tmp_path: Path) -> None:
    path = oslo_map.write_coast(tmp_path / "coast.pmtiles")
    trail = ((59.906, 10.71), (59.903, 10.725), (59.901, 10.735))
    drawn = svg.render(path, svg.Box(10.70, 59.895, 10.745, 59.91), 390, svg.Track(trail=trail)).svg
    assert drawn.count('class="move trail"') == 1
    assert drawn.index('<g class="track">') < drawn.index('class="move trail"'), "in the track's group, first"


def test_a_day_names_its_people_confirmed_and_proposed_apart(lb: Logbook) -> None:
    data = relive.read(lb, BERGEN_WINTER)
    seen = [relive.read(lb, BERGEN_WINTER, d)["day"]["people"] for d in data["days"][:20]]
    confirmed = {p["name"] for day in seen for p in day["confirmed"]}
    assert "Astrid Bakke" in confirmed or "Ingrid Aas" in confirmed, "the journey's people, on their days"
    for day in seen:
        assert not {p["name"] for p in day["confirmed"]} & {p["name"] for p in day["proposed"]}


def test_the_day_s_draft_is_carried_as_a_draft(lb: Logbook) -> None:
    lb.append_many([_day_draft(lb, FIRST, "A grey first day by the harbour.")])
    draft = relive.read(lb, BERGEN_WINTER)["day"]["draft"]
    assert draft is not None and draft["source"].startswith("model:")
    assert draft["segments"][0]["text"] == "A grey first day by the harbour."
    assert relive.read(lb, BERGEN_WINTER, "2022-01-04")["day"]["draft"] is None


def _day_draft(lb: Logbook, day: str, words: str) -> dict[str, Any]:
    """A model's draft of `day`, written under the `dream` entry the record holds."""
    version = policy.version(policy.dream_entry(lb.root))
    return {
        "at": utc("2022-04-02", "07:30"),
        "source": "model:qwen2.5-7b-instruct",
        "kind": "draft",
        "tier": 2,
        "payload": {
            "schema": "draft/v1",
            "unit": "day",
            "subject": day,
            "read_head": "b" * 64,
            "read_count": 12,
            "language": "en",
            "segments": [{"text": words, "unsupported": True}],
            "extra": {"policy_version": version},
        },
    }


# -- the page --------------------------------------------------------------------------------------------


def _get(site: serve.Site, path: str, query: str = "") -> serve.Response:
    return site.respond(path, query)


def test_the_page_carries_its_one_script_by_hash_and_images_from_this_machine_only(lb: Logbook) -> None:
    r = _get(serve.Site(lb), PAGE)
    assert r.status == 200, r.body[:400]
    page = r.body.decode("utf-8")
    script = re.search(r"<script>(.*?)</script>", page, re.S)
    assert script is not None and script.group(1) == relive.SCRIPT
    assert f"script-src '{_hash(relive.SCRIPT)}'" in r.csp and "img-src 'self'" in r.csp
    assert "connect-src" not in r.csp and "default-src 'none'" in r.csp
    assert 'rel="next"' in page and 'rel="prev"' not in page, "the first day: forward only"
    assert f'href="{PAGE}?day=2022-01-04"' in page
    assert "ArrowRight" in relive.SCRIPT and "touchend" in relive.SCRIPT


def test_the_page_says_where_the_track_is_drawn_and_numbers_the_photo(lb: Logbook) -> None:
    page = _get(serve.Site(lb), PAGE).body.decode("utf-8")
    assert NO_MAP_FILE.split(":")[0] in page, "no map file: said in one sentence"
    assert '<svg class="track canvas"' in page, "the track on a plain canvas, inline"
    assert "1 photo not on this machine" in page, "never a broken image"


def test_a_photo_loads_only_when_its_day_is_shown(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    real = day_photos.stored
    monkeypatch.setattr(
        day_photos,
        "stored",
        lambda lb_, line, beside=None: True if line["id"] == PHOTO_A else real(lb_, line, beside),
    )
    site = serve.Site(lb)
    first = _get(site, PAGE).body.decode("utf-8")
    assert f'src="/photo/{PHOTO_A}"' in first and 'loading="lazy"' in first
    assert PHOTO_B not in first, "the photo of another day is not on this day's page"


def test_the_map_is_an_image_of_this_machine_loaded_with_its_day(lb: Logbook, tmp_path: Path) -> None:
    _set_map(lb, _west_coast(tmp_path / "west.pmtiles"))
    site = serve.Site(Logbook(lb.root))
    page = _get(site, PAGE).body.decode("utf-8")
    src = f"{PAGE}/map/{FIRST}.svg"
    assert f'src="{src}"' in page
    r = _get(site, src)
    assert r.status == 200 and r.content_type.startswith("image/svg+xml")
    assert len(r.body) <= svg.BUDGET and b'class="move trail"' in r.body
    assert "script-src" not in r.csp
    assert _get(site, f"{PAGE}/map/2022-06-01.svg").status == 404


def _face(name: str) -> dict[str, Any]:
    """A photo on the first day with `name`'s face in it: the person proposed, never confirmed."""
    line = photo(utc(FIRST, "15:00"), BERGEN)
    line["payload"].setdefault("extra", {})["faces"] = [name]
    return line


def test_people_proposed_are_grey_and_the_draft_is_in_pencil(lb: Logbook) -> None:
    lb.append_many([_day_draft(lb, FIRST, "A grey first day by the harbour."), _face("Camilla Strand")])
    people = relive.read(Logbook(lb.root), BERGEN_WINTER)["day"]["people"]
    assert [p["name"] for p in people["proposed"]] == ["Camilla Strand"]
    page = _get(serve.Site(Logbook(lb.root)), PAGE).body.decode("utf-8")
    assert '<div class="draft pencil">' in page and "A grey first day by the harbour." in page
    assert "draft" in page[page.index('<div class="draft pencil">') - 300 :].lower()
    assert '<li class="proposed mute">Camilla Strand <small>proposed</small></li>' in page
    assert ">Astrid Bakke</a></li>" in page, "a confirmed person in ink, a link to their page"


def test_the_json_twin_is_the_reader_s_answer(lb: Logbook) -> None:
    r = _get(serve.Site(lb), TWIN, "day=2022-02-01")
    assert r.status == 200 and r.content_type.startswith("application/json")
    data = json.loads(r.body)
    assert data["reader"] == relive.READER and data["day"]["day"] == "2022-02-01"
    assert data == json.loads(json.dumps(relive.read(lb, BERGEN_WINTER, "2022-02-01")))


def test_an_unknown_day_or_journey_is_a_404(lb: Logbook) -> None:
    site = serve.Site(lb)
    assert _get(site, PAGE, "day=2022-06-01").status == 404
    assert _get(site, "/journeys/2022-06-01/2022-06-02/relive").status == 404


def test_a_star_from_the_relive_page_returns_to_its_day(lb: Logbook) -> None:
    site = serve.Site(lb)
    back = f"{PAGE}?day={FIRST}"
    r = site.write(
        serve.STAR_PATH, {"act": "star", "line": PHOTO_A, "day": FIRST, "back": back}, "127.0.0.1", None
    )
    assert r.status == 303 and r.location == back
    assert relive.read(Logbook(lb.root), BERGEN_WINTER)["day"]["photos"][0]["starred"] is True
    elsewhere = site.write(
        serve.STAR_PATH,
        {"act": "unstar", "line": PHOTO_A, "day": FIRST, "back": "https://example.org/"},
        "127.0.0.1",
        None,
    )
    assert elsewhere.status == 303 and elsewhere.location.startswith(f"/day/{FIRST}"), "only a relive page"


# -- the budgets -----------------------------------------------------------------------------------------


def test_every_day_of_the_longest_journey_is_within_the_budgets(lb: Logbook) -> None:
    site = serve.Site(lb)
    start = time.perf_counter()
    first = _get(site, PAGE)
    cold = time.perf_counter() - start
    assert first.status == 200
    assert cold <= within(FIRST_PAINT_S), f"the first day took {cold:.2f} s"
    slowest, largest, largest_twin = 0.0, len(first.body), 0
    for day in relive.read(lb, BERGEN_WINTER)["days"]:
        start = time.perf_counter()
        r = _get(site, PAGE, f"day={day}")
        slowest = max(slowest, time.perf_counter() - start)
        assert r.status == 200
        largest = max(largest, len(r.body))
        largest_twin = max(largest_twin, len(_get(site, TWIN, f"day={day}").body))
    print(
        f"relive budgets: cold {cold:.3f} s, slowest day {slowest:.3f} s,"
        f" page {largest} B, twin {largest_twin} B"
    )
    assert slowest <= within(NEXT_DAY_S), f"the slowest day took {slowest:.2f} s"
    assert largest <= PAGE_BYTES, f"a day's page is {largest} bytes"
    assert largest_twin <= TWIN_BYTES, f"a day's twin is {largest_twin} bytes"
