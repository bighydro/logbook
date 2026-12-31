"""The photo review of a journey: `/journeys/FIRST/LAST/photos`, its JSON twin at `photos.json`.

A trip's hundreds of photos become a story, and the owner has one thing to do: look at one photo at a time
and tap the **heart**, or *Next* (`page`, `SCRIPT`). One photo of each moment is shown, the best guess first.
Each day's own page (`?day=`) has every photo of it, with the same heart, and *Your hearts*
(`?view=hearts`) the ones chosen, a field for the owner's words on each, and what the trip taught them.
FIRST and LAST are a journey's bounds or any two days, so a trip the record runs together with the next
one, or a year away, is looked through a stretch at a time.

**It opens at once.** The photos and a day's page read the photo lines of their days and nothing of the
track, so no journey is derived for them (`read` without `whole`); *Your hearts* and the JSON twin, which
name the journey, derive it. A heart is sent by the page's script while the owner goes on, waits in the
browser when it can't be sent (another command is writing), and never reloads the page.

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

**The order** is a rule, never a model: a day's largest moment before its second, each week of the
stretch in turn, then the largest; one photo a moment, one with a heart first, then a favourite, then a
camera's photo, one with people on it, the one nearest the moment's middle. The rule can't tell a shelf in
a shop from a dinner, so each photo links to the others of its moment. Only a photo this machine can draw
is shown. A photo passed over on the Day (*Not a keeper*) gives way to another of its moment, and after
`ASKED` of them the moment gives way. A photo looked at without a heart is no answer: which ones were seen
is kept in the browser alone.

**The heart** is the photo's star (`stars.star`, a `memory` keeper), taken back when it is taken off.
**With an album** (`photo_library`, a shelf for these days) it is the photo library's: a favourite there,
and a place in the trip's album, both waiting until `immich_marks` tells it; the page opens no socket. A
photo the library has in the album already stays in it when its heart is taken off. One starred before, a
favourite, or in another of the owner's albums is offered for the album under *Your hearts*.

**What is written.** The heart, as above. The owner's words are `note/v1` lines through `notes.write` (tier
2, `manual`), never the star's note, which travels at the photo's tier: `caption` on a photo, dated at the
photo, its line under `extra.photo`; `lesson` on a stretch, dated in it, its days under `extra.from` and
`extra.to`. New words supersede, blank words retract. A person on a photo is the library's guess and is
shown as one.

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
# where a form on a day's page or on *Your hearts* returns
BACK = re.compile(
    r"^/journeys/[0-9]{4}-[0-9]{2}-[0-9]{2}/[0-9]{4}-[0-9]{2}-[0-9]{2}/photos"
    r"\?(?:view=hearts|day=[0-9]{4}-[0-9]{2}-[0-9]{2})\Z"
)
HEARTS = "hearts"  # `?view=`: the photos with a heart, the words, the lessons
LESSONS = "learned"  # the anchor of what the trip taught
HEART = "/journeys/photos/heart"  # the heart's form, which the page's script may send (`phone.by_script`)
TELL, LEARN = "tell", "learn"  # the acts the page's form names
ON, OFF = "heart", "unheart"  # the acts the heart's form names
MARK, UNMARK = "mark:", "unmark:"  # and, before a mark of `photo_library.MARKS`, the library's
MOST = 400  # moments shown one after the other at most; a longer stretch says so, and has its days
LIBRARY = "immich"  # the photo library whose ids a shelf names
MOST_DAYS = 1100  # a stretch at most: three years
PAUSE = timedelta(minutes=30)
STEP_KM = 1.0
ASKED = 2  # photos of a moment turned down before the moment gives way
BURST = timedelta(seconds=10)
SAME_INSTANT = timedelta(seconds=1)  # RFC 0002's merge rule
SIZES = ("width", "height")  # what must not differ within one library when both lines say it
CAMERA = "camera"
VIDEOS, SCREENSHOTS, RECEIVED, HIDDEN = "videos", "screenshots", "received", "hidden"
ASIDE = (VIDEOS, SCREENSHOTS, RECEIVED, HIDDEN)
WRITES = "your hearts and your own words are kept; nothing else here writes"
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
#frame{display:flex;align-items:center;justify-content:center;height:48vh;height:48svh;touch-action:pan-y}
#frame img{display:block;max-width:100%;max-height:100%;height:auto;border-radius:16px}
#said{margin:.6rem 0;text-align:center}
div.tap{display:flex;gap:.8rem}
div.tap button{flex:1 1 0;min-height:4rem;font-size:1.3rem}
button.heart{min-width:3rem;min-height:2.75rem}
main #heart{font-size:2rem;background:none;color:var(--pencil);border:1px solid var(--line)}
main #back{background:none;color:var(--ink);border:1px solid var(--line)}
main #heart[aria-pressed=true],main button.heart[aria-pressed=true]{color:#c8102e;border-color:#c8102e}
button.heart[aria-pressed=false]{opacity:.55}
p.under{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.6rem}
#wait{min-height:1.5rem}
"""
# the photos one at a time: named in its policy by hash (`serve.PHOTOS_CSP`). A heart waits in this
# browser (`KEY`) until the record has it, one after the other, and the last word on a photo is the one sent
SCRIPT = r"""
(function(){
var blob=document.getElementById("photos"),one=document.getElementById("one");if(!blob||!one)return;
var data=JSON.parse(blob.textContent),all=data.photos,at=0,sending=false,timer=null,held={};
var KEY="logbook-hearts-waiting",SEEN="logbook-photos-seen "+data.here;
function el(id){return document.getElementById(id);}
function load(k,none){try{return JSON.parse(localStorage.getItem(k))||none;}catch(e){return none;}}
function keep(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}}
var memory=load(KEY,[]),seen=load(SEEN,{});
function waiting(){return memory;}
function save(list){memory=list;keep(KEY,list);}
memory.forEach(function(w){all.forEach(function(p){if(p.photo===w.photo)p.heart=w.on;});});
function picture(i){var p=all[i];if(!p)return null;
if(!held[i]){var im=new Image();im.alt=p.said;im.decoding="async";im.src=p.src;held[i]=im;}return held[i];}
function told(text){el("wait").textContent=text;}
function show(i){at=i;var p=all[at];one.hidden=!p;el("end").hidden=!!p;if(!p)return;
var frame=el("frame");frame.textContent="";frame.appendChild(picture(at));
for(var n=1;n<4;n++)picture(at+n);
for(var k in held)if(k<at-2||k>at+4)delete held[k];
el("said").textContent=p.said;el("count").textContent=(at+1)+" of "+all.length;
el("heart").setAttribute("aria-pressed",String(!!p.heart));el("heart").setAttribute("aria-label","heart");
el("back").disabled=at===0;
var more=el("more");more.hidden=p.of<2;more.href=p.more;
more.textContent="More of this moment ("+(p.of-1)+")";}
function next(){var p=all[at];if(!p)return;seen[p.id]=1;keep(SEEN,seen);show(at+1);}
function back(){if(at>0)show(at-1);}
function toggle(){var p=all[at];if(!p)return;p.heart=!p.heart;
var list=waiting().filter(function(w,i){return w.photo!==p.photo||(sending&&i===0);});
list.push({photo:p.photo,on:p.heart,here:data.here});save(list);
el("heart").setAttribute("aria-pressed",String(p.heart));send();}
function later(){var n=waiting().length;
told((n===1?"1 heart waits":n+" hearts wait")+" to be saved, kept on this device until then.");
if(!timer)timer=setTimeout(function(){timer=null;send();},5000);}
function send(){if(sending)return;var list=waiting();if(!list.length){told("");return;}
var w=list[0],body=new URLSearchParams();sending=true;
body.append("photo",w.photo);body.append("back",w.here);body.append("act",w.on?"heart":"unheart");
body.append("reply","json");
fetch(data.act,{method:"POST",body:body,credentials:"same-origin",headers:{"Accept":"application/json"}})
.then(function(r){var json=(r.headers.get("Content-Type")||"").indexOf("application/json")===0;
return(json?r.json():Promise.resolve(null)).then(function(d){return{ok:r.ok,d:d};});})
.then(function(x){sending=false;
if(x.d&&(x.ok||x.d.keep===false)){save(waiting().slice(1));
if(x.ok){send();return;}
send();told("One heart could not be saved: "+x.d.error);return;}
later();})
.catch(function(){sending=false;later();});}
el("next").addEventListener("click",next);el("back").addEventListener("click",back);
el("heart").addEventListener("click",toggle);
el("again").addEventListener("click",function(){seen={};keep(SEEN,seen);show(0);});
document.addEventListener("keydown",function(e){var t=e.target&&e.target.tagName;
if(e.altKey||e.ctrlKey||e.metaKey||t==="INPUT"||t==="TEXTAREA"||t==="SUMMARY"||t==="A")return;
if(e.key==="ArrowRight")next();else if(e.key==="ArrowLeft")back();else if(e.key==="h")toggle();});
var x0=null,y0=0;
el("frame").addEventListener("touchstart",function(e){x0=e.touches.length===1?e.touches[0].clientX:null;
y0=e.touches[0].clientY;},{passive:true});
el("frame").addEventListener("touchend",function(e){if(x0===null)return;var t=e.changedTouches[0];
var dx=t.clientX-x0,dy=t.clientY-y0;x0=null;if(Math.abs(dx)<50||Math.abs(dx)<2*Math.abs(dy))return;
if(dx<0)next();else back();});
window.addEventListener("online",send);
var start=0;while(start<all.length&&seen[all[start].id])start++;
show(start);send();
})();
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
    lb: Logbook, first: str, last: str, airports: Any = None, day: str | None = None, whole: bool = True
) -> dict[str, Any]:
    """The review of the days FIRST to LAST as one JSON-ready object. When they are the bounds of a
    journey the record derives, it is that journey's, with its name and its return day. With `day`, that
    day's photos too, every one, under `day`. Not `whole`, no journey is derived and nobody on a photo is
    named: what the photos themselves need, and no more. Nothing is written. `ReviewError` for days that
    are no stretch."""
    first, last = stretch(first, last)
    days = day_start.of(lb.meta)
    trip = progress.journey_at(lb, first, last, None, airports) if whole else None
    until = trip.until if trip is not None else last
    identities: Mapping[resolve.Ref, resolve.Identity] | None = None
    with lb.index() as idx:
        if whole:
            marks = idx.retractions()
            retracted = frozenset(retractions(marks))
            identities = resolve.identities_from([*marks, *idx.resolutions()])
        else:
            retracted = idx.retracted()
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
    pictured = {i for i, line in by_id.items() if i in beside or day_photos.refers(lb, line)}
    every = shots(photos, days, pictured)
    passed = day_photos.passed(lb.root)
    told = _told(written, retracted)
    shelf = photo_library.shelf_of(lb.root, first, last)
    owner = str(lb.meta.get("owner_id") or "")

    def drawn(shot: Shot) -> bool:
        return shot.on(pictured) and any(day_photos.stored(lb, line, beside) for line in shot.lines)

    def has(shot: Shot, mark: str) -> bool:
        return shelf is not None and shot.asset is not None and shelf.has(shot.asset, mark)

    def hearted(shot: Shot) -> bool:
        return shot.on(starred) or has(shot, photo_library.FAVOURITE)

    def row(shot: Shot) -> dict[str, Any]:
        line = next((x for x in shot.lines if day_photos.stored(lb, x, beside)), None)
        words = next((told[i] for i in shot.ids if i in told), None)
        return {
            "id": shot.id,
            "lines": shot.ids,
            "day": shot.day,
            "at": shot.at,
            "name": str(shot.first("file_name") or "a photo"),
            "picture": None if line is None else str(line["id"]),
            "heart": hearted(shot),
            "place": _place(shot.first("place")),
            "people": [] if identities is None else _people(shot, identities, owner),
            "words": words,
            "marks": _marks(shot, shelf),
        }

    def chosen(shot: Shot) -> bool:
        return hearted(shot) or has(shot, photo_library.ALBUM)

    # the owner marked it before, here or in the library, and it is not in this album
    before = [
        s
        for s in every
        if shelf is not None
        and s.asset is not None
        and not has(s, photo_library.ALBUM)
        and (hearted(s) or s.asset in shelf.elsewhere)
        and not s.on(passed)
    ]
    liked = {s.id for s in before}
    kept = [s for s in every if chosen(s)]
    aside = [s for s in every if s.aside is not None and not chosen(s) and s.id not in liked]
    set_aside = {s.id for s in aside}
    left = [s for s in every if s.id not in set_aside]
    cut = moments(left)
    shown: list[dict[str, Any]] = []
    more = 0  # the moments past `MOST`
    for n in ranked(cut, first) if day is None else ():
        moment = cut[n]
        marked = {s.id for s in moment if chosen(s) or s.id in liked}
        if not marked and sum(s.on(passed) for s in moment) >= ASKED:
            continue
        if len(shown) >= MOST:
            more += 1
            continue
        found = (s for s in by_choice(moment, marked) if s.id in marked or not s.on(passed))
        shot = next((s for s in found if drawn(s)), None)
        if shot is not None:
            shown.append({**row(shot), "of": len(moment)})
    named = journeys.names_in(written, retracted)
    name = journeys.name_of(trip, named, days) if trip is not None else None
    return {
        "reader": READER,
        "from": first,
        "to": last,
        "until": until,
        "journey": None if trip is None else trip.id,
        "name": None if name is None else name.to_json(),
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
        "shown": shown,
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


# -- the heart --------------------------------------------------------------------------------------------


def heart(lb: Logbook, first: str, last: str, photo: str, on: bool) -> None:
    """The heart on the photo whose lines `photo` names, joined with commas, or off it (the module
    docstring). One that is so already writes nothing, so a heart sent twice is one. `Gone` for a line
    that no longer stands, `ReviewError` for one that is no photo."""
    first, last = stretch(first, last)
    ids = [i for i in photo.split(",") if i]
    with lb.writer():
        with lb.index() as idx:
            retracted = idx.retracted()
            gone = {*retracted, *idx.superseded(day_photos.KIND)}
            lines = [idx.by_id(i) for i in ids]
            days = day_start.of(lb.meta)
            at = {days.day_of(str(line["at"])) for line in lines if line is not None}
            starred: Collection[str] = ()
            if at:
                starred = stars.standing(idx.by_kind(keepers.KIND, min(at), max(at)), retracted)
        if not lines or any(line is not None and line.get("kind") != day_photos.KIND for line in lines):
            raise ReviewError("the form names no photo of the record; nothing was written")
        if any(line is None or i in gone for i, line in zip(ids, lines, strict=True)):
            raise Gone("that photo no longer stands in the record")
        payloads = [(line or {}).get("payload") or {} for line in lines]
        assets = [str(p["asset_id"]) for p in payloads if p.get("library") == LIBRARY and p.get("asset_id")]
        shelf = photo_library.shelf_of(lb.root, first, last) if assets else None
        if shelf is not None:
            for mark in photo_library.MARKS:  # in the album already: it stays there (`Shelf.wishing`)
                if on or mark == photo_library.FAVOURITE or not shelf.said(assets[0], mark):
                    shelf = shelf.wishing(assets, mark, on)
            photo_library.keep(lb, shelf)
        elif on and not any(i in starred for i in ids):
            stars.star(lb, ids[0])
        if not on:  # a star from before the album, or its double's
            for i in ids:
                if i in starred:
                    stars.unstar(lb, i)


def write_heart(site: Site, form: Mapping[str, str]) -> str:
    """The heart's form, under the server's hold of the writer lock (`HEART`): the page to go back to."""
    whole, act = form.get("back", ""), form.get("act")
    back = PATH.match(whole.partition("?")[0])
    fits = BACK.match(whole) or PATH.match(whole)
    if back is None or not fits or act not in (ON, OFF) or not offered(site):
        raise ReviewError("the form names its page (back) and the act, heart or unheart; nothing was written")
    photo = form.get("photo", "")
    heart(site.lb, back.group(1), back.group(2), photo, act == ON)
    return f"{whole}#m-{quote(photo.partition(',')[0], safe='')}" if "?" in whole else whole


# -- the page ---------------------------------------------------------------------------------------------


def offered(site: Site) -> bool:
    """Whether this site has the review: the owner's own, reading every tier."""
    return journey_sign.offered(site)


def asked_day(params: Mapping[str, str], first: str, last: str) -> str | None:
    """`?day=`, None when it is absent; `ReviewError` for one that is not of the review's days."""
    found = params.get("day")
    if found is None:
        return None
    if stretch(found, found)[0] != found or not first <= found <= last:
        raise ReviewError(f"{found} is not one of these days")
    return found


def link(site: Site, first: str, last: str, until: str) -> str:
    """On the journey's page: the way here, over its days and its return day."""
    if not offered(site):
        return ""
    return f"<p>{site.link('Look through its photos', f'/journeys/{first}/{until}/photos')}</p>\n"


def twin(site: Site, first: str, last: str, params: Mapping[str, str]) -> bytes:
    data = read(site.lb, first, last, site.airports, asked_day(params, first, last))
    return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")


def page(site: Site, first: str, last: str, params: Mapping[str, str]) -> str:
    """The review's page: the photos one at a time, a day's (`?day=`), or the ones with a heart
    (`?view=hearts`); `ReviewError` for days that are no stretch."""
    day = asked_day(params, first, last)
    hearts = day is None and params.get("view") == HEARTS
    data = read(site.lb, first, last, site.airports, day, whole=hearts)
    here = f"/journeys/{data['from']}/{data['to']}/photos"
    if day is not None:
        return _day_page(site, data, here)
    return _hearts_page(site, data, here) if hearts else _one_at_a_time(site, data, here)


def _one_at_a_time(site: Site, data: Mapping[str, Any], here: str) -> str:
    """The photos, one at a time: `SCRIPT` shows them from the list the page carries."""
    first, last = data["from"], data["to"]
    out = [f"<h1>Photos <small>{first} \u2013 {last}</small></h1>\n"]
    if not data["counts"]["photos"]:
        out.append("<p>The record holds no photo of these days.</p>\n")
    if data["shown"]:
        rows = [
            {
                "id": p["id"],
                "photo": ",".join(p["lines"]),
                "src": site.href(f"/photo/{quote(p['picture'], safe='')}") or "",
                "heart": p["heart"],
                "said": _said(p),
                "of": p["of"],
                "more": f"{here}?day={p['day']}#m-{quote(p['id'], safe='')}",
            }
            for p in data["shown"]
        ]
        text = json.dumps({"here": here, "act": HEART, "photos": rows}, ensure_ascii=False)
        safe = text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
        out.append(
            '<div id="one" hidden>\n<div id="frame"></div>\n<p id="said" class="mute"></p>\n'
            '<div class="tap"><button type="button" id="heart" aria-pressed="false">♥</button>'
            '<button type="button" id="next">Next</button></div>\n'
            '<p class="under"><button type="button" id="back">Back</button>'
            '<span id="count" class="mute"></span><a id="more" href="">More like this</a></p>\n'
            '<p id="wait" class="mute" role="status"></p>\n</div>\n'
            '<div id="end" hidden><p>That was one photo from each moment.</p>\n'
            '<p><button type="button" id="again">Start again</button></p></div>\n'
            "<noscript><p>Without a script, choose on a day's page, below.</p></noscript>\n"
            f'<script type="application/json" id="photos">{safe}</script>\n'
        )
    if data["more"]:
        out.append(f"<p>{_plural(data['more'], 'more moment')}: open a day, or fewer days.</p>\n")
    hearts = site.link(f"Your hearts ({len(data['kept']):,})", f"{here}?view={HEARTS}")
    out.append(f'<p class="ways">{hearts}</p>\n{_every_day(site, data, here)}')
    out.append(_pictures(data))
    script = SCRIPT if data["shown"] else None
    return site.document(f"photos {first} \u2013 {last}", "".join(out), script, style=STYLE, writes=WRITES)


def _said(p: Mapping[str, Any]) -> str:
    weekday = date.fromisoformat(p["day"]).strftime("%A")
    return f"{weekday}, {p['day']}" + (f" · {p['place']}" if p["place"] else "")


def _every_day(site: Site, data: Mapping[str, Any], here: str) -> str:
    if not data["days"]:
        return ""
    out = ["<details><summary>Every photo, day by day</summary>\n"]
    out.append(f'<p class="mute">{escape(_counted(data["counts"]))}</p>\n<ul>\n')
    for d in data["days"]:
        aside = f", {d['aside']:,} set aside" if d["aside"] else ""
        way = site.link(d["day"], f"{here}?day={d['day']}")
        out.append(f"<li>{way} {_plural(d['photos'], 'photo')}, {d['chosen']:,} chosen{aside}</li>\n")
    return "".join(out) + "</ul></details>\n"


def _hearts_page(site: Site, data: Mapping[str, Any], here: str) -> str:
    """The photos with a heart in the order they were taken, the owner's words on each, the lessons."""
    first, last = data["from"], data["to"]
    title = escape(data["name"]["text"]) if data["name"] else f"{first} \u2013 {last}"
    ways = [site.link("← the photos", here)]
    if data["journey"]:
        ways.append(site.link("the journey", f"/journeys/{first}/{last}"))
    out = [f'<h1>Your hearts <small>{title}</small></h1>\n<p class="pager">{" ".join(ways)}</p>\n']
    out += [_library(data), _before(site, data, here), _story(site, data, here), _learned(data, here)]
    if data["journey"]:
        way = site.link("Sign this journey", journey_sign.path(data["journey"]))
        out.append(
            f"<h2>When it is told</h2>\n<p>{way}, once your words are in: they are part of its days.</p>\n"
        )
    out.append(_window(first, last))
    return site.document(f"your hearts {first} \u2013 {last}", "".join(out), style=STYLE, writes=WRITES)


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
    back = f"{here}?view={HEARTS}"
    lines = ",".join(p["marks"]["line"] for p in found)
    label = f"Add all {len(found):,} to the album" if len(found) > 1 else "Add it to the album"
    cells = "".join(f"<li>{_image(site, p)}</li>" for p in found)
    return (
        '<h2 id="before">Not in the album yet</h2>\n'
        "<p>Photos you gave a heart before, made a favourite or put in another album.</p>\n"
        f'{_mark(lines, back, MARK + photo_library.ALBUM, label)}\n<ul class="beside">{cells}</ul>\n'
    )


def _day_page(site: Site, data: Mapping[str, Any], here: str) -> str:
    """Every photo of one day, moment by moment, each with its marks; the ones set aside at the foot."""
    found = data["day"]
    day = found["day"]
    back = f"{here}?day={day}"
    zone = day_start.of(site.lb.meta).zone
    shown = [d["day"] for d in data["days"]]
    ways = [site.link("← one at a time", here)]
    ways += [site.link(f"← {d}", f"{here}?day={d}") for d in [d for d in shown if d < day][-1:]]
    ways += [site.link(f"{d} →", f"{here}?day={d}") for d in [d for d in shown if d > day][:1]]
    out = [
        f"<h1>{day} <small>every photo</small></h1>\n",
        f'<p class="pager">{" ".join(ways)}</p>\n',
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
    """The heart, on or off."""
    on = p["heart"]
    return (
        f'<form class="act" method="post" action="{HEART}">'
        f'<input type="hidden" name="back" value="{back}">'
        f'<input type="hidden" name="photo" value="{escape(",".join(p["lines"]))}">'
        f'<button class="heart" name="act" value="{OFF if on else ON}" aria-pressed="{str(on).lower()}"'
        f' aria-label="heart">♥</button></form>'
    )


def _mark(lines: str, back: str, act: str, label: str) -> str:
    return (
        f'<form class="act" method="post" action="{POST}">'
        f'<input type="hidden" name="back" value="{back}">'
        f'<input type="hidden" name="photo" value="{escape(lines)}">'
        f'<button name="act" value="{act}">{label}</button></form>'
    )


def _story(site: Site, data: Mapping[str, Any], here: str) -> str:
    if not data["kept"]:
        return "<p>No photo has a heart yet.</p>\n"
    back = f"{here}?view={HEARTS}"
    hint = "What was happening? Who was there?"
    out = ['<ol class="photos">\n']
    for p in data["kept"]:
        words = p["words"]["text"] if p["words"] else ""
        photo = p["words"]["photo"] if p["words"] else p["id"]  # the words may be on the double's line
        out.append(
            f'<li id="m-{escape(p["id"])}">{_image(site, p)}\n{_facts(site, p)}'
            f'<div class="acts">{_acts(p, back)}</div>\n'
            f"{_form(TELL, back, words, hint, photo=photo, id=p['id'])}</li>\n"
        )
    out.append("</ol>\n")
    if data["album"] is not None:
        out.append(
            '<p class="mute">To take a photo out of the album, do it in Immich; this page follows.</p>\n'
        )
    return "".join(out)


def _learned(data: Mapping[str, Any], here: str) -> str:
    out = [f'<h2 id="{LESSONS}">What you learned</h2>\n']
    here = f"{here}?view={HEARTS}"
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
    whole = form.get("back", "")
    back = PATH.match(whole.partition("?")[0])
    if back is None or not BACK.match(whole) or act not in (TELL, LEARN) or not offered(site):
        raise ReviewError("the form names its page (back) and the act, tell or learn; nothing was written")
    first, last = stretch(back.group(1), back.group(2))
    here = f"/journeys/{first}/{last}/photos?view={HEARTS}"
    if act == TELL:
        tell(site.lb, form.get("photo", ""), form.get("text", ""))
        return f"{here}#m-{quote(form.get('id', ''), safe='')}"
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
    if "?day=" in whole:
        return f"{whole}#m-{quote(form['photo'].partition(',')[0], safe='')}"
    return whole
