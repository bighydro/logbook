"""`logbook sync --scheduled --quick`: the messages, the mail and the calendar alone, every ten minutes,
its outcome in `state/quick-run.json`; and what lets it run beside the longer runs: a scheduled run reads
a source with the writer lock free and takes it for each batch alone, one run at a time reads a source.
Fake live sources, nothing real; synthetic notes only; no scheduler is touched, no connection opened."""

from __future__ import annotations

import json
import os
import plistlib
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from test_sync_all import Fake, _fakes

from logbook import cli
from logbook.contrib import adapters, doctor, last_run, quick_run, schedule, service
from logbook.core import stopping, store
from logbook.core.store import Logbook

NOW = datetime(2026, 10, 8, 17, 5, 1, tzinfo=UTC)
KEY = "LOGBOOK_ALPHA_KEY"


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    monkeypatch.setenv(KEY, "k")
    monkeypatch.delenv("LOGBOOK_BETA_KEY", raising=False)
    monkeypatch.setattr(service, "SYSTEM_ROOT", tmp_path / "system-root")
    return lb


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    stamps = [NOW]
    monkeypatch.setattr(last_run, "now", lambda: stamps[0])
    return stamps


class During(Fake):
    """A source that runs `act` once its first draft is taken: what another command does meanwhile."""

    act: Callable[[], None] = staticmethod(lambda: None)

    def pull(
        self, config: Any, since: str | None = None, progress: Any = None, counts: Any = None
    ) -> Iterator[dict[str, Any]]:
        for i, draft in enumerate(super().pull(config, since, progress, counts)):
            if i == 1:
                self.act()
            yield draft


def _live(monkeypatch: pytest.MonkeyPatch, *fakes: Fake) -> None:
    _fakes(monkeypatch, *fakes)
    monkeypatch.setattr(adapters, "live", lambda name: next((f for f in fakes if name == f.NAME), None))


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    status = 0
    try:
        cli.main(["sync", "--scheduled", *args])
    except SystemExit as e:
        status = int(e.code or 0)
    out = capsys.readouterr()
    return status, out.out, out.err


def _state(lb: Logbook) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((lb.root / "state" / "quick-run.json").read_text(encoding="utf-8"))
    return data


def _note(lb: Logbook) -> None:
    lb.append("2026-03-01T09:00:00Z", "manual", "note", 2, {"schema": "note/v1", "text": "a synthetic note"})


def _held(path: Path) -> None:
    """The lock file another live process would leave (this one's parent stands in for it)."""
    path.parent.mkdir(exist_ok=True)
    holder = {"pid": os.getppid(), "command": "logbook sync --scheduled", "since": "2026-10-08T17:00:00Z"}
    path.write_text(json.dumps(holder), encoding="utf-8")


def test_the_quick_run_reads_the_messages_the_mail_and_the_calendar_and_nothing_else(
    lb: Logbook, clock: list[datetime], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    gmail, gcal = Fake("gmail", (KEY,), drafts=2), Fake("gcal", (KEY,))
    beeper, immich = Fake("beeper", ("LOGBOOK_BETA_KEY",), drafts=1), Fake("immich", (KEY,), drafts=1)
    _live(monkeypatch, gmail, gcal, beeper, immich)
    monkeypatch.setattr(doctor, "run", lambda *a, **k: pytest.fail("the quick run has no doctor"))
    status, out, _err = _run(capsys, "--quick")
    assert status == 0
    assert (gmail.pulls, gcal.pulls, beeper.pulls, immich.pulls) == (1, 1, 0, 0)
    assert [line["source"] for line in lb.lines()] == ["gmail", "gmail"]
    assert out.splitlines()[-1] == "quick run 2026-10-08 19:05: gmail 2, gcal 0 lines"
    assert "gcal: 0 new lines" not in out, "a source with nothing new keeps the log quiet"
    assert _state(lb)["sources"]["gmail"] == {"result": "ok", "lines": 2, "ok": "2026-10-08T17:05:01Z"}
    assert not (lb.root / "state" / "last-run.json").exists(), "the four runs' own file"
    assert not list((lb.root / "state").glob("*.lock"))
    status, out, _err = _run(capsys, "--quick")
    assert out == "quick run 2026-10-08 19:05: gmail 0, gcal 0 lines\n", "a second run adds nothing"


def test_a_source_that_fails_is_said_and_the_next_still_runs(
    lb: Logbook, clock: list[datetime], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    gmail = Fake("gmail", (KEY,), fail=OSError("the service is down"))
    _live(monkeypatch, gmail, Fake("gcal", (KEY,), drafts=1))
    status, out, err = _run(capsys, "--quick")
    assert status == 1 and "sync: gmail: the service is down" in err
    assert out.endswith("quick run 2026-10-08 19:05: gcal 1 lines; gmail failed (status 1)\n")
    assert _state(lb)["sources"]["gmail"]["ok"] is None


@pytest.mark.parametrize("args", [("--quick",), ()])
def test_another_command_writes_while_a_scheduled_run_reads_a_source(
    lb: Logbook,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    args: tuple[str, ...],
) -> None:
    gmail = During("gmail", (KEY,), drafts=3)
    locked: list[bool] = []

    def act() -> None:
        locked.append((lb.root / "state" / "writer.lock").exists())
        _note(Logbook(lb.root))

    gmail.act = act  # type: ignore[method-assign]
    _live(monkeypatch, gmail)
    _run(capsys, *args)
    assert locked == [False], "the record is not held while a server is waited for"
    assert [line["source"] for line in lb.lines()] == ["manual", "gmail", "gmail", "gmail"]

    outcome = lb.root / "state" / ("quick-run.json" if args else "last-run.json")
    data = json.loads(outcome.read_text(encoding="utf-8"))
    assert data["sources"]["gmail"]["lines"] == 3, "the source's own lines, not the note beside them"


def test_a_source_another_run_is_reading_is_left_to_that_run(
    lb: Logbook, clock: list[datetime], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    gmail = Fake("gmail", (KEY,), drafts=1)
    _live(monkeypatch, gmail, Fake("gcal", (KEY,), drafts=1))
    _held(lb.root / "state" / "sync-gmail.lock")
    status, out, _err = _run(capsys, "--quick")
    assert status == 0 and gmail.pulls == 0
    assert out.endswith("gcal 1 lines; gmail skipped (another run is reading it)\n")


def test_append_shared_writes_batch_by_batch_and_keeps_what_was_pulled_before_an_error(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store, "SHARED_EVERY", 2)

    def drafts(fail: bool) -> Iterator[dict[str, Any]]:
        yield from Fake("gmail", (KEY,), drafts=5).pull(None)
        if fail:
            raise OSError("the line dropped")

    wrote: list[int] = []
    committed: list[int] = []
    with pytest.raises(OSError, match="the line dropped"):
        lb.append_shared(drafts(True), committed=committed.append, wrote=wrote.append)
    assert (wrote, committed) == ([2, 2, 1], [2, 4, 5])
    again: list[dict[str, Any]] = []
    assert lb.append_shared(drafts(False), skipped=again.append) == 0
    assert len(again) == 5 and len(list(lb.lines())) == 5


def test_a_stop_asked_for_keeps_the_drafts_already_pulled(lb: Logbook) -> None:
    def drafts() -> Iterator[dict[str, Any]]:
        for i, draft in enumerate(Fake("gmail", (KEY,), drafts=4).pull(None)):
            if i == 2:
                stopping.request()
            yield draft

    try:
        with pytest.raises(stopping.Stopped):
            lb.append_shared(drafts())
    finally:
        stopping.reset()
    assert len(list(lb.lines())) == 3


@pytest.mark.parametrize("args", [["--quick"], ["--all", "--quick"], ["--scheduled", "--quick", "--close"]])
def test_quick_goes_with_scheduled_alone(
    lb: Logbook, capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    with pytest.raises(SystemExit) as e:
        cli.main(["sync", *args])
    assert e.value.code == 2 and "--quick" in capsys.readouterr().err


# -- the job ---------------------------------------------------------------------------------------------


def test_the_ten_minute_job_is_there_only_when_asked_for(tmp_path: Path) -> None:
    me = tmp_path / "home"
    assert len(schedule.plan("darwin", me, "python3").files) == 2
    plan = schedule.plan("darwin", me, "python3", quick=True)
    data = plistlib.loads(plan.files[plan.directory / "org.logbook.sync.quick.plist"].encode("utf-8"))
    assert data["StartCalendarInterval"] == [{"Minute": m} for m in (5, 15, 25, 35, 45, 55)]
    assert data["ProgramArguments"][-1].endswith("-m logbook.cli sync --scheduled --quick")
    linux = schedule.plan("linux", me, "python3", quick=True)
    timer = linux.files[linux.directory / "logbook-sync-quick.timer"]
    assert "OnCalendar=*-*-* *:05,15,25,35,45,55:00\n" in timer


def test_adding_the_job_to_an_installed_system_schedule_unloads_only_what_is_there(
    lb: Logbook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(schedule, "system", lambda: "darwin")
    monkeypatch.setattr(service, "user_name", lambda: "ines")
    monkeypatch.setattr(service, "running_as_root", lambda: False)
    daemons = service.SYSTEM_ROOT / "Library" / "LaunchDaemons"
    daemons.mkdir(parents=True)
    names = ["org.logbook.sync.plist", "org.logbook.sync.close.plist"]
    for name in names:
        (daemons / name).write_text("<plist/>", encoding="utf-8")
    cli.main(["sync", "--install-schedule", "--system", "--quick"])
    out = capsys.readouterr().out
    there = [str(daemons / name) for name in names]
    quick = daemons / "org.logbook.sync.quick.plist"
    bootout = schedule.Command(("sudo", "launchctl", "bootout", "system", *there)).text
    bootstrap = schedule.Command(("sudo", "launchctl", "bootstrap", "system", *there, str(quick))).text
    assert f"  {bootout}\n" in out and f"  {bootstrap}\n" in out
    quick.write_text("<plist/>", encoding="utf-8")
    cli.main(["sync", "--install-schedule", "--system"])
    assert "org.logbook.sync.quick.plist" in capsys.readouterr().out, "installing again keeps it"
    cli.main(["sync", "--uninstall-schedule", "--system"])
    assert str(quick) in capsys.readouterr().out, "and uninstalling takes it too"


def test_doctor_warns_when_the_quick_run_or_one_of_its_sources_is_an_hour_behind(
    lb: Logbook, clock: list[datetime], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(schedule, "system", lambda: "darwin")
    assert doctor.quick_run_check(lb, {}) is None, "no job here, nothing said"
    agents = Path.home() / "Library" / "LaunchAgents"
    agents.mkdir(parents=True, exist_ok=True)
    (agents / "org.logbook.sync.quick.plist").write_text("<plist/>", encoding="utf-8")

    def check() -> tuple[str, str]:
        found = doctor.quick_run_check(lb, {})
        assert found is not None
        return found.status, found.detail

    assert check()[0] == "warn", "installed, never run"
    ok = [last_run.Source("gmail", "ok", 2), last_run.Source("beeper", "skipped (no key)", 0)]
    failed = [last_run.Source("gmail", "failed (status 1)", 0)]
    quick_run.write(lb.root, NOW, NOW, ok)
    assert check() == ("pass", "0 min ago: gmail 2 lines")
    quick_run.write(lb.root, NOW + timedelta(minutes=10), NOW + timedelta(minutes=10), failed)
    clock[0] = NOW + timedelta(minutes=10)
    assert check()[0] == "pass", "one failure the next run may make good"
    clock[0] = NOW + timedelta(minutes=70)
    quick_run.write(lb.root, clock[0], clock[0], failed)
    assert check()[0] == "warn" and "gmail last read 1 h ago" in check()[1]
    quick_run.write(lb.root, clock[0], clock[0], ok)
    clock[0] += timedelta(hours=3)
    assert check()[0] == "warn" and "no run for 3 h" in check()[1]
