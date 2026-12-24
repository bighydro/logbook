"""`logbook import attachments immich-previews`: a preview of each Immich photo, stored in the record.

An Immich photo line (RFC 0002, `contrib/adapters/immich.py`) keeps the asset's id and the original's
path, never pixels, so the Day page draws it as a bare file name. This pass, run by hand or on the
schedule, where the network is allowed, asks the owner's own server for one preview rendition per such
photo (`immich.previews`: `GET /api/assets/{id}/thumbnail?size=preview`, under the sync's key, at most
`immich.PREVIEWS_PER_S` a second; never the original), stores the bytes under their digest (SPEC §1.1,
write-once, `Logbook.attach`, sealed as the photo's tier says) and then appends one `preview/v1` line
(RFC 0049) beside the photo line, which names it by id and the bytes by a §1.1 reference. The photo line is
never rewritten. The Library reads the preview line as it reads every line, from the record, and never
opens a socket (`day_photos`).

**Which photos.** The standing (not retracted, not superseded) `photo` lines of source `immich` whose
library is `immich` and that carry an asset id, from the local day `--since` on and to the local day
`--until` when given (one trip's). A photo whose
pixels the store holds already, by a reference of its own or by a preview standing beside it whose file is
there, is **already stored**. One whose preview the owner retracted is **retracted** and never fetched
again (RFC 0049 rule 3). A sealed line this machine cannot open is **sealed** and passed over. The rest are
**without pixels**: they are what the pass fetches, oldest first.

**Pages.** Photos are fetched `PAGE` at a time; each page's files are stored as they arrive and its lines
appended together at the page's end (`Logbook.append_many`, one checkpoint), so a crash loses one page's
lines at most and leaves only files no line names yet, never a line naming a file the store lacks
(ADR 0015). A run stopped anywhere is resumed by running it again: a preview line already written is the
dedupe key, `(source, <photo line id>:preview)`, and its photo counts as already stored. A preview line
whose file has gone is fetched again and its file put back when the bytes are the ones it names
(**restored**); else that photo is counted failed, `changed on the server`, and nothing is written.

**Failures.** One photo's failure is counted by reason and the run goes on: `not on the server` (400, 404),
`not an image a browser draws` (a media type other than JPEG, PNG, GIF or WebP, or bytes that are not what
the type says), `too large` (more than `immich.PREVIEW_MAX_BYTES`), `server error NNN`. A 401 or 403 stops
the run with one line naming the `asset.view` permission the key lacks (`immich.PreviewDenied`); so does a
server that cannot be reached, and `STOP_AFTER` server errors in a row. What was stored before the stop
stays, with its lines.

`--dry-run` asks the server nothing and writes nothing: it counts the photo lines, the ones already
stored, retracted and sealed, and how many it would fetch."""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..core import attachments, previews
from ..core.chain import Line, is_sealed
from ..core.store import Logbook, retractions
from . import day_photos
from .adapters import immich
from .attach import human

PAGE = 100  # photos fetched between two appends: one checkpoint, and a progress line
STOP_AFTER = 20  # server errors in a row that end the run: the server is not well
IN_THE_WAY = "a preview line of another tier"  # its `(source, raw_id)` is taken: nothing can be written
MEDIA_TYPES = {"image/jpg": "image/jpeg", "image/pjpeg": "image/jpeg"}  # spellings of a type `SHOWN` names


@dataclass(frozen=True)
class Photo:
    """A photo line the pass may fetch a preview for."""

    line: Line
    asset_id: str
    expected: str | None = None  # a preview line standing whose file has gone: the digest it names

    @property
    def id(self) -> str:
        return str(self.line["id"])


@dataclass
class Tally:
    photos: int = 0  # immich photo lines standing, in the window
    stored: int = 0  # their pixels are in the store already
    retracted: int = 0  # a preview the owner retracted: not fetched again
    sealed: int = 0  # a sealed line this machine cannot open
    without: int = 0  # no pixels here: what the pass fetches
    fetched: int = 0
    restored: int = 0  # a preview line's file put back
    fetched_bytes: int = 0
    failed: Counter[str] = field(default_factory=Counter)
    not_fetched: int = 0  # left when the run stopped
    stopped: str | None = None  # why the run stopped before the end

    def as_dict(self) -> dict[str, Any]:
        return {
            "photos": self.photos,
            "already_stored": self.stored,
            "retracted": self.retracted,
            "sealed": self.sealed,
            "without_pixels": self.without,
            "fetched": self.fetched,
            "restored": self.restored,
            "bytes": self.fetched_bytes,
            "failed": dict(sorted(self.failed.items())),
            "not_fetched": self.not_fetched,
            "stopped": self.stopped,
        }


def candidates(lb: Logbook, since: str | None, tally: Tally, until: str | None = None) -> list[Photo]:
    """The Immich photo lines without pixels in the store, oldest first; every other one counted in
    `tally`. Through the index: the photo lines, the retractions, the superseded, and each photo's
    preview by its `(source, raw_id)`, a batch at a time."""
    with lb.index() as idx:
        retracted = retractions(idx.retractions())
        superseded = idx.superseded(day_photos.KIND)
        found = [
            line
            for line in idx.by_kind(day_photos.KIND, since, until)
            if line.get("source") == immich.NAME
            and str(line["id"]) not in retracted
            and str(line["id"]) not in superseded
        ]
        keys = [(immich.NAME, previews.raw_id_of(str(line["id"]))) for line in found]
        beside: dict[tuple[str, str], Line] = {}
        for n in range(0, len(keys), 500):
            beside.update(idx.lines_of(keys[n : n + 500]))
    todo: list[Photo] = []
    for line, key in zip(found, keys, strict=True):
        payload = line.get("payload") or {}
        if is_sealed(line):
            tally.photos += 1
            tally.sealed += 1
            continue
        asset_id = payload.get("asset_id")
        if payload.get("library") != immich.NAME or not isinstance(asset_id, str) or not asset_id:
            continue
        tally.photos += 1
        preview = beside.get(key)
        if preview is not None and str(preview["id"]) in retracted:
            tally.retracted += 1
            continue
        if day_photos.stored(lb, line, {str(line["id"]): preview} if preview is not None else {}):
            tally.stored += 1
            continue
        if preview is not None and not previews.stands_for(preview, line):
            # its key is taken by a line that is no preview of it (another tier): never written twice
            tally.failed[IN_THE_WAY] += 1
            continue
        expected = None
        if preview is not None:
            media = previews.media_of(preview) or {}
            digest = media.get("sha256")
            if isinstance(digest, str) and attachments.is_digest(digest):
                expected = digest
        tally.without += 1
        todo.append(Photo(line, asset_id, expected))
    return todo


def run(
    lb: Logbook,
    config: immich.Config | None,
    since: str | None = None,
    dry_run: bool = False,
    say: Callable[[str], None] = lambda text: None,
    until: str | None = None,
) -> Tally:
    """The pass (the module docstring): counts in a `Tally`. `config` may be None on a dry run."""
    tally = Tally()
    todo = candidates(lb, since, tally, until)
    if dry_run or not todo:
        return tally
    assert config is not None
    started = time.monotonic()
    for page in _pages(todo):
        drafts: list[dict[str, Any]] = []
        try:
            _fetch_page(lb, config, page, drafts, tally)
        finally:
            if drafts:
                lb.append_many(drafts)
        if tally.stopped is not None:
            break
        done = tally.fetched + tally.restored + sum(tally.failed.values())
        if done < len(todo):
            say(f"  immich previews: {done:,} of {len(todo):,} in {time.monotonic() - started:,.0f}s")
    tally.not_fetched = len(todo) - tally.fetched - tally.restored - sum(tally.failed.values())
    return tally


def _pages(todo: Sequence[Photo]) -> Iterator[Sequence[Photo]]:
    for n in range(0, len(todo), PAGE):
        yield todo[n : n + PAGE]


def _fetch_page(
    lb: Logbook, config: immich.Config, page: Sequence[Photo], drafts: list[dict[str, Any]], tally: Tally
) -> None:
    """Fetch one page's previews: each file stored as it arrives, each new line's draft added to
    `drafts`; a stop (a refused key, a server not reached, too many errors) says why in `tally`."""
    by_asset: dict[str, list[Photo]] = {}
    for photo in page:
        by_asset.setdefault(photo.asset_id, []).append(photo)
    in_a_row = 0
    try:
        for asset_id, got in immich.previews(config, list(by_asset)):
            for photo in by_asset[asset_id]:
                reason = _keep(lb, photo, got, drafts, tally)
                if reason is not None:
                    tally.failed[reason] += 1
            in_a_row = in_a_row + 1 if isinstance(got, str) and got.startswith("server error") else 0
            if in_a_row >= STOP_AFTER:
                tally.stopped = f"{STOP_AFTER} server errors in a row; the server is not answering well"
                return
    except immich.PreviewDenied as e:
        tally.stopped = str(e)
    except OSError as e:
        tally.stopped = f"immich at {config.url} could not be reached: {e}"


def _keep(
    lb: Logbook, photo: Photo, got: immich.Preview | str | None, drafts: list[dict[str, Any]], tally: Tally
) -> str | None:
    """Store one answer and draft its line; the reason it failed, or None."""
    if got is None:
        return "not on the server"
    if isinstance(got, str):
        return got
    media_type = MEDIA_TYPES.get(got.media_type, got.media_type)
    if media_type not in day_photos.SHOWN or not day_photos.draws(got.data[:12], media_type):
        return "not an image a browser draws"
    tier = int(photo.line["tier"])
    reference = attachments.reference(got.data, media_type)
    if photo.expected is not None:  # a preview line standing whose file has gone
        if reference["sha256"] != photo.expected:
            return "changed on the server"
        lb.attach(got.data, tier)
        tally.restored += 1
        tally.fetched_bytes += len(got.data)
        return None
    lb.attach(got.data, tier)  # the file before the line that names it (ADR 0015)
    tally.fetched += 1
    tally.fetched_bytes += len(got.data)
    drafts.append(draft(photo.line, reference))
    return None


def draft(photo: Line, media: dict[str, Any]) -> dict[str, Any]:
    """The `preview/v1` line (RFC 0049) for `photo`, whose preview's bytes `media` names: at the photo's
    `at`, `tz` and tier, under its source, so it is on the photo's day and crosses where it does."""
    payload = photo.get("payload") or {}
    shown: dict[str, Any] = {"line": str(photo["id"]), "asset_id": payload["asset_id"]}
    shown["library"] = immich.NAME
    if isinstance(payload.get("file_name"), str):
        shown["file_name"] = payload["file_name"]
    return {
        "at": photo["at"],
        "end": None,
        "tz": photo.get("tz"),
        "source": photo["source"],
        "kind": previews.KIND,
        "tier": int(photo["tier"]),
        "payload": {
            "schema": previews.SCHEMA,
            "raw_id": previews.raw_id_of(str(photo["id"])),
            "photo": shown,
            "size": previews.SIZE,
            "media": media,
        },
    }


# -- the counts as words -------------------------------------------------------------------------------


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def rows(tally: Tally, dry_run: bool) -> Iterator[str]:
    """The run's summary, one line, then a line when it stopped and why."""
    parts = [f"{tally.stored:,} already stored"]
    if tally.retracted:
        parts.append(f"{tally.retracted:,} retracted")
    if tally.sealed:
        parts.append(f"{tally.sealed:,} sealed, not opened here")
    parts.append(f"{tally.without:,} without pixels")
    text = f"immich: {_plural(tally.photos, 'photo line')}: {', '.join(parts)}"
    if dry_run:
        seconds = tally.without / immich.PREVIEWS_PER_S
        about = f"{seconds:,.0f} s" if seconds < 120 else f"{seconds / 60:,.0f} min"
        yield (
            f"{text}; would fetch {_plural(tally.without, 'preview')}, at most {immich.PREVIEWS_PER_S:g} a"
            f" second (about {about}); nothing asked, nothing written"
        )
        return
    done = f"{tally.fetched:,} fetched ({human(tally.fetched_bytes)})"
    if tally.restored:
        done += f", {tally.restored:,} restored"
    failed = sum(tally.failed.values())
    done += f", {failed:,} failed"
    if failed:
        done += " (" + ", ".join(f"{reason} {n:,}" for reason, n in sorted(tally.failed.items())) + ")"
    if tally.not_fetched:
        done += f", {tally.not_fetched:,} not fetched"
    yield f"{text}: {done}"
    if tally.stopped is not None:
        yield f"stopped: {tally.stopped}"


# -- what `status` and `doctor` count ------------------------------------------------------------------


@dataclass(frozen=True)
class Held:
    """The Immich photos of a record as the store holds them: `photos` standing lines whose originals
    stay in Immich (by design, never this store's), `previews` of them standing beside them (RFC 0049),
    of which `present` have their file in the store and `missing` do not (a file gone: that is broken),
    and `without` photos with no preview yet (not broken: the pass has not fetched one)."""

    photos: int
    previews: int
    present: int
    missing: int

    @property
    def without(self) -> int:
        return self.photos - self.previews

    def as_dict(self) -> dict[str, int]:
        return {
            "photos": self.photos,
            "previews": self.previews,
            "present": self.present,
            "missing": self.missing,
            "without": self.without,
        }


def held(lines: Iterable[Line], retracted: Collection[str], present: Callable[[str], bool]) -> Held:
    """`Held` from the record's photo and preview lines (any others are passed over) and the ids
    `retracted`; `present(sha256)` says whether the store holds a file."""
    photos: dict[str, Line] = {}
    shown: list[Line] = []
    for line in lines:
        if str(line.get("id")) in retracted or line.get("source") != immich.NAME:
            continue
        if line.get("kind") == day_photos.KIND and (line.get("payload") or {}).get("library") == immich.NAME:
            photos[str(line["id"])] = line
        elif line.get("kind") == previews.KIND:
            shown.append(line)
    found = previews.by_photo(shown, photos, retracted)
    here = 0
    for line in found.values():
        digest = (previews.media_of(line) or {}).get("sha256")
        here += 1 if isinstance(digest, str) and attachments.is_digest(digest) and present(digest) else 0
    return Held(len(photos), len(found), here, len(found) - here)


def held_text(h: Held) -> str:
    """`Held` in words, one sentence: what the originals are, then what the store holds of them."""
    text = (
        f"immich: {_plural(h.photos, 'photo line')}, the originals in Immich and never in this store;"
        f" {h.present:,} with a preview here"
    )
    if h.missing:
        text += f", {h.missing:,} whose preview file the store lacks"
    if h.without:
        text += f", {h.without:,} without one yet (`logbook import attachments immich-previews`)"
    return text
