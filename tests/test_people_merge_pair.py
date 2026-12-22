"""`people merge --pair KEEP OTHER [--dry-run]`: two people of one name that no evidence links, merged
by hand with the lines `--apply` writes; and `people merge --propose` listing such groups as "same name
only, merge by hand". The fixture is the rules fixture's (`review_rules_people.py`): two people named
Nina Berg, each known by a number of their own. Nobody in it exists."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from review_rules_people import NINA, ident, phone, rules_record

from logbook import cli
from logbook.contrib import people_merge
from logbook.core import resolve
from logbook.core.store import Logbook


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    cli.main([*args])
    return capsys.readouterr().out


def _json(capsys: pytest.CaptureFixture[str], *args: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_run(capsys, *args, "--json"))
    return data


def test_propose_lists_people_of_one_name_no_evidence_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rules_record(tmp_path, monkeypatch)
    data = _json(capsys, "people", "merge", "--propose")
    groups = data["same_name"]
    assert [g["name"] for g in groups] == ["Nina Berg"]
    assert [p["id"] for p in groups[0]["people"]] == list(NINA)
    proposed = {c["id"] for p in data["proposals"] for c in (p["primary"], *p["secondary"])}
    assert not proposed & set(NINA), "no evidence links them: never a proposal"
    text = _run(capsys, "people", "merge", "--propose")
    assert (
        "1 group of the same name only, merge by hand: `people merge --pair KEEP OTHER [--dry-run]`" in text
    )
    row = next(line for line in text.splitlines() if line.startswith("  Nina Berg: "))
    assert NINA[0] in row and NINA[1] in row and f"phone:{phone(55)}" in row
    assert _run(capsys, "people", "merge") == text, "the bare listing is --propose"


def test_pair_writes_the_lines_apply_writes_and_the_two_are_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    seq = int(lb.meta["seq"])
    dry = _run(capsys, "people", "merge", "--pair", NINA[0], NINA[1], "--dry-run")
    assert dry.splitlines()[0] == f"would merge Nina Berg ({NINA[1]}) → Nina Berg ({NINA[0]}):"
    assert f"  phone {phone(56)} → alias of phone {phone(55)}" in dry
    assert "nothing written: 1 line without --dry-run" in dry
    assert int(Logbook(lb.root).meta["seq"]) == seq, "a dry run writes nothing"

    text = _run(capsys, "people", "merge", "--pair", NINA[0], NINA[1])
    assert text.startswith("merged Nina Berg → Nina Berg: 1 line (seq ")
    written = [line for line in Logbook(lb.root).lines() if int(line["seq"]) > seq]
    assert len(written) == 1
    line = written[0]
    pid = people_merge.proposal_id(NINA)
    assert line["kind"] == "resolution" and line["source"] == "manual" and line["tier"] == 2
    payload = line["payload"]
    assert payload["ref"] == {"kind": "phone", "value": phone(56)}
    assert payload["alias_of"] == {"kind": "phone", "value": phone(55)}
    assert payload["method"] == "owner" and payload["label"] == "Nina Berg"
    assert payload["raw_id"] == f"merge:{pid}:phone:{phone(56)}"
    assert payload["extra"] == {
        "merge": pid,
        "from": NINA[1],
        "into": NINA[0],
        "matched": ["by hand Nina Berg ~ Nina Berg"],
    }
    assert payload["supersedes"] in payload["evidence"]
    with Logbook(lb.root).index() as idx:
        identities = resolve.identities_from([*idx.retractions(), *idx.resolutions()])
    assert identities[("phone", phone(56))].entity == NINA[0], "the ordinary walk takes the alias"
    after = _json(capsys, "people", "merge", "--propose")
    assert after["same_name"] == [], "one person: no group left"
    names = [p["name"] for p in _json(capsys, "people")["people"]]
    assert names.count("Nina Berg") <= 1


def test_pair_refuses_nobody_the_owner_and_one_person_twice_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = rules_record(tmp_path, monkeypatch)
    seq = int(lb.meta["seq"])
    for keep, other in (
        (NINA[0], NINA[0]),
        (NINA[0], "019cadd3-6bc0-7dcd-9133-999999999999"),
        (NINA[0], str(lb.meta["owner_id"])),
        (NINA[0], "019c"),
        (NINA[0], "019cadd3"),  # the start of everyone's id
    ):
        with pytest.raises(SystemExit) as e:
            cli.main(["people", "merge", "--pair", keep, other])
        assert e.value.code == 2, other
    assert "give more of it" in capsys.readouterr().err
    with pytest.raises(SystemExit) as e:
        cli.main(["people", "merge", "--dry-run"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        cli.main(["people", "review", "--pair", NINA[0], NINA[1]])
    assert e.value.code == 2
    assert int(Logbook(lb.root).meta["seq"]) == seq


def test_pair_merges_two_people_whatever_their_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The owner knows what no evidence shows: a hand merge takes any two people, as the owner says."""
    rules_record(tmp_path, monkeypatch)
    data = _json(capsys, "people", "merge", "--pair", ident(51), ident(53))
    applied = data["applied"][0]
    assert applied["into"] == {"id": ident(51), "name": "Ida Brekke"}
    assert applied["from"] == [{"id": ident(53), "name": "Sara Lunde"}] and len(applied["lines"]) == 1
