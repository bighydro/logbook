"""The friendship book (`/people/ID/book`): one person's years with the owner, a chapter a year, the
latest first. Each chapter holds the moments of the person's thread that fall in it (days together,
the mail, messages and calls between them), the photos of the days together, the promises opened in it
both ways, and the gifts given and received. It grows as the record does: a new year is a new chapter
and the old ones stay. A model's draft about the person is pencil. The book is private: a static
export has no book and no link to one.

On the four synthetic years of the Library's pages (`library_record.py`): Astrid Bakke spent the
Bergen winter of 2022 with the owner (24 days together, two photos of the harbour, the promise of a
harbour map) and wrote again in November 2025; a gift given to her in 2025 is written here. Nobody
here exists: the Oslo persona and her circle, addresses at example.org, numbers in 07700 900xxx."""

from __future__ import annotations

import html
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from library_record import PHOTO_A, PHOTO_B, PROMISE, library_record

from logbook.contrib import serve
from logbook.core import gifts, people
from logbook.core.store import Logbook

OCTOBER = datetime(2025, 12, 20, 12, 0, tzinfo=UTC)  # the four years' last month
ASTRID = "Astrid Bakke"
GIFT = "A framed print of the harbour"


@pytest.fixture(scope="module")
def years_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("friendship-book") / "lb"
    library_record(root)
    return root


@pytest.fixture
def years(years_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(years_root, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    lb = Logbook(root)
    gifts.give(lb, "2025-12-01", ASTRID, GIFT, now=OCTOBER)
    return Logbook(root)


def _id(lb: Logbook, name: str) -> str:
    return next(p.entity for p in people.directory(lb).known.values() if p.name == name)


def _site(lb: Logbook, **kwargs: object) -> serve.Site:
    return serve.Site(lb, now=lambda: OCTOBER, **kwargs)  # type: ignore[arg-type]


def _book(site: serve.Site, entity: str) -> str:
    response = site.respond(f"/people/{entity}/book")
    assert response.status == 200, (response.status, response.body[:400])
    return response.body.decode("utf-8")


def _chapters(text: str) -> dict[str, str]:
    found = re.findall(r'<section class="chapter" id="y(\d{4})">(.*?)</section>', text, re.S)
    return dict(found)


def test_a_chapter_a_year_the_latest_first(years: Logbook) -> None:
    astrid = _id(years, ASTRID)
    text = _book(_site(years), astrid)
    assert f"With {ASTRID}" in text
    chapters = _chapters(text)
    assert list(chapters) == ["2025", "2022"], "the years the record holds with her, the latest first"
    assert "Bergen" in chapters["2022"], "the winter in Bergen"
    assert 'href="/day/2022-01-03"' in chapters["2022"], "a moment opens its day"
    assert "Bergen" not in chapters["2025"]


def test_the_photos_of_the_days_together(years: Logbook) -> None:
    chapters = _chapters(_book(_site(years), _id(years, ASTRID)))
    for photo in (PHOTO_A, PHOTO_B):
        assert f'src="/photo/{photo}"' in chapters["2022"], photo
        assert f"/photo/{photo}" not in chapters["2025"]


def test_promises_and_gifts_in_the_year_they_belong_to(years: Logbook) -> None:
    """Bjørn Lie's two promises of March 2024 are in his 2024 chapter; the harbour map the owner promised
    in 2022 names Astrid only in its words, a line the record binds to nobody, so her book claims
    nothing of it. The gift given to Astrid in December 2025 is in her 2025 chapter, in ink."""
    bjorn = _chapters(_book(_site(years), _id(years, "Bjørn Lie")))
    words = {y: html.unescape(re.sub(r"<[^>]*>", " ", c)) for y, c in bjorn.items()}
    assert "the photos by Friday" in words["2024"] and "the charts next time" in words["2024"]
    assert all("charts" not in w for y, w in words.items() if y != "2024")
    astrid = _chapters(_book(_site(years), _id(years, ASTRID)))
    said = {y: html.unescape(re.sub(r"<[^>]*>", " ", c)) for y, c in astrid.items()}
    assert GIFT in said["2025"] and "Given" in said["2025"]
    assert all(GIFT not in w for y, w in said.items() if y != "2025")
    assert all(PROMISE not in w for w in said.values()), "a promise the record binds to nobody is nobody's"
    assert f'<li class="ink">Given: {GIFT}</li>' in astrid["2025"]


def test_the_person_s_page_opens_the_book(years: Logbook) -> None:
    astrid = _id(years, ASTRID)
    page = _site(years).respond(f"/people/{astrid}").body.decode("utf-8")
    assert f'href="/people/{astrid}/book"' in page


def test_nobody_has_no_book(years: Logbook) -> None:
    assert _site(years).respond("/people/019cadd3-6bc0-7dcd-9133-00000000dead/book").status == 404


def test_the_book_is_private_a_static_site_has_none(years: Logbook) -> None:
    astrid = _id(years, ASTRID)
    static = _site(years, href=lambda path: path)  # an exported site: every link its own file
    assert static.respond(f"/people/{astrid}/book").status == 404
    page = static.respond(f"/people/{astrid}").body.decode("utf-8")
    assert "/book" not in page


def test_no_number_beside_a_name(years: Logbook) -> None:
    import test_no_count_beside_a_name as guard

    names = guard.guard([p.name for p in people.directory(years).known.values()])
    text = _book(_site(years), _id(years, ASTRID))
    assert guard.beside(text, names) == []


def test_at_tier_one_the_book_names_nothing_of_tier_two(years: Logbook) -> None:
    astrid = _id(years, ASTRID)
    response = _site(years, tiers=(1,)).respond(f"/people/{astrid}/book")
    if response.status == 200:
        text = response.body.decode("utf-8")
        assert GIFT not in text and "harbour map" not in text
    else:
        assert response.status == 404
