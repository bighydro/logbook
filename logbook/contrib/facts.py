"""What is known of a person, fact by fact, each with where it comes from: `person-fact/v1` (RFC 0053),
`logbook people facts` and `logbook people questions`.

`resolution/v1` says who an identifier is. It holds one `label` and no more, so a contact's given name and
surname arrive as one text and the birthday, the company and the role not at all. A **fact** is one line for
one field of one person (`FIELDS`), saying who said it (`basis`).

**Which source wins** (`BASES`, the first that says anything decides):

1. `owner`: the owner's own word, an answer to a question. Nothing overrules it.
2. `person`: what the person says of themselves, a signature, the address they write from.
3. `contacts`: the owner's address book.
4. `profile`: a profile the person keeps on a network, LinkedIn's. For what changes in a life (`CHANGING`: the
   company, the role, the city) it goes before the address book, which nobody brings up to date.
5. `calendar`: another list the owner keeps, a birthday calendar.

Within one basis the newest line wins. What loses is kept and shown beside it, never deleted. An owner's
`not` (`verdict`) takes a value out of the running, whoever said it. Everything weaker than these five, a
chat's display name, a domain, the day the owner wished somebody a happy birthday, is no fact: it is a
**hint**, it is never written, and it can only become a question.

**Never guessed.** 1 January is what services write for no birthday, so from anybody but the owner it is
read as empty (`placeholder`) and asked about. A missing surname stays missing.

**From a contacts file** (`from_contacts`): a vCard export of the address book. A card is a person's when
its addresses and numbers belong to exactly one person of the record; a card of nobody's, or of two, is
counted and left alone. What the record already holds is not written twice.
`from_linkedin` reads LinkedIn's `Connections.csv` the same way. A row is a person's when the record has
placed its profile's handle (`linkedin:<name>`): by the handle alone, never by the name. Every line of one
run carries the same `extra.batch`, and `undo` retracts a batch whole.

**The questions** (`questions`): at most `ROUND` at a time, the people heard from last first, one per
person. Each says what the record found (`why`) and what the answer opens (`opens`), and the round ends.
The round is the day's (`round_today`): read once, by the 06:00 close or by whoever asks first, and kept
beside the index like every kept reading, so an answered question stays answered and nothing new is asked
until the next day. The Library's page of it is `/people/questions` (`questions_page`).
There is no score and no streak (VISION.md): `don't know` is an answer as good as any, and is remembered
beside the record (`state/person-questions.json`), so losing it only lets a question come back.

Nothing here opens a socket. Every write goes through `Logbook.append` or `Logbook.retract`."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from ..core import day_start, kept, policy, present, resolve
from ..core import people as people_reader
from ..core.chain import Line
from ..core.index import HAS_FTS5, Index
from ..core.resolve import Ref
from ..core.store import RETRACTION, Logbook, now_utc, retractions, uuid7
from . import people_review, people_tidy
from .adapters import Unreadable, linkedin
from .adapters.ios_contacts import DIAL_PREFIX_ENV
from .adapters.takeout import contacts as vcards

KIND, SCHEMA, TIER = "person-fact", "person-fact/v1", 2
FIELDS = ("given", "family", "called", "birthday", "company", "role", "city", "met")
OWNER, PERSON, CONTACTS, PROFILE, CALENDAR = "owner", "person", "contacts", "profile", "calendar"
BASES = (OWNER, PERSON, CONTACTS, PROFILE, CALENDAR)  # the order that decides
CHANGING = ("company", "role", "city")  # where a profile goes before the address book
IS, NOT = "is", "not"
SOURCES = {
    OWNER: "manual",
    PERSON: "person-facts",
    CONTACTS: "contacts-file",
    PROFILE: "linkedin",
    CALENDAR: "person-facts",
}
BIRTHDAY = re.compile(r"(?:\d{4}|-)-\d{2}-\d{2}")  # YYYY-MM-DD, or --MM-DD with no year
JUNK = frozenset({"multiple companies"})  # what an old import wrote for a company it did not know
STATE = Path("state") / "person-questions.json"
ROUND_FILE, ROUND_VERSION = "people-round.json", 1  # the day's round, a kept reading: it names people
ROUND = 5
SAID_MAX = 200  # characters of an answer
WISH_YEARS = 2  # a day the owner wished in this many years is worth a question
WISH = re.compile(
    r"\b(happy (birthday|bday)|alles (alles )?gute zum geburtstag|gratulerer med dagen"
    r"|buon compleanno|feliz cumplea[nñ]os|joyeux anniversaire)\b",
    re.IGNORECASE,
)
WISH_WORDS = ("birthday", "bday", "geburtstag", "gratulerer", "compleanno", "cumpleaños", "anniversaire")
NOT_THEIRS = re.compile(  # a wish about somebody else, or late: it says nothing of this person's day
    r"\b(my|mine|his|her|their|mein\w*|sein\w*|ihr\w*|tell|sing|belated|late|yesterday|nachträglich)\b",
    re.IGNORECASE,
)


class FactError(ValueError):
    """A fact, a file or an answer the record cannot take; nothing was written."""


# -- the profile ---------------------------------------------------------------------------------------------


def validate(payload: Mapping[str, Any]) -> list[str]:
    """What is wrong with a `person-fact/v1` payload; empty when nothing is."""
    problems = []
    if payload.get("schema") != SCHEMA:
        problems.append(f"schema must be {SCHEMA}")
    entity = payload.get("entity")
    if not isinstance(entity, dict) or entity.get("type") != "person" or not entity.get("id"):
        problems.append("entity must be a person with an id")
    if payload.get("field") not in FIELDS:
        problems.append(f"field must be one of {', '.join(FIELDS)}")
    value = payload.get("value")
    if not isinstance(value, str) or not value.strip():
        problems.append("value must be text")
    elif payload.get("field") == "birthday" and not _is_birthday(value):
        problems.append("a birthday is YYYY-MM-DD, or --MM-DD without the year")
    if payload.get("basis") not in BASES:
        problems.append(f"basis must be one of {', '.join(BASES)}")
    verdict = payload.get("verdict")
    if verdict not in (IS, NOT):
        problems.append("verdict must be is or not")
    elif verdict == NOT and payload.get("basis") != OWNER:
        problems.append("only the owner says not")
    return problems


def _is_birthday(value: str) -> bool:
    if not BIRTHDAY.fullmatch(value):
        return False
    try:
        date.fromisoformat(f"2000{value[-6:]}" if value.startswith("--") else value)
    except ValueError:
        return False
    return True


@dataclass(frozen=True)
class Fact:
    """One standing `person-fact/v1` line."""

    entity: str
    field: str
    value: str
    basis: str
    verdict: str
    at: str
    seq: int
    line: str
    batch: str | None = None
    tier: int = TIER

    def to_json(self) -> dict[str, Any]:
        return {"value": self.value, "basis": self.basis, "at": self.at, "line": self.line}


@dataclass(frozen=True)
class Known:
    """One field of one person: the value that wins, what else was said, and whether they disagree."""

    field: str
    value: str | None
    fact: Fact | None
    others: tuple[Fact, ...] = ()
    placeholder: Fact | None = None  # a 1 January nobody confirmed
    settled: bool = False  # the owner has said it

    @property
    def disputed(self) -> bool:
        """Whether a source says something else and the owner has not decided."""
        return bool(self.others) and not self.settled

    def to_json(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "value": self.value,
            "from": None if self.fact is None else self.fact.to_json(),
            "others": [f.to_json() for f in self.others],
            "disputed": self.disputed,
            "placeholder": None if self.placeholder is None else self.placeholder.to_json(),
        }


def facts_from(lines: Iterable[Line]) -> dict[str, list[Fact]]:
    """The standing facts of each person, in chain order; a malformed line is no fact."""
    lines = list(lines)
    gone = retractions(line for line in lines if line.get("kind") == RETRACTION)
    found: dict[str, list[Fact]] = {}
    for line in sorted((x for x in lines if x.get("kind") == KIND), key=lambda x: int(x["seq"])):
        payload = line.get("payload") or {}
        if str(line["id"]) in gone or validate(payload):
            continue
        extra = payload.get("extra")
        batch = extra.get("batch") if isinstance(extra, dict) else None
        fact = Fact(
            str(payload["entity"]["id"]),
            str(payload["field"]),
            str(payload["value"]).strip(),
            str(payload["basis"]),
            str(payload["verdict"]),
            str(line["at"]),
            int(line["seq"]),
            str(line["id"]),
            batch if isinstance(batch, str) else None,
            int(line.get("tier") or TIER),
        )
        found.setdefault(fact.entity, []).append(fact)
    return found


def same(name: str, a: str, b: str) -> bool:
    """Whether two values of the field `name` say the same: case and spacing aside, a birthday with no
    year the same as that day in any year."""
    if name == "birthday" and (a.startswith("--") or b.startswith("--")):
        return a[-5:] == b[-5:]
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


def _is_placeholder(fact: Fact) -> bool:
    return fact.field == "birthday" and fact.value.endswith("-01-01") and fact.basis != OWNER


def _rank(fact: Fact) -> int:
    order = (OWNER, PERSON, PROFILE, CONTACTS, CALENDAR) if fact.field in CHANGING else BASES
    return order.index(fact.basis)


def decide(facts: Sequence[Fact], name: str) -> Known:
    """The field `name` of one person, from their standing facts, by the order of `BASES`."""
    mine = [f for f in facts if f.field == name]
    word = [f for f in mine if f.basis == OWNER]

    def refused(value: str) -> bool:  # the owner may change their mind: their last word on a value counts
        said = [f for f in word if same(name, f.value, value)]
        return bool(said) and said[-1].verdict == NOT

    running = [f for f in mine if f.verdict == IS and not refused(f.value)]
    placeholder = next((f for f in reversed(running) if _is_placeholder(f)), None)
    ranked = sorted((f for f in running if not _is_placeholder(f)), key=lambda f: (_rank(f), -f.seq))
    if not ranked:
        return Known(name, None, None, placeholder=placeholder)
    top = ranked[0]
    first = top
    if name == "birthday" and top.value.startswith("--"):
        # the same day with its year says more and contradicts nothing
        first = next((f for f in ranked if same(name, f.value, top.value) and f.value[0] != "-"), top)
    others: list[Fact] = []
    for f in ranked:
        if f.basis == top.basis and f.seq < top.seq:
            continue  # an older word of the same source is history, not a dispute
        if not same(name, f.value, top.value) and not any(same(name, f.value, o.value) for o in others):
            others.append(f)
    return Known(name, first.value, first, tuple(others), placeholder, top.basis == OWNER)


# -- the people ----------------------------------------------------------------------------------------------


@dataclass
class Person:
    entity: str
    label: str
    refs: list[Ref] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    last: str = ""  # the last day a source saw them
    tier: int = TIER

    def known(self) -> dict[str, Known]:
        return {name: decide(self.facts, name) for name in FIELDS}

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.entity,
            "name": self.label,
            "fields": [k.to_json() for k in self.known().values()],
        }


def people(lb: Logbook, idx: Index) -> dict[str, Person]:
    """Every person the record names, never the owner, with the facts that stand of them. A person's tier is
    the highest of every line that names them, an alias on the way included (`resolve.tiers_of`), not only
    of the one the walk ends on: what is written of them is never below it (RFC 0053)."""
    marks = [*idx.retractions(), *idx.resolutions()]
    identities = resolve.identities_from(marks)
    tiers = resolve.tiers_of(marks, (1, 2, 3))
    owner = present.owner_of(
        str(lb.meta["owner_id"]), lb.meta.get("owner_emails") or [], policy.owner_aliases(lb.root), identities
    )
    found: dict[str, Person] = {}
    for ref, who in identities.items():
        if who.entity is None or who.type != "person" or who.entity in owner.entities:
            continue
        person = found.setdefault(who.entity, Person(who.entity, who.label or who.entity))
        person.refs.append(ref)
        person.tier = max(person.tier, tiers.get(ref, TIER))
    for entity, facts in facts_from([*idx.retractions(), *idx.by_kind(KIND)]).items():
        if entity in found:
            found[entity].facts = facts
    return found


def find(everyone: Mapping[str, Person], text: str) -> Person:
    """The one person `text` names: an id, an identifier or a label, case aside."""
    wanted = text.strip().casefold()
    hits = [p for p in everyone.values() if wanted == p.entity.casefold()]
    hits = hits or [p for p in everyone.values() if any(wanted == v.casefold() for _k, v in p.refs)]
    hits = hits or [p for p in everyone.values() if wanted == p.label.casefold()]
    if not hits:
        raise FactError(f"nobody the record names is {text!r}")
    if len(hits) > 1:
        raise FactError(
            f"{len(hits)} people are {text!r}; say which by id: " + ", ".join(p.entity for p in hits)
        )
    return hits[0]


# -- writing -------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Draft:
    person: Person
    field: str
    value: str
    basis: str
    verdict: str = IS
    evidence: tuple[str, ...] = ()


def write(lb: Logbook, drafts: Sequence[Draft], batch: str, head: str) -> list[Line]:
    """One line per draft; every one is checked before the first is written."""
    at = now_utc()
    payloads = []
    for d in drafts:
        payload: dict[str, Any] = {
            "schema": SCHEMA,
            "entity": {"type": "person", "id": d.person.entity, "registry": "logbook"},
            "label": d.person.label,
            "field": d.field,
            "value": d.value.strip(),
            "verdict": d.verdict,
            "basis": d.basis,
            "logbook_head": head,
            "extra": {"batch": batch},
        }
        if d.evidence:
            payload["evidence"] = list(d.evidence)
        problems = validate(payload)
        if problems:
            raise FactError("; ".join(problems))
        payloads.append((d, payload))
    return [
        lb.append(at=at, source=SOURCES[d.basis], kind=KIND, tier=max(TIER, d.person.tier), payload=payload)
        for d, payload in payloads
    ]


def undo(lb: Logbook, batch: str, dry_run: bool = False) -> list[Fact]:
    """Retract every standing fact of one batch: one answer, or everything one file gave."""
    with lb.index() as idx:
        standing = facts_from([*idx.retractions(), *idx.by_kind(KIND)])
    found = sorted((f for facts in standing.values() for f in facts if f.batch == batch), key=lambda f: f.seq)
    if not found:
        raise FactError(f"no standing fact is of the batch {batch!r}")
    if not dry_run:
        for f in found:
            lb.retract(f.seq, f"people facts --undo {batch}")
        _reopen(lb, batch)
    return found


# -- the address book's own file -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """What a contacts file would add: the drafts, and the cards by what became of them."""

    drafts: list[Draft]
    counts: dict[str, int]
    head: str


CARDS, NOBODY, SEVERAL, ALREADY = "cards", "nobody the record names", "of several people", "already known"


def from_contacts(lb: Logbook, path: Path) -> Reading:
    """The facts the vCards in `path` (a `.vcf`, or a folder of them) hold of people the record names."""
    if not vcards.sniff(path):
        raise FactError(f"{path} is no contacts file: a .vcf export of the address book")
    prefix = os.environ.get(DIAL_PREFIX_ENV, "").strip()
    head = str(lb.meta["head"])
    with lb.index() as idx:
        everyone = people(lb, idx)
    owners: dict[Ref, set[str]] = {}
    for person in everyone.values():
        for key in people_review._keys(person.refs, prefix, canonical=True):
            owners.setdefault(key, set()).add(person.entity)
    counts: Counter[str] = Counter()
    drafts: list[Draft] = []
    for file in [path] if path.is_file() else vcards._files(path):
        for card in vcards._cards(file):
            counts[CARDS] += 1
            refs = [
                (kind, value)
                for _g, name, _p, entered in card
                if (kind := vcards.PROPERTIES.get(name))
                and (value := vcards._normalise(kind, entered, prefix)[0])
            ]
            hit = {e for key in people_review._keys(refs, prefix) for e in owners.get(key, ())}
            if len(hit) != 1:
                counts[SEVERAL if hit else NOBODY] += 1
                continue
            person = everyone[next(iter(hit))]
            _add(drafts, counts, person, card_facts(card), CONTACTS)
    return Reading(drafts, dict(counts), head)


def _add(
    drafts: list[Draft], counts: Counter[str], person: Person, given: Mapping[str, str], basis: str
) -> None:
    """A draft per field in `given` the record does not hold from this basis yet."""
    for name, value in given.items():
        if any(f.field == name and f.basis == basis and f.value == value for f in person.facts) or any(
            d.person is person and d.field == name and d.value == value for d in drafts
        ):
            counts[ALREADY] += 1
        else:
            drafts.append(Draft(person, name, value, basis))


def from_linkedin(lb: Logbook, path: Path) -> Reading:
    """What LinkedIn's `Connections.csv` (the file, or the export's zip or folder) says of the people whose
    profile's handle the record has placed: first and last name, each its own column, company and position."""
    if not linkedin.sniff(path):
        raise FactError(f"{path} is no LinkedIn export with a Connections.csv")
    head = str(lb.meta["head"])
    with lb.index() as idx:
        everyone = people(lb, idx)
    owners = {ref: person for person in everyone.values() for ref in person.refs}
    try:
        with linkedin._Export(path) as export:
            files = export.rows(linkedin.CONNECTIONS)
    except (*linkedin.READ_ERRORS, Unreadable) as e:
        raise FactError(f"{path} could not be read ({type(e).__name__})") from None
    counts: Counter[str] = Counter()
    drafts: list[Draft] = []
    for row in (row for rows in files for row in rows):
        counts[CARDS] += 1
        slug = linkedin._slug(row.get("url", ""))
        found = None if slug is None else owners.get(("handle", f"{linkedin.NAME}:{slug}"))
        if found is None:
            counts[NOBODY] += 1
            continue
        columns = {"given": "first name", "family": "last name", "company": "company", "role": "position"}
        given = {name: " ".join(row.get(column, "").split()) for name, column in columns.items()}
        _add(drafts, counts, found, {name: value for name, value in given.items() if value}, PROFILE)
    return Reading(drafts, dict(counts), head)


def card_facts(card: list[tuple[str, str, dict[str, str], str]]) -> dict[str, str]:
    """The fields of one vCard this record keeps; what the card does not say is not there. A
    company's card gives nothing, and neither does what an old import wrote for no company (`JUNK`)."""
    kind, _label = vcards._identity(card)
    if kind != "person":
        return {}
    parts = [vcards._unescape(p).strip() for p in re.split(r"(?<!\\);", vcards._first(card, "N"))]
    parts += [""] * (5 - len(parts))
    org = vcards._unescape(re.split(r"(?<!\\);", vcards._first(card, "ORG"))[0]).strip()
    address = re.split(r"(?<!\\);", vcards._first(card, "ADR"))
    found = {
        "given": parts[1],
        "family": parts[0],
        "called": vcards._unescape(vcards._first(card, "NICKNAME")).strip(),
        "birthday": _card_birthday(card),
        "company": "" if org.casefold() in JUNK else org,
        "role": vcards._unescape(vcards._first(card, "TITLE")).strip(),
        "city": vcards._unescape(address[3]).strip() if len(address) > 3 else "",
    }
    return {name: " ".join(value.split()) for name, value in found.items() if value.strip()}


def _card_birthday(card: list[tuple[str, str, dict[str, str], str]]) -> str:
    """`BDAY` as this record writes a birthday. A phone writes a day without a year as the year 1604, and
    says so in `X-APPLE-OMIT-YEAR`; other books write `--MM-DD`."""
    for _group, name, params, value in card:
        if name != "BDAY":
            continue
        text = value.strip().split("T")[0]
        if re.fullmatch(r"\d{8}", text):
            text = f"{text[:4]}-{text[4:6]}-{text[6:]}"
        elif re.fullmatch(r"--\d{4}", text):
            text = f"--{text[2:4]}-{text[4:]}"
        omitted = params.get("X-APPLE-OMIT-YEAR")
        if (omitted and text.startswith(f"{omitted}-")) or text.startswith(("1604-", "1900-")):
            text = f"--{text[5:]}"
        return text if _is_birthday(text) else ""
    return ""


# -- the questions -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Question:
    """One question about one field of one person, answered in one tap or a few words."""

    person: Person
    field: str
    ask: str
    why: str
    opens: str
    suggestion: str | None = None  # what a plain yes says
    refuse: tuple[str, ...] = ()  # the values the answer takes out of the running
    evidence: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        """The same while the question is the same, so an answer given later still finds it."""
        text = "\n".join((self.person.entity, self.field, self.suggestion or "", *self.refuse))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "person": {"id": self.person.entity, "name": self.person.label},
            "field": self.field,
            "ask": self.ask,
            "why": self.why,
            "opens": self.opens,
            "suggestion": self.suggestion,
        }

    def kept(self) -> dict[str, Any]:
        """All of it, for the day's round: for the kept file, never for printing."""
        return {**self.to_json(), "refuse": list(self.refuse), "evidence": list(self.evidence)}

    @classmethod
    def from_kept(cls, data: Mapping[str, Any]) -> Question:
        """`KeyError` or `TypeError` for what is not one."""
        who = data["person"]
        return cls(
            Person(str(who["id"]), str(who["name"])),
            str(data["field"]),
            str(data["ask"]),
            str(data["why"]),
            str(data["opens"]),
            data["suggestion"],
            tuple(str(v) for v in data["refuse"]),
            tuple(str(v) for v in data["evidence"]),
        )


@dataclass
class Asked:
    """One question of the day's round, and what became of it."""

    question: Question
    said: str | None = None  # the answer, as it was written
    batch: str | None = None  # what takes it back
    left: bool = False  # don't know

    @property
    def open(self) -> bool:
        return self.batch is None and not self.left


@dataclass
class Round:
    """The day's questions, answered or not: at most `ROUND`, and no more until the next day."""

    day: str
    asked: list[Asked]

    @property
    def open(self) -> list[Question]:
        return [a.question for a in self.asked if a.open]

    def find(self, question_id: str) -> Asked:
        for a in self.asked:
            if a.question.id == question_id:
                return a
        raise FactError(
            f"{question_id!r} is no question of this round; `logbook people questions` lists them"
        )


WORDS = {
    "given": "first name",
    "family": "last name",
    "called": "nickname",
    "birthday": "birthday",
    "company": "company",
    "role": "role",
    "city": "city",
    "met": "first meeting",
}
FROM = {
    OWNER: "you",
    PERSON: "their own words",
    CONTACTS: "your contacts",
    PROFILE: "their LinkedIn profile",
    CALENDAR: "your calendar",
}
SAYS = {b: f"{who} {'says' if b in (PROFILE, CALENDAR) else 'say'}" for b, who in FROM.items()}
OPENS = {
    "family": "They can be found by their full name, and never be mixed up with another {name}.",
    "birthday": "Their day comes up before it is past.",
    "company": "They come up when you look for the company.",
    "city": "They come up when you plan to be there.",
}
DEFAULT_OPENS = "Their page says it once, and rightly."


def questions(lb: Logbook, most: int = ROUND) -> list[Question]:
    """The next round: at most `most`, one per person, the people heard from last first."""
    with lb.index() as idx:
        everyone = people(lb, idx)
        for seen in people_review.observed_in(lb, idx):
            if seen.entity in everyone and seen.last:
                person = everyone[seen.entity]
                person.last = max(person.last, seen.last)
        wished = wishes(idx, everyone)
    left = _left(lb.root)
    found: list[Question] = []
    for person in sorted(everyone.values(), key=lambda p: (_later(p.last), p.label.casefold())):
        if not person.last:
            continue  # nobody has heard from them: not a question for today
        asked = (q for q in _of(person, wished.get(person.entity, {})) if q.id not in left)
        first = next(asked, None)
        if first is not None:
            found.append(first)
        if len(found) >= most:
            break
    return found


def _later(day: str) -> int:
    return -int(day.replace("-", "")) if day else 0


def _of(person: Person, wished: Mapping[str, list[tuple[str, str]]]) -> Iterable[Question]:
    """What is worth asking about one person, the wrong before the missing."""
    known = person.known()
    birthday = _birthday_question(person, known["birthday"], wished)
    if birthday is not None:
        yield birthday
    for name in FIELDS:
        k = known[name]
        if name == "birthday" or not k.disputed or k.fact is None:
            continue
        other = k.others[0]
        yield Question(
            person,
            name,
            f"Is {person.label}'s {WORDS[name]} {k.value}?",
            f"{_cap(SAYS[k.fact.basis])} {k.value}, {SAYS[other.basis]} {other.value}.",
            OPENS.get(name, DEFAULT_OPENS).format(name=person.label),
            k.value,
            tuple(o.value for o in k.others),
            (k.fact.line, other.line),
        )
    alone = len(person.label.split()) == 1 and "@" not in person.label
    if known["family"].value is None and alone and people_tidy.looks(person.label) is None:
        yield Question(
            person,
            "family",
            f"What is {person.label}'s last name?",
            "No source the record has read says it.",
            OPENS["family"].format(name=person.label),
        )


def _birthday_question(
    person: Person, k: Known, wished: Mapping[str, list[tuple[str, str]]]
) -> Question | None:
    if k.settled:
        return None
    day, seen = _agreed(wished)
    stated = [f for f in (k.fact, *k.others, k.placeholder) if f is not None]
    if day and not any(_near(day, f.value) for f in stated):
        years = sorted({d[:4] for d, _line in seen})
        said = f"You wished them a happy birthday around that day in {_and(years)}."
        if stated:
            said += f" {_cap(SAYS[stated[0].basis])} {spoken(stated[0].value)}."
        return Question(
            person,
            "birthday",
            f"Is {person.label}'s birthday on {spoken(day)}?",
            said,
            OPENS["birthday"],
            day,
            tuple(f.value for f in stated),
            tuple(line for _d, line in seen),
        )
    if k.disputed and k.fact is not None:
        other = k.others[0]
        return Question(
            person,
            "birthday",
            f"Is {person.label}'s birthday on {spoken(k.fact.value)}?",
            f"{_cap(SAYS[k.fact.basis])} {spoken(k.fact.value)}, {SAYS[other.basis]} {spoken(other.value)}.",
            OPENS["birthday"],
            k.fact.value,
            tuple(o.value for o in k.others),
            (k.fact.line, other.line),
        )
    if k.fact is None and k.placeholder is not None:
        return Question(
            person,
            "birthday",
            f"Is {person.label}'s birthday really on 1 January?",
            f"{_cap(SAYS[k.placeholder.basis])} so, but services write 1 January when they know no date.",
            OPENS["birthday"],
            k.placeholder.value,
            (),
            (k.placeholder.line,),
        )
    return None


def wishes(idx: Index, everyone: Mapping[str, Person]) -> dict[str, dict[str, list[tuple[str, str]]]]:
    """The days the owner wished each person a happy birthday, in a direct chat: entity to
    `{day of the year: [(local day, line id)]}`. A hint, never a fact. Found through the search table, so
    a record without one has none."""
    if not HAS_FTS5 or idx.lb.recipients:
        return {}
    chats: dict[str, str] = {}
    refs = {ref: p.entity for p in everyone.values() for ref in p.refs}
    hits: dict[int, tuple[str, str, int]] = {}
    for word in WISH_WORDS:  # one bare word each, so each is a MATCH expression as it stands
        for seq, day, _rank, _snippet, file, offset in idx.search(
            word, 3, "", "9999-12-31", ["message"], 5000
        ):
            hits[seq] = (day, file, offset)
    found: dict[str, dict[str, list[tuple[str, str]]]] = {}
    ordered = sorted(hits.items())
    lines = idx._read([(file, offset) for _seq, (_day, file, offset) in ordered])
    for (_seq, (day, _file, _offset)), line in zip(ordered, lines, strict=True):
        payload = line.get("payload") or {}
        chat = payload.get("chat") or {}
        text = str(payload.get("text") or "")
        if not payload.get("from_me") or chat.get("type") != "direct" or len(text) > 200:
            continue
        if not WISH.search(text) or NOT_THEIRS.search(text):
            continue
        entity = chats.get(str(chat.get("id"))) or _of_chat(str(chat.get("id") or ""), refs)
        if entity is None:
            continue
        chats[str(chat.get("id"))] = entity
        found.setdefault(entity, {}).setdefault(day[5:], []).append((day, str(line["id"])))
    return found


def _of_chat(chat: str, refs: Mapping[Ref, str]) -> str | None:
    """Whose direct chat this is, by the number or the address its id is; nobody when it is neither."""
    if ("handle", chat) in refs:  # a linked-device id the record has placed
        return refs[("handle", chat)]
    ref = people_review._chat_ref(chat)
    return None if ref is None else refs.get(ref)


def _agreed(wished: Mapping[str, list[tuple[str, str]]]) -> tuple[str | None, list[tuple[str, str]]]:
    """The day most of the wishes fall on, a day either side of midnight aside, as `--MM-DD`, when they
    are from `WISH_YEARS` years or more."""
    best: tuple[int, int, str] | None = None
    for day, seen in sorted(wished.items()):
        near = [x for other, more in wished.items() if _near(f"--{day}", f"--{other}") for x in more]
        years = len({d[:4] for d, _line in near})
        if best is None or (years, len(seen)) > best[:2]:
            best = (years, len(seen), day)
    if best is None or best[0] < WISH_YEARS:
        return None, []
    day = f"--{best[2]}"
    return day, sorted(x for other, more in wished.items() if _near(day, f"--{other}") for x in more)


def _near(a: str, b: str) -> bool:
    """Whether two birthdays are at most a day apart in the year: a chat's clock is not the friend's."""
    one, two = (date.fromisoformat(f"2000-{x[-5:]}") for x in (a, b))
    apart = abs(one - two)
    return min(apart, timedelta(days=366) - apart) <= timedelta(days=1)


def round_today(lb: Logbook, now: datetime | None = None) -> Round:
    """The day's round: the kept one, or, asked for the first time that day, the questions of now."""
    day = day_start.of(lb.meta).today(now or datetime.now(UTC)).isoformat()
    held = kept.load(kept.path(lb, ROUND_FILE))
    if held is not None and held.get("version") == ROUND_VERSION and held.get("day") == day:
        try:
            return Round(
                day,
                [
                    Asked(Question.from_kept(a["question"]), a["said"], a["batch"], bool(a["left"]))
                    for a in held["asked"]
                ],
            )
        except (KeyError, TypeError):
            pass  # not a round as this code writes one: read again
    found = Round(day, [Asked(q) for q in questions(lb)])
    _keep_round(lb, found)
    return found


def _keep_round(lb: Logbook, found: Round) -> None:
    asked = [
        {"question": a.question.kept(), "said": a.said, "batch": a.batch, "left": a.left} for a in found.asked
    ]
    kept.save(kept.path(lb, ROUND_FILE), {"version": ROUND_VERSION, "day": found.day, "asked": asked})


def _reopen(lb: Logbook, batch: str) -> None:
    """The question a batch answered, asked again when it is of the round being kept."""
    held = kept.load(kept.path(lb, ROUND_FILE))
    if held is None or not any(a.get("batch") == batch for a in held.get("asked") or []):
        return
    for a in held["asked"]:
        if a.get("batch") == batch:
            a["said"], a["batch"] = None, None
    kept.save(kept.path(lb, ROUND_FILE), held)


def answer(
    lb: Logbook, question_id: str, value: str | None = None, now: datetime | None = None
) -> tuple[Question, str, list[Line]]:
    """The owner's answer to a question of the day's round: `value`, or what it suggested when None.
    Writes the answer and a `not` for each value it takes out of the running, one batch. An answer given
    again to the same question is the owner's last word: a line of its own, over the first."""
    found = round_today(lb, now)
    asked = found.find(question_id)
    q = asked.question
    said = (value if value is not None else q.suggestion or "").strip()
    if not said:
        raise FactError(f"{q.ask} has nothing to say yes to; give the answer")
    if len(said) > SAID_MAX:
        raise FactError(f"an answer is at most {SAID_MAX} characters")
    if q.field == "birthday":
        said = parse_birthday(said)
    with lb.index() as idx:
        person = people(lb, idx).get(q.person.entity)
    if person is None:
        raise FactError(f"the record no longer names {q.person.label} by that id: merged with somebody since")
    batch = f"answer-{uuid7()}"
    drafts = [Draft(person, q.field, said, OWNER, IS, q.evidence)]
    wrong = [*q.refuse, *([q.suggestion] if q.suggestion else []), *([asked.said] if asked.said else [])]
    for text in dict.fromkeys(wrong):
        if not same(q.field, text, said):
            drafts.append(Draft(person, q.field, text, OWNER, NOT, q.evidence))
    lines = write(lb, drafts, batch, str(lb.meta["head"]))
    asked.said, asked.batch, asked.left = said, batch, False
    _keep_round(lb, found)
    return q, batch, lines


def leave(lb: Logbook, question_id: str, now: datetime | None = None) -> Question:
    """`don't know`: nothing is written to the record, and the question is not asked again."""
    found = round_today(lb, now)
    asked = found.find(question_id)
    if not asked.open:
        raise FactError(
            f"{asked.question.ask} is answered already; `people facts --undo` takes an answer back"
        )
    path = lb.root / STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"left": sorted({*_left(lb.root), asked.question.id})}, indent=2) + "\n"
    path.write_bytes(body.encode("utf-8"))
    asked.left = True
    _keep_round(lb, found)
    return asked.question


def shown(name: str, value: str) -> str:
    """A value in words: a birthday as `12 March`, anything else as it is."""
    return spoken(value) if name == "birthday" and _is_birthday(value) else value


def birthdays(everyone: Mapping[str, Person], tiers: Sequence[int] | None = None) -> dict[str, str]:
    """The birthday each person's facts decide, for the readers that show one; through the gate `tiers`,
    only a person every fact of whom it reads."""
    found = {}
    for entity, person in everyone.items():
        said = [f for f in person.facts if f.field == "birthday"]
        if said and (tiers is None or all(f.tier in {int(t) for t in tiers} for f in said)):
            known = decide(person.facts, "birthday")
            if known.value is not None:
                found[entity] = known.value
    return found


def with_birthdays(report: people_reader.Report, found: Mapping[str, str]) -> people_reader.Report:
    """`report` with the birthdays the facts decide in place of the ones its resolution lines carry; the
    report itself, which other pages read, is left as it was."""
    if not any(entity in found for entity in report.known):
        return report
    known = {e: replace(p, birthday=found.get(e, p.birthday)) for e, p in report.known.items()}
    return replace(report, known=known, people=[known.get(p.entity, p) for p in report.people])


def _left(root: Path) -> set[str]:
    try:
        found = json.loads((root / STATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    left = found.get("left") if isinstance(found, dict) else None
    return {x for x in left if isinstance(x, str)} if isinstance(left, list) else set()


MONTHS = (
    "January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
    "November", "December",
)  # fmt: skip


def parse_birthday(text: str) -> str:
    """`1985-03-12`, `--03-12`, `03-12`, `12 March` or `12 March 1985`, as the record writes it."""
    text = " ".join(text.replace(",", " ").replace(".", " ").split())
    if re.fullmatch(r"\d{2}-\d{2}", text):
        text = f"--{text}"
    words = re.fullmatch(r"(\d{1,2}) ([A-Za-z]+)(?: (\d{4}))?", text)
    if words:
        month = [m for m in MONTHS if len(words[2]) >= 3 and m.casefold().startswith(words[2].casefold())]
        if len(month) == 1:
            text = f"{words[3] or '-'}-{MONTHS.index(month[0]) + 1:02d}-{int(words[1]):02d}"
    if not _is_birthday(text):
        raise FactError(f"{text!r} is no birthday; write 12 March, or 1985-03-12")
    return text


def spoken(birthday: str) -> str:
    """`12 March 1985`, or `12 March` without its year."""
    year, month, day = birthday[:-6], int(birthday[-5:-3]), int(birthday[-2:])
    return f"{day} {MONTHS[month - 1]}" + (f" {year}" if year.isdigit() else "")


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _and(words: Sequence[str]) -> str:
    return " and ".join(([", ".join(words[:-1])] if words[:-1] else []) + list(words[-1:]))
