"""An index another connection holds is waited for, never deleted, truncated or rebuilt under it.

The desk's look at #509 (17 Dec 2026) found four ways the index could still go from under a writer: the
migration, `seal --all`, the reseal and `key init` deleted it without looking; a writer's stale index
was looked at and deleted in two steps, so a rebuild could start in between; a rebuild did not wait for
another writer before reading `logbook.json`, nor look again once it had waited; and an append that met
a brief write by another connection gave up extending the index at once, so the next reader built it
again from the first line.

Each test holds the index the way another process would, with a plain SQLite connection of its own on
another thread, and lets it go after a moment. The records are synthetic (the Oslo persona's notes, who
does not exist)."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from test_migrate import legacy_logbook
from test_rehash_gate import _keyed_plain_record

from logbook import cli
from logbook.contrib import mcp_server
from logbook.core import index as index_module
from logbook.core import sealing
from logbook.core.store import Logbook

HOLD_S = 0.6  # how long the other connection holds the index: past `QUICK_S`, well inside SQLite's 5 s


def _note(text: str) -> dict[str, Any]:
    return {"schema": "note/v1", "text": text}


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    for n, text in enumerate(["Ines rowed to the skerry.", "Ola mended the sail.", "Fog over Bygdøy."], 1):
        lb.append(at=f"2026-06-0{n}T09:00:00Z", source="manual", kind="note", tier=1, payload=_note(text))
    return lb


class Holder:
    """Another connection holding the index, on a thread of its own: `BEGIN {mode}`, then `during`
    (inside its transaction), then `hold_s` of nothing, then whether the file it holds is still the one
    at the path, then ROLLBACK (or COMMIT with `commit`). What another process's rebuild, append or
    index being added looks like to this one."""

    def __init__(
        self,
        path: Path,
        mode: str = "IMMEDIATE",
        hold_s: float = HOLD_S,
        during: Callable[[sqlite3.Connection], None] | None = None,
        commit: bool = False,
        until: threading.Event | None = None,
    ):
        self.path, self.mode, self.hold_s, self.during, self.commit = path, mode, hold_s, during, commit
        self.until = until  # held until this is set, however slow the machine, in place of `hold_s`
        self.holding, self.done = threading.Event(), threading.Event()
        self.there_at_release: bool | None = None
        self.error: BaseException | None = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        db = sqlite3.connect(self.path, timeout=0, isolation_level=None)
        try:
            db.execute(f"BEGIN {self.mode}")
            if self.during is not None:
                self.during(db)
            self.holding.set()
            if self.until is not None:
                assert self.until.wait(60)
            else:
                time.sleep(self.hold_s)
            self.there_at_release = self.path.exists()
            db.execute(
                "PRAGMA busy_timeout = 5000"
            )  # its COMMIT waits out a reader, as another process's would
            db.execute("COMMIT" if self.commit else "ROLLBACK")
        except BaseException as e:  # surfaced by `__exit__`
            self.error = e
            self.holding.set()
        finally:
            db.close()
            self.done.set()

    def __enter__(self) -> Holder:
        self.thread.start()
        assert self.holding.wait(10)
        if self.error is not None:
            raise self.error
        return self

    def __exit__(self, *exc: object) -> None:
        assert self.done.wait(30)
        self.thread.join()
        if self.error is not None:
            raise self.error


def _quick(monkeypatch: pytest.MonkeyPatch, seconds: float = 0.1) -> None:
    """SQLite's wait for a lock cut to `seconds` for every connection the code opens from here on (the
    holders open theirs with no wait): a hold longer than that outlasts the wait."""
    connect = sqlite3.connect

    def quick(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        kwargs["timeout"] = seconds
        return connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", quick)


def _some_index(lb: Logbook) -> None:
    """A readable index file where the record's index goes, whatever it holds."""
    lb.index_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(lb.index_path)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        db.commit()


def _current(lb: Logbook) -> bool:
    with index_module.Index.open(lb) as idx:
        return idx.matches(lb.meta)


# -- finding 1: the four commands that delete the index wait for one another connection holds ----------


def _migrate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Logbook, Callable[[], object]]:
    lb, _ = legacy_logbook(tmp_path / "lb")
    lb.index_path.unlink()  # the fixture's stray bytes; `_some_index` puts a readable index there
    return lb, lb.migrate


def _seal_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Logbook, Callable[[], object]]:
    lb = _keyed_plain_record(tmp_path, monkeypatch)
    return lb, lb.seal_all


def _reseal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Logbook, Callable[[], object]]:
    lb = _keyed_plain_record(tmp_path, monkeypatch)
    lb.seal_all()
    _, third = sealing.generate_identity()
    return lb, lambda: lb.reseal([*lb.recipients, third])


def _key_init(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Logbook, Callable[[], object]]:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    monkeypatch.setenv("LOGBOOK_IDENTITY_FILE", str(tmp_path / "id.txt"))
    lb.append(at="2026-10-01T18:42:00Z", source="manual", kind="note", tier=2, payload=_note("Ines sailed."))
    return lb, lambda: cli.main(["key", "init", "--recovery"])


COMMANDS = {"migrate": _migrate, "seal --all": _seal_all, "reseal": _reseal, "key init": _key_init}


@pytest.mark.parametrize("hold", ["IMMEDIATE", "EXCLUSIVE"])
@pytest.mark.parametrize("command", list(COMMANDS))
def test_a_command_that_drops_the_index_waits_for_another_writer_and_never_deletes_it_under_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    hold: str,
) -> None:
    """`migrate`, `seal --all`, the reseal and `key init` drop the index (it was built for the old head or
    the old recipients). Another connection writing it (a rebuild in another process) is waited for, past
    SQLite's own wait if need be: the file is never deleted while that writer holds it, and is deleted once
    it lets go, so no reader reads the old index for the new record."""
    lb, run = COMMANDS[command](tmp_path, monkeypatch)
    _some_index(lb)
    _quick(monkeypatch)  # the hold outlasts SQLite's wait: the command waits on, it does not give up
    with Holder(lb.index_path, hold) as holder:
        run()
    assert holder.there_at_release, "never deleted while another connection held it"
    assert not lb.index_path.exists(), "deleted once it was let go"
    assert lb.verify()[2] == []
    capsys.readouterr()


# -- finding 2: a writer's look at a stale index and its delete are one, under one lock ----------------


def test_a_writer_looks_at_a_stale_index_and_deletes_it_under_one_lock(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A writer that finds the index stale deletes it (the next reader rebuilds). The look and the delete
    happen while it holds the file's lock, so a rebuild that starts in between waits for it rather than
    being deleted from under it: at every look and at the unlink, no other connection can begin to write.
    Windows deletes no file a handle holds, this connection's own included: there the unlink under the
    lock is refused by the system, and the one that follows the close is the system's own check that no
    other connection has opened the file since (`test_on_windows_a_connection_opened_since_the_look_
    keeps_the_file`)."""
    with lb.index() as idx:
        assert idx.matches(lb.meta)
    meta = lb.meta
    meta["timezone"] = "Europe/Zurich"  # stale: built in another zone
    lb._save_meta(meta)
    free: list[str] = []

    def other_can_write(when: str) -> None:
        with contextlib.closing(sqlite3.connect(lb.index_path, timeout=0, isolation_level=None)) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute("ROLLBACK")
                free.append(when)
            except sqlite3.OperationalError as e:
                assert index_module.held(e)

    looked = index_module.Index.matches

    def matches(self: index_module.Index, meta: dict[str, Any]) -> bool:
        other_can_write("look")
        return looked(self, meta)

    unlink = Path.unlink
    tries: list[str] = []

    def unlinked(self: Path, missing_ok: bool = False) -> None:
        if self == path:
            tries.append("unlink")
            other_can_write(f"unlink {len(tries)}")
        unlink(self, missing_ok=missing_ok)

    path = lb.index_path
    with monkeypatch.context() as mp:
        mp.setattr(index_module.Index, "matches", matches)
        mp.setattr(Path, "unlink", unlinked)
        assert lb._index_if_current(lb.meta) is None
    # the first unlink is under the lock; Windows refuses it (this connection's handle) and tries once
    # more after the close, which the system itself refuses while another connection holds the file
    after_close = ["unlink 2"] if sys.platform == "win32" else []
    assert free == after_close, f"another connection could have begun to write at: {free}"
    assert tries == ["unlink", *(["unlink"] if after_close else [])]
    assert path == lb.index_path
    assert not lb.index_path.exists(), "stale and nobody's: deleted"


@pytest.mark.skipif(sys.platform != "win32", reason="the delete after the close is Windows' path alone")
def test_on_windows_a_connection_opened_since_the_look_keeps_the_file(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On Windows the delete under the lock is refused (this connection's own handle), so the file is
    deleted after the close. A connection that opened the file in between (a rebuild about to begin)
    makes the system refuse that delete too: the file stays whole for it."""
    with lb.index() as idx:
        assert idx.matches(lb.meta)
    meta = lb.meta
    meta["timezone"] = "Europe/Zurich"
    lb._save_meta(meta)
    path = lb.index_path
    unlink = Path.unlink
    tries: list[int] = []

    def unlinked(self: Path, missing_ok: bool = False) -> None:
        if self != path:
            return unlink(self, missing_ok=missing_ok)
        tries.append(1)
        if len(tries) == 1:
            return unlink(self, missing_ok=missing_ok)  # under the lock: refused, this handle
        with contextlib.closing(sqlite3.connect(path, timeout=0, isolation_level=None)):
            return unlink(self, missing_ok=missing_ok)  # another connection opened it since

    with monkeypatch.context() as mp:
        mp.setattr(Path, "unlink", unlinked)
        assert lb._index_if_current(lb.meta) is None
    assert len(tries) == 2 and path.exists(), "left whole for the connection that opened it"


def test_a_stale_index_a_rebuild_holds_past_the_wait_is_left_whole(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same writer, the stale index held by another connection longer than SQLite's wait: the line
    is appended and the index left whole for its writer, neither extended nor deleted."""
    with lb.index() as idx:
        assert idx.matches(lb.meta)
    meta = lb.meta
    meta["timezone"] = "Europe/Zurich"
    lb._save_meta(meta)
    _quick(monkeypatch)
    appended = threading.Event()  # not a time: a slow machine appended after 0.6 s, the index let go by then
    with Holder(lb.index_path, "IMMEDIATE", until=appended) as holder:
        try:
            line = lb.append(
                at="2026-06-09T09:00:00Z", source="manual", kind="note", tier=1, payload=_note("x")
            )
        finally:
            appended.set()
        assert int(line["seq"]) == int(lb.meta["seq"]) == 4
    assert holder.there_at_release and lb.index_path.exists()


# -- finding 3: every rebuild waits for another writer first, and looks again once it has --------------


def _made_current_by_another(lb: Logbook) -> Holder:
    """The index stale as everyone sees it, and another connection in the middle of making it current
    again (a rebuild in another process), which it commits after `HOLD_S`."""
    with lb.index() as idx:
        assert idx.matches(lb.meta)
    with contextlib.closing(sqlite3.connect(lb.index_path, isolation_level=None)) as db:
        (head,) = db.execute("SELECT value FROM meta WHERE key = 'head'").fetchone()
        db.execute("UPDATE meta SET value = 'a head of another record' WHERE key = 'head'")

    def restore(db: sqlite3.Connection) -> None:
        db.execute("UPDATE meta SET value = ? WHERE key = 'head'", (head,))

    return Holder(lb.index_path, "IMMEDIATE", during=restore, commit=True)


def _through_logbook_index(lb: Logbook) -> None:
    with lb.index() as idx:
        assert idx.matches(lb.meta)


def _through_serve_mcp(lb: Logbook) -> None:
    gated = mcp_server.GatedLogbook(lb.root, mcp_server.Gate(3, set()))
    with gated.index() as idx:
        assert idx.matches(gated.meta)


def _through_append_many(lb: Logbook) -> None:
    draft = {
        "at": "2026-06-09T09:00:00Z",
        "source": "manual",
        "kind": "note",
        "tier": 1,
        "payload": _note("y"),
    }
    assert lb.append_many([draft]) == 1


READERS = {
    "Logbook.index": _through_logbook_index,
    "serve mcp": _through_serve_mcp,
    "append_many": _through_append_many,
}


@pytest.mark.parametrize("reader", list(READERS))
def test_a_rebuild_waits_for_another_writer_and_looks_again_before_it_builds(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, reader: str
) -> None:
    """A reader that finds the index stale while another connection is writing it waits for that writer
    first, with SQLite's own wait, and looks again: the other writer made it current, so nothing is
    built again (before, it built the whole index again from the files the moment the other let go)."""
    passes: list[int] = []
    located = Logbook.located_after

    def counted(self: Logbook, after: int, until: int | None = None) -> Any:
        passes.append(1)
        return located(self, after, until)

    holder = _made_current_by_another(lb)
    monkeypatch.setattr(Logbook, "located_after", counted)
    with holder:
        READERS[reader](lb)
    assert passes == [], "waited, looked again, found it current: not built again"
    assert _current(lb)


def test_logbook_index_waits_for_another_writer_and_builds_for_the_record_as_it_left_it(
    lb: Logbook,
) -> None:
    """`logbook index` builds whatever the state, but never under another writer: it waits for it, and
    reads `logbook.json` only once it holds the file, so what it builds names the record as that writer
    left it (here the zone, changed while the writer held the index)."""

    def rezone(_db: sqlite3.Connection) -> None:
        threading.Timer(HOLD_S / 3, lambda: lb.set_timezone("Europe/Zurich")).start()

    with lb.index():
        pass
    with Holder(lb.index_path, "IMMEDIATE", during=rezone) as holder:
        time.sleep(HOLD_S / 6)  # inside the hold, before the zone changes
        assert lb.index_rebuild() == 3
    assert holder.there_at_release
    assert _current(lb), "built for logbook.json as it was once the other writer let go"


# -- finding 4: an append waits for a brief write by another connection and extends the index ---------


@pytest.mark.parametrize("hold", ["IMMEDIATE", "EXCLUSIVE"])
def test_an_append_waits_for_a_brief_write_and_extends_the_index(lb: Logbook, hold: str) -> None:
    """Another connection writing the index briefly (an append in another process, an index added, the
    observed rows stored): the append waits for it, with SQLite's own wait, and extends the index, so
    the next reader reads it as it is instead of building it again from the first line."""
    with lb.index() as idx:
        assert idx.matches(lb.meta)
    with Holder(lb.index_path, hold, hold_s=0.3) as holder:
        lb.append(at="2026-06-09T09:00:00Z", source="manual", kind="note", tier=1, payload=_note("z"))
    assert holder.there_at_release
    with index_module.Index.open(lb) as idx:
        assert idx.matches(lb.meta), "extended, not left behind"
        assert idx.indexed()[0] == 4


def test_an_append_holds_the_index_from_its_look_to_its_extension(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Between the writer's look at a current index and the row it adds (the line written and fsynced,
    then `logbook.json`, SPEC §3), no other connection can begin to write the index: a rebuild that
    started there would be extended by a line it may also hold, or lose it."""
    with lb.index() as idx:
        assert idx.matches(lb.meta)
    free: list[bool] = []
    saved = Logbook._save_meta

    def save_meta(self: Logbook, meta: dict[str, Any]) -> None:
        with contextlib.closing(sqlite3.connect(self.index_path, timeout=0, isolation_level=None)) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute("ROLLBACK")
                free.append(True)
            except sqlite3.OperationalError as e:
                assert index_module.held(e)
                free.append(False)
        saved(self, meta)

    with monkeypatch.context() as mp:
        mp.setattr(Logbook, "_save_meta", save_meta)
        lb.append(at="2026-06-09T09:00:00Z", source="manual", kind="note", tier=1, payload=_note("w"))
    assert free == [False], "the index's write lock is held from the look to the extension"
    assert _current(lb)


# -- finding 3, the blind trace's first: a rebuild never runs under a live writer of the record ----------


@contextlib.contextmanager
def _writer_elsewhere(lb: Logbook, for_s: float) -> Iterator[list[float]]:
    """Another live process holding the record's writer lock (a `sync` between two checkpoints of
    `append_many`, when it holds no lock on the index), letting it go after `for_s`. Yields a list that
    gets the monotonic time it let go."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    path = lb._lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"pid": child.pid, "command": "logbook sync", "since": "2026-06-21T08:59:00Z"})
    )
    released: list[float] = []

    def release() -> None:
        path.unlink(missing_ok=True)
        released.append(time.monotonic())

    timer = threading.Timer(for_s, release)
    timer.start()
    try:
        yield released
    finally:
        timer.cancel()
        path.unlink(missing_ok=True)
        child.kill()
        child.wait()


def _passes(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """When every rebuild's pass over the files began (monotonic)."""
    began: list[float] = []
    located = Logbook.located_after

    def counted(self: Logbook, after: int, until: int | None = None) -> Any:
        began.append(time.monotonic())
        return located(self, after, until)

    monkeypatch.setattr(Logbook, "located_after", counted)
    return began


def test_logbook_index_waits_for_a_live_writer_of_the_record_before_it_builds(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`logbook index` while a `sync` appends (between checkpoints it holds no lock on the index): built
    then, it would read `logbook.json` a batch behind the files, and the sync's next extension would
    fail on a line the rebuild already holds. It waits for that writer first, then builds."""
    with lb.index():
        pass
    began = _passes(monkeypatch)
    with _writer_elsewhere(lb, HOLD_S) as released:
        assert lb.index_rebuild() == 3
    assert released and began and began[0] >= released[0], "built only once the writer let go"
    assert _current(lb)


def test_an_unreadable_index_another_process_replaced_meanwhile_is_not_deleted(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two processes find the same unreadable file; the first deletes it and begins a new index. The
    second deletes only the file it found unreadable: one the path names since (the first one's new
    index, being built) is never deleted from under it."""
    lb.index_path.write_bytes(b"not a database, not even close" * 8)
    looked: list[int] = []
    identity = index_module._identity

    def replaced(path: Path) -> tuple[int, int] | None:
        looked.append(1)
        return identity(path) if len(looked) == 1 else (-1, -1)  # another file there since the open

    monkeypatch.setattr(index_module, "_identity", replaced)
    monkeypatch.setattr(index_module.Index, "discard", lambda self: pytest.fail("deleted another's file"))
    index_module.Index.open(lb).close()
    assert lb.index_path.exists()
