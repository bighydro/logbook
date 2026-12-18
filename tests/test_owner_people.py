"""The owner's own identifiers never become people: `policy/owner.json` (names, emails, phones,
handles) read by `people` and its readers, and a doctor check, `owner-people`, that names any person
who carries one of them spelled another way. The fixture is the rules fixture's
(`review_rules_people.py`): a card the owner's own old number made, named Ines Nordmann. Nobody in it
exists."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from duplicates import resolution
from review_rules_people import OLD_ADDRESS, OLD_PHONE, OLD_SPELLED, ident, rules_record

from logbook import cli
from logbook.contrib import doctor
from logbook.core.store import Logbook

OLD_CARD = "019cadd3-6bc0-7dcd-9133-000000000297"  # a card made from the owner's old address
OLD_NUMBER_CARD = "019cadd3-6bc0-7dcd-9133-000000000298"  # one made from the owner's old number


def _people(capsys: pytest.CaptureFixture[str]) -> dict[str, str]:
    cli.main(["people", "--json"])
    data: dict[str, Any] = json.loads(capsys.readouterr().out)
    return {p["id"]: p["name"] for p in data["people"]}


def _check(lb: Logbook) -> doctor.Check | None:
    checks = {c.name: c for c in doctor.run(Logbook(lb.root), dict(os.environ), installed=lambda _m: True)}
    return checks.get("owner-people")


def _owner_file(lb: Logbook, **listed: list[str]) -> None:
    data = {"names": ["Ines Nordmann"], "emails": [OLD_ADDRESS], "phones": ["+44 7700 900199"], "handles": []}
    data.update(listed)
    (lb.root / "policy" / "owner.json").write_bytes(json.dumps(data).encode("utf-8"))


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """The rules record, two old cards of the owner's added: one from the old address in capitals,
    one from the old number, each as the mail and the message of the fixture write them, so `people`
    hears from both."""
    lb = rules_record(tmp_path, monkeypatch)
    lb.append_many(
        [
            resolution("ios-contacts", ("email", OLD_SPELLED), OLD_CARD, "Old Card"),
            resolution("ios-contacts", ("phone", OLD_PHONE), OLD_NUMBER_CARD, "Old Number"),
        ]
    )
    return lb


def test_doctor_names_every_person_who_carries_an_identifier_of_the_owners(lb: Logbook) -> None:
    check = _check(lb)
    assert check is not None and check.status == "warn"
    assert check.detail.startswith("3 people carry an identifier of yours: ")
    assert f"Old Card ({OLD_CARD}: your email)" in check.detail
    assert f"Old Number ({OLD_NUMBER_CARD}: your phone)" in check.detail
    assert f"Ines Nordmann ({ident(54)}: your name)" in check.detail
    assert OLD_SPELLED not in check.detail and OLD_PHONE not in check.detail, "never the identifier"


def test_listed_as_written_the_owners_cards_are_left_out_of_people_and_of_the_check(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    listed = _people(capsys)
    assert OLD_NUMBER_CARD in listed, "the number spelled another way: the old card is a person"
    _owner_file(lb, emails=[OLD_SPELLED], phones=[OLD_PHONE, "+447700900154"])
    after = _people(capsys)
    assert not {OLD_CARD, OLD_NUMBER_CARD, ident(54)} & set(after), "the owner is never their own company"
    assert _check(lb) is None, "nobody left who carries the owner's identifiers"
    cli.main(["people", "merge", "--json"])
    merge = json.loads(capsys.readouterr().out)
    named = {c["id"] for p in merge["proposals"] for c in (p["primary"], *p["secondary"])}
    named |= {c["id"] for g in merge["same_name"] for c in g["people"]}
    assert not {OLD_CARD, OLD_NUMBER_CARD, ident(54)} & named, "nor a candidate of a merge"


def test_with_the_empty_file_init_writes_a_card_of_the_owners_name_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`logbook init` writes an empty `policy/owner.json`; the owner's name is still the label the
    record gives the owner's own refs, so a card of that name is named, and nothing is written."""
    lb = rules_record(tmp_path, monkeypatch, owner_file=False)
    before = (lb.root / "policy" / "owner.json").read_bytes()
    check = _check(lb)
    assert check is not None and check.detail.startswith("1 person carries an identifier of yours: ")
    assert f"Ines Nordmann ({ident(54)}: your name)" in check.detail
    assert (lb.root / "policy" / "owner.json").read_bytes() == before


def test_no_owner_file_is_no_line_and_doctor_writes_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = rules_record(tmp_path, monkeypatch, owner_file=False)
    (lb.root / "policy" / "owner.json").unlink()
    assert _check(lb) is None
    assert not (lb.root / "policy" / "owner.json").exists(), "doctor writes nothing"
