"""How long a test may wait, on a slow or busy machine: the one place every wall-clock limit in the
suite is scaled.

CI runs the suite in parallel on small runners (`pytest -n auto`), and Windows' runners are the slowest
of them: a step that takes a second on a laptop has taken four there, with the rest of the suite beside
it. A limit a test asserts or waits on is written as `within(seconds)`, `seconds` being what the step
takes on a healthy, quiet machine with room to spare, and the margin is `SLOW_MACHINE_FACTOR` times that.

What a limit means is kept, never only its size: a test that proves "answered before X" (a production
constant: the page's limit, the poll of a waiting writer) scales X with it or is built so the
difference it proves is not a matter of seconds at all; a test that waits for something to be ready
waits for it (`wait_until`), never sleeps and hopes. The stress tier (`LOGBOOK_STRESS=1`) is a
benchmark of the machine it runs on, never of CI, and keeps its own figures.

Kept beside the tests, not in `conftest.py`: a test module imports it as it imports `persona`, and a
`conftest.py` imported by name would be a second copy of the one pytest loaded."""

from __future__ import annotations

import re
import time
from collections.abc import Callable

# How much slower than a healthy, quiet machine a busy CI runner may be before a wait becomes a
# failure. Two readers that answer in about a second here took 4.05 s on Windows CI against a limit of
# 4 s; four times the healthy figure leaves room for that runner with every worker busy.
SLOW_MACHINE_FACTOR = 4.0

POLL_S = 0.02  # how often `wait_until` looks again; never a limit


def within(seconds: float) -> float:
    """The limit for a step that takes at most `seconds` on a healthy, quiet machine."""
    return seconds * SLOW_MACHINE_FACTOR


def wait_until(ready: Callable[[], bool], seconds: float, what: str) -> None:
    """Return as soon as `ready()` is true; fail, naming `what`, once `seconds` have passed without it.
    `seconds` is already a limit (`within(...)`): this never scales it again."""
    deadline = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what}: not after {seconds:g} s")
        time.sleep(POLL_S)


def seconds_said_as_zero(text: str) -> list[str]:
    """The lines of `text` with the whole seconds a progress line says (`  6 points in 2s`) read as
    `0s`: they are the runner's clock, not the program's (`{elapsed:.0f}` says `1s` from half a second
    on), so a test asserts the count and the shape of the line, and never how fast the machine was."""
    return [re.sub(r" in [\d,]+s\b", " in 0s", line) for line in text.splitlines()]
