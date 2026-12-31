"""The Day page's photos: where a photo's pixels are on this machine, and the photo review's passes.

A photo line points at pixels it does not hold (RFC 0002). Its thumbnail is shown only when the
record's own attachment store (SPEC §1.1) holds them: a reference under one of `REFERENCES` that names
an image and whose `path` is `attachments/<sha256>`, or one that names the file by its digest and the
`local_path` its library keeps it under (`extra.media`, what a phone's backup or a folder leaves on the
line: the bytes may be stored later, `logbook import attachments`), and a file that is there and begins
as a type every browser draws (`SHOWN`, `MAGIC`) or as an iPhone's HEIC, which is served as a JPEG made
of it here (`heic`). The bytes say the type, not the name: an export calls many a JPEG `.HEIC`. Sealed
or not: a sealed file (RFC 0029 §7) is opened with this machine's identity first, and is no thumbnail
when it holds none or one that does not open it.
Anything else — a HEIC where nothing can make a JPEG of it (`undrawn`), an asset only Immich holds, a
file missing — is no thumbnail, and the page counts it instead of drawing a broken image. Nothing here
opens a socket or asks a library: the Immich adapter keeps the asset's id and the original's path,
never a URL, and the page never fetches one.

A photo line that holds no reference of its own may have a preview beside it (RFC 0049, `preview/v1`):
a line of its own, written later by `logbook import attachments immich-previews`, that names the photo
line by id and the preview's bytes by a §1.1 reference under `media`. Its pixels are the photo's
thumbnail under the same rules, when the preview stands for the photo (`previews.stands_for`: the
photo's source, `<id>:preview`, the photo's tier) and is not retracted. The Day page reads the day's
lines already, previews among them, and hands them in (`previews`); any other caller has the preview
looked up through the index, by its `(source, raw_id)`, one photo at a time (`preview_of`). The page
still never fetches: the pass that did ran earlier, where the network is allowed.

The photo review at the foot of a Day lists the day's photos with no star standing. *Star* is
`stars.star` (a `memory` keeper, RFC 0024); *Not a keeper* is no line: RFC 0024 rule 3 has a producer
never write "not a keeper" and RFC 0041 rule 4 has a star never say "not starred", so the owner's no
is the review's own bookkeeping, `state/photo-review.json` (`STATE_FILE`), as the places review kept
its rejections before 0.7: the photo ids passed over, so the review does not ask again. It is written
under the record's writer lock, never read by any reader but the review, and losing it only asks
again. Starring a photo passed over still stars it."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple

from ..core import attachments, previews, sealing
from ..core.chain import AGE_MAGIC, Line
from ..core.index import RETRACTED
from ..core.store import Logbook
from . import heic

REFERENCES = ("media", "attachments", "attachment", "file", "content")  # where a §1.1 reference may sit
HEIC = heic.MEDIA_TYPES[0]
SHOWN = ("image/jpeg", "image/png", "image/gif", "image/webp")  # what every browser draws
MAGIC = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": (b"RIFF",),
}
STATE_FILE = PurePosixPath("state/photo-review.json")  # record-relative: the photos passed over
KIND = "photo"


class Stored(NamedTuple):
    """A photo's pixels in the attachment store: the file's name (its digest) and its media type."""

    sha256: str
    media_type: str


Previews = Mapping[str, Line]  # photo line id → its preview line standing (`previews.by_photo`)


def stored(lb: Logbook, line: Line, beside: Previews | None = None) -> Stored | None:
    """The pixels of a photo line in the record's own store, when the page can draw them; else None. Its
    type is what its first bytes say, `image/heic` for one `opened` makes a JPEG of.
    A plain file is judged by its first bytes; a sealed one is opened to judge it (`opened` serves it).
    The line's own references first, then its preview's: from `beside` when the caller read the
    previews already (the Day page), else looked up (`preview_of`)."""
    for sha256 in _candidates(lb, line, beside):
        kind = type_of(_head(lb, sha256) or b"")
        if kind in SHOWN or (kind == HEIC and heic.decoder() is not None):
            return Stored(sha256, kind)
    return None


def opened(lb: Logbook, line: Line, beside: Previews | None = None) -> tuple[Stored, bytes] | None:
    """`stored`, with the pixels read once: what `/photo/ID` sends, a HEIC as the JPEG made of it; None
    when nothing here draws."""
    for sha256 in _candidates(lb, line, beside):
        found = _drawable(lb, sha256)
        if found is not None:
            return found
    return None


def undrawn(lb: Logbook, line: Line) -> bool:
    """Whether the store holds a photo line's pixels as a HEIC and this machine has nothing to make a
    JPEG of it with (`heic.decoder`): it is here, and needs only the extra."""
    if heic.decoder() is not None:
        return False
    return any(heic.is_heic(_head(lb, sha256) or b"") for sha256 in _references(line))


def _drawable(lb: Logbook, sha256: str) -> tuple[Stored, bytes] | None:
    head = _head(lb, sha256)
    if head is None:
        return None
    kind = type_of(head)
    if kind in SHOWN:
        data = pixels(lb, Stored(sha256, kind))
        return None if data is None else (Stored(sha256, kind), data)
    if kind != HEIC or heic.decoder() is None:
        return None

    def read() -> bytes | None:
        return pixels(lb, Stored(sha256, HEIC))

    if sealing.is_sealed_file(lb.root / attachments.DIR / sha256):  # its plaintext is never on the disk
        data = read()
        made = None if data is None else heic.jpeg_of(data)
    else:
        made = heic.kept_or_made(heic.folder_of(str(lb.meta.get("owner_id"))), sha256, read)
    return None if made is None else (Stored(sha256, "image/jpeg"), made)


def _candidates(lb: Logbook, line: Line, beside: Previews | None) -> Iterator[str]:
    """The digests of a photo line's own references, then, when it has none to the store, its preview's
    (RFC 0049)."""
    yield from _references(line)
    if line.get("kind") != KIND or _places(line):
        return
    found = beside.get(str(line.get("id"))) if beside is not None else preview_of(lb, line)
    if found is not None and previews.stands_for(found, line):
        yield from _in_store(previews.media_of(found))


def preview_of(lb: Logbook, line: Line) -> Line | None:
    """The preview line standing for the photo line `line` (`previews.stands_for`, not retracted),
    looked up through the index by its `(source, raw_id)`; None when there is none."""
    key = (str(line.get("source")), previews.raw_id_of(str(line.get("id"))))
    with lb.index() as idx:
        found = idx.lines_of([key]).get(key)
        if found is None or not previews.stands_for(found, line):
            return None
        taken = idx.db.execute(f"SELECT 1 FROM lines WHERE id = ? AND id IN ({RETRACTED})", (found["id"],))
        return None if taken.fetchone() is not None else found


def refers(lb: Logbook, line: Line) -> bool:
    """Whether a photo line names pixels of its own the store may draw: by a §1.1 reference, the file
    not looked at, or by its library's name for a file the store has been given."""
    if _places(line):
        return True
    return any((lb.root / attachments.DIR / sha256).is_file() for sha256 in _references(line))


def _places(line: Line) -> bool:
    """Whether a photo line has a §1.1 reference to the store, one with its `path`."""
    return any(True for ref in _held(line) if ref.get("path") is not None for _ in _in_store(ref))


def _references(line: Line) -> Iterator[str]:
    """The digests of the images a photo line names in the store."""
    for ref in _held(line):
        yield from _in_store(ref)


def _held(line: Line) -> Iterator[dict[str, Any]]:
    """The objects under `REFERENCES` of a photo line's payload and its `extra`."""
    if line.get("kind") != KIND:
        return
    payload = line.get("payload") or {}
    extra = payload.get("extra")
    for holder in (payload, extra if isinstance(extra, dict) else {}):
        for key in REFERENCES:
            value = holder.get(key)
            for ref in value if isinstance(value, list) else [value]:
                if isinstance(ref, dict):
                    yield ref


def _in_store(ref: object) -> Iterator[str]:
    """The digest `ref` names, when it is an image the store holds or may be given: a §1.1 reference
    into the store, or a library's own name for the file (`local_path`, `attachments.references`), whose
    type may be left out (Apple Photos' is)."""
    if not isinstance(ref, dict):
        return
    sha, path, media = ref.get("sha256"), ref.get("path"), ref.get("media_type")
    if not isinstance(sha, str) or not attachments.is_digest(sha):
        return
    if path is None:
        if isinstance(ref.get("local_path"), str) and (media is None or _image(media)):
            yield sha
    elif isinstance(path, str) and PurePosixPath(path).parts == (attachments.DIR, sha) and _image(media):
        yield sha


def _image(media: object) -> bool:
    return media in SHOWN or media in heic.MEDIA_TYPES


def _head(lb: Logbook, sha256: str) -> bytes | None:
    """The first bytes of a stored photo's plaintext: a plain file's read as they are, a sealed one's
    opened with this machine's identity; None when it is not there or does not open here."""
    try:
        with (lb.root / attachments.DIR / sha256).open("rb") as fh:
            head = fh.read(len(AGE_MAGIC))  # long enough for the age marker and every type's magic
    except OSError:
        return None
    if not head.startswith(AGE_MAGIC):
        return head
    if not lb.identities:
        return None
    plain = pixels(lb, Stored(sha256, ""))
    return plain[:12] if plain is not None else None


def type_of(head: bytes) -> str:
    """The media type a file beginning `head` is: one of `SHOWN`, `HEIC`, or "" for any other."""
    if heic.is_heic(head):
        return HEIC
    return next((media for media in SHOWN if draws(head, media)), "")


def draws(head: bytes, media_type: str) -> bool:
    """Whether bytes beginning `head` are what `media_type` says, so a browser draws them."""
    if media_type not in MAGIC:
        return False
    if not any(head.startswith(magic) for magic in MAGIC[media_type]):
        return False
    return media_type != "image/webp" or head[8:12] == b"WEBP"


def pixels(lb: Logbook, found: Stored) -> bytes | None:
    """The plaintext of a stored photo, or None when the file is gone or cannot be opened here."""
    try:
        return attachments.read_bytes(lb.root, found.sha256, lb.identities)
    except (OSError, sealing.SealError):
        return None


def state_path(root: Path) -> Path:
    return Path(root).joinpath(*STATE_FILE.parts)


def passed(root: Path) -> frozenset[str]:
    """The photo line ids the owner passed over in the review (`Not a keeper`); none when the file is
    missing or not what it should be (the review then asks again: nothing is lost but a click)."""
    try:
        data = json.loads(state_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    found = data.get("passed") if isinstance(data, dict) else None
    return frozenset(i for i in found if isinstance(i, str)) if isinstance(found, list) else frozenset()


def pass_over(lb: Logbook, photo: str, at: str) -> bool:
    """Pass over the photo line `photo` (`Not a keeper`), at `at`: its id kept in `STATE_FILE`,
    under the record's writer lock, written to a temporary name and renamed into place. False when
    it was passed over already, and nothing written."""
    with lb.writer():
        path = state_path(lb.root)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        rows = data.get("passed") if isinstance(data, dict) else None
        ids = [i for i in rows if isinstance(i, str)] if isinstance(rows, list) else []
        if photo in ids:
            return False
        state: dict[str, Any] = {"passed": [*ids, photo], "updated_at": at}
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_bytes((json.dumps(state, indent=2) + "\n").encode("utf-8"))
        os.replace(temporary, path)
    return True


def starred_first(ids: Iterable[str], starred: Mapping[str, object]) -> list[str]:
    """`ids` with the starred ones first (RFC 0041), each side in the order given."""
    ordered = list(ids)
    return [i for i in ordered if i in starred] + [i for i in ordered if i not in starred]
