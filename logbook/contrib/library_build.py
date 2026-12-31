"""The Library built ahead of time: every door and shelf of `logbook serve` written as files after the
06:00 close and after each act on a page, and served from them (RFC 0047 §8, phase 4 of the Library's
rebuild).

A page is the bytes `serve.Site.respond` renders for its address, kept with the status, the policy
and the location it was answered with, so a built page is the page the server would have rendered at
the moment of the build, byte for byte, with one sentence added to its footer saying when that was.
The server answers a GET from the build when the build holds the address, and renders only what the
build does not hold: today's Day, whose shape moves with the clock (RFC 0043 §5), the redirect of
`/today`, a photo's pixels, and an address no build has written yet, which it renders once and adds
to the build (`Library.keep`), so the next visit is a file. Nothing a page shows is computed while a
browser waits for a door.

Where: the folder `library/` beside the index, in the cache folder (`<cache dir>/logbook/<owner_id>/`,
RFC 0029 §8), never in the record's own folder, so no export, vault, crossing or copy of the record
ever carries it. The folder is 0700 and every file 0600 (on the platforms that have modes): the pages
hold what the Library shows, every tier of it, so only the record's user reads them. A sealed record
(RFC 0029) builds none of it unless the owner turns on `plaintext_cache` in `logbook.json`
(`kept.on_disk`, `allowed`; docs/sealing.md), not even pages of tier 1, which still name who is who
from tier 2 resolutions: the server renders every page as it is asked for, and a build left from
before is removed (`Sealed`, `clear`). A file is named
by the SHA-256 of its address, not by the address, so `/People` and `/people` are never one file on a
filesystem that does not tell case apart, and no address becomes a path. `pages.json` names each:
`{"version", "built": {when, head, seconds, pages, written, tiers}, "pages": {address: {file, status,
csp, location, etag, at, head, asked, tiers, seq, settled}}}`, written whole and moved into place, so a
reader never sees half of it, and only under `building.lock`. `tiers` is the gate a page was built
through (null: every tier, the server's); a page is served only to a site of that gate, and one that
names none (written before the gate was kept) to none. `settled` is the stamp it was rendered under
(`settled`: the settings, logbook's version and its code): a build, and above all one that goes on
from a build that stopped, reuses only a page of its own stamp and renders every other again, and
it is whole (`built.full`) only when every page it names was written at its stamp. `beside` is the files
of `state/` that page alone reads (`PAGE_STATE`: Today's runs that called a model, a Day's photos passed
over, a week's censuses), as they stood when it was read: one of them written again is that page's
change and no other's.

A build is one process's at a time: `building.lock` is created exclusively and holds the pid; a
second build finds it and returns, a lock whose pid is gone is taken over. The server takes it too, for
the moment it writes `pages.json` (a page added on demand, the pages an act dropped), or writes under
the hold of its own process's build: while another process builds, the server writes nothing there,
and a page it dropped stays dropped in its memory until a build writes that page anew. The build
writes only the files whose bytes changed (`vault.write`'s rule) and removes the pages it no longer
names.

What is built (`targets`): the doors and shelves (`DOORS`), the Days of the last fortnight but today,
and the detail pages the doors link to, up to `EACH` of each kind (the people, journeys, orgs, ideas,
goals and promises at the top of their shelves, a year's or a page's variant of a shelf), and every
address the server added on demand (`asked`), the latest `ASKED` of them. A full build renders every
one; `build(only=...)` renders the addresses given, as the server's rebuild after an act does first
for the pages the act changed."""

from __future__ import annotations

import concurrent.futures
import concurrent.futures.process
import contextlib
import hashlib
import html
import json
import multiprocessing
import os
import re
import secrets
import shutil
import sqlite3
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path, PurePath, PurePosixPath
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from ..core import day_start, kept, sealing, stays, stopping, store
from ..core import index as index_module
from ..core.store import Logbook, _alive
from . import close_log, day_photos, heic, spend

if TYPE_CHECKING:
    from ..core.flights import Airports
    from ..core.index import Index
    from .serve import Response, Site

VERSION = 2  # 2: each page names the stamp it was rendered under (`Page.settled`); a 1 is not read
FOLDER = "library"
MANIFEST = "pages.json"
LOCK = "building.lock"
SERVER = "server.json"  # the process whose server builds these pages itself (`Rebuilder`)
# the doors and shelves of the Library today (RFC 0047 §9 maps each to its door)
DOORS = (
    "/",
    "/shelves",
    "/ask",  # Ask (`door_ask`): the field and its sentence; an answer is built once it is asked
    "/days",
    "/trips",
    "/journeys",
    "/people",
    "/places",
    "/world",
    "/manifest",
    "/manifest/people",
    "/ideas",
    "/promises",
    "/goals",
    "/agents",
    "/assets",
    "/gaps",
    "/life",
    "/gear/sources",  # the gear's parts (`door_gear`); `/gear` and `/gear/build` say how the build stands now
    "/gear/crossings",
    "/gear/agents",
    "/gear/manifest",
    "/gear/manifest/people",
    "/gear/assets",
)
LOGGED = ("/life/chapters", "/life/voyage")  # beside the doors, the pages a log may name whole (`_shape`)
EVERYWHERE = ("retraction", "resolution", "entity", "entity-review", "people-review")  # who is who
DAY_PAGE = re.compile(r"^/day/(\d{4}-\d{2}-\d{2})$")
YEAR_PAGE = re.compile(r"^(/[a-z]+)\?year=\d{4}$")  # a year's page: its pager names every year
JOURNEY_PAGE = re.compile(r"^/journeys/(\d{4}-\d{2}-\d{2})/(\d{4}-\d{2}-\d{2})$")
RECENT_DAYS = 14  # the Days of the last fortnight are built; today's is always rendered live
EACH = 60  # detail pages of one kind the build follows from the doors
ASKED = 500  # addresses the server added on demand, the latest kept and rebuilt
DETAIL = re.compile(r"^/(people|places|journeys|org|idea|goals|promises|day)/")
HREF = re.compile(r"""href\s*=\s*["']([^"']*)["']""", re.I)
# pixels from the attachment store (cheap, and not a page); the labelling game, whose queue an answer moves,
# and a video's file; a cut, whose tiers are the asker's (`relive_cut.gate`)
LIVE_PREFIXES = ("/photo/", "/videos/", "/relive/cut")
LIVE_REVIEW = re.compile(r"^/journeys/[0-9-]{10}/[0-9-]{10}/photos(?:\.json)?(?:\?|$)")  # an answer moves it
LIVE_PAGES = (
    "/today",
    "/gear",
    "/gear/build",
    "/people/questions",
)  # a redirect to today's Day; the gear and its build, as now
FOOTER = "</footer>"
NOTE_START = ' · <span class="built">built '.encode()  # where `stamped`'s note begins
REPLACE_TRIES = 40  # Windows: a file held open by a reader is replaced again for up to two seconds
WORKERS_ENV, WORKERS_MOST = "LOGBOOK_BUILD_WORKERS", 4  # a build's processes from the command line
WORKERS_FROM = 100_000  # lines: a smaller record builds in one process
SLOWEST = 5  # the pages a build names as its slowest
SAVE_EVERY = 50  # a build names its pages in `pages.json` this many at a time, and at its end
LEAVE_S = 30.0  # a build's worker processes have this long to leave once it is done; then they are stopped
CLOSE_MOST = timedelta(hours=3)  # a close running longer than this no longer holds the server's build back
LOOK_S = 2.0  # how often a build that gives way looks whether it should, while its workers render
LOCK_WAIT_S = 2.0  # a build waits this long for a lock another process holds (the server's, for a write)
LOCK_YOUNG_S = 5.0  # a lock that names no process yet is another's, being written, for this long


class Busy(Exception):
    """Another process is building the Library now."""


class GaveWay(Exception):
    """The build was asked to give way (`build(give_way=…)`): the pages it made are kept, and the next
    build goes on from them."""


class Sealed(Exception):
    """The record is sealed and the owner has not let its pages be kept on this disk: nothing is built."""


SEALED = (
    "a sealed record keeps no built page on this disk, so nothing is built and every page is rendered"
    f' as it is asked for; "{kept.PLAIN}": true in logbook.json allows it (docs/sealing.md)'
)


def allowed(lb: Logbook) -> bool:
    """Whether the Library's pages may be built on this disk: on a record that seals nothing, or that
    the owner lets keep its readings there (`kept.on_disk`). Never on a sealed one otherwise, not even
    pages of tier 1: they name who is who from the resolutions, which are tier 2."""
    return kept.on_disk(lb)


def clear(lb: Logbook) -> None:
    """The built pages removed, folder and all: what a sealed record may not keep (`allowed`). Not
    while another live process builds them: its own end, or the next build, removes them."""
    folder = folder_of(lb)
    try:
        pid = int(json.loads((folder / LOCK).read_bytes()).get("pid", 0))
    except (OSError, ValueError, AttributeError):
        pid = 0
    if pid and (pid == os.getpid() or _alive(pid)):
        return  # this process's own build removes them when it ends (`build`)
    shutil.rmtree(folder, ignore_errors=True)


def close_running(lb: Logbook) -> bool:
    """Whether another process runs the 06:00 close now (`state/close.json`), begun no more than
    `CLOSE_MOST` ago: the server's build leaves the machine to it."""
    found = close_log.running(lb.root)
    if found is None or not found.alive or (close_log.read(lb.root) or {}).get("pid") == os.getpid():
        return False
    return close_log.now() - found.began < CLOSE_MOST


def server_builds(lb: Logbook) -> bool:
    """Whether a server of another process is running that builds these pages itself (`Rebuilder`)."""
    pid = (_lock_of(folder_of(lb) / SERVER) or {}).get("pid")
    return isinstance(pid, int) and pid > 0 and pid != os.getpid() and _alive(pid)


def folder_of(lb: Logbook) -> Path:
    """`<cache dir>/logbook/<owner_id>/library/`, beside the index: never inside the record."""
    return sealing.cache_dir(os.environ) / str(lb.meta.get("owner_id")) / FOLDER


def address(path: str, query: str = "") -> str:
    """The address a page is kept under: its path, and its query as asked (`?` and all)."""
    return path + (f"?{query}" if query else "")


def gate(tiers: Iterable[int] | None) -> list[int] | None:
    """The gate a page is built and served through, as `pages.json` records it: its tiers in order, or
    None for every tier (a site with no gate, the server's)."""
    return None if tiers is None else sorted({int(t) for t in tiers})


def file_name(target: str) -> str:
    return hashlib.sha256(target.encode("utf-8")).hexdigest() + ".html"


def _private_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):  # Windows has no modes to speak of; the folder is the user's
        os.chmod(path, 0o700)


def _write_private(path: Path, data: bytes) -> None:
    """`data` at `path`, 0600 from its first byte: written to a sibling created with that mode, then
    moved into place, so no reader sees half a page and no other user ever could read it. Windows
    refuses to replace a file another thread holds open (the server reading the page it replaces):
    the move is tried again for a moment, and the reader is done by then."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if sys.platform != "win32" or attempt == REPLACE_TRIES - 1:
                    raise
                time.sleep(0.05)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _stamp(instant: datetime) -> str:
    return instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def stamped(body: bytes, when: str) -> bytes:
    """The page with one sentence in its footer saying when it was built: the moment, in the words
    and the zone the footer already uses (`built 06:02`), so a page that is not this minute's says so."""
    marker = FOOTER.encode("utf-8")
    if marker not in body:
        return body
    note = f' · <span class="built">built {html.escape(when)}</span>'.encode()
    head, _, tail = body.rpartition(marker)
    return head + note + marker + tail


def restamp(body: bytes, when: str, changed: str | None = None) -> bytes:
    """A built page's footer note said again as it is served: `built 06:02` as of the moment it is
    served (`built 9 Dec 06:02` once that is another day), and when the record has lines the build
    has not read (`changed`, the moment the record last changed), a second sentence saying so, so a
    page older than the last sync shows it. The page as it was written when the note is the same."""
    marker = FOOTER.encode("utf-8")
    head, found, tail = body.rpartition(marker)
    start = head.rfind(NOTE_START)
    if not found or start < 0:
        return body
    note = f' · <span class="built">built {html.escape(when)}</span>'
    if changed is not None:
        said = f"the record changed at {html.escape(changed)}, after this build"
        note += f' · <span class="built stale">{said}</span>'
    return head[:start] + note.encode("utf-8") + marker + tail


@dataclass
class Page:
    """One built page as `pages.json` names it."""

    file: str
    status: int
    csp: str | None
    location: str | None
    etag: str
    at: str
    head: str
    asked: bool = False
    reads: list[Any] | None = None  # [first, last, kinds]: what the page said it was made of (`Site.reads`)
    tiers: list[int] | None = None  # the gate it was built through (`gate`); None: every tier
    seq: int | None = None  # the record's seq the page read up to; None: not said
    settled: str | None = None  # the stamp it was rendered under (`settled`); None: not said
    beside: str = ""  # the files of `state/` it alone reads, as they stood (`Beside.of`); "": none
    gated: bool = True  # whether `pages.json` names its gate: a page that does not is served to no gate

    def to_json(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if k != "gated"}

    def serves(self, tiers: Iterable[int] | None) -> bool:
        """Whether the page may answer a site reading through `tiers`: built through that very gate."""
        return self.gated and self.tiers == gate(tiers)


def _page(v: object) -> Page | None:
    """One entry of `pages.json`, or None for one this version did not write."""
    if not isinstance(v, dict) or not isinstance(v.get("file"), str) or not isinstance(v.get("status"), int):
        return None
    csp, location = v.get("csp"), v.get("location")
    return Page(
        file=v["file"],
        status=v["status"],
        csp=csp if isinstance(csp, str) else None,
        location=location if isinstance(location, str) else None,
        etag=str(v.get("etag") or ""),
        at=str(v.get("at") or ""),
        head=str(v.get("head") or ""),
        asked=bool(v.get("asked")),
        reads=_reads(v.get("reads")),
        tiers=_tiers(v.get("tiers")),
        seq=v["seq"] if isinstance(v.get("seq"), int) and not isinstance(v.get("seq"), bool) else None,
        settled=v["settled"] if isinstance(v.get("settled"), str) else None,
        beside=v["beside"] if isinstance(v.get("beside"), str) else "",
        gated="tiers" in v and (v["tiers"] is None or _tiers(v["tiers"]) is not None),
    )


def _tiers(v: object) -> list[int] | None:
    """A page's gate as `pages.json` holds it: a list of tiers, else None."""
    if not isinstance(v, list) or not all(isinstance(t, int) and not isinstance(t, bool) for t in v):
        return None
    return gate(v)


def _reads(v: object) -> list[Any] | None:
    """A page's `reads` as `pages.json` holds it, or None for one that says nothing or does not read."""
    if not isinstance(v, list) or len(v) != 3 or not all(isinstance(d, str) for d in v[:2]):
        return None
    kinds = v[2]
    return [v[0], v[1], [str(k) for k in kinds]] if isinstance(kinds, list) else None


class Library:
    """The build's folder as the server reads and adds to it. Thread-safe: the manifest is read again
    when its file changes, and every change to it is one write under one lock."""

    def __init__(self, lb: Logbook, folder: Path | None = None, now: Callable[[], datetime] | None = None):
        self.lb = lb
        self.folder = folder if folder is not None else folder_of(lb)
        self.now = now or (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._seen: tuple[int, int] | None = None
        self._pages: dict[str, Page] = {}
        self._built: dict[str, Any] = {}
        self._dirty = False  # pages added (`put(save=False)`) and not yet in `pages.json`
        # `building.lock`, as this process holds it: how many hold it (a build, and the server's writes
        # meanwhile), and whether a build is one of them; changed under `_hold`
        self._hold = threading.Lock()
        self._holders = 0
        self._building = False
        self._token = secrets.token_hex(8)  # in the lock this Library writes: whose it is
        # pages an act dropped: the record's seq after the act, by address; such a page is not served
        # until one that read that far is written (another build, begun before the act, may write the
        # page as it read it, whether or not the drop could be written to `pages.json`)
        self._hidden: dict[str, int] = {}

    # -- reading ---------------------------------------------------------------------------------------
    def _load(self) -> None:
        """`pages.json` read again when it changed on disk; never over pages this process added and
        has not saved yet (`_dirty`), which the next `save` writes."""
        if self._dirty:
            return
        manifest = self.folder / MANIFEST
        try:
            st = manifest.stat()
        except OSError:
            self._seen, self._pages, self._built = None, {}, {}
            return
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp == self._seen:
            return
        try:
            data = json.loads(manifest.read_bytes())
        except (OSError, ValueError):
            return  # moved into place whole: a bad file is not ours to read; the next build rewrites it
        if not isinstance(data, dict) or data.get("version") != VERSION:
            self._seen, self._pages, self._built = stamp, {}, {}
            return
        pages = data.get("pages")
        self._pages = {
            str(k): page
            for k, v in (pages.items() if isinstance(pages, dict) else ())
            if (page := _page(v)) is not None
        }
        built = data.get("built")
        self._built = dict(built) if isinstance(built, dict) else {}
        self._seen = stamp

    def pages(self) -> dict[str, Page]:
        with self._lock:
            self._load()
            return dict(self._pages)

    def built(self) -> dict[str, Any]:
        """The last build: `when`, `head`, `seconds`, `pages`, `written`; empty before the first."""
        with self._lock:
            self._load()
            return dict(self._built)

    def page(self, target: str, stamp: str | None = None) -> tuple[Page, bytes] | None:
        """The built page at `target` and its bytes; None when the build does not hold it, or, given
        the `stamp` the server reads under now (`settled`), when the page was rendered under another
        or names none, or a file it alone reads was written since (`Beside`): a page of older settings
        or an older logbook is never answered as current."""
        with self._lock:
            self._load()
            found = self._pages.get(target)
            dropped = self._hidden.get(target)
        if found is None or (dropped is not None and (found.seq is None or found.seq < dropped)):
            return None
        if stamp is not None and (found.settled != stamp or found.beside != Beside(self.lb).of(target)):
            return None
        try:
            body = (self.folder / found.file).read_bytes()
        except OSError:
            return None
        return (found, body) if intact(found, body) else None

    def intact(self, target: str) -> bool:
        """Whether the page the manifest names at `target` is the one its file holds (`intact`)."""
        with self._lock:
            self._load()
            found = self._pages.get(target)
        if found is None:
            return False
        try:
            return intact(found, (self.folder / found.file).read_bytes())
        except OSError:
            return False

    # -- writing ---------------------------------------------------------------------------------------
    def _save(self, pages: Mapping[str, Page], built: Mapping[str, Any]) -> None:
        """`pages.json`, whole, moved into place. Under `_lock`, and with `building.lock` held by this
        process (`_holding`). `Sealed` on a record that may not keep its pages here (`allowed`)."""
        if not allowed(self.lb):
            raise Sealed(SEALED)
        if self._holders <= 0:
            raise Busy("pages.json is written only under the build lock")
        data = {
            "version": VERSION,
            "built": dict(built),
            "pages": {k: pages[k].to_json() for k in sorted(pages)},
        }
        _private_folder(self.folder)
        _write_private(self.folder / MANIFEST, (json.dumps(data, indent=1) + "\n").encode("utf-8"))
        self._seen = None  # read it back as written, mtime and all
        self._dirty = False

    def put(
        self,
        target: str,
        response: Response,
        head: str,
        asked: bool = False,
        save: bool = True,
        tiers: Iterable[int] | None = None,
        seq: int | None = None,
        settled: str | None = None,
        beside: str | None = None,
    ) -> Page:
        """`response` kept at `target`, as read through `tiers` (`gate`) up to `seq` under the stamp
        `settled` (the settings and the code it was rendered under, `settled`) and with the files it
        alone reads as in `beside` (`Beside.of`, taken before it was read; as they stand now when not
        given): its bytes with the build's footer note, its file written when the bytes changed, the
        manifest naming it (written now, or
        with `save` False at the build's next `save`, so a build of hundreds of pages writes `pages.json`
        a few times, not once each). `Sealed` on a record that may not keep its pages here (`allowed`),
        before anything is written; with `save`, `Busy` while another process holds the build lock,
        and nothing written."""
        if not allowed(self.lb):
            raise Sealed(SEALED)
        if save:
            with self._holding():
                self.put(target, response, head, asked, False, tiers, seq, settled, beside)
                return self._put_saved(target)
        when = self.now()
        local = self._local(when)
        body = stamped(response.body, local)
        name = file_name(target)
        _private_folder(self.folder)
        path = self.folder / name
        if not (path.is_file() and path.read_bytes() == body):
            _write_private(path, body)
        etag = f'"b-{hashlib.sha256(body).hexdigest()[:20]}"'
        reads = (
            None
            if response.reads is None
            else [response.reads.first, response.reads.last, list(response.reads.kinds)]
        )
        page = Page(
            name,
            response.status,
            response.csp,
            response.location,
            etag,
            _stamp(when),
            head,
            asked,
            reads,
            gate(tiers),
            seq,
            settled,
            Beside(self.lb).of(target) if beside is None else beside,
        )
        with self._lock:
            self._load()
            pages = dict(self._pages)
            kept = pages.get(target)
            page.asked = asked or (kept is not None and kept.asked)
            pages[target] = page
            self._pages = pages
            self._dirty = True
        return page

    def _put_saved(self, target: str) -> Page:
        """`pages.json` written with what `put` just added at `target`, and that page."""
        with self._lock:
            self._save(self._pages, self._built)
            return self._pages[target]

    def save(self) -> None:
        """`pages.json` as this process holds it now: what `put(save=False)` added. Under the build lock
        (`Busy` while another process holds it); `Sealed` on a record that may not keep it."""
        if not allowed(self.lb):
            raise Sealed(SEALED)
        with self._holding(), self._lock:
            self._save(self._pages, self._built)

    def drop(self, targets: Iterable[str]) -> list[str]:
        """Forget `targets` (an act changed them): the server renders each until the next build
        writes it again. Their files stay until then; nothing names them. The addresses dropped.
        While another process holds the build lock `pages.json` is left to it; either way the drop is
        kept here, and a page read before it is not served (`page`), whoever writes it back.
        `Sealed` on a record that may not keep it."""
        if not allowed(self.lb):
            raise Sealed(SEALED)
        seq = int(self.lb.meta.get("seq") or 0)
        gone = []
        with contextlib.ExitStack() as stack:
            try:
                stack.enter_context(self._holding())
                holding = True
            except Busy:
                holding = False
            with self._lock:
                self._load()
                pages = dict(self._pages)
                for target in targets:
                    if pages.pop(target, None) is not None:
                        gone.append(target)
                self._hidden.update({target: seq for target in gone})
                if not holding:
                    self._pages = pages
                elif gone:
                    self._save(pages, self._built)
        return gone

    def underway(self) -> tuple[dict[str, Any], bool] | None:
        """A build that has not ended: how far it got (`built()["building"]`: since, done, of) and
        whether its process still holds the build lock (True) or is gone and left it stopped (False);
        None when the last build ended."""
        found = self.built().get("building")
        if not isinstance(found, dict):
            return None
        lock = _lock_of(self.folder / LOCK)
        pid = None if lock is None else lock.get("pid")
        alive = isinstance(pid, int) and pid > 0 and _alive(pid)
        if alive and lock is not None and pid != found.get("pid"):  # a build going on from it, not saved yet
            found = {**found, "since": lock.get("since"), "done": 0, "of": 0, "from": found}
        return found, alive

    def said(self, page: Page, head: str, record: Path) -> tuple[str, str | None]:
        """How a built page's note reads now (`restamp`): when it was built, in the footer's words as of
        now, and, when the last build read up to another head than the record's `head`, the moment the
        record last changed (`record`, its `logbook.json`, written at every append), else None."""
        at = stays.instant(page.at)
        when = self._local(at) if at is not None else page.at
        if str(self.built().get("head") or "") in ("", head):
            return when, None
        try:
            changed = datetime.fromtimestamp(record.stat().st_mtime, UTC)
        except OSError:
            return when, None
        return when, self._local(changed)

    def _local(self, when: datetime) -> str:
        """`06:02` today, `21 Oct 06:02` on another day, in the record's zone, as the footer shows it."""
        try:
            zone = day_start.of(self.lb.meta).zone
            local, today = when.astimezone(zone), self.now().astimezone(zone)
        except (day_start.DayStartError, KeyError, ValueError):  # the footer names the trouble; UTC here
            local, today = when.astimezone(UTC), self.now().astimezone(UTC)
        clock = local.strftime("%H:%M")
        return clock if local.date() == today.date() else f"{local.day} {local.strftime('%b')} {clock}"

    @contextlib.contextmanager
    def building(self) -> Any:
        """Hold `building.lock` for a build: `Busy` when another live process holds it, or this
        process builds already."""
        with self._hold:
            if self._building:
                raise Busy("the Library is being built by this process")
            self._take(LOCK_WAIT_S)
            self._building = True
        try:
            yield
        finally:
            with self._hold:
                self._building = False
                self._let_go()

    @contextlib.contextmanager
    def _holding(self) -> Any:
        """Hold `building.lock` for a write of `pages.json`: alongside this process's own build when
        one runs, else taken for the moment of the write. `Busy` when another live process holds it."""
        with self._hold:
            self._take()
        try:
            yield
        finally:
            with self._hold:
                self._let_go()

    def _take(self, wait_s: float = 0.0) -> None:
        """One more holder of `building.lock`, the file created when this is the first. Under `_hold`."""
        if self._holders == 0:
            self._create_lock(wait_s)
        self._holders += 1

    def _let_go(self) -> None:
        """One holder fewer, the file removed with the last, and only while it is this Library's: a
        lock another process took over is its own. Windows refuses to remove a file another process
        reads at that moment: tried again for a moment, else left, and taken back by the next `_take`."""
        self._holders -= 1
        if self._holders > 0:
            return
        lock = self.folder / LOCK
        if (_lock_of(lock) or {}).get("by") != self._token:
            return
        for attempt in range(REPLACE_TRIES):
            try:
                lock.unlink(missing_ok=True)
                return
            except PermissionError:
                if sys.platform != "win32" or attempt == REPLACE_TRIES - 1:
                    return
                time.sleep(0.05)

    def _create_lock(self, wait_s: float = 0.0) -> None:
        """`building.lock`, created whole with this pid and this Library's token (`_link_lock`): `Busy`
        when a live process holds it (after `wait_s`), another Library of this process does, or another
        process is writing it now (a lock that names no one, younger than `LOCK_YOUNG_S`). A lock whose
        process is gone, or that this Library left behind, is taken over."""
        _private_folder(self.folder)
        lock = self.folder / LOCK
        data = json.dumps({"pid": os.getpid(), "since": _stamp(self.now()), "by": self._token}).encode()
        until = time.monotonic() + wait_s
        for _ in range(int(wait_s / 0.1) + 3):
            try:
                _link_lock(lock, data)
                return
            except FileExistsError:
                pass
            found = _lock_of(lock)
            pid = found.get("pid") if found is not None else None
            if found is not None and found.get("by") == self._token:
                lock.unlink(missing_ok=True)  # this Library's own, left behind (`_let_go`)
                continue
            if not isinstance(pid, int) or pid <= 0:
                try:
                    young = time.time() - lock.stat().st_mtime < LOCK_YOUNG_S
                except OSError:
                    continue  # gone meanwhile: try again
                if young:
                    raise Busy("the Library's build lock is being taken by another process")
                lock.unlink(missing_ok=True)
                continue
            if pid == os.getpid():
                raise Busy("the Library is being built by this process")
            if _alive(pid):
                if time.monotonic() < until:
                    time.sleep(0.1)
                    continue
                raise Busy(f"the Library is being built by process {pid}")
            lock.unlink(missing_ok=True)  # its process gone
        raise Busy("the Library's build lock could not be taken")


def _lock_of(lock: Path) -> dict[str, Any] | None:
    """`building.lock`'s object; None when it is not there, empty or not JSON."""
    try:
        data = json.loads(lock.read_bytes())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _link_lock(lock: Path, data: bytes) -> None:
    """`data` at `lock`, never there half written: written to a sibling, then linked into place, which
    fails when the lock is there (FileExistsError). A filesystem without hard links creates the lock
    exclusively and writes it after, the moment between covered by `LOCK_YOUNG_S`."""
    tmp = lock.with_name(f".{lock.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        try:
            os.link(tmp, lock)
            return
        except FileExistsError:
            raise
        except OSError:  # no hard links here
            pass
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    finally:
        tmp.unlink(missing_ok=True)


def live(path: str, today: str) -> bool:
    """Whether the server renders `path` always, never from the build: today's Day (its shape moves
    with the clock), `/today` (a redirect to it), the gear and its build page (they say how the build
    stands now), a photo's pixels and a journey's photo review."""
    if path in LIVE_PAGES or path.startswith(LIVE_PREFIXES) or LIVE_REVIEW.match(path):
        return True
    return path == f"/day/{today}"


# the pages a form of the Library is on: a 409 (the page older than the record) drops them, so the
# reload is the page as it stands and not the build's again
FORM_PAGES = {
    "/places/review": ("/places",),
    "/journeys/name": ("/journeys",),
    "/journeys/sign": ("/journeys",),
    "/journeys/photos": ("/journeys",),
    "/people/review": ("/people",),
    "/people/questions/answer": ("/people",),
    "/manifest/review": ("/manifest", "/org/", "/gear/manifest", "/gear/org/"),
    "/manifest/status": ("/manifest", "/org/", "/gear/manifest", "/gear/org/"),
    "/ideas/review": ("/ideas", "/idea/"),
    "/ideas/status": ("/ideas", "/idea/"),
}
DAY_FORM = re.compile(r"^/day/(\d{4}-\d{2}-\d{2})/")
WEEK_FORM = re.compile(r"^(/week/\d{4}-W\d{2})/close$")  # Close the week, on its week's page


def _under(path: str, prefix: str) -> bool:
    return (
        path.startswith(prefix) if prefix.endswith("/") else path == prefix or path.startswith(prefix + "/")
    )


def touched(pages: Iterable[str], act: str, status: int, back: str, form: Mapping[str, str]) -> list[str]:
    """The built pages an act at `act` changed, which the server drops at once. Written (a 2xx or a
    303): the page it sends the owner back to (`back`, the 303's path, with any query the build holds
    for it) and the front page; every other page it changed is the rebuild's, in the background, so a
    shelf that reads the whole record is never rendered while the owner waits. Refused because the page
    was older than the record (409): the page the form was on, which the reload then renders as it
    stands. Any other refusal changed nothing."""
    if status == 409:
        day, week = DAY_FORM.match(act), WEEK_FORM.match(act)
        on = day.group(1) if day else form.get("day", "") if act in ("/star", "/with") else ""
        prefixes = (f"/day/{on}",) if on else (week.group(1),) if week else FORM_PAGES.get(act, ())
        return [t for t in pages if any(_under(t.partition("?")[0], p) for p in prefixes)]
    if status >= 400:
        return []
    also = f"{back}/sign" if act == "/journeys/sign" else back  # the journey's signing page, signed now
    return [t for t in pages if t == "/" or (back and t.partition("?")[0] in (back, also))]


def _kind(target: str) -> str:
    path, _, query = target.partition("?")
    found = DETAIL.match(path)
    names = sorted({p.partition("=")[0] for p in query.split("&") if p})
    return (found.group(0) if found else path) + ("?" + "&".join(names) if names else "")


def _shape(target: str) -> str:
    """A page as a log names it: a door as it is, any other as its first word and the names of what it is
    asked with (`/people/…`, `/days?from&to`)."""
    path, _, query = target.partition("?")
    names = sorted({p.partition("=")[0] for p in query.split("&") if p})
    parts = [p for p in path.split("/") if p]
    shown = path if path in DOORS or path in LOGGED or len(parts) < 2 else f"/{parts[0]}/…"
    return shown + ("?" + "&".join(names) if names else "")


def targets(
    site: Site, today: str, asked: Sequence[str] = (), doors: Mapping[str, Rendered] | None = None
) -> list[str]:
    """What a full build renders: the doors, the last fortnight's Days but today's, and the detail
    pages and variants the doors link to, `EACH` of a kind, in the order the doors list them; then the
    addresses asked for on demand. Reads the doors as it goes (they are rendered again by the build:
    the second reading is the server's kept page)."""
    out: list[str] = list(DOORS)
    first = date.fromisoformat(today)
    out += [f"/day/{(first - timedelta(days=n)).isoformat()}" for n in range(1, RECENT_DAYS + 1)]
    seen = set(out)
    counts: dict[str, int] = {}
    for door in DOORS:
        path, _, query = door.partition("?")
        given = (doors or {}).get(door)
        response = site.respond(path, query) if given is None else given[1]
        if isinstance(response, str) or response.status != 200:
            continue
        for link in HREF.findall(response.body.decode("utf-8", "replace")):
            link = html.unescape(link).partition("#")[0]
            parts = urlsplit(link)
            if not link.startswith("/") or link.startswith("//") or parts.path.startswith(LIVE_PREFIXES):
                continue
            if link in seen or live(parts.path, today):
                continue
            kind = _kind(link)
            if counts.get(kind, 0) >= EACH:
                continue
            counts[kind] = counts.get(kind, 0) + 1
            seen.add(link)
            out.append(link)
    for target in asked:
        if target not in seen:
            seen.add(target)
            out.append(target)
    return out


@dataclass
class Result:
    pages: int
    written: int
    removed: int
    seconds: float
    failed: dict[str, str]
    slowest: list[tuple[str, float]] = field(default_factory=list)  # the pages that took longest, first
    head: str = ""  # the head the pages read: the index's when the build began

    def slowest_text(self) -> str:
        """`slowest: /life/chapters 15.7 s, /people/… 3.2 s`: where the build's time went, for a log. The
        kind of each page and never its address, which may hold an id or a search's words."""
        return "slowest: " + ", ".join(f"{_shape(target)} {seconds:g} s" for target, seconds in self.slowest)


def settled(lb: Logbook, site: Site) -> str:
    """What the pages read besides the lines and the clock: `logbook.json` without its head and seq,
    the settings beside the chain (`kept.stamp`), the code that renders them (logbook's version and
    the source of every module of the package, `_code`), the places the owner said no to and the
    circle's pages (`Site.settings`), what draws an iPhone's photos (`heic.decoder`), and the gate
    the site reads through (`gate`). What these say, not when they were written: a file written again
    with the same words is the same stamp. A build under another is a full one, and a page written
    under another is never reused as this one's (`Page.settled`), so nothing a sync, a close or
    a build itself writes belongs here: a file one page reads is that page's (`Beside`)."""
    from .. import __version__

    tiers = json.dumps(gate(site.tiers))
    draws = f"heic {heic.decoder()}"
    key = (str(lb.root), __version__, _code(), tiers, draws, *site.settings_stats(), *_stats(lb))
    with _STAMPS_LOCK:
        found = _STAMPS.get(key)
    if found is not None:
        return found
    stamp = kept.stamp(lb, __version__, _code(), *site.settings(), tiers, draws)
    with _STAMPS_LOCK:
        if len(_STAMPS) >= STAMPS_KEPT:
            _STAMPS.clear()
        _STAMPS[key] = stamp
    return stamp


STAMPS_KEPT = 64  # stamps kept in memory, by what they were worked out from
_STAMPS: dict[tuple[str, ...], str] = {}
_STAMPS_LOCK = threading.Lock()


def _stats(lb: Logbook) -> list[str]:
    """Each file `kept.stamp` reads, as its path and its stat (mtime, size, inode): `logbook.json`,
    the identity file, `places.json`, `assets.json` and all of `policy/`. A stamp is worked out again
    only when one of them, or what `Site.settings_stats` names, changed: a request reads stats, not
    bytes."""
    files = [
        lb.meta_path,
        lb.identity_file,
        lb.root / "places.json",
        lb.root / "assets.json",
        *sorted((lb.root / "policy").glob("*")),
    ]
    return [stat_of(f, str(f)) for f in files]


def stat_of(file: Path, name: str) -> str:
    """`file` as its `name` and its stat (mtime, size, inode), or `-` when it is not there."""
    try:
        st = file.stat()
    except OSError:
        return f"{name} -"
    return f"{name} {st.st_mtime_ns} {st.st_size} {st.st_ino}"


# the bookkeeping of `state/` that one kind of page reads and no other, by the page's address: a run that
# calls a model writes the first, a photo passed over the second, `lab hold census` the third. Each is
# those pages' change (`Page.beside`), never a new stamp of the whole Library (`settled`)
PAGE_STATE: tuple[tuple[re.Pattern[str], tuple[PurePath, ...]], ...] = (
    (re.compile(r"^/$"), (spend.LOG_FILE,)),
    (re.compile(r"^/day/"), (day_photos.STATE_FILE,)),
    (re.compile(r"^/week/"), tuple(PurePosixPath("state/hold") / f"{c}.json" for c in ("senders", "drive"))),
)


class Beside:
    """The files of `PAGE_STATE` as they stand, each looked at once: a build notes them before it reads
    a page, so one written while it runs leaves its pages to be rendered again."""

    def __init__(self, lb: Logbook):
        self.root = lb.root
        self._found: dict[PurePath, str] = {}

    def of(self, target: str) -> str:
        """What the page at `target` alone reads, as it stands; "" for a page with no file of its own."""
        path = target.partition("?")[0]
        files = [f for page, own in PAGE_STATE if page.match(path) for f in own]
        for f in files:
            if f not in self._found:
                self._found[f] = stat_of(self.root.joinpath(*f.parts), f.as_posix())
        return "\n".join(self._found[f] for f in files)

    def all(self) -> Beside:
        """Every file looked at now."""
        for _page, files in PAGE_STATE:
            for f in files:
                self._found[f] = stat_of(self.root.joinpath(*f.parts), f.as_posix())
        return self


def _code() -> str:
    """A digest of the source of every module of the package, read when this module was imported
    (`_CODE`), so it names the code this process runs, not what is on the disk since: an upgrade, or
    any change to a page's renderer, is another stamp."""
    return _CODE


def _code_now() -> str:
    package = Path(__file__).resolve().parent.parent
    return kept.code_digest(*sorted(str(f) for f in package.rglob("*.py")))


_CODE = _code_now()


def days_touched(lb: Logbook, since: int) -> tuple[set[str], set[str]] | None:
    """The local days the lines appended after `since` landed on, and each one's day before (its night
    runs into the next morning), and their kinds; None when one of them changes who is who everywhere
    (`EVERYWHERE`), which only a full build follows."""
    with lb.index() as idx:
        rows = idx.db.execute("SELECT DISTINCT kind, day_local FROM lines WHERE seq > ?", (since,)).fetchall()
    if any(str(kind) in EVERYWHERE for kind, _day in rows):
        return None
    days = {str(day) for _kind, day in rows}
    days |= {(date.fromisoformat(d) - timedelta(days=1)).isoformat() for d in days}
    return days, {str(kind) for kind, _day in rows}


def _pager_years(idx: Index) -> list[str] | None:
    """The first and last year a year's page names in its pager: those of the owner's track, else of
    any line (`Site._whole`); None for an empty record."""
    span = idx.span("location") or idx.span(None)
    return None if span is None else [span[0][:4], span[1][:4]]


def _wanted_since(
    target: str, days: set[str], kinds: set[str], built: Mapping[str, Page], new_years: bool = True
) -> bool:
    """Whether an incremental build renders `target` again: a Day only when a line landed on it or the
    day after, or when no build has written it; a journey only when it holds such a day; a page that
    said what it was made of (`Site.reads`: a year's trips or journeys) only when a line landed on those
    days or is of those kinds, or, for a year's page, when the years its pager names have changed since
    the last build (`new_years`: the years of the owner's track, `_pager_years`); every other page
    (they read the whole record, and the kept readings make that cheap)."""
    path = target.partition("?")[0]
    page = built.get(target)
    if page is None:
        return True
    if (day := DAY_PAGE.match(path)) is not None:
        return day.group(1) in days
    if (journey := JOURNEY_PAGE.match(path)) is not None:
        first, last = journey.group(1), journey.group(2)
        return any(first <= d <= last for d in days)
    if page.reads is not None:
        first, last, read_kinds = page.reads
        if any(first <= d <= last for d in days) or kinds & set(read_kinds):
            return True
        return YEAR_PAGE.match(target) is not None and new_years
    return True


def build(
    lb: Logbook,
    site: Site | None = None,
    library: Library | None = None,
    only: Sequence[str] | None = None,
    say: Callable[[str], None] | None = None,
    full: bool = False,
    workers: int = 1,
    apart: bool = False,
    give_way: Callable[[], bool] | None = None,
) -> Result:
    """Build the Library: what the lines appended since the last build touched (`days_touched`,
    `_wanted_since`) and every door, or, when the last build was under other settings, when one of
    those lines changes who is who, when there is no build yet, or with `full`, every target
    (`targets`); or `only` those addresses. Each page is `site.respond`'s answer, kept when it is a
    200 or a redirect; a page that fails is named in `failed` and the build goes on. A full build
    removes the pages it no longer names. `Busy` when another process is building. With `workers`
    more than one, the pages are rendered in that many processes (`_rendered`), each with a site of
    its own on the clock as the build began, and written here, the doors first; with `apart`, in
    processes even when `workers` is one, so nothing is rendered in this one (the server's rebuild,
    `Rebuilder`: its readings never share the process that answers the phone). `site` renders every
    page (a site with a build of its own answers from it: `Rebuilder` builds on one without). `Sealed`
    on a record that may not keep its pages here (`allowed`), checked before each page is kept: a
    record sealed while it builds keeps none of what was built. `give_way` is asked before the build and
    all through it: once it says so, the workers are stopped, the pages made so far are kept and
    `GaveWay` is raised; the next build goes on from there."""
    from . import serve

    site = site or serve.Site(lb)
    if not allowed(lb):
        clear(lb)
        raise Sealed(SEALED)
    library = library or Library(lb)
    try:
        return _build(lb, site, library, only, say, full, workers, apart, give_way)
    except Sealed:
        clear(lb)
        raise


def _build(
    lb: Logbook,
    site: Site,
    library: Library,
    only: Sequence[str] | None,
    say: Callable[[str], None] | None,
    full: bool,
    workers: int,
    apart: bool = False,
    give_way: Callable[[], bool] | None = None,
) -> Result:
    """`build`, its record allowed to keep pages here."""
    started = time.monotonic()
    if give_way is not None and give_way():
        raise GaveWay("before it began")
    tiers = gate(site.tiers)
    with library.building():
        with lb.index() as idx:
            seq, head = idx.indexed()  # what the pages read: a writer may be between logbook.json and it
            years = _pager_years(idx)
        today = day_start.of(lb.meta).today(site.now()).isoformat()
        before = library.pages()
        last = library.built()
        stamp = settled(lb, site)
        beside = Beside(lb).all()  # before any page is read: what is written while it builds is seen
        began = library.now()
        # the build this one goes on from: the last that ended, or one that stopped before its end
        # (`stopped`: its process gone, its pages kept), read at the same settings through the same gate
        stopped = last.get("building") if isinstance(last.get("building"), dict) else None
        if stopped is not None and (
            stopped.get("settled") != stamp
            or stopped.get("tiers") != tiers
            or not isinstance(stopped.get("seq"), int)
        ):
            stopped = None  # read under other settings, or through another gate: nothing to go on from
        base = stopped if stopped is not None else last
        touched = None
        if not full and only is None and base.get("settled") == stamp and isinstance(base.get("seq"), int):
            touched = days_touched(lb, int(base["seq"]))
        incremental = touched is not None
        resumed = incremental and stopped is not None
        renews = only is None and (not incremental or bool(resumed and base.get("full")))  # a full build
        # the seq every page a full build counts read at least: this build's, or the stopped one's it
        # goes on from (whose pages read that far); None for a build of what changed
        floor = (int(base["seq"]) if resumed else seq) if renews else None
        if say is not None and only is None:
            if resumed and stopped is not None:
                done, of = int(stopped.get("done") or 0), int(stopped.get("of") or 0)
                what = f"going on from the build that stopped at {done:,} of {of:,} pages"
            else:
                what = "what changed since the last build" if incremental else "every page"
            say(f"library: a build began at {library._local(began)}: {what}")
        asked = sorted((t for t, p in before.items() if p.asked), key=lambda t: before[t].at)[-ASKED:]
        apart = (workers > 1 or apart) and not site.static
        with _Renderer(site, max(1, workers), apart, give_way) as render:
            doors = render.doors() if only is None else {}
            wanted = list(only) if only is not None else targets(site, today, asked, doors)
            listed = list(wanted)  # every page this build names, before what it renders is chosen
            if touched is not None and only is None:
                days, kinds = touched
                # the years a year's pager names, against those of every page it may keep: the stopped
                # build's and the last build that ended's (an incremental one that stopped had not
                # reached every year's page; those still carry the last ended build's pager)
                new_years = base.get("years") != years or (
                    resumed and not base.get("full") and last.get("years") != years
                )
                moved = bool(days or kinds) or new_years  # anything appended since the build it goes on from
                wanted = [
                    t
                    for t in wanted
                    if _older(before, t, stamp, floor, beside)
                    or not library.intact(t)
                    or ((floor is None or moved) and _wanted_since(t, days, kinds, before, new_years))
                ]
            written = 0
            failed: dict[str, str] = {}
            took: dict[str, float] = {}
            todo = [t for t in wanted if not live(t.partition("?")[0], today)]

            def keep_so_far(n: int) -> None:
                if only is None:  # how far it is, for the gear and for a build that goes on from it
                    progress = {
                        "since": _stamp(began),
                        "pid": os.getpid(),
                        "head": head,
                        # a full build's pages read `seq`; an incremental one's, what changed since base
                        "seq": seq if renews else base.get("seq"),
                        "settled": stamp,
                        "tiers": tiers,
                        "years": years,
                        "full": renews,
                        "done": n,
                        "of": len(todo),
                    }
                    with library._lock:
                        library._built = {**library._built, "building": progress}
                library.save()  # the server answers from the pages built so far

            made = 0
            pages_made = render.pages(todo, doors)
            while True:
                try:
                    target, response, seconds = next(pages_made)
                except StopIteration:
                    break
                except GaveWay:
                    if made:
                        keep_so_far(made)
                    raise GaveWay(f"{made:,} of {len(todo):,} pages kept") from None
                made += 1
                n = made
                if isinstance(response, str):  # one page's failure is that page's: named, and the rest built
                    failed[target] = response
                    continue
                if response.status not in (200, 302):
                    failed[target] = f"{response.status}"
                    continue
                old = before.get(target)
                page = library.put(
                    target,
                    response,
                    head,
                    asked=target in asked,
                    save=False,
                    tiers=tiers,
                    seq=seq,
                    settled=stamp,
                    beside=beside.of(target),
                )
                took[target] = seconds
                if old is None or old.etag != page.etag:
                    written += 1
                stop = stopping.requested()
                if n % SAVE_EVERY == 0 or stop:
                    keep_so_far(n)
                    if say is not None:
                        say(f"  {n:,} of {len(todo):,} pages, {time.monotonic() - started:.0f} s")
                    if stop:  # SIGTERM: this page is kept, and the next build goes on from here
                        stopping.check(f"the Library, {n:,} of {len(todo):,} pages kept")
        library.save()
        removed = 0
        if only is None:
            # a page no render of this build replaced (it failed, or this build does not name it)
            # that was written under another stamp, or, in a full build, read less than its floor, is
            # never kept as this build's: dropped, the server renders it until a build writes it
            keep = set(listed) if renews else None
            gone = [
                t
                for t, p in library.pages().items()
                if (keep is not None and t not in keep) or _older({t: p}, t, stamp, floor, beside)
            ]
            removed = len(library.drop(gone))
        if renews:
            names = {p.file for p in library.pages().values()}
            for f in library.folder.glob("*.html"):
                if f.name not in names:
                    f.unlink(missing_ok=True)
        seconds = round(time.monotonic() - started, 1)
        slowest = sorted(took.items(), key=lambda kv: (-kv[1], kv[0]))[:SLOWEST]
        pages = library.pages()
        # whole only when every page it counts was written at its stamp and read at least its floor
        whole = renews and not any(_older(pages, t, stamp, floor, beside) for t in pages)
        with library._lock:
            library._load()
            library._built = {
                "when": _stamp(library.now()),
                "head": head if only is None else last.get("head"),  # a few pages say nothing of the rest
                "seq": seq if only is None else last.get("seq"),
                "settled": stamp if only is None else last.get("settled"),
                "seconds": seconds,
                "pages": len(pages),
                "written": written,
                "rendered": len(wanted),
                "full": whole,
                "slowest": [[t, s] for t, s in slowest],
                "workers": max(1, workers) if apart else 1,
                "apart": apart,
                "years": years if only is None else last.get("years"),
                "tiers": tiers if only is None else last.get("tiers"),
            }
            if only is not None and "building" in last:  # a few pages asked for: the stopped build stays
                library._built["building"] = last["building"]
            library._save(library._pages, library._built)
    return Result(len(wanted), written, removed, seconds, failed, slowest, head)


def intact(page: Page, body: bytes) -> bool:
    """Whether `body` is the page `page` names: the tag `put` wrote for those bytes. A build whose process
    died after it wrote a page's file and before `pages.json` named it leaves the newer bytes under the
    older page's stamp and tag; such a page is no page of the build, never served and written again."""
    return page.etag == f'"b-{hashlib.sha256(body).hexdigest()[:20]}"'


def _older(before: Mapping[str, Page], target: str, stamp: str, floor: int | None, beside: Beside) -> bool:
    """Whether a build at `stamp` (`settled`) renders `target` again whatever changed: a page no build
    wrote, one written under another stamp (other settings, another logbook, or not said), one whose own
    file of `state/` was written since (`beside`), and, for a full build (`floor`: the seq its pages
    read, or the stopped build's it goes on from), one that read less than that: a page an older build
    left, never reused as this one's."""
    page = before.get(target)
    if page is None or page.settled != stamp or page.beside != beside.of(target):
        return True
    return floor is not None and (page.seq is None or page.seq < floor)


Rendered = tuple[str, "Response | str", float]  # an address, its page or why it failed, the seconds it took


def workers_default(lb: Logbook) -> int:
    """How many processes a build from the command line renders on: `LOGBOOK_BUILD_WORKERS` when set;
    else one for a record under `WORKERS_FROM` lines, where starting them costs more than it saves,
    and one fewer than the machine's processors otherwise, `WORKERS_MOST` at most."""
    given = os.environ.get(WORKERS_ENV, "").strip()
    if given.isdigit() and int(given) > 0:
        return int(given)
    with lb.index() as idx:
        if idx.indexed()[0] < WORKERS_FROM:
            return 1
    return max(1, min(WORKERS_MOST, (os.cpu_count() or 2) - 1))


class _Renderer:
    """The pages of a build, rendered here (one worker) or in `workers` processes (`_start_worker`,
    `_render`): the doors first, each in a process of its own, so the whole-record readings behind them
    run side by side and are kept beside the index for the pages after them; then the rest in runs of
    one kind, so a process reads what they share once. A pool that breaks renders the rest here."""

    def __init__(
        self,
        site: Site,
        workers: int,
        apart: bool | None = None,
        give_way: Callable[[], bool] | None = None,
    ):
        self.site, self.workers, self.give_way = site, workers, give_way
        self.apart = workers > 1 if apart is None else apart
        self.pool: concurrent.futures.ProcessPoolExecutor | None = None

    def __enter__(self) -> _Renderer:
        if self.apart:
            voice = self.site.voice
            context = multiprocessing.get_context("spawn")
            self.pool = concurrent.futures.ProcessPoolExecutor(
                self.workers,
                mp_context=context,
                initializer=_start_worker,
                initargs=(
                    str(self.site.lb.root),
                    self.site.now().isoformat(),
                    None if self.site.tiers is None else tuple(self.site.tiers),
                    self.site.with_drafts,
                    self.site.airports,
                    None if voice is None else (voice.hear is not None, voice.missing),
                    f"{store.COMMAND} (a Library build worker)",
                    {name: context.Lock() for name in kept.BY_ONE},
                ),
            )
        return self

    def __exit__(self, *exc: object) -> None:
        """The workers leave: asked to, given `LEAVE_S`, then stopped. A worker that never leaves
        (a thread of its own still running, a wait on something that never comes) must not hold the
        build open: the build lock, the manifest's last write and the build's last line come after."""
        if self.pool is None:
            return
        processes = list((getattr(self.pool, "_processes", None) or {}).values())
        self.pool.shutdown(wait=False, cancel_futures=True)
        until = time.monotonic() + LEAVE_S
        for process in processes:
            process.join(max(0.0, until - time.monotonic()))
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(5.0)
            if process.is_alive():
                process.kill()
            # reaped before the lock and the last write go: the pool's own thread may reap it first, and
            # until it has said so the process still reads as alive here
            gone = time.monotonic() + 5.0
            while process.is_alive() and time.monotonic() < gone:
                process.join(0.1)

    def _yield_to(self) -> None:
        if self.give_way is not None and self.give_way():
            raise GaveWay("asked to")

    def doors(self) -> dict[str, Rendered]:
        """Every door, rendered: by address."""
        return {target: found for found in self._run([[door] for door in DOORS]) for target in [found[0]]}

    def pages(self, wanted: Sequence[str], doors: Mapping[str, Rendered]) -> Iterator[Rendered]:
        """Every address of `wanted`, rendered (a door as `doors` holds it), as each is done."""
        yield from (doors[t] for t in wanted if t in doors)
        rest = [t for t in wanted if t not in doors]
        if self.pool is None:
            for t in rest:
                self._yield_to()
                yield _render_one(self.site, t)
            return
        yield from self._run(_runs(rest, self.workers))

    def _run(self, runs: Sequence[Sequence[str]]) -> Iterator[Rendered]:
        if self.pool is None:
            for run in runs:
                for t in run:
                    self._yield_to()
                    yield _render_one(self.site, t)
            return
        futures = {self.pool.submit(_render, list(run)): run for run in runs}
        left: list[str] = []
        waiting = set(futures)
        while waiting:  # looked at every `LOOK_S`: one page may take many minutes
            done, waiting = concurrent.futures.wait(
                waiting,
                timeout=None if self.give_way is None else LOOK_S,
                return_when=concurrent.futures.FIRST_COMPLETED,
            )
            for future in done:
                try:
                    yield from future.result()
                except concurrent.futures.process.BrokenProcessPool:
                    left += futures[future]
            self._yield_to()
        for target in left:  # what a broken pool did not render: here, one after another
            yield _render_one(self.site, target)


def _runs(wanted: Sequence[str], workers: int) -> list[list[str]]:
    """`wanted` in runs of one kind (`_kind`), a kind of many pages cut into `workers` runs, the
    longest runs first."""
    by_kind: dict[str, list[str]] = {}
    for target in wanted:
        by_kind.setdefault(_kind(target), []).append(target)
    out: list[list[str]] = []
    for found in by_kind.values():
        size = max(1, -(-len(found) // workers))
        out += [found[n : n + size] for n in range(0, len(found), size)]
    return sorted(out, key=len, reverse=True)


def _render_one(site: Site, target: str) -> Rendered:
    path, _, query = target.partition("?")
    began = time.monotonic()
    try:
        response = site.respond(path, query)
    except Exception as e:  # one page's failure is that page's
        return target, f"{type(e).__name__}: {e}", 0.0
    return target, response, round(time.monotonic() - began, 2)


_WORKER_SITE: Site | None = None  # a build worker's own site (`_start_worker`)


def _start_worker(
    root: str,
    now: str,
    tiers: tuple[int, ...] | None,
    with_drafts: bool,
    airports: Airports | None = None,
    voice: tuple[bool, str | None] | None = None,
    command: str | None = None,
    turns: Mapping[str, contextlib.AbstractContextManager[Any]] | None = None,
) -> None:
    """A build worker's site: the record at `root`, on the clock as the build began, through its gate,
    with the server's airports table and its voice as a page shows it (`voice`: whether a Day hears a
    recording, and why not; a page never hears one, so the worker's form only says it can). `command`
    is what its locks name (`store.COMMAND`): the command that started the build, as a worker of it.
    `turns` are the locks the build's workers share, so one of them reads what they all
    need (`kept.alone`)."""
    global _WORKER_SITE
    from . import serve

    if command:
        store.COMMAND = command
    kept.take_turns(turns or {})

    at = datetime.fromisoformat(now)
    heard = None if voice is None else serve.Voice(_never_heard if voice[0] else None, voice[1])
    _WORKER_SITE = serve.Site(
        Logbook(Path(root)), airports, now=lambda: at, tiers=tiers, with_drafts=with_drafts, voice=heard
    )


def _never_heard(_path: Path) -> Any:
    """A build worker renders pages and never answers a form: a recording is heard by the server."""
    raise RuntimeError("a build worker hears no recording")


def _render(targets: list[str]) -> list[Rendered]:
    """A run of addresses, rendered in a build worker."""
    assert _WORKER_SITE is not None
    return [_render_one(_WORKER_SITE, target) for target in targets]


class Rebuilder:
    """The server's own build, on one thread of its own that renders in processes of their own
    (`build(apart=True)`: the pages read there, the thread only writes them), so a rebuild never slows
    the server's answers: asked for after every act (`kick`), it builds
    the Library once for however many acts came in while it built, and waits again; asked for one page
    (`ask`: a reading the server stopped at its limit), it builds the pages asked for, without a limit;
    told of a built page older than the record's head (`stale`: a CLI act or a sync moved it), it
    builds once for that head, however many pages say so, the old pages served meanwhile, and no
    sooner than `PAUSE_S` after the last build ended: a sync every ten minutes moves the head as often
    as a build takes, and the builds would follow each other for as long as somebody reads.
    Another process building (`Busy`) is waited out and asked again `RETRY_S` later. While the 06:00
    close runs (`close_running`) nothing is built: a build under way gives way to it, keeping its pages,
    and what was asked for is built when the close has ended; the close leaves the pages to this server
    (`server_builds`), which builds once for the head it finds after it, asked for or not.
    Never a page's caller: a request never waits for it.

    `site` is the server's, which answers from the build; the pages are rendered on a site of the
    rebuild's own (`builder`) that reads the record through the same gate and renders every page, as
    `export site` and `serve --build` do: never the build's bytes kept again."""

    RETRY_S = 30.0
    PAUSE_S = 1800.0

    def __init__(self, lb: Logbook, site: Site, library: Library, say: Callable[[str], None] | None = None):
        self.lb, self.site, self.library, self.say = lb, site, library, say
        self._builder: Site | None = None
        self._asked = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="library-build", daemon=True)
        self._full = False
        self._wanted: list[str] = []
        self._wanted_lock = threading.Lock()
        self._at: str | None = str(library.built().get("head") or "") or None  # the head built, or building
        self._queued: str | None = None  # a newer head a built page was found older than, not yet built
        self._later = False  # whether the build for it waits for the pause to end (`PAUSE_S`)
        self._ended: float | None = None  # when this server's last full build ended (`time.monotonic`)
        # the stamp (`settled`) built, or being built, and one a request found and no build has begun for
        self._stamp: str | None = str(library.built().get("settled") or "") or None
        self._restamped: str | None = None
        self._failed: tuple[str | None, float] | None = None  # the stamp a build failed at, and when
        self._close = self._last_close()  # the end of the last close seen: a newer one is built for
        self.builds = 0

    def builder(self) -> Site:
        """The site the rebuild renders on: the server's record, clock, gate and voice, and no build."""
        if self._builder is None:
            from . import serve

            self._builder = serve.Site(
                self.lb,
                self.site.airports,
                now=self.site.now,
                tiers=self.site.tiers,
                voice=self.site.voice,
                with_drafts=self.site.with_drafts,
            )
        return self._builder

    def start(self) -> Rebuilder:
        with contextlib.suppress(OSError):  # not said: the close builds the pages itself, as before
            _private_folder(self.library.folder)
            (self.library.folder / SERVER).write_bytes(json.dumps({"pid": os.getpid()}).encode())
        self._thread.start()
        return self

    def _last_close(self) -> datetime | None:
        found = close_log.running(self.lb.root)
        return None if found is None else found.ended

    def _after_close(self) -> None:
        """A close has ended since the last look: one build for the head it left, as `stale` asks for it."""
        ended = self._last_close()
        if ended is None or ended == self._close:
            return
        self._close = ended
        with contextlib.suppress(OSError, ValueError):
            self.stale(str(self.lb.meta.get("head")), now=True)

    def kick(self) -> None:
        """A full build: after an act, or when the server finds none."""
        with self._wanted_lock:
            self._full = True
        self._asked.set()

    def stale(self, head: str, now: bool = False) -> None:
        """A built page was served at `head`, newer than the build's: one build for that head, unless
        it is the head built or being built, or one already asked for. It waits until `PAUSE_S` after
        the last build ended (`_pause`), unless it is wanted `now`."""
        with self._wanted_lock:
            if head == self._at or (head == self._queued and not (now and self._later)):
                return
            self._queued = head
            if not now and self._pause() > 0:
                self._later = True
                return
            self._full = True
        self._asked.set()

    def _pause(self) -> float:
        """The seconds left before a build for new lines alone may begin; 0 when it may."""
        if self._ended is None:
            return 0.0
        return max(0.0, self._ended + self.PAUSE_S - time.monotonic())

    def _after_pause(self) -> None:
        """The build that waited for the pause (`_later`), asked for once it has ended."""
        with self._wanted_lock:
            if not self._later or self._pause() > 0:
                return
            self._full = True
        self._asked.set()

    def restamp(self, stamp: str) -> None:
        """A request found the settings or logbook under another stamp than the build's (`settled`):
        one full build at it, unless it is the stamp built or being built, or one already asked for.
        Until it ends, the server renders each page the build holds at another stamp."""
        with self._wanted_lock:
            if stamp in (self._stamp, self._restamped):
                return
            failed = self._failed
            if failed is not None and failed[0] == stamp and time.monotonic() - failed[1] < self.RETRY_S:
                return  # a build at it failed a moment ago: asked again after RETRY_S, not each request
            self._restamped = stamp
            self._full = True
        self._asked.set()

    def wanted(self) -> int:
        """The builds asked for and not begun: one, or none (however many asks came in)."""
        with self._wanted_lock:
            return 1 if self._full or self._wanted or self._later else 0

    def ask(self, target: str) -> None:
        """One page: a reading the server stopped at its limit, built here without one."""
        with self._wanted_lock:
            if target not in self._wanted:
                self._wanted.append(target)
        self._asked.set()

    def stop(self) -> None:
        self._stop.set()
        self._asked.set()
        with contextlib.suppress(OSError):
            (self.library.folder / SERVER).unlink(missing_ok=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            while not self._asked.wait(self.RETRY_S):
                self._after_close()
                self._after_pause()
            while close_running(self.lb) and not self._stop.is_set():
                self._stop.wait(self.RETRY_S)
            if self._stop.is_set():
                return
            self._asked.clear()
            self._close = self._last_close()  # the build that begins now reads what the close left
            try:
                head: str | None = str(self.lb.meta.get("head"))
            except (OSError, ValueError):
                head = None
            try:
                stamp: str | None = settled(self.lb, self.builder())
            except (OSError, ValueError):
                stamp = None
            with self._wanted_lock:
                full, wanted = self._full, self._wanted
                self._full, self._wanted = False, []
                before, stamp_before = self._at, self._stamp
                if full:
                    self._at, self._queued, self._later = head, None, False
                    self._stamp = stamp
                    self._restamped = None  # this build is of the stamp now; a later ask is asked anew
            try:
                result = build(
                    self.lb,
                    self.builder(),
                    self.library,
                    only=None if full else wanted,
                    say=self.say if full else None,  # its start, and how far it is every SAVE_EVERY pages
                    workers=workers_default(self.lb),
                    apart=True,  # never in the server's process: its readings would slow every answer
                    give_way=lambda: close_running(self.lb),
                )
            except (Busy, GaveWay, sqlite3.OperationalError) as e:
                if isinstance(e, sqlite3.OperationalError) and not index_module.held(e):
                    self._unbuilt(head, before, stamp, stamp_before)
                    if self.say is not None:
                        self.say(f"library: the build failed: {type(e).__name__}: {e}")
                    continue
                if isinstance(e, sqlite3.OperationalError) and self.say is not None:
                    again = f"the build tries again in {self.RETRY_S:g} s"
                    self.say(f"library: the index is held by another writer ({e}); {again}")
                if isinstance(e, GaveWay) and self.say is not None:
                    self.say(
                        f"library: the build gave way to the close ({e}); it goes on when that has ended"
                    )
                with self._wanted_lock:
                    self._at = before if self._at == head else self._at
                    self._stamp = stamp_before if self._stamp == stamp else self._stamp
                    self._full = self._full or full
                    self._wanted += [t for t in wanted if t not in self._wanted]
                self._stop.wait(self.RETRY_S)
                self._asked.set()
                continue
            except Sealed as e:  # the owner turned plaintext_cache off: every page is rendered live
                self._unbuilt(head, before, stamp, stamp_before)
                if self.say is not None:
                    self.say(f"library: {e}")
                continue
            except Exception as e:  # the server goes on answering from the build it has
                self._unbuilt(head, before, stamp, stamp_before)  # the next page that finds it asks again
                with self._wanted_lock:
                    self._failed = (stamp, time.monotonic())
                if self.say is not None:
                    self.say(f"library: the build failed: {type(e).__name__}: {e}")
                continue
            if full:
                with self._wanted_lock:
                    self._failed, self._ended = None, time.monotonic()
                    if self._at == head:  # the pages read the index's head, which a writer may lead
                        self._at = result.head
            self.builds += 1
            if self.say is not None:
                if result.slowest:  # before the line that says the build ended, which stays the last
                    self.say(f"library: {result.slowest_text()}")
                self.say(
                    f"library: {result.pages:,} pages, {result.written:,} written, in {result.seconds} s"
                )

    def _unbuilt(
        self, head: str | None, before: str | None, stamp: str | None = None, stamp_before: str | None = None
    ) -> None:
        """A build for `head` (at `stamp`) that did not finish: that head and that stamp are not built,
        and `stale` and `restamp` ask for them again."""
        with self._wanted_lock:
            if self._at == head:
                self._at = before
            if stamp is not None and self._stamp == stamp:
                self._stamp = stamp_before
