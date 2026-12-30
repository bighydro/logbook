"""`faces/v1` (RFC 0052): who a photo library says is in the photos of a day, now.

A `photo/v1` line (RFC 0002) keeps the library's person ids for the faces it knew when the photo was
read. A library learns faces later: it finds them after the upload, groups them again, merges two groups
into one. None of that changes the photo, so no sync reads it again, and the line is never rewritten
(SPEC §3). A faces line says it instead: for one local day, one library and one tier, the photos whose
line says otherwise, each with the person ids the library gives them now. Ids, never names: a name is a
`resolution/v1` line's (RFC 0006), as for the ids of a photo line.

What every reader holds, here so every reader holds the same:

- the last faces line standing of a `(library, day, tier)` is the one read (`Faces.of`); it replaces the
  one before it by `supersedes`, and a retracted one stands for nothing;
- it speaks for a photo only at the photo line's own tier, so a gate on the photo is the gate on its faces;
- `Faces.on` gives a photo line as a reader of faces takes it: a copy with the ids of now under `people`.
  The line of the record is never touched, and what is exported, hashed or shown as a line is the line;
- it never crosses (`crosses`): it names photos of a day whether or not they cross.

Nothing here opens a socket: what asked the library is the producer's (`contrib/immich_faces.py`)."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from .chain import Line, is_sealed

if TYPE_CHECKING:
    from .index import Index

KIND = "faces"
PHOTO_KIND = "photo"
SCHEMA = "faces/v1"


def crosses(line: Line) -> bool:
    """Whether a line may be in a package or on a shared page as far as this profile goes: any line
    but a faces line."""
    return line.get("kind") != KIND


def library_of(line: Line) -> str:
    """The library of a photo line, as the with module resolves its ids."""
    return str((line.get("payload") or {}).get("library") or line.get("source") or "")


def ids_of(value: object) -> tuple[str, ...]:
    """The person ids of a list as written, each once, in order."""
    found = value if isinstance(value, list) else []
    return tuple(dict.fromkeys(i for i in found if isinstance(i, str) and i))


@dataclass(frozen=True)
class Said:
    """What a faces line says: its key, its id and the photos it names."""

    id: str
    library: str
    day: str
    tier: int
    photos: Mapping[str, tuple[str, ...]]  # asset id → person ids now

    @property
    def key(self) -> tuple[str, str, int]:
        return self.library, self.day, self.tier


def said(line: Line) -> Said | None:
    """A faces line read; None for any other line, one sealed here, or one that is not the profile's."""
    if line.get("kind") != KIND or is_sealed(line):
        return None
    payload = line.get("payload") or {}
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        return None
    library, day, photos = payload.get("library"), payload.get("day"), payload.get("photos")
    if not isinstance(library, str) or not isinstance(day, str) or not isinstance(photos, dict):
        return None
    return Said(
        str(line["id"]),
        library,
        day,
        int(line.get("tier", 0)),
        {str(asset): ids_of(people) for asset, people in photos.items()},
    )


def latest(lines: Iterable[Line]) -> dict[tuple[str, str, int], Said]:
    """`(library, day, tier)` → what the last of `lines` says of it, in chain order."""
    found: dict[tuple[str, str, int], Said] = {}
    for line in sorted(lines, key=lambda x: int(x["seq"])):
        if (one := said(line)) is not None:
            found[one.key] = one
    return found


@dataclass(frozen=True)
class Faces:
    """The faces of a window's photos as the libraries give them now."""

    now: Mapping[tuple[str, str, int], tuple[str, ...]] = field(default_factory=dict)

    @classmethod
    def of(
        cls,
        idx: Index,
        first: str,
        last: str,
        retracted: Collection[str],
        tiers: Sequence[int] | None = None,
        admit: Callable[[Line], bool] | None = None,
        through: int | None = None,
    ) -> Faces:
        """From the faces lines of the local days `[first, last]` and the day on either side (a window
        is read a night past its last day), standing, through the gates `tiers` and `admit` when given, and
        none appended after the seq `through`."""
        before = (date.fromisoformat(first) - timedelta(days=1)).isoformat()
        after = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
        standing = [
            line
            for line in idx.by_kind(KIND, before, after)
            if str(line["id"]) not in retracted
            and (tiers is None or int(line.get("tier", 0)) in tiers)
            and (admit is None or admit(line))
            and (through is None or int(line["seq"]) <= through)
        ]
        return cls.among(standing)

    @classmethod
    def among(cls, standing: Iterable[Line]) -> Faces:
        """From the faces lines standing among lines a reader holds already, any other kind passed by."""
        return cls(
            {
                (one.library, asset, one.tier): people
                for one in latest(standing).values()
                for asset, people in one.photos.items()
            }
        )

    def on(self, line: Line) -> Line:
        """A photo line with the ids of now: the line itself when no faces line speaks for it."""
        if not self.now or line.get("kind") != PHOTO_KIND:
            return line
        payload = line.get("payload") or {}
        people = self.now.get((library_of(line), str(payload.get("asset_id")), int(line.get("tier", 0))))
        if people is None:
            return line
        return {**line, "payload": {**payload, "faces": len(people), "people": list(people)}}

    def over(self, lines: Iterable[Line]) -> list[Line]:
        return [self.on(line) for line in lines]


def draft(
    library: str, day: str, at: str, tz: str | None, tier: int, photos: Mapping[str, Sequence[str]],
    raw_id: str, supersedes: str | None,
) -> dict[str, Any]:  # fmt: skip
    """A `faces/v1` line for one day of one library at one tier; `photos` sorted, so one state of the
    library is one payload."""
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "raw_id": raw_id,
        "library": library,
        "day": day,
        "photos": {asset: sorted(set(photos[asset])) for asset in sorted(photos)},
    }
    if supersedes is not None:
        payload["supersedes"] = supersedes
    return {
        "at": at,
        "end": None,
        "tz": tz,
        "source": library,
        "kind": KIND,
        "tier": tier,
        "payload": payload,
    }
