"""`logbook derive descriptions moments`: a local vision model looks at a few photos of every photo
moment of the record and writes one derived note for each: what is in them, in plain sentences, the
visible things, and the words it could read (a sign, a menu, a poster).

It covers every day there are photos of, newest first, unless `since` or `until` say otherwise. The cut,
the photos looked at and the shape of the line are `logbook.contrib.photo_moments`'s. For each moment one
`note/v1` line (RFC 0010), `source` `photo-moment`, tier 2, `at` its first photo's:

- `raw_id` is the first photo line's id and a digest of all of them, so the same photos are described
  once however often the command runs;
- `text` opens with how many photos and that a machine saw them, since a reader that knows nothing of
  this profile prints the first line; then `Visible: …` and `Words: …`, so `search` finds both;
- `extra` is `{derived: true, engine, model, prompt, moment: {photos, count, until, looked}, seen, things,
  words}`; `supersedes` names the note of the same photos before others joined them.

**Only what is new or changed.** A moment whose photos are the ones a standing note names is done. One that
grew (a photo that synced late) is looked at again and its note superseded. One whose note the owner
retracted stays without, also when it grows: a no is kept.

**What the model is told**: the pixels and a fixed prompt. No file name, date, place or face. It may name
nobody and guess no place; words it can read are copied under `words`, never made a claim of where or who.
A word of a face's name the library put on the photos refuses the answer, as `describe keepers` does, and
drops the words that carry it. Words that look like a number of an account, a card, a phone, an address on
the web or a mail address are dropped (`readable`).

**Where the pixels are.** The photo's own file in the record's store, its preview there (RFC 0049), else a
folder given with `--photos`. A moment none of whose photos is here is counted and left for a later run.

**The record stays free.** A run over every year takes days, so no line waits for the run and no lock is
held while the model looks: each moment is appended by itself, another command writes in between, and a
run that stops keeps what it did. Nothing leaves the machine (`describe`'s engine, offline)."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ..contrib import day_photos, photo_moments
from ..contrib.journey_photos import Shot, shots
from ..core import attachments, day_start, previews, stopping
from ..core.chain import Line, is_sealed
from ..core.store import Logbook
from . import describe, transcribe

PROMPT_NAME = "photo-moment/1"  # kept under `extra.prompt`: which wording the model answered
MAX_WORDS = 6  # phrases it could read, at most
WORDS_LONG = 8  # words of one phrase, at most
READ = "Words: "
NO_PIXELS = "skipped_no_pixels"
REFUSED = "skipped_retracted"
PHRASES = {
    NO_PIXELS: "without a photo on this machine (import attachments immich-previews, or --photos DIR)",
    REFUSED: "whose note you retracted",
}
PROMPT = (
    "Describe this photograph for a private diary. Answer with one JSON object and nothing else: "
    '{"description": one factual sentence saying what is in the picture; for food say each dish you can '
    'see, "things": a list of the visible things, each a short lowercase noun phrase, "words": a list of '
    "the words you can read in the picture on a sign, a menu, a poster or a label, each copied exactly as "
    "written, an empty list when there are none}. Never name or identify a person: write "
    '"a person", "two people", "a child". Never guess where the picture was taken: no place, city, '
    "country or landmark in the description. Describe only what is visible; do not interpret."
)
PRIVATE = re.compile(r"\d[\d\s./-]{4,}\d|@|://|www\.|\b[A-Z]{2}\d{2}\s?[A-Z0-9]{4}", re.IGNORECASE)


@dataclass(frozen=True)
class Look:
    """One photo to look at: the photo, and where its pixels are (a file of the store by its digest, or
    a path in a folder the owner named)."""

    shot: Shot
    sha256: str | None
    path: Path | None


@dataclass(frozen=True)
class Todo:
    """A moment to describe."""

    shots: tuple[Shot, ...]
    looks: tuple[Look, ...]
    supersedes: str | None

    @property
    def ids(self) -> list[str]:
        return photo_moments.ids_of(self.shots)


@dataclass(frozen=True)
class Seen:
    """What the model saw in a moment, its looks together."""

    sentences: list[str]
    things: list[str]
    words: list[str]


@dataclass
class Report:
    """What one run did, or a dry run would."""

    dry_run: bool
    engine: str | None
    model: str | None
    since: str | None = None
    until: str | None = None
    photos: int = 0  # the photos in all moments of the days, each once
    moments: int = 0
    already: int = 0
    found: int = 0  # moments to describe
    looks: int = 0  # photos the model has to look at for them
    written: int = 0
    again: int = 0  # of the written, the ones that took an earlier note's place
    unparsed: int = 0
    counts: dict[str, int] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "since": self.since,
            "until": self.until,
            "dry_run": self.dry_run,
            "engine": self.engine,
            "model": self.model,
            "photos": self.photos,
            "moments": self.moments,
            "already": self.already,
            "found": self.found,
            "looks": self.looks,
            "written": self.written,
            "again": self.again,
            "unparsed": self.unparsed,
            "skipped": dict(self.counts),
        }


# -- what is pending ---------------------------------------------------------------------------------------


def months(lb: Logbook, since: str | None, until: str | None) -> list[tuple[str, str]]:
    """The calendar months the record has photos in, each as its first and last day, newest first, cut to
    `since` and `until`: a run reads one at a time, so a record of a million photos is never in memory."""
    with lb.index() as idx:
        span = idx.span(day_photos.KIND)
    if span is None:
        return []
    first, last = max(span[0], since or span[0]), min(span[1], until or span[1])
    out: list[tuple[str, str]] = []
    if first > last:
        return out
    end = date.fromisoformat(last)
    while end.isoformat() >= first:
        start = end.replace(day=1)
        out.append((max(start.isoformat(), first), end.isoformat()))
        end = start - timedelta(days=1)
    return out


def pending(lb: Logbook, first: str, last: str, roots: describe.Roots, report: Report) -> list[Todo]:
    """The moments of the days `first` to `last` to describe, newest first; `report` counts the rest."""
    days = day_start.of(lb.meta)
    with lb.index() as idx:
        retracted = idx.retracted()
        gone = {*retracted, *idx.superseded(day_photos.KIND)}
        lines = [
            line
            for line in idx.by_kind(day_photos.KIND, first, last)
            if str(line["id"]) not in gone and not is_sealed(line)
        ]
        by_id = {str(line["id"]): line for line in lines}
        beside = previews.by_photo(idx.by_kind(previews.KIND, first, last), by_id, retracted)
        notes = [x for x in idx.by_kind(photo_moments.KIND, first, last) if photo_moments.is_moment(x)]
    standing = photo_moments.standing(notes, retracted)
    of_photo = {i: line for line in standing for i in photo_moments.photos_of(line)}
    refused = {i for x in notes if str(x["id"]) in retracted for i in photo_moments.photos_of(x)}
    where = {i: found for i, line in by_id.items() if (found := locate(lb, line, beside, roots)) is not None}
    out: list[Todo] = []
    for moment in photo_moments.cut(shots(lines, days, where)):
        report.moments += 1
        report.photos += len(moment)
        ids = photo_moments.ids_of(moment)
        before = [of_photo[i] for i in ids if i in of_photo]
        if before and all(set(photo_moments.photos_of(b)) == set(ids) for b in before):
            report.already += 1
            continue
        if any(i in refused for i in ids):
            _count(report.counts, REFUSED)
            continue
        looks = [
            Look(shot, *next(where[i] for i in shot.ids if i in where))
            for shot in photo_moments.looks(moment, where)
        ]
        if not looks:
            _count(report.counts, NO_PIXELS)
            continue
        report.found += 1
        report.looks += len(looks)
        out.append(Todo(tuple(moment), tuple(looks), str(before[-1]["id"]) if before else None))
    out.reverse()
    return out


def locate(
    lb: Logbook, photo: Line, beside: Mapping[str, Line], roots: describe.Roots
) -> tuple[str | None, Path | None] | None:
    """Where a photo's pixels are: a file of the record's store, the photo's own or its preview's, by its
    digest; else a file under the folders given; None when nowhere."""
    held = day_photos.stored(lb, photo, beside)
    if held is not None:
        return held.sha256, None
    own = describe.stored(lb, photo.get("payload") or {})  # a type no browser draws, a HEIC, is still seen
    if own is not None:
        return own.name, None
    found = roots.find(photo.get("payload") or {})
    return None if found is None else (None, found)


@contextlib.contextmanager
def _file(lb: Logbook, look: Look) -> Iterator[Path]:
    """The photo's file for the engine to open; a sealed one's plaintext, removed after."""
    if look.sha256 is None:
        assert look.path is not None  # a `Look` has one or the other
        yield look.path
        return
    with attachments.opened(lb.root, look.sha256, lb.identities) as path:
        yield path


# -- the answers ---------------------------------------------------------------------------------------------


def seen_of(answers: Sequence[str], faces: Sequence[str]) -> Seen | None:
    """A moment's answers together, each sentence, thing and phrase once, in order; None when no answer
    holds a description that may be kept (`describe.description_of`)."""
    sentences: list[str] = []
    things: list[str] = []
    words: list[str] = []
    for answer in answers:
        found = describe.description_of(answer, faces)
        if found is None:
            continue
        if found.text not in sentences:
            sentences.append(found.text)
        things += [t for t in found.things if t not in things]
        words += [w for w in readable((describe.parse(answer) or {}).get("words"), faces) if w not in words]
    if not sentences:
        return None
    return Seen(sentences, things[: describe.MAX_THINGS], words[:MAX_WORDS])


def readable(found: object, faces: Sequence[str]) -> list[str]:
    """The words a model read, as they may be kept: short phrases, none with a face's name the library
    knows, none that looks like a number to pay, to call or to write to (`PRIVATE`)."""
    out: list[str] = []
    for phrase in found if isinstance(found, list) else []:
        if not isinstance(phrase, str):
            continue
        said = " ".join(phrase.split())
        if not said or len(said.split()) > WORDS_LONG or PRIVATE.search(said) or said in out:
            continue
        if not describe.names_a_face(said, faces):
            out.append(said)
    return out


def text_of(count: int, seen: Seen) -> str:
    """The note's text: its first line says how many photos and whose words these are."""
    photos = "1 photo, as a machine saw it" if count == 1 else f"{count} photos, as a machine saw them"
    lines = [f"{photos}: {' '.join(_stopped(s) for s in seen.sentences)}"]
    if seen.things:
        lines.append(f"{describe.VISIBLE}{', '.join(seen.things)}")
    if seen.words:
        lines.append(f"{READ}{' / '.join(seen.words)}")
    return "\n".join(lines)


def _stopped(sentence: str) -> str:
    return sentence if sentence.endswith((".", "!", "?")) else f"{sentence}."


def draft(todo: Todo, seen: Seen, engine: describe.Engine) -> dict[str, Any]:
    """One note/v1 draft for a moment."""
    first, last = todo.shots[0], todo.shots[-1]
    ids = todo.ids
    about: dict[str, Any] = {
        "photos": ids,
        "count": len(todo.shots),
        "looked": [look.shot.id for look in todo.looks],
    }
    if last.at != first.at:
        about["until"] = last.at
    payload: dict[str, Any] = {
        "schema": photo_moments.SCHEMA,
        "raw_id": photo_moments.raw_id_of(ids),
        "text": text_of(len(todo.shots), seen),
        "extra": {
            "derived": True,
            "engine": engine.name,
            "model": engine.model,
            "prompt": PROMPT_NAME,
            "moment": about,
            "seen": seen.sentences,
            "things": seen.things,
            "words": seen.words,
        },
    }
    if todo.supersedes is not None:
        payload["supersedes"] = todo.supersedes
    return {
        "at": first.at,
        "end": None,
        "tz": first.lines[0].get("tz"),
        "source": photo_moments.SOURCE,
        "kind": photo_moments.KIND,
        "tier": photo_moments.TIER,
        "payload": payload,
    }


# -- the run -------------------------------------------------------------------------------------------------


def run(
    lb: Logbook,
    engine: describe.Engine | None,
    *,
    since: str | None = None,
    until: str | None = None,
    limit: int | None = None,
    fetch_model: bool = False,
    roots: describe.Roots | None = None,
    dry_run: bool = False,
    progress: Callable[[str], None] | None = None,
) -> Report:
    """Describe the photo moments of every day, or of the local days `since` to `until`, newest first, at
    most `limit` this run. `dry_run` counts and writes nothing, and needs no engine."""
    report = Report(
        dry_run, None if engine is None else engine.name, None if engine is None else engine.model
    )
    report.since, report.until = since, until
    folders = roots or describe.Roots([])
    if dry_run:
        for first, last in months(lb, since, until):
            pending(lb, first, last, folders, report)
        return report
    if engine is None:
        raise describe.EngineMissing(f"no vision engine; install {describe.EXTRA}")
    if not engine.ready():
        if not fetch_model:
            raise describe.ModelMissing(
                f"model {engine.model!r} is not on this machine; run once with --fetch-model to download it"
                " (the only time this command uses the network)"
            )
        engine.fetch()
    zone = ZoneInfo(str(lb.meta["timezone"]))
    tried = 0
    with transcribe.offline():
        for first, last in months(lb, since, until):
            for todo in pending(lb, first, last, folders, report):
                if limit is not None and tried >= limit:
                    return report
                stopping.check()
                tried += 1
                said = _describe(lb, engine, todo, report)
                if progress is not None:
                    progress(f"  {tried}  {describe._clock(todo.shots[0].at, zone)}  {said}")
    return report


def _describe(lb: Logbook, engine: describe.Engine, todo: Todo, report: Report) -> str:
    """Look at one moment and append its note; what to say of it, never an answer that was refused."""
    faces = [name for shot in todo.shots for line in shot.lines for name in describe.faces_of(line)]
    answers = []
    for look in todo.looks:
        with _file(lb, look) as path:
            answers.append(engine.describe(path, PROMPT))
    seen = seen_of(answers, faces)
    if seen is None:
        report.unparsed += 1
        return "no description in the answer"
    written = lb.append_many([draft(todo, seen, engine)])
    report.written += written
    if written and todo.supersedes is not None:
        report.again += 1
    text = seen.sentences[0]
    return text if len(text) <= 70 else text[:69].rstrip() + "…"


def summary(report: Report) -> str:
    """The closing lines of the command."""
    many = describe._plural
    whole = f"{many(report.photos, 'photo')} in {many(report.moments, 'moment')}"
    already = f", {report.already:,} described already" if report.already else ""
    if report.dry_run:
        head = (
            f"dry run: {whole}{already}; {many(report.found, 'moment')} would be described from"
            f" {many(report.looks, 'photo')}; nothing written"
        )
    else:
        head = f"described {many(report.written, 'moment')} with {report.engine} ({report.model}){already}"
        if report.again:
            head += f"; {report.again:,} again, since photos joined them"
    lines = [head]
    if report.unparsed:
        lines.append(f"  {many(report.unparsed, 'answer')} could not be read; tried again next run")
    lines += [f"  {n:,} {PHRASES[key]}" for key, n in report.counts.items() if n]
    return "\n".join(lines)


def _count(counts: dict[str, int], key: str) -> None:
    counts[key] = counts.get(key, 0) + 1
