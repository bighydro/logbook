"""`preview/v1` (RFC 0049): a small image of a photo, stored in the record, on a line of its own.

A `photo/v1` line (RFC 0002) points at pixels it does not hold: an Immich asset's are on the owner's
server, by asset id. The line is never rewritten (SPEC §3), so a photo imported before anything here held
its pixels gets them as a second line beside it, as a keeper (RFC 0024) is a second line beside it: the
preview line names the photo line by id and the bytes by a SPEC §1.1 reference under `media`, so the
attachment store holds them for a line that points at them (ADR 0015), and readers join the two by id.

The rules a reader holds a preview to, all here so every reader holds the same ones:

- its `raw_id` is `<photo line id>:preview`, under the photo line's own `source`, so one photo has one
  preview, a run that stopped is resumed by the dedupe on `(source, raw_id)`, and a preview the owner
  retracted is never fetched again (`raw_id_of`);
- it stands only beside its photo line and at that line's tier (`stands_for`): a preview of another
  tier is no preview of it, so a reader's gate on the photo is the gate on its pixels;
- it crosses only beside the photo line it shows (`beside`), as a star crosses only beside its line.

Nothing here opens a socket: what fetched the bytes is the producer's (`contrib/immich_previews.py`)."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from typing import Any

from .chain import Line

KIND = "preview"
PHOTO_KIND = "photo"  # the kind of line a preview shows (RFC 0002)
SCHEMA = "preview/v1"
SIZE = "preview"  # the one size v1 names: the library's preview rendition, never the original
SUFFIX = ":preview"


def raw_id_of(photo_id: str) -> str:
    """The `raw_id` of the preview of the photo line `photo_id`."""
    return f"{photo_id}{SUFFIX}"


def photo_of(line: Line) -> str | None:
    """The id of the photo line a preview line shows; None for any other line."""
    if line.get("kind") != KIND:
        return None
    payload = line.get("payload") or {}
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        return None
    photo = payload.get("photo")
    found = photo.get("line") if isinstance(photo, dict) else None
    return found if isinstance(found, str) and found else None


def media_of(line: Line) -> dict[str, Any] | None:
    """The SPEC §1.1 reference a preview line names, as written; None when it names none."""
    payload = line.get("payload") or {}
    media = payload.get("media") if isinstance(payload, dict) else None
    return media if isinstance(media, dict) else None


def stands_for(preview: Line, photo: Line) -> bool:
    """Whether `preview` is the preview of `photo`: it names the photo line by id, under the photo's
    source and `raw_id_of` its id, at the photo line's tier."""
    return (
        photo_of(preview) == str(photo.get("id"))
        and preview.get("source") == photo.get("source")
        and (preview.get("payload") or {}).get("raw_id") == raw_id_of(str(photo.get("id")))
        and int(preview.get("tier", 0)) == int(photo.get("tier", -1))
    )


def by_photo(
    lines: Iterable[Line], photos: Mapping[str, Line], retracted: Collection[str]
) -> dict[str, Line]:
    """photo line id → its preview line, among `lines`, for the photos of `photos` (id → line): the
    first written that stands for it (`stands_for`) and is not in `retracted`."""
    found: dict[str, Line] = {}
    for line in sorted((x for x in lines if x.get("kind") == KIND), key=lambda x: int(x["seq"])):
        target = photo_of(line)
        if target is None or target in found or str(line["id"]) in retracted:
            continue
        photo = photos.get(target)
        if photo is not None and stands_for(line, photo):
            found[target] = line
    return found


def beside(line: Line, crossing: Collection[str]) -> bool:
    """Whether `line` may cross in a package whose lines are `crossing`: a preview only beside the
    photo line it shows (RFC 0049 rule 4); every other line as it is."""
    if line.get("kind") != KIND:
        return True
    target = photo_of(line)
    return target is not None and target in crossing
