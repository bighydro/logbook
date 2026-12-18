"""The review fixture (`review_people.py`) with the cases `people review --auto` decides: one observed
person for each rule class, and two canonical people of one name that no evidence links. Nobody here
exists: numbers are in the UK reserved range 07700 900xxx, addresses at example.org, the owner is Ines
Nordmann of Oslo.

What each added line is for, by the rule that should decide it:

- yes, `same-name`: Jørgen Müller, known by his number, mails as `Joergen Mueller`.
- yes, `surname-first`: Ida Brekke, known by her number, mails as `Brekke, Ida`.
- yes, `middle-name`: Pål Eriksen, known by his address, is on a calendar entry as `Pål A. Eriksen`
  with the address spelled with capitals.
- yes, `email-spells-name`: Sara Lunde, known by her number, mails from `sara.lunde@` as `Lunde Sara`.
- left out, the owner: a card of the owner's own old number made a person named Ines Nordmann (the
  doctor names them); mail comes from the owner's old address spelled with capitals, which
  `policy/owner.json` lists in lower case, and messages from her old number, which the file writes with
  spaces. Neither is ever an observed person (the `owner` rule is the net behind that, tested alone).
- no, `service-sender`: a shop's `noreply@` address shown as Nils Haug.
- no, `name-for-many`: a club's address shown as Liv Berg, Anders Vik and Sigrid Moen.
- no, `role-mailbox`: a firm's `accounting@` shown as Marta Keller.
- no, `address-for-several`: one address shown as Jonas Weber and as Freja Lund.
- for you, `ambiguous`: two people named Nina Berg, each known by a number of their own, and mail from
  `nina.berg@` as Nina Berg: a yes for each, so neither.
- for you, `none`: `M. Eide` of the transcript (an initial for a first name), as before."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from circle import mail, message
from duplicates import resolution
from persona import attendee, event, utc
from review_people import OWNER, review_drafts

from logbook.core.store import Logbook

IOS = "ios-contacts"
OLD_ADDRESS = "ines.old@example.org"  # the owner's, in policy/owner.json
OLD_SPELLED = "Ines.Old@example.org"  # as an old mail client wrote it
OLD_PHONE, OLD_PHONE_SPACED = "+447700900199", "+44 7700 900199"  # in a message; in policy/owner.json


def ident(n: int) -> str:
    return f"019cadd3-6bc0-7dcd-9133-0000000002{n:02d}"


def phone(n: int) -> str:
    return f"+4477009001{n:02d}"


# the canonical people added: number, name, known by (`phone` or `email`)
ADDED = {
    50: ("Jørgen Müller", "phone"),
    51: ("Ida Brekke", "phone"),
    52: ("Pål Eriksen", "email"),
    53: ("Sara Lunde", "phone"),
    54: ("Ines Nordmann", "phone"),  # the owner's own old number, made a person by a contacts import
    55: ("Nina Berg", "phone"),
    56: ("Nina Berg", "phone"),
}
PAL_EMAIL = "pal.eriksen@example.org"
NINA = (ident(55), ident(56))

# observed address → (shown names, the rule that decides it)
SEEN: dict[str, tuple[tuple[str, ...], str]] = {
    "joergen.mueller@example.org": (("Joergen Mueller",), "same-name"),
    "ida.b@example.org": (("Brekke, Ida",), "surname-first"),
    "sara.lunde@example.org": (("Lunde Sara",), "email-spells-name"),
    "noreply@shop.example.org": (("Nils Haug",), "service-sender"),
    "post@boatclub.example.org": (("Liv Berg", "Anders Vik", "Sigrid Moen"), "name-for-many"),
    "accounting@firm.example.org": (("Marta Keller",), "role-mailbox"),
    "home@weber-lund.example.org": (("Jonas Weber", "Freja Lund"), "address-for-several"),
    "nina.berg@example.org": (("Nina Berg",), "ambiguous"),
}
PAL_SPELLED = "Pal.Eriksen@example.org"  # on the calendar: same email, case aside; the middle initial


def rules_drafts(owner_id: str) -> list[dict[str, Any]]:
    drafts = review_drafts(owner_id)
    for n, (name, by) in ADDED.items():
        ref = ("email", PAL_EMAIL) if by == "email" else ("phone", phone(n))
        drafts.append(resolution(IOS, ref, ident(n), name, at="2026-06-01T08:30:00Z"))
    minute = 0
    for address, (names, _rule) in SEEN.items():
        for shown in names:
            minute += 1
            drafts.append(
                mail(
                    utc("2026-06-20", f"07:{minute:02d}"),
                    {"name": shown, "email": address},
                    OWNER,
                    f"From {shown}",
                )
            )
    for k, shown in enumerate(("I. Nordmann", "Ines Nordmann")):
        drafts.append(
            mail(utc("2026-06-22", f"07:0{k}"), {"name": shown, "email": OLD_SPELLED}, OWNER, "Old mail")
        )
    old = message(
        utc("2026-06-22", "08:00"), (OLD_PHONE[1:] + "@s.whatsapp.net", "direct", "Ines"), "Testing"
    )
    old["payload"]["sender"] = {"kind": "phone", "value": OLD_PHONE, "name": "I. Nordmann"}
    old["payload"]["from_me"] = False
    drafts.append(old)
    drafts.append(
        event(
            utc("2026-06-21", "14:00"),
            utc("2026-06-21", "15:00"),
            "Boat survey",
            [attendee(PAL_SPELLED, "Pål A. Eriksen")],
        )
    )
    return drafts


def rules_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner_file: bool = True) -> Logbook:
    """The record under `tmp_path`, found through LOGBOOK_HOME, the UK dial prefix set, and the
    owner's old address and old number in `policy/owner.json` (unless `owner_file` is False)."""
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    monkeypatch.setenv("LOGBOOK_DIAL_PREFIX", "44")
    lb.append_many(rules_drafts(str(lb.meta["owner_id"])))
    if owner_file:
        policy = lb.root / "policy"
        policy.mkdir(exist_ok=True)
        (policy / "owner.json").write_bytes(
            json.dumps(
                {
                    "names": [OWNER["name"]],
                    "emails": [OLD_ADDRESS],
                    "phones": [OLD_PHONE_SPACED],
                    "handles": [],
                }
            ).encode("utf-8")
        )
    return lb
