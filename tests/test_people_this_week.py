"""This week, on the People door: at most five people to reach, each with one reason, so that catching up
is a short list and never a backlog. A reason is one of three, in this order: a promise the owner made
them in the last 90 days and still owes; their birthday within two weeks; a friendship gone quiet (as
`people drift` reads it: many
days together in one year, no real contact for more than a year). Someone the owner was really in touch
with in the last 30 days is left out, unless a promise to them is still open, so the list moves on as
the owner acts. Each person links to their page and to their friendship book; no number stands beside a
name.

On the four synthetic years of the Library's pages (`library_record.py`), read on 20 December 2025:
Bjørn Lie is owed a promise from March 2024; Elin Moe, Astrid Bakke and Dag Solberg went quiet after
their years of days together. Nobody here exists: addresses at example.org, numbers in 07700 900xxx."""

from __future__ import annotations

import html
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from library_record import library_record

from logbook.contrib import door_people, people_drift, serve
from logbook.core import people
from logbook.core.store import Logbook

NOW = datetime(2025, 12, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def years_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("this-week") / "lb"
    library_record(root)
    return root


@pytest.fixture
def years(years_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(years_root, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _site(lb: Logbook, **kwargs: object) -> serve.Site:
    return serve.Site(lb, now=lambda: NOW, **kwargs)  # type: ignore[arg-type]


def _section(site: serve.Site) -> str:
    response = site.respond("/people")
    assert response.status == 200
    text = response.body.decode("utf-8")
    found = re.search(r'<section class="this-week">.*?</section>', text, re.S)
    assert found is not None, "the People door has This week"
    return found.group(0)


def _picks(section: str) -> list[tuple[str, str]]:
    """(name, reason) of each person, in order."""
    rows = re.findall(r'<li class="pick">(.*?)</li>', section, re.S)
    out = []
    for row in rows:
        name = re.search(r'<p class="who">(.*?)</p>', row, re.S)
        why = re.search(r'<p class="why">(.*?)</p>', row, re.S)
        assert name is not None and why is not None, row
        clean = [html.unescape(re.sub(r"<[^>]*>", "", x.group(1))).strip() for x in (name, why)]
        out.append((clean[0], clean[1]))
    return out


def test_at_most_five_each_once(years: Logbook) -> None:
    picks = _picks(_section(_site(years)))
    assert 1 <= len(picks) <= door_people.THIS_WEEK
    names = [n for n, _w in picks]
    assert len(set(names)) == len(names), "each person once"


def test_a_recent_promise_comes_first_and_an_old_one_is_no_reason(years: Logbook) -> None:
    """Bjørn Lie is owed a promise from 9 March 2024. Five weeks later it leads the list. Twenty-one months
    later it is no reason on its own (a throwaway line from years ago would otherwise lead the list for
    ever; the Promises shelf keeps it): he is named for the silence since."""
    spring = serve.Site(years, now=lambda: datetime(2024, 4, 15, 12, 0, tzinfo=UTC))
    first = _picks(_section(spring))[0]
    assert first[0] == "Bjørn Lie" and first[1].startswith("You said"), first
    later = dict(_picks(_section(_site(years))))
    assert all(not why.startswith("You said") for why in later.values()), later
    assert later.get("Bjørn Lie", "").startswith("Quiet since"), later


def test_the_quiet_friendships_are_the_ones_drift_reads(years: Logbook) -> None:
    picks = _picks(_section(_site(years)))
    drifted = people_drift.drift(years)
    assert drifted is not None
    quiet = {d.person.name for d in drifted.people}
    for name, why in picks:
        if why.startswith("Quiet since"):
            assert name in quiet, name
    assert any(why.startswith("Quiet since") for _n, why in picks)
    assert {"Elin Moe", "Astrid Bakke"} <= {n for n, _w in picks}, "the most days together first"


def test_each_links_to_their_page_and_their_book(years: Logbook) -> None:
    section = _section(_site(years))
    ids = {p.name: p.entity for p in people.directory(years).known.values()}
    for name, _why in _picks(section):
        assert f'href="/people/{ids[name]}"' in section, name
        assert f'href="/people/{ids[name]}/book"' in section, name


def test_someone_in_touch_this_month_is_left_out(years: Logbook) -> None:
    later = serve.Site(years, now=lambda: datetime(2022, 3, 20, 12, 0, tzinfo=UTC))
    assert all(name != "Astrid Bakke" for name, _w in _picks(_section(later))), "seen on 13 March 2022"


def test_no_number_beside_a_name(years: Logbook) -> None:
    import test_no_count_beside_a_name as guard

    names = guard.guard([p.name for p in people.directory(years).known.values()])
    assert guard.beside(_section(_site(years)), names) == []


def test_an_exported_site_links_no_book(years: Logbook) -> None:
    section = _section(_site(years, href=lambda path: path))
    assert "/book" not in section
