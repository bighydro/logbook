"""When who is who changed, the workers of a Library build do not each read the whole record again:
one reads it and the others load what it kept. The record is invented (`logbook demo`, Oslo)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from logbook.contrib import demo, library_build, people_drift, people_review, promises, serve
from logbook.core import kept, people
from logbook.core.store import Logbook

WORKERS = 3
READINGS = {
    "people": people.MEMO_FILE,
    "contacts": people_drift.KEPT_FILE,
    "promises": promises.KEPT_FILE,
}


def _in_a_worker(root: str, marks: str) -> int:
    """What a person's page reads, in a build's worker, with a mark left for each reading of every line;
    each is held a moment, so workers that do not wait for one another are all inside it at once."""

    def marked(name: str, read: Any, whole: Any) -> Any:
        def reading(*args: Any, **kwargs: Any) -> Any:
            if whole(kwargs):
                (Path(marks) / f"{name}-{os.getpid()}-{time.monotonic_ns()}").touch()
                time.sleep(1.0)
            return read(*args, **kwargs)

        return reading

    people._whole = marked("people", people._whole, lambda _kw: True)
    promises._extract = marked("promises", promises._extract, lambda kw: not kw.get("after_seq"))
    (Path(marks) / f"ready-{os.getpid()}").touch()
    until = time.monotonic() + 60
    while len(list(Path(marks).glob("ready-*"))) < WORKERS and time.monotonic() < until:
        time.sleep(0.01)
    lb = Logbook(Path(root))
    report = people.read_whole(lb)
    assert report is not None
    people_drift.real_contacts(lb, report)
    promises.extract(lb)
    return len(report.known)


def test_one_worker_reads_the_whole_record_and_the_others_wait(tmp_path: Path) -> None:
    lb = demo.generate(tmp_path / "Demo", days=20, seed=1)
    marks = tmp_path / "marks"
    marks.mkdir()
    with library_build._Renderer(serve.Site(lb), WORKERS) as render:
        assert render.pool is not None
        asked = [render.pool.submit(_in_a_worker, str(lb.root), str(marks)) for _ in range(WORKERS)]
        known = {f.result(timeout=120) for f in asked}
    assert len(list(marks.glob("ready-*"))) == WORKERS  # each in a process of its own
    assert len(known) == 1
    assert len(list(marks.glob("people-*"))) == 1
    assert len(list(marks.glob("promises-*"))) == 1


def test_the_readings_that_take_turns_are_the_ones_kept() -> None:
    assert set(kept.BY_ONE) == {
        *READINGS.values(),
        people.MEMO_SINCE_FILE,
        people_drift.KEPT_SINCE_FILE,
        people_review.KEPT_FILE,
    }


class _Lock:
    taken = 0

    def __enter__(self) -> None:
        _Lock.taken += 1

    def __exit__(self, *exc: object) -> None:
        return None


def test_a_reading_not_on_the_disk_waits_for_nobody(tmp_path: Path) -> None:
    at = tmp_path / kept.BY_ONE[0]
    try:
        kept.take_turns({at.name: _Lock()})
        with kept.alone(at):
            assert _Lock.taken == 1
        with kept.alone(None), kept.alone(tmp_path / "another.json"):
            assert _Lock.taken == 1
        kept._IN_MEMORY.add(at)
        with kept.alone(at):  # a sealed record's: the others could not load it, so waiting gains nothing
            assert _Lock.taken == 1
    finally:
        kept._IN_MEMORY.discard(at)
        kept.take_turns({})
