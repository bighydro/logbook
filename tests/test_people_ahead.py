"""The people built ahead at the 06:00 close (`people_ahead`, ADR 0027): placed by the rules when the
owner's `policy/review.json` is there, the review queue, the merge proposals and the priority ranking
kept so the three commands answer from them, byte for byte, while the head and the day stand; and one
line for the Today page. The fixture is the rules fixture's (`review_rules_people.py`); nobody in it
exists."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from review_rules_people import rules_record

from logbook import cli
from logbook.commands import sync
from logbook.commands.people import render_listing
from logbook.contrib import people_ahead, people_merge, people_review, review_rules
from logbook.core.store import Logbook

NOW = datetime(2026, 12, 18, 5, 0, tzinfo=UTC)  # 06:00 in Oslo: the close
LATER = datetime(2026, 12, 18, 14, 0, tzinfo=UTC)
TOMORROW = datetime(2026, 12, 19, 5, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _pinned(monkeypatch: pytest.MonkeyPatch) -> None:
    """Today is 18 December 2026 for the ranking and for the kept listings."""
    monkeypatch.setattr(people_review, "_now", lambda: LATER)
    real = people_ahead.today_of
    monkeypatch.setattr(people_ahead, "today_of", lambda lb, now=None: real(lb, now or LATER))


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    cli.main([*args])
    return capsys.readouterr().out


def _live(capsys: pytest.CaptureFixture[str], lb: Logbook) -> dict[str, str]:
    """Every listing as the command prints it from the record, nothing kept."""
    people_ahead._building = True
    try:
        return {name: _run(capsys, *argv) for name, argv in people_ahead.LISTINGS.items()}
    finally:
        people_ahead._building = False


def _refuse(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reading the record for a listing is an error from here on: only a kept listing answers."""

    def refused(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("read the record")

    monkeypatch.setattr(people_review, "read", refused)
    monkeypatch.setattr(people_review, "priority", refused)
    monkeypatch.setattr(people_merge, "read", refused)


def test_the_close_without_the_rules_file_writes_nothing_and_says_what_the_rules_would_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    seq = lb.meta["seq"]
    said: list[str] = []
    done = people_ahead.close(lb, render_listing, NOW, say=said.append)
    assert Logbook(lb.root).meta["seq"] == seq, "no file, no line written"
    assert (done.placed, done.would, done.for_you, done.kept) == (0, 18, 3, 6)
    assert said == [done.line]
    assert done.line.startswith("people: 0 placed by the rules (18 would be, once policy/review.json exists")
    assert done.line.endswith(", 3 for you")
    today = people_ahead.read_today(lb.root)
    assert today is not None and today["line"] == done.line and today["day"] == "2026-12-18"
    assert today["for_you"] == 3 and today["would_place"] == 18
    assert "Nina" not in json.dumps(today) and "@" not in json.dumps(today), "the line names nobody"
    assert not review_rules.path_of(lb.root).exists(), "the close never writes the rules"


def test_with_the_rules_file_the_close_places_by_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    review_rules.write_default(lb.root)
    seq = int(lb.meta["seq"])
    done = people_ahead.close(lb, render_listing, NOW, say=lambda _line: None)
    assert done.line == "people: 18 placed by the rules, 3 for you"
    assert (done.placed, done.rejected, done.for_you) == (18, 6, 3), "the noreply sender is never proposed"
    assert int(Logbook(lb.root).meta["seq"]) > seq
    left = json.loads(_run(capsys, "people", "review", "--json"))["proposals"]
    assert len(left) == 3, "what the rules left, served or read"


def test_the_commands_answer_from_the_close_byte_for_byte_while_the_head_and_the_day_stand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    live = _live(capsys, lb)
    people_ahead.close(lb, render_listing, NOW, say=lambda _line: None)
    with monkeypatch.context() as m:
        _refuse(m)
        for name, argv in people_ahead.LISTINGS.items():
            assert _run(capsys, *argv) == live[name], name
        with pytest.raises(AssertionError, match="read the record"):
            cli.main(["people", "--priority", "--year", "2026"])  # a year is not what was kept
        with pytest.raises(AssertionError, match="read the record"):
            cli.main(["people", "review", "--auto", "--dry-run"])  # deciding reads the queue
    capsys.readouterr()


def test_the_close_reads_each_listing_s_record_once_for_the_text_and_the_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The merge proposals and the ranking are worked out once, and printed twice: the text and the JSON."""
    lb = rules_record(tmp_path, monkeypatch)
    live = _live(capsys, lb)
    read: list[str] = []

    def counted(name: str, real: Any) -> Any:
        def call(*a: Any, **k: Any) -> Any:
            read.append(name)
            return real(*a, **k)

        return call

    monkeypatch.setattr(people_merge, "read", counted("merge", people_merge.read))
    monkeypatch.setattr(people_review, "priority", counted("priority", people_review.priority))
    assert people_ahead.build(lb, render_listing, LATER) == len(people_ahead.LISTINGS)
    assert sorted(read) == ["merge", "priority"]
    for name in people_ahead.LISTINGS:
        assert people_ahead.served(lb, name, LATER) == live[name], name
    read.clear()
    _live(capsys, lb)
    assert sorted(read) == ["merge", "merge", "priority", "priority"], "nothing is held once it is built"


def test_a_line_appended_since_or_a_new_day_reads_the_record_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    people_ahead.close(lb, render_listing, NOW, say=lambda _line: None)
    assert people_ahead.served(lb, "review", LATER) is not None
    assert people_ahead.served(lb, "priority", TOMORROW) is None, "the ranking ends today: a new day reads"
    lb.append(
        at="2026-12-18T09:00:00Z",
        source="manual",
        kind="note",
        tier=2,
        payload={"schema": "note/v1", "text": "x"},
    )
    assert people_ahead.served(Logbook(lb.root), "review", LATER) is None, "the head moved"
    people_ahead.close(Logbook(lb.root), render_listing, NOW, say=lambda _line: None)
    assert people_ahead.served(Logbook(lb.root), "review", LATER) is not None
    (lb.root / "policy" / "review.json").write_text(json.dumps({"yes": [], "no": []}), encoding="utf-8")
    assert people_ahead.served(Logbook(lb.root), "review", LATER) is None, "a policy changed"


def test_the_scheduled_close_runs_the_step_and_never_fails_on_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    said = sync._people_ahead(lb)
    assert said == "people 0 placed, 3 for you"
    assert "people: 0 placed by the rules" in capsys.readouterr().out

    def broken(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("no")

    monkeypatch.setattr(people_ahead, "close", broken)
    assert sync._people_ahead(lb) == "people not read"
    assert "people: not read ahead: RuntimeError: no" in capsys.readouterr().out
