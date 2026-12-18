"""The voyage: the owner's whole path over the earth as one line, from the record's first location line to
today (`/life/voyage` on the Life door, its JSON twin at `/life/voyage.json`, `?year=YYYY` one year of it,
`?at=YYYY-MM-DD` a moment). A reader over lines the record already holds: no new line, no new setting,
nothing fetched, and nothing written to the record.

**The line** is the owner's location lines (no `subject`: an asset's or another person's track is not the
owner's), day by day, in time order, cut into runs of one kind:

- **solid**, a step within a day or to the next day;
- **thin**, dotted on the page: a step across a day or more with no location line (fewer than one a day);
- **gap**: a step across `GAP_DAYS` days or more with no location line is not drawn at all. Its two ends are
  marked, and the gap is listed with its days: never a straight line drawn across a silence;
- **flight**: a `flight/v1` line standing, from its airport to its airport (the bundled table), drawn as an
  arc; the owner's points between its departure and its arrival are left out of the line;
- **sea**: a passage of a vessel (`journey/v1` or `trip/v1`, mode `passage`, RFC 0020 rule 6) the owner's
  own track puts them at (their last point before it near its first position, their first after it near
  its last, `NEAR_KM`; ADR 0018 rule 3): its route (`geometry`), else the vessel's own points under way,
  stand where the owner has no point of their own, so the line follows the water and never cuts across
  the land from port to port. The owner's own points under way are the line as they are, marked sea.

**The chapters** (`chapter/v1`, RFC 0036, tier 2) colour it: a step is the chapter its later end's day is in.
Through a gate without tier 2 there are none, and the line is one colour.

**Simplified once, at three levels** (the owner's brief of 16 December 2026): the whole life (`LIFE`, a day
to `LIFE_TOLERANCE_M` and at most `LIFE_MOST` points), a year (`YEAR`, `YEAR_TOLERANCE_M`, `YEAR_MOST`), and
a journey, which is relive mode's own track (`relive.kept_tracks`). The first two are kept in one file beside
the Library's built pages (`<cache dir>/logbook/<owner_id>/voyage/`, RFC 0047 §8), never in the record's
folder and never in the record's state, 0600, named by the SHA-256 of the gate and the day's boundary, with
the last `seq` it read. A later reading reads again only the days a location line appended since landed on
(ADR 0025, by delta); a new retraction, which can take a point from any day, reads every day again. A record
that may keep no reading on this disk (`library_build.allowed`) keeps none, and reads every day each time.
The page itself is built ahead with the doors (the build follows Life's link to it, `library_build.targets`),
so opening it reads no line.

The page is `page`, served by `serve.Site`; it reads, and has no act. Its one script (`SCRIPT`) moves the
slider, plays it, and opens the day of the point nearest a click; without it the line is drawn whole and
each year is a link."""

from __future__ import annotations

import functools
import hashlib
import itertools
import json
import math
import shutil
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..core import chapter as chapters
from ..core import day_start, kept, reading
from ..core import flights as flight_lines
from ..core.flights import Airports, distance_km
from ..core.index import RETRACTED, Index
from ..core.store import Logbook, retractions
from . import doors, library_build, relive, world
from .map import MapError, map_file, svg
from .map.pmtiles import PMTiles

if TYPE_CHECKING:  # the Site passes itself; serve imports this module, never the other way at import
    from .serve import Site

READER = "voyage"
PATH = "/life/voyage"  # on the Life door (RFC 0047 §5): a moment rides in its query, `?at=` and `?year=`
TWIN = "/life/voyage.json"  # the same voyage as JSON, for an agent
MAP_PATH = "/life/voyage/map.svg"  # the map file drawn under the line, an image of this machine
FOLDER = "voyage"  # beside `library/` in the cache folder
VERSION = 1  # of the kept file: a file of another version is read again whole
LIFE, YEAR = "life", "year"  # the two levels kept here; the third, a journey's, is relive mode's
LIFE_TOLERANCE_M, LIFE_MOST = 2_000.0, 8
YEAR_TOLERANCE_M, YEAR_MOST = 150.0, 48
GAP_DAYS = 7  # this many days or more with no location line between two points: a gap, never a line
NEAR_KM = 5.0  # how near a passage's end the owner's own point must be for the passage to be theirs
AROUND = timedelta(days=1)  # how long before and after a passage the owner's own point is looked for
SOLID, THIN, SEA, FLIGHT = "solid", "thin", "sea", "flight"
KINDS = (SOLID, THIN, SEA, FLIGHT)
PASSAGE_KINDS = ("journey", "trip")  # RFC 0020's two spellings, read as one profile (RFC 0031)
WIDTH = 800  # the drawing's width, in its own units: it scales to the phone's column
PIXEL_TOLERANCE = 0.6  # how far the drawn line may stray from the level's points, in those units
LAND_TOLERANCE = 0.8
COLOURS = 6  # chapter colours, `c0` to `c5`, then again
MAP, CHART = "map", "chart"
NOWHERE = (
    "Nothing places you yet. The voyage draws itself once a location line is in the record: "
    "`logbook add` from a phone's track or Google Timeline."
)
CHART_SAID = "No map file is set, so the voyage is drawn on the chart: Natural Earth's land, public domain."
OUTSIDE = "The voyage reaches past the map file, so it is drawn on the chart: Natural Earth's land."
TOO_WIDE = (
    "The map file has no tiles wide enough for the whole voyage, so it is drawn on the chart:"
    " Natural Earth's land."
)


# -- the reader --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float
    minute: int  # minutes since 1970-01-01 UTC
    day: str  # the record's local day (the index's `day_local`, under `day_start`)
    tag: str = ""  # "" the owner's own; FLIGHT an airport of a flight; SEA under way on a passage
    group: str = ""  # the flight or passage it belongs to


def read(
    lb: Logbook,
    today: str,
    tiers: Sequence[int] | None = None,
    year: str | None = None,
    airports: Airports | None = None,
) -> dict[str, Any]:
    """The voyage to `today` (the record's local day), the whole life or one `year` of it, as one JSON-ready
    object: its first and last day, the years it spans, its chapters, flights and gaps, and its runs, each a
    kind, a chapter and its points ([lat, lon, day], the steps between them of that kind). `ValueError` for
    a year that is none of the voyage's. Nothing is written to the record."""
    days = kept_days(lb, tiers)
    located = sorted(d for d in days if d <= today and days[d][LIFE])
    years = [str(y) for y in range(int(located[0][:4]), int(today[:4]) + 1)] if located else []
    if year is not None and year not in years:
        raise ValueError(f"{year} is not a year of the voyage: it runs {', '.join(years) or 'nowhere yet'}")
    level = YEAR if year is not None else LIFE
    first, last = (
        (f"{year}-01-01", min(f"{year}-12-31", today)) if year else (located[0] if located else today, today)
    )
    with lb.index() as idx:
        retracted = frozenset(retractions(idx.retractions()))
        found = _chapters(idx, tiers, retracted)
        bounds = day_start.of(lb.meta)
        flights = _flights(idx, tiers, retracted, airports or Airports.load(), first, last, bounds)
        passages = _passages(idx, tiers, retracted, first, last)
    own = [
        Point(lat, lon, minute, day)
        for day in located
        if first <= day <= last
        for lat, lon, minute in days[day][level]
    ]
    points = _merged(own, flights, passages, YEAR_TOLERANCE_M if year else LIFE_TOLERANCE_M)
    counts = {d: int(days[d]["n"]) for d in days}
    runs, gaps = _runs(points, counts, found)
    return {
        "reader": READER,
        "first": located[0] if located else None,
        "last": today,
        "year": year,
        "years": years,
        "chapters": [{"i": i, "name": name, "from": a, "to": b} for i, (name, a, b) in enumerate(found)],
        "flights": [
            {"day": f.day, "from": f.origin, "to": f.destination, "lines": list(f.lines)}
            for f in flights
            if f.drawn
        ],
        "gaps": gaps,
        "runs": runs,
    }


def _chapters(
    idx: Index, tiers: Sequence[int] | None, retracted: frozenset[str]
) -> list[tuple[str, str, str]]:
    """The standing chapters through the gate, (name, first day, last day or "" while open), by first day."""
    lines = reading.crossing(idx.by_kind(chapters.KIND), tiers)
    out = []
    for line in chapters.standing(chapters.chapter_lines(lines, retracted)):
        first, last = chapters.span(line)
        out.append((str((line.get("payload") or {}).get("name") or ""), first, last or ""))
    return out


def _chapter_of(found: Sequence[tuple[str, str, str]], day: str) -> int | None:
    """The chapter `day` is in: the later by first day when two are open on it (RFC 0036 rule 4)."""
    hit = None
    for i, (_name, first, last) in enumerate(found):
        if first <= day and (not last or day <= last):
            hit = i
    return hit


@dataclass(frozen=True)
class Flight:
    day: str
    origin: str
    destination: str
    departs: int  # minutes since the epoch
    arrives: int
    left_on: str  # the local days it left and landed on, under the record's `day_start`
    landed_on: str
    at: tuple[tuple[float, float], tuple[float, float]] | None  # the airports, when the table knows both
    lines: tuple[str, ...]

    @property
    def drawn(self) -> bool:
        return self.at is not None


def _minute(stamp: object) -> int | None:
    if not isinstance(stamp, str):
        return None
    try:
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        return None
    return int(when.timestamp() // 60)


def _flights(
    idx: Index,
    tiers: Sequence[int] | None,
    retracted: frozenset[str],
    airports: Airports,
    first: str,
    last: str,
    bounds: day_start.DayStart,
) -> list[Flight]:
    """The flights standing whose day is in `[first, last]`, through the gate, with their airports."""
    lines = [
        line
        for line in reading.crossing(idx.by_kind(flight_lines.KIND), tiers)
        if str(line["id"]) not in retracted
    ]
    out = []
    for line in flight_lines.standing(lines).values():
        payload = line.get("payload") or {}
        day = str(payload.get("date") or str(line["at"])[:10])
        departs, arrives = (
            _minute(line.get("at")),
            _minute(line.get("end") or payload.get("scheduled_arrival")),
        )
        if not first <= day <= last or departs is None or arrives is None or arrives < departs:
            continue
        codes = [_code(payload.get(end)) for end in ("from", "to")]
        found = [airports.get(c) if c else None for c in codes]
        a, b = found
        at = ((a.lat, a.lon), (b.lat, b.lon)) if a is not None and b is not None else None
        left_on = bounds.day_of(str(line["at"]))
        landed_on = bounds.day_of(str(line.get("end") or payload.get("scheduled_arrival")))
        out.append(
            Flight(
                day,
                codes[0] or "?",
                codes[1] or "?",
                departs,
                arrives,
                left_on,
                landed_on,
                at,
                (str(line["id"]),),
            )
        )
    return sorted(out, key=lambda f: f.departs)


def _code(ref: object) -> str | None:
    if not isinstance(ref, dict):
        return None
    code = ref.get("iata") or ref.get("icao")
    return str(code) if code else None


@dataclass(frozen=True)
class Passage:
    id: str
    leaves: int
    arrives: int
    route: tuple[tuple[float, float], ...]  # (lat, lon), first to last


def _passages(
    idx: Index, tiers: Sequence[int] | None, retracted: frozenset[str], first: str, last: str
) -> list[Passage]:
    """The passages standing in `[first, last]` with an arrival, through the gate, each with its route: the
    line's `geometry`, else the vessel's own points under way, else its two positioned ends."""
    out = []
    for kind in PASSAGE_KINDS:
        for line in reading.crossing(idx.by_kind(kind, first, last), tiers):
            payload = line.get("payload") or {}
            if payload.get("mode") != "passage" or str(line["id"]) in retracted:
                continue
            leaves, arrives = _minute(line.get("at")), _minute(line.get("end"))
            if leaves is None or arrives is None or arrives <= leaves:
                continue
            route = _geometry(payload.get("geometry"))
            subject = payload.get("subject")
            if not route and isinstance(subject, str):
                route = _under_way(idx, tiers, subject, str(line["at"]), str(line["end"]))
            if not route:
                ends = [payload.get(end) for end in ("from", "to")]
                route = tuple(
                    (float(e["lat"]), float(e["lon"]))
                    for e in ends
                    if isinstance(e, dict) and _number(e.get("lat")) and _number(e.get("lon"))
                )
            if len(route) >= 2:
                out.append(Passage(str(line["id"]), leaves, arrives, route))
    return sorted(out, key=lambda p: p.leaves)


def _geometry(value: object) -> tuple[tuple[float, float], ...]:
    if not isinstance(value, dict) or value.get("type") != "LineString":
        return ()
    found = []
    for pair in value.get("coordinates") or ():
        if isinstance(pair, list | tuple) and len(pair) >= 2 and _number(pair[0]) and _number(pair[1]):
            found.append((float(pair[1]), float(pair[0])))
    return tuple(found)


def _under_way(
    idx: Index, tiers: Sequence[int] | None, subject: str, leaves: str, arrives: str
) -> tuple[tuple[float, float], ...]:
    gate, args = _gate(tiers)
    rows = idx.db.execute(
        "SELECT at, lat, lon FROM lines WHERE kind = 'location' AND subject = ? AND lat IS NOT NULL"
        f" AND lon IS NOT NULL AND id NOT IN ({RETRACTED}){gate} AND day_local BETWEEN ? AND ?"
        " ORDER BY at, seq",
        (subject, *args, leaves[:10], arrives[:10]),
    ).fetchall()
    a, b = _minute(leaves), _minute(arrives)
    assert a is not None and b is not None
    return tuple((float(lat), float(lon)) for at, lat, lon in rows if a <= (_minute(at) or -1) <= b)


def _number(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def _gate(tiers: Sequence[int] | None) -> tuple[str, list[int]]:
    if tiers is None:
        return "", []
    allowed = sorted({int(t) for t in tiers}) or [-1]
    return f" AND tier IN ({','.join('?' * len(allowed))})", allowed


def _merged(
    own: list[Point], flights: Sequence[Flight], passages: Sequence[Passage], tolerance_m: float
) -> list[Point]:
    """The owner's points with the flights' airports in place of the points in the air, and each passage
    the owner's track puts them at drawn along its route where they have no point of their own under way;
    in time order."""
    out = list(own)
    for f in flights:
        if f.at is None:
            continue
        out = [p for p in out if not f.departs < p.minute < f.arrives]
        (alat, alon), (blat, blon) = f.at
        out.append(Point(alat, alon, f.departs, f.left_on, FLIGHT, f.lines[0]))
        out.append(Point(blat, blon, f.arrives, f.landed_on, FLIGHT, f.lines[0]))
    out.sort(key=lambda p: (p.minute, p.tag != FLIGHT))
    for passage in passages:
        out = _aboard(out, passage, tolerance_m)
    return out


def _aboard(points: list[Point], passage: Passage, tolerance_m: float) -> list[Point]:
    """`points` with `passage` drawn as the owner's when their own track puts them at both its ends."""
    before = [
        p for p in points if passage.leaves - AROUND.days * 1440 <= p.minute <= passage.leaves and not p.tag
    ]
    after = [
        p for p in points if passage.arrives <= p.minute <= passage.arrives + AROUND.days * 1440 and not p.tag
    ]
    if not before or not after:
        return points
    start, end = before[-1], after[0]
    if (
        distance_km(start.lat, start.lon, *passage.route[0]) > NEAR_KM
        or distance_km(end.lat, end.lon, *passage.route[-1]) > NEAR_KM
    ):
        return points
    under_way = [p for p in points if passage.leaves < p.minute < passage.arrives]
    if under_way:  # their own points under way are the line: marked sea, as they are
        return [
            Point(p.lat, p.lon, p.minute, p.day, SEA, passage.id)
            if passage.leaves < p.minute < passage.arrives
            else p
            for p in points
        ]
    route = _simplified([(lat, lon, 0) for lat, lon in passage.route], tolerance_m / 10, 10_000)
    span = max(1, len(route) - 1)
    added = [
        Point(
            lat,
            lon,
            passage.leaves + (passage.arrives - passage.leaves) * n // span,
            end.day if n == span else start.day,
            SEA,
            passage.id,
        )
        for n, (lat, lon, _m) in enumerate(route)
    ]
    merged = [*points, *added]
    merged.sort(key=lambda p: (p.minute, p.tag == ""))
    return merged


def _runs(
    points: Sequence[Point], counts: Mapping[str, int], found: Sequence[tuple[str, str, str]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The points cut into runs of one kind and one chapter (each run starting where the last ended, so
    the step between is drawn), and the gaps between them."""
    runs: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    drawn = False  # whether the point before the step is in a run already
    for a, b in itertools.pairwise(points):
        empty = _empty(a.day, b.day, counts)
        if a.tag == FLIGHT and b.tag == FLIGHT and a.group == b.group:
            kind = FLIGHT
        elif a.tag == SEA and b.tag == SEA and a.group == b.group:
            kind = SEA
        elif empty >= GAP_DAYS:
            gaps.append({"after": a.day, "before": b.day, "days": empty})
            if not drawn:  # a point with a silence on each side: a run of its own, drawn as a dot
                runs.append({"kind": SOLID, "chapter": _chapter_of(found, a.day), "points": [_json(a)]})
            current, drawn = None, False
            continue
        elif empty >= 1:
            kind = THIN
        else:
            kind = SOLID
        chapter = _chapter_of(found, b.day)
        if current is None or current["kind"] != kind or current["chapter"] != chapter or kind == FLIGHT:
            current = {"kind": kind, "chapter": chapter, "points": [_json(a)]}
            runs.append(current)
        current["points"].append(_json(b))
        drawn = True
    if points and not drawn:  # the last point, after a silence (or the only one)
        runs.append(
            {"kind": SOLID, "chapter": _chapter_of(found, points[-1].day), "points": [_json(points[-1])]}
        )
    return runs, gaps


def _empty(first: str, last: str, counts: Mapping[str, int]) -> int:
    """The days strictly between `first` and `last` that hold no location line of the owner's."""
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    between = (b - a).days - 1
    if between <= 0:
        return 0
    return sum(1 for n in range(1, between + 1) if not counts.get((a + timedelta(days=n)).isoformat()))


def _json(p: Point) -> list[Any]:
    return [round(p.lat, 5), round(p.lon, 5), p.day]


# -- the days, kept once and read by delta -----------------------------------------------------------------


def kept_days(lb: Logbook, tiers: Sequence[int] | None) -> dict[str, dict[str, Any]]:
    """Every local day the owner's track is on: how many location lines, and the day's points at the life
    and the year level ([lat, lon, minute]). From the file kept beside the built pages, read again only for
    the days a location line came to since it was kept; read whole and kept there when there is none, when a
    retraction came since, or when it was kept under another gate or day; never kept on a record that may
    keep no reading on this disk (`library_build.allowed`)."""
    allowed = library_build.allowed(lb)
    gate = library_build.gate(tiers)
    folder = library_build.folder_of(lb).parent / FOLDER
    if not allowed:  # sealed since, or `plaintext_cache` turned off: what was kept before goes too
        shutil.rmtree(folder, ignore_errors=True)
    # what the kept days were read under besides the lines: logbook.json (its zone, its day), whether the
    # record's key was at hand, the settings beside the chain, the gate and the levels (`kept.stamp`)
    levels = f"{VERSION} {LIFE_TOLERANCE_M} {LIFE_MOST} {YEAR_TOLERANCE_M} {YEAR_MOST}"
    under = kept.stamp(lb, levels, json.dumps(gate))
    path = folder / _file_name(gate, json.dumps(lb.meta.get(day_start.KEY), sort_keys=True))
    with lb.index() as idx:
        seq, struck = idx.db.execute(
            "SELECT COALESCE(MAX(seq), 0), (SELECT COUNT(*) FROM lines WHERE kind = 'retraction') FROM lines"
        ).fetchone()
        body = _load(path) if allowed else None
        if body is not None and body.get("stamp") != under:
            body = None
        if body is not None and body.get("struck") == struck and body.get("seq") == seq:
            return dict(body["days"])
        if body is not None and body.get("struck") == struck and int(body.get("seq") or 0) < seq:
            touched = [
                str(day)
                for (day,) in idx.db.execute(
                    "SELECT DISTINCT day_local FROM lines"
                    " WHERE seq > ? AND kind = 'location' AND subject IS NULL"
                    " ORDER BY day_local",
                    (int(body["seq"]),),
                ).fetchall()
            ]
            days = dict(body["days"])
            if touched:
                fresh = _days_of(_located(idx, tiers, touched))
                for day in touched:
                    if day in fresh:
                        days[day] = fresh[day]
                    else:
                        days.pop(day, None)
        else:
            days = _days_of(_located(idx, tiers))
    if allowed:
        data = {
            "version": VERSION,
            "gate": gate,
            "stamp": under,
            "day_start": lb.meta.get(day_start.KEY),
            "seq": seq,
            "struck": struck,
            "days": days,
        }
        try:
            library_build._private_folder(path.parent)
            library_build._write_private(path, json.dumps(data, separators=(",", ":")).encode("utf-8"))
        except OSError:
            pass  # a full disk or a cache folder gone: the voyage is read, and read again next time
    return days


def _load(path: Any) -> dict[str, Any] | None:
    try:
        body = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(body, dict) or body.get("version") != VERSION or not isinstance(body.get("days"), dict):
        return None
    return body


def _file_name(gate: list[int] | None, bounds: str) -> str:
    return hashlib.sha256(f"{gate}|{bounds}".encode()).hexdigest() + ".json"


def _located(
    idx: Index, tiers: Sequence[int] | None, days: Sequence[str] | None = None
) -> list[tuple[str, int, float, float]]:
    """(day, minute, lat, lon) of the owner's standing location lines with a point, through the gate, every
    day's or those of `days`; from the index's own columns, never from the files."""
    gate, args = _gate(tiers)
    base = (
        "SELECT day_local, at, lat, lon FROM lines WHERE kind = 'location' AND subject IS NULL"
        f" AND lat IS NOT NULL AND lon IS NOT NULL AND id NOT IN ({RETRACTED}){gate}"
    )
    rows: list[Any] = []
    if days is None:
        rows = idx.db.execute(base, args).fetchall()
    else:
        for n in range(0, len(days), 500):
            chunk = list(days[n : n + 500])
            rows += idx.db.execute(
                f"{base} AND day_local IN ({','.join('?' * len(chunk))})", (*args, *chunk)
            ).fetchall()
    out = []
    for day, at, lat, lon in rows:
        minute = _minute(at)
        if minute is not None and _number(lat) and _number(lon):
            out.append((str(day), minute, float(lat), float(lon)))
    return out


def _days_of(rows: Iterable[tuple[str, int, float, float]]) -> dict[str, dict[str, Any]]:
    by_day: dict[str, list[tuple[float, float, int]]] = {}
    for day, minute, lat, lon in rows:
        by_day.setdefault(day, []).append((lat, lon, minute))
    out = {}
    for day, points in by_day.items():
        points.sort(key=lambda p: p[2])
        out[day] = {
            "n": len(points),
            LIFE: _simplified(points, LIFE_TOLERANCE_M, LIFE_MOST),
            YEAR: _simplified(points, YEAR_TOLERANCE_M, YEAR_MOST),
        }
    return out


def _simplified(points: Sequence[tuple[float, float, int]], tolerance_m: float, most: int) -> list[list[Any]]:
    """`points` (lat, lon, minute) simplified to `tolerance_m` metres (Douglas-Peucker, the map renderer's),
    at most `most`, the first and the last always kept, rounded to `relive.DIGITS` decimals."""
    if len(points) > 2:
        k = math.cos(math.radians(sum(p[0] for p in points) / len(points)))
        metres = [(lon * k * 111_320.0, lat * 111_320.0) for lat, lon, _m in points]
        back: dict[tuple[float, float], tuple[float, float, int]] = {}
        for m, p in zip(metres, points, strict=True):
            back.setdefault(m, p)
        kept = [back[m] for m in svg.simplify(metres, tolerance_m) if m in back]
        if len(kept) > most:
            step = math.ceil(len(kept) / most)
            kept = [*kept[:-1:step], kept[-1]]
        points = kept
    return [[round(lat, relive.DIGITS), round(lon, relive.DIGITS), int(m)] for lat, lon, m in points]


# -- the frame and the drawing -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Frame:
    box: svg.Box
    height: int
    origin: tuple[float, float]
    scale: float

    def at(self, lat: float, lon: float) -> tuple[float, float]:
        x, y = svg.world(lon, lat)
        return (x - self.origin[0]) * self.scale, (y - self.origin[1]) * self.scale


def frame_of(data: Mapping[str, Any]) -> Frame | None:
    """The box round every point of the voyage (relive mode's, `relive.box_of`), `WIDTH` wide; None for a
    voyage with no point."""
    points = [p[:2] for run in data["runs"] for p in run["points"]]
    box = relive.box_of(points, [])
    if box is None:
        return None
    (x0, y0), (x1, y1) = svg.world(box.west, box.north), svg.world(box.east, box.south)
    scale = WIDTH / (x1 - x0)
    return Frame(box, max(1, round((y1 - y0) * scale)), (x0, y0), scale)


def drawn_on(lb: Logbook, frame: Frame, style: str | None) -> tuple[str, str | None]:
    """Where the line is drawn: on the map file (`MAP`) when one is set and holds the whole frame, unless
    the address asks for the chart; else on the chart (`CHART`) and the one sentence that says why."""
    if style == CHART:
        return CHART, None
    try:
        with PMTiles(map_file(lb.meta)) as archive:
            h = archive.header
    except (MapError, OSError, ValueError):
        return CHART, CHART_SAID
    b = frame.box
    if not (h.min_lon <= b.west and b.east <= h.max_lon and h.min_lat <= b.south and b.north <= h.max_lat):
        return CHART, OUTSIDE
    try:
        map_svg(lb, frame)
    except (MapError, OSError, ValueError):
        return CHART, TOO_WIDE
    return MAP, None


def map_svg(lb: Logbook, frame: Frame) -> str:
    """The map file under the frame, `WIDTH` pixels wide: land, water and names, no track (the page draws
    the line over it); drawn once for a file and a frame (`_drawn`). `MapError` with one sentence when it
    will not draw, as for a file whose widest zoom needs more tiles than a map reads."""
    path = map_file(lb.meta)
    st = path.stat()
    b = frame.box
    return _drawn(str(path), st.st_mtime_ns, st.st_size, (b.west, b.south, b.east, b.north))


@functools.lru_cache(maxsize=8)
def _drawn(path: str, _mtime: int, _size: int, box: tuple[float, float, float, float]) -> str:
    return svg.render(Path(path), svg.Box(*box), WIDTH).svg


def land_paths(frame: Frame) -> str:
    """Natural Earth's land (the World page's bundled table) inside the frame, as one path."""
    table = world.land()
    unit = float(table.get("scale") or 100)
    rect = (0.0, 0.0, float(WIDTH), float(frame.height))
    out = []
    for polygon in table["polygons"]:
        for ring in polygon:
            lon, lat, pts = 0, 0, []
            for n in range(0, len(ring) - 1, 2):
                lon, lat = lon + ring[n], lat + ring[n + 1]
                pts.append(frame.at(lat / unit, lon / unit))
            clipped = svg.clip_ring(pts, rect)
            if len(clipped) < 3:
                continue
            kept = svg.simplify([*clipped, clipped[0]], LAND_TOLERANCE)
            if len(kept) < 4:
                continue
            out.append("M" + " ".join(f"{x:.1f},{y:.1f}" for x, y in kept[:-1]) + "Z")
    return f'<path class="land" d="{"".join(out)}"/>' if out else ""


# -- the page -----------------------------------------------------------------------------------------------

STYLE = """
.voyage .chart{position:relative;width:100%;max-width:60rem;margin:.6rem 0;border:1px solid var(--line);
border-radius:16px;overflow:hidden;background:var(--paper,#fbfaf6)}
.voyage img.map{display:block;width:100%;max-width:100%;height:auto}
.voyage svg.over{position:absolute;inset:0}
.voyage svg{display:block;width:100%;max-width:100%;height:auto}
.voyage .land{fill:var(--land,#efe9da);stroke:var(--line,#ccc);stroke-width:.6}
.voyage .run{fill:none;stroke:var(--ink,#222);stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.voyage .run.thin{stroke-dasharray:1 5;stroke-width:2.6}
.voyage .run.sea{stroke-width:2.4}
.voyage .run.flight{stroke-dasharray:6 5;stroke-width:1.6;opacity:.85}
.voyage .run.c0{stroke:#2f5d7c}.voyage .run.c1{stroke:#b5582c}.voyage .run.c2{stroke:#3d7d4f}
.voyage .run.c3{stroke:#7a4f9a}.voyage .run.c4{stroke:#a6842a}.voyage .run.c5{stroke:#a03a5c}
.voyage .run.later{opacity:.18}
.voyage .gap{fill:none;stroke:var(--muted,#777);stroke-width:1.4}
.voyage .you{fill:#c0392b;stroke:#fff;stroke-width:1.5}
.voyage .you.off{display:none}
.voyage .when{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem .8rem;margin:.4rem 0}
.voyage .when input{flex:1 1 12rem;min-width:0;max-width:100%}
.voyage .when output{font-variant-numeric:tabular-nums}
.voyage ul.years a,.voyage .when a,.voyage .when button{display:inline-flex;align-items:center;
min-height:44px;
min-width:44px}
.voyage ul.key,.voyage ul.years{list-style:none;padding:0;margin:.3rem 0;display:flex;flex-wrap:wrap;
gap:.3rem 1rem}
.voyage ul.key i{display:inline-block;width:1.4rem;height:0;border-top:3px solid currentColor;
vertical-align:middle;margin-right:.35rem}
.voyage ul.key i.thin{border-top-style:dotted}.voyage ul.key i.flight{border-top-style:dashed}
.voyage .k0{color:#2f5d7c}.voyage .k1{color:#b5582c}.voyage .k2{color:#3d7d4f}.voyage .k3{color:#7a4f9a}
.voyage .k4{color:#a6842a}.voyage .k5{color:#a03a5c}
@media (prefers-color-scheme:dark){.voyage .run{stroke:#e8e4da}.voyage .land{fill:#2b2d2a;stroke:#4a4d47}}
"""

#: the voyage's slider, play and click, named in its policy by hash (`serve.VOYAGE_CSP`). The slider moves
#: through the days: what came after the month it is in is lightened, and a dot stands at the last point on
#: or before its day; play runs the voyage in about twenty seconds; a click opens the nearest point's day.
#: It fetches nothing and writes nothing; without it the line is drawn whole, and each year is a link.
SCRIPT = """
(function(){
var el=document.getElementById("voyage-data"),svg=document.getElementById("voyage");
if(!el||!svg)return;var d=JSON.parse(el.textContent),p=d.p,base=Date.parse(d.first+"T00:00:00Z");
var box=document.querySelector(".voyage .when"),range=document.getElementById("when"),
out=document.getElementById("when-said"),open=document.getElementById("when-day"),
play=document.getElementById("play"),you=document.getElementById("you"),runs=svg.querySelectorAll("[data-m]");
function day(n){return new Date(base+n*864e5).toISOString().slice(0,10);}
function month(s){return (+s.slice(0,4))*12+(+s.slice(5,7))-1;}
function show(n){var s=day(n),m=month(s),i,best=-1;
for(i=0;i<runs.length;i++)runs[i].classList.toggle("later",+runs[i].getAttribute("data-m")>m);
for(i=0;i<p.length;i+=3){if(p[i+2]<=n)best=i;else break;}
if(best<0)you.classList.add("off");else{you.classList.remove("off");
you.setAttribute("cx",p[best]/10);you.setAttribute("cy",p[best+1]/10);}
out.textContent=s;open.setAttribute("href",d.day+s);}
var timer=null;function stop(){if(timer){clearInterval(timer);timer=null;play.textContent="Play";}}
play.addEventListener("click",function(){if(timer){stop();return;}
var n=+range.value>=+range.max?0:+range.value,step=Math.max(1,Math.ceil(+range.max/400));
play.textContent="Pause";timer=setInterval(function(){n=Math.min(+range.max,n+step);range.value=n;show(n);
if(n>=+range.max)stop();},50);});
range.addEventListener("input",function(){stop();show(+range.value);});
svg.addEventListener("click",function(e){var m=svg.getScreenCTM();if(!m)return;
var q=svg.createSVGPoint();q.x=e.clientX;q.y=e.clientY;q=q.matrixTransform(m.inverse());
var best=-1,far=Infinity,i,dx,dy;for(i=0;i<p.length;i+=3){dx=p[i]/10-q.x;dy=p[i+1]/10-q.y;
if(dx*dx+dy*dy<far){far=dx*dx+dy*dy;best=i;}}
var reach=18/Math.max(m.a,.01);if(best>=0&&far<=reach*reach)location.assign(d.day+day(p[best+2]));});
box.hidden=false;show(+range.value);
})();
"""


def page(site: Site, params: Mapping[str, str], data: Mapping[str, Any]) -> str:
    """`/life/voyage`: the line on the map file or the chart, the slider and play (with the script), the
    key of its kinds and chapters, the gaps, and each year a link."""
    at = params.get("at") or None
    if at is not None:
        date.fromisoformat(at)  # a ValueError, a 400, for a moment that is no day
    year = data["year"]
    title = f"The voyage, {year}" if year else "The voyage"
    here = PATH + (f"?year={year}" if year else "")
    parts = ['<div class="voyage">\n', f"<h1>{escape(title)}</h1>\n"]
    if data["first"] is None:
        parts.append(f'<p class="empty">{escape(NOWHERE)}</p>\n</div>\n')
        return doors.page(site, doors.LIFE, title, "".join(parts), style_=STYLE)
    frame = frame_of(data)
    if frame is None:  # a year of the voyage with no point in it, so far
        parts.append(f'<p class="empty">Nothing places you in {escape(str(year))}.</p>\n')
        parts += [_years(site, data, here), "</div>\n"]
        return doors.page(site, doors.LIFE, title, "".join(parts), style_=STYLE)
    first = data["runs"][0]["points"][0][2]
    last = data["last"] if not year else min(data["last"], f"{year}-12-31")
    total = (date.fromisoformat(last) - date.fromisoformat(first)).days
    moment = at if at is not None and first <= at <= last else None
    parts.append(
        f'<p class="mute"><span class="dates">{escape(first)}</span> to '
        f'<span class="dates">{escape(last)}</span>'
        "</p>\n"
    )
    drawn, said = drawn_on(site.lb, frame, params.get("style"))
    if said:
        parts.append(f'<p class="mute">{escape(said)}</p>\n')
    svg_body, points = _drawing(data, frame, moment)
    parts.append('<div class="chart">')
    if drawn == MAP and not site.static:
        src = site.href(f"{MAP_PATH}?year={year}" if year else MAP_PATH) or ""
        parts.append(f'<img class="map" src="{escape(src)}" alt="the map under the voyage">')
        land = ""
    else:
        land = land_paths(frame)
    parts.append(
        f'<svg id="voyage"{' class="over"' if not land else ""} viewBox="0 0 {WIDTH} {frame.height}"'
        f' role="img" aria-label="{escape(title)}">'
        f"{land}{svg_body}</svg></div>\n"
    )
    value = (date.fromisoformat(moment) - date.fromisoformat(first)).days if moment else total
    shown = moment or last
    if not site.static:
        # the slider's link takes its day from the script, which shows the slider: the page built ahead links
        # to no Day of its own (today's is live, and a link to it would keep a Day the build never renews)
        parts.append(
            '<div class="when" hidden><button id="play" type="button">Play</button>'
            f'<input id="when" type="range" min="0" max="{total}" value="{value}"'
            ' aria-label="the day the voyage is at">'
            f'<output id="when-said">{escape(shown)}</output>'
            '<a id="when-day">open the day</a></div>\n'
        )
    if moment is not None:
        parts.append(f"<p>{_link(site, f'open {moment}', f'/day/{moment}')}</p>\n")
    parts.append(_key(data))
    parts.append(_years(site, data, here))
    parts.append(_gaps(data))
    parts.append("</div>\n")
    blob = {"first": first, "day": "/day/", "p": points}
    parts.append(f'<script type="application/json" id="voyage-data">{_script_json(blob)}</script>\n')
    return doors.page(
        site, doors.LIFE, title, "".join(parts), style_=STYLE, script=None if site.static else SCRIPT
    )


def _link(site: Site, text: str, path: str) -> str:
    href = site.href(path)
    return escape(text) if href is None else f'<a href="{escape(href)}">{escape(text)}</a>'


def _script_json(value: Any) -> str:
    """JSON a browser never runs, safe inside `<script type="application/json">`."""
    text = json.dumps(value, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _drawing(data: Mapping[str, Any], frame: Frame, moment: str | None) -> tuple[str, list[int]]:
    """The runs as paths, one a month and a kind, simplified to the drawing (`PIXEL_TOLERANCE`), flights as
    arcs; each gap's two ends as rings; the dot the slider moves. And every drawn point as x, y (tenths)
    and its day from the first, for the script."""
    first = date.fromisoformat(data["runs"][0]["points"][0][2])
    later = None if moment is None else _month(moment)
    out: list[str] = []
    flat: list[int] = []
    for run in data["runs"]:
        kind, chapter = run["kind"], run["chapter"]
        cls = f"run {kind}" + ("" if chapter is None else f" c{chapter % COLOURS}")
        for month, pts in _by_month(run["points"]):
            xy = [frame.at(float(p[0]), float(p[1])) for p in pts]
            faded = " later" if later is not None and month > later else ""
            if kind == FLIGHT and len(xy) == 2:
                (ax, ay), (bx, by) = xy
                mx, my = (ax + bx) / 2, (ay + by) / 2
                lift = 0.25 * math.hypot(bx - ax, by - ay)
                d = f"M{ax:.1f},{ay:.1f} Q{mx:.1f},{my - lift:.1f} {bx:.1f},{by:.1f}"
                kept = list(range(len(xy)))
            else:
                kept = _kept(xy)
                if len(kept) < 2:
                    if len(kept) == 1:
                        x, y = xy[kept[0]]
                        d = f"M{x:.1f},{y:.1f}h0"
                    else:
                        continue
                else:
                    d = "M" + " ".join(f"{xy[i][0]:.1f},{xy[i][1]:.1f}" for i in kept)
            out.append(f'<path class="{cls}{faded}" data-m="{month}" d="{d}"/>')
            for i in kept:
                x, y = xy[i]
                flat += [round(x * 10), round(y * 10), (date.fromisoformat(pts[i][2]) - first).days]
    ends = {(g["after"], g["before"]) for g in data["gaps"]}
    rings: dict[str, None] = {}  # an end of two silences, a point between them, is ringed once
    for a, b in _gap_ends(data, ends):
        for lat, lon in (a, b):
            x, y = frame.at(lat, lon)
            rings[f'<circle class="gap" cx="{x:.1f}" cy="{y:.1f}" r="4"/>'] = None
    out.append("".join(rings))
    out.append('<circle id="you" class="you off" cx="0" cy="0" r="5"/>')
    # time order for the script's slider (a step's points may repeat at a run's start)
    order = sorted(range(0, len(flat), 3), key=lambda i: flat[i + 2])
    flat = [v for i in order for v in flat[i : i + 3]]
    return "".join(out), flat


def _month(day: str) -> int:
    return int(day[:4]) * 12 + int(day[5:7]) - 1


def _by_month(points: Sequence[Sequence[Any]]) -> list[tuple[int, list[Sequence[Any]]]]:
    """A run cut where its month changes, each piece starting where the last ended."""
    out: list[tuple[int, list[Sequence[Any]]]] = []
    for p in points:
        m = _month(str(p[2]))
        if out and out[-1][0] == m:
            out[-1][1].append(p)
        elif out:
            out.append((m, [out[-1][1][-1], p]))
        else:
            out.append((m, [p]))
    return out


def _kept(xy: Sequence[tuple[float, float]]) -> list[int]:
    """The indexes of `xy` kept by Douglas-Peucker at `PIXEL_TOLERANCE`, first and last always."""
    if len(xy) <= 2:
        return list(range(len(xy)))
    index: dict[tuple[float, float], int] = {}
    for i, p in enumerate(xy):
        index.setdefault(p, i)
    kept = sorted(
        {index[p] for p in svg.simplify(list(xy), PIXEL_TOLERANCE) if p in index} | {0, len(xy) - 1}
    )
    return kept


def _gap_ends(
    data: Mapping[str, Any], ends: set[tuple[str, str]]
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The last point before each gap and the first after it, each end once."""
    points = [p for run in data["runs"] for p in run["points"]]
    out: dict[tuple[tuple[float, float], tuple[float, float]], None] = {}
    for a, b in itertools.pairwise(points):
        if (a[2], b[2]) in ends:
            out[((float(a[0]), float(a[1])), (float(b[0]), float(b[1])))] = None
    return list(out)


def _key(data: Mapping[str, Any]) -> str:
    items = [
        '<li><i class="solid"></i>day by day</li>',
        '<li><i class="thin"></i>a day or more unplaced</li>',
        '<li><i class="flight"></i>a flight</li>',
        "<li>○ a silence of a week or more</li>",
    ]
    for c in data["chapters"]:
        span = f"from {c['from']}" + (f" to {c['to']}" if c["to"] else "")
        items.append(
            f'<li class="k{int(c["i"]) % COLOURS}"><i></i>{escape(c["name"])} '
            f'<small class="mute">{escape(span)}</small></li>'
        )
    return f'<ul class="key" aria-label="the key">{"".join(items)}</ul>\n'


def _years(site: Site, data: Mapping[str, Any], here: str) -> str:
    links = [_link(site, "the whole life", PATH)] if data["year"] else []
    links += [_link(site, y, f"{PATH}?year={y}") for y in data["years"] if y != data["year"]]
    items = "".join(f"<li>{link}</li>" for link in links)
    return f'<h2>Years</h2>\n<ul class="years">{items}</ul>\n'


def _gaps(data: Mapping[str, Any]) -> str:
    gaps = data["gaps"]
    if not gaps:
        return ""
    longest = sorted(gaps, key=lambda g: -int(g["days"]))[:5]
    rows = "".join(
        f'<li>between <span class="dates">{escape(g["after"])}</span> and '
        f'<span class="dates">{escape(g["before"])}</span>, the record is silent</li>'
        for g in sorted(longest, key=lambda g: g["after"])
    )
    return f"<h2>Silences</h2>\n<ul>{rows}</ul>\n"
