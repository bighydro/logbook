"""A day of thousands of calendar-shaped events folds without normalising a title again for every pair.

`events.fold` drops an event that repeats another from another calendar. It compares each event with
those of the minutes around it; on a day a tool uploads thousands of files (each an `event/v1` from the
Drive adapter, dozens a minute), every comparison normalised both titles again and searched both for a
flight number: on a real day of 20,328 events, 685,000 comparisons and a million normalisations, a
minute of a day page that then timed out. A title is now normalised once, and searched for a flight
once a fold. What is folded is unchanged.

Synthetic events: file names `file-N`, two calendars; nobody is named."""

from __future__ import annotations

from typing import Any

import pytest

from logbook.core import events
from logbook.core.flights import Airlines

MINUTES = 30
PER_MINUTE = 40


def _event(n: int, minute: int, title: str, source: str = "drive", calendar: str = "files") -> dict[str, Any]:
    at = f"2026-12-19T10:{minute:02d}:00Z"
    return {
        "id": f"e{n:05d}",
        "seq": n,
        "at": at,
        "kind": "event",
        "source": source,
        "tier": 2,
        "payload": {"schema": "event/v1", "raw_id": f"r{n}", "title": title, "calendar": {"id": calendar}},
    }


def _bulk() -> list[dict[str, Any]]:
    lines = [
        _event(m * PER_MINUTE + i, m, f"file-{m}-{i}") for m in range(MINUTES) for i in range(PER_MINUTE)
    ]
    n = len(lines)
    lines.append(_event(n, 5, "Lunch with the crew", "gcal", "work"))
    lines.append(_event(n + 1, 5, "lunch  with the crew", "ics", "home"))  # the same lunch, another calendar
    lines.append(_event(n + 2, 7, "Flight to Zurich (LX 561)", "gcal", "work"))
    lines.append(_event(n + 3, 7, "LX561", "ics", "home"))  # the same flight, said another way
    return lines


def test_a_bulk_day_folds_what_it_folded() -> None:
    lines = _bulk()
    kept, folded = events.fold(lines, Airlines.load())
    n = MINUTES * PER_MINUTE
    assert len(kept) == len(lines) - 2, "the second lunch and the second flight are folded away"
    assert {frozenset(f.lines) for f in folded.values()} == {
        frozenset({f"e{n:05d}", f"e{n + 1:05d}"}),
        frozenset({f"e{n + 2:05d}", f"e{n + 3:05d}"}),
    }


def test_a_title_is_normalised_once_and_searched_for_a_flight_once(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = _bulk()
    titles = {str(line["payload"]["title"]) for line in lines}
    normalised = 0
    searched = 0
    real_normalize, real_designator = events.unicodedata.normalize, events.designator

    class Counting:
        combining = staticmethod(events.unicodedata.combining)

        @staticmethod
        def normalize(form: str, text: str) -> str:
            nonlocal normalised
            normalised += 1
            return real_normalize(form, text)

    def designator(text: str, airlines: Airlines) -> Any:
        nonlocal searched
        searched += 1
        return real_designator(text, airlines)

    events._normal.cache_clear()
    monkeypatch.setattr(events, "unicodedata", Counting)
    monkeypatch.setattr(events, "designator", designator)
    events.fold(lines, Airlines.load())
    assert normalised <= len(titles), (normalised, len(titles))
    assert searched <= len(titles), (searched, len(titles))
