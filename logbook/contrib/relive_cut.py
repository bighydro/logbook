"""A cut: relive mode as a setting, for a family to watch together (`/relive/cut`, its JSON twin at
`/relive/cut.json`). A reader over lines the record already holds: no new line, no new setting, nothing
fetched, and nothing written to the record.

**A cut** is a window of days (`first` to `last`, local days) and, optionally, one canonical person. It
holds the **starred photos** of the window (`stars.listed`: a photo's star is its keeper line), in time
order, and nothing else of the record: each one a slide with its day, the people confirmed with the
owner that day (`relive.people_of`, confirmed only: a proposed face is the machine's guess, and a name
comes only from the owner), and the day's map when the map file holds it. With a person, only the days
they are confirmed there. **No message, mail or call text is anywhere in it**: no message, mail, call,
transcript, note or draft line is read for it at all, no star's note is shown, and a photo is named by
its day, never its file name.

**Two presets** (`preset`): `life`, the whole record (its first day to its last), and `year`, one
calendar year with one person (`year=YYYY&person=ID`). Any other window is `from=&to=` and `person=`.

**The tier rule** (the captain, 16 December 2026, as changed the same day). A cut reads tier 1, and tier 2
only on the live page of `logbook serve` asked by the owner's own login through Tailscale Serve, the path
`logbook setup phone` names (`gate`: `owner`, `serve.Site.owner_asks`, `phone.reads`: the setting's
tailnet name, the setting's `Tailscale-User-Login`, never Funnel), from any of the owner's devices, the
phone included. Every other request is tier 1: another login, another proxy, a Funnel request (the
server's read gate refuses those three before anything is read), and this machine's own browser. An
export of a cut (`export`: any static rendering, `logbook export site`'s or another's) is tier 1 or
refused: a gate that would let tier 2 in raises `Refused`, and nothing is written. Tier 3 is in no cut.

The page is `serve.Site.page_cut`: full screen on a key or a click, one slide at a time, playing by
itself, paused and played again by the space bar; the arrow keys move one slide. It writes nothing."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from ..core import people, present, reading, stars, trips
from ..core.flights import Airports
from ..core.reading import Reading
from ..core.store import Logbook
from . import day_photos, relive
from .map import MapError, map_file
from .map.pmtiles import PMTiles

READER = "relive-cut"
OWNER = (1, 2)  # the live page, asked by the owner's login through Tailscale Serve
OTHERS = (1,)  # every other request, and any export
SECONDS = 6  # each slide, playing
PRESETS = ("life", "year")
REFUSED = (
    "A cut holding tier 2 is never exported: tier 2 is shown only on the live page of `logbook serve`"
    " on this machine. Export it at tier 1."
)
PHOTO = "photo"
LOCATION = "location"
YEAR = re.compile(r"^[0-9]{4}$")


class Refused(ValueError):
    """An export of a cut whose gate would let tier 2 in."""


def gate(owner: bool, export: bool = False, tiers: Sequence[int] | None = None) -> tuple[int, ...]:
    """The tiers a cut reads. `owner`: the live page asked by the owner's login through Tailscale Serve
    (tiers 1 and 2), else tier 1; never more than `tiers`, the gate of the site it is read in (None:
    every tier). `export`: a static rendering, tier 1 or `Refused` when `tiers` lets tier 2 or 3 in."""
    if export:
        if tiers is None or any(int(t) > 1 for t in tiers):
            raise Refused(REFUSED)
        return OTHERS
    base = OWNER if owner else OTHERS
    return tuple(t for t in base if tiers is None or t in {int(x) for x in tiers})


@dataclass(frozen=True)
class Cut:
    """The setting: a window of local days, a canonical person or None, and the preset it came from."""

    first: str
    last: str
    person: str | None = None
    preset: str | None = None

    def check(self) -> Cut:
        """Itself, or `ValueError` for a window that is not two days in order."""
        try:
            a, b = date.fromisoformat(self.first), date.fromisoformat(self.last)
        except ValueError as e:
            raise ValueError(f"a cut's window is two days, YYYY-MM-DD: {e}") from e
        if b < a:
            raise ValueError(f"a cut's window runs forward: {self.first} is after {self.last}")
        return self

    def query(self) -> str:
        """The cut's own address's query: its preset's words when it has one."""
        if self.preset == "life":
            return "preset=life"
        if self.preset == "year":
            return f"preset=year&year={self.first[:4]}&person={self.person}"
        return f"from={self.first}&to={self.last}" + (f"&person={self.person}" if self.person else "")


def preset(lb: Logbook, name: str, year: str | None = None, person: str | None = None) -> Cut:
    """The preset `name`: `life`, the record's first day to its last; `year`, one calendar year with one
    person. `ValueError` for another name or a `year` without its year or its person."""
    if name == "life":
        span = reading.record_span(lb, None)
        if span is None:
            raise ValueError("the record holds no day yet, so there is no life to cut")
        return Cut(span[0], span[1], person, "life")
    if name == "year":
        if year is None or not YEAR.match(year):
            raise ValueError("the year preset needs a year, YYYY")
        if not person:
            raise ValueError("the year preset needs a person, by their id")
        return Cut(f"{year}-01-01", f"{year}-12-31", person, "year")
    raise ValueError(f"no preset {name!r}: the presets are {', '.join(PRESETS)}")


def of(lb: Logbook, params: Mapping[str, str]) -> Cut:
    """The cut a query names: `preset=` (and its `year=`, `person=`), or `from=&to=` and `person=`."""
    if params.get("preset"):
        found = preset(lb, params["preset"], params.get("year") or None, params.get("person") or None)
    elif params.get("from") and params.get("to"):
        found = Cut(params["from"], params["to"], params.get("person") or None)
    else:
        raise ValueError("a cut is a preset (preset=life, or preset=year&year=&person=) or from=&to=")
    return found.check()


# -- the reader ------------------------------------------------------------------------------------------


def read(lb: Logbook, cut: Cut, tiers: Sequence[int], airports: Airports | None = None) -> dict[str, Any]:
    """The cut through the gate `tiers` (`gate`) as one JSON-ready object: the setting (`cut`), the tiers
    read, and one slide per starred photo (`slides`: a day's photos together, each slide one day). A
    photo this machine holds no pixels of is `drawn: false`, and counted (`not_here`). A cut that names a
    person counts nothing (`photos` and `not_here` are None): no number beside a name. Nothing is written."""
    cut.check()
    gate_ = tuple(int(t) for t in tiers)
    starred = [s for s in stars.listed(lb, cut.first, cut.last, gate_) if s["kind"] == PHOTO]
    rd = None
    if starred:
        rd = reading.read(lb, starred[0]["day"], starred[-1]["day"], airports, gate_)
    with lb.index() as idx:
        lines = idx.by_ids([s["line"] for s in starred])
    slides: list[dict[str, Any]] = []
    not_here = 0
    person_name = None
    framed = _framer(lb)
    people_on = _company(rd) if rd is not None else None
    for s in starred:
        line = lines.get(s["line"])
        if line is None or rd is None:
            continue
        day = s["day"]
        assert people_on is not None
        people = people_on(day)
        if cut.person is not None:
            match = [p for p in people if p["id"] == cut.person]
            if not match:
                continue
            person_name = match[0]["name"]
        drawn = bool(day_photos.stored(lb, line))
        not_here += 0 if drawn else 1
        payload = line.get("payload") or {}
        lat, lon = relive._coordinate(payload.get("lat")), relive._coordinate(payload.get("lon"))
        placed = lat is not None and lon is not None
        entry = {
            "id": s["line"],
            "at": s["at"],
            "lat": lat if placed else None,
            "lon": lon if placed else None,
            "drawn": drawn,
        }
        if slides and slides[-1]["day"] == day:
            slides[-1]["photos"].append(entry)
            continue
        slides.append({"day": day, "people": people, "photos": [entry], "map": False})
    if framed is not None and rd is not None:
        tracks = tracks_of(rd, {s["day"] for s in slides})
        for slide in slides:
            slide["map"] = framed([*tracks.get(slide["day"], []), *_placed(slide["photos"])])
    if cut.person is not None and person_name is None:
        person_name = _name_of(lb, cut.person)
    return {
        "reader": READER,
        "cut": {
            "from": cut.first,
            "to": cut.last,
            "person": cut.person,
            "person_name": person_name,
            "preset": cut.preset,
        },
        "tiers": list(gate_),
        "seconds": SECONDS,
        "slides": slides,
        # a cut that names a person counts nothing: no number beside a name (the desk, 16 December)
        "photos": None if cut.person is not None else sum(len(s["photos"]) for s in slides),
        "not_here": None if cut.person is not None else not_here,
    }


def _company(rd: Reading) -> Callable[[str], list[dict[str, str]]]:
    """The canonical people confirmed with the owner on a day, by id and name, in name order: no proposed
    face (a name comes only from the owner). `trips.companions`' reading of a day's stays, with the
    window's evidence bucketed once (`present.Evidence`) for every day of the cut, not once a day."""
    near = present.Evidence(rd.lines, rd.tz)
    again = [
        line
        for line in rd.lines
        if line.get("kind") == "transcript" and isinstance((line.get("payload") or {}).get("supersedes"), str)
    ]

    def on(day: str) -> list[dict[str, str]]:
        found: dict[str, str] = {}
        for stay in trips.visited_stays(rd, day, day):
            evidence = {str(line.get("id")): line for line in [*near.near(stay), *again]}
            lines = sorted(evidence.values(), key=lambda line: int(line.get("seq", 0)))
            for c in present.company(stay, lines, rd.identities, rd.places, rd.owner, rd.voice_gate):
                if c.status == present.CONFIRMED and c.person is not None:
                    found.setdefault(str(c.person), str(c.name))
        return [{"id": k, "name": v} for k, v in sorted(found.items(), key=lambda kv: (kv[1], kv[0]))]

    return on


def _name_of(lb: Logbook, person: str) -> str | None:
    """A person's canonical name (`people.directory`), for a cut whose window holds none of their days."""
    found = people.directory(lb).known.get(person)
    return None if found is None else str(found.name)


def _framer(lb: Logbook) -> Callable[[Sequence[Sequence[float]]], bool] | None:
    """A test of whether the map file holds a day's points; None when no map file is set or readable."""
    try:
        with PMTiles(map_file(lb.meta)) as archive:
            h = archive.header
    except (MapError, OSError, ValueError):
        return None
    bounded = h.max_lon > h.min_lon and h.max_lat > h.min_lat

    def framed(points: Sequence[Sequence[float]]) -> bool:
        if not points:
            return False
        return not bounded or all(
            h.min_lat <= lat <= h.max_lat and h.min_lon <= lon <= h.max_lon for lat, lon in points
        )

    return framed


def _placed(photos: Sequence[Mapping[str, Any]]) -> list[list[float]]:
    return [[p["lat"], p["lon"]] for p in photos if p["lat"] is not None]


def tracks_of(rd: Reading, days: Collection[str]) -> dict[str, list[list[float]]]:
    """The owner's track on each of `days` (location lines with no subject), simplified as relive's is,
    in one pass over the reading's location lines."""
    by_day: dict[str, list[tuple[str, float, float]]] = {d: [] for d in days}
    for line in rd.of_kind(LOCATION):
        payload = line.get("payload") or {}
        if payload.get("subject"):
            continue
        lat, lon = relive._coordinate(payload.get("lat")), relive._coordinate(payload.get("lon"))
        if lat is None or lon is None:
            continue
        found = by_day.get(rd.day_of(line))
        if found is not None:
            found.append((str(line["at"]), lat, lon))
    return {d: relive.simplified([(la, lo) for _at, la, lo in sorted(pts)]) for d, pts in by_day.items()}


def map_of(lb: Logbook, day: str, tiers: Sequence[int], airports: Airports | None = None) -> str:
    """The day's map as a cut shows it: its track and its starred photos' pins, numbered in the day's
    order. `MapError` when there is no map file, nothing to draw or the file does not hold the day."""
    starred = [s for s in stars.listed(lb, day, day, tiers) if s["kind"] == PHOTO]
    rd = reading.read(lb, day, day, airports, tiers)
    with lb.index() as idx:
        lines = idx.by_ids([s["line"] for s in starred])
    photos: list[dict[str, Any]] = []
    for s in starred:
        payload = (lines.get(s["line"]) or {}).get("payload") or {}
        lat, lon = relive._coordinate(payload.get("lat")), relive._coordinate(payload.get("lon"))
        placed = lat is not None and lon is not None
        photos.append({"n": len(photos) + 1, "lat": lat if placed else None, "lon": lon if placed else None})
    track = tracks_of(rd, {day})[day]
    framed = _framer(lb)
    if framed is None:
        map_file(lb.meta)  # the sentence that says why: no map file set, or none there
        raise MapError(f"the map file cannot be read for {day}")
    if not framed([*track, *_placed(photos)]):
        raise MapError(f"the map file does not hold {day}")
    box = relive.box_of(track, photos)
    return relive.map_of(lb, {"box": relive._box_json(box), "track": {"points": track}, "photos": photos})


def offered(data: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """The year-with-one-person presets a whole life offers: (year, person id, name), the newest year
    first, then by name. Never by how many photos, and with no count to print: no number stands beside
    a person's name (the desk, 16 December 2026)."""
    names: dict[tuple[str, str], str] = {}
    for s in data["slides"]:
        for p in s["people"]:
            names[(s["day"][:4], p["id"])] = p["name"]
    by_name = sorted(names.items(), key=lambda kv: (kv[1].casefold(), kv[1], kv[0][1]))
    ordered = sorted(by_name, key=lambda kv: kv[0][0], reverse=True)  # stable: by name within a year
    return [(year, pid, name) for (year, pid), name in ordered]


# -- the page's one script -------------------------------------------------------------------------------

#: the cut's player, named in its policy by hash (`serve.CUT_CSP`): one slide at a time, the next every
#: `data-seconds`; the space bar (or k) pauses and plays again, the arrows move one slide, f or a click
#: puts the cut full screen and takes it out. It fetches nothing and writes nothing. A page without it (an
#: export) shows every slide, one under the other.
SCRIPT = """
(function(){
var root=document.getElementById("cut");if(!root)return;
var s=root.querySelectorAll("section.slide"),i=0,on=false,t=null,
ms=1000*(parseInt(root.getAttribute("data-seconds"),10)||6),
said=document.getElementById("paused");
function show(n){if(n<0||n>=s.length)return;s[i].hidden=true;i=n;s[i].hidden=false;}
function tick(){if(i+1<s.length)show(i+1);else pause();}
function play(){on=true;said.hidden=true;clearInterval(t);t=setInterval(tick,ms);}
function pause(){on=false;said.hidden=false;clearInterval(t);}
function full(){if(document.fullscreenElement){document.exitFullscreen();}
else if(root.requestFullscreen){root.requestFullscreen();}}
document.addEventListener("keydown",function(e){
if(e.altKey||e.ctrlKey||e.metaKey)return;
if(e.key===" "||e.key==="k"){e.preventDefault();if(on)pause();else play();}
else if(e.key==="ArrowRight"){e.preventDefault();show(i+1);if(on)play();}
else if(e.key==="ArrowLeft"){e.preventDefault();show(i-1);if(on)play();}
else if(e.key==="f"){e.preventDefault();full();}
});
root.addEventListener("click",full);
play();
})();
"""
