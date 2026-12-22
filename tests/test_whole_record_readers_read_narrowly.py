"""The readers of the whole record read what they need and nothing else.

On a record of millions of lines a rollup that parses every line from the month files takes minutes,
though the index already holds what it needs: the owner's points as columns, and the few kinds of line
a reader quotes. `rollup countries` and `rollup nights` read the track and no line at all; `rollup
flights` the flight lines; `rollup places` and `rollup people` the evidence of who was there
(`present.EVIDENCE_KINDS`); `people drift` the kept reading of the people (`people.read_whole`), so a
second run at the same head reads only the last weeks again. What each prints is what the whole reading gave,
field for field.

On the demo month (the Oslo persona and her circle, who do not exist) and the four synthetic years."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from library_record import library_record

from logbook.cli import main
from logbook.commands.rollup import ROLLUPS
from logbook.contrib import demo, people_drift
from logbook.core import reading, rollup, store
from logbook.core.store import Logbook

WHAT = ("countries", "nights", "flights", "places", "people")
READS = {  # the kinds each rollup may read from the files, besides the overlay (retractions, resolutions)
    "countries": set(),
    "nights": set(),
    "flights": {"flight"},
    "places": {"event", "transcript", "note", "photo"},
    "people": {"event", "transcript", "note", "photo"},
}
OVERLAY = {"retraction", "resolution"}


@pytest.fixture(scope="module")
def roots(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("narrow")
    demo.generate(base / "demo", days=30, seed=1)
    library_record(base / "years")
    return {"demo": base / "demo", "years": base / "years"}


@pytest.fixture(params=("demo", "years"))
def lb(
    request: pytest.FixtureRequest, roots: dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(roots[request.param], root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _cli(capsys: pytest.CaptureFixture[str], *args: str) -> Any:
    capsys.readouterr()
    main(list(args))
    return json.loads(capsys.readouterr().out)


def _whole(lb: Logbook, what: str) -> Any:
    """The rollup from the whole reading of its window, every line read: what it always printed."""
    whole = reading.record_days(lb, None if what == "flights" else "location")
    assert whole is not None
    read = reading.read(lb, whole[0], whole[1])
    data = rollup.places(read) if what == "places" else ROLLUPS[what](read)
    return json.loads(json.dumps(data))


@pytest.mark.parametrize("what", WHAT)
def test_a_rollup_prints_what_the_whole_reading_gave(
    what: str, lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _cli(capsys, "rollup", what, "--json") == _whole(lb, what)


@pytest.mark.parametrize("what", WHAT)
def test_a_rollup_reads_only_its_kinds_from_the_files(
    what: str, lb: Logbook, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    read: Counter[str] = Counter()
    real = store.read_line_at

    def counted(fh: Any, offset: int) -> Any:
        line = real(fh, offset)
        read[str(line.get("kind"))] += 1
        return line

    monkeypatch.setattr(store, "read_line_at", counted)
    _cli(capsys, "rollup", what, "--json")
    assert set(read) <= READS[what] | OVERLAY, dict(read)


def test_people_drift_reads_the_kept_people_the_second_time(
    roots: dict[str, Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On the four years: the first run reads the record's evidence once and keeps the reading of the
    people; a second run, in a new process at the same head, reads again only the last weeks the kept
    reading brings forward (`people.MARGIN_DAYS`), a small part of what the first read, and prints
    the same."""
    root = tmp_path / "lb"
    shutil.copytree(roots["years"], root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    read: Counter[str] = Counter()
    real = store.read_line_at

    def counted(fh: Any, offset: int) -> Any:
        line = real(fh, offset)
        if line.get("kind") not in OVERLAY:
            read[str(line.get("kind"))] += 1
        return line

    monkeypatch.setattr(store, "read_line_at", counted)
    first = _cli(capsys, "people", "drift", "--json")
    cold = sum(read.values())
    read.clear()
    monkeypatch.setattr(people_drift.people, "_HELD", {})  # a new process: nothing held in memory
    assert _cli(capsys, "people", "drift", "--json") == first
    assert sum(read.values()) * 10 < cold, (dict(read), cold)
