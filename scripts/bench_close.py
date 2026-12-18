"""The 06:00 close's Library build on a large synthetic record while another process appends: the
reproduction of 18 Dec 2026 (a close of 9 h 17 min on the owner's Air).

    uv run python scripts/bench_close.py                       # 2,000,000 lines, an append every 2 s
    uv run python scripts/bench_close.py --lines 300000        # quicker
    uv run python scripts/bench_close.py --every 0.5 --backup-at 30

It builds `scripts/bench_library.py`'s synthetic record (the Oslo persona, who does not exist; nothing here
reads a real record) under `--root`, unless one of that size is there, turns the Library's built pages on,
and then, at once:

- builds every page with four worker processes, as the close does (`library_build.build`);
- appends a note every `--every` seconds from another process, as `videos infer`, `day sign` or `people
  merge` do on the owner's machine while the close runs;
- takes a backup after `--backup-at` seconds (`backup.snapshot`);
- watches the index: its file (deleted and made again means built again from the first line) and its
  rollback journal (how much one transaction holds).

It prints how long the build took, the pages that failed, the appends that failed and the longest wait of
one, how many times the index was made again, the journal's peak, and whether the backup verified.

Before the fix (logbook 1.3.2, 2,000,000 lines, an append every 2 s, 4 cores): after 32 minutes 14 of 490
pages, the 1 GB index made again from the first line six times in eleven minutes. After: 11 min 29 s, 509
pages, none failed, every append written (the longest wait 6.1 s), the journal's peak 2 MB, the backup
verified during the build."""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
APPENDER = r"""
import sys, time
from logbook.core.store import Logbook
lb, every, n = Logbook.find(), float(sys.argv[1]), 0
while True:
    n += 1
    began = time.monotonic()
    try:
        at = "2026-12-18T05:%02d:%02dZ" % (n // 60 % 60, n % 60)
        text = f"Ines checked the mooring, round {n}."
        lb.append(at=at, source="manual", kind="note", tier=1, payload={"schema": "note/v1", "text": text})
        print(f"ok {time.monotonic() - began:.1f}", flush=True)
    except Exception as e:
        print(f"failed {time.monotonic() - began:.1f} {type(e).__name__}: {e}", flush=True)
    time.sleep(every)
"""


def bench() -> Any:
    spec = importlib.util.spec_from_file_location("bench_library", HERE / "bench_library.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["bench_library"] = module
    spec.loader.exec_module(module)
    return module


def say(text: str) -> None:
    print(text, flush=True)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--lines", type=int, default=2_000_000)
    p.add_argument("--root", type=Path, default=HERE.parent / "tests" / "perf" / ".close")
    p.add_argument("--every", type=float, default=2.0, help="seconds between two appends")
    p.add_argument("--backup-at", type=float, default=60.0, help="seconds into the build the backup starts")
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args(argv)
    b = bench()
    built = args.root / "built.json"
    if not built.exists() or json.loads(built.read_bytes()).get("asked") != args.lines:
        import shutil

        shutil.rmtree(args.root, ignore_errors=True)
        args.root.mkdir(parents=True)
        say(f"building {args.lines:,} synthetic lines in {args.root} …")
        shape = b.build(args.root, args.lines, b.SEED, 600, 4, 60)
        built.write_bytes(json.dumps({"asked": args.lines, **shape}, indent=2).encode("utf-8"))
    os.environ.update(b._environment(args.root))
    from logbook.contrib import backup, library_build
    from logbook.core.store import Logbook

    lb = Logbook.find()
    with lb.index():
        pass
    index = lb.index_path
    journal = index.with_name(index.name + "-journal")
    seen: dict[str, Any] = {"files": set(), "peak": 0}
    stop = threading.Event()

    def watch() -> None:
        while not stop.is_set():
            with contextlib.suppress(OSError):
                seen["files"].add(index.stat().st_ino)
            with contextlib.suppress(OSError):
                seen["peak"] = max(seen["peak"], journal.stat().st_size)
            time.sleep(0.5)

    threading.Thread(target=watch, daemon=True).start()
    appender = subprocess.Popen(
        [sys.executable, "-c", APPENDER, str(args.every)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
    )
    said: list[str] = []
    assert appender.stdout is not None
    out = appender.stdout
    threading.Thread(target=lambda: said.extend(line.strip() for line in out), daemon=True).start()
    taken: dict[str, str] = {}

    def take_backup() -> None:
        time.sleep(args.backup_at)
        began = time.monotonic()
        try:
            r = backup.snapshot(Logbook.find(), args.root / "backup")
            taken["backup"] = f"verified at seq {r.seq:,} in {time.monotonic() - began:.0f} s"
        except Exception as e:
            taken["backup"] = f"failed in {time.monotonic() - began:.0f} s: {type(e).__name__}: {e}"

    backing = threading.Thread(target=take_backup)
    backing.start()
    began = time.monotonic()
    try:
        r = library_build.build(lb, workers=args.workers, full=True, say=say)
        say(f"library build: {time.monotonic() - began:.0f} s, {r.pages} pages, {len(r.failed)} failed")
        for target, why in list(r.failed.items())[:5]:
            say(f"  failed {target}: {why[:150]}")
    finally:
        appender.terminate()
        appender.wait()
        backing.join()
        stop.set()
    ok = [s for s in said if s.startswith("ok")]
    failed = [s for s in said if s.startswith("failed")]
    longest = max((float(s.split()[1]) for s in ok + failed), default=0.0)
    say(f"appends: {len(ok)} written, {len(failed)} failed, the longest {longest:.1f} s")
    for s in failed[:3]:
        say(f"  {s[:200]}")
    say(f"the index made again from the first line: {len(seen['files']) - 1} times")
    say(f"the index's journal at its peak: {seen['peak'] / 2**20:.0f} MB")
    say(f"backup: {taken.get('backup')}")


if __name__ == "__main__":
    main()
