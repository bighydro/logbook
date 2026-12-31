"""`logbook export honcho FOLDER`: what a self-hosted Honcho may read about the owner's people (#511).

Honcho (Plastic Labs' people-memory server) reads conversations and draws conclusions about the people
in them, with a model it sends what it reads to. So this is a crossing like `export crossing`
(RFC 0005, ADR 0016) with four gates no flag lifts:

1. the `honcho` entry of policy/crossing.json (`policy.honcho_entry`): `max_tier` 1 or 2, never 3, no
   `write` tools, no `include_unsigned`, not past its `until`;
2. signed days only (RFC 0034);
3. the tiers the entry allows, tier 3 never;
4. a line crosses only when every person it names, the owner aside, is one the owner confirmed
   (`crossing.confirmed_only`), and only the kinds a conversation is in (`KINDS`).

Days go by when they were signed, not by their date: each run takes the days whose standing signature
was written after the last run read them (by `seq`, so no clock decides), so a day of 2014 signed
in today's review goes on the next run. `--again` takes every signed day. The record writes a
`crossing-package/v1` folder and one `crossing/v1` line, and stops: it opens no connection and runs no
model. A carrier outside the Logbook puts the folder into Honcho. Nothing comes back from Honcho into
the record."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC
from pathlib import Path
from typing import Any

from ..core import crossing, day_start, policy, signing
from ..core.store import Logbook, now_utc, uuid7

DESTINATION = policy.HONCHO_DESTINATION
# What a conversation is in: what people said and wrote, the owner's own words, and who called or met
# whom. Never a model's draft (a guess fed to another model as a fact), never location or a photo.
KINDS = frozenset({"message", "mail", "transcript", "note", "voice-memo", "call", "event"})
WATERMARK_KEY = "signed_through_seq"  # in exports/crossing.json under "honcho": the seq the last run saw


class HonchoError(ValueError):
    """A request the record or the policy refuses; the message says why."""


class NothingNew(Exception):
    """No day was signed since the last run: nothing to write, not an error."""


@dataclass(frozen=True)
class Request:
    entry: policy.Ceiling
    after_seq: (
        int | None
    )  # signatures with a seq above this are new; None: every signed day (`--again`, first run)
    open_sealed: bool = False

    @property
    def tiers(self) -> tuple[int, ...]:
        return tuple(range(1, self.entry.max_tier + 1))


def request(lb: Logbook, again: bool = False, open_sealed: bool = False) -> Request:
    """The `honcho` entry held against today, and where the last run stopped. Refused, in one sentence
    naming the file, before anything of the record is read."""
    try:
        policy.refuse_bad_owner(lb.root, "nothing is exported")
        entry = policy.honcho_entry(lb.root)
    except policy.PolicyError as e:
        raise HonchoError(str(e)) from e
    return Request(entry, None if again else last_seq(lb), open_sealed)


def last_seq(lb: Logbook) -> int | None:
    mark = _marks(lb).get(DESTINATION)
    found = mark.get(WATERMARK_KEY) if isinstance(mark, dict) else None
    return found if isinstance(found, int) and not isinstance(found, bool) else None


def _marks(lb: Logbook) -> dict[str, Any]:
    path = crossing.watermark_path(lb.root)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def days_to_send(lb: Logbook, req: Request) -> list[str]:
    """The local days whose standing signature is newer than the last run (all of them under
    `--again` or on the first run), in date order."""
    with lb.index() as idx:
        standing = signing.standing(idx, str(lb.meta["owner_id"]))
    return sorted(
        day for day, line in standing.items() if req.after_seq is None or int(line["seq"]) > req.after_seq
    )


@dataclass(frozen=True)
class Built:
    days: list[str]
    req: crossing.Request
    sel: crossing.Selection
    seq: int  # the record's seq when the selection was read: the next run's watermark


def build(lb: Logbook, req: Request) -> Built:
    """Select what crosses: the lines of the days to send, held to the four gates."""
    seq = int(lb.meta["seq"])  # before the signatures are read: one written since is the next run's
    days = days_to_send(lb, req)
    if not days:
        raise NothingNew("no day signed since the last export to honcho; nothing written")
    spans = day_start.of(lb.meta)
    since = spans.span(days[0])[0]
    until = spans.span(days[-1])[1]
    try:
        recipient = policy.recipient(lb.root, DESTINATION)
    except policy.PolicyError as e:
        raise HonchoError(str(e)) from e
    creq = crossing.Request(
        DESTINATION,
        _stamp(since),
        _stamp(until),
        req.tiers,
        KINDS,
        req.entry.max_tier,
        recipient,
        req.open_sealed,
        signed_only=True,
        days=frozenset(days),
        confirmed_only=True,
    )
    try:
        sel = crossing.select(lb, creq)
    except crossing.CrossingError as e:
        raise HonchoError(str(e)) from e
    return Built(days, creq, sel, seq)


def _stamp(at: Any) -> str:
    return str(at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))


@dataclass(frozen=True)
class Result:
    out: Path
    manifest: dict[str, Any]
    package_sha256: str
    line: dict[str, Any]


def export(lb: Logbook, built: Built, out: Path, force: bool = False) -> Result:
    """Write the package, append the crossing line, move the watermark: in that order, so a crash
    leaves at worst a package no line names and the next run sends the same days again."""
    generated_at = now_utc()
    head = str(lb.meta["head"])
    bundle_id = uuid7()
    manifest = crossing.build_manifest(lb, built.req, built.sel, generated_at, bundle_id, head)
    manifest["honcho"] = _extra(built)
    package_sha256 = crossing.write_bundle(lb, built.sel, manifest, out, built.req, force=force)
    line = crossing.record(
        lb, built.req, built.sel, generated_at, bundle_id, head, package_sha256, _extra(built)
    )
    _write_mark(lb, built.seq, generated_at, bundle_id)
    return Result(out, manifest, package_sha256, line)


def _extra(built: Built) -> dict[str, Any]:
    """What the crossing line and the manifest add: how many days, the first and the last, and the
    kinds Honcho reads. The days are dates, never what a line said."""
    return {
        "days": len(built.days),
        "first_day": built.days[0],
        "last_day": built.days[-1],
        "kinds": sorted(KINDS),
    }


def _write_mark(lb: Logbook, seq: int, exported_at: str, bundle_id: str) -> None:
    """`exports/crossing.json` under "honcho": the seq this run read the signatures up to, for
    the next run. Bookkeeping, not the record; the crossing line in the chain is the record."""
    path = crossing.watermark_path(lb.root)
    path.parent.mkdir(parents=True, exist_ok=True)
    marks = _marks(lb)
    marks[DESTINATION] = {WATERMARK_KEY: seq, "exported_at": exported_at, "bundle_id": bundle_id}
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(marks, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def rows(built: Built) -> list[str]:
    """What a run prints: counts only, never a word of a line."""
    counts = built.sel.counts()
    plural = "s" if len(built.days) != 1 else ""
    days = f"{len(built.days)} signed day{plural}, {built.days[0]} to {built.days[-1]}"
    return [
        f"  {days}",
        f"  {counts['crossed']} line(s) cross; by tier {counts['by_tier']}; by kind {counts['by_kind']}",
        f"  held back: {counts.get('held_back_unresolved', 0)} naming someone not confirmed,"
        f" {counts['held_back'] - counts.get('held_back_unresolved', 0)} for tier, kind or mail",
        f"  {counts['resolutions']} resolution line(s) so the carrier can name the people",
    ]
