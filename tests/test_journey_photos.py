"""The photo review of a journey (`logbook.contrib.journey_photos`, `/journeys/FIRST/LAST/photos`): one
photo once whichever library it came from, about ten suggested over the days of any stretch, the owner's
*Keep*, *Not this one* and words, and what a trip taught them. On the four synthetic years
(`library_record.py`), whose Bergen winter of 2022 is 89 days long. Nobody and nothing here exists."""

from __future__ import annotations

import html
import json
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import phone_width
import pytest
import test_library_walk as walk
from library_record import BERGEN, BERGEN_WINTER, PHOTO_A, PHOTO_B, library_record
from persona import photo, utc
from test_immich_previews import jpeg

from logbook.contrib import journey_photos, library_build, progress, serve
from logbook.core import attachments, day_start, keepers, notes
from logbook.core.store import Logbook

FIRST, LAST = "2022-01-03", "2022-03-31"
JOURNEY = f"/journeys/{FIRST}/{LAST}"
PAGE = f"{JOURNEY}/photos"
HERE = f"http://{walk.LOOPBACK}:8765"


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    root = tmp_path_factory.mktemp("journey-photos") / "lb"
    library_record(root)
    yield root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _taken(day: str, clock: str, pixels: Logbook | None = None, **payload: Any) -> dict[str, Any]:
    """A synthetic photo; with `pixels`, one whose picture that record's store holds."""
    draft = photo(utc(day, clock), BERGEN)
    draft["payload"].update(payload)
    if pixels is not None:
        data = jpeg(f"{day} {clock} {payload}")
        pixels.attach(data, 1)
        draft["payload"]["attachment"] = attachments.reference(data, "image/jpeg")
    return draft


def _add(lb: Logbook, *drafts: dict[str, Any]) -> list[str]:
    before = {str(line["id"]) for line in lb.lines()}
    lb.append_many(list(drafts))
    return [str(line["id"]) for line in Logbook(lb.root).lines() if str(line["id"]) not in before]


def _shots(*drafts: dict[str, Any]) -> list[journey_photos.Shot]:
    lines = [{**d, "id": f"id-{n}", "seq": n} for n, d in enumerate(drafts)]
    return journey_photos.shots(lines, day_start.DayStart(walk_tz()))


def walk_tz() -> Any:
    from zoneinfo import ZoneInfo

    return ZoneInfo("Europe/Oslo")


def _site(lb: Logbook, **given: Any) -> serve.Site:
    return serve.Site(Logbook(lb.root), now=lambda: walk.OCTOBER, **given)


def _exported(lb: Logbook) -> serve.Site:
    return serve.Site(Logbook(lb.root), now=lambda: walk.OCTOBER, href=lambda path: path)


def _text(site: serve.Site, target: str = PAGE) -> str:
    path, _, query = target.partition("?")
    response = site.respond(path, query)
    assert response.status == 200, (target, response.body[:400])
    return response.body.decode("utf-8")


def _words(page: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def _post(site: serve.Site, path: str, **form: str) -> serve.Response:
    return site.write(path, form, walk.LOOPBACK, HERE)


def _kinds(lb: Logbook, kind: str) -> list[dict[str, Any]]:
    return [line for line in Logbook(lb.root).lines() if line["kind"] == kind]


# -- one photo, once --------------------------------------------------------------------------------------


def test_the_same_photo_from_two_libraries_is_one() -> None:
    a = _taken("2022-02-01", "12:00", file_name="IMG_1.HEIC", width=4032, height=3024)
    b = _taken("2022-02-01", "12:00", file_name="img_1.heic", library="apple-photos", favorite=True)
    b["at"] = b["at"].replace(":00Z", ":01Z")
    (shot,) = _shots(a, b)
    assert shot.ids == ["id-0", "id-1"] and shot.favourite, "a union: a favourite in either is one"


def test_two_libraries_may_turn_or_convert_a_photo_and_one_may_not() -> None:
    a = _taken("2022-02-01", "12:00", file_name="IMG_1.HEIC", width=4032, height=3024)
    turned = _taken("2022-02-01", "12:00", file_name="IMG_1.JPG", width=3024, height=4032)
    assert len(_shots(a, {**turned, "source": "apple-photos"})) == 1
    assert len(_shots(a, turned)) == 2, "the same library holds two files"


def test_two_hashes_or_a_photo_and_a_video_are_never_one() -> None:
    a = _taken("2022-02-01", "12:00", file_name="IMG_1.HEIC", content_hash="a" * 64)
    for other in ({"content_hash": "b" * 64}, {"media": "video"}):
        b = _taken("2022-02-01", "12:00", file_name="IMG_1.HEIC", **other)
        assert len(_shots(a, {**b, "source": "apple-photos"})) == 2, other


def test_the_same_name_two_seconds_apart_is_two_photos() -> None:
    a, b = (_taken("2022-02-01", "12:00", file_name="IMG_1.HEIC") for _ in range(2))
    b["at"] = b["at"].replace(":00Z", ":02Z")
    assert len(_shots(a, b)) == 2


# -- moments and the suggestion ---------------------------------------------------------------------------


def test_a_pause_a_step_and_a_new_day_each_begin_a_moment() -> None:
    away = _taken("2022-02-01", "13:10")
    away["payload"].update(lat=60.6, lon=5.3)
    found = _shots(
        _taken("2022-02-01", "12:00"),
        _taken("2022-02-01", "12:20"),
        _taken("2022-02-01", "13:00"),  # forty minutes later
        away,  # and twenty kilometres off
        _taken("2022-02-02", "12:00"),
    )
    assert [len(m) for m in journey_photos.moments(found)] == [2, 1, 1, 1]


def test_the_suggestion_is_spread_over_the_days_and_the_weeks() -> None:
    busy = [_taken("2022-02-01", f"{h:02}:{m:02}") for h in (9, 11, 13) for m in range(10)]
    quiet = [_taken("2022-02-02", "12:00"), _taken("2022-02-20", "12:00")]
    found = journey_photos.moments(_shots(*busy, *quiet))
    days = [found[n][0].day for n in journey_photos.ranked(found, "2022-02-01")]
    assert days == ["2022-02-01", "2022-02-20", "2022-02-02", "2022-02-01", "2022-02-01"]


def test_a_burst_weighs_as_one_picture_and_the_others_come_from_other_bursts() -> None:
    sunset = [_taken("2022-02-01", "18:00", file_name=f"SUN_{n}.HEIC") for n in range(30)]
    dinner = [_taken("2022-02-01", f"20:{m:02}") for m in range(0, 12, 2)]
    found = journey_photos.moments(_shots(*sunset, *dinner))
    order = journey_photos.ranked(found, "2022-02-01")
    assert [len(found[n]) for n in order] == [6, 30]
    mixed = found[0] + found[1]
    beside = journey_photos.beside_of(mixed, mixed[0])
    assert len({s.at for s in beside[:3]}) == 3, "three different pictures, not three of the sunset"
    assert mixed[0] not in beside and len(beside) == journey_photos.BESIDE


def test_screenshots_videos_and_received_files_are_counted_and_never_suggested(lb: Logbook) -> None:
    _add(
        lb,
        _taken("2022-02-10", "10:00", lb),
        _taken("2022-02-10", "11:00", lb, provenance="screenshot"),
        _taken("2022-02-10", "12:00", lb, provenance="received"),
        _taken("2022-02-10", "13:00", lb, media="video"),
    )
    data = journey_photos.read(lb, FIRST, LAST)
    assert data["counts"]["aside"] == {"videos": 1, "screenshots": 1, "received": 1}
    assert [p["at"] for p in data["suggested"]] == [utc("2022-02-10", "10:00")]
    assert data["counts"]["without_picture"] == 2, "the record's two photos have no pixels here"


# -- the page ---------------------------------------------------------------------------------------------


def test_the_journey_s_page_leads_here_and_the_page_says_how_to_fetch_pictures(lb: Logbook) -> None:
    site = _site(lb)
    assert f'href="{PAGE}"' in _text(site, JOURNEY)
    page = _text(site)
    assert "2 photos, 2 moments." in _words(page)
    assert "immich-previews --since 2022-01-03 --until 2022-04-01" in page
    assert phone_width.problems(page) == []


def test_keep_not_this_one_and_take_it_out(lb: Logbook) -> None:
    _add(lb, *(_taken("2022-02-10", f"10:0{n}", lb) for n in range(3)))
    site = _site(lb)
    (first,) = journey_photos.read(lb, FIRST, LAST)["suggested"]
    assert first["of"] == 3 and len(first["beside"]) == 2
    form = {"day": first["day"], "line": first["id"], "back": f"{PAGE}?most=10"}
    turned = _post(site, serve.STAR_PATH, **form, act=serve.PASS)
    assert (turned.status, turned.location) == (303, f"{PAGE}?most=10#choose")
    (second,) = journey_photos.read(lb, FIRST, LAST)["suggested"]
    assert second["id"] != first["id"], "another of the same moment"
    assert _post(site, serve.STAR_PATH, **{**form, "line": second["id"]}, act="star").status == 303
    data = journey_photos.read(lb, FIRST, LAST)
    assert [p["id"] for p in data["kept"]] == [second["id"]] and data["suggested"] == []
    page = _text(site)
    assert f'src="/photo/{second["id"]}"' in page and phone_width.problems(page) == []
    out = _post(site, journey_photos.POST, act="out", back=PAGE, photo=second["id"])
    assert (out.status, out.location) == (303, f"{PAGE}#story")
    assert journey_photos.read(lb, FIRST, LAST)["kept"] == []
    again = _post(site, journey_photos.POST, act="out", back=PAGE, photo=second["id"])
    assert again.status == 409, "a page older than the record"


def test_a_moment_gives_way_after_two_are_turned_down(lb: Logbook) -> None:
    _add(lb, *(_taken("2022-02-10", f"10:0{n}", lb) for n in range(5)))
    site = _site(lb)
    for _ in range(journey_photos.ASKED):
        (p,) = journey_photos.read(lb, FIRST, LAST)["suggested"]
        _post(site, serve.STAR_PATH, day=p["day"], line=p["id"], back=f"{PAGE}?most=10", act=serve.PASS)
    assert journey_photos.read(lb, FIRST, LAST)["suggested"] == []


def test_both_libraries_favourites_are_kept_once_and_taken_out_together(lb: Logbook) -> None:
    twin = {"file_name": "IMG_7.HEIC"}
    _add(
        lb,
        _taken("2022-02-10", "10:00", lb, **twin),
        _taken("2022-02-10", "10:00", library="apple-photos", asset_id="other", raw_id="other", **twin),
    )
    lines = [x for x in _kinds(lb, "photo") if x["payload"]["file_name"] == "IMG_7.HEIC"]
    lb.append_many([keepers.draft(x, keepers.MEMORY) for x in lines])
    data = journey_photos.read(lb, FIRST, LAST)
    (kept,) = data["kept"]
    assert len(kept["starred"]) == 2 and data["counts"]["doubles"] == 1
    _post(_site(lb), journey_photos.POST, act="out", back=PAGE, photo=",".join(kept["starred"]))
    assert journey_photos.read(lb, FIRST, LAST)["kept"] == []


# -- the owner's words ------------------------------------------------------------------------------------


def test_words_on_a_photo_are_a_private_note_that_can_change_and_go(lb: Logbook) -> None:
    site = _site(lb)
    _post(site, serve.STAR_PATH, day="2022-02-01", line=PHOTO_B, back=f"{PAGE}?most=10", act="star")
    said = _post(
        site,
        journey_photos.POST,
        act="tell",
        back=PAGE,
        photo=PHOTO_B,
        id=PHOTO_B,
        text=" The ferry\r\nwas late. ",
    )
    assert (said.status, said.location) == (303, f"{PAGE}#p-{PHOTO_B}")
    (note,) = [x for x in _kinds(lb, "note") if notes.labelled(x, notes.CAPTION)]
    assert note["tier"] == 2 and note["at"] == utc("2022-02-01", "12:00")
    assert note["payload"]["text"] == "The ferry\nwas late." and note["payload"]["extra"] == {
        "photo": PHOTO_B
    }
    head = Logbook(lb.root).meta["head"]
    assert journey_photos.tell(Logbook(lb.root), PHOTO_B, "The ferry\nwas late.") is None
    assert Logbook(lb.root).meta["head"] == head, "the same words write nothing"
    journey_photos.tell(Logbook(lb.root), PHOTO_B, "It sailed at noon.")
    (kept,) = journey_photos.read(lb, FIRST, LAST)["kept"]
    assert kept["words"]["text"] == "It sailed at noon."
    assert "It sailed at noon." in _text(site) and "was late" not in _text(site)
    journey_photos.tell(Logbook(lb.root), PHOTO_B, "")
    assert journey_photos.read(lb, FIRST, LAST)["kept"][0]["words"] is None


def test_a_lesson_is_kept_on_its_days_changed_and_taken_back(lb: Logbook) -> None:
    site = _site(lb)
    done = _post(site, journey_photos.POST, act="learn", back=PAGE, text="Go in winter.")
    assert (done.status, done.location) == (303, f"{PAGE}#learned")
    (lesson,) = journey_photos.read(lb, FIRST, LAST)["lessons"]
    assert lesson["text"] == "Go in winter."
    assert journey_photos.read(lb, "2022-03-28", LAST)["lessons"] == [], "a winter's lesson is not a week's"
    assert journey_photos.read(lb, "2022-01-01", "2022-12-31")["lessons"] == [lesson]
    _post(
        site, journey_photos.POST, act="learn", back=PAGE, line=lesson["line"], text="Go in winter, by sea."
    )
    (changed,) = journey_photos.read(lb, FIRST, LAST)["lessons"]
    assert changed["text"] == "Go in winter, by sea."
    old = _post(site, journey_photos.POST, act="learn", back=PAGE, line=lesson["line"], text="Older page.")
    assert old.status == 409
    _post(site, journey_photos.POST, act="learn", back=PAGE, line=changed["line"], text=" ")
    assert journey_photos.read(lb, FIRST, LAST)["lessons"] == []
    assert _post(site, journey_photos.POST, act="learn", back=PAGE, text=" ").status == 400


def test_a_name_from_a_face_is_a_proposal_and_an_unnamed_face_says_nothing(lb: Logbook) -> None:
    draft = _taken("2022-02-10", "10:00", lb, people=["face-1"], faces=1)
    draft["payload"]["extra"] = {"faces": ["Astrid Bakke"], "place": {"city": "Bergen", "country": "Norway"}}
    _add(lb, draft)
    (p,) = journey_photos.read(lb, FIRST, LAST)["suggested"]
    assert [w["name"] for w in p["people"]] == ["Astrid Bakke"] and p["place"] == "Bergen, Norway"
    page = _text(_site(lb))
    assert "Astrid Bakke proposed, from the faces" in _words(page) and "face-1" not in page


# -- on a long track --------------------------------------------------------------------------------------


def _point(day: str) -> dict[str, Any]:
    payload = {"schema": "location/v1", "lat": 59.9139, "lon": 10.7522}
    return {"at": f"{day}T12:00:00Z", "source": "manual", "kind": "location", "tier": 2, "payload": payload}


def test_the_review_never_waits_for_the_whole_track(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every point a phone adds, and every new version, made the next review derive every journey of the
    record first, which on a long track is over the server's limit: the page never opened."""

    def whole(*_args: object) -> None:
        pytest.fail("the review read the whole track")

    monkeypatch.setattr(progress, "_derive", whole)
    until = "2022-04-01"
    unkept = journey_photos.read(lb, FIRST, LAST)
    assert (unkept["journey"], unkept["until"]) == (f"trip:{FIRST}:{LAST}", until), "nothing kept yet"
    assert journey_photos.read(lb, FIRST, "2022-03-30")["journey"] is None
    assert journey_photos.read(lb, "2022-02-10", "2022-02-10")["journey"] is None

    monkeypatch.undo()
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    kept = {(t.start, t.end, t.until) for t in progress.journeys_kept(lb)}
    monkeypatch.setattr(progress, "_derive", whole)
    lb.append(**_point("2025-12-31"))
    for start, end, back in kept:
        found = journey_photos.read(Logbook(lb.root), start, end)
        assert (found["journey"], found["until"]) == (f"trip:{start}:{end}", back)


def test_a_point_added_beside_a_journey_reads_its_days_again(lb: Logbook) -> None:
    """Kept bounds hold only for days well before the first point added since."""
    kept = {(t.start, t.end): t for t in progress.journeys_kept(lb)}
    assert (FIRST, LAST) in kept
    lb.append(**{**_point("2022-02-10"), "at": "2022-02-10T21:00:00Z"})
    fresh = {(t.start, t.end) for t in progress.journeys_kept(Logbook(lb.root))}
    assert (journey_photos.read(Logbook(lb.root), FIRST, LAST)["journey"] is not None) == (
        (FIRST, LAST) in fresh
    )


def test_a_review_over_the_limit_never_says_it_is_being_built(lb: Logbook) -> None:
    site = serve.Site(lb)
    site.library = library_build.Library(lb)
    said = site.still_reading(PAGE, "", 15).body.decode("utf-8")
    assert "Still reading" in said and "built" not in said and "fewer days" in said
    assert "being built now" in site.still_reading("/places", "", 15).body.decode("utf-8")


def test_a_trip_without_its_pictures_says_so(lb: Logbook) -> None:
    _add(lb, _taken("2023-02-01", "10:00"), _taken("2023-02-01", "11:00"))
    said = _text(serve.Site(Logbook(lb.root)), "/journeys/2023-02-01/2023-02-01/photos")
    assert "The pictures of these days are not in your Logbook yet" in said
    assert "immich-previews --since 2023-02-01 --until 2023-02-01" in said


# -- any trip, any stretch --------------------------------------------------------------------------------


def test_any_two_days_are_a_review(lb: Logbook) -> None:
    site = _site(lb)
    data = journey_photos.read(lb, "2022-01-30", "2022-02-05")
    assert data["journey"] is None and data["counts"]["photos"] == 1
    assert "← the journey" not in _text(site, "/journeys/2022-01-30/2022-02-05/photos")
    asked = site.respond("/journeys/photos/of", "from=2022-01-30&to=2022-02-05")
    assert (asked.status, asked.location) == (302, "/journeys/2022-01-30/2022-02-05/photos")
    assert "Review these days" in _text(site, "/journeys/photos/of")
    assert site.respond("/journeys/photos/of", "from=x&to=//example.org").status == 404
    for bad in ("2022-02-05/2022-01-30", "2022-02-30/2022-03-01", "2012-01-01/2022-01-01"):
        assert site.respond(f"/journeys/{bad}/photos", "").status == 404, bad


def test_the_twin_is_the_reader_s_answer_and_reading_writes_nothing(lb: Logbook) -> None:
    head = lb.meta["head"]
    site = _site(lb)
    _text(site)
    twin = json.loads(site.respond(f"{PAGE}.json", "").body)
    assert twin == journey_photos.read(lb, FIRST, LAST)
    assert twin["journey"] == BERGEN_WINTER and twin["until"] == "2022-04-01"
    assert Logbook(lb.root).meta["head"] == head


def test_a_gated_page_and_an_exported_one_have_no_review(lb: Logbook) -> None:
    for site in (_site(lb, tiers=(1, 2)), _exported(lb)):
        assert "/photos" not in _text(site, JOURNEY)
        assert site.respond(PAGE, "").status == 404 and site.respond(f"{PAGE}.json", "").status == 404
        assert _post(site, journey_photos.POST, act="learn", back=PAGE, text="No.").status == 400


def test_a_form_from_elsewhere_is_refused_and_the_page_is_never_built_ahead(lb: Logbook) -> None:
    site = _site(lb)
    form = {"act": "tell", "back": PAGE, "photo": PHOTO_A, "text": "No."}
    assert site.write(journey_photos.POST, form, walk.LOOPBACK, "https://example.org").status == 403
    for back in ("//example.org", f"{PAGE}?x=1", "/people"):
        assert _post(site, journey_photos.POST, **{**form, "back": back}).status == 400
    assert not [x for x in _kinds(lb, "note") if notes.labelled(x, notes.CAPTION)]
    assert library_build.live(PAGE, "2025-10-01") and not library_build.live(JOURNEY, "2025-10-01")
