"""What is computed from the record and, for `infer`, `transcribe` and `describe`, written back as
derived lines: `derive`, `infer`, `transcribe`, `describe`."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Iterator, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from ..core import assets, flights, keepers, reading, stays
from ..core.day_start import DayStart
from ..core.export import parse_day
from ..core.store import Logbook, dedupe_key, retractions
from .common import EM_DASH, EN_DASH, Subparsers, _airports, _distance_text, _duration_text, _plural
from .skips import _report_skipped

if TYPE_CHECKING:
    from ..labs import describe, transcribe


def cmd_infer(a: argparse.Namespace) -> None:
    """`infer flights [--since DAY] [--until DAY] [--airports FILE] [--dry-run]`: flight/v1 lines
    (RFC 0013, evidence `inferred`) from the record's own calendar entries and location points,
    merged into the flights already standing; a re-run appends nothing new."""
    if a.what == "keepers":
        _infer_keepers(a)
        return
    if a.what != "flights":
        print(f"infer: flights or keepers can be inferred, not {a.what!r}", file=sys.stderr)
        sys.exit(2)
    for day in (a.since, a.until):
        if day is not None:
            try:
                parse_day(day)
            except ValueError as e:
                print(f"infer: {e}", file=sys.stderr)
                sys.exit(2)
    lb = Logbook.find()
    airports = _airports(a.airports)
    counts: dict[str, int] = {}
    drafts = flights.reconcile(lb, flights.infer(lb, airports, a.since, a.until, counts), counts, airports)
    already = 0

    def skipped(_draft: dict[str, Any]) -> None:
        nonlocal already
        already += 1

    if a.dry_run:
        found = list(drafts)
        with lb.index() as idx:  # what append_many would skip: the observations the record already holds
            already = len(idx.existing({key for d in found if (key := dedupe_key(d)) is not None}))
        written = len(found) - already
    else:
        written = lb.append_many(drafts, skipped=skipped)
    # A merged draft is written too, as the line that supersedes the flight it merged into: a line
    # the record gains but no new flight. The merges are told on a line of their own (`_report_skipped`).
    merges = counts.get("merged", 0) + counts.get("merged_in_run", 0)
    n = written - merges
    # every merge is a written line (`flights.reconcile`): fewer lines than merges is a counting bug,
    # told as one, never clamped into a count that looks right
    if n < 0:
        lines, merged = _plural(written, "line"), _plural(merges, "merge")
        print(
            f"derive flights: {lines} written but {merged} counted, a counting bug; the record is as written",
            file=sys.stderr,
        )
        sys.exit(1)
    entries_text = _plural(counts.pop("calendar_flights", 0), "calendar entry", "calendar entries")
    already_text = f" ({already} already in the record)" if already else ""
    if a.dry_run:
        would = f"{_plural(n, 'new flight')} from {entries_text} would be written"
        print(f"dry run: {would}{already_text}; nothing written")
    else:
        print(f"inferred {_plural(n, 'new flight')} from {entries_text}{already_text}")
    _report_skipped(counts)


# The default models `transcribe` and `describe` name in their help. The labs modules own them and are
# imported only when the command runs, so `--help` loads no model code; a test holds these copies to them.
TRANSCRIBE_DEFAULT_MODEL = "small"
DESCRIBE_DEFAULT_MODEL = "mlx-community/Qwen2-VL-2B-Instruct-4bit"
SPEAKERS_MODEL = "pyannote/speaker-diarization-3.1"  # `diarize.MODEL`
SPEAKERS_EXTRA = "openlogbook[speakers]"  # `diarize.EXTRA`


def cmd_transcribe(a: argparse.Namespace) -> None:
    """`transcribe voice-memos [--since DAY] [--model NAME] [--dry-run] [--fetch-model]
    [--no-speakers]`: a transcript/v1 line per standing voice memo whose audio is in the store,
    heard by a local engine (RFC 0004, RFC 0023); a re-run transcribes nothing twice. No engine is
    needed for a dry run. When the diarizer (the `speakers` extra) and its models are on this
    machine the same run separates the voices (RFC 0038 §2), else it ends with one sentence naming
    the extra or the fetch; `--fetch-model` fetches the Whisper model only, never a speaker model
    (`setup speakers --fetch-model` does that)."""
    from ..labs import diarize, transcribe

    if a.source != "voice-memos":
        print(f"transcribe: voice-memos can be transcribed, not {a.source!r}", file=sys.stderr)
        sys.exit(2)
    if a.since is not None:
        try:
            parse_day(a.since)
        except ValueError as e:
            print(f"transcribe: {e}", file=sys.stderr)
            sys.exit(2)
    lb = Logbook.find()
    engine: transcribe.Engine | None = None
    diarizer: diarize.Diarizer | None = None
    if not a.dry_run:
        # the diarizer only for a run that will hear a memo: finding one imports the engine (torch)
        if not a.no_speakers and transcribe.run(lb, None, since=a.since, dry_run=True).memos:
            diarizer = diarize.detect()
        try:
            engine = transcribe.detect(a.model, words=diarizer is not None)
        except transcribe.EngineMissing as e:
            print(f"transcribe: {e}", file=sys.stderr)
            sys.exit(2)
    try:
        report = transcribe.run(
            lb,
            engine,
            since=a.since,
            dry_run=a.dry_run,
            fetch_model=a.fetch_model,
            progress=print,
            diarizer=diarizer,
            separate=not a.no_speakers,
            # the pipeline's own embedding model, for the voiceprints of a record that keeps them (§5)
            embedder=diarize.embedder() if diarizer is not None and lb.recipients else None,
        )
    except (transcribe.ModelMissing, diarize.ModelsMissing) as e:
        print(f"transcribe: {e}", file=sys.stderr)
        sys.exit(2)
    print(transcribe.describe(report))


def cmd_speakers(a: argparse.Namespace) -> None:
    """`derive speakers [--since DAY] [--speakers N] [--dry-run]` (RFC 0038 §2.8): each standing
    transcript heard before voices were separated, whose recording's audio is in the store, heard
    again and separated, a new transcript/v1 line superseding the old one; what that costs (signed
    days, closed promises) said before anything is written. Nothing to do needs no engine; a dry run
    needs none either. Without the diarizer, exit 2 with one sentence: without the `speakers` extra
    it names the extra and then `setup speakers --fetch-model`, with it and without the models the
    fetch alone."""
    from ..labs import diarize, transcribe

    if a.since is not None:
        try:
            parse_day(a.since)
        except ValueError as e:
            print(f"derive speakers: {e}", file=sys.stderr)
            sys.exit(2)
    lb = Logbook.find()
    report = transcribe.unseparated(lb, since=a.since, dry_run=a.dry_run)
    if report.dry_run:
        for row in transcribe.found_rows(report, ZoneInfo(str(lb.meta["timezone"]))):
            print(row)
    if report.found:
        for said in transcribe.cost(report):
            print(said)
    if report.dry_run or not report.found:
        print(transcribe.describe_again(report))
        return
    calls = sum(1 for item in report.found if transcribe.channels_of(item.memo.line) is not None)
    if a.speakers and calls:
        print(
            f"--speakers {a.speakers} is for a room: {_plural(calls, 'recording')} of these keep a call's"
            " two sides apart and are heard a channel at a time, without it"
        )
    diarizer = diarize.detect()
    if diarizer is None and not diarize.installed():
        print(diarize.NOT_INSTALLED, file=sys.stderr)
        sys.exit(2)
    if diarizer is None:
        print(
            f"derive speakers: the diarizer and its models are not on this machine; {diarize.FETCH} fetches"
            " them, the one time anything uses the network",
            file=sys.stderr,
        )
        sys.exit(2)
    try:
        transcribe.rehear(
            lb,
            report,
            lambda model: transcribe.detect(model, words=True),
            diarizer,
            hint=a.speakers,
            progress=print,
            embedder=diarize.embedder() if lb.recipients else None,
        )
    except (transcribe.EngineMissing, transcribe.ModelMissing, diarize.ModelsMissing) as e:
        print(f"derive speakers: {e}", file=sys.stderr)
        sys.exit(2)
    print(transcribe.describe_again(report))


def speakers_arguments(sub: Subparsers) -> None:
    """`logbook setup speakers [--fetch-model] [--rebuild]` (RFC 0038 §2.9, §5.2): what separates
    voices on this machine, the one command that downloads its models, and the voiceprint registry
    made again from the record. Declared beside `derive speakers`."""
    s = sub.add_parser(
        "speakers",
        help="the diarizer that separates voices: what is on this machine; --fetch-model, the one download",
        description="what separates the voices of a recording on this machine (RFC 0038): the engine,"
        f" pyannote.audio ({SPEAKERS_EXTRA}; without it this command exits 2 and says so), and the"
        f" models {SPEAKERS_MODEL} reads, each here or not, and what the record holds; opens no"
        " connection. --fetch-model downloads those models into the Hugging Face cache, the one time"
        " anything here uses the network, with your access token read from HF_TOKEN for those requests"
        " only, never written and never printed. --rebuild makes the voiceprint registry, voiceprints.age,"
        " again from the record: the audio the transcripts name and the voices you named, sealed to the"
        " record's recipients; it opens no connection",
    )
    s.add_argument(
        "--fetch-model",
        action="store_true",
        help="download the diarization models (gated on Hugging Face: accept their conditions first);"
        " HF_TOKEN is read for these requests only",
    )
    s.add_argument(
        "--rebuild",
        action="store_true",
        help="make the voiceprint registry, voiceprints.age, again from the record (RFC 0038 §5.2); a"
        " record that names no recipients keeps none",
    )
    s.set_defaults(fn=cmd_setup_speakers)


def cmd_setup_speakers(a: argparse.Namespace) -> None:
    """`setup speakers`: the engine and each model, here or not, and what the record holds, the
    voiceprint registry included (no socket). `setup speakers --fetch-model`: the models fetched
    first (`diarize.fetch`), a refusal naming the page to accept their conditions on (exit 2), then
    the same. `setup speakers --rebuild`: the registry made again from the record with the pipeline's
    own embedding model (`voiceprints.update`, no socket), exit 2 with one sentence for a record that
    names no recipients (it keeps none) or a machine without the models. Without the `speakers`
    extra, exit 2 with the sentence that names it, before the hub is asked anything: the hub client
    comes with `openlogbook[transcribe]` too, and models nothing here could run are never fetched."""
    from ..core import voiceprints
    from ..labs import diarize

    if not diarize.installed():
        print(diarize.NOT_INSTALLED, file=sys.stderr)
        sys.exit(2)
    if a.fetch_model:
        switches = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
        offline = [name for name in switches if diarize._truthy(os.environ.get(name))]
        if offline:
            print(
                f"setup speakers: {' and '.join(offline)} set in this shell, so the hub would refuse;"
                " unset it for this one command",
                file=sys.stderr,
            )
            sys.exit(2)
        print(
            "fetching the speaker models into the Hugging Face cache, the one time anything here uses the"
            f" network ({diarize.TOKEN} is read for these requests and never kept):"
        )
        try:
            diarize.fetch(os.environ, progress=lambda repo: print(f"  {repo}"))
        except ImportError:
            print(
                f"setup speakers: the hub client is not installed; install {diarize.EXTRA}", file=sys.stderr
            )
            sys.exit(2)
        except (diarize.Refused, OSError) as e:
            print(f"setup speakers: {e}", file=sys.stderr)
            sys.exit(2)
    found = diarize.status()
    if a.rebuild:
        lb = Logbook.find()
        if not lb.recipients:
            print(
                "setup speakers: this record names no recipients, so it keeps no voiceprint registry on"
                " disk; the review hears the voices it compares for each run",
                file=sys.stderr,
            )
            sys.exit(2)
        if not found.ready:
            print(
                f"setup speakers: the speaker models are not on this machine; {diarize.FETCH}",
                file=sys.stderr,
            )
            sys.exit(2)
        print(f"making {voiceprints.FILE} again from the record:")
        try:
            summary = voiceprints.update(lb, diarize.embedder(), rebuild=True, progress=print)
        except voiceprints.PROBLEMS as e:
            print(f"setup speakers: {e}", file=sys.stderr)
            sys.exit(2)
        except diarize.ModelsMissing as e:
            print(f"setup speakers: {e}", file=sys.stderr)
            sys.exit(2)
        said = voiceprints.describe(summary)
        if said:
            print(said)
    for row in _speakers_rows(found):
        print(row)


def _speakers_rows(found: Any) -> Iterator[str]:
    """The engine, each model, what the record holds, the voiceprint registry, and what to do next."""
    from ..core import speakers
    from ..labs import diarize, transcribe

    if found.version is None:
        yield f"engine     pyannote.audio not installed; install {diarize.EXTRA}"
    else:
        yield f"engine     pyannote.audio {found.version}"
    for repo, here in found.models.items():
        yield f"model      {repo}  {'here' if here else 'not here'}"
    try:
        lb = Logbook.find()
    except FileNotFoundError:
        lb = None
    if lb is not None:
        again = transcribe.unseparated(lb)
        with lb.index() as idx:
            standing = [
                line for line in idx.by_kind(transcribe.TRANSCRIPT_KIND) if line["payload"].get("speakers")
            ]
        mine = [
            voice.seconds
            for line in standing
            for voice in speakers.voices(line["payload"])
            if voice.from_me and voice.seconds is not None
        ]
        said = f"voices separated in {_plural(again.already, 'transcript')}"
        if again.found:
            said += f"; {len(again.found):,} more can be (logbook derive speakers)"
        yield f"record     {said}"
        if mine:
            minutes, count = speakers.duration_text(sum(mine)), _plural(len(mine), "transcript")
            yield f"record     your own microphone: {minutes} in {count}"
        yield f"registry   {_registry_row(lb)}"
    if found.ready:
        yield "ready      derive transcripts separates the voices of what it hears"
    else:
        yield f"not ready  {diarize.FETCH} fetches the models (accept their conditions on Hugging Face first)"


def _registry_row(lb: Logbook) -> str:
    """The voiceprint registry (RFC 0038 §5): kept in memory for a record without recipients; none
    yet; or when, with which model and for how many people it was written, never what is in it."""
    from ..core import voiceprints

    if not lb.recipients:
        return (
            "none on disk: this record names no recipients (the review hears what it compares for each run)"
        )
    found = voiceprints.about(lb)
    if found is None and not lb.identities:  # what the rebuild here answers: nothing written
        return f"none, and none is written here: {voiceprints.NEEDS_IDENTITY}"
    if found is None:
        return f"none yet: logbook setup speakers --rebuild makes {voiceprints.FILE} from the record"
    said = voiceprints.about_text(found, ZoneInfo(str(lb.meta["timezone"])))
    if found.error is None and found.model != voiceprints.MODEL:
        said += f"; not the configured model, {voiceprints.MODEL}: logbook setup speakers --rebuild"
    return said


def _voices(text: str) -> int:
    """`--speakers N`: a whole number of voices, one or more."""
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"a number of voices, not {text!r}") from None
    if n < 1:
        raise argparse.ArgumentTypeError(f"a number of voices, one or more, not {n}")
    return n


def cmd_describe(a: argparse.Namespace) -> None:
    """`describe keepers [--since DAY] [--limit N] [--photos DIR ...] [--model NAME] [--fetch-model]
    [--dry-run] [--json]`: a derived note/v1 line per standing keeper (RFC 0024) whose photo file is
    reachable — one factual sentence and the visible things, by a local vision model, never a
    person's name, never a place (`logbook.labs.describe`); a photo already described is skipped. No
    model runs unless asked; a dry run needs no engine. Without the engine or the model the command
    prints the install and fetch lines and exits 2.

    `describe moments [--since DAY] [--until DAY] ...`: the same for every photo moment of the record, a
    few photos of each looked at and one note for each (`logbook.labs.describe_moments`)."""
    from ..labs import describe, describe_moments

    if a.source not in ("keepers", "moments"):
        print(f"describe: keepers or moments can be described, not {a.source!r}", file=sys.stderr)
        sys.exit(2)
    if a.source == "keepers" and a.until is not None:
        print("describe: --until is for moments", file=sys.stderr)
        sys.exit(2)
    for day in (a.since, a.until):
        if day is not None:
            try:
                parse_day(day)
            except ValueError as e:
                print(f"describe: {e}", file=sys.stderr)
                sys.exit(2)
    lb = Logbook.find()
    roots = describe.Roots(Path(p) for p in (a.photos or []))
    engine: describe.Engine | None = None
    if not a.dry_run:
        try:
            engine = describe.detect(a.model)
        except describe.EngineMissing as e:
            print(f"describe: {e}", file=sys.stderr)
            print(describe.how_to(a.model), file=sys.stderr)
            sys.exit(2)

    def told(text: str) -> None:
        print(text, file=sys.stderr)

    said: dict[str, Any]
    try:
        if a.source == "moments":
            moments = describe_moments.run(
                lb,
                engine,
                since=a.since,
                until=a.until,
                limit=a.limit,
                fetch_model=bool(a.fetch_model),
                roots=roots,
                dry_run=bool(a.dry_run),
                progress=told,
            )
            said, closing = moments.to_json(), describe_moments.summary(moments)
        else:
            report = describe.run(
                lb,
                engine,
                since=a.since,
                limit=a.limit,
                fetch_model=bool(a.fetch_model),
                roots=roots,
                dry_run=bool(a.dry_run),
                progress=told,
            )
            said, closing = report.to_json(), describe.summary(report)
    except describe.ModelMissing as e:
        print(f"describe: {e}", file=sys.stderr)
        print(describe.how_to(a.model), file=sys.stderr)
        sys.exit(2)
    print(json.dumps(said, indent=2, ensure_ascii=False) if a.json else closing)


def _infer_keepers(a: argparse.Namespace) -> None:
    """`infer keepers [--dry-run]`: keeper/v1 lines (RFC 0024) from the marks on the record's
    photo lines — a favourite is a `memory`, the Art album is `art` — through `append_many`, so a
    mark already in the record, retracted or not, is never written twice."""
    lb = Logbook.find()
    counts: dict[str, int] = {}
    with lb.index() as idx:
        retracted = retractions(idx.retractions())
        photos = [line for line in idx.of_kind("photo") if str(line["id"]) not in retracted]
    drafts = list(keepers.infer(photos, counts))
    already = 0

    def skipped(_draft: dict[str, Any]) -> None:
        nonlocal already
        already += 1

    if a.dry_run:
        with lb.index() as idx:
            already = len(idx.existing({key for d in drafts if (key := dedupe_key(d)) is not None}))
        n = len(drafts) - already
    else:
        n = lb.append_many(drafts, skipped=skipped)
    photos_text = f"{_plural(counts.get('marked', 0), 'marked photo')} of {counts.get('photos', 0)}"
    already_text = f" ({already} already in the record)" if already else ""
    if a.dry_run:
        would = f"{_plural(n, 'keeper')} from {photos_text} would be written"
        print(f"dry run: {would}{already_text}; nothing written")
    else:
        print(f"inferred {_plural(n, 'new keeper')} from {photos_text}{already_text}")


def derive_arguments(sub: Subparsers) -> None:
    """`logbook derive stays|flights|keepers|transcripts|speakers|descriptions`: what the record reads
    out of itself. `flights` and `keepers` were `infer`, `transcripts` was `transcribe`,
    `descriptions` was `describe`, until 0.6; each keeps its options. `speakers` is RFC 0038's."""
    s = sub.add_parser(
        "derive",
        help="stays; flights, keepers; transcripts, speakers; descriptions",
        description="what the record reads out of itself: stays (nothing appended); flights and keepers"
        " (inferred, RFC 0013, RFC 0024); transcripts of voice memos, the voices in them, and descriptions"
        " of keepers, by a"
        " local model, nothing leaving the machine",
    )
    verbs = s.add_subparsers(dest="what", required=True, metavar="<what>")

    v = verbs.add_parser(
        "stays", help="stays, stops and moves per subject, and each night; nothing is appended"
    )
    v.add_argument("--day", metavar="YYYY-MM-DD", help="one local day (default today)")
    v.add_argument("--since", metavar="YYYY-MM-DD", help="first day of a range")
    v.add_argument("--until", metavar="YYYY-MM-DD", help="last day of a range (default --since)")
    v.add_argument("--subject", metavar="ID", help="only this asset's track (assets.json), or `owner`")
    v.add_argument(
        "--airports",
        metavar="FILE",
        help=f"a CSV that adds to the airports table (else {flights.AIRPORTS_ENV})",
    )
    v.add_argument("--dry-run", action="store_true", help="never create policy/stays.json; say what applies")
    v.add_argument("--json", action="store_true", help="the segments and nights as one JSON object")
    v.set_defaults(fn=cmd_derive)

    for what, text in (
        ("flights", "flight lines from the record's own calendar entries and location points (RFC 0013)"),
        ("keepers", "the photos to keep: favourites and the Art album (RFC 0024)"),
    ):
        v = verbs.add_parser(what, help=text)
        v.add_argument("--since", metavar="YYYY-MM-DD", help="only calendar entries from this local day")
        v.add_argument("--until", metavar="YYYY-MM-DD", help="… up to this local day, inclusive")
        v.add_argument(
            "--airports",
            metavar="FILE",
            help="a CSV (iata,icao,name,lat,lon,tz) added to the airports table"
            f" (default ${flights.AIRPORTS_ENV})",
        )
        v.add_argument("--dry-run", action="store_true", help="say what would be written; write nothing")
        v.set_defaults(fn=cmd_infer)

    v = verbs.add_parser(
        "transcripts",
        help="a transcript/v1 line per voice memo whose audio is in the store, by a local engine"
        " (RFC 0004); nothing leaves the machine",
    )
    v.add_argument("source", metavar="what", help="what to transcribe: voice-memos")
    v.add_argument("--since", metavar="YYYY-MM-DD", help="only memos from this local day on")
    v.add_argument(
        "--model",
        default=TRANSCRIBE_DEFAULT_MODEL,
        help="the Whisper model: a size (tiny, base, small, medium, large-v3) or a Hugging Face"
        f" repository (default {TRANSCRIBE_DEFAULT_MODEL})",
    )
    v.add_argument("--dry-run", action="store_true", help="list what would be transcribed; write nothing")
    v.add_argument(
        "--fetch-model",
        action="store_true",
        help="download the Whisper model first when it is not on this machine (the only network use;"
        " the speaker models come from `setup speakers --fetch-model`)",
    )
    v.add_argument(
        "--no-speakers",
        action="store_true",
        help=f"do not separate the voices, even when the diarizer ({SPEAKERS_EXTRA}) is on this machine"
        " (RFC 0038)",
    )
    v.set_defaults(fn=cmd_transcribe)

    v = verbs.add_parser(
        "speakers",
        help="the voices of transcripts heard before they were separated: each heard again from its"
        " recording, a new line superseding the old (RFC 0038); nothing leaves the machine",
    )
    v.add_argument("--since", metavar="YYYY-MM-DD", help="only transcripts from this local day on")
    v.add_argument(
        "--speakers",
        type=_voices,
        metavar="N",
        help="a hint to the diarizer that the room held N voices",
    )
    v.add_argument(
        "--dry-run",
        action="store_true",
        help="list what would be heard again and what it would change (signed days, promises); write nothing",
    )
    v.set_defaults(fn=cmd_speakers)

    v = verbs.add_parser(
        "descriptions",
        help="a derived note per keeper, or per moment of all your photos, whose photo file is reachable —"
        " what is in it, by a local vision model (RFC 0024, RFC 0010); nothing leaves the machine",
    )
    v.add_argument(
        "source",
        metavar="what",
        help="what to describe: keepers, or moments (the photos taken together, every day there are any)",
    )
    v.add_argument("--since", metavar="YYYY-MM-DD", help="only from this local day on")
    v.add_argument("--until", metavar="YYYY-MM-DD", help="moments: only up to this local day")
    v.add_argument("--limit", type=int, metavar="N", help="describe at most N keepers or moments this run")
    v.add_argument(
        "--photos",
        action="append",
        metavar="DIR",
        help="a folder holding the photo files: an Apple Photos library (.photoslibrary, by asset UUID) or"
        " any folder (by file name); may repeat. The record's own attachment store is always searched",
    )
    v.add_argument(
        "--model",
        default=DESCRIBE_DEFAULT_MODEL,
        metavar="NAME",
        help=f"the MLX vision model's repository (default {DESCRIBE_DEFAULT_MODEL})",
    )
    v.add_argument("--dry-run", action="store_true", help="list what would be described; write nothing")
    v.add_argument(
        "--fetch-model",
        action="store_true",
        help="download the model first when it is not on this machine (the only network use, ever)",
    )
    v.add_argument("--json", action="store_true", help="the run as one JSON object, with line ids")
    v.set_defaults(fn=cmd_describe)


def cmd_derive(a: argparse.Namespace) -> None:
    """`derive stays`: the location lines of a window read into stays, stops and moves, the owner's
    first and every asset's after (ADR 0018), the owner's run of stays and moves aboard an asset
    one stay `aboard <asset>` with the run inside it (`stays.fold`), and the overnight stay of each
    day, a night aboard with the asset's position; a table in local time, or JSON. The window
    runs from the first day's midnight to the night's end after the last day, so the night is
    inside it. Read through the index. The only thing written is `policy/stays.json` with the
    defaults, on the first run and never again; `--dry-run` writes nothing at all. Never a line:
    derived is disposable (ADR 0013)."""
    try:
        first, last = _derive_days(a)
    except ValueError as e:
        print(f"derive: {e}", file=sys.stderr)
        sys.exit(2)
    lb = Logbook.find()
    try:
        path = stays.settings_path(lb.root)
        if a.dry_run:
            note = f"settings from {path}" if path.exists() else f"default settings; {path} not written"
            print(f"dry run: {note}", file=sys.stderr)
        else:
            stays.write_default_settings(lb.root)
        read = reading.read(lb, first, last, _airports(a.airports))
    except stays.SettingsError as e:
        print(f"derive: {e}", file=sys.stderr)
        sys.exit(2)
    tz, days, settings, registered, derived = read.tz, read.days, read.settings, read.assets, read.derived
    start = read.day_start.span(first)[0]  # the window the reading holds: from the first day's start …
    _night_start, end = stays.night_window(read.day_start.night_after(last, settings.night[0]), tz, settings)
    end = max(end, read.day_start.span(last)[1])  # … to the end of the last day or of its night after
    subjects = derived.subjects
    if a.subject:
        wanted = None if a.subject == "owner" else a.subject
        if wanted is not None and wanted not in registered and wanted not in subjects:
            print(
                f"derive: no subject {a.subject!r}: assets.json does not name it and no location line"
                " in this window carries it",
                file=sys.stderr,
            )
            sys.exit(2)
        subjects = [wanted]
    segments = [
        *(derived.folded if None in subjects else []),
        *(s for s in derived.segments if s.subject is not None and s.subject in subjects),
    ]
    nights = read.nights if None in subjects else []
    if a.json:
        out = {
            "window": {"since": stays.instant_text(start), "until": stays.instant_text(end), "days": days},
            "settings": settings.to_json(),
            "subjects": subjects,
            "segments": [s.to_json(tz) for s in segments],
            "nights": [n.to_json(tz) for n in nights],
            "noise_points": derived.noise_points,
        }
        print(json.dumps(out, indent=2))
        return
    for text in _stays_rows(segments, nights, days, subjects, registered, tz, read.day_start):
        print(text)


def _derive_days(a: argparse.Namespace) -> tuple[str, str]:
    """The first and last local day of the window: `--day` (default today), or `--since`/`--until`."""
    if a.day and (a.since or a.until):
        raise ValueError("give --day, or --since and --until, not both")
    if a.day:
        day = date.today().isoformat() if a.day == "today" else parse_day(a.day).isoformat()
        return day, day
    if a.since or a.until:
        since = parse_day(a.since).isoformat() if a.since else None
        until = parse_day(a.until).isoformat() if a.until else since
        since = since or until
        assert since is not None and until is not None
        if until < since:
            raise ValueError(f"range runs backwards: {since} > {until}")
        return since, until
    today = date.today().isoformat()
    return today, today


def _stays_rows(
    segments: list[stays.Segment],
    nights: list[stays.Night],
    days: list[str],
    subjects: list[str | None],
    registered: Mapping[str, assets.Asset],
    tz: ZoneInfo,
    bounds: DayStart,
) -> Iterator[str]:
    """One section per subject (the owner unheaded, an asset headed by its id and registry entry),
    each day's rows under its date, a stay aboard an asset with its run indented under it, the
    owner's night after each day's rows."""
    by_night = {n.day: n for n in nights}
    for subject in subjects:
        mine = [s for s in segments if s.subject == subject]
        if subject is not None:
            info = registered.get(subject)
            yield f"{EM_DASH} {subject}" + (f" ({info.name}, {info.kind})" if info else "")
        by_day: dict[str, list[stays.Segment]] = {}
        for s in mine:
            by_day.setdefault(bounds.day(s.start).isoformat(), []).append(s)
        for day in sorted(set(days) | set(by_day)):
            rows = by_day.get(day, [])
            if rows:
                yield day
                for s in rows:
                    yield _segment_row(s, tz)
                    for inner in s.inside:
                        yield _segment_row(inner, tz, inside=True)
            elif day in days:
                yield f"{day}: no location lines"
            if subject is None and day in by_night:
                yield _night_row(by_night[day], tz)


def _segment_row(s: stays.Segment, tz: ZoneInfo, inside: bool = False) -> str:
    """One row; an `inside` row is part of a stay aboard and does not repeat the asset's name."""
    parts: list[str]
    if s.kind == stays.MOVE:
        parts = [_distance_text(s.distance_m or 0), _duration_text(s.duration_s), s.mode or "gap"]
        if s.airports:
            parts.append(f"{s.airports[0]} → {s.airports[1]}")
    else:
        parts = [_where(s), _duration_text(s.duration_s)]
        if s.attached:
            parts.append(", ".join(_plural(n, kind) for kind, n in s.attached.items()))
        elif s.kind == stays.STOP:
            parts.append("nothing attached")
        if s.promoted:
            parts.append("promoted")
    if s.aboard and not s.inside and not inside:
        parts.append(f"aboard {s.aboard}")
    indent = "      " if inside else "  "
    return f"{indent}{_span(s.start, s.end, tz):<14} {s.kind:<5} {' · '.join(parts)}"


def _night_row(n: stays.Night, tz: ZoneInfo) -> str:
    """The night's stay, a night aboard with the asset's position (where it lay for the longest
    part of the night)."""
    if n.stay is None:
        return "  night          in transit"
    parts = [_where(n.stay)]
    if n.stay.aboard and n.position is not None:
        parts.append(f"{n.position[0]:.4f},{n.position[1]:.4f}")
    parts.append(_span(n.stay.start, n.stay.end, tz))
    if n.stay.aboard and not n.stay.inside:
        parts.append(f"aboard {n.stay.aboard}")
    if n.home:
        parts.append("home")
    return f"  night          {' · '.join(parts)}"


def _where(s: stays.Segment) -> str:
    """A stay's place: `aboard <asset>` for a stay aboard one, else its name, else its centre."""
    if s.inside:
        return f"aboard {s.aboard}"
    if s.place:
        return s.place
    assert s.lat is not None and s.lon is not None
    return f"{s.lat:.4f},{s.lon:.4f}"


def _span(start: datetime, end: datetime, tz: ZoneInfo) -> str:
    a, b = start.astimezone(tz), end.astimezone(tz)
    days = (b.date() - a.date()).days
    return f"{a:%H:%M}{EN_DASH}{b:%H:%M}" + (f"+{days}" if days else "")
