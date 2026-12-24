"""A trip's photos in the owner's photo library, as the photo review reads and marks them.

The library is where the curated photos live: a **favourite** there is a photo the owner would show to
anyone, an **album** is one trip or one theme. The review (`journey_photos`) shows both marks and takes
them, and opens no socket, so between the two stands this bookkeeping, `state/photo-library.json`
(`STATE_FILE`): for a stretch of days its **shelf**, the album it fills and what the library said when it
was last asked (which photos are favourites, which are in the album, which in another), and the owner's
**wishes**, the marks made on the page that the library has not been told yet. `immich_marks` asks the
library and tells it.

A wish wins over what the library said until it is told; then the library's word stands, so a mark made
there shows here at the next asking. Nothing here is a line: the marks are the library's, as its albums
are, and the record keeps the owner's words. Losing the file loses the wishes not told yet and no mark
that was.

Every change made to the library is written to `state/photo-library-log.jsonl` (`LOG_FILE`) before it is
asked for and again once it was answered: which photos, which mark and what it was before."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

from ..core.store import Logbook

STATE_FILE = PurePosixPath("state/photo-library.json")  # record-relative
LOG_FILE = PurePosixPath("state/photo-library-log.jsonl")
FAVOURITE, ALBUM = "favourite", "album"  # the two marks
MARKS = (FAVOURITE, ALBUM)


@dataclass(frozen=True)
class Shelf:
    """One stretch of days and the album it fills. Photos are named by the library's own ids."""

    first: str
    last: str
    album: str
    album_id: str | None = None  # None until the album is found or made
    read_at: str | None = None  # when the library was last asked
    favourites: frozenset[str] = frozenset()
    members: frozenset[str] = frozenset()  # in this album
    elsewhere: frozenset[str] = frozenset()  # in another of the owner's albums
    wishes: Mapping[str, Mapping[str, bool]] = field(default_factory=dict)  # photo → mark → wanted

    def said(self, asset: str, mark: str) -> bool:
        """What the library said when it was last asked."""
        return asset in (self.favourites if mark == FAVOURITE else self.members)

    def has(self, asset: str, mark: str) -> bool:
        """The mark as the owner last left it, here or there."""
        return self.wishes.get(asset, {}).get(mark, self.said(asset, mark))

    def waits(self, asset: str, mark: str) -> bool:
        return mark in self.wishes.get(asset, {})

    @property
    def waiting(self) -> int:
        """How many marks the library has not been told."""
        return sum(len(marks) for marks in self.wishes.values())

    def wishing(self, assets: Iterable[str], mark: str, wanted: bool) -> Shelf:
        """With `mark` wanted, or not, on each of `assets`; a wish the library already meets is none."""
        wishes = {asset: dict(marks) for asset, marks in self.wishes.items()}
        for asset in assets:
            marks = wishes.setdefault(asset, {})
            marks.pop(mark, None)
            if self.said(asset, mark) != wanted:
                marks[mark] = wanted
        return replace(self, wishes={asset: marks for asset, marks in wishes.items() if marks})

    def met(self) -> Shelf:
        """Without the wishes the library meets by now."""
        found = self
        for asset, marks in self.wishes.items():
            for mark, wanted in marks.items():
                if self.said(asset, mark) == wanted:
                    found = found.wishing([asset], mark, wanted)
        return found


def shelves(root: Path) -> list[Shelf]:
    """The shelves kept, `[]` when there are none or the file does not read."""
    try:
        rows = json.loads(root.joinpath(*STATE_FILE.parts).read_text(encoding="utf-8"))["shelves"]
        return [_shelf(row) for row in rows]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def _shelf(row: Mapping[str, Any]) -> Shelf:
    date.fromisoformat(row["first"]), date.fromisoformat(row["last"])
    return Shelf(
        first=str(row["first"]),
        last=str(row["last"]),
        album=str(row["album"]),
        album_id=row.get("album_id"),
        read_at=row.get("read_at"),
        favourites=frozenset(row.get("favourites") or []),
        members=frozenset(row.get("members") or []),
        elsewhere=frozenset(row.get("elsewhere") or []),
        wishes={
            str(asset): {mark: bool(marks[mark]) for mark in MARKS if mark in marks}
            for asset, marks in (row.get("wishes") or {}).items()
        },
    )


def shelf_of(root: Path, first: str, last: str) -> Shelf | None:
    """The shelf of the days FIRST to LAST: the one sharing most days with them, when it holds half of
    them at least. So a part of a trip fills the trip's album, and a recomputed bound loses nothing."""
    a, z = date.fromisoformat(first), date.fromisoformat(last)

    def shared(shelf: Shelf) -> int:
        start, end = date.fromisoformat(shelf.first), date.fromisoformat(shelf.last)
        return (min(z, end) - max(a, start)).days + 1

    found = max(shelves(root), key=shared, default=None)
    return found if found is not None and 2 * shared(found) >= (z - a).days + 1 else None


def keep(lb: Logbook, shelf: Shelf) -> None:
    """`shelf` written in place of the one of its days. The caller holds the record's writer lock."""
    rows = [s for s in shelves(lb.root) if (s.first, s.last) != (shelf.first, shelf.last)]
    state = {"shelves": [_row(s) for s in sorted([*rows, shelf], key=lambda s: (s.first, s.last))]}
    path = lb.root.joinpath(*STATE_FILE.parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes((json.dumps(state, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    os.replace(temporary, path)


def _row(shelf: Shelf) -> dict[str, Any]:
    return {
        "first": shelf.first,
        "last": shelf.last,
        "album": shelf.album,
        "album_id": shelf.album_id,
        "read_at": shelf.read_at,
        "favourites": sorted(shelf.favourites),
        "members": sorted(shelf.members),
        "elsewhere": sorted(shelf.elsewhere),
        "wishes": {asset: dict(marks) for asset, marks in sorted(shelf.wishes.items())},
    }


def wish(lb: Logbook, first: str, last: str, assets: Iterable[str], mark: str, wanted: bool) -> bool:
    """The owner's mark on `assets`, kept until the library is told. False when the days have no shelf."""
    with lb.writer():
        shelf = shelf_of(lb.root, first, last)
        if shelf is None:
            return False
        keep(lb, shelf.wishing(assets, mark, wanted))
    return True


def log(lb: Logbook, entry: Mapping[str, Any]) -> None:
    """One line at the end of `LOG_FILE`."""
    path = lb.root.joinpath(*LOG_FILE.parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as out:
        out.write((json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8"))
