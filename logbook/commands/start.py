"""`logbook start`: the first run, in the browser. The pages are `logbook.contrib.first_year`'s; this makes
the record when there is none, hands the pages `logbook add`'s own reader, and opens the browser."""

from __future__ import annotations

import argparse
import contextlib
import io
import math
import os
import sys
import threading
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from ..contrib import serve, service, typical_year
from ..core.store import CodeCheckoutError, Logbook
from .common import Subparsers, _airports, _under_home

if TYPE_CHECKING:
    from ..contrib import first_year


def start_arguments(sub: Subparsers) -> None:
    """`logbook start [--port N] [--no-browser]`."""
    s = sub.add_parser(
        "start",
        help="your typical year, from the photos you already have",
        description="open a page in your browser that asks where your photos are, reads them on this machine"
        " and shows what your years have in common; makes the record (~/Logbook) when there is none."
        " Run again, it opens the year, and reads more photos when you ask. Ctrl-C stops it",
    )
    s.add_argument("--port", type=int, default=None, metavar="N", help=f"the port (default {serve.PORT})")
    s.add_argument("--no-browser", action="store_true", help="print the address and open nothing")
    s.set_defaults(fn=cmd_start)


def cmd_start(a: argparse.Namespace) -> None:
    """The record found or made, then the Library served with the first-run pages (`first_year`): the
    browser on the choice of photos, or on the typical year when the record has photos with a place."""
    from ..contrib import first_year  # the readers with it: never at `--help`

    lb = _record()
    with lb.index() as idx:
        path = typical_year.PATH if idx.photo_points() else first_year.PATH

    def ready(address: str) -> None:
        print(
            f"Logbook is open in your browser: {address}{path}\n"
            "Leave this window open while you use it. To stop, press Ctrl-C here; `logbook start` opens it"
            " again."
        )
        if not a.no_browser and _has_browser():
            threading.Thread(target=webbrowser.open, args=(address + path,), daemon=True).start()

    port = serve.PORT if a.port is None else a.port
    if a.port is None and service.answering(port):  # a `logbook serve` has it: any free one
        port = 0
    try:
        _serve(lb, port, ready)
    except OSError as e:
        if a.port is not None or port == 0:
            print(f"start: cannot listen on {serve.HOST}:{port}: {e}", file=sys.stderr)
            sys.exit(2)
        _serve(lb, 0, ready)


def reader(lb: Logbook) -> first_year.Reader:
    """`logbook add`'s own reading of one input, for the pages: the same lines, and nothing on stdout."""

    def read(name: str, path: Path, watch: Callable[[first_year.Drafts], first_year.Drafts]) -> object:
        from ..contrib import adapters
        from .add import _append_with

        adapter = adapters.named(name)
        assert adapter is not None, name
        with contextlib.redirect_stdout(io.StringIO()):  # the page says it; a refusal is stderr's
            return _append_with(lb, adapter, path, watch=watch)

    return read


def _serve(lb: Logbook, port: int, ready: Callable[[str], None]) -> None:
    """Live, never from pages built ahead: the year must be the one just read."""
    from ..contrib import first_year

    serve.serve(
        lb,
        port=port,
        airports=_airports(None),
        limit_s=math.inf,
        start=lambda site: first_year.Start(site, reader(lb)),
        ready=ready,
    )


def _record() -> Logbook:
    """The record every other command finds, or a new one where `init` makes it, asking nothing. A
    `LOGBOOK_HOME` that names no record yet is where the new one goes, never passed over for another."""
    from ..contrib import demo, doctor

    named = os.environ.get("LOGBOOK_HOME", "").strip()
    root = Path(named).expanduser() if named else Path.home() / "Logbook"
    lb: Logbook | None = None
    if not named or (root / "logbook.json").exists():
        with contextlib.suppress(FileNotFoundError):
            lb = Logbook.find()
    if lb is not None:
        if demo.is_demo(lb.meta):
            print(
                f"start: {_under_home(lb.root)} is the demo record, not yours, and your photos do not belong"
                " in it. Type `LOGBOOK_HOME=~/MyLogbook logbook start` to begin your own beside it.",
                file=sys.stderr,
            )
            sys.exit(2)
        return lb
    from .record import _tz_default

    cloud = doctor.cloud_folder(root, os.environ)
    if cloud is not None:
        print(f"start: {_under_home(root)} is under {cloud}; {doctor.CLOUD_REASON}.", file=sys.stderr)
        sys.exit(2)
    try:
        lb = Logbook.init(root, _tz_default())
    except (CodeCheckoutError, OSError) as e:
        print(f"start: {e}", file=sys.stderr)
        sys.exit(2)
    print(f"Made your Logbook at {_under_home(root)}: a folder of plain files, yours.")
    return lb


def _has_browser() -> bool:
    """Whether opening a browser would show the person one: not over SSH, nor on a Linux with no desktop,
    where a text browser would take the terminal."""
    if os.environ.get("SSH_CONNECTION"):
        return False
    return sys.platform in ("darwin", "win32") or bool(
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    )
