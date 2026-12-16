"""Issue #501: about 3 in 10 of a home video's frames came back "not described", and the reason was not
kept. A frame's answer is read whatever its shape: a complete object; an object the token limit cut
short, whose complete fields are kept; prose with no object; an object without a description. The
video's frames get a token limit of their own, a frame whose first answer gives nothing is asked once
more with a shorter prompt, every case is counted apart, and the shape of an answer that failed is kept
in the bookkeeping with none of its words.

Synthetic only: the frames are the invented family's of `test_videos_infer`, and the vision model is a
fake that cuts its answer at four characters a token, as a model stops at its limit."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_videos_infer import (
    HOME_01,
    TAPE,
    VOLLEN,
    FakeMedia,
    FakeSpeech,
    _cache,
    _new,
    _run,
    _video,
)

from logbook.core.store import Logbook
from logbook.labs import describe
from logbook.labs import scenes as infer

FULL = {
    "description": "A wooden pier in a small harbour with sailing boats.",
    "setting": "outdoors, a harbour",
    "season": "summer",
    "signs": [
        "VOLLEN BRYGGE", "KIOSK", "IS", "PARKERING FORBUDT", "BÅTPLASSER 1-40", "GJESTEHAVN", "TOALETT",
        "VELKOMMEN TIL HAVNA", "DIESEL OG BENSIN", "FISKEKROKER OG AGN", "ÅPENT 10-22 HVER DAG",
        "MAKS 3 KNOP I HAVNA", "HUSK REDNINGSVEST", "SØPPEL HER", "PRIVAT BRYGGE INGEN ADGANG",
        "VASK AV BÅT FORBUDT", "BÅTFORENING STYRET", "SOMMERFEST LØRDAG", "LOPPEMARKED PÅ KAIA",
        "BÅTUTLEIE PER TIME", "FERSK REKER I DAG", "KAFÉ OG VAFLER", "STRØM TIL GJESTEBÅTER",
        "VANNPOST", "HAVNEFOGD TELEFON PÅ TAVLA", "BADING FRA BRYGGA FORBUDT", "KAJAKKUTLEIE",
    ],
    "stamp": None,
    "things": [
        "a long wooden pier", "white sailing boats", "a red kiosk", "a flag on a pole", "a green bench",
        "coiled ropes", "a steel ladder", "grey gulls", "a fuel pump", "a life ring", "a rubbish bin",
        "a notice board",
    ],
}  # fmt: skip
ANSWER = "```json\n" + json.dumps(FULL, ensure_ascii=False) + "\n```"
WORDS = ("pier", "harbour", "VOLLEN", "KIOSK", "boats", "summer")


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """A record with one place of the owner's, as the infer tests have it."""
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    (lb.root / "places.json").write_text(json.dumps({"Vollen Brygge": VOLLEN}), encoding="utf-8")
    return lb


# -- reading one answer -------------------------------------------------------------------------------


def test_a_whole_answer_is_described() -> None:
    frame, read = infer.read_frame(ANSWER, 5.0)
    assert frame is not None and frame.description.startswith("A wooden pier")
    assert read.why == "described" and read.shape["closed"] is True


@pytest.mark.parametrize(
    "cut_at", [len(ANSWER) - 30, ANSWER.index('"things"') + 20, ANSWER.index('"signs"') + 30]
)
def test_an_answer_cut_short_keeps_its_complete_fields(cut_at: int) -> None:
    frame, read = infer.read_frame(ANSWER[:cut_at], 5.0)
    assert frame is not None, "the description was complete before the cut"
    assert frame.description == FULL["description"]
    assert read.why == "cut_short" and read.shape["closed"] is False and read.shape["brace"] is True


def test_an_answer_cut_inside_its_description_has_nothing_to_keep() -> None:
    frame, read = infer.read_frame(ANSWER[: ANSWER.index("small harbour")], 5.0)
    assert frame is None and read.why == "no_json", "no field before the cut is whole"
    assert read.shape["brace"] is True and read.shape["closed"] is False


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        ("I see a wooden pier and some boats.", "no_json"),
        ("", "no_json"),
        ('{"setting": "outdoors", "things": ["a pier"]}', "no_description"),
        ('{"description": 42}', "no_description"),
        ('{"description": "   "}', "empty_description"),
    ],
)
def test_each_way_an_answer_gives_nothing_is_told_apart(answer: str, why: str) -> None:
    frame, read = infer.read_frame(answer, 5.0)
    assert frame is None and read.why == why


def test_the_shape_of_an_answer_holds_none_of_its_words() -> None:
    _frame, read = infer.read_frame(ANSWER[: len(ANSWER) - 30] + ' "VOLLEN": 1', 5.0)
    shape = json.dumps(read.shape)
    assert not any(w.casefold() in shape.casefold() for w in WORDS), shape
    assert read.shape["chars"] == len(ANSWER) - 30 + len(' "VOLLEN": 1')
    assert set(read.shape["keys"]) <= set(infer.FRAME_KEYS)
    assert isinstance(read.shape["other_keys"], int)


def test_salvage_closes_a_cut_object_at_its_last_complete_field() -> None:
    assert describe.salvage('{"a": "x", "b": ["y", "z') == {"a": "x"}
    assert describe.salvage('{"a": "x", "b": ["y", "z"], "c": "w') == {"a": "x", "b": ["y", "z"]}
    assert describe.salvage("no object here") is None
    assert describe.salvage('{"a": "unterminated') is None


# -- the run ------------------------------------------------------------------------------------------------


class CuttingVision:
    """The describe extra's engine shape, as a model that stops at its token limit: four characters a
    token. The frames' answer is `ANSWER`'s length; the shorter prompt's answer is short."""

    name = "fake-vision"
    model = "synthetic-vision-2b"

    def __init__(self, first: str = ANSWER) -> None:
        self.first = first
        self.asked: list[tuple[str, int | None]] = []
        self.last_tokens: int | None = None

    def ready(self) -> bool:
        return True

    def fetch(self) -> None:
        raise AssertionError("videos infer never fetches a model")

    def describe(self, image: Path, prompt: str, max_tokens: int | None = None) -> str:
        limit = max_tokens if max_tokens is not None else describe.MAX_TOKENS
        self.asked.append((prompt, max_tokens))
        answer = self.first if prompt == infer.PROMPT else json.dumps({"description": "A short answer."})
        self.last_tokens = min(limit, len(answer) // 4 + 1)
        return answer[: limit * 4]


@pytest.fixture
def run(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> Any:
    def go(vision: CuttingVision) -> tuple[infer.Report, list[dict[str, Any]]]:
        monkeypatch.setattr(infer, "detect", lambda *_a: (FakeMedia({HOME_01: TAPE}), FakeSpeech(), vision))
        _video(lb, HOME_01, "Home 01")
        _cache(lb, HOME_01)
        seq = int(lb.meta["seq"])
        reports: list[infer.Report] = []
        real = infer.run
        monkeypatch.setattr(infer, "run", lambda *a, **k: reports.append(real(*a, **k)) or reports[-1])
        assert _run() == 0
        return reports[0], [line for line in _new(lb, seq) if line["kind"] == "draft"]

    return go


def test_video_frames_get_a_limit_their_answer_fits(run: Any) -> None:
    assert len(ANSWER) // 4 > describe.MAX_TOKENS, "the answer is longer than a photo's limit"
    assert len(ANSWER) // 4 < infer.FRAME_TOKENS, "and fits the frames' own"
    vision = CuttingVision()
    report, drafts = run(vision)
    assert {tokens for prompt, tokens in vision.asked if prompt == infer.PROMPT} == {infer.FRAME_TOKENS}
    assert not {k: n for k, n in report.counts.items() if k.startswith("frames_") and n}
    assert all(len(d["payload"]["extra"]["frames"]) >= 1 for d in drafts)


def test_a_frame_whose_answer_gives_nothing_is_asked_once_more_shorter(run: Any, lb: Logbook) -> None:
    vision = CuttingVision(first="I see a pier.")
    report, drafts = run(vision)
    asked = [prompt for prompt, _tokens in vision.asked]
    assert asked.count(infer.PROMPT) == asked.count(infer.SHORT_PROMPT) > 0
    assert report.counts["frames_described_on_retry"] == asked.count(infer.SHORT_PROMPT)
    assert "frames_not_described" not in report.counts
    assert all(f["description"] == "A short answer." for d in drafts for f in d["payload"]["extra"]["frames"])


def test_every_case_is_counted_apart_and_its_shape_kept_without_its_words(
    run: Any, lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Silent(CuttingVision):
        def describe(self, image: Path, prompt: str, max_tokens: int | None = None) -> str:
            super().describe(image, prompt, max_tokens)
            return (
                "I see a wooden pier in a harbour." if prompt == infer.PROMPT else '{"setting": "a harbour"}'
            )

    report, _drafts = run(Silent())
    asked = report.counts["frames_no_description"]
    assert asked > 0 and report.counts.get("frames_no_json", 0) == 0, "the retry's reason is the one counted"
    log = lb.root / infer.FAILED_LOG
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2 * asked, "both answers of every frame that failed"
    assert {r["prompt"] for r in rows} == {infer.PROMPT_NAME, infer.SHORT_PROMPT_NAME}
    assert {r["why"] for r in rows} == {"no_json", "no_description"}
    text = log.read_text(encoding="utf-8")
    assert not any(w.casefold() in text.casefold() for w in WORDS)
    assert all(set(r) == {"at", "video", "offset_s", "prompt", "why", "chars", "tokens", "limit", "brace",
                          "closed", "keys", "other_keys"} for r in rows)  # fmt: skip
    assert infer.FAILED_LOG.parts[0] == "state", "bookkeeping, never the record"


def test_answers_that_reach_the_token_limit_are_counted(run: Any) -> None:
    long = "```json\n" + json.dumps({**FULL, "signs": [f"SIGN {n}" for n in range(200)]}) + "\n```"
    report, drafts = run(CuttingVision(first=long))
    assert report.counts["frames_at_token_limit"] > 0
    assert report.counts["frames_cut_short"] == report.counts["frames_at_token_limit"]
    assert all(
        f["description"] == FULL["description"] for d in drafts for f in d["payload"]["extra"]["frames"]
    )
    assert "cut short" in infer.summary(report)


def test_the_frames_limit_is_part_of_the_key() -> None:
    vision, speech = CuttingVision(), FakeSpeech()
    key = infer.key(speech, vision)  # type: ignore[arg-type]
    assert json.dumps(infer.FRAME_TOKENS) and isinstance(key, str)
    assert infer.key_parts(speech, vision)["frame_tokens"] == infer.FRAME_TOKENS  # type: ignore[arg-type]


# -- the engine ----------------------------------------------------------------------------------------------


def test_mlx_vlm_is_asked_for_the_limit_it_is_given_and_reports_its_tokens() -> None:
    seen: dict[str, Any] = {}

    class Out:
        text = '{"description": "x"}'
        generation_tokens = 7

    class Mlx:
        def load(self, _model: str) -> tuple[str, str]:
            return "model", "processor"

        def generate(self, *_a: Any, **kw: Any) -> Out:
            seen.update(kw)
            return Out()

    class Module:
        def load_config(self, _m: str) -> dict[str, Any]:
            return {}

        def apply_chat_template(self, *_a: Any, **_k: Any) -> str:
            return "chat"

        def register_heif_opener(self) -> None:
            return None

    engine = describe.MlxVlm("synthetic", Mlx(), lambda _name: Module())
    engine.describe(Path("x.jpg"), "prompt", max_tokens=512)
    assert seen["max_tokens"] == 512 and engine.last_tokens == 7
    engine.describe(Path("x.jpg"), "prompt")
    assert seen["max_tokens"] == describe.MAX_TOKENS, "a photo's limit is unchanged"
