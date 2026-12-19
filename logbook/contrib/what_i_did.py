"""What I did: a section of the Life door (`/life`, RFC 0047 §4.2), the owner's life as a CV, by chapter.

One block per chapter the owner named (`chapter/v1`, RFC 0036, ink), the latest first, each holding:

- **Work**: the organisations whose lines fall in the chapter (RFC 0037: an `entity/v1` line of type
  `org`, placed in time by the lines it cites as `evidence` and by the days its `status/v1` lines take
  effect), each with the owner's own word on it, the standing status at the chapter's end, in words
  ("invested, holding"). An org's status is tier 3 (RFC 0037 §8): a gate without tier 3 says so and
  asks nothing.
- **Projects**: the named ideas (RFC 0037) whose band, spark to last touch, crosses the chapter, with
  their stage.
- **Lived**: the places with the most nights in the chapter (the World's kept reading, the one the
  Places door reads), the most first.
- **Journeys**: the trips that began in it (the Journeys door's reading of each year, `Site.shared`),
  by the owner's name for each when there is one.
- **People**: how many people first appeared in it, a count and never a name (RFC 0047 §3 rule 4; the
  people of the whole record, the reading the Places door keeps).
- **Questions for you**: what the record lacks, asked, never invented. A chapter with no organisation
  asks "Where did you work in 2014?"; an organisation the owner gave no word on asks for the role.

Every row links to the record lines behind it (`/line/ID`). A model's draft of a chapter (`draft/v1`
unit `chapter`, when the `dream` entry allows it) is pencil, apart from the ink, with its evidence.
RFC 0037 has no field for a role: the owner's role at an org is its status, in words, and nothing else
is read as one. Read-only: nothing is written."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from ..core import day_start, drafts, reading, trips
from ..core.index import Index
from ..core.store import retractions
from . import door_places, entities, journeys

if TYPE_CHECKING:
    from .door_life import Record
    from .serve import Site

TITLE = "What I did"
LEDE = (
    "Your life as a CV, by chapter. Ink is yours, pencil a model's draft, a question what the record lacks."
)
ORG, IDEA = "org", "idea"
LIVED_MOST = 3  # places lived shown per chapter
LINKS_MOST = 6  # lines linked per row; the rest are counted
MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip
ROLE_WORDS = {
    "hold": "invested, holding",
    "add": "invested, adding to it",
    "sell": "invested, selling",
    "exited": "invested, exited",
    "let-go": "let go",
    "passed": "looked, and passed",
}
STAGE_WORDS = {
    "spark": "a spark",
    "exploring": "exploring",
    "build": "building",
    "built": "built",
    "killed": "stopped",
}
GROUPS = (
    ("org", "Work"),
    ("project", "Projects"),
    ("lived", "Lived"),
    ("journey", "Journeys"),
    ("newcomers", "People"),
)
STYLE = """
.door-life section.cv{margin:0 0 44px}
.door-life section.cv>h2{margin:0 0 8px}
.door-life article.cv-chapter{border-top:1px solid var(--line, #E3DED3);padding:24px 0 8px}
.door-life article.cv-chapter h3{margin:0}
.door-life article.cv-chapter .label{margin:16px 0 0}
.door-life .cv ul{list-style:none;padding:0;margin:0}
.door-life .cv li{padding:2px 0}
.door-life .cv li.question{color:var(--pencil, #62666D);font-style:italic}
.door-life .cv .count,.door-life .cv .ids{font-size:13px;color:var(--pencil, #62666D)}
.door-life .cv a{display:inline-flex;align-items:center;min-height:44px;min-width:44px}
"""


@dataclass(frozen=True)
class Row:
    """One line of the CV: its kind (`org`, `project`, `lived`, `journey`, `newcomers`, `question`), its
    words as HTML (already escaped) and the record lines behind it."""

    cls: str
    html: str
    lines: tuple[str, ...] = ()


@dataclass
class Chapter:
    """One chapter as the CV shows it: its line, its name, its first and last day (today at most), whether
    it is still open, a model's draft of it, and its rows."""

    line: str
    name: str
    first: str
    last: str
    open: bool
    draft: tuple[str, str, tuple[str, ...]] | None = None
    rows: list[Row] = field(default_factory=list)


@dataclass
class _Org:
    id: str
    label: str
    lines: list[str] = field(default_factory=list)  # its entity lines
    seen: list[tuple[str, str]] = field(default_factory=list)  # (day, line) of the evidence it cites


# -- words ---------------------------------------------------------------------------------------------------


def day_words(day: str) -> str:
    """`3 May 2026`: a CV is read years later, so the year is always said."""
    d = date.fromisoformat(day)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def span_words(c: Chapter) -> str:
    if c.open:
        return f"from {day_words(c.first)} to today"
    return f"from {day_words(c.first)} to {day_words(c.last)}"


def years_words(first: str, last: str) -> str:
    """`in 2014`, or `from 2019 to 2026`."""
    return f"in {first[:4]}" if first[:4] == last[:4] else f"from {first[:4]} to {last[:4]}"


def _plural(n: int, noun: str, many: str | None = None) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {many or noun + 's'}"


def _reads(tiers: Sequence[int] | None, tier: int) -> bool:
    return tiers is None or tier in {int(t) for t in tiers}


# -- the reading ---------------------------------------------------------------------------------------------


def read(site: Site, rec: Record) -> list[Chapter] | None:
    """The CV of the record through the page's gate; None when the gate does not read the owner's words
    (tier 2), which the chapters are. Writes nothing."""
    from . import door_life

    if not rec.words or rec.shelf is None:
        return None
    today = rec.today
    dated = sorted((c for c in rec.shelf.chapters if c.start and c.start <= today), key=lambda c: c.start)
    found: list[Chapter] = []
    for i, named in enumerate(dated):
        later = [d.start for d in dated[i + 1 :] if d.start > named.start]
        if named.to:
            last, still = min(named.to, today), named.to >= today
        elif later:
            last, still = (date.fromisoformat(later[0]) - timedelta(days=1)).isoformat(), False
        else:
            last, still = today, True
        found.append(Chapter(named.line, named.name, named.start, max(named.start, last), still))
    if not found:
        return []
    days = day_start.of(site.lb.meta)
    with site.lb.index() as idx:
        marks = idx.retractions()
        retracted = retractions(marks)
        orgs = _orgs(site, idx, marks, days)
        statuses = _statuses(site, idx, marks) if _reads(site.tiers, entities.status_tier(ORG)) else None
        for c in found:
            if site.with_drafts:
                c.draft = door_life._chapter_draft(site, idx, retracted, c.line)
            c.rows += _work(c, orgs, statuses, days, site.tiers)
        lived = _lived(site, idx, found)
        firsts = _newcomers(site, idx, found)
    for c in found:
        c.rows += _projects(c, rec)
        c.rows += lived.get(c.line, [])
        c.rows += _journeys(site, rec, c)
        c.rows += firsts.get(c.line, [])
        c.rows.sort(
            key=lambda r: [g for g, _w in GROUPS].index(r.cls) if r.cls in dict(GROUPS) else len(GROUPS)
        )
    return sorted(found, key=lambda c: c.first, reverse=True)


def _orgs(site: Site, idx: Index, marks: Sequence[Any], days: day_start.DayStart) -> dict[str, _Org]:
    """The orgs the owner accepted (standing `entity/v1` lines of type org, through the gate), each with the
    days of the lines it cites. An org line that cites nothing is not placed in time and shows nowhere."""
    lines = reading.crossing(idx.by_kind(entities.ENTITY), site.tiers)
    out: dict[str, _Org] = {}
    cited: dict[str, list[str]] = {}
    for line in entities.standing([*lines, *marks], entities.ENTITY):
        payload = line.get("payload") or {}
        entity = payload.get("entity") or {}
        if entities.kind_of(entity) != ORG or not isinstance(entity.get("id"), str):
            continue
        label = payload.get("label")
        org = out.setdefault(
            entity["id"], _Org(entity["id"], label if isinstance(label, str) else entity["id"])
        )
        org.lines.append(str(line["id"]))
        evidence = payload.get("evidence")
        if isinstance(evidence, list):
            cited.setdefault(org.id, []).extend(e for e in evidence if isinstance(e, str))
    wanted = {e for es in cited.values() for e in es}
    retracted = retractions(marks)
    found = {
        str(x["id"]): days.day_of(str(x["at"]))
        for x in reading.crossing(idx.by_ids(wanted).values(), site.tiers)
        if str(x["id"]) not in retracted
    }
    for org_id, es in cited.items():
        out[org_id].seen = sorted({(found[e], e) for e in es if e in found})
    return out


def _statuses(site: Site, idx: Index, marks: Sequence[Any]) -> dict[str, list[entities.Status]]:
    lines = reading.crossing(idx.by_kind(entities.STATUS), site.tiers)
    return {i: s for (kind, i), s in entities.statuses([*lines, *marks]).items() if kind == ORG}


def _work(
    c: Chapter,
    orgs: Mapping[str, _Org],
    statuses: Mapping[str, list[entities.Status]] | None,
    days: day_start.DayStart,
    tiers: Sequence[int] | None,
) -> list[Row]:
    rows: list[Row] = []
    asks: list[Row] = []
    for org in sorted(orgs.values(), key=lambda o: o.label.casefold()):
        mine = (statuses or {}).get(org.id, [])
        dated = [(s.day(days.day_of), s) for s in mine]
        here = [line for day, line in org.seen if c.first <= day <= c.last]
        here += [s.line for day, s in dated if c.first <= day <= c.last]
        if not here:
            continue
        name = f'<span class="hidden">Organisation: </span><span class="ink">{escape(org.label)}</span>'
        held = [s for day, s in dated if day <= c.last]
        lines = [*org.lines, *here]
        if statuses is None:
            read_at = ", ".join(str(t) for t in sorted(int(t) for t in tiers or ())) or "none"
            said = (
                f'<span class="count">your word on it is tier {entities.status_tier(ORG)};'
                f" this page reads tier {read_at} only</span>"
            )
        elif held:
            word = held[-1]
            lines.append(word.line)
            role = escape(ROLE_WORDS[word.status])
            said = f'<span class="hidden">Your word: </span><span class="ink">{role}</span>'
        else:
            said = ""
            asks.append(Row("question", escape(f"What was your role at {org.label}?")))
        rows.append(Row(ORG, f"{name}, {said}" if said else name, tuple(dict.fromkeys(lines))))
    if not rows:
        asks.insert(0, Row("question", escape(f"Where did you work {years_words(c.first, c.last)}?")))
    return rows + asks


def _projects(c: Chapter, rec: Record) -> list[Row]:
    rows = []
    for idea in rec.ideas:
        if idea.first > c.last or idea.last < c.first:
            continue
        word = escape(STAGE_WORDS.get(idea.stage or "", idea.stage or ""))
        stage = (
            f'<span class="hidden">Its stage: </span><span class="ink">{word}</span>'
            if idea.stage
            else '<span class="count">no stage yet</span>'
        )
        name = f'<span class="hidden">Project: </span><span class="ink">{escape(idea.name)}</span>'
        rows.append(Row("project", f"{name}, {stage}", idea.lines))
    return rows


def _lived(site: Site, idx: Index, found: Sequence[Chapter]) -> dict[str, list[Row]]:
    """chapter line → the places with the most nights in it, from the World's bundle (the reading the
    Places door keeps), each linked to the first fix of its first night and the last of its last."""
    bundle = door_places._bundle(site, door_places.today_of(site))
    if bundle is None or not found:
        return {}
    days = day_start.of(site.lb.meta)
    start = days.span(str(bundle["window"]["from"]))[0]
    names = {str(p["id"]): str(p["name"]) for p in bundle.get("places", [])}
    nights: dict[str, str] = {}  # night's day → the place it was spent at
    for s in bundle.get("stays", []):
        if not s.get("night") or not s.get("place") or str(s["place"]) not in names:
            continue
        at = start + timedelta(minutes=int(s["t0"]))
        end = start + timedelta(minutes=int(s["t1"]))
        d = days.day(at)
        while d <= days.day(end):
            night = days.span(d)[1] + timedelta(hours=3)  # the small hours after the day, as the Places door
            if at <= night < end:
                nights[d.isoformat()] = names[str(s["place"])]
            d += timedelta(days=1)
    out: dict[str, list[Row]] = {}
    for c in found:
        by_place: dict[str, list[str]] = {}
        for day, place in sorted(nights.items()):
            if c.first <= day <= c.last:
                by_place.setdefault(place, []).append(day)
        ranked = sorted(by_place.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:LIVED_MOST]
        for place, slept in ranked:
            lines = [
                i
                for i in (_fix(site, idx, slept[0], first=True), _fix(site, idx, slept[-1], first=False))
                if i
            ]
            html = (
                f'<span class="hidden">A place you lived: </span>{escape(place)},'
                f' <span class="count">{escape(_plural(len(slept), "night"))}</span>'
            )
            out.setdefault(c.line, []).append(Row("lived", html, tuple(dict.fromkeys(lines))))
    return out


def _fix(site: Site, idx: Index, day: str, first: bool) -> str | None:
    """The owner's first (or last) location line of `day`, through the gate."""
    where = "kind = 'location' AND subject IS NULL AND day_local = ?"
    params: list[object] = [day]
    if site.tiers is not None:
        where += f" AND tier IN ({','.join('?' * len(site.tiers)) or 'NULL'})"
        params += [int(t) for t in site.tiers]
    row = idx.db.execute(
        f"SELECT id FROM lines WHERE {where} ORDER BY at {'ASC' if first else 'DESC'}, seq LIMIT 1", params
    ).fetchone()
    return None if row is None else str(row[0])


def _journeys(site: Site, rec: Record, c: Chapter) -> list[Row]:
    if rec.first_day is None:
        return []
    rows = []
    since, until = max(c.first, rec.first_day), min(c.last, rec.today)
    if until < since:
        return []
    for year in range(int(since[:4]), int(until[:4]) + 1):
        shelf = site.shared(("journeys", str(year)), _shelf(site, str(year)))
        for j in sorted(shelf.journeys, key=lambda j: j.trip.start):
            t = j.trip
            if not c.first <= t.start <= c.last:
                continue
            lines: list[str] = []
            if j.name is not None and rec.words:
                name = f'<span class="ink">{escape(j.name.text)}</span>'
                lines.append(j.name.line)
            else:
                name = escape(", ".join(tuple(trips.route_names(t.route)) or tuple(t.places)) or "Away")
            if j.nights_of:
                lines += [*j.nights_of[0]["lines"], *j.nights_of[-1]["lines"]]
            when = f"from {day_words(t.start)} to {day_words(t.until)}"
            html = f'<span class="hidden">A journey: </span>{name}, <span class="count">{escape(when)}</span>'
            rows.append(Row("journey", html, tuple(dict.fromkeys(lines))))
    return rows


def _shelf(site: Site, year: str) -> Callable[[], journeys.Shelf]:
    """The Journeys door's reading of `year`, under the key the Life door's Year reads it by."""
    return lambda: journeys.shelf(site.lb, year, site.airports, site.tiers)


def _newcomers(site: Site, idx: Index, found: Sequence[Chapter]) -> dict[str, list[Row]]:
    """chapter line → one row: how many people first appeared in it (the first day the record holds of
    them, through the gate), linked to each one's first line; never a name."""
    report = door_places._people(site)
    if report is None:
        return {}
    days = day_start.of(site.lb.meta)
    firsts: list[tuple[str, list[str]]] = []  # (first day, the lines that may hold it)
    for p in report.people:
        seen = [(ch.first, ch.ids) for ch in p.channels.values() if ch.first]
        seen += [(d, list(s.lines)) for (d, _stay), s in p.shared.items()]
        if not seen:
            continue
        day = min(d for d, _ids in seen)
        if any(c.first <= day <= c.last for c in found):
            firsts.append((day, [i for d, ids in seen if d == day for i in ids]))
    wanted = {i for _d, ids in firsts for i in ids}
    lines = idx.by_ids(wanted) if wanted else {}
    out: dict[str, list[Row]] = {}
    for c in found:
        mine = [(d, ids) for d, ids in firsts if c.first <= d <= c.last]
        if not mine:
            continue
        behind = []
        for day, ids in mine:
            held = [lines[i] for i in ids if i in lines and days.day_of(str(lines[i]["at"])) == day]
            if held:
                behind.append(str(min(held, key=lambda x: (str(x["at"]), int(x["seq"])))["id"]))
        said = escape(f"{_plural(len(mine), 'person', 'people')} first appeared")
        out[c.line] = [Row("newcomers", f'<span class="count">{said}</span>', tuple(dict.fromkeys(behind)))]
    return out


# -- the section ---------------------------------------------------------------------------------------------


def html(site: Site, rec: Record) -> str:
    from . import door_life

    out = ['<section class="cv">\n', f"<h2>{escape(TITLE)}</h2>\n"]
    found = read(site, rec)
    if found is None:
        out.append(f'<p class="empty">{escape(door_life._tier_words(site))}</p>\n')
        return "".join(out) + "</section>\n"
    if not found:
        out.append(
            '<p class="empty">No chapter yet. Name one with'
            f" <code>{escape(door_life.CHAPTER_COMMAND)}</code>"
            " and your life reads here as a CV, by chapter.</p>\n"
        )
        return "".join(out) + "</section>\n"
    out.append(f'<p class="prov">{escape(LEDE)}</p>\n')
    for c in found:
        out.append('<article class="cv-chapter">\n')
        name = site.link(escape(c.name), f"/line/{quote(c.line, safe='')}")
        out.append(f'<h3 class="ink"><span class="hidden">Chapter: </span>{name}</h3>\n')
        out.append(f'<p class="prov">{escape(span_words(c))}</p>\n')
        out.append(door_life.chapter_pencil(site, c.draft))
        for cls, label in GROUPS:
            rows = [r for r in c.rows if r.cls == cls]
            if not rows:
                continue
            out.append(f'<p class="label">{escape(label)}</p>\n<ul>\n')
            out += [f'<li class="{r.cls}">{r.html}{_lines(site, r.lines)}</li>\n' for r in rows]
            out.append("</ul>\n")
        asks = [r for r in c.rows if r.cls == "question"]
        if asks:
            out.append('<p class="label">Questions for you</p>\n<ul class="questions">\n')
            out += [f'<li class="question">{r.html}</li>\n' for r in asks]
            out.append("</ul>\n")
        out.append("</article>\n")
    return "".join(out) + "</section>\n"


def _lines(site: Site, ids: Sequence[str]) -> str:
    """` lines […a1b2c3d4, …]`: the record lines behind a row, each a link to its line; after a word, so no
    id ever stands beside a name."""
    if not ids:
        return ""
    shown = [site.link(escape(drafts.short_id(i)), f"/line/{quote(i, safe='')}") for i in ids[:LINKS_MOST]]
    more = f", and {len(ids) - LINKS_MOST} more" if len(ids) > LINKS_MOST else ""
    word = "line" if len(ids) == 1 else "lines"
    return f' <small class="ids">{word} [{", ".join(shown)}{more}]</small>'
