"""Who was with the owner at a stay: the "with" module.

For one stay (`stays.Segment`) and the lines of its window, `present` lists each person present
with a confidence, a status and the reason, one entry per piece of evidence; `company` merges
them per person. The sources, in the order a Day lists them:

| source       | what                                                            | status    | confidence |
|--------------|-----------------------------------------------------------------|-----------|------------|
| `circle`     | a page another member of the circle shared (not built yet)      | confirmed | —          |
| `calendar`   | an attendee of a timed `event/v1` held at the stay **            | confirmed | 0.8, 0.6 * |
| `calendar`   | an attendee of an all-day `event/v1` located at the stay **     | proposed  | 0.3        |
| `transcript` | a voice the owner bound to a person, recorded at the stay *****  | confirmed | the line's |
| `transcript` | a participant of a `transcript/v1` recorded inside the stay *** | confirmed | 0.9        |
| `note`       | a `note/v1` written inside the stay that says "with <name>" *** | confirmed | 1.0        |
| `photo`      | a face the library tagged in a `photo/v1` taken inside the stay | proposed  | 0.5        |
| `photo`      | a face the library named, `extra.faces`, in such a photo ****   | proposed  | 0.5        |

* 0.8 for an attendee who accepted, 0.6 for one who has not answered or is tentative; one who
declined is not listed.

**** The names a photo library's People album gives its faces, as the `apple-photos` adapter writes
them under `extra.faces`: a proposal of presence and nothing more. A name is resolved to a person
only when it is exactly the label a resolution line carries (case and spacing aside, `_by_label`);
`Kari` alone is not `Kari Nordmann` — the loose first-name rule of a note or a transcript does not
apply, because nobody wrote the name at the stay. A name the record does not know is proposed as
written, with no person. A face a line names both by id (`people`) and by name is one entry.

** An all-day event places nobody, unless it is located at the stay (below): then its attendees
are proposed only, at `ALL_DAY`, since the entry still names no hour. A timed event is held at
the stay when its location geocodes
within `EVENT_INSIDE_M` of the stay's centre — coordinates under `extra.location`, or a `location`
that is the name of a place in places.json — or when it has no location and overlaps the stay by
more than `EVENT_OVERLAP_S`. A located event the record cannot place does not count: a meeting
elsewhere that the owner joined from the hotel is not company. An attendee that does not resolve
and has no display name is a bare address and is dropped, and a calendar system address
(`@calendar.google.com`, `noreply`, `reservations@`, `invite@`) is never a person.

*** Only a participant the record resolves to a person: by email, phone or provider id, else by
the spoken name matching a label. A diarization label (`Speaker A`), `me`, `them`, `Unknown` or
a name no resolution knows is not company, and neither is a participant marked `machine` (an
agent, `logbook.core.machine`), whatever name it was given. A note's name follows the same rule:
"with Ola" names Ola Nordmann when a resolution line gives a person that label (`_by_name`); "with
US", "with XYZ", a country, an acronym or a name the record does not know names nobody.

***** A voice of a recording that overlaps the stay, bound to a person by the owner's `resolution/v1`
line (RFC 0038 §3, `attribution`), ahead of the participants: `spoke in <title>`, at the line's
`confidence` (a text attribution's 0.4 reads as 0.4), else 1.0, the owner's own assertion. A voice
of the `system` channel is the far end of a call: never company, and the person it is bound to is
not company through that recording's participants either, since they were not there. A voice bound
to the owner, or the owner's by `from_me`, is the owner; one bound unnamed is a person counted
(`unnamed_at`) and never named; one not yet named is nobody's company.

**On a call is not there.** Being in contact and being at the stay are two things, and evidence of the
first never confirms the second. A person is named `on_call`, never `present`, by:

- the far end of a recorded call, and every participant of a recording that has one (a voice on the
  `system` channel): the source lists who took part, not where, so only a voice the owner bound on the
  microphone's side was there;
- a conference (`conference`: a line of `sync meet`), its attendees and its transcript's participants;
- a calendar entry that names no place and carries a meeting link (`ONLINE`), which one held at the
  stay may carry too, since calendars add links on their own;
- an entry that names no place, or a recording with no far end, at least half of which one of the above
  ran beside (`_beside`): the same call, seen by a source that does not say it was one;
- a note that says so (`CALLED`: "call with Ola", "on the phone with Ola").

A note a model derived (a meeting's summary, `extra.derived`) is not the owner's word and names nobody.

Confirmed is what the calendar, a recording or the owner's own words say; a face is a library's
guess, by id or by name, and stays proposed until the owner says otherwise, and so are the
attendees of an all-day entry located at the stay: it names no hour. Names resolve through the
record's resolution lines
(RFC 0006, `resolve.identities_from`): an email, a phone number or a library's person id
(`provider_id`, `<library>:<id>`) to the person it names; a bare name in a transcript or a note to
the person whose label it is; a name that resolves to no person is dropped, in a note as in a
transcript. The owner is never listed as their own company: evidence
carrying one of the owner's own refs (`owner`, the addresses `logbook.json` lists under
`owner_emails`) is dropped. Nothing here reads a file or writes a line."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from . import attribution, machine, policy, speakers
from .chain import Line
from .places import Place, distance_m
from .resolve import Identity, Ref
from .stays import Segment, instant

CONFIRMED, PROPOSED = "confirmed", "proposed"
ON_CALL = "on a call"  # in contact and not there: only `on_call` lists it
SOURCES = ("circle", "calendar", "transcript", "note", "photo")
EVIDENCE_KINDS = ("event", "transcript", "note", "photo")  # the kinds the sources above read
ACCEPTED, TENTATIVE, TRANSCRIPT, NOTE, PHOTO, ALL_DAY = 0.8, 0.6, 0.9, 1.0, 0.5, 0.3
EVENT_INSIDE_M = 1000.0  # a located event this close to the stay's centre is held at the stay
EVENT_OVERLAP_S = 3600  # an event with no location must overlap the stay by more than this
SYSTEM_ADDRESS = re.compile(r"(calendar\.google\.com$)|(^(no-?reply|reservations|invite)(@|[.+-]))")
NAME = r"[A-ZÆØÅÄÖÜ][\w'\-]*"
WITH = re.compile(rf"\bwith\s+({NAME}(?:\s+(?:(?:and|og|&)\s+)?{NAME})*)")  # with Ola Nordmann and Kari
AND = re.compile(r"\s+(?:and|og|&)\s+")
PERSON_TYPES = (None, "person")
ONLINE = re.compile(  # a meeting link, in an entry's notes, url or details
    r"https?://(?:[\w-]+\.)*(?:meet\.google\.com|zoom\.us|teams\.(?:microsoft|live)\.com|webex\.com"
    r"|whereby\.com|meet\.jit\.si|facetime\.apple\.com)/",
    re.IGNORECASE,
)
CALLED = re.compile(r"\b(?:calls?|on the phone|facetime|zoom|google meet)\s+$", re.IGNORECASE)  # … with Ola
BESIDE = 0.5  # the part of an entry or a recording a call must cover to be the same call


@dataclass(frozen=True)
class Presence:
    """One piece of evidence that one person was present."""

    person: str | None  # the entity id the ref or name resolves to, when it does
    name: str  # the label, else the ref's value or the name as written
    ref: Ref | None  # the source-native ref, when the evidence carried one
    confidence: float
    status: str  # confirmed or proposed; on a call only from `on_call`
    source: str  # calendar, transcript, note, photo (circle: not yet)
    reason: str
    line: str  # the evidence line's id

    def to_json(self) -> dict[str, Any]:
        return {
            "person": self.person,
            "name": self.name,
            "ref": None if self.ref is None else {"kind": self.ref[0], "value": self.ref[1]},
            "confidence": self.confidence,
            "status": self.status,
            "source": self.source,
            "reason": self.reason,
            "line": self.line,
        }


@dataclass(frozen=True)
class Companion:
    """One person at a stay, every piece of evidence merged: the best status and confidence,
    the sources and reasons in evidence order, the lines."""

    person: str | None
    name: str
    status: str
    confidence: float
    sources: tuple[str, ...]
    reasons: tuple[str, ...]
    lines: tuple[str, ...]

    def to_json(self) -> dict[str, Any]:
        return {
            "person": self.person,
            "name": self.name,
            "status": self.status,
            "confidence": self.confidence,
            "sources": list(self.sources),
            "reasons": list(self.reasons),
            "lines": list(self.lines),
        }


# -- the owner --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Owner:
    """The owner's own identities, so they are never their own company: the entity ids the record
    resolves them to, the refs (emails, phones, provider ids) that resolve to those, and every name
    those resolutions and `policy/owner.json` spell them by, normalised (`_normal`)."""

    entities: frozenset[str]
    refs: frozenset[Ref]
    names: frozenset[str]
    id: str | None = None  # `owner_id` of logbook.json: whom a `from_me` voice is (RFC 0038 §3.3 rule 4)

    def holds(self, p: Presence) -> bool:
        return (
            (p.person is not None and p.person in self.entities)
            or (p.ref is not None and p.ref in self.refs)
            or _normal(p.name) in self.names
        )


def owner_of(
    owner_id: str,
    owner_emails: Iterable[str],
    aliases: Mapping[str, Iterable[str]],
    identities: Mapping[Ref, Identity],
) -> Owner:
    """`Owner` from `logbook.json` (`owner_id`, `owner_emails`), `policy/owner.json` (`aliases`:
    `names`, `emails`, `phones`, `handles`, each handle as a ref carries it, `policy.handle`) and
    the resolution lines: a ref that resolves to an owner entity is the owner's, an owner ref's
    entity is the owner, to a fixpoint; the names are the aliases' and every label an owner ref
    resolves to."""
    entities = {owner_id}
    refs: set[Ref] = {("email", _normal(e)) for e in owner_emails if e.strip()}
    refs |= {("email", _normal(e)) for e in aliases.get("emails", ()) if e.strip()}
    refs |= {("email", e.strip()) for e in aliases.get("emails", ()) if e.strip()}  # and as written
    refs |= {("phone", p.strip()) for p in aliases.get("phones", ()) if p.strip()}
    refs |= {("handle", h) for h in map(policy.handle, aliases.get("handles", ())) if h is not None}
    names = {_normal(n) for n in aliases.get("names", ()) if n.strip()}
    while True:
        before = (len(entities), len(refs))
        for ref, who in identities.items():
            if who.entity and (who.entity in entities or ref in refs) and who.type in PERSON_TYPES:
                entities.add(who.entity)
                refs.add(ref)
        if before == (len(entities), len(refs)):
            break
    for ref in refs:
        resolved = identities.get(ref)
        if resolved is not None and resolved.label:
            names.add(_normal(resolved.label))
    return Owner(frozenset(entities), frozenset(refs), frozenset(names), owner_id or None)


def _normal(name: str) -> str:
    return " ".join(name.split()).casefold()


# -- the sources ------------------------------------------------------------------------------------------


def from_circle(
    stay: Segment,
    lines: Iterable[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    tiers: Collection[int] | None = None,
) -> list[Presence]:
    """A circle page that places someone at the stay. The circle's bundle format is not defined
    yet (ARCHITECTURE: the circle); this names nobody until it is."""
    return []


def from_calendar(
    stay: Segment,
    lines: Iterable[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    tiers: Collection[int] | None = None,
) -> list[Presence]:
    found = []
    lines = list(lines)
    calls = [line for line in lines if may_be_a_call(line)]
    for line in lines:
        if line.get("kind") != "event" or not _held_at(stay, line, places):
            continue
        called = conference(line) or (
            _event_coordinates(line.get("payload") or {}, places) is None
            and (_linked(line) or _beside(line, calls))
        )
        payload = line.get("payload") or {}
        title = str(payload.get("title") or "an event")
        all_day = payload.get("all_day") is True
        attendees = payload.get("attendees")
        for attendee in attendees if isinstance(attendees, list) else []:
            if not isinstance(attendee, dict):
                continue
            response = attendee.get("response")
            if response == "declined":
                continue
            ref = _ref(attendee.get("ref"))
            if ref is None or _system_address(ref):
                continue
            person, label = _resolve(ref, identities)
            given = attendee.get("name")
            name = label or (str(given) if isinstance(given, str) and given.strip() else None)
            if name is None:
                continue  # a bare address nobody has named
            if all_day:
                confidence, status, reason = ALL_DAY, PROPOSED, f"attendee of {title} (all day)"
            else:
                confidence = ACCEPTED if response == "accepted" else TENTATIVE
                status, reason = ON_CALL if called else CONFIRMED, f"attendee of {title}"
            found.append(Presence(person, name, ref, confidence, status, "calendar", reason, str(line["id"])))
    return found


def from_transcript(
    stay: Segment,
    lines: Iterable[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    tiers: Collection[int] | None = None,
) -> list[Presence]:
    found = []
    voices = attribution.Voices(identities, tiers=tiers)  # a name learned above the gate: no name
    lines = list(lines)
    heard_again = _superseded_transcripts(lines)
    calls = [line for line in lines if may_be_a_call(line)]
    for line in lines:
        if (
            line.get("kind") != "transcript"
            or not _overlaps(stay, line)
            or str(line.get("id")) in heard_again
        ):
            continue  # a transcript heard again stands no more, nor do its voices (RFC 0038 §3.3 rule 5)
        payload = line.get("payload") or {}
        title = str(payload.get("title") or "a recording")
        far: set[str] = set()  # who was the far end of this call: not there, whatever else names them
        spoke: set[str] = set()  # who a voice of the line is: read from the voice, ahead of rule 2
        called = _a_call(line) or _beside(line, calls)
        for heard in voices.of(line):
            if heard.state != attribution.PERSON or heard.entity is None:
                continue  # the owner, the unnamed (`unnamed_at`), a voice not yet named
            (far if heard.far_end else spoke).add(heard.entity)
            if heard.withheld or not heard.name:
                continue  # a name learned above the gate, or none: nobody a reader can name, nor its line
            found.append(
                Presence(
                    heard.entity,
                    heard.name,
                    (attribution.SPEAKER, heard.ref),
                    heard.reads_as(),
                    ON_CALL if heard.far_end else CONFIRMED,
                    "transcript",
                    f"spoke in {title}",
                    str(line["id"]),
                )
            )
        participants = payload.get("participants")
        for participant in participants if isinstance(participants, list) else []:
            if not isinstance(participant, dict) or machine.is_machine_participant(participant):
                continue  # an agent (`machine`) is nobody's company, whatever name it was given
            person, label, ref = None, None, None
            for kind, field in (("email", "email"), ("phone", "phone"), ("provider_id", "provider_id")):
                value = participant.get(field)
                if isinstance(value, str) and value:
                    ref = (kind, value)
                    person, label = _resolve(ref, identities)
                    if person:
                        break
            spoken = participant.get("name")
            spoken = spoken if isinstance(spoken, str) and spoken.strip() else None
            if person is None and spoken:
                person, label = _by_name(spoken, identities)
            if person is None or not label:
                continue  # Speaker A, me, them, Unknown, a name the record has no person for
            if person in far or person in spoke:
                continue  # the far end of this call: not there; a voice of theirs: read from the voice
            found.append(
                Presence(
                    person,
                    label,
                    ref,
                    TRANSCRIPT,
                    ON_CALL if called else CONFIRMED,
                    "transcript",
                    f"spoke in {title}",
                    str(line["id"]),
                )
            )
    return found


def from_notes(
    stay: Segment,
    lines: Iterable[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    tiers: Collection[int] | None = None,
) -> list[Presence]:
    found = []
    for line in lines:
        if line.get("kind") != "note" or not _inside(stay, line):
            continue
        payload = line.get("payload") or {}
        extra = payload.get("extra")
        if isinstance(extra, dict) and extra.get("derived") is True:
            continue  # a model's words, not the owner's
        text = str(payload.get("text") or "")
        for match in WITH.finditer(text):
            called = CALLED.search(text[: match.start()]) is not None
            for name in AND.split(match.group(1)):
                name = name.strip()
                if not name:
                    continue
                person, label = _by_name(name, identities)
                if person is None or not label:
                    continue  # US, XYZ, a country, an acronym, a name the record has no person for
                found.append(
                    Presence(
                        person,
                        label,
                        None,
                        NOTE,
                        ON_CALL if called else CONFIRMED,
                        "note",
                        f"note says {'call ' if called else ''}with {name}",
                        str(line["id"]),
                    )
                )
    return found


def from_photos(
    stay: Segment,
    lines: Iterable[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    tiers: Collection[int] | None = None,
) -> list[Presence]:
    found = []
    for line in lines:
        if line.get("kind") != "photo" or not _inside(stay, line):
            continue
        payload = line.get("payload") or {}
        library = str(payload.get("library") or line.get("source") or "")
        file_name = str(payload.get("file_name") or payload.get("asset_id") or "a photo")
        people = payload.get("people")
        by_id: set[str] = set()  # the persons the line's ids resolve to, so a name adds no second entry
        for person_id in people if isinstance(people, list) else []:
            if not isinstance(person_id, str) or not person_id:
                continue
            ref: Ref = ("provider_id", f"{library}:{person_id}")
            person, label = _resolve(ref, identities)
            if person is not None:
                by_id.add(person)
            found.append(
                Presence(
                    person,
                    label or ref[1],
                    ref,
                    PHOTO,
                    PROPOSED,
                    "photo",
                    f"face in {file_name}",
                    str(line["id"]),
                )
            )
        extra = payload.get("extra")
        faces = extra.get("faces") if isinstance(extra, dict) else None
        for name in faces if isinstance(faces, list) else []:
            if not isinstance(name, str) or not name.strip():
                continue
            name = " ".join(name.split())
            person, label = _by_label(name, identities)
            if person is not None and person in by_id:
                continue
            found.append(
                Presence(
                    person,
                    label or name,
                    None,
                    PHOTO,
                    PROPOSED,
                    "photo",
                    f"face {name} in {file_name}",
                    str(line["id"]),
                )
            )
    return found


# one signature for every source; only `from_transcript` reads `tiers` (a voice's name, RFC 0038 §3.4)
FROM = (from_circle, from_calendar, from_transcript, from_notes, from_photos)


def present(
    stay: Segment,
    lines: Sequence[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    owner: Owner | None = None,
    tiers: Collection[int] | None = None,
) -> list[Presence]:
    """Everyone the evidence puts at the stay, one entry per piece of evidence, sources in the
    order of `SOURCES`, lines in the order given. `places` (places.json) geocodes a calendar
    entry's location; `owner` is left out, never their own company. `tiers`, the reading's gate:
    a voice whose name was learned above it names nobody (`attribution.Voices`). Who was only on a
    call is not listed (`on_call`)."""
    return _split(_evidence(stay, lines, identities, places, owner, tiers))[0]


def _evidence(
    stay: Segment,
    lines: Sequence[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place],
    owner: Owner | None,
    tiers: Collection[int] | None,
) -> list[Presence]:
    found: list[Presence] = []
    for source in FROM:
        found.extend(
            p for p in source(stay, lines, identities, places, tiers) if owner is None or not owner.holds(p)
        )
    return found


def _split(found: Iterable[Presence]) -> tuple[list[Presence], list[Presence]]:
    """The evidence of being there, and the evidence of a call alone."""
    there: list[Presence] = []
    called: list[Presence] = []
    for p in found:
        (called if p.status == ON_CALL else there).append(p)
    return there, called


def company(
    stay: Segment,
    lines: Sequence[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    owner: Owner | None = None,
    tiers: Collection[int] | None = None,
) -> list[Companion]:
    """`present` merged per person (by entity id, else by name): confirmed before proposed, then
    by confidence, then by first evidence. Who was only on a call is not company (`on_call`)."""
    return _merged(present(stay, lines, identities, places, owner, tiers))


def there_and_on_call(
    stay: Segment,
    lines: Sequence[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    owner: Owner | None = None,
    tiers: Collection[int] | None = None,
) -> tuple[list[Presence], list[Presence]]:
    """`present`, and beside it the evidence of who was in contact by a call during the stay, from one
    reading of the lines; a person confirmed at the stay is not also on the call."""
    there, called = _split(_evidence(stay, lines, identities, places, owner, tiers))
    here = {_key(p) for p in there if p.status == CONFIRMED}
    return there, [p for p in called if _key(p) not in here]


def company_and_on_call(
    stay: Segment,
    lines: Sequence[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    owner: Owner | None = None,
    tiers: Collection[int] | None = None,
) -> tuple[list[Companion], list[Companion]]:
    """`company` and `on_call`, from one reading of the lines (the Day's)."""
    there, called = there_and_on_call(stay, lines, identities, places, owner, tiers)
    return _merged(there), _merged(called)


def on_call(
    stay: Segment,
    lines: Sequence[Line],
    identities: Mapping[Ref, Identity],
    places: Sequence[Place] = (),
    owner: Owner | None = None,
    tiers: Collection[int] | None = None,
) -> list[Companion]:
    """Who was in contact by a call during the stay and not there, merged per person as `company` is."""
    return company_and_on_call(stay, lines, identities, places, owner, tiers)[1]


def _key(p: Presence) -> tuple[str | None, str]:
    return p.person, "" if p.person else p.name.casefold()


def _merged(found: Iterable[Presence]) -> list[Companion]:
    merged: dict[tuple[str | None, str], list[Presence]] = {}
    for p in found:
        merged.setdefault(_key(p), []).append(p)
    companions = []
    for group in merged.values():
        best = min(group, key=lambda p: (p.status != CONFIRMED, -p.confidence))
        companions.append(
            Companion(
                best.person,
                best.name,
                best.status,
                best.confidence,
                tuple(dict.fromkeys(p.source for p in group)),
                tuple(p.reason for p in group),
                tuple(dict.fromkeys(p.line for p in group)),
            )
        )
    order = {CONFIRMED: 0, PROPOSED: 1, ON_CALL: 2}
    companions.sort(key=lambda c: (order[c.status], -c.confidence))
    return companions


def unnamed_people(stay: Segment, lines: Iterable[Line], identities: Mapping[Ref, Identity]) -> set[str]:
    """The people the owner bound unnamed who spoke in a recording that overlaps the stay, the far
    end of a call left out (RFC 0038 §3.4: an unnamed voice confirms an unnamed person, counted and
    never named): their ids, for a reader to count and never to show."""
    voices = attribution.Voices(identities)
    lines = list(lines)
    heard_again = _superseded_transcripts(lines)
    return {
        heard.entity
        for line in lines
        if line.get("kind") == "transcript"
        and _overlaps(stay, line)
        and str(line.get("id")) not in heard_again
        for heard in voices.of(line)
        if heard.state == attribution.UNNAMED and heard.entity and not heard.far_end
    }


def _superseded_transcripts(lines: Iterable[Line]) -> set[str]:
    """The ids of the transcripts another transcript among `lines` supersedes (`derive speakers`
    writes the new line at the old one's instant, so the two are read together): SPEC §3, a
    superseded line does not stand."""
    return {
        str(supersedes)
        for line in lines
        if line.get("kind") == "transcript"
        and isinstance(supersedes := (line.get("payload") or {}).get("supersedes"), str)
    }


def unnamed_at(stay: Segment, lines: Iterable[Line], identities: Mapping[Ref, Identity]) -> int:
    """How many unnamed people were at the stay (`unnamed_people`). A move has no company and is not
    asked."""
    return len(unnamed_people(stay, lines, identities))


# -- the evidence of a window, by day ---------------------------------------------------------------------


class Evidence:
    """The evidence lines of a window (`EVIDENCE_KINDS`) bucketed by every local day their span
    touches, so the company of a stay is read from the lines of the stay's days — one lookup per
    stay — and never by a pass over the whole window per stay or per place. The sources above still
    apply their exact rules to what `near` returns; a line on the stay's day that does not overlap
    it places nobody, as before."""

    def __init__(self, lines: Iterable[Line], tz: ZoneInfo):
        self.tz = tz
        self._by_day: dict[date, list[Line]] = {}
        for line in lines:
            if line.get("kind") not in EVIDENCE_KINDS:
                continue
            at = instant(line.get("at"))
            if at is None:
                continue
            end = instant(line.get("end")) or at
            first, last = at.astimezone(tz).date(), max(at, end).astimezone(tz).date()
            day = first
            while day <= last:
                self._by_day.setdefault(day, []).append(line)
                day += timedelta(days=1)

    def near(self, stay: Segment) -> list[Line]:
        """The evidence lines of the days the stay touches, in chain order, each once."""
        found: dict[str, Line] = {}
        day, last = stay.start.astimezone(self.tz).date(), stay.end.astimezone(self.tz).date()
        while day <= last:
            for line in self._by_day.get(day, ()):
                found.setdefault(str(line.get("id")), line)
            day += timedelta(days=1)
        return sorted(found.values(), key=lambda line: int(line.get("seq", 0)))


# -- a call -----------------------------------------------------------------------------------------------


def conference(line: Line) -> bool:
    """Whether the line is a video conference's own (`sync meet`: its event, its transcript)."""
    extra = (line.get("payload") or {}).get("extra")
    return line.get("source") == "meet" or (isinstance(extra, dict) and bool(extra.get("conference")))


def _linked(line: Line) -> bool:
    """Whether a calendar entry carries a meeting link."""
    payload = line.get("payload") or {}
    extra = payload.get("extra")
    details = extra.values() if isinstance(extra, dict) else ()
    return any(
        isinstance(text, str) and ONLINE.search(text) is not None
        for text in (payload.get("location"), payload.get("notes"), payload.get("url"), *details)
    )


def _a_call(line: Line) -> bool:
    """Whether the line by itself says it was a call: a conference's, a recording with a far end, or a
    timed entry with a meeting link and no place."""
    payload = line.get("payload") or {}
    if conference(line):
        return True
    if line.get("kind") == "transcript":
        return any(attribution.far_end(voice) for voice in speakers.voices(payload))
    return (
        line.get("kind") == "event"
        and payload.get("all_day") is not True
        and _linked(line)
        and (payload.get("location") in (None, "") or ONLINE.search(str(payload["location"])) is not None)
    )


def may_be_a_call(line: Line) -> bool:
    """Whether a line that names nobody still says a call ran beside others (`_beside`), so a reader that
    keeps only the lines that name someone keeps it too."""
    return line.get("kind") in ("event", "transcript") and _a_call(line)


def _beside(line: Line, calls: Iterable[Line]) -> bool:
    """Whether another of `calls` (`may_be_a_call`) covers at least `BESIDE` of this line."""
    at, end = instant(line.get("at")), instant(line.get("end"))
    if at is None or end is None or end <= at:
        return False
    whole = (end - at).total_seconds()
    for other in calls:
        if other is line:
            continue
        since, until = instant(other.get("at")), instant(other.get("end"))
        if since is None or until is None:
            continue
        if (min(end, until) - max(at, since)).total_seconds() >= BESIDE * whole:
            return True
    return False


# -- helpers ----------------------------------------------------------------------------------------------


def _overlaps(stay: Segment, line: Line) -> bool:
    return _overlap_s(stay, line) > 0 or _inside(stay, line)


def _overlap_s(stay: Segment, line: Line) -> float:
    """The seconds the line's span shares with the stay; zero for an instant or no overlap."""
    at = instant(line.get("at"))
    if at is None:
        return 0.0
    end = instant(line.get("end")) or at
    return max(0.0, (min(end, stay.end) - max(at, stay.start)).total_seconds())


def _held_at(stay: Segment, line: Line, places: Sequence[Place]) -> bool:
    """Whether a calendar entry was held at the stay: timed, and either located within
    `EVENT_INSIDE_M` of the stay's centre or unlocated and overlapping it by more than
    `EVENT_OVERLAP_S`."""
    payload = line.get("payload") or {}
    if not _overlaps(stay, line):
        return False
    where = _event_coordinates(payload, places)
    if payload.get("all_day") is True and where is None:
        return False  # it overlaps every stay of its day and places nobody at any one of them
    if where is None:
        return payload.get("location") in (None, "") and _overlap_s(stay, line) > EVENT_OVERLAP_S
    if stay.lat is None or stay.lon is None:
        return False
    return distance_m(stay.lat, stay.lon, where[0], where[1]) <= EVENT_INSIDE_M


def _event_coordinates(payload: Mapping[str, Any], places: Sequence[Place]) -> tuple[float, float] | None:
    """Where an event/v1 was held: `extra.location.latitude`/`longitude` as ios-calendar and ics
    write them, else the place in places.json whose name is the `location` text, case aside."""
    extra = payload.get("extra")
    detail = extra.get("location") if isinstance(extra, dict) else None
    if isinstance(detail, dict):
        lat, lon = detail.get("latitude"), detail.get("longitude")
        if isinstance(lat, int | float) and isinstance(lon, int | float):
            return float(lat), float(lon)
    location = payload.get("location")
    if isinstance(location, str) and location.strip():
        wanted = " ".join(location.split()).casefold()
        for place in places:
            if place.name.casefold() == wanted:
                return place.lat, place.lon
    return None


def _system_address(ref: Ref) -> bool:
    return ref[0] == "email" and SYSTEM_ADDRESS.search(ref[1].strip().casefold()) is not None


def _inside(stay: Segment, line: Line) -> bool:
    at = instant(line.get("at"))
    return at is not None and stay.start <= at <= stay.end


def _ref(value: object) -> Ref | None:
    if not isinstance(value, dict):
        return None
    kind, ref_value = value.get("kind"), value.get("value")
    if not isinstance(kind, str) or not isinstance(ref_value, str) or not ref_value:
        return None
    return kind, ref_value


def _resolve(ref: Ref, identities: Mapping[Ref, Identity]) -> tuple[str | None, str | None]:
    who = identities.get(ref)
    if who is None or who.type not in PERSON_TYPES:
        return None, None
    return who.entity, who.label


def _by_name(name: str, identities: Mapping[Ref, Identity]) -> tuple[str | None, str | None]:
    """The person whose label is `name` (case aside), else the one person whose label's first
    word is `name`'s first word; None when none or several."""
    person, label = _by_label(name, identities)
    if person is not None:
        return person, label
    first = " ".join(name.split()).casefold().split(" ")[0]
    return _names(identities).first.get(first) or (None, None)


def _by_label(name: str, identities: Mapping[Ref, Identity]) -> tuple[str | None, str | None]:
    """The one person whose label is exactly `name`, case and spacing aside; None when none or
    several. Never a first name alone: the rule for a name nobody wrote at the stay (a face)."""
    return _names(identities).whole.get(" ".join(name.split()).casefold()) or (None, None)


class _Names(NamedTuple):
    """The labels of every person the record resolves, by how a name is looked up: `whole` by the
    whole label, `first` by its first word (case and spacing aside) → the person and the label as
    written, or None where several people share it."""

    whole: dict[str, tuple[str, str] | None]
    first: dict[str, tuple[str, str] | None]


def _names(identities: Mapping[Ref, Identity]) -> _Names:
    """The names of an identities table, each person under the first label a resolution gives them.
    Made once for the identities a reader asks with (`_LAST`): a reader of the whole record asks
    once per name a photo, a transcript or a note carries, all of them of the one table, and must
    not go through every person each time. The caller never changes it, and nothing changes an
    identities table once `resolve.identities_from` has made it (the cache knows a table by itself
    and its size)."""
    global _LAST
    last = _LAST
    if last is not None and last[0] is identities and last[1] == len(identities):
        return last[2]
    labels: dict[str, str] = {}
    for who in identities.values():
        if who.entity and who.label and who.type in PERSON_TYPES:
            labels.setdefault(who.entity, who.label)
    names = _Names({}, {})
    for entity, label in labels.items():
        words = label.split()
        if not words:
            continue
        whole, first = " ".join(words).casefold(), words[0].casefold()
        names.whole[whole] = None if whole in names.whole else (entity, label)
        names.first[first] = None if first in names.first else (entity, label)
    _LAST = (identities, len(identities), names)
    return names


# the identities `_names` read last, their size, and the names: held, so the identities cannot go and
# another table take their place under the same id; one table at a time
_LAST: tuple[Mapping[Ref, Identity], int, _Names] | None = None


# The lookups other readers of people share (`people`, `keepers`): a ref to the person it resolves to,
# a spoken or written name to the person whose label it is, and a name to the person whose label it
# is exactly (a face's name).
resolve_ref = _resolve
by_name = _by_name
by_label = _by_label
