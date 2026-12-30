"""The Stories page: `/life/stories`, what people told, as they told it (RFC 0028), and the same story on
the page of each person in it.

A photo says where somebody stood; only a story says what it meant. The record keeps one as a `story/v1`
line (`logbook add story`): the words, who told it, who heard it, and the time it is about, as precisely as
the teller said it. This page reads those lines back, the earliest time first, the ones that name no day
last. Each is the words, large, under the time they are about, and one sentence: "Ola told you this".

**Who is in a story** is what the line says and nothing more: who told it, who heard it, who it is about
when whoever saved it said so (`about_people`), and anyone the words call by a whole
name the record gives to one person. A first name in the words puts nobody in a story, since it could be
anyone's, and two people of one name are neither. A story is not a day together (RFC 0028): it is
beside a person's days, never counted among them, and does not make somebody heard. So someone known from
stories alone is named here and has no page to link.

The words are never quoted as the teller's: the line does not say whether they are the teller's own or were
written down by whoever listened. Nothing is written, no server is asked, a story above the page's tiers is
not read, and the page is the owner's: an exported site has none, on this page or on a person's."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from html import escape
from typing import TYPE_CHECKING
from urllib.parse import quote

from ..core import day_start, people, present, reading, story
from . import day_rhythm, door_life, door_people, doors, person_page

if TYPE_CHECKING:
    from .serve import Site

PATH, LINK = door_life.STORIES_PATH, door_life.STORIES_LINK
OPENING = 600  # characters of a story shown before the rest is folded, cut between paragraphs
SOMEONE = "Someone"  # a teller the record has an address for and no name
NO_TIME = "No time said"
SURE = {  # what the teller said of their own memory (`story.CONFIDENCES`), after the sentence
    "sure": ", and was sure of it",
    "fuzzy": ", and called the memory hazy",
    "disputed": ", and said others tell it differently",
}
OWNER_SURE = {
    "sure": ", and were sure of it",
    "fuzzy": ", and called the memory hazy",
    "disputed": ", and said others tell it differently",
}


@dataclass(frozen=True)
class Person:
    """Somebody in a story: the owner, a person the record names (`entity`), or a name alone."""

    name: str
    entity: str | None = None
    owner: bool = False
    page: bool = False  # the server answers a page of theirs


@dataclass(frozen=True)
class Told:
    """One story as the pages show it."""

    line: str
    title: str | None
    text: str
    when: str
    order: tuple[bool, str, str]
    teller: Person
    listener: Person
    about: tuple[Person, ...]  # who it was said to be about, when it was saved
    named: tuple[Person, ...]  # called by a whole name in the words
    confidence: str | None
    day: str  # the local day it was told

    @property
    def anchor(self) -> str:
        return f"story-{self.line}"

    def holds(self, entity: str) -> bool:
        return any(p.entity == entity for p in (self.teller, self.listener, *self.about, *self.named))


# -- reading ---------------------------------------------------------------------------------------------


def read(site: Site) -> list[Told]:
    """The standing stories the page's gate reads, the earliest time they are about first; read once for
    the record as it stands."""
    tiers = None if site.tiers is None else tuple(sorted({int(t) for t in site.tiers}))
    return site.shared(("stories", tiers), lambda: _read(site, tiers))


def _read(site: Site, tiers: tuple[int, ...] | None) -> list[Told]:
    with site.lb.index() as idx:
        # the retold and the retracted go before the gate, so a story replaced by a private one is gone too
        retracted = dict.fromkeys(idx.retracted())
        lines = reading.crossing(story.standing(idx.by_kind(story.KIND), retracted), tiers)
    if not lines:
        return []
    everyone = door_people.everyone(site)
    if everyone is None:  # no day this gate reads: no story either
        return []
    report = everyone.report
    names = _whole_names(report, tiers)
    days = day_start.of(site.lb.meta)
    out = []
    for line in lines:
        payload = line.get("payload") or {}
        text, title = str(payload.get("text") or ""), payload.get("title")
        title = " ".join(title.split()) if isinstance(title, str) and title.strip() else None
        teller = _person(payload.get("teller"), report, tiers)
        listener = _person(payload.get("listener"), report, tiers)
        said = payload.get("about_people")
        about_people = [_person(p, report, tiers) for p in said] if isinstance(said, list) else []
        there = {p.entity for p in (teller, listener, *about_people)}
        words = " ".join(f"{title or ''} {text}".split())
        named = [p for name, p in names.items() if p.entity not in there and _called(name, words)]
        about = payload.get("refers_to")
        start = about.get("from") if isinstance(about, Mapping) else None
        out.append(
            Told(
                line=str(line["id"]),
                title=title,
                text=text,
                when=when_words(about),
                order=(not isinstance(start, str), str(start or ""), str(line["at"])),
                teller=teller,
                listener=listener,
                about=tuple(dict.fromkeys(about_people)),
                named=tuple(sorted(named, key=lambda p: p.name.casefold())),
                confidence=payload.get("confidence"),
                day=days.day_of(str(line["at"])),
            )
        )
    return sorted(out, key=lambda t: (t.order, t.line))


def _known(p: people.Person, tiers: Sequence[int] | None) -> Person:
    return Person(p.name, p.entity, page=p.heard and day_rhythm.reads_up_to(p.tier, tiers))


def _person(person: object, report: people.Report, tiers: Sequence[int] | None) -> Person:
    """A teller or a listener: the owner, the person the record resolves the ref to when the gate reads
    them, else the name written on the line, else `Someone`: an address is not a name."""
    ref = person.get("ref") if isinstance(person, Mapping) else None
    kind, value = (ref.get("kind"), ref.get("value")) if isinstance(ref, Mapping) else (None, None)
    if isinstance(kind, str) and isinstance(value, str):
        entity, _label = present.resolve_ref((kind, value), report.identities)
        if entity in report.owner.entities or (kind, value) in report.owner.refs:
            return Person("you", owner=True)
        known = report.known.get(entity) if entity is not None else None
        if known is not None and day_rhythm.reads_up_to(known.tier, tiers):
            return _known(known, tiers)
    written = person.get("name") if isinstance(person, Mapping) else None
    return Person(written if isinstance(written, str) and written.strip() else SOMEONE)


def _whole_names(report: people.Report, tiers: Sequence[int] | None) -> dict[str, Person]:
    """Every whole name (two words or more) the record gives to one person and the gate reads."""
    found: dict[str, list[people.Person]] = defaultdict(list)
    for p in report.known.values():
        name = " ".join(p.name.split())
        if " " in name:
            found[name].append(p)
    return {
        name: _known(ps[0], tiers)
        for name, ps in found.items()
        if len(ps) == 1 and day_rhythm.reads_up_to(ps[0].tier, tiers)
    }


def _called(name: str, words: str) -> bool:
    """Whether `words` hold `name` whole: `Kari Nordmann`, never `Kari Nordmannsen`."""
    return name in words and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", words) is not None


# -- words -----------------------------------------------------------------------------------------------


def when_words(about: object) -> str:
    """The time a story is about, never sharper than it was told: `1961`, `May 1961`, `4 May 1961`,
    `The 1950s`, `Before the war`."""
    if not isinstance(about, Mapping) or not isinstance(text := about.get("text"), str) or not text.strip():
        return NO_TIME
    precision, start = about.get("precision"), about.get("from")
    if precision in ("month", "day") and isinstance(start, str):
        try:
            d = date.fromisoformat(start)
        except ValueError:
            return text
        month = f"{door_life.MONTHS[d.month - 1]} {d.year}"
        return month if precision == "month" else f"{d.day} {month}"
    if precision == "decade":
        return f"The {text}"
    return text[:1].upper() + text[1:]


def _name(site: Site, p: Person, first: bool = False) -> str:
    if p.owner:
        return "You" if first else "you"
    if not first and p.entity is None and p.name == SOMEONE:
        return "someone"
    if not p.page or p.entity is None:
        return escape(p.name)
    return door_life._a(site, escape(p.name), f"/people/{quote(p.entity, safe='')}")


def told_words(site: Site, t: Told) -> str:
    """Who told whom, in one sentence, the names linked: `Ola Nordmann told you this.`"""
    sure = (OWNER_SURE if t.teller.owner else SURE).get(str(t.confidence), "")
    alone = t.teller == t.listener and (t.teller.owner or t.teller.entity is not None)
    if alone:
        said = "You told this yourself" if t.teller.owner else f"{_name(site, t.teller, True)} told this"
    else:
        said = f"{_name(site, t.teller, True)} told {_name(site, t.listener)} this"
    return f"{said}{sure}."


def _named_words(site: Site, t: Told) -> str:
    """Who else is in it: `It is about Ola Nordmann.`, `Kari Nordmann is in it.`"""
    out = f" It is about {_list(site, t.about)}." if t.about else ""
    if t.named:
        out += f" {_list(site, t.named)} {'is' if len(t.named) == 1 else 'are'} in it."
    return out


def _list(site: Site, found: Sequence[Person]) -> str:
    names = [_name(site, p) for p in found]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


# -- the page --------------------------------------------------------------------------------------------


def page(site: Site) -> str:
    found = read(site)
    today = person_page.today_of(site.lb, site.now())
    out = [
        '<div class="door-life stories">\n',
        f"<p>{door_life._a(site, '← Life', '/life')}</p>\n<h1>{escape(LINK)}</h1>\n",
    ]
    if not found:
        out.append(
            '<p class="empty">No story yet. Ask someone for one, write it down as they tell it, and keep it:'
            " <code>logbook add story FILE --teller NAME --listener NAME --refers-to 1961</code></p>\n"
        )
    out += [_story(site, t, today, first=n == 0) for n, t in enumerate(found)]
    out.append("</div>\n")
    return doors.page(site, doors.LIFE, LINK, "".join(out), style_=door_life.STYLE + STYLE)


def _story(site: Site, t: Told, today: str, first: bool) -> str:
    opening, rest = _parts(t.text)
    line = door_life._a(site, f"Told on {escape(door_life.words(t.day, today))}", f"/line/{quote(t.line)}")
    cls = ' class="first"' if first else ""
    out = [f'<article id="{escape(t.anchor)}"{cls}>\n<p class="when">{escape(t.when)}</p>\n<div>\n']
    if t.title:
        out.append(f"<h2>{escape(t.title)}</h2>\n")
    out += [f'<p class="words">{escape(p)}</p>\n' for p in opening]
    if rest:
        out.append("<details><summary>The rest of the story</summary>\n")
        out += [f'<p class="words">{escape(p)}</p>\n' for p in rest]
        out.append("</details>\n")
    out.append(f'<p class="who">{told_words(site, t)}{_named_words(site, t)}</p>\n')
    out.append(f'<p class="prov">{line}</p>\n</div>\n</article>\n')
    return "".join(out)


def _parts(text: str) -> tuple[list[str], list[str]]:
    """The paragraphs shown and the ones folded: whole paragraphs up to `OPENING` characters, one at
    least."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    size, shown = 0, 0
    for p in paragraphs:
        size += len(p)
        if shown and size > OPENING:
            break
        shown += 1
    return paragraphs[:shown], paragraphs[shown:]


def section(site: Site, entity: str) -> str:
    """The stories a person is in, on their own page: the time, the title or the first words, and who
    told whom; nothing for a person in no story, and nothing on an exported site."""
    if site.static:
        return ""
    found = [t for t in read(site) if t.holds(entity)]
    if not found:
        return ""
    out = ['<section class="part told"><h2>Stories</h2>\n<ul>\n']
    for t in found:
        link = door_people._link(site, escape(t.title or story.first_line(t.text)), f"{PATH}#{t.anchor}")
        out.append(
            f'<li><span class="date">{escape(t.when)}</span><p class="moment">{link}</p>'
            f"<p>{told_words(site, t)}{_named_words(site, t)}</p></li>\n"
        )
    out.append("</ul>\n</section>\n")
    return "".join(out)


STYLE = """
.stories article{display:grid;grid-template-columns:13rem minmax(0,40rem);gap:8px 32px;padding:36px 0;
border-top:1px solid var(--line, #E3DED3);scroll-margin-top:16px}
.stories article.first{border-top:0;padding-top:0}
.stories .when{font:30px/1.15 var(--serif, Georgia, serif);color:var(--signal-deep, #A93413);margin:0}
.stories h2{font-size:30px;line-height:1.15;margin:0 0 12px}
.stories .words{font:23px/1.4 var(--serif, Georgia, serif);margin:0 0 14px}
.stories .who{margin:18px 0 0;font-size:16px}
.stories .prov a{display:inline-flex;align-items:center;min-height:44px;color:var(--pencil, #62666D)}
.stories summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:500}
@media(max-width:600px){.stories h1{font-size:46px}.stories article{grid-template-columns:minmax(0,1fr)}
.stories .when{font-size:26px}.stories h2{font-size:27px}.stories .words{font-size:21px}}
"""

PERSON_STYLE = """
.door-people .told{margin:0 0 32px}
.door-people .told ul{list-style:none;padding:0;margin:12px 0 0}
.door-people .told li{padding:12px 0;border-top:1px solid var(--dp-line)}
.door-people .told li p{margin:0}
"""
