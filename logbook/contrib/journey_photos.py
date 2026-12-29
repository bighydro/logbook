"""The photo review of a journey: `/journeys/FIRST/LAST/photos`, its JSON twin at `photos.json`.

A trip's hundreds of photos become a story in five steps, two of them the owner's: the photos are
gathered, sorted into moments, and `MOST` of them suggested first, more for the asking; the owner
**chooses** (*Keep*, *Not this one*) and **tells** (a sentence on a photo, what the trip taught them).
FIRST and LAST are a journey's bounds or any two days, so a trip the record runs together with the next
one, or a year away, is reviewed a stretch at a time.

**One photo, once.** The same photo reaches the record from more than one library: lines with the same
file name and instants at most a second apart are one photo (RFC 0002's merge rule, as amended). Two
libraries may turn, resize or convert it, so between them the extension, the width and the height may
differ; within one library they may not. Two content hashes that differ never fold. The fold is a union:
kept, passed over, told or marked a favourite on either line is so for the photo.

**Set aside**, counted and never suggested: videos, screenshots, received files and photos the owner hid
in their library. One the owner starred is kept whatever it is.

**A moment** is a run of photos of one day with no pause over `PAUSE` and no step over `STEP_KM`. Its
size is its **bursts**, not its photos: shots at most `BURST` after the one before are one, so thirty
frames of one sunset weigh as one picture.

**The suggestion** is a rule, never a model: a day's largest moment before its second, each week of the
stretch in turn, then the largest; one photo a moment, a favourite first, then a camera's photo, one with
people on it, the one nearest the moment's middle. The rule can't tell a shelf in a shop from a dinner,
so `OPEN` others of the moment, from other bursts first, stand beside each suggestion. Only a photo this
machine can draw is suggested. *Not this one* offers another of the moment; after `ASKED` of them the
moment gives way.

**No limit.** The suggestions go on for as long as a moment has a photo to offer, and each day's own page
(`?day=`) shows every photo of it, moment by moment, the ones set aside at its foot.

**With an album** (`photo_library`, a shelf for these days) the marks are the photo library's own, two of
them and each without the other: *In the album*, this trip's, and *Favourite*, one to show to anyone. The
page shows them as the library last said, with the owner's marks not told yet, and opens no socket:
`immich_marks` tells it. A photo starred, a favourite, or in another of the owner's albums is where the
choice starts (*Already marked*), and stands first in its moment. The story is the album. Without a shelf
*Keep* is all there is, as below.

**What is written.** *Keep* is the photo's star (`stars.star`, a `memory` keeper), *Take it out* the
star taken back, and *Not this one* the photo review's bookkeeping (`day_photos.pass_over`). The owner's words
are `note/v1` lines through `notes.write` (tier 2, `manual`), never the star's note, which travels at the
photo's tier: `caption` on a photo, dated at the photo, its line under `extra.photo`; `lesson` on a
stretch, dated in it, its days under `extra.from` and `extra.to`. New words supersede, blank words
retract. A person on a photo is the library's guess and is shown as one.

Only a page that reads every tier offers the review (`offered`), as with signing a journey."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html import escape
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from ..core import day_start, faces, keepers, notes, previews, resolve, stars, stays
from ..core.chain import Line, is_sealed
from ..core.store import RETRACTION, HeadMoved, Logbook, now_utc, retractions
from . import day_photos, journey_sign, journeys, photo_library, progress

if TYPE_CHECKING:
    from .serve import Site

READER = "journey-photos"
POST = "/journeys/photos"  # the page's own form (`serve.JOURNEY_PHOTOS_PATH`)
OF = "/journeys/photos/of"  # any two days: the form that names them, `?from=&to=` a redirect to their review
PATH = re.compile(r"^/journeys/([0-9]{4}-[0-9]{2}-[0-9]{2})/([0-9]{4}-[0-9]{2}-[0-9]{2})/photos$")
TWIN = re.compile(r"^/journeys/([0-9]{4}-[0-9]{2}-[0-9]{2})/([0-9]{4}-[0-9]{2}-[0-9]{2})/photos\.json$")
# where a star on the page returns
BACK = re.compile(
    r"^/journeys/[0-9]{4}-[0-9]{2}-[0-9]{2}/[0-9]{4}-[0-9]{2}-[0-9]{2}/photos"
    r"\?(?:most=[0-9]{1,4}|day=[0-9]{4}-[0-9]{2}-[0-9]{2})\Z"
)
CHOOSE, STORY, LESSONS = "choose", "story", "learned"  # the page's anchors
TELL, LEARN, OUT = "tell", "learn", "out"  # the acts its form names
MARK, UNMARK = "mark:", "unmark:"  # and, before a mark of `photo_library.MARKS`, the library's
MOST, STEP, MOST_ASKED = 10, 20, 9990  # moments suggested first, added by *Show me more*, and at most
LIBRARY = "immich"  # the photo library whose ids a shelf names
MOST_DAYS = 1100  # a stretch at most: three years
PAUSE = timedelta(minutes=30)
STEP_KM = 1.0
ASKED = 2  # photos of a moment turned down before the moment gives way
BURST = timedelta(seconds=10)
OPEN, BESIDE = 3, 12  # others of a moment shown beside its suggestion, and with those folded away
SAME_INSTANT = timedelta(seconds=1)  # RFC 0002's merge rule
SIZES = ("width", "height")  # what must not differ within one library when both lines say it
CAMERA = "camera"
VIDEOS, SCREENSHOTS, RECEIVED, HIDDEN = "videos", "screenshots", "received", "hidden"
ASIDE = (VIDEOS, SCREENSHOTS, RECEIVED, HIDDEN)
WRITES = "Keep, Not this one and your own words write to your record; nothing else here does"
STYLE = """
ol.photos{list-style:none;padding:0;margin:.6rem 0 1.4rem}
ol.photos>li{margin:0 0 2rem}
ol.photos img{display:block;max-width:100%;max-height:70vh;height:auto;border-radius:16px}
ol.photos p{margin:.4rem 0}
div.acts{display:flex;flex-wrap:wrap;gap:.6rem;margin:.6rem 0}
form.tell textarea{display:block;width:100%;max-width:34rem;box-sizing:border-box;margin:.4rem 0}
ul.beside{list-style:none;display:flex;flex-wrap:wrap;gap:.8rem;padding:0;margin:.6rem 0}
ul.beside li{width:8rem}
ul.beside img{width:8rem;border-radius:12px;margin:0 0 .3rem}
ul.beside form{margin:0 0 .3rem}
"""


class ReviewError(ValueError):
    """What the review refuses; the message says why and nothing is written."""


class Gone(ReviewError):
    """What the form names is no longer standing: the page is older than the record."""


# -- one photo, once --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Shot:
    """One photo: its line or lines, the one the page shows first."""

    lines: tuple[Line, ...]
    day: str
    instant: datetime

    @property
    def id(self) -> str:
        return str(self.lines[0]["id"])

    @property
    def ids(self) -> list[str]:
        return [str(line["id"]) for line in self.lines]

    @property
    def at(self) -> str:
        return str(self.lines[0]["at"])

    def on(self, marked: Collection[str]) -> bool:
        return any(i in marked for i in self.ids)

    def first(self, *keys: str) -> Any:
        """The first value any of its lines has for one of `keys`, in the payload or under `extra`."""
        for line in self.lines:
            for holder in _holders(line):
                for key in keys:
                    if holder.get(key) not in (None, "", [], {}):
                        return holder[key]
        return None

    @property
    def where(self) -> tuple[float, float] | None:
        for line in self.lines:
            payload = line.get("payload") or {}
            lat, lon = payload.get("lat"), payload.get("lon")
            if isinstance(lat, int | float) and isinstance(lon, int | float):
                return float(lat), float(lon)
        return None

    @property
    def camera(self) -> bool:
        return any((line.get("payload") or {}).get("provenance") == CAMERA for line in self.lines)

    @property
    def favourite(self) -> bool:
        return any(keepers.MEMORY in keepers.marks(line) for line in self.lines)

    @property
    def asset(self) -> str | None:
        """Its id in the photo library a shelf names."""
        for line in self.lines:
            payload = line.get("payload") or {}
            if payload.get("library") == LIBRARY and isinstance(payload.get("asset_id"), str):
                return str(payload["asset_id"])
        return None

    @property
    def aside(self) -> str | None:
        """Why it is not one to suggest, or None."""
        if self.first("hidden") is True:
            return HIDDEN
        if self.first("media") == "video":
            return VIDEOS
        if self.camera:
            return None
        return {"screenshot": SCREENSHOTS, "received": RECEIVED}.get(str(self.first("provenance")))


def _holders(line: Line) -> list[Mapping[str, Any]]:
    payload = line.get("payload") or {}
    extra = payload.get("extra")
    return [payload, extra] if isinstance(extra, dict) else [payload]


def shots(lines: Iterable[Line], days: day_start.DayStart, pictured: Collection[str] = ()) -> list[Shot]:
    """The photo lines folded into photos, oldest first. A photo's first line is one of `pictured`
    (its pixels may be here), then a camera's, then the earliest written."""
    named: dict[str, list[list[tuple[datetime, Line]]]] = {}
    alone: list[list[tuple[datetime, Line]]] = []
    timed = [(at, line) for line in lines if (at := stays.instant(str(line["at"]))) is not None]
    for at, line in sorted(timed, key=lambda t: (t[0], int(t[1]["seq"]))):
        name = PurePosixPath(str((line.get("payload") or {}).get("file_name") or "")).stem
        if not name:
            alone.append([(at, line)])
            continue
        groups = named.setdefault(name.casefold(), [])
        for group in groups[-1:]:
            if all(at - other <= SAME_INSTANT and _agree(line, twin) for other, twin in group):
                group.append((at, line))
                break
        else:
            groups.append([(at, line)])

    def order(line: Line) -> tuple[bool, bool, int]:
        camera = (line.get("payload") or {}).get("provenance") == CAMERA
        return str(line["id"]) not in pictured, not camera, int(line["seq"])

    out = []
    for group in [*alone, *(g for groups in named.values() for g in groups)]:
        kept = tuple(sorted((line for _at, line in group), key=order))
        out.append(Shot(kept, days.day_of(str(kept[0]["at"])), group[0][0]))
    return sorted(out, key=lambda s: (s.instant, int(s.lines[0]["seq"])))


def _agree(a: Line, b: Line) -> bool:
    """Whether two lines of one name and instant may be one photo."""
    one, two = a.get("payload") or {}, b.get("payload") or {}

    def same(key: str) -> bool:
        return one.get(key) is None or two.get(key) is None or one[key] == two[key]

    if not same("content_hash") or not same("media"):
        return False
    if a.get("source") != b.get("source"):
        return True
    names = [str(p.get("file_name")).casefold() for p in (one, two)]
    return names[0] == names[1] and all(same(key) for key in SIZES)


# -- moments and the suggestion ---------------------------------------------------------------------------


def moments(found: Iterable[Shot]) -> list[list[Shot]]:
    """`found`, oldest first, cut into moments (the module docstring)."""
    out: list[list[Shot]] = []
    where: tuple[float, float] | None = None  # the moment's last known position
    for shot in found:
        last = out[-1][-1] if out else None
        here = shot.where
        if (
            last is None
            or shot.day != last.day
            or shot.instant - last.instant > PAUSE
            or (here is not None and where is not None and _km(where, here) > STEP_KM)
        ):
            out.append([])
            where = None
        out[-1].append(shot)
        where = here or where
    return out


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2
    h += math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(min(1.0, h)))


def ranked(found: Sequence[Sequence[Shot]], first: str) -> list[int]:
    """The places in `found` of its moments, the one to ask about first in front: a day's largest
    before its second, within that each week from `first` in turn, then the largest."""
    start = date.fromisoformat(first)
    size = sorted(range(len(found)), key=lambda n: (-len(bursts(found[n])), n))
    seen: dict[tuple[Any, ...], int] = {}

    def turn(*key: Any) -> int:
        seen[key] = seen.get(key, 0) + 1
        return seen[key]

    in_day = {n: turn("day", found[n][0].day) for n in size}
    in_week = {
        n: turn("week", in_day[n], (date.fromisoformat(found[n][0].day) - start).days // 7) for n in size
    }
    return sorted(size, key=lambda n: (in_day[n], in_week[n]))


def bursts(moment: Iterable[Shot]) -> list[list[Shot]]:
    """A moment's photos cut where more than `BURST` passes between two."""
    out: list[list[Shot]] = []
    for shot in moment:
        if not out or shot.instant - out[-1][-1].instant > BURST:
            out.append([])
        out[-1].append(shot)
    return out


def beside_of(moment: Sequence[Shot], shot: Shot) -> list[Shot]:
    """The moment's other photos as they are offered: one of each other burst, spread over the moment,
    then the rest; at most `BESIDE`."""
    cut = bursts(moment)
    heads = [by_choice(b)[0] for b in cut if shot not in b]
    step = max(1, math.ceil(len(heads) / OPEN))
    first = heads[::step]
    ordered = {s.id: s for s in (*first, *heads, *moment) if s.id != shot.id}  # each once, as first met
    return list(ordered.values())[:BESIDE]


def by_choice(moment: Sequence[Shot], liked: Collection[str] = ()) -> list[Shot]:
    """A moment's photos, the one to suggest first in front: one of `liked` (the owner marked it before),
    then by the module docstring's rule."""
    middle = (len(moment) - 1) / 2
    places = {shot.id: abs(n - middle) for n, shot in enumerate(moment)}
    return sorted(
        moment,
        key=lambda s: (
            s.id not in liked,
            not s.favourite,
            not s.camera,
            not s.first("people", "faces"),
            places[s.id],
        ),
    )


# -- the reading ------------------------------------------------------------------------------------------


def stretch(first: str, last: str) -> tuple[str, str]:
    """FIRST and LAST as two days in order, at most `MOST_DAYS`; `ReviewError` otherwise."""
    try:
        a, z = date.fromisoformat(first), date.fromisoformat(last)
    except ValueError as e:
        raise ReviewError(f"not a day: {e}") from e
    if not 0 <= (z - a).days < MOST_DAYS:
        raise ReviewError(f"a photo review is of at most {MOST_DAYS:,} days, the first before the last")
    return a.isoformat(), z.isoformat()


def read(
    lb: Logbook, first: str, last: str, most: int = MOST, airports: Any = None, day: str | None = None
) -> dict[str, Any]:
    """The review of the days FIRST to LAST as one JSON-ready object. When they are the bounds of a
    journey the record derives, it is that journey's, with its name and its return day. With `day`, that
    day's photos too, every one, under `day`. Nothing is written. `ReviewError` for days that are no
    stretch."""
    first, last = stretch(first, last)
    days = day_start.of(lb.meta)
    trip = progress.journey_at(lb, first, last, None, airports)
    until = trip.until if trip is not None else last
    with lb.index() as idx:
        marks = idx.retractions()
        retracted = frozenset(retractions(marks))
        gone = {*retracted, *idx.superseded(day_photos.KIND)}
        photos = [
            line
            for line in idx.by_kind(day_photos.KIND, first, until)
            if str(line["id"]) not in gone and not is_sealed(line)
        ]
        # with who their library says is in them now (RFC 0052)
        photos = faces.Faces.of(idx, first, until, retracted).over(photos)
        by_id = {str(line["id"]): line for line in photos}
        beside = previews.by_photo(idx.by_kind(previews.KIND, first, until), by_id, retracted)
        starred = stars.standing(idx.by_kind(keepers.KIND, first, until), retracted)
        written = idx.by_kind(notes.KIND, first, until)
        identities = resolve.identities_from([*marks, *idx.resolutions()])
    pictured = {i for i, line in by_id.items() if i in beside or day_photos.refers(line)}
    every = shots(photos, days, pictured)
    passed = day_photos.passed(lb.root)
    told = _told(written, retracted)
    shelf = photo_library.shelf_of(lb.root, first, last)
    owner = str(lb.meta.get("owner_id") or "")

    def drawn(shot: Shot) -> bool:
        return shot.on(pictured) and any(day_photos.stored(lb, line, beside) for line in shot.lines)

    def row(shot: Shot) -> dict[str, Any]:
        line = next((x for x in shot.lines if day_photos.stored(lb, x, beside)), None)
        words = next((told[i] for i in shot.ids if i in told), None)
        place = shot.first("place")
        return {
            "id": shot.id,
            "lines": shot.ids,
            "day": shot.day,
            "at": shot.at,
            "name": str(shot.first("file_name") or "a photo"),
            "picture": None if line is None else str(line["id"]),
            "starred": [i for i in shot.ids if i in starred],
            "place": _place(place),
            "people": _people(shot, identities, owner),
            "words": words,
            "marks": _marks(shot, shelf),
        }

    def has(shot: Shot, mark: str) -> bool:
        return shelf is not None and shot.asset is not None and shelf.has(shot.asset, mark)

    def chosen(shot: Shot) -> bool:
        if shelf is None:
            return shot.on(starred)
        return has(shot, photo_library.ALBUM) or has(shot, photo_library.FAVOURITE)

    # the owner marked it before, here or in the library, and it is not in this album
    before = [
        s
        for s in every
        if shelf is not None
        and s.asset is not None
        and not has(s, photo_library.ALBUM)
        and (s.on(starred) or has(s, photo_library.FAVOURITE) or s.asset in shelf.elsewhere)
        and not s.on(passed)
    ]
    liked = {s.id for s in before}
    kept = [s for s in every if (s.on(starred) if shelf is None else has(s, photo_library.ALBUM))]
    aside = [s for s in every if s.aside is not None and not chosen(s) and s.id not in liked]
    set_aside = {s.id for s in aside}
    left = [s for s in every if s.id not in set_aside]
    cut = moments(left)
    suggested: list[tuple[Shot, dict[str, Any]]] = []
    more = False  # whether another moment has a photo to suggest
    for n in ranked(cut, first):
        moment = cut[n]
        if any(chosen(s) or s.id in liked for s in moment) or sum(s.on(passed) for s in moment) >= ASKED:
            continue
        shot = next((s for s in by_choice(moment) if not s.on(passed) and drawn(s)), None)
        if shot is None:
            continue
        if len(suggested) >= most:
            more = True
            break
        others = [s for s in beside_of([s for s in moment if not s.on(passed)], shot) if drawn(s)]
        suggested.append((shot, {**row(shot), "of": len(moment), "beside": [row(s) for s in others]}))
    suggested.sort(key=lambda pair: pair[0].instant)
    named = journeys.names_in(written, retracted)
    name = journeys.name_of(trip, named, days) if trip is not None else None
    return {
        "reader": READER,
        "from": first,
        "to": last,
        "until": until,
        "journey": None if trip is None else trip.id,
        "name": None if name is None else name.to_json(),
        "most": most,
        "counts": {
            "photos": len(every),
            "doubles": len(photos) - len(every),
            "choice": len(left),
            "aside": {why: n for why in ASIDE if (n := sum(s.aside == why for s in aside))},
            "moments": len(cut),
            "without_picture": sum(not s.on(pictured) for s in left),
        },
        "album": None if shelf is None else _album(shelf),
        "days": _days(every, set_aside, chosen),
        "before": [row(s) for s in before],
        "suggested": [found for _shot, found in suggested],
        "more": more,
        "day": None if day is None else _day(day, cut, aside, row),
        "kept": [row(s) for s in kept],
        "lessons": _lessons(written, retracted, first, until),
    }


def _marks(shot: Shot, shelf: photo_library.Shelf | None) -> dict[str, Any] | None:
    """The library's marks on the photo and which of them wait to be told; None without a shelf, or for
    a photo the library does not hold."""
    asset = shot.asset
    if shelf is None or asset is None:
        return None
    held = next(str(x["id"]) for x in shot.lines if (x.get("payload") or {}).get("asset_id") == asset)
    return {
        "line": held,
        **{mark: shelf.has(asset, mark) for mark in photo_library.MARKS},
        "waits": [mark for mark in photo_library.MARKS if shelf.waits(asset, mark)],
    }


def _album(shelf: photo_library.Shelf) -> dict[str, Any]:
    return {
        "name": shelf.album,
        "from": shelf.first,
        "to": shelf.last,
        "read_at": shelf.read_at,
        "waiting": shelf.waiting,
    }


def _days(
    every: Iterable[Shot], set_aside: Collection[str], chosen: Callable[[Shot], bool]
) -> list[dict[str, Any]]:
    """Each day with photos: how many there are to choose from, set aside, and chosen."""
    out: dict[str, dict[str, Any]] = {}
    for shot in every:
        found = out.setdefault(shot.day, {"day": shot.day, "photos": 0, "aside": 0, "chosen": 0})
        found["aside" if shot.id in set_aside else "photos"] += 1
        found["chosen"] += chosen(shot)
    return list(out.values())


def _day(
    day: str, cut: Iterable[Sequence[Shot]], aside: Iterable[Shot], row: Callable[[Shot], dict[str, Any]]
) -> dict[str, Any]:
    """Every photo of `day`, by moment, and the ones set aside."""
    return {
        "day": day,
        "moments": [[row(s) for s in moment] for moment in cut if moment[0].day == day],
        "aside": [{**row(s), "why": s.aside} for s in aside if s.day == day],
    }


def _standing(written: Iterable[Line], label: str, retracted: Collection[str]) -> list[Line]:
    """The notes with `label` standing, not one a later note took the place of."""
    found = notes.standing(written, label, retracted)
    replaced = {(line.get("payload") or {}).get("supersedes") for line in found}
    return [line for line in found if str(line["id"]) not in replaced]


def _told(written: Iterable[Line], retracted: Collection[str]) -> dict[str, dict[str, str]]:
    """photo line id → the owner's words standing on it (`text`), their `line`, and that `photo` line."""
    out: dict[str, dict[str, str]] = {}
    for line in _standing(written, notes.CAPTION, retracted):
        payload = line.get("payload") or {}
        photo = (payload.get("extra") or {}).get("photo")
        if isinstance(photo, str):
            out[photo] = {"text": str(payload.get("text") or ""), "line": str(line["id"]), "photo": photo}
    return out


def _lessons(
    written: Iterable[Line], retracted: Collection[str], first: str, last: str
) -> list[dict[str, str]]:
    """The lessons of the days FIRST to LAST: those whose own days lie in them for the half at least, so
    a journey keeps its lessons when a recompute moves its bounds, and a year's are not a week's."""
    out = []
    for line in _standing(written, notes.LESSON, retracted):
        payload = line.get("payload") or {}
        extra = payload.get("extra") or {}
        try:
            a, z = date.fromisoformat(str(extra.get("from"))), date.fromisoformat(str(extra.get("to")))
        except ValueError:
            continue
        shared = min(z, date.fromisoformat(last)) - max(a, date.fromisoformat(first))
        if 2 * (shared.days + 1) >= (z - a).days + 1:
            out.append({"text": str(payload.get("text") or ""), "line": str(line["id"])})
    return out


def _place(found: object) -> str | None:
    if not isinstance(found, dict):
        return None
    parts = [str(found[k]) for k in ("city", "country") if isinstance(found.get(k), str) and found[k]]
    return ", ".join(parts) or None


def _people(
    shot: Shot, identities: Mapping[resolve.Ref, resolve.Identity], owner: str
) -> list[dict[str, str | None]]:
    """Who the libraries put on the photo, each once, the owner and the faces no name is known for
    left out: every one a proposal (a face never confirms)."""
    out: dict[str, dict[str, str | None]] = {}
    for line in shot.lines:
        payload = line.get("payload") or {}
        library = str(payload.get("library") or line.get("source") or "")
        unnamed = {f"{library}:{i}" for i in payload.get("people") or []}
        for person, name in keepers.on_photo(line, identities):
            if name not in unnamed and (person is None or person != owner):
                out.setdefault(person or name.casefold(), {"id": person, "name": name})
    return list(out.values())


# -- the owner's words ------------------------------------------------------------------------------------


def words_of(text: str) -> str:
    """The words as kept: line breaks as sent, the ends trimmed."""
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").strip().split("\n"))


def tell(lb: Logbook, photo: str, text: str) -> Line | None:
    """The owner's words on the photo line `photo`: a `caption` note at the photo's instant, taking the
    place of the one standing; the same words write nothing, blank ones retract it. The line written."""
    words = words_of(text)
    with lb.writer():
        head = lb.meta["head"]
        days = day_start.of(lb.meta)
        with lb.index() as idx:
            line = idx.by_id(photo)
            if line is None or line.get("kind") != day_photos.KIND:
                raise ReviewError("the form names no photo of the record; nothing was written")
            retracted = frozenset(retractions(idx.retractions()))
            if photo in retracted or photo in idx.superseded(day_photos.KIND):
                raise Gone("that photo no longer stands in the record")
            day = days.day_of(str(line["at"]))
            standing = _told(idx.by_kind(notes.KIND, day, day), retracted).get(photo)
        _unmoved(lb, head)
        if standing is not None and words == standing["text"]:
            return None
        if not words:
            return None if standing is None else _retract(lb, standing["line"])
        return notes.write(
            lb,
            day,
            words,
            notes.CAPTION,
            "manual",
            at=str(line["at"]),
            extra={"photo": photo},
            supersedes=None if standing is None else standing["line"],
        )


def learn(
    lb: Logbook, first: str, last: str, text: str, line: str | None = None, today: str | None = None
) -> Line | None:
    """What the days FIRST to LAST taught the owner: a `lesson` note dated in them, now when today is
    one of them, else at the last one's end. With `line`, the lesson it takes the place of: the same
    words write nothing, blank ones retract it. The line written."""
    first, last = stretch(first, last)
    words = words_of(text)
    with lb.writer():
        head = lb.meta["head"]
        days = day_start.of(lb.meta)
        today = today or notes.today_in(days)
        if today < first:
            raise ReviewError(f"{first} has not come yet; nothing was written")
        old = None
        if line:
            with lb.index() as idx:
                retracted = frozenset(retractions(idx.retractions()))
                old = idx.by_id(line)
                day = days.day_of(str(old["at"])) if old is not None else first
                standing = _standing(idx.by_kind(notes.KIND, day, day), notes.LESSON, retracted)
            if old is None or line not in {str(x["id"]) for x in standing}:
                raise Gone("that lesson no longer stands in the record")
        _unmoved(lb, head)
        if old is not None:
            if words == (old.get("payload") or {}).get("text"):
                return None
            if not words:
                return _retract(lb, str(old["id"]))
            return notes.write(
                lb,
                days.day_of(str(old["at"])),
                words,
                notes.LESSON,
                "manual",
                at=str(old["at"]),
                extra=(old.get("payload") or {}).get("extra"),
                supersedes=str(old["id"]),
            )
        if not words:
            raise ReviewError("a lesson is words; nothing was written")
        day = min(today, last)
        extra = {"from": first, "to": last}
        return notes.write(lb, day, words, notes.LESSON, "manual", today=today, extra=extra)


def _unmoved(lb: Logbook, head: object) -> None:
    if lb.meta["head"] != head:
        raise HeadMoved("the record's head moved while the page was read; nothing was written")


def _retract(lb: Logbook, id_: str) -> Line:
    """The note `id_` taken back, and every note it took the place of: the earlier words stand again
    once the note that superseded them is retracted, and blank words mean none."""
    chain: list[Line] = []
    with lb.index() as idx:
        gone = retractions(idx.retractions())
        while id_ and (old := idx.by_id(id_)) is not None:
            if id_ not in gone:
                chain.append(old)
            id_ = str((old.get("payload") or {}).get("supersedes") or "")
    for old in chain:
        written = lb.append(
            at=now_utc(),
            source="manual",
            kind=RETRACTION,
            tier=int(old["tier"]),
            payload={
                "schema": "retraction/v1",
                "supersedes": str(old["id"]),
                "seq": int(old["seq"]),
                "reason": "taken back in the photo review",
            },
        )
    return written


# -- the page ---------------------------------------------------------------------------------------------


def offered(site: Site) -> bool:
    """Whether this site has the review: the owner's own, reading every tier."""
    return journey_sign.offered(site)


def asked_most(params: Mapping[str, str]) -> int:
    """`?most=`, a number from `MOST` to `MOST_ASKED`; `MOST` for anything else."""
    found = params.get("most", "")
    if not re.fullmatch(r"[1-9][0-9]{0,3}", found):
        return MOST
    return min(max(int(found), MOST), MOST_ASKED)


def asked_day(params: Mapping[str, str], first: str, last: str) -> str | None:
    """`?day=`, None when it is absent; `ReviewError` for one that is not of the review's days."""
    found = params.get("day")
    if found is None:
        return None
    if stretch(found, found)[0] != found or not first <= found <= last:
        raise ReviewError(f"{found} is not one of these days")
    return found


def link(site: Site, first: str, last: str) -> str:
    """On the journey's page: the way here."""
    if not offered(site):
        return ""
    return f"<p>{site.link('Choose its photos and tell the story', f'/journeys/{first}/{last}/photos')}</p>\n"


def twin(site: Site, first: str, last: str, params: Mapping[str, str]) -> bytes:
    data = read(site.lb, first, last, asked_most(params), site.airports, asked_day(params, first, last))
    return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")


def page(site: Site, first: str, last: str, params: Mapping[str, str]) -> str:
    """The review's page; `ReviewError` for days that are no stretch."""
    day = asked_day(params, first, last)
    data = read(site.lb, first, last, asked_most(params), site.airports, day)
    first, last, counts = data["from"], data["to"], data["counts"]
    here = f"/journeys/{first}/{last}/photos"
    title = escape(data["name"]["text"]) if data["name"] else f"{first} \u2013 {last}"
    if day is not None:
        return _day_page(site, data, here, title)
    out = [f"<h1>{title} <small>its photos</small></h1>\n"]
    if data["journey"]:
        out.append(f'<p class="pager">{site.link("← the journey", f"/journeys/{first}/{last}")}</p>\n')
    if not counts["photos"]:
        out.append("<p>The record holds no photo of these days.</p>\n")
    else:
        out.append(f'<p class="mute">{escape(_counted(counts))}</p>\n')
    out.append(_library(data))
    out.append(_pictures(data))
    out.append(_before(site, data, here))
    out.append(_choose(site, data, here))
    out.append(_story(site, data, here))
    out.append(_learned(data, here))
    if data["journey"]:
        way = site.link("Sign this journey", journey_sign.path(data["journey"]))
        out.append(
            f"<h2>When it is told</h2>\n<p>{way}, once your words are in: they are part of its days.</p>\n"
        )
    out.append(_window(first, last))
    return site.document(f"photos {first} \u2013 {last}", "".join(out), style=STYLE, writes=WRITES)


def _counted(c: Mapping[str, Any]) -> str:
    text = f"{_plural(c['photos'], 'photo')}, {_plural(c['moments'], 'moment')}."
    if c["doubles"]:
        text += f" {_plural(c['doubles'], 'double')} from a second library left out."
    if c["aside"]:
        text += (
            " Set aside: " + ", ".join(f"{n:,} {_ASIDE[why][n != 1]}" for why, n in c["aside"].items()) + "."
        )
    return text


_ASIDE = {
    VIDEOS: ("video", "videos"),
    SCREENSHOTS: ("screenshot", "screenshots"),
    RECEIVED: ("received", "received"),
    HIDDEN: ("hidden", "hidden"),
}


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _pictures(data: Mapping[str, Any]) -> str:
    n = data["counts"]["without_picture"]
    if not n:
        return ""
    if n == data["counts"]["choice"]:
        said = (
            f"The pictures of these days are not in your Logbook yet, only when and where each of the"
            f" {_plural(n, 'photo')} was taken. So there is nothing to choose from here."
        )
    else:
        said = (
            f"{_plural(n, 'photo')} {'has' if n == 1 else 'have'} no picture on this machine, so nothing here"
            f" can suggest {'it' if n == 1 else 'them'}."
        )
    command = f"logbook import attachments immich-previews --since {data['from']} --until {data['until']}"
    return (
        f"<p>{said} For the ones in Immich, this brings small copies:</p>\n"
        f"<p><code>{escape(command)}</code></p>\n"
    )


def _library(data: Mapping[str, Any]) -> str:
    """The album the marks fill, when the library was asked, and the marks it has not been told."""
    album = data["album"]
    if album is None:
        return ""
    read_at = f", as Immich said on {escape(album['read_at'][:16].replace('T', ' at '))} UTC"
    out = (
        f"<p>These photos fill the album <b>{escape(album['name'])}</b>{read_at if album['read_at'] else ''}."
    )
    if album["waiting"]:
        n = album["waiting"]
        out += (
            f" {_plural(n, 'mark')} of yours {'waits' if n == 1 else 'wait'} to go to Immich. This shows"
            " what would change there, and with <code>--write</code> it changes:</p>\n<p><code>logbook import"
            f" attachments immich-marks {album['from']} {album['to']}</code>"
        )
    return out + "</p>\n"


def _before(site: Site, data: Mapping[str, Any], here: str) -> str:
    """The photos the owner marked before, to put in the album one by one or all at once."""
    found = data["before"]
    if not found:
        return ""
    lines = ",".join(p["marks"]["line"] for p in found)
    whole = _mark(
        lines,
        f"{here}?most={data['most']}",
        MARK + photo_library.ALBUM,
        f"Add all {len(found):,} to the album",
    )
    return (
        '<h2 id="before">Already marked</h2>\n'
        "<p>Photos you kept, made a favourite or put in another album, and that are not in this one.</p>\n"
        f"{whole if len(found) > 1 else ''}\n{_grid(site, found, f'{here}?most={data["most"]}')}"
    )


def _choose(site: Site, data: Mapping[str, Any], here: str) -> str:
    out = [f'<h2 id="{CHOOSE}">Choose</h2>\n']
    kept, back = len(data["kept"]), f"{here}?most={data['most']}"
    where = "kept" if data["album"] is None else "in the album"
    by_day: dict[str, list[Mapping[str, Any]]] = {}
    for p in data["suggested"]:
        by_day.setdefault(p["day"], []).append(p)
    if data["suggested"]:
        out.append(f"<p>{kept:,} {where}. Here is one photo from each moment that could join.</p>\n")
    elif data["counts"]["photos"]:
        out.append(f"<p>{kept:,} {where}. No other moment has a photo to suggest.</p>\n")
    of = {d["day"]: d for d in data["days"]}
    for day, found in by_day.items():
        out.append(f'<h3>{day} {date.fromisoformat(day).strftime("%A")}</h3>\n<ol class="photos">\n')
        for p in found:
            more = _grid(site, p["beside"][:OPEN], back)
            if p["beside"][OPEN:]:
                rest = _grid(site, p["beside"][OPEN:], back)
                more += f"<details><summary>More from this moment</summary>{rest}</details>\n"
            out.append(
                f"<li>{_image(site, p)}\n{_facts(site, p)}"
                f'<div class="acts">{_acts(p, back)}'
                f"{_star(p, back, 'pass', 'Not this one')}</div>\n{more}</li>\n"
            )
        out.append("</ol>\n")
        every = of[day]["photos"] + of[day]["aside"]
        out.append(f"<p>{site.link(f'Every photo of this day ({every:,})', f'{here}?day={day}')}</p>\n")
    if data["more"]:
        further = min(int(data["most"]) + STEP, MOST_ASKED)
        out.append(f"<p>{site.link('Show me more', f'{here}?most={further}#{CHOOSE}')}</p>\n")
    if data["days"]:
        out.append("<details><summary>Every day of these</summary>\n<ul>\n")
        for d in data["days"]:
            aside = f", {d['aside']:,} set aside" if d["aside"] else ""
            out.append(
                f"<li>{site.link(d['day'], f'{here}?day={d["day"]}')}"
                f" {_plural(d['photos'], 'photo')}, {d['chosen']:,} chosen{aside}</li>\n"
            )
        out.append("</ul></details>\n")
    return "".join(out)


def _day_page(site: Site, data: Mapping[str, Any], here: str, title: str) -> str:
    """Every photo of one day, moment by moment, each with its marks; the ones set aside at the foot."""
    found = data["day"]
    day = found["day"]
    back = f"{here}?day={day}"
    zone = day_start.of(site.lb.meta).zone
    shown = [d["day"] for d in data["days"]]
    ways = [site.link("← the review", here)]
    ways += [site.link(f"← {d}", f"{here}?day={d}") for d in [d for d in shown if d < day][-1:]]
    ways += [site.link(f"{d} →", f"{here}?day={d}") for d in [d for d in shown if d > day][:1]]
    out = [
        f"<h1>{day} <small>{title}: every photo</small></h1>\n",
        f'<p class="pager">{" ".join(ways)}</p>\n',
        _library(data),
    ]
    if not found["moments"] and not found["aside"]:
        out.append("<p>The record holds no photo of this day.</p>\n")
    for moment in found["moments"]:
        clock = datetime.fromisoformat(moment[0]["at"]).astimezone(zone).strftime("%H:%M")
        out.append(f"<h2>{clock} <small>{_plural(len(moment), 'photo')}</small></h2>\n")
        out.append(_grid(site, moment, back))
    if found["aside"]:
        out.append(f"<details><summary>Set aside: {len(found['aside']):,}</summary>\n")
        out.append("<p>Nothing is deleted: these are only not suggested.</p>\n")
        out.append(f"{_grid(site, found['aside'], back)}</details>\n")
    return site.document(f"photos {day}", "".join(out), style=STYLE, writes=WRITES)


def _grid(site: Site, found: Iterable[Mapping[str, Any]], back: str) -> str:
    cells = [f'<li id="m-{escape(p["id"])}">{_image(site, p)}{_acts(p, back)}</li>' for p in found]
    return f'<ul class="beside">{"".join(cells)}</ul>\n' if cells else ""


def _acts(p: Mapping[str, Any], back: str) -> str:
    """What the owner can do with a photo: the library's two marks, or *Keep* where there is no album."""
    marks = p["marks"]
    if marks is None:
        return _star(p, back, "star", "Keep") if not p["starred"] else '<p class="mute">Kept</p>'
    return _album_act(marks, back) + _favourite_act(marks, back)


def _album_act(marks: Mapping[str, Any], back: str) -> str:
    if not marks[photo_library.ALBUM]:
        return _mark(marks["line"], back, MARK + photo_library.ALBUM, "Add to album")
    if photo_library.ALBUM in marks["waits"]:
        return _mark(marks["line"], back, UNMARK + photo_library.ALBUM, "✓ In the album", on=True)
    return '<p class="mute">✓ In the album</p>'  # taken out in Immich: the write key can't


def _favourite_act(marks: Mapping[str, Any], back: str) -> str:
    on = marks[photo_library.FAVOURITE]
    act = (UNMARK if on else MARK) + photo_library.FAVOURITE
    return _mark(marks["line"], back, act, "♥ Favourite" if on else "Favourite", on=on)


def _mark(lines: str, back: str, act: str, label: str, on: bool = False) -> str:
    return (
        f'<form class="act" method="post" action="{POST}">'
        f'<input type="hidden" name="back" value="{back}">'
        f'<input type="hidden" name="photo" value="{escape(lines)}">'
        f'<button name="act" value="{act}" aria-pressed="{str(on).lower()}">{label}</button></form>'
    )


def _story(site: Site, data: Mapping[str, Any], here: str) -> str:
    if not data["kept"]:
        return ""
    out = [f'<h2 id="{STORY}">The story</h2>\n<ol class="photos">\n']
    for p in data["kept"]:
        words = p["words"]["text"] if p["words"] else ""
        photo = p["words"]["photo"] if p["words"] else p["id"]  # the words may be on the double's line
        out.append(
            f'<li id="p-{escape(p["id"])}">{_image(site, p)}\n{_facts(site, p)}'
            f"{_form(TELL, here, words, 'What was happening? Who was there?', photo=photo, id=p['id'])}"
            f'<div class="acts">{_acts(p, here) if p["marks"] else _out(p, here)}</div></li>\n'
        )
    out.append("</ol>\n")
    if data["album"] is not None:
        out.append(
            '<p class="mute">To take a photo out of the album, do it in Immich; this page follows.</p>\n'
        )
    return "".join(out)


def _learned(data: Mapping[str, Any], here: str) -> str:
    out = [f'<h2 id="{LESSONS}">What you learned</h2>\n']
    hint = "One thing: a friendship that changed, something you would do again."
    for lesson in data["lessons"]:
        out.append(_form(LEARN, here, lesson["text"], hint, line=lesson["line"]))
    out.append(_form(LEARN, here, "", hint))
    return "".join(out)


def page_of(site: Site) -> str:
    """`OF` without its days: the form that names them."""
    return site.document("photos of any days", f"<h1>Photos of any days</h1>\n{_window('', '')}", style=STYLE)


def _window(first: str, last: str) -> str:
    """Any two days, for a trip the record runs together with another."""
    return (
        f"{'<h2>Other days</h2>' if first else ''}\n"
        "<p>A trip that runs into the next one can be reviewed a part at a time.</p>\n"
        f'<form class="window" method="get" action="{OF}">'
        f'<label>from <input type="date" name="from" value="{first}" required></label> '
        f'<label>to <input type="date" name="to" value="{last}" required></label> '
        "<button>Review these days</button></form>\n"
    )


def _image(site: Site, p: Mapping[str, Any]) -> str:
    if p["picture"] is None:
        return f'<p class="mute">{escape(p["name"])}: its picture is not on this machine</p>'
    src = site.href(f"/photo/{quote(p['picture'], safe='')}") or ""
    return f'<img src="{escape(src)}" alt="{escape(p["name"])}" loading="lazy">'


def _facts(site: Site, p: Mapping[str, Any]) -> str:
    weekday = date.fromisoformat(p["day"]).strftime("%A")
    out = f"<p>{site.link(p['day'], f'/day/{p["day"]}')} {weekday}"
    out += f" · {escape(p['place'])}</p>\n" if p["place"] else "</p>\n"
    if p["people"]:
        names = ", ".join(escape(str(who["name"])) for who in p["people"])
        out += f'<p class="proposed mute">{names} <small>proposed, from the faces</small></p>\n'
    return out


def _star(p: Mapping[str, Any], back: str, act: str, label: str) -> str:
    """One act on a photo through the Day's own form (`/star`), returning here."""
    return (
        '<form class="act" method="post" action="/star">'
        f'<input type="hidden" name="day" value="{p["day"]}">'
        f'<input type="hidden" name="line" value="{escape(str(p["id"]))}">'
        f'<input type="hidden" name="back" value="{back}">'
        f'<button name="act" value="{act}">{label}</button></form>'
    )


def _out(p: Mapping[str, Any], here: str) -> str:
    """*Take it out*: every star on the photo taken back, its double's too, in one act."""
    return (
        f'<form class="act" method="post" action="{POST}">'
        f'<input type="hidden" name="back" value="{here}">'
        f'<input type="hidden" name="photo" value="{escape(",".join(p["starred"]))}">'
        f'<button name="act" value="{OUT}">Take it out</button></form>'
    )


def _form(act: str, here: str, text: str, hint: str, **hidden: str) -> str:
    kept = "".join(f'<input type="hidden" name="{k}" value="{escape(v)}">' for k, v in hidden.items())
    return (
        f'<form class="tell" method="post" action="{POST}">'
        f'<input type="hidden" name="back" value="{here}">{kept}'
        f'<textarea name="text" rows="3" aria-label="{escape(hint)}" placeholder="{escape(hint)}">'
        f'{escape(text, quote=False)}</textarea><button name="act" value="{act}">Save</button></form>\n'
    )


def write(site: Site, form: Mapping[str, str]) -> str:
    """The page's form, under the server's hold of the writer lock: words on a photo, or a lesson.
    The page to go back to. `Gone` when the page is older than the record, `ReviewError` for the rest."""
    act = form.get("act")
    if (act or "").startswith((MARK, UNMARK)):
        return _write_mark(site, form)
    back = PATH.match(form.get("back", ""))
    if back is None or act not in (TELL, LEARN, OUT) or not offered(site):
        raise ReviewError(
            "the form names its page (back) and the act, tell, learn or out; nothing was written"
        )
    first, last = stretch(back.group(1), back.group(2))
    here = f"/journeys/{first}/{last}/photos"
    if act == TELL:
        tell(site.lb, form.get("photo", ""), form.get("text", ""))
        shown = form.get("id", "")
        return f"{here}#p-{quote(shown, safe='')}" if shown else f"{here}#{STORY}"
    if act == OUT:
        try:
            for photo in form.get("photo", "").split(","):
                stars.unstar(site.lb, photo)
        except stars.NotStarred as e:
            raise Gone(str(e)) from e
        except stars.StarError as e:
            raise ReviewError(str(e)) from e
        return f"{here}#{STORY}"
    today = day_start.of(site.lb.meta).today(site.now()).isoformat()
    learn(site.lb, first, last, form.get("text", ""), form.get("line") or None, today)
    return f"{here}#{LESSONS}"


def _write_mark(site: Site, form: Mapping[str, str]) -> str:
    """One mark on the photos the form names, kept for the library (`photo_library.wish`)."""
    asked, _, mark = form["act"].partition(":")
    whole = form.get("back", "")
    back = PATH.match(whole.partition("?")[0])
    fits = BACK.match(whole) or PATH.match(whole)
    if back is None or not fits or mark not in photo_library.MARKS or not offered(site):
        raise ReviewError("the form names its page (back) and a mark; nothing was written")
    first, last = stretch(back.group(1), back.group(2))
    wanted = f"{asked}:" == MARK
    if not wanted and mark == photo_library.ALBUM:
        shelf = photo_library.shelf_of(site.lb.root, first, last)
    else:
        shelf = None
    assets = []
    with site.lb.index() as idx:
        gone = {*retractions(idx.retractions()), *idx.superseded(day_photos.KIND)}
        for photo in form.get("photo", "").split(","):
            line = idx.by_id(photo)
            payload = (line or {}).get("payload") or {}
            if line is None or photo in gone or payload.get("library") != LIBRARY:
                raise Gone("a photo of that page no longer stands in the record")
            asset = str(payload.get("asset_id") or "")
            if shelf is not None and shelf.said(asset, mark):
                raise Gone("Immich has that photo in the album by now; take it out there")
            assets.append(asset)
    if not photo_library.wish(site.lb, first, last, assets, mark, wanted):
        raise Gone("these days fill no album")
    if BACK.match(whole) is None:
        return f"{whole}#{STORY}"
    return f"{whole}#m-{quote(photo, safe='')}" if "?day=" in whole else f"{whole}#{CHOOSE}"
