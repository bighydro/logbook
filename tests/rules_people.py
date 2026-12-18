"""The rules fixture: a record in which each of `people review --auto`'s rule classes has one case to
decide. Nobody here exists. The owner is Ines Nordmann; every address is at example.org or a subdomain
of it, every number in the UK's fictional 07700 900xxx block.

The canonical people are minted by an address book (one `resolution/v1` per ref). What the sources saw
is mail: a sender's address and the name it showed, on one or more days."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from logbook.core.store import Logbook

TZ = "Europe/Oslo"
OWNER = {"name": "Ines Nordmann", "email": "ines.nordmann@example.org", "phone": "+447700900500"}


def _id(n: int) -> str:
    return f"019cadd3-6bc0-7dcd-9133-0000000005{n:02d}"


# canonical people: entity id, label, refs
JORG = (_id(1), "Jörg Müller", [("phone", "+447700900501")])
LIV = (_id(2), "Liv Berg", [("phone", "+447700900502")])
PER = (_id(3), "Per Hansen", [("phone", "+447700900503")])
ASTRID = (_id(4), "Astrid Bakke", [("phone", "+447700900504")])
MAREN = (_id(5), "Maren Eide", [("email", "maren.eide@firma.example.org"), ("phone", "+447700900505")])
KARI = (_id(6), "Kari Nordmann", [("phone", "+447700900506")])
OLA = (_id(7), "Ola Nordmann", [("phone", "+447700900507")])
EVA_A = (_id(8), "Eva Lund", [("phone", "+447700900508")])
EVA_B = (_id(9), "Eva Lund", [("email", "eva.lund@post.example.org")])
TORE = (_id(10), "Tore Dahl", [("phone", "+447700900510")])
NOBODY = (_id(11), _id(11), [("phone", "+447700900511")])  # a person named only by their id
REGATTA = (_id(12), "Regatta Club", [("email", "club@regatta.example.org")])
CANONICAL = (JORG, LIV, PER, ASTRID, MAREN, KARI, OLA, EVA_A, EVA_B, TORE, NOBODY, REGATTA)

# what the sources saw: (address, name shown, days seen) → what the rules should say
SAME_NAME = ("jm@mail.example.org", "Joerg Mueller", 1)  # ö = oe, ü = ue
SURNAME_FIRST = ("l.b@mail.example.org", "Berg, Liv", 1)
MIDDLE = ("phansen@mail.example.org", "Per K. Hansen", 1)
SPELLS = ("astrid.bakke@mail.example.org", None, 1)  # no name shown: the address spells hers
WORK = ("maren@firma.example.org", None, 1)  # her first name at the domain of her other address
SERVICE = ("jira@tools.example.org", "Ola Nordmann", 2)  # a notifier writing as someone the record knows
NO_REPLY = ("no-reply@shop.example.org", "Tore Dahl", 1)
ROLE = ("office@firma.example.org", "Maren Eide", 1)  # a shared mailbox named after the one who wrote
FAMILY = ("home@family.example.org", None, 1)  # shown as both Kari and Ola: proposed for two people
TWICE = ("eva.l@mail.example.org", "Eva Lund", 1)  # Eva exists twice: set aside until merged
INITIAL = ("td@mail.example.org", "T. Dahl", 1)  # an initial only: the owner's to decide
PLUS = ("ines.nordmann+shop@example.org", "Tore Dahl", 1)  # the owner's own plus-alias
NEW = ("sofie.lie@mail.example.org", "Sofie Lie", 12)  # nobody the record names, seen on twelve days
NEW_FEW = ("bo.ek@mail.example.org", "Bo Ek", 2)
NAMELESS = ("+447700900511", "Nils Haug")  # what a message from the nameless person's number shows
GROUP = "120363000000000009@g.us"
BOT = ("handle", "harbourbot")


def resolution(
    ref: tuple[str, str], entity_id: str, label: str, at: str = "2026-01-02T08:00:00Z"
) -> dict[str, Any]:
    return {
        "at": at,
        "source": "ios-contacts",
        "kind": "resolution",
        "tier": 2,
        "payload": {
            "schema": "resolution/v1",
            "ref": {"kind": ref[0], "value": ref[1]},
            "entity": {"type": "person", "id": entity_id, "registry": "logbook"},
            "label": label,
            "method": "owner",
            "raw_id": f"{ref[0]}:{ref[1]}",
        },
    }


def mail(at: str, address: str, name: str | None) -> dict[str, Any]:
    sender: dict[str, Any] = {"email": address}
    if name:
        sender["name"] = name
    message_id = f"{at}.{address}@mail.example.org"
    return {
        "at": at,
        "source": "mail",
        "kind": "mail",
        "tier": 2,
        "payload": {
            "schema": "mail/v1",
            "raw_id": message_id,
            "message_id": message_id,
            "thread": message_id,
            "from": sender,
            "to": [{"email": OWNER["email"], "name": OWNER["name"]}],
            "subject": "Hello",
            "direction": "received",
            "size": 900,
        },
    }


def message(at: str, sender: tuple[str, str], name: str | None, chat: tuple[str, str]) -> dict[str, Any]:
    who: dict[str, Any] = {"kind": sender[0], "value": sender[1]}
    if name:
        who["name"] = name
    return {
        "at": at,
        "source": "whatsapp",
        "kind": "message",
        "tier": 2,
        "payload": {
            "schema": "message/v1",
            "raw_id": f"m-{at}-{sender[1]}",
            "chat": {"id": chat[0], "type": chat[1], "name": "Chat"},
            "from_me": False,
            "sender": who,
            "text": "hello",
        },
    }


def day(n: int) -> str:
    return f"2026-03-{n + 1:02d}T10:00:00Z"


def rules_drafts(owner_id: str) -> list[dict[str, Any]]:
    drafts = [
        resolution(("email", OWNER["email"]), owner_id, OWNER["name"]),
        resolution(("phone", OWNER["phone"]), owner_id, OWNER["name"]),
    ]
    for entity, label, refs in CANONICAL:
        drafts.extend(resolution(ref, entity, label) for ref in refs)
    seen = [SAME_NAME, SURNAME_FIRST, MIDDLE, SPELLS, WORK, SERVICE, NO_REPLY, ROLE, TWICE, INITIAL, PLUS]
    seen += [NEW, NEW_FEW]
    for address, name, days in seen:
        drafts.extend(mail(day(n), address, name) for n in range(days))
    drafts.append(mail(day(3), FAMILY[0], "Kari Nordmann"))
    drafts.append(mail(day(4), FAMILY[0], "Ola Nordmann"))
    drafts.append(
        message(day(5), ("phone", NAMELESS[0]), NAMELESS[1], ("447700900511@s.whatsapp.net", "direct"))
    )
    drafts.append(message(day(6), ("handle", GROUP), "Crew", (GROUP, "group")))
    drafts.append(message(day(7), BOT, "Harbour Bot", ("harbourbot", "direct")))
    return drafts


def rules_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """The record under `tmp_path`, found through LOGBOOK_HOME, with the owner's names and addresses in
    policy/owner.json."""
    lb = Logbook.init(tmp_path / "lb", TZ)
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    monkeypatch.setenv("LOGBOOK_DIAL_PREFIX", "44")
    (lb.root / "policy").mkdir(exist_ok=True)
    (lb.root / "policy" / "owner.json").write_text(
        json.dumps(
            {"names": [OWNER["name"]], "emails": [OWNER["email"]], "phones": [OWNER["phone"]], "handles": []}
        ),
        encoding="utf-8",
    )
    lb.append_many(rules_drafts(str(lb.meta["owner_id"])))
    return lb
