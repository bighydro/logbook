"""The 06:00 close timed stage by stage: `state/close.json`, and one line at each stage's start and end.

The close (`sync --scheduled --close`) runs in stages: the sync of every source, the dream's catch-up,
the Library's build, the restore test (first Sunday), the look at the server, the doctor and the
message. Each stage says when it began and the record's seq then, and when it ended, how long it
took and how many lines it appended, in the run's own output (the schedule's log):

    close: library began 06:41:07, record at seq 2,301,447
    close: library ended 06:44:52, 3 min 45 s, +0 lines

`state/close.json` holds the same, written at every start and end, so another command can tell a close
is running, since when, and in which stage (`doctor`'s `close` check warns past `LONG`):

```json
{
  "pid": 4242, "command": "logbook sync --scheduled --close",
  "began": "2026-12-18T05:00:03Z", "ended": null,
  "stage": "library", "stage_began": "2026-12-18T05:41:07Z",
  "stages": [{"name": "sync", "began": "…", "ended": "…", "seconds": 2464.1,
              "seq_before": 2301001, "seq_after": 2301447}],
  "stopped": null
}
```

A close stopped by SIGTERM (`core.stopping`) records `stopped`: the stage and what it said about where
it was ("the index, at seq 2,140,000 of 2,301,447"). The next close says it goes on from there, and
does: the index from the last batch it committed, the Library from the pages its build kept, every
source from its watermark. Bookkeeping beside the sync watermarks, never in the chain, never in a
backup (`state/` is not copied)."""

from __future__ import annotations

import contextlib
import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any
from zoneinfo import ZoneInfo

from ..core import store

CLOSE_FILE = PurePosixPath("state/close.json")  # record-relative
LONG = timedelta(minutes=60)  # a close that runs longer than this is named by `doctor`
STAMP = "%Y-%m-%dT%H:%M:%SZ"


def now() -> datetime:
    """UTC, aware. Tests replace it."""
    return datetime.now(UTC)


def path_of(root: Path) -> Path:
    return Path(root).joinpath(*CLOSE_FILE.parts)


def _stamp(at: datetime) -> str:
    return at.astimezone(UTC).strftime(STAMP)


def parse_stamp(text: str) -> datetime:
    return datetime.strptime(text, STAMP).replace(tzinfo=UTC)


def duration(seconds: float) -> str:
    """`42 s`, `3 min 45 s`, `9 h 17 min`."""
    whole = round(seconds)
    if whole < 60:
        return f"{seconds:.1f} s" if seconds < 10 else f"{whole} s"
    minutes, secs = divmod(whole, 60)
    if minutes < 60:
        return f"{minutes} min {secs} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min"


def read(root: Path) -> dict[str, Any] | None:
    """The file, or None when there is none or it is not an object (bookkeeping: never an error)."""
    try:
        data = json.loads(path_of(root).read_bytes())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write(root: Path, data: dict[str, Any]) -> None:
    path = path_of(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))
    tmp.replace(path)


@dataclass(frozen=True)
class Running:
    """A close another look found: whether its process is alive, since when, and its stage."""

    began: datetime
    stage: str | None
    stage_began: datetime | None
    alive: bool
    ended: datetime | None


def running(root: Path) -> Running | None:
    """The last close as `state/close.json` has it, or None when there is none or it is not the shape."""
    data = read(root)
    if data is None:
        return None
    try:
        began = parse_stamp(str(data["began"]))
        ended = parse_stamp(str(data["ended"])) if data.get("ended") else None
        stage_began = parse_stamp(str(data["stage_began"])) if data.get("stage_began") else None
    except (KeyError, ValueError):
        return None
    pid = data.get("pid")
    alive = ended is None and isinstance(pid, int) and store._alive(pid)
    stage = data.get("stage")
    return Running(began, str(stage) if stage else None, stage_began, alive, ended)


class Close:
    """One close's log: `stage(name)` times a stage, prints its two lines and keeps `state/close.json`."""

    def __init__(
        self, root: Path, zone: ZoneInfo, seq: Callable[[], int], say: Callable[[str], None] = print
    ):
        self.root, self.zone, self.seq, self.say = Path(root), zone, seq, say
        self.began = now()
        before = read(self.root)
        self.previous_stop = before.get("stopped") if before is not None else None
        self.data: dict[str, Any] = {
            "pid": os.getpid(),
            "command": store.COMMAND,
            "began": _stamp(self.began),
            "ended": None,
            "stage": None,
            "stage_began": None,
            "stages": [],
            "stopped": None,
        }
        _write(self.root, self.data)
        if isinstance(self.previous_stop, dict) and self.previous_stop.get("stage"):
            where = self.previous_stop.get("where") or ""
            at = str(self.previous_stop.get("at") or "?")
            self.say(
                f"close: the last close was stopped at {at} in {self.previous_stop['stage']}"
                + (f" ({where})" if where else "")
                + "; going on from there"
            )

    def _local(self, at: datetime) -> str:
        return at.astimezone(self.zone).strftime("%H:%M:%S")

    @contextlib.contextmanager
    def stage(self, name: str) -> Iterator[None]:
        began, before = now(), self.seq()
        self.data.update(stage=name, stage_began=_stamp(began))
        _write(self.root, self.data)
        self.say(f"close: {name} began {self._local(began)}, record at seq {before:,}")
        try:
            yield
        finally:
            ended, after = now(), self.seq()
            seconds = (ended - began).total_seconds()
            self.data["stages"].append(
                {
                    "name": name,
                    "began": _stamp(began),
                    "ended": _stamp(ended),
                    "seconds": round(seconds, 1),
                    "seq_before": before,
                    "seq_after": after,
                }
            )
            _write(self.root, self.data)
            self.say(
                f"close: {name} ended {self._local(ended)}, {duration(seconds)}, +{after - before:,} lines"
            )

    def stopped(self, where: str) -> None:
        """A stop asked for (SIGTERM) was reached in the current stage: recorded for the next close."""
        at = now()
        stage = self.data.get("stage") or "?"
        self.data.update(stopped={"stage": stage, "where": where, "at": _stamp(at)}, ended=_stamp(at))
        _write(self.root, self.data)
        self.say(
            f"close: stopped (SIGTERM) at {self._local(at)} in {stage}"
            + (f": {where}" if where else "")
            + "; what was done is kept, and the next close goes on from there"
        )

    def end(self) -> None:
        at = now()
        self.data.update(ended=_stamp(at), stage=None, stage_began=None)
        _write(self.root, self.data)
        slowest = max(self.data["stages"], key=lambda s: s["seconds"], default=None)
        total = (at - self.began).total_seconds()
        tail = f"; the longest stage was {slowest['name']}, {duration(slowest['seconds'])}" if slowest else ""
        self.say(f"close: ended {self._local(at)}, {duration(total)} in all{tail}")


def long_close(root: Path, at: datetime | None = None) -> str | None:
    """What `doctor` says of the close, when it ran or has been running longer than `LONG`: the stage,
    and how long. None when no close ran, or it was quicker."""
    data = read(root)
    found = running(root)
    if data is None or found is None:
        return None
    at = at or now()
    if found.alive:
        took = at - found.began
        if took <= LONG:
            return None
        stage = found.stage or "?"
        since = (
            "" if found.stage_began is None else f" for {duration((at - found.stage_began).total_seconds())}"
        )
        return f"the close has been running for {duration(took.total_seconds())}, now in {stage}{since}"
    if found.ended is None:
        return None  # its process is gone without an end: a crash, said by `last-run`
    took = found.ended - found.began
    if took <= LONG:
        return None
    stages = [s for s in data.get("stages", []) if isinstance(s, dict) and "seconds" in s]
    slowest = max(stages, key=lambda s: float(s["seconds"]), default=None)
    named = (
        "" if slowest is None else f"; most of it in {slowest['name']}, {duration(float(slowest['seconds']))}"
    )
    how = "was stopped after" if data.get("stopped") else "took"
    return f"the last close ({found.began:%Y-%m-%d}) {how} {duration(took.total_seconds())}{named}"
