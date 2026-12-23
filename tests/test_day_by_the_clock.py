"""A day the record has no place for: a stranger's first import is a calendar and a folder of photos,
with no location, so no stay or move holds anything. The Day then reads in the order of the clock
instead of saying `nothing logged` (the stranger's first install, 22 December). The JSON is SPEC
§3.2.7's either way. Synthetic Oslo persona, who does not exist."""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from persona import HOME, TZ, dwell, event, flight, note, photo, utc

from logbook import cli
from logbook.contrib import serve
from logbook.core import day as day_reader
from logbook.core.store import Logbook

DAY = "2026-06-17"
DASH = "\u2013"
HEAD = "timeline      no place known for the day; by the clock"


def _message(clock: str, n: int) -> dict[str, Any]:
    payload = {
        "schema": "message/v1",
        "raw_id": f"m-{n}",
        "chat": {"id": "ola@example.org", "type": "direct"},
        "from_me": False,
        "sender": {"kind": "email", "value": "ola@example.org"},
        "text": "On my way",
    }
    return {"at": utc(DAY, clock), "source": "whatsapp", "kind": "message", "tier": 2, "payload": payload}


def _record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drafts: list[dict[str, Any]]) -> Logbook:
    lb = Logbook.init(tmp_path / "lb", TZ)
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    lb.append_many(drafts)
    return lb


def _drafts() -> list[dict[str, Any]]:
    return [
        event(utc(DAY, "12:00"), utc(DAY, "13:00"), "Kiln review"),
        event(utc(DAY, "09:00"), utc(DAY, "09:30"), "Standup"),
        event(utc(DAY, "00:00"), utc(DAY, "23:59"), "Kari in town", all_day=True),
        note(utc(DAY, "21:30"), "A long walk home"),
        *(photo(utc(DAY, clock)) for clock in ("14:05", "14:20", "14:55", "15:02", "19:10")),
        *(_message(clock, n) for n, clock in enumerate(("12:10", "12:40", "18:01"))),
    ]


def _text(capsys: pytest.CaptureFixture[str], day: str = DAY) -> str:
    cli.main(["day", day])
    return capsys.readouterr().out


def _page(lb: Logbook, day: str = DAY) -> str:
    at = datetime.fromisoformat("2026-07-20T10:00").replace(tzinfo=ZoneInfo(TZ))
    response = serve.Site(lb, now=lambda: at).respond(f"/day/{day}", "")
    assert response.status == 200
    return response.body.decode("utf-8")


def test_a_day_without_location_reads_in_the_order_of_the_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = _record(tmp_path, monkeypatch, _drafts())
    head = lb.meta["head"]
    rows = _text(capsys).splitlines()
    at = rows.index(f"  {HEAD}")
    assert rows[at + 1 : at + 10] == [
        f"  09:00{DASH}09:30  event  Standup",
        f"  12:00{DASH}13:00  event  Kiln review",
        f"  12:10{DASH}12:40  messages 2",
        f"  14:05{DASH}14:55  photos 3",
        "  15:02        photo  1",
        "  18:01        message 1",
        "  19:10        photo  1",
        "  21:30        note   A long walk home",
        "",
    ], "photos and messages are counted per hour of the clock, everything else is named"
    text = "\n".join(rows)
    assert "nothing logged" not in text and "unplaced" not in text, "said once, in the timeline"
    assert "all day       Kari in town" in text
    assert lb.meta["head"] == head


def test_the_json_of_such_a_day_is_the_specs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(tmp_path, monkeypatch, _drafts())
    cli.main(["day", DAY, "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["timeline"] == [], "nothing is placed that the record does not place"
    assert [i["title"] for i in data["unplaced"]] == ["Standup", "Kiln review", "A long walk home"]
    assert not {"loose", "clock"} & set(data)


def test_a_flight_keeps_its_row_among_the_rest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = _record(
        tmp_path,
        monkeypatch,
        [*_drafts(), flight(DAY, "561", "OSL", "ZRH", utc(DAY, "16:00"), utc(DAY, "18:10"))],
    )
    text = _text(capsys)
    order = [text.index(words) for words in (HEAD, "photo  1", "flight XY 561", "A long walk home")]
    assert order == sorted(order)
    page = _page(lb)
    clock = page[page.index('<ol class="timeline">') :]
    assert clock.index("Kiln review") < clock.index("XY 561") < clock.index("A long walk home")


def test_a_day_with_a_stay_reads_as_it_did(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    morning = dwell(DAY, "08:00", "11:00", HOME)
    lb = _record(tmp_path, monkeypatch, [*morning, *_drafts()])
    text = _text(capsys)
    assert HEAD not in text and "unplaced      12:00" in text
    page = _page(lb)
    assert "<h2>Unplaced</h2>" in page and "<h2>Photos outside any stay</h2>" in page


def test_a_day_that_holds_nothing_by_the_clock_still_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lb = _record(tmp_path, monkeypatch, _drafts())
    assert "timeline      nothing logged" in _text(capsys, "2026-06-20")
    assert "nothing logged" in _page(lb, "2026-06-20")


def test_the_page_shows_the_day_by_the_clock_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    page = _page(_record(tmp_path, monkeypatch, _drafts()))
    assert "nothing logged" not in page
    assert "<h2>Unplaced</h2>" not in page and "<h2>Photos outside any stay</h2>" not in page
    fold = page[page.index("<h2>Timeline</h2>") :]
    assert "2 events · 1 note · 5 photos · 3 messages" in fold[: fold.index("</summary>")]
    listed = html.unescape(re.sub(r"<[^>]+>", "", fold[: fold.index("<!--fold-->")]))
    assert day_reader.NO_PLACE in listed
    order = [listed.index(w) for w in ("Standup", "Kiln review", "photos 3", "A long walk home")]
    assert order == sorted(order)


def test_a_hidden_tier_is_not_counted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lb = _record(tmp_path, monkeypatch, _drafts())
    loose = day_reader.read(lb, DAY, tiers=(1,)).loose
    assert {item["kind"] for item in loose} == {"photo"}, "the messages are tier 2"


def test_the_hour_the_clocks_go_back_is_two_hours(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # 02:10 and 02:50 in summer time, then 02:10 again
    night = [photo(f"2026-10-25T{clock}:00Z") for clock in ("00:10", "00:50", "01:10")]
    _record(tmp_path, monkeypatch, night)
    text = _text(capsys, "2026-10-25")
    assert f"  02:10{DASH}02:50  photos 2" in text and "  02:10        photo  1" in text
