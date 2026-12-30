"""The people, built ahead at the 06:00 close: the review queue, the merge proposals and the priority
ranking read once, so `people review`, `people merge` and `people --priority` answer from them in seconds;
and one line for the owner's Today page, `people: n placed by the rules, m for you` (ADR 0027).

**What the close does** (`close`), after the sync and the dream's catch-up:

1. When `policy/review.json` exists, the queue is decided by it and written as `people review --auto`
   writes it: the yeses accepted, the no's rejected, the rest left. The file is there because the owner
   ran `--auto` once, or wrote it: that is the owner's yes to the close placing by it. Without it nothing
   is written, and the line says how many the rules would place.
2. Each listing is read as its command prints it, text and JSON, through the command itself (`LISTINGS`),
   and kept with the stamp it was read under: the record's head, the day (the ranking ends today), the
   dial prefix, the code, `logbook.json` and every policy file (`kept.stamp`). A listing is served
   while that stamp holds, byte for byte what the command would print; a line appended since, a policy
   changed, a new day, and the command reads the record again, as before.
3. One line for the Today page, in `state/people-today.json` with the counts: no name, no identifier.

**Where.** The listings name people, so they are kept where every kept reading is, in the cache folder
beside the index, 0600, and on a sealed record in memory only (`kept.path`, ADR 0025): never in the
record's folder. The Today line names nobody and lives under `state/`, the record's bookkeeping, where
the scheduled run's `last-run.json` is.

Never the close's failure: whatever goes wrong is one line, and the commands read the record as before."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from ..core import day_start, kept
from ..core.store import Logbook
from . import review_rules

KEPT_FILE, VERSION = "people-ahead.json", "1"
TODAY_FILE = PurePosixPath("state/people-today.json")  # record-relative: the Today page's line
DIAL_PREFIX_ENV = "LOGBOOK_DIAL_PREFIX"
# the listings kept: name → the command's arguments, as the owner types them
LISTINGS: dict[str, tuple[str, ...]] = {
    "review": ("people", "review"),
    "review-json": ("people", "review", "--json"),
    "merge": ("people", "merge"),
    "merge-json": ("people", "merge", "--json"),
    "priority": ("people", "--priority"),
    "priority-json": ("people", "--priority", "--json"),
}
_building = False  # while `build` reads the listings through the commands, they read the record
_read_once: dict[str, Any] | None = None  # what those commands read, while `build` renders them (`once`)


@dataclass(frozen=True)
class Closed:
    """What the close did: how many proposals the rules placed (accepted) and rejected, how many they
    would place without the file, how many wait for the owner, the listings kept, and the Today line."""

    placed: int
    rejected: int
    would: int
    for_you: int
    kept: int
    line: str

    def to_json(self, at: str, day: str) -> dict[str, Any]:
        return {
            "at": at,
            "day": day,
            "line": self.line,
            "placed": self.placed,
            "rejected": self.rejected,
            "would_place": self.would,
            "for_you": self.for_you,
        }


def today_of(lb: Logbook, now: datetime | None = None) -> str:
    return day_start.of(lb.meta).today(now or datetime.now(UTC)).isoformat()


def stamp(lb: Logbook, day: str) -> str:
    """What a kept listing was read under besides the head: the day, the dial prefix, the code of the
    people readers, `logbook.json` and every policy file."""
    here = Path(__file__).resolve().parent
    code = kept.code_digest(
        *(str(here / f"{m}.py") for m in ("people_ahead", "people_review", "people_merge", "review_rules"))
    )
    prefix = os.environ.get(DIAL_PREFIX_ENV, "").strip()
    return kept.stamp(lb, VERSION, code, prefix, day)


def served(lb: Logbook, name: str, now: datetime | None = None) -> str | None:
    """The kept listing `name` (`LISTINGS`), when it was read at this head under this stamp; else None,
    and the command reads the record. Never while `build` reads them."""
    if _building:
        return None
    held = kept.load(kept.path(lb, KEPT_FILE))
    if held is None or held.get("version") != VERSION or held.get("head") != str(lb.meta.get("head")):
        return None
    if held.get("stamp") != stamp(lb, today_of(lb, now)):
        return None
    text = (held.get("listings") or {}).get(name)
    return text if isinstance(text, str) else None


def once[T](name: str, read: Callable[[], T]) -> T:
    """What `read` gives, read once while `build` renders the listings: a command's text and its JSON
    are two prints of one reading. Outside a build, read each time."""
    if _read_once is None:
        return read()
    if name not in _read_once:
        _read_once[name] = read()
    found: T = _read_once[name]
    return found


Render = Callable[[Sequence[str]], "str | None"]  # a command's arguments → what it prints, None on a refusal


def build(lb: Logbook, render: Render, now: datetime | None = None) -> int:
    """Every listing of `LISTINGS` read through its command (`render`, which the command layer gives:
    `logbook.commands.people.render_listing`) at the record's head, and kept with the stamp; a command
    that refuses is not kept. What a command reads is read once for its text and its JSON (`once`). How
    many were kept."""
    global _building, _read_once
    root = Logbook(lb.root)  # the record as it stands, after anything the close wrote
    day = today_of(root, now)
    listings: dict[str, str] = {}
    _building, _read_once = True, {}
    try:
        for name, argv in LISTINGS.items():
            text = render(argv)
            if text is not None:
                listings[name] = text
    finally:
        _building, _read_once = False, None
    kept.save(
        kept.path(root, KEPT_FILE),
        {
            "version": VERSION,
            "head": str(root.meta.get("head")),
            "stamp": stamp(root, day),
            "built_at": (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "listings": listings,
        },
    )
    return len(listings)


def place(lb: Logbook) -> tuple[int, int, int, int]:
    """The queue decided by the rules: (placed, rejected, would place, for you). Written only when
    `policy/review.json` exists; without it, the counts of a dry run."""
    from . import people_review

    report = people_review.read(lb)
    decided = people_review.by_rules(lb, report)
    yes = len(decided.of(review_rules.YES_DECISION))
    no = len(decided.of(review_rules.NO_DECISION))
    left = len(decided.of(review_rules.OWNER_DECISION))
    if not review_rules.path_of(lb.root).exists():
        return 0, 0, yes, left
    people_review.auto(lb, report, decided)
    after = people_review.by_rules(lb, people_review.read(Logbook(lb.root)))  # what is left for the owner
    return yes, no, 0, len(after.of(review_rules.OWNER_DECISION))


def line_of(placed: int, would: int, for_you: int, written: bool) -> str:
    if written:
        return review_rules.placed_line(placed, for_you)
    return (
        f"people: 0 placed by the rules ({would} would be, once {review_rules.REVIEW_FILE.as_posix()} exists:"
        f" `people review --auto --dry-run`), {for_you} for you"
    )


def close(
    lb: Logbook, render: Render, now: datetime | None = None, say: Callable[[str], None] = print
) -> Closed:
    """The close's people step: placed by the rules when the owner's file is there, the listings kept
    (read through `render`), the Today line written to `state/people-today.json` and said."""
    written = review_rules.path_of(lb.root).exists()
    placed, rejected, would, for_you = place(lb)
    count = build(lb, render, now)
    from . import facts

    try:  # the day's questions about people, ready when the page is opened (`facts.round_today`)
        facts.round_today(Logbook(lb.root), now)
    except (ValueError, OSError) as e:  # never the close's failure: whoever asks first reads them
        say(f"people questions: not read ahead ({type(e).__name__})")
    line = line_of(placed, would, for_you, written)
    closed = Closed(placed, rejected, would, for_you, count, line)
    at = (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ")
    write_today(lb.root, closed.to_json(at, today_of(lb, now)))
    say(line)
    return closed


def write_today(root: Path, data: dict[str, Any]) -> Path:
    path = Path(root).joinpath(*TODAY_FILE.parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    os.replace(tmp, path)
    return path


def read_today(root: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(Path(root).joinpath(*TODAY_FILE.parts).read_bytes())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def answer(lb: Logbook, name: str, a: argparse.Namespace, flags: Sequence[str] = ()) -> bool:
    """Print the kept listing `name` (its `-json` twin under `--json`) when it is served and none of
    `flags` is given; True when it did, and the command is done."""
    if any(getattr(a, flag, None) not in (None, False, []) for flag in flags):
        return False
    text = served(lb, f"{name}-json" if getattr(a, "json", False) else name)
    if text is None:
        return False
    import sys

    sys.stdout.write(text)
    return True
