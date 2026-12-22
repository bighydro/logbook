"""The close of 18 Dec 2026 that ran 9 h 17 min on the owner's Air, and what changes so it cannot again.

While it ran, an append failed at the index's COMMIT ("database is locked"), the backup could not
verify, and only SIGTERM ended it. Here, on synthetic records of the Oslo persona (who does not exist):

- short transactions: a build of the index commits every `BATCH_LINES` lines or `BATCH_S` seconds, each
  commit a prefix of the record; an index only behind is brought forward from its last line, never built
  again from the first; an append that finds it behind leaves it for the next reader instead of deleting
  it; a connection waits `BUSY_TIMEOUT_S` (60 s) and a COMMIT that still meets a reader is tried again,
  and an append whose index stays held keeps its line and does not fail;
- one builder of the index at a time, visibly: `index.lock`, and a second one says for whom it waits, or
  refuses with `--no-wait`;
- a clean stop: SIGTERM ends the close at its next checkpoint, with the batch committed and where it
  stopped recorded, and the next close goes on from there;
- the close timed stage by stage, and `doctor` naming a close of more than 60 minutes and its stage.

The backup during a close is in `tests/test_backup.py`."""

from __future__ import annotations

import contextlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from test_index_held import Holder, _quick
from test_scheduled_run import OWNER, _built_ahead, _scheduled

from logbook import cli
from logbook.contrib import close_log, doctor, last_run, library_build, notify
from logbook.core import index as index_module
from logbook.core import stopping, store
from logbook.core.store import Locked, Logbook

TEXTS = ("Ines rowed to the skerry.", "Ola mended the sail.", "Fog over Bygdøy.", "Kari baked bread.")


def _note(n: int) -> dict[str, Any]:
    return {"schema": "note/v1", "text": f"{TEXTS[n % len(TEXTS)]} ({n})"}


def _append(lb: Logbook, n: int) -> dict[str, Any]:
    # spread over three months, so a pass in chain order merges files
    month = 4 + n % 3
    return lb.append(
        at=f"2026-0{month}-{1 + n % 27:02d}T09:{n % 60:02d}:00Z",
        source="manual",
        kind="note",
        tier=1,
        payload=_note(n),
    )


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Logbook]:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    for n in range(12):
        _append(lb, n)
    stopping.reset()
    yield lb
    stopping.reset()


def _meta_seq(path: Path) -> int:
    """The seq `meta` names, read by another connection: what a commit made visible."""
    with contextlib.closing(sqlite3.connect(path, timeout=0)) as db:
        (seq,) = db.execute("SELECT value FROM meta WHERE key = 'seq'").fetchone()
    return int(seq)


def _left_behind(lb: Logbook, lines: int) -> int:
    """Append `lines` lines that the index never takes (an extension that met another writer), so the
    index is behind: the right shape, short of its last lines. The seq it holds."""
    with lb.index() as idx:
        held = idx.indexed()[0]
    real = Logbook._index_if_current
    Logbook._index_if_current = lambda self, meta: None  # type: ignore[method-assign]
    try:
        for n in range(lines):
            _append(lb, 100 + n)
    finally:
        Logbook._index_if_current = real  # type: ignore[method-assign]
    with index_module.Index.open(lb) as idx:
        assert idx.behind(lb.meta) and idx.indexed()[0] == held
    return held


@pytest.fixture
def closing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Logbook]:
    """A record set up as `tests/test_scheduled_run.py` sets one up, for a whole close: no source
    configured, no notifier, the clock at a Thursday 06:00 in Oslo."""
    lb = Logbook.init(tmp_path / "closing", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    (lb.root / "policy").mkdir(exist_ok=True)
    (lb.root / "policy" / "owner.json").write_text(json.dumps(OWNER), encoding="utf-8")
    for name in notify.ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(doctor, "EXTRAS", ())
    monkeypatch.setattr(doctor, "DISK_WARN_BYTES", 0)
    monkeypatch.setattr(last_run, "now", lambda: datetime(2026, 10, 8, 4, 0, 12, tzinfo=UTC))
    for n in range(12):
        _append(lb, n)
    stopping.reset()
    yield lb
    stopping.reset()


def _passes(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The seq every pass over the files began after (`located_after`): 0 is a build from the first line."""
    after: list[int] = []
    real = Logbook.located_after

    def counted(self: Logbook, seq: int, until: int | None = None) -> Any:
        after.append(seq)
        return real(self, seq, until)

    monkeypatch.setattr(Logbook, "located_after", counted)
    return after


# -- 2. short transactions ----------------------------------------------------------------------------------


@pytest.mark.parametrize("cut", ["lines", "seconds"])
def test_a_build_of_the_index_commits_in_batches_each_a_prefix_of_the_record(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, cut: str
) -> None:
    """Before, the whole index was one transaction (the Air: minutes of write lock, a journal of 1 GB).
    Now every `BATCH_LINES` lines, or `BATCH_S` seconds, the batch commits: another connection sees the
    index at the batch's last line, and can take the write lock between two batches."""
    if cut == "lines":
        monkeypatch.setattr(index_module, "BATCH_LINES", 5)
    else:
        monkeypatch.setattr(index_module, "BATCH_S", 0.0)  # every line is a batch's first and last
    seen: list[int] = []
    free: list[int] = []
    real = index_module.Index.rows_of

    def watched(self: index_module.Index, line: Any, meta: Any, file: str, offset: int) -> Any:
        if int(line["seq"]) in (6, 11):  # inside a batch: what the commits so far made visible
            seen.append(_meta_seq(self.path))
        return real(self, line, meta, file, offset)

    monkeypatch.setattr(index_module.Index, "rows_of", watched)
    checked = stopping.check

    def between(what: str = "") -> None:  # called after each batch commits
        if not free:
            with contextlib.closing(sqlite3.connect(lb.index_path, timeout=0, isolation_level=None)) as db:
                db.execute("BEGIN IMMEDIATE")  # no wait: the lock is free between two batches
                (seq,) = db.execute("SELECT value FROM meta WHERE key = 'seq'").fetchone()
                db.execute("ROLLBACK")
            free.append(int(seq))
        checked(what)

    monkeypatch.setattr(stopping, "check", between)
    assert lb.index_rebuild() == 12
    assert seen == [5, 10], "lines 1-5 and 6-10 were committed, each with meta at its last line"
    first = 5 if cut == "lines" else 1  # `BATCH_S` of 0: every batch is one line
    assert free == [first], "after the first batch another writer could take the write lock at once"
    with index_module.Index.open(lb) as idx:
        assert idx.matches(lb.meta) and [int(line["seq"]) for line in idx.by_kind("note")] == list(
            range(1, 13)
        )


def test_an_index_left_behind_is_brought_forward_from_its_last_line_never_from_the_first(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What turned one held append into hours: the next reader built the whole index again from the first
    line, in one transaction, while more appends left it behind again. Now it reads the months past its
    last line and adds what is missing."""
    held = _left_behind(lb, 3)
    after = _passes(monkeypatch)
    with lb.index() as idx:
        assert idx.matches(lb.meta) and idx.indexed()[0] == held + 3
    assert after == [held], "one pass, from the line it held, never from 0"


def test_an_append_that_finds_the_index_behind_leaves_it_for_the_next_reader(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before, an append that found the index one line behind deleted it, and the next reader built it
    all again. Now it is left as it is, the same file, and the next reader brings it forward."""
    held = _left_behind(lb, 1)
    found = index_module._identity(lb.index_path)
    monkeypatch.setattr(index_module.Index, "discard_unheld", lambda *_a, **_k: pytest.fail("deleted"))
    _append(lb, 200)
    assert index_module._identity(lb.index_path) == found
    with index_module.Index.open(lb) as idx:
        assert idx.indexed()[0] == held, "left behind, not extended past a gap"
    after = _passes(monkeypatch)
    with lb.index() as idx:
        assert idx.matches(lb.meta)
    assert after == [held]


def test_every_connection_to_the_index_waits_at_least_a_minute(lb: Logbook) -> None:
    assert index_module.BUSY_TIMEOUT_S >= 60
    with lb.index() as idx:
        (waits,) = idx.db.execute("PRAGMA busy_timeout").fetchone()
    assert int(waits) >= 60_000


def _reading(path: Path, hold_s: float) -> Holder:
    """Another process reading the index (a statement under way): it holds the shared lock, so a COMMIT
    waits for it."""

    def read(db: sqlite3.Connection) -> None:
        db.execute("SELECT count(*) FROM lines").fetchone()

    return Holder(path, "", hold_s=hold_s, during=read)


def test_an_append_whose_commit_meets_a_reader_waits_and_tries_again(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """18 Dec 2026: `people merge --apply-review` failed at the index's COMMIT while the close's workers
    read. A reader that outlasts one busy wait is waited for again (`COMMIT_TRIES`), and the index is
    extended."""
    with lb.index():
        pass
    _quick(monkeypatch, 0.15)  # one wait is shorter than the reading; three are not
    with _reading(lb.index_path, 0.3):
        line = _append(lb, 300)
    with index_module.Index.open(lb) as idx:
        assert idx.matches(lb.meta) and idx.indexed()[0] == int(line["seq"])


def test_an_append_whose_index_stays_held_keeps_its_line_and_does_not_fail(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reading longer than every wait: the line is in the record and `logbook.json` names it, so the
    command does not fail on the index, a locator; it stays one line behind and the next reader brings it
    forward."""
    with lb.index():
        pass
    _quick(monkeypatch, 0.05)
    with _reading(lb.index_path, 0.8) as holder:
        line = _append(lb, 301)
    assert holder.there_at_release
    assert int(lb.meta["seq"]) == int(line["seq"]) and lb.verify()[2] == []
    with lb.index() as idx:
        assert idx.matches(lb.meta) and idx.by_seq(int(line["seq"])) is not None


def test_the_observed_rows_wait_for_another_writer_instead_of_failing_at_once(lb: Logbook) -> None:
    """A page of the close's build (`/people?sel=…`) failed with `database is locked` in no time at all:
    its observed rows began a deferred transaction, read, then wrote, which SQLite refuses at once while
    another connection holds the write lock. They take the write lock first now, and wait for it."""
    with lb.index() as idx, Holder(lb.index_path, "IMMEDIATE", hold_s=0.3) as holder:
        idx.store_observed("person", [{"key_kind": "email", "key_value": "ines@example.org"}], {"head": "h"})
        assert idx.observed_stamp("person") == {"head": "h"}
    assert holder.there_at_release


# -- 3. one builder of the index at a time, visibly ----------------------------------------------------


@contextlib.contextmanager
def _building_elsewhere(lb: Logbook, for_s: float | None) -> Iterator[Path]:
    """Another live process holding `index.lock` (the close's build), letting it go after `for_s`."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    path = lb.index_path.with_name(index_module.LOCK_NAME)
    path.write_text(
        json.dumps(
            {"pid": child.pid, "command": "logbook sync --scheduled --close", "since": "2026-12-18T05:00:03Z"}
        ),
        encoding="utf-8",
    )
    timer = threading.Timer(for_s, lambda: path.unlink(missing_ok=True)) if for_s is not None else None
    if timer is not None:
        timer.start()
    try:
        yield path
    finally:
        if timer is not None:
            timer.cancel()
        path.unlink(missing_ok=True)
        child.kill()
        child.wait()


def test_a_second_builder_of_the_index_says_for_whom_it_waits_then_builds(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(store, "LOCK_POLL_S", 0.05)
    held = _left_behind(lb, 2)
    after = _passes(monkeypatch)
    with _building_elsewhere(lb, 0.4), lb.index() as idx:
        assert idx.matches(lb.meta)
    err = capsys.readouterr().err
    assert "another logbook command is building the index (logbook sync --scheduled --close" in err
    assert "waiting for logbook sync --scheduled --close, running since 2026-12-18T05:00:03Z" in err
    assert after == [held], "it waited, then brought the index forward itself"
    assert not lb.index_path.with_name(index_module.LOCK_NAME).exists(), "its own lock let go"


def test_with_no_wait_a_second_builder_refuses_with_that_sentence(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _left_behind(lb, 2)
    with _building_elsewhere(lb, None):
        monkeypatch.setattr(store, "WAIT", False)
        with pytest.raises(
            Locked, match=r"building the index \(logbook sync --scheduled --close, since 2026"
        ):
            lb.index()
        with pytest.raises(SystemExit) as e:  # through the command line: one sentence, exit 2
            cli.main(["--no-wait", "show", "2026-04-02"])
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "logbook sync --scheduled --close" in err and "--no-wait, so not waiting" in err


def test_a_second_writer_of_the_record_says_for_whom_it_waits(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store, "LOCK_POLL_S", 0.05)
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    path = lb._lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"pid": child.pid, "command": "logbook sync --scheduled --close", "since": "x"})
    )
    said: list[str] = []
    timer = threading.Timer(0.3, lambda: path.unlink(missing_ok=True))
    timer.start()
    try:
        with lb.writer(notice=said.append):
            pass
    finally:
        timer.cancel()
        path.unlink(missing_ok=True)
        child.kill()
        child.wait()
    assert said == [
        "another logbook command is writing to this record (logbook sync --scheduled --close, since x)"
        "; waiting for logbook sync --scheduled --close, running since x"
    ]


# -- 5. a clean stop ------------------------------------------------------------------------------------


def test_a_stop_asked_for_ends_the_build_after_the_batch_and_the_next_goes_on_from_there(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(index_module, "BATCH_LINES", 4)
    real = index_module.Index.rows_of

    def asked(self: index_module.Index, line: Any, meta: Any, file: str, offset: int) -> Any:
        if int(line["seq"]) == 2:
            stopping.request()  # SIGTERM, in the middle of the first batch
        return real(self, line, meta, file, offset)

    monkeypatch.setattr(index_module.Index, "rows_of", asked)
    with pytest.raises(stopping.Stopped, match=r"the index, at seq 4 of 12"):
        lb.index_rebuild()
    assert _meta_seq(lb.index_path) == 4, "the batch it was in was finished and committed"
    stopping.reset()
    monkeypatch.setattr(index_module.Index, "rows_of", real)
    after = _passes(monkeypatch)
    with lb.index() as idx:
        assert idx.matches(lb.meta) and idx.indexed()[0] == 12
    assert after == [4], "the next reader went on from line 4"


def test_a_stop_asked_for_ends_the_library_build_with_its_pages_kept_and_the_next_goes_on(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    from logbook.contrib import serve

    site = serve.Site(lb)
    real = serve.Site.respond
    count = [0]

    def responded(self: Any, path: str, query: str = "") -> Any:
        count[0] += 1
        if count[0] == 3:
            stopping.request()
        return real(self, path, query)

    monkeypatch.setattr(serve.Site, "respond", responded)
    with pytest.raises(stopping.Stopped, match="the Library"):
        library_build.build(lb, site)
    building = library_build.Library(lb).built().get("building")
    assert isinstance(building, dict) and building["done"] >= 1
    stopping.reset()
    said: list[str] = []
    library_build.build(lb, serve.Site(lb), say=said.append)
    assert any("going on from the build that stopped at" in line for line in said), said


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM to oneself is a POSIX signal")
def test_sigterm_stops_the_close_cleanly_and_the_next_close_goes_on_from_there(
    closing: Logbook, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The owner ended the close with SIGTERM: before, it died where it was. Now the stage in hand ends at
    its next checkpoint (here the index's batch, in the Library's stage), the stop is recorded with where
    it was, the run exits 143; the next close says so and goes on from that line."""
    lb = closing
    _built_ahead(capsys)
    held = _left_behind(lb, 9)
    monkeypatch.setattr(index_module, "BATCH_LINES", 3)
    real = index_module.Index.rows_of

    def term(self: index_module.Index, line: Any, meta: Any, file: str, offset: int) -> Any:
        if int(line["seq"]) == held + 2:
            os.kill(os.getpid(), signal.SIGTERM)  # the handler only asks: this batch still commits
        return real(self, line, meta, file, offset)

    monkeypatch.setattr(index_module.Index, "rows_of", term)
    previous = signal.getsignal(signal.SIGTERM)
    try:
        status, out, _err = _scheduled(capsys, "--close")
    finally:
        signal.signal(signal.SIGTERM, previous)
    assert status == stopping.SIGTERM_EXIT
    assert "close: sync began" in out and "close: sync ended" in out and "close: library began" in out
    assert "close: stopped (SIGTERM) at" in out and f"the index, at seq {held + 3:,}" in out
    data = close_log.read(lb.root)
    assert data is not None and data["stopped"]["stage"] == "library" and data["ended"]
    assert [s["name"] for s in data["stages"]] == ["sync", "dream", "library"], "the stopped one timed too"
    assert _meta_seq(lb.index_path) == held + 3

    stopping.reset()
    monkeypatch.setattr(index_module.Index, "rows_of", real)
    after = _passes(monkeypatch)
    try:
        status, out, _err = _scheduled(capsys, "--close")
    finally:
        signal.signal(signal.SIGTERM, previous)
    assert status == 0, out
    assert (
        "close: the last close was stopped at" in out and "in library" in out and "going on from there" in out
    )
    assert after and after[0] == held + 3, "the index went on from the line the stopped close committed"
    data = close_log.read(lb.root)
    assert data is not None and data["stopped"] is None
    assert [s["name"] for s in data["stages"]] == [
        "sync",
        "dream",
        "library",
        "people",
        "serve",
        "doctor",
        "notify",
    ]
    assert all(s["seconds"] >= 0 and s["seq_after"] >= s["seq_before"] for s in data["stages"])


# -- 6. doctor names a long close and its stage -------------------------------------------------------------


def _close_file(lb: Logbook, data: dict[str, Any]) -> None:
    path = close_log.path_of(lb.root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(data).encode("utf-8"))


AT = datetime(2026, 12, 18, 14, 17, 0, tzinfo=UTC)


def test_doctor_warns_while_a_close_runs_past_an_hour_and_names_its_stage(lb: Logbook) -> None:
    _close_file(
        lb,
        {
            "pid": os.getpid(),
            "began": "2026-12-18T05:00:03Z",
            "ended": None,
            "stage": "library",
            "stage_began": "2026-12-18T05:41:07Z",
            "stages": [],
            "stopped": None,
        },
    )
    check = doctor.close_check(lb, AT)
    assert check is not None and check.status == "warn"
    assert "running for 9 h 16 min, now in library for 8 h 35 min" in check.detail


def test_doctor_warns_after_a_close_that_took_more_than_an_hour_naming_the_stage_that_took_most(
    lb: Logbook,
) -> None:
    _close_file(
        lb,
        {
            "pid": 1,
            "began": "2026-12-18T05:00:03Z",
            "ended": "2026-12-18T14:17:03Z",
            "stage": None,
            "stage_began": None,
            "stages": [
                {"name": "sync", "seconds": 1200.0, "seq_before": 1, "seq_after": 9},
                {"name": "library", "seconds": 32100.0, "seq_before": 9, "seq_after": 9},
            ],
            "stopped": {"stage": "library", "where": "the Library, 120 of 490 pages kept", "at": "x"},
        },
    )
    check = doctor.close_check(lb, AT)
    assert check is not None and check.status == "warn"
    assert "was stopped after 9 h 17 min; most of it in library, 8 h 55 min" in check.detail


@pytest.mark.parametrize("minutes", [20, 59])
def test_doctor_says_nothing_of_a_close_within_the_hour(lb: Logbook, minutes: int) -> None:
    began = AT - timedelta(minutes=minutes)
    _close_file(
        lb,
        {
            "pid": os.getpid(),
            "began": began.strftime(close_log.STAMP),
            "ended": None,
            "stage": "sync",
            "stage_began": began.strftime(close_log.STAMP),
            "stages": [],
        },
    )
    assert doctor.close_check(lb, AT) is None
    assert any(c.name == "last-run" for c in doctor.run(lb, os.environ, now=AT))
    assert all(c.name != "close" for c in doctor.run(lb, os.environ, now=AT))


def test_the_close_log_says_how_long_in_words() -> None:
    assert close_log.duration(4.2) == "4.2 s"
    assert close_log.duration(225) == "3 min 45 s"
    assert close_log.duration(9 * 3600 + 17 * 60 + 4) == "9 h 17 min"
    assert last_run.now().tzinfo is not None
