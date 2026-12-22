"""`people review --auto [--dry-run]`: the queue decided by the rule classes of `policy/review.json`,
writing exactly the lines `--accept` and `--reject` write, and leaving the rest for the owner. The
fixture (`review_rules_people.py`) is the review fixture with one observed person per rule class; nobody
in it exists."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from review_rules_people import NINA, OLD_PHONE, OLD_SPELLED, SEEN, rules_record

from logbook import cli
from logbook.contrib import people_review, review_rules
from logbook.contrib.review_rules import (
    Rules,
    email_spells,
    is_role,
    is_service,
    middle_name,
    same_name,
    surname_first,
)
from logbook.core.policy import PolicyError
from logbook.core.store import Logbook


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    cli.main([*args])
    return capsys.readouterr().out


def _json(capsys: pytest.CaptureFixture[str], *args: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_run(capsys, *args, "--json"))
    return data


def _written(lb: Logbook, since: int) -> list[dict[str, Any]]:
    return [line for line in lb.lines() if int(line["seq"]) > since]


# -- the name rules ------------------------------------------------------------------------------------------


def test_same_name_is_case_accents_and_umlaut_spelling_aside() -> None:
    assert same_name("Joergen Mueller", "Jørgen Müller")
    assert same_name("jorgen muller", "Jørgen Müller")
    assert same_name("KARI NORDMANN", "Kari Nordmann")
    assert same_name("Strasse Hanne", "Straße Hanne")
    assert same_name("Åse Dahl", "Aase Dahl") and same_name("Ase Dahl", "Åse Dahl")
    assert not same_name("Nordmann Kari", "Kari Nordmann"), "another order is not the same name"
    assert not same_name("Kari", "Kari"), "a first name alone names anyone"
    assert not same_name("Anne Berg", "Anna Berg"), "never a word one letter off"


def test_surname_first_middle_name_and_an_address_that_spells_the_name() -> None:
    assert surname_first("Berg, Liv", "Liv Berg") and surname_first("Liv Berg", "Berg, Liv")
    assert surname_first("Müller, Jørgen", "Joergen Mueller")
    assert not surname_first("Berg Liv", "Liv Berg"), "no comma, no surname first"
    assert middle_name("Pål A. Eriksen", "Pål Eriksen") and middle_name("Pal Andre Eriksen", "Pål Eriksen")
    assert middle_name("Pål Andre Eriksen", "Pål A. Eriksen"), "an initial for the other's middle name"
    assert middle_name("Eriksen, Pål Andre", "Pål Eriksen")
    assert not middle_name("Pål Andre Eriksen", "Pål Bjørn Eriksen"), "two middle names are two people"
    assert not middle_name("Per Eriksen", "Pål Eriksen")
    for address in ("kari.nordmann@example.org", "knordmann@example.org", "k_nordmann+boat@example.org"):
        assert email_spells(address, "Kari Nordmann"), address
    assert email_spells("karinordmann@example.org", "Kari Nordmann")
    assert email_spells("joergen.mueller@example.org", "Jørgen Müller")
    assert email_spells("jorgen.muller@example.org", "Jørgen Müller")
    assert not email_spells("nordmann.kari@example.org", "Kari Nordmann"), "surname first is not spelled"
    assert not email_spells("kari@example.org", "Kari Nordmann")


def test_service_and_role_addresses() -> None:
    rules = Rules()
    for address in (
        "noreply@shop.example.org",
        "no-reply@shop.example.org",
        "messages-noreply@network.example.org",
        "do.not.reply@bank.example.org",
        "notifications@code.example.org",
        "MAILER-DAEMON@example.org",
    ):
        assert is_service(address, rules), address
    for address in ("kari.nordmann@example.org", "andrew.smith@example.org", "newsome@example.org"):
        assert not is_service(address, rules), address
    for address in (
        "accounting@firm.example.org",
        "sales.oslo@example.org",
        "info@example.org",
        "office@x.example.org",
    ):
        assert is_role(address, rules), address
    assert not is_role("ola.sales@example.org", rules), "a person's name first is a person's address"
    assert is_service("ola@news.example.org", Rules(service_domains=frozenset({"news.example.org"})))


def test_the_policy_file_names_the_classes_and_is_refused_when_it_is_not_the_shape(tmp_path: Path) -> None:
    assert review_rules.read(tmp_path) == Rules(), "no file: the defaults"
    path = review_rules.path_of(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"yes": ["same-name"], "no": ["service-sender"], "many": 5}), encoding="utf-8")
    read = review_rules.read(tmp_path)
    assert read.yes == ("same-name",) and read.no == ("service-sender",) and read.many == 5
    for wrong in ({"yes": ["same-face"]}, {"no": "owner"}, {"many": 1}, {"maybe": []}, []):
        path.write_text(json.dumps(wrong), encoding="utf-8")
        with pytest.raises(PolicyError):
            review_rules.read(tmp_path)
    path.write_text("{", encoding="utf-8")
    with pytest.raises(PolicyError, match="not JSON"):
        review_rules.read(tmp_path)


# -- the queue, decided --------------------------------------------------------------------------------------


def _verdicts(capsys: pytest.CaptureFixture[str]) -> dict[str, tuple[str, str]]:
    """observed key value → (decision, rule), from `--auto --dry-run --json` and the queue."""
    queue = {p["id"]: p for p in _json(capsys, "people", "review")["proposals"]}
    found: dict[str, tuple[str, str]] = {}
    for v in _json(capsys, "people", "review", "--auto", "--dry-run")["proposals"]:
        key = queue[v["id"]]["observed"]["key"]["value"]
        found.setdefault(key, (v["decision"], v["rule"]))
    return found


def test_each_rule_class_decides_its_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rules_record(tmp_path, monkeypatch)
    verdicts = _verdicts(capsys)
    for address, (_names, rule) in SEEN.items():
        if rule == "service-sender":  # an organisation: never proposed (test_people_rules_more.py)
            assert address not in verdicts, address
            continue
        decision = {"ambiguous": "for you"}.get(rule) or ("yes" if rule in review_rules.YES else "no")
        assert verdicts[address] == (decision, rule), address
    assert verdicts["pal.eriksen@example.org"] == ("yes", "middle-name"), "the key is the address, case aside"
    assert verdicts["eide m"] == ("for you", "none"), "an initial for a first name is the owner's"
    assert verdicts["eva.nordmann@example.org"] == ("yes", "same-name")


def test_dry_run_prints_counts_per_rule_and_decision_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    seq = lb.meta["seq"]
    text = _run(capsys, "people", "review", "--auto", "--dry-run")
    lines = text.splitlines()
    assert lines[0].startswith("people review --auto --dry-run · ")
    yes = next(line for line in lines if line.strip().startswith("yes"))
    no = next(line for line in lines if line.strip().startswith("no"))
    left = next(line for line in lines if line.strip().startswith("for you"))
    assert "same-name" in yes and "surname-first 1" in yes and "middle-name 1" in yes
    assert "email-spells-name 1" in yes
    assert "owner" not in no and "service-sender" not in no and "name-for-many 3" in no
    assert "not people, never proposed: organisation 1" in text, "the shop's noreply sender"
    assert "role-mailbox 1" in no and "address-for-several 2" in no
    assert "ambiguous 2" in left and "none 1" in left
    assert lines[-1].startswith("nothing written")
    data = _json(capsys, "people", "review", "--auto", "--dry-run")
    assert data["dry_run"] is True and data["written"] == []
    assert data["decisions"] == {
        "yes": sum(data["by_rule"]["yes"].values()),
        "no": 6,
        "for you": 3,
    }
    assert Logbook(lb.root).meta["seq"] == seq, "nothing written"
    assert not review_rules.path_of(lb.root).exists(), "a dry run writes no policy file either"


def _comparable(line: dict[str, Any]) -> tuple[str, str]:
    """A written line without what differs between two records of the same drafts: ids, times, heads,
    and the evidence's line ids, and the rule a line of `--auto` names (test_people_rules_doubt.py)."""
    payload = {
        k: v for k, v in line["payload"].items() if k not in ("logbook_head", "evidence", "supersedes")
    }
    payload["extra"] = {k: v for k, v in payload["extra"].items() if k != "rule"}
    return line["kind"], json.dumps(payload, sort_keys=True, ensure_ascii=False)


def test_auto_writes_exactly_the_lines_accept_and_reject_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    by_hand = rules_record(tmp_path / "hand", monkeypatch)
    queue = _json(capsys, "people", "review")["proposals"]
    decided = _json(capsys, "people", "review", "--auto", "--dry-run")["proposals"]
    number = {p["id"]: p["number"] for p in queue}
    yes = [str(number[v["id"]]) for v in decided if v["decision"] == "yes"]
    no = [str(number[v["id"]]) for v in decided if v["decision"] == "no"]
    seq = int(by_hand.meta["seq"])
    _run(capsys, "people", "review", "--accept", ",".join(yes), "--reject", ",".join(no))
    hand = sorted(_comparable(line) for line in _written(Logbook(by_hand.root), seq))

    by_rules = rules_record(tmp_path / "rules", monkeypatch)
    seq = int(by_rules.meta["seq"])
    text = _run(capsys, "people", "review", "--auto")
    auto = sorted(_comparable(line) for line in _written(Logbook(by_rules.root), seq))
    assert auto == hand and auto, "the same lines, line for line"
    assert "written: " in text and "3 for you" in text
    assert review_rules.path_of(by_rules.root).exists(), "the first --auto that writes writes the rules"
    left = _json(capsys, "people", "review")["proposals"]
    assert sorted(p["observed"]["key"]["value"] for p in left) == sorted(
        ["eide m", "nina.berg@example.org", "nina.berg@example.org"]
    ), "what the rules left, and nothing else"
    again = _json(capsys, "people", "review", "--auto", "--dry-run")
    assert again["decisions"] == {"yes": 0, "no": 0, "for you": 3}, "a second run has nothing to decide"


def test_the_owners_old_address_and_number_are_never_observed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """policy/owner.json lists the old address in lower case and the old number with spaces; the
    lines carry them another way. The review leaves them out all the same (case aside, E.164); without
    the file they are observed, and proposed against the card the old number made."""
    rules_record(tmp_path / "with", monkeypatch)
    keys = {o["key"]["value"] for o in _json(capsys, "people", "review")["observed"]["unplaced"]}
    keys |= {p["observed"]["key"]["value"] for p in _json(capsys, "people", "review")["proposals"]}
    assert OLD_SPELLED.casefold() not in {k.casefold() for k in keys} and OLD_PHONE not in keys
    rules_record(tmp_path / "without", monkeypatch, owner_file=False)
    queue = _json(capsys, "people", "review")["proposals"]
    seen = {p["observed"]["key"]["value"].casefold() for p in queue}
    assert OLD_PHONE in seen and OLD_SPELLED.casefold() in seen, "without the file they are anyone"


def test_the_owner_rule_says_no_to_an_owners_identifier_the_table_let_through() -> None:
    """The net behind the table: a proposal whose observed person carries an identifier or a name of
    the owner's is a no, an address case aside, a number as E.164, a handle without its service."""
    from collections import Counter

    from logbook.contrib.people_review import Canonical, Observed, Proposal
    from logbook.core import present

    owner = review_rules.OwnerKeys.of(
        present.Owner(frozenset({"me"}), frozenset(), frozenset()),
        {"names": ["Ines Nordmann"], "emails": ["ines.old@example.org"], "phones": ["+44 7700 900199"],
         "handles": ["github:ines-example"]},
    )  # fmt: skip
    canonical = Canonical(
        "019c-x", "Ines Nordmann", (("phone", "+447700900154"),), 2, frozenset(), Counter(), None
    )

    def proposal(key: tuple[str, str], shown: str) -> Proposal:
        o = Observed(key, Counter({shown: 1}), {key: 1})
        return Proposal(1, "p", o, canonical, 20, ("same name",))

    for key, shown in (
        (("email", "Ines.Old@Example.org"), "I. Nordmann"),
        (("phone", "+447700900199"), "I. Nordmann"),
        (("handle", "ines-example"), "I. Nordmann"),
        (("email", "someone@example.org"), "Nordmann, Ines"),
    ):
        decided = review_rules.decide([proposal(key, shown)], Rules(), owner)
        assert (decided.verdicts[0].decision, decided.verdicts[0].rule) == ("no", "owner"), key
    decided = review_rules.decide(
        [proposal(("email", "ines.nordmann@example.org"), "Ines Nordmann")], Rules(no=()), owner
    )
    assert decided.verdicts[0].decision == "yes", "with the owner rule off, a name is a name"


def test_a_rule_switched_off_leaves_its_case_for_the_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    path = review_rules.path_of(lb.root)
    path.write_text(json.dumps({"yes": ["same-name"], "no": ["service-sender"]}), encoding="utf-8")
    verdicts = _verdicts(capsys)
    assert verdicts["ida.b@example.org"] == ("for you", "none"), "surname-first off"
    assert "noreply@shop.example.org" not in verdicts, "service-sender on: an organisation, never proposed"
    assert verdicts["post@boatclub.example.org"][0] == "for you", "name-for-many off"
    assert verdicts["joergen.mueller@example.org"] == ("yes", "same-name")


def test_auto_refuses_other_flags_and_an_unreadable_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    seq = lb.meta["seq"]
    for args in (["--auto", "--accept", "1"], ["--auto", "--all-above", "50"], ["--dry-run"]):
        with pytest.raises(SystemExit) as e:
            cli.main(["people", "review", *args])
        assert e.value.code == 2, args
    with pytest.raises(SystemExit) as e:
        cli.main(["people", "--dry-run"])
    assert e.value.code == 2
    review_rules.path_of(lb.root).write_text("{", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        cli.main(["people", "review", "--auto"])
    assert e.value.code == 2
    assert "not JSON" in capsys.readouterr().err
    assert Logbook(lb.root).meta["seq"] == seq


def test_two_people_of_one_name_are_never_decided(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rules_record(tmp_path, monkeypatch)
    queue = _json(capsys, "people", "review")["proposals"]
    nina = [p for p in queue if p["observed"]["key"]["value"] == "nina.berg@example.org"]
    assert sorted(p["canonical"]["id"] for p in nina) == sorted(NINA)
    decided = {v["id"]: v for v in _json(capsys, "people", "review", "--auto", "--dry-run")["proposals"]}
    assert {(decided[p["id"]]["decision"], decided[p["id"]]["rule"]) for p in nina} == {
        ("for you", "ambiguous")
    }


def test_by_rules_is_the_queue_decided(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    report = people_review.read(lb)
    decided = people_review.by_rules(lb, report)
    assert [v.proposal.id for v in decided.verdicts] == [p.id for p in report.proposals]
    assert {v.decision for v in decided.verdicts} == {"yes", "no", "for you"}
