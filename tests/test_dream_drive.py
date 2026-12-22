"""A day with thousands of Google Drive events, dreamed: the material keeps a few of them and the
count of all, so the prompt stays small enough to send; nothing the draft records about its reading
changes. Synthetic Oslo persona, who does not exist; the model is an in-process fake."""

from __future__ import annotations

import json
import urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from persona import HOME, dwell, note, utc
from test_dream import _answer, _cli, _draft_lines, _fake, _policy

from logbook.contrib import dream, model_client
from logbook.core import policy
from logbook.core.store import Logbook

DAY = "2026-06-10"
MANY = 3000
AT_HOME = ("08:00", "18:00")


def _event(at: str, title: str, source: str = "drive") -> dict[str, Any]:
    return {
        "at": at,
        "source": source,
        "kind": "event",
        "tier": 1,
        "payload": {
            "schema": "event/v1",
            "raw_id": f"{source}/{title}@{at}",
            "title": title,
            "all_day": False,
            "calendar": {"id": source, "name": source},
        },
    }


def _files(many: int, first: str, every_s: int = 10) -> list[dict[str, Any]]:
    """`many` files edited one after the other from `first` on."""
    start = datetime.fromisoformat(utc(DAY, first).replace("Z", "+00:00"))
    return [
        _event((start + timedelta(seconds=n * every_s)).strftime("%Y-%m-%dT%H:%M:%SZ"), f"Edited Sheet {n}")
        for n in range(many)
    ]


def _record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *more: dict[str, Any]) -> Logbook:
    lb = Logbook.init(tmp_path / "logbook", "Europe/Oslo")
    lines = [*dwell(DAY, *AT_HOME, HOME, every_min=20), note(utc(DAY, "12:30"), "Lunch at home."), *more]
    lb.append_many(sorted(lines, key=lambda line: str(line["at"])))
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    monkeypatch.setenv(model_client.ENDPOINT_ENV, "http://127.0.0.1:8080/v1")
    monkeypatch.setenv(model_client.MODEL_ENV, "qwen2.5-7b-instruct")
    monkeypatch.setattr(policy, "today", lambda: date(2026, 6, 20))
    _policy(lb, {"max_tier": 2, "until": "2026-12-31"})
    return lb


def test_a_day_of_thousands_of_drive_events_is_small_enough_to_send(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_network
) -> None:
    lb = _record(
        tmp_path,
        monkeypatch,
        *_files(MANY, "08:30"),  # at home
        *_files(MANY, "19:00", 3),  # where the track has nothing
        _event(utc(DAY, "10:00"), "Boat meeting", "gcal"),
        _event(utc(DAY, "20:00"), "Dinner", "gcal"),
    )
    seen = _fake(monkeypatch)
    code, out, err = _cli("dream", "day", DAY)
    assert code == 0, out + err
    material = seen["material"]
    assert len(json.dumps(material)) < 20_000
    (home,) = [e for e in material["timeline"] if e.get("drive")]
    titles = [e["title"] for e in home["events"]]
    assert "Boat meeting" in titles and len(titles) == dream.DRIVE_GIVEN + 1
    assert home["drive"] == {"count": MANY}
    unplaced = [u["title"] for u in material["unplaced"]]
    assert "Dinner" in unplaced and len(unplaced) == dream.DRIVE_GIVEN + 1
    assert material["unplaced_drive"] == {"count": MANY}
    # what the draft says it read is the day's lines, as before: a day is not dreamed again for this
    (draft,) = _draft_lines(lb)
    assert draft["payload"]["read_count"] > 2 * MANY
    assert draft["payload"]["extra"]["compared_count"] == draft["payload"]["read_count"]


def test_a_few_drive_events_are_given_as_they_were(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_network
) -> None:
    _record(tmp_path, monkeypatch, *_files(dream.DRIVE_GIVEN, "08:30"), *_files(2, "19:00"))
    seen = _fake(monkeypatch)
    assert _cli("dream", "day", DAY)[0] == 0
    material = seen["material"]
    assert sum(len(e.get("events", [])) for e in material["timeline"]) == dream.DRIVE_GIVEN
    assert len(material["unplaced"]) == 2
    assert "unplaced_drive" not in material and not any("drive" in e for e in material["timeline"])


def test_a_sentence_may_say_how_many_files_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_network
) -> None:
    lb = _record(tmp_path, monkeypatch, *_files(MANY, "08:30"))

    def answer(material: dict[str, Any]) -> dict[str, Any]:
        (home,) = [e for e in material["timeline"] if e.get("drive")]
        said = {"text": f"You were at home while {MANY} files changed.", "evidence": home["ref"][:1]}
        return _answer(material, story=[said], questions=[])

    _fake(monkeypatch, answer)
    code, out, err = _cli("dream", "day", DAY)
    assert code == 0, out + err
    story = _draft_lines(lb)[0]["payload"]["segments"][0]
    assert "unsupported" not in story and story["evidence"]


def test_a_refused_request_says_how_large_it_was(no_network) -> None:
    """A 400 or a 413 is most often a prompt too long for the model; the size is said, never a word
    of the material."""

    def refuse(status: int) -> Any:
        def send(url: str, body: dict[str, Any], headers: Any, timeout: float) -> dict[str, Any]:
            raise urllib.error.HTTPError(url, status, "Bad Request", {}, None)  # type: ignore[arg-type]

        return send

    ep = model_client.Endpoint("http://127.0.0.1:1/v1/chat/completions", "m")
    messages = [{"role": "user", "content": "lunch " * 50_000}]
    for status in (400, 413):
        with pytest.raises(model_client.ModelError, match=r"about 100,0[0-9]{2} tokens") as told:
            model_client.complete(ep, messages, transport=refuse(status))
        assert "lunch" not in str(told.value)
    with pytest.raises(model_client.ModelError) as told:
        model_client.complete(ep, messages, transport=refuse(401))
    assert "tokens" not in str(told.value)
