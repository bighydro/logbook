"""WhatsApp's "Export chat" → message/v1 lines (`whatsapp-export`). Every chat here is invented: Kari,
the owner, and the people around her in Oslo, with numbers from the fictional ranges."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from logbook.contrib import adapters
from logbook.contrib.adapters import whatsapp_export
from logbook.core.store import Logbook

ROOT = Path(__file__).resolve().parents[1]
L = "\u200e"
PIXELS = b"\xff\xd8\xff invented pixels"
VOICE = b"OggS invented voice"

IPHONE = f"""[01/03/2026, 10:12:00] Ola Nordmann: {L}Messages and calls are end-to-end encrypted.
[01/03/2026, 10:12:07] Ola Nordmann: mooring photos sent,
check your mail
{L}[01/03/2026, 10:13:00] Ola Nordmann: the berth {L}<attached: 00000003-PHOTO-2026-03-01-10-13-00.jpg>
[01/03/2026, 10:14:30] Kari Nordmann: Thanks: looks good {L}<This message was edited>
{L}[01/03/2026, 10:15:00] Kari Nordmann: {L}video omitted
{L}[01/03/2026, 10:16:00] Ola Nordmann: {L}This message was deleted.
{L}[01/03/2026, 10:17:00] Ola Nordmann: {L}Missed voice call, tap to call back
[14/03/2026, 18:00:00] Kari Nordmann: on my way
"""
ANDROID = """01/03/2026, 10:12 - Messages and calls are end-to-end encrypted. Tap to learn more.
01/03/2026, 10:12 - Ola Nordmann: mooring photos sent
01/03/2026, 10:13 - Ola Nordmann: IMG-20260301-WA0001.jpg (file attached)
the berth
01/03/2026, 10:14 - Kari Nordmann: <Media omitted>
01/03/2026, 10:15 - Kari Nordmann: PTT-20260301-WA0002.opus (file attached)
14/03/2026, 18:00 - Kari Nordmann: on my way
"""


def _zip(path: Path, text: str, name: str = "_chat.txt", **files: bytes) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo(name, (2026, 4, 2, 6, 0, 0)), text.encode("utf-8"))
        for file, data in files.items():
            z.writestr(file, data)
    return path


def _run(path: Path, **options: object) -> tuple[list[dict], dict[str, int]]:
    counts: dict[str, int] = {}
    options.setdefault("timezone", "Europe/Oslo")
    return list(whatsapp_export.run(path, counts=counts, **options)), counts


def _said(lines: list[dict]) -> list[tuple[str, bool, str | None]]:
    return [(ln["at"][11:16], ln["payload"]["from_me"], ln["payload"].get("text")) for ln in lines]


# -- the two shapes -----------------------------------------------------------------------------------


def test_an_iphones_zip(tmp_path: Path):
    photo = "00000003-PHOTO-2026-03-01-10-13-00.jpg"
    path = _zip(tmp_path / "WhatsApp Chat - Ola Nordmann.zip", IPHONE, **{photo: PIXELS})
    lines, counts = _run(path)
    assert _said(lines) == [
        ("09:12", False, "mooring photos sent,\ncheck your mail"),
        ("09:13", False, "the berth"),
        ("09:14", True, "Thanks: looks good"),
        ("09:15", True, None),
        ("09:16", False, None),
        ("17:00", True, "on my way"),
    ]
    first = lines[0]
    raw_id = first["payload"].pop("raw_id")
    assert raw_id.startswith("export:")
    assert first == {
        "at": "2026-03-01T09:12:07Z",
        "end": None,
        "tz": None,
        "source": "whatsapp-export",
        "kind": "message",
        "tier": 2,
        "payload": {
            "schema": "message/v1",
            "chat": {"id": "export:Ola Nordmann", "type": "direct", "name": "Ola Nordmann"},
            "from_me": False,
            "sender": {"kind": "provider_id", "value": "whatsapp:Ola Nordmann", "name": "Ola Nordmann"},
            "text": "mooring photos sent,\ncheck your mail",
        },
    }
    assert lines[1]["payload"]["media_kind"] == "image"
    assert lines[1]["payload"]["extra"]["media"] == {
        "local_path": photo,
        "sha256": hashlib.sha256(PIXELS).hexdigest(),
        "bytes": len(PIXELS),
        "media_type": "image/jpeg",
    }
    assert lines[2]["payload"]["edited"] is True and "sender" not in lines[2]["payload"]
    assert (lines[3]["payload"]["media_kind"], lines[3]["payload"]["extra"]) == (
        "video",
        {"media_missing": True},
    )
    assert lines[4]["payload"]["extra"] == {"deleted": True}
    assert counts == {"skipped_app_note": 2, "media_missing": 1}


def test_an_androids_text_with_its_media_beside_it(tmp_path: Path):
    text = tmp_path / "WhatsApp Chat with Ola Nordmann.txt"
    text.write_text(ANDROID, encoding="utf-8")
    (tmp_path / "IMG-20260301-WA0001.jpg").write_bytes(PIXELS)
    for path in (text, tmp_path):
        assert whatsapp_export.sniff(path)
        lines, counts = _run(path)
        assert _said(lines) == [
            ("09:12", False, "mooring photos sent"),
            ("09:13", False, "the berth"),
            ("09:14", True, None),
            ("09:15", True, None),
            ("17:00", True, "on my way"),
        ]
        kinds = [ln["payload"].get("media_kind") for ln in lines]
        assert kinds == [None, "image", "other", "voice", None]
        assert lines[1]["payload"]["extra"]["media"]["sha256"] == hashlib.sha256(PIXELS).hexdigest()
        assert lines[3]["payload"]["extra"] == {
            "media_missing": True,
            "file_name": "PTT-20260301-WA0002.opus",
        }
        assert counts == {"skipped_app_note": 1, "media_missing": 2}


@pytest.mark.parametrize(
    ("lines", "at"),
    [
        (["1.3.2026, 10:12 - ", "2.3.2026, 10:12 - "], "2026-03-01T09:12:00Z"),
        (["01.03.26, 10:12 - ", "02.03.26, 10:12 - "], "2026-03-01T09:12:00Z"),
        (["3/1/26, 10:12\u202fPM - ", "3/14/26, 9:00\u202fAM - "], "2026-03-01T21:12:00Z"),
        (["[3/1/26, 12:12:00 AM] ", "[3/14/26, 9:00:00 AM] "], "2026-02-28T23:12:00Z"),
        (["2026-03-01, 10:12 - ", "2026-03-14, 10:12 - "], "2026-03-01T09:12:00Z"),
        (["01/03/2026, 10:12 p. m. - ", "14/03/2026, 9:00 a. m. - "], "2026-03-01T21:12:00Z"),
        (["[01.03.26, 10:12:00] ", "[02.03.26, 10:12:00] "], "2026-03-01T09:12:00Z"),
        (["[2026-03-01 10:12:00] ", "[2026-03-14 10:12:00] "], "2026-03-01T09:12:00Z"),
    ],
)
def test_the_ways_a_phone_writes_a_date(tmp_path: Path, lines: list[str], at: str):
    text = f"{lines[0]}Ola Nordmann: hei\n{lines[1]}Kari Nordmann: hallo\n"
    found, _ = _run(_zip(tmp_path / "WhatsApp Chat - Ola Nordmann.zip", text))
    assert found[0]["at"] == at and _said(found)[1][1:] == (True, "hallo")


def test_dates_that_fit_two_ways_are_refused_until_the_owner_says_which(tmp_path: Path):
    text = "01/03/26, 10:12 - Ola: hei\n02/03/26, 10:12 - Kari: hallo\n"
    path = _zip(tmp_path / "WhatsApp Chat - Ola.zip", text)
    with pytest.raises(adapters.Unreadable) as refused:
        _run(path)
    assert "--date-order dmy for 2026-03-01, --date-order mdy for 2026-01-03" in str(refused.value)
    assert _run(path, date_order="dmy")[0][0]["at"] == "2026-03-01T09:12:00Z"
    assert _run(path, date_order="mdy")[0][0]["at"] == "2026-01-03T09:12:00Z"


def test_an_order_that_puts_a_message_after_the_export_is_not_the_one(tmp_path: Path):
    text = "03/05/26, 10:12 - Ola: hei\n03/06/26, 10:12 - Kari: hallo\n"  # the export is of 2 April
    lines, _ = _run(_zip(tmp_path / "WhatsApp Chat - Ola.zip", text))
    assert lines[0]["at"] == "2026-03-05T09:12:00Z"


# -- who ----------------------------------------------------------------------------------------------


GROUP = f"""[13/03/2026, 10:00:00] Sommerhuset: {L}Messages and calls are end-to-end encrypted.
[13/03/2026, 10:01:00] ~\u202fPer: who has the key?
[13/03/2026, 10:02:00] +44 7700 900123: I do
[13/03/2026, 10:03:00] Kari Nordmann: good
[13/03/2026, 10:04:00] Per: {L}Per added Ola
"""


def test_a_group_needs_to_know_which_one_is_the_owner(tmp_path: Path):
    path = _zip(tmp_path / "WhatsApp Chat - Sommerhuset.zip", GROUP)
    with pytest.raises(adapters.Unreadable, match="--me"):
        _run(path)
    with pytest.raises(adapters.Unreadable, match="nobody in this chat is called 'Karin'"):
        _run(path, me="Karin")
    for options in ({"me": "kari nordmann"}, {"owner_aliases": {"names": ["Kari Nordmann"]}}):
        lines, counts = _run(path, **options)
        assert [ln["payload"]["from_me"] for ln in lines] == [False, False, True]
        assert lines[0]["payload"]["chat"] == {
            "id": "export:Sommerhuset",
            "type": "group",
            "name": "Sommerhuset",
        }
        assert lines[0]["payload"]["sender"]["name"] == "Per"
        assert lines[1]["payload"]["sender"] == {"kind": "phone", "value": "+447700900123"}
        assert counts == {"skipped_app_note": 2}


def test_a_message_the_owner_deleted_says_who_the_owner_is(tmp_path: Path):
    text = GROUP + f"[13/03/2026, 10:05:00] Kari Nordmann: {L}You deleted this message.\n"
    lines, _ = _run(_zip(tmp_path / "WhatsApp Chat - Sommerhuset.zip", text))
    assert [ln["payload"]["from_me"] for ln in lines] == [False, False, True, True]


# -- again, and beside other readers ----------------------------------------------------------------------


def test_a_later_export_with_media_adds_only_what_is_new(tmp_path: Path):
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    before, _ = _run(_zip(tmp_path / "WhatsApp Chat - Ola Nordmann.zip", IPHONE))
    twice = IPHONE + "[14/03/2026, 18:00:20] Kari Nordmann: on my way\n"
    photo = "00000003-PHOTO-2026-03-01-10-13-00.jpg"
    after, _ = _run(_zip(tmp_path / "WhatsApp Chat - Ola Nordmann (1).zip", twice, **{photo: PIXELS}))
    assert lb.append_many(before) == 6
    assert lb.append_many(after) == 1, "the same words again in one minute are a message of their own"


def test_a_message_beeper_or_a_phone_backup_brought_is_left_out(tmp_path: Path):
    path = _zip(tmp_path / "WhatsApp Chat - Ola Nordmann.zip", IPHONE)
    asked = []

    def held(text: str, at: str, name: str, from_me: bool) -> dict:
        payload = {
            "chat": {"id": f"c:{name}", "type": "direct", "name": name},
            "from_me": from_me,
            "text": text,
        }
        return {"at": at, "source": "whatsapp", "payload": payload}

    def bridged(network: str, first: str, last: str) -> list[dict]:
        asked.append((network, first, last))
        return [
            held("on my way", "2026-03-14T17:00:03Z", "Ola Nordmann", True),
            held("Thanks: looks good", "2026-03-01T09:14:31Z", "Someone Else", True),
        ]

    lines, counts = _run(path, bridged=bridged)
    assert asked == [("whatsapp", "2026-02-28", "2026-03-15")]
    assert "on my way" not in [ln["payload"].get("text") for ln in lines] and len(lines) == 5
    assert counts["skipped_held_in_record"] == 1


# -- what is not one ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("notes.txt", ANDROID),  # not a name WhatsApp gives; read when the adapter is named
        ("WhatsApp notes.txt", "remember to export the chat\n"),
        ("_chat.txt", ""),
    ],
)
def test_other_text_is_not_taken_for_a_chat(tmp_path: Path, name: str, text: str):
    (tmp_path / name).write_text(text, encoding="utf-8")
    assert not whatsapp_export.sniff(tmp_path / name)


def test_a_damaged_zip_is_one_sentence(tmp_path: Path):
    path = tmp_path / "WhatsApp Chat - Ola.zip"
    path.write_bytes(b"PK\x03\x04 cut short")
    assert not whatsapp_export.sniff(path)
    with pytest.raises(adapters.Unreadable, match="could not be read"):
        _run(path)


@given(
    st.lists(
        st.sampled_from([*IPHONE.splitlines(), *ANDROID.splitlines(), "", ": ", f"{L}<>"]) | st.text(),
        max_size=12,
    )
)
def test_any_text_is_read_or_refused_in_a_sentence(
    tmp_path_factory: pytest.TempPathFactory, lines: list[str]
):
    path = _zip(tmp_path_factory.mktemp("any") / "WhatsApp Chat - Ola Nordmann.zip", "\n".join(lines))
    try:
        found, _ = _run(path)
    except adapters.Unreadable:
        return
    assert len({ln["payload"]["raw_id"] for ln in found}) == len(found)


# -- the command ------------------------------------------------------------------------------------------


def _cli(lb: Logbook, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "LOGBOOK_HOME": str(lb.root), "PYTHONPATH": str(ROOT)}
    return subprocess.run(
        [sys.executable, "-m", "logbook.cli", *args], env=env, capture_output=True, encoding="utf-8"
    )


def test_add_an_export_then_read_the_day_back(tmp_path: Path):
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    photo = "00000003-PHOTO-2026-03-01-10-13-00.jpg"
    path = _zip(tmp_path / "WhatsApp Chat - Ola Nordmann.zip", IPHONE, **{photo: PIXELS})
    done = _cli(lb, "add", str(path))
    assert done.returncode == 0, done.stderr
    assert "added 6 lines from whatsapp-export" in done.stdout and "can be deleted" not in done.stdout
    assert "messages 5" in " ".join(_cli(lb, "day", "2026-03-01").stdout.split())
    kept = _cli(lb, "add", str(path), "--attachments")
    assert "added 0 lines" in kept.stdout and "can be deleted" in kept.stdout, kept.stdout
    assert (lb.root / "attachments" / hashlib.sha256(PIXELS).hexdigest()).read_bytes() == PIXELS
    assert "valid — 6 lines" in _cli(lb, "verify").stdout


def test_a_refusal_writes_nothing_and_says_what_to_add(tmp_path: Path):
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    path = _zip(tmp_path / "WhatsApp Chat - Sommerhuset.zip", GROUP)
    refused = _cli(lb, "add", str(path))
    assert refused.returncode == 2 and "--me" in refused.stderr and lb.meta["seq"] == 0
    assert "added 3 lines" in _cli(lb, "add", str(path), "--me", "Kari Nordmann").stdout
