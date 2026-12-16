"""`scripts/time_doors.py`: the doors timed through a running server, times and statuses only, never a
word of a page. On the Oslo persona's fortnight (`persona.py`), who does not exist."""

from __future__ import annotations

import importlib.util
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from persona import persona_record

from logbook.contrib import serve
from logbook.core.store import Logbook

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "time_doors.py"
_spec = importlib.util.spec_from_file_location("time_doors", SCRIPT)
assert _spec is not None and _spec.loader is not None
time_doors: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(time_doors)

ROW = re.compile(r"^(/[a-z?=/]*|/day/(today|\d+ days? ago|a year ago)) +\d+\.\d\d +\d+\.\d\d  \d{3}/\d{3}$")


def test_it_prints_times_and_statuses_and_nothing_of_the_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = persona_record(tmp_path, monkeypatch)
    seq = Logbook(lb.root).meta["seq"]
    server = serve.Server(0, serve.Site(lb, now=lambda: datetime(2026, 6, 21, 10, tzinfo=UTC)), limit_s=60)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert time_doors.main(["--port", str(server.server_address[1])]) == 0
    finally:
        server.shutdown()
        server.server_close()
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["page", "first", "s", "second", "s", "status"]
    rows = lines[1:]
    assert len(rows) == len(time_doors.DOORS) + 3
    for row in rows:
        assert ROW.match(row), row
    assert "Nordmann" not in "\n".join(lines) and "2026" not in "\n".join(lines)
    assert Logbook(lb.root).meta["seq"] == seq, "a reading writes nothing"


def test_no_server_is_said_in_one_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert time_doors.main(["--port", "1"]) == 2
    assert "no Library answers" in capsys.readouterr().err
