"""A profile on a service is its own identifier: two people of one name on LinkedIn are two observed people,
and a name alone never joins a profile to somebody. Nobody here exists (`review_people.py`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from review_people import PEOPLE, review_record

from logbook.contrib import people_review, people_tidy, review_rules
from logbook.core.store import Logbook

PER = PEOPLE[3]
ONE = ("handle", "linkedin:per-hansen-1")
OTHER = ("handle", "linkedin:per-hansen-2")


def direct(ref: tuple[str, str], name: str, at: str, source: str = "linkedin") -> dict[str, Any]:
    payload = {
        "schema": "message/v1",
        "raw_id": f"{source}-{ref[1]}-{at}",
        "chat": {"id": f"{source}:{ref[1]}", "type": "direct", "name": name},
        "from_me": False,
        "text": "Hei",
        "sender": {"kind": ref[0], "value": ref[1], "name": name},
    }
    return {"at": at, "source": source, "kind": "message", "tier": 2, "payload": payload}


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    return review_record(tmp_path, monkeypatch)


def test_two_profiles_of_one_name_are_two_observed_people(lb: Logbook) -> None:
    lb.append_many(
        [
            direct(ONE, "Per Hansen", "2026-06-20T10:00:00Z"),
            direct(OTHER, "Per Hansen", "2026-06-20T11:00:00Z"),
        ]
    )
    keys = {o.key for o in people_review.observed(lb)}
    assert {ONE, OTHER} <= keys and ("name", "hansen per") not in keys


def test_a_name_alone_never_joins_a_profile_to_somebody(lb: Logbook) -> None:
    lb.append_many([direct(ONE, "Per Hansen", "2026-06-20T10:00:00Z")])
    report = people_review.read(lb)
    (p,) = [p for p in report.proposals if p.observed.key == ONE]
    assert p.canonical is not None and p.canonical.entity == PER["id"]
    (v,) = [v for v in people_review.by_rules(lb, report).verdicts if v.proposal is p]
    assert (v.decision, v.rule) == (review_rules.OWNER_DECISION, "profile")


@pytest.mark.parametrize(
    "handle",
    [
        "instagram:per.hansen",
        "telegram:perh",
        "@instagramgo_17000000001:beeper.local",
        "@telegram_170000001:beeper.local",
    ],
)
def test_the_services_a_person_is_known_on(handle: str) -> None:
    seen = people_review.Seen((("handle", handle),), "Per Hansen")
    assert people_review.key_of(seen, "44") == ("handle", handle)


@pytest.mark.parametrize("handle", ["linkedin:", "@", "chat:42", "per", "447700900103@s.whatsapp.net"])
def test_what_names_no_profile_is_no_handle_key(handle: str) -> None:
    key = people_review.key_of(people_review.Seen((("handle", handle),), "Per Hansen"), "44")
    assert key is not None and key[0] != "handle"


def connect(ref: tuple[str, str], name: str, action: str = "connect", **extra: str) -> dict[str, Any]:
    payload = {
        "schema": "social/v1",
        "raw_id": f"{action}:2024-03-14:{ref[1]}",
        "network": "linkedin",
        "action": action,
        "counterpart": {"kind": ref[0], "value": ref[1]},
        "extra": {"name": name, **extra},
    }
    return {
        "at": "2024-03-13T23:00:00Z",
        "source": "linkedin",
        "kind": "social",
        "tier": 2,
        "payload": payload,
    }


def test_a_connection_is_proposed_to_the_person_of_its_name_and_left_to_the_owner(lb: Logbook) -> None:
    lb.append_many(
        [connect(ONE, "Per Hansen", company="Nordmann Verft"), connect(OTHER, "Per Hansen", "follow")]
    )
    report = people_review.read(lb)
    assert {o.key for o in report.unplaced} >= {ONE}
    assert OTHER not in {o.key for o in people_review.observed(lb)}
    (v,) = [v for v in people_review.by_rules(lb, report).verdicts if v.proposal.observed.key == ONE]
    assert (v.decision, v.rule) == (review_rules.OWNER_DECISION, "profile")


def test_a_connection_that_shows_its_address_is_known_by_it(lb: Logbook) -> None:
    lb.append_many([connect(ONE, "Per Hansen", email=PER["email"])])
    (o,) = [o for o in people_review.observed(lb) if o.key == ("email", PER["email"])]
    assert ONE in o.identifiers and o.entity == PER["id"]


def test_the_owners_own_bridge_id_never_makes_everybody_the_owner() -> None:
    owner = review_rules.OwnerKeys(handles=frozenset({review_rules._bare("@ines:beeper.com")}))
    assert owner.handles == {"ines"} and owner.holds_ref(("handle", "@ines:beeper.com"))
    assert not owner.holds_ref(("handle", "@instagramgo_17000000001:beeper.com"))


def test_accepting_a_profile_joins_it_and_detach_takes_it_back(lb: Logbook) -> None:
    lb.append_many([direct(ONE, "Per Hansen", "2026-06-20T10:00:00Z")])
    report = people_review.read(lb)
    (p,) = [p for p in report.proposals if p.observed.key == ONE]
    people_review.accept(lb, report, [p])
    assert next(o for o in people_review.observed(lb) if o.key == ONE).entity == PER["id"]
    people_tidy.detach(lb, "handle:linkedin:per-hansen-1")
    assert next(o for o in people_review.observed(lb) if o.key == ONE).entity is None
