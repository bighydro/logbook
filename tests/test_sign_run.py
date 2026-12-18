"""A journey signed in one act (RFC 0034 amendment 5, `logbook.contrib.sign_run`): `logbook day sign
--journey ID`, `--home-after ID` and `--home-before ID`. One signature per day, the one `day sign DAY`
writes over the same page at the same moment, with `run` added; a day signed and unchanged skipped, a
day not ready skipped unless `--include-unready`; `--dry-run` and `--expect`; the one-page flags
refused; at a terminal only. On the four synthetic years (`library_record.py`); nobody here exists."""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from library_record import BERGEN_WINTER, PROMISE, library_record
from persona import note, utc

from logbook import cli
from logbook.commands import day as day_command
from logbook.contrib import sign_run
from logbook.core import signing
from logbook.core.store import Logbook

TODAY = "2026-12-16"
AT = "2026-12-01T09:00:00Z"  # before any clock this runs on
FIRST, UNTIL = "2022-01-03", "2022-04-01"  # the Bergen winter: first day away, the return day
NEXT = "trip:2022-11-03:2023-07-31"  # the journey after it
JOURNEY_DAYS = 89


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    root = tmp_path_factory.mktemp("sign-run") / "lb"
    library_record(root)
    yield root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    monkeypatch.setattr(day_command, "at_terminal", lambda: True)  # the owner at the keyboard
    return Logbook(root)


def _signatures(lb: Logbook) -> list[dict[str, Any]]:
    return [line for line in Logbook(lb.root).lines() if line["kind"] == signing.KIND]


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[str, str]:
    cli.main(["day", "sign", *args])
    out = capsys.readouterr()
    return out.out, out.err


def _refused(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    with pytest.raises(SystemExit) as e:
        cli.main(["day", "sign", *args])
    assert e.value.code == 2
    return capsys.readouterr().err


# -- what a run is -----------------------------------------------------------------------------------------


def test_a_journey_s_days_run_from_its_first_day_to_its_return_day(lb: Logbook) -> None:
    run = sign_run.plan(lb, sign_run.JOURNEY, BERGEN_WINTER, today=TODAY, include_unready=True)
    assert (run.kind, run.trip, run.first, run.last) == ("journey", BERGEN_WINTER, FIRST, UNTIL)
    assert len(run.days) == JOURNEY_DAYS
    assert {d.state for d in run.days} == {sign_run.SIGN}, "nothing signed yet"


def test_a_home_stretch_lies_between_two_journeys(lb: Logbook) -> None:
    after = sign_run.plan(lb, sign_run.HOME_AFTER, BERGEN_WINTER, today=TODAY)
    before = sign_run.plan(lb, sign_run.HOME_BEFORE, NEXT, today=TODAY)
    assert (after.kind, after.first, after.last) == ("home", "2022-04-02", "2022-11-02")
    assert [d.day for d in after.days] == [d.day for d in before.days]
    assert after.trip == BERGEN_WINTER and before.trip == NEXT, "named by the journey it was asked by"


def test_before_the_first_journey_there_is_nothing_when_it_starts_the_record(lb: Logbook) -> None:
    run = sign_run.plan(lb, sign_run.HOME_BEFORE, BERGEN_WINTER, today=TODAY)
    assert run.days == [], "the record begins with the Bergen winter"


def test_today_and_after_are_never_in_a_run(lb: Logbook) -> None:
    run = sign_run.plan(lb, sign_run.JOURNEY, BERGEN_WINTER, today="2022-02-01")
    assert run.days[-1].day == "2022-01-31", "the day is not over"


def test_a_journey_the_record_no_longer_derives_is_refused_naming_the_nearest(lb: Logbook) -> None:
    with pytest.raises(sign_run.RunError, match="trip:2022-01-03:2022-03-31"):
        sign_run.plan(lb, sign_run.JOURNEY, "trip:2022-01-04:2022-03-31", today=TODAY)


# -- the signatures ----------------------------------------------------------------------------------------


def test_each_day_gets_the_signature_day_sign_writes_with_run_added(
    lb: Logbook, pristine: Path, tmp_path: Path
) -> None:
    done = sign_run.sign(lb, sign_run.JOURNEY, BERGEN_WINTER, at=AT, today=TODAY, include_unready=True)
    written = _signatures(lb)
    assert len(written) == JOURNEY_DAYS == len([d for d in done.days if d.line])
    alone_root = tmp_path / "alone"
    shutil.copytree(pristine, alone_root)
    alone = Logbook(alone_root)
    by_day = {line["payload"]["day"]: line for line in written}
    for day in ("2022-01-03", "2022-01-10", UNTIL):
        expected = signing.sign(alone, day, at=AT)["payload"]
        got = dict(by_day[day]["payload"])
        assert got.pop("run") == {"kind": "journey", "trip": BERGEN_WINTER, "first": FIRST, "last": UNTIL}
        assert got == expected, day
        assert by_day[day]["at"] == AT and by_day[day]["tier"] == signing.TIER
    assert not signing.validate(by_day[FIRST]["payload"])


def test_a_signature_says_it_was_written_by_a_run_and_a_later_one_alone_does_not(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    sign_run.sign(lb, sign_run.JOURNEY, BERGEN_WINTER, at=AT, today=TODAY, include_unready=True)
    _run(capsys, "2022-01-10", "--at", "2026-12-01T09:05:00Z")
    latest = _signatures(lb)[-1]["payload"]
    assert latest["day"] == "2022-01-10" and "run" not in latest
    cli.main(["day", FIRST, "--json"])
    signed = json.loads(capsys.readouterr().out)["signed"]
    assert signed["run"]["kind"] == "journey"
    cli.main(["day", "2022-01-10", "--json"])
    assert "run" not in json.loads(capsys.readouterr().out)["signed"]
    cli.main(["show", FIRST])
    assert "in a run" in capsys.readouterr().out


def test_signed_and_unchanged_is_skipped_and_a_day_that_grew_is_signed_again_keeping(lb: Logbook) -> None:
    sign_run.sign(lb, sign_run.JOURNEY, BERGEN_WINTER, at=AT, today=TODAY, include_unready=True)
    lb.append_many([note(utc("2022-02-01", "18:00"), "The ferry was late.")])
    run = sign_run.plan(Logbook(lb.root), sign_run.JOURNEY, BERGEN_WINTER, today=TODAY, include_unready=True)
    states = {d.day: d.state for d in run.days}
    assert states["2022-02-01"] == sign_run.RESIGN
    assert {s for day, s in states.items() if day != "2022-02-01"} == {sign_run.UNCHANGED}
    again = run.days[[d.day for d in run.days].index("2022-02-01")]
    assert again.confirmed == again.lines - 1, "the line added since stays unconfirmed (amendment 4)"
    done = sign_run.sign(
        Logbook(lb.root), sign_run.JOURNEY, BERGEN_WINTER, at=AT, today=TODAY, include_unready=True
    )
    assert [d.day for d in done.days if d.line] == ["2022-02-01"]
    assert _signatures(lb)[-1]["payload"]["supersedes"]


def test_a_day_not_ready_is_listed_and_skipped_unless_included(lb: Logbook) -> None:
    run = sign_run.plan(lb, sign_run.JOURNEY, BERGEN_WINTER, today=TODAY)
    skipped = [d for d in run.days if d.state == sign_run.NOT_READY]
    assert skipped, "the four years have days a usual source did not deliver"
    assert all(d.missing for d in skipped), "each says which class and source is missing"
    ready = [d.day for d in run.days if d.state == sign_run.SIGN]
    done = sign_run.sign(lb, sign_run.JOURNEY, BERGEN_WINTER, at=AT, today=TODAY)
    assert sorted(line["payload"]["day"] for line in _signatures(lb)) == ready
    assert [d.day for d in done.days if d.line] == ready
    sign_run.sign(Logbook(lb.root), sign_run.JOURNEY, BERGEN_WINTER, at=AT, today=TODAY, include_unready=True)
    assert len(_signatures(lb)) == JOURNEY_DAYS, "included: the rest signed, the signed ones skipped"


def test_the_dry_run_counts_each_day_s_open_promises_and_signing_closes_none(lb: Logbook) -> None:
    run = sign_run.plan(lb, sign_run.JOURNEY, BERGEN_WINTER, today=TODAY, include_unready=True)
    promised = {d.day: (d.promises, d.requests) for d in run.days if d.promises or d.requests}
    assert promised.get("2022-01-10") == (1, 0), PROMISE
    sign_run.sign(lb, sign_run.JOURNEY, BERGEN_WINTER, at=AT, today=TODAY, include_unready=True)
    for line in _signatures(lb):
        assert "dispositions" not in line["payload"], "a run gives no disposition"
    after = sign_run.plan(
        Logbook(lb.root), sign_run.JOURNEY, BERGEN_WINTER, today=TODAY, include_unready=True
    )
    assert {d.day: (d.promises, d.requests) for d in after.days if d.promises}.get("2022-01-10") == (1, 0)


def test_expect_signs_only_the_pages_the_dry_run_showed(lb: Logbook) -> None:
    digest = sign_run.plan(lb, sign_run.JOURNEY, BERGEN_WINTER, today=TODAY, include_unready=True).digest
    lb.append_many([note(utc("2022-02-01", "18:00"), "The ferry was late.")])
    with pytest.raises(sign_run.RunError, match="changed since"):
        sign_run.sign(
            Logbook(lb.root),
            sign_run.JOURNEY,
            BERGEN_WINTER,
            at=AT,
            today=TODAY,
            include_unready=True,
            expect=digest,
        )
    assert _signatures(lb) == [], "nothing written"
    fresh = sign_run.plan(
        Logbook(lb.root), sign_run.JOURNEY, BERGEN_WINTER, today=TODAY, include_unready=True
    ).digest
    sign_run.sign(
        Logbook(lb.root),
        sign_run.JOURNEY,
        BERGEN_WINTER,
        at=AT,
        today=TODAY,
        include_unready=True,
        expect=fresh,
    )
    assert len(_signatures(lb)) == JOURNEY_DAYS


def test_a_moment_wrong_for_any_day_writes_nothing(lb: Logbook) -> None:
    with pytest.raises(signing.SignError):
        sign_run.sign(lb, sign_run.JOURNEY, BERGEN_WINTER, at="2022-02-01T09:00:00Z", today=TODAY)
    assert _signatures(lb) == [], "before the run's later days start: checked before the first line"


# -- the command -------------------------------------------------------------------------------------------


def test_the_dry_run_prints_every_day_and_writes_nothing(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    out, _ = _run(capsys, "--journey", BERGEN_WINTER, "--dry-run", "--include-unready")
    assert out.count("\n  2022-") == JOURNEY_DAYS
    assert f"would sign {JOURNEY_DAYS}" in out and "--expect" in out
    assert "1 promise open" in out and "signing closes none" in out
    assert _signatures(lb) == []
    cli.main(["day", "sign", "--journey", BERGEN_WINTER, "--dry-run", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["run"] == {"kind": "journey", "trip": BERGEN_WINTER, "first": FIRST, "last": UNTIL}
    assert len(data["days"]) == JOURNEY_DAYS and data["digest"]
    assert {"promises_open", "requests_open", "state", "confirmed", "lines", "pencil"} <= set(data["days"][0])


def test_the_command_signs_the_run(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    out, _ = _run(capsys, "--home-after", BERGEN_WINTER, "--at", AT, "--include-unready")
    assert "signed 215" in out, "2 April to 2 November 2022"
    assert {line["payload"]["run"]["kind"] for line in _signatures(lb)} == {"home"}


@pytest.mark.parametrize(
    "flags",
    [
        ("--confirm", "all"),
        ("--confirm", "none"),
        ("--confirm", "4"),
        ("--note", "A good trip."),
        ("--kept", "4"),
        ("--missed", "4"),
        ("--dropped", "4"),
        ("--carried", "4"),
        ("--accept", "1"),
        ("--keep", "1"),
        ("--word", "calm"),
        ("--done", "1"),
        ("--mend", '1="The ferry."'),
        ("--revisit", "1=2027-01-01"),
        ("--tomorrow", "1"),
        ("--let-go", "1"),
    ],
)
def test_the_flags_of_one_page_are_refused_beside_a_run(
    lb: Logbook, capsys: pytest.CaptureFixture[str], flags: tuple[str, str]
) -> None:
    err = _refused(capsys, "--journey", BERGEN_WINTER, *flags)
    assert flags[0] in err and "one day" in err
    assert _signatures(lb) == []


def test_every_day_of_the_dry_run_says_its_open_promises_and_requests(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    """Amendment 5: the dry run shows, per day, how many promises and requests made that day are open,
    a skipped day too, and a day with none says so."""
    _run(capsys, "2022-01-10", "--at", AT)  # signed alone, so the run skips it: signed, unchanged
    out, _ = _run(capsys, "--journey", BERGEN_WINTER, "--dry-run", "--include-unready")
    rows = [row for row in out.splitlines() if row.startswith("  2022-")]
    assert len(rows) == JOURNEY_DAYS
    assert all("open" in row for row in rows), "every day says what is open, none or some"
    skipped = next(row for row in rows if row.startswith("  2022-01-10"))
    assert "signed, unchanged" in skipped and "1 promise open" in skipped
    assert sum("no promise or request open" in row for row in rows) == JOURNEY_DAYS - 1


@pytest.mark.parametrize("flag", ["--journey", "--home-after", "--home-before"])
def test_day_reflect_takes_no_run(lb: Logbook, capsys: pytest.CaptureFixture[str], flag: str) -> None:
    """Amendment 5: `day reflect` takes no run; refused before anything is written."""
    before = len(list(Logbook(lb.root).lines()))
    with pytest.raises(SystemExit) as e:
        cli.main(["day", "reflect", "2022-01-10", flag, BERGEN_WINTER, "--text", "A calm day."])
    assert e.value.code == 2
    assert flag in capsys.readouterr().err
    assert len(list(Logbook(lb.root).lines())) == before, "nothing written"


@pytest.mark.parametrize("flags", [("--include-unready",), ("--expect", "0" * 64)])
def test_day_reflect_takes_no_flag_of_a_run(
    lb: Logbook, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    before = len(list(Logbook(lb.root).lines()))
    with pytest.raises(SystemExit) as e:
        cli.main(["day", "reflect", "2022-01-10", *flags, "--text", "A calm day."])
    assert e.value.code == 2
    assert flags[0] in capsys.readouterr().err
    assert len(list(Logbook(lb.root).lines())) == before, "nothing written"


def test_no_tool_of_the_door_runs_a_run(lb: Logbook) -> None:
    """Amendment 5: no door runs a run; `sign_day` takes no run and the door has no tool for one."""
    from logbook.contrib import mcp_server

    run_words = {"run", "journey", "home_after", "home_before", "home-after", "home-before"}
    for name, tool in mcp_server.TOOLS.items():
        assert not run_words & set(tool.properties), name
    with pytest.raises(mcp_server.ToolError, match="takes no argument"):
        mcp_server.call(lb.root, "sign_day", {"day": "2022-01-10", "journey": BERGEN_WINTER})
    assert _signatures(lb) == []


def test_one_run_per_act_and_never_beside_a_day(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    assert "one run" in _refused(capsys, "--journey", BERGEN_WINTER, "--home-after", BERGEN_WINTER)
    assert "one run" in _refused(capsys, "2022-01-10", "--journey", BERGEN_WINTER)
    assert "--include-unready" in _refused(capsys, "2022-01-10", "--include-unready")


def test_a_run_is_signed_by_hand_at_a_terminal(
    lb: Logbook, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(day_command, "at_terminal", lambda: False)  # a schedule, a pipe, an agent's shell
    err = _refused(capsys, "--journey", BERGEN_WINTER)
    assert "by hand" in err and _signatures(lb) == []
    out, _ = _run(capsys, "--journey", BERGEN_WINTER, "--dry-run")
    assert "would sign" in out, "the dry run writes nothing and runs anywhere"
