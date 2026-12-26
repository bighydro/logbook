"""Chapters the record suggests: `/life/chapters`, a page of the Life door (RFC 0047 §4.2).

The owner's chapters are lines the owner writes (`chapter/v1`, `logbook chapter open`); until one is
written, Life and What I did have nothing to stand on. The record already knows where its chapters
turn: `chapter_cuts.chapters` (the reader of `logbook lab chapters`) cuts it where the home changes,
where a long trip begins and where the track goes quiet. This page shows that reading, oldest first:

- a found chapter no chapter of the owner's covers is **proposed**, in pencil (a rule found it), with
  its days, where it was, the places and the people of it, and the one command that names it. The
  name the command carries is the home's or the trip's place, for the owner to change;
- a found chapter that one of the owner's covers for more than half its days is listed as **named**,
  in ink, under the owner's name for it, and asks nothing;
- a gap in the track is said as silence, and proposes nothing.

Nothing is written here and nothing is accepted for the owner: the command is theirs to run. The
reading is of the whole record, so it is made once per head and gate and kept (`Site.shared`), and the
Life door itself only links here: its own budget reads no track over the whole record. Through a gate
without tier 2 no person is named. The page is the owner's: an exported site has none (the server
answers 404) and Life links to it only where the server answers."""

from __future__ import annotations

from datetime import date
from html import escape
from typing import TYPE_CHECKING, Any

from ..core import day_start, reading, stays
from . import chapter_cuts, door_life, doors

if TYPE_CHECKING:
    from .serve import Site

PATH = door_life.CHAPTERS_PATH
LINK = door_life.CHAPTERS_LINK
NAMES_TIER = 2  # a person's name is tier 2
LEDE = (
    "Where the record sees your life turn: a move, a long trip, a silence. Each is a suggestion in"
    " pencil until you name it. Change the name in the command to your own words."
)


def found(site: Site) -> list[dict[str, Any]]:
    """The chapters `chapter_cuts` finds over the whole record, through the page's gate: read once per
    head and gate. Empty for a record with no location line, or settings the readers refuse."""
    tiers = None if site.tiers is None else tuple(sorted({int(t) for t in site.tiers}))

    def read() -> list[dict[str, Any]]:
        whole = reading.record_days(site.lb, "location", tiers)
        if whole is None:
            return []
        try:
            window = reading.read(site.lb, whole[0], whole[1], site.airports, tiers, chapter_cuts.READ_KINDS)
            return list(chapter_cuts.chapters(window)["chapters"])
        except (stays.SettingsError, ValueError):
            return []

    return site.shared(("chapter cuts", tiers), read)


def _overlap(a_first: str, a_last: str, b_first: str, b_last: str) -> int:
    first, last = max(a_first, b_first), min(a_last, b_last)
    return max(0, (date.fromisoformat(last) - date.fromisoformat(first)).days + 1) if first <= last else 0


def named_by(c: dict[str, Any], owned: list[tuple[str, str, str]]) -> str | None:
    """The owner's chapter (its name) that covers more than half of the found chapter's days."""
    best: tuple[int, str] | None = None
    for name, first, last in owned:
        days = _overlap(str(c["start"]), str(c["end"]), first, last)
        if days * 2 > int(c["days"]) and (best is None or days > best[0]):
            best = (days, name)
    return None if best is None else best[1]


def suggested_name(c: dict[str, Any]) -> str:
    """A name to start from: the home's, or where the trip went (a city in brackets, else its words)."""
    if c["kind"] == chapter_cuts.TRIP:
        words = str(c["title"])[len("trip: ") :]
        inside = words[words.find("(") + 1 : words.find(")")] if "(" in words and ")" in words else ""
        return inside or words or "Away"
    return str(c["home"] or "Home")


def command(c: dict[str, Any], still_open: bool) -> str:
    name = suggested_name(c).replace('"', "'")
    out = f'logbook chapter open "{name}" --from {c["start"]}'
    return out if still_open else f"{out} --to {c['end']}"


def page(site: Site) -> str:
    rec = door_life.read(site, day_start.of(site.lb.meta).today(site.now()).isoformat())
    owned: list[tuple[str, str, str]] = []
    if rec.shelf is not None:
        owned = [(c.name, c.start, c.to or rec.today) for c in rec.shelf.chapters if c.start]
    chapters = found(site)
    names = site.tiers is None or NAMES_TIER in {int(t) for t in site.tiers}
    last_start = max((str(c["start"]) for c in chapters), default="")
    out = [
        '<div class="door-life chapters-found">\n',
        f"<p>{door_life._a(site, '← Life', '/life')}</p>\n",
        f"<h1>{escape(LINK)}</h1>\n",
        f'<p class="prov">{escape(LEDE)}</p>\n',
    ]
    if not chapters:
        out.append(
            '<p class="empty">Nothing to suggest yet. Chapters appear here once the record holds where you'
            " were: a place of kind home in <code>places.json</code> and a track of your days.</p>\n"
        )
    else:
        out.append('<ol class="found">\n')
        for c in chapters:
            out.append(_row(site, c, owned, names, str(c["start"]) == last_start, rec.today))
        out.append("</ol>\n")
    out.append("</div>\n")
    return doors.page(site, doors.LIFE, LINK, "".join(out), style_=door_life.STYLE + STYLE)


def _row(
    site: Site, c: dict[str, Any], owned: list[tuple[str, str, str]], names: bool, last: bool, today: str
) -> str:
    span = f"from {door_life.words(str(c['start']), '')} to {door_life.words(str(c['end']), '')}"
    when = f'<p class="prov">{escape(span)}</p>\n'
    if c["kind"] == chapter_cuts.GAP:
        return f'<li class="found gap">\n<p class="empty">The track is silent.</p>\n{when}</li>\n'
    owner_name = named_by(c, owned)
    if owner_name is not None:
        return (
            '<li class="found named">\n'
            f'<p class="ink"><span class="hidden">Your chapter: </span>{escape(owner_name)}</p>\n'
            f"{when}</li>\n"
        )
    if c["kind"] == chapter_cuts.TRIP:
        title = f"Away: {suggested_name(c)}"  # where it went, in words: never the coordinates
    else:
        title = str(c["title"]).replace("home: ", "At ")
    parts = [
        '<li class="found proposed">\n',
        f'<p class="pencil" title="A rule\'s reading of where you slept, not your words">'
        f'<span class="hidden">A suggestion, not yours: </span>{escape(title)}</p>\n',
        when,
    ]
    where = [str(p["name"]) for p in c.get("places") or []][:3]
    if where:
        parts.append(f'<p class="prov">Also at {escape(", ".join(where))}.</p>\n')
    who = [str(p["name"]) for p in c.get("people") or []][:3] if names else []
    if who:
        parts.append(f'<p class="prov">With {escape(", ".join(who))}.</p>\n')
    parts.append(f"<p><code>{escape(command(c, last))}</code></p>\n")
    return "".join(parts) + "</li>\n"


STYLE = """
.door-life.chapters-found ol.found{list-style:none;padding:0;margin:24px 0}
.door-life.chapters-found li.found{border-top:1px solid var(--line, #E3DED3);padding:16px 0}
.door-life.chapters-found li.found p{margin:0 0 4px}
.door-life.chapters-found li.found code{display:inline-block;max-width:100%;overflow-x:auto}
.door-life.chapters-found a{display:inline-flex;align-items:center;min-height:44px}
"""
