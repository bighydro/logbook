"""The ceiling on the command line: `--ceiling USD`, `--dry-run` and `--no-write` for every command
that calls a model, and what such a command prints when the ceiling or a dry run stopped it
(`logbook.contrib.spend`, docs/spend.md)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager

from ..contrib import spend
from ..core.store import Logbook

STOPPED = 3  # the exit status of a run the ceiling stopped: what it did is kept, the rest is left
LEFT = "left"  # a catch-up row the ceiling held back
WOULD_SEND = "would-send"  # a catch-up row a dry run counted


def add_arguments(s: argparse.ArgumentParser, what: str = "the run") -> None:
    """`--ceiling USD`, `--dry-run`, `--no-write` on a command that calls a model."""
    s.add_argument(
        "--ceiling",
        type=float,
        metavar="USD",
        help=f"what {what} may spend on the model, in US dollars; else `{spend.CEILING}` of"
        f" {spend.SPEND_FILE.as_posix()}. At the ceiling the run stops, keeps what it did and says how to"
        " go on",
    )
    s.add_argument(
        "--dry-run",
        action="store_true",
        help="send nothing: print how many calls the run would make and their estimated tokens and cost",
    )
    s.add_argument(
        "--no-write",
        action="store_true",
        help="ask the model and check its answer, under the ceiling; write nothing",
    )


def again(words: list[str], ceiling: float | None) -> str:
    """The command that continues a run: its own words, with its `--ceiling` when it had one."""
    said = ["logbook", *words]
    if ceiling is not None:
        said += ["--ceiling", f"{ceiling:g}"]
    return " ".join(w if w and " " not in w else f'"{w}"' for w in said)


@contextmanager
def metered(lb: Logbook, command: str, a: argparse.Namespace, prog: str) -> Iterator[spend.Meter]:
    """The run's meter (`spend.run`); a setting that is not the shape, or no ceiling for a run that
    would send, is one sentence on stderr and exit 2, before anything is read."""
    stack = ExitStack()
    try:
        meter = stack.enter_context(spend.run(lb.root, command, a.ceiling, a.dry_run))
    except spend.SpendError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        sys.exit(2)
    with stack:
        yield meter


def stopped(meter: spend.Meter, again_with: str) -> None:
    """After a refusal: a dry run that counted its call prints the estimate and exits 0; a run the
    ceiling stopped prints what it spent, what is left and the command to continue, and exits
    `STOPPED`. Otherwise nothing, and the caller says its own refusal."""
    if meter.dry_run and meter.planned:
        print(meter.estimate())
        sys.exit(0)
    if meter.stopped:
        for text in meter.stop_text(again_with):
            print(text)
        sys.exit(STOPPED)


def state_of(state: str, detail: str) -> str:
    """A catch-up row's state as printed: a call the ceiling held is `left`, one a dry run counted
    `would-send`; every other row as its reader said it."""
    if state == "refused" and spend.HELD in detail:
        return LEFT
    if state == "refused" and spend.NOT_SENT in detail:
        return WOULD_SEND
    return state


def spent(meter: spend.Meter) -> None:
    """What a run that called a model spent, one line on stderr (stdout stays the run's own rows); a
    dry run's estimate on stdout, since it is the run's answer."""
    if meter.dry_run:
        print(meter.estimate())
    elif meter.calls:
        print(meter.summary(), file=sys.stderr)
