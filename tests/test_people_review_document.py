"""`people review --export-review FILE` and `--apply-review FILE` (and the same on `review person`): the
queue as a document the owner marks at their own pace, applied by the stable pair id, never by the
queue's numbers. The review fixture (`review_people.py`): nobody in it exists; the owner is Ines
Nordmann of Oslo, Kari and Ola Nordmann are among the people she knows, every address is at
example.org and every number in the UK range 07700 900xxx."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest
from circle import mail
from duplicates import resolution
from review_people import OWNER, PEOPLE, TRANSCRIPT_SPEAKER, review_record

from logbook import cli
from logbook.contrib import people_review
from logbook.core.store import Logbook

COLUMNS = ["decision", "id", "score", "observed", "names", "sources", "canonical", "evidence"]
JAKOB = PEOPLE[24]  # observed only: mail and messages nobody placed


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    cli.main([*args])
    return capsys.readouterr().out


def _refused(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    with pytest.raises(SystemExit) as e:
        cli.main([*args])
    assert e.value.code == 2, args
    return capsys.readouterr().err


def _proposals(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = json.loads(_run(capsys, "people", "review", "--json"))["proposals"]
    return found


def _pair(proposals: list[dict[str, Any]], key: tuple[str, str], canonical: str) -> dict[str, Any]:
    for p in proposals:
        observed = (p["observed"]["key"]["kind"], p["observed"]["key"]["value"])
        if observed == key and (p["canonical"] or {}).get("id") == canonical:
            return p
    raise AssertionError(f"no proposal {key} → {canonical}")


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _mark(path: Path, marks: dict[str, str], delimiter: str = ",") -> None:
    """The owner's spreadsheet: `decision` written on the rows of these ids, saved back as CSV."""
    rows = _rows(path)
    for row in rows:
        row["decision"] = marks.get(row["id"], row["decision"])
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, delimiter=delimiter)
        writer.writeheader()
        writer.writerows(rows)


def _new_lines(lb: Logbook, seq: int) -> list[dict[str, Any]]:
    return [line for line in lb.lines() if int(line["seq"]) > seq]


def _astrid_eva_hanna_maren(proposals: list[dict[str, Any]]) -> tuple[str, str, str, str]:
    astrid, eva, hanna, maren = PEOPLE[15], PEOPLE[11], PEOPLE[21], PEOPLE[19]
    return (
        _pair(proposals, ("phone", astrid["phone"]), astrid["id"])["id"],
        _pair(proposals, ("phone", eva["phone"]), eva["id"])["id"],
        _pair(proposals, ("email", hanna["email"]), hanna["id"])["id"],
        _pair(proposals, ("name", "eide m"), maren["id"])["id"],
    )


# -- export --------------------------------------------------------------------------------------------------


def test_export_writes_one_row_per_proposal_in_the_queue_order_and_nothing_to_the_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    head, seq = lb.meta["head"], lb.meta["seq"]
    path = tmp_path / "queue.csv"
    out = _run(capsys, "people", "review", "--export-review", str(path))
    assert "wrote 15 rows" in out and str(path) in out and "--apply-review" in out, "the count, the next step"
    assert lb.meta["seq"] == seq and lb.meta["head"] == head, "exporting writes nothing to the record"
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "UTF-8 with its mark, so Excel reads the names right"
    assert b"\r\n" in raw, "CSV's own line ends, on every platform"
    with path.open(encoding="utf-8-sig", newline="") as fh:
        assert next(csv.reader(fh)) == COLUMNS
    rows = _rows(path)
    assert [row["id"] for row in rows] == [p["id"] for p in proposals], "the queue's order, its ids"
    assert all(row["decision"] == "" for row in rows), "nothing decided for the owner"
    assert [int(row["score"]) for row in rows] == [p["score"] for p in proposals]
    astrid = PEOPLE[15]
    row = next(
        row for row in rows if row["id"] == _pair(proposals, ("phone", astrid["phone"]), astrid["id"])["id"]
    )
    assert row["observed"] == astrid["phone"], "the identifier as the lines wrote it"
    assert row["names"] == "Astrid Bakke; Astrid", "every name seen, the most shown first"
    assert row["canonical"] == "Astrid Bakke"
    assert row["sources"] == "whatsapp 3", "the sources and how many lines each"
    assert row["evidence"] == "same name Astrid Bakke · together on 1 day", "as the terminal row prints it"
    eva = PEOPLE[11]
    row = next(row for row in rows if row["id"] == _pair(proposals, ("phone", eva["phone"]), eva["id"])["id"])
    assert row["observed"] == f"{eva['phone'][1:]}@s.whatsapp.net", "a JID as written, not the key"
    maren = next(row for row in rows if row["observed"] == TRANSCRIPT_SPEAKER)
    assert maren["names"] == "M. Eide" and maren["canonical"] == "Maren Eide"


def test_review_person_exports_the_same_file_byte_for_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    review_record(tmp_path, monkeypatch)
    one, two = tmp_path / "one.csv", tmp_path / "two.csv"
    out_one = _run(capsys, "people", "review", "--export-review", str(one))
    out_two = _run(capsys, "review", "person", "--export-review", str(two))
    assert one.read_bytes() == two.read_bytes()
    assert out_one.replace(str(one), "FILE") == out_two.replace(str(two), "FILE")


def test_export_and_apply_say_themselves_as_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    path = tmp_path / "queue.csv"
    data = json.loads(_run(capsys, "people", "review", "--export-review", str(path), "--json"))
    assert data == {"exported": 15, "file": str(path)}
    astrid, _eva, hanna, _maren = _astrid_eva_hanna_maren(proposals)
    _mark(path, {astrid: "yes", hanna: "no"})
    seq = lb.meta["seq"]
    data = json.loads(_run(capsys, "people", "review", "--apply-review", str(path), "--json"))
    assert [(w["proposal"], w["verdict"]) for w in data["written"]] == [
        (astrid, "accepted"),
        (hanna, "rejected"),
    ]
    assert data["skipped"] == [] and data["unmarked"] == 13
    assert len(_new_lines(lb, seq)) == 2


# -- apply ---------------------------------------------------------------------------------------------------


def test_apply_writes_yes_as_accept_and_no_as_reject_and_skips_the_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    astrid, eva, hanna, maren = _astrid_eva_hanna_maren(proposals)
    _mark(path, {astrid: "yes", eva: " Accept ", hanna: "no", maren: "REJECT"})
    head, seq = lb.meta["head"], lb.meta["seq"]
    out = _run(capsys, "people", "review", "--apply-review", str(path))
    assert "accepted +447700900115 → Astrid Bakke: 1 line" in out
    assert "accepted +447700900111 → Eva Nordmann: 1 line" in out
    assert f"rejected {PEOPLE[21]['email']} ≠ Hanna Foss: 1 line" in out
    assert "rejected M. Eide ≠ Maren Eide: 1 line" in out
    assert "2 accepted, 2 rejected, 0 skipped, 11 left unmarked" in out
    assert lb.verify()[2] == []
    new = _new_lines(lb, seq)
    assert len(new) == 4
    accepted = [line for line in new if line["kind"] == "resolution"]
    rejected = [line for line in new if line["kind"] == people_review.KIND]
    assert sorted(line["payload"]["extra"]["review"] for line in accepted) == sorted([astrid, eva])
    assert sorted(line["payload"]["extra"]["review"] for line in rejected) == sorted([hanna, maren])
    for line in new:
        assert line["source"] == "manual" and line["payload"]["method"] == "owner"
        assert line["payload"]["logbook_head"] == head, "written against the head the file was applied at"
    (astrid_line,) = [line for line in accepted if line["payload"]["extra"]["review"] == astrid]
    assert astrid_line["payload"]["alias_of"] == {"kind": "email", "value": PEOPLE[15]["email"]}, (
        "the line --accept writes"
    )
    again = {p["id"] for p in _proposals(capsys)}
    assert len(again) == len(proposals) - 4 and not again & {astrid, eva, hanna, maren}


def test_apply_by_id_still_hits_the_marked_pairs_after_the_record_grew(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    astrid, _eva, hanna, _maren = _astrid_eva_hanna_maren(proposals)
    _mark(path, {astrid: "yes", hanna: "no"})
    before = {p["id"]: p["number"] for p in proposals}
    # the record grows between the export and the apply: Jakob Holm is placed by an address spelled with
    # capitals, which his own mail does not resolve as written, so a new pair ranks near the top
    jakob = "019cadd3-6bc0-7dcd-9133-000000000224"
    spelled = JAKOB["email"].replace("jakob.holm", "Jakob.Holm")
    lb.append_many(
        [
            resolution("ios-contacts", ("email", spelled), jakob, JAKOB["name"]),
            mail(
                "2026-06-28T08:00:00Z", {"name": "Kari Nordmann", "email": "kari@example.org"}, OWNER, "Hei"
            ),
        ]
    )
    grown = _proposals(capsys)
    after = {p["id"]: p["number"] for p in grown}
    new = set(after) - set(before)
    assert new, "the grown record proposes pairs the file has never seen"
    assert after[astrid] != before[astrid] and after[hanna] != before[hanna], "the numbers shifted"
    seq = lb.meta["seq"]
    out = _run(capsys, "people", "review", "--apply-review", str(path))
    assert "1 accepted, 1 rejected, 0 skipped" in out
    written = _new_lines(lb, seq)
    assert [line["payload"]["extra"]["review"] for line in written] == [astrid, hanna], "by id, exactly"
    left = {p["id"] for p in _proposals(capsys)}
    assert new <= left, "the pairs the file never named are still the owner's to decide"


def test_a_stale_id_is_skipped_and_listed_never_guessed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    astrid, eva, hanna, _maren = _astrid_eva_hanna_maren(proposals)
    gone = "0123456789abcdef"  # well formed, and no pair of this record
    rows = _rows(path)
    rows.append({**rows[0], "id": gone, "decision": ""})
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    _mark(path, {astrid: "yes", eva: "no", hanna: "no", gone: "yes"})
    # Astrid is placed and Eva rejected at the terminal after the export
    astrid_n = next(p["number"] for p in proposals if p["id"] == astrid)
    eva_n = next(p["number"] for p in proposals if p["id"] == eva)
    _run(capsys, "people", "review", "--accept", str(astrid_n), "--reject", str(eva_n))
    seq = lb.meta["seq"]
    out = _run(capsys, "people", "review", "--apply-review", str(path))
    assert "0 accepted, 1 rejected, 3 skipped" in out
    skipped = next(text for text in out.splitlines() if text.startswith("skipped"))
    for pid in (astrid, eva, gone):
        assert pid in skipped, "every skipped id listed"
    assert "not in the queue" in skipped
    (line,) = _new_lines(lb, seq)
    assert line["payload"]["extra"]["review"] == hanna, "only the row still in the queue"


@pytest.mark.parametrize(
    ("decision", "id_", "said"),
    [
        ("maybe", None, "row 3"),
        ("yes", "", "row 3"),
        ("yes", "1.23457E+15", "row 3"),
        ("no", "1234567890abcd", "row 3"),
    ],
)
def test_a_malformed_row_stops_the_run_with_nothing_written(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    decision: str,
    id_: str | None,
    said: str,
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    rows = _rows(path)
    rows[0]["decision"] = "yes"  # a good row before the bad one: still nothing is written
    rows[1]["decision"] = decision
    if id_ is not None:
        rows[1]["id"] = id_
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    seq = lb.meta["seq"]
    err = _refused(capsys, "people", "review", "--apply-review", str(path))
    assert err.startswith("people review: ") and said in err and len(err.strip().splitlines()) == 1
    assert lb.meta["seq"] == seq, "checked before the first line"
    assert len(_proposals(capsys)) == len(proposals)


def test_a_file_that_is_no_review_file_or_names_a_pair_twice_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    seq = lb.meta["seq"]
    other = tmp_path / "other.csv"
    other.write_text("name,phone\nKari Nordmann,+447700900101\n", encoding="utf-8")
    assert "no decision" in _refused(capsys, "people", "review", "--apply-review", str(other))
    assert "people review" in _refused(
        capsys, "people", "review", "--apply-review", str(tmp_path / "gone.csv")
    )
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    rows = _rows(path)
    astrid, *_ = _astrid_eva_hanna_maren(proposals)
    twice = [*rows, {**next(r for r in rows if r["id"] == astrid), "decision": "no"}]
    for row in twice[:-1]:
        row["decision"] = "yes" if row["id"] == astrid else ""
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(twice)
    err = _refused(capsys, "people", "review", "--apply-review", str(path))
    assert astrid in err and "twice" in err
    assert lb.meta["seq"] == seq


def test_two_yeses_that_place_one_observed_person_with_two_people_write_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    maren, mona = PEOPLE[19], "019cadd3-6bc0-7dcd-9133-000000000199"
    lb.append_many([resolution("ios-contacts", ("email", "mona.eide@example.org"), mona, "Mona Eide")])
    proposals = _proposals(capsys)
    first = _pair(proposals, ("name", "eide m"), maren["id"])["id"]
    second = _pair(proposals, ("name", "eide m"), mona)["id"]
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    _mark(path, {first: "yes", second: "yes"})
    seq = lb.meta["seq"]
    err = _refused(capsys, "people", "review", "--apply-review", str(path))
    assert "two people" in err and lb.meta["seq"] == seq


def test_a_pair_rejected_from_the_file_is_never_proposed_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    _astrid, _eva, hanna, _maren = _astrid_eva_hanna_maren(proposals)
    _mark(path, {hanna: "no"})
    _run(capsys, "people", "review", "--apply-review", str(path))
    assert hanna not in {p["id"] for p in _proposals(capsys)}
    lb.append_many(  # more of Hanna's mail, the pair's evidence only grows
        [mail("2026-06-29T08:00:00Z", {"name": "Hanna Foss", "email": PEOPLE[21]["email"]}, OWNER, "Igjen")]
    )
    assert hanna not in {p["id"] for p in _proposals(capsys)}, "never proposed again"
    again = tmp_path / "again.csv"
    _run(capsys, "people", "review", "--export-review", str(again))
    assert hanna not in {row["id"] for row in _rows(again)}
    seq = lb.meta["seq"]
    out = _run(capsys, "people", "review", "--apply-review", str(path))
    assert "0 rejected, 1 skipped" in out and hanna in out, "the same file again writes nothing twice"
    assert lb.meta["seq"] == seq


def test_names_with_commas_and_quotes_survive_the_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    ola = "019cadd3-6bc0-7dcd-9133-000000000202"
    label = 'Nordmann, Ola "Skipper"'
    shown = 'Ola "Skipper", Nordmann'
    lb.append_many(
        [
            resolution("ios-contacts", ("phone", "+447700900162"), ola, label),
            mail("2026-06-28T09:00:00Z", {"name": shown, "email": "skipper@example.org"}, OWNER, "Båten"),
            mail("2026-06-28T09:05:00Z", {"name": "=Kari Nordmann", "email": "kari@example.org"}, OWNER, "x"),
        ]
    )
    proposals = _proposals(capsys)
    pair = _pair(proposals, ("email", "skipper@example.org"), ola)
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    row = next(row for row in _rows(path) if row["id"] == pair["id"])
    assert row["names"] == shown and row["canonical"] == label, "quoted, never split"
    assert row["evidence"] == " · ".join(pair["evidence"])
    formula = next(row for row in _rows(path) if row["observed"] == "kari@example.org")
    assert formula["names"] == "'=Kari Nordmann" and formula["canonical"] == "Kari Nordmann", (
        "a name is never a formula in the owner's spreadsheet"
    )
    assert not any(cell.startswith("=") for r in _rows(path) for cell in r.values())
    _mark(path, {pair["id"]: "yes"})
    seq = lb.meta["seq"]
    out = _run(capsys, "people", "review", "--apply-review", str(path))
    assert f"accepted skipper@example.org → {label}: 1 line" in out
    (line,) = _new_lines(lb, seq)
    assert line["payload"]["label"] == label and line["payload"]["ref"]["value"] == "skipper@example.org"


def test_a_file_saved_back_with_semicolons_applies_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    proposals = _proposals(capsys)
    path = tmp_path / "queue.csv"
    _run(capsys, "people", "review", "--export-review", str(path))
    astrid, *_ = _astrid_eva_hanna_maren(proposals)
    _mark(path, {astrid: "yes"}, delimiter=";")  # Excel in a Norwegian locale saves so
    seq = lb.meta["seq"]
    out = _run(capsys, "people", "review", "--apply-review", str(path))
    assert "1 accepted" in out and len(_new_lines(lb, seq)) == 1
    quoted = tmp_path / "quoted.csv"  # every cell quoted, header too, no byte order mark
    with quoted.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        with path.open(encoding="utf-8-sig", newline="") as saved:
            rows = list(csv.DictReader(saved, delimiter=";"))
        writer.writerows({**row, "decision": "yes" if row["id"] == astrid else ""} for row in rows)
    out = _run(capsys, "people", "review", "--apply-review", str(quoted))
    assert "0 accepted, 0 rejected, 1 skipped" in out, "read, and Astrid already placed: skipped"


# -- what goes with what ---------------------------------------------------------------------------------


def test_the_document_flags_do_not_go_with_the_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = review_record(tmp_path, monkeypatch)
    seq = lb.meta["seq"]
    path = tmp_path / "queue.csv"
    for prog in (("people", "review"), ("review", "person")):
        for flag in ("--export-review", "--apply-review"):
            for told in (("--accept", "1"), ("--reject", "1"), ("--all-above", "50")):
                err = _refused(capsys, *prog, flag, str(path), *told)
                assert err.startswith(f"{' '.join(prog)}: ") and told[0] in err and flag in err, (prog, told)
    assert not path.exists() and lb.meta["seq"] == seq
    err = _refused(capsys, "review", "org", "--export-review", str(path))
    assert "review person" in err
    err = _refused(capsys, "review", "--apply-review", str(path))
    assert "--apply-review" in err
    err = _refused(capsys, "people", "--export-review", str(path))
    assert "people merge" in err and "people review" in err
    err = _refused(capsys, "people", "review", "--propose")
    assert "people merge" in err
    assert not path.exists() and lb.meta["seq"] == seq
