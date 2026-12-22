"""When in doubt the rules leave it for the owner, every line a rule wrote says so, and one command takes
them all back (`people review --undo-auto --since DAY`, ADR 0027). Small records, one case each: canonical
people known by a number, and mail from an address with the name it showed. Nobody here exists."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from rules_people import TZ, day, mail, resolution

from logbook import cli
from logbook.contrib import people_review
from logbook.core import resolve
from logbook.core.store import Logbook

Ref = tuple[str, str]
SARA, SIRI, STIG = "Sara Lunde", "Siri Lunde", "Stig Lunde"
SHORT = "slunde@mail.example.org"  # the initial and surname all three share
FAR = "2999-01-01"


def _id(n: int) -> str:
    return f"019cadd3-6bc0-7dcd-9133-0000000007{n:02d}"


def _phone(n: int) -> Ref:
    return ("phone", f"+4477009007{n:02d}")


def _record(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    people: Sequence[tuple[str, Ref]],
    mails: Sequence[tuple[str, str | None]],
) -> Logbook:
    lb = Logbook.init(tmp_path / "lb", TZ)
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    monkeypatch.setenv("LOGBOOK_DIAL_PREFIX", "44")
    drafts = [resolution(ref, _id(n), name) for n, (name, ref) in enumerate(people)]
    drafts += [mail(day(n), address, name) for n, (address, name) in enumerate(mails)]
    lb.append_many(drafts)
    return lb


def _numbered(*names: str) -> list[tuple[str, Ref]]:
    return [(name, _phone(n)) for n, name in enumerate(names)]


def _verdicts(lb: Logbook) -> dict[tuple[str, str], tuple[str, str]]:
    """(address, canonical id) → (decision, rule)."""
    lb = Logbook(lb.root)
    decided = people_review.by_rules(lb, people_review.read(lb))
    return {
        (v.proposal.observed.key[1], v.proposal.canonical.entity): (v.decision, v.rule)
        for v in decided.verdicts
        if v.proposal.canonical is not None
    }


def _who(lb: Logbook, address: str) -> str | None:
    with Logbook(lb.root).index() as idx:
        found = resolve.identities_from([*idx.retractions(), *idx.resolutions()]).get(("email", address))
    return found.entity if found is not None else None


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    cli.main([*args])
    return capsys.readouterr().out


def _since(lb: Logbook, seq: int) -> list[dict[str, Any]]:
    return [line for line in Logbook(lb.root).lines() if int(line["seq"]) > seq]


# -- when in doubt, the owner --------------------------------------------------------------------------------


def test_a_shown_name_that_is_someone_elses_is_never_a_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A relative with the same initial and surname, a colleague with the same first name, and an
    address two people write from: the address fits the person, a name shown does not."""
    people = [(SARA, _phone(0)), ("Liv Berg", ("email", "liv.berg@firma.example.org"))]
    mails = [
        (SHORT, "Stian Lunde"),
        ("liv@firma.example.org", "Liv Hansen"),
        ("home@mail.example.org", SARA),
        ("home@mail.example.org", "Stian Lunde"),
        ("s.lunde@post.example.org", "Stian"),
    ]
    verdicts = _verdicts(_record(tmp_path, monkeypatch, people, mails))
    for address in (SHORT, "home@mail.example.org", "s.lunde@post.example.org"):
        assert verdicts[(address, _id(0))] == ("for you", "other-name"), address
    assert verdicts[("liv@firma.example.org", _id(1))] == ("for you", "other-name")


def test_a_shown_name_that_says_nothing_else_is_no_doubt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No name, the address itself, its local part or the first name alone contradict nobody."""
    mails = [
        ("sara.lunde@a.example.org", None),
        ("sara.lunde@b.example.org", "sara.lunde@b.example.org"),
        ("slunde@c.example.org", "slunde"),
        ("sara.lunde@d.example.org", "Sara"),
        ("sara.lunde@e.example.org", "S. Lunde"),
    ]
    verdicts = _verdicts(_record(tmp_path, monkeypatch, _numbered(SARA), mails))
    assert set(verdicts.values()) == {("yes", "email-spells-name")} and len(verdicts) == 5


@pytest.mark.parametrize("names", [(SARA, SIRI), (SARA, SIRI, STIG)])
def test_a_relative_whose_address_would_be_spelled_the_same_refuses_nobody(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, names: tuple[str, ...]
) -> None:
    """The name shown is one person's, so the address is theirs, whoever else it could spell."""
    verdicts = _verdicts(_record(tmp_path, monkeypatch, _numbered(*names), [(SHORT, SARA)]))
    assert verdicts[(SHORT, _id(0))] == ("yes", "same-name")
    assert "no" not in {decision for decision, _rule in verdicts.values()}


def test_an_address_with_no_name_that_spells_two_people_is_the_owners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verdicts = _verdicts(_record(tmp_path, monkeypatch, _numbered(SARA, SIRI, STIG), [(SHORT, None)]))
    assert set(verdicts.values()) == {("for you", "ambiguous")} and len(verdicts) == 3


def test_one_person_in_the_record_three_times_is_ambiguous_never_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`name-for-many` counts names, not entries: a refusal would outlive the merge of the three."""
    verdicts = _verdicts(
        _record(tmp_path, monkeypatch, _numbered(SARA, SARA, SARA), [("x7@mail.example.org", SARA)])
    )
    assert set(verdicts.values()) == {("for you", "ambiguous")} and len(verdicts) == 3


def test_an_address_shown_as_several_known_people_is_still_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    people = _numbered(SARA, "Ola Vik", "Mona Dahl")
    two = [("two@mail.example.org", SARA), ("two@mail.example.org", "Ola Vik")]
    many = [("many@mail.example.org", name) for name, _ref in people]
    verdicts = _verdicts(_record(tmp_path, monkeypatch, people, [*two, *many]))
    assert verdicts[("two@mail.example.org", _id(0))] == ("no", "address-for-several")
    assert verdicts[("two@mail.example.org", _id(1))] == ("no", "address-for-several")
    assert {verdicts[("many@mail.example.org", _id(n))] for n in range(3)} == {("no", "name-for-many")}


# -- every line a rule wrote says so, and is taken back ------------------------------------------------------

YES, NO, HAND = "x7@mail.example.org", "two@mail.example.org", "td@mail.example.org"


def _decided(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> Logbook:
    """A record the rules decided: one yes, two noes, and one placement the owner accepted by hand."""
    lb = _record(
        tmp_path,
        monkeypatch,
        _numbered(SARA, "Ola Vik", "Tore Dahl"),
        [(YES, SARA), (NO, SARA), (NO, "Ola Vik"), (HAND, "T. Dahl")],
    )
    _run(capsys, "people", "review", "--auto")
    report = people_review.read(Logbook(lb.root))
    people_review.accept(Logbook(lb.root), report, report.proposals)
    return lb


def test_a_line_a_rule_wrote_names_the_rule_and_the_owners_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = _decided(tmp_path, monkeypatch, capsys)
    rules = {
        (line["kind"], line["payload"]["ref"]["value"]): line["payload"]["extra"].get("rule")
        for line in Logbook(lb.root).lines()
        if "review" in (line["payload"].get("extra") or {})
    }
    assert rules == {
        ("resolution", YES): "same-name",
        ("entity-review", NO): "address-for-several",
        ("resolution", HAND): None,
    }


def test_undo_auto_takes_back_what_the_rules_wrote_and_nothing_of_the_owners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = _decided(tmp_path, monkeypatch, capsys)
    seq = int(Logbook(lb.root).meta["seq"])
    today = people_review.today(lb)
    out = _run(capsys, "people", "review", "--undo-auto", "--since", today, "--dry-run")
    assert "would take back 1 placement and 2 refusals" in out and "nothing written" in out
    assert _since(lb, seq) == []
    out = _run(capsys, "people", "review", "--undo-auto", "--since", FAR)
    assert "nothing to take back" in out and _since(lb, seq) == []

    out = _run(capsys, "people", "review", "--undo-auto", "--since", today)
    assert "took back 1 placement and 2 refusals" in out
    assert [line["kind"] for line in _since(lb, seq)] == ["retraction"] * 3, "only added lines"
    assert _who(lb, YES) is None
    assert _who(lb, HAND) == _id(2), "the owner's own placement stands"
    verdicts = _verdicts(lb)
    assert verdicts[(YES, _id(0))] == ("for you", "detached")
    assert verdicts[(NO, _id(0))] == verdicts[(NO, _id(1))] == ("for you", "detached")
    seq = int(Logbook(lb.root).meta["seq"])
    _run(capsys, "people", "review", "--auto")
    assert _since(lb, seq) == [], "the next run writes none of it again"
    assert "nothing to take back" in _run(capsys, "people", "review", "--undo-auto", "--since", today)


def test_undo_auto_leaves_an_address_where_the_owner_put_it_since(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = _decided(tmp_path, monkeypatch, capsys)
    with lb.index() as idx:
        own = resolve.standing([*idx.retractions(), *idx.resolutions()])[("email", YES)]
    mine = resolution(("email", YES), _id(1), "Ola Vik")
    mine["payload"]["supersedes"] = own["id"]
    lb.append_many([mine])
    _run(capsys, "people", "review", "--undo-auto", "--since", people_review.today(lb))
    assert _who(lb, YES) == _id(1)


def test_detach_takes_back_a_refusal_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = _decided(tmp_path, monkeypatch, capsys)
    with pytest.raises(SystemExit) as stop:
        cli.main(["people", "detach", NO])
    err = capsys.readouterr().err
    assert stop.value.code == 2 and "--from" in err and SARA in err and "Ola Vik" in err
    out = _run(capsys, "people", "detach", NO, "--from", SARA)
    assert out.startswith(f"took back the refusal of {NO} for {SARA}: 1 line")
    assert _verdicts(lb) == {(NO, _id(0)): ("for you", "detached")}, "Ola Vik's stands"
    data = json.loads(_run(capsys, "people", "detach", NO, "--json"))
    assert data["from"] == "Ola Vik" and data["was"] == "refused"


def test_undo_auto_is_refused_without_a_day_or_beside_another_act(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = _decided(tmp_path, monkeypatch, capsys)
    seq = int(Logbook(lb.root).meta["seq"])
    for args in (
        ("review", "--undo-auto"),
        ("review", "--undo-auto", "--since", "2026"),
        ("review", "--undo-auto", "--since", "2026-13-01"),
        ("review", "--undo-auto", "--since", "2026-01-01", "--auto"),
        ("review", "--undo-auto", "--since", "2026-01-01", "--accept", "1"),
        ("review", "--undo-auto", "--since", "2026-01-01", "--create-above", "5"),
        ("--undo-auto", "--since", "2026-01-01"),
    ):
        with pytest.raises(SystemExit) as stop:
            cli.main(["people", *args])
        assert stop.value.code == 2, args
        assert capsys.readouterr().err, args
    assert _since(lb, seq) == []
