"""Measure the Library's doors and a Day on a synthetic record built by scripts/bench_library.py.

Kept outside the repository (part 1 of session 05: measure only). Each route runs in a fresh
process: cold = first request after the Site starts, warm = the second. Modes:
  live   Site as `logbook serve` makes it (read_later=True), no build
  full   live, but read_later=False (the Day's whole-record readings done before it answers)
  built  Site with the Library built ahead (library_build), as `logbook serve --built`
  build  run a full build once and report its time and slowest pages
Usage: python measure.py ROOT MODE [route ...] [--profile]
"""

from __future__ import annotations

import cProfile
import io
import json
import os
import pstats
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/claude/logbook")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import bench_library as bench  # noqa: E402

ROUTES = [
    "/",
    "/life",
    "/life?zoom=life",
    "/people",
    "/places",
    "/ask",
    "/ask?q=boat",
    "/gear",
    "/day/{day}",
    "/day/{today}",
    "/day/{recent}",
]


def child(root: Path, mode: str, route: str, profile: bool) -> dict:
    from logbook.contrib import library_build, serve
    from logbook.core.store import Logbook

    os.environ.update(bench._environment(root))
    lb = Logbook(root / "record")
    library = library_build.Library(lb, now=lambda: bench.NOW) if mode == "built" else None
    site = serve.Site(lb, now=lambda: bench.NOW, read_later=(mode != "full"), library=library)
    path, _, query = route.partition("?")
    out: dict = {"route": route, "mode": mode}
    if mode == "append":  # a sync just wrote one line: the head moved since the readings were kept
        from datetime import timedelta
        lb.append(at=bench._stamp(bench.NOW - timedelta(minutes=30)), source="manual", kind="note", tier=2,
                  payload={"schema": "note/v1", "text": "One more line, as a sync would write it."})
    prof = cProfile.Profile() if profile else None

    def ask() -> serve.Response:
        if library is not None:
            got = site.quick(path, query)
            if got is not None:
                return got
        return site.respond(path, query)

    t = time.perf_counter()
    if prof:
        prof.enable()
    first = ask()
    if prof:
        prof.disable()
    out["cold_s"] = round(time.perf_counter() - t, 3)
    out["status"] = first.status
    out["bytes"] = len(first.body)
    t = time.perf_counter()
    second = ask()
    out["warm_s"] = round(time.perf_counter() - t, 3)
    out["same"] = second.body == first.body
    # the Day's later readings: wait for them, then a third request (what the next visit sees)
    threads = getattr(site, "_day_later_threads", [])
    t = time.perf_counter()
    for th in list(threads):
        th.join()
    out["later_wait_s"] = round(time.perf_counter() - t, 3)
    t = time.perf_counter()
    third = ask()
    out["third_s"] = round(time.perf_counter() - t, 3)
    out["third_same_as_first"] = third.body == first.body
    out["peak_mb"] = bench.peak_mb()
    if prof:
        s = io.StringIO()
        pstats.Stats(prof, stream=s).sort_stats("cumulative").print_stats(40)
        out["profile"] = s.getvalue()
    return out


def do_build(root: Path) -> dict:
    from logbook.contrib import library_build, serve
    from logbook.core.store import Logbook

    os.environ.update(bench._environment(root))
    lb = Logbook(root / "record")
    site = serve.Site(lb, now=lambda: bench.NOW)
    library = library_build.Library(lb, now=lambda: bench.NOW)
    workers = int(os.environ.get("WORKERS", "1"))
    t = time.perf_counter()
    res = library_build.build(lb, site, library, say=lambda s: print(s, file=sys.stderr, flush=True),
                              full=True, workers=workers)
    return {
        "seconds": round(time.perf_counter() - t, 1),
        "pages": res.pages,
        "written": res.written,
        "failed": res.failed,
        "slowest": res.slowest,
        "peak_mb": bench.peak_mb(),
    }


def main() -> None:
    root = Path(sys.argv[1])
    mode = sys.argv[2]
    rest = [a for a in sys.argv[3:] if a != "--profile"]
    profile = "--profile" in sys.argv
    if mode.startswith("child:"):
        print(json.dumps(child(root, mode[6:], rest[0], profile)))
        return
    if mode == "build":
        print(json.dumps(do_build(root), indent=2))
        return
    built = json.loads((root / "built.json").read_text())
    day = bench.busiest_day(root)
    today = bench.LAST_DAY.isoformat()
    routes = rest or ROUTES
    for r in routes:
        route = r.format(day=day, today=today, recent="2026-10-17")
        argv = [sys.executable, __file__, str(root), f"child:{mode}", route] + (["--profile"] if profile else [])
        t = time.perf_counter()
        p = subprocess.run(argv, capture_output=True, text=True, timeout=7200)
        if p.returncode != 0:
            print(json.dumps({"route": route, "mode": mode, "error": p.stderr[-800:],
                              "wall_s": round(time.perf_counter() - t, 1)}), flush=True)
            continue
        res = json.loads(p.stdout.strip().splitlines()[-1])
        prof = res.pop("profile", None)
        print(json.dumps(res), flush=True)
        if prof:
            print(prof, file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
