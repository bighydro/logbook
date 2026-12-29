"""Being in contact is not being there (SPEC §3.2.5): who was only on a call — the far end of a recorded
call, a Meet conference, a calendar entry that says no place and carries a meeting link, a note that says
"call with", a model's summary — is nobody's company at a stay. They stay a contact: named apart on the
Day (`with.on_call`), and a call among a person's real contacts. Synthetic Oslo persona."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from persona import (
    KARI,
    KARI_ID,
    OFFICE,
    OLA,
    OLA_ID,
    TZ,
    attendee,
    dwell,
    event,
    note,
    resolution,
    transcript,
    utc,
)
from test_present import IDENTITIES, STAY, _lines

from logbook import cli
from logbook.contrib import door_places, serve
from logbook.core import people, present
from logbook.core.store import Logbook

DAY = "2026-06-10"
START, END = "2026-06-10T10:15:00Z", "2026-06-10T11:30:00Z"
BOTH = [{"name": "Ola Nordmann", "email": OLA["email"]}, {"name": "Kari Nordmann", "email": KARI["email"]}]
MIC = {"label": "mic", "channel": "mic", "from_me": True}
FAR = {"label": "system", "channel": "system"}
LINK = "Join: https://meet.google.com/abc-mnop-xyz"


def _there(*drafts: dict[str, Any], identities: Any = IDENTITIES) -> list[str]:
    return [c.name for c in present.company(STAY, _lines(list(drafts)), identities)]


def _on_call(*drafts: dict[str, Any], identities: Any = IDENTITIES) -> list[str]:
    return [c.name for c in present.on_call(STAY, _lines(list(drafts)), identities)]


def _recorded(voices: list[dict[str, Any]] | None = None, **extra: Any) -> dict[str, Any]:
    line = transcript(START, END, "Boat plans", BOTH)
    if voices is not None:
        line["payload"]["speakers"] = voices
    if extra:
        line["payload"]["extra"] = extra
    return line


def _conference(attendees: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    line = event(START, END, "Meet abc-mnop-xyz", attendees, extra={"conference": "conferenceRecords/c1"})
    return {**line, "source": "meet"}


def test_who_is_named_in_a_recording_with_a_far_end_was_on_the_call_not_there() -> None:
    call = _recorded([MIC, FAR])
    assert _there(call) == []
    assert _on_call(call) == ["Ola Nordmann", "Kari Nordmann"]


def test_a_recording_made_in_the_room_still_puts_its_participants_there() -> None:
    for room in (_recorded(), _recorded([MIC]), _recorded([{"label": "S1"}, {"label": "S2"}])):
        assert _there(room) == ["Ola Nordmann", "Kari Nordmann"]
        assert _on_call(room) == []


def test_a_voice_the_owner_bound_on_the_microphone_side_of_a_call_was_there() -> None:
    call = _recorded([{"label": "mic.1", "channel": "mic"}, {"label": "mic.2", "channel": "mic"}, FAR])
    bound = {
        **IDENTITIES,
        ("speaker", "line-0#mic.2"): IDENTITIES[("email", KARI["email"])],
        ("speaker", "line-0#system"): IDENTITIES[("email", OLA["email"])],
    }
    assert _there(call, identities=bound) == ["Kari Nordmann"]
    assert _on_call(call, identities=bound) == ["Ola Nordmann"]


def test_a_meet_conference_and_its_transcript_put_nobody_there() -> None:
    conference = _conference([attendee(OLA["email"], "Ola Nordmann")])
    assert _there(conference) == [] and _on_call(conference) == ["Ola Nordmann"]
    heard = _recorded(conference="conferenceRecords/c1")
    assert _there(heard) == [] and _on_call(heard) == ["Ola Nordmann", "Kari Nordmann"]


def test_an_entry_with_a_meeting_link_and_no_place_is_a_call() -> None:
    planned = event(START, END, "Boat plans", [attendee(OLA["email"])], notes=LINK)
    assert _there(planned) == [] and _on_call(planned) == ["Ola Nordmann"]


@pytest.mark.parametrize(
    "link",
    [
        "https://us02web.zoom.us/j/1",
        "https://teams.microsoft.com/l/meetup-join/1",
        "https://facetime.apple.com/join#v=1",
        "https://example.webex.com/meet/ola",
    ],
)
def test_the_meeting_links_it_knows(link: str) -> None:
    assert _there(event(START, END, "Boat plans", [attendee(OLA["email"])], notes=link)) == []


def test_an_entry_held_at_the_stay_is_company_whatever_link_its_calendar_added() -> None:
    at_the_office = {"location": "Office", "extra": {"location": {"latitude": 59.91, "longitude": 10.76}}}
    lunch = event(START, END, "Lunch", [attendee(KARI["email"])], notes=LINK, **at_the_office)
    assert _there(lunch) == ["Kari Nordmann"] and _on_call(lunch) == []


def test_an_entry_with_no_place_and_no_link_is_a_call_when_one_was_recorded_through_most_of_it() -> None:
    planned = event(START, END, "Boat plans", [attendee(OLA["email"])])
    assert _there(planned) == ["Ola Nordmann"]
    assert _there(planned, _conference()) == [] and _on_call(planned, _conference()) == ["Ola Nordmann"]
    short = {**_conference(), "end": "2026-06-10T10:25:00Z"}  # ten minutes of a long lunch
    assert _there(planned, short) == ["Ola Nordmann"]


def test_a_recording_with_no_voices_is_a_call_when_a_conference_ran_beside_it() -> None:
    assert _there(_recorded(), _conference()) == []
    assert _on_call(_recorded(), _conference()) == ["Ola Nordmann", "Kari Nordmann"]


@pytest.mark.parametrize(
    "said",
    [
        "Long call with Ola",
        "On the phone with Ola",
        "FaceTime with Ola",
        "Video call with Ola and Kari",
        "Zoom with Ola",
    ],
)
def test_a_note_of_a_call_puts_nobody_there(said: str) -> None:
    line = note("2026-06-10T11:00:00Z", said)
    assert _there(line) == [] and _on_call(line)[0] == "Ola Nordmann"


def test_a_note_of_a_dinner_still_does_and_so_does_one_that_says_both() -> None:
    assert _there(note("2026-06-10T11:00:00Z", "Dinner with Ola")) == ["Ola Nordmann"]
    both = note("2026-06-10T11:00:00Z", "Call with Ola, then lunch with Kari")
    assert _there(both) == ["Kari Nordmann"] and _on_call(both) == ["Ola Nordmann"]


def test_a_models_summary_is_not_the_owners_word() -> None:
    summary = note("2026-06-10T11:00:00Z", "Agreed to share the plan with Kari")
    summary["payload"]["extra"] = {"derived": True}
    assert _there(summary) == [] and _on_call(summary) == []


def test_who_was_there_is_never_also_on_the_call() -> None:
    seen = note("2026-06-10T11:00:00Z", "Lunch with Ola")
    assert _there(_recorded([MIC, FAR]), seen) == ["Ola Nordmann"]
    assert _on_call(_recorded([MIC, FAR]), seen) == ["Kari Nordmann"]


# -- the pages ----------------------------------------------------------------------------------------------


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """One day at the office: lunch there with Kari, a recorded call with Ola."""
    lb = Logbook.init(tmp_path / "lb", TZ)
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    (lb.root / "places.json").write_text(
        json.dumps({"Office": {"lat": OFFICE[0], "lon": OFFICE[1], "radius_m": 120}}), encoding="utf-8"
    )
    call = transcript(utc(DAY, "14:00"), utc(DAY, "14:40"), "Boat plans", BOTH[:1])
    call["payload"]["speakers"] = [MIC, FAR]
    lb.append_many(
        [
            resolution(("email", KARI["email"]), KARI_ID, "Kari Nordmann"),
            resolution(("email", OLA["email"]), OLA_ID, "Ola Nordmann"),
            *dwell(DAY, "08:00", "18:00", OFFICE, every_min=5),
            note(utc(DAY, "12:30"), "Lunch with Kari"),
            call,
        ]
    )
    return lb


def test_the_day_names_the_call_apart(lb: Logbook, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["day", DAY, "--json"])
    [stay] = [e for e in json.loads(capsys.readouterr().out)["timeline"] if e["kind"] == "stay"]
    assert [c["name"] for c in stay["with"]["confirmed"]] == ["Kari Nordmann"]
    assert [c["name"] for c in stay["with"]["on_call"]] == ["Ola Nordmann"]
    cli.main(["day", DAY])
    out = capsys.readouterr().out
    assert re.search(r"^ +with +Kari Nordmann \(note\)$", out, re.M)
    assert re.search(r"^ +on a call +Ola Nordmann \(transcript\)$", out, re.M)
    page = serve.Site(lb).respond(f"/day/{DAY}").body.decode()
    assert "<dt>on a call</dt><dd>Ola Nordmann</dd>" in page
    assert re.search(r'<dt id="with">with</dt><dd>Kari Nordmann\b', page)


def test_a_day_with_no_call_says_nothing_of_one(capsys: pytest.CaptureFixture[str], lb: Logbook) -> None:
    cli.main(["day", "2026-06-11", "--json"])
    assert "on_call" not in capsys.readouterr().out


def test_the_place_page_names_only_who_was_there(lb: Logbook) -> None:
    site = serve.Site(lb)
    [office] = door_places.read(site).places
    page = site.respond(f"/places/{office.id}").body.decode()
    who = page.split("Who was there with you", 1)[1].split("</section>", 1)[0]
    assert "Kari" in who and "Ola" not in who


def test_a_call_is_a_real_contact_and_no_day_together(lb: Logbook) -> None:
    whole = {p.name: p for p in people.read(lb, DAY, DAY).people}
    ola, kari = whole["Ola Nordmann"], whole["Kari Nordmann"]
    assert ola.shared == {} and ola.real is not None and ola.real[:2] == (DAY, people.CALL)
    assert kari.shared and kari.real is not None and kari.real[1] == people.MEETING
