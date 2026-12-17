"""The labelling game as the captain uses it at Christmas (16 December 2026): the record and its Library on
one computer, opened from a laptop through Tailscale Serve (the `setup phone` path), the tapes' files on
the laptop alone. The page holds every open scene when it opens; it asks once for the laptop's tape folder
and plays a scene from the file there (`blob:`, found by name and size, from the scene's start), nothing
uploaded; an answer waits in the browser while the connection is down and goes to the record when it is
back, through the phone path and `review video`'s writer. Only what that needs is in the page's security
policy. On the synthetic tape of `test_videos_infer.py` and the demo record; nobody and nothing here
exists."""

from __future__ import annotations

import base64
import hashlib
import html
import http.client
import json
import re
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
from persona import resolution
from test_serve_hosts import FORWARDED, HOST, LOGIN, SETTING, Served
from test_video_review import PIER
from test_videos_infer import HOME_01, TAPE, FakeMedia, FakeSpeech, FakeVision, _cache, _video
from test_videos_infer import _run as _infer

from logbook.contrib import demo, label_game, phone, serve
from logbook.core.store import Logbook
from logbook.labs import scenes

PAGE = "/videos/label"
ANSWER = "/videos/label/answer"
ASTRID = "019cadd3-6bc0-7dcd-9133-000000000101"
ORIGIN = f"https://{HOST}"
OWNER = [("Host", HOST), *FORWARDED, (phone.LOGIN_HEADER, LOGIN), ("Origin", ORIGIN)]
DEST, SITE = "Sec-Fetch-Dest", "Sec-Fetch-Site"
BY_SCRIPT = [(DEST, "empty"), ("Sec-Fetch-Mode", "cors"), (SITE, "same-origin")]
FIRST_PAGE_S = 2.0  # the captain's budget for the first page, on the demo record with 22 tapes
TAPES = 22  # the family's tapes, as many as the captain's Drive folder holds
RECORDINGS = 40  # each synthetic tape: the four recordings of `TAPE`, ten times over


def _tape_record(root: Path, monkeypatch: pytest.MonkeyPatch, tapes: dict[str, str]) -> Logbook:
    """`root`'s record with the tapes `tapes` (Drive id: title) inferred with the fakes, their files then
    gone from the record's computer, as `videos infer` leaves them."""
    lb = Logbook(root)
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    (lb.root / "places.json").write_text(
        json.dumps({"Vollen Brygge": {"lat": 59.8012, "lon": 10.4613, "radius_m": 150, "kind": "other"}}),
        encoding="utf-8",
    )
    found = (FakeMedia({k: TAPE * (RECORDINGS // len(TAPE)) for k in tapes}), FakeSpeech(), FakeVision())
    monkeypatch.setattr(scenes, "detect", lambda *_a: found)
    for drive_id, title in tapes.items():
        _video(lb, drive_id, title)
        _cache(lb, drive_id)
    assert _infer() == 0
    assert not any((lb.root / "state" / "videos").glob("*")), "the files are gone from the record's computer"
    return Logbook(lb.root)


@pytest.fixture
def tv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Logbook]:
    """One tape on the record's computer, one person named, and the phone setting: the Christmas set-up."""
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    lb.append_many([resolution(("email", "astrid.bakke@example.org"), ASTRID, "Astrid Bakke")])
    lb.set_meta(**{phone.KEY: SETTING})
    yield _tape_record(lb.root, monkeypatch, {HOME_01: "Home 01.mp4"})


def _post(served: Served, form: dict[str, str], headers: list[tuple[str, str]], path: str = ANSWER) -> Any:
    body = urlencode(form).encode("utf-8")
    connection = http.client.HTTPConnection("127.0.0.1", served.port, timeout=30)
    try:
        connection.putrequest("POST", path, skip_host=True, skip_accept_encoding=True)
        for name, value in [
            *headers,
            ("Content-Type", "application/x-www-form-urlencoded;charset=UTF-8"),
            ("Content-Length", str(len(body))),
        ]:
            connection.putheader(name, value)
        connection.endheaders(body)
        reply = connection.getresponse()
        return reply.status, reply.getheader("Content-Type") or "", reply.read().decode("utf-8")
    finally:
        connection.close()


def _form(lb: Logbook, **fields: str) -> dict[str, str]:
    scene = label_game.read(lb, 1)["scene"]
    return {"scene": scene["ref"], "row": scene["id"], "at": "1", "reply": "json", **fields}


def _seq(lb: Logbook) -> int:
    return int(Logbook(lb.root).meta["seq"])


def _hash(script: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()


# -- the page holds the whole list, and no proposal --------------------------------------------------------


def test_the_page_holds_every_open_scene_and_no_proposal(tv: Logbook) -> None:
    page = serve.Site(tv).respond(PAGE, "").body.decode("utf-8")
    held = json.loads(html.unescape(re.search(r'data-scenes="([^"]*)"', page)[1]))  # type: ignore[index]
    data = label_game.read(tv, 1)
    assert held == data["scenes"] and len(held) == data["of"] > 1
    first = held[0]
    assert first["file_name"] == "Home 01.mp4" and first["bytes"] == 12, (
        "found on the laptop by name and size"
    )
    assert {"ref", "id", "start", "end", "name", "span"} <= set(first)
    shown = page.split("<main>")[1].split("<script>")[0]  # what is shown: not the styles, not the script
    assert "proposal" not in shown and "Vollen Brygge" not in page, "hidden until an answer is entered"


def test_the_page_asks_once_for_the_tape_folder_and_plays_from_the_laptop(tv: Logbook) -> None:
    page = serve.Site(tv).respond(PAGE, "").body.decode("utf-8")
    assert 'type="file"' in page and "webkitdirectory" in page
    assert "/videos/file/" not in page, "the record's computer serves no tape"
    script = label_game.SCRIPT
    for needed in ('normalize("NFC")', "createObjectURL", "revokeObjectURL", "currentTime=s.start"):
        assert needed in script, needed
    assert script.count("fetch(") == 1, "one request: an answer, to the form's own address"
    for sent in ("XMLHttpRequest", "sendBeacon", "WebSocket", "FormData", ".files[i]+"):
        assert sent not in script, "no file is uploaded"


def test_the_page_s_policy_allows_only_what_it_needs(tv: Logbook) -> None:
    csp = serve.Site(tv).respond(PAGE, "").csp
    rules = {part.split()[0]: part.split()[1:] for part in (p.strip() for p in csp.split(";")) if part}
    assert rules["media-src"] == ["blob:"], "a file the viewer picked, played in the browser"
    assert rules["connect-src"] == ["'self'"], "an answer, to the record's computer only"
    assert rules["script-src"] == [f"'{_hash(label_game.SCRIPT)}'"]
    assert rules["frame-ancestors"] == ["'none'"] and "frame-src" not in rules and "img-src" not in rules
    assert serve.Site(tv).respond("/", "").csp.count("connect-src") == 0, "no other page may connect"


def test_answers_wait_in_the_browser_and_the_screen_counts_them(tv: Logbook) -> None:
    page = serve.Site(tv).respond(PAGE, "").body.decode("utf-8")
    assert 'id="waiting"' in page
    script = label_game.SCRIPT
    for needed in ("localStorage", '"online"', "setTimeout(", "wait in this browser"):
        assert needed in script, needed


# -- an answer from the script, through the phone path -----------------------------------------------------


def test_an_answer_from_the_laptop_s_script_is_written_through_the_phone_path(tv: Logbook) -> None:
    seq = _seq(tv)
    served = Served(Logbook(tv.root), built=False)
    try:
        status, kind, body = _post(served, _form(tv, where="Hjemme", who="Astrid"), OWNER + BY_SCRIPT)
    finally:
        served.close()
    assert status == 200 and kind.startswith("application/json"), body
    reply = json.loads(body)
    assert reply["answered"]["you"] == {"where": "Hjemme", "when": None, "who": "Astrid Bakke"}
    assert reply["answered"]["proposal"]["where"] == "Vollen Brygge", "shown beside, once answered"
    (line,) = [x for x in Logbook(tv.root).lines() if int(x["seq"]) > seq]
    assert line["payload"]["method"] == "owner" and line["payload"]["ref"]["value"].endswith(
        f"#t={PIER[0]},{PIER[1]}"
    )


@pytest.mark.parametrize(
    ("why", "headers", "path"),
    [
        (
            "from inside a frame",
            [*OWNER, ("Sec-Fetch-Dest", "iframe"), ("Sec-Fetch-Site", "same-origin")],
            ANSWER,
        ),
        (
            "from another site",
            [*OWNER, ("Sec-Fetch-Dest", "empty"), ("Sec-Fetch-Site", "cross-site")],
            ANSWER,
        ),
        (
            "another login",
            [*OWNER[:-2], (phone.LOGIN_HEADER, "astrid.bakke@example.org"), *OWNER[-1:]],
            ANSWER,
        ),
        ("by script, to another act", OWNER + BY_SCRIPT, "/star"),
    ],
)
def test_the_script_s_way_in_is_the_answer_s_alone(tv: Logbook, why: str, headers: Any, path: str) -> None:
    seq = _seq(tv)
    served = Served(Logbook(tv.root), built=False)
    try:
        status, _kind, _body = _post(served, _form(tv, who="Astrid"), headers, path)
    finally:
        served.close()
    assert status == 403, why
    assert _seq(tv) == seq, "nothing written"


def test_an_answer_that_cannot_be_written_is_not_kept_waiting(tv: Logbook) -> None:
    site = serve.Site(tv)
    bad = site.write(ANSWER, _form(tv, who="Sindre Holm"), "127.0.0.1", None)
    assert bad.status == 400 and json.loads(bad.body) == {
        "error": json.loads(bad.body)["error"],
        "keep": False,
    }
    assert "nobody" in json.loads(bad.body)["error"]
    gone = site.write(ANSWER, {**_form(tv, who="Astrid"), "row": "0" * 16}, "127.0.0.1", None)
    assert gone.status == 409 and json.loads(gone.body)["keep"] is False, "answered or changed since"


# -- the first page, on the demo record --------------------------------------------------------------------


def test_the_first_page_takes_under_2_seconds_on_the_demo_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The demo record (`logbook demo`), and 22 synthetic tapes of 40 recordings on it: the page with the
    whole list, asked cold. The captain's budget is 2 seconds, asserted as he set it."""
    demo.generate(tmp_path / "demo")
    tapes = {f"1DemoTape{n:02d}SyntheticVideoId{n:04d}": f"Tape {n:02d}.mp4" for n in range(1, TAPES + 1)}
    lb = _tape_record(tmp_path / "demo", monkeypatch, tapes)
    started = time.perf_counter()
    r = serve.Site(lb).respond(PAGE, "")
    took = time.perf_counter() - started
    held = json.loads(html.unescape(re.search(r'data-scenes="([^"]*)"', r.body.decode("utf-8"))[1]))  # type: ignore[index]
    print(f"label, first page: {took:.3f} s cold, {len(r.body):,} B, {len(held)} scenes")
    assert r.status == 200 and len(held) >= TAPES * 10
    assert took < FIRST_PAGE_S, f"{took:.2f} s"
