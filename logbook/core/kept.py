"""A reading kept between heads: what a whole-record reader keeps beside the index, so the next reading
reads only what was appended since (`people.read_whole`, `promises.extract` over the whole record;
ADR 0025, phase 5 of the Library's rebuild).

A kept reading is a cache, never a line: a JSON file in the cache folder beside the index
(`<cache dir>/logbook/<owner_id>/`, RFC 0029 §8), never in the record's folder, written 0600 and moved
into place whole. Deleting it loses nothing: the next reading reads the whole record again. Each is
stamped (`stamp`) with what it was read under besides the lines: the code that read it (a digest of
the modules' source, so a changed rule never reads a kept answer of the old one), `logbook.json`
without its head and seq, whether the sealed lines open, and every settings file beside the chain
(`places.json`, `assets.json`, `policy/`). A stamp that differs, and a file that does not read, is a
reading made again from the lines.

What it holds names the record's people and counts their lines. On a sealed record (recipients in
`logbook.json`, RFC 0029) that is never written to this disk in plain text: the reading is kept in this
process's memory instead, for its life, and a file left from before is removed (`on_disk`; RFC 0047
§15). The owner may allow the files with `"plaintext_cache": true` in `logbook.json` (docs/sealing.md);
they are then 0600, readable by the record's user alone, as on a record that seals nothing."""

from __future__ import annotations

import contextlib
import copy
import functools
import hashlib
import json
import os
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import AbstractContextManager
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import sealing
from .index import Index
from .store import Logbook

CORE = Path(__file__).resolve().parent
PLAIN = "plaintext_cache"  # the key of logbook.json: true lets a sealed record keep readings on this disk
_MEMORY: dict[Path, bytes] = {}  # the readings a sealed record keeps, by where the file would be
_IN_MEMORY: set[Path] = set()  # where a reading is kept in memory, not on the disk (`path`)
_SWEPT: set[Path] = set()  # the folders cleared of kept files in this process, while that holds
_TABLES: dict[tuple[Path, str], tuple[str, Any]] = {}  # an observed table in memory: its stamp, its rows


def on_disk(lb: Logbook) -> bool:
    """Whether readings of the record's lines may be kept on this disk in plain text: always for a
    record that seals nothing; for a sealed one (recipients in `logbook.json`, RFC 0029) only when the
    owner says so, `"plaintext_cache": true` in `logbook.json` (off by default; docs/sealing.md). What
    is read of a sealed record's tier 2 and 3 lines otherwise stays in memory for the life of the
    process: the kept readings here, the review pages' observed tables and the Library's built pages."""
    meta = lb.meta
    return not sealing.recipients_of(meta) or meta.get(PLAIN) is True


@functools.cache
def code_digest(*files: str) -> str:
    """A digest of the source of `files` (paths), and of every module of `logbook/core`, which every
    reader builds on: read once a process."""
    whole = hashlib.sha256()
    for path in sorted({*(str(p) for p in CORE.glob("*.py")), *files}):
        try:
            whole.update(Path(path).read_bytes())
        except OSError:
            whole.update(b"-")
    return whole.hexdigest()


def stamp(lb: Logbook, *extra: str) -> str:
    """What a kept reading was read under besides the lines (see the module), and `extra`."""
    meta = {k: v for k, v in lb.meta.items() if k not in ("head", "seq")}
    parts = [json.dumps(meta, sort_keys=True), str(bool(lb.identities)), *extra]
    files: Iterable[Path] = [
        lb.root / "places.json",
        lb.root / "assets.json",
        *sorted((lb.root / "policy").glob("*")),
    ]
    for f in files:
        try:
            parts.append(f"{f.name} {hashlib.sha256(f.read_bytes()).hexdigest()}")
        except OSError:
            parts.append(f"{f.name} -")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def path(lb: Logbook, name: str) -> Path | None:
    """Where the kept reading `name` lives: beside the index; None for a record whose index is not the
    plain one (the MCP server's `GatedLogbook`, which serves only what its gate lets through): it keeps
    nothing and reads every line each time, so a reading never crosses from one to the other. On a
    sealed record that may not keep readings on this disk (`on_disk`), the reading is kept in this
    process's memory under that path (`load`, `save`), and every kept file there from before is removed
    (`_sweep`), whatever reading it was."""
    if type(lb).index is not Logbook.index:
        return None
    folder = lb.index_path.parent
    at = folder / name
    if on_disk(lb):
        _IN_MEMORY.discard(at)
        _MEMORY.pop(at, None)
        _SWEPT.discard(folder)
    else:
        _IN_MEMORY.add(at)
        if folder not in _SWEPT:
            _sweep(folder)
            _SWEPT.add(folder)
        at.unlink(missing_ok=True)
    return at


def _sweep(folder: Path) -> None:
    """Every kept reading in `folder` removed (the JSON files beside the index, and the half-written ones
    a crash left, `.<name>.<pid>.<thread>.tmp`), whichever reading kept it: a gate's, a window's, one no
    reader asks for again. Never the index, nor the Library's folder."""
    try:
        found = list(folder.iterdir())
    except OSError:
        return
    for f in found:
        if (f.suffix == ".json" or (f.name.startswith(".") and f.name.endswith(".tmp"))) and f.is_file():
            f.unlink(missing_ok=True)


def off_disk(idx: Index, kind: str) -> None:
    """The rows of `kind` an observed table of the review pages (`Index.store_observed`, RFC 0037) held
    in the index file from before, removed: for a record that may not keep them there (`on_disk`)."""
    if idx.observed_stamp(kind):
        idx.store_observed(kind, [], {})


def observed[T](lb: Logbook, kind: str, stamp: Mapping[str, str], build: Callable[[], T]) -> T:
    """An observed table of the review pages for a record that may not keep it on this disk
    (`on_disk`, `off_disk`): built by `build` and kept in this process's memory while `stamp` holds,
    handed out as a copy each time, so a reader that changes what it was given never changes what is
    kept. A record whose index is not the plain one (`path`) keeps nothing: it builds each time."""
    if type(lb).index is not Logbook.index:
        return build()
    key, mark = (lb.index_path, kind), json.dumps(dict(stamp), sort_keys=True)
    found = _TABLES.get(key)
    if found is None or found[0] != mark:
        found = (mark, build())
        _TABLES[key] = found
    held: T = copy.deepcopy(found[1])
    return held


def load(at: Path | None) -> dict[str, Any] | None:
    """The kept reading at `at`, or None when there is none or it does not read."""
    if at is None:
        return None
    try:
        data = json.loads(_MEMORY[at] if at in _IN_MEMORY else at.read_bytes())
    except (OSError, ValueError, KeyError):
        return None
    return data if isinstance(data, dict) else None


def save(at: Path | None, data: Mapping[str, Any]) -> None:
    """`data` at `at`, 0600 from its first byte, moved into place whole; nothing when the cache folder
    cannot be written (the next reading reads the whole record), or for no path (`path`). In memory,
    never on the disk, where `path` said so: the same bytes a file would hold, so a reader that changes
    what it loaded never changes what is kept. Each thread writes a temporary file of its own, so two
    saving at once (`logbook serve` answers on threads) never move each other's bytes, nor, on Windows,
    a file the other still holds open; a temporary file that cannot be removed either is left."""
    if at is None:
        return
    if at in _IN_MEMORY:
        _MEMORY[at] = json.dumps(data, separators=(",", ":")).encode("utf-8")
        return
    tmp = at.with_name(f".{at.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(json.dumps(data, separators=(",", ":")).encode("utf-8"))
        os.replace(tmp, at)
    except OSError:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)


# The whole-record readings every person's page waits for, by the file each is kept in: minutes each on a
# large record. The processes of one Library build take turns at each (`alone`).
BY_ONE = (
    "people-whole.json",
    "people-to-end.json",
    "contacts-whole.json",
    "contacts-to-end.json",
    "promises-whole.json",
    "people-observed.json",
)
_TURNS: dict[str, AbstractContextManager[Any]] = {}  # in a build's worker: a lock for each of `BY_ONE`


def take_turns(turns: Mapping[str, AbstractContextManager[Any]]) -> None:
    """From here on this process takes turns with the others that hold the same locks (`alone`)."""
    _TURNS.clear()
    _TURNS.update(turns)


@contextlib.contextmanager
def alone(at: Path | None) -> Iterator[None]:
    """Around loading, reading on and saving the kept reading at `at`: in a build's worker (`take_turns`)
    one process at a time, so when who is who changed one of them reads the whole record and the others
    wait for what it keeps, instead of each reading every line. Anywhere else, and for a reading that is
    not kept on the disk (the others could not load it), it waits for nobody."""
    turn = None if at is None or at in _IN_MEMORY else _TURNS.get(at.name)
    with turn if turn is not None else contextlib.nullcontext():
        yield


def read_on(idx: Index, held: Mapping[str, Any], files: Mapping[str, str], overlay: Iterable[str]) -> bool:
    """Whether a reading kept in file order (`held`: the `seq` and `head` it read through) reads on from
    there with only the lines appended since: the chain is the one it read (the line at its seq has its
    head), nothing of `overlay` was appended, and every kind of `files` (a kind → the last month file
    the reading holds a line of) has no line appended into an earlier month file, and none that
    supersedes another. A line appended to a file the reading holds is after every line of it there,
    so the reading in file order is the same."""
    seq, _head = idx.indexed()
    since = int(held.get("seq") or 0)
    if since > seq:
        return False
    if since and ((line := idx.by_seq(since)) is None or str(line.get("hash")) != str(held.get("head"))):
        return False
    appended = idx.appended_files(since)
    if any(kind in appended for kind in overlay):
        return False
    for kind, last in files.items():
        if kind in appended and (appended[kind][0] < last or appended[kind][1]):
            return False
    return True


SETTLED_DAYS = 7  # a line this late is still read on, whichever month its day is in (`settled_file`)


def settled_file(idx: Index, kinds: Iterable[str], ahead: Iterable[str] = ("event",)) -> str:
    """The month file a reading of `kinds` in file order may be kept through: the last one a line of
    them is in up to `SETTLED_DAYS` before their newest line. The kinds of `ahead` are written before
    their day comes (a calendar's entries months from now), so they never say which line is the newest
    while another kind has one: kept through *their* last file, a reading would stand on a month to
    come, and every line of today would be one into an earlier file, which reads the record again.
    The files after it are few and are read each time. Empty when there is none."""
    kinds, ahead = tuple(kinds), set(ahead)
    newest = [at for kind in kinds if kind not in ahead and (at := _last_at(idx, kind))] or [
        at for kind in kinds if (at := _last_at(idx, kind))
    ]
    if not newest:
        return ""
    before = (date.fromisoformat(max(newest)[:10]) - timedelta(days=SETTLED_DAYS)).isoformat()
    files = [
        idx.db.execute(
            "SELECT file FROM lines WHERE kind = ? AND at < ? ORDER BY at DESC LIMIT 1", (kind, before)
        ).fetchone()
        for kind in kinds
    ]
    return max((str(f[0]) for f in files if f is not None), default="")


def _last_at(idx: Index, kind: str) -> str:
    found = idx.db.execute("SELECT at FROM lines WHERE kind = ? ORDER BY at DESC LIMIT 1", (kind,)).fetchone()
    return "" if found is None else str(found[0])


def past(file: str) -> str:
    """The bound just past a month file, by the path's order (`Index.of_kind`'s `files`, whose second
    bound is left out): `(None, past(f))` is every file through `f`, `(past(f), None)` every one after."""
    return f"{file} "


def unread(idx: Index, held: Mapping[str, Any], kinds: Iterable[str], through: str) -> set[str]:
    """Which of `kinds`, each kept on its own in file order through the month file `through` (`held`,
    `read_on`), are read whole again: a line of the kind came since for an earlier file, or one that
    supersedes another. The other kinds read on."""
    appended = idx.appended_files(int(held.get("seq") or 0))
    return {k for k in kinds if k in appended and (appended[k][0] < through or appended[k][1])}


def unchanged(idx: Index, held: Mapping[str, Any], first: str, last: str, overlay: Iterable[str]) -> bool:
    """Whether a kept reading of the local days `[first, last]` (`held`: the `seq` and `head` it read
    through) reads the same now: the chain is the one it read, and since then nothing of `overlay` was
    appended, no line that supersedes another (it may name a line of those days), and no line of them."""
    seq, _head = idx.indexed()
    since = int(held.get("seq") or 0)
    if since > seq:
        return False
    if since and ((line := idx.by_seq(since)) is None or str(line.get("hash")) != str(held.get("head"))):
        return False
    rows = idx.db.execute(
        "SELECT DISTINCT kind, day_local, supersedes IS NOT NULL FROM lines WHERE seq > ?", (since,)
    ).fetchall()
    shut = set(overlay)
    return not any(str(kind) in shut or sup or first <= str(day) <= last for kind, day, sup in rows)
