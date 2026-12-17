"""`logbook promises --judge`: a local instruct model reads each candidate the rules found and says
whether it is a commitment, by whom, to whom, what, by when and how sure it is.

The rules (`logbook.contrib.promises`) over-propose by design: on a real record most of their candidates
are conversational ("I'll have a look", "we'll see"). The judge is a second pass over the same
candidates, never a new extractor: it adds a `Judgement` to a proposal and changes neither the
proposal, its id nor what `promises done` writes. Each candidate is shown with the two sentences
either side of it, its speaker as the report names them, the day, the title and the names the
record resolves in that line, and answers one JSON object at temperature 0.

**The local engine sends nothing anywhere.** It is `mlx-lm` on Apple silicon, an optional extra
(`openlogbook[judge]`) imported only when `--judge` runs, with a small 4-bit instruct model
(`DEFAULT_MODEL`; `--model` names another). While it runs the Hugging Face hub is told it is
offline (`transcribe.offline`), so no socket is opened for any reason; a model not on the machine
stops the command with the one flag that fetches it, `--fetch-model`, as `transcribe` has it.

**The endpoint engine** (`--engine endpoint`, `EndpointJudge`) is the owner's own model, at the
endpoint `dream` uses (`logbook.contrib.model_client`: `LOGBOOK_DREAM_ENDPOINT`, `LOGBOOK_DREAM_MODEL`),
through the gate of the `promise_judge` entry of `policy/crossing.json` (`policy.promise_judge_entry`)
and inside one spending meter (`logbook.contrib.spend`). The command reads the candidates a second
time through the entry's tiers (`promises.extract(admit=...)`): a candidate whose line is above
`max_tier` is never sent, and no name the record learned above it is in a prompt. What is sent is
the prompt above: the candidate, the two sentences either side, the day, the title and the names,
never the whole thread. A candidate held back is counted (`Judged.above_tier`) and left for the local
engine. The sampling is the endpoint's as the owner set it (`LOGBOOK_DREAM_TEMPERATURE`): a model that
takes no temperature is sent none.

A judgement is kept in the record, outside the chain, in `policy/promises-cache.json` keyed by the
candidate's id, with the engine and model that gave it (the endpoint's in
`policy/promises-cache.endpoint.json`, the same shape, so the two engines can be compared): a
candidate is judged once, however often the command runs and whatever model is set later. The
cache is written after every verdict, so an interrupted run keeps what it did. The chain is never
written here; only `promises done` appends."""

from __future__ import annotations

import importlib
import json
import os
import re
import sys
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from platform import machine
from typing import Any, Protocol

from ..contrib import model_client, spend
from ..contrib.promises import (
    ASKED,
    OWNER,
    PROMISE,
    THRESHOLD,
    UNKNOWN,
    Judgement,
    Proposal,
    Report,
    with_judgements,
)
from ..core.store import now_utc
from . import transcribe

DEFAULT_MODEL = "mlx-community/Qwen2.5-7B-Instruct-4bit"
EXTRA = "openlogbook[judge]"
CACHE_FILE = PurePosixPath("policy/promises-cache.json")  # record-relative, beside the other policy files
LOCAL = "local"  # `--engine local`: the MLX model on this machine
ENDPOINT = "endpoint"  # `--engine endpoint`: the owner's model, through the gate and the ceiling
ENGINES = (LOCAL, ENDPOINT)
CACHE_FILES = {LOCAL: CACHE_FILE, ENDPOINT: PurePosixPath("policy/promises-cache.endpoint.json")}
CACHE_VERSION = 1
MAX_TOKENS = 240
KIND_WORDS = {"transcript": "Transcript", "note": "Note", "mail": "Mail", "message": "Message"}
MARK = "> "  # the candidate's line in the prompt; every other context line starts with two spaces
KEYS = ("is_commitment", "by", "to", "what", "due", "confidence")

SYSTEM = (
    "You read one sentence from a personal record (a meeting transcript, a note, an email or a chat "
    "message the owner sent) and judge whether "
    "it is a real commitment: a specific thing a specific person said they will do, or must do, for "
    'someone. Conversational phrases are not commitments: "we\'ll see", "I\'ll have a look", '
    '"let me think", "I\'ll be honest", filler, hypotheticals, questions, and a sentence whose '
    "speaker is reporting what someone else will do.\n"
    "Answer with one JSON object and nothing else:\n"
    '{"is_commitment": true or false, "by": "owner" or a name from the list or "unknown", '
    '"to": "owner" or a name from the list or "unknown", "what": the commitment in one short line '
    'in the speaker\'s own words, "due": "YYYY-MM-DD" or null, "confidence": a number from 0 to 1}\n'
    '"owner" is the person whose record this is, shown as "you" in the context. A date is '
    "resolved against the day the sentence was said; when the words name no day, due is null. "
    'When unsure who, use "unknown".'
)


class EngineMissing(Exception):
    """No judge engine is installed."""


class ModelMissing(Exception):
    """The model is not on this machine and the run was not told to fetch it."""


class CacheError(Exception):
    """The cache file is not the documented shape."""


class Engine(Protocol):
    """A local instruct model: `answer` is its text for one chat, sampled at temperature 0."""

    name: str
    model: str

    def ready(self) -> bool: ...
    def fetch(self) -> None: ...
    def answer(self, messages: Sequence[Mapping[str, str]]) -> str: ...


@dataclass
class Judged:
    """What one `--judge` run did."""

    engine: str
    model: str
    candidates: int  # unjudged candidates when the run began (those the gate lets go, at the endpoint)
    judged: int = 0
    unparsed: int = 0  # answers with no whole verdict in them; not cached, tried again next run
    above_tier: int = 0  # unjudged candidates above the entry's max_tier: never sent, left for --engine local
    max_tier: int | None = None  # the endpoint's gate; None for the local engine
    withheld: int = 0  # unjudged candidates the gated reading lost otherwise (a voice known only above it)
    held: int = 0  # calls the ceiling stopped: nothing sent
    planned: int = 0  # calls a dry run counted: nothing sent

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "engine": self.engine,
            "model": self.model,
            "candidates": self.candidates,
            "judged": self.judged,
            "unparsed": self.unparsed,
        }
        if self.max_tier is not None:
            out |= {
                "max_tier": self.max_tier,
                "above_tier": self.above_tier,
                "withheld": self.withheld,
                "held": self.held,
            }
        return out


# -- the prompt ------------------------------------------------------------------------------------


def messages_of(p: Proposal, owner: str | None) -> list[dict[str, str]]:
    """The chat for one candidate: the system message above, and the candidate marked `> ` among
    the sentences around it, each with who said it, after the owner's name, the names the record
    resolves in the line, the day and the title."""
    who = p.speaker.display() if p.speaker is not None else "?"
    head = [
        f'Owner of the record: {owner or "unknown"} ("you" below).',
        "Names resolved in this conversation: " + (", ".join(p.names) if p.names else "none") + ".",
        KIND_WORDS.get(p.kind, "Note")
        + (f" “{p.title}”" if p.title else "")
        + (f", with {p.counterpart}" if p.counterpart else "")
        + f", said on {p.day}.",
        "",
        "Context, the candidate sentence marked with `>`:",
    ]
    context = [f"  {s.speaker}: {s.text}" for s in p.before]
    context.append(f"{MARK}{who}: {p.match.quote}")
    context += [f"  {s.speaker}: {s.text}" for s in p.after]
    tail = ["", "Judge the marked sentence. One JSON object, nothing else."]
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "\n".join(head + context + tail)},
    ]


def candidate_of(messages: Sequence[Mapping[str, str]]) -> str:
    """The marked line of a chat built by `messages_of`, without the mark (for tests and fakes)."""
    for line in messages[-1]["content"].splitlines():
        if line.startswith(MARK):
            return line[len(MARK) :]
    return ""


# -- the answer ------------------------------------------------------------------------------------

_OBJECT = re.compile(r"\{.*?\}", re.DOTALL)
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse(text: str) -> dict[str, Any] | None:
    """The first JSON object in a model's answer, fences and prose aside, or None."""
    for m in _OBJECT.finditer(text):
        try:
            data = json.loads(m.group(0))
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return None


def judgement_of(text: str, model: str, at: str, engine: str = "") -> Judgement | None:
    """The verdict in an answer, or None when any field is missing or not what it should be:
    `is_commitment` a boolean (or its word), `by` and `to` strings (`owner`, a name, `unknown`),
    `what` a string, `due` a `YYYY-MM-DD` day or null (an empty string is null), `confidence` a
    number in 0 to 1."""
    data = parse(text)
    if data is None or any(key not in data for key in KEYS):
        return None
    is_commitment = _bool(data["is_commitment"])
    confidence = _number(data["confidence"])
    by, to, what = data["by"], data["to"], data["what"]
    due = data["due"]
    if is_commitment is None or confidence is None or not 0 <= confidence <= 1:
        return None
    if not all(isinstance(v, str) for v in (by, to, what)):
        return None
    if due is not None and not isinstance(due, str):
        return None
    due = (due or "").strip() or None
    if due is not None:
        if not _DAY.match(due):
            return None
        try:
            date.fromisoformat(due)
        except ValueError:
            return None
    return Judgement(
        is_commitment,
        _who(by),
        _who(to),
        " ".join(str(what).split()),
        due,
        round(confidence, 3),
        model,
        at,
        engine,
    )


def _bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().casefold() in ("true", "false", "yes", "no"):
        return value.strip().casefold() in ("true", "yes")
    return None


def _number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _who(value: str) -> str:
    name = " ".join(value.split())
    if name.casefold() in ("owner", "you", "me", "the owner"):
        return OWNER
    return name if name and name.casefold() not in ("unknown", "none", "null", "?") else UNKNOWN


# -- the cache -------------------------------------------------------------------------------------


def cache_path(root: Path, engine: str = LOCAL) -> Path:
    """The engine's cache: `policy/promises-cache.json` for the local judge, `…cache.endpoint.json`
    for the owner's model."""
    return Path(root).joinpath(*CACHE_FILES[engine].parts)


def read_cache(root: Path, engine: str = LOCAL) -> dict[str, Judgement]:
    """candidate id → its judgement, from the engine's cache file; empty when there is no file;
    CacheError naming the file when it is not JSON or not the documented shape. An entry that is not
    a whole judgement is left out, never a traceback."""
    path = cache_path(root, engine)
    if not path.is_file():
        return {}
    shape = f'{path} must be {{"version": {CACHE_VERSION}, "judgements": {{"<id>": {{...}}}}}}'
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise CacheError(f"{path} is not JSON: {e}") from e
    if not isinstance(data, dict) or not isinstance(data.get("judgements"), dict):
        raise CacheError(shape)
    out: dict[str, Judgement] = {}
    for pid, entry in data["judgements"].items():
        if not isinstance(pid, str) or not isinstance(entry, dict):
            continue
        found = judgement_of(
            json.dumps(entry), str(entry.get("model") or ""), str(entry.get("judged_at") or ""),
            str(entry.get("engine") or ""),
        )  # fmt: skip
        if found is not None:
            out[pid] = found
    return out


def write_cache(root: Path, judgements: Mapping[str, Judgement], engine: str = LOCAL) -> Path:
    """The engine's whole cache, written once and atomically (a temp file beside it, then replaced),
    the ids sorted so two writes of the same verdicts are the same bytes."""
    path = cache_path(root, engine)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "version": CACHE_VERSION,
        "judgements": {pid: judgements[pid].to_json() for pid in sorted(judgements)},
    }
    text = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(text.encode("utf-8"))
    os.replace(temp, path)
    return path


# -- the run ---------------------------------------------------------------------------------------


def run(
    root: Path,
    report: Report,
    engine: Engine,
    *,
    limit: int | None = None,
    fetch_model: bool = False,
    progress: Callable[[str], None] | None = None,
    clock: Callable[[], str] = now_utc,
    cache: str = LOCAL,
    gated: Report | None = None,
    max_tier: int | None = None,
    above_lines: Collection[str] = (),
) -> Judged:
    """Judge every commitment of `report` that the engine's cache holds no verdict for (a request
    never), oldest first,
    at most `limit`; the cache is rewritten after each verdict. `progress` gets one line per
    candidate. Nothing is appended to the chain.

    With `gated` (the same candidates read through a crossing's tiers, `max_tier` its ceiling), only
    a candidate `gated` holds is judged, and its prompt is built from `gated`'s reading of it, so no
    line and no name above the ceiling is in it; the others are never sent, and are counted in
    `above_tier` when their line is one of `above_lines` (above the ceiling), else in `withheld` (the
    gated reading lost them another way, a speaker known only above the ceiling). Under a spending
    meter a call the ceiling holds is counted in `held` and one a dry run counts in `planned`;
    neither is sent, and the run goes on so the meter sees every call. Any other
    `model_client.ModelError` stops the run; what was judged before it is kept."""
    kept = read_cache(root, cache)
    # a request is never judged: the question is whether a sentence is a commitment (`Report.unjudged`)
    todo = [p for p in report.unjudged if p.id not in kept]
    allowed = None if gated is None else {p.id: p for p in gated.proposals}
    lost = [] if allowed is None else [p for p in todo if p.id not in allowed]
    above = sum(1 for p in lost if p.line in set(above_lines))
    if allowed is not None:
        todo = [allowed[p.id] for p in todo if p.id in allowed]
    judged = Judged(
        engine.name, engine.model, len(todo), above_tier=above, max_tier=max_tier, withheld=len(lost) - above
    )
    if limit is not None:
        todo = todo[: max(0, limit)]
    if not todo:
        return judged
    if not engine.ready():
        if not fetch_model:
            raise ModelMissing(
                f"model {engine.model!r} is not on this machine; run once with --fetch-model to download it"
                " (the only time this command uses the network)"
            )
        engine.fetch()
    owner = report.owner if gated is None else gated.owner
    total = len(todo)
    local = getattr(engine, "local", True)
    with transcribe.offline() if local else _nothing():
        for n, p in enumerate(todo, 1):
            try:
                text = engine.answer(messages_of(p, owner))
            except spend.NotSent:
                judged.planned += 1
                continue
            except spend.CeilingReached:
                judged.held += 1
                continue
            verdict = judgement_of(text, engine.model, clock(), engine.name)
            if verdict is None:
                judged.unparsed += 1
            else:
                kept[p.id] = verdict
                judged.judged += 1
                write_cache(root, kept, cache)
            if progress is not None:
                progress(f"  {n}/{total}  {_progress(p, verdict)}")
    return judged


@contextmanager
def _nothing() -> Iterator[None]:
    yield


def _progress(p: Proposal, verdict: Judgement | None) -> str:
    who = p.speaker.display() if p.speaker is not None else "?"
    quote = p.match.quote if len(p.match.quote) <= 60 else p.match.quote[:59].rstrip() + "…"
    if verdict is None:
        said = "no verdict in the answer"
    elif verdict.shows():
        said = f"commitment {verdict.confidence:g}"
    elif verdict.is_commitment:
        said = f"commitment {verdict.confidence:g}, below {THRESHOLD:g}"
    else:
        said = f"no {verdict.confidence:g}"
    return f"{who}  “{quote}”  {said}"


# -- the engine ------------------------------------------------------------------------------------


def detect(
    model: str = DEFAULT_MODEL,
    importer: Callable[[str], Any] = importlib.import_module,
    platform: tuple[str, str] | None = None,
) -> Engine:
    """The engine this machine has: `mlx-lm`, when it is installed; EngineMissing naming the extra
    and the platform when it is not."""
    try:
        module = importer(MlxLm.module)
    except ImportError:
        here = platform or (sys.platform, machine())
        where = "" if here == ("darwin", "arm64") else f"; this is {here[0]}/{here[1]}, not Apple silicon"
        raise EngineMissing(
            f"no judge engine is installed; install {EXTRA} (mlx-lm, which runs on Apple silicon only{where})"
        ) from None
    return MlxLm(model, module, importer)


class MlxLm:
    """Apple's MLX language-model runner: any instruct model the hub serves in MLX format, by its
    repository name; sampled greedily (temperature 0) for at most `MAX_TOKENS` tokens per answer."""

    name = "mlx-lm"
    module = "mlx_lm"

    def __init__(self, model: str, mlx: Any, importer: Callable[[str], Any]) -> None:
        self.model, self._mlx, self._import = model, mlx, importer
        self._loaded: tuple[Any, Any] | None = None

    def ready(self) -> bool:
        return transcribe.cached(self._import, self.model)

    def fetch(self) -> None:
        transcribe.download(self._import, self.model)

    def answer(self, messages: Sequence[Mapping[str, str]]) -> str:
        if self._loaded is None:
            self._loaded = self._mlx.load(self.model)
        model, tokenizer = self._loaded
        prompt = tokenizer.apply_chat_template(
            [dict(m) for m in messages], add_generation_prompt=True, tokenize=False
        )
        sampler = self._import("mlx_lm.sample_utils").make_sampler(temp=0.0)
        return str(
            self._mlx.generate(
                model, tokenizer, prompt=prompt, max_tokens=MAX_TOKENS, sampler=sampler, verbose=False
            )
        )


class EndpointJudge:
    """The owner's model at the endpoint `dream` uses (`model_client.complete`): every call asks the
    run's spending meter first. The endpoint is described by the environment and the policy entry's
    model (`model_client.from_env`), which also asks the meter whether the model has a price."""

    name = ENDPOINT
    local = False

    def __init__(self, endpoint: model_client.Endpoint) -> None:
        self.endpoint = endpoint
        self.model = endpoint.model

    def ready(self) -> bool:
        return True

    def fetch(self) -> None:  # nothing to fetch: the model is the endpoint's
        return None

    def answer(self, messages: Sequence[Mapping[str, str]]) -> str:
        return model_client.complete(self.endpoint, messages)


def merged(root: Path, first: str) -> dict[str, Judgement]:
    """Every judgement kept, the `first` engine's where both judged a candidate, the other's where
    only it did: what the report shows."""
    other = ENDPOINT if first == LOCAL else LOCAL
    return read_cache(root, other) | read_cache(root, first)


# -- how good it is ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Comparison:
    """Two engines on the same candidates: how many both judged, how many they agree on (whether it
    shows), and the ids where they do not, by which engine shows it."""

    both: int
    agree: int
    first_only: tuple[str, ...]  # the first engine shows it, the second sets it aside
    second_only: tuple[str, ...]

    @property
    def disagree(self) -> list[str]:
        return sorted([*self.first_only, *self.second_only])

    def to_json(self) -> dict[str, Any]:
        return {
            "both": self.both,
            "agree": self.agree,
            "disagree": self.disagree,
            "first_only": list(self.first_only),
            "second_only": list(self.second_only),
        }


def compare(report: Report, first: Mapping[str, Judgement], second: Mapping[str, Judgement]) -> Comparison:
    """Where two engines' verdicts on the report's candidates differ in what shows."""
    both = [p.id for p in report.proposals if p.id in first and p.id in second]
    first_only = tuple(i for i in both if first[i].shows() and not second[i].shows())
    second_only = tuple(i for i in both if second[i].shows() and not first[i].shows())
    return Comparison(len(both), len(both) - len(first_only) - len(second_only), first_only, second_only)


@dataclass(frozen=True)
class Score:
    """What the sections show against labelled answers: `shown` the candidates listed as the owner's
    promises and requests, `right` those that are labelled, `labelled` every labelled one."""

    shown: int
    right: int
    labelled: int

    @property
    def precision(self) -> float:
        return self.right / self.shown if self.shown else 0.0

    @property
    def recall(self) -> float:
        return self.right / self.labelled if self.labelled else 0.0

    def text(self) -> str:
        return f"{self.right} right of {self.shown} shown, {self.labelled} labelled"


def score(report: Report, judgements: Mapping[str, Judgement], truth: Collection[tuple[str, str]]) -> Score:
    """Precision and recall of the two sections, the report read with `judgements` (none: the rules
    alone), against `truth`, the labelled (line id, sentence) pairs."""
    read = with_judgements(report, judgements)
    shown = [p for p in read.proposals if p.role in (PROMISE, ASKED) and p.shows]
    right = sum(1 for p in shown if (p.line, p.match.quote) in truth)
    return Score(len(shown), right, len(truth))
