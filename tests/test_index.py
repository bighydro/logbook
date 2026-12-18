"""index.sqlite: a disposable locator for the files (ADR 0001, 0007). Built by `logbook index` or by
the first reader that finds it missing or stale; kept current by append/append_many; never read by
verify. Deleting it loses nothing."""

from __future__ import annotations

import json
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from logbook import cli
from logbook.core import index, store
from logbook.core.export import write_day_package
from logbook.core.store import Logbook

ROOT = Path(__file__).resolve().parents[1]
TZ = "Europe/Oslo"  # UTC+1 in March: 23:30Z on the 1st is 00:30 local on the 2nd


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """Four lines, two per local day; three share UTC date 2026-03-01. No index yet."""
    lb = Logbook.init(tmp_path / "lb", TZ)
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    lb.append(
        at="2026-03-01T07:30:00Z",
        source="sim-phone",
        kind="location",
        tier=1,
        payload={"schema": "location/v1", "lat": 59.911, "lon": 10.75, "raw_id": "trk:1"},
    )
    lb.append(
        at="2026-03-01T22:00:00Z",
        source="manual",
        kind="note",
        tier=2,
        payload={"schema": "note/v1", "text": "late dinner"},
    )
    lb.append(  # 00:30 local on 2026-03-02
        at="2026-03-01T23:30:00Z",
        source="sim-phone",
        kind="location",
        tier=1,
        payload={"schema": "location/v1", "lat": 59.92, "lon": 10.74, "raw_id": "trk:2"},
    )
    lb.append(
        at="2026-03-02T08:00:00Z",
        source="sim-calendar",
        kind="event",
        tier=1,
        payload={"schema": "event/v1", "title": "Standup"},
    )
    return lb


def _rows(lb: Logbook, sql: str) -> list[tuple[Any, ...]]:
    """Read the index with a connection that is closed before the call returns: an open handle
    would stop the code under test from deleting the file (Windows refuses; Unix does not)."""
    with closing(sqlite3.connect(lb.index_path)) as db:
        return list(db.execute(sql))


def _tamper(lb: Logbook, *sql: str) -> None:
    """Run statements against the index and close the connection before returning."""
    with closing(sqlite3.connect(lb.index_path)) as db:
        for statement in sql:
            db.execute(statement)
        db.commit()


def _build(lb: Logbook) -> None:
    """Build (or refresh) the index and close it; a test must never hold an Index open."""
    with lb.index():
        pass


def _head_in_index(lb: Logbook) -> str:
    return str(_rows(lb, "SELECT value FROM meta WHERE key = 'head'")[0][0])


def _draft(i: int, source: str = "dawarich") -> dict[str, Any]:
    return {
        "at": f"2026-04-12T05:{i % 60:02d}:00Z",
        "source": source,
        "kind": "location",
        "tier": 1,
        "payload": {"schema": "location/v1", "lat": 59.9, "lon": 10.7, "raw_id": f"t:{i}"},
    }


# -- logbook index -----------------------------------------------------------------


def test_index_command_builds_from_the_files_and_records_the_head(lb: Logbook, capsys):
    assert not (lb.index_path).exists()
    cli.main(["repair", "index"])
    out = capsys.readouterr().out
    assert "indexed 4 lines" in out and "index.sqlite" in out
    assert _rows(lb, "SELECT count(*) FROM lines") == [(4,)]
    assert _head_in_index(lb) == lb.meta["head"]
    columns = [r[1] for r in _rows(lb, "PRAGMA table_info(lines)")]
    assert columns == [
        "seq",
        "id",
        "at",
        "day_local",
        "kind",
        "source",
        "tier",
        "raw_id",
        "file",
        "offset",
        "supersedes",
        "entity",
        "media",
        "subject",
        "lat",
        "lon",
        "end",
    ]
    indexes = {r[0] for r in _rows(lb, "SELECT name FROM sqlite_master WHERE type = 'index'")}
    assert {
        "lines_day_local",
        "lines_source_raw_id",
        "lines_kind_at",
        "lines_subject_at",
        "lines_kind_day_local",
    } <= indexes


def test_index_rows_carry_the_local_day_and_where_the_line_is_in_the_files(lb: Logbook):
    _build(lb)
    rows = _rows(lb, "SELECT seq, day_local, source, raw_id, file, offset FROM lines ORDER BY seq")
    assert [r[1] for r in rows] == ["2026-03-01", "2026-03-01", "2026-03-02", "2026-03-02"]
    assert rows[0][2:4] == ("sim-phone", "trk:1") and rows[1][3] is None
    for seq, _day, _source, _raw, file, offset in rows:
        with (lb.root / file).open("rb") as fh:
            fh.seek(offset)
            assert json.loads(fh.readline())["seq"] == seq
    assert rows[0][4] == "logbook/2026/03.jsonl"


def test_index_build_reports_progress_every_build_progress_every_lines(lb: Logbook, monkeypatch):
    monkeypatch.setattr(index, "BUILD_PROGRESS_EVERY", 3)
    seen: list[int] = []
    lb.index_rebuild(progress=lambda n, elapsed: seen.append(n))
    assert seen == [3]


# -- readers check the head and rebuild -------------------------------------------------


def test_show_looks_a_day_up_by_local_date(lb: Logbook, capsys):
    cli.main(["show", "2026-03-02"])
    out = capsys.readouterr().out
    assert "00:30" in out and "location" in out and "Standup" in out
    cli.main(["show", "2026-03-01"])
    out = capsys.readouterr().out
    assert "late dinner" in out and "08:30" in out and "Standup" not in out


def test_deleting_the_index_loses_nothing_show_rebuilds_it_silently(lb: Logbook, capsys):
    _build(lb)
    cli.main(["show", "2026-03-01"])
    before = capsys.readouterr()
    (lb.index_path).unlink()
    cli.main(["show", "2026-03-01"])
    after = capsys.readouterr()
    assert after.out == before.out and after.err == ""
    assert (lb.index_path).exists() and _head_in_index(lb) == lb.meta["head"]


def test_a_stale_index_is_rebuilt_before_it_is_read(lb: Logbook):
    _build(lb)
    _tamper(lb, "UPDATE meta SET value = 'stale' WHERE key = 'head'", "DELETE FROM lines WHERE seq = 4")
    assert lb.line_by_seq(4) is not None
    assert _head_in_index(lb) == lb.meta["head"] and _rows(lb, "SELECT count(*) FROM lines") == [(4,)]


def test_an_unreadable_index_is_treated_as_missing(lb: Logbook):
    (lb.index_path).write_bytes(b"not a database")
    assert [line["seq"] for line in lb.day_lines("2026-03-02")] == [3, 4]
    assert _head_in_index(lb) == lb.meta["head"]


def test_a_changed_timezone_rebuilds_the_index(lb: Logbook):
    _build(lb)
    meta = lb.meta
    meta["timezone"] = "UTC"
    lb._save_meta(meta)
    assert [line["seq"] for line in lb.day_lines("2026-03-01")] == [1, 2, 3]


def test_verify_never_opens_the_index(lb: Logbook, capsys):
    (lb.index_path).write_bytes(b"not a database")
    seq, _head, errors = lb.verify()
    assert errors == [] and seq == 4
    cli.main(["verify"])
    assert capsys.readouterr().out.startswith("valid")
    assert (lb.index_path).read_bytes() == b"not a database"


# -- connections: closed before any unlink, on every platform -------------------------------


def test_an_index_can_be_closed_deleted_and_reopened(lb: Logbook):
    idx = lb.index()
    idx.close()
    (lb.index_path).unlink()  # Windows would refuse this with the connection still open
    with lb.index() as again:
        assert again.by_seq(1) is not None
    assert _head_in_index(lb) == lb.meta["head"]


def test_discard_closes_its_own_connection_and_refuses_while_another_is_open(lb: Logbook):
    """Deleting index.sqlite under an open connection fails on Windows and silently succeeds on
    Unix; `discard` makes it fail everywhere, so the suite catches it on any platform."""
    with lb.index() as held:
        other = index.Index.open(lb)
        with pytest.raises(RuntimeError):
            other.discard()
        assert (lb.index_path).exists() and held.by_seq(1) is not None
    other.discard()  # `held` is closed now; `other` was closed by the refused attempt
    assert not (lb.index_path).exists()


def test_a_closed_index_refuses_to_be_read(lb: Logbook):
    idx = lb.index()
    idx.close()
    with pytest.raises(RuntimeError):
        idx.by_seq(1)


# -- writers keep it current ------------------------------------------------------------


def test_append_keeps_a_current_index_current_without_a_rebuild(lb: Logbook, monkeypatch):
    _build(lb)
    line = lb.append(
        at="2026-03-03T10:00:00Z",
        source="manual",
        kind="note",
        tier=2,
        payload={"schema": "note/v1", "text": "x"},
    )
    assert _head_in_index(lb) == line["hash"] == lb.meta["head"]
    assert _rows(lb, "SELECT seq, day_local FROM lines WHERE seq = 5") == [(5, "2026-03-03")]

    def no_rebuild(self: index.Index, progress: Any = None) -> int:
        raise AssertionError("the index was current; nothing should rebuild it")

    monkeypatch.setattr(index.Index, "rebuild", no_rebuild)
    assert [line["seq"] for line in lb.day_lines("2026-03-03")] == [5]


def test_append_discards_a_stale_index_rather_than_extending_it(lb: Logbook):
    _build(lb)
    _tamper(lb, "UPDATE meta SET value = 'stale' WHERE key = 'head'")
    lb.append(
        at="2026-03-03T10:00:00Z",
        source="manual",
        kind="note",
        tier=2,
        payload={"schema": "note/v1", "text": "x"},
    )
    assert not (lb.index_path).exists()


def test_append_many_updates_the_index_at_each_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "META_EVERY", 5)
    lb = Logbook.init(tmp_path / "lb", "UTC")
    snapshots: list[tuple[int, bool]] = []

    def drafts() -> Iterator[dict[str, Any]]:
        for i in range(13):
            if i in (7, 12):  # between checkpoints
                (count,) = _rows(lb, "SELECT count(*) FROM lines")[0]
                snapshots.append((count, _head_in_index(lb) == lb.meta["head"]))
            yield _draft(i)

    lb.append_many(drafts())
    assert snapshots == [(5, True), (10, True)]
    assert _rows(lb, "SELECT count(*) FROM lines") == [(13,)] and _head_in_index(lb) == lb.meta["head"]


def test_append_many_dedupes_with_one_select_per_batch(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "META_EVERY", 5)
    lb = Logbook.init(tmp_path / "lb", "UTC")
    assert lb.append_many(_draft(i) for i in range(4)) == 4
    statements: list[str] = []
    original_connect = sqlite3.connect

    def tracing(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        db = original_connect(*args, **kwargs)
        db.set_trace_callback(statements.append)
        return db

    monkeypatch.setattr(sqlite3, "connect", tracing)
    again = [
        *(_draft(i) for i in range(12)),
        _draft(5),
        _draft(2, source="owntracks"),
    ]  # 14 drafts, 3 batches
    assert lb.append_many(again) == 9  # t:4..t:11 and t:2 from the other source
    selects = [s for s in statements if s.lstrip().upper().startswith("SELECT") and "raw_id" in s]
    assert len(selects) == 3
    seq, _head, errors = lb.verify()
    assert errors == [] and seq == 13


def test_interrupted_append_many_leaves_the_index_at_the_last_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "META_EVERY", 5)
    lb = Logbook.init(tmp_path / "lb", "UTC")

    def interrupted() -> Iterator[dict[str, Any]]:
        for i in range(30):
            if i == 12:
                raise KeyboardInterrupt
            yield _draft(i)

    with pytest.raises(KeyboardInterrupt):
        lb.append_many(interrupted())
    assert _rows(lb, "SELECT count(*) FROM lines") == [(12,)] and _head_in_index(lb) == lb.meta["head"]
    assert lb.append_many(_draft(i) for i in range(30)) == 18


# -- retract, export ------------------------------------------------------------------


def test_retract_finds_the_line_through_the_index_and_records_the_retraction(lb: Logbook, capsys):
    _build(lb)
    (lb.index_path).unlink()
    cli.main(["repair", "retract", "2", "wrong cafe"])
    assert "retracted #2" in capsys.readouterr().out
    assert _rows(lb, "SELECT kind FROM lines WHERE seq = 5") == [("retraction",)]
    cli.main(["show", "2026-03-01"])
    out = capsys.readouterr().out
    assert "retracted #2: wrong cafe" in out and "late dinner" not in out


def test_export_day_reads_the_same_package_with_or_without_the_index(lb: Logbook, tmp_path: Path):
    lb.retract(3, "not me", at="2026-03-05T09:00:00Z")
    write_day_package(lb, "2026-03-02", tmp_path / "a", generated_at="2026-03-06T00:00:00Z")
    (lb.index_path).unlink()
    write_day_package(lb, "2026-03-02", tmp_path / "b", generated_at="2026-03-06T00:00:00Z")
    a, b = (tmp_path / "a" / "package.json").read_bytes(), (tmp_path / "b" / "package.json").read_bytes()
    assert a == b
    entries = json.loads(a)["entries"]
    assert [e["seq"] for e in entries] == [3, 4] and "retracted_by" in entries[0]


def test_export_days_with_a_current_index_does_not_scan_the_files(lb: Logbook, tmp_path: Path, monkeypatch):
    _build(lb)
    calls: list[Path] = []
    original = Logbook.files

    def counting(self: Logbook) -> list[Path]:
        calls.append(self.root)
        return original(self)

    scanned_before: list[int] = []  # the scans made by the time the run's one crossing line is appended
    by_append: list[int] = []  # the files() calls the append makes itself, to find its month file
    appending = Logbook.append

    def append(self: Logbook, *args: object, **kwargs: object) -> object:
        scanned_before.append(len(calls))
        line = appending(self, *args, **kwargs)  # type: ignore[arg-type]
        by_append.append(len(calls) - scanned_before[-1])
        return line

    monkeypatch.setattr(Logbook, "files", counting)
    monkeypatch.setattr(Logbook, "append", append)
    cli.main(["export", "--days", "2026-03-01", "2026-03-02", "--out", str(tmp_path / "o")])
    assert scanned_before == [0], "the export reads through the index, no month file scanned"
    assert len(calls) == sum(by_append), "the only files() calls are the crossing line's own append"
    assert sorted(p.name for p in (tmp_path / "o").iterdir()) == ["2026-03-01", "2026-03-02"]


def test_whole_log_export_and_verify_read_the_files_not_the_index(lb: Logbook, tmp_path: Path, capsys):
    _build(lb)
    _tamper(lb, "DELETE FROM lines")  # a lying index; head still matches
    cli.main(["export", str(tmp_path / "all.jsonl")])
    assert "exported 4 lines" in capsys.readouterr().out
    assert len((tmp_path / "all.jsonl").read_text(encoding="utf-8").splitlines()) == 4


def test_index_sqlite_is_in_the_root_ignore_list():
    assert "index.sqlite" in (ROOT / ".gitignore").read_text(encoding="utf-8").split()


# -- resolutions: every resolution/v1 line, in chain order, kept in step by append ------------------


def _resolution(value: str, label: str) -> dict[str, Any]:
    return {
        "schema": "resolution/v1",
        "ref": {"kind": "email", "value": value},
        "entity": {"type": "person", "id": "019cadd3-6bc0-7dcd-9133-043f5aabf2a9", "registry": "logbook"},
        "label": label,
    }


def test_resolutions_lists_every_resolution_line_in_seq_order_and_nothing_else(lb: Logbook):
    lb.append(
        at="2026-03-05T10:00:00Z", source="manual", kind="resolution", tier=2, payload=_resolution("a@x", "A")
    )
    lb.append(
        at="2026-03-04T10:00:00Z", source="manual", kind="resolution", tier=2, payload=_resolution("b@x", "B")
    )
    with lb.index() as idx:  # built from the files: a rebuild
        assert [line["payload"]["label"] for line in idx.resolutions()] == ["A", "B"]
        assert {line["kind"] for line in idx.resolutions()} == {"resolution"}


def test_resolutions_sees_a_line_appended_after_the_index_was_built(lb: Logbook):
    _build(lb)
    lb.append(
        at="2026-03-05T10:00:00Z", source="manual", kind="resolution", tier=2, payload=_resolution("a@x", "A")
    )
    with lb.index() as idx:  # incremental add, no rebuild
        assert [line["payload"]["label"] for line in idx.resolutions()] == ["A"]


def test_by_kind_lists_every_line_of_one_kind_in_chain_order(lb: Logbook):
    with lb.index() as idx:
        points = idx.by_kind("location")
        assert [p["payload"]["raw_id"] for p in points] == ["trk:1", "trk:2"]
        assert [int(p["seq"]) for p in points] == sorted(int(p["seq"]) for p in points)
        assert idx.by_kind("flight") == []


def test_of_kind_streams_one_kind_optionally_cut_to_a_window_of_local_days(lb: Logbook):
    """`of_kind` streams every line of one kind in file order; with day bounds, only those whose
    local day is inside them (either bound may be None), so a reader of one kind over one year
    never reads the other years' lines from the files."""
    with lb.index() as idx:
        assert [p["payload"]["raw_id"] for p in idx.of_kind("location")] == ["trk:1", "trk:2"]
        assert [p["payload"]["raw_id"] for p in idx.of_kind("location", "2026-03-02", "2026-03-02")] == [
            "trk:2"
        ]
        assert [p["payload"]["raw_id"] for p in idx.of_kind("location", None, "2026-03-01")] == ["trk:1"]
        assert [p["payload"]["raw_id"] for p in idx.of_kind("location", "2026-03-02", None)] == ["trk:2"]
        assert list(idx.of_kind("location", "2026-04-01", "2026-04-30")) == []


def test_superseded_maps_each_superseded_id_to_the_seq_that_superseded_it(lb: Logbook):
    first = lb.append(
        at="2026-03-01T10:00:00Z", source="manual", kind="flight", tier=1, payload={"schema": "flight/v1"}
    )
    second = lb.append(
        at="2026-03-01T10:00:00Z",
        source="flighty",
        kind="flight",
        tier=1,
        payload={"schema": "flight/v1", "supersedes": first["id"]},
    )
    with lb.index() as idx:
        assert idx.superseded("flight") == {first["id"]: int(second["seq"])}
        assert idx.superseded("note") == {}


# -- the columns a reader clusters from: location points and evidence, nothing read from the files -------


def test_locations_serves_the_points_of_a_window_from_the_index_alone(lb: Logbook, monkeypatch):
    """`places propose` clusters the owner's points, and the points of the assets it asks for, from
    the index's own `subject`, `lat` and `lon` columns: one subject per call; a location line whose
    coordinates are not numbers has none and is left out, as `stays.derive` leaves it out; a point
    outside the days is left out; a retracted point is left out, by the retraction's `supersedes`
    column. No month file is opened."""
    boat = lb.append(
        at="2026-03-01T08:00:00Z",
        source="ais",
        kind="location",
        tier=1,
        payload={"schema": "location/v1", "lat": 59.9, "lon": 10.7, "subject": "boat", "raw_id": "ais:1"},
    )
    lb.append(
        at="2026-03-01T08:10:00Z",
        source="ais",
        kind="location",
        tier=1,
        payload={"schema": "location/v1", "lat": 59.9, "lon": 10.7, "subject": "other", "raw_id": "ais:2"},
    )
    lb.append(
        at="2026-03-01T09:00:00Z",
        source="sim-phone",
        kind="location",
        tier=1,
        payload={"schema": "location/v1", "lat": "59.9", "lon": 10.7, "raw_id": "trk:bad"},
    )
    retracted = lb.append(
        at="2026-03-01T09:30:00Z",
        source="sim-phone",
        kind="location",
        tier=1,
        payload={"schema": "location/v1", "lat": 59.95, "lon": 10.75, "raw_id": "trk:gone"},
    )
    lb.retract(int(retracted["seq"]), "a test")
    lb.append(
        at="2026-03-03T09:00:00Z",
        source="sim-phone",
        kind="location",
        tier=1,
        payload={"schema": "location/v1", "lat": 59.93, "lon": 10.73, "raw_id": "trk:3"},
    )
    with lb.index():
        pass
    opened: list[Path] = []
    original = Path.open

    def counting(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.suffix == ".jsonl":
            opened.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", counting)
    with lb.index() as idx:
        assert idx.locations("2026-03-01", "2026-03-02") == [
            (1, "2026-03-01T07:30:00Z", 59.911, 10.75),
            (3, "2026-03-01T23:30:00Z", 59.92, 10.74),
        ]
        assert idx.locations("2026-03-01", "2026-03-02", "boat") == [
            (int(boat["seq"]), boat["at"], 59.9, 10.7)
        ]
        assert idx.locations("2026-03-01", "2026-03-02", "nobody") == []
        three_days = idx.locations("2026-03-01", "2026-03-03")
        assert [at[:10] for _seq, at, _lat, _lon in three_days] == ["2026-03-01", "2026-03-01", "2026-03-03"]
        assert idx.ids([1, 3, 999]) == {1: owner_id(lb, 1), 3: owner_id(lb, 3)}
    assert opened == []


def owner_id(lb: Logbook, seq: int) -> str:
    with closing(sqlite3.connect(lb.index_path)) as db:
        return str(db.execute("SELECT id FROM lines WHERE seq = ?", (seq,)).fetchone()[0])


def test_evidence_serves_the_kinds_that_promote_a_stay_with_their_spans(lb: Logbook, monkeypatch):
    """The `end` column is what `stays.derive` needs of a note, an event or a message to attach it to
    a stay: a line with an `end` counts when its span overlaps. Served from the index alone."""
    lb.append(
        at="2026-03-01T09:00:00Z",
        end="2026-03-01T10:00:00Z",
        source="sim-calendar",
        kind="event",
        tier=1,
        payload={"schema": "event/v1", "title": "Planning"},
    )
    lb.append(
        at="2026-03-01T09:30:00Z",
        source="flighty",
        kind="flight",
        tier=1,
        payload={"schema": "flight/v1"},
    )
    with lb.index():
        pass
    standup = [e for e in lb.lines() if e["kind"] == "event" and e["at"].startswith("2026-03-02")]
    opened: list[Path] = []
    original = Path.open

    def counting(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.suffix == ".jsonl":
            opened.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", counting)
    with lb.index() as idx:
        assert idx.evidence(("event", "note"), "2026-03-01", "2026-03-01") == [
            ("event", "2026-03-01T09:00:00Z", "2026-03-01T10:00:00Z"),
            ("note", "2026-03-01T22:00:00Z", None),
        ]
        assert idx.evidence(("event", "note"), "2026-03-02", "2026-03-02") == [
            ("event", "2026-03-02T08:00:00Z", None) for _ in standup
        ]
        assert idx.evidence(("event",), "2026-03-03", "2026-03-03") == []
    assert opened == []


def _flight(lb: Logbook, supersedes: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"schema": "flight/v1"}
    if supersedes is not None:
        payload["supersedes"] = supersedes
    return lb.append(at="2026-03-01T10:00:00Z", source="manual", kind="flight", tier=1, payload=payload)


def _retract(lb: Logbook, line: dict[str, Any]) -> dict[str, Any]:
    return lb.append(
        at="2026-03-02T10:00:00Z",
        source="manual",
        kind="retraction",
        tier=2,
        payload={"schema": "retraction/v1", "supersedes": line["id"], "seq": line["seq"], "reason": ""},
    )


@pytest.mark.parametrize(
    ("shape", "retract", "superseded"),
    [
        ("twice", None, {"A": "C"}),  # B and C both supersede A: the last of them names it
        ("twice", "C", {"A": "B"}),  # #321: C retracted, B still stands and supersedes A
        ("twice", "B", {"A": "C"}),
        ("twice", "BC", {}),  # both superseders retracted: A stands again
        ("chain", None, {"A": "B", "B": "C"}),  # A←B←C: a superseded superseder still supersedes
        ("chain", "C", {"A": "B"}),  # C retracted: B stands, A stays superseded
        ("chain", "B", {"B": "C"}),  # B retracted: it supersedes nothing, so A stands
    ],
)
def test_superseded_counts_only_superseders_not_retracted_and_a_rebuild_agrees(
    lb: Logbook, shape: str, retract: str | None, superseded: dict[str, str]
):
    """Issue #321, the owner's v1 rule: a line is superseded while at least one line of its kind that
    is not retracted supersedes it, and `superseded` names the last such line. A retracted superseder
    supersedes nothing; a superseder that is itself superseded still does. The index rebuilt from the
    files says the same as the index kept current by the appends."""
    a = _flight(lb)
    b = _flight(lb, a["id"])
    c = _flight(lb, a["id"] if shape == "twice" else b["id"])
    lines = {"A": a, "B": b, "C": c}
    for name in retract or "":
        _retract(lb, lines[name])
    want = {lines[old]["id"]: int(lines[new]["seq"]) for old, new in superseded.items()}
    with lb.index() as idx:
        assert idx.superseded("flight") == want
    lb.index_rebuild()
    with lb.index() as idx:
        assert idx.superseded("flight") == want


def test_superseded_retractions_are_every_retraction_as_rfc_0003_reads_them(lb: Logbook):
    """`superseded("retraction")` is the retracted lines, by the last retraction of each (RFC 0003
    rule 4); a retraction is never itself retracted (rule 1), so nothing is taken away from it."""
    a = _flight(lb)
    first, second = _retract(lb, a), _retract(lb, a)
    with lb.index() as idx:
        assert idx.superseded("retraction") == {a["id"]: int(second["seq"])}
    assert first["seq"] < second["seq"]


def test_the_kinds_and_spans_are_read_down_the_index(tmp_path: Path) -> None:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    for at, kind in (
        ("2026-06-02T10:00:00Z", "note"),
        ("2026-06-01T10:00:00Z", "location"),
        ("2026-06-05T10:00:00Z", "note"),
    ):
        payload: dict[str, Any] = (
            {"schema": f"{kind}/v1", "text": "x"}
            if kind == "note"
            else {"schema": "location/v1", "lat": 59.9, "lon": 10.7}
        )
        lb.append(at=at, source="manual", kind=kind, tier=1, payload=payload)
    with lb.index() as idx:
        assert idx.kind_names() == sorted(row["kind"] for row in idx.kinds())
        assert idx.span(None) == ("2026-06-01", "2026-06-05")
        assert idx.span("note") == ("2026-06-02", "2026-06-05")
        assert idx.span("call") is None
        assert idx.last_file("note") == "logbook/2026/06.jsonl" and idx.last_file("call") == ""


def test_an_index_another_connection_holds_is_never_discarded(lb: Logbook):
    """`database is locked` is another writer at work (a rebuild, an index being added), not a file
    SQLite cannot read: opening it raises that, and the file is left whole for its writer (on the
    owner's Air, 16 Dec 2026, a build met the index held by another writer and tried to discard it)."""
    _build(lb)
    size = lb.index_path.stat().st_size
    holder = sqlite3.connect(lb.index_path, timeout=0, isolation_level=None)
    try:
        holder.execute("BEGIN EXCLUSIVE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            index.Index.open(lb)
        assert lb.index_path.exists() and lb.index_path.stat().st_size == size, "never discarded"
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    assert [line["seq"] for line in lb.day_lines("2026-03-02")] == [3, 4]
    assert _head_in_index(lb) == lb.meta["head"]


def test_held_tells_another_writer_from_a_file_sqlite_cannot_read():
    assert index.held(sqlite3.OperationalError("database is locked"))
    assert index.held(sqlite3.OperationalError("database table is locked"))
    assert not index.held(sqlite3.DatabaseError("file is not a database"))
    assert not index.held(sqlite3.OperationalError("no such table: lines"))
