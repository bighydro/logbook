"""A journey signed in one act (RFC 0034 amendment 5): `logbook day sign --journey ID`, `--home-after ID`
and `--home-before ID`.

A **run** is a stretch of days the readers already derive: a journey as `show trips` names it, its first
day to its return day, or a home stretch, the days between one journey's return day and the next one's
first day (before the first journey, from the record's first day; after the last, up to yesterday).
Today and later are never in a run.

Each day of a run is in one of four states: **sign** (not signed yet), **re-sign** (signed, but its page
no longer digests to what was signed), **signed, unchanged** (skipped: a second line would say nothing
new) and **not ready** (a usual source has not delivered, the Day's readiness; skipped unless the owner
includes such days). A day signed or signed again gets the signature `day sign DAY` writes over the same
page at the same moment, through the same code (`sign_again.again`, `reflect.ink`, `signing.sign`), with
`run` added, `{kind, trip, first, last}`: so a reader tells a page read alone from a page signed in a
run. A run never confirms a line by name and gives no disposition, so it closes no promise; the dry run
counts, per day, the promises and requests made that day that are still open, for the owner to settle on
that day alone.

`plan` reads and writes nothing. `sign` reads the run again under one hold of the writer lock, checks
everything first (the moment against every day, the digest the owner reviewed when `expect` is given),
then appends one line per day in day order. The run's digest is the SHA-256 of the canonical JSON of each
day to be signed with its page digest, so `--expect` signs only the pages the dry run showed.

A run is the owner's own act, by hand: the command signs only at a terminal, and the Library signs a
journey only from its own page, on this machine or the owner's named phone, with the digest of the
pages that page showed (amendment 6, `journey_sign`). No schedule, agent or MCP tool calls `sign`."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..core import day_start, readiness, reading, signing, trips
from ..core.chain import Line, canonical_json
from ..core.flights import Airports
from ..core.store import Logbook
from . import promises as promise_reader
from . import reflect, shelf_promises, sign_again, trip_page

JOURNEY, HOME_AFTER, HOME_BEFORE = "journey", "home-after", "home-before"  # how a run is named
HOWS = (JOURNEY, HOME_AFTER, HOME_BEFORE)
SIGN, RESIGN, UNCHANGED, NOT_READY = "sign", "re-sign", "signed, unchanged", "not ready"
WRITES = (SIGN, RESIGN)


class RunError(ValueError):
    """A run the record refuses; the message says why and nothing is written."""


class Changed(RunError):
    """The pages are not those the owner reviewed (`expect`)."""


class NoJourney(RunError):
    """The record derives no such journey (any more)."""


@dataclass
class Day:
    day: str
    state: str
    lines: int  # on the page
    confirmed: int  # what the signature would confirm
    pencil: int  # on the page, never confirmed
    page_sha256: str
    supersedes: int | None = None  # the seq of the standing signature
    kept: str | None = None  # amendment 4's sentence about what a re-sign keeps
    missing: list[str] = field(default_factory=list)  # `class source`, when not ready
    promises: int = 0  # the owner's, made that day, open
    requests: int = 0  # asked of the owner that day, open
    line: str | None = None  # the signature written
    seq: int | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "day": self.day,
            "state": self.state,
            "lines": self.lines,
            "confirmed": self.confirmed,
            "pencil": self.pencil,
            "page_sha256": self.page_sha256,
            "supersedes": self.supersedes,
            "kept": self.kept,
            "skipped": None if self.state in WRITES else self.state,
            "missing": list(self.missing),
            "promises_open": self.promises,
            "requests_open": self.requests,
            "line": self.line,
            "seq": self.seq,
        }


@dataclass
class Run:
    kind: str  # `journey` or `home`
    trip: str  # the journey the run was named by
    first: str | None
    last: str | None
    days: list[Day]
    how: str = JOURNEY  # how the run was named: --journey, --home-after or --home-before
    include_unready: bool = False  # the days not ready are in it

    @property
    def field(self) -> dict[str, str]:
        """What each signature of the run carries under `run`."""
        return {"kind": self.kind, "trip": self.trip, "first": str(self.first), "last": str(self.last)}

    @property
    def digest(self) -> str:
        """The pages the run would sign: each day to be signed with its page digest, hashed."""
        pages = [{"day": d.day, "page": d.page_sha256} for d in self.days if d.state in WRITES]
        return hashlib.sha256(canonical_json({"pages": pages}).encode("utf-8")).hexdigest()

    def counts(self) -> dict[str, int]:
        return {
            state: sum(1 for d in self.days if d.state == state) for state in (*WRITES, UNCHANGED, NOT_READY)
        }

    def to_json(self) -> dict[str, Any]:
        return {
            "run": self.field
            if self.first
            else {"kind": self.kind, "trip": self.trip, "first": None, "last": None},
            "days": [d.to_json() for d in self.days],
            "totals": self.counts(),
            "digest": self.digest,
        }


# -- the run's days ---------------------------------------------------------------------------------------


def days_of(
    lb: Logbook,
    how: str,
    ref: str,
    today: str,
    airports: Airports | None = None,
    found: Sequence[trips.Trip] | None = None,
) -> tuple[str, str, list[str]]:
    """The run named `how` (`journey`, `home-after`, `home-before`) and `ref` (a journey's id as `show
    trips` prints it): its kind, the journey's id, and its days before `today`. `RunError` for a `how`
    that is none of the three, an id that is not one, and a journey the record no longer derives.
    `found` is the record's journeys when the caller has read them already."""
    if how not in HOWS:
        raise RunError(f"a run is --journey, --home-after or --home-before, not {how!r}")
    try:
        wanted = trip_page.parse_ref(ref)
    except ValueError as e:
        raise RunError(str(e)) from e
    if not ref.startswith("trip:"):
        raise RunError(
            f"a run names a journey by its id, trip:FIRST:LAST, as `show trips` prints it, not {ref!r}"
        )
    if found is None:
        found = _journeys(lb, airports)
    ids = [t.id for t in found]
    if ref not in ids:
        near = sorted(
            found, key=lambda t: abs((date.fromisoformat(t.start) - date.fromisoformat(wanted.day)).days)
        )
        named = ", ".join(t.id for t in near[:2]) or "none"
        raise NoJourney(
            f"the record derives no journey {ref} (its track may have changed); the nearest: {named}"
        )
    i = ids.index(ref)
    trip = found[i]
    if how == JOURNEY:
        first, last = trip.start, trip.until
    elif how == HOME_AFTER:
        first = _next(trip.until)
        last = _prev(found[i + 1].start) if i + 1 < len(found) else _prev(today)
    else:
        whole = reading.record_span(lb)
        first = _next(found[i - 1].until) if i > 0 else (whole[0] if whole else trip.start)
        last = _prev(trip.start)
    return ("journey" if how == JOURNEY else "home"), ref, span(first, last, today)


def span(first: str, last: str, today: str) -> list[str]:
    """The days from `first` to `last`, both included, that are over on `today`."""
    last = min(last, _prev(today))
    days: list[str] = []
    d = first
    while d <= last:
        days.append(d)
        d = _next(d)
    return days


def _journeys(lb: Logbook, airports: Airports | None) -> list[trips.Trip]:
    whole = reading.record_days(lb, "location")
    if whole is None:
        raise RunError("the record has no days: no location line places the owner anywhere, so no journey")
    rd = reading.read(lb, whole[0], whole[1], airports or Airports.load(), None, ())
    found, warning = trips.trips(rd)
    if warning:
        raise RunError(warning)
    return found


def _next(day: str) -> str:
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


def _prev(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


# -- reading a run ----------------------------------------------------------------------------------------


def plan(
    lb: Logbook,
    how: str,
    ref: str,
    today: str | None = None,
    include_unready: bool = False,
    airports: Airports | None = None,
    found: Sequence[trips.Trip] | None = None,
) -> Run:
    """The run and what signing it would write, day by day. Nothing is written."""
    today = today or day_start.of(lb.meta).today(datetime.now(UTC)).isoformat()
    kind, trip, days = days_of(lb, how, ref, today, airports, found)
    run = _read(lb, kind, trip, days, include_unready)
    run.how, run.include_unready = how, include_unready
    return run


def _read(lb: Logbook, kind: str, trip: str, days: Sequence[str], include_unready: bool) -> Run:
    meta = lb.meta
    owner, tz = str(meta["owner_id"]), str(meta["timezone"])
    open_by_day = _open_promises(lb)
    out: list[Day] = []
    for day in days:
        lines, retracted = reflect.day_lines(lb, day)
        with lb.index() as idx:
            page = signing.page(idx, day, lines)
            standing = signing.signature_of(idx, day, owner)
        sha = signing.page_digest(day, tz, page)
        args = sign_again.again(lb, day, None, True, {}, None)
        confirm = reflect.ink(lb, day, args.confirm)
        disposed = signing._dispositions(
            day, page, retracted, reflect.ink_dispositions(lb, day, args.dispositions)
        )
        confirmed = signing._confirmed(day, page, retracted, confirm, disposed)
        signed_page = ((standing or {}).get("payload") or {}).get("page") or {}
        missing = missing_sources(lb, day, lines)
        if standing is not None and signed_page.get("sha256") == sha:
            state = UNCHANGED
        elif missing and not include_unready:
            state = NOT_READY
        else:
            state = RESIGN if standing is not None else SIGN
        promised, asked = open_by_day.get(day, (0, 0))
        out.append(
            Day(
                day,
                state,
                len(page),
                len(confirmed),
                len(reflect.pencil(page)),
                sha,
                None if standing is None else int(standing["seq"]),
                args.kept if state == RESIGN else None,
                missing,
                promised,
                asked,
            )
        )
    return Run(kind, trip, days[0] if days else None, days[-1] if days else None, out)


def missing_sources(lb: Logbook, day: str, lines: Iterable[Line]) -> list[str]:
    """The usual sources that have not delivered on `day`, as `class source` (the Day's readiness)."""
    block = readiness.read(lb, day, list(lines))
    return [f"{c['name']} {source}" for c in block["classes"] for source in c.get("missing") or []]


def _open_promises(lb: Logbook) -> dict[str, tuple[int, int]]:
    """Per day, the promises and the requests made that day that `logbook promises --open` lists."""
    report = promise_reader.extract(lb)
    report = promise_reader.with_judgements(report, shelf_promises.read_judgements(lb.root))
    out: dict[str, tuple[int, int]] = {}
    for p in report.proposals:
        if p.status != "open" or not p.shows or p.role not in (promise_reader.PROMISE, promise_reader.ASKED):
            continue
        promised, asked = out.get(p.day, (0, 0))
        out[p.day] = (promised + 1, asked) if p.role == promise_reader.PROMISE else (promised, asked + 1)
    return out


# -- signing a run ----------------------------------------------------------------------------------------


def sign(
    lb: Logbook,
    how: str,
    ref: str,
    at: str | None = None,
    expect: str | None = None,
    include_unready: bool = False,
    today: str | None = None,
    airports: Airports | None = None,
    found: Sequence[trips.Trip] | None = None,
) -> Run:
    """Sign the run: under one hold of the writer lock, the run read again, every check made (the
    moment against each day to be signed, `expect` against the run's digest), then one signature per
    day to sign, in day order. `RunError` or `signing.SignError` before anything is written."""
    today = today or day_start.of(lb.meta).today(datetime.now(UTC)).isoformat()
    kind, trip, days = days_of(lb, how, ref, today, airports, found)
    tz = str(lb.meta["timezone"])
    bounds = day_start.of(lb.meta)
    with lb.writer():
        run = _read(lb, kind, trip, days, include_unready)
        run.how, run.include_unready = how, include_unready
        if expect is not None and expect.strip().lower() != run.digest:
            raise Changed(
                f"the pages of this run changed since the dry run that gave {expect.strip()[:12]}…;"
                " nothing was signed; run --dry-run again and read it"
            )
        for d in run.days:
            if d.state in WRITES and at is not None:
                signing.moment(at, d.day, tz, days=bounds)
        for d in run.days:
            if d.state not in WRITES:
                continue
            args = sign_again.again(lb, d.day, None, True, {}, None)
            confirm = reflect.ink(lb, d.day, args.confirm)
            dispositions = reflect.ink_dispositions(lb, d.day, args.dispositions)
            line = signing.sign(
                lb, d.day, confirm=confirm, note=args.note, at=at, dispositions=dispositions, run=run.field
            )
            d.line, d.seq = str(line["id"]), int(line["seq"])
    return run


# -- the text ---------------------------------------------------------------------------------------------


def rows(run: Run, written: bool) -> list[str]:
    """The run as text, one row per day, then the totals and, before signing, the digest."""
    if not run.days:
        return [f"{run.kind} {run.trip}: no day to sign in this run; nothing was signed"]
    head = "journey" if run.kind == "journey" else "home stretch by"
    n = len(run.days)
    out = [f"{head} {run.trip}: {run.first} to {run.last}, {n} day{'s' if n != 1 else ''}"]
    for d in run.days:
        out.append(f"  {d.day}  {_row(d, written)}")
    c = run.counts()
    skipped = c[UNCHANGED] + c[NOT_READY]
    verb = "signed" if written else "would sign"
    total = f"{verb} {c[SIGN] + c[RESIGN]}" + (f" ({c[RESIGN]} again)" if c[RESIGN] else "")
    total += f", skip {skipped}: {c[UNCHANGED]} signed and unchanged, {c[NOT_READY]} not ready"
    out.append(total)
    if not written:
        flag = {"journey": "--journey"}.get(
            run.kind, "--home-after" if run.how == HOME_AFTER else "--home-before"
        )
        also = " --include-unready" if run.include_unready else ""
        out.append("to sign exactly these pages, as they are now:")
        out.append(f"  logbook day sign {flag} {run.trip}{also} --expect {run.digest}")
    if c[NOT_READY]:
        out.append("  a day not ready is signed alone, or with --include-unready")
    return out


def day_text(d: Day) -> str:
    """What signing would write on a day, or why it is left out, as the dry run says it."""
    return " ".join(_row(d, written=False).split()).removeprefix("skip ")


def _row(d: Day, written: bool) -> str:
    return f"{_state(d, written)} · {_open(d)}"


def _open(d: Day) -> str:
    """What the day left open, said on every row, a skipped day too (amendment 5): the promises and
    requests made that day that are open, which a run closes none of."""
    opened = []
    if d.promises:
        opened.append(f"{d.promises} promise{'s' if d.promises != 1 else ''}")
    if d.requests:
        opened.append(f"{d.requests} request{'s' if d.requests != 1 else ''}")
    if not opened:
        return "no promise or request open"
    return f"{' and '.join(opened)} open, signing closes none"


def _state(d: Day, written: bool) -> str:
    if d.state == UNCHANGED:
        return "skip  signed, unchanged"
    if d.state == NOT_READY:
        return f"skip  not ready: missing {', '.join(d.missing)}"
    word = d.state if not written else ("signed" if d.state == SIGN else "signed again")
    text = f"{word:<12} {d.confirmed} of {d.lines} line{'s' if d.lines != 1 else ''}"
    if d.pencil:
        text += f", {d.pencil} pencil never confirmed"
    if d.seq is not None:
        text += f" · #{d.seq}"
    if d.supersedes is not None:
        text += f" · supersedes #{d.supersedes}"
    return text
