"""Moments with a person, on their page (`/people/ID`, its JSON twin at `/people/ID/together.json`): what
you shared, read from lines the record already holds. No new line, no new setting, nothing fetched, nothing
written.

- **Journeys together**: every journey (`journeys.shelf`, the Journeys door's reading, shared) that holds a
  day together with them (the person page's days together, `people.SharedDay`, through the page's gate),
  newest first, with those days and the journey's starred photos taken on them. Each opens relive mode from
  their side, `/journeys/FIRST/LAST/relive?with=ID`: only those days together (`days_with`). (A cut that
  names a person, `relive_cut`, takes a day's people from its stays, so a stay of many days counts its
  companion on each; this reads the person page's own days, one by one.)
- **Places together**: the places of your days together, each a numbered pin on the map file
  (`/people/ID/places.svg`, drawn by relive mode's renderer) when it holds them all and can draw them, else
  on a plain canvas in the page, with a list that names each pin.
- **Occasions**: the days together a whole number of years before a day of the coming month
  (`person_page.anniversaries`, the rule the person's page has always used), said as a sentence: "A year
  ago today you were in Bergen together."

Held to the person page's gates: a person the page's tiers do not name has no page (`door_people.near_of`),
a day together comes from lines the gate reads (`door_people._shared_allowed`), a photo is one the gate
reads, and no number is set beside a person's name: a count follows a word, never a name."""

from __future__ import annotations

import functools
from collections.abc import Mapping, Sequence
from html import escape
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from ..core import day_start, keepers, places, reading, stars
from ..core.store import retractions
from . import day_photos, door_people, doors, journeys, people_drift, person_page, relive
from .map import MapError, map_file
from .map.pmtiles import PMTiles

if TYPE_CHECKING:  # the Site passes itself; serve imports this module, never the other way at import
    from .serve import Site

READER = "together"
PHOTO = "photo"
PHOTOS_SHOWN = 6  # a journey's starred photos shown on the person's page; the rest are counted
YEARS = ("a year", "two years", "three years", "four years", "five years")  # said in words up to five


def journeys_path(entity: str) -> str:
    return f"/people/{quote(entity, safe='')}/journeys"


def twin_path(entity: str) -> str:
    return f"/people/{quote(entity, safe='')}/together.json"


def map_path(entity: str) -> str:
    return f"/people/{quote(entity, safe='')}/places.svg"


def _shared(site: Site, entity: str) -> tuple[Any, list[Any], list[dict[str, Any]], str]:
    """The person, every stay you shared with them through the gate (one `people.SharedDay` a day and a
    stay), the days together as their page counts them (`people_drift.days_together`: a day at two stays is
    one day, at the first stay's place, with the lines of both), and today."""
    found = door_people.circle(site, None)
    if found is None:
        raise door_people.Gone(f"no person {entity!r}: the record has no days")
    near = door_people.near_of(site, found, entity)
    stays_ = sorted(
        (s for s in near.person.shared.values() if door_people._shared_allowed(s, site.tiers)),
        key=lambda s: (s.day, s.stay),
    )
    days = people_drift.days_together(door_people._gated_person(near.person, stays_))
    return near.person, stays_, days, found.today


def days_with(site: Site, entity: str) -> tuple[dict[str, str], list[str]]:
    """Who `entity` is and the days you were together, as their page counts them, through the site's gate:
    what relive mode plays from their side. `people.PersonError` for nobody the page names."""
    person, _stays, days, _today = _shared(site, entity)
    return {"id": person.entity, "name": person.name}, [str(d["day"]) for d in days]


def places_of(site: Site, entity: str) -> dict[str, Any]:
    """The person and the places of your days together, from the people the page has read already (no line
    of the record is read): what their page itself shows (`door_people.page_person` reads a line at most)."""
    person, stays_, _days, _today = _shared(site, entity)
    return {"person": {"id": person.entity, "name": person.name}, "places": _places(stays_)}


def read(site: Site, entity: str) -> dict[str, Any]:
    """The journeys, places and occasions you shared with the canonical person `entity`, through the site's
    gate, as one JSON-ready object, read once for the record as it stands (`Site.shared`): the page, its twin
    and its map share it. `people.PersonError` (a 404) for nobody the page names."""
    found: dict[str, Any] = site.shared(("together", entity), functools.partial(_read, site, entity))
    return found


def _read(site: Site, entity: str) -> dict[str, Any]:
    person, stays_, days, today = _shared(site, entity)
    return {
        "reader": READER,
        "person": {"id": person.entity, "name": person.name},
        "today": today,
        "journeys": _journeys(site, person.entity, [str(d["day"]) for d in days]),
        "places": _places(stays_),
        "occasions": [{**a, "said": said(a, today)} for a in person_page.anniversaries(days, today)],
    }


# -- the journeys --------------------------------------------------------------------------------------------


def _journeys(site: Site, entity: str, days: Sequence[str]) -> list[dict[str, Any]]:
    """The journeys that hold a day of `days`, newest first, each with those days, its relive address from
    this person's side, and its starred photos of those days."""
    if not days:
        return []
    years = sorted(
        {d[:4] for d in days} | {str(int(d[:4]) - 1) for d in days}
    )  # one may begin the year before
    seen: dict[str, dict[str, Any]] = {}
    for year in years:
        try:
            shelf = site.shared(("journeys", year), functools.partial(_shelf, site, year))
        except ValueError:
            continue
        for j in shelf.journeys:
            t = j.trip
            mine = [d for d in days if t.start <= d <= t.until]
            if not mine or t.id in seen:
                continue
            name = None if j.name is None else j.name.to_json().get("text")
            seen[t.id] = {
                "id": t.id,
                "start": t.start,
                "end": t.end,
                "until": t.until,
                "name": name,
                "days": mine,
                "relive": f"/journeys/{t.start}/{t.end}/relive?with={quote(entity, safe='')}",
                "photos": [],
            }
    if seen:
        _add_photos(site, list(seen.values()))
    return sorted(seen.values(), key=lambda j: j["start"], reverse=True)


def _shelf(site: Site, year: str) -> journeys.Shelf:
    """The journeys that began in `year`, as the Journeys door reads them (under its `shared` key)."""
    return journeys.shelf(site.lb, year, site.airports, site.tiers)


def _add_photos(site: Site, found: list[dict[str, Any]]) -> None:
    """Each journey's starred photos taken on its days together, in time order, through the gate."""
    bounds = day_start.of(site.lb.meta)
    first, last = min(j["start"] for j in found), max(j["until"] for j in found)
    with site.lb.index() as idx:
        retracted = frozenset(retractions(idx.retractions()))
        marks = reading.crossing([*idx.by_kind(stars.KIND), *idx.by_kind(keepers.KIND)], site.tiers)
        starred = {s.line for s in stars.standing(marks, retracted).values()} - retracted
        photos = [  # the starred lines alone are read, and only the photos of the journeys' days kept
            line
            for line in reading.crossing(idx.by_ids(sorted(starred)).values(), site.tiers)
            if line.get("kind") == PHOTO and first <= bounds.day_of(str(line["at"])) <= last
        ]
    photos.sort(key=lambda line: str(line["at"]))
    for line in photos:
        day = bounds.day_of(str(line["at"]))
        for j in found:
            if day in j["days"]:
                j["photos"].append(
                    {"id": str(line["id"]), "day": day, "drawn": bool(day_photos.stored(site.lb, line))}
                )


# -- the places ----------------------------------------------------------------------------------------------


def _places(together: Sequence[Any]) -> list[dict[str, Any]]:
    """The places of the days together, in the order you were first there together, each with its position
    (the stay's centre, `places.parse_stay_id`) and its days."""
    out: dict[tuple[float, float], dict[str, Any]] = {}
    for d in together:
        try:
            lat, lon = places.parse_stay_id(str(d.stay))
        except ValueError:
            continue
        at = (round(lat, 4), round(lon, 4))
        if at not in out:
            out[at] = {
                "n": len(out) + 1,
                "where": door_people._place(str(d.where), bare=True),
                "lat": at[0],
                "lon": at[1],
                "days": [],
            }
        if str(d.day) not in out[at]["days"]:
            out[at]["days"].append(str(d.day))
    return list(out.values())


def _pins(found: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The places as relive mode draws a day: each a numbered pin, no track (`relive.map_of`, `canvas_of`)."""
    pins = [{"n": p["n"], "lat": p["lat"], "lon": p["lon"]} for p in found]
    return {"box": relive._box_json(relive.box_of([], pins)), "photos": pins, "track": {"points": []}}


def _on_the_map(site: Site, found: Sequence[Mapping[str, Any]]) -> bool:
    """Whether a map file is set and its bounds hold every place (relive mode's test, `relive.frame`)."""
    try:
        with PMTiles(map_file(site.lb.meta)) as archive:
            h = archive.header
    except (MapError, OSError, ValueError):
        return False
    return all(h.min_lat <= p["lat"] <= h.max_lat and h.min_lon <= p["lon"] <= h.max_lon for p in found)


def map_svg(site: Site, entity: str) -> str:
    """The places together on the map file. `MapError` with one sentence when there is none to draw on, or
    it will not draw them."""
    found = places_of(site, entity)["places"]
    if not found:
        raise MapError("no place together to draw")
    return relive.map_of(site.lb, _pins(found))


# -- the occasions -------------------------------------------------------------------------------------------


def said(a: Mapping[str, Any], today: str) -> str:
    """An occasion as a sentence: "A year ago today you were in Bergen together." No name in it, so no
    number stands beside one."""
    years = int(a["years"])
    ago = YEARS[years - 1] if 1 <= years <= len(YEARS) else f"{years} years"
    when = "today" if a["on"] == today else f"on {door_people.date_words(str(a['on']))}"
    where = door_people._place(str(a["where"]), bare=True)
    return f"{ago[0].upper()}{ago[1:]} ago {when} you were in {where} together."


# -- on the person's page ------------------------------------------------------------------------------------


def sections(site: Site, data: Mapping[str, Any]) -> str:
    """Two sections of the person's page (`places_of`): the way to the journeys you shared, which have a
    page of their own (`journeys_path`: they read the journeys, and the person's page reads no line), and
    the places together. The occasions are said in its Anniversaries (`said`)."""
    entity = str(data["person"]["id"])
    link = door_people._link(site, "The journeys you shared", journeys_path(entity), "pill")
    return (
        '<section class="part"><h2>Journeys together</h2>\n'
        f'<p class="pills">{link}</p>\n'
        '<p class="fact">Each opens relive from their side: only your days together.</p>\n</section>\n'
        + _places_html(site, data)
    )


def journeys_page(site: Site, entity: str) -> str:
    """`/people/ID/journeys`: every journey you shared with them, newest first (`read`)."""
    data = read(site, entity)
    name = str(data["person"]["name"])
    back = door_people._link(site, f"← {escape(name)}", door_people.person_path(entity), "back mono")
    body = (
        f'<div class="door-people one">\n<p>{back}</p>\n<h1>Journeys you shared</h1>\n'
        f'<p class="last">With {escape(name)}, newest first.</p>\n'
        f"{_journeys_html(site, data)}</div>\n"
    )
    return doors.page(site, doors.PEOPLE, f"Journeys with {name}", body, style_=door_people.STYLE)


def _journeys_html(site: Site, data: Mapping[str, Any]) -> str:
    out = ['<section class="part"><h2>Journeys together</h2>\n']
    if not data["journeys"]:
        out.append('<p class="empty">None yet: a day together on a journey puts it here.</p>\n</section>\n')
        return "".join(out)
    out.append('<ol class="shelf">\n')
    for j in data["journeys"]:
        title = j["name"] or f"{door_people.date_words(j['start'], j['until'])}"
        days = ", ".join(door_people.date_words(d) for d in j["days"])
        relive_link = door_people._link(site, escape(title), j["relive"])
        out.append(f'<li><p>{relive_link}</p>\n<p class="fact">Your days together: {escape(days)}</p>\n')
        out.append(_photos_html(site, j["photos"]))
        out.append("</li>\n")
    out.append("</ol>\n</section>\n")
    return "".join(out)


def _photos_html(site: Site, photos: Sequence[Mapping[str, Any]]) -> str:
    if not photos:
        return ""
    shown, rest = list(photos[:PHOTOS_SHOWN]), len(photos) - PHOTOS_SHOWN
    items, away = [], 0
    for p in shown:
        href = None if site.static or not p["drawn"] else site.href(f"/photo/{quote(p['id'], safe='')}")
        if href is None:
            away += 1
            continue
        items.append(
            f'<li><img src="{escape(href)}" alt="a starred photo of {escape(p["day"])}" loading="lazy"></li>'
        )
    if away:
        items.append(f'<li class="mute">starred photos not on this machine: {away}</li>')
    if rest > 0:
        items.append(f'<li class="mute">more starred photos: {rest}</li>')
    return f'<ul class="photos" aria-label="the starred photos">{"".join(items)}</ul>\n'


def _places_html(site: Site, data: Mapping[str, Any]) -> str:
    out = ['<section class="part"><h2>Places together</h2>\n']
    found = data["places"]
    if not found:
        out.append('<p class="empty">None yet: a day together somewhere puts it here.</p>\n</section>\n')
        return "".join(out)
    drawn = ""
    if not site.static and _on_the_map(site, found):
        src = site.href(map_path(str(data["person"]["id"]))) or ""
        alt = "the places you have been together"
        drawn = f'<img class="map" src="{escape(src)}" alt="{alt}" loading="lazy">\n'

    out.append(drawn or relive.canvas_of(_pins(found)))
    rows = []
    for p in found:
        first = str(p["days"][0])
        when = door_people._link(site, escape(door_people.date_words(first)), f"/day/{first}")
        rows.append(
            f'<li><span class="mute">pin {int(p["n"])}:</span> {escape(p["where"])},'
            f" first together {when}</li>"
        )
    items = "".join(rows)
    out.append(f'<ol class="places">{items}</ol>\n</section>\n')
    return "".join(out)
