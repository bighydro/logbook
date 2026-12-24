"""`logbook import attachments immich-marks FIRST LAST`: the favourites and the album of a stretch of
days, between the photo review and the owner's Immich.

The pass asks the server which photos of the days are favourites, which are in the stretch's album and
which in another (`photo_library.Shelf`), and says what the owner's marks on the review page would change
there. With `--write`, and only then, it makes those changes, asks again, and says what the server holds
now. `--limit N` tells it of N photos at most.

**What it may change** is this list, and there is no other request that writes in this module:

- `PUT /api/assets` with `ids` and `isFavorite`, and no other field;
- `POST /api/albums` with `albumName`, and no other field: the album is the owner's alone;
- `PUT /api/albums/{id}/assets` with `ids`: photos put into that one album.

It never deletes, never takes a photo out of an album (the owner does that in Immich, and the review
follows), and never fills an album shared with anyone or by a link.

**Two keys.** Reading uses the sync's own (`LOGBOOK_IMMICH_KEY`: `asset.read` and `album.read`). Writing
uses `LOGBOOK_IMMICH_WRITE_KEY`, which must hold exactly `RIGHTS`: the pass asks the server what the key
may do (`GET /api/api-keys/me`) and refuses one that may do more, a deletion above all, or less.
`asset.update` allows more than a favourite (dates, places, hiding a photo); Immich has no narrower
right, so the narrowness is this module's.

Every change is logged before it is asked for and after it was answered (`photo_library.LOG_FILE`). A
photo is written only when the server listed it among the days' photos in the same run. Made for Immich
3.4; stdlib urllib, no dependency."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from ..core.store import Logbook, now_utc
from . import photo_library
from .adapters import immich
from .photo_library import ALBUM, FAVOURITE, Shelf

WRITE_ENV = "LOGBOOK_IMMICH_WRITE_KEY"
RIGHTS = ("asset.update", "album.create", "albumAsset.create")
READS = ("asset.read", "album.read")
PAGE_SIZE = 1000  # Immich's ceiling on `size`
BATCH = 100  # photos in one change
PAGES = 1000  # more pages than any stretch has: a walk that does not end is an error


class Stop(Exception):
    """Why the pass went no further, in words for the owner."""


@dataclass(frozen=True)
class Plan:
    """What the server would be told: photo ids, by what is done to them."""

    favourite: tuple[str, ...]
    unfavourite: tuple[str, ...]
    add: tuple[str, ...]
    gone: tuple[str, ...]  # marked on the page, and not among the days' photos on the server
    held: int  # marks left for another run by the limit

    @property
    def empty(self) -> bool:
        return not (self.favourite or self.unfavourite or self.add)

    @property
    def photos(self) -> set[str]:
        return {*self.favourite, *self.unfavourite, *self.add}


@dataclass(frozen=True)
class Report:
    shelf: Shelf
    plan: Plan
    photos: int  # of the days, on the server
    makes: bool  # the album is not there yet
    albums: tuple[tuple[str, int], ...]  # the owner's albums with photos of the days: name, photos in all
    written: bool = False
    missed: int = 0  # marks asked for that the server does not show afterwards

    def as_dict(self) -> dict[str, Any]:
        return {
            "from": self.shelf.first,
            "to": self.shelf.last,
            "album": self.shelf.album,
            "album_exists": not self.makes,
            "photos": self.photos,
            "favourites": len(self.shelf.favourites),
            "in_album": len(self.shelf.members),
            "in_another_album": len(self.shelf.elsewhere),
            "albums": [{"name": name, "photos": n} for name, n in self.albums],
            "favourite": len(self.plan.favourite),
            "unfavourite": len(self.plan.unfavourite),
            "add": len(self.plan.add),
            "not_on_the_server": len(self.plan.gone),
            "left_for_later": self.plan.held,
            "written": self.written,
            "missed": self.missed,
        }


def run(
    lb: Logbook,
    config: immich.Config,
    first: str,
    last: str,
    album: str | None = None,
    write_key: str | None = None,
    limit: int | None = None,
) -> Report:
    """The pass. Without `write_key` the server is only read. `album` names the album the first time, and
    is the shelf's own after. `Stop` when it cannot go on; what was changed before it is logged."""
    kept = next((s for s in photo_library.shelves(lb.root) if (s.first, s.last) == (first, last)), None)
    if kept is None:
        if not (album and album.strip()):
            raise Stop("these days have no album yet: name one with --album, an old one or a new one")
        kept = Shelf(first, last, album.strip())
    elif album and album.strip() != kept.album:
        if kept.members or any(ALBUM in marks for marks in kept.wishes.values()):
            raise Stop(f"these days fill the album {kept.album!r} already, and it holds photos of theirs")
        kept = replace(kept, album=album.strip(), album_id=None)
    if write_key is not None:
        _check(immich.Config(config.url, write_key))
    shelf, there, found, albums = _ask(config, kept)
    shelf = _store(lb, shelf)
    plan = _plan(shelf, there, limit)
    near = _near(albums, first, last)
    report = Report(shelf, plan, len(there), found is None, near)
    if write_key is None or plan.empty:
        return report
    if plan.add and found is not None and _shared(found):
        raise Stop(f"the album {shelf.album!r} is shared; this pass fills only an album that is yours alone")
    shelf = _tell(lb, immich.Config(config.url, write_key), shelf, plan)
    shelf, there, _found, albums = _ask(config, shelf)
    missed = sum(not shelf.said(i, FAVOURITE) for i in plan.favourite)
    missed += sum(shelf.said(i, FAVOURITE) for i in plan.unfavourite)
    missed += sum(not shelf.said(i, ALBUM) for i in plan.add)
    shelf = _store(lb, shelf)
    return Report(shelf, plan, len(there), False, _near(albums, first, last), True, missed)


def _store(lb: Logbook, asked: Shelf) -> Shelf:
    """What the server said, kept with the wishes as they stand now: the page may have taken more while
    the server was asked."""
    with lb.writer():
        days = (asked.first, asked.last)
        now = next((s for s in photo_library.shelves(lb.root) if (s.first, s.last) == days), asked)
        shelf = replace(asked, wishes=now.wishes).met()
        photo_library.keep(lb, shelf)
    return shelf


# -- asking -----------------------------------------------------------------------------------------------


def _ask(
    config: immich.Config, shelf: Shelf
) -> tuple[Shelf, set[str], Mapping[str, Any] | None, list[Mapping[str, Any]]]:
    """The shelf as the server has it, the ids of the days' photos, the shelf's album or None while there
    is none, and every album the owner has."""
    # a day wider on both sides: the server's day is not the owner's, and the page asks by id
    start = (date.fromisoformat(shelf.first) - timedelta(days=1)).isoformat()
    end = (date.fromisoformat(shelf.last) + timedelta(days=2)).isoformat()
    days = {"takenAt": {"gte": f"{start}T00:00:00.000Z", "lt": f"{end}T00:00:00.000Z"}}
    albums: list[Mapping[str, Any]] = [
        a for a in _call(config, "GET", "/api/albums?isOwned=true") if isinstance(a, dict)
    ]
    found = _album(albums, shelf)
    there = set(_ids(config, days))
    favourites = set(_ids(config, {**days, "isFavorite": {"eq": True}}))
    members = set() if found is None else set(_ids(config, {"albumIds": {"any": [str(found["id"])]}}))
    elsewhere = set(_ids(config, {**days, "hasAlbums": {"eq": True}})) - members
    asked = replace(
        shelf,
        album=shelf.album if found is None else str(found["albumName"]),
        album_id=None if found is None else str(found["id"]),
        read_at=now_utc(),
        favourites=frozenset(favourites),
        members=frozenset(members),
        elsewhere=frozenset(elsewhere),
    )
    return asked, there, found, albums


def _album(albums: Sequence[Mapping[str, Any]], shelf: Shelf) -> Mapping[str, Any] | None:
    if shelf.album_id is not None:
        found = [a for a in albums if a.get("id") == shelf.album_id]
        if not found:
            raise Stop(f"the album {shelf.album!r} is no longer in Immich; nothing was changed")
        return found[0]
    named = [a for a in albums if str(a.get("albumName")).strip().casefold() == shelf.album.casefold()]
    if len(named) > 1:
        raise Stop(f"Immich has {len(named)} albums named {shelf.album!r}; rename all but one")
    return named[0] if named else None


def _shared(album: Mapping[str, Any]) -> bool:
    return bool(album.get("shared") or album.get("hasSharedLink")) or len(album.get("albumUsers") or []) > 1


def _near(albums: Sequence[Mapping[str, Any]], first: str, last: str) -> tuple[tuple[str, int], ...]:
    """The albums whose own days touch these, the largest first."""
    out = [
        (str(a.get("albumName")), int(a.get("assetCount") or 0))
        for a in albums
        if str(a.get("startDate") or "9999")[:10] <= last and str(a.get("endDate") or "")[:10] >= first
    ]
    return tuple(sorted(out, key=lambda row: (-row[1], row[0])))


def _ids(config: immich.Config, wanted: Mapping[str, Any]) -> Iterator[str]:
    """The ids of every photo and video `wanted` finds, trashed ones left out."""
    cursor: str | None = None
    for _page in range(PAGES):
        body: dict[str, Any] = {
            "orderBy": {"field": "fileCreatedAt", "direction": "asc"},
            "size": PAGE_SIZE,
            "filter": dict(wanted),
        }
        if cursor:
            body["cursor"] = cursor
        page = _call(config, "POST", "/api/search/metadata", body)["assets"]
        items = page.get("items") or []
        yield from (str(asset["id"]) for asset in items if not asset.get("isTrashed"))
        following = page.get("nextCursor")
        if not following or not items:
            return
        if following == cursor:
            raise Stop("Immich gave the same page twice; nothing was changed")
        cursor = str(following)
    raise Stop("Immich's list did not end; nothing was changed")


def _plan(shelf: Shelf, there: set[str], limit: int | None) -> Plan:
    """The wishes as changes, oldest id first, for `limit` photos at most."""
    wished = sorted(shelf.wishes)
    todo = [asset for asset in wished if asset in there]
    now = set(todo if limit is None else todo[:limit])

    def those(mark: str, wanted: bool) -> tuple[str, ...]:
        return tuple(a for a in todo if a in now and shelf.wishes[a].get(mark) is wanted)

    return Plan(
        favourite=those(FAVOURITE, True),
        unfavourite=those(FAVOURITE, False),
        add=those(ALBUM, True),
        gone=tuple(a for a in wished if a not in there),
        held=sum(len(shelf.wishes[a]) for a in todo if a not in now),
    )


# -- telling ----------------------------------------------------------------------------------------------


def _check(config: immich.Config) -> None:
    """The write key holds `RIGHTS` and nothing else, by the server's own word; `Stop` otherwise."""
    held = set(_call(config, "GET", "/api/api-keys/me").get("permissions") or [])
    more, less = sorted(held - set(RIGHTS)), sorted(set(RIGHTS) - held)
    if more:
        raise Stop(
            f"the write key may do more than this needs ({', '.join(more)}); make one with only"
            f" {', '.join(RIGHTS)}. Nothing was changed"
        )
    if less:
        raise Stop(f"the write key lacks {', '.join(less)}; nothing was changed")


def _tell(lb: Logbook, config: immich.Config, shelf: Shelf, plan: Plan) -> Shelf:
    """The plan, made. The shelf, with its album's id once it is made."""

    def change(act: str, ids: Sequence[str], ask: Callable[[], Any], **more: Any) -> Any:
        entry = {"at": now_utc(), "act": act, "photos": list(ids), **more}
        photo_library.log(lb, {**entry, "state": "asked"})
        try:
            answer = ask()
        except Stop as e:
            photo_library.log(lb, {**entry, "at": now_utc(), "state": "failed", "why": str(e)})
            raise
        photo_library.log(lb, {**entry, "at": now_utc(), "state": "done"})
        return answer

    for wanted, assets in ((True, plan.favourite), (False, plan.unfavourite)):
        for ids in _batches(assets):
            body = {"ids": ids, "isFavorite": wanted}
            change(
                "favourite" if wanted else "unfavourite",
                ids,
                lambda body=body: _call(config, "PUT", "/api/assets", body),  # type: ignore[misc]
                was=not wanted,
            )
    if not plan.add:
        return shelf
    if shelf.album_id is None:
        made = change(
            "create album",
            [],
            lambda: _call(config, "POST", "/api/albums", {"albumName": shelf.album}),
            album=shelf.album,
        )
        shelf = _store(lb, replace(shelf, album_id=str(made["id"])))
    path = f"/api/albums/{quote(str(shelf.album_id), safe='')}/assets"
    for ids in _batches(plan.add):
        change(
            "add to album",
            ids,
            lambda ids=ids: _call(config, "PUT", path, {"ids": ids}),  # type: ignore[misc]
            album=shelf.album,
            album_id=shelf.album_id,
        )
    return shelf


def _batches(assets: Sequence[str]) -> Iterator[list[str]]:
    for n in range(0, len(assets), BATCH):
        yield list(assets[n : n + BATCH])


def _call(config: immich.Config, method: str, path: str, body: Mapping[str, Any] | None = None) -> Any:
    """One request, the only network call in this module; `Stop` for a refusal or no answer."""
    headers = {"x-api-key": config.key, "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = Request(f"{config.url.rstrip('/')}{path}", data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=immich.TIMEOUT_S) as response:
            text = response.read().decode("utf-8")
    except HTTPError as e:
        e.close()
        if e.code in immich.DENIED:
            needs = ", ".join(READS if method == "GET" or "search" in path else RIGHTS)
            raise Stop(f"Immich refused the key ({e.code}, {method} {path}); it needs {needs}") from None
        raise Stop(f"Immich answered {e.code} to {method} {path}") from None
    except (OSError, UnicodeDecodeError) as e:
        raise Stop(f"Immich at {config.url} could not be reached: {e}") from None
    try:
        return json.loads(text) if text.strip() else None
    except ValueError:
        raise Stop(f"Immich's answer to {method} {path} does not read") from None


# -- the report as words ----------------------------------------------------------------------------------


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def rows(report: Report) -> Iterator[str]:
    shelf, plan = report.shelf, report.plan
    yield (
        f"{shelf.first} to {shelf.last}: about {_plural(report.photos, 'photo')} and videos in Immich,"
        f" {_plural(len(shelf.favourites), 'favourite')}, {len(shelf.members):,} in {shelf.album!r},"
        f" {len(shelf.elsewhere):,} in another album"
    )
    if report.makes:
        yield f"there is no album {shelf.album!r} yet"
    if report.albums:
        yield "albums that touch these days: " + ", ".join(f"{n} ({c:,})" for n, c in report.albums[:8])
    if plan.gone:
        yield f"{_plural(len(plan.gone), 'marked photo')} not among these days in Immich: left alone"
    changes = [
        text
        for assets, text in (
            (plan.favourite, f"make {_plural(len(plan.favourite), 'photo')} a favourite"),
            (plan.unfavourite, f"take the favourite off {_plural(len(plan.unfavourite), 'photo')}"),
            (plan.add, f"put {_plural(len(plan.add), 'photo')} in {shelf.album!r}"),
        )
        if assets
    ]
    if not changes:
        yield "no mark waits; nothing to change"
        return
    if not report.written:
        yield f"would {', '.join(changes)}; nothing was changed (--write does it)"
    elif report.missed:
        yield f"asked Immich to {', '.join(changes)}; {_plural(report.missed, 'mark')} it does not show"
    else:
        yield f"done, and Immich shows it: {', '.join(changes)}"
    if plan.held:
        yield f"{_plural(plan.held, 'mark')} left for another run"
