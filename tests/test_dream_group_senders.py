"""Who said what in a group chat, in the material of `logbook dream day` (`dream._messages`): a text
someone else wrote carries `from`, the name the record knows them by at the entry's tiers, and never a
number, an address or the name only the app shows. Synthetic Oslo persona; example.org addresses and the
reserved +47 9000 000x numbers."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from persona import KARI, KARI_ID, resolution, utc

from logbook.contrib import dream
from logbook.core import policy
from logbook.core.store import Logbook

DAY = "2026-06-10"
OLA_PHONE, OLA_ID = "+4790000003", "019cadd3-6bc0-7dcd-9133-000000000003"
STRANGER_PHONE = "+4790000009"


def _said(clock: str, text: str, phone: str | None, name: str | None = None, **chat: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema": "message/v1",
        "chat": {"type": "group", "id": "crew@g.us", "name": "Boat crew", **chat},
        "from_me": phone is None,
        "text": text,
        "raw_id": f"msg:{clock}",
    }
    if phone is not None:
        payload["sender"] = {"kind": "phone", "value": phone, **({"name": name} if name else {})}
    return {"at": utc(DAY, clock), "source": "whatsapp", "kind": "message", "tier": 2, "payload": payload}


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setattr(policy, "today", lambda: date(2026, 6, 20))
    lb.append_many(
        [
            resolution(("phone", KARI["phone"]), KARI_ID, "Kari Nordmann"),
            {**resolution(("phone", OLA_PHONE), OLA_ID, "Ola Hemmelig"), "tier": 3},
            _said("08:00", "I bring the ladder", KARI["phone"], "K."),
            _said("08:01", "I bring lunch", None),
            _said("08:02", "I bring nothing", OLA_PHONE, "Ola H"),
            _said("08:03", "Who is this?", STRANGER_PHONE, "~sailor99"),
            _said("08:04", "Just us two", KARI["phone"], type="direct", id="chat-1", name="Kari"),
        ]
    )
    return lb


def _material(lb: Logbook, max_tier: int) -> dream.Material:
    entry = {policy.DREAM_DESTINATION: {"max_tier": max_tier, "until": "2026-12-31"}}
    policy.policy_path(lb.root).write_text(json.dumps(entry), encoding="utf-8")
    return dream.material(lb, DAY, dream.ceiling(lb))


def _texts(made: dream.Material, group: bool) -> dict[str, str | None]:
    chats = [c for c in made.data["messages"] if c["group"] is group]
    return {t["text"]: t.get("from") for c in chats for t in c["texts"]}


def test_a_group_text_says_who_wrote_it_by_the_name_the_record_knows(lb: Logbook) -> None:
    said = _texts(_material(lb, 3), group=True)
    assert said["I bring the ladder"] == "Kari Nordmann"
    assert said["I bring nothing"] == "Ola Hemmelig"
    assert said["I bring lunch"] is None, "the owner's own words are marked from_me"


def test_a_sender_the_record_does_not_know_stays_unnamed(lb: Logbook) -> None:
    made = _material(lb, 3)
    assert _texts(made, group=True)["Who is this?"] is None
    sent = json.dumps(made.data, ensure_ascii=False)
    assert "sailor99" not in sent and STRANGER_PHONE not in sent and KARI["phone"] not in sent


def test_a_name_known_only_above_the_ceiling_is_not_given(lb: Logbook) -> None:
    made = _material(lb, 2)
    assert _texts(made, group=True)["I bring nothing"] is None
    assert "Hemmelig" not in json.dumps(made.data, ensure_ascii=False)


def test_writing_in_a_group_is_not_being_there(lb: Logbook) -> None:
    """`people` holds the only ids a proposed event may name; a group's sender is not added to it."""
    assert OLA_ID not in _material(lb, 3).people


def test_a_direct_chat_is_as_it_was(lb: Logbook) -> None:
    made = _material(lb, 3)
    chat = next(c for c in made.data["messages"] if not c["group"])
    assert chat["counterpart"] == "Kari Nordmann"
    assert set(chat["texts"][0]) == {"ref", "from_me", "text"}
