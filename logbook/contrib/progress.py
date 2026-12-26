"""The progress count: `logbook show progress [--json]`.

How far the owner has come through the record, as counts the record holds and never as a score (RULES 7:
no percentage, no streak, no bar). Four things, read from the index and what is kept beside it, nothing
from the files but the lines the index hands out by kind:

- **days signed**: the days with a standing signature (RFC 0034 rule 3, `signing.signatures`) out of the
  days of the record, per calendar year. The days of the record run from its first day with a line that
  observes a day (`reading.record_span`, the bookkeeping kinds aside) to its last, and never past today:
  a calendar entry next spring is not a day to sign. A day signed twice is one day; a retracted
  signature signs nothing unless an earlier one stands.
- **journeys named**: of the journeys the record derives (`trips.trips` over the owner's whole track, as
  `show trips` reads them), those with a standing name (`journeys.name_of`, the Journeys door's rule).
- **journeys with a dream draft**: those with a draft of unit `journey` naming their id (RFC 0036) that
  the gate and today's `dream` entry of the crossing policy let a reader see (`drafts.through`): a draft
  the entry no longer allows is not counted, as the Journeys door does not show it.
- **promises and requests open**: the owner's promises and the requests made of them that `logbook
  promises` lists as open (the rules' proposals, a judged non-commitment set aside as the command sets
  it aside), and how the two numbers moved over the last 7 and 30 days: the count open at the end of
  the day 7 and 30 days before today, the record read as it stands now (a proposal made on or before
  that day, not closed by then by a `task/v1` line or a signature that kept, missed or dropped it).

Through a gate (`tiers`, the Library's page gate) every part reads only the lines at its tiers: a
promise read in a tier-2 note is not counted at tier 1, and neither is a name or a draft. The count is
never written, and it names nobody. The Library shows one part of it, the days signed out of the
record's days (`days_signed`), on Life, a journey's page and its signing page (`journey_sign`)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from ..core import day_start, drafts, kept, notes, reading, signing, trips
from ..core.flights import Airports
from ..core.store import Logbook, retractions
from . import journeys, shelf_promises
from . import promises as promise_reader

SCHEMA = "progress/v1"  # the JSON twin's shape; a reader's own, never a line
WINDOWS = (7, 30)  # the days over which the open promises' movement is said
KEPT_VERSION = 1
KEPT_FILE = "progress-journeys{gate}.json"  # the journeys' bounds, beside the index (`kept`), per gate
AROUND = 7  # days read on both sides of a stretch to know whether it is a journey (`journey_at`)


@dataclass(frozen=True)
class Year:
    year: str
    days: int  # the record's days in it, today at most
    signed: int


@dataclass(frozen=True)
class DaysSigned:
    first: str | None  # the record's first day, None for a record with no day
    last: str | None  # its last, today at most
    years: list[Year]
    on: frozenset[str]  # every day with a standing signature

    @property
    def days(self) -> int:
        return sum(y.days for y in self.years)

    @property
    def signed(self) -> int:
        return sum(y.signed for y in self.years)


@dataclass(frozen=True)
class Promises:
    promises: int  # the owner's, open
    requests: int  # asked of the owner, open
    then: dict[int, tuple[int, int]] = field(default_factory=dict)  # days ago → (promises, requests) open

    def moved(self, days: int) -> tuple[int, int]:
        promised, asked = self.then.get(days, (self.promises, self.requests))
        return self.promises - promised, self.requests - asked

    @property
    def moved_7(self) -> tuple[int, int]:
        return self.moved(7)

    @property
    def moved_30(self) -> tuple[int, int]:
        return self.moved(30)


@dataclass(frozen=True)
class Progress:
    today: str
    first: str | None  # the record's first day, None for a record with no day
    last: str | None  # its last, today at most
    years: list[Year]
    journeys: int
    named: int
    drafted: int
    promises: Promises
    warning: str | None = None  # why no journey is derived, when none can be

    @property
    def days(self) -> int:
        return sum(y.days for y in self.years)

    @property
    def signed(self) -> int:
        return sum(y.signed for y in self.years)

    def to_json(self) -> dict[str, Any]:
        p = self.promises
        return {
            "schema": SCHEMA,
            "today": self.today,
            "days": {
                "first": self.first,
                "last": self.last,
                "total": self.days,
                "signed": self.signed,
                "years": [{"year": y.year, "days": y.days, "signed": y.signed} for y in self.years],
            },
            "journeys": {"derived": self.journeys, "named": self.named, "drafted": self.drafted},
            "journeys_warning": self.warning,
            "promises": {
                "open": p.promises,
                "requests_open": p.requests,
                "moved": {
                    str(n): {
                        "since": _days_before(self.today, n),
                        "open_then": p.then.get(n, (p.promises, p.requests))[0],
                        "requests_open_then": p.then.get(n, (p.promises, p.requests))[1],
                        "open": p.moved(n)[0],
                        "requests_open": p.moved(n)[1],
                    }
                    for n in WINDOWS
                },
            },
        }


def days_signed(lb: Logbook, today: str, tiers: Sequence[int] | None = None) -> DaysSigned:
    """The days with a standing signature out of the record's days up to `today`, per year, through the
    gate `tiers` when given: from the index alone."""
    span = reading.record_span(lb, tiers)
    first, last = (None, None) if span is None or span[0] > today else (span[0], min(span[1], today))
    owner = str(lb.meta.get("owner_id") or "") or None
    with lb.index() as idx:
        retracted = retractions(idx.retractions())
        signed = signing.signatures(reading.crossing(idx.by_kind(signing.KIND), tiers), retracted, owner)
    return DaysSigned(first, last, _years(first, last, signed), frozenset(signed))


def journeys_kept(
    lb: Logbook, tiers: Sequence[int] | None = None, airports: Airports | None = None
) -> list[trips.Trip]:
    """The journeys the record derives, their bounds only, as the count reads them (`_trips`)."""
    return _trips(lb, tiers, airports)[0]


def journey_at(
    lb: Logbook, first: str, last: str, tiers: Sequence[int] | None = None, airports: Airports | None = None
) -> trips.Trip | None:
    """The journey the record derives with these days as its bounds, its bounds only, or None: for a page
    that is of a stretch of days and never waits for the whole track. The kept bounds (`_trips`) answer
    while they stand, and after points were appended still for days `AROUND` before the earliest of them.
    Otherwise the days themselves are read, with `AROUND` on both sides: a journey of these bounds has a
    night that is none of its own on either side of them, so no wider reading would say more."""
    around = timedelta(days=AROUND)
    before = (date.fromisoformat(first) - around).isoformat()
    after = (date.fromisoformat(last) + around).isoformat()
    held, since = _held(lb, tiers)
    if held is not None and (since is None or after < since):
        found = [_bounds(b) for b in held["journeys"]]
        return next((t for t in found if (t.start, t.end) == (first, last)), None)
    whole = reading.record_days(lb, "location", tiers)
    if whole is None or whole[1] < first or last < whole[0]:
        return None
    window = max(whole[0], before), min(whole[1], after)
    rd = reading.read(lb, *window, airports or Airports.load(), tiers, ())
    return next((t for t in trips.trips(rd)[0] if (t.start, t.end) == (first, last)), None)


def read(
    lb: Logbook,
    today: str | None = None,
    tiers: Sequence[int] | None = None,
    airports: Airports | None = None,
) -> Progress:
    """The count on `today` (the record's today by default), through the gate `tiers` when given.
    Nothing is written; `stays.SettingsError` as the trips reader raises it."""
    days = day_start.of(lb.meta)
    today = today or days.today(datetime.now(UTC)).isoformat()
    signed = days_signed(lb, today, tiers)
    with lb.index() as idx:
        retracted = retractions(idx.retractions())
        named_lines = journeys.names_in(
            reading.crossing(idx.by_kind(notes.KIND), tiers), frozenset(retracted)
        )
        drafted_by = drafts.by_unit(
            reading.crossing(idx.by_kind(drafts.KIND), tiers), retracted, drafts.UNIT_JOURNEY
        )
    found, warning = _trips(lb, tiers, airports)
    found = [t for t in found if t.start <= today]  # a journey not yet begun is not one to name
    allowed = drafts.allowed(lb.root)
    named = sum(1 for t in found if journeys.name_of(t, named_lines, days) is not None)
    drafted = sum(1 for t in found if drafts.through(drafted_by.get(t.id, []), tiers, allowed)[0])
    return Progress(
        today,
        signed.first,
        signed.last,
        signed.years,
        len(found),
        named,
        drafted,
        _promises(lb, today, tiers, days),
        warning,
    )


def _years(first: str | None, last: str | None, signed: dict[str, Any]) -> list[Year]:
    if first is None or last is None:
        return []
    out = []
    for year in range(int(first[:4]), int(last[:4]) + 1):
        a, z = max(first, f"{year}-01-01"), min(last, f"{year}-12-31")
        n = (date.fromisoformat(z) - date.fromisoformat(a)).days + 1
        out.append(Year(str(year), n, sum(1 for day in signed if a <= day <= z)))
    return out


def _trips(
    lb: Logbook, tiers: Sequence[int] | None, airports: Airports | None
) -> tuple[list[trips.Trip], str | None]:
    """The journeys the record derives over the owner's whole track, as `show trips` reads them, only
    their bounds. Deriving them reads every point of the track, seconds on a dense record, so the
    bounds are kept beside the index (`kept`, stamped with the code, the settings and the gate) and
    read again only when a location line or a retraction was appended since, or the head they were
    read at is no longer the record's: signing a day, naming a journey or a promise kept moves the
    head and reads the kept bounds."""
    held, since = _held(lb, tiers)
    if held is not None and since is None:
        return [_bounds(b) for b in held["journeys"]], held.get("warning")
    with lb.index() as idx:
        seq, head = idx.indexed()
    found, warning = _derive(lb, tiers, airports)
    at, stamp = _place(lb, tiers)
    kept.save(
        at,
        {
            "stamp": stamp,
            "seq": seq,
            "head": head,
            "warning": warning,
            "journeys": [[t.start, t.end, t.until, t.nights] for t in found],
        },
    )
    return found, warning


def _place(lb: Logbook, tiers: Sequence[int] | None) -> tuple[Path | None, str]:
    """Where the kept bounds are for the gate `tiers`, and the stamp they stand under."""
    gate = "" if tiers is None else "-" + "-".join(str(t) for t in sorted({int(t) for t in tiers}))
    stamp = kept.stamp(lb, str(KEPT_VERSION), gate, kept.code_digest(__file__, trips.__file__))
    return kept.path(lb, KEPT_FILE.format(gate=gate)), stamp


def _held(lb: Logbook, tiers: Sequence[int] | None) -> tuple[dict[str, Any] | None, str | None]:
    """The kept bounds, and the earliest day of the points appended since (None when they stand whole);
    no bounds when none are kept under today's stamp, their head is no longer the record's, or a line
    was retracted or a point corrected since, which may be of any day."""
    at, stamp = _place(lb, tiers)
    held = kept.load(at)
    if held is None or held.get("stamp") != stamp:
        return None, None
    since = int(held.get("seq", -1))
    with lb.index() as idx:
        if not 0 <= since <= idx.indexed()[0]:
            return None, None
        line = idx.by_seq(since) if since else None
        if since and (line is None or str(line.get("hash")) != str(held.get("head"))):
            return None, None
        new = idx.appended(since)
    if "retraction" in new:
        return None, None
    if "location" not in new:
        return held, None
    first, _count, corrected = new["location"]
    return (None, None) if corrected else (held, first)  # a point corrected may have been of any day


def _derive(
    lb: Logbook, tiers: Sequence[int] | None, airports: Airports | None
) -> tuple[list[trips.Trip], str | None]:
    whole = reading.record_days(lb, "location", tiers)
    if whole is None:
        return [], "the record has no days: no location line places the owner anywhere"
    rd = reading.read(lb, whole[0], whole[1], airports or Airports.load(), tiers, ())
    return trips.trips(rd)


def _bounds(kept_row: Sequence[Any]) -> trips.Trip:
    """A kept journey as the Trip its bounds make: what `journeys.name_of` and a draft's subject ask."""
    start, end, until, nights = kept_row
    return trips.Trip(str(start), str(end), str(until), int(nights), 0, [], [], [], [], None)


def _promises(lb: Logbook, today: str, tiers: Sequence[int] | None, days: day_start.DayStart) -> Promises:
    """The promises and requests open on `today`, and on the days `WINDOWS` before it, as `logbook
    promises` lists them (the judge's verdicts kept beside the record applied as the command applies
    them); through the gate, only those read in a line at its tiers."""
    if tiers is None:
        report = promise_reader.extract(lb)  # the whole record by the rules, kept beside the index
    else:  # every line read for a proposal, and every name, at the gate's tiers (`extract`'s `admit`)
        gate = {int(t) for t in tiers}
        report = promise_reader.extract(lb, admit=lambda line: int(line.get("tier") or 0) in gate)
    report = promise_reader.with_judgements(report, shelf_promises.read_judgements(lb.root))
    listed = [
        p for p in report.proposals if p.shows and p.role in (promise_reader.PROMISE, promise_reader.ASKED)
    ]
    closers = {c for p in listed for c in (p.closed_by, p.disposition and p.disposition.line) if c}
    with lb.index() as idx:
        closed_on = {i: days.day_of(str(line["at"])) for i, line in idx.by_ids(closers).items()}

    def open_on(day: str) -> tuple[int, int]:
        counts = {promise_reader.PROMISE: 0, promise_reader.ASKED: 0}
        for p in listed:
            if p.day > day:
                continue
            closer = p.closed_by or (
                p.disposition.line
                if p.disposition is not None and p.disposition.value in signing.CLOSING
                else None
            )
            if closer is not None and closed_on.get(closer, day) <= day:
                continue
            counts[str(p.role)] += 1
        return counts[promise_reader.PROMISE], counts[promise_reader.ASKED]

    now = open_on(today)
    return Promises(now[0], now[1], {n: open_on(_days_before(today, n)) for n in WINDOWS})


def _days_before(day: str, n: int) -> str:
    return (date.fromisoformat(day) - timedelta(days=n)).isoformat()


# -- the text ----------------------------------------------------------------------------------------------


def rows(found: Progress) -> list[str]:
    """`logbook show progress` as text: the days signed, per year, the journeys, the promises."""
    if found.first is None:
        return ["progress: the record has no days yet"]
    out = [f"progress on {found.today}: the record runs {found.first} to {found.last}"]
    out.append(f"  days signed    {found.signed:,} of {found.days:,}")
    out += [f"    {y.year}         {y.signed:,} of {y.days:,}" for y in found.years]
    journeys_ = f"{found.named:,} of {found.journeys:,} named, {found.drafted:,} with a draft"
    out.append(f"  journeys       {journeys_}")
    if found.warning:
        out.append(f"    {found.warning}")
    p = found.promises
    out.append(f"  promises open  {p.promises:,} you made, {p.requests:,} asked of you")
    for n in WINDOWS:
        promised, asked = p.moved(n)
        then = p.then.get(n, (p.promises, p.requests))
        out.append(
            f"    over {n} days  {_signed(promised)} you made, {_signed(asked)} asked of you"
            f" (open on {_days_before(found.today, n)}: {then[0]:,} and {then[1]:,})"
        )
    out.append("  counts, not a score: read from the record, nothing written")
    return out


def _n(n: int, noun: str) -> str:
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


def _signed(n: int) -> str:
    return f"{n:+,}" if n else "0"
