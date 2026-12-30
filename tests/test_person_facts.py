"""`person-fact/v1` (RFC 0053), `people facts` and `people questions`: which source wins, what a contacts
file adds and never adds twice, 1 January as no birthday, the round of at most five questions, and every
write taken back by its batch. Nobody here exists: the review fixture's people (`review_people.py`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from circle import message
from duplicates import resolution
from persona import utc
from review_people import IOS, PEOPLE, jid, review_record

from logbook import cli
from logbook.contrib import facts
from logbook.core import crossing
from logbook.core.store import Logbook

KARI, OLA, PER, LIV = PEOPLE[1], PEOPLE[2], PEOPLE[3], PEOPLE[4]

CARDS = """BEGIN:VCARD
VERSION:3.0
N:Nordmann;Kari;;;
FN:Kari Nordmann
NICKNAME:Kaja
ORG:Nordmann Verft;Dekk
TITLE:Skipper
BDAY;X-APPLE-OMIT-YEAR=1604:1604-03-12
item1.EMAIL;type=INTERNET:Kari.Nordmann@example.org
item2.ADR;type=HOME:;;Storgata 1;Bergen;;5003;Norge
END:VCARD
BEGIN:VCARD
VERSION:3.0
N:Nordmann;Ola;;;
FN:Ola Nordmann
ORG:Multiple Companies;
BDAY:1990-01-01
TEL;type=CELL:07700 900102
END:VCARD
BEGIN:VCARD
VERSION:3.0
N:Ukjent;Ulla;;;
FN:Ulla Ukjent
TEL;type=CELL:07700 900199
END:VCARD
BEGIN:VCARD
VERSION:3.0
N:Begge;;;;
FN:Begge To
TEL;type=CELL:07700 900103
EMAIL:liv.berg@example.org
END:VCARD
"""


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    return review_record(tmp_path, monkeypatch)


@pytest.fixture
def cards(tmp_path: Path) -> Path:
    path = tmp_path / "contacts.vcf"
    path.write_bytes(CARDS.replace("\n", "\r\n").encode("utf-8"))
    return path


def person(lb: Logbook, p: dict[str, Any]) -> facts.Person:
    with lb.index() as idx:
        return facts.find(facts.people(lb, idx), p["id"])


def say(lb: Logbook, p: dict[str, Any], name: str, value: str, basis: str, verdict: str = "is") -> None:
    facts.write(lb, [facts.Draft(person(lb, p), name, value, basis, verdict)], "test", str(lb.meta["head"]))


def known(lb: Logbook, p: dict[str, Any], name: str) -> facts.Known:
    return person(lb, p).known()[name]


def wish(p: dict[str, Any], day: str, text: str = "Happy birthday!") -> dict[str, Any]:
    return message(utc(day, "10:00"), (jid(p), "direct", p["first"]), text)


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> str:
    cli.main(["people", *argv])
    return capsys.readouterr().out


# -- which source wins ---------------------------------------------------------------------------------------


def test_the_order_of_the_sources_decides_and_what_loses_is_kept(lb: Logbook) -> None:
    say(lb, KARI, "company", "Fjordkiosk", facts.CALENDAR)
    say(lb, KARI, "company", "Nordmann Verft", facts.CONTACTS)
    assert known(lb, KARI, "company").value == "Nordmann Verft"
    say(lb, KARI, "company", "Nordmann Tidevann", facts.PERSON)
    k = known(lb, KARI, "company")
    assert (k.value, [o.value for o in k.others], k.disputed) == (
        "Nordmann Tidevann",
        ["Nordmann Verft", "Fjordkiosk"],
        True,
    )
    say(lb, KARI, "company", "Nordmann Havbris", facts.OWNER)
    say(lb, KARI, "company", "Nordmann Tidevann", facts.PERSON)  # said again later: the owner still stands
    k = known(lb, KARI, "company")
    assert (k.value, k.settled, k.disputed) == ("Nordmann Havbris", True, False)


def test_within_one_source_the_newest_wins_and_the_older_is_no_dispute(lb: Logbook) -> None:
    say(lb, KARI, "city", "Oslo", facts.CONTACTS)
    say(lb, KARI, "city", "Bergen", facts.CONTACTS)
    k = known(lb, KARI, "city")
    assert (k.value, k.others, k.disputed) == ("Bergen", (), False)


def test_the_owners_not_takes_a_value_out_until_they_say_otherwise(lb: Logbook) -> None:
    say(lb, KARI, "role", "Skipper", facts.CONTACTS)
    say(lb, KARI, "role", "skipper", facts.OWNER, "not")
    assert known(lb, KARI, "role").value is None
    say(lb, KARI, "role", "Skipper", facts.CONTACTS)  # the next import repeats it: still no
    assert known(lb, KARI, "role").value is None
    say(lb, KARI, "role", "Skipper", facts.OWNER)
    assert known(lb, KARI, "role").value == "Skipper"


def test_1_january_is_no_birthday_unless_the_owner_says_so(lb: Logbook) -> None:
    say(lb, OLA, "birthday", "1990-01-01", facts.CONTACTS)
    k = known(lb, OLA, "birthday")
    assert k.value is None and k.placeholder is not None
    say(lb, OLA, "birthday", "--01-01", facts.OWNER)
    k = known(lb, OLA, "birthday")
    assert k.settled and k.value == "--01-01"


def test_a_birthday_with_its_year_says_more_and_contradicts_nothing(lb: Logbook) -> None:
    say(lb, KARI, "birthday", "--03-12", facts.OWNER)
    say(lb, KARI, "birthday", "1985-03-12", facts.CALENDAR)
    k = known(lb, KARI, "birthday")
    assert (k.value, k.others, k.settled) == ("1985-03-12", (), True)


def test_a_line_that_is_not_the_profile_is_refused_before_anything_is_written(lb: Logbook) -> None:
    before = lb.meta["seq"]
    p = person(lb, KARI)
    bad = [
        facts.Draft(p, "city", "Oslo", facts.CONTACTS),
        facts.Draft(p, "birthday", "12 March", facts.OWNER),
    ]
    with pytest.raises(facts.FactError, match="YYYY-MM-DD"):
        facts.write(lb, bad, "test", str(lb.meta["head"]))
    with pytest.raises(facts.FactError, match="only the owner"):
        facts.write(lb, [facts.Draft(p, "city", "Oslo", facts.CONTACTS, "not")], "test", "0")
    assert lb.meta["seq"] == before


# -- the contacts file ---------------------------------------------------------------------------------------


def test_a_dry_run_counts_names_nobody_and_writes_nothing(
    lb: Logbook, cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = lb.meta["seq"]
    out = run(capsys, "facts", "--from-contacts", str(cards), "--dry-run")
    assert "4 cards · 1 of nobody the record names · 1 of several people, left alone" in out
    assert "10 new facts about 2 people" in out and "nothing written" in out
    assert not any(p["name"] in out for p in PEOPLE.values())
    assert lb.meta["seq"] == before


def test_a_contacts_file_gives_each_field_a_line_and_reads_twice_without_harm(
    lb: Logbook, cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = json.loads(run(capsys, "facts", "--from-contacts", str(cards), "--json"))
    assert data["facts"] == 10 and data["batch"].startswith("contacts-")
    values = {name: k.value for name, k in person(lb, KARI).known().items()}
    assert values == {
        "given": "Kari",
        "family": "Nordmann",
        "called": "Kaja",
        "birthday": "--03-12",
        "company": "Nordmann Verft",
        "role": "Skipper",
        "city": "Bergen",
        "met": None,
    }
    ola = person(lb, OLA).known()
    assert ola["company"].value is None and ola["birthday"].value is None  # junk, and 1 January
    assert not person(lb, PER).facts and not person(lb, LIV).facts  # a card of two people is nobody's
    seq = lb.meta["seq"]
    again = json.loads(run(capsys, "facts", "--from-contacts", str(cards), "--json"))
    assert again["facts"] == 0 and again["batch"] is None and lb.meta["seq"] == seq


CONNECTIONS = """Notes:
"When exporting your connection data, you may notice that some of the email addresses are missing."

First Name,Last Name,URL,Email Address,Company,Position,Connected On
Per Olav,Hansen Lie,https://www.linkedin.com/in/per-hansen-1,,Nordmann Havbris,Head of Boats,14 Mar 2024
Per,Hansen,https://www.linkedin.com/in/per-hansen-2,,Fjordkiosk,Owner,15 Mar 2024
"""


def test_linkedin_speaks_of_a_placed_profile_and_never_by_the_name(
    lb: Logbook, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "Connections.csv"
    path.write_bytes(CONNECTIONS.encode("utf-8"))
    nobody = json.loads(run(capsys, "facts", "--from-linkedin", str(path), "--dry-run", "--json"))
    assert nobody["facts"] == 0 and nobody["cards"] == {"cards": 2, facts.NOBODY: 2}
    lb.append_many([resolution(IOS, ("handle", "linkedin:per-hansen-1"), PER["id"], PER["name"])])
    say(lb, PER, "company", "Nordmann Verft", facts.CONTACTS)
    say(lb, PER, "family", "Hansen", facts.CONTACTS)
    data = json.loads(run(capsys, "facts", "--from-linkedin", str(path), "--json"))
    assert data["facts"] == 4 and data["batch"].startswith("linkedin-")
    k = person(lb, PER).known()
    assert k["given"].value == "Per Olav"  # the columns as given, never the joined name split
    assert k["family"].value == "Hansen"  # your contacts go first for a name
    assert k["company"].value == "Nordmann Havbris"  # the profile for what changes
    assert [o.value for o in k["company"].others] == ["Nordmann Verft"]
    assert json.loads(run(capsys, "facts", "--from-linkedin", str(path), "--json"))["facts"] == 0


def test_undo_takes_a_whole_file_back_and_only_that(
    lb: Logbook, cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    say(lb, KARI, "met", "at the regatta", facts.OWNER)
    batch = json.loads(run(capsys, "facts", "--from-contacts", str(cards), "--json"))["batch"]
    assert "would take back 10 facts" in run(capsys, "facts", "--undo", batch, "--dry-run")
    assert known(lb, KARI, "family").value == "Nordmann"
    assert "took back 10 facts" in run(capsys, "facts", "--undo", batch)
    assert known(lb, KARI, "family").value is None and known(lb, KARI, "met").value == "at the regatta"
    with pytest.raises(SystemExit):
        run(capsys, "facts", "--undo", batch)
    assert lb.verify()[2] == []


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ("BDAY:1985-03-12", "1985-03-12"),
        ("BDAY;VALUE=date:19850312", "1985-03-12"),
        ("BDAY:--0312", "--03-12"),
        ("BDAY:--03-12", "--03-12"),
        ("BDAY:1900-03-12", "--03-12"),
        ("BDAY:1985-03-12T00:00:00Z", "1985-03-12"),
        ("BDAY:1985-13-40", ""),
        ("BDAY:in March", ""),
    ],
)
def test_a_cards_birthday_as_address_books_write_it(line: str, value: str) -> None:
    head, _, text = line.partition(":")
    params = dict(p.split("=") for p in head.split(";")[1:])
    assert facts._card_birthday([("", "BDAY", params, text)]) == value


def test_what_is_no_contacts_file_is_one_sentence(
    lb: Logbook, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(b"hello")
    with pytest.raises(SystemExit) as stop:
        cli.main(["people", "facts", "--from-contacts", str(path)])
    assert stop.value.code == 2 and "no contacts file" in capsys.readouterr().err


# -- the questions -------------------------------------------------------------------------------------------


def test_the_owners_own_wishes_ask_about_a_wrong_birthday_and_the_answer_settles_it(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    say(lb, OLA, "birthday", "--01-01", facts.CONTACTS)
    lb.append_many([wish(OLA, "2024-04-21"), wish(OLA, "2025-04-22"), wish(OLA, "2026-04-21")])
    (q,) = [q for q in facts.questions(lb) if q.person.entity == OLA["id"]]
    assert q.ask == "Is Ola Nordmann's birthday on 21 April?" and q.suggestion == "--04-21"
    assert "2024, 2025 and 2026" in q.why and "Your contacts say 1 January." in q.why
    assert q.opens in run(capsys, "questions", "--yes", q.id)
    k = known(lb, OLA, "birthday")
    assert (k.value, k.settled) == ("--04-21", True)
    assert not [q for q in facts.questions(lb) if q.person.entity == OLA["id"]]
    batch = person(lb, OLA).facts[-1].batch
    run(capsys, "facts", "--undo", str(batch))  # one answer, taken back: the question returns
    assert [x.id for x in facts.questions(lb) if x.person.entity == OLA["id"]] == [q.id]


def test_one_year_of_wishes_or_a_wish_for_somebody_else_asks_nothing(lb: Logbook) -> None:
    lb.append_many(
        [
            wish(OLA, "2026-04-21"),
            wish(PER, "2025-05-02", "tell her happy birthday"),
            wish(PER, "2026-05-02", "it was my mother's day, happy birthday to her"),
        ]
    )
    assert not [q for q in facts.questions(lb) if q.field == "birthday"]


def test_a_hint_is_never_a_fact(lb: Logbook) -> None:
    lb.append_many([wish(OLA, "2025-04-21"), wish(OLA, "2026-04-21")])
    assert facts.questions(lb) and known(lb, OLA, "birthday").value is None
    assert not person(lb, OLA).facts


def test_a_dispute_is_asked_and_another_answer_refuses_both(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    say(lb, KARI, "company", "Nordmann Verft", facts.CONTACTS)
    say(lb, KARI, "company", "Nordmann Tidevann", facts.PERSON)
    (q,) = [q for q in facts.questions(lb) if q.person.entity == KARI["id"]]
    assert q.why == "Their own words say Nordmann Tidevann, your contacts say Nordmann Verft."
    run(capsys, "questions", "--say", q.id, "Fjordkiosk")
    k = known(lb, KARI, "company")
    assert (k.value, k.others, k.settled) == ("Fjordkiosk", (), True)


def test_a_missing_surname_is_asked_and_never_guessed(lb: Logbook) -> None:
    entity = "019cadd3-6bc0-7dcd-9133-000000000199"
    number = "+447700900150"
    lb.append_many([resolution(IOS, ("phone", number), entity, "Tuva")])
    tuva = {"id": entity, "name": "Tuva", "first": "Tuva", "phone": number}
    lb.append_many([message(utc("2026-06-18", "09:00"), (jid(tuva), "direct", "Tuva"), "Hei", {**tuva})])
    (q,) = [q for q in facts.questions(lb) if q.person.entity == entity]
    assert q.ask == "What is Tuva's last name?" and q.suggestion is None
    with pytest.raises(facts.FactError, match="nothing to say yes to"):
        facts.answer(lb, q.id)
    facts.answer(lb, q.id, "Strand")
    assert known(lb, tuva, "family").value == "Strand"


def test_a_round_ends_at_five_with_the_latest_heard_from_first(lb: Logbook) -> None:
    for n in range(1, 11):
        say(lb, PEOPLE[n], "city", "Oslo", facts.CONTACTS)
        say(lb, PEOPLE[n], "city", "Bergen", facts.CALENDAR)
    found = facts.questions(lb)
    assert len(found) == facts.ROUND == 5
    assert len({q.person.entity for q in found}) == 5
    last = [q.person.last for q in found]
    assert last == sorted(last, reverse=True)


def test_dont_know_writes_nothing_and_is_not_asked_again(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    say(lb, KARI, "city", "Oslo", facts.CONTACTS)
    say(lb, KARI, "city", "Bergen", facts.CALENDAR)
    (q,) = facts.questions(lb)
    seq = lb.meta["seq"]
    assert "Nothing is guessed" in run(capsys, "questions", "--dont-know", q.id)
    assert lb.meta["seq"] == seq and facts.questions(lb) == []
    assert run(capsys, "questions") == "Nothing to ask today.\n"


def test_no_round_speaks_of_a_score_or_a_streak(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    say(lb, KARI, "city", "Oslo", facts.CONTACTS)
    say(lb, KARI, "city", "Bergen", facts.CALENDAR)
    out = run(capsys, "questions").casefold()
    assert "what it opens" in out
    assert not any(word in out for word in ("score", "streak", "points", "%", "complete"))


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("12 March", "--03-12"),
        ("12. March 1985", "1985-03-12"),
        ("12 mar", "--03-12"),
        ("03-12", "--03-12"),
        ("1985-03-12", "1985-03-12"),
    ],
)
def test_a_birthday_as_the_owner_types_it(text: str, value: str) -> None:
    assert facts.parse_birthday(text) == value


@pytest.mark.parametrize("text", ["March", "31 February", "soon", "12 ma"])
def test_what_is_no_birthday_is_refused(text: str) -> None:
    with pytest.raises(facts.FactError):
        facts.parse_birthday(text)


# -- the owner, the flags, the crossing ----------------------------------------------------------------------


def test_the_owner_is_nobody_to_ask_about(lb: Logbook) -> None:
    with lb.index() as idx:
        everyone = facts.people(lb, idx)
    assert str(lb.meta["owner_id"]) not in everyone and KARI["id"] in everyone


def test_a_flag_of_another_form_is_refused(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    for argv in (["--from-contacts", "x"], ["facts", "--yes", "x"], ["questions", "--undo", "x"], ["facts"]):
        with pytest.raises(SystemExit) as stop:
            cli.main(["people", *argv])
        assert stop.value.code == 2
    capsys.readouterr()


def test_a_fact_crosses_only_when_its_kind_is_named(lb: Logbook) -> None:
    say(lb, KARI, "birthday", "--03-12", facts.OWNER)
    assert facts.KIND in crossing.NAMED_ONLY
    with lb.index() as idx:
        (line,) = idx.by_kind(facts.KIND)

    def crossed(kinds: str | None) -> set[str]:
        req = crossing.Request(
            "per-hansen",
            "2020-01-01T00:00:00Z",
            "2100-01-01T00:00:00Z",
            (1, 2),
            crossing.parse_kinds(kinds),
            2,
            signed_only=False,
        )
        return {str(x["id"]) for x in crossing.select(lb, req).lines}

    assert str(line["id"]) not in crossed(None)
    assert str(line["id"]) in crossed(facts.KIND)


# -- the tier ------------------------------------------------------------------------------------------------


def test_a_fact_is_never_below_the_lines_that_name_the_person(
    lb: Logbook, cards: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """RFC 0053: Kari's profile was joined on a line above tier 2, though the line her walk ends on is her
    address book's. Every fact about her is at the higher tier, whoever says it; Ola's stay at 2."""
    alias = {
        "schema": "resolution/v1",
        "ref": {"kind": "handle", "value": "linkedin:kari-nordmann"},
        "alias_of": {"kind": "email", "value": KARI["email"]},
        "label": KARI["name"],
        "method": "owner",
    }
    lb.append(at="2026-06-20T08:00:00Z", source="manual", kind="resolution", tier=3, payload=alias)
    assert person(lb, KARI).tier == 3 and person(lb, OLA).tier == 2
    run(capsys, "facts", "--from-contacts", str(cards))
    say(lb, KARI, "met", "at the regatta", facts.OWNER)
    with lb.index() as idx:
        tiers = {(line["payload"]["label"], line["tier"]) for line in idx.by_kind(facts.KIND)}
    assert tiers == {("Kari Nordmann", 3), ("Ola Nordmann", 2)}


def test_an_answer_keeps_the_tier_of_the_lines_that_name_the_person(lb: Logbook) -> None:
    say(lb, KARI, "city", "Oslo", facts.CONTACTS)
    say(lb, KARI, "city", "Bergen", facts.CALENDAR)
    line = resolution(IOS, ("handle", "linkedin:kari-nordmann"), KARI["id"], KARI["name"])
    lb.append_many([{**line, "tier": 3}])
    (q,) = [q for q in facts.questions(lb) if q.person.entity == KARI["id"]]
    _q, _batch, lines = facts.answer(lb, q.id)
    assert {x["tier"] for x in lines} == {3}
