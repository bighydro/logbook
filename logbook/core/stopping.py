"""A clean stop: SIGTERM asks a long command to stop at its next checkpoint, not in the middle of a batch.

The 06:00 close (`sync --scheduled --close`) installs the handler (`on_sigterm`). The first SIGTERM only
sets a flag (`requested`); the command goes on to the end of what it is doing (an index batch commits,
a sync checkpoint is written, a Library page is kept), and there `check` raises `Stopped`. The close
catches it, records where it stopped (`state/close.json`) and exits 143, as a process ended by SIGTERM
does. The next close goes on from there: the index from the last batch it committed, the Library from
the pages its build kept, each sync source from its watermark.

A second SIGTERM is not asked twice: the default handler is put back and the signal raised again, so a
command stuck where no checkpoint comes (a network read that never returns) still ends.

`Stopped` is a `BaseException`, as `KeyboardInterrupt` is, so a reader's `except Exception` never
swallows it. Outside the close nothing installs the handler, and `check` costs one read of a flag."""

from __future__ import annotations

import contextlib
import os
import signal
import threading
from types import FrameType

SIGTERM_EXIT = 143  # 128 + 15: what a shell reports for a process ended by SIGTERM


class Stopped(BaseException):  # an interruption, as KeyboardInterrupt is, not an error
    """A stop was asked for (SIGTERM) and the command reached a checkpoint: what it did so far is kept."""


_asked = threading.Event()
_where = ""  # what the command was doing when the stop was asked for, for the message


def request(reason: str = "SIGTERM") -> None:
    """Ask for a stop at the next checkpoint (what the handler does; tests call it directly)."""
    global _where
    _where = reason
    _asked.set()


def requested() -> bool:
    return _asked.is_set()


def reset() -> None:
    """Forget a stop asked for (a test, or a command that handled it and goes on)."""
    _asked.clear()


def check(what: str = "") -> None:
    """At a checkpoint, the batch committed: raise `Stopped` when a stop was asked for."""
    if _asked.is_set():
        raise Stopped(what or _where)


def _handler(signum: int, _frame: FrameType | None) -> None:
    if _asked.is_set():  # asked twice: no checkpoint came; end now, as SIGTERM always did
        signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)
        return
    request("SIGTERM")


def on_sigterm() -> None:
    """Install the handler: the first SIGTERM asks for a stop at the next checkpoint. Main thread only
    (Python's rule for signal handlers); a platform without SIGTERM handling changes nothing."""
    if threading.current_thread() is not threading.main_thread():
        return
    with contextlib.suppress(ValueError, OSError):  # not the interpreter's main thread, or not here
        signal.signal(signal.SIGTERM, _handler)
