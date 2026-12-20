"""Chapters the record suggests (`/life/chapters`), a page of the Life door: the record cut into chapters
by where the owner lived, the long trips and the gaps in the track (the reading of `logbook lab
chapters`), each one the owner has not named shown in pencil with the one command that names it. A
found chapter that a chapter of the owner's already covers is listed as named, in ink, with no command.
Nothing is written: accepting is the owner's command.

On the persona's whole life (`logbook demo --years 40`: Ines Nordmann of Oslo, who does not exist; the
family home, the Copenhagen flat, a spring in Barcelona, a month in Lisbon, home again in Oslo)."""

from __future__ import annotations

import html
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from logbook.contrib import chapter_cuts, life_chapters, serve
from logbook.core import chapter, goals, people, reading
from logbook.core.store import Logbook
from logbook.labs import demo_life

NOW = datetime(2026, 6, 30, 18, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def life_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("life-chapters") / "Life"
    demo_life.generate(root, 40)
    return root


@pytest.fixture
def lb(life_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "Life"
    shutil.copytree(life_root, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _site(lb: Logbook, **kwargs: object) -> serve.Site:
    return serve.Site(lb, now=lambda: NOW, **kwargs)  # type: ignore[arg-type]


def _page(site: serve.Site) -> str:
    response = site.respond(life_chapters.PATH)
    assert response.status == 200, (response.status, response.body[:300])
    return response.body.decode("utf-8")


def _rows(text: str, cls: str) -> list[str]:
    return re.findall(rf'<li class="found {cls}">(.*?)</li>', text, re.S)


def _found(lb: Logbook) -> list[dict[str, object]]:
    whole = reading.record_days(lb, "location")
    assert whole is not None
    return chapter_cuts.chapters(reading.read(lb, *whole))["chapters"]


def test_every_chapter_the_record_finds_is_proposed_in_pencil_with_its_command(lb: Logbook) -> None:
    found = [c for c in _found(lb) if c["kind"] != "gap"]
    text = _page(_site(lb))
    proposed = _rows(text, "proposed")
    assert len(proposed) == len(found) >= 5
    flat = next(c for c in found if c["home"] == "the Copenhagen flat")
    row = next(r for r in proposed if str(flat["start"]) in r)
    assert 'class="pencil"' in row, "a rule found it: pencil"
    command = f'logbook chapter open "the Copenhagen flat" --from {flat["start"]} --to {flat["end"]}'
    assert html.escape(command) in row
    last = max(found, key=lambda c: str(c["start"]))
    current = next(r for r in proposed if f"--from {last['start']}" in r)
    assert "--to" not in current, "the chapter the record is still in has no last day"


def test_a_long_trip_is_a_chapter_named_by_where_it_went(lb: Logbook) -> None:
    proposed = _rows(_page(_site(lb)), "proposed")
    assert any('logbook chapter open "Barcelona"' in html.unescape(r) for r in proposed)
    trip = next(r for r in proposed if "Barcelona" in r)
    assert "Away: Barcelona" in re.sub(r"<[^>]*>", "", trip) and "41.39" not in trip, "words, not coordinates"


def test_a_chapter_the_owner_named_is_ink_and_asks_nothing(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    flat = next(c for c in _found(lb) if c["home"] == "the Copenhagen flat")
    monkeypatch.setattr(goals, "now", lambda: NOW)
    chapter.open_chapter(lb, "First years in Copenhagen", start=str(flat["start"]), to=str(flat["end"]))
    text = _page(_site(Logbook(lb.root)))
    named = _rows(text, "named")
    assert len(named) == 1 and "First years in Copenhagen" in named[0]
    assert 'class="ink"' in named[0] and "logbook chapter open" not in named[0]
    assert all(f"--from {flat['start']} " not in r for r in _rows(text, "proposed"))


def test_no_number_beside_a_name_and_no_names_at_tier_one(lb: Logbook) -> None:
    import test_no_count_beside_a_name as guard

    names = [p.name for p in people.directory(lb).known.values()]
    text = _page(_site(lb))
    assert any(n in text for n in names), "the people of a chapter are named"
    assert guard.beside(text, guard.guard(names)) == []
    low = _page(_site(lb, tiers=(1,)))
    assert all(n not in low for n in names)


def test_the_life_door_links_to_it_and_an_exported_site_has_none(lb: Logbook) -> None:
    site = _site(lb)
    door = site.respond("/life").body.decode("utf-8")
    assert f'href="{life_chapters.PATH}"' in door
    static = _site(lb, href=lambda path: path)
    assert static.respond(life_chapters.PATH).status == 404
    assert life_chapters.PATH not in static.respond("/life").body.decode("utf-8")


def test_the_page_is_read_once_per_head(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    site = _site(lb)
    first = _page(site)
    calls = []
    real = chapter_cuts.chapters
    monkeypatch.setattr(chapter_cuts, "chapters", lambda *a, **k: calls.append(1) or real(*a, **k))
    assert _page(site) == first and calls == []


def test_no_script_no_form_but_ask(lb: Logbook) -> None:
    text = _page(_site(lb)).lower()
    assert "<script" not in text
    assert len(re.findall(r"<form\b", text)) == 1
