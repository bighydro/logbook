"""Time the Library's doors on your own record, through the server that is already running.

    python3 scripts/time_doors.py [--port 8765] [--days 1]

Asks the running `logbook serve` (http://127.0.0.1:PORT/) for Today, Life, People, Places, Ask, the gear
and a few Days, twice each, and prints how long each answer took and its status. Nothing else: no
page's words, no name, no count. It only reads (GET), as a browser does, so nothing is written to the
record. Run it once before an update and once after, and compare the two tables.

The first visit of a page is the one that matters on the phone; the second is the page the server
kept. A 503 is a page stopped at the server's limit ("Still reading"). Standard library only: it runs
with any Python 3.10 or later, from a clone or piped (`git show REF:scripts/time_doors.py | python3 -`).
"""

from __future__ import annotations

import argparse
import http.client
import sys
import time
from datetime import date, timedelta

DOORS = ("/", "/life", "/life?zoom=life", "/people", "/places", "/ask", "/gear")
TIMEOUT_S = 600.0


def ask(port: int, path: str, timeout: float = TIMEOUT_S) -> tuple[int, float]:
    """One GET, its body read and dropped: the status and the seconds it took (status 0: no answer)."""
    began = time.monotonic()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET", path, headers={"Connection": "close"})
        answer = conn.getresponse()
        answer.read()
        status = answer.status
    except (OSError, http.client.HTTPException):
        status = 0
    finally:
        conn.close()
    return status, time.monotonic() - began


def routes(days: int, today: date) -> list[str]:
    """The doors, then today's Day and the `days` days before it, then a Day a year ago."""
    out = list(DOORS)
    out += [f"/day/{(today - timedelta(days=n)).isoformat()}" for n in range(days + 1)]
    out.append(f"/day/{(today - timedelta(days=365)).isoformat()}")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="time the Library's doors through the running server")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--days", type=int, default=1, help="Days before today to time (default 1)")
    a = p.parse_args(argv)
    status, _took = ask(a.port, "/favicon.ico", timeout=10)
    if status != 204:
        print(f"no Library answers at http://127.0.0.1:{a.port}/ (start it: logbook serve)", file=sys.stderr)
        return 2
    print(f"{'page':<24} {'first s':>8} {'second s':>9}  status")
    for path in routes(a.days, date.today()):
        first, took1 = ask(a.port, path)
        second, took2 = ask(a.port, path)
        shown = path if not path.startswith("/day/") else "/day/" + _relative(path[5:])
        print(f"{shown:<24} {took1:>8.2f} {took2:>9.2f}  {first}/{second}", flush=True)
    return 0


def _relative(day: str) -> str:
    """A Day named by how long ago it is (today, 1 day ago, a year ago), never by its date."""
    n = (date.today() - date.fromisoformat(day)).days
    return "today" if n == 0 else "a year ago" if n == 365 else f"{n} day{'s' if n != 1 else ''} ago"


if __name__ == "__main__":
    sys.exit(main())
