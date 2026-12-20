"""`logbook lab chapters`: the record segmented into chapters, as a table of contents.

The reader lives in `logbook/contrib/chapter_cuts.py`, beside the Life door's page that proposes its
chapters to the owner (`life_chapters`, `/life/chapters`), as `lab companies` lives beside the orgs
readers. It is a lab reader still: its JSON may change between releases and it is not in SPEC §3.2."""

from __future__ import annotations

from ..contrib.chapter_cuts import (
    GAP,
    HOME,
    MIN_GAP_DAYS,
    MIN_HOME_NIGHTS,
    MIN_TRIP_NIGHTS,
    TRIP,
    HomeSpan,
    Settings,
    chapters,
    empty,
    home_history,
    rows,
)

__all__ = [
    "GAP",
    "HOME",
    "MIN_GAP_DAYS",
    "MIN_HOME_NIGHTS",
    "MIN_TRIP_NIGHTS",
    "TRIP",
    "HomeSpan",
    "Settings",
    "chapters",
    "empty",
    "home_history",
    "rows",
]
