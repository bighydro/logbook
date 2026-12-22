"""Keeping the people tidy — `people review --create-above`, the birthdays of `--from-google`, `people
detach` and `people tidy`. Every write is a line through `Logbook.append` (or `Logbook.retract`); nothing
is deleted, and every line can be retracted.

- **New people by a rule** (`create_above`): an observed person nobody proposes anything for, who shows a
  name, has an identifier a resolution line can carry, is no service, role mailbox or owner, and was seen
  on at least DAYS days since 1 January of YEAR, becomes a person: one `resolution/v1` per identifier as
  the lines wrote it, a new entity, the name shown most as its label, `method` `owner`, `source`
  `manual`, `extra.created_by` the rule. A random sample of twenty (seeded by the head, so the same run
  shows the same twenty) is printed for the owner to check.
- **Birthdays** (`birthdays`): a Google contact with a birthday that holds an address or a number of
  exactly one canonical person who has no birthday yet gives them one: one `resolution/v1` for that
  person's own ref, the line standing for it restated with `extra.birthday`, superseding it (docs/
  people.md, *Birthday*).
- **Detach** (`detach`): one retraction of the line standing for an identifier (RFC 0003), so a placement
  or an alias `people review` or `people merge` wrote is undone; the line it superseded stands again. An
  identifier no line places and a no refuses for somebody has that refusal retracted instead. A rule
  never decides that pair again (`review_rules`, `detached`).
- **Undo what the rules wrote** (`undo_auto`): every standing line since a day that names the rule that
  wrote it (`extra.rule`), a placement or a refusal, retracted; the owner's own lines name none and stand.
- **Tidy** (`tidy`): the canonical people that look like organisations, boats or places, the ones named
  only by their id with a name their identifiers give, and the ones holding an identifier of the owner's.
  `--move` makes an organisation one (a `company` resolution per ref, RFC 0006); `--name` names the
  nameless (their minting line restated with the label)."""

from __future__ import annotations

import random
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from ..core import day_start, resolve
from ..core.chain import Line
from ..core.resolve import Identity, Ref
from ..core.store import Logbook, now_utc, retractions, uuid7
from . import google_contacts, people_merge, review_rules
from .people_review import DIFFERENT, NAMED_TIER, Canonical, Observed, Report, _keys
from .people_review import KIND as REVIEW_KIND

SAMPLE = 20
SOURCE, METHOD, SCHEMA = people_merge.SOURCE, people_merge.METHOD, people_merge.SCHEMA
ORG, BOAT, PLACE, NAMELESS, OWNS = "organisation", "boat", "place", "named by id only", "holds yours"
ORG_WORDS = frozenset(
    {
        "ag", "gmbh", "ltd", "limited", "inc", "llc", "as", "asa", "sa", "sarl", "bv", "nv", "ab", "oy",
        "plc",
        "co", "corp", "company", "club", "team", "support", "service", "services", "hotel", "restaurant",
        "bank", "shop", "store", "office", "group", "association", "verein", "foundation", "stiftung",
        "school", "university", "clinic", "praxis", "agency", "studio", "kommune", "council", "airline",
        "airlines", "insurance", "versicherung",
    }
)  # fmt: skip
BOAT_WORDS = frozenset({"sy", "s/y", "my", "m/y", "yacht", "boat", "sailing", "catamaran"})
PLACE_WORDS = frozenset(
    {
        "marina",
        "harbour",
        "harbor",
        "hafen",
        "havn",
        "port",
        "airport",
        "station",
        "camping",
        "lodge",
        "hut",
        "hytte",
    }
)


class TidyError(ValueError):
    """An identifier, a name or an id the record cannot act on; nothing was written."""


# -- new people by a rule ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Created:
    observed: Observed
    entity: str
    lines: list[Line]


def create_candidates(
    report: Report, days: int, year: str, rules: review_rules.Rules, owner: review_rules.OwnerKeys
) -> list[Observed]:
    """The observed people `--create-above DAYS --since YEAR` would make people of, in key order."""
    if not re.fullmatch(r"\d{4}", year):
        raise TidyError(f"not a year (YYYY): {year!r}")
    if days < 1:
        raise TidyError("--create-above takes a whole number of days, 1 or more")
    proposed = {p.observed.key for p in report.proposals}
    since = f"{year}-01-01"
    found = []
    for o in report.unplaced:
        if o.key in proposed or not o.writable or not o.labels or o.name == o.key[1]:
            continue
        emails = review_rules.addresses(o)
        if any(review_rules.is_service(e, rules) or review_rules.is_role(e, rules) for e in emails):
            continue
        if owner.holds(o):
            continue
        if sum(1 for d in o.days if d >= since) >= days:
            found.append(o)
    return sorted(found, key=lambda o: o.key)


def sample(found: Sequence[Observed], head: str, n: int = SAMPLE) -> list[Observed]:
    """A random sample of `n`, the same for the same head."""
    return sorted(
        random.Random(head).sample(list(found), min(n, len(found))), key=lambda o: o.name.casefold()
    )


def create(lb: Logbook, report: Report, found: Sequence[Observed], days: int, year: str) -> list[Created]:
    at = now_utc()
    out = []
    for o in found:
        entity = uuid7()
        lines = []
        for ref in o.writable:
            own = report.standing.get(ref)
            payload: dict[str, Any] = {
                "schema": SCHEMA,
                "ref": {"kind": ref[0], "value": ref[1]},
                "entity": {"type": "person", "id": entity, "registry": "logbook"},
                "label": o.name,
                "method": METHOD,
                "evidence": list(o.samples),
                "logbook_head": report.head,
                "raw_id": f"create:{o.key[0]}:{o.key[1]}:{ref[0]}:{ref[1]}",
                "extra": {"created_by": f"people review --create-above {days} --since {year}"},
            }
            if own is not None:
                payload["supersedes"] = str(own["id"])
            lines.append(
                lb.append(
                    at=at, source=SOURCE, kind="resolution", tier=max(o.tier, NAMED_TIER), payload=payload
                )
            )
        out.append(Created(o, entity, lines))
    return out


# -- birthdays -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Birthday:
    canonical: Canonical
    birthday: str
    ref: Ref
    line: Line  # the line standing for `ref`, which the new one restates


def birthdays(report: Report, prefix: str = "") -> list[Birthday]:
    """The birthdays the owner's Google contacts give canonical people who have none yet: a contact that
    holds an identifier of exactly one of them. Empty without `--from-google`."""
    if report.book is None:
        return []
    owners: dict[Ref, set[str]] = {}
    for entity, c in report.canonicals.items():
        for key in _keys(c.refs, prefix, canonical=True):
            owners.setdefault(key, set()).add(entity)
    has = _with_birthday(report.standing)
    found: dict[str, Birthday] = {}
    for contact in report.book.contacts:
        if contact.birthday is None:
            continue
        hit = {e for key in google_contacts.keys(contact, prefix) for e in owners.get(key, ())}
        if len(hit) != 1:
            continue
        entity = next(iter(hit))
        c = report.canonicals[entity]
        if entity in has or entity in found or c.candidate is None:
            continue
        try:
            target = people_merge._target(c.candidate)
        except people_merge.MergeError:
            continue
        found[entity] = Birthday(c, contact.birthday, target, c.candidate.lines[target])
    return sorted(found.values(), key=lambda b: b.canonical.label.casefold())


def _with_birthday(standing: Mapping[Ref, Line]) -> set[str]:
    out = set()
    for line in standing.values():
        payload = line.get("payload") or {}
        extra, entity = payload.get("extra"), payload.get("entity")
        if isinstance(extra, dict) and extra.get("birthday") and isinstance(entity, dict):
            out.add(str(entity.get("id")))
    return out


def write_birthdays(lb: Logbook, report: Report, found: Sequence[Birthday]) -> list[Line]:
    at = now_utc()
    lines = []
    for b in found:
        old = b.line.get("payload") or {}
        extra = dict(old["extra"]) if isinstance(old.get("extra"), dict) else {}
        extra.update({"birthday": b.birthday, "birthday_from": google_contacts.CONTACTS})
        payload: dict[str, Any] = {
            "schema": SCHEMA,
            "ref": {"kind": b.ref[0], "value": b.ref[1]},
            "entity": old["entity"],
            "label": b.canonical.label,
            "method": METHOD,
            "evidence": [str(b.line["id"])],
            "supersedes": str(b.line["id"]),
            "logbook_head": report.head,
            "raw_id": f"birthday:{b.ref[0]}:{b.ref[1]}",
            "extra": extra,
        }
        tier = max(int(b.line.get("tier", 0)), NAMED_TIER)
        lines.append(lb.append(at=at, source=SOURCE, kind="resolution", tier=tier, payload=payload))
    return lines


# -- detach --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Detached:
    ref: Ref
    label: str
    retraction: Line
    back: str | None  # who the identifier resolves to now, when an older line stands again
    was: str = "placed"  # or `refused`: a no taken back


def parse_ref(text: str) -> Ref:
    """An identifier as a person's page takes one: `kind:value`, an address, a `+` number."""
    text = text.strip()
    if not text:
        raise TidyError("say the identifier: an address, a +number or kind:value")
    if "@" in text and ":" not in text.split("@")[0]:
        return ("email", text)
    if re.fullmatch(r"\+\d{6,15}", text):
        return ("phone", text)
    kind, sep, value = text.partition(":")
    if sep and kind in ("email", "phone", "handle", "provider_id") and value:
        return (kind, value)
    raise TidyError(f"{text!r} is no identifier: an address, a +number or kind:value")


def _lines(lb: Logbook) -> tuple[list[Line], dict[Ref, Line], dict[Ref, Identity]]:
    with lb.index() as idx:
        lines = [*idx.retractions(), *idx.resolutions()]
    return lines, resolve.standing(lines), resolve.identities_from(lines)


def detach(lb: Logbook, text: str, from_name: str | None = None) -> Detached:
    """Retract the line standing for the identifier. `from_name` (a label or an entity id) must be who
    it resolves to now; `TidyError` when it is not, or when no line stands for the identifier."""
    ref = parse_ref(text)
    _all, standing, identities = _lines(lb)
    line = standing.get(ref)
    if line is None and ref[0] == "email":
        found = [r for r in standing if r[0] == "email" and r[1].casefold() == ref[1].casefold()]
        if len(found) == 1:
            ref, line = found[0], standing[found[0]]
    if line is None:
        return _take_back_refusal(lb, text, ref, from_name)
    who = identities.get(ref)
    label = (who.label if who is not None else None) or str((line.get("payload") or {}).get("label") or "")
    if from_name is not None:
        wanted = from_name.strip().casefold()
        if who is None or wanted not in {(who.label or "").casefold(), (who.entity or "").casefold()}:
            raise TidyError(f"{text} is {label or 'nobody'}'s, not {from_name}'s; nothing written")
    retraction = lb.retract(int(line["seq"]), f"people detach {ref[0]}:{ref[1]} from {label or 'nobody'}")
    _after, _standing, now = _lines(lb)
    back = now.get(ref)
    return Detached(ref, label, retraction, back.label if back is not None and back.entity else None)


def _take_back_refusal(lb: Logbook, text: str, ref: Ref, from_name: str | None) -> Detached:
    """Retract the standing no that says the identifier is not somebody's. With several, `from_name` (a
    label or an entity id) says whose; `TidyError` when it does not, or when there is none."""
    with lb.index() as idx:
        gone = retracted_ids(idx.retractions())
        reviews = [line for line in idx.by_kind(REVIEW_KIND) if str(line["id"]) not in gone]
    found: list[tuple[str, str, Line]] = []
    for line in reviews:
        payload = line.get("payload") or {}
        entity = payload.get("entity")
        if payload.get("verdict") != DIFFERENT or not isinstance(entity, dict):
            continue
        if entity.get("type") == "person" and ref in _refused(payload):
            found.append((str(entity.get("id")), str(payload.get("label") or entity.get("id")), line))
    if not found:
        raise TidyError(f"no line places {text}; `logbook people {text}` says who it is, if anyone")
    if from_name is not None:
        wanted = from_name.strip().casefold()
        found = [f for f in found if wanted in (f[0].casefold(), f[1].casefold())]
        if not found:
            raise TidyError(f"{text} was not refused for {from_name}; nothing written")
    if len(found) > 1:
        whose = ", ".join(f"{label} ({entity})" for entity, label, _line in found)
        raise TidyError(f"{text} was refused for {whose}; say whose with --from, by name or id")
    _entity, label, line = found[0]
    reason = f"people detach {ref[0]}:{ref[1]}: not refused for {label}"
    return Detached(ref, label, lb.retract(int(line["seq"]), reason), None, "refused")


def _refused(payload: Mapping[str, Any]) -> set[Ref]:
    """The identifiers an `entity-review/v1` line speaks of, an address case aside as well."""
    listed = payload.get("refs")
    refs = [payload.get("ref"), *(listed if isinstance(listed, list) else [])]
    found = {(str(r.get("kind")), str(r.get("value"))) for r in refs if isinstance(r, dict)}
    return found | {(k, v.casefold()) for k, v in found if k == "email"}


# -- undo what the rules wrote -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Undone:
    """What `--undo-auto` takes back: the standing lines the rules wrote since the day, how many pairs
    they placed and how many they refused, and the retractions written (none with --dry-run)."""

    lines: list[Line]
    placements: int
    refusals: int
    retractions: list[Line]


def undo_auto(lb: Logbook, since: str, dry_run: bool = False) -> Undone:
    """Retract every standing line a rule wrote (`extra.rule`) on or after `since`, a day of the record's
    clock. The owner's own lines, `--create-above`'s and `people merge`'s name no rule and are not read.
    `TidyError` for no day, before anything is written."""
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
            raise ValueError(since)
        date.fromisoformat(since)
    except ValueError:
        raise TidyError(f"not a day (YYYY-MM-DD): {since!r}") from None
    days = day_start.of(lb.meta)
    with lb.index() as idx:
        gone = retracted_ids(idx.retractions())
        written = [*idx.resolutions(), *idx.by_kind(REVIEW_KIND)]
    found: list[Line] = []
    pairs: dict[str, set[str]] = {"resolution": set(), REVIEW_KIND: set()}
    for line in sorted(written, key=lambda x: int(x["seq"])):
        extra = (line.get("payload") or {}).get("extra")
        if str(line["id"]) in gone or not isinstance(extra, dict) or not extra.get("rule"):
            continue
        if days.day_of(str(line["at"])) < since:
            continue
        found.append(line)
        pairs[str(line["kind"])].add(str(extra.get("review")))
    reason = f"people review --undo-auto --since {since}"
    retracted = [] if dry_run else [lb.retract(int(line["seq"]), reason) for line in found]
    return Undone(found, len(pairs["resolution"]), len(pairs[REVIEW_KIND]), retracted)


# -- tidy ----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Untidy:
    entity: str
    label: str
    kind: str  # ORG, BOAT, PLACE, NAMELESS, OWNS
    why: str
    name: str | None = None  # for NAMELESS: the name the identifiers give

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.entity,
            "name": self.label,
            "kind": self.kind,
            "why": self.why,
            "proposed_name": self.name,
        }


def looks(label: str) -> tuple[str, str] | None:
    """(kind, the word that says so) for a label that reads as an organisation, a boat or a place."""
    words = label.casefold().replace(",", " ").split()
    for word in words:
        bare = word.strip(".()")
        if bare in BOAT_WORDS:
            return BOAT, word
        if bare in PLACE_WORDS:
            return PLACE, word
        if bare in ORG_WORDS:
            return ORG, word
    return None


def name_from(entity: str, refs: Iterable[Ref], observed: Iterable[Observed]) -> str | None:
    """A name for a person named only by id: the name shown most by the observed people placed with them,
    else an address whose local part is two words (`liv.berg` → `Liv Berg`)."""
    shown: Counter[str] = Counter()
    for o in observed:
        if o.entity == entity:
            for label, n in o.labels.items():
                if label != o.key[1] and not label.startswith("+"):
                    shown[label] += n
    if shown:
        return shown.most_common(1)[0][0]
    for kind, value in refs:
        parts = review_rules._local_tokens(value) if kind in ("email", "handle") else None
        if parts is None:
            continue
        pieces = [p for p in parts[2] if p.isalpha() and len(p) > 1]
        if len(pieces) == 2:
            return " ".join(p.capitalize() for p in pieces)
    return None


def tidy(
    lb: Logbook, owner: review_rules.OwnerKeys, owner_ids: frozenset[str], observed: Sequence[Observed] = ()
) -> list[Untidy]:
    """Every canonical person to look at again, by kind, then name. `owner_ids` are the owner's own
    entities (`present.Owner.entities`), never listed."""
    _all, standing, identities = _lines(lb)
    candidates = people_merge.candidates_from(standing, identities, frozenset())
    found = []
    for c in candidates.values():
        mine = [ref for ref in c.refs if owner.holds_ref(ref)]
        if mine and c.entity not in owner_ids:
            refs = ", ".join(f"{k}:{v}" for k, v in mine)
            found.append(Untidy(c.entity, c.label, OWNS, f"holds {refs}; `people detach` it"))
            continue
        if c.entity in owner_ids:
            continue
        if c.label == c.entity:
            name = name_from(c.entity, c.refs, observed)
            found.append(
                Untidy(
                    c.entity,
                    c.label,
                    NAMELESS,
                    "no name" + (f"; its identifiers say {name}" if name else ""),
                    name,
                )
            )
            continue
        seen = looks(c.label)
        if seen is not None:
            found.append(Untidy(c.entity, c.label, seen[0], f"the word {seen[1]!r}"))
    order = {k: n for n, k in enumerate((OWNS, NAMELESS, ORG, BOAT, PLACE))}
    return sorted(found, key=lambda u: (order[u.kind], u.label.casefold()))


def check_move(untidy: Sequence[Untidy], ids: Sequence[str]) -> None:
    """`TidyError` on an id `people tidy` does not list as an organisation."""
    by_id = {u.entity: u for u in untidy}
    for id_ in ids:
        u = by_id.get(id_)
        if u is None:
            raise TidyError(f"{id_} is not in `people tidy`'s list")
        if u.kind != ORG:
            raise TidyError(
                f"{u.label} looks like a {u.kind}: no resolution type names one yet; add it to"
                " assets.json or places.json, and it stays a person until then"
            )


def move(lb: Logbook, untidy: Sequence[Untidy], ids: Sequence[str]) -> list[Line]:
    """Make organisations of the listed entries `ids` names: per ref whose own line names the person, one
    `company` resolution line for one new org (RFC 0006), superseding it. `TidyError` before the first
    line on an id the list does not hold as an organisation."""
    check_move(untidy, ids)
    by_id = {u.entity: u for u in untidy}
    _all, standing, identities = _lines(lb)
    head = str(lb.meta["head"])
    at = now_utc()
    lines = []
    for id_ in dict.fromkeys(ids):
        org = uuid7()
        for ref, who in sorted(identities.items(), key=lambda item: int(standing[item[0]]["seq"])):
            own = standing[ref]
            if who.entity != id_ or "entity" not in (own.get("payload") or {}):
                continue
            payload = {
                "schema": SCHEMA,
                "ref": {"kind": ref[0], "value": ref[1]},
                "entity": {"type": "company", "id": org, "registry": "logbook"},
                "label": by_id[id_].label,
                "method": METHOD,
                "evidence": [str(own["id"])],
                "supersedes": str(own["id"]),
                "logbook_head": head,
                "raw_id": f"tidy:{id_}:{ref[0]}:{ref[1]}",
                "extra": {"tidy": ORG, "was": id_},
            }
            lines.append(
                lb.append(
                    at=at, source=SOURCE, kind="resolution", tier=int(own.get("tier", 2)), payload=payload
                )
            )
    return lines


def name(lb: Logbook, untidy: Sequence[Untidy]) -> list[Line]:
    """Give every nameless entry with a proposed name that name: its minting line restated with the label."""
    _all, standing, identities = _lines(lb)
    head = str(lb.meta["head"])
    at = now_utc()
    lines = []
    for u in untidy:
        if u.kind != NAMELESS or not u.name:
            continue
        own = sorted(
            (
                (ref, standing[ref])
                for ref, who in identities.items()
                if who.entity == u.entity and "entity" in (standing[ref].get("payload") or {})
            ),
            key=lambda item: int(item[1]["seq"]),
        )
        for ref, line in own:  # every line of theirs: the label is the first standing line's
            old = line.get("payload") or {}
            extra = dict(old["extra"]) if isinstance(old.get("extra"), dict) else {}
            payload = {
                "schema": SCHEMA,
                "ref": {"kind": ref[0], "value": ref[1]},
                "entity": old["entity"],
                "label": u.name,
                "method": METHOD,
                "evidence": [str(line["id"])],
                "supersedes": str(line["id"]),
                "logbook_head": head,
                "raw_id": f"name:{ref[0]}:{ref[1]}",
                "extra": {**extra, "named_from": "identifiers"},
            }
            tier = int(line.get("tier", 2))
            lines.append(lb.append(at=at, source=SOURCE, kind="resolution", tier=tier, payload=payload))
    return lines


def retracted_ids(lines: Iterable[Line]) -> frozenset[str]:
    return frozenset(retractions(lines))
