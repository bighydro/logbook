"""The Day: one calendar day of the record, read back — `logbook day YYYY-MM-DD [--json]`.

A Day is the ordered list of the owner's stays and moves between 00:00 and 24:00 local (from the
record's `day_start` to the same clock the next morning when it sets one, RFC 0036: the header then
says so, and the JSON carries `day_start`), with what attached to each and who was there, framed by
the night before and the night after (the nights whose windows hold the day's start and its end). It
is read, never written: `read(lb, day)` is a function of the record at one head, built from one
`reading.read` of the day and the day before (the night before is that day's night), located
through the index, so a multi-million-line record reads a day in the time its day takes. Every
number and name points at the lines it came from.

What a Day shows, in order:

1. The header: the date; where the night before and the night after were spent (the overnight
   stay, `stays.night`: a named place, `aboard <asset>` with the asset's position that night, the
   home place a night within 400 m of it lies by, or the coordinates with `near <place>, x km`,
   home or away, or in transit when no stay reaches the minimum); the country of the day
   (`countries.country_of` on the night's position, else the longest stay of the day, with the
   method); the day's all-day calendar entries. Under the night before, the **night** row when a
   night ends on the day (`health.nights`: one device's asleep stages with no gap over two hours, on
   the local day under `day_start` its last stage ends in, the longest such night): `slept
   23:10-06:40`, how long asleep, and the day's training (`health.training`, the union of its
   workout spans) when it has some; read time only, and the JSON carries it as `night` only on such
   a day. Beside the night after's place, the day's weather in short (`weather.short_text`, `4° ·
   rain`) when the weather row is of that place.
2. The timeline: the owner's segments from `stays.derive` that touch the day — stays, stops and
   moves, each clipped to the day for display and keeping its real span — and the flights of the
   day from the `flight/v1` lines standing (`flights.standing`, the merged set: one line per
   flight, its `evidence` tracked, inferred or declared), as rows of their own; a move the flight
   covers names it. A move prints an airport pair (`OSL → ZRH`) only when it is a flight: its
   speed and distance are a flight's (`stays`, mode `flight`), or a flight line lies inside it or
   over at least half of it, whose departure and arrival it then names; a car move that starts
   and ends near an airport prints none. A stay aboard an asset — the owner's position matching
   the asset's own track for twenty minutes or longer (`stays._aboard`, ADR 0018), the run of
   stays and moves aboard it folded into one stay by `stays.fold` — is one `aboard <asset>` row,
   with the asset's berths, passages and anchorages inside it: the asset's movement never
   fragments the stay. A
   move with no points that lasts a silence or more (`merge_gap_s`), and is not a flight, is a
   gap in the track, said so, and it places nothing. To each row attach the day's lines that
   fall inside its span:
   events, transcripts, notes, mail threads and calls named; messages and photos counted; keepers
   (RFC 0024) named. A calendar entry several calendars carry — starts less than a minute apart,
   the same duration or one side all-day, the same flight or the same title, case and accents
   aside (`events.fold`) — is one event, the richest line of the set, `from N sources (ics,
   ios-calendar)` naming the others; the fold is at read time, the lines stay as they are. A
   Notion row seen live and again by `sync notion --relations-backfill` is one event too, its
   page's line standing for the backfill's (`events.backfilled`), where `show` lists both.
   Who was there (`present.company`) is split into confirmed — declared in a
   note, speaking in a transcript, attending a timed calendar entry — and proposed — a face in a
   photo, an attendee of an all-day entry; never the owner. Who was only on a call is neither: they
   are named apart, under `on_call` (`present.on_call`), a key only a row with such a call has.
3. Unplaced: the day's events, transcripts, notes, mail and calls that fall inside no row — what
   the calendar planned where the track has nothing, or what happened while the tracker was
   silent. On a day no stay or move places (no location was imported, or it holds none), the
   timeline would be empty while the day is not: the text and the page then read it in the order of
   the clock (`by_the_clock`), the flights, the unplaced lines and the photos and messages, counted
   per hour, in one list under `no place known for the day`. The JSON is the same as ever.
4. The health line (`health.summary`): the night's sleep in hours (in the JSON; the text says the
   sleep once, on the night row, and leaves out a health row that had nothing else), the day's
   steps, the resting heart rate, from the `health-sample/v1` lines standing, a correction superseding what it
   corrects. Then, when the day has a `transaction/v1` line, the spend line (`ledger.spend`): the
   totals per currency in the lines' own currencies, how many transactions, the merchants; a
   receipt's line (`review receipts`) that a payment source's line holds is that payment's evidence,
   named under `receipts` on the payment's day, and never a second payment (`ledger.held_of`).
   And when the day has `weather/v1` lines (RFC 0026, `logbook sync weather`), one
   weather line (`weather.day_row`): the cluster of the night after when the day has one, else
   the first, every cluster of the day under `places`; a day without them has no row. The lines are
   taken by their own `day` from the reading, since under a `day_start` a line that starts at
   midnight is on the page of the day before.
5. The sources: every source with a line on the day, how many, and its newest line's time, so a
   tracker that fell silent at 14:02 is seen to have. Then readiness (`readiness`, RFC 0034): per
   class of source — mail, message, meeting, location, photo, calendar — whether the day has lines
   of it and which usual sources have not delivered, from the record and the policy alone.
   The header says whether the owner has signed the day (`signing`, RFC 0034: the latest
   `signed-day` line naming it, not retracted), and the JSON carries the signature under `signed`
   with whether the page still digests to what was signed and the dispositions it gives. On a
   signed day the text prints the disposition's symbol before each commitment the signature named
   (amendment 1): a tick for kept, a cross for missed, a dash for dropped, an arrow for carried
   (`signing.SYMBOLS`), on the row of the line — an attached
   event, transcript, note, mail thread, call or keeper, an unplaced item, an all-day entry, a
   flight; an unsigned day, and a line given none, print as before.
6. From the circle: for every page another record shared for this day and `logbook receive`
   verified (`share.pages`, RFC 0025), a `from <name>` section — how many lines, by kind, the tier
   it was shared at and when, and the titles of its events, transcripts, notes, mail and calls.
   A received page is read from `<root>/circle/<from>/<date>/`, never from the chain.
7. The draft (RFC 0036, `drafts.for_day`): the standing `draft/v1` line a model wrote about the
   day (`logbook dream`), printed between the header and the timeline, above every note of the
   day, headed as a draft with the model's name, the head and count it read, how many times the
   day was dreamed and when last; one row per segment with its evidence ids, an unsupported
   segment set apart with `~` and the word, never as a fact. The JSON carries it under `draft`, the
   key there only on a day that has one (SPEC §3.2.7's object is otherwise unchanged); `day
   --no-dream` leaves it out. A draft follows the `dream` entry of the crossing policy, not the
   head (`drafts.allowed`): one above the entry's `max_tier` today is not shown, and when the
   day's standing draft is one, the Day says `superseded by policy` and why in one row, the JSON
   under `draft_withheld` (a key there only then), and nothing of its text.
8. The syntheses (RFC 0036, `drafts.for_transcripts`): the standing `draft/v1` line a model wrote
   about each transcript of the day (`logbook transcript synthesize`), one row under the
   transcript's own row, collapsed (`synthesis · 1 action, 2 topics … · model:…`); every segment,
   actions on top, with the utterances it rests on is in the JSON under `syntheses`, a list in the
   day's order with the key there only on a day that has one; `day --no-dream` leaves it out. A
   synthesis is a draft and follows the `dream` entry as the day's draft does, through the same rule
   (`drafts.through`): one above the entry's `max_tier` today is not shown, and when a call's standing
   synthesis is one, the row under the call says `superseded by policy` and why, the JSON under
   `syntheses_withheld` (the transcript's id first, a key there only then), and nothing of its text.
   A synthesis is the call's draft, never the day's (RFC 0036 amendment 1: one standing draft per
   unit): it is read by its own reader, beside the day's, and `draft` and `draft_withheld` are what
   `drafts.for_day` gives with or without it.

Thresholds are the record's (`policy/stays.json`), places and assets its own; nothing here is a
setting of the Day. ADR 0013: derived is disposable."""

from __future__ import annotations

import textwrap
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, NamedTuple, overload
from zoneinfo import ZoneInfo

from . import (
    chapter,
    drafts,
    events,
    goals,
    health,
    keepers,
    ledger,
    notes,
    people,
    policy,
    presence,
    present,
    readiness,
    reading,
    share,
    signing,
    social,
    speakers,
    stars,
    stays,
    story,
    trips,
    weather,
)
from . import countries as country_table
from . import flights as flight_lines
from . import places as named_places
from .chain import Line, is_sealed
from .day_start import MIDNIGHT, DayStart, span_words
from .day_start import clock as day_start_clock
from .export import parse_day
from .flights import Airports
from .reading import Reading
from .resolve import Ref
from .store import Logbook, retractions

ABOARD, FLIGHT, GAP = "aboard", "flight", "gap"
NAMED = ("event", "transcript", "note", "mail", "call", keepers.KIND)  # attachments listed by name
COUNTED = ("message", "photo")  # attachments counted
NOT_RECORDED = "not recorded"  # a night with no stay and no move or flight across it: the record does not say
STATED = "you said"  # how the Day marks a person the owner stated present (`logbook with`)
PLACED = ("event", "transcript", "note", "mail", "call")  # the kinds `unplaced` lists
NO_PLACE = "no place known for the day"  # over a day read by the clock: nothing on it was placed
NOTE_CHARS = 72
TEXT_CHARS = 280  # a message's text on the Day page; the whole of it is on its line
WHAT_CHARS = 140  # "Everything this day held": one line of what a line was
REFLECTION_WIDTH = 76  # the reflection's words, wrapped under its label
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
EN_DASH = "\u2013"
EM_DASH = "\u2014"
ARROW = "\u2192"
DOT = " · "


# -- the reading --------------------------------------------------------------------------------------------


def read(
    lb: Logbook,
    day: str,
    airports: Airports | None = None,
    tiers: Sequence[int] | None = None,
    held: bool = False,
    names_at: Sequence[int] | None = None,
) -> DayData:
    """The Day as one JSON-ready object; through the gate `tiers` when given (`reading.read`), the
    health and story lines included. With `held` (the Day page's folds, `logbook serve`), each row's
    messages by conversation and every line of the day, `hold`, from this same reading; the Day's
    object (SPEC §3.2.7) is otherwise unchanged and `day --json` never asks for them. With `names_at`
    (a dream's material), the reading learns only the names its resolution lines give at those tiers
    (`reading.read`). `ValueError` for a day that is not one; `stays.SettingsError` when the record's
    settings, places or assets file is not what it should be. Nothing is written, not even the settings
    file."""
    d = parse_day(day)
    before = (d - timedelta(days=1)).isoformat()
    rd = reading.read(lb, before, day, airports, tiers, names_at=names_at)
    owner, tz = str(lb.meta["owner_id"]), str(rd.tz)
    with lb.index() as idx:
        found = reading.crossing(idx.by_kind(health.KIND, before, day), tiers)
        # every story: a story is about a day it was not told on
        told = reading.crossing(idx.by_kind(story.KIND), tiers)
        on_day = reading.crossing(idx.day(day), tiers)  # the day's lines once: the page, and readiness
        signature = signing.signature_of(idx, day, owner)
        disabled = policy.read_disabled(lb.root)
        logged, days_of = idx.kind_source_days(
            (d - timedelta(days=readiness.WINDOW_DAYS - 1)).isoformat(), day, readiness.KINDS, tiers
        )
        page = signing.page(idx, day, on_day) if tiers is None else None
        retracted = retractions(idx.retractions())
        allowed = drafts.allowed(lb.root)  # the `dream` entry today, which every draft follows
        draft, withheld = drafts.for_day(idx, day, tiers, allowed)
        chapters = reading.crossing(idx.by_kind(chapter.KIND), tiers)  # RFC 0036: a handful, read whole
        goal_lines = reading.crossing(idx.by_kind(goals.KIND), tiers) if _owner_lines(on_day) else []
        calls = [
            str(line["id"])
            for line in sorted(on_day, key=lambda line: (str(line["at"]), int(line["seq"])))
            if line.get("kind") == "transcript" and str(line["id"]) not in retracted
        ]
        syntheses, syntheses_withheld = drafts.for_transcripts(idx, calls, tiers, allowed)
    lines = day_lines(rd, d)
    data = of_reading(
        rd, day, health_rows(found, rd).get(day), lines, stories=story.standing(told, rd.retracted)
    )
    if held:
        hold(data, lines, rd.names, allowed)
    night = night_row(found, rd, day)
    if night is not None:  # only on a day a night ends on: the Day's object is otherwise unchanged
        data["night"] = night
    data["signed"] = signing.signed_json(signature, tz, page, day)
    reflected = notes.standing(on_day, notes.REFLECTION, retracted)
    if reflected:  # under --json only on a day that has one: the Day's object is otherwise unchanged
        data["reflection"] = reflection_json(reflected[-1], tz)
    if draft is not None:
        data["draft"] = draft  # only on a day a model dreamed: the Day's object is otherwise unchanged
    if withheld is not None:
        data["draft_withheld"] = withheld  # only on a day whose draft the policy no longer allows
    if syntheses:
        data["syntheses"] = syntheses  # only on a day with a synthesized call, as `draft`
    if syntheses_withheld:
        data["syntheses_withheld"] = syntheses_withheld  # only on a day with a call's synthesis withheld
    data.update(owner_lines(day, on_day, chapters, goal_lines, retracted, tz))
    starred = stars_of(on_day, retracted)
    if starred:  # RFC 0041: only on a day with a star standing; the Day's object is otherwise unchanged
        data["stars"] = starred
    said = stated_of(on_day, retracted)
    if said:  # `logbook with`: only on a day the owner said who was there
        data["stated"] = said
    data["readiness"] = readiness.of_lines(
        day, (d - timedelta(days=readiness.WINDOW_DAYS - 1)).isoformat(), on_day, logged, days_of, disabled
    )
    data["received"] = received(lb, day)
    day_data = DayData(data)
    day_data.moving = {
        which: bool(day_data["nights"][which]["in_transit"])
        and moving_across(rd, str(day_data["nights"][which]["day"]))
        for which in ("before", "after")
    }
    day_data.loose = _loose(lines, data["timeline"])
    return day_data


def of_reading(
    rd: Reading,
    day: str,
    health_row: dict[str, Any] | None,
    lines: Sequence[Line] | None = None,
    stories: Sequence[Line] | None = None,
) -> dict[str, Any]:
    """The Day of `day` from a reading that holds the day before it and the day, its night after
    inside (as `reading.read` reads a window): what `read` builds, for a caller that read a window
    once and asks for each day in it (`days`). `lines` are the day's lines when the caller has
    bucketed the reading's by day already, else they are picked from the reading's; `health_row` is
    the day's row of `health_rows`, None when the day has none; `stories` are the record's story
    lines standing (RFC 0028), of which the ones about the day are listed apart from the timeline,
    none when the caller read none."""
    d = parse_day(day)
    tz, bounds = rd.tz, rd.day_start
    day_start, day_end = bounds.span(d)  # midnight to midnight, unless `day_start` says otherwise
    if lines is None:
        lines = day_lines(rd, d)
    lines = sorted(lines, key=lambda line: (str(line["at"]), int(line["seq"])))
    placeable = _standing_transcripts(lines)  # a transcript heard again stands for the one it supersedes
    folded, stands_for = events.fold(placeable, flight_lines.Airlines.load())  # one row per calendar entry
    folded, stands_for = events.backfilled(folded, stands_for)  # and per Notion row a backfill saw again
    folded = events.all_day(folded, stands_for, placeable, tz)  # all-day, by any calendar's word
    owner = rd.owner
    segments = [s for s in rd.derived.folded if s.start < day_end and s.end > day_start]
    flights = _flights(rd, day, tz)
    entries = [
        _finish(entry, folded, stands_for, rd, owner, flights)
        for entry in _entries(segments, rd, day_start, day_end)
    ]
    timeline = sorted(
        [*entries, *flights],
        key=lambda e: (e["within_day"]["start"] if "within_day" in e else e["start"], e["kind"] == FLIGHT),
    )
    night_start = rd.settings.night[0]  # the nights that frame the day: RFC 0036, `day_start.DayStart`
    night_after, after = rd.night_after(day), bounds.night_after(day, night_start)
    night_before, before = rd.night_before(day), bounds.night_before(day, night_start)
    all_day = [
        {"title": _title(line), "line": str(line["id"]), **_stands_for(line, stands_for)}
        for line in folded
        if line.get("kind") == "event" and (line.get("payload") or {}).get("all_day") is True
    ]
    return {
        "day": day,
        "weekday": WEEKDAYS[d.weekday()],
        "tz": str(tz),
        **({} if bounds.midnight else {"day_start": bounds.text}),  # RFC 0036: said only when not midnight
        "nights": {
            "before": _night_json(night_before, before, rd),
            "after": _night_json(night_after, after, rd),
        },
        "country": _country(night_after, segments, day_start, day_end, rd),
        "all_day": all_day,
        "timeline": timeline,
        "flights": flights,
        "unplaced": _unplaced(folded, stands_for, entries, tz, rd),
        "stories": [story.summary(line, rd.names) for line in story.about(stories or (), day)],
        "health": health_row,
        "spend": ledger.spend(lines, day, ledger.held_in(rd, lines)),
        "weather": weather.day_row(  # by the line's own day: under a `day_start` it starts on the day before
            weather.by_day(rd.by_kind.get(weather.KIND, ())).get(day, []),
            None if night_after is None else night_after.position,
        ),
        "sources": _sources(lines),  # every line, the folded calendar entries too
    }


def day_lines(rd: Reading, d: date) -> list[Line]:
    """The reading's lines on the local day `d`, under the record's `day_start`: every line the
    sources row counts."""
    bounds = rd.day_start
    return [line for line in rd.lines if (at := stays.instant(line.get("at"))) and bounds.day(at) == d]


# -- what the day held: the Day page's folds ------------------------------------------------------------


def hold(
    data: dict[str, Any], lines: Sequence[Line], names: Mapping[Ref, str], allowed: drafts.Allowed
) -> None:
    """The Day page's folds, into `data` from the day's `lines` the Day was read from: under each
    row's `attached.messages`, `conversations` (`conversations`); and `held`, every line of the day
    in time order, one row each (`held_row`), the lines the sources row counts, a line another of
    them supersedes said so as `show` says it, and a model's draft the `dream` entry withholds
    (`allowed`) only so, as the Day says it. Nothing is read."""
    ordered = sorted(lines, key=lambda line: (_instant(str(line["at"])), int(line["seq"])))
    messages = {str(line["id"]): (i, line) for i, line in enumerate(ordered) if line.get("kind") == "message"}
    for entry in data["timeline"]:
        found = (entry.get("attached") or {}).get("messages")
        if found and found["count"]:
            inside = sorted(messages[i] for i in found["lines"] if i in messages)
            found["conversations"] = conversations([line for _i, line in inside], names)
    superseded = _superseded(ordered)
    data["held"] = [
        held_row(line, names, superseded.get(str(line["id"])), withheld=_withheld(line, allowed))
        for line in ordered
    ]


def conversations(lines: Iterable[Line], names: Mapping[Ref, str]) -> list[dict[str, Any]]:
    """Message lines, in time order, by conversation, the first to start first: one per network and
    chat, with `counterpart` (`_counterpart`), `network` (the network a bridge names,
    `extra.network`, else the source), `group`, `count`, and `messages` in time order, each `{at,
    from_me, who, text, cut, line}`: `who` the sender of a message in a group, `text` the first
    `TEXT_CHARS` of the body, `cut` when there was more (the whole is on the line)."""
    found: dict[tuple[str, str, str], dict[str, Any]] = {}
    chats: dict[tuple[str, str, str], Mapping[str, Any]] = {}
    senders: dict[tuple[str, str, str], list[Ref]] = {}
    for line in lines:
        payload = line.get("payload") or {}
        chat = _chat(payload)
        network = _network(line)
        key = (network, str(line.get("source")), str(chat.get("id") or chat.get("name") or ""))
        group = chat.get("type") == "group"
        if key not in found:
            found[key] = {"network": network, "group": group, "count": 0, "messages": []}
            chats[key], senders[key] = chat, []
        held = found[key]
        ref = None if payload.get("from_me") is True else _ref(payload.get("sender"))
        if ref is not None:
            senders[key].append(ref)
        text, cut = _message_body(line)
        held["count"] += 1
        held["messages"].append(
            {
                "at": line["at"],
                "from_me": payload.get("from_me") is True,
                "who": _who(ref, names) if group and ref is not None else None,
                "text": text,
                "cut": cut,
                "line": str(line["id"]),
            }
        )
    for key, held in found.items():
        held["counterpart"] = _counterpart(chats[key], held["group"], senders[key], names)
    return [{"counterpart": c.pop("counterpart"), **c} for c in found.values()]


def held_row(
    line: Line, names: Mapping[Ref, str], superseded_by: int | None = None, withheld: bool = False
) -> dict[str, Any]:
    """One line of the day as "Everything this day held" lists it: `{line, seq, at, end, source,
    kind, what}`, `what` one line of what it was (`what_text`); a superseded line only what
    superseded it, `superseded by #SEQ`, as `show` prints it (a goal or a chapter keeps its words,
    marked), so the page shows the words of no line that does not stand; a `withheld` draft only
    `superseded by policy`, never its words, and `withheld` true."""
    what = drafts.SUPERSEDED_BY_POLICY if withheld else what_text(line, names)
    if superseded_by is not None and not withheld:
        kept = line.get("kind") in (goals.KIND, chapter.KIND)
        what = f"{what}{DOT}superseded by #{superseded_by}" if kept else f"superseded by #{superseded_by}"
    return {
        "line": str(line["id"]),
        "seq": int(line["seq"]),
        "at": line["at"],
        "end": line.get("end"),
        "source": str(line.get("source")),
        "kind": str(line.get("kind")),
        "what": what,
        **({"withheld": True} if withheld else {}),  # its line reads as no line through the page
    }


def _withheld(line: Line, allowed: drafts.Allowed) -> bool:
    """Whether `line` is a model's draft the `dream` entry withholds today (`drafts.allowed`)."""
    return line.get("kind") == drafts.KIND and not allowed.allows(line)


def _superseded(lines: Sequence[Line]) -> dict[str, int]:
    """id → the `seq` of the line of the same kind among `lines` that supersedes it, the last when
    several do (SPEC §3); `lines` stand already, so a retracted superseder supersedes nothing."""
    kinds = {str(line["id"]): line.get("kind") for line in lines}
    found: dict[str, int] = {}
    for line in sorted(lines, key=lambda line: int(line["seq"])):
        target = (line.get("payload") or {}).get("supersedes")
        if isinstance(target, str) and kinds.get(target) == line.get("kind"):
            found[target] = int(line["seq"])
    return found


def what_text(line: Line, names: Mapping[Ref, str]) -> str:
    """One line of what a line was, at most `WHAT_CHARS`: a message `who: text`, a mail its subject
    and sender, a call who and how, a photo or a keeper the file, a point where, an act on a social
    network in words (`social.text`); else the payload's
    own text, title, subject, name or url; a sealed line says so. The line itself is a click away."""
    if is_sealed(line):
        return "sealed"
    payload = line.get("payload") or {}
    kind = line.get("kind")
    if kind == "message":
        ref = _ref(payload.get("sender"))
        if payload.get("from_me") is True:
            who = "me"
        else:
            who = _who(ref, names) if ref is not None else _chat_name(_chat(payload)) or "someone"
        text = f"{who}: {_message_body(line)[0]}"
    elif kind == "mail":
        sender = payload.get("from")
        by = (sender.get("name") or sender.get("email")) if isinstance(sender, dict) else None
        text = _title(line) + (f" {EM_DASH} {by}" if by else "")
    elif kind == "call":
        text = call_text(_call(payload, names, str(line["id"])))
    elif kind in ("event", "transcript", "note"):
        text = _title(line)
    elif kind == keepers.KIND:
        text = keepers.name_of(line)
    elif kind == "location" and all(isinstance(payload.get(k), (int, float)) for k in ("lat", "lon")):
        text = f"{payload['lat']:.5f}, {payload['lon']:.5f}"
    elif kind == drafts.KIND and payload.get("schema") == drafts.SCHEMA:
        text = drafts.row_text(payload)
    elif kind == social.KIND and payload.get("schema") == social.SCHEMA:
        text = social.text(payload)
    else:
        found = next(
            (payload[k] for k in ("text", "title", "subject", "name", "file_name", "url") if payload.get(k)),
            "",
        )
        text = str(found)
    text = " ".join(text.split())
    return text if len(text) <= WHAT_CHARS else text[: WHAT_CHARS - 1] + "…"


def _chat(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """A message's chat (RFC 0008); a string `chat` is a direct chat's name (SPEC §3.2)."""
    chat = payload.get("chat")
    if isinstance(chat, str):
        return {"type": "direct", "name": chat}
    return chat if isinstance(chat, dict) else {}


def _network(line: Line) -> str:
    """The network a message went over: the one a bridge names (`extra.network`, Beeper's), else the
    line's source (`whatsapp`, `telegram`, `imessage`, …)."""
    extra = (line.get("payload") or {}).get("extra")
    named = extra.get("network") if isinstance(extra, dict) else None
    return named if isinstance(named, str) and named else str(line.get("source"))


def _ref(sender: object) -> Ref | None:
    if (
        isinstance(sender, dict)
        and isinstance(sender.get("kind"), str)
        and isinstance(sender.get("value"), str)
    ):
        return (sender["kind"], sender["value"])
    return None


def _who(ref: Ref, names: Mapping[Ref, str]) -> str:
    """A sender: the canonical person the record names, else the handle as the line has it."""
    return names.get(ref) or ref[1]


def _chat_name(chat: Mapping[str, Any]) -> str:
    """A chat as the line names it: its name, else its id."""
    return str(chat.get("name") or chat.get("id") or "")


def _counterpart(
    chat: Mapping[str, Any], group: bool, senders: Sequence[Ref], names: Mapping[Ref, str]
) -> str:
    """Who a conversation was with: a group by its name, else its id; a direct chat the canonical
    person the record names for a sender in it, or for the ref its id is (`people`), else the
    handle as the line has it: a sender's, else the chat's id or name."""
    chat_id = str(chat.get("id") or "")
    name = str(chat.get("name") or "")
    if group:
        return name or chat_id or "a group"
    by_id = people._chat_ref(chat_id) if chat_id else None
    for ref in [*senders, *([by_id] if by_id is not None else [])]:
        if ref in names:
            return names[ref]
    if senders:
        return senders[0][1]
    return by_id[1] if by_id is not None else chat_id or name or "someone"


def _message_body(line: Line) -> tuple[str, bool]:
    """(the first `TEXT_CHARS` of a message's text, whether there was more); a message with no text
    is what the source says it held (`media_kind`), a sealed one says so."""
    if is_sealed(line):
        return "sealed", False
    payload = line.get("payload") or {}
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        kind = payload.get("media_kind")
        return (f"({kind})" if isinstance(kind, str) and kind else "(no text)"), False
    if len(text) <= TEXT_CHARS:
        return text, False
    return text[: TEXT_CHARS - 1] + "…", True


def owner_lines(
    day: str,
    on_day: Sequence[Line],
    chapters: Sequence[Line],
    goal_lines: Sequence[Line],
    retracted: Mapping[str, Line],
    tz: str,
) -> dict[str, Any]:
    """What RFC 0036's owner lines add to the Day, each key only on a day that has it, so the Day's
    object (SPEC §3.2.7, the conformance fixtures) is otherwise unchanged: `chapter`, the chapter the
    day is in (`chapter.for_day`); `reviews`, a row per review standing on the day the verdict is
    about (`goals.reviews_on`); `goals` and `chapters`, the goal and chapter lines whose `at` is on
    the day, each with the line that superseded it. `chapters` are every chapter line and
    `goal_lines` every goal line the reader may see, `on_day` the day's lines."""
    out: dict[str, Any] = {}
    held = chapter.for_day(chapters, retracted, day)
    if held is not None:
        out["chapter"] = held
    reviews = goals.reviews_on(day, on_day, goal_lines, retracted, tz)
    if reviews:
        out["reviews"] = reviews
    standing = [line for line in on_day if str(line["id"]) not in retracted]
    standing.sort(key=lambda line: (_instant(str(line["at"])), int(line["seq"])))
    every_goal = goals.Goals(goal_lines, retracted)
    written = [goals.goal_row(line, every_goal) for line in standing if goals.is_goal(line)]
    if written:
        out["goals"] = written
    found = chapter.chapter_lines(chapters, retracted)
    named = [chapter.line_row(line, found) for line in standing if chapter.is_chapter(line)]
    if named:
        out["chapters"] = named
    return out


def _owner_lines(lines: Iterable[Line]) -> bool:
    """Whether the day has a goal or a review line: only then are the goals read whole."""
    return any(goals.is_goal(line) or goals.is_review(line) for line in lines)


# -- the header ---------------------------------------------------------------------------------------------


def _where(s: stays.Segment, rd: Reading, home: bool = False) -> str | None:
    """A stay's place: `aboard <asset>` for a stay aboard one, else its name, else — a night at
    home by the 400 m rule (`stays.HOME_NEAR_M`, `home`) — the home place it lies by, else its
    coordinates; None for a move."""
    if s.kind == stays.MOVE:
        return None
    if s.inside or (s.aboard and not s.place):
        return f"aboard {_asset_name(s.aboard or '', rd)}"
    if s.place:
        return s.place
    if home and s.lat is not None and s.lon is not None:
        near = named_places.nearest(s.lat, s.lon, named_places.home_places(rd.places))
        if near is not None:
            return near[0].name
    return _coordinates(s, rd)


def _coordinates(s: stays.Segment, rd: Reading) -> str | None:
    """The route's rule (`trips.coordinates_label`): the airport's code and city, `ZRH, Zurich`,
    when the stay is at one (3.5 km from the reference point of an airport with scheduled traffic,
    2 km from any other); else `lat,lon`, with `near <place>, x km` for the nearest named place
    within 5 km, else the city of the nearest large airport within 30 km in parentheses, so a
    reader sees `53.5998,10.0130 (Hamburg)`."""
    if s.lat is None or s.lon is None:
        return None
    return trips.coordinates_label(s.lat, s.lon, rd.places, rd.airports)


def _asset_name(asset_id: str, rd: Reading) -> str:
    asset = rd.assets.get(asset_id)
    return asset.name if asset else asset_id


def _night_json(night: stays.Night | None, day: str, rd: Reading) -> dict[str, Any]:
    """The night: where, home or away, the asset when aboard and the night's position — the
    asset's for a night aboard (where it lay for the longest part of the night), else the stay's
    centre — the stay's id and its first and last location line."""
    if night is None or night.stay is None:
        return {
            "day": day,
            "where": None,
            "home": False,
            "aboard": None,
            "in_transit": True,
            "stay": None,
            "position": None,
            "lines": [],
        }
    s = night.stay
    position = night.position
    return {
        "day": night.day,
        "where": _where(s, rd, night.home),
        "home": night.home,
        "aboard": s.aboard,
        "in_transit": False,
        "stay": s.id,
        "position": None
        if position is None
        else {"lat": round(position[0], 6), "lon": round(position[1], 6)},
        "lines": _stay_lines(s),
    }


def _stay_lines(s: stays.Segment) -> list[str]:
    return [id_ for id_ in (s.first_line, s.last_line) if id_]


def _country(
    night: stays.Night | None,
    segments: Sequence[stays.Segment],
    day_start: datetime,
    day_end: datetime,
    rd: Reading,
) -> dict[str, Any]:
    """The country of the night's position (the rule `rollup countries` counts by: aboard an
    asset, where it lay); when the night is in transit, of the longest stay of the day; else
    unknown."""
    source, stay = None, None
    if night is not None and night.stay is not None:
        source, stay = "night", night.innermost
    else:
        on_day = [s for s in segments if s.kind == stays.STAY]
        if on_day:
            source = "longest stay"
            stay = max(on_day, key=lambda s: (min(s.end, day_end) - max(s.start, day_start)).total_seconds())
    if stay is None or stay.lat is None or stay.lon is None:
        return {"code": None, "method": None, "by": None, "from": None}
    found = country_table.country_of(
        stay.lat, stay.lon, rd.places, rd.airports, country_table.Countries.load()
    )
    if found.code is None:
        return {"code": None, "method": None, "by": None, "from": source}
    return {"code": found.code, "method": found.method, "by": found.by, "from": source}


# -- the timeline -------------------------------------------------------------------------------------------


def _entries(
    segments: Sequence[stays.Segment], rd: Reading, day_start: datetime, day_end: datetime
) -> list[dict[str, Any]]:
    """The owner's folded segments (`stays.fold`) as entries: a stay aboard an asset is one
    `aboard` entry with the part of its run that touches the day inside it."""
    return [
        _aboard_entry(s, rd, day_start, day_end) if s.inside else _entry(s, rd, day_start, day_end)
        for s in segments
    ]


def _entry(s: stays.Segment, rd: Reading, day_start: datetime, day_end: datetime) -> dict[str, Any]:
    tz = rd.tz
    out: dict[str, Any] = {
        "id": s.id,
        "kind": s.kind,
        "start": _stamp(s.start),
        "end": _stamp(s.end),
        "start_local": s.start.astimezone(tz).isoformat(timespec="seconds"),
        "end_local": s.end.astimezone(tz).isoformat(timespec="seconds"),
        "within_day": _within(s.start, s.end, day_start, day_end),
        "duration_s": s.duration_s,
        "where": _where(s, rd) if s.aboard is None else (s.place or _coordinates(s, rd)),
        "place": s.place,
        "lat": None if s.lat is None else round(s.lat, 6),
        "lon": None if s.lon is None else round(s.lon, 6),
        "aboard": s.aboard,
        "mode": s.mode,
        "distance_m": None if s.distance_m is None else round(s.distance_m),
        "airports": list(s.airports),
        "points": s.points,
        "promoted": s.promoted,
        "gap": _is_gap(s, rd.settings),
        "lines": {"first": s.first_line, "last": s.last_line},
    }
    return out


def _aboard_entry(
    container: stays.Segment, rd: Reading, day_start: datetime, day_end: datetime
) -> dict[str, Any]:
    """A stay aboard an asset as an `aboard` entry: the whole stay's span and centre (the
    anchorage the owner spent longest at), the asset, and inside it the segments of the run that
    touch the day, each an entry of its own; its distance is the passages' on the day."""
    asset_id = str(container.aboard)
    asset = rd.assets.get(asset_id)
    run = [s for s in container.inside if s.start < day_end and s.end > day_start]
    return {
        "id": f"{ABOARD}:{asset_id}:{container.start.astimezone(UTC).strftime('%Y%m%dT%H%MZ')}",
        "kind": ABOARD,
        "start": _stamp(container.start),
        "end": _stamp(container.end),
        "start_local": container.start.astimezone(rd.tz).isoformat(timespec="seconds"),
        "end_local": container.end.astimezone(rd.tz).isoformat(timespec="seconds"),
        "within_day": _within(container.start, container.end, day_start, day_end),
        "duration_s": container.duration_s,
        "where": f"aboard {_asset_name(asset_id, rd)}",
        "place": None,
        "lat": None if container.lat is None else round(container.lat, 6),
        "lon": None if container.lon is None else round(container.lon, 6),
        "aboard": asset_id,
        "asset": {
            "id": asset_id,
            "name": asset.name if asset else asset_id,
            "kind": asset.kind if asset else None,
        },
        "mode": None,
        "distance_m": round(sum(s.distance_m or 0 for s in run if s.kind == stays.MOVE)),
        "airports": [],
        "points": container.points,
        "promoted": container.promoted,
        "gap": False,
        "inside": [_entry(s, rd, day_start, day_end) for s in run],
        "lines": {"first": container.first_line, "last": container.last_line},
    }


def _is_gap(s: stays.Segment, settings: stays.Settings) -> bool:
    """A move the tracker did not see: no points, a silence or longer, not a flight (a flight with
    the phone off explains itself) and not aboard an asset whose track fills it."""
    return (
        s.kind == stays.MOVE
        and s.points == 0
        and s.duration_s >= settings.merge_gap_s
        and s.mode != FLIGHT
        and s.aboard is None
    )


def _within(start: datetime, end: datetime, day_start: datetime, day_end: datetime) -> dict[str, Any]:
    """The part of a span that lies on the day: the Day runs from 00:00 to 24:00 (from `day_start` to
    `day_start` the next morning when the record sets one), so a stay that began the evening before
    shows from the day's start, and keeps its real span beside."""
    a, b = max(start, day_start), min(end, day_end)
    return {"start": _stamp(a), "end": _stamp(b), "duration_s": int((b - a).total_seconds())}


def _finish(
    entry: dict[str, Any],
    lines: Sequence[Line],
    stands_for: Mapping[str, events.Folded],
    rd: Reading,
    owner: present.Owner,
    flights: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """The entry with its attachments, its company and, for a move, the flights that cover it. A
    gap places nothing: the track says nothing about where the owner was, so its lines stay
    unplaced. `lines` are the day's with the calendar entries folded (`events.fold`),
    `stands_for` what each kept entry stands for."""
    start, end = _instant(entry["start"]), _instant(entry["end"])
    if entry["gap"]:
        entry["attached"] = _attached(start, end, [], stands_for, rd)
        entry["with"] = {"confirmed": [], "proposed": []}
        entry["flights"] = []
        return entry
    span = stays.Segment(
        kind=stays.STAY,
        subject=None,
        start=start,
        end=end,
        points=int(entry["points"]),
        lat=entry["lat"] if entry["lat"] is not None else 0.0,
        lon=entry["lon"] if entry["lon"] is not None else 0.0,
        place=entry["place"],
        aboard=entry["aboard"],
    )
    entry["attached"] = _attached(start, end, lines, stands_for, rd)
    companions, called = (
        ([], [])
        if entry["kind"] == stays.MOVE
        else present.company_and_on_call(
            span, rd.faces.over(lines), rd.identities, rd.places, owner, rd.voice_gate
        )
    )  # with is a stay's relation: a photo from the train attaches to the move, nobody is with you on it
    entry["with"] = {
        "confirmed": [c.to_json() for c in companions if c.status == present.CONFIRMED],
        "proposed": [c.to_json() for c in companions if c.status == present.PROPOSED],
    }
    unnamed = 0 if entry["kind"] == stays.MOVE else present.unnamed_at(span, lines, rd.identities)
    if unnamed:  # RFC 0038 §3.4: counted, never named; the key only on a stay that has them
        entry["with"]["unnamed"] = unnamed
    if called:  # in contact, not there; the key only on a stay that has them
        entry["with"]["on_call"] = [c.to_json() for c in called]
    if entry["kind"] == stays.MOVE:
        entry["flights"] = _covering(flights, start, end)
        if not entry["airports"]:
            entry["airports"] = _flown(start, end, flights)
    return entry


def _span(flight: Mapping[str, Any]) -> tuple[datetime, datetime] | None:
    """A flight's departure and arrival; one with no arrival ends at its departure, one with no
    departure is None, for the caller to skip."""
    since = _instant(flight.get("start"))
    if since is None:
        return None
    return since, _instant(flight.get("end")) or since


def _covering(flights: Sequence[dict[str, Any]], start: datetime, end: datetime) -> list[str]:
    """The ids of the flights over a move: the ones whose span overlaps it (`_span`)."""
    return [
        str(f["id"]) for f in flights if (span := _span(f)) is not None and span[0] < end and span[1] > start
    ]


def _flown(start: datetime, end: datetime, flights: Sequence[dict[str, Any]]) -> list[str]:
    """The departure and arrival of the flight line that covers a move — the whole flight inside
    the move, or the flight over at least half of it — both codes known, for a move whose own
    speed is not a flight's (a tracker silent from the gate until the evening); nothing for a
    move no flight covers. A move's own pair is a flight's only (`stays`): a car move between two
    points near an airport names none."""
    length = (end - start).total_seconds()
    for f in flights:
        span = _span(f)
        if span is None or not (f["from"] and f["to"]):
            continue
        since, until = span  # one with no arrival is an instant: it overlaps no move, so names none
        overlap = (min(end, until) - max(start, since)).total_seconds()
        inside = start <= since and until <= end
        if length > 0 and overlap > 0 and (inside or overlap * 2 >= length):
            return [str(f["from"]), str(f["to"])]
    return []


# -- flights ------------------------------------------------------------------------------------------------


def _flights(rd: Reading, day: str, tz: ZoneInfo) -> list[dict[str, Any]]:
    """The flight lines standing (RFC 0013 rule 4) dated the day, in time order."""
    out = []
    for line in flight_lines.standing(rd.of_kind(flight_lines.KIND)).values():
        payload = line.get("payload") or {}
        dated = payload.get("date") if isinstance(payload.get("date"), str) else rd.day_of(line)
        if dated != day:
            continue
        at = stays.instant(line.get("at"))
        if at is None:
            continue
        end = stays.instant(line.get("end"))
        out.append(
            {
                "id": str(line["id"]),
                "kind": FLIGHT,
                "start": _stamp(at),
                "end": None if end is None else _stamp(end),
                "start_local": at.astimezone(tz).isoformat(timespec="seconds"),
                "end_local": None if end is None else end.astimezone(tz).isoformat(timespec="seconds"),
                "carrier": payload.get("carrier"),
                "number": payload.get("number"),
                "from": _code(payload.get("from")),
                "to": _code(payload.get("to")),
                "evidence": payload.get("evidence"),
                "role": payload.get("role"),
                "aircraft": payload.get("aircraft"),
                "line": str(line["id"]),
            }
        )
    out.sort(key=lambda f: str(f["start"]))
    return out


def _code(ref: object) -> str | None:
    if not isinstance(ref, dict):
        return None
    code = ref.get("iata") or ref.get("icao")
    return str(code) if code else None


# -- attachments ------------------------------------------------------------------------------------------


def _inside(line: Line, start: datetime, end: datetime) -> bool:
    at = stays.instant(line.get("at"))
    if at is None:
        return False
    until = stays.instant(line.get("end"))
    if until is None or until == at:
        return start <= at <= end
    return at < end and until > start


def _attached(
    start: datetime,
    end: datetime,
    lines: Iterable[Line],
    stands_for: Mapping[str, events.Folded],
    rd: Reading,
) -> dict[str, Any]:
    found_events, transcripts, notes, calls, kept = [], [], [], [], []
    threads: dict[str, dict[str, Any]] = {}
    messages: list[str] = []
    photos: list[str] = []
    for line in lines:
        kind = line.get("kind")
        if kind not in NAMED and kind not in COUNTED:
            continue
        if not _inside(line, start, end):
            continue
        payload = line.get("payload") or {}
        id_ = str(line["id"])
        if kind == "event":
            if payload.get("all_day") is True:
                continue  # the day's, not the stay's
            found_events.append(
                {
                    "title": _title(line),
                    "start": line["at"],
                    "end": line.get("end"),
                    "line": id_,
                    **_stands_for(line, stands_for),
                }
            )
        elif kind == "transcript":
            transcripts.append({"title": _title(line), "line": id_, **_voices(line, rd)})
        elif kind == "note":
            notes.append({"text": _note_text(payload), "line": id_})
        elif kind == "mail":
            key = str(payload.get("thread") or payload.get("message_id") or id_)
            thread = threads.setdefault(
                key,
                {
                    "subject": str(payload.get("subject") or "(no subject)"),
                    "thread": key,
                    "messages": 0,
                    "lines": [],
                },
            )
            thread["messages"] += 1
            thread["lines"].append(id_)
        elif kind == "call":
            calls.append(_call(payload, rd.names, id_))
        elif kind == keepers.KIND:
            kept.append({"name": keepers.name_of(line), "lane": payload.get("lane"), "line": id_})
        elif kind == "message":
            messages.append(id_)
        elif kind == "photo":
            photos.append(id_)
    return {
        "events": found_events,
        "transcripts": transcripts,
        "notes": notes,
        "mail": list(threads.values()),
        "calls": calls,
        "messages": {"count": len(messages), "lines": messages},
        "photos": {"count": len(photos), "lines": photos},
        "keepers": kept,
    }


def _stands_for(line: Line, stands_for: Mapping[str, events.Folded]) -> dict[str, Any]:
    """The sources a kept calendar entry stands for and the ids of their lines, its own first; a
    line no other source repeats stands for itself."""
    folded = stands_for.get(str(line["id"]))
    if folded is None:
        return {"sources": [str(line.get("source"))], "lines": [str(line["id"])]}
    return {"sources": list(folded.sources), "lines": list(folded.lines)}


def _title(line: Line) -> str:
    payload = line.get("payload") or {}
    kind = line.get("kind")
    if kind == "note":
        return _note_text(payload)
    if kind == "mail":
        return str(payload.get("subject") or "(no subject)")
    if kind == "call":
        return str(_call(payload, {}, "")["who"])
    return str(payload.get("title") or ("a recording" if kind == "transcript" else "an event"))


def _note_text(payload: Mapping[str, Any]) -> str:
    text = str(payload.get("text") or payload.get("title") or "")
    first = text.strip().splitlines()[0] if text.strip() else "(empty)"
    return first if len(first) <= NOTE_CHARS else first[: NOTE_CHARS - 1] + "…"


def _call(payload: Mapping[str, Any], names: Mapping[Ref, str], id_: str) -> dict[str, Any]:
    ref = payload.get("counterparty")
    who = None
    if isinstance(ref, dict) and isinstance(ref.get("kind"), str) and isinstance(ref.get("value"), str):
        who = names.get((ref["kind"], ref["value"])) or ref["value"]
    return {
        "who": who or "withheld",
        "direction": payload.get("direction"),
        "answered": payload.get("answered"),
        "duration_s": payload.get("duration_s"),
        "line": id_,
    }


def _unplaced(
    lines: Sequence[Line],
    stands_for: Mapping[str, events.Folded],
    entries: Sequence[dict[str, Any]],
    tz: ZoneInfo,
    rd: Reading,
) -> list[dict[str, Any]]:
    """The day's placeable lines inside no entry: planned where the track has nothing."""
    spans = [(_instant(e["start"]), _instant(e["end"])) for e in entries if not e["gap"]]
    out = []
    for line in lines:
        kind = line.get("kind")
        if kind not in PLACED:
            continue
        payload = line.get("payload") or {}
        if kind == "event" and payload.get("all_day") is True:
            continue
        if any(_inside(line, start, end) for start, end in spans):
            continue
        item = {
            "kind": kind,
            "at": line["at"],
            "end": line.get("end"),
            "title": _title(line),
            "line": str(line["id"]),
        }
        if kind == "event":
            item.update(_stands_for(line, stands_for))
        if kind == "transcript":
            item.update(_voices(line, rd))
        out.append(item)
    return out


def _loose(lines: Iterable[Line], timeline: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The day's photos and messages, `{kind, at, line}`, when no stay or move could hold them
    (`_placeless`); nothing on any other day, whose rows count them."""
    if not _placeless(timeline):
        return []
    return [
        {"kind": line["kind"], "at": str(line["at"]), "line": str(line["id"])}
        for line in lines
        if line.get("kind") in COUNTED
    ]


def _placeless(timeline: Iterable[Mapping[str, Any]]) -> bool:
    """Whether a timeline has no stay, stop, move or gap: nothing, or flights alone."""
    return all(entry["kind"] == FLIGHT for entry in timeline)


def by_the_clock(
    data: Mapping[str, Any], unplaced: Sequence[Mapping[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """The rows of a day nothing placed (`_placeless`), in the order of the clock: its flights
    (`{start, end, flight}`), its unplaced lines (`{start, end, item}`; `unplaced` when the caller
    folded them), and its photos and messages, one row per kind and hour of the wall clock with one
    in it (`{start, end, kind, lines}`, `end` None when one minute holds them all). Empty when a stay
    or a move is there to hang the day on, and when there is nothing but flights to show, which the
    timeline shows as it is."""
    loose = getattr(data, "loose", [])
    items = data["unplaced"] if unplaced is None else unplaced
    if not _placeless(data["timeline"]) or not (items or loose):
        return []
    tz = ZoneInfo(str(data["tz"]))
    rows: list[dict[str, Any]] = [
        {"start": e["start"], "end": e["end"], "flight": e} for e in data["timeline"]
    ]
    rows += [{"start": item["at"], "end": item["end"], "item": item} for item in items]
    hours: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for found in sorted(loose, key=lambda f: _instant(f["at"])):
        hour = (
            _instant(found["at"]).astimezone(tz).strftime("%Y-%m-%dT%H%z")
        )  # %z: an autumn night has 02 twice
        hours.setdefault((found["kind"], hour), []).append(found)
    for (kind, _hour), members in hours.items():
        first, last = members[0]["at"], members[-1]["at"]
        rows.append(
            {
                "start": first,
                "end": None if _clock(first, tz) == _clock(last, tz) else last,
                "kind": kind,
                "lines": [m["line"] for m in members],
            }
        )
    return sorted(rows, key=lambda row: _instant(row["start"]))


def counted_text(row: Mapping[str, Any]) -> tuple[str, str]:
    """A counted row of `by_the_clock` as (its word, its count): `photos`, `3`; `message`, `1`."""
    n = len(row["lines"])
    return f"{row['kind']}{'s' if n != 1 else ''}", f"{n:,}"


def _voices(line: Line, rd: Reading) -> dict[str, Any]:
    """`speakers` for a transcript's entry, only when the line has voices (RFC 0038 §2): the Day's
    object is otherwise unchanged. Each voice joined to who it is (§3.4, `attribution.Voices`):
    `{label, person, name, seconds, basis, consent, owner}`."""
    found = rd.voices.of(line)
    return {"speakers": [h.to_json() for h in found]} if found else {}


def voices_text(item: Mapping[str, Any]) -> str:
    """` · you · S2` after a transcript's title on the Day, the one who spoke most first and
    never a time beside a voice; nothing without voices."""
    found = item.get("speakers")
    return f"{DOT}{speakers.json_text(found)}" if isinstance(found, list) and found else ""


def _standing_transcripts(lines: Sequence[Line]) -> list[Line]:
    """The day's lines without the transcripts another transcript of the day supersedes (SPEC §3:
    a superseded line does not stand). `derive speakers` writes its line at the instant of the one it
    hears again, so the two are on the same day; `lines` are standing already, so a retracted
    superseder supersedes nothing (a chain whose middle line was retracted then shows its first and
    last lines; `derive speakers` never writes one, superseding the standing line directly)."""
    replaced = {
        str((line.get("payload") or {}).get("supersedes"))
        for line in lines
        if line.get("kind") == "transcript" and isinstance((line.get("payload") or {}).get("supersedes"), str)
    }
    if not replaced:
        return list(lines)
    return [line for line in lines if not (line.get("kind") == "transcript" and str(line["id"]) in replaced)]


# -- health and sources ----------------------------------------------------------------------------------


def health_rows(found: Iterable[Line], rd: Reading) -> dict[str, dict[str, Any]]:
    """By day, the rows of `health.summary` over `found` — the health lines of the days asked for and
    the day before the first (the night's sleep starts then), from the index — with the reading's
    retractions, so a retracted line is out. A day with no health lines has no row."""
    rows = health.summary([*found, *rd.retracted.values()], str(rd.tz), rd.day_start.text)
    return {str(row["day"]): {k: v for k, v in row.items() if k not in ("day", "by")} for row in rows}


def night_row(found: Iterable[Line], rd: Reading, day: str) -> dict[str, Any] | None:
    """The Day's night (`health.nights` over `found`, the health lines of the day and the day before,
    with the reading's retractions): the night that ends on `day` under the record's `day_start`, its
    span with `start_local` and `end_local`, and under `training` the day's workouts
    (`health.training`), None when it has none. None for a day no night ends on. Read time only."""
    lines = [*found, *rd.retracted.values()]
    tz, start = str(rd.tz), rd.day_start.text
    night = health.nights(lines, tz, start).get(day)
    if night is None:
        return None
    zone = ZoneInfo(tz)
    return {
        "start": night["start"],
        "end": night["end"],
        "start_local": _instant(night["start"]).astimezone(zone).isoformat(timespec="seconds"),
        "end_local": _instant(night["end"]).astimezone(zone).isoformat(timespec="seconds"),
        "asleep_s": night["asleep_s"],
        "device": night["device"],
        "lines": night["lines"],
        "training": health.training(lines, tz, start).get(day),
    }


def _sources(lines: Sequence[Line]) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for line in lines:
        source = str(line.get("source"))
        entry = found.setdefault(
            source, {"source": source, "lines": 0, "first": line["at"], "newest": line["at"]}
        )
        entry["lines"] += 1
        entry["first"] = min(entry["first"], line["at"])
        entry["newest"] = max(entry["newest"], line["at"])
    return sorted(found.values(), key=lambda e: (-e["lines"], e["source"]))


# -- from the circle ---------------------------------------------------------------------------------------


def received(lb: Logbook, day: str) -> list[dict[str, Any]]:
    """The pages the circle shared for `day` that `receive` kept, one row each: who, when, at what
    tier, how many lines by kind, and the titles of the named kinds with their line ids."""
    rows: list[dict[str, Any]] = []
    for page in share.pages(lb, day):
        kinds = Counter(str(line.get("kind")) for line in page.lines)
        rows.append(
            {
                "from": page.sender,
                "owner_id": page.manifest.get("from"),
                "created": page.manifest.get("created"),
                "max_tier": page.manifest.get("max_tier"),
                "lines": len(page.lines),
                "held_back": page.manifest.get("held_back"),
                "by_kind": dict(sorted(kinds.items())),
                "named": [
                    {
                        "kind": str(line["kind"]),
                        "at": str(line["at"]),
                        "title": _title(line),
                        "line": str(line["id"]),
                    }
                    for line in page.lines
                    if line.get("kind") in PLACED
                ],
                "attachments": len(page.manifest.get("attachments") or []),
            }
        )
    return rows


# -- helpers -----------------------------------------------------------------------------------------------


def _stamp(instant: datetime) -> str:
    return instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@overload
def _instant(stamp: str) -> datetime: ...
@overload
def _instant(stamp: None) -> None: ...
def _instant(stamp: str | None) -> datetime | None:
    """An RFC3339 stamp as an aware datetime; None for a stamp the line does not have (a flight with
    no arrival), never a crash on one."""
    return None if stamp is None else datetime.fromisoformat(stamp.replace("Z", "+00:00"))


# -- text ----------------------------------------------------------------------------------------------------


def rows(data: dict[str, Any]) -> Iterator[str]:
    """The Day as text: the header, the timeline, what is unplaced, the health line, the sources.
    On a signed day, the disposition's symbol before each line the signature gave one."""
    tz = ZoneInfo(data["tz"])
    head = f"{data['day']}  {data['weekday']}"
    if "signed" in data:
        head += f"{DOT}{signing.state_text(data['signed'])}"
    if data.get("chapter"):  # RFC 0036: after the weekday and the signed state
        head += f"{DOT}{chapter.header_text(data['chapter'])}"
    if data.get("day_start", MIDNIGHT) != MIDNIGHT:  # the page's span, said when it is not the calendar day
        head += f"{DOT}{span_words(data['day_start'])}"
    yield head
    marks = _marks(data)
    company = company_of_day(data)
    yield _row("night before", night_said(data, "before"))
    if data.get("night"):  # the night that ended on the day, slept through the night before's place
        yield _row("night", slept_text(data["night"], data["tz"]))
    yield _row("night after", night_said(data, "after") + _weather_beside(data))
    yield _row("country", country_text(data["country"]))
    if data["all_day"]:
        entries = (
            _mark(marks, a["line"], also=a["lines"]) + a["title"] + sources_text(a) for a in data["all_day"]
        )
        yield _row("all day", ALL_DAY_AND.join(entries))
    if any(c["stated"] for c in company):  # the owner's word on the day: everyone, theirs marked
        yield _row("with", company_text(company))
    if data.get("reflection"):
        yield ""
        yield from reflection_rows(data["reflection"], tz)
    if data.get("draft") or data.get("draft_withheld"):
        yield ""
        if data.get("draft"):
            yield _row("draft", drafts.head_text(data["draft"], word=False))
            yield from drafts.rows(data["draft"])
        if data.get("draft_withheld"):  # the row, never the text: the policy no longer allows it
            yield _row("draft", drafts.withheld_text(data["draft_withheld"]))
    owned = list(owner_rows(data))
    if owned:
        yield ""
        yield from owned
    yield ""
    syntheses = syntheses_of(data)
    clocked = by_the_clock(data)
    if clocked:
        yield _row("timeline", f"{NO_PLACE}; by the clock")
        yield from _clock_rows(clocked, tz, marks, syntheses)
    else:
        if not data["timeline"]:
            yield _row("timeline", "nothing logged")
        for entry in data["timeline"]:
            yield from _entry_rows(entry, tz, indent="  ", marks=marks, syntheses=syntheses)
        if data["unplaced"]:
            yield ""
            for item in data["unplaced"]:
                lead = f"{span_text(item['at'], item['end'], tz)}  "
                for i, text in enumerate(_item_rows(item, lead, marks, syntheses)):
                    yield _row("unplaced" if i == 0 else "", text)
    yield from story.rows(data.get("stories") or (), tz)
    if data.get("anniversaries"):
        yield ""
        for i, item in enumerate(data["anniversaries"]):
            yield _row("anniversaries" if i == 0 else "", anniversary_text(item))
    yield ""
    health_line = health_text(data["health"], sleep=False)  # the sleep is the night row's, said once
    if health_line:
        yield _row("health", health_line)
    if data.get("spend"):
        yield _row("spend", ledger.spend_text(data["spend"]))
    if data.get("weather"):
        yield _row("weather", weather.text(data["weather"], data["tz"]))
    if data["sources"]:
        yield _row("sources", DOT.join(_source_text(s, tz) for s in data["sources"]))
    else:
        yield _row("sources", "none")
    if data.get("readiness"):
        yield _row("readiness", readiness.text(data["readiness"]))
    for page in data.get("received") or []:
        yield ""
        yield _row(f"from {page['from']}", received_text(page))
        for item in page["named"]:
            yield f"      {item['kind']:<10} {item['title']}"


def _item_rows(
    item: Mapping[str, Any], lead: str, marks: Marks, syntheses: Mapping[str, Sequence[Mapping[str, Any]]]
) -> Iterator[str]:
    """An unplaced line's row after its clock (`lead`), then, for a transcript, its synthesis or the
    policy's row under the title."""
    lead += f"{item['kind']:<6} {_mark(marks, item['line'], also=item.get('lines', ()))}"
    yield f"{lead}{item['title']}{sources_text(item)}{voices_text(item)}"
    if item["kind"] == "transcript":
        for block in syntheses.get(item["line"], ()):
            yield " " * len(lead) + drafts.synthesis_row(block)


def _clock_rows(
    rows: Iterable[Mapping[str, Any]],
    tz: ZoneInfo,
    marks: Marks,
    syntheses: Mapping[str, Sequence[Mapping[str, Any]]],
) -> Iterator[str]:
    """The rows of `by_the_clock` as text, in the timeline's own columns."""
    for row in rows:
        if "flight" in row:
            yield from _entry_rows(row["flight"], tz, indent="  ", marks=marks)
            continue
        clock = f"{span_text(row['start'], row['end'], tz):<12} "
        if "item" in row:
            for text in _item_rows(row["item"], clock, marks, syntheses):
                yield f"  {text}"
            continue
        word, count = counted_text(row)
        yield f"  {clock}{word:<6} {count}"


def owner_rows(data: Mapping[str, Any]) -> Iterator[str]:
    """The reviews made on the day (`let go · month · <goal> · <note> · written 2026-10-11 20:30`),
    then the goal and chapter lines written on it, each `· superseded` when a later line replaced
    it (RFC 0036); a line the owner starred (RFC 0041) begins with the star."""
    starred = _marks(data).starred
    for i, row in enumerate(data.get("reviews") or ()):
        text = goals.review_row_text(row, str(data["day"]), str(data["tz"]))
        yield _row("reviews" if i == 0 else "", stars.mark(starred, row.get("line")) + text)
    for row in data.get("goals") or ():
        text = goals.goal_text(row) + (f"{DOT}superseded" if row.get("superseded") else "")
        yield _row("goal", stars.mark(starred, row.get("line")) + text)
    for row in data.get("chapters") or ():
        text = chapter.row_text(row) + (f"{DOT}superseded" if row.get("superseded") else "")
        yield _row("chapter", stars.mark(starred, row.get("line")) + text)


def syntheses_of(data: Mapping[str, Any]) -> dict[str, list[Mapping[str, Any]]]:
    """What goes under each call's row, by the transcript line: its synthesis, then the row of a
    standing synthesis the `dream` entry withholds (`drafts.withheld_json`, never its text); empty on
    a day with neither."""
    found: dict[str, list[Mapping[str, Any]]] = {}
    for block in [*(data.get("syntheses") or []), *(data.get("syntheses_withheld") or [])]:
        found.setdefault(str(block["transcript"]), []).append(block)
    return found


def stars_of(lines: Sequence[Line], retracted: Iterable[str] = ()) -> list[dict[str, Any]]:
    """The day's `stars` (RFC 0041): the `star/v1` lines standing on the day's lines, in the day's
    order, each `{line, star, kind, note}`; a star is on its line's day, so the day's lines hold
    both, and one whose line is not among them (above the reader's gate) or is a model's draft is
    not listed (`stars.shown`). A photo's star is its keeper, which the Day lists under `keepers` as
    it always has."""
    found = stars.standing([line for line in lines if line.get("kind") == stars.KIND], frozenset(retracted))
    found = stars.shown(found, {str(line["id"]): line for line in lines})
    order = {str(line["id"]): n for n, line in enumerate(lines)}
    return [s.to_json() for s in sorted(found.values(), key=lambda s: order.get(s.line, len(order)))]


def stated_of(lines: Sequence[Line], retracted: Iterable[str] = ()) -> list[dict[str, Any]]:
    """The day's `stated`: who the owner said was there (`logbook with`), in the day's order, each
    `{person, name, at, line}`."""
    return [
        {
            "person": presence.person_of(line),
            "name": presence.name_of(line),
            "at": str(line["at"]),
            "line": str(line["id"]),
        }
        for line in presence.stated(lines, retracted)
    ]


def company_of_day(data: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Everyone with the owner on the day: the people confirmed at any row, each once, in the day's
    order, then the people the owner stated who were not; `stated` true for each the owner said was
    there, whatever else confirms them."""
    found: dict[str, dict[str, Any]] = {}
    for entry in data["timeline"]:
        for c in (entry.get("with") or {}).get("confirmed") or []:
            key = str(c.get("person") or str(c.get("name") or "").casefold())
            found.setdefault(key, {"person": c.get("person"), "name": c["name"], "stated": False})
    for s in data.get("stated") or []:
        key = str(s.get("person") or str(s.get("name") or "").casefold())
        found.setdefault(key, {"person": s.get("person"), "name": s["name"], "stated": False})["stated"] = (
            True
        )
    return list(found.values())


def on_call_of_day(data: Mapping[str, Any]) -> list[str]:
    """The names of everyone the owner was only on a call with on the day, each once, in the day's
    order; nobody who was with them at any row, or whom the owner stated there."""
    there = {str(c["person"] or str(c["name"]).casefold()) for c in company_of_day(data)}
    found: dict[str, str] = {}
    for entry in data["timeline"]:
        for c in (entry.get("with") or {}).get("on_call") or []:
            key = str(c.get("person") or str(c["name"]).casefold())
            if key not in there:
                found.setdefault(key, str(c["name"]))
    return list(found.values())


def company_text(company: Sequence[Mapping[str, Any]]) -> str:
    """`Kari Nordmann, Ola Nordmann (you said)`: the day's company, the owner's word marked."""
    return ", ".join(str(c["name"]) + (f" ({STATED})" if c["stated"] else "") for c in company)


def reflection_json(line: Line, tz: str) -> dict[str, Any]:
    """The Day's `reflection`: the latest standing note of the day labelled `reflection` (`logbook day
    reflect`, or `note_day` through the door), its line, when it was recorded, by which source, and
    the words in full."""
    at = str(line["at"])
    return {
        "line": str(line["id"]),
        "seq": int(line["seq"]),
        "at": at,
        "at_local": _instant(at).astimezone(ZoneInfo(tz)).isoformat(timespec="seconds"),
        "source": str(line.get("source") or ""),
        "text": str((line.get("payload") or {}).get("text") or ""),
    }


def reflection_rows(item: Mapping[str, Any], tz: ZoneInfo) -> Iterator[str]:
    """The reflection in the owner's words, below the header and above the record: the label with the
    moment it was recorded and its source, then the text, each paragraph wrapped under the label's
    column, never cut inside a word."""
    yield _row("reflection", f"{_clock(str(item['at']), tz)}{DOT}{item['source']}")
    for paragraph in str(item["text"]).splitlines():
        wrapped = textwrap.wrap(paragraph, REFLECTION_WIDTH, break_long_words=False, break_on_hyphens=False)
        for text in wrapped or [""]:
            yield _row("", text).rstrip()


def anniversary_text(item: Mapping[str, Any]) -> str:
    """`1 year ago, 2024-11-03: Kari Nordmann · Office`: a day together years before, which the
    command adds to the Day when there is one (`people_drift.anniversaries`)."""
    years = int(item["years"])
    ago = f"{years} year{'s' if years != 1 else ''} ago"
    return f"{ago}, {item['day']}: {item['name']}{DOT}{item['where']}"


class Marks(NamedTuple):
    """What a row of the Day's text may carry before its title: the dispositions of the day's standing
    signature (line id → word; empty on an unsigned day) and the starred lines (RFC 0041)."""

    dispositions: Mapping[str, str]
    starred: frozenset[str]


def _marks(data: Mapping[str, Any]) -> Marks:
    signed = data.get("signed")
    found = signed.get("dispositions") if isinstance(signed, dict) else None
    starred = frozenset(str(s["line"]) for s in data.get("stars") or [])
    return Marks(dict(found) if isinstance(found, dict) else {}, starred)


def _mark(marks: Marks | None, *line_ids: str | None, also: Iterable[str] = ()) -> str:
    """The disposition's symbol of `line_ids` (`signing.mark`, the ids main's Day reads it on), then
    the star when any of `line_ids` or `also` is starred: a folded calendar entry is starred through
    any of the lines it stands for."""
    if marks is None:
        return ""
    return signing.mark(marks.dispositions, *line_ids) + stars.mark(marks.starred, *line_ids, *also)


def received_text(page: dict[str, Any]) -> str:
    """`4 lines · location 2 · note 1 · photo 1 · tier 2 · shared 2026-06-14`."""
    parts = [_plural(int(page["lines"]), "line")]
    parts += [f"{kind} {n}" for kind, n in page["by_kind"].items()]
    parts.append(f"tier {page['max_tier']}")
    created = str(page.get("created") or "")
    if created:
        parts.append(f"shared {created[:10]}")
    return DOT.join(parts)


# between two all-day entries a word, never a mark alone: a title may end with a name and the next
# open with a figure (`Away with Per Hansen and 17 May dinner`)
ALL_DAY_AND = " and "


def _row(label: str, text: str) -> str:
    return f"  {label:<13} {text}"


def night_text(night: Mapping[str, Any], moving: bool) -> str:
    """`Home · home`; aboard an asset, the asset's position that night between: `aboard Solvind ·
    59.8500,10.6000 · away`. A night with no stay is `in transit` only when the record holds a move or
    a flight across it (`moving`, `night_moving`); else the record does not place it: `not recorded`."""
    if night["in_transit"]:
        return "in transit" if moving else NOT_RECORDED
    parts = [str(night["where"])]
    if night["aboard"] and night.get("position"):
        parts.append(f"{night['position']['lat']:.4f},{night['position']['lon']:.4f}")
    parts.append("home" if night["home"] else "away")
    return DOT.join(parts)


class DayData(dict[str, Any]):
    """The Day's object as `read` returns it, a plain dict to `json.dumps` (SPEC §3.2.7 unchanged), with
    `moving` beside it: for `before` and `after`, whether a move or a flight crosses that night
    (`moving_across`, from the reading of the whole night), which the text says and the JSON does not;
    and `loose`, the photos and messages of a day no stay or move places (`_loose`), for
    `by_the_clock`."""

    moving: dict[str, bool]
    loose: list[dict[str, Any]]


def moving_across(rd: Reading, night: str) -> bool:
    """Whether the reading holds a move the tracker saw (never a gap: a silence is no journey) or a standing
    flight whose span overlaps the night of date `night`, its window as the record's settings give it. One
    answer per night, whichever Day asks: the Day before and the Day after read the same reading of it."""
    start, end = stays.night_window(night, rd.tz, rd.settings)
    for s in rd.derived.folded:
        moved = s.subject is None and s.kind == stays.MOVE and not _is_gap(s, rd.settings)
        if moved and s.start < end and s.end > start:
            return True
    for line in flight_lines.standing(rd.of_kind(flight_lines.KIND)).values():
        at = stays.instant(line.get("at"))
        if at is None:
            continue
        until = stays.instant(line.get("end")) or at
        if at < end and until >= start:
            return True
    return False


def night_said(data: Mapping[str, Any], which: str) -> str:
    """The Day's night `which` (`before` or `after`) as text: `night_text`, moving or not by what `read`
    found across the whole night (`DayData.moving`), else by the Day's own rows (`night_moving`)."""
    moving = getattr(data, "moving", None)
    found = moving[which] if moving is not None else night_moving(data, which)
    return night_text(data["nights"][which], found)


def night_moving(data: Mapping[str, Any], which: str) -> bool:
    """Whether the Day `data` holds a move or a flight across its night `which` (`before` or `after`), from
    its own rows alone, for a Day object that was copied or read back from JSON and lost `DayData.moving`:
    a move the tracker saw or a flight overlapping the part of that night's default window (22:00 to
    08:00) that lies on the day."""
    night = data["nights"][which]
    tz = ZoneInfo(str(data["tz"]))
    start, end = stays.night_window(str(night["day"]), tz, stays.Settings())
    first, last = DayStart(tz, day_start_clock(data.get("day_start"))).span(str(data["day"]))
    a, b = max(start, first), min(end, last)
    if a >= b:
        return False
    for row in data["timeline"]:
        if row["kind"] not in (stays.MOVE, FLIGHT) or row.get("gap"):
            continue
        since = _instant(row["start"])
        until = _instant(row["end"]) or since
        if since < b and until >= a:
            return True
    return False


def _weather_beside(data: Mapping[str, Any]) -> str:
    """` · 4° · rain` when the day's weather row is of the place the night after was spent at (its
    position rounded as the weather line's is); nothing otherwise — the weather row below still says it."""
    row, position = data.get("weather"), (data["nights"]["after"] or {}).get("position")
    if not row or not position:
        return ""
    here = (weather.round_coordinate(position["lat"]), weather.round_coordinate(position["lon"]))
    short = weather.short_text(row)
    return f"{DOT}{short}" if short and here == (row["lat"], row["lon"]) else ""


def country_text(country: dict[str, Any]) -> str:
    if country["code"] is None:
        return "unknown"
    by = {"place": f"place {country['by']}", "airport": f"nearest airport {country['by']}"}.get(
        str(country["method"]), str(country["method"])
    )
    text = f"{country['code']} ({by})"
    return text if country["from"] == "night" else f"{text}{DOT}from the {country['from']}"


def _entry_rows(
    entry: dict[str, Any],
    tz: ZoneInfo,
    indent: str,
    inside: bool = False,
    marks: Marks | None = None,
    syntheses: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> Iterator[str]:
    """One row for the entry, then its inner rows (an `aboard` entry's), then one row per named
    attachment and one for its company. `inside` rows are an asset's own grammar and do not repeat
    the asset's name. `marks` are the signed day's dispositions by line id and the starred lines: a
    named line that has a disposition prints its symbol first, a starred one the star. `syntheses`
    are the day's by transcript line (`syntheses_of`): a transcript that has one gets the
    synthesis's collapsed row under its own, or the policy's row."""
    if entry["kind"] == FLIGHT:
        route = f"{entry['carrier']} {entry['number']}  {entry['from']} {ARROW} {entry['to']}"
        clock = span_text(entry["start"], entry["end"], tz)
        mark = _mark(marks, entry.get("line"))
        yield f"{indent}{clock:<12} {FLIGHT:<6} {mark}{route}{DOT}{entry['evidence']}"
        return
    clock = span_text(entry["within_day"]["start"], entry["within_day"]["end"], tz, clip=True)
    kind = GAP if entry["gap"] else entry["kind"]
    parts: list[str] = []
    if entry["kind"] == ABOARD:
        asset = entry["asset"]
        head = asset["name"] + (f" ({asset['kind']})" if asset["kind"] else "")
        parts = [head, duration_text(entry["within_day"]["duration_s"])]
    elif entry["kind"] == stays.MOVE:
        parts = [duration_text(entry["within_day"]["duration_s"])]
        if entry["gap"]:
            parts.append("no points")
            parts.append(distance_text(entry["distance_m"] or 0))
        else:
            parts.insert(0, distance_text(entry["distance_m"] or 0))
            parts.append(entry["mode"] or "mode unknown")
            if entry["airports"]:
                parts.append(f"{entry['airports'][0]} {ARROW} {entry['airports'][1]}")
            if entry.get("aboard") and not inside:
                parts.append(f"aboard {entry['aboard']}")
    else:
        parts = [str(entry["where"]), duration_text(entry["within_day"]["duration_s"])]
        if entry.get("aboard") and not inside:
            parts.append(f"aboard {entry['aboard']}")
    counts = _counts_text(entry.get("attached"))
    if counts:
        parts.append(counts)
    elif entry["kind"] == stays.STOP and not inside:
        parts.append("nothing attached")  # the kind column already says stop
    yield f"{indent}{clock:<12} {kind:<6} {DOT.join(parts)}"
    inner = indent + "    "
    for s in entry.get("inside", []):
        yield from _entry_rows({**s, "attached": None, "with": None}, tz, inner, inside=True, marks=marks)
    attached = entry.get("attached")
    if attached:
        for e in attached["events"]:
            mark = _mark(marks, e["line"], also=e["lines"])
            yield f"{inner}{'event':<12} {mark}{event_text(e, tz)}{sources_text(e)}"
        for t in attached["transcripts"]:
            mark = _mark(marks, t["line"])
            yield f"{inner}{'transcript':<12} {mark}{t['title']}{voices_text(t)}"
            for block in (syntheses or {}).get(t["line"], ()):
                yield f"{inner}{'':<12} {' ' * len(mark)}{drafts.synthesis_row(block)}"
        for n in attached["notes"]:
            yield f"{inner}{'note':<12} {_mark(marks, n['line'])}{n['text']}"
        for m in attached["mail"]:
            mark = _mark(marks, *m["lines"])
            yield f"{inner}{'mail':<12} {mark}{m['subject']} ({_plural(m['messages'], 'message')})"
        for c in attached["calls"]:
            yield f"{inner}{'call':<12} {_mark(marks, c['line'])}{call_text(c)}"
        for k in attached["keepers"]:
            yield f"{inner}{'keeper':<12} {_mark(marks, k['line'])}{k['name']} ({k['lane']})"
    company = entry.get("with")
    if company and (company["confirmed"] or company["proposed"] or company.get("unnamed")):
        confirmed = ", ".join(companion_text(c) for c in company["confirmed"])
        proposed = ", ".join(companion_text(c) for c in company["proposed"])
        text = confirmed
        if company.get("unnamed"):
            text = f"{text}{DOT}{company['unnamed']} unnamed" if text else f"{company['unnamed']} unnamed"
        if proposed:
            text = f"{text}{DOT}proposed {proposed}" if text else f"proposed {proposed}"
        yield f"{inner}{'with':<12} {text}"
    if company and company.get("on_call"):
        yield f"{inner}{present.ON_CALL:<12} {', '.join(companion_text(c) for c in company['on_call'])}"


def sources_text(item: Mapping[str, Any]) -> str:
    """` · from N sources (ios-calendar, ics)` for a calendar entry several sources carry, the sources
    named in evidence order, the kept line's first; nothing for one source. A word before the count:
    it follows a title, which may end with a name."""
    sources = item.get("sources") or []
    return f"{DOT}from {len(sources)} sources ({', '.join(map(str, sources))})" if len(sources) > 1 else ""


def counts(attached: Mapping[str, Any] | None) -> list[tuple[int, str]]:
    """How many of each an entry has attached, as (count, noun), the empty kinds out; nothing for
    a row with no attachments (a flight, an asset's inner row)."""
    if not attached:
        return []
    found = [
        (len(attached["events"]), "event"),
        (len(attached["transcripts"]), "transcript"),
        (len(attached["notes"]), "note"),
        (len(attached["mail"]), "mail thread"),
        (len(attached["calls"]), "call"),
        (attached["messages"]["count"], "message"),
        (attached["photos"]["count"], "photo"),
        (len(attached["keepers"]), "keeper"),
    ]
    return [(n, noun) for n, noun in found if n]


def _counts_text(attached: dict[str, Any] | None) -> str:
    return ", ".join(_plural(n, noun) for n, noun in counts(attached))


def companion_text(c: dict[str, Any]) -> str:
    return f"{c['name']} ({', '.join(c['sources'])})"


def call_text(c: dict[str, Any]) -> str:
    """`7 min ← who` for an answered call, its length first and never beside the name (RFC 0043: no
    number beside a person); `→ who, no answer` or `← who, missed` when it did not connect."""
    arrow = ARROW if c["direction"] == "outgoing" else "←"
    if not c["answered"]:
        return f"{arrow} {c['who']}, {'no answer' if c['direction'] == 'outgoing' else 'missed'}"
    if isinstance(c["duration_s"], int) and c["duration_s"] > 0:
        length = f"{c['duration_s'] // 60} min" if c["duration_s"] >= 60 else f"{c['duration_s']} s"
        return f"{length} {arrow} {c['who']}"
    return f"{arrow} {c['who']}"


def health_text(row: dict[str, Any] | None, sleep: bool = True) -> str:
    """`sleep 7.0 h · 3,250 steps · resting 56 bpm`, `no lines` for a day with none; without `sleep`
    (the Day, whose night row says when and how long) the sleep is left out, and a row of sleep alone
    is empty."""
    if row is None:
        return "no lines"
    parts = []
    if sleep and row["sleep_h"] is not None:
        parts.append(f"sleep {row['sleep_h']:.1f} h")
    if row["steps"] is not None:
        parts.append(f"{row['steps']:,} steps")
    if row["resting_hr"] is not None:
        parts.append(f"resting {row['resting_hr']} bpm")
    return DOT.join(parts) if parts else ("no lines" if sleep else "")


def slept_text(night: Mapping[str, Any], tz: str) -> str:
    """`slept 23:10-06:40 · 7 h 20 min · training 45 min`: the night's first and last asleep minute on
    the record's clock, how long asleep, and the day's training when it has some."""
    zone = ZoneInfo(tz)
    begun, ended = _instant(night["start"]).astimezone(zone), _instant(night["end"]).astimezone(zone)
    parts = [f"slept {begun:%H:%M}{EN_DASH}{ended:%H:%M}", duration_text(int(night["asleep_s"]))]
    training = night.get("training")
    if training:
        parts.append(f"training {duration_text(int(training['minutes']) * 60)}")
    return DOT.join(parts)


def _source_text(s: dict[str, Any], tz: ZoneInfo) -> str:
    return f"{s['source']} {_plural(s['lines'], 'line')}, last {_clock(s['newest'], tz)}"


def _clock(stamp: str, tz: ZoneInfo) -> str:
    return _instant(stamp).astimezone(tz).strftime("%H:%M")


def when_text(start: str, end: str | None, tz: ZoneInfo) -> str:
    """`from 19:30 to 21:00`, `from 19:30` for an entry with no end (`to 01:00+1` past midnight):
    the time said in words, so it follows a title with a word between, never a name against a clock."""
    span = span_text(start, end, tz)
    return "from " + span.replace(EN_DASH, " to ", 1)


def event_text(e: Mapping[str, Any], tz: ZoneInfo) -> str:
    """`Dinner with Ola Nordmann, from 19:30 to 21:00`: a calendar entry's title, then its time after
    a word (`when_text`), so a clock touches no name the title starts or ends with."""
    return f"{e['title']}, {when_text(e['start'], e['end'], tz)}"


def span_text(start: str, end: str | None, tz: ZoneInfo, clip: bool = False) -> str:
    a = _instant(start).astimezone(tz)
    if end is None:
        return a.strftime("%H:%M")
    b = _instant(end).astimezone(tz)
    if clip and b.time() == time.min and b.date() > a.date():
        return f"{a:%H:%M}{EN_DASH}24:00"
    days = (b.date() - a.date()).days
    return f"{a:%H:%M}{EN_DASH}{b:%H:%M}" + (f"+{days}" if days else "")


def duration_text(seconds: int) -> str:
    minutes = round(seconds / 60)
    if minutes < 1:
        return "< 1 min"
    hours, minutes = divmod(minutes, 60)
    if not hours:
        return f"{minutes} min"
    return f"{hours} h" if not minutes else f"{hours} h {minutes} min"


def distance_text(metres: float) -> str:
    if metres < 1000:
        return f"{round(metres)} m"
    km = metres / 1000
    return f"{km:.1f} km" if km < 100 else f"{round(km)} km"


def _plural(n: int, noun: str) -> str:
    return f"{n:,} {noun}" if n == 1 else f"{n:,} {noun}s"
