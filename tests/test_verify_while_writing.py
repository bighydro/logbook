"""`verify` (and `doctor`'s record check) while another command writes. The walk takes minutes on a long
record and a scheduled `sync --quick` appends every ten: a line written after `logbook.json` was read is
the record growing, not a record that is damaged. What is damaged is still said: a tail `logbook.json`
never comes to name, a second line of one seq, a line that does not chain. Synthetic Oslo persona; nobody
in it exists."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pytest

from logbook.contrib import doctor
from logbook.core import store
from logbook.core.store import Logbook


def _note(month: int, day: int = 1) -> dict[str, Any]:
    return {
        "at": f"2026-{month:02d}-{day:02d}T08:00:00Z",
        "source": "manual",
        "kind": "note",
        "tier": 1,
        "payload": {"schema": "note/v1", "text": f"synthetic note {month}-{day} from the marina"},
    }


@pytest.fixture
def lb(tmp_path: Path) -> Logbook:
    """Three month files, a line each."""
    lb = Logbook.init(tmp_path / "Logbook", "Europe/Oslo")
    for month in (3, 4, 5):
        lb.append(**_note(month))
    return lb


class Meanwhile:
    """A `progress` that does `act` once, when the walk has read the first month file (March) to its end."""

    def __init__(self, act: Any) -> None:
        self.act, self.done = act, False

    def __call__(self, *_: Any) -> None:
        if not self.done:
            self.done = True
            self.act()


def _raw(lb: Logbook, month: int, line: dict[str, Any]) -> None:
    with (lb.root / "logbook" / "2026" / f"{month:02d}.jsonl").open("ab") as fh:
        fh.write(json.dumps(line).encode("utf-8") + b"\n")


def test_a_line_appended_while_the_files_are_walked_is_no_failure(lb: Logbook) -> None:
    meanwhile = Meanwhile(lambda: lb.append(**_note(5, 2)))
    seq, head, errors = lb.verify(progress=meanwhile)
    assert meanwhile.done and errors == []
    assert (seq, head) == (4, lb.meta["head"]), "the new line is checked with the others"


def test_lines_to_a_month_already_read_and_to_one_that_is_not(lb: Logbook) -> None:
    """Seq 4 goes to March, which the walk has finished, and seq 5 to May, which it has not: read as it
    comes, the record would have a hole."""

    def two() -> None:
        lb.append(**_note(3, 2))
        lb.append(**_note(5, 2))

    seq, head, errors = lb.verify(progress=Meanwhile(two))
    assert errors == [] and (seq, head) == (5, lb.meta["head"])


def test_doctor_passes_a_record_that_grew_under_the_check(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    walk = Logbook.lines

    def growing(self: Logbook, *_: Any, **__: Any) -> Any:
        return walk(self, Meanwhile(lambda: self.append(**_note(5, 2))))

    monkeypatch.setattr(Logbook, "lines", growing)
    check = doctor.record_check(lb)
    assert check.status == "pass", check.detail


@pytest.mark.parametrize("torn", [False, True])
def test_a_line_on_disk_and_not_yet_named_is_looked_at_again(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, torn: bool
) -> None:
    """A writer between the line and `logbook.json` (SPEC §3, write order), or inside the line."""
    line = lb.append(**_note(5, 2))
    path = lb.root / "logbook" / "2026" / "05.jsonl"
    whole, after = path.read_bytes(), lb.meta
    before = {**after, "seq": 3, "head": line["prev"]}
    lb._save_meta(before)
    if torn:
        path.write_bytes(whole[:-40])
    held, finish = threading.Event(), threading.Event()

    def writer() -> None:
        with lb.writer():
            held.set()
            finish.wait(30)
            path.write_bytes(whole)
            lb._save_meta(after)

    thread = threading.Thread(target=writer)
    thread.start()
    assert held.wait(30)

    def sleep(_: float) -> None:
        finish.set()
        thread.join(30)

    monkeypatch.setattr(store.time, "sleep", sleep)
    seq, head, errors = lb.verify()
    finish.set()
    thread.join(30)
    assert errors == [] and (seq, head) == (4, line["hash"])


def test_a_tail_no_writer_comes_to_name_is_still_a_failure(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = lb.append(**_note(5, 2))
    lb._save_meta({**lb.meta, "seq": 3, "head": line["prev"]})
    said = f"logbook.json says seq=3 head={line['prev'][:12]}…, files say seq=4 head={line['hash'][:12]}…"
    assert lb.verify()[2] == [said], "no writer: said at once"
    monkeypatch.setattr(Logbook, "writing", lambda self: True)
    monkeypatch.setattr(store, "SETTLE_S", 0.0)
    assert lb.verify()[2] == [said], "a writer that never names it: said after the wait"


def test_a_fork_is_still_a_failure_while_the_record_grows(lb: Logbook) -> None:
    """Two lines of seq 4, both chained from seq 3, written while the walk ran."""

    def fork() -> None:
        line = lb.append(**_note(5, 2))
        _raw(lb, 4, {**line, "at": "2026-04-02T08:00:00Z"})

    errors = lb.verify(progress=Meanwhile(fork))[2]
    assert any("seq 4 expected 5" in e for e in errors), errors


def test_damage_below_the_head_is_still_a_failure_while_the_record_grows(lb: Logbook) -> None:
    path = lb.root / "logbook" / "2026" / "04.jsonl"
    path.write_bytes(path.read_bytes().replace(b"marina", b"harbor"))
    errors = lb.verify(progress=Meanwhile(lambda: lb.append(**_note(5, 2))))[2]
    assert errors == ["line 2: hash does not recompute"]


def test_a_line_that_is_not_one_is_still_a_failure_while_the_record_grows(lb: Logbook) -> None:
    with (lb.root / "logbook" / "2026" / "04.jsonl").open("ab") as fh:
        fh.write(b"not a line\n")
    named = lb.meta
    line = Logbook(lb.root)._line(named, 4, named["head"], **_note(5, 2))

    def grow() -> None:  # by hand: `append` refuses such a record
        _raw(lb, 5, line)
        lb._save_meta({**named, "seq": 4, "head": line["hash"]})

    errors = lb.verify(progress=Meanwhile(grow))[2]
    assert any("04.jsonl" in e for e in errors), errors


def test_files_out_of_seq_order_that_grow_are_read_sorted_and_pass(lb: Logbook) -> None:
    """SPEC §3 orders by seq wherever a line lives: `verify`'s second, sorted reading holds to the same."""
    april, may = (lb.root / "logbook" / "2026" / f"{m}.jsonl" for m in ("04", "05"))
    may.write_bytes(may.read_bytes() + april.read_bytes())
    april.unlink()
    sorted_walk = Logbook._lines_by_seq
    meanwhile = Meanwhile(lambda: lb.append(**_note(6)))

    def growing(self: Logbook, *a: Any, **k: Any) -> Any:
        meanwhile()
        return sorted_walk(self, *a, **k)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(Logbook, "_lines_by_seq", growing)
        seq, head, errors = lb.verify()
    assert meanwhile.done and errors == [] and (seq, head) == (4, lb.meta["head"])
