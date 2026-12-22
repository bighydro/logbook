"""The record itself: `init`, `setup`, `stats`, `index`, `verify`, `doctor`, `backup`, `migrate`,
`retract`, `repair` and `demo`, the synthetic record to try the commands on."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import zoneinfo
from collections.abc import Callable, Iterator, Mapping
from datetime import datetime, timedelta
from pathlib import Path, PurePath
from typing import Any

from .. import FORMAT
from ..contrib import demo
from ..core import attachments, day_start, health, policy, repair, sealing, voiceprints
from ..core.store import (
    IDENTITY_NEEDED,
    INDEX_EXTENDED,
    INDEX_LEFT,
    INDEX_NONE,
    INDEX_REBUILT,
    TAIL_LISTED,
    CodeCheckoutError,
    FormatError,
    Logbook,
    NotIntact,
    TailReport,
)
from .common import Subparsers, _plural, _progress, _under_home

_LOCALTIME = "/etc/localtime"


def _zone_or_none(candidate: object) -> str | None:
    """The candidate when it names a real IANA zone, else None."""
    if not isinstance(candidate, str) or not candidate:
        return None
    try:
        zoneinfo.ZoneInfo(candidate)
    except (KeyError, ValueError, OSError):  # ZoneInfoNotFoundError is a KeyError
        return None
    return candidate


def _detect_timezone() -> str | None:
    """The local IANA zone, or None when nothing on this machine says which it is.

    datetime.now().astimezone() has no zone name on macOS (issue #25), so /etc/localtime
    comes first: it is a symlink into a zoneinfo tree whose tail is the zone name.
    """
    parts = PurePath(os.path.realpath(_LOCALTIME)).parts  # Windows: backslash-split
    if "zoneinfo" in parts:
        after_last = len(parts) - parts[::-1].index("zoneinfo")
        if zone := _zone_or_none("/".join(parts[after_last:])):
            return zone
    if zone := _zone_or_none(getattr(datetime.now().astimezone().tzinfo, "key", None)):
        return zone
    return _zone_or_none(os.environ.get("TZ"))


def _tz_default() -> str:
    return _detect_timezone() or "UTC"


def init_arguments(sub: Subparsers) -> None:
    """`logbook init`."""
    s = sub.add_parser(
        "init",
        help="create a logbook ($LOGBOOK_HOME, else ~/Logbook)",
        description="create an empty record: logbook.json, its policy/ and inbox/ folders, no lines yet."
        " `logbook setup` does this too, one question at a time, and asks the rest",
    )
    s.add_argument(
        "path",
        nargs="?",
        help="the folder to create (default: where LOGBOOK_HOME points, else ~/Logbook)",
    )
    s.add_argument(
        "--timezone",
        metavar="ZONE",
        help="the zone the days are cut in, as the zone database names it, such as Europe/Oslo"
        " (default: this machine's, else UTC)",
    )
    s.set_defaults(fn=cmd_init)


def cmd_init(a: argparse.Namespace) -> None:
    # where every other command looks first, read as `Logbook.find` reads it, so they find the record there
    home = os.environ.get("LOGBOOK_HOME")
    root = Path(a.path).expanduser() if a.path else Path(home) if home else Path.home() / "Logbook"
    timezone_name, hint = a.timezone, ""
    if not timezone_name:
        timezone_name = _detect_timezone()
    if not timezone_name:
        timezone_name = "UTC"
        hint = " (could not detect; pass --timezone Europe/Zurich to change)"
    try:
        lb = Logbook.init(root, timezone_name)
    except CodeCheckoutError as e:
        print(f"refusing to init: {e}", file=sys.stderr)
        sys.exit(2)
    except FileExistsError as e:  # a record there already, or a file where a folder goes
        if (root / "logbook.json").exists():
            # setup never adopts the demo (it is not the owner's), so it is offered only for a real record
            if demo.is_demo_at(root):
                then = ", the demo `logbook demo` wrote; name another folder"
            else:
                then = "; `logbook setup` carries on with it, or name another folder"
            print(f"init: {_under_home(root)} is already a logbook{then}", file=sys.stderr)
        else:
            print(f"init: {e}", file=sys.stderr)
        sys.exit(2)
    print(
        f"created {_under_home(lb.root)}\ntimezone: {timezone_name}{hint}\n"
        f'Drop any export into {_under_home(lb.root / "inbox")}, or: logbook add "what happened"'
    )


def _file_progress(n_files: int) -> Callable[[str, int, int, float], None]:
    """`verify --progress`: one line per month file in path order, on stderr, so
    stdout stays the one line it always was. `file i of N` is that path rank."""
    i = 0

    def report(file: str, n: int, total: int, elapsed: float) -> None:
        nonlocal i
        i += 1
        print(
            f"  file {i} of {n_files}: {file}: {n:,} lines ({total:,} so far, {elapsed:,.0f}s)",
            file=sys.stderr,
        )

    return report


def retract_arguments(sub: Subparsers) -> None:
    """`logbook repair retract SEQ REASON` (`logbook retract` until 0.6)."""
    s = sub.add_parser("retract", help="take back line SEQ with a new line; nothing is rewritten")
    s.add_argument("seq", type=int)
    s.add_argument("reason")
    s.set_defaults(fn=cmd_retract)


def cmd_retract(a: argparse.Namespace) -> None:
    lb = Logbook.find()
    try:
        line = lb.retract(a.seq, a.reason)
    except ValueError as e:
        print(f"retract: {e}", file=sys.stderr)
        sys.exit(2)
    print(f"#{line['seq']} {line['at']}  retracted #{a.seq}: {a.reason}")


def repair_arguments(sub: Subparsers) -> None:
    """`logbook repair retract|migrate|index|tail|fork|health-units`: what puts the record right, never
    by rewriting a line. `retract`, `migrate` and `index` were commands of their own until 0.6."""
    s = sub.add_parser(
        "repair",
        help="put the record right, rewrite nothing: retract, index, tail, fork…",
        description="put the record right, never by rewriting a line: retract one (`retract SEQ REASON`),"
        " bring a"
        " logbook/0.1 record forward (`migrate`), rebuild the index (`index`), bring logbook.json forward"
        " to the files' tail after a crash (`tail`), move a forked chain out of"
        " the record (`fork`), or append the lines that correct a known mistake (`health-units`)",
    )
    verbs = s.add_subparsers(dest="verb", required=True, metavar="<what>")
    retract_arguments(verbs)
    migrate_arguments(verbs)
    index_arguments(verbs)
    tail_arguments(verbs)
    fork_arguments(verbs)
    v = verbs.add_parser(
        "health-units",
        help="retract apple-health resting_hr and hrv lines written 60 and 1,000 times too large and"
        " re-emit them corrected (RFC 0014)",
    )
    v.add_argument(
        "--dry-run", action="store_true", help="print how many lines would be appended; write nothing"
    )
    v.set_defaults(fn=cmd_repair)


def tail_arguments(verbs: Subparsers) -> None:
    """`logbook repair tail [--dry-run]`: the files ahead of `logbook.json` after a crash (SPEC §3, write
    order), every line past the head verified and `logbook.json` brought forward to the last of them."""
    v = verbs.add_parser(
        "tail",
        help="the files end past logbook.json (a crash after a line, before logbook.json): verify the"
        " lines past the head and bring logbook.json forward to the last of them",
        description="a crash between the fsync of a line and the replacement of logbook.json leaves the"
        " files ahead of it (SPEC §3), and every writer refuses until this has run. Every line past the"
        " head logbook.json names is checked as verify checks it (envelope, seq, prev, hash, timestamps,"
        " a sealed line opened when the identity is here); only when every one passes is logbook.json"
        " set to the last line's seq and head, and the index extended by those lines (rebuilt when it"
        " was stale; left to the next reader when there is none). A line that fails is named and"
        " nothing is changed. Nothing is ever rewritten; the files are not touched.",
    )
    v.add_argument(
        "--dry-run",
        action="store_true",
        help="list the lines past the head and what would be done; write nothing",
    )
    v.set_defaults(fn=cmd_repair_tail)


def cmd_repair_tail(a: argparse.Namespace) -> None:
    """Refuses (exit 2) with the first failing line and `nothing was changed`; says `nothing to repair`
    (exit 0) when the files end where logbook.json says; after a repair runs `verify` on the chain and
    prints its verdict, exit 1 when it is not clean."""
    lb = Logbook.find()
    try:
        report = lb.repair_tail(dry_run=a.dry_run)
    except NotIntact as e:
        print(f"repair tail: {e}", file=sys.stderr)
        sys.exit(2)
    for text in _describe_tail(report):
        print(text)
    if not report.tail or report.dry_run:
        return
    seq, head, errors = lb.verify(keyed=False)
    if errors:
        print(f"INVALID — {len(errors)} problem(s) after the repair; {seq} lines read, head {head}:")
        for problem in errors:
            print("  " + problem)
        print("not tried again: run `logbook verify` and look at the report")
        sys.exit(1)
    print(f"valid — {seq} lines, head {head}")


def _describe_tail(report: TailReport) -> Iterator[str]:
    """What `repair tail` prints: seq, file, line number and hash of each tail line, never its contents."""
    was_seq, was_head = report.was
    if not report.tail:
        yield f"nothing to repair: the files end where logbook.json says, seq={was_seq} head={was_head[:12]}…"
        return
    n = len(report.tail)
    yield (
        f"logbook.json says seq={was_seq} head={was_head[:12]}…; the files hold {_plural(n, 'line')} past it,"
        " each verified (envelope, seq, prev, hash):"
    )
    for line in report.tail[:TAIL_LISTED]:
        yield f"  seq {line.seq}  {line.file} line {line.line_no}  hash {line.hash[:12]}…"
    if n > TAIL_LISTED:
        yield f"  … and {_plural(n - TAIL_LISTED, 'more line')}"
    seq, head = report.now
    index = {
        INDEX_EXTENDED: ("extend the index by", "index extended by", _plural(report.indexed, "line")),
        INDEX_REBUILT: ("rebuild the index,", "index rebuilt,", _plural(report.indexed, "line")),
        INDEX_NONE: ("build no index", "no index", "(there is none; the next reader builds it)"),
        INDEX_LEFT: (
            "leave the index",
            "index left as it was",
            "(another command holds it; the next reader brings it forward)",
        ),
    }[report.index]
    if report.dry_run:
        yield f"would set logbook.json to seq={seq} head={head[:12]}…, and {index[0]} {index[2]}"
        yield "nothing written — run without --dry-run to repair"
        return
    yield f"logbook.json: seq {seq}, head {head[:12]}…; {index[1]} {index[2]}"


def fork_arguments(verbs: Subparsers) -> None:
    """`logbook repair fork [--apply] [--keep-head HASH]`: two chains forked at one head (#234),
    diagnosed; with `--apply` the orphan chain is moved out of the record into `repair/`, nothing
    deleted; `--keep-head` names the chain the owner keeps."""
    v = verbs.add_parser(
        "fork",
        help="two chains forked at one head: say which is the record, and with --apply move the other out",
        description="walk every line of every month file and link the lines into chains by prev hash."
        " Without --apply: print the fork, each orphan chain's counts, seq range, sources and files, and"
        " logbook.json against the record's chain; nothing is written. With --apply: copy every orphan"
        " line to repair/<stamp>-removed.jsonl, write repair/<stamp>-report.json, write each touched month"
        " file again without them (the kept lines byte for byte), set logbook.json, rebuild the index"
        " and run verify.",
    )
    v.add_argument("--apply", action="store_true", help="repair; without it, diagnose and write nothing")
    v.add_argument(
        "--keep-head",
        metavar="HASH",
        help="the head of the chain to keep, as the dry run prints it (or a unique prefix, 8 characters at"
        " least); overrides the index and the length rule; refused when no chain ends in it",
    )
    v.set_defaults(fn=cmd_repair_fork)


def cmd_repair_fork(a: argparse.Namespace) -> None:
    """The diagnosis always runs and exits 0. `--apply` refuses (exit 2) when the record's chain cannot
    be told, a line chains from no line, a file is torn, an orphan line is sealed and cannot be opened,
    or the folder is under a sync client (`doctor`'s folder check); a repair after which `verify` is
    not clean says so and exits 1, and is not tried twice."""
    from ..contrib.doctor import CLOUD_REASON, cloud_folder
    from ..core import fork

    lb = Logbook.find()
    try:
        report = fork.diagnose(lb, a.keep_head)
    except (FormatError, ValueError) as e:
        print(f"repair fork: {e}", file=sys.stderr)
        sys.exit(2)
    for text in fork.describe(report):
        print(text)
    if not report.orphans and not report.refusals:
        return
    if not a.apply:
        print(fork.DRY_RUN)
        return
    service = cloud_folder(lb.root, os.environ)
    if service is not None:
        print(f"repair fork: {lb.root} is under {service}: {CLOUD_REASON}; nothing written", file=sys.stderr)
        sys.exit(2)
    try:
        done = fork.apply(lb, report)
    except fork.Refused as e:
        print(f"repair fork: {e}; nothing written", file=sys.stderr)
        sys.exit(2)
    print(
        f"moved {_plural(done.removed, 'line')} to {lb._relative(done.removed_path)}"
        f" (report: {lb._relative(done.report_path)}); {_plural(len(done.files), 'month file')} written again"
    )
    print(f"logbook.json: seq {done.seq}, head {done.head[:12]}…; index rebuilt, {done.indexed:,} lines")
    if done.errors:
        n = len(done.errors)
        print(f"INVALID — {n} problem(s) after the repair; {done.seq} lines read, head {done.head}:")
        for problem in done.errors:
            print("  " + problem)
        print("not tried again: run `logbook verify` and look at the report")
        sys.exit(1)
    print(f"valid — {done.seq} lines, head {done.head}")


def cmd_repair(a: argparse.Namespace) -> None:
    """`repair health-units`: the migration for a record whose `apple-health` lines carry resting
    heart rate and HRV in the wrong unit (RFC 0014). Appends a corrected line and a retraction per
    wrong line; `--dry-run` prints the counts and writes nothing. Nothing is ever rewritten."""
    lb = Logbook.find()
    report = repair.health_units(lb, dry_run=a.dry_run)
    print(repair.describe_health_units(report))


DIGEST = re.compile(r"[0-9a-f]{64}")  # an attachment's name (SPEC §1.1); anything else is never looked up


BAR = "\u2588"  # one full block per ~1% of the busiest year


BAR_WIDTH = 100


def cmd_stats(a: argparse.Namespace) -> None:
    """One screen of what the record holds, counted through the index (one SELECT per table,
    nothing read from the files): kinds, sources, years, retractions, resolutions, attachments.
    Numbers, kinds, sources and dates only; never what a line says. Nothing is written.

    `--health` is the one summary that reads lines: every `health` line (RFC 0014) through the
    index, one row per local day — sleep hours, steps, resting heart rate — and no device, no
    zone, no other field of any line."""
    lb = Logbook.find()
    day_start.of(lb.meta)  # the years count local days: a boundary not a clock is refused (RFC 0036)
    if a.health:
        days = health_days(lb)
        if a.json:
            print(json.dumps({"days": days}, indent=2))
        elif not days:
            print("no health lines")
        else:
            for text in _health_rows(days):
                print(text)
        return
    started = time.monotonic()
    stats = record_stats(lb)
    stats["took_seconds"] = round(time.monotonic() - started, 3)
    if a.json:
        print(json.dumps(stats, indent=2))
        return
    for text in _stats_rows(stats):
        print(text)


def record_stats(lb: Logbook) -> dict[str, Any]:
    """The numbers `stats` prints, as one JSON-ready object (no `took_seconds`)."""
    meta = lb.meta
    store = lb.root / "attachments"

    def present(sha256: str) -> bool:
        return DIGEST.fullmatch(sha256) is not None and (store / sha256).is_file()

    with lb.index() as idx:
        lines, first, last = idx.totals()
        return {
            "format": meta.get("format"),
            "head": meta.get("head"),
            "lines": lines,
            "first": first,
            "last": last,
            "kinds": idx.kinds(),
            "sources": idx.sources(),
            "years": idx.years(),
            "retractions": idx.retraction_counts(),
            "resolutions": idx.resolution_counts(),
            "attachments": idx.attachment_counts(present),
        }


def health_days(lb: Logbook) -> list[dict[str, Any]]:
    """One row per local day of the record's health lines, through `health.summary` (the rules are
    there): every `health` line streamed through the index, the retractions beside them; the
    `lines` each row carries are dropped here, since `stats` prints numbers and never ids."""
    tz, start = str(lb.meta["timezone"]), day_start.of(lb.meta).text  # a line's day: RFC 0036
    with lb.index() as idx:
        rows = health.summary([*idx.of_kind(health.KIND), *idx.retractions()], tz, start)
    return [{k: v for k, v in row.items() if k not in ("lines", "by")} for row in rows]


def _health_rows(days: list[dict[str, Any]]) -> Iterator[str]:
    yield f"  {'day':<10}  {'sleep':>5}  {'steps':>6}  {'resting':>7}"
    for d in days:
        sleep = "-" if d["sleep_h"] is None else f"{d['sleep_h']:.1f}"
        steps = "-" if d["steps"] is None else f"{d['steps']:,}"
        resting = "-" if d["resting_hr"] is None else str(d["resting_hr"])
        yield f"  {d['day']:<10}  {sleep:>5}  {steps:>6}  {resting:>7}"
    yield ""
    yield f"{_plural(len(days), 'day')}; sleep in hours, steps per day, resting heart rate in bpm"


def _stats_rows(s: dict[str, Any]) -> Iterator[str]:
    yield f"record format {s['format']}  head {s['head']}"  # the folder's format, not the program's version
    if not s["lines"]:
        yield "0 lines"
    else:
        yield f"{s['lines']:,} lines  first {s['first']}  last {s['last']}"
    width = max(5, len(f"{s['lines']:,}"))
    if s["kinds"]:
        name = max(10, *(len(k["kind"]) for k in s["kinds"]))
        yield ""
        yield f"  {'kind':<{name}}  {'lines':>{width}}   first       last"
        for k in s["kinds"]:
            yield (
                f"  {k['kind']:<{name}}  {k['lines']:>{width},}   {k['first']}  {k['last']}"
                f"   {_plural(k['sources'], 'source')}"
            )
    if s["sources"]:
        name = max(10, *(len(x["source"]) for x in s["sources"]))
        yield ""
        yield f"  {'source':<{name}}  {'lines':>{width}}"
        for x in s["sources"]:
            yield f"  {x['source']:<{name}}  {x['lines']:>{width},}"
    if s["years"]:
        busiest = max(y["lines"] for y in s["years"])
        yield ""
        yield f"  year  {'lines':>{width}}"
        for y in s["years"]:
            bar = BAR * max(1, round(BAR_WIDTH * y["lines"] / busiest))  # a year with any line shows
            yield f"  {y['year']}  {y['lines']:>{width},}  {bar}"
    r, e, m = s["retractions"], s["resolutions"], s["attachments"]
    yield ""
    yield f"{_plural(r['lines'], 'retraction')} hiding {_plural(r['hidden'], 'line')}"
    yield f"{_plural(e['lines'], 'resolution line')} minting {_plural(e['entities'], 'entity', 'entities')}"
    yield (
        f"{_plural(m['referenced'], 'attachment')} referenced by {_plural(m['lines'], 'line')},"
        f" {m['present']:,} present under attachments/"
    )
    yield ""
    yield f"took {s['took_seconds']:.3f}s"


def demo_arguments(sub: Subparsers) -> None:
    """`logbook demo`."""
    s = sub.add_parser(
        "demo",
        help="a synthetic record to try the commands on; nothing in it is real",
        description="write a synthetic record to try the commands on; nothing in it is real",
    )
    s.add_argument("--days", type=int, metavar="N", help="local days from 2026-06-01 (default 30)")
    s.add_argument(
        "--years",
        type=int,
        metavar="N",
        help="instead: the persona's whole life, N years from her birth to 2026-06-30, in phases",
    )
    s.add_argument("--seed", type=int, default=1, metavar="S", help="the same seed gives the same record")
    s.add_argument("--out", required=True, metavar="DIR", help="a folder that is not yet a logbook")
    s.set_defaults(fn=cmd_demo)


def cmd_demo(a: argparse.Namespace) -> None:
    """`demo [--days N | --years N] [--seed S] --out DIR`: a complete synthetic record of the Oslo
    persona, invented in `logbook/contrib/demo.py` (a month) or `logbook/labs/demo_life.py` (a life), written
    to a new folder; the same days or years and seed give the same head. Nothing in it is real
    and nothing outside the folder is read."""
    from ..labs import demo_life

    root = Path(a.out).expanduser()
    if a.years is not None and a.days is not None:
        print("demo: give --days or --years, not both", file=sys.stderr)
        sys.exit(2)
    if a.years is not None and a.years < 1:
        print("demo: --years must be at least 1", file=sys.stderr)
        sys.exit(2)
    if a.days is not None and a.days < 1:
        print("demo: --days must be at least 1", file=sys.stderr)
        sys.exit(2)
    if (root / "logbook.json").exists():
        where = _under_home(root)
        # a demo may be thrown away and written again; a real record is never offered for removal
        again = demo.is_demo_at(root)
        remove = f", or remove {where} (an earlier demo) and run this again" if again else ""
        print(
            f"demo: {where} is already a logbook; pick another --out, such as --out ~/Demo2{remove}",
            file=sys.stderr,
        )
        sys.exit(2)
    try:
        if a.years is not None:
            lb = demo_life.generate(root, a.years, a.seed)  # the life is labs, built on the month
        else:
            lb = demo.generate(root, days=a.days, seed=a.seed)
    except (FileExistsError, CodeCheckoutError, OSError) as e:
        print(f"demo: {e}", file=sys.stderr)
        sys.exit(2)
    meta = lb.meta
    if a.years is not None:
        first, last = demo_life.birthday(a.years), demo_life.TODAY
        span = _plural(a.years, "year")
        show = last if a.years < demo_life.FULL_MONTH_FROM else first.replace(year=last.year, month=6, day=17)
    else:
        days = 30 if a.days is None else a.days
        first, last = demo.START, demo.START + timedelta(days=days - 1)
        span = _plural(days, "day")
        show = min(last, first + timedelta(days=7))
    where = _under_home(lb.root)
    print(
        f"demo record: {span}, {first} to {last}, seed {a.seed}; nothing in it is real\n"
        f"wrote {meta['seq']:,} lines to {where}, head {str(meta['head'])[:12]}…\n"
        f"  export LOGBOOK_HOME={where}\n"
        f"  logbook show {show}"
    )


def index_arguments(sub: Subparsers) -> None:
    """`logbook repair index` (`logbook index` until 0.6)."""
    s = sub.add_parser("index", help="rebuild index.sqlite from the files (readers do it when needed)")
    s.set_defaults(fn=cmd_index)


def cmd_index(a: argparse.Namespace) -> None:
    """Rebuild index.sqlite from the files. Readers do this by themselves when it is missing or
    stale; this is the command that shows progress, or that you run after copying a logbook."""
    lb = Logbook.find()
    started = time.monotonic()
    n = lb.index_rebuild(progress=_progress)
    print(f"indexed {n:,} lines in {time.monotonic() - started:,.1f}s → {lb.index_path}")


def verify_arguments(sub: Subparsers) -> None:
    """`logbook verify`."""
    s = sub.add_parser("verify", help="check the chain")
    s.add_argument("--root", help="logbook folder (default: find)")
    s.add_argument("--expect", help="expected.json with seq and head (conformance)")
    s.add_argument(
        "--progress",
        action="store_true",
        help="one line per month file on stderr, in path order, as file n of N",
    )
    s.add_argument(
        "--keyless", action="store_true", help="never open a sealed line, even when the identity is here"
    )
    s.add_argument(
        "--no-attachment-digests",
        action="store_true",
        help="look for every file the lines name but leave a present plain one unhashed (SPEC §1.1: by"
        " default each is hashed against its name); a sealed one is still opened with the identity",
    )
    s.set_defaults(fn=cmd_verify)


def cmd_verify(a: argparse.Namespace) -> None:
    """Files only, never the index (ADR 0001). An invalid record still prints the seq and head of
    the lines read: a crash-torn month file reports the last line written whole (SPEC §3). The
    attachment references are walked (SPEC §1.1): a missing file is listed and is not an error, a
    present one that does not hash to its name is."""
    lb = Logbook(Path(a.root).expanduser()) if a.root else Logbook.find()
    warnings: list[str] = []
    counts: dict[str, int] = {}
    walk = attachments.Walk(hash_plain=not a.no_attachment_digests)
    seq, head, errors = lb.verify(
        warnings,
        progress=_file_progress(len(lb.files())) if a.progress else None,
        counts=counts,
        keyed=False if a.keyless else None,
        walk=walk,
    )
    if a.expect:
        exp = json.loads(Path(a.expect).read_text(encoding="utf-8"))
        if (exp["seq"], exp["head"]) != (seq, head):
            errors.append(
                f"expected seq={exp['seq']} head={exp['head'][:12]}…, got seq={seq} head={head[:12]}…"
            )
    if errors:
        print(f"INVALID — {len(errors)} problem(s); {seq} lines read, head {head}:")
        for e in errors:
            print("  " + e)
        sys.exit(1)
    print(f"valid — {seq} lines, head {head}")
    for text in (*_sealed_report(lb, counts), *_attachment_report(lb, walk, a.keyless)):
        print("  " + text)
    if warnings:
        print(f"WARNING — {len(warnings)} timestamp(s) the next release will reject:")
        for w in warnings:
            print("  " + w)


def _sealed_report(lb: Logbook, counts: Mapping[str, int]) -> Iterator[str]:
    """What `verify` says about sealing (RFC 0029 §4.3): the sealed lines it opened and checked, or
    could not open; the tier 2 or 3 lines still plain in a record that seals."""
    sealed, opened, plain = counts.get("sealed", 0), counts.get("opened", 0), counts.get("plain", 0)
    if sealed:
        if opened == sealed:
            yield f"sealed: {_plural(sealed, 'line')}, every one opened and checked against its digest"
        else:
            yield f"sealed: {_plural(sealed, 'line')}, not opened (no identity at {lb.identity_file})"
    if plain and lb.recipients:
        yield f"plain at tier 2 or 3: {_plural(plain, 'line')}; `logbook seal --all` seals them"
    if 0 < len(lb.recipients) < sealing.MIN_RECIPIENTS:
        yield (
            f"recipients: {len(lb.recipients)}; a record seals to two at least (RFC 0029 §6.1): this one"
            " and a recovery one: `logbook key add-recipient --recipient age1…`"
        )


SHOWN_MISSING = 20  # missing attachments `verify` lists by name; the rest are counted


def _attachment_report(lb: Logbook, walk: attachments.Walk, keyless: bool) -> Iterator[str]:
    """What `verify` says of the files the lines name (SPEC §1.1): how many are present and how they
    were checked, then the missing ones by name and first line, which are reported and are not an
    error. Nothing when no line names a file."""
    if not walk.named:
        return
    why = "--keyless" if keyless else f"no identity at {lb.identity_file}"
    kinds = [
        (walk.checked, f"checked against {'its' if walk.checked == 1 else 'their'} name"),
        (walk.unhashed, "not hashed (--no-attachment-digests)"),
        (walk.unopened, f"sealed and not opened ({why})"),
    ]
    found = [(n, what) for n, what in kinds if n]
    present = f"{walk.present:,} present"
    if len(found) == 1 and found[0][0] == walk.present:
        present += f", {found[0][1]}"
    elif found:
        present += ": " + ", ".join(f"{n:,} {what}" for n, what in found)
    text = f"attachments: {_plural(len(walk.named), 'file')} named by the lines; {present}"
    if walk.missing:
        text += f"; {len(walk.missing):,} missing, reported and not an error (SPEC §1.1):"
    yield text
    for sha256, n in walk.missing[:SHOWN_MISSING]:
        yield f"  {attachments.DIR}/{sha256} (line {n})"
    more = len(walk.missing) - SHOWN_MISSING
    if more > 0:
        yield f"  …and {more:,} more; `logbook attach status` counts them by source"


# The steps `setup --step` names in its help. `logbook.commands.setup` owns the tuple and is imported only
# when the command runs (it reaches the adapters); a test holds this copy to it.
SETUP_STEPS = ("folder", "timezone", "owner", "home", "sources", "doctor")


def setup_arguments(sub: Subparsers) -> None:
    """`logbook setup [places|assets|questions|day_start|speakers|phone|agents]`: the guided first run,
    and the settings of the record that it asks about or that live beside its policy — the named places
    (`places.json`), the assets it tracks (`assets.json`), the digest's questions
    (`policy/questions.json`), where the day starts, whether the owner's phone writes through the
    Library, the owner's own agents (`policy/agents.json`) — and the diarizer's models (RFC 0038). Each
    is declared beside the code that reads it."""
    from .day import questions_arguments
    from .derive import speakers_arguments
    from .maps import setup_map_arguments
    from .places import places_arguments
    from .serve import phone_arguments
    from .sync import assets_arguments

    s = sub.add_parser(
        "setup",
        help="the guided first run; places, assets, questions: its settings",
        description="the guided first run: where the record lives, your timezone, who you are, your home,"
        " what is"
        " on this machine to import; one question at a time, resumable; --yes takes every default."
        " The record's settings: places, assets, questions, day_start, phone, agents",
    )
    s.add_argument("--yes", action="store_true", help="take every default, ask nothing (tests, scripts)")
    s.add_argument("--step", metavar="NAME", help="run one step again: " + ", ".join(SETUP_STEPS))
    s.add_argument("--again", action="store_true", help="run every step again (the record is kept)")
    s.set_defaults(fn=cmd_setup)
    settings = s.add_subparsers(dest="setting", required=False, metavar="<setting>")
    places_arguments(settings)
    assets_arguments(settings)
    questions_arguments(settings)
    day_start_arguments(settings)
    speakers_arguments(settings)
    setup_map_arguments(settings)
    phone_arguments(settings)
    agents_arguments(settings)


def cmd_setup(a: argparse.Namespace) -> None:
    """The guided first run (`logbook/commands/setup.py`): one question at a time, each with its default and
    why it is asked; resumable through `state/setup.json`; `--yes` takes every default and asks nothing."""
    from . import setup

    status = setup.run(a, os.environ)
    if status:
        sys.exit(status)


def day_start_arguments(sub: Subparsers) -> None:
    """`logbook setup day_start [HH:MM]`: where the owner's day begins (RFC 0036, docs/settings.md)."""
    s = sub.add_parser(
        "day_start",
        aliases=["day-start"],
        help="where your day begins (logbook.json day_start, default 00:00); a line before it is the day"
        " before's",
        description="where your day begins, HH:MM from 00:00 to 23:59 (logbook.json `day_start`, RFC 0036);"
        " with 06:00 a line at 01:30 belongs to the day before. Without a value, says where it begins now."
        " Setting it rebuilds the index when there is one, and says how many signed days no longer match"
        " their page; no line is changed",
    )
    s.add_argument(
        "value", nargs="?", metavar="HH:MM", help="the clock your day begins at; 00:00 is midnight"
    )
    s.set_defaults(fn=cmd_day_start)


def cmd_day_start(a: argparse.Namespace) -> None:
    """`logbook setup day_start`: where the day begins now. `logbook setup day_start HH:MM`: write it to
    `logbook.json` under the writer lock (a setting, not a line: nothing is appended and no hash
    changes), then rebuild the index under it when one exists, with progress, and count the signed days
    whose page it moved (RFC 0036: they read as `page_matches` false until signed again). Without an
    index nothing is built: the next reader builds it under the new boundary, or `logbook repair index`
    does now."""
    lb = Logbook.find()
    current = lb.meta.get(day_start.KEY)
    if a.value is None:
        try:
            found = day_start.clock(current)
        except day_start.DayStartError as e:
            print(f"setup day_start: {e}", file=sys.stderr)
            sys.exit(2)
        clock = f"{found.hour:02d}:{found.minute:02d}"
        print(
            f"the day begins at {clock}: a line before {clock} belongs to the day before"
            " (logbook.json day_start)"
            if current is not None and clock != day_start.MIDNIGHT
            else "the day begins at midnight, 00:00 (no day_start in logbook.json); `logbook setup day_start"
            " 06:00` moves it"
        )
        return
    value = a.value.strip()
    try:
        day_start.clock(value)
    except day_start.DayStartError:
        print(
            f"setup day_start: {a.value!r} is not a clock from 00:00 to 23:59 written HH:MM, e.g. 06:00;"
            " nothing changed",
            file=sys.stderr,
        )
        sys.exit(2)
    if day_start.text_of(current) == value:
        print(f"the day already begins at {value}; nothing changed")
        return
    with lb.writer():
        lb.set_meta(**{day_start.KEY: value})
    print(
        f"day_start: {day_start.text_of(current)} → {value} in logbook.json; a line before {value} now"
        " belongs to the day before. No line changed"
    )
    if not lb.index_path.exists():
        print("index: the next reader builds it under the new boundary, or `logbook repair index` now")
        return
    started = time.monotonic()
    n = lb.index_rebuild(progress=_progress)
    print(f"index: rebuilt, {n:,} lines in {time.monotonic() - started:,.1f}s, each on its day under {value}")
    moved, signed = _signatures_moved(lb)
    if moved:
        print(
            f"signed days: {moved} of {signed} no longer match their page, since lines moved between days;"
            " read each again and sign it (`logbook day sign YYYY-MM-DD`), or set day_start back"
        )
    elif signed:
        print(f"signed days: all {signed} still match their page")


def _signatures_moved(lb: Logbook) -> tuple[int, int]:
    """(how many standing signatures no longer digest to their page, how many there are)."""
    from ..core import signing

    tz, owner = str(lb.meta["timezone"]), str(lb.meta.get("owner_id") or "") or None
    with lb.index() as idx:
        standing = signing.standing(idx, owner)
        moved = sum(
            1
            for day, line in standing.items()
            if (signing.signed_json(line, tz, signing.page(idx, day), day) or {}).get("page_matches") is False
        )
    return moved, len(standing)


def agents_arguments(sub: Subparsers) -> None:
    """`logbook setup agents list | add SENDER [--name NAME] | remove SENDER`: the owner's own bots, by
    the sender id a source gives them (`policy/agents.json`, docs/adapters/agents.md)."""
    s = sub.add_parser(
        "agents",
        help="your own bots, by the sender id Beeper gives them: their lines are marked machine text",
        description="your own agents, by the sender id a source gives them (policy/agents.json): `add beeper`"
        " and `sync beeper` mark a named sender's lines as machine text (extra.machine) and a direct chat"
        " with one as a conversation with an agent (extra.counterpart), so no reader takes the bot for a"
        " person. Lines already in the record are never changed",
    )
    verbs = s.add_subparsers(dest="verb", required=True)
    v = verbs.add_parser("list", help="one line per named agent: its sender id and name")
    v.set_defaults(fn=cmd_agents)
    v = verbs.add_parser("add", help="name one sender one of your agents")
    v.add_argument(
        "sender",
        help="the sender id as the line carries it: extra.matrix_user (the phone's Beeper),"
        " extra.sender_id (Beeper Desktop), e.g. @telegram_900000001:beeper.local",
    )
    v.add_argument("--name", help="what you call it; else the name the source shows")
    v.set_defaults(fn=cmd_agents)
    v = verbs.add_parser("remove", help="take a sender off the list")
    v.add_argument("sender", help="the sender id, as `setup agents list` shows it")
    v.set_defaults(fn=cmd_agents)


def cmd_agents(a: argparse.Namespace) -> None:
    """`setup agents list`: the named senders. `setup agents add`: name one (a setting, not a line:
    nothing is appended, and the lines already written keep what they were written with).
    `setup agents remove`: take one off; a sender the file does not name exits 2."""
    lb = Logbook.find()
    path = policy.AGENTS_FILE
    try:
        if a.verb == "add":
            if not policy.agent_add(lb.root, a.sender, a.name):
                print(f"{a.sender.strip()} is already named in {path}; nothing changed")
                return
            name = policy.agent_senders(lb.root)[a.sender.strip()]
            print(
                f"{a.sender.strip()}{f'  {name}' if name else ''}: named in {path}. The next `add beeper` or"
                " `sync beeper` marks its lines machine text; lines already in the record keep the marks"
                " they were written with"
            )
            return
        if a.verb == "remove":
            if not policy.agent_remove(lb.root, a.sender):
                print(f"setup agents: {path} names no agent {a.sender.strip()!r}", file=sys.stderr)
                sys.exit(2)
            print(f"{a.sender.strip()}: no longer named in {path}; no line changed")
            return
        senders = policy.agent_senders(lb.root)
    except policy.PolicyError as e:
        print(f"setup agents: {e}", file=sys.stderr)
        sys.exit(2)
    if not senders:
        print(f"no agent named in {path}; `logbook setup agents add SENDER --name NAME` names one")
        return
    for sender, name in senders.items():
        print(f"{sender}  {name}" if name else sender)


def doctor_arguments(sub: Subparsers) -> None:
    """`logbook doctor [sources]`: the check-up, and where each source went quiet (`sources`, a command
    of its own until 0.6, declared beside `sync`); `--packet [--out FILE]`, the diagnostic to send."""
    from .sync import sources_arguments

    s = sub.add_parser(
        "doctor",
        help="the check-up, one line each; sources: where each source went quiet",
        description="is this machine set up to keep the record? one line per check; exit 1 on a fail."
        " `sources`:"
        " every adapter, and with --gaps where each went quiet",
    )
    which = s.add_mutually_exclusive_group()
    which.add_argument(
        "--implausible",
        action="store_true",
        help="list the ids of the lines dated outside their source's plausible range (calendars 1970 to"
        " now plus 5 years, mail 1990 to now plus 1 day, the rest 1970 to now plus 1 day;"
        " policy/plausible.json overrides per source); nothing is changed",
    )
    which.add_argument(
        "--attachments",
        action="store_true",
        help="list the lines whose attachment the store lacks, by source: id, kind, time and the file's"
        " digest; nothing is changed (docs/attachments.md)",
    )
    which.add_argument(
        "--packet",
        action="store_true",
        help="a diagnostic to send a collaborator: this machine, the versions, the record's line count and"
        " head, each source's last run and watermark date, the schedule and the service, one probe of the"
        " dream endpoint when it is set, the names of the variables set and the last 40 lines of the logs;"
        " no line's content, no name, no path under the home directory, no value (docs/doctor.md)",
    )
    s.add_argument("--out", metavar="FILE", help="--packet: write it to FILE instead of printing it")
    s.set_defaults(fn=cmd_doctor)
    checks = s.add_subparsers(dest="check", required=False, metavar="<check>")
    sources_arguments(checks)


def cmd_doctor(a: argparse.Namespace) -> None:
    """One line per check of the record and this machine (`logbook/contrib/doctor.py`); exit 1 when one fails.
    Reads only: a missing settings file is reported, never written."""
    from ..contrib import doctor as doctor_checks

    out = getattr(a, "out", None)
    if out and not getattr(a, "packet", False):
        print("doctor: --out goes with --packet", file=sys.stderr)
        sys.exit(2)
    try:
        lb: Logbook | None = Logbook.find()
    except FileNotFoundError:
        lb = None
    if getattr(a, "packet", False):
        _doctor_packet(lb, out)
        return
    if getattr(a, "attachments", False):
        if lb is None:
            sys.exit(doctor_checks.NO_RECORD)
        doctor_checks.report_attachments(lb, sys.stdout)
        return
    if getattr(a, "implausible", False):
        if lb is None:
            sys.exit(doctor_checks.NO_RECORD)
        status = doctor_checks.report_implausible(lb, sys.stdout)
        if status:
            sys.exit(status)
        return
    status = doctor_checks.report(doctor_checks.run(lb, os.environ), sys.stdout)
    if status:
        sys.exit(status)


def _doctor_packet(lb: Logbook | None, out: str | None) -> None:
    """`doctor --packet [--out FILE]`: the diagnostic (`logbook/contrib/packet.py`), printed or written
    to FILE as UTF-8 bytes; a file that cannot be written exits 2."""
    from ..contrib import packet

    text = packet.build(lb, os.environ)
    if not out:
        sys.stdout.write(text)
        return
    try:
        Path(out).expanduser().write_bytes(text.encode("utf-8"))
    except OSError as e:
        print(f"doctor: could not write {out}: {e.strerror or e}", file=sys.stderr)
        sys.exit(2)
    lines = text.count("\n")
    print(f"wrote {out}: {lines:,} lines, nothing from the record's lines; read it before you send it")


def backup_arguments(sub: Subparsers) -> None:
    """`logbook backup`."""
    s = sub.add_parser(
        "backup",
        help="a verified snapshot on another disk; backup list; backup restore",
        description="a verified snapshot of the record under DEST/<owner_id>/<timestamp>/, hard-linked to the"
        " previous one where nothing changed; `backup list DEST`; `backup restore SNAPSHOT TARGET`;"
        " `backup --restore-test [DEST] [--to DIR]`: the monthly restore test",
    )
    s.add_argument(
        "paths",
        nargs="*",
        metavar="DEST",
        help="where the snapshots go (another disk; never inside the record, never a sync client's"
        " folder); or `list DEST`; or `restore SNAPSHOT TARGET`; with --restore-test, optional: where the"
        " last backup went",
    )
    s.add_argument(
        "--restore-test",
        action="store_true",
        help="restore the latest snapshot into a temporary folder, verify it there (every sealed line"
        " opened), compare it with what the record said when the backup was taken, delete the restore,"
        " and write state/last-restore-test.json, which `doctor` reads; the schedule runs it on the first"
        " Sunday of the month",
    )
    s.add_argument(
        "--to", metavar="DIR", help="--restore-test: restore into DIR (new or empty) and keep it there"
    )
    s.add_argument(
        "--keep", type=int, metavar="N", help="after the new snapshot verifies, prune the oldest so N remain"
    )
    s.add_argument(
        "--verify",
        action="store_true",
        help="also hash every attachment in the copy against its name (the chain is always verified)",
    )
    s.set_defaults(fn=cmd_backup)


def cmd_backup(a: argparse.Namespace) -> None:
    """`backup DEST [--keep N] [--verify]`: one snapshot of the record under `DEST/<owner_id>/`, hard
    links to the previous one for what did not change, verified there, its head the live head.
    `backup list DEST`: every snapshot with its lines, head and size. `backup restore SNAPSHOT
    TARGET`: a copy back, verified (`logbook/contrib/backup.py`, docs/backup.md). A refusal exits 2; a copy
    that does not verify is removed and exits 1."""
    from ..contrib import backup

    if a.restore_test:
        _backup_restore_test(a)
        return
    if a.to is not None:
        print("backup: --to belongs to `logbook backup --restore-test`", file=sys.stderr)
        sys.exit(2)
    if not a.paths:
        print(
            "backup: usage: logbook backup DEST | list DEST | restore SNAPSHOT TARGET | --restore-test",
            file=sys.stderr,
        )
        sys.exit(2)
    verb, paths = (a.paths[0], a.paths[1:]) if a.paths[0] in ("list", "restore") else (None, a.paths)
    usage = {None: "backup DEST", "list": "backup list DEST", "restore": "backup restore SNAPSHOT TARGET"}
    if len(paths) != (2 if verb == "restore" else 1):
        print(f"backup: usage: logbook {usage[verb]}", file=sys.stderr)
        sys.exit(2)
    if verb is not None and (a.keep is not None or a.verify):
        print(f"backup {verb}: --keep and --verify belong to `logbook backup DEST`", file=sys.stderr)
        sys.exit(2)
    if a.keep is not None and a.keep < 1:
        print("backup: --keep takes a number of snapshots to keep, 1 or more", file=sys.stderr)
        sys.exit(2)
    try:
        if verb == "list":
            _backup_list(Path(paths[0]).expanduser())
        elif verb == "restore":
            _backup_restore(Path(paths[0]).expanduser(), Path(paths[1]).expanduser())
        else:
            _backup_snapshot(Logbook.find(), Path(paths[0]).expanduser(), a)
    except backup.Invalid as e:
        print(f"backup: {e}; nothing kept", file=sys.stderr)
        sys.exit(1)
    except backup.Refused as e:
        print(f"backup: {e}", file=sys.stderr)
        sys.exit(2)


def _backup_snapshot(lb: Logbook, dest: Path, a: argparse.Namespace) -> None:
    from ..contrib import backup

    result = backup.snapshot(lb, dest, verify_attachments=a.verify)
    print(f"backup: {result.path.name} → {result.path}")
    for text in backup.describe(result):
        print(text)
    if result.attachments_checked is not None:
        print(f"  {_plural(result.attachments_checked, 'attachment')} checked, every one matches its name")
    if a.keep is not None:
        removed = backup.prune(result.path.parent, a.keep, result.path)
        kept = len(backup.snapshots(result.path.parent))
        pruned = ", ".join(p.name for p in removed) if removed else "nothing"
        print(f"  kept {_plural(kept, 'snapshot')}; pruned {pruned}")


def _backup_restore_test(a: argparse.Namespace) -> None:
    """`backup --restore-test [DEST] [--to DIR]` (`logbook/contrib/backup.py`, docs/backup.md "The monthly
    restore test"). Exit 0 when it passed, 1 when it failed, 2 when it was skipped (nothing to test, or
    no identity to open a sealed record with) or DIR is refused; the outcome is written either way."""
    from ..contrib import backup

    if a.keep is not None or a.verify:
        print("backup --restore-test: --keep and --verify belong to `logbook backup DEST`", file=sys.stderr)
        sys.exit(2)
    if len(a.paths) > 1:
        print("backup: usage: logbook backup --restore-test [DEST] [--to DIR]", file=sys.stderr)
        sys.exit(2)
    lb = Logbook.find()
    dest = Path(a.paths[0]).expanduser() if a.paths else None
    to = Path(a.to).expanduser() if a.to is not None else None
    try:
        result = backup.restore_test(lb, dest, to)
    except backup.Refused as e:
        print(f"backup: {e}", file=sys.stderr)
        sys.exit(2)
    _say_restore_test(lb, result)
    if result.status == "failed":
        sys.exit(1)
    if result.status == "skipped":
        sys.exit(2)


def _say_restore_test(lb: Logbook, result: Any) -> None:
    """The lines `backup --restore-test` prints; `sync --scheduled` prints the same."""
    from ..contrib import backup

    name = result.snapshot.name if result.snapshot is not None else "no snapshot"
    where = f" → {result.kept} (kept; delete it when done)" if result.kept is not None else ""
    print(f"restore test: {name}{where}")
    if result.status == "passed":
        print(f"  valid — {result.seq:,} lines, head {result.head}; line {result.seq:,} of the live chain")
        print(f"  passed; {backup.LAST_RESTORE_TEST_FILE.as_posix()}")
    else:
        print(f"  {result.status}: {result.reason}")
        print(f"  {backup.LAST_RESTORE_TEST_FILE.as_posix()}")


def _backup_list(dest: Path) -> None:
    from ..contrib import backup

    shown = 0
    for owner, entries in backup.listing(dest):
        print(owner)
        for e in entries:
            size = f"{backup.human(e.bytes)} ({backup.human(e.new_bytes)} new)"
            if e.error is not None:
                print(f"  {e.path.name}  not a readable snapshot: {e.error}  {size}")
            else:
                print(f"  {e.path.name}  {_plural(e.seq or 0, 'line')}  head {(e.head or '')[:12]}…  {size}")
            shown += 1
    if not shown:
        print(f"no snapshots under {dest}")


def _backup_restore(source: Path, target: Path) -> None:
    from ..contrib import backup

    result = backup.restore(source, target)
    print(f"restored {source.name} → {result.path}")
    for text in backup.describe(result):
        print(text)
    print(f"  point LOGBOOK_HOME at {result.path}; the next reader builds its index")


def migrate_arguments(sub: Subparsers) -> None:
    """`logbook repair migrate` (`logbook migrate` until 0.6)."""
    s = sub.add_parser("migrate", help="bring a logbook/0.1 record forward (same lines, new hashes)")
    s.add_argument("--root", help="logbook folder (default: find)")
    s.set_defaults(fn=cmd_migrate)


def cmd_migrate(a: argparse.Namespace) -> None:
    """A logbook/0.1 record becomes logbook/0.2: same lines, hashes recomputed, lineage kept (SPEC §3.1)."""
    lb = Logbook(Path(a.root).expanduser()) if a.root else Logbook.find()
    try:
        result = lb.migrate(progress=_progress)
    except NotIntact as e:  # the gate: no line is rehashed until every 0.1 hash and link verifies
        print(f"migrate: {e}", file=sys.stderr)
        print(
            "a 0.1 record that does not verify under the 0.1 rule is restored from a backup before it is"
            " migrated; docs/recovery.md says how, and no line is ever edited in place",
            file=sys.stderr,
        )
        sys.exit(2)
    except (FormatError, FileExistsError, ValueError) as e:
        print(f"migrate: {e}", file=sys.stderr)
        sys.exit(2)
    old, new = result["from_head"][:12], result["head"][:12]
    print(
        f"migrated {result['lines']} lines to {FORMAT}: head {old}… → {new}…\n"
        f"the 0.1 files are kept at {result['kept']}; delete them once `logbook verify` is green"
    )


def key_arguments(sub: Subparsers) -> None:
    """`logbook key init|show|add-recipient|remove-recipient|seal|circle`: the keys of the record.
    `seal` and `circle` were commands of their own until 0.6; `circle` is declared beside `share`."""
    from .export import circle_arguments

    s = sub.add_parser(
        "key",
        help="the recipients and this machine's identity; seal; circle",
        description="the record's recipients and this machine's identity: init, show, add- and"
        " remove-recipient;"
        " seal: the lines written before the record had recipients; circle: the sharing keys",
    )
    verbs = s.add_subparsers(dest="verb", required=True, metavar="<verb>")
    for verb, text in (
        ("init", "make this machine's identity and the record's first recipients"),
        ("show", "the recipients, and whether this machine's identity opens the record"),
        ("add-recipient", "one more recipient (--recipient) for every line sealed from now on"),
        ("remove-recipient", "a recipient (--recipient) the lines sealed from now on are not for"),
    ):
        v = verbs.add_parser(verb, help=text)
        v.add_argument("--recipient", action="append", metavar="age1…", help="a recipient (repeatable)")
        v.add_argument(
            "--recovery",
            action="store_true",
            help="init: make a recovery identity, print it once for paper, add its recipient",
        )
        v.add_argument("--root", help="logbook folder (default: find)")
        v.set_defaults(fn=cmd_key)
    seal_arguments(verbs)
    circle_arguments(verbs)


def cmd_key(a: argparse.Namespace) -> None:
    """`key init`, `key show`, `key add-recipient age1…`, `key remove-recipient age1…` (RFC 0029 §6):
    the record's recipients and this machine's identity."""
    lb = Logbook(Path(a.root).expanduser()) if a.root else Logbook.find()
    try:
        if a.verb == "init":
            _key_init(lb, a)
        elif a.verb == "show":
            _key_show(lb)
        else:
            _key_change(lb, a)
    except ValueError as e:
        print(f"key {a.verb}: {e}", file=sys.stderr)
        sys.exit(2)


def _key_init(lb: Logbook, a: argparse.Namespace) -> None:
    """Make this machine's identity (or use the one at the identity path), take a second recipient
    (`--recovery` prints one for paper, `--recipient` names one), and write both into logbook.json.
    Refuses with one recipient: a record that can lose its only key is not sealed, it is lost."""
    if lb.recipients:
        raise ValueError(
            f"this record already names {_plural(len(lb.recipients), 'recipient')} (`logbook key show`); "
            "`logbook key add-recipient` adds one"
        )
    if not a.recovery and not a.recipient:
        raise ValueError(
            "a second recipient is required before anything is sealed: --recovery prints a recovery"
            " identity to keep on paper, or --recipient age1… names one you already hold"
        )
    path = lb.identity_file
    if path.exists():
        owner = sealing.recipient_of(str(sealing.load_identities(path)[0]))
        print(f"identity: {_under_home(path)} (already there)")
    else:
        secret, owner = sealing.generate_identity()
        sealing.write_identity_file(path, secret, f"logbook identity for record {lb.meta.get('owner_id')}")
        print(f"identity: {_under_home(path)} (written; readable by you only; never copy it into the record)")
    others = list(a.recipient or [])
    if a.recovery:
        recovery_secret, recovery = sealing.generate_identity()
        others.append(recovery)
        print(
            "\nRECOVERY IDENTITY — print this and keep the paper somewhere else; it is shown once and"
            f" stored nowhere:\n\n    {recovery_secret}\n\n    (its recipient: {recovery})\n"
        )
    recipients = sealing.check_recipients([owner, *others])
    meta = lb.meta
    meta["recipients"] = recipients
    meta["format"] = FORMAT
    lb._save_meta(meta)
    lb._drop_index()  # its key was sealed to no one; waits for another connection that holds it
    print(f"recipients: {len(recipients)} in {_under_home(lb.root / 'logbook.json')}")
    for r in recipients:
        print(f"  {r}")
    counts: dict[str, int] = {}
    lb.verify(counts=counts, keyed=False)
    plain = counts.get("plain", 0)
    tail = f"; `logbook seal --all` seals the {_plural(plain, 'line')} already there" if plain else ""
    print(f"tier 2 and 3 lines are sealed from now on{tail}")


def _key_show(lb: Logbook) -> None:
    recipients = lb.recipients
    print(f"format: {lb.meta.get('format')}")
    none = "" if recipients else " (nothing is sealed; `logbook key init`)"
    print(f"recipients: {len(recipients)}{none}")
    for r in recipients:
        print(f"  {r}")
    path = lb.identity_file
    if not path.exists():
        print(f"identity: none at {_under_home(path)}")
        return
    mine = [sealing.recipient_of(str(i)) for i in lb.identities]
    opens = any(r in recipients for r in mine)
    state = "opens this record" if opens else "is not one of its recipients"
    print(f"identity: {_under_home(path)} ({state})")


def _key_change(lb: Logbook, a: argparse.Namespace) -> None:
    """add-recipient / remove-recipient: reseal every sealed line and file to the new list (no hash
    changes), then one rekey/v1 line says so (RFC 0029 §6.4). The voiceprints (RFC 0038 §5.1), a
    cache beside the record, are sealed again in the same hold of the writer lock, which no write
    of the registry by another thread of this process enters either (`voiceprints.writing`): to
    the recipients who stay before the record, so no moment leaves them open to one it no longer
    names, and to those who come after it, so none opens them before the record does. A registry
    that can be neither sealed again nor removed stops a recipient's removal before the record is
    touched."""
    given = list(a.recipient or [])
    if not given:
        raise ValueError(f"{a.verb} needs --recipient age1…")
    with lb.writer(), voiceprints.writing():
        current = lb.recipients  # read under the lock: two key changes at once do not undo each other
        if a.verb == "add-recipient":
            new = [*current, *(r for r in given if r not in current)]
        else:
            missing = [r for r in given if r not in current]
            if missing:
                raise ValueError(f"not a recipient of this record: {', '.join(missing)}")
            new = [r for r in current if r not in given]
        if current:  # what `Logbook.reseal` refuses, refused before the voiceprints are touched
            lb._check_format(lb.meta)
            sealing.check_recipients(new)
            if not lb.identities:
                raise sealing.IdentityRequired(IDENTITY_NEEDED.format(path=lb.identity_file))
            if not any(sealing.recipient_of(str(i)) in current for i in lb.identities):
                raise sealing.IdentityRequired(
                    f"this machine's identity, {_under_home(lb.identity_file)}, is not one of this record's"
                    " recipients, so it cannot reseal the record; nothing was changed"
                )
        stay = [r for r in current if r in new]
        said: str | None = None
        if stay != current:
            try:
                said = voiceprints.reseal(lb, stay)
            except voiceprints.RegistryError as e:
                raise ValueError(f"{e}; the record was not changed") from None
            if said is not None:
                print(said)  # now, so it is said even when the record's reseal then stops
        try:
            result = lb.reseal(new, progress=_progress)
        except BaseException:
            if said is not None and said.startswith(f"{voiceprints.FILE} sealed again"):
                print(
                    f"key {a.verb}: {voiceprints.FILE} was sealed again first, to the recipients who stay,"
                    " and opens with none the record does not name; the change can be run again",
                    file=sys.stderr,
                )
            raise
        what = _sealed_what(result)
        head = result["head"][:12]
        print(f"resealed {what} to {_plural(len(new), 'recipient')}; head {head}… (no hash changed)")
        if stay != new:
            try:
                after = voiceprints.reseal(lb, new)
            except voiceprints.RegistryError as e:  # sealed still to those who stay, all of them the record's
                print(f"key {a.verb}: {e}", file=sys.stderr)
            else:
                if after is not None:
                    print(after)
    if a.verb == "remove-recipient":
        print("an old copy of the record still opens with the removed identity; this one does not")


def _sealed_what(result: Mapping[str, Any]) -> str:
    lines = _plural(result["sealed_lines"], "line")
    return f"{lines} and {_plural(result['sealed_attachments'], 'attachment')}"


def seal_arguments(sub: Subparsers) -> None:
    """`logbook key seal --all` (`logbook seal` until 0.6)."""
    s = sub.add_parser("seal", help="seal the tier 2 and 3 lines written before the record had recipients")
    s.add_argument("--all", action="store_true", help="every plain tier 2 or 3 line and the files they name")
    s.add_argument("--root", help="logbook folder (default: find)")
    s.set_defaults(fn=cmd_seal)


def cmd_seal(a: argparse.Namespace) -> None:
    """`seal --all`: seal every plain tier 2 or 3 line and the files they name (RFC 0029 §10.2)."""
    lb = Logbook(Path(a.root).expanduser()) if a.root else Logbook.find()
    if not a.all:
        print("seal: `logbook seal --all` seals the past; new lines are sealed as written", file=sys.stderr)
        sys.exit(2)
    try:
        result = lb.seal_all(progress=_progress)
    except NotIntact as e:  # the gate: no line is rehashed until every hash and link verifies
        print(f"seal: {e}", file=sys.stderr)
        print(
            "a record is sealed only when it verifies: `logbook verify` names every line that does not,"
            " and docs/recovery.md says what to do (restore the line from a backup, never edit it)",
            file=sys.stderr,
        )
        sys.exit(2)
    except ValueError as e:
        print(f"seal: {e}", file=sys.stderr)
        sys.exit(2)
    what = _sealed_what(result)
    print(f"sealed {what} of {result['lines']}: head {result['from_head'][:12]}… → {result['head'][:12]}…")
    print(
        "the plain files were replaced, not kept; a backup taken before now still holds the plaintext,"
        " and this command shreds nothing"
    )
