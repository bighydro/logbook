"""The real server (live, as `logbook serve` runs it, limit given): open the menu as a phone would —
the heavy doors first, then a Day — and time each answer over HTTP. Synthetic record only."""

import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

REPO = Path("/home/claude/logbook")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import bench_library as bench  # noqa: E402

root = Path(sys.argv[1])
limit = float(sys.argv[2]) if len(sys.argv) > 2 else 15.0
os.environ.update(bench._environment(root))
from logbook.contrib import serve  # noqa: E402
from logbook.core.store import Logbook  # noqa: E402

lb = Logbook(root / "record")
mode = sys.argv[3] if len(sys.argv) > 3 else "live"
server = serve.make_server(lb, port=8799, limit_s=limit, built=(mode == "built"), say=lambda s: print("say:", s, flush=True))
threading.Thread(target=server.serve_forever, daemon=True).start()
time.sleep(0.5)
results = {}


def get(path: str, delay: float) -> None:
    time.sleep(delay)
    t = time.perf_counter()
    try:
        with urllib.request.urlopen("http://127.0.0.1:8799" + path, timeout=900) as r:
            status, n = r.status, len(r.read())
    except urllib.error.HTTPError as e:
        status, n = e.code, 0
    results[path] = {"started_at_s": delay, "seconds": round(time.perf_counter() - t, 2), "status": status, "bytes": n}


if mode == "built":
    from datetime import timedelta
    lb.append(at=bench._stamp(bench.NOW - timedelta(minutes=20)), source="manual", kind="note", tier=2,
              payload={"schema": "note/v1", "text": "A sync wrote a line."})
    plan = [("/life", 0.0), ("/people", 0.1), ("/day/2026-10-18", 3.0), ("/day/2025-10-14", 3.2),
            ("/day/2026-10-17", 3.4), ("/places", 3.6), ("/day/2026-10-16", 20.0), ("/day/2025-06-14", 20.2)]
else:
  plan = [("/life", 0.0), ("/people", 0.2), ("/places", 0.4), ("/day/2026-10-14", 1.0), ("/day/2026-10-10", 1.2), ("/", 1.4)]
threads = [threading.Thread(target=get, args=p) for p in plan]
for t in threads:
    t.start()
for t in threads:
    t.join()
print(json.dumps({"limit_s": limit, "results": results}, indent=1))
server.shutdown()
