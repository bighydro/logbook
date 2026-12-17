"""The labelling game, scene mode (`logbook.contrib.label_game`, `/videos/label`): a page for a television.
One scene of the family's videos at a time, large, and three fields, where, when and who. The machine's
proposal for the scene stays hidden until an answer is entered, then shows beside it. An answer is
written through `review video`'s own writer (`video_review.write`), as the owner's answer, `who` as RFC
0040's amendment of 16 December 2026 has it: names from the owner, never from a face. Keys: next, back,
skip, play again. A scene whose video file is not on this machine says so in one sentence.
On the synthetic tape of `test_videos_infer.py`; nobody and nothing here exists."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import subprocess
import sys
from typing import Any

import pytest
from persona import resolution
from test_video_review import GARDEN, PIER, _ref, _seq
from test_video_review import lb as lb

from logbook.contrib import label_game, serve, video_review, videos
from logbook.core import store
from logbook.core.chain import canonical_json
from logbook.core.store import Logbook

ASTRID = "019cadd3-6bc0-7dcd-9133-000000000101"
BJORN = "019cadd3-6bc0-7dcd-9133-000000000102"
PAGE = "/videos/label"
ANSWER = "/videos/label/answer"  # the form posts here
HERE = "127.0.0.1"


@pytest.fixture
def named(lb: Logbook) -> Logbook:
    """The tape, and two people the owner has named (`resolution/v1`, method owner)."""
    lb.append_many(
        [
            resolution(("email", "astrid.bakke@example.org"), ASTRID, "Astrid Bakke"),
            resolution(("email", "bjorn.lie@example.org"), BJORN, "Bjørn Lie"),
        ]
    )
    return lb


def _new(lb: Logbook, after: int) -> list[dict[str, Any]]:
    return [line for line in Logbook(lb.root).lines() if int(line["seq"]) > after]


def _answer(lb: Logbook, at: int = 1, **fields: str) -> serve.Response:
    data = label_game.read(lb, at)
    form = {"scene": data["scene"]["ref"], "row": data["scene"]["id"], "at": str(at), **fields}
    return serve.Site(lb).write(ANSWER, form, HERE, None)


def _hash(script: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()


# -- the reader ------------------------------------------------------------------------------------------


def test_one_scene_at_a_time_from_review_video_s_own_queue(named: Logbook) -> None:
    queue = video_review.read(named)
    data = label_game.read(named, 1)
    assert data["reader"] == label_game.READER and data["mode"] == "scene"
    assert (data["at"], data["of"]) == (1, len(queue.rows))
    scene = data["scene"]
    assert scene["ref"] == queue.rows[0].ref and scene["id"] == queue.rows[0].id
    assert scene["video"] == named.video["id"]  # type: ignore[attr-defined]
    assert scene["name"] == "Familiens videoer / Home 01"
    assert "proposal" not in json.dumps(data), "hidden until an answer is entered"
    assert label_game.read(named, len(queue.rows) + 1)["scene"] is None, "past the last: the end"


def test_a_scene_whose_file_is_not_here_says_so_in_one_sentence(named: Logbook) -> None:
    """The record's computer serves no tape: a scene plays only from the folder chosen on the page
    (`test_label_tv.py`), and until then the sentence stands."""
    page = serve.Site(named).respond(PAGE, "at=1").body.decode("utf-8")
    assert html.escape(label_game.NOT_HERE) in page and 'id="not-here"' in page
    assert label_game.NOT_HERE.count(".") == 1, "one sentence"
    assert "<video" in page and " hidden " in page and "/videos/file/" not in page


# -- the answer ------------------------------------------------------------------------------------------


def test_an_answer_is_written_through_review_video_s_writer_as_the_owner_s(named: Logbook) -> None:
    seq = _seq(named)
    r = _answer(named, where="Vollen Brygge", when="summer 1994", who="Astrid Bakke, Bjørn")
    assert r.status == 303 and r.location is not None and r.location.startswith(f"{PAGE}?answered=")
    (line,) = _new(named, seq)
    assert (line["kind"], line["source"], line["tier"]) == ("attribution", "manual", 2)
    p = line["payload"]
    assert p["schema"] == "attribution/v1" and p["method"] == "owner"
    assert p["ref"] == {"kind": "scene", "value": _ref(named, *PIER)}
    assert p["place"]["id"] == "Vollen Brygge"
    assert (p["when"]["from"], p["when"]["to"], p["when"]["precision"]) == (
        "1994-06-01",
        "1994-08-31",
        "season",
    )
    assert p["who"] == [
        {"type": "person", "id": ASTRID, "registry": "logbook", "label": "Astrid Bakke"},
        {"type": "person", "id": BJORN, "registry": "logbook", "label": "Bjørn Lie"},
    ]
    assert p["extra"]["proposal"] is not None, "what the machine proposed, kept beside the answer"


def test_after_the_answer_the_proposal_shows_beside_it(named: Logbook) -> None:
    before = serve.Site(named).respond(PAGE, "at=1").body.decode("utf-8").split("<script>")[0]  # its words
    assert 'class="proposal"' not in before and "The machine proposed" not in before
    r = _answer(named, where="Hjem", who="Astrid")
    assert r.location is not None
    path, _, query = r.location.partition("?")
    after = serve.Site(Logbook(named.root)).respond(path, query).body.decode("utf-8")
    assert "You said" in after and "Hjem" in after and "Astrid Bakke" in after
    assert 'class="proposal"' in after and "The machine proposed" in after
    assert "Vollen Brygge" in after, "the proposal, now beside the answer"
    assert "The machine names nobody" in after, "names come only from the owner"
    twin = json.loads(serve.Site(Logbook(named.root)).respond(f"{path}.json", query).body)
    assert twin["answered"]["proposal"]["place"]["id"] == "Vollen Brygge"


def test_who_alone_is_an_answer_and_a_place_alone_is_review_video_s_line(named: Logbook) -> None:
    seq = _seq(named)
    assert _answer(named, who="Bjørn Lie").status == 303
    (line,) = _new(named, seq)
    assert "place" not in line["payload"] and "when" not in line["payload"]
    assert [w["id"] for w in line["payload"]["who"]] == [BJORN]
    seq = _seq(named)
    assert _answer(named, where="Vollen Brygge").status == 303
    (line,) = _new(named, seq)
    place = line["payload"]["place"]
    digest = hashlib.sha256(canonical_json({"place": place, "when": None}).encode("utf-8")).hexdigest()[:12]
    assert line["payload"]["raw_id"].endswith(f"@{digest}"), "no who: the raw id `review video` writes"
    assert "who" not in line["payload"]


def test_a_place_no_registry_names_is_written_as_the_owner_wrote_it(named: Logbook) -> None:
    """Since the intro cards (RFC 0040, amendment of 16 December 2026, part 4): a name that is neither a
    place of `places.json` nor an asset is a written place, with no coordinate, as `review video` takes it."""
    seq = _seq(named)
    assert _answer(named, where="Hytta  ved  Sjøen").status == 303
    (line,) = _new(named, seq)
    assert line["payload"]["place"] == {"type": "written", "label": "Hytta ved Sjøen", "source": "owner"}


@pytest.mark.parametrize(
    ("fields", "said"),
    [
        ({}, "nothing to write"),
        ({"who": "Sindre Holm"}, "nobody"),
        ({"when": "the day after tomorrow"}, "the day after tomorrow"),
    ],
)
def test_an_answer_that_cannot_be_written_writes_nothing(
    named: Logbook, fields: dict[str, str], said: str
) -> None:
    seq = _seq(named)
    r = _answer(named, **fields)
    assert r.status == 400 and said in r.body.decode("utf-8")
    assert _new(named, seq) == []


def test_only_this_machine_or_the_owner_s_phone_answers(named: Logbook) -> None:
    seq = _seq(named)
    data = label_game.read(named, 1)
    form = {"scene": data["scene"]["ref"], "row": data["scene"]["id"], "at": "1", "who": "Astrid"}
    assert serve.Site(named).write(ANSWER, form, "100.64.0.7", None).status == 403
    assert _new(named, seq) == []


def test_a_scene_answered_since_the_page_was_read_is_not_answered_twice(named: Logbook) -> None:
    data = label_game.read(named, 1)
    form = {"scene": data["scene"]["ref"], "row": "0" * 16, "at": "1", "who": "Astrid"}
    r = serve.Site(named).write(ANSWER, form, HERE, None)
    assert r.status == 409


def test_a_busy_record_is_the_library_s_one_answer_and_nothing_is_written(named: Logbook) -> None:
    """While another command holds the writer lock: a 409 that keeps the answer in a form that posts it
    again, as every act of the Library answers, and nothing written."""
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    lock = named.root.joinpath(*store.LOCK_FILE.parts)
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        holder = {"pid": other.pid, "command": "logbook sync", "since": "2025-10-01T06:00:00Z"}
        lock.write_text(json.dumps(holder), encoding="utf-8")
        seq = _seq(named)
        r = _answer(named, who="Astrid")
        page = r.body.decode("utf-8")
        assert r.status == 409 and "another logbook command is writing to this record" in page
        assert f'action="{ANSWER}"' in page and 'value="Astrid"' in page, "the answer kept, to send again"
        assert _new(named, seq) == []
    finally:
        lock.unlink(missing_ok=True)
        other.kill()
        other.wait()


# -- the page --------------------------------------------------------------------------------------------


def test_the_page_is_for_a_television_with_its_keys(named: Logbook) -> None:
    r = serve.Site(named).respond(PAGE, "at=2")
    assert r.status == 200
    assert f"script-src '{_hash(label_game.SCRIPT)}'" in r.csp and "media-src blob:" in r.csp
    page = r.body.decode("utf-8")
    for field in ('name="where"', 'name="when"', 'name="who"'):
        assert field in page, field
    assert 'rel="prev"' in page and 'rel="next"' in page and 'id="skip"' in page
    for key in ("ArrowRight", "ArrowLeft", '"s"', '"r"', "currentTime"):
        assert key in label_game.SCRIPT, key
    assert "Scene 2 of" in page


def test_the_twin_holds_no_proposal_before_an_answer(named: Logbook) -> None:
    r = serve.Site(named).respond(f"{PAGE}.json", "at=1")
    assert r.status == 200 and r.content_type.startswith("application/json")
    data = json.loads(r.body)
    assert data == label_game.read(named, 1) and "proposal" not in r.body.decode("utf-8")


def test_the_answered_scene_leaves_the_queue_and_next_is_the_one_after(named: Logbook) -> None:
    first = label_game.read(named, 1)["scene"]["ref"]
    second = label_game.read(named, 2)["scene"]["ref"]
    _answer(named, where="Hjem")
    assert label_game.read(Logbook(named.root), 1)["scene"]["ref"] == second != first
    assert _ref(named, *GARDEN) in {first, second}
    assert videos.ATTRIBUTION_KIND == "attribution"
