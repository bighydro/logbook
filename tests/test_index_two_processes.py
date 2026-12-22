"""Two processes at one record while its index is built in batches: the index never says it is current while
it misses a line, an append never lets a line in twice, and no reader is handed an index barely begun.

The desk's look at #522 (19 Dec 2026) reproduced the first two: before the build went in batches it was one
transaction, and nothing could happen in the middle of it. Here the other process is a real one (a child
running the code below on the same folder), started at the moment that hurts. The record is synthetic: notes
of the Oslo persona, who does not exist."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from logbook.contrib import dream, last_run
from logbook.core import index as index_module
from logbook.core import sealing, stopping, store
from logbook.core.store import INDEX_LEFT, Logbook

# What a child does before its own lines: the record, and an `append(month, text)` as any command appends.
CHILD = """
import sys
from pathlib import Path
from logbook.core import index as index_module, stopping
from logbook.core.store import Logbook
lb = Logbook(Path(sys.argv[1]))
def append(month, text):
    return lb.append(at=f"2026-{month:02d}-27T20:00:00Z", source="manual", kind="note", tier=1,
                     payload={"schema": "note/v1", "text": text})
def made_again():
    # a reader that finds the index stale (another version's, another zone's) builds it, writer or not
    with index_module.Index.open(lb) as idx:
        idx.db.execute("UPDATE meta SET value = '0' WHERE key = 'schema'")
        idx.rebuild(unless_current=True)
"""
# Builds the index from the first line and stops after its first batch of `lines`, as SIGTERM stops it.
BEGUN = """
index_module.BATCH_LINES = {lines}
stopping.request()
try:
    made_again()
except stopping.Stopped:
    pass
"""


def _child(lb: Logbook, code: str) -> None:
    done = subprocess.run(
        [sys.executable, "-c", CHILD + code, str(lb.root)], capture_output=True, encoding="utf-8", timeout=120
    )
    assert done.returncode == 0, done.stderr


def _draft(n: int, month: int = 6) -> dict[str, Any]:
    return {
        "at": f"2026-{month:02d}-{1 + n % 27:02d}T09:{n % 60:02d}:00Z",
        "source": "example",
        "kind": "note",
        "tier": 1,
        "payload": {"schema": "note/v1", "text": f"Ines rowed to the skerry ({n}).", "raw_id": f"r{n}"},
    }


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Logbook]:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    lb.append_many([_draft(n, month=4 + n // 4) for n in range(12)])  # April, May and June, four lines each
    stopping.reset()
    yield lb
    stopping.reset()


def _seqs(lb: Logbook) -> list[int]:
    """Every seq the index file holds, as it is: nothing brought forward."""
    with contextlib.closing(sqlite3.connect(lb.index_path)) as db:
        return [int(seq) for (seq,) in db.execute("SELECT seq FROM lines ORDER BY seq")]


def _whole(lb: Logbook) -> None:
    """The index says it is current, and holds every line of the files; the record verifies."""
    with lb.index() as idx:
        assert idx.matches(lb.meta) and not idx.unfinished()
    assert _seqs(lb) == list(range(1, int(lb.meta["seq"]) + 1)), "no line missing under a current meta"
    assert lb.verify()[2] == []


def _between_batches(monkeypatch: pytest.MonkeyPatch, act: Callable[[], None], after: int = 1) -> list[int]:
    """`act`, once, after the `after`th batch of a build in this process has committed."""
    batches: list[int] = []
    checked = stopping.check

    def between(what: str = "") -> None:
        if what.startswith("the index, at seq"):
            batches.append(1)
            if len(batches) == after:
                act()
        checked(what)

    monkeypatch.setattr(stopping, "check", between)
    return batches


# -- A. lines appended while an index is brought forward ----------------------------------------------------


@pytest.mark.parametrize("after", [1, 2, 3])
def test_a_line_another_process_appends_between_two_batches_is_never_left_out(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, after: int
) -> None:
    """A backfill to a month the pass has read, or never opened, then a line to the open month: the pass
    under way would meet the second and never the first, and `meta` would then say the index is current."""
    monkeypatch.setattr(index_module, "BATCH_LINES", 4)
    batches = _between_batches(
        monkeypatch, lambda: _child(lb, "append(4, 'backfilled')\nappend(6, 'today')"), after
    )
    lb.index_rebuild()
    assert int(lb.meta["seq"]) == 14
    assert len(batches) >= after
    _whole(lb)


def test_a_backfill_to_a_month_the_catch_up_did_not_choose_is_never_left_out(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The desk's own order: the index a few lines behind, so only June is read; meanwhile a line goes to
    April and the next to June."""
    real = Logbook._index_if_current
    monkeypatch.setattr(Logbook, "_index_if_current", lambda self, meta: None)
    for n in range(3):
        lb.append(at=f"2026-06-2{n}T09:00:00Z", source="manual", kind="note", tier=1,
                  payload={"schema": "note/v1", "text": f"Fog over Bygdøy ({n})"})  # fmt: skip
    monkeypatch.setattr(Logbook, "_index_if_current", real)
    monkeypatch.setattr(index_module, "BATCH_LINES", 2)
    _between_batches(monkeypatch, lambda: _child(lb, "append(4, 'backfilled')\nappend(6, 'today')"))
    with lb.index():
        pass
    assert int(lb.meta["seq"]) == 17
    _whole(lb)


def test_a_line_half_written_past_the_head_does_not_fail_the_build(lb: Logbook) -> None:
    """Another process in the middle of its write: the file's last line has no newline and does not parse
    yet. It is past the head the build reads up to, so the build ends there; the same line cut short below
    the head is a damaged record, and named."""
    april, june = (
        lb.root / "logbook" / "2026" / "04.jsonl",
        lb.root / "logbook" / "2026" / "06.jsonl",
    )
    as_it_was = april.read_bytes()
    whole = june.read_bytes()
    for path in (april, june):
        with path.open("ab") as fh:
            fh.write(b'{"seq": 13, "id": "0')
    assert lb.index_rebuild() == 12
    assert [int(line["seq"]) for _f, _o, line in lb.located_after(9, 12)] == [10, 11, 12]
    april.write_bytes(as_it_was)
    june.write_bytes(whole[:-20])  # seq 12 itself cut
    with pytest.raises(ValueError, match=june.name):
        list(lb.located_after(9, 12))


# -- B. an index made again under a sync ------------------------------------------------------------------


def _sync_with(lb: Logbook, monkeypatch: pytest.MonkeyPatch, act: Callable[[], None]) -> int:
    """A sync of 20 drafts, five a batch, of which the record has the first 12 (`lb`) and the sync writes
    the rest; then the same 20 again in the same run. `act` happens once, after the first new lines are
    committed, when the sync holds its connection to the index and is about to look what is there."""
    monkeypatch.setattr(store, "META_EVERY", 5)

    def drafts() -> Iterator[dict[str, Any]]:
        for n in range(20):
            yield _draft(n, month=4 + n // 4 if n < 12 else 6)
        act()
        for n in range(20):
            yield _draft(n, month=4 + n // 4 if n < 12 else 6)

    return lb.append_many(drafts())


@pytest.mark.parametrize("held", [1, 5, 12])
def test_a_sync_whose_index_was_made_again_beneath_it_lets_nothing_in_twice(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, held: int
) -> None:
    """Another process builds the index again and gets as far as `held` lines. The sync asked that index
    what the record has, and put its next lines after the gap with a `meta` that named the head."""
    wrote = _sync_with(lb, monkeypatch, lambda: _child(lb, BEGUN.format(lines=held)))
    assert wrote == 8, "the 12 there before, and the 8 written by this run, are all found again"
    raw = [line["payload"]["raw_id"] for line in lb.lines()]
    assert sorted(raw) == sorted(f"r{n}" for n in range(20))
    _whole(lb)


def test_an_extension_after_a_gap_is_not_taken(lb: Logbook) -> None:
    """`Index.add` itself: the index made again up to line 5 while this connection was open."""
    with lb.index() as mine:
        _child(lb, BEGUN.format(lines=5))
        meta = {**lb.meta, "seq": 13, "head": "x"}
        line = {**next(iter(lb.lines())), "seq": 13, "id": "0190f000-0000-7000-8000-000000000013"}
        row, _words = mine.rows_of(line, meta, "logbook/2026/06.jsonl", 0)
        assert mine.add([row], meta) is False
        assert mine.indexed()[0] == 5 and mine.unfinished()
    _whole(lb)


def test_a_sealed_sync_finds_its_lines_under_the_key_of_an_index_made_again(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sealed line's `raw_id` is blinded under the index's own key, and an index made again has another."""
    secret, recipient = sealing.generate_identity()
    path = lb.root.parent / "keys" / "owner.txt"
    sealing.write_identity_file(path, secret, "test")
    monkeypatch.setenv("LOGBOOK_IDENTITY_FILE", str(path))
    sealed = Logbook.init(lb.root.parent / "sealed", "Europe/Oslo")
    sealed._save_meta({**sealed.meta, "recipients": [recipient]})
    sealed = Logbook(sealed.root)
    monkeypatch.setattr(store, "META_EVERY", 3)

    def drafts() -> Iterator[dict[str, Any]]:
        for n in range(6):
            yield {**_draft(n), "tier": 2}
        _child(sealed, "made_again()")
        for n in range(9):
            yield {**_draft(n), "tier": 2}

    assert sealed.append_many(drafts()) == 9
    assert sealed.append_many([{**_draft(n), "tier": 2} for n in range(9)]) == 0
    _whole(sealed)


# -- C. a reader never takes an index barely begun ----------------------------------------------------------


def test_a_reader_finishes_an_index_barely_begun_even_while_a_writer_is_live(lb: Logbook) -> None:
    """A build from the first line stopped at line 3, and a sync is running elsewhere: an index a line or a
    batch behind a live writer is read as it stands, but this one holds a quarter of the record."""
    _child(lb, BEGUN.format(lines=3))
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    path = lb._lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pid": child.pid, "command": "logbook sync", "since": "x"}), encoding="utf-8")
    try:
        assert lb.writing()
        with index_module.Index.open(lb) as idx:
            assert idx.behind(lb.meta) and idx.unfinished()
        with lb.index() as idx:
            assert idx.indexed()[0] == 12 and not idx.unfinished()
    finally:
        path.unlink(missing_ok=True)
        child.kill()
        child.wait()
    _whole(lb)


# -- an index held past every wait fails no writer --------------------------------------------------------


def _always_held(monkeypatch: pytest.MonkeyPatch) -> None:
    def add(*_a: Any, **_k: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(index_module.Index, "add", add)


def test_a_sync_goes_on_when_its_index_stays_held(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as mp:
        _always_held(mp)
        assert _sync_with(lb, mp, lambda: None) == 8
    _whole(lb)


def test_repair_tail_says_the_index_was_left_when_it_stays_held(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = lb.meta
    with lb.index():
        pass
    with monkeypatch.context() as mp:
        mp.setattr(Logbook, "_index_if_current", lambda self, meta: None)
        lb.append(**{k: v for k, v in _draft(30).items()})
    lb._save_meta(before)  # a crash between the line and `logbook.json`
    with monkeypatch.context() as mp:
        _always_held(mp)
        report = lb.repair_tail()
    assert report.index == INDEX_LEFT and int(lb.meta["seq"]) == 13
    _whole(lb)


# -- a stop asked for is met inside a source, and between two days of the dream ------------------------------


def test_a_stop_during_a_sync_keeps_what_was_taken_and_takes_no_more(lb: Logbook) -> None:
    def drafts() -> Iterator[dict[str, Any]]:
        for n in range(20, 30):
            if n == 23:
                stopping.request()
            yield _draft(n)

    with pytest.raises(stopping.Stopped, match="a sync checkpoint"):
        lb.append_many(drafts())
    assert int(lb.meta["seq"]) == 16, "the four taken are written, the one the stop came in among them"
    stopping.reset()
    _whole(lb)


def test_a_stop_during_one_source_starts_no_other(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    import argparse
    from types import SimpleNamespace

    from logbook.commands import sync
    from logbook.contrib import adapters

    ran: list[str] = []

    def source(a: argparse.Namespace) -> None:
        ran.append(a.name)
        stopping.request()
        lb.append_many([_draft(40)])

    sources = [SimpleNamespace(NAME=name) for name in ("alpha", "beta")]
    monkeypatch.setattr(adapters, "live_adapters", lambda: sources)
    monkeypatch.setattr(sync, "_all_order", list)
    monkeypatch.setattr(sync, "_all_order_text", lambda live: "")
    monkeypatch.setattr(sync, "_unconfigured", lambda adapter: None)
    monkeypatch.setattr(sync, "_sync_source", source)
    a = argparse.Namespace(name=None, since=None, listen=None, until=None, restart=False)
    runs, interrupted = sync._run_all(a)
    assert ran == ["alpha"] and not interrupted
    assert runs == [last_run.Source("alpha", "stopped", 0), last_run.Source("beta", "not run", 0)]


def test_a_stop_during_the_dream_is_met_before_the_next_day(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    days: list[str] = []

    def one(_lb: Logbook, day: str, *_a: Any) -> dream.Outcome:
        days.append(day)
        stopping.request()
        return dream.Outcome(day, "empty", "")

    monkeypatch.setattr(dream, "ceiling", lambda lb: None)
    monkeypatch.setattr(dream, "endpoint", lambda found, env: None)
    monkeypatch.setattr(dream, "_catch_up_day", one)
    with pytest.raises(stopping.Stopped, match="the dream, before"):
        dream.catch_up(lb, 5)
    assert len(days) == 1
