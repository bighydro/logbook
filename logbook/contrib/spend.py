"""What a run that calls a model may spend, and what it spent (docs/spend.md).

Every command that sends something to the model of `LOGBOOK_DREAM_ENDPOINT` (`dream` in all its
forms, `transcript synthesize`, `people ask`, `promises --judge --engine endpoint` and serve's *Dream
the day so far*) runs inside one
`Meter`. The meter is the one place that says yes or no to a call: `model_client.complete` asks it
before each send and tells it what came back.

**The setting** is `policy/spend.json`, the owner's to edit, never a line:

    {"ceiling_usd": null, "ceiling_7_days_usd": null, "reply_tokens": 2000, "prices": {}}

- `ceiling_usd`: what one run may spend, in US dollars. `null` until the owner sets it; a run with no
  ceiling (none here, no `--ceiling` on the command) refuses before anything is read and says how to
  set one. `--ceiling USD` on the command line is that run's ceiling instead.
- `ceiling_7_days_usd`: what all runs together may spend in any 7 days (the last 7 times 24 hours),
  in US dollars, counted from `state/spend.jsonl`. `null` is no 7-day limit (the owner's ruling of 16
  December 2026). A run that finds it reached refuses before anything is read; a call that would pass
  it is held as a call past the run's ceiling is.
- `reply_tokens`: how many tokens a reply is assumed to take before it has come, for the estimate
  and for the check before each call. A hypothesis, as the other policy files' numbers are.
- `prices`: the model's name as the endpoint knows it → `{"input_usd_per_million": n,
  "output_usd_per_million": n}`. A model with no price here is refused before anything is sent: a cost
  that cannot be counted cannot be held under a ceiling. A local model is priced 0.

The first run that needs the file and finds none writes it with the ceiling unset and the table
empty; nothing ever overwrites an edit.

**Counting.** Before a call the meter estimates the tokens sent from the request's size (UTF-8 bytes
over `BYTES_PER_TOKEN`, on the high side) and adds `reply_tokens` for the reply. When the call would
take the run past its ceiling, nothing is sent: the meter stops, and every later call of the run is
held as well (`CeilingReached`). After a call it counts what the endpoint says it used (`usage`), or,
when the endpoint says nothing, the same estimate for what was sent and the reply's own size; such a
count is marked estimated. A reply longer than `reply_tokens` can take the last call of a run past the
ceiling by that difference; the count line says so (`over_usd`).

**Dry run.** A meter made with `dry_run` sends nothing: each call the run would make is counted
(`NotSent`) and the run ends with the number of calls and the estimated tokens and cost.

**The count** is one JSON object per run that sent, was stopped or was refused, appended to
`state/spend.jsonl`: bookkeeping beside the record, never in the chain, never in a backup. A refused
run's line carries `refused`, the reason in a few plain words and nothing of the record. `doctor` sums
the last 7 and 30 days from it, and Today shows the morning's `dream --catch-up` when it was refused or
stopped (`morning_refusal`)."""

from __future__ import annotations

import json
import math
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from . import model_client
from .model_client import Endpoint, ModelError

SPEND_FILE = PurePosixPath("policy/spend.json")  # record-relative, beside the other policy files
LOG_FILE = PurePosixPath("state/spend.jsonl")  # one JSON object per run, appended
CEILING = "ceiling_usd"
WEEK_CEILING = "ceiling_7_days_usd"
WEEK_DAYS = 7
REPLY = "reply_tokens"
PRICES = "prices"
INPUT = "input_usd_per_million"
OUTPUT = "output_usd_per_million"
REPLY_TOKENS = 2000  # the reply assumed before it comes; the owner's to change in the file
BYTES_PER_TOKEN = 3  # an estimate on the high side: English runs near 4 bytes a token, other scripts fewer
MILLION = 1_000_000
DEFAULT: dict[str, Any] = {CEILING: None, WEEK_CEILING: None, REPLY: REPLY_TOKENS, PRICES: {}}
CATCH_UP = "dream --catch-up"  # the morning's run: the 06:00 close runs it
HELD = "held at the ceiling"  # in the reason of every call the ceiling stopped
NOT_SENT = "dry run, not sent"  # in the reason of every call a dry run counted
WINDOWS = (7, 30)  # the days `doctor` sums


class SpendError(ValueError):
    """The setting is not the documented shape, the run has no ceiling, or the 7-day ceiling is
    reached: nothing is read or sent. `why` is the reason in a few plain words, for the count line."""

    def __init__(self, message: str, why: str = "") -> None:
        super().__init__(message)
        self.why = why


class CeilingReached(ModelError):
    """The call would take the run past its ceiling, or the run stopped already: nothing was sent."""


class NotSent(ModelError):
    """A dry run counted the call and sent nothing."""


@dataclass(frozen=True)
class Price:
    input: float  # USD per million tokens sent
    output: float  # USD per million tokens received

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.input + tokens_out * self.output) / MILLION


@dataclass(frozen=True)
class Settings:
    ceiling: float | None
    reply_tokens: int
    prices: dict[str, Price]
    week_ceiling: float | None = None


def path(root: Path) -> Path:
    return root.joinpath(*SPEND_FILE.parts)


def log_path(root: Path) -> Path:
    return root.joinpath(*LOG_FILE.parts)


def _amount(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def read(root: Path) -> Settings:
    """The setting as the file says it; the defaults (no ceiling, no prices) when there is no file.
    `SpendError` naming the file and the key for any other shape, never a silent default."""
    where = path(root)
    if not where.exists():
        return Settings(None, REPLY_TOKENS, {})
    bad = f"{SPEND_FILE.as_posix()} is not the shape"
    try:
        data = json.loads(where.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise SpendError(f"{where}: not readable as JSON ({e})", bad) from None
    if not isinstance(data, dict):
        raise SpendError(f"{where}: must be an object with {CEILING!r}, {REPLY!r} and {PRICES!r}", bad)
    unknown = sorted(set(data) - set(DEFAULT))
    if unknown:
        raise SpendError(
            f"{where}: {unknown[0]!r} is not a key of this file; the keys are {sorted(DEFAULT)}", bad
        )
    ceiling = data.get(CEILING)
    if ceiling is not None and not (_amount(ceiling) and ceiling > 0):
        raise SpendError(
            f"{where}: {CEILING!r} is US dollars per run, a number above 0, or null until set", bad
        )
    week = data.get(WEEK_CEILING)
    if week is not None and not (_amount(week) and week > 0):
        raise SpendError(
            f"{where}: {WEEK_CEILING!r} is US dollars in any 7 days, a number above 0, or null for no"
            " 7-day limit",
            bad,
        )
    reply = data.get(REPLY, REPLY_TOKENS)
    if not (isinstance(reply, int) and not isinstance(reply, bool) and reply >= 1):
        raise SpendError(f"{where}: {REPLY!r} is a whole number of tokens, at least 1", bad)
    table = data.get(PRICES, {})
    if not isinstance(table, dict):
        raise SpendError(
            f"{where}: {PRICES!r} is an object: model name -> {{{INPUT!r}: n, {OUTPUT!r}: n}}", bad
        )
    prices: dict[str, Price] = {}
    for model, entry in table.items():
        if not (
            isinstance(entry, dict)
            and set(entry) == {INPUT, OUTPUT}
            and all(_amount(entry[k]) and entry[k] >= 0 for k in (INPUT, OUTPUT))
        ):
            raise SpendError(
                f"{where}: the price of {model!r} is {{{INPUT!r}: n, {OUTPUT!r}: n}}, US dollars per"
                " million tokens, 0 or more",
                bad,
            )
        prices[str(model)] = Price(float(entry[INPUT]), float(entry[OUTPUT]))
    return Settings(
        None if ceiling is None else float(ceiling),
        reply,
        prices,
        None if week is None else float(week),
    )


def write_default(root: Path) -> Path | None:
    """`policy/spend.json` with the ceiling unset and no prices, when there is no file; the path
    written, or None when one was there (an edit is never overwritten)."""
    where = path(root)
    if where.exists():
        return None
    where.parent.mkdir(parents=True, exist_ok=True)
    where.write_text(json.dumps(DEFAULT, indent=2) + "\n", encoding="utf-8")
    return where


NO_CEILING = f"no ceiling is set ({CEILING!r} in {SPEND_FILE.as_posix()})"


def no_price_words(model: str) -> str:
    return f"the model {model!r} has no price in {SPEND_FILE.as_posix()}"


def no_ceiling(root: Path) -> str:
    """The sentence a run with no ceiling refuses with."""
    return (
        f"no ceiling: {path(root)} has {CEILING!r} unset, so no run may call a model; set it there, in US"
        " dollars per run, or give this run one with --ceiling USD (--dry-run estimates the cost first)"
    )


def tokens_of(messages: Sequence[Mapping[str, str]]) -> int:
    """The tokens a request is estimated to send: its messages' UTF-8 size over `BYTES_PER_TOKEN`."""
    size = len(json.dumps(list(messages), ensure_ascii=False).encode("utf-8"))
    return math.ceil(size / BYTES_PER_TOKEN)


def text_tokens(text: str) -> int:
    return math.ceil(len(text.encode("utf-8")) / BYTES_PER_TOKEN)


def usage_of(answer: Mapping[str, Any]) -> tuple[int, int] | None:
    """`(sent, received)` as the endpoint counted them: OpenAI's `prompt_tokens`/`completion_tokens`,
    or `input_tokens`/`output_tokens`; None when the answer carries no such count."""
    usage = answer.get("usage")
    if not isinstance(usage, dict):
        return None
    for sent, received in (("prompt_tokens", "completion_tokens"), ("input_tokens", "output_tokens")):
        a, b = usage.get(sent), usage.get(received)
        counts = [n for n in (a, b) if isinstance(n, int) and not isinstance(n, bool) and n >= 0]
        if len(counts) == 2:
            return counts[0], counts[1]
    return None


def usd(amount: float) -> str:
    """`50.00 USD`, `1.0005 USD`, `0.0412 USD`: two places at least, six at most, no trailing zeros
    past the second."""
    whole, _, cents = f"{amount:.6f}".partition(".")
    cents = cents.rstrip("0").ljust(2, "0")
    return f"{whole}.{cents} USD"


@dataclass
class Meter:
    """One run's count and its ceiling (`model_client.METER` while the run is on)."""

    root: Path
    command: str
    ceiling: float | None
    settings: Settings
    dry_run: bool = False
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    estimated: bool = False  # some count is the meter's estimate, not the endpoint's
    cost: float = 0.0
    held: int = 0  # calls the ceiling stopped, nothing sent
    planned: int = 0  # calls a dry run counted, nothing sent
    planned_in: int = 0
    planned_out: int = 0
    planned_cost: float = 0.0
    unpriced: set[str] = field(default_factory=set)  # dry run: models with no price
    models: set[str] = field(default_factory=set)
    reason: str = ""  # why the first held call was held
    refused: str = ""  # why the run sent nothing, in a few plain words (a model with no price)
    week_spent: float = 0.0  # what the runs of the 7 days before this one spent
    week_from: datetime | None = None  # when the oldest of those runs was

    @property
    def week_ceiling(self) -> float | None:
        return self.settings.week_ceiling

    @property
    def week_left(self) -> float | None:
        if self.week_ceiling is None:
            return None
        return max(self.week_ceiling - self.week_spent - self.cost, 0.0)

    @property
    def stopped(self) -> bool:
        return self.held > 0

    @property
    def left(self) -> float | None:
        return None if self.ceiling is None else max(self.ceiling - self.cost, 0.0)

    def price(self, model: str) -> Price | None:
        return self.settings.prices.get(model)

    def allow(self, model: str) -> None:
        """The model may be called: it has a price. `ModelError` naming the file when it has none; a
        dry run counts it anyway and says the cost is unknown."""
        if self.price(model) is not None:
            return
        if self.dry_run:
            self.unpriced.add(model)
            return
        self.refused = no_price_words(model)
        raise ModelError(
            f"the model {model!r} has no price in {path(self.root)}, so what it costs cannot be held"
            f" under a ceiling; add it under {PRICES!r} as {{{INPUT!r}: n, {OUTPUT!r}: n}} (US dollars"
            " per million tokens; 0 for a local model)"
        )

    def before(self, endpoint: Endpoint, messages: Sequence[Mapping[str, str]]) -> None:
        """Ask before a call: `NotSent` in a dry run (counted), `CeilingReached` when the run stopped
        or the call's estimate would take it past the ceiling (nothing sent, the run stops)."""
        self.allow(endpoint.model)
        sent, reply = tokens_of(messages), self.settings.reply_tokens
        price = self.price(endpoint.model)
        estimate = price.cost(sent, reply) if price is not None else 0.0
        if self.dry_run:
            self.planned += 1
            self.planned_in += sent
            self.planned_out += reply
            self.planned_cost += estimate
            self.models.add(endpoint.model)
            raise NotSent(f"{NOT_SENT}: about {sent:,} tokens out, {reply:,} back, about {usd(estimate)}")
        assert self.ceiling is not None  # `run` refuses a real run without one
        over_run = self.cost + estimate > self.ceiling
        week = self.week_ceiling
        over_week = week is not None and self.week_spent + self.cost + estimate > week
        if self.stopped or over_run or over_week:
            if over_run or week is None:
                which, left = f"{HELD} of {usd(self.ceiling)}", self.left or 0.0
            else:
                which, left = f"{HELD} of {usd(week)} in 7 days", self.week_left or 0.0
            said = (
                f"{which}: this call is estimated at {usd(estimate)} and {usd(left)} is left;"
                " nothing was sent"
            )
            if not self.stopped:
                self.reason = said.removeprefix(HELD).lstrip()
            self.held += 1
            raise CeilingReached(said)

    def after(
        self, endpoint: Endpoint, messages: Sequence[Mapping[str, str]], answer: Mapping[str, Any]
    ) -> None:
        """Count a call that came back: the endpoint's own `usage`, else the estimate."""
        counted = usage_of(answer)
        if counted is None:
            self.estimated = True
            try:
                text = model_client.content_of(answer)
            except ModelError:
                text = ""
            counted = (tokens_of(messages), text_tokens(text))
        price = self.price(endpoint.model)
        self.calls += 1
        self.tokens_in += counted[0]
        self.tokens_out += counted[1]
        self.models.add(endpoint.model)
        if price is not None:
            self.cost += price.cost(*counted)

    # -- what the run says --------------------------------------------------------------------------------

    def summary(self) -> str:
        """One line: what the run spent against its ceiling."""
        if self.dry_run:
            return self.estimate()
        mark = "about " if self.estimated else ""
        said = (
            f"spent: {self.calls} call{'s' if self.calls != 1 else ''}, {self.tokens_in:,} tokens out,"
            f" {self.tokens_out:,} back, {mark}{usd(self.cost)}"
        )
        if self.ceiling is not None:
            said += f" of a {usd(self.ceiling)} ceiling"
            if self.cost > self.ceiling:
                said += f", over by {usd(self.cost - self.ceiling)} (a reply longer than {REPLY!r})"
        return said

    def estimate(self) -> str:
        """The dry run's line: calls, tokens and cost, and that nothing was sent."""
        n = self.planned
        said = (
            f"dry run: {n} call{'s' if n != 1 else ''} would be made, about {self.planned_in:,} tokens out"
            f" and {self.planned_out:,} back ({REPLY!r} {self.settings.reply_tokens:,} a reply)"
        )
        if self.unpriced:
            said += f"; cost unknown: no price for {', '.join(sorted(self.unpriced))} in {path(self.root)}"
        else:
            said += f", about {usd(self.planned_cost)}"
        if self.ceiling is None:
            said += f"; no ceiling set ({CEILING!r} in {SPEND_FILE.as_posix()}, or --ceiling USD)"
        else:
            fits = "within" if self.planned_cost <= self.ceiling else "over"
            said += f"; {fits} the {usd(self.ceiling)} ceiling"
        if self.week_ceiling is not None:
            left = max(self.week_ceiling - self.week_spent, 0.0)
            fits = "within" if self.planned_cost <= left else "over"
            said += f"; {fits} the {usd(left)} left of {usd(self.week_ceiling)} in 7 days"
        if self.models:
            said += f"; model {', '.join(sorted(self.models))}"
        return said + "; nothing was sent"

    def stop_text(self, again: str) -> list[str]:
        """What a run the ceiling stopped prints: what was spent, what was left undone, the command."""
        n = self.held
        return [
            f"stopped at the ceiling {self.reason}",
            self.summary(),
            f"left: {n} call{'s' if n != 1 else ''} not sent; what was done is kept",
            f"to continue: {again}",
        ]

    def record(self, at: datetime | None = None) -> dict[str, Any]:
        """The run's count line for `state/spend.jsonl`."""
        out: dict[str, Any] = {
            "at": (at or datetime.now(UTC)).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "command": self.command,
            "models": sorted(self.models),
            "calls": self.calls,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "estimated": self.estimated,
            "cost_usd": round(self.cost, 6),
            "ceiling_usd": self.ceiling,
            "held": self.held,
        }
        if self.ceiling is not None and self.cost > self.ceiling:
            out["over_usd"] = round(self.cost - self.ceiling, 6)
        if self.week_ceiling is not None:
            out[WEEK_CEILING] = self.week_ceiling
        if self.refused:
            out["refused"] = self.refused
        elif self.held:
            out["stopped"] = self.reason
        return out


def append_log(root: Path, line: Mapping[str, Any]) -> None:
    where = log_path(root)
    where.parent.mkdir(parents=True, exist_ok=True)
    with where.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")


def refusal(command: str, why: str, at: datetime | None = None) -> dict[str, Any]:
    """The count line of a run refused before it sent anything."""
    return {
        "at": (at or datetime.now(UTC)).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "command": command,
        "models": [],
        "calls": 0,
        "tokens_in": 0,
        "tokens_out": 0,
        "estimated": False,
        "cost_usd": 0.0,
        "ceiling_usd": None,
        "held": 0,
        "refused": why,
    }


def _at(line: Mapping[str, Any]) -> datetime:
    at = datetime.fromisoformat(str(line["at"]).replace("Z", "+00:00"))
    return at if at.tzinfo is not None else at.replace(tzinfo=UTC)


def week_reached(root: Path, settings: Settings, spent_now: float, oldest: datetime | None) -> str:
    assert settings.week_ceiling is not None
    frees = ""
    if oldest is not None:
        first = oldest + timedelta(days=WEEK_DAYS)
        frees = f"; it frees up as runs pass 7 days, the first on {first:%Y-%m-%d %H:%M} UTC"
    return (
        f"the 7-day ceiling is reached: {usd(spent_now)} spent in the last 7 days of"
        f" {usd(settings.week_ceiling)} ({WEEK_CEILING!r} in {path(root)}){frees}; nothing was sent"
    )


@contextmanager
def run(
    root: Path,
    command: str,
    ceiling: float | None = None,
    dry_run: bool = False,
    now: datetime | None = None,
) -> Iterator[Meter]:
    """The meter of one run, on for the duration of the block. `ceiling` (the command's `--ceiling`)
    wins over the file's; a real run with neither is `SpendError` before anything is read, and so is a
    run that finds the 7-day ceiling reached. The file is written with its defaults when there is none.
    The run's count is appended to `state/spend.jsonl` at the end when it sent anything, was stopped or
    was refused (a refusal before the block, a model with no price inside it); a dry run appends
    nothing."""
    if ceiling is not None and not (_amount(ceiling) and ceiling > 0):
        raise SpendError("--ceiling is US dollars for this run, a number above 0")
    now = now or datetime.now(UTC)
    try:
        write_default(root)
        settings = read(root)
        limit = ceiling if ceiling is not None else settings.ceiling
        if limit is None and not dry_run:
            raise SpendError(no_ceiling(root), NO_CEILING)
        lines, _bad = history(root)
        window = [line for line in lines if now - timedelta(days=WEEK_DAYS) <= _at(line) <= now]
        week_spent = sum(float(line["cost_usd"]) for line in window)
        oldest = min((_at(line) for line in window if float(line["cost_usd"]) > 0), default=None)
        if settings.week_ceiling is not None and week_spent >= settings.week_ceiling and not dry_run:
            raise SpendError(
                week_reached(root, settings, week_spent, oldest),
                f"the 7-day ceiling of {usd(settings.week_ceiling)} is reached",
            )
    except SpendError as e:
        if not dry_run:
            append_log(root, refusal(command, e.why or str(e), now))
        raise
    meter = Meter(root, command, limit, settings, dry_run, week_spent=week_spent, week_from=oldest)
    token = model_client.METER.set(meter)
    try:
        yield meter
    finally:
        model_client.METER.reset(token)
        if not dry_run and (meter.calls or meter.held or meter.refused):
            append_log(root, meter.record())


# -- what was spent ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Spent:
    days: int
    runs: int
    calls: int
    cost: float
    by_command: dict[str, float]
    estimated: bool


def history(root: Path) -> tuple[list[dict[str, Any]], int]:
    """The count lines of `state/spend.jsonl`, and how many lines were not one (skipped, counted)."""
    where = log_path(root)
    if not where.exists():
        return [], 0
    found: list[dict[str, Any]] = []
    bad = 0
    for raw in where.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        try:
            line = json.loads(raw)
            datetime.fromisoformat(str(line["at"]).replace("Z", "+00:00"))
            float(line["cost_usd"])
            int(line["calls"])
        except (ValueError, KeyError, TypeError):
            bad += 1
            continue
        found.append(line)
    return found, bad


def spent(lines: Sequence[Mapping[str, Any]], now: datetime, days: int) -> Spent:
    """The runs of the last `days` days before `now`, summed, and by command."""
    since = now - timedelta(days=days)
    by: dict[str, float] = {}
    runs = calls = 0
    cost = 0.0
    estimated = False
    for line in lines:
        at = _at(line)
        if at < since or at > now or (line.get("refused") and not int(line["calls"])):
            continue
        runs += 1
        calls += int(line["calls"])
        amount = float(line["cost_usd"])
        cost += amount
        command = str(line.get("command") or "?")
        by[command] = by.get(command, 0.0) + amount
        estimated = estimated or bool(line.get("estimated"))
    return Spent(days, runs, calls, cost, by, estimated)


def spent_text(found: Spent) -> str:
    """`last 7 days: 3 runs, 41 calls, about 0.8400 USD (dream --catch-up 0.8000 USD, …)`."""
    if not found.runs:
        return f"last {found.days} days: nothing spent"
    mark = "about " if found.estimated else ""
    parts = ", ".join(f"{c} {usd(v)}" for c, v in sorted(found.by_command.items(), key=lambda kv: -kv[1]))
    return (
        f"last {found.days} days: {found.runs} run{'s' if found.runs != 1 else ''},"
        f" {found.calls} call{'s' if found.calls != 1 else ''}, {mark}{usd(found.cost)} ({parts})"
    )


def morning_refusal(lines: Sequence[Mapping[str, Any]], now: datetime, hours: int = 24) -> str | None:
    """The one sentence Today shows when the last `dream --catch-up` of the last `hours` was refused or
    stopped at a ceiling; None when it ran, or did not run in that time. Plain words, nothing of the
    record: the reason the run gave and where to put it right."""
    found = [line for line in lines if line.get("command") == CATCH_UP and _at(line) <= now]
    if not found:
        return None
    last = max(found, key=_at)
    if _at(last) < now - timedelta(hours=hours):
        return None
    when = f"{_at(last):%Y-%m-%d %H:%M} UTC"
    if last.get("refused"):
        return (
            f"The morning's dream did not run ({when}): {last['refused']}. Set it in"
            f" {SPEND_FILE.as_posix()}; `logbook doctor` says what is missing."
        )
    if int(last.get("held") or 0):
        n = int(last["held"])
        return (
            f"The morning's dream stopped at a ceiling ({when}): {n} call{'s' if n != 1 else ''} not sent."
            " `logbook dream --catch-up` goes on."
        )
    return None


def models_named(policy_data: Mapping[str, Any], env: Mapping[str, str]) -> dict[str, str]:
    """The models a run may call, by where they are named: the `model` of the `dream`,
    `relationship` and `promise_judge` entries of `policy/crossing.json`, and `LOGBOOK_DREAM_MODEL`
    where no entry names one (an entry's model wins over the variable, `model_client.from_env`)."""
    found: dict[str, str] = {}
    entries = [
        key for key in ("dream", "relationship", "promise_judge") if isinstance(policy_data.get(key), Mapping)
    ]
    variable = (env.get(model_client.MODEL_ENV) or "").strip()
    for key in entries:
        model = policy_data[key].get("model")
        if isinstance(model, str) and model.strip():
            found.setdefault(model.strip(), f"the {key!r} entry of policy/crossing.json")
        elif variable:
            found.setdefault(variable, model_client.MODEL_ENV)
    return found
