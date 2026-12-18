"""On top of `people review --auto` (test_people_review_rules.py): the service senders and relays a
person's name is shown by, the owner's plus-aliases, the evidence that lets a middle name, an address
that spells a name and a work address be proposed at all, the `work-address` class, what is no person,
`--create-above`, the birthdays of `--from-google`, `people detach` and `people tidy`. The fixture
(`rules_people.py`) holds one case per rule. Nobody here exists."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from rules_people import (
    EVA_A,
    EVA_B,
    FAMILY,
    INITIAL,
    JORG,
    MAREN,
    MIDDLE,
    NEW,
    NEW_FEW,
    NOBODY,
    PLUS,
    REGATTA,
    ROLE,
    SAME_NAME,
    SPELLS,
    TWICE,
    WORK,
    rules_record,
)

from logbook import cli
from logbook.contrib import people_review, review_rules
from logbook.core import resolve
from logbook.core.store import Logbook


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    cli.main([*args])
    return capsys.readouterr().out


def _json(capsys: pytest.CaptureFixture[str], *args: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_run(capsys, *args, "--json"))
    return data


def _count(lb: Logbook) -> int:
    with lb.index() as idx:
        return len([*idx.retractions(), *idx.resolutions(), *idx.by_kind("entity-review")])


def _resolves(lb: Logbook, ref: tuple[str, str]) -> str | None:
    with lb.index() as idx:
        identities = resolve.identities_from([*idx.retractions(), *idx.resolutions()])
    who = identities.get(ref)
    return who.entity if who is not None else None


def _verdicts(lb: Logbook) -> dict[tuple[str, str], tuple[str, str]]:
    """(observed key value, canonical label) → (decision, rule)."""
    report = people_review.read(lb)
    decided = people_review.by_rules(lb, report)
    return {(v.proposal.observed.key[1], v.proposal.label): (v.decision, v.rule) for v in decided.verdicts}


# -- addresses -----------------------------------------------------------------------------------------------


def test_relays_and_notifiers_are_service_senders() -> None:
    rules = review_rules.parse(review_rules.DEFAULT, Path("policy/review.json"))
    for address in (
        "jira@tools.example.org",
        "notify@x.example.org",
        "invite@x.example.org",
        "reply+abc123@x.example.org",
        "hello@news.hubspot.example.org",
        "anna@writer.substack.com",
        "orders@e-junkie.com",
    ):
        assert review_rules.is_service(address, rules), address
    assert not review_rules.is_service("liv.berg@x.example.org", rules)


def test_a_work_address_is_the_first_name_at_the_domain_of_another_address() -> None:
    refs = [("email", "liv.berg@firma.example.org")]
    assert (
        review_rules.work_address("liv@firma.example.org", refs, "Liv Berg") == "liv.berg@firma.example.org"
    )
    assert review_rules.work_address("liv@other.example.org", refs, "Liv Berg") is None, "another domain"
    assert review_rules.work_address("office@firma.example.org", refs, "Liv Berg") is None
    public = [("email", "liv.berg@gmail.com")]
    assert review_rules.work_address("liv@gmail.com", public, "Liv Berg") is None, "never a public domain"


def test_an_owner_plus_alias_is_the_owner() -> None:
    keys = review_rules.OwnerKeys(emails=frozenset({"ines.nordmann@example.org"}))
    assert keys.holds_ref(("email", "Ines.Nordmann+shop@example.org"))
    assert not keys.holds_ref(("email", "ines.nordmann.shop@example.org"))


# -- the queue -----------------------------------------------------------------------------------------------


def test_each_case_is_proposed_and_decided(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    v = _verdicts(lb)
    assert v[(SAME_NAME[0], JORG[1])] == ("yes", "same-name")
    assert v[("l.b@mail.example.org", "Liv Berg")] == ("yes", "surname-first")
    assert v[(MIDDLE[0], "Per Hansen")] == ("yes", "middle-name"), "proposed by its middle name"
    assert v[(SPELLS[0], "Astrid Bakke")] == ("yes", "email-spells-name"), "proposed with no name shown"
    assert v[(WORK[0], MAREN[1])] == ("yes", "work-address")
    assert v[(ROLE[0], MAREN[1])] == ("no", "role-mailbox")
    assert v[(FAMILY[0], "Kari Nordmann")] == ("no", "address-for-several")
    assert v[(TWICE[0], "Eva Lund")] == ("for you", "ambiguous"), "set aside while Eva exists twice"
    assert v[(INITIAL[0], "Tore Dahl")] == ("for you", "none"), "an initial alone stays for the owner"
    observed = {key for key, _label in v}
    assert "jira@tools.example.org" not in observed and "no-reply@shop.example.org" not in observed, (
        "a service sender is an organisation, never proposed"
    )
    assert PLUS[0] not in observed, "the owner's plus-alias is the owner's, never observed"


def test_not_people_are_never_proposed_and_are_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    report = people_review.read(lb)
    kinds = {o.key[1]: kind for kind, o in report.not_people}
    assert kinds["jira@tools.example.org"] == "organisation"
    assert kinds["no-reply@shop.example.org"] == "organisation"
    assert kinds["120363000000000009@g.us"] == "group"
    assert "agent" in kinds.values(), "the harbour bot"
    proposed = {p.observed.key for p in report.proposals}
    assert all(o.key not in proposed for _kind, o in report.not_people)
    out = _run(capsys, "people", "review")
    assert "not people, never proposed: organisation 2 · group 1 · agent 1" in out
    assert _json(capsys, "people", "review")["not_people"] == {"organisation": 2, "group": 1, "agent": 1}


def test_a_merge_by_hand_lets_the_rules_decide_what_was_set_aside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    assert _verdicts(lb)[(TWICE[0], "Eva Lund")] == ("for you", "ambiguous")
    _run(capsys, "people", "merge", "--pair", EVA_A[0], EVA_B[0])
    assert _verdicts(lb)[(TWICE[0], "Eva Lund")] == ("yes", "same-name"), "proposed again, now for one"


# -- new people, birthdays -----------------------------------------------------------------------------------


def test_create_above_makes_people_of_the_often_seen_and_samples_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    before = _count(lb)
    out = _run(capsys, "people", "review", "--create-above", "10", "--since", "2026", "--dry-run")
    assert out.splitlines()[0] == "would create 1 person seen on 10+ days since 2026; nothing written"
    assert "  Sofie Lie  sofie.lie@mail.example.org · 12 days" in out
    assert _count(lb) == before
    later = _run(capsys, "people", "review", "--create-above", "10", "--since", "2027", "--dry-run")
    assert later.startswith("would create 0 people")
    out = _run(capsys, "people", "review", "--create-above", "10", "--since", "2026")
    assert out.startswith("created 1 person seen on 10+ days since 2026, 1 line")
    assert _resolves(lb, ("email", NEW[0])) is not None
    assert _resolves(lb, ("email", NEW_FEW[0])) is None, "two days is under the rule"
    assert "Sofie Lie" in {p["name"] for p in _json(capsys, "people")["people"]}


def test_google_contacts_give_birthdays_to_people_who_have_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from logbook.contrib import google_contacts, people_tidy

    lb = rules_record(tmp_path, monkeypatch)
    contacts = (
        google_contacts.Contact(
            "people/c1", google_contacts.CONTACTS, "Jörg Müller", (), ("+447700900501",), None, "1980-02-29"
        ),
        google_contacts.Contact(
            "people/c2", google_contacts.CONTACTS, "Someone", ("x@mail.example.org",), (), None, "--05-01"
        ),
    )
    book = google_contacts.Book(contacts, "2026-12-18T05:00:00Z", True)
    report = people_review.read(lb, book)
    found = people_tidy.birthdays(report)
    assert [(b.canonical.label, b.birthday) for b in found] == [("Jörg Müller", "1980-02-29")]
    people_tidy.write_birthdays(lb, report, found)
    assert _json(capsys, "people", "+447700900501")["birthday"] == "1980-02-29"
    assert people_tidy.birthdays(people_review.read(lb, book)) == [], "written once"
    assert google_contacts.birthday_of([{"date": {"month": 5, "day": 1}}]) == "--05-01"
    assert google_contacts.birthday_of([{"text": "sometime"}]) is None


# -- detach, tidy --------------------------------------------------------------------------------------------


def test_detach_undoes_a_placement_and_no_rule_places_it_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    _run(capsys, "people", "review", "--auto")
    assert _resolves(lb, ("email", WORK[0])) == MAREN[0]
    with pytest.raises(SystemExit) as stop:
        cli.main(["people", "detach", WORK[0], "--from", "Liv Berg"])
    assert stop.value.code == 2 and "Maren Eide's, not Liv Berg's" in capsys.readouterr().err
    out = _run(capsys, "people", "detach", WORK[0], "--from", "Maren Eide")
    assert out.startswith(f"detached {WORK[0]} from Maren Eide: 1 line")
    assert _resolves(lb, ("email", WORK[0])) is None
    assert _verdicts(lb)[(WORK[0], MAREN[1])] == ("for you", "detached")


def test_tidy_lists_organisations_the_nameless_and_the_owner_held_and_moves_with_one_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from rules_people import resolution

    lb = rules_record(tmp_path, monkeypatch)
    lb.append_many([resolution(("email", PLUS[0]), "019cadd3-6bc0-7dcd-9133-000000000510", "Tore Dahl")])
    data = _json(capsys, "people", "tidy", "--dry-run")
    kinds = {e["id"]: (e["kind"], e["proposed_name"]) for e in data["entries"]}
    assert kinds[REGATTA[0]] == ("organisation", None)
    assert kinds[NOBODY[0]] == ("named by id only", "Nils Haug"), "the name their number was shown with"
    assert kinds["019cadd3-6bc0-7dcd-9133-000000000510"][0] == "holds yours", "a plus-alias of the owner's"
    assert data["written"] == []
    out = _run(capsys, "people", "tidy", "--move", REGATTA[0], "--name")
    assert "written: 2 lines" in out
    names = {p["id"] for p in _json(capsys, "people")["people"]}
    assert REGATTA[0] not in names, "an organisation now, never a person"
    with lb.index() as idx:
        identities = resolve.identities_from([*idx.retractions(), *idx.resolutions()])
    assert identities[("email", REGATTA[2][0][1])].type == "company"
    assert identities[("phone", NOBODY[2][0][1])].label == "Nils Haug"


def test_the_new_options_are_refused_where_they_do_not_belong(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rules_record(tmp_path, monkeypatch)
    for args in (
        ("people", "review", "--create-above", "5"),
        ("people", "review", "--create-above", "5", "--since", "2026", "--accept", "1"),
        ("people", "--move", "x"),
        ("people", "--create-above", "5", "--since", "2026"),
        ("people", "detach"),
        ("people", "detach", "nobody@mail.example.org"),
        ("people", "tidy", "--move", NOBODY[0]),
    ):
        with pytest.raises(SystemExit) as stop:
            cli.main([*args])
        assert stop.value.code == 2, args
        assert capsys.readouterr().err, args
