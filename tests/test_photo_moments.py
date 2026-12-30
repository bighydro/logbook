"""`logbook derive descriptions moments`: every photo of every day is in one moment, a fake engine says what
is in it, and the dream reads it with who and where from the record. Nothing here opens a socket or runs a
model. Synthetic Oslo persona; the photos are a few bytes each and show nothing."""

from __future__ import annotations

import json
import socket
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from persona import KARI, KARI_ID, dwell, note, photo, resolution, utc

from logbook import cli
from logbook.contrib import door_ask, dream, journey_photos, photo_moments, promises
from logbook.core import attachments, drafts, policy, previews
from logbook.core.day_start import of as day_start_of
from logbook.core.store import Logbook
from logbook.labs import describe, describe_moments

DAY = "2026-06-10"
NEXT = "2026-06-11"
OLD = "2019-03-02"
CAFE = (59.9139, 10.7522)
QUAY = (59.9075, 10.7310)
FACE = str(KARI["face"])


class FakeVision:
    """Says what the file's bytes say: `<name>|<sentence>|<things>|<words>`, JSON when they are not that."""

    name = "fake-vision"

    def __init__(self, ready: bool = True) -> None:
        self.model = "fake-vlm-4bit"
        self.seen: list[str] = []
        self.prompts: set[str] = set()
        self._ready = ready
        self.during: list[Any] = []

    def ready(self) -> bool:
        return self._ready

    def fetch(self) -> None:
        self._ready = True

    def describe(self, image: Path, prompt: str, max_tokens: int | None = None) -> str:
        for act in self.during:
            act()
        self.prompts.add(prompt)
        _magic, name, sentence, things, words = image.read_bytes().decode("latin-1").split("|")
        self.seen.append(name)
        if not sentence:
            return "I see something, but I cannot answer in JSON."
        return json.dumps(
            {"description": sentence, "things": things.split(","), "words": words.split(";") if words else []}
        )


def _shot(
    lb: Logbook,
    at: str,
    name: str,
    sentence: str = "A view.",
    things: str = "view",
    words: str = "",
    pixels: bool = True,
    **more: Any,
) -> dict[str, Any]:
    made = photo(at, **{k: v for k, v in more.items() if k in ("where", "people", "favorite", "library")})
    made["payload"]["file_name"] = f"{name}.HEIC"
    made["payload"]["asset_id"] = made["payload"]["raw_id"] = f"p-{name}"
    made["payload"].update({k: v for k, v in more.items() if k in ("provenance", "media", "width", "height")})
    if pixels:
        blob = b"\xff\xd8\xff|" + f"{name}|{sentence}|{things}|{words}".encode("latin-1")
        lb.attach(blob)
        made["payload"]["file"] = attachments.reference(blob, "image/jpeg")
    return made


def _at(day: str, clock: str) -> str:
    return utc(day, clock)


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """Breakfast at the cafe (a plate, then Kari at the table seven seconds later), the quay a kilometre
    away, one photo of an old year, a screenshot, a video and a photo whose pixels are nowhere."""
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    plate = "Two cups of coffee and a cinnamon bun on a tray."
    lb.append_many(
        [
            resolution(("provider_id", f"immich:{FACE}"), KARI_ID, "Kari Nordmann"),
            *dwell(DAY, "08:00", "10:30", CAFE, every_min=10),
            *dwell(DAY, "11:00", "12:30", QUAY, every_min=10),
            _shot(
                lb, _at(DAY, "09:00:00"), "plate1", plate, "coffee,bun", "KAFFE;Kto 1234 56 78901", where=CAFE
            ),
            _shot(lb, _at(DAY, "09:00:02"), "plate2", plate, "coffee,bun", "KAFFE", where=CAFE),
            _shot(
                lb,
                _at(DAY, "09:00:07"),
                "table",
                "Two people at a table.",
                "table",
                where=CAFE,
                people=[FACE],
            ),
            _shot(lb, _at(DAY, "11:20:00"), "boat", "A wooden boat at a quay", "boat,quay", where=QUAY),
            _shot(lb, _at(DAY, "11:21:00"), "clip", media="video", where=QUAY),
            _shot(lb, _at(DAY, "11:22:00"), "screen", provenance="screenshot"),
            _shot(lb, _at(DAY, "20:00:00"), "dark", pixels=False),
            _shot(lb, _at(OLD, "12:00:00"), "snow", "Snow on a roof.", "snow,roof"),
        ]
    )
    return lb


def _notes(lb: Logbook) -> list[dict[str, Any]]:
    return [line for line in lb.lines() if line["source"] == photo_moments.SOURCE]


def _run(lb: Logbook, engine: FakeVision | None = None, **more: Any) -> describe_moments.Report:
    return describe_moments.run(lb, engine or FakeVision(), **more)


def _cut(lb: Logbook) -> list[list[str]]:
    lines = [line for line in lb.lines() if line["kind"] == "photo"]
    found = photo_moments.cut(journey_photos.shots(lines, day_start_of(lb.meta)))
    return [[str(s.first("file_name")).removesuffix(".HEIC") for s in m] for m in found]


# -- the cut -------------------------------------------------------------------------------------------------


def test_every_photo_of_every_day_is_in_one_moment(lb: Logbook) -> None:
    assert _cut(lb) == [["snow"], ["plate1", "plate2", "table"], ["boat"], ["dark"]]


def test_a_pause_or_a_step_cuts_and_a_flight_does_not(tmp_path: Path) -> None:
    lb = Logbook.init(tmp_path / "cut", "Europe/Oslo")
    lb.append_many(
        [
            _shot(lb, _at(DAY, "09:00:00"), "a", where=CAFE),
            _shot(lb, _at(DAY, "09:03:00"), "b", where=CAFE),  # three minutes: still there
            _shot(lb, _at(DAY, "09:07:00"), "c", where=CAFE),  # four: another
            _shot(lb, _at(DAY, "09:09:00"), "d", where=(CAFE[0] + 0.003, CAFE[1])),  # 330 m on foot
            _shot(lb, _at(DAY, "15:00:00"), "e", where=(60.0, 10.0)),
            _shot(lb, _at(DAY, "15:02:00"), "f", where=(60.25, 10.0)),  # 28 km in two minutes: the wing
        ]
    )
    assert _cut(lb) == [["a", "b"], ["c"], ["d"], ["e", "f"]]


def test_a_photo_two_libraries_hold_is_one_photo(lb: Logbook) -> None:
    twin = _shot(
        lb, _at(DAY, "11:20:00"), "boat", "A wooden boat at a quay", "boat,quay", library="apple-photos"
    )
    lb.append_many([twin])
    _run(lb, since=DAY)
    boat = next(x for x in _notes(lb) if "boat" in x["payload"]["text"])
    assert photo_moments.count_of(boat) == 1 and len(photo_moments.photos_of(boat)) == 2
    assert boat["payload"]["text"].startswith("1 photo, as a machine saw it: ")


# -- the looks -----------------------------------------------------------------------------------------------


def test_the_plate_and_the_table_seconds_apart_are_both_looked_at(lb: Logbook) -> None:
    engine = FakeVision()
    _run(lb, engine, since=DAY)
    assert engine.seen == ["boat", "plate2", "table"]  # newest moment first, each moment in time order


def test_at_most_three_looks_a_favourite_always_among_them(tmp_path: Path) -> None:
    lb = Logbook.init(tmp_path / "looks", "Europe/Oslo")
    lb.append_many(
        [_shot(lb, _at(DAY, f"09:0{n // 3}:{n % 3 * 20:02d}"), f"n{n}", favorite=n == 3) for n in range(8)]
    )
    engine = FakeVision()
    _run(lb, engine)
    assert len(engine.seen) == photo_moments.LOOKS and "n3" in engine.seen
    assert engine.seen[0] == "n0" and engine.seen[-1] == "n7"


# -- the line -----------------------------------------------------------------------------------------------


def test_one_note_a_moment_over_the_whole_record_newest_first(lb: Logbook) -> None:
    report = _run(lb)
    assert (report.photos, report.moments, report.found, report.written) == (6, 4, 3, 3)
    assert report.counts == {describe_moments.NO_PIXELS: 1}
    notes = _notes(lb)
    assert [n["at"] for n in notes] == [_at(DAY, "11:20:00"), _at(DAY, "09:00:00"), _at(OLD, "12:00:00")]
    line = notes[1]
    assert (line["kind"], line["tier"], line["end"]) == ("note", 2, None)
    assert line["payload"]["text"] == (
        "3 photos, as a machine saw them: Two cups of coffee and a cinnamon bun on a tray. Two people at a"
        " table.\nVisible: coffee, bun, table\nWords: KAFFE"
    )
    extra = line["payload"]["extra"]
    assert extra["derived"] is True and extra["prompt"] == describe_moments.PROMPT_NAME
    assert extra["moment"]["count"] == 3 and len(extra["moment"]["looked"]) == 2
    assert extra["moment"]["until"] == _at(DAY, "09:00:07")
    assert drafts.is_pencil(line)


def test_nothing_of_who_or_where_is_told_to_the_model_or_kept(lb: Logbook) -> None:
    engine = FakeVision()
    _run(lb, engine)
    assert engine.prompts == {describe_moments.PROMPT}
    kept = json.dumps([n["payload"] for n in _notes(lb)])
    assert "Kari" not in kept and FACE not in kept and "59.9" not in kept


@pytest.mark.parametrize(
    "words",
    [
        "1234 56 78901",
        "4111 1111 1111 1111",
        "07700 900123",
        "ola@example.org",
        "www.example.org",
        "NO93 8601 1117",
    ],
)
def test_a_number_to_pay_or_to_call_is_never_kept(words: str) -> None:
    assert describe_moments.readable([words, "Grow it yourself", "15.-"], []) == ["Grow it yourself", "15.-"]


def test_words_with_a_face_s_name_are_dropped_and_a_sentence_with_one_is_refused() -> None:
    assert describe_moments.readable(["at KARI", "Bagels"], ["Kari Nordmann"]) == ["Bagels"]
    said = json.dumps({"description": "Kari smiles.", "things": []})
    assert describe_moments.seen_of([said], ["Kari Nordmann"]) is None
    other = json.dumps({"description": "A bagel.", "things": ["bagel"]})
    found = describe_moments.seen_of([said, other], ["Kari Nordmann"])
    assert found is not None and found.sentences == ["A bagel."]


# -- only what is new or changed ---------------------------------------------------------------------------


def test_a_second_run_looks_at_nothing(lb: Logbook) -> None:
    _run(lb)
    seq = lb.meta["seq"]
    engine = FakeVision()
    report = _run(Logbook(lb.root), engine)
    assert engine.seen == [] and report.already == 3 and Logbook(lb.root).meta["seq"] == seq


def test_a_late_photo_makes_its_moment_again_and_only_that(lb: Logbook) -> None:
    _run(lb)
    before = next(n for n in _notes(lb) if "coffee" in n["payload"]["text"])
    lb.append_many([_shot(lb, _at(DAY, "09:00:40"), "jam", "A jar of jam.", "jam", where=CAFE)])
    engine = FakeVision()
    report = _run(lb, engine)
    assert report.written == 1 and report.again == 1 and engine.seen == ["plate2", "table", "jam"]
    after = _notes(lb)[-1]
    assert after["payload"]["supersedes"] == before["id"] and "4 photos" in after["payload"]["text"]
    standing = photo_moments.standing(_notes(lb))
    assert [n["id"] for n in standing if n["at"] == before["at"]] == [after["id"]]


def test_two_moments_a_late_photo_joins_stand_as_one(tmp_path: Path) -> None:
    lb = Logbook.init(tmp_path / "join", "Europe/Oslo")
    lb.append_many([_shot(lb, _at(DAY, "09:00:00"), "a"), _shot(lb, _at(DAY, "09:06:00"), "c")])
    assert _run(lb).written == 2
    lb.append_many([_shot(lb, _at(DAY, "09:03:00"), "b")])
    assert _run(lb).written == 1
    assert [photo_moments.count_of(n) for n in photo_moments.standing(_notes(lb))] == [3]
    assert _run(lb).written == 0


def test_a_note_the_owner_retracted_stays_away_also_when_its_moment_grows(lb: Logbook) -> None:
    _run(lb)
    gone = next(n for n in _notes(lb) if "coffee" in n["payload"]["text"])
    lb.retract(gone["seq"], "no")
    assert _run(lb).written == 0
    lb.append_many([_shot(lb, _at(DAY, "09:00:40"), "jam", "A jar of jam.", "jam", where=CAFE)])
    report = _run(lb)
    assert report.written == 0 and report.counts[describe_moments.REFUSED] == 1


def test_an_answer_that_cannot_be_read_is_counted_and_asked_again(tmp_path: Path) -> None:
    lb = Logbook.init(tmp_path / "prose", "Europe/Oslo")
    lb.append_many([_shot(lb, _at(DAY, "09:00:00"), "a", sentence="")])
    assert _run(lb).unparsed == 1 and _notes(lb) == []
    assert _run(lb).unparsed == 1


# -- the run -------------------------------------------------------------------------------------------------


def test_another_command_writes_while_the_model_looks(lb: Logbook) -> None:
    engine = FakeVision()
    other = Logbook(lb.root)
    engine.during = [
        lambda: other.append(
            _at(NEXT, "10:00"), "manual", "note", 2, note(_at(NEXT, "10:00"), "x")["payload"]
        )
    ]
    report = _run(lb, engine)
    others = [x for x in lb.lines() if x["kind"] == "note" and x["source"] == "manual"]
    assert report.written == 3 and len(others) == len(engine.seen)


def test_a_limit_stops_and_the_next_run_goes_on(lb: Logbook) -> None:
    assert _run(lb, limit=1).written == 1
    assert _run(lb, limit=1).written == 1
    assert _run(lb).written == 1


def test_since_and_until_bound_the_days(lb: Logbook) -> None:
    assert _run(lb, until="2019-12-31").written == 1
    assert _run(lb, since=NEXT).moments == 0
    assert _run(lb, since=DAY, until=DAY).written == 2


def test_the_pixels_may_be_a_preview_or_a_file_in_a_folder(lb: Logbook, tmp_path: Path) -> None:
    dark = next(x for x in lb.lines() if x["kind"] == "photo" and x["payload"]["file_name"] == "dark.HEIC")
    folder = tmp_path / "pictures"
    folder.mkdir()
    (folder / "dark.HEIC").write_bytes(b"x|dark|A street lamp.|lamp|")
    assert _run(lb, dry_run=True, roots=describe.Roots([folder])).counts == {}
    blob = b"\xff\xd8\xff|dark|A street lamp at night.|lamp|"
    lb.attach(blob)
    lb.append(
        at=dark["at"],
        source=dark["source"],
        kind=previews.KIND,
        tier=dark["tier"],
        payload={
            "schema": previews.SCHEMA,
            "raw_id": previews.raw_id_of(dark["id"]),
            "photo": {"line": dark["id"], "asset_id": "p-dark", "library": "immich"},
            "size": previews.SIZE,
            "media": attachments.reference(blob, "image/jpeg"),
        },
    )
    assert _run(lb).written == 4
    assert any("street lamp at night" in n["payload"]["text"] for n in _notes(lb))


def test_a_dry_run_counts_needs_no_engine_and_writes_nothing(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(describe, "detect", lambda *_a: pytest.fail("a dry run asks for no engine"))
    seq = lb.meta["seq"]
    cli.main(["derive", "descriptions", "moments", "--dry-run"])
    out = capsys.readouterr().out
    assert "6 photos in 4 moments; 3 moments would be described from 4 photos; nothing written" in out
    assert "1 without a photo on this machine" in out
    cli.main(["derive", "descriptions", "moments", "--dry-run", "--json"])
    said = json.loads(capsys.readouterr().out)
    assert (said["moments"], said["found"], said["looks"], said["written"]) == (4, 3, 4, 0)
    assert Logbook(lb.root).meta["seq"] == seq


def test_the_command_writes_offline(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(describe, "detect", lambda *_a: FakeVision())
    monkeypatch.setattr(socket.socket, "connect", lambda *_a: pytest.fail("a socket was opened"))
    cli.main(["derive", "descriptions", "moments", "--since", DAY])
    assert "described 2 moments with fake-vision (fake-vlm-4bit)" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["derive", "descriptions", "everything"])


# -- who reads it --------------------------------------------------------------------------------------------


def _material(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, moments: bool | None = True, max_tier: int = 2
) -> dream.Material:
    monkeypatch.setattr(policy, "today", lambda: date(2026, 6, 20))
    entry: dict[str, Any] = {"dream": {"max_tier": max_tier, "until": "2026-12-31"}, "mcp": {"max_tier": 1}}
    if moments is not None:
        entry["dream"]["photo_moments"] = moments
    policy.policy_path(lb.root).write_text(json.dumps(entry), encoding="utf-8")
    return dream.material(lb, DAY, dream.ceiling(lb))


def test_the_dream_reads_what_was_seen_with_who_and_where_from_the_record(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    places = {"Kafe Fjord": {"lat": CAFE[0], "lon": CAFE[1], "radius_m": 120, "kind": "other"}}
    (lb.root / "places.json").write_text(json.dumps(places), encoding="utf-8")
    assert "moments" not in _material(lb, monkeypatch).data
    _run(lb)
    made = _material(lb, monkeypatch)
    cafe, quay = made.data["moments"]
    assert cafe["at"] == "09:00" and cafe["photos"] == 3 and "cinnamon bun" in cafe["seen"]
    assert cafe["people"] == ["Kari Nordmann"] and cafe["where"] == "Kafe Fjord"
    assert cafe["words"] == ["KAFFE"] and "people" not in quay
    assert made.refs[cafe["ref"][0]] in {n["id"] for n in _notes(lb)}
    assert made.data["notes"] == []  # a machine's words are not the owner's
    seen = [p.get("seen") for p in made.data["photos"]]
    assert seen[0] and seen[1] and not any(seen[2:])  # one photo of each moment first, with what it shows


def test_the_moments_never_make_a_day_be_dreamed_again_nor_choose_its_language(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb.append(
        _at(DAY, "21:00"), "manual", "note", 2, {"schema": "note/v1", "text": "Det var en rolig kveld."}
    )
    before = _material(lb, monkeypatch)
    _run(lb)
    after = _material(lb, monkeypatch)
    assert after.compared == before.compared and after.read_count > before.read_count
    assert after.language == before.language != "en"


def test_a_ceiling_below_the_notes_gives_no_moment(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    _run(lb)
    made = _material(lb, monkeypatch, max_tier=1)
    assert "moments" not in made.data and not any("seen" in p for p in made.data["photos"])


@pytest.mark.parametrize("moments", [None, False])
def test_no_word_of_the_photos_goes_to_the_model_until_the_entry_says_so(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, moments: bool | None
) -> None:
    before = _material(lb, monkeypatch, moments)
    lb.append_many([_shot(lb, _at(DAY, "20:30:00"), "lamp", "A street lamp.", "lamp")])  # where no stay is
    _run(lb)
    made = _material(lb, monkeypatch, moments)
    told = json.dumps(made.data)
    assert "moments" not in made.data and "machine" not in told and "lamp" not in told and "bun" not in told
    assert made.read_count == before.read_count + 1  # the photo, and none of the notes
    given = _material(lb, monkeypatch, True)
    assert [m["seen"] for m in given.data["moments"]][-1] == "A street lamp."
    assert "as a machine saw" not in json.dumps(given.data["unplaced"])


def test_the_entry_s_switch_is_true_or_false_and_no_reason_to_dream_again(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(lb)
    _material(lb, monkeypatch, False)
    off = policy.version(dream.ceiling(lb))
    _material(lb, monkeypatch, True)
    assert policy.version(dream.ceiling(lb)) == off
    entry = {"dream": {"max_tier": 2, "photo_moments": "yes"}}
    policy.policy_path(lb.root).write_text(json.dumps(entry), encoding="utf-8")
    with pytest.raises(dream.DreamError, match="photo_moments that is not true or false"):
        dream.ceiling(lb)


def test_search_finds_a_moment_and_ask_puts_the_owner_s_words_first(
    lb: Logbook, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(lb)
    lb.append(_at(DAY, "22:00"), "manual", "note", 2, {"schema": "note/v1", "text": "The bun was good."})
    cli.main(["search", "bun"])
    assert "as a machine saw them" in capsys.readouterr().out

    class Hit:
        def __init__(self, line: dict[str, Any]) -> None:
            self.line = line

    hits = [Hit(n) for n in lb.lines() if n["kind"] == "note" and "bun" in n["payload"]["text"]]
    assert [h.line["source"] for h in hits] == [photo_moments.SOURCE, "manual"]
    assert [h.line["source"] for h in door_ask._owner_first(hits)] == ["manual", photo_moments.SOURCE]  # type: ignore[arg-type]


def test_months_are_read_one_at_a_time_newest_first(lb: Logbook) -> None:
    found = describe_moments.months(lb, None, None)
    assert found[0] == ("2026-06-01", DAY) and found[-1] == (OLD, "2019-03-31")
    days = [date.fromisoformat(a) for a, _z in found]
    assert days == sorted(days, reverse=True) and len(found) == 88
    assert all(date.fromisoformat(z) - date.fromisoformat(a) < timedelta(days=31) for a, z in found)


def _dreamed(lb: Logbook, monkeypatch: pytest.MonkeyPatch, prompt: str, **left_out: Any) -> dict[str, Any]:
    """A draft of `DAY` standing in the record as an earlier version wrote it: under `prompt`, without the
    fields of `left_out`."""
    made = _material(lb, monkeypatch)
    extra: dict[str, Any] = {
        "prompt": prompt,
        "parts": ["story"],
        "read_ids_sha256": made.read_ids_sha256,
        "compared_count": len(made.compared),
        "compared_ids_sha256": made.compared_sha256,
    }
    return {
        "id": "01a0f6a2-068b-7572-94ea-f492e749c3d6",
        "seq": lb.meta["seq"],
        "tier": 2,
        "payload": {
            "schema": drafts.SCHEMA,
            "unit": drafts.UNIT_DAY,
            "subject": DAY,
            "read_count": made.read_count,
            "extra": {k: v for k, v in extra.items() if k not in left_out},
        },
    }


@pytest.mark.parametrize("old", [{}, {"compared_count": 1, "compared_ids_sha256": 1}])
def test_a_new_prompt_and_described_photos_leave_an_old_day_as_it_is(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, old: dict[str, Any]
) -> None:
    """The 06:00 close dreams a day again for its lines or its entry, never for a newer prompt, nor for
    what a machine saw in its photos, whichever version wrote the draft."""
    draft = _dreamed(lb, monkeypatch, "dream-day/4", **old)
    again = dream.why_again_day
    assert again(draft, dream.ceiling(lb), _material(lb, monkeypatch), None) is None
    _run(lb)
    made = _material(lb, monkeypatch)
    assert made.data["moments"] and again(draft, dream.ceiling(lb), made, None) is None
    signed = {"seq": lb.meta["seq"] - 3}
    assert again(draft, dream.ceiling(lb), made, signed) is None
    lb.append(_at(DAY, "21:00"), "manual", "note", 2, {"schema": "note/v1", "text": "One more thing."})
    assert again(draft, dream.ceiling(lb), _material(lb, monkeypatch), None) is not None


def test_a_week_a_journey_and_a_month_read_the_same_lines_as_before(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    from logbook.core import reading

    def lines() -> list[str]:
        rd = reading.read(lb, DAY, NEXT, None, (1, 2))
        return [str(line["id"]) for line in dream.lines_of_days(rd, DAY, NEXT)]

    before = lines()
    _run(lb)
    assert lines() == before


def test_a_poster_s_words_are_nobody_s_promise(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said = "I will send you the boat plans tomorrow."

    def found(source: str) -> int:
        lb = Logbook.init(tmp_path / source, "Europe/Oslo")
        lb.append(_at(DAY, "12:00"), source, "note", 2, {"schema": "note/v1", "text": said})
        return len(promises.extract(lb).proposals)

    assert promises.PHOTO_WORDS == photo_moments.SOURCE
    assert found("manual") == 1 and found(photo_moments.SOURCE) == 0
