"""The ceiling on what a run that calls a model may spend (`logbook.contrib.spend`, docs/spend.md):
no ceiling, no run; a model with no price, no run; `--dry-run` sends nothing and says what the run
would cost; at the ceiling a run stops, keeps what it did and says how to go on; one count line per
run in `state/spend.jsonl`, never in the chain; `doctor` sums the last 7 and 30 days. The model is the
in-process fake of `tests/test_dream.py`; no test opens a connection. Synthetic Oslo persona."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from test_dream import DAY, MODEL, NEXT, _answer, _cli, _draft_lines, _fake
from test_dream import lb as _dream_record  # noqa: F401 (a fixture, requested by name below)

from logbook.contrib import doctor, dream, model_client, spend
from logbook.core.store import Logbook


@pytest.fixture
def lb(request: pytest.FixtureRequest) -> Logbook:
    """The two days at home of `tests/test_dream.py`, its fake endpoint's variables set."""
    found: Logbook = request.getfixturevalue("_dream_record")
    return found


def _spend(lb: Logbook, **settings: Any) -> None:
    """`policy/spend.json` as the owner writes it; any key left out is not in the file."""
    spend.path(lb.root).write_text(json.dumps(settings), encoding="utf-8")


def _priced(lb: Logbook, ceiling: float | None, reply: int = 1, out_price: float = 1000.0) -> None:
    """The fake model priced at nothing sent and `out_price` a million received."""
    _spend(
        lb,
        ceiling_usd=ceiling,
        reply_tokens=reply,
        prices={MODEL: {spend.INPUT: 0, spend.OUTPUT: out_price}},
    )


def _with_usage(monkeypatch: pytest.MonkeyPatch, sent: int = 1000, received: int = 1000) -> dict[str, Any]:
    """The fake endpoint, counting its own tokens as an OpenAI-compatible server does (`usage`)."""
    seen = _fake(monkeypatch)
    plain = model_client.send

    def send(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
        answer = plain(url, body, headers, timeout)
        return {**answer, "usage": {"prompt_tokens": sent, "completion_tokens": received}}

    monkeypatch.setattr(model_client, "send", send)
    return seen


def _counts(lb: Logbook) -> list[dict[str, Any]]:
    found = spend.log_path(lb.root)
    if not found.exists():
        return []
    return [json.loads(raw) for raw in found.read_text(encoding="utf-8").splitlines()]


def _catch_up_on(monkeypatch: pytest.MonkeyPatch, today: date) -> None:
    monkeypatch.setattr(dream, "date", type("D", (), {"today": staticmethod(lambda: today)}))


# -- no ceiling, no price: nothing is sent ---------------------------------------------------------------


@pytest.mark.spend_unset
@pytest.mark.parametrize(
    "args",
    [
        ("dream", "day", DAY),
        ("dream", "--catch-up", "--days", "3"),
        ("dream", "week", "2026-W24"),
        ("dream", "person", "Kari Nordmann"),
        ("transcript", "synthesize", "--day", DAY),
    ],
)
def test_a_run_with_no_ceiling_refuses_and_writes_the_setting_to_fill_in(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network, args: tuple[str, ...]
):
    seen = _fake(monkeypatch)
    seq = lb.meta["seq"]
    code, out, err = _cli(*args)
    assert code == 2 and "no ceiling" in err and "--ceiling USD" in err, out + err
    assert seen["calls"] == [] and lb.meta["seq"] == seq
    (count,) = _counts(lb)
    assert count["refused"] == spend.NO_CEILING and count["calls"] == 0 and count["cost_usd"] == 0
    assert str(lb.root) not in json.dumps(count), "the reason in plain words, never the record's path"
    written = json.loads(spend.path(lb.root).read_text(encoding="utf-8"))
    assert written == {
        "ceiling_usd": None,
        "ceiling_7_days_usd": None,
        "reply_tokens": spend.REPLY_TOKENS,
        "prices": {},
    }, "no amount of ours"


@pytest.mark.spend_unset
def test_an_edit_of_the_setting_is_never_overwritten(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _fake(monkeypatch)
    _spend(lb, ceiling_usd=None, prices={})
    before = spend.path(lb.root).read_bytes()
    assert _cli("dream", "day", DAY)[0] == 2
    assert spend.path(lb.root).read_bytes() == before


def test_the_command_s_ceiling_runs_where_the_setting_has_none(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _priced(lb, None)
    seen = _fake(monkeypatch)
    assert _cli("dream", "day", DAY)[0] == 2 and seen["calls"] == []
    code, _out, err = _cli("dream", "day", DAY, "--ceiling", "5")
    assert code == 0 and len(seen["calls"]) == 1 and "of a 5.00 USD ceiling" in err
    assert _counts(lb)[0]["refused"] == spend.NO_CEILING and _counts(lb)[1]["ceiling_usd"] == 5.0


def test_a_model_with_no_price_is_refused_before_anything_is_read(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _spend(lb, ceiling_usd=5, prices={"another-model": {spend.INPUT: 1, spend.OUTPUT: 1}})
    seen = _fake(monkeypatch)
    code, _out, err = _cli("dream", "day", DAY)
    assert code == 2 and f"{MODEL!r} has no price" in err and seen["calls"] == []
    code, _out, err = _cli("dream", "--catch-up", "--days", "3")
    assert code == 2 and "has no price" in err and seen["calls"] == []
    assert [c["refused"] for c in _counts(lb)] == [spend.no_price_words(MODEL)] * 2


@pytest.mark.parametrize(
    "settings, said",
    [
        ({"ceiling_usd": 0}, "a number above 0"),
        ({"ceiling_usd": "50"}, "a number above 0"),
        ({"ceiling_usd": 5, "prices": {MODEL: {spend.INPUT: 1}}}, "the price of"),
        ({"ceiling_usd": 5, "prices": {MODEL: {spend.INPUT: -1, spend.OUTPUT: 1}}}, "the price of"),
        ({"ceiling_usd": 5, "reply_tokens": 0}, "reply_tokens"),
        ({"ceiling_usd": 5, "budget": 9}, "'budget' is not a key"),
    ],
)
def test_a_setting_that_is_not_the_shape_refuses_and_names_the_key(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network, settings: dict[str, Any], said: str
):
    _spend(lb, **settings)
    seen = _fake(monkeypatch)
    code, _out, err = _cli("dream", "day", DAY)
    assert code == 2 and said in err and str(spend.path(lb.root)) in err and seen["calls"] == []


# -- the dry run ----------------------------------------------------------------------------------------


@pytest.mark.spend_unset
def test_a_dry_run_sends_nothing_and_says_the_calls_even_with_no_ceiling(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    seen = _fake(monkeypatch)
    _catch_up_on(monkeypatch, date(2026, 6, 12))
    code, out, err = _cli("dream", "--catch-up", "--days", "3", "--dry-run")
    assert code == 0, err
    rows = out.splitlines()
    assert rows[1].startswith(f"{DAY}  would-send") and rows[2].startswith(f"{NEXT}  would-send")
    assert "dry run: 2 calls would be made" in out and "cost unknown: no price for" in out
    assert "no ceiling set" in out and "nothing was sent" in out
    assert seen["calls"] == [] and no_network == [] and _draft_lines(lb) == [] and _counts(lb) == []


def test_a_dry_run_prices_the_calls_against_the_ceiling(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _priced(lb, 0.5, reply=1000)  # a reply of 1,000 tokens at 1,000 USD a million: 1 USD a call
    seen = _fake(monkeypatch)
    code, out, _err = _cli("dream", "day", DAY, "--dry-run")
    assert code == 0 and seen["calls"] == [] and _draft_lines(lb) == []
    assert out.splitlines()[-1].startswith("dry run: 1 call would be made")
    assert "about 1.00 USD; over the 0.50 USD ceiling; model qwen2.5-7b-instruct; nothing was sent" in out
    code, out, _err = _cli("dream", "day", DAY, "--dry-run", "--show-prompt")
    assert code == 0 and seen["calls"] == [] and "dry run: 1 call" in out
    assert out.index(DAY) < out.index("dry run: 1 call"), "the prompt and material are shown, nothing sent"


def test_a_dry_run_of_a_day_already_dreamed_counts_no_call(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    seen = _fake(monkeypatch)
    _catch_up_on(monkeypatch, date(2026, 6, 12))
    assert _cli("dream", "--catch-up", "--days", "3")[0] == 0 and len(seen["calls"]) == 2
    code, out, _err = _cli("dream", "--catch-up", "--days", "3", "--dry-run")
    assert code == 0 and "dry run: 0 calls would be made" in out and len(seen["calls"]) == 2


def test_dry_run_and_no_write_are_one_or_the_other(lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network):
    seen = _fake(monkeypatch)
    code, _out, err = _cli("dream", "day", DAY, "--dry-run", "--no-write")
    assert code == 2 and "say one" in err and seen["calls"] == []
    code, _out, err = _cli("dream", "--catch-up", "--no-write")
    assert code == 2 and "--no-write goes with one unit" in err


# -- the ceiling ------------------------------------------------------------------------------------------


def test_at_the_ceiling_the_catch_up_stops_keeps_what_it_did_and_says_how_to_go_on(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    # each reply is counted at 1,000 tokens (1 USD); before a call 1 token (0.001 USD) is assumed
    _priced(lb, 1.0005)
    seen = _with_usage(monkeypatch)
    _catch_up_on(monkeypatch, date(2026, 6, 12))
    code, out, _err = _cli("dream", "--catch-up", "--days", "3")
    assert code == 3, out
    rows = out.splitlines()
    assert rows[1].startswith(f"{DAY}  dreamed") and rows[2].startswith(f"{NEXT}  left")
    assert "held at the ceiling" in rows[2] and "nothing was sent" in rows[2]
    assert (
        "stopped at the ceiling of 1.0005 USD: this call is estimated at 0.001 USD and 0.0005 USD is left"
        in out
    )
    assert "spent: 1 call, 1,000 tokens out, 1,000 back, 1.00 USD of a 1.0005 USD ceiling" in out
    assert "left: 1 call not sent; what was done is kept" in out
    assert rows[-1] == "to continue: logbook dream --catch-up --days 3"
    assert len(seen["calls"]) == 1 and [d["payload"]["subject"] for d in _draft_lines(lb)] == [DAY]
    (count,) = _counts(lb)
    assert count["command"] == "dream --catch-up" and count["calls"] == 1 and count["held"] == 1
    assert count["tokens_in"] == 1000 and count["tokens_out"] == 1000 and count["estimated"] is False
    assert count["cost_usd"] == 1.0 and count["ceiling_usd"] == 1.0005 and count["models"] == [MODEL]
    code, out, _err = _cli("dream", "--catch-up", "--days", "3")  # the command it said: the rest
    assert (
        code == 0
        and "unchanged" in out.splitlines()[1]
        and out.splitlines()[2].startswith(f"{NEXT}  dreamed")
    )
    assert len(seen["calls"]) == 2 and len(_counts(lb)) == 2


def test_a_single_day_over_the_ceiling_sends_nothing_and_names_the_command(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _priced(lb, 0.5, reply=1000)
    seen = _fake(monkeypatch)
    code, out, _err = _cli("dream", "day", DAY)
    assert code == 3 and seen["calls"] == [] and _draft_lines(lb) == []
    assert (
        "stopped at the ceiling of 0.50 USD: this call is estimated at 1.00 USD and 0.50 USD is left" in out
    )
    assert out.splitlines()[-1] == f"to continue: logbook dream day {DAY}"
    code, out, _err = _cli("dream", "day", DAY, "--ceiling", "0.25")
    assert code == 3 and out.splitlines()[-1] == f"to continue: logbook dream day {DAY} --ceiling 0.25"
    assert [c["held"] for c in _counts(lb)] == [1, 1] and [c["calls"] for c in _counts(lb)] == [0, 0]


def test_without_usage_the_count_is_the_estimate_and_says_so(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _priced(lb, 10, out_price=1)
    seen = _fake(monkeypatch)
    code, _out, err = _cli("dream", "day", DAY)
    assert code == 0 and len(seen["calls"]) == 1 and "spent: 1 call" in err and "about " in err
    (count,) = _counts(lb)
    sent = spend.tokens_of(seen["calls"][0]["messages"])
    assert count["estimated"] is True and count["tokens_in"] == sent and count["tokens_out"] > 0


def test_the_count_is_kept_beside_the_record_never_in_the_chain(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _priced(lb, 10, out_price=1)
    _with_usage(monkeypatch, 12, 34)
    kinds = {line["kind"] for line in lb.lines()}
    assert _cli("dream", "day", DAY)[0] == 0
    assert {line["kind"] for line in lb.lines()} - kinds == {"draft"}, "one draft line, no count line"
    (count,) = _counts(lb)
    assert set(count) == {
        "at",
        "command",
        "models",
        "calls",
        "tokens_in",
        "tokens_out",
        "estimated",
        "cost_usd",
        "ceiling_usd",
        "held",
    }
    assert count["tokens_in"] == 12 and count["tokens_out"] == 34 and count["command"] == "dream day"
    assert DAY not in json.dumps(count), "the count names no day and holds nothing of the record"


def test_a_reply_longer_than_assumed_is_said_as_over(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _priced(lb, 0.5, reply=1)
    _with_usage(monkeypatch, 0, 1000)  # 1 USD, where 0.001 was assumed
    code, _out, err = _cli("dream", "day", DAY)
    assert code == 0 and "over by 0.50 USD" in err
    assert _counts(lb)[0]["over_usd"] == 0.5


def test_the_meter_counts_a_call_whose_answer_fails(lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network):
    _priced(lb, 10, out_price=1)
    _fake(monkeypatch, lambda _m: "not json")
    code, _out, _err = _cli("dream", "day", DAY)
    assert code == 1 and _counts(lb)[0]["calls"] == 1, "the tokens were spent though nothing was written"


def test_transcript_synthesize_takes_the_ceiling_and_the_dry_run(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    seen = _fake(monkeypatch)
    code, out, _err = _cli("transcript", "synthesize", "--day", DAY, "--dry-run")
    assert code == 0 and "dry run: 0 calls" in out and seen["calls"] == [], "no transcript on the day"


# -- the setting and the summing --------------------------------------------------------------------------


def test_spent_sums_the_last_days_by_command():
    now = datetime(2026, 6, 20, 12, tzinfo=UTC)

    def line(days_ago: float, command: str, cost: float) -> dict[str, Any]:
        at = (now - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")
        return {"at": at, "command": command, "calls": 2, "cost_usd": cost, "estimated": False}

    lines = [line(1, "dream --catch-up", 0.5), line(3, "dream day", 0.25), line(20, "dream --catch-up", 2.0)]
    week, month = spend.spent(lines, now, 7), spend.spent(lines, now, 30)
    assert (week.runs, week.calls, week.cost) == (2, 4, 0.75)
    assert (month.runs, month.cost, month.by_command) == (
        3,
        2.75,
        {"dream --catch-up": 2.5, "dream day": 0.25},
    )
    assert spend.spent_text(week) == (
        "last 7 days: 2 runs, 4 calls, 0.75 USD (dream --catch-up 0.50 USD, dream day 0.25 USD)"
    )
    assert spend.spent_text(spend.spent([], now, 7)) == "last 7 days: nothing spent"


def test_doctor_shows_the_spend_of_the_last_7_and_30_days(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _priced(lb, 10, out_price=1)
    _with_usage(monkeypatch, 0, 500_000)  # 0.50 USD
    assert _cli("dream", "day", DAY)[0] == 0
    log = spend.log_path(lb.root)
    old = {**_counts(lb)[0], "at": "2000-01-01T00:00:00Z", "cost_usd": 99.0}
    log.write_text(log.read_text(encoding="utf-8") + json.dumps(old) + "\nnot json\n", encoding="utf-8")
    found = doctor.spend_check(lb.root, datetime.now(UTC))
    assert found is not None and found.status == "pass"
    assert "last 7 days: 1 run, 1 call, 0.50 USD (dream day 0.50 USD)" in found.detail
    assert "last 30 days: 1 run, 1 call, 0.50 USD" in found.detail
    assert (
        "1 line of state/spend.jsonl not read" in found.detail and "ceiling 10.00 USD a run" in found.detail
    )


@pytest.mark.spend_unset
def test_doctor_warns_when_a_model_may_be_called_and_no_ceiling_is_set(lb: Logbook, tmp_path: Path):
    found = doctor.spend_check(lb.root, datetime.now(UTC))
    assert (
        found is not None
        and found.status == "warn"
        and "No ceiling is set, so every run that would call the model refuses" in found.detail
    )
    assert "last 7 days: nothing spent" in found.detail and "last 30 days: nothing spent" in found.detail
    assert not spend.path(lb.root).exists(), "doctor writes nothing"
    bare = Logbook.init(tmp_path / "bare", "Europe/Oslo")
    assert doctor.spend_check(bare.root, datetime.now(UTC)) is None, "no entry, no count: no line"


def test_the_estimate_of_a_request_is_on_the_high_side():
    messages = [{"role": "user", "content": "Reply with the single word ready."}]
    assert spend.tokens_of(messages) >= len(json.dumps(messages)) // 4
    assert spend.usage_of({"usage": {"prompt_tokens": 3, "completion_tokens": 4}}) == (3, 4)
    assert spend.usage_of({"usage": {"input_tokens": 5, "output_tokens": 6}}) == (5, 6)
    assert spend.usage_of({"usage": {"prompt_tokens": True, "completion_tokens": 4}}) is None
    assert spend.usage_of({}) is None


def test_the_answer_used_is_the_same_with_and_without_the_meter(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _priced(lb, 10, out_price=1)
    seen = _fake(monkeypatch, _answer)
    assert _cli("dream", "day", DAY)[0] == 0 and len(seen["calls"]) == 1
    body = seen["calls"][0]
    assert set(body) <= {"model", "messages", "temperature"}, "the meter adds nothing to the request"


# -- the 7-day ceiling --------------------------------------------------------------------------------------


def _spent_before(lb: Logbook, *runs: tuple[float, float]) -> None:
    """Runs already counted: (days ago, USD)."""
    now = datetime.now(UTC)
    for days_ago, cost in runs:
        line = spend.refusal("dream day", "", now - timedelta(days=days_ago))
        del line["refused"]
        spend.append_log(lb.root, {**line, "calls": 1, "cost_usd": cost})


def test_a_run_refuses_when_the_7_day_ceiling_is_reached(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _spend(
        lb,
        ceiling_usd=10,
        ceiling_7_days_usd=2,
        prices={MODEL: {spend.INPUT: 0, spend.OUTPUT: 1}},
    )
    _spent_before(lb, (1, 1.5), (3, 0.5), (9, 50.0))  # the 9-day-old run is outside the 7 days
    seen = _fake(monkeypatch)
    code, _out, err = _cli("dream", "day", DAY)
    assert code == 2 and "the 7-day ceiling is reached: 2.00 USD spent in the last 7 days of 2.00 USD" in err
    assert "it frees up as runs pass 7 days, the first on" in err and seen["calls"] == []
    assert _counts(lb)[-1]["refused"] == "the 7-day ceiling of 2.00 USD is reached"
    code, out, _err = _cli("dream", "day", DAY, "--dry-run")
    assert code == 0 and "over the 0.00 USD left of 2.00 USD in 7 days" in out and seen["calls"] == []


def test_a_call_that_would_pass_the_7_day_ceiling_is_held_like_the_run_s(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _spend(
        lb,
        ceiling_usd=10,
        ceiling_7_days_usd=2.0005,
        reply_tokens=1,
        prices={MODEL: {spend.INPUT: 0, spend.OUTPUT: 1000}},
    )
    _spent_before(lb, (2, 1.0))
    seen = _with_usage(monkeypatch)  # each call 1 USD; 0.001 assumed before it
    _catch_up_on(monkeypatch, date(2026, 6, 12))
    code, out, _err = _cli("dream", "--catch-up", "--days", "3")
    assert code == 3 and len(seen["calls"]) == 1
    assert out.splitlines()[2].startswith(f"{NEXT}  left")
    assert "stopped at the ceiling of 2.0005 USD in 7 days: this call is estimated at 0.001 USD" in out
    assert _counts(lb)[-1]["stopped"].startswith("of 2.0005 USD in 7 days")
    assert _counts(lb)[-1]["ceiling_7_days_usd"] == 2.0005


def test_an_empty_7_day_ceiling_is_no_7_day_limit(lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network):
    _priced(lb, 10, out_price=1)
    _spent_before(lb, (1, 500.0))
    seen = _fake(monkeypatch)
    assert _cli("dream", "day", DAY)[0] == 0 and len(seen["calls"]) == 1


# -- doctor in plain words, and the morning's refusal ------------------------------------------------------


def test_doctor_names_the_models_and_warns_for_one_without_a_price(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network
):
    _spend(lb, ceiling_usd=5, prices={"another-model": {spend.INPUT: 1, spend.OUTPUT: 1}})
    found = doctor.spend_check(lb.root, datetime.now(UTC), {model_client.MODEL_ENV: MODEL})
    assert found is not None and found.status == "warn"
    assert (
        f"The model {MODEL} (LOGBOOK_DREAM_MODEL) has no price, so every run with it refuses" in found.detail
    )
    _priced(lb, 5)
    found = doctor.spend_check(lb.root, datetime.now(UTC), {model_client.MODEL_ENV: MODEL})
    assert found is not None and found.status == "pass"
    assert f"model {MODEL} (LOGBOOK_DREAM_MODEL): priced" in found.detail


def test_doctor_warns_for_a_morning_run_refused_in_the_last_7_days(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
):
    _priced(lb, 5)
    now = datetime.now(UTC)
    spend.append_log(
        lb.root, spend.refusal(spend.CATCH_UP, spend.no_price_words("x"), now - timedelta(days=2))
    )
    found = doctor.spend_check(lb.root, now, {})
    assert found is not None and found.status == "warn"
    assert "The morning's dream did not run" in found.detail and "'x' has no price" in found.detail
    found = doctor.spend_check(lb.root, now + timedelta(days=8), {})
    assert found is not None and "did not run" not in found.detail


def test_the_morning_refusal_is_the_last_catch_up_of_the_day():
    now = datetime(2026, 6, 20, 7, tzinfo=UTC)
    refused = spend.refusal(spend.CATCH_UP, spend.NO_CEILING, now - timedelta(hours=1))
    assert spend.morning_refusal([refused], now) == (
        "The morning's dream did not run (2026-06-20 06:00 UTC): no ceiling is set ('ceiling_usd' in"
        " policy/spend.json). Set it in policy/spend.json; `logbook doctor` says what is missing."
    )
    other = spend.refusal("people ask", spend.NO_CEILING, now)
    assert spend.morning_refusal([other], now) is None, "only the morning's run"
    stopped = {**refused, "held": 2}
    del stopped["refused"]
    assert "stopped at a ceiling" in str(spend.morning_refusal([stopped], now))
    assert spend.morning_refusal([refused], now + timedelta(days=2)) is None
