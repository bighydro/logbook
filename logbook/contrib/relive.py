"""Relive mode: one journey played back a day at a time (`/journeys/FIRST/LAST/relive?day=`, its JSON
twin at `/journeys/FIRST/LAST/relive.json?day=`). A reader over lines the record already holds: no new
line, no new setting, nothing fetched, and nothing written to the record.

**A day** of the journey (its first day to its return day, as the Journeys page counts them) is:

- **the track**: the owner's location lines of the day, simplified (Douglas-Peucker, `TOLERANCE_M`
  metres, at most `MOST_POINTS` points), drawn on the map file by the map renderer (`map.svg.render`,
  the points as its `trail`) when the whole journey lies inside the file's bounds, else on a plain
  canvas, said in one sentence (`NO_MAP_FILE` or `OUTSIDE`);
- **the photos**: the `photo/v1` lines standing on the day, in chain order, numbered; each one with a
  position a numbered pin on the map where it was taken; `drawn` when this machine holds pixels a
  browser draws (`day_photos.stored`), the page then showing it from `/photo/ID`, loaded with its day;
  `starred` as the Day shows it (`stars.standing`);
- **the people**: the canonical people confirmed at the day's stays and, apart, the ones only
  proposed (`trips.companions`, as the Trip reads them for the journey whole);
- **the draft**: the day's standing draft (`drafts.for_day`, under the `dream` entry today), a model's
  pencil, never the owner's word; or the row that says the entry no longer allows it.

**The track is simplified once.** The first time a journey's relive page is read, every day's track is
simplified and kept in one file beside the Library's built pages (`<cache dir>/logbook/<owner_id>/
relive/`, RFC 0047 §8): never in the record's folder, never in the record's state, 0600, named by the
SHA-256 of the journey's id and the gate, and holding the head it was read at; a later head reads it
again. A record that may keep no reading on this disk (`library_build.allowed`) keeps none, and
simplifies again each time.

The page is `serve.Site.page_relive`; the only acts on it are the star on a photo (`/star`, which
returns here) and the journey's name, on the journey's own page."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Collection, Mapping, Sequence
from datetime import date, timedelta
from typing import Any

from ..core import drafts, keepers, present, reading, stars, trips
from ..core.flights import Airports
from ..core.reading import Reading
from ..core.store import Logbook, retractions
from . import day_photos, journeys, library_build, trip_page
from .map import MapError, map_file, svg
from .map.pmtiles import PMTiles

READER = "relive"
FOLDER = "relive"  # beside `library/` in the cache folder
VERSION = 1  # of the kept file: a file of another version is simplified again
MAP, CANVAS = "map", "canvas"
OUTSIDE = "This journey lies outside the map file, so its track is drawn on a plain canvas."
NOWHERE = "Nothing places you on this day, so there is no track to draw."
TOLERANCE_M = 25.0  # how far a simplified track may stray from the points it was made from
MOST_POINTS = 300  # a day's track at most; past it, every n-th point of the simplified one
WIDTH = 390  # the map's width in pixels: a phone's, as `lab map render` draws by default
PAD = 0.15  # the margin round a day's points, each side
TALLEST, WIDEST = 1.25, 0.5  # a day's map, height over width: never taller or flatter than this
LOCATION, PHOTO = "location", "photo"
DIGITS = 5  # a kept point's decimals: about a metre


# -- the journey -----------------------------------------------------------------------------------------


def located(
    lb: Logbook, ref: str, airports: Airports | None = None, tiers: Sequence[int] | None = None
) -> tuple[Reading, trips.Trip]:
    """The journey `ref` names (`trip:FIRST:LAST`, or any day of it) and the reading it was found in
    (`trip_page.locate`). `ValueError` when there is none."""
    return trip_page.locate(lb, trip_page.parse_ref(ref), airports or Airports.load(), tiers)


def days_of(trip: trips.Trip) -> list[str]:
    """The journey's days, its first to its return day."""
    first, last = date.fromisoformat(trip.start), date.fromisoformat(trip.until)
    return [(first + timedelta(days=n)).isoformat() for n in range((last - first).days + 1)]


def read(
    lb: Logbook,
    ref: str,
    day: str | None = None,
    airports: Airports | None = None,
    tiers: Sequence[int] | None = None,
    *,
    found: tuple[Reading, trips.Trip] | None = None,
    with_: tuple[Mapping[str, str], Collection[str]] | None = None,
) -> dict[str, Any]:
    """One day of the journey `ref` (its first when `day` is None) as one JSON-ready object: the
    journey (id, bounds, name, its days), where its track is drawn (`map`), and the day (`day`): its
    place among the days, its track, photos, people and draft. `found` is the journey as `located`
    gave it, for a caller that keeps it. With `with_`, a person (`{"id", "name"}`) and the days you were
    together (the person page's, `together.days_with`), the journey from their side: only those of its
    days, and `with` names them. `ValueError` for no journey there, a day not one of its days, or a
    person with
    you on none of them. Nothing is written to the record."""
    rd, trip = found or located(lb, ref, airports, tiers)
    days = days_of(trip)
    person = None
    if with_ is not None:
        person = {"id": str(with_[0]["id"]), "name": str(with_[0]["name"])}
        days = [d for d in days if d in set(with_[1])]
        if not days:
            raise ValueError(f"you were together on no day of {trip.id}")
    day = day or days[0]
    if day not in days:
        raise ValueError(f"{day} is not a day of {trip.id} you can relive here")
    n = days.index(day)
    tracks = kept_tracks(lb, rd, trip, tiers)
    with lb.index() as idx:
        retracted = frozenset(retractions(idx.retractions()))
        named = journeys.names_in(
            reading.crossing(idx.by_kind("note", trip.start, trip.until), tiers), retracted
        )
        marked = [*idx.by_kind(stars.KIND), *idx.by_kind(keepers.KIND)]  # a photo's star is a keeper
        marks = stars.standing(reading.crossing(marked, tiers), retracted)
        draft, withheld = drafts.for_day(idx, day, tiers, drafts.allowed(lb.root))
    name = journeys.name_of(trip, named, rd.day_start)
    starred = {s.line for s in marks.values()}
    photos = photos_of(lb, rd, day, starred)
    track = tracks.get(day, {"points": [], "lines": 0})
    return {
        "reader": READER,
        "id": trip.id,
        "start": trip.start,
        "end": trip.end,
        "until": trip.until,
        "name": None if name is None else name.to_json(),
        "days": days,
        "with": person,
        "map": frame(lb, tracks, rd, trip),
        "day": {
            "day": day,
            "n": n + 1,
            "of": len(days),
            "previous": days[n - 1] if n else None,
            "next": days[n + 1] if n + 1 < len(days) else None,
            "track": track,
            "box": _box_json(box_of(track["points"], photos)),
            "photos": photos,
            "people": people_of(rd, day),
            "draft": draft,
            "draft_withheld": withheld,
        },
    }


# -- the day's parts -------------------------------------------------------------------------------------


def photos_of(lb: Logbook, rd: Reading, day: str, starred: set[str]) -> list[dict[str, Any]]:
    """The photo lines standing on `day`, in chain order, numbered: where each was taken when it says,
    whether this machine holds pixels a browser draws, whether it is starred."""
    out: list[dict[str, Any]] = []
    for line in rd.of_kind(PHOTO):
        if rd.day_of(line) != day:
            continue
        payload = line.get("payload") or {}
        lat, lon = _coordinate(payload.get("lat")), _coordinate(payload.get("lon"))
        placed = lat is not None and lon is not None
        out.append(
            {
                "id": str(line["id"]),
                "n": len(out) + 1,
                "at": str(line["at"]),
                "name": str(payload.get("file_name") or "a photo"),
                "lat": lat if placed else None,
                "lon": lon if placed else None,
                "drawn": bool(day_photos.stored(lb, line)),
                "starred": str(line["id"]) in starred,
            }
        )
    return out


def people_of(rd: Reading, day: str) -> dict[str, list[dict[str, Any]]]:
    """The canonical people confirmed at the day's stays and, apart, those only proposed there."""
    visited = trips.visited_stays(rd, day, day)

    def listed(status: str) -> list[dict[str, Any]]:
        return [
            {"id": c.person, "name": c.name, "lines": list(c.lines)}
            for c in trips.companions(visited, rd, status)
            if c.person is not None
        ]

    return {"confirmed": listed(present.CONFIRMED), "proposed": listed(present.PROPOSED)}


def _coordinate(v: object) -> float | None:
    return float(v) if isinstance(v, int | float) and _number(v) else None


def _number(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


# -- the track, simplified once --------------------------------------------------------------------------


def tracks_of(rd: Reading, trip: trips.Trip) -> dict[str, dict[str, Any]]:
    """Every day's track: the owner's location lines of the day (no subject: an asset's or another
    person's track is not the owner's), in time order, simplified (`simplified`)."""
    by_day: dict[str, list[tuple[str, float, float]]] = {d: [] for d in days_of(trip)}
    for line in rd.of_kind(LOCATION):
        payload = line.get("payload") or {}
        if payload.get("subject") or not (_number(payload.get("lat")) and _number(payload.get("lon"))):
            continue
        found = by_day.get(rd.day_of(line))
        if found is not None:
            found.append((str(line["at"]), float(payload["lat"]), float(payload["lon"])))
    out = {}
    for day, points in by_day.items():
        points.sort()
        out[day] = {"points": simplified([(lat, lon) for _at, lat, lon in points]), "lines": len(points)}
    return out


def simplified(points: Sequence[tuple[float, float]]) -> list[list[float]]:
    """`points` (lat, lon) simplified to `TOLERANCE_M` metres (Douglas-Peucker, the map renderer's), at
    most `MOST_POINTS`, rounded to `DIGITS` decimals."""
    if len(points) < 3:
        return [[round(lat, DIGITS), round(lon, DIGITS)] for lat, lon in points]
    k = math.cos(math.radians(sum(lat for lat, _ in points) / len(points)))
    metres = [(lon * k * 111_320.0, lat * 111_320.0) for lat, lon in points]
    kept = svg.simplify(metres, TOLERANCE_M)
    back = dict(zip(metres, points, strict=True))
    out = [back[p] for p in kept if p in back]
    if len(out) > MOST_POINTS:
        step = math.ceil(len(out) / MOST_POINTS)
        out = [*out[:-1:step], out[-1]]
    return [[round(lat, DIGITS), round(lon, DIGITS)] for lat, lon in out]


def kept_tracks(
    lb: Logbook, rd: Reading, trip: trips.Trip, tiers: Sequence[int] | None = None
) -> dict[str, dict[str, Any]]:
    """The journey's tracks from the file kept beside the built pages when it was read at this head,
    else simplified now (`tracks_of`) and kept there, when the record may keep a reading on this disk."""
    head = str(lb.meta.get("head") or "")
    allowed = library_build.allowed(lb)
    path = library_build.folder_of(lb).parent / FOLDER / _file_name(trip.id, tiers)
    if allowed:
        try:
            body = json.loads(path.read_bytes())
            if body.get("version") == VERSION and body.get("head") == head and body.get("trip") == trip.id:
                return dict(body["days"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    found = tracks_of(rd, trip)
    if allowed:
        data = {
            "version": VERSION,
            "trip": trip.id,
            "head": head,
            "tiers": library_build.gate(tiers),
            "days": found,
        }
        try:
            library_build._private_folder(path.parent)
            library_build._write_private(path, json.dumps(data, separators=(",", ":")).encode("utf-8"))
        except OSError:
            pass  # a full disk or a cache folder gone: the page is read, and simplified again next time
    return found


def _file_name(trip_id: str, tiers: Sequence[int] | None) -> str:
    return hashlib.sha256(f"{trip_id}|{library_build.gate(tiers)}".encode()).hexdigest() + ".json"


# -- where it is drawn -----------------------------------------------------------------------------------


def frame(
    lb: Logbook, tracks: Mapping[str, Mapping[str, Any]], rd: Reading, trip: trips.Trip
) -> dict[str, Any]:
    """Where the journey's track is drawn: on the map file (`MAP`) when one is set and every point of
    the journey, its track's and its photos', lies inside the file's bounds; else on a plain canvas
    (`CANVAS`), with the one sentence that says why."""
    try:
        path = map_file(lb.meta)
        with PMTiles(path) as archive:
            h = archive.header
    except (MapError, OSError, ValueError) as e:
        return {"drawn": CANVAS, "said": str(e)}
    points = [p for t in tracks.values() for p in t["points"]]
    for line in rd.of_kind(PHOTO):
        payload = line.get("payload") or {}
        if (
            trip.start <= rd.day_of(line) <= trip.until
            and _number(payload.get("lat"))
            and _number(payload.get("lon"))
        ):
            points.append([float(payload["lat"]), float(payload["lon"])])
    bounded = h.max_lon > h.min_lon and h.max_lat > h.min_lat
    inside = all(h.min_lat <= lat <= h.max_lat and h.min_lon <= lon <= h.max_lon for lat, lon in points)
    if bounded and not inside:
        return {"drawn": CANVAS, "said": OUTSIDE}
    return {"drawn": MAP, "said": None}


def box_of(points: Sequence[Sequence[float]], photos: Sequence[Mapping[str, Any]]) -> svg.Box | None:
    """The box round the day's track and its photos' positions, `PAD` each side and 400 m across at
    least, widened so the map is never taller than `TALLEST` or flatter than `WIDEST` (height over
    width); None for a day with neither."""
    at = [(float(p[0]), float(p[1])) for p in points]
    at += [(float(p["lat"]), float(p["lon"])) for p in photos if p["lat"] is not None]
    if not at:
        return None
    box = svg.Box.around(svg.Track(tuple(svg.Stop((), lat, lon) for lat, lon in at)), PAD)
    (x0, y0), (x1, y1) = svg.world(box.west, box.north), svg.world(box.east, box.south)
    w, h = x1 - x0, y1 - y0
    if h > w * TALLEST:
        grow = (h / TALLEST - w) / 2
        x0, x1 = x0 - grow, x1 + grow
    elif h < w * WIDEST:
        grow = (w * WIDEST - h) / 2
        y0, y1 = y0 - grow, y1 + grow
    west, north = _degrees(x0, y0)
    east, south = _degrees(x1, y1)
    return svg.Box(max(-180.0, west), max(-svg.MAX_LAT, south), min(180.0, east), min(svg.MAX_LAT, north))


def _degrees(x: float, y: float) -> tuple[float, float]:
    """Web Mercator's 0-to-1 back to (lon, lat)."""
    return x * 360.0 - 180.0, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y))))


def _box_json(box: svg.Box | None) -> list[float] | None:
    return None if box is None else [round(v, 6) for v in (box.west, box.south, box.east, box.north)]


def _track(day: Mapping[str, Any]) -> svg.Track:
    """The day's track for the renderer: the photos with a position as its numbered pins, the
    simplified points as its trail."""
    pins = tuple(
        svg.Stop((int(p["n"]),), float(p["lat"]), float(p["lon"]))
        for p in day["photos"]
        if p["lat"] is not None
    )
    return svg.Track(pins, (), tuple((float(lat), float(lon)) for lat, lon in day["track"]["points"]))


def map_of(lb: Logbook, day: Mapping[str, Any]) -> str:
    """The day's map from the map file, `WIDTH` pixels wide: its track and its photos' pins on it.
    `MapError` with one sentence when there is no file, nothing to draw or a box it will not draw."""
    box = day.get("box")
    if box is None:
        raise MapError(NOWHERE)
    return svg.render(map_file(lb.meta), svg.Box(*box), WIDTH, _track(day)).svg


def canvas_of(day: Mapping[str, Any]) -> str:
    """The day's track and its photos' pins on a plain canvas, drawn here in the Day's plain style
    (`svg.track`): Web Mercator over the day's box, `WIDTH` wide. Empty for a day with nothing to draw."""
    box = day.get("box")
    if box is None:
        return ""
    west, south, east, north = box
    (x0, y0), (x1, y1) = svg.world(west, north), svg.world(east, south)
    scale = WIDTH / (x1 - x0)
    height = max(1, round((y1 - y0) * scale))

    def at(lat: float, lon: float) -> tuple[float, float]:
        x, y = svg.world(lon, lat)
        return (x - x0) * scale, (y - y0) * scale

    out = [
        f'<svg class="track canvas" viewBox="0 0 {WIDTH} {height}" role="img"'
        ' aria-label="the day\'s track on a plain canvas">'
    ]
    points = [at(float(lat), float(lon)) for lat, lon in day["track"]["points"]]
    if len(points) > 1:
        d = "M" + " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        out.append(f'<path d="{d}" style="fill:none;stroke:var(--pencil-rule);stroke-width:2"/>')
    for p in day["photos"]:
        if p["lat"] is None:
            continue
        x, y = at(float(p["lat"]), float(p["lon"]))
        anchor, tx = ("end", x - 8) if x > WIDTH * 0.7 else ("start", x + 8)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5"/>')
        out.append(f'<text x="{tx:.1f}" y="{y + 4:.1f}" text-anchor="{anchor}">{int(p["n"])}</text>')
    out.append("</svg>\n")
    return "".join(out)


# -- the page's one script -------------------------------------------------------------------------------

#: the relive page's keys and swipe, named in its policy by hash (`serve.RELIVE_CSP`): the right arrow or
#: a swipe to the left follows the page's own link to the next day, the left arrow or a swipe to the right
#: the link to the day before. It fetches nothing and writes nothing; without it the links do the same.
SCRIPT = """
(function(){
function go(rel){var a=document.querySelector('a[rel="'+rel+'"]');
if(a)location.assign(a.getAttribute("href"));}
document.addEventListener("keydown",function(e){
var t=e.target,tag=t&&t.tagName;
if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
if(tag==="INPUT"||tag==="TEXTAREA"||tag==="SELECT")return;
if(e.key==="ArrowRight"){e.preventDefault();go("next");}
else if(e.key==="ArrowLeft"){e.preventDefault();go("prev");}
});
var x=null,y=null;
document.addEventListener("touchstart",function(e){
if(e.touches.length!==1){x=null;return;}x=e.touches[0].clientX;y=e.touches[0].clientY;},{passive:true});
document.addEventListener("touchend",function(e){
if(x===null)return;var t=e.changedTouches[0],dx=t.clientX-x,dy=t.clientY-y;x=null;
if(Math.abs(dx)>60&&Math.abs(dx)>2*Math.abs(dy))go(dx<0?"next":"prev");},{passive:true});
})();
"""
