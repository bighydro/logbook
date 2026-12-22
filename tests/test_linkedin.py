"""LinkedIn's data export (CSV) → message/v1 and social/v1.

The fixture under tests/fixtures/linkedin/archive is invented. Nobody in it exists: Kari Nordmann lives
in Oslo and does not."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from logbook.contrib import adapters
from logbook.contrib.adapters import instagram, linkedin
from logbook.core import social
from logbook.core.store import Logbook

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "linkedin" / "archive"
SCHEMA = json.loads((ROOT / "schema" / "observation.schema.json").read_text(encoding="utf-8"))
OSLO = "Europe/Oslo"
OLA, GROUP, PER, GONE = "2-synthOla==", "2-synthGroup==", "2-synthPer==", "2-synthGone=="
IN = "https://www.linkedin.com/in/"
HEADER = (
    "CONVERSATION ID,CONVERSATION TITLE,FROM,SENDER PROFILE URL,TO,RECIPIENT PROFILE URLS,DATE,SUBJECT,"
    "CONTENT,FOLDER\n"
)


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "Complete_LinkedInDataExport_05-20-2026"
    shutil.copytree(FIXTURE, folder)
    return folder


def _zip(folder: Path, to: Path) -> Path:
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED) as z:
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                z.write(file, file.relative_to(folder).as_posix())
    return to


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _lines(path: Path, **kw: Any) -> list[dict[str, Any]]:
    return list(linkedin.run(path, timezone=OSLO, **kw))


def _of(lines: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return [line for line in lines if line["kind"] == kind]


def _chat(lines: list[dict[str, Any]], chat: str) -> list[dict[str, Any]]:
    return [m for m in _of(lines, "message") if m["payload"]["chat"]["id"] == chat]


def _raw(lines: list[dict[str, Any]]) -> list[str]:
    return [line["payload"]["raw_id"] for line in lines]


# -- registry and sniff ---------------------------------------------------------------------------------


def test_the_registry_finds_the_folder_the_zip_and_each_file(tmp_path):
    folder = _folder(tmp_path)
    assert adapters.find(folder).NAME == "linkedin"
    assert adapters.find(_zip(folder, tmp_path / "export.zip")).NAME == "linkedin"
    assert adapters.find(folder / "messages.csv").NAME == "linkedin"
    assert adapters.find(folder / "Connections.csv").NAME == "linkedin"
    assert adapters.named("linkedin-export") is linkedin


def test_sniff_says_no_to_other_things(tmp_path):
    assert linkedin.sniff(tmp_path / "missing") is False
    assert linkedin.sniff(_write(tmp_path / "a" / "messages.csv", "id,text\n1,hello\n")) is False
    assert linkedin.sniff(_write(tmp_path / "b" / "Connections.csv", "\x00\x01")) is False
    assert linkedin.sniff(_write(tmp_path / "c.zip", "not a zip")) is False
    assert instagram.sniff(_folder(tmp_path)) is False


def test_a_folder_with_one_stray_file_is_walked_not_claimed(tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    shutil.copy(FIXTURE / "Connections.csv", downloads / "Connections.csv")
    assert linkedin.sniff(downloads) is False
    assert len(_lines(downloads)) == 3  # named, it is read


# -- messages -------------------------------------------------------------------------------------------


def test_every_line_is_a_valid_envelope_at_tier_2(tmp_path):
    lines = _lines(_folder(tmp_path))
    assert len(lines) == 11 and len(set(_raw(lines))) == 11
    for n, line in enumerate(lines):
        assert line["tier"] == 2 and line["source"] == "linkedin"
        assert "NEVER-READ" not in json.dumps(line)
        full = {
            **line, "id": f"019cadd3-6bc0-7dcd-9133-{n:012d}", "tz": OSLO, "seq": n + 1,
            "recorded_at": "2026-05-20T00:00:00Z", "prev": "0" * 64, "hash": "0" * 64,
        }  # fmt: skip
        assert list(Draft202012Validator(SCHEMA).iter_errors(full)) == []


def test_a_direct_chat_reads_who_when_and_what(tmp_path):
    first, mine, ok, again = _chat(_lines(_folder(tmp_path)), OLA)
    assert first["at"] == "2026-05-16T10:15:03Z"
    assert first["payload"]["chat"] == {"id": OLA, "type": "direct", "name": "Ola Nordmann"}
    assert first["payload"]["from_me"] is False
    assert first["payload"]["sender"] == {
        "kind": "handle", "value": "linkedin:ola-nordmann-example", "name": "Ola Nordmann",
    }  # fmt: skip
    assert first["payload"]["text"] == "Hei Kari, båten er klar."
    assert first["payload"]["extra"] == {"folder": "INBOX", "subject": "Båten"}
    assert mine["payload"]["from_me"] is True and "sender" not in mine["payload"]
    assert mine["payload"]["text"] == "Takk! Jeg tar med fendere ⛵\nog kaffe."
    assert again["payload"]["raw_id"] == ok["payload"]["raw_id"] + ":2"  # said twice in one second


def test_a_group_a_closed_account_and_an_attachment(tmp_path):
    lines = _lines(_folder(tmp_path))
    theirs, mine = _chat(lines, GROUP)
    assert theirs["payload"]["chat"] == {"id": GROUP, "type": "group", "name": "Seilgjengen"}
    assert theirs["payload"]["sender"]["value"] == "linkedin:ingrid-berg-example"
    assert mine["payload"]["from_me"] is True
    (gone,) = _chat(lines, GONE)
    assert gone["payload"]["sender"] == {
        "kind": "provider_id", "value": "linkedin:LinkedIn Member", "name": "LinkedIn Member",
    }  # fmt: skip
    (sent,) = _chat(lines, PER)
    assert sent["payload"]["media_kind"] == "other" and "text" not in sent["payload"]
    assert sent["payload"]["extra"]["attachments"] == ["https://files.example.org/chart.pdf"]  # no token


def test_what_is_left_out_is_counted(tmp_path):
    counts: dict[str, int] = {}
    _lines(_folder(tmp_path), counts=counts)
    assert counts == {
        "skipped_draft": 1, "skipped_no_body": 1, "skipped_bad_date": 2, "skipped_no_counterpart": 1,
    }  # fmt: skip


def test_zip_folder_and_an_older_header_give_the_same_lines(tmp_path):
    folder = _folder(tmp_path)
    lines = _lines(folder)
    assert _lines(_zip(folder, tmp_path / "export.zip")) == lines
    csv = folder / "messages.csv"
    text = csv.read_text(encoding="utf-8-sig")
    _write(csv, "\ufeff" + text.replace("CONVERSATION ID", "Conversation Id", 1))
    assert _lines(folder) == lines


def test_line_endings_do_not_change_a_message_or_its_id(tmp_path):
    folder = _folder(tmp_path)
    csv = folder / "messages.csv"
    unix = csv.read_bytes().replace(b"\r\n", b"\n")
    csv.write_bytes(unix)
    lines = _lines(folder)
    csv.write_bytes(unix.replace(b"\n", b"\r\n"))
    assert _lines(folder) == lines


def test_since_leaves_out_what_is_before(tmp_path):
    lines = _lines(_folder(tmp_path), since="2026-05-17T00:00:00Z")
    assert lines and all(line["at"] >= "2026-05-17T00:00:00Z" for line in lines)


def test_an_attachment_link_that_changes_is_the_same_message(tmp_path):
    folder = _folder(tmp_path)
    before = _raw(_lines(folder))
    csv = folder / "messages.csv"
    _write(csv, csv.read_text(encoding="utf-8").replace("chart.pdf?token=synthetic", "moved.pdf?token=new"))
    assert _raw(_lines(folder)) == before


def test_a_very_long_message_is_read(tmp_path):
    row = _pair("c1", "Ola Nordmann", "ola-example").replace(",Hi,", f",{'a' * 200_000},")
    _write(tmp_path / "x" / "messages.csv", HEADER + row)
    (line,) = _lines(tmp_path / "x", owner_aliases={"names": ["Kari Nordmann"]})
    assert len(line["payload"]["text"]) == 200_000


# -- the owner ------------------------------------------------------------------------------------------


def _pair(chat: str, who: str, slug: str, when: str = "2026-05-16 10:00:00 UTC") -> str:
    return f"{chat},,{who},{IN}{slug},Kari Nordmann,{IN}kari-example,{when},,Hi,INBOX\n"


def test_without_a_profile_the_one_person_in_every_chat_is_the_owner(tmp_path):
    rows = HEADER + _pair("c1", "Ola Nordmann", "ola-example") + _pair("c2", "Per Hansen", "per-example")
    counts: dict[str, int] = {}
    lines = _lines(_write(tmp_path / "messages.csv", rows), counts=counts)
    assert [m["payload"]["from_me"] for m in lines] == [False, False]
    assert counts == {"owner_in_every_chat": 1}


def test_when_nobody_can_be_told_to_be_the_owner_nothing_is_read(tmp_path):
    path = _write(tmp_path / "messages.csv", HEADER + _pair("c1", "Ola Nordmann", "ola-example"))
    with pytest.raises(adapters.Unreadable, match=r"policy/owner\.json"):
        _lines(path)
    assert len(_lines(path, owner_aliases={"handles": ["linkedin:kari-example"]})) == 1


def test_a_namesake_is_not_the_owner(tmp_path):
    folder = tmp_path / "x"
    rows = _pair("c1", "Kari Nordmann", "another-kari-example") + _pair("c2", "Per Hansen", "per-example")
    _write(folder / "messages.csv", HEADER + rows)
    _write(folder / "Profile.csv", "First Name,Last Name\nKari,Nordmann\n")
    assert [m["payload"]["from_me"] for m in _lines(folder)] == [False, False]


# -- connections ----------------------------------------------------------------------------------------


def test_a_connection_is_a_social_line_on_its_day(tmp_path):
    ola, ingrid, per = _of(_lines(_folder(tmp_path)), "social")
    assert ola["at"] == "2026-05-05T22:00:00Z"  # 6 May begins in Oslo
    payload = ola["payload"]
    assert payload["schema"] == "social/v1" and payload["action"] == "connect"
    assert payload["network"] == "linkedin" and payload["url"] == f"{IN}ola-nordmann-example"
    assert payload["counterpart"] == {"kind": "handle", "value": "linkedin:ola-nordmann-example"}
    assert payload["raw_id"].startswith("connect:2026-05-06:")
    assert payload["extra"] == {
        "list": "connections", "date": "2026-05-06", "name": "Ola Nordmann",
        "email": "ola.nordmann@example.org", "company": "Example Boats", "position": "Sailmaker",
    }  # fmt: skip
    assert ingrid["payload"]["extra"]["company"] == "Berg, Example & Co"
    assert per["at"] == "2024-03-13T23:00:00Z"
    assert social.text(payload) == "connected with @ola-nordmann-example"


def test_the_export_since_december_2026_gives_the_same_connections(tmp_path):
    """LinkedIn dropped the email, company and position columns: the lines keep their ids."""
    folder = _folder(tmp_path)
    before = _raw(_of(_lines(folder), "social"))
    _write(
        folder / "Connections.csv",
        "First Name,Last Name,URL,Connected On\n"
        f"Ola,Nordmann,{IN}ola-nordmann-example,06 May 2026\n"
        f"Ingrid,Berg,{IN}ingrid-berg-example,06 May 2026\n"
        f"Per,Hansen,{IN}per-hansen-example,14 Mar 2024\n",
    )
    after = _of(_lines(folder), "social")
    assert _raw(after) == before
    assert after[0]["payload"]["extra"] == {
        "list": "connections", "date": "2026-05-06", "name": "Ola Nordmann",
    }  # fmt: skip


# -- what does not read ---------------------------------------------------------------------------------


def test_what_is_no_export_or_does_not_decode_says_so(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(adapters.Unreadable, match="not a LinkedIn export"):
        _lines(tmp_path / "empty")
    folder = _folder(tmp_path)
    with (folder / "messages.csv").open("ab") as fh:
        fh.write(b"\xff\xfe")
    with pytest.raises(adapters.Unreadable, match=r"messages\.csv"):
        _lines(folder)


# -- no doubles with Beeper -----------------------------------------------------------------------------


def _beeper(
    at: str,
    text: str,
    chat: str,
    sender: str | None,
    source: str = "beeper-linkedin",
    network: str = "linkedin",
) -> dict[str, Any]:
    """A line as `sync beeper` (or, with source `beeper`, the phone's cache) writes it."""
    payload: dict[str, Any] = {
        "schema": "message/v1",
        "raw_id": f"account/{chat}/{at}/{text}",
        "chat": {"id": f"!{chat}:example.org", "type": "direct", "name": chat},
        "from_me": sender is None,
        "text": text,
        "extra": {"network": network},
    }
    if sender is not None:
        payload["sender"] = {"kind": "handle", "value": f"@linkedin_{sender}:example.org", "name": sender}
    return {
        "at": at, "end": None, "tz": None, "source": source, "kind": "message", "tier": 2, "payload": payload,
    }  # fmt: skip


def _held(path: Path, held: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    counts: dict[str, int] = {}
    lines = _lines(path, counts=counts, bridged=lambda network, first, last: held)
    return _of(lines, "message"), counts.get("skipped_held_by_beeper", 0)


def test_a_message_beeper_brought_is_not_written_again(tmp_path):
    held = [
        _beeper("2026-05-16T10:15:04Z", "Hei Kari, båten er klar.", "Ola Nordmann", "Ola Nordmann"),
        _beeper("2026-05-16T10:20:00Z", "Takk! Jeg tar med fendere ⛵  og kaffe.", "Ola Nordmann", None),
        _beeper("2026-05-16T10:21:00Z", "ok", "Ola Nordmann", "Ola Nordmann"),
    ]
    messages, skipped = _held(_folder(tmp_path), held)
    assert skipped == 3
    assert [m["payload"]["text"] for m in _chat(messages, OLA)] == ["ok"]  # said twice, held once


def test_the_same_words_to_someone_else_or_at_another_time_are_kept(tmp_path):
    held = [
        _beeper("2026-05-16T10:15:03Z", "Hei Kari, båten er klar.", "Per Hansen", "Per Hansen"),
        _beeper("2026-05-16T10:20:00Z", "Takk! Jeg tar med fendere ⛵\nog kaffe.", "Per Hansen", None),
        _beeper("2026-05-16T12:21:00Z", "ok", "Ola Nordmann", "Ola Nordmann"),
    ]
    messages, skipped = _held(_folder(tmp_path), held)
    assert skipped == 0 and len(messages) == 8


def test_a_group_under_another_title_is_known_by_a_message_both_hold(tmp_path):
    held = [
        _beeper("2026-05-17T08:00:00Z", "Regatta on Sunday?", "Ingrid, Ola", "Ingrid Berg"),
        _beeper("2026-05-17T08:05:00Z", "Yes!", "Ingrid, Ola", None),
    ]
    messages, skipped = _held(_folder(tmp_path), held)
    assert skipped == 2 and _chat(messages, GROUP) == []


def test_the_nearest_of_two_is_the_one_held(tmp_path):
    rows = HEADER + _pair("c1", "Ola Nordmann", "ola-example", "2026-05-16 10:00:00 UTC")
    rows += _pair("c1", "Ola Nordmann", "ola-example", "2026-05-16 10:00:40 UTC")
    path = _write(tmp_path / "messages.csv", rows)
    held = [_beeper("2026-05-16T10:00:40Z", "Hi", "Ola Nordmann", "Ola Nordmann")]
    lines = _lines(
        path, owner_aliases={"names": ["Kari Nordmann"]}, bridged=lambda network, first, last: held
    )
    assert [line["at"] for line in lines] == ["2026-05-16T10:00:00Z"]


# -- the command ----------------------------------------------------------------------------------------


def _cli(tmp_path: Path):
    env = {**os.environ, "LOGBOOK_HOME": str(tmp_path / "lb"), "PYTHONPATH": str(ROOT)}

    def run(*a: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "logbook.cli", *a],
            env=env,
            capture_output=True,
            encoding="utf-8",
            check=True,
        )

    return run


def test_cli_a_second_run_adds_nothing(tmp_path):
    run = _cli(tmp_path)
    run("init", str(tmp_path / "lb"), "--timezone", OSLO)
    archive = _zip(_folder(tmp_path), tmp_path / "export.zip")
    assert "11 lines would be added" in run("add", "linkedin", str(archive), "--dry-run").stdout
    assert "added 11 lines from linkedin" in run("add", "linkedin", str(archive)).stdout
    assert "added 0 lines from linkedin" in run("add", str(archive)).stdout
    assert "valid — 11 lines" in run("verify").stdout


def test_cli_leaves_out_what_beeper_holds_live_or_from_the_phone(tmp_path):
    run = _cli(tmp_path)
    run("init", str(tmp_path / "lb"), "--timezone", OSLO)
    lb = Logbook(tmp_path / "lb")
    other = _beeper("2026-05-16T10:21:00Z", "ok", "Ola Nordmann", "Ola Nordmann", "beeper", "whatsapp")
    lb.append_many(
        [
            _beeper("2026-05-16T10:15:03Z", "Hei Kari, båten er klar.", "Ola Nordmann", "Ola Nordmann"),
            _beeper("2026-05-17T08:05:00Z", "Yes!", "Seilgjengen", None, source="beeper"),
            other,  # WhatsApp's: not this network's, so it holds nothing here
        ]
    )
    archive = _zip(_folder(tmp_path), tmp_path / "export.zip")
    out = run("add", "linkedin", str(archive)).stdout
    assert "added 9 lines from linkedin" in out and "2 already in the record through Beeper" in out
    assert "added 0 lines from linkedin" in run("add", "linkedin", str(archive)).stdout


def test_a_sealed_record_without_its_identity_is_refused_not_doubled(tmp_path, monkeypatch, capsys):
    from logbook.commands import add

    lb = Logbook.init(tmp_path / "lb", OSLO)
    lb.append_many([_beeper("2026-05-16T10:15:03Z", "Hei", "Ola Nordmann", "Ola Nordmann")])
    monkeypatch.setattr(add, "is_sealed", lambda line: True)
    with pytest.raises(SystemExit) as stopped:
        add._append_with(lb, linkedin, _folder(tmp_path))
    assert stopped.value.code == 2 and "identity" in capsys.readouterr().err
    assert int(lb.meta["seq"]) == 1
