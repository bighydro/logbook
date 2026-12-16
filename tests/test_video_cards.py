"""A tape's intro cards (RFC 0040, amendment of 2026-12-16): each card found on the picture alone,
read for its year and its place as written, opening a recording that runs to the next card; a year said
in the recording's first 30 seconds as a second piece of evidence, the card proposed when the two
disagree; the card's one still kept; one answer in `review video` confirming the card's year and place
together; and `videos index`, every recording of every tape in the order of time.

Everything is synthetic. The family is the invented one of `test_videos_infer` (Ines and Ola Nordmann
of Oslo, who do not exist); the places written on the cards, "Sample Cove", "Testholm" and "Hjemme",
are invented. `FakeMedia` stands in for ffmpeg, a card being a recording whose picture has little
detail; the last tests draw real cards with ffmpeg, where it is installed and can draw text."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from test_videos_infer import (
    HOME_01,
    TAPE,
    VOLLEN,
    FakeMedia,
    FakeSpeech,
    FakeVision,
    Recording,
    _cache,
    _new,
    _run,
    _video,
    look,
)

from logbook import cli
from logbook.contrib import media, video_index
from logbook.core.store import Logbook
from logbook.labs import scenes as infer

TODAY = date(2026, 12, 16)
TAPE_07 = "1Tape07SyntheticVideoId000007"


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """A record with one place of the owner's, Vollen Brygge, as the infer tests have it."""
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    (lb.root / "places.json").write_text(json.dumps({"Vollen Brygge": VOLLEN}), encoding="utf-8")
    return lb


def card(lines: list[str], cut_in: float, detail: float = 0.1) -> Recording:
    """A card: three seconds of one colour with text, silent."""
    found = look("A card of one colour with large white text.", "a title card", "unknown")
    return Recording(3, -60, cut_in, {**found, "detail": detail, "lines": lines})


CARDS = (
    card(["1987", "Sample Cove"], 0.0),
    Recording(
        37,
        -25,
        0.6,
        look("Children on a sandy beach.", "outdoors, a beach", "summer"),
        ((4, 6, "Das war neunzehnhundertsiebenundachtzig"),),
        ((15, 0.5),),  # the camera stopped and started again: one recording all the same
    ),
    card(["Sommer 1994", "Testholm"], 0.9, detail=0.12),
    Recording(
        40,
        -22,
        0.7,
        look("A red cabin by a lake.", "outdoors, a lake shore", "summer"),
        ((2, 4, "nineteen ninety-five, look at that"),),
    ),
    Recording(2, -60, 0.9, {**look("A blue screen.", "a screen", "unknown"), "detail": 0.0}),  # no card
    card(["Vollen Brygge 1991"], 0.9),
    Recording(30, -20, 0.8, look("Boats at a pier.", "outdoors, a harbour", "summer")),
    card(["Hjemme"], 0.9),
    Recording(20, -30, 0.8, look("A snowy road.", "outdoors, a road", "winter")),
)


@pytest.fixture
def engines(monkeypatch: pytest.MonkeyPatch) -> Any:
    found = (FakeMedia({HOME_01: TAPE, TAPE_07: CARDS}), FakeSpeech(), FakeVision())
    monkeypatch.setattr(infer, "detect", lambda _speech, _vision: found)
    return found


@pytest.fixture
def carded(lb: Logbook, engines: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    video = _video(lb, TAPE_07, "Tape 07")
    _cache(lb, TAPE_07)
    seq = int(lb.meta["seq"])
    assert _run() == 0
    return video, _new(lb, seq)


def _drafts(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [line for line in lines if line["kind"] == "draft"]


def _cli(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    capsys.readouterr()
    try:
        cli.main([*args])
    except SystemExit as e:
        found = capsys.readouterr()
        return (e.code if isinstance(e.code, int) else 1), found.out, found.err
    found = capsys.readouterr()
    return 0, found.out, found.err


# -- finding the cards ---------------------------------------------------------------------------------------


def _samples(*runs: tuple[float, float, float]) -> list[tuple[float, float]]:
    """Detail samples at two a second: (from, to, detail) per stretch."""
    found = []
    for start, end, value in runs:
        t = start
        while t < end - 1e-9:
            found.append((round(t, 2), value))
            t += 0.5
    return found


def test_a_flat_still_run_with_text_is_a_card_and_footage_blank_or_too_short_or_long_is_not() -> None:
    detail = _samples(
        (0, 3, 0.10),  # a card
        (3, 20, 0.7),  # footage
        (20, 22, 0.0),  # a blue screen: one colour, nothing on it
        (22, 30, 0.6),
        (30, 30.5, 0.10),  # half a second: a flash, no card
        (30.5, 40, 0.6),
        (40, 70, 0.12),  # thirty seconds of a still, dark shot: too long for a card
        (70, 80, 0.6),
        (80, 84, 0.08),  # a card
        (84, 90, 0.6),
    )
    found = infer.find_cards(detail)
    assert [(c.start, c.end) for c in found] == [(0.0, 3.0), (80.0, 84.0)]
    assert found[1].frame_s == 82.0


def test_a_run_whose_detail_jumps_is_no_still_card() -> None:
    detail = _samples((0, 1.5, 0.05), (1.5, 3, 0.25), (3, 10, 0.7))
    assert [(c.start, c.end) for c in infer.find_cards(detail)] == [(0.0, 1.5), (1.5, 3.0)]


# -- the cut points ------------------------------------------------------------------------------------------


def test_cards_cut_the_tape_and_nothing_cuts_inside_a_cards_recording() -> None:
    cards = [infer.Card(10.0, 13.0, ("1990",)), infer.Card(60.0, 63.0, ("1991",))]
    cuts = [(4.0, 0.9), (9.8, 0.95), (25.0, 0.8), (59.9, 0.9), (75.0, 0.9)]
    found = infer.cut(100.0, cuts, [], cards)
    assert [(s.start, s.end, s.opened_by) for s in found] == [
        (0.0, 4.0, "start"),  # before the first card: the scene finder, as before
        (4.0, 9.8, "cut"),
        (9.8, 59.9, "card"),  # the card's start is the picture's cut at it
        (59.9, 100.0, "card"),
    ]
    assert [s.n for s in found] == [1, 2, 3, 4]
    assert found[2].card is cards[0] and found[3].card is cards[1]


def test_a_card_near_the_start_opens_the_tape() -> None:
    found = infer.cut(50.0, [(20.0, 0.9)], [], [infer.Card(1.0, 4.0, ("1990",))])
    assert [(s.start, s.end, s.opened_by) for s in found] == [(0.0, 50.0, "card")]


def test_a_tape_with_no_cards_is_cut_exactly_as_before() -> None:
    cuts = [(10.0, 0.9), (30.0, 0.12), (55.0, 0.8)]
    levels = [(t / 4, -20.0 if t < 120 else -50.0) for t in range(0, 280)]
    assert infer.cut(70.0, cuts, levels, []) == infer.find_scenes(70.0, cuts, levels)


# -- reading the card ----------------------------------------------------------------------------------------


def test_the_cards_year_and_its_place_as_written() -> None:
    found = infer.read_card(["1987", "Sample Cove"], [], [], TODAY)
    assert found.year == 1987 and found.when is not None and found.when.precision == "year"
    assert found.where == infer.Where("written", "", "Sample Cove")
    assert found.where.to_json() == {"type": "written", "label": "Sample Cove", "source": "card"}


def test_a_month_and_a_season_word_are_the_date_not_the_place() -> None:
    found = infer.read_card(["Juli 1993", "Sample Cove"], [], [], TODAY)
    assert found.when is not None and found.when.text() == "July 1993"
    assert found.where is not None and found.where.label == "Sample Cove"
    found = infer.read_card(["Sommer 1994", "Testholm"], [], [], TODAY)
    assert found.year == 1994 and found.where is not None and found.where.label == "Testholm"


def test_a_card_naming_a_place_of_yours_proposes_that_place() -> None:
    from logbook.core import places

    home = places.Place("Vollen Brygge", 59.8, 10.46, 150, "other", ())  # type: ignore[call-arg]
    found = infer.read_card(["Vollen Brygge 1991"], [home], [], TODAY)
    assert found.where is not None and (found.where.type, found.where.id) == ("place", "Vollen Brygge")


def test_a_card_with_no_year_has_only_its_place_and_one_with_no_place_only_its_year() -> None:
    found = infer.read_card(["Hjemme"], [], [], TODAY)
    assert found.when is None and found.where is not None and found.where.label == "Hjemme"
    found = infer.read_card(["1979"], [], [], TODAY)
    assert found.year == 1979 and found.where is None


def test_the_card_prompt_asks_for_the_text_and_nothing_else() -> None:
    assert "copied exactly as written" in infer.CARD_PROMPT
    assert "never add a year, a name or a place that is not written" in infer.CARD_PROMPT
    assert infer.parse_card('```json\n{"lines": ["1987", " Sample  Cove "]}\n```') == ("1987", "Sample Cove")
    assert infer.parse_card('{"lines": []}') == () and infer.parse_card("no JSON here") == ()


# -- a year said aloud ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "century", "years"),
    [
        ("das war neunzehnhundertvierundneunzig", None, [1994]),
        ("Neunzehnhundert vierundachtzig, im Sommer", None, [1984]),
        ("zweitausenddrei", None, [2003]),
        ("Zweitausendundzehn war schön", None, [2010]),
        ("zweitausend Leute", None, []),
        ("nineteen ninety-four, summer", None, [1994]),
        ("two thousand and three", None, [2003]),
        ("twenty ten", None, [2010]),
        ("twenty five people came", None, []),
        ("this is 1994", None, [1994]),
        ("ninety-four", None, []),  # two digits said alone: only beside a card
        ("ninety-four", 19, [1994]),
        ("back in '94", 19, [1994]),
        ("vierundneunzig", 19, [1994]),
        ("nineteen forty-five", None, []),  # before 1950
        ("twenty thirty", None, []),  # after today
    ],
)
def test_a_year_said_in_digits_or_words_in_english_or_german(
    said: str, century: int | None, years: list[int]
) -> None:
    assert infer.spoken_years(said, TODAY, century) == years


# -- the whole tape ------------------------------------------------------------------------------------------


def test_the_cards_cut_the_tape_into_recordings(carded: Any) -> None:
    _video_line, lines = carded
    found = _drafts(lines)
    assert [d["payload"]["subject"][0].split("#t=")[1] for d in found] == [
        "0.00,40.00",
        "40.00,85.00",
        "85.00,118.00",
        "118.00,141.00",
    ]
    assert {d["payload"]["extra"]["scene"]["opened_by"] for d in found} == {"card"}
    assert [d["payload"]["extra"]["card"]["lines"] for d in found] == [
        ["1987", "Sample Cove"],
        ["Sommer 1994", "Testholm"],
        ["Vollen Brygge 1991"],
        ["Hjemme"],
    ]
    for d in found:
        assert d["source"] == "model:video-rules/2" and d["tier"] == 2


def test_the_cards_year_and_place_are_the_proposal_and_a_spoken_year_agrees(carded: Any) -> None:
    _video_line, lines = carded
    first = _drafts(lines)[0]["payload"]
    assert first["extra"]["proposal"] == {
        "place": {"type": "written", "label": "Sample Cove", "source": "card"},
        "when": {"from": "1987-01-01", "to": "1987-12-31", "precision": "year"},
        "confidence": "high",
        "when_confidence": "high",
    }
    assert first["extra"]["spoken_year"] == {"year": 1987, "said": [[7.0, 9.0]], "agrees": True}
    texts = [s["text"] for s in first["segments"]]
    assert texts[0] == 'The intro card at 0:01 reads "1987 / Sample Cove".'
    assert any("as the card says" in t for t in texts)
    assert "lat" not in json.dumps(first["extra"]["proposal"])


def test_when_card_and_speech_disagree_the_card_is_proposed_and_both_are_said(carded: Any) -> None:
    _video_line, lines = carded
    second = _drafts(lines)[1]["payload"]
    proposal = second["extra"]["proposal"]
    assert proposal["when"] == {"from": "1994-01-01", "to": "1994-12-31", "precision": "year"}
    assert proposal["place"]["label"] == "Testholm"
    assert proposal["when_confidence"] == "medium" and proposal["confidence"] == "medium"
    assert second["extra"]["spoken_year"] == {"year": 1995, "said": [[45.0, 47.0]], "agrees": False}
    texts = [s["text"] for s in second["segments"]]
    card_said = next(i for i, t in enumerate(texts) if t.startswith("The card's date: 1994"))
    speech_said = next(i for i, t in enumerate(texts) if "nineteen ninety-five" in t)
    assert card_said < speech_said, "the card's first"
    assert "The card and what was said disagree: the card's 1994 is proposed." in texts


def test_a_card_naming_a_place_of_yours_and_a_card_with_no_year(carded: Any) -> None:
    _video_line, lines = carded
    third, fourth = (d["payload"]["extra"]["proposal"] for d in _drafts(lines)[2:])
    assert third["place"] == {
        "type": "place",
        "id": "Vollen Brygge",
        "registry": "logbook",
        "label": "Vollen Brygge",
    }
    assert third["when"]["from"] == "1991-01-01"
    assert fourth["place"]["label"] == "Hjemme" and fourth["when"] is None


def test_each_card_leaves_one_small_still_and_no_other_picture(carded: Any, lb: Logbook) -> None:
    _video_line, lines = carded
    images = [d["payload"]["extra"]["card"]["image"] for d in _drafts(lines)]
    assert all(i["media_type"] == "image/jpeg" for i in images)
    assert len({i["sha256"] for i in images}) == 4
    for image in images:
        assert lb.attachment_bytes(image["sha256"]).startswith(b"\xff\xd8")
    stored = {p.name for p in (lb.root / "attachments").rglob("*") if p.is_file()}
    assert {i["sha256"] for i in images} <= stored
    assert len(stored) == 5, "the four stills and the transcript's WebVTT; no frame of footage"


def test_a_flat_stretch_with_no_text_is_no_card(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    dark = Recording(4, -30, 0.9, {**look("A dark room.", "indoors", "unknown"), "detail": 0.2})
    garden = Recording(30, -20, 0.6, look("A garden.", "a garden", "summer"))
    tape = (card(["1990", "Sample Cove"], 0.0), garden, dark, garden)
    monkeypatch.setattr(infer, "detect", lambda *_a: (FakeMedia({TAPE_07: tape}), FakeSpeech(), FakeVision()))
    _video(lb, TAPE_07, "Tape 07")
    _cache(lb, TAPE_07)
    seq = int(lb.meta["seq"])
    assert _run() == 0
    found = _drafts(_new(lb, seq))
    assert [d["payload"]["subject"][0].split("#t=")[1] for d in found] == ["0.00,67.00"]


def test_a_tape_with_no_cards_is_inferred_as_before(lb: Logbook, engines: Any) -> None:
    _video(lb, HOME_01, "Home 01")
    _cache(lb, HOME_01)
    seq = int(lb.meta["seq"])
    assert _run() == 0
    found = _drafts(_new(lb, seq))
    assert len(found) == 4
    assert all("card" not in d["payload"]["extra"] for d in found)
    assert [d["payload"]["extra"]["scene"]["opened_by"] for d in found] == [
        "start",
        "cut",
        "cut and sound",
        "cut",
    ]


def test_the_key_carries_the_card_prompt(engines: Any) -> None:
    _media, speech, vision = engines
    before = infer.key(speech, vision)
    settings = infer.Settings(card_detail=0.25)
    assert infer.key(speech, vision, settings) != before


# -- one answer, and the index -------------------------------------------------------------------------------


def test_one_answer_confirms_the_cards_year_and_place_together(
    carded: Any, lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _err = _cli(capsys, "review", "video", "--json")
    assert code == 0
    rows = json.loads(out)["rows"]
    n = next(r["n"] for r in rows if (r["card"] or {}).get("lines") == ["1987", "Sample Cove"])
    assert rows[n - 1]["spoken_year"]["agrees"] is True
    seq = int(Logbook(lb.root).meta["seq"])
    code, _out, err = _cli(capsys, "review", "video", "--accept", str(n))
    assert code == 0, err
    (line,) = _new(lb, seq)
    assert line["kind"] == "attribution" and line["tier"] == 2 and line["source"] == "manual"
    assert line["payload"]["place"] == {"type": "written", "label": "Sample Cove", "source": "card"}
    assert line["payload"]["when"] == {"from": "1987-01-01", "to": "1987-12-31", "precision": "year"}
    assert line["payload"]["extra"]["changed"] is False


def test_the_owners_own_place_not_in_the_registries_is_written_as_said(
    carded: Any, lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _err = _cli(capsys, "review", "video", "--json")
    rows = json.loads(out)["rows"]
    n = next(r["n"] for r in rows if (r["card"] or {}).get("lines") == ["Hjemme"])
    seq = int(Logbook(lb.root).meta["seq"])
    code, _out, err = _cli(
        capsys, "review", "video", "--place", str(n), "Hytta på Banken", "--date", str(n), "1989"
    )
    assert code == 0, err
    (line,) = _new(lb, seq)
    assert line["payload"]["place"] == {"type": "written", "label": "Hytta på Banken", "source": "owner"}
    assert line["payload"]["when"]["from"] == "1989-01-01"


def test_the_index_is_every_recording_oldest_first_and_the_undated_last(
    lb: Logbook, engines: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    _video(lb, TAPE_07, "Tape 07")
    _cache(lb, TAPE_07)
    _video(lb, HOME_01, "Home 01")
    _cache(lb, HOME_01)
    assert _run() == 0
    code, out, _err = _cli(capsys, "videos", "index", "--json")
    assert code == 0
    data = json.loads(out)
    found = [
        (
            r["tape"].split(" / ")[-1],
            r["start_s"],
            (r["date"] or {}).get("from"),
            (r["date"] or {}).get("status"),
        )
        for r in data["recordings"]
    ]
    assert found == [
        ("Tape 07", 0.0, "1987-01-01", "proposed"),
        ("Tape 07", 85.0, "1991-01-01", "proposed"),
        ("Tape 07", 40.0, "1994-01-01", "proposed"),
        ("Home 01", 90.0, "1994-07-14", "proposed"),
        ("Home 01", 0.0, None, None),  # no date: by tape, then start
        ("Home 01", 40.0, None, None),
        ("Home 01", 130.0, None, None),
        ("Tape 07", 118.0, None, None),
    ]
    assert (data["dated"], data["undated"]) == (4, 4)
    assert data["recordings"][0]["card"]["lines"] == ["1987", "Sample Cove"]
    assert data["recordings"][0]["place"] == {
        "type": "written",
        "label": "Sample Cove",
        "source": "card",
        "status": "proposed",
    }
    code, text, _err = _cli(capsys, "videos", "index")
    assert code == 0 and text.splitlines()[-1] == "8 recordings, 4 with a date, 4 without"
    assert "1987 (proposed) · Sample Cove (proposed) · Familiens videoer / Tape 07" in text.splitlines()[0]


def test_a_confirmed_date_moves_a_recording_and_a_refused_proposal_leaves_it_undated(
    carded: Any, lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    _code, out, _err = _cli(capsys, "review", "video", "--json")
    rows = json.loads(out)["rows"]
    by_lines = {tuple(r["card"]["lines"]): r["n"] for r in rows}
    code, _out, err = _cli(
        capsys,
        "review",
        "video",
        "--date",
        str(by_lines[("Hjemme",)]),
        "1980",
        "--reject",
        str(by_lines[("1987", "Sample Cove")]),
    )
    assert code == 0, err
    entries = video_index.read(lb)
    assert [(e.start, e.when_status) for e in entries] == [
        (118.0, "confirmed"),  # 1980, the owner's
        (85.0, "proposed"),
        (40.0, "proposed"),
        (0.0, None),  # its proposal refused: no date
    ]
    assert entries[0].place_status == "confirmed", (
        "--date confirms the rest of the proposal with it, as before"
    )
    assert entries[0].place is not None and entries[0].place["label"] == "Hjemme"


def test_the_index_writes_nothing_and_says_so_when_empty(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    seq = int(lb.meta["seq"])
    code, out, _err = _cli(capsys, "videos", "index")
    assert code == 0 and out.strip() == "0 recordings, 0 with a date, 0 without"
    assert int(Logbook(lb.root).meta["seq"]) == seq


# -- real cards, drawn by ffmpeg -----------------------------------------------------------------------------


FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def _font() -> str | None:
    for found in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ):
        if Path(found).is_file():
            return found
    return None


def _draw(out: Path, source: str, filters: str, seconds: float, tone: str) -> None:
    done = subprocess.run(
        [
            "ffmpeg", *media.QUIET, "-y",
            "-f", "lavfi", "-i", f"{source}:duration={seconds}",
            "-f", "lavfi", "-i", f"{tone}:duration={seconds}",
            *(["-vf", filters] if filters else []),
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out),
        ],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )  # fmt: skip
    if done.returncode != 0:
        pytest.skip(f"this ffmpeg cannot draw the synthetic tape: {done.stderr.strip().splitlines()[-1:]}")


def _card_tape(tmp_path: Path) -> Path:
    """Two drawn cards, each before a stretch of moving footage, and a blue screen between."""
    font = _font()
    if font is None:
        pytest.skip("no font to draw a card's text with")
    font = font.replace(":", "\\:")

    def text(words: str, size: int, y: int) -> str:
        return f"drawtext=fontfile='{font}':text='{words}':fontsize={size}:fontcolor=white:x=(w-tw)/2:y={y}"

    quiet = "anullsrc=r=16000:cl=mono"
    first = f"{text('1987', 90, 180)},{text('Sample Cove', 60, 330)}"
    second = f"{text('1994', 90, 180)},{text('Testholm', 60, 330)}"
    parts = []
    for n, (source, filters, seconds, tone) in enumerate(
        [
            ("color=c=darkblue:s=720x576:r=25", first, 3, quiet),
            ("testsrc2=s=720x576:r=25", "noise=alls=20:allf=t", 12, "sine=f=300:r=16000"),
            ("color=c=blue:s=720x576:r=25", "", 2, quiet),
            ("color=c=darkred:s=720x576:r=25", second, 3, quiet),
            ("testsrc2=s=720x576:r=25", "hue=h=90,noise=alls=20:allf=t", 10, "sine=f=500:r=16000"),
        ]
    ):  # fmt: skip
        part = tmp_path / f"part-{n}.mp4"
        _draw(part, source, filters, seconds, tone)
        parts.append(part)
    listing = tmp_path / "parts.txt"
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    tape = tmp_path / "tape.mp4"
    done = subprocess.run(
        [
            "ffmpeg",
            *media.QUIET,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(listing),
            "-c",
            "copy",
            str(tape),
        ],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if done.returncode != 0:
        pytest.skip("this ffmpeg cannot stitch the synthetic tape")
    return tape


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg is not installed")
def test_drawn_cards_are_found_on_the_picture_and_cut_the_tape(tmp_path: Path) -> None:
    tape = _card_tape(tmp_path)
    tool = media.detect()
    probe = tool.probe(tape)
    candidates = infer.find_cards(tool.detail(tape, infer.SETTINGS.card_rate))
    assert [(round(c.start), round(c.end)) for c in candidates] == [(0, 3), (17, 20)], candidates
    cards = [infer.Card(c.start, c.end, ("drawn",)) for c in candidates]
    found = infer.cut(probe.duration_s, tool.cuts(tape, 0.1), tool.levels(tape, 0.25), cards)
    assert [(round(s.start), round(s.end), s.opened_by) for s in found] == [(0, 17, "card"), (17, 30, "card")]
    still = tmp_path / "still.jpg"
    tool.still(tape, candidates[0].frame_s, still, infer.STILL_WIDTH)
    assert still.read_bytes()[:2] == b"\xff\xd8" and still.stat().st_size < 60_000
