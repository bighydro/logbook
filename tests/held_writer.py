"""Another process holding the record's writer lock (#234) for as long as the test needs, and not a
moment less: it takes the lock, writes nothing until the test lets it go (`release`), then appends its
batch and exits. A test that needs "while another writer holds the lock" waits for the lock to be
taken and holds it through every step of its own, however slow the machine; a writer that held the
lock for a fixed number of seconds instead could let it go before a slow runner's second command had
even started, and the test would prove nothing, or fail. Synthetic photos of the Oslo persona."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from types import TracebackType
from typing import IO

from timing import wait_until, within

from logbook.core.store import LOCK_FILE

ROOT = Path(__file__).resolve().parents[1]

HELD_WRITER = """
import sys
from logbook.core import store
from logbook.core.store import Logbook
store.COMMAND = "sync immich"
lb = Logbook.find()
def drafts():
    sys.stdin.readline()  # the lock is held from before the first draft is asked for, until the test lets go
    for i in range({n}):
        yield {{"at": f"2026-09-2{{i % 3}}T07:{{i % 60:02d}}:00Z", "source": "immich", "kind": "photo",
               "tier": 1, "payload": {{"schema": "photo/v1", "raw_id": f"slow:{{i}}"}}}}
print(lb.append_many(drafts()))
"""


def env(root: Path) -> dict[str, str]:
    """The process environment of a command run against the record at `root`."""
    found = {k: v for k, v in os.environ.items() if k != "PYTHONUNBUFFERED"}
    found.update({"LOGBOOK_HOME": str(root), "PYTHONPATH": str(ROOT)})
    return found


class HeldWriter:
    """`sync immich` in another process, holding the writer lock of the record at `root` from the moment
    this returns until `release`; then it appends `n` photos and exits. Used as a context manager, the
    lock is let go on the way out whatever the test did, so no process outlives its test."""

    def __init__(self, root: Path, n: int = 6):
        self.proc = subprocess.Popen(
            [sys.executable, "-c", HELD_WRITER.format(n=n)],
            env=env(root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
        )
        self.released: tuple[str, str] | None = None
        lock = root / LOCK_FILE

        def taken() -> bool:  # or gone, having failed to
            return lock.exists() or self.proc.poll() is not None

        wait_until(taken, within(20), "the writer taking the lock")
        if not lock.exists():
            out, err = self.release()
            raise AssertionError(f"the held writer did not take the lock: {out!r} {err!r}")

    def holding(self) -> bool:
        """Still running, so still holding the lock: it lets go only when released."""
        return self.released is None and self.proc.poll() is None

    def release(self) -> tuple[str, str]:
        """Let the lock go: the batch is appended and the process exits. Its stdout and stderr."""
        if self.released is None:
            out, err = self.proc.communicate(input="\n", timeout=within(60))
            self.released = (out, err)
        return self.released

    @property
    def returncode(self) -> int | None:
        return self.proc.returncode

    def __enter__(self) -> HeldWriter:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, value: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.release()


def first_line(stream: IO[str] | None, seconds: float, what: str) -> str:
    """The first line a process writes to `stream`, read on a thread of its own so that a process that
    writes nothing fails the test after `seconds`, naming `what`, instead of hanging it."""
    assert stream is not None
    said: list[str] = []
    reader = threading.Thread(target=lambda: said.append(stream.readline()), daemon=True)
    reader.start()
    reader.join(seconds)
    if not said:
        raise AssertionError(f"{what}: nothing said in {seconds:g} s")
    return said[0]
