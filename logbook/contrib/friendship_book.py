"""The friendship book: `/people/ID/book`, one person's years with the owner, a chapter a year, the latest
first. It grows as the record does: a new year is a new chapter, and the chapters before it stay.

Each chapter holds, through the page's gate:

- **the moments** of the person's thread (`door_people.thread`, the People door's own reading) that
  begin in the year: the days together (a stay away as one span, with where), and the mail, messages,
  calls and recordings between them, each opening its Day;
- **the photos** of the days together: the photo lines on the days of those spans, each a thumbnail
  from `/photo/ID` linked to its line;
- **the promises** open between them that were said in the year, both ways (a rule's reading: pencil);
- **the gifts** given and received in the year (`gifts.gifts`, the owner's own act: ink).

Above the chapters, what a model drafted about the person (`door_people.drafted`) is pencil, apart
from the ink. No number stands beside the person's name. The book is the owner's and private: an
exported site has no book, and the person's page links to it only where the server answers (a static
site raises `Gone`, a 404). Read-only: nothing is written; sending a chapter is the owner's act, by hand."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape
from typing import TYPE_CHECKING
from urllib.parse import quote

from ..core import gifts, people, places
from ..core.store import retractions
from . import door_people, doors

if TYPE_CHECKING:
    from .serve import Site

RECENT = 100_000  # the whole thread: every moment the reading holds
PHOTOS_MOST = 12  # thumbnails a chapter shows
LEDE = (
    "Your years together, a chapter a year, the latest first. It grows as the record does: next year is a"
    " new chapter, and these stay. It is yours alone: never exported, nothing in it is sent."
)
STYLE = """
.door-people.book section.chapter{border-top:1px solid var(--line, #E3DED3);padding:24px 0}
.door-people.book section.chapter>h2{margin:0 0 12px}
.door-people.book ul.photos{list-style:none;display:flex;flex-wrap:wrap;gap:8px;padding:0;margin:12px 0}
.door-people.book ul.photos a{display:block;min-width:44px;min-height:44px}
.door-people.book ul.photos img{display:block;width:96px;max-width:100%;height:96px;object-fit:cover;
border-radius:8px}
.door-people.book ul.plain{list-style:none;padding:0;margin:8px 0}
.door-people.book .lede{color:var(--pencil, #62666D);max-width:40rem}
"""


@dataclass
class Chapter:
    """One year of the book: its moments, photo lines, promises (words, yours) and gifts."""

    year: str
    moments: list[door_people.Moment] = field(default_factory=list)
    photos: list[str] = field(default_factory=list)
    promises: list[tuple[str, bool]] = field(default_factory=list)
    gifts: list[gifts.Gift] = field(default_factory=list)


@dataclass
class Book:
    person: people.Person
    chapters: list[Chapter]
    drafted: door_people.Drafted | None


def read(site: Site, entity: str) -> Book:
    """The book of the person `entity` names, through the page's gate. `door_people.Gone` for nobody,
    and on an exported site, where the book never goes."""
    if site.static:
        raise door_people.Gone("the friendship book is private: an exported site has none")
    found = door_people.circle(site, None)
    if found is None:
        raise door_people.Gone(f"no person {entity!r}: the record has no days")
    near = door_people.near_of(site, found, entity)
    p = near.person
    t = door_people.thread(site, found, near, RECENT)
    by_year: dict[str, Chapter] = {}

    def chapter(day: str) -> Chapter:
        return by_year.setdefault(day[:4], Chapter(day[:4]))

    for m in t.past:
        chapter(m.first).moments.append(m)
    together = [s for s in p.shared.values() if door_people._shared_allowed(s, site.tiers)]
    homes = {pl.name for pl in places.home_places(door_people._places(site))}
    spans = door_people._stays(sorted(together, key=lambda s: s.day), homes)
    for photo, day in _photos(site, (d for first, last, _w, _n in spans for d in _days(first, last))):
        found_chapter = chapter(day)
        if len(found_chapter.photos) < PHOTOS_MOST:
            found_chapter.photos.append(photo)
    for proposal, mine in t.owed:
        said = door_people._quote(proposal.match.quote)
        if all(said.casefold() != words.casefold() for words, _m in chapter(proposal.day).promises):
            chapter(proposal.day).promises.append((said, mine))
    for g in gifts.gifts(site.lb, p, tiers=site.tiers):
        chapter(g.day).gifts.append(g)
    names = [n.person.name for n in found.near] + [p.name, *p.name.split()]
    drafted = door_people.drafted(site, p, names)
    return Book(p, sorted(by_year.values(), key=lambda c: c.year, reverse=True), drafted)


def _days(first: str, last: str) -> list[str]:
    a, z = date.fromisoformat(first), date.fromisoformat(last)
    return [(a + timedelta(days=n)).isoformat() for n in range((z - a).days + 1)]


def _photos(site: Site, days: Iterable[str]) -> list[tuple[str, str]]:
    """(line, day) of the standing photo lines on `days`, through the gate, oldest first: the index's
    columns, nothing read from the files."""
    wanted = sorted(set(days))
    out: list[tuple[str, str]] = []
    with site.lb.index() as idx:
        retracted = set(retractions(idx.retractions()))
        for i in range(0, len(wanted), 500):
            part = wanted[i : i + 500]
            where = f"kind = 'photo' AND day_local IN ({','.join('?' * len(part))})"
            params: list[object] = list(part)
            if site.tiers is not None:
                where += f" AND tier IN ({','.join('?' * len(site.tiers)) or 'NULL'})"
                params += [int(t) for t in site.tiers]
            rows = idx.db.execute(f"SELECT id, day_local FROM lines WHERE {where} ORDER BY at, seq", params)
            out += [(str(i_), str(d)) for i_, d in rows if str(i_) not in retracted]
    return out


# -- the page ------------------------------------------------------------------------------------------


def page(site: Site, entity: str) -> str:
    book = read(site, entity)
    p = book.person
    path = door_people.person_path(p.entity)
    out = [
        '<div class="door-people one book">\n',
        f"<p>{door_people._link(site, '← ' + escape(p.name), path, 'back mono')}</p>\n",
        f'<h1 id="book-name">With {escape(p.name)}</h1>\n',
        f'<p class="lede">{escape(LEDE)}</p>\n',
    ]
    if book.drafted is not None:
        out.append(door_people._drafted_html(site, book.drafted))
    if not book.chapters:
        out.append(f'<p class="empty">{escape(door_people.NOTHING_YET)}</p>\n')
    for c in book.chapters:
        out.append(_chapter(site, c))
    out.append("</div>\n")
    return doors.page(site, doors.PEOPLE, f"With {p.name}", "".join(out), style_=door_people.STYLE + STYLE)


def _chapter(site: Site, c: Chapter) -> str:
    out = [f'<section class="chapter" id="y{c.year}">\n<h2>{c.year}</h2>\n']
    if c.moments:
        out.append('<ol class="moments">\n' + door_people._moments(site, c.moments) + "</ol>\n")
    if c.photos:
        out.append('<ul class="photos">\n')
        for line in c.photos:
            img = (
                f'<img src="/photo/{quote(line, safe="")}" alt="A photo from a day together" loading="lazy">'
            )
            out.append(f"<li>{door_people._link(site, img, f'/line/{quote(line, safe="")}')}</li>\n")
        out.append("</ul>\n")
    if c.promises:
        out.append('<p class="label">Said between you, still open</p>\n<ul class="plain">\n')
        for words, mine in c.promises:
            who = "You said" if mine else "They said"
            out.append(
                f'<li><span class="pencil" title="a rule\'s reading">{who}: {escape(words)}</span></li>\n'
            )
        out.append("</ul>\n")
    if c.gifts:
        out.append('<p class="label">Gifts</p>\n<ul class="plain">\n')
        for g in c.gifts:
            said = "Given" if g.direction == gifts.GIVEN else "Received"
            out.append(f'<li class="ink">{said}: {escape(g.what)}</li>\n')
        out.append("</ul>\n")
    return "".join(out) + "</section>\n"
