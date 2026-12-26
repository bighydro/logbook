"""`logbook export honcho FOLDER`: what a self-hosted Honcho may read about the owner's people, as a
crossing (#511). Four gates: the `honcho` entry of policy/crossing.json, signed days only, tier 1 and 2
only (never 3), and only lines on which every person is one the owner confirmed. The days go by when
they were signed, not by their date, so a day of 2014 signed in today's review goes on the next run.
Every string here is synthetic; the people live in Oslo and do not exist."""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

import pytest

from logbook import cli
from logbook.contrib import honcho_export
from logbook.core import crossing, policy, signing
from logbook.core.store import Logbook

TZ = "Europe/Oslo"
OLA = "019cadd3-6bc0-7dcd-9133-043f5aabf2a9"
PHONE_OLA, PHONE_STRANGER = "+4790000001", "+4790000003"
OLD_DAY, DAY, UNSIGNED_DAY = "2014-06-10", "2026-03-01", "2026-03-02"


def _note(at: str, text: str, tier: int = 2) -> dict[str, Any]:
    return {
        "at": at,
        "source": "manual",
        "kind": "note",
        "tier": tier,
        "payload": {"schema": "note/v1", "text": text},
    }


def _message(at: str, phone: str, text: str) -> dict[str, Any]:
    return {
        "at": at,
        "source": "whatsapp",
        "kind": "message",
        "tier": 2,
        "payload": {
            "schema": "message/v1",
            "raw_id": f"wa:{at}",
            "chat": {"id": f"{phone}@s.whatsapp.net", "type": "direct"},
            "from_me": False,
            "sender": {"kind": "phone", "value": phone},
            "text": text,
        },
    }


def _location(at: str) -> dict[str, Any]:
    return {
        "at": at,
        "source": "dawarich",
        "kind": "location",
        "tier": 1,
        "payload": {"schema": "location/v1", "lat": 59.91, "lon": 10.75, "raw_id": f"trk:{at}"},
    }


def _resolution(phone: str, label: str, entity: str) -> dict[str, Any]:
    return {
        "at": "2014-01-01T09:00:00Z",
        "source": "ios-contacts",
        "kind": "resolution",
        "tier": 2,
        "payload": {
            "schema": "resolution/v1",
            "ref": {"kind": "phone", "value": phone},
            "entity": {"type": "person", "id": entity, "registry": "logbook"},
            "label": label,
            "method": "exact",
        },
    }


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """Ola is confirmed (a resolution names his phone); the stranger's phone resolves to nobody.
    DAY is signed and holds: the owner's own note (tier 2), a tier-3 note, Ola's message, the
    stranger's message and a location. UNSIGNED_DAY holds a message from Ola and is not signed.
    OLD_DAY, in 2014, holds a message from Ola and is not signed yet: the life review signs it later."""
    lb = Logbook.init(tmp_path / "lb", TZ)
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    lb.append_many(
        [
            _resolution(PHONE_OLA, "Ola Nordmann", OLA),
            _message("2014-06-10T10:00:00Z", PHONE_OLA, "the boat is in the water"),
            _note("2026-03-01T08:00:00Z", "coffee by the harbour"),
            _note("2026-03-01T09:00:00Z", "paid the boat insurance", tier=3),
            _message("2026-03-01T10:00:00Z", PHONE_OLA, "mooring photos sent"),
            _message("2026-03-01T11:00:00Z", PHONE_STRANGER, "is this the right number"),
            _location("2026-03-01T12:00:00Z"),
            _message("2026-03-02T10:00:00Z", PHONE_OLA, "see you on Sunday"),
        ]
    )
    signing.sign(lb, DAY, at="2026-03-03T08:00:00Z")
    return lb


def _entry(lb: Logbook, **entry: Any) -> Path:
    path = policy.policy_path(lb.root)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data["honcho"] = {"max_tier": 2, **entry}
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _run(*args: str) -> None:
    cli.main(["export", "honcho", *args])


def _fails(*args: str) -> int:
    with pytest.raises(SystemExit) as e:
        _run(*args)
    return int(e.value.code or 0)


def _entries(out: Path) -> list[dict[str, Any]]:
    text = (out / "entries.jsonl").read_text(encoding="utf-8")
    return [json.loads(s) for s in text.splitlines() if s.strip()]


def _texts(out: Path) -> set[str]:
    return {str(e["payload"].get("text")) for e in _entries(out) if e["kind"] in ("note", "message")}


def _manifest(out: Path) -> dict[str, Any]:
    return json.loads((out / "manifest.json").read_text(encoding="utf-8"))


def _crossings(lb: Logbook) -> list[dict[str, Any]]:
    with lb.index() as idx:
        return [line for line in idx.by_kind(crossing.KIND) if line["payload"]["destination"] == "honcho"]


# -- the entry ----------------------------------------------------------------------------------


def test_no_entry_refuses_naming_the_file_and_writes_nothing(lb: Logbook, tmp_path: Path, capsys):
    seq = lb.meta["seq"]
    assert _fails(str(tmp_path / "out")) == 2
    err = capsys.readouterr().err
    assert str(policy.policy_path(lb.root)) in err and '"honcho"' in err
    assert not (tmp_path / "out").exists() and lb.meta["seq"] == seq


@pytest.mark.parametrize(
    "entry",
    [
        {"max_tier": 3},
        {"write": ["note_day"]},
        {"include_unsigned": True},
        {"until": "2020-01-01"},
    ],
    ids=["tier-3", "write", "include-unsigned", "expired"],
)
def test_an_entry_that_would_widen_what_leaves_is_refused(lb: Logbook, tmp_path: Path, capsys, entry):
    path = _entry(lb, **entry)
    seq = lb.meta["seq"]
    assert _fails(str(tmp_path / "out")) == 2
    assert str(path) in capsys.readouterr().err
    assert not (tmp_path / "out").exists() and lb.meta["seq"] == seq


def test_honcho_is_reserved_for_its_own_reader(lb: Logbook, tmp_path: Path, capsys):
    _entry(lb)
    with pytest.raises(SystemExit) as e:
        cli.main(
            [
                "export",
                "crossing",
                "--to",
                "honcho",
                "--since",
                "2026-03-01T00:00:00Z",
                "--out",
                str(tmp_path / "x"),
            ]
        )
    assert e.value.code == 2
    assert "reserved" in capsys.readouterr().err


# -- what crosses -------------------------------------------------------------------------------


def test_signed_tier_1_2_lines_with_confirmed_people_only(lb: Logbook, tmp_path: Path):
    _entry(lb, model="claude-opus-5-5", until="2099-12-31")
    out = tmp_path / "out"
    _run(str(out))
    # the owner's own note and Ola's message; not the tier-3 note, not the stranger's message, not the
    # location (not a kind Honcho reads), and nothing of the unsigned day or the unsigned old day
    assert _texts(out) == {"coffee by the harbour", "mooring photos sent"}
    assert {e["tier"] for e in _entries(out)} <= {1, 2}
    manifest = _manifest(out)
    assert manifest["recipient"] == "honcho"
    counts = manifest["counts"]
    assert counts["held_back_unresolved"] == 1
    assert counts["by_tier"]["3"] == 0
    # Ola's resolution crosses so the carrier can name him; nothing names the stranger
    overlay = (out / "resolution.jsonl").read_text(encoding="utf-8")
    assert OLA in overlay and PHONE_STRANGER not in overlay


def test_a_real_run_appends_one_crossing_line(lb: Logbook, tmp_path: Path):
    _entry(lb)
    seq = lb.meta["seq"]
    _run(str(tmp_path / "out"))
    assert lb.meta["seq"] == seq + 1
    [line] = _crossings(lb)
    assert line["tier"] == 1
    payload = line["payload"]
    assert payload["policy"]["max_tier"] == 2 and payload["policy"]["signed_only"] is True
    assert payload["extra"]["days"] == 1


def test_dry_run_writes_nothing_and_appends_nothing(lb: Logbook, tmp_path: Path, capsys):
    _entry(lb)
    seq = lb.meta["seq"]
    _run(str(tmp_path / "out"), "--dry-run")
    assert "dry run" in capsys.readouterr().out
    assert not (tmp_path / "out").exists() and lb.meta["seq"] == seq


# -- the life review: days go by when they were signed ------------------------------------------


def test_a_day_of_2014_signed_later_goes_on_the_next_run(lb: Logbook, tmp_path: Path):
    _entry(lb)
    _run(str(tmp_path / "first"))
    signing.sign(lb, OLD_DAY, at="2026-12-16T20:00:00Z")  # the review reaches 2014
    _run(str(tmp_path / "second"))
    assert _texts(tmp_path / "second") == {"the boat is in the water"}


def test_nothing_new_signed_writes_nothing(lb: Logbook, tmp_path: Path, capsys):
    _entry(lb)
    _run(str(tmp_path / "first"))
    seq = lb.meta["seq"]
    _run(str(tmp_path / "second"))
    assert "no day signed since" in capsys.readouterr().out
    assert not (tmp_path / "second").exists() and lb.meta["seq"] == seq


def test_again_sends_every_signed_day(lb: Logbook, tmp_path: Path):
    _entry(lb)
    signing.sign(lb, OLD_DAY, at="2026-12-16T20:00:00Z")
    _run(str(tmp_path / "first"))
    _run(str(tmp_path / "again"), "--again")
    assert _texts(tmp_path / "again") == {
        "coffee by the harbour",
        "mooring photos sent",
        "the boat is in the water",
    }


# -- no network -----------------------------------------------------------------------------------


def test_the_export_opens_no_connection(lb: Logbook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _entry(lb)

    def refuse(*_a: Any, **_k: Any) -> None:
        raise AssertionError("export honcho opened a socket")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    _run(str(tmp_path / "out"))
    assert (tmp_path / "out" / "manifest.json").exists()


def test_a_day_signed_while_an_export_is_written_goes_on_the_next_run(lb: Logbook, tmp_path: Path):
    """The run read what was signed, then another command signed OLD_DAY before the run's own crossing line
    was appended: that signature is older than the line, and the next run still takes the day."""
    _entry(lb)
    built = honcho_export.build(lb, honcho_export.request(lb))
    assert built.days == [DAY]
    signing.sign(lb, OLD_DAY, at="2026-03-05T08:00:00Z")
    honcho_export.export(lb, built, tmp_path / "first")
    assert honcho_export.days_to_send(lb, honcho_export.request(lb)) == [OLD_DAY]
