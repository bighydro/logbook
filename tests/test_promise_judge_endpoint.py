"""`logbook promises --judge --engine endpoint`: the promise judge on the owner's own model, through the
endpoint, the gate and the spending ceiling `dream` uses. The endpoint is an in-process fake that
answers recorded replies (`model_client.send` replaced); no test opens a connection or calls a model.
Synthetic Oslo persona; Per Hemmelig is known to the record at tier 3 only; every address is at
example.org."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from persona import resolution
from test_dream import _cli
from test_promise_judge import CRANE, FORECAST, PHOTOS, FakeJudge
from test_promises import OWNER_EMAIL, _by_quote, _note
from test_promises import lb as record
from test_promises_wider_net import _planted
from test_promises_wider_net import record as _wider_net_record  # noqa: F401 (a fixture, requested by name)

from logbook.contrib import model_client, promises, spend
from logbook.core import policy
from logbook.core.store import Logbook
from logbook.labs import judge

lb = record


@pytest.fixture
def wider_net(request: pytest.FixtureRequest) -> tuple[Logbook, dict[str, Any], list[Any]]:
    """The labelled fortnight of `tests/test_promises_wider_net.py`, as a record."""
    found: tuple[Logbook, dict[str, Any], list[Any]] = request.getfixturevalue("_wider_net_record")
    return found


MODEL = "cloud-judge-example"
ENDPOINT = "http://127.0.0.1:9/v1"
PER_EMAIL = "per.hemmelig@example.org"
PER_ID = "019cadd3-6bc0-7dcd-9133-000000000077"
SECRET = "I'll call the clinic about the results on Monday."  # a tier-3 note
CONTRACT = "I'll send you the signed contract by Friday."  # a tier-2 mail to Per, known at tier 3 only
FAR = ("The anchor chain was rusty.", "The harbour master said hello.", "The diesel price rose again.")
LONG_NOTE = " ".join([*FAR, "It rained all morning.", "I'll varnish the tiller on Sunday.", "Then lunch."])
REPLIES = Path(__file__).parent / "fixtures" / "promises" / "judge-endpoint-replies.json"


def _verdict(**fields: Any) -> str:
    base = {
        "is_commitment": True,
        "by": "owner",
        "to": "unknown",
        "what": "x",
        "due": None,
        "confidence": 0.9,
    }
    return json.dumps({**base, **fields})


def _fake(monkeypatch: pytest.MonkeyPatch, answer: Any = None) -> dict[str, Any]:
    """The endpoint as an in-process fake: every request body in `calls`; the answer by the candidate
    line (`judge.candidate_of`), a commitment at 0.9 by default, with the endpoint's own `usage`."""
    seen: dict[str, Any] = {"calls": []}

    def send(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
        seen["calls"].append(body)
        text = (answer or (lambda _c: _verdict()))(judge.candidate_of(body["messages"]))
        return {
            "choices": [{"message": {"content": text}}],
            "usage": {"prompt_tokens": 500, "completion_tokens": 50},
        }

    monkeypatch.setattr(model_client, "send", send)
    monkeypatch.setattr(model_client, "RETRY_PAUSE_S", 0.0)
    monkeypatch.setenv(model_client.ENDPOINT_ENV, ENDPOINT)
    monkeypatch.setenv(model_client.MODEL_ENV, MODEL)
    monkeypatch.delenv(model_client.KEY_ENV, raising=False)
    return seen


def _entry(lb: Logbook, **entry: Any) -> None:
    """The owner's `promise_judge` entry, written by hand into `policy/crossing.json`."""
    path = policy.policy_path(lb.root)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data["promise_judge"] = {"max_tier": 2, **entry}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _priced(lb: Logbook, ceiling: float | None = 5.0, **more: Any) -> None:
    prices = {MODEL: {spend.INPUT: 4.0, spend.OUTPUT: 20.0}}
    spend.path(lb.root).parent.mkdir(parents=True, exist_ok=True)
    spend.path(lb.root).write_text(
        json.dumps({"ceiling_usd": ceiling, "reply_tokens": 100, "prices": prices, **more}), encoding="utf-8"
    )


def _counts(lb: Logbook) -> list[dict[str, Any]]:
    found = spend.log_path(lb.root)
    return [json.loads(x) for x in found.read_text(encoding="utf-8").splitlines()] if found.exists() else []


def _endpoint_cache(lb: Logbook) -> dict[str, Any]:
    path = judge.cache_path(lb.root, judge.ENDPOINT)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _sent(seen: dict[str, Any]) -> str:
    return "\n".join(json.dumps(body, ensure_ascii=False) for body in seen["calls"])


def _with_per(lb: Logbook) -> None:
    """A mail the owner sent to Per (tier 2, no name on it), Per resolved by a tier-3 line only, and a
    tier-3 note of the owner's."""
    hidden = resolution(("email", PER_EMAIL), PER_ID, "Per Hemmelig")
    hidden["tier"] = 3
    mail = {
        "at": "2026-06-19T09:00:00Z",
        "source": "mail",
        "kind": "mail",
        "tier": 2,
        "payload": {
            "schema": "mail/v1",
            "raw_id": "ines@example.org:contract",
            "message_id": "contract@mail.example.org",
            "thread": "contract@mail.example.org",
            "from": {"email": OWNER_EMAIL, "name": "Ines Nordmann"},
            "to": [{"email": PER_EMAIL, "name": ""}],
            "subject": "Contract",
            "direction": "sent",
            "body": CONTRACT,
            "size": 1000,
        },
    }
    secret = _note("2026-06-19T10:00:00Z", SECRET)
    secret["tier"] = 3
    lb.append_many([hidden, mail, secret])


# -- the gate -------------------------------------------------------------------------------------------


def test_without_an_entry_the_endpoint_engine_refuses_before_anything_is_read(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch, no_network: list[str]
) -> None:
    seen = _fake(monkeypatch)
    _priced(lb)

    def unread(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("the record was read")

    monkeypatch.setattr(promises, "extract", unread)
    code, out, err = _cli("promises", "--judge", "--engine", "endpoint")
    assert code == 2 and out == ""
    assert "promise_judge" in err and "max_tier" in err and "docs/promises.md" in err
    assert seen["calls"] == [] and no_network == [] and _counts(lb) == []


def test_an_expired_entry_or_one_naming_write_tools_refuses(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake(monkeypatch)
    _priced(lb)
    monkeypatch.setattr(policy, "today", lambda: __import__("datetime").date(2026, 12, 17))
    _entry(lb, until="2026-12-01")
    code, _out, err = _cli("promises", "--judge", "--engine", "endpoint")
    assert code == 2 and "expired on 2026-12-01" in err
    _entry(lb, write=["promise_done"])
    code, _out, err = _cli("promises", "--judge", "--engine", "endpoint")
    assert code == 2 and "write" in err and "nothing" in err
    assert seen["calls"] == []


def test_the_default_engine_is_local_until_the_owner_writes_the_entry(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake(monkeypatch)
    _priced(lb)
    local = FakeJudge()
    monkeypatch.setattr(judge, "detect", lambda model, **_k: local)
    code, out, _err = _cli("promises", "--judge", "--json")
    assert code == 0 and json.loads(out)["judge"]["engine"] == "fake-judge"
    assert local.prompts and seen["calls"] == []
    _entry(lb, model=MODEL)
    _cli("promises", "--judge", "--limit", "1")
    assert len(seen["calls"]) == 1  # with the entry, `--judge` is the owner's model


def test_the_entry_s_model_wins_over_the_variable(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _fake(monkeypatch)
    _priced(lb, prices={"named-in-entry": {spend.INPUT: 1.0, spend.OUTPUT: 1.0}})
    _entry(lb, model="named-in-entry")
    code, _out, err = _cli("promises", "--judge", "--engine", "endpoint", "--limit", "1")
    assert code == 0, err
    assert seen["calls"][0]["model"] == "named-in-entry"


# -- what is sent ------------------------------------------------------------------------------------------


def test_each_candidate_is_sent_once_under_the_meter_and_the_verdict_is_kept_with_the_model(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake(monkeypatch, lambda c: _verdict(is_commitment="forecast" not in c, confidence=0.8))
    _priced(lb)
    _entry(lb)
    before = list(lb.lines())
    code, out, err = _cli("promises", "--judge", "--engine", "endpoint")
    assert code == 0, err
    report = promises.extract(lb)
    n = len(report.proposals)
    assert len(seen["calls"]) == n
    assert out.startswith(f"judged {n} candidates with endpoint ({MODEL})")
    assert "spent:" in err and f"{n} calls" in err
    assert list(lb.lines()) == before  # a judgement is a proposal, never a line
    kept = _endpoint_cache(lb)["judgements"]
    crane = _by_quote(report)[CRANE]
    assert kept[crane.id]["engine"] == "endpoint" and kept[crane.id]["model"] == MODEL
    assert kept[crane.id]["confidence"] == 0.8
    assert not judge.cache_path(lb.root).exists()  # the local judge's cache is its own
    count = _counts(lb)[-1]
    assert count["command"] == "promises --judge" and count["calls"] == n and count["models"] == [MODEL]
    _cli("promises", "--judge", "--engine", "endpoint")
    assert len(seen["calls"]) == n  # judged once
    assert FORECAST not in _cli("promises")[1]  # the owner's model set it aside


def test_only_the_candidate_and_the_sentences_around_it_are_sent(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb.append_many([_note("2026-06-19T07:00:00Z", LONG_NOTE)])
    seen = _fake(monkeypatch)
    _priced(lb)
    _entry(lb)
    _cli("promises", "--judge", "--engine", "endpoint")
    body = next(b for b in seen["calls"] if "tiller" in judge.candidate_of(b["messages"]))
    text = body["messages"][-1]["content"]
    assert "It rained all morning." in text and "Then lunch." in text
    assert FAR[0] not in text and FAR[1] not in text  # beyond two sentences: never sent


def test_a_candidate_above_max_tier_is_never_sent_and_counted(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_per(lb)
    seen = _fake(monkeypatch)
    _priced(lb)
    _entry(lb)
    code, out, err = _cli("promises", "--judge", "--engine", "endpoint", "--json")
    assert code == 0, err
    sent = _sent(seen)
    assert "clinic" not in sent and "Per Hemmelig" not in sent  # tier 3: neither the line nor the name
    assert "signed contract" in sent  # the tier-2 mail is sent, its counterpart unnamed
    done = json.loads(out)["judge"]
    assert done["engine"] == "endpoint" and done["above_tier"] == 1 and done["max_tier"] == 2
    secret = _by_quote(promises.extract(lb))[SECRET]
    assert secret.id not in _endpoint_cache(lb)["judgements"]
    text = _cli("promises", "--judge", "--engine", "endpoint")[1]
    assert "1 candidate above tier 2 not sent" in text and "--engine local" in text
    _entry(lb, max_tier=3)
    _cli("promises", "--judge", "--engine", "endpoint")
    assert "clinic" in _sent(seen)  # the owner lent tier 3: now it goes


# -- the ceiling -----------------------------------------------------------------------------------------


def test_no_ceiling_refuses_before_anything_is_read(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _fake(monkeypatch)
    _priced(lb, ceiling=None)
    _entry(lb)
    code, _out, err = _cli("promises", "--judge", "--engine", "endpoint")
    assert code == 2 and "no ceiling" in err and seen["calls"] == []
    assert _counts(lb)[-1]["refused"]


def test_a_dry_run_sends_nothing_and_says_the_calls_and_the_cost(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake(monkeypatch)
    _priced(lb, ceiling=None)
    _entry(lb)
    code, out, err = _cli("promises", "--judge", "--engine", "endpoint", "--dry-run")
    assert code == 0, err
    n = len(promises.extract(lb).proposals)
    assert f"dry run: {n} calls would be made" in out and "USD" in out and "nothing was sent" in out
    assert (
        seen["calls"] == [] and not judge.cache_path(lb.root, judge.ENDPOINT).exists() and _counts(lb) == []
    )


def test_at_the_ceiling_the_run_stops_keeps_what_it_judged_and_says_how_to_go_on(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake(monkeypatch)
    _priced(lb, ceiling=0.03)  # 500 out at 4 and 50 back at 20 a million: 0.003 a call, estimated higher
    _entry(lb)
    code, out, _err = _cli("promises", "--judge", "--engine", "endpoint", "--ceiling", "0.012")
    assert code == 3
    sent = len(seen["calls"])
    assert 0 < sent < len(promises.extract(lb).proposals)
    assert len(_endpoint_cache(lb)["judgements"]) == sent
    assert (
        "stopped at the ceiling" in out
        and "logbook promises --judge --engine endpoint --ceiling 0.012" in out
    )
    assert _counts(lb)[-1]["held"] >= 1


def test_an_endpoint_that_fails_stops_the_run_and_keeps_what_was_judged(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []

    def answer(_c: str) -> str:
        calls.append(1)
        if len(calls) > 2:
            raise OSError("connection refused")
        return _verdict()

    _fake(monkeypatch, answer)
    _priced(lb)
    _entry(lb)
    code, _out, err = _cli("promises", "--judge", "--engine", "endpoint")
    assert code == 2 and "could not be reached" in err
    assert len(_endpoint_cache(lb)["judgements"]) == 2


# -- the two engines ---------------------------------------------------------------------------------------


def test_compare_judges_with_both_and_prints_counts_and_ids_only(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake(monkeypatch, lambda c: _verdict(is_commitment="mooring photos" not in c, confidence=0.9))
    _priced(lb)
    _entry(lb)
    local = FakeJudge()
    monkeypatch.setattr(judge, "detect", lambda model, **_k: local)
    code, out, err = _cli("promises", "--judge", "--compare")
    assert code == 0, err
    report = promises.extract(lb)
    assert local.prompts and seen["calls"]
    assert "disagree" in out and "fake-judge" in out and MODEL in out
    for quote in (CRANE, PHOTOS, FORECAST):
        assert quote not in out  # counts and ids, never the words
    photos, forecast = _by_quote(report)[PHOTOS].id, _by_quote(report)[FORECAST].id
    assert photos in out and forecast in out  # local: photos yes, forecast below; endpoint the other way
    assert _by_quote(report)[CRANE].id not in out
    data = json.loads(_cli("promises", "--judge", "--compare", "--json")[1])
    assert {photos, forecast} <= set(data["compare"]["disagree"])
    assert _by_quote(report)[CRANE].id not in data["compare"]["disagree"]
    assert data["compare"]["both"] >= 3 and data["compare"]["agree"] >= 1


def test_the_report_shows_the_owner_s_model_first_and_the_local_verdict_where_it_has_none(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake(monkeypatch, lambda c: _verdict(is_commitment="crane" not in c))
    _priced(lb)
    local = FakeJudge()
    monkeypatch.setattr(judge, "detect", lambda model, **_k: local)
    _cli("promises", "--judge", "--engine", "local")
    assert CRANE in _cli("promises")[1]  # the local judge: a commitment at 0.8
    _entry(lb)
    _cli("promises", "--judge", "--engine", "endpoint")
    assert CRANE not in _cli("promises")[1]  # with the entry written, the owner's model is read first
    assert CRANE in _cli("promises", "--engine", "local")[1]


# -- quality on the labelled fortnight -----------------------------------------------------------------------


def _local_stub(messages: list[dict[str, str]]) -> str:
    """The MLX judge's stand-in in the cloud: a fixed rule, its known weakness kept (it takes the
    owner's `Let me …` offers for filler)."""
    said = judge.candidate_of(messages).split(": ", 1)[-1]
    if said.startswith("Let me") or said.casefold().startswith("we will see"):
        return _verdict(is_commitment=False, confidence=0.7)
    return _verdict(confidence=0.8)


class StubLocal(FakeJudge):
    name = "local-stub"

    def answer(self, messages: list[dict[str, str]]) -> str:
        return _local_stub(messages)


def test_precision_and_recall_of_both_engines_on_the_labelled_fortnight(
    wider_net: tuple[Logbook, dict[str, Any], list[Any]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_network: list[str],
) -> None:
    lb, doc, lines = wider_net
    planted = _planted(doc, lines)
    truth = planted["promise"] | planted["request"]
    recorded = json.loads(REPLIES.read_text(encoding="utf-8"))
    monkeypatch.setenv(model_client.ENDPOINT_ENV, ENDPOINT)
    monkeypatch.setenv(model_client.MODEL_ENV, recorded["model"])

    def send(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
        said = judge.candidate_of(body["messages"]).split(": ", 1)[-1]
        return dict(recorded["replies"][said])

    monkeypatch.setattr(model_client, "send", send)
    spend.path(lb.root).write_text(
        json.dumps(
            {
                "ceiling_usd": 1,
                "reply_tokens": 100,
                "prices": {recorded["model"]: {spend.INPUT: 4, spend.OUTPUT: 20}},
            }
        ),
        encoding="utf-8",
    )
    _entry(lb)
    monkeypatch.setattr(judge, "detect", lambda model, **_k: StubLocal())
    code, out, err = _cli("promises", "--judge", "--compare", "--json")
    assert code == 0, err
    report = promises.extract(lb)
    scores = {
        name: judge.score(report, judge.read_cache(lb.root, engine), truth)
        for name, engine in (("local", judge.LOCAL), ("endpoint", judge.ENDPOINT))
    }
    rules = judge.score(report, {}, truth)
    with capsys.disabled():
        for name, s in (("rules", rules), *scores.items()):
            print(f"\n{name:8} precision {s.precision:.2f} recall {s.recall:.2f} ({s.text()})", end="")
        print()
    assert no_network == []
    assert scores["endpoint"].precision > rules.precision  # the conversational one is set aside
    assert scores["endpoint"].recall > scores["local"].recall  # the offers are kept
    compared = json.loads(out)["compare"]
    assert compared["both"] == len(report.unjudged) and len(compared["disagree"]) >= 3


def test_doctor_names_the_judge_s_model_among_those_that_need_a_price() -> None:
    named = spend.models_named({"promise_judge": {"max_tier": 2, "model": "judge-model"}}, {})
    assert named == {"judge-model": "the 'promise_judge' entry of policy/crossing.json"}
    assert spend.models_named({"promise_judge": {"max_tier": 2}}, {model_client.MODEL_ENV: "m"}) == {
        "m": model_client.MODEL_ENV
    }


def test_a_request_is_never_sent_to_the_judge(
    wider_net: tuple[Logbook, dict[str, Any], list[Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    lb, _doc, _lines = wider_net
    seen = _fake(monkeypatch)
    _priced(lb)
    _entry(lb)
    local = FakeJudge()
    monkeypatch.setattr(judge, "detect", lambda model, **_k: local)
    code, _out, err = _cli("promises", "--judge", "--compare")
    assert code == 0, err
    asked = {
        p.match.quote for p in promises.extract(lb).proposals if p.match.phrase_class == promises.REQUEST
    }
    assert asked  # the fortnight has requests
    sent = {judge.candidate_of(body["messages"]).split(": ", 1)[-1] for body in seen["calls"]}
    read = {judge.candidate_of(m).split(": ", 1)[-1] for m in local.prompts}
    assert sent and read and not (sent & asked) and not (read & asked)


def test_an_expired_entry_names_the_local_engine_as_the_way_on(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake(monkeypatch)
    _priced(lb)
    monkeypatch.setattr(policy, "today", lambda: __import__("datetime").date(2026, 12, 17))
    _entry(lb, until="2026-12-01")
    code, _out, err = _cli("promises", "--judge")
    assert code == 2 and "--engine local" in err


def test_above_tier_counts_only_candidates_whose_line_is_above_and_the_rest_apart(lb: Logbook) -> None:
    """A candidate the gated reading lost for another reason (its speaker resolved only above the
    gate) is not said to be above the tier: it is counted apart, and neither is sent."""
    report = promises.extract(lb)
    first = report.unjudged[0]
    second = next(p for p in report.unjudged if p.line != first.line)
    rest = [p for p in report.unjudged if p.line != first.line and p.id != second.id]
    gated = promises.Report(rest, {}, report.extractor, None, report.owner)
    lost = sum(1 for p in report.unjudged if p.line == first.line)
    engine = FakeJudge()
    done = judge.run(
        lb.root, report, engine, cache=judge.ENDPOINT, gated=gated, max_tier=2, above_lines={first.line}
    )
    assert done.above_tier == lost and done.withheld == 1
    sent = {judge.candidate_of(m).split(": ", 1)[-1] for m in engine.prompts}
    assert first.match.quote not in sent and second.match.quote not in sent


def test_a_line_without_a_tier_is_never_let_through_the_gate() -> None:
    from logbook.commands.promises import _admits

    gate = _admits(2)
    assert gate({"tier": 1}) and gate({"tier": 2})
    assert not gate({"tier": 3}) and not gate({}) and not gate({"tier": None}) and not gate({"tier": "2"})
