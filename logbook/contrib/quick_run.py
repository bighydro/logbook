"""The ten-minute run (`logbook sync --scheduled --quick`, docs/schedule.md): which sources it reads, and
`state/quick-run.json`, its outcome, beside the sync watermarks, never in the chain, never in a backup.

```json
{
  "at": "2026-10-08T17:05:01Z", "ended": "2026-10-08T17:05:09Z",
  "sources": {"gmail": {"result": "ok", "lines": 2, "ok": "2026-10-08T17:05:01Z"},
              "gcal": {"result": "failed (status 1)", "lines": 0, "ok": "2026-10-08T16:55:02Z"}}
}
```

`ok` is when the last run that read the source to its end began, kept from the file before when this
run did not; null when none has. `doctor` warns when no run ended within `LATE`, or a source has not been
read to its end for that long: one failure that the next run makes good is not worth a warning."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from . import last_run

SOURCES = ("imessage", "beeper", "telegram", "mail", "gmail", "gcal")  # the messages, the mail, the calendar
QUICK_FILE = PurePosixPath("state/quick-run.json")  # record-relative
LATE = timedelta(hours=1)  # six runs missed or failed in a row
BUSY = "skipped (another run is reading it)"


@dataclass(frozen=True)
class Source:
    name: str
    result: str
    lines: int
    ok: datetime | None  # when the last run that read it to its end began


@dataclass(frozen=True)
class Quick:
    at: datetime
    ended: datetime
    sources: tuple[Source, ...]


def path_of(root: Path) -> Path:
    return Path(root).joinpath(*QUICK_FILE.parts)


def read(root: Path) -> Quick | None:
    """The file, or None when there is none or it is not the shape (bookkeeping: never an error)."""
    try:
        data: Any = json.loads(path_of(root).read_text(encoding="utf-8"))
        sources = tuple(
            Source(
                str(name),
                str(entry["result"]),
                int(entry["lines"]),
                last_run.parse_stamp(str(entry["ok"])) if entry.get("ok") else None,
            )
            for name, entry in data["sources"].items()
        )
        return Quick(last_run.parse_stamp(str(data["at"])), last_run.parse_stamp(str(data["ended"])), sources)
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return None


def write(root: Path, at: datetime, ended: datetime, runs: Iterable[last_run.Source]) -> Path:
    """The file, written whole, replaced in one step."""
    before = read(root)
    kept = {s.name: s.ok for s in before.sources} if before is not None else {}
    sources: dict[str, dict[str, Any]] = {}
    for run in runs:
        ok = at if run.result == "ok" else kept.get(run.name)
        stamp = last_run.stamp(ok) if ok is not None else None
        sources[run.name] = {"result": run.result, "lines": run.lines, "ok": stamp}
    data = {"at": last_run.stamp(at), "ended": last_run.stamp(ended), "sources": sources}
    path = path_of(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))
    tmp.replace(path)
    return path


def text(runs: Iterable[last_run.Source | Source]) -> str:
    """`gmail 2, gcal 0 lines; beeper failed (status 1)`: the sources read, then the ones that were not;
    a source that is not set up is left out."""
    runs = list(runs)
    done = [f"{r.name} {r.lines:,}" for r in runs if r.result == "ok"]
    other = [f"{r.name} {r.result}" for r in runs if r.result != "ok" and not _not_set_up(r.result)]
    parts = [f"{', '.join(done)} lines"] if done else []
    return "; ".join(parts + other) or f"none of {', '.join(SOURCES)} is set up"


def _not_set_up(result: str) -> bool:
    return result.startswith("skipped") and result != BUSY


def late(quick: Quick, now: datetime) -> str | None:
    """What is wrong with the ten-minute run, or None: none ended within `LATE`, or a source it reads
    has not been read to its end for that long."""
    if now - quick.ended > LATE:
        return f"no run for {last_run.age_text(now - quick.ended).removesuffix(' ago')}"
    behind = [
        f"{s.name} last read {'never' if s.ok is None else last_run.age_text(now - s.ok)}"
        for s in quick.sources
        if not _not_set_up(s.result) and s.result != "ok" and (s.ok is None or now - s.ok > LATE)
    ]
    return ", ".join(behind) or None
