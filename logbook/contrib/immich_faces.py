"""`logbook import attachments immich-faces`: who Immich says is in each photo, as it stands now.

`logbook sync immich` reads an asset once, when it is uploaded or edited. Immich finds the faces after
that, groups them again and merges people, and none of it moves the asset's `updatedAt`: the photo line
keeps no face, or the id of a person Immich no longer has. This pass asks the owner's own server again
(`immich.faces`, the sync's key and its `asset.read`) and appends one `faces/v1` line (RFC 0052) per
local day, library and tier whose photos differ from what the record says; a day that says the same gets
no line. Person ids alone are kept, never a name.

**Which photos.** The standing `photo` lines of source and library `immich` of the local days asked for,
month by month. For each, what Immich answers now: the ids it gives, none for a photo it holds without a
person. A photo the walk did not return (Immich knows no face in it) is only a difference when the record
says it has someone: that one is asked for by its id, and one the server no longer holds keeps what the
record last said, since a deleted photo does not take back who was in it.

**What is written.** The day's photos whose ids now are not those of their own line, and nothing about the
rest. When that is what the last faces line of the day says, nothing is written; a line the owner
retracted counts too, so what they took back is not said again until Immich says something new. A new
line names the one it replaces under `supersedes`. A sealed photo line this machine cannot open is counted
and passed over.

A month's lines are appended together, so a run stopped anywhere is resumed by running it again.
`--dry-run` asks the server and writes nothing."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from ..core import day_start, faces
from ..core.chain import Line, is_sealed
from ..core.store import Logbook, retractions
from .adapters import immich


@dataclass
class Tally:
    photos: int = 0  # immich photo lines standing, in the window
    sealed: int = 0  # not opened here
    with_people: int = 0  # Immich gives someone now
    differ: int = 0  # their line says otherwise
    gone: int = 0  # the server holds them no more: left as the record last said
    days: int = 0  # local days looked at
    lines: int = 0  # faces lines written (or that would be)
    stopped: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "photos": self.photos,
            "sealed": self.sealed,
            "with_people": self.with_people,
            "differ": self.differ,
            "gone": self.gone,
            "days": self.days,
            "lines": self.lines,
            "stopped": self.stopped,
        }


def run(
    lb: Logbook,
    config: immich.Config,
    since: str | None = None,
    until: str | None = None,
    dry_run: bool = False,
    say: Callable[[str], None] = lambda text: None,
) -> Tally:
    """The pass (the module docstring). A server that refuses or cannot be reached stops it: the months
    before are written, and `stopped` says why."""
    tally = Tally()
    with lb.index() as idx:
        span = idx.span(faces.PHOTO_KIND)
    if span is None:
        return tally
    first, last = max(since or span[0], span[0]), min(until or span[1], span[1])
    for start, end in _months(first, last):
        try:
            drafts = _month(lb, config, start, end, tally)
        except OSError as e:
            tally.stopped = f"immich at {config.url} did not answer: {e}"
            break
        tally.lines += len(drafts)
        if drafts and not dry_run:
            lb.append_many(drafts)
        say(f"  immich faces: {start[:7]}, {tally.photos:,} photos, {tally.lines:,} lines")
    return tally


def _months(first: str, last: str) -> Iterator[tuple[str, str]]:
    """The window cut at the months: `(first day, last day)` of each part."""
    day, end = date.fromisoformat(first), date.fromisoformat(last)
    while day <= end:
        after = (day.replace(day=1) + timedelta(days=32)).replace(day=1)
        yield day.isoformat(), min(end, after - timedelta(days=1)).isoformat()
        day = after


def _month(lb: Logbook, config: immich.Config, first: str, last: str, tally: Tally) -> list[dict[str, Any]]:
    bounds = day_start.of(lb.meta)
    with lb.index() as idx:
        retracted = retractions(idx.retractions())
        superseded = idx.superseded(faces.PHOTO_KIND)
        photos: list[Line] = []
        for line in idx.by_kind(faces.PHOTO_KIND, first, last):
            if line.get("source") != immich.NAME or str(line["id"]) in retracted:
                continue
            if str(line["id"]) in superseded:
                continue
            tally.photos += 1
            if is_sealed(line):
                tally.sealed += 1
            elif faces.library_of(line) == immich.NAME and (line.get("payload") or {}).get("asset_id"):
                photos.append(line)
        before = idx.by_kind(faces.KIND, first, last)
    if not photos:
        return []
    last_said = faces.latest(before)  # a retracted one too: what the owner took back is not said again
    standing = faces.latest(line for line in before if str(line["id"]) not in retracted)
    # a day wider on each side: Immich's clock for a photo and the line's are not always the same day
    walked = immich.faces(config, _shift(first, -2), _shift(last, 3))
    days: dict[tuple[str, int], dict[str, tuple[str, ...]]] = {}
    seen: set[str] = set()
    for line in photos:
        payload = line["payload"]
        asset, tier, day = str(payload["asset_id"]), int(line["tier"]), bounds.day_of(str(line["at"]))
        seen.add(day)
        own = faces.ids_of(payload.get("people"))
        one = standing.get((immich.NAME, day, tier))
        held = own if one is None else one.photos.get(asset, own)
        now = walked.get(asset)
        if now is None and held:
            now = immich.people_of(config, asset)
            if now is None:
                tally.gone += 1
                now = held
        now = now or ()
        tally.with_people += bool(now)
        differing = days.setdefault((day, tier), {})
        if set(now) != set(own):
            tally.differ += 1
            differing[asset] = tuple(sorted(now))
    tally.days += len(seen)
    drafts = []
    for (day, tier), differing in sorted(days.items()):
        key = (immich.NAME, day, tier)
        if differing == (dict(last_said[key].photos) if key in last_said else {}):
            continue
        replaced = standing[key].id if key in standing else None
        drafts.append(
            faces.draft(
                immich.NAME,
                day,
                _noon(day, bounds),
                None,  # the logbook's own
                tier,
                differing,
                _raw_id(day, tier, differing, last_said[key].id if key in last_said else None),
                replaced,
            )
        )
    return drafts


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _noon(day: str, bounds: day_start.DayStart) -> str:
    """The line's instant: noon of its local day, so it is on that day under any `day_start`."""
    noon = datetime.combine(date.fromisoformat(day), time(12), tzinfo=bounds.zone)
    return noon.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _raw_id(day: str, tier: int, photos: dict[str, tuple[str, ...]], after: str | None) -> str:
    """The dedupe key: the day, the tier, and a digest of what is said and of the line it is said after,
    so a state the library comes back to is a line of its own."""
    text = json.dumps([after, sorted(photos.items())], separators=(",", ":"))
    return f"faces:{day}:{tier}:{hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}"


def rows(tally: Tally, dry_run: bool) -> Sequence[str]:
    """The run's summary, and a line when it stopped and why."""
    text = (
        f"immich: {tally.photos:,} photo lines on {tally.days:,} days: {tally.with_people:,} with someone in"
        f" them now, {tally.differ:,} whose line says otherwise"
    )
    if tally.gone:
        text += f", {tally.gone:,} no longer on the server and left as they were"
    if tally.sealed:
        text += f", {tally.sealed:,} sealed, not opened here"
    text += f"; {tally.lines:,} faces lines {'would be written' if dry_run else 'written'}"
    return [text, *([f"stopped: {tally.stopped}"] if tally.stopped is not None else [])]
