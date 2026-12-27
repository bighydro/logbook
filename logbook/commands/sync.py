"""The live sources: `sync`, `sources` and `assets`."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from ..contrib import asset_status, first_run, gaps, home, last_run, quick_run, schedule
from ..core import assets, places, policy, stays, stopping
from ..core import weather as weather_reader
from ..core.export import day_range, parse_day
from ..core.store import Locked, Logbook, now_utc, retractions
from .common import (
    EN_DASH,
    Subparsers,
    _agents,
    _disabled,
    _is_rfc3339,
    _owner_aliases,
    _plural,
    _registry,
    _require_identity_for_mixed_tiers,
    _say_disabled,
    _takes,
    _today,
)
from .skips import _report_skipped

if TYPE_CHECKING:
    from ..contrib import adapters


def _page_progress(
    unit: str,
    status: Mapping[str, Any] | None = None,
    total: int | None = None,
    since: str | None = None,
    walks: bool = False,
) -> Callable[[int, float], None]:
    """One line per page pulled from a live source, dry runs included, counting `unit`. A source
    that listens (`ais`) calls it once a minute and keeps a tally per asset in `status["heard"]`,
    which the line carries in parentheses. A source that `walks` a library says `x of N` against
    the total it asked the server for, `x since <since>` on an incremental pull, and `x so far
    (total unknown)` when the server would not say: never a number that reads as the total."""

    def report(n: int, elapsed: float) -> None:
        heard = status.get("heard") if status is not None else None
        per_asset = f" ({', '.join(f'{k} {v:,}' for k, v in sorted(heard.items()))})" if heard else ""
        if walks and since is not None:
            head, tail = f"{n:,} {unit} since {since}", ""
        elif walks and total is None:
            head, tail = f"{n:,} {unit} so far", " (total unknown)"
        elif walks:
            head, tail = f"{n:,} of {total:,} {unit}", ""
        else:
            head, tail = f"{n:,} {unit}", ""
        print(f"  {head} in {elapsed:,.0f}s{tail}{per_asset}", file=sys.stderr)

    return report


SLOW_LAST = ("immich",)  # a walk over a photo library takes hours: `--all` runs it after the rest
WEATHER = "weather"  # a few requests about yesterday, by its own road (`_sync_weather`)
NOTION = "notion"  # the one source with `--relations-backfill`


def _all_order(live: Iterable[adapters.LiveAdapter]) -> list[adapters.LiveAdapter]:
    """The order `sync --all` runs the sources in: the quick ones as registered, the slow ones
    (`SLOW_LAST`) after them, so a photo walk never holds up the messages, the calendar, the
    positions or the weather."""
    quick = [a for a in live if a.NAME not in SLOW_LAST]
    slow = [a for a in live if a.NAME in SLOW_LAST]
    return quick + slow


def _window_text(seconds: float) -> str:
    """A window in words: `45 s`, `5 min`, `2 h 12 min`."""
    hours, rest = divmod(round(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    parts = [f"{hours} h"] if hours else []
    if minutes:
        parts.append(f"{minutes} min")
    if secs or not parts:
        parts.append(f"{secs} s")
    return " ".join(parts)


def sync_arguments(sub: Subparsers) -> None:
    """`logbook sync`."""
    s = sub.add_parser(
        "sync",
        help="pull new items from a live source; --all for every configured one",
        description="pull new items from a live source (immich, dawarich, imessage, beeper, gcal, drive,"
        " gtasks, meet, gaudit, granola, mail, gmail, notion, telegram, github, ais, adsb, weather,"
        " heard); safe to re-run; --all for every configured source, --install-schedule for four times a day"
        " (00:00, 06:00, 12:00, 18:00; the 06:00 run closes the day)."
        " gmail, gcal, drive, gtasks, meet and gaudit: one Google Workspace service account with domain-wide"
        " delegation, read-only, a scope per source (LOGBOOK_DRIVE_SA_KEY, the key file; LOGBOOK_DRIVE_USER,"
        " the address it reads as); a token per run, never stored; gcal reads its iCal feeds"
        " (LOGBOOK_GCAL_URLS) only without the two."
        " notion: what happened to each page on each day (LOGBOOK_NOTION_TOKEN; LOGBOOK_NOTION_ROOTS,"
        " LOGBOOK_NOTION_OWNER_ID), one event line per page, day and action, never the page's text; a"
        " database row's relations as the ids of the rows it links to; --relations-backfill for the rows"
        " whose relations the record does not hold yet."
        " github: commits, issues and pull requests created, closed and merged, reviews and comments, one"
        " event line each, read-only (LOGBOOK_GITHUB_TOKEN, a fine-grained read-only token;"
        " LOGBOOK_GITHUB_REPOS, owner/name list or --all), a watermark per repo; the owner by the handles"
        " in policy/owner.json."
        " mail: a mailbox over IMAP, read-only (LOGBOOK_IMAP_HOST, _USER, _PASSWORD), resumed per folder"
        " from the last batch written; --restart reads every folder from its first message again."
        " a source's first scheduled run (--scheduled) reads its last 14 days, never its whole history;"
        " --since reads the rest."
        " immich: the first run by hand walks the whole library and says how many assets the server holds"
        " before it"
        " starts, then counts `x of N`; a walk interrupted (Ctrl-C, a lost connection, a server error) is"
        " checkpointed in state/immich.json and the next run resumes where it stopped instead of walking"
        " the library again; --restart walks it from the beginning",
    )
    s.add_argument(
        "name",
        nargs="?",
        help="the source: immich, dawarich, imessage (this Mac's Messages), beeper (every chat Beeper Desktop"
        " bridges, through its local API), gcal (Google Calendar), drive (what happened to your Google Drive"
        " files: created, edited, renamed, moved, shared, commented, trashed, restored), gtasks (your Google"
        " Tasks, each as it stands, the lines a Takeout export gives), meet (your Google Meet calls, and"
        " their transcripts when Meet made one), gaudit (your own sign-ins from the Workspace's login audit"
        " log, never the address they came from), granola, mail (a mailbox over IMAP, any provider), gmail"
        " (a Gmail mailbox over the Gmail API, the line IMAP writes), notion (pages created, edited, moved,"
        " archived; never their text), telegram (what you sent your own bots, from what the Bot API still"
        " holds, read-only), github (commits, issues, pull requests, reviews and comments in the repos"
        " LOGBOOK_GITHUB_REPOS names), ais (your vessels via aisstream.io), adsb (your aircraft via"
        " OpenSky), weather (the places of your days, one decimal of latitude, from Open-Meteo), heard (the"
        " words of the podcasts and videos you played: a feed's transcript, Apple Podcasts' own, your"
        " caption files; LOGBOOK_HEARD, docs/heard.md)",
    )
    s.add_argument(
        "--all",
        action="store_true",
        help="every configured live source in turn (one with its LOGBOOK_* variables set), a failure in one"
        " never stopping the next; one summary line per source; exit 1 when any failed",
    )
    s.add_argument(
        "--install-schedule",
        action="store_true",
        help="run `sync --scheduled` at 00:00, 12:00 and 18:00 local and `sync --scheduled --close` at 06:00:"
        " two launchd agents (macOS) or two systemd user timers (Linux), printed before they are written"
        " under your LaunchAgents or systemd user directory; installing again moves an older schedule to"
        " these four runs",
    )
    s.add_argument(
        "--uninstall-schedule",
        action="store_true",
        help="remove those agents or timers, all four runs, and the ten-minute one when it is there",
    )
    s.add_argument(
        "--quick",
        action="store_true",
        help="with --install-schedule: one job more, every ten minutes, that reads the messages, the mail and"
        " the calendar alone (imessage, beeper, telegram, mail, gmail, gcal); with --scheduled: that run,"
        " by hand; the outcome to state/quick-run.json",
    )
    s.add_argument(
        "--system",
        action="store_true",
        help="with --install-schedule or --uninstall-schedule: daemons (macOS) or system units (Linux) that"
        " run as you from boot, for a machine nobody logs in to: written to your home directory, with the"
        " sudo commands that install them printed, never run",
    )
    s.add_argument(
        "--scheduled",
        action="store_true",
        help="what the schedule runs: `sync --all`, then `doctor`; the outcome to state/last-run.json; the"
        " restore test on the first Sunday of the month; one Telegram message when something is wrong or"
        " on Sunday evening, with LOGBOOK_NOTIFY_TELEGRAM_TOKEN and LOGBOOK_NOTIFY_TELEGRAM_CHAT set"
        " (never prompts); a source with no watermark yet reads its last 14 days, not its whole history",
    )
    s.add_argument(
        "--close",
        action="store_true",
        help="with --scheduled: the 06:00 run, which closes the day: the scheduled run's sync, then `dream"
        " --catch-up` when this version has the dream and policy/crossing.json a dream entry (else one line"
        " saying why not), then the rest of the run and one summary line",
    )
    s.add_argument(
        "--since",
        metavar="RFC3339",
        help="pull from here instead of the stored watermark (weather, and notion --relations-backfill: a"
        " local day, YYYY-MM-DD)",
    )
    s.add_argument(
        "--relations-backfill",
        action="store_true",
        help="notion: one line per database row whose relations the record does not hold yet (rows synced"
        " before relations were recorded), the row as at its last edit: its related page ids by property,"
        " never their titles; --since DAY for the rows edited since that local day, --dry-run counts them;"
        " the watermark stays where it is",
    )
    s.add_argument(
        "--listen",
        metavar="SECONDS",
        help="ais: listen this long, then write (default: LOGBOOK_AISSTREAM_LISTEN_S, 60 s)",
    )
    s.add_argument(
        "--until",
        metavar="HH:MM",
        help="ais: listen until the record's local clock next shows this time, then write;"
        " weather: the last local day to cover, YYYY-MM-DD (default yesterday)",
    )
    s.add_argument(
        "--networks",
        metavar="NAMES",
        help="beeper: the networks to pull, comma-separated (whatsapp,signal,telegram,…; default: every one"
        " but imessage, which `sync imessage` reads from this Mac's own database)",
    )
    s.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would be appended; write nothing; a quota or rate-limit answer stops it at once",
    )
    s.add_argument(
        "--videos",
        action="store_true",
        help="drive: the family's video files instead of the activity: one video/v1 line per video file in"
        " the folder LOGBOOK_DRIVE_VIDEOS_FOLDER names and its subfolders, from Drive's metadata alone"
        " (size, length, frame size, md5); no byte is downloaded (that is `videos fetch`), the photos"
        " beside them are never listed, Drive's times are kept as the upload's, never the filming's",
    )
    s.add_argument(
        "--restart",
        action="store_true",
        help="immich: walk the whole library from the beginning, whatever the watermark and the checkpoint"
        " of an interrupted walk say; mail: every folder from its first message again, the stored marks"
        " dropped; gmail: every message again, the history id dropped (the record still refuses what it"
        " already holds)",
    )
    s.set_defaults(fn=cmd_sync)


def cmd_sync(a: argparse.Namespace) -> None:
    """`sync <source>`: pull from a live source since its stored watermark (or --since), append,
    advance the watermark. `sync --all`: every configured source in turn (`_sync_all`). `sync
    --install-schedule` / `--uninstall-schedule`: `sync --all` four times a day by the machine's own
    scheduler (`_sync_schedule`, `logbook.contrib.schedule`)."""
    from ..contrib import adapters

    if getattr(a, "relations_backfill", False) and (a.all or a.name != NOTION):  # the schedule's too
        print(f"sync: --relations-backfill goes with `sync {NOTION}` alone", file=sys.stderr)
        sys.exit(2)
    if a.install_schedule or a.uninstall_schedule:
        _sync_schedule(a)
        return
    if getattr(a, "system", False):
        print("sync: --system goes with --install-schedule or --uninstall-schedule", file=sys.stderr)
        sys.exit(2)
    if getattr(a, "scheduled", False):  # `setup` builds its own namespace without the flag
        _sync_scheduled(a)
        return
    if getattr(a, "quick", False):
        print("sync: --quick goes with --scheduled or --install-schedule", file=sys.stderr)
        sys.exit(2)
    if getattr(a, "close", False):
        print("sync: --close goes with --scheduled: the 06:00 run of the schedule", file=sys.stderr)
        sys.exit(2)
    if a.all:
        _sync_all(a)
        return
    if a.name is None:
        known = ", ".join(x.NAME for x in adapters.live_adapters()) or "none"
        print(f"sync: say a source or --all, e.g. `logbook sync immich` (known: {known})", file=sys.stderr)
        sys.exit(2)
    _sync_source(a)


def _sync_all(a: argparse.Namespace) -> None:
    """Every live source that is configured — at least one of its `ENV` variables set, and its
    `configure` taking the environment — pulled in turn, each from its own watermark; a source the
    owner disabled or one with no variable set is skipped and said so. A failure in one (its exit
    status, or an error its adapter let through) never stops the next: it is said on stderr as a
    single run says it, and the run goes on. At the end one summary line per source — `ok`,
    `failed (status N)`, `skipped (why)` — and exit 1 when any failed. A Ctrl-C while a source
    listens to a stream (ais, status 130) ends the run there: the sources not reached are listed as
    `not run` and the status is 130. `--dry-run` passes through; `--since`, `--listen`, `--until` and
    `--restart` and `--networks` are a single source's and refused. The quick sources run first and the
    slow ones (`SLOW_LAST`: a photo library walk) last, and the first line says the order."""
    runs, interrupted = _run_all(a)
    _say_all(runs, interrupted)
    if interrupted:
        sys.exit(130)
    if any(r.failed for r in runs):
        sys.exit(1)


def _run_all(
    a: argparse.Namespace, bound: first_run.Window | None = None
) -> tuple[list[last_run.Source], bool]:
    """`sync --all`'s run: every source in order, each printing as a single run prints, and one
    `Source` per source with its result and the lines it appended (the record's `seq` before and
    after it). The second value is whether a Ctrl-C ended the run. A stop asked for (SIGTERM during the
    close, `stopping`) ends the source at its next checkpoint, `stopped`, and starts no other. `bound` is the
    window a source's first scheduled run reads (`logbook.contrib.first_run`), given by `sync
    --scheduled` alone: `sync --all` by hand passes none, and every source starts where it always did."""
    from ..contrib import adapters

    if a.name is not None:
        print(
            f"sync: --all takes no source name; run `logbook sync {a.name}` for that one alone",
            file=sys.stderr,
        )
        sys.exit(2)
    for flag, value in (
        ("--since", a.since),
        ("--listen", a.listen),
        ("--until", a.until),
        ("--restart", a.restart or None),
        ("--networks", getattr(a, "networks", None)),
        ("--videos", getattr(a, "videos", False) or None),
    ):
        if value is not None:
            print(f"sync: --all takes no {flag}: each source starts from its own watermark", file=sys.stderr)
            sys.exit(2)
    lb = Logbook.find()
    disabled = _disabled(lb)
    live = _all_order(adapters.live_adapters())
    print(_all_order_text(live))
    results: list[last_run.Source] = []
    interrupted = False
    for adapter in live:
        name = adapter.NAME
        if interrupted or stopping.requested():
            results.append(last_run.Source(name, "not run", 0))
            continue
        if name in disabled:
            _say_disabled(lb, name)
            results.append(last_run.Source(name, "skipped (disabled)", 0))
            continue
        reason = _unconfigured(adapter)
        if reason is not None:
            print(f"{name}: {reason}; skipped")
            results.append(last_run.Source(name, f"skipped ({reason})", 0))
            continue
        one = _run_source(a, lb, name, bound)
        interrupted = one.result == "interrupted"  # Ctrl-C while it listened: the owner wants out
        results.append(one)
    return results, interrupted


def _run_source(
    a: argparse.Namespace, lb: Logbook, name: str, bound: first_run.Window | None, quick: bool = False
) -> last_run.Source:
    """One source of a run over several: pulled as a single run pulls it, whatever goes wrong said and
    kept to its result. A scheduled run (`bound`) shares the record while it reads (`_sync_source`), so
    the lines it wrote are counted as it writes them: the record's `seq` moves for other writers too.
    A `quick` run leaves a source another run is reading to that run."""
    before = int(lb.meta["seq"])
    wrote: list[int] | None = [] if bound is not None and name != WEATHER else None
    one = {**vars(a), "name": name, "all": False, "scheduled": False, "first_run": bound}
    one.update(wrote=wrote, wait_for_source=False if quick else None)

    def lines() -> int:
        return sum(wrote) if wrote is not None else max(0, int(lb.meta["seq"]) - before)

    status = 0
    try:
        _sync_source(argparse.Namespace(**one))
    except stopping.Stopped:
        return last_run.Source(name, "stopped", lines())
    except SystemExit as e:
        status = e.code if isinstance(e.code, int) else 1
    except Exception as e:
        if quick and isinstance(e, Locked):
            return last_run.Source(name, quick_run.BUSY, lines())
        print(f"sync: {name}: {type(e).__name__}: {e}", file=sys.stderr)
        status = 1
    if status == 130:
        return last_run.Source(name, "interrupted", lines())
    return last_run.Source(name, "ok" if status == 0 else f"failed (status {status})", lines())


def _say_all(runs: list[last_run.Source], interrupted: bool) -> None:
    """The summary that closes `sync --all`: one line, then one per source."""
    ok = sum(1 for r in runs if r.result == "ok")
    failed = sum(1 for r in runs if r.failed)
    skipped = sum(1 for r in runs if r.result.startswith("skipped"))
    print(
        f"sync --all: {_plural(len(runs), 'source')}: {ok} ok, {failed} failed, {skipped} skipped"
        + (", interrupted" if interrupted else "")
    )
    width = max((len(r.name) for r in runs), default=0)
    for r in runs:
        print(f"  {r.name:<{width}}  {r.result}")


def _sync_scheduled(a: argparse.Namespace) -> None:
    """`sync --scheduled`: what the schedule runs (docs/schedule.md). `sync --all` as by hand; on
    the first Sunday of the month, once that day, the restore test (`backup --restore-test`, on the
    backup `state/last-backup.json` names); then `doctor`, printed as by hand. The outcome goes to
    `state/last-run.json` (`logbook.contrib.last_run`), written once after the sync so the doctor's
    own `last-run` line reads this run, and once at the end with the doctor's counts. A source's
    first scheduled run reads the last 14 local days, not its whole history: the window is taken
    once, from this run's clock (`logbook.contrib.first_run`), and handed to every source. Then one
    message when something is wrong or on Sunday evening, if the notifier is configured
    (`logbook.contrib.notify`); nothing is sent and nothing said about it when it is not. Exit 1
    when a source failed or a check failed, as `sync --all` and `doctor` would. It never prompts.

    `--close` (the 06:00 run, which closes the day, RFC 0036): after the sync and before the rest,
    `dream --catch-up` (`_dream_catch_up`), the Library built (`_build_library`) and the people read ahead
    (`_people_ahead`), and the summary line names what it did. The dream never
    changes the run's exit status: a draft is a proposal, and a day it refused is in its own lines."""

    others = (
        a.name,
        a.all or None,
        a.dry_run or None,
        a.since,
        a.listen,
        a.until,
        a.restart or None,
        getattr(a, "videos", False) or None,
    )
    if any(x is not None for x in others):
        print("sync: --scheduled takes no source and no other option", file=sys.stderr)
        sys.exit(2)
    if getattr(a, "quick", False) and getattr(a, "close", False):
        print("sync: --quick or --close, not both", file=sys.stderr)
        sys.exit(2)
    lb = Logbook.find()
    if getattr(a, "quick", False):
        _quick(a, lb)
        return
    if getattr(a, "close", False):
        _close(a, lb)
        return
    _scheduled_run(a, lb, None)


def _quick(a: argparse.Namespace, lb: Logbook) -> None:
    """`sync --scheduled --quick`: the messages, the mail and the calendar alone (`quick_run.SOURCES`),
    every ten minutes, so what happens is in the record soon after it does. The sync and nothing else:
    no doctor, no restore test, no message, no model. It never holds the record while it reads a
    source, and leaves a source another run is reading to that run. What a source prints is kept back
    unless it wrote a line or failed, and one line sums the run up: the log of 144 runs a day stays
    readable. The outcome goes to `state/quick-run.json`, which `doctor` reads. Exit 1 when a source
    failed."""
    from ..contrib import adapters

    started = last_run.now()
    bound = first_run.window(lb.meta, started)
    disabled = _disabled(lb)
    runs: list[last_run.Source] = []
    for adapter in adapters.live_adapters():
        name = adapter.NAME
        if name not in quick_run.SOURCES:
            continue
        reason = "disabled" if name in disabled else _unconfigured(adapter)
        if reason is not None:
            runs.append(last_run.Source(name, f"skipped ({reason})", 0))
            continue
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            run = _run_source(a, lb, name, bound, quick=True)
        if run.lines or run.failed:
            sys.stdout.write(out.getvalue())
            sys.stderr.write(err.getvalue())
        runs.append(run)
    quick_run.write(lb.root, started, last_run.now(), runs)
    clock = started.astimezone(ZoneInfo(str(lb.meta["timezone"])))
    print(f"quick run {clock:%Y-%m-%d %H:%M}: {quick_run.text(runs)}")
    if any(r.failed for r in runs):
        sys.exit(1)


def _close(a: argparse.Namespace, lb: Logbook) -> None:
    """The 06:00 run, timed stage by stage (`close_log`: a line at each stage's start and end, and
    `state/close.json`), that stops cleanly on SIGTERM: the first one asks for a stop at the next
    checkpoint (`core.stopping`), the stage reaching it keeps what it did (the index's last batch,
    the Library's pages, every source's watermark), the stop is recorded with where it was, and the
    run exits 143. The next close says so and goes on from there."""
    from ..contrib import close_log

    zone = ZoneInfo(str(lb.meta["timezone"]))
    stopping.reset()
    stopping.on_sigterm()
    log = close_log.Close(lb.root, zone, lambda: int(Logbook(lb.root).meta["seq"]))
    try:
        _scheduled_run(a, lb, log)
    except stopping.Stopped as e:
        log.stopped(str(e))
        sys.exit(stopping.SIGTERM_EXIT)
    except SystemExit:
        log.end()
        raise
    log.end()


def _stage(log: Any, name: str) -> contextlib.AbstractContextManager[None]:
    """A stage of the close, timed (`close_log.Close.stage`); nothing outside the close. A stop asked
    for between stages is met here, before the next begins."""
    if log is None:
        return contextlib.nullcontext()
    stopping.check(f"before {name}")
    stage: contextlib.AbstractContextManager[None] = log.stage(name)
    return stage


def _scheduled_run(a: argparse.Namespace, lb: Logbook, log: Any) -> None:
    """`sync --scheduled`, with `log` the close's stage log (`_close`) or None for the other runs."""
    from ..contrib import backup, doctor, notify

    zone = ZoneInfo(str(lb.meta["timezone"]))
    started = last_run.now()
    local = started.astimezone(zone)
    before = last_run.previous(lb.root)
    week = before.week if before is not None else ()
    weekly_sent = before.weekly_sent if before is not None else None
    with _stage(log, "sync"):
        runs, interrupted = _run_all(a, first_run.window(lb.meta, started))
    _say_all(runs, interrupted)
    first = next((f"{r.name}  {r.result}" for r in runs if r.failed), None)
    run = last_run.Run(started, tuple(runs), None, first)
    last_run.write(lb.root, last_run.State(run, week, weekly_sent))
    closed = None
    if log is not None and not interrupted:
        with _stage(log, "dream"):
            closed = _dream_catch_up(lb)
        with _stage(log, "library"):
            closed += f", {_build_library(lb)}"
        with _stage(log, "people"):
            closed += f", {_people_ahead(lb)}"
    if last_run.is_first_sunday(local):
        tested = _restore_test_state(lb)
        if tested is None or tested.at.astimezone(zone).date() != local.date():
            with _stage(log, "restore test"):
                _restore_test_lines(lb, backup.restore_test(lb, env=os.environ, at=started))
    with _stage(log, "serve"):
        _keep_serve_answering()
    with _stage(log, "doctor"):
        checks = doctor.run(lb, os.environ)
        doctor.report(checks, sys.stdout)
    report = last_run.Doctor(
        sum(c.status == "pass" for c in checks),
        tuple(c.name for c in checks if c.status == "warn"),
        tuple(c.name for c in checks if c.status == "fail"),
    )
    if first is None:
        first = next((f"{c.status}  {c.name}  {c.detail}" for c in checks if c.status != "pass"), None)
    run = last_run.Run(started, tuple(runs), report, first)
    week = last_run.roll(week, run)
    weekly = last_run.is_week_end(local) and weekly_sent != local.date()
    text = notify.compose(run, week, local, _restore_test_state(lb), weekly=weekly)
    if weekly:
        weekly_sent = local.date()
    path = last_run.write(lb.root, last_run.State(run, week, weekly_sent))
    what = "scheduled run" if closed is None else f"scheduled run, the close ({closed})"
    print(f"{what}: {'clean' if run.clean else 'not clean'}; {_under_root(lb, path)}")
    with _stage(log, "notify"):
        config = notify.configure(os.environ, say=lambda line: print(line, file=sys.stderr))
        if config is not None and text is not None:
            try:
                notify.send(config, text)
            except (OSError, ValueError) as e:
                print(f"notify: telegram: {e}", file=sys.stderr)
            else:
                print(
                    f"notify: telegram: sent ({'something is wrong' if notify.is_wrong(run) else 'the week'})"
                )
        notify.daily(  # the daily loop: the Day page after the close, the evening question at its hour
            lb,
            os.environ,
            started,
            close=closed is not None,
            say=print,
            warn=lambda line: print(line, file=sys.stderr),
        )
    if interrupted:
        sys.exit(130)
    if run.failed:
        sys.exit(1)


DREAM_COMMAND = "logbook.commands.dream"  # the dream (RFC 0036): a command of its own, not in every version
DREAM_ENTRY = "dream"  # its entry in policy/crossing.json: sending a day to a model is a crossing


def _keep_serve_answering() -> None:
    """Before `doctor`: a serve service that takes connections and answers nothing in 5 s (stuck, or
    paused by the system) is restarted by its service manager, in one line (`service.keep_answering`).
    Never an error of the run."""
    from ..contrib import service

    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    config_home = Path(xdg).expanduser() if xdg else None
    try:
        service.keep_answering(service.system(), Path.home(), config_home, say=print)
    except Exception as e:  # the run is the sync and the doctor; the Library is looked at again next time
        print(f"serve: could not look at the service: {type(e).__name__}: {e}")


def _build_library(lb: Logbook) -> str:
    """The close's third step: the Library's pages built for the day that begins (`library_build`,
    RFC 0047 §8), so `serve --built` answers every door from a file. A server running with built pages
    builds them itself once the close has ended (`library_build.Rebuilder`): left to it, in one line.
    Built pages are a lab: only where the owner turned them on (`serve --built` or `serve --build` left a
    manifest), and otherwise one line saying so. Never an error of the run: a build another process
    holds, or one that fails, is one line, and the server answers from the last build. What it did, in a
    few words, for the summary line."""
    from ..contrib import library_build

    if not library_build.allowed(lb):  # a sealed record (docs/sealing.md): nothing built, nothing kept
        library_build.clear(lb)
        print(f"library: {library_build.SEALED}")
        return "library off"
    if not (library_build.folder_of(lb) / library_build.MANIFEST).exists():
        print("library: not built (built pages are off; `logbook serve --built` turns them on)")
        return "library off"
    if library_build.server_builds(lb):  # it waits while this close runs, and builds when it has ended
        print("library: left to the server, which builds the pages when the close has ended")
        return "library left to the server"
    try:
        result = library_build.build(lb, workers=library_build.workers_default(lb), say=print)
    except library_build.Busy as e:
        print(f"library: {e}; not built now")
        return "library busy"
    except library_build.Sealed as e:
        print(f"library: {e}")
        return "library off"
    except Exception as e:  # the record is closed and synced; the pages are the next build's
        print(f"library: the build failed: {type(e).__name__}: {e}")
        return "library failed"
    failed = f", {len(result.failed):,} failed" if result.failed else ""
    print(f"library: {result.pages:,} pages, {result.written:,} written{failed}, in {result.seconds} s")
    if result.slowest:
        print(f"  {result.slowest_text()}")
    return "library built"


def _people_ahead(lb: Logbook) -> str:
    """The close's fourth step: the people read once (`people_ahead.close`, ADR 0027), placed by the
    rules of `policy/review.json` when the owner's file is there, the review queue, the merge proposals
    and the priority ranking kept so the three commands answer from them, and the Today page's line in
    `state/people-today.json`. Never an error of the run. What it did, in a few words, for the summary."""
    from ..contrib import people_ahead
    from .people import render_listing

    try:
        done = people_ahead.close(Logbook(lb.root), render_listing)
    except Exception as e:  # the record is closed and synced; the people are read again when asked
        print(f"people: not read ahead: {type(e).__name__}: {e}")
        return "people not read"
    return f"people {done.placed} placed, {done.for_you} for you"


def _dream_catch_up(lb: Logbook) -> str:
    """The close's second step: `dream --catch-up`, run in this process through the dream command's
    own arguments, when this version has the command and `policy/crossing.json` has a `dream` entry.
    The command is imported here and nowhere else, so a version without it, or a record whose policy
    names no dream, is one line saying so and never an error. What it did, in a few words, for the
    summary line."""
    import importlib

    try:
        command = importlib.import_module(DREAM_COMMAND)
    except ModuleNotFoundError as e:
        if e.name != DREAM_COMMAND:
            raise
        print("dream: this version has no dream command; nothing to catch up")
        return "no dream command"
    try:
        named = DREAM_ENTRY in policy.read(lb.root)
    except policy.PolicyError as e:
        print(f"dream: {e}; nothing caught up")
        return "policy unreadable"
    if not named:
        print(f"dream: {policy.POLICY_FILE.as_posix()} has no {DREAM_ENTRY} entry; nothing to catch up")
        return f"no {DREAM_ENTRY} entry"
    parser = argparse.ArgumentParser(prog="logbook")
    command.dream_arguments(parser.add_subparsers(dest="cmd"))
    args = parser.parse_args(["dream", "--catch-up"])
    try:
        args.fn(args)
    except SystemExit as e:
        status = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        return "dream caught up" if status == 0 else f"dream --catch-up exit {status}"
    except Exception as e:  # the close goes on: a draft is a proposal, never the run's failure
        print(f"dream: --catch-up: {e}", file=sys.stderr)
        return "dream --catch-up failed"
    return "dream caught up"


def _under_root(lb: Logbook, path: Path) -> str:
    """`state/last-run.json`: a path inside the record said relative to it, never the owner's home."""
    try:
        return path.relative_to(lb.root).as_posix()
    except ValueError:
        return str(path)


def _restore_test_state(lb: Logbook) -> Any:
    """The last restore test, or None: none yet, or a file that is not the shape (doctor names it)."""
    from ..contrib import backup

    try:
        return backup.read_restore_test(lb.root)
    except ValueError:
        return None


def _restore_test_lines(lb: Logbook, result: Any) -> None:
    """What `backup --restore-test` prints, printed here too (`logbook.commands.record`)."""
    from .record import _say_restore_test

    _say_restore_test(lb, result)


def _all_order_text(live: list[adapters.LiveAdapter]) -> str:
    """`sync --all`'s first line: the order, and why the slow source comes last."""
    quick = [a.NAME for a in live if a.NAME not in SLOW_LAST]
    slow = [a.NAME for a in live if a.NAME in SLOW_LAST]
    if not slow:
        return f"running {', '.join(quick)}"
    return (
        f"running {', '.join(quick)}, then {', '.join(slow)} last"
        " (a photo library walk can take hours and never holds up the others)"
    )


def _unconfigured(adapter: adapters.LiveAdapter) -> str | None:
    """Why `sync --all` leaves a source out, or None when it is configured: none of its variables
    set (`LOGBOOK_IMMICH_URL, LOGBOOK_IMMICH_KEY not set`), one still missing (`set
    LOGBOOK_IMMICH_KEY`), or a value its `configure` refuses. A source whose variables are all
    optional (`imessage`) joins the run once the owner sets one of them."""
    if not adapter.ENV:
        return "takes no variables; run it by name"
    if not any(os.environ.get(v, "").strip() for v in adapter.ENV):
        return f"{', '.join(adapter.ENV)} not set"
    try:
        config = adapter.configure(os.environ)
    except ValueError as e:
        return str(e)
    if config is None:
        from ..contrib import adapters

        return f"set {adapters.needs(adapter, os.environ)}"
    return None


def _sync_schedule(a: argparse.Namespace) -> None:
    """`sync --install-schedule`: `logbook sync --scheduled` at 00:00, 12:00 and 18:00 local and `sync
    --scheduled --close` at 06:00, as two launchd agents (macOS) or two systemd user timers (Linux), the
    plists or units printed before they are written, nothing written outside that one directory, then
    handed to the scheduler (or, when it is not on PATH, the commands to run said); installing again
    moves an older schedule to the four runs. `--uninstall-schedule`: the reverse, every file of the
    schedule. With `--system`, daemons or system units that run as this user from boot, written to the
    home directory, the sudo commands that install or remove them printed and never run, as `serve
    --install-service --system` does; refused as root. The record found now is the one the jobs are
    pointed at (`LOGBOOK_HOME`). Installing names this machine the record's home in `state/home.json`
    (ADR 0022: the one machine that writes; `doctor` reads it); uninstalling leaves that as it is,
    since home moves by copying the record, not by a flag."""
    from ..contrib import service

    if a.install_schedule and a.uninstall_schedule:
        print("sync: --install-schedule or --uninstall-schedule, not both", file=sys.stderr)
        sys.exit(2)
    flag = "--install-schedule" if a.install_schedule else "--uninstall-schedule"
    others = (
        a.name,
        a.all or None,
        a.dry_run or None,
        a.since,
        a.listen,
        a.until,
        a.restart or None,
        getattr(a, "videos", False) or None,
    )
    if any(x is not None for x in others) or getattr(a, "scheduled", False) or getattr(a, "close", False):
        print(f"sync: {flag} takes no source and no other option", file=sys.stderr)
        sys.exit(2)
    system_wide = bool(getattr(a, "system", False))
    if system_wide and service.running_as_root():
        print(
            f"sync: {flag} --system: run it as the user the schedule is to run as, not as root; it prints"
            " the sudo commands itself",
            file=sys.stderr,
        )
        sys.exit(2)
    lb = Logbook.find()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    evening_hour = schedule.evening_hour_of(os.environ, Path.home(), print)

    def planned(quick: bool) -> schedule.Plan:
        return schedule.plan(
            schedule.system(),
            Path.home(),
            sys.executable,
            lb.root,
            Path(xdg).expanduser() if xdg else None,
            user=service.user_name() if system_wide else None,
            system_root=service.SYSTEM_ROOT,
            evening_hour=evening_hour,
            quick=quick,
        )

    try:
        plan = planned(True)
        if not getattr(a, "quick", False) and not schedule.has_quick(plan):
            plan = planned(False)  # neither asked for nor there: a ten-minute job there stays, or goes too
    except schedule.ScheduleError as e:
        print(f"sync: {flag}: {e}", file=sys.stderr)
        sys.exit(2)
    if a.uninstall_schedule:
        _uninstall_schedule(plan, flag)
        return
    replacing = any(path.exists() for path in (plan.copies or tuple(plan.files)))
    schedule.install(plan, print)
    for text in schedule.summary(plan, replacing=replacing):
        print(text)
    now, before = home.write(lb.root)
    moved = (
        f" (it was {before.host})"
        if before is not None and not home.same_machine(before.host, now.host)
        else ""
    )
    print(f"home: this machine ({now.host}) is the record's home since {now.since}{moved}; state/home.json")
    if plan.system_wide:
        return
    problem = schedule.run(plan.activate, plan.tool, print)
    if problem is not None:
        print(f"sync: {flag}: {problem}", file=sys.stderr)
        sys.exit(1)


def _uninstall_schedule(plan: schedule.Plan, flag: str) -> None:
    """The user's agents or timers: stopped by the scheduler, their files unlinked, whichever of them
    are there (an older schedule had the runs' file alone). For `--system`: the files in the home
    directory unlinked, and the sudo commands that stop the jobs and remove the system's copies printed,
    never run."""
    if plan.system_wide:
        removed = schedule.uninstall(plan)
        for path in removed:
            print(f"removed {path}")
        if not any(path.exists() for path in plan.copies):
            if not removed:
                print(f"no schedule installed ({plan.copies[0].parent})")
            return
        where = plan.copies[0].parent
        print(f"the schedule is installed in {where}; to stop and remove it, as an administrator:")
        for command in plan.remove_by_hand:
            print(f"  {command.text}")
        return
    if not any(path.exists() for path in plan.files):
        print(f"no schedule installed ({plan.directory})")
        return
    problem = schedule.run(plan.deactivate, plan.tool, print)
    for path in schedule.uninstall(plan):
        print(f"removed {path}")
    if problem is not None:
        print(f"sync: {flag}: {problem}", file=sys.stderr)
        sys.exit(1)


def _sync_source(a: argparse.Namespace) -> None:
    """One source's pull, under the record's writer lock for the whole of it, the walk included
    (#234): a second writer waits or, with --no-wait, refuses. A source of a scheduled run (`wrote`, set
    by `_run_source`) is read with the writer lock free and taken for each batch alone
    (`append_shared`): a photo walk of hours, or a slow mail server, keeps nobody from writing. Either
    way one run at a time reads a source (`Logbook.reading`). A dry run appends nothing and takes no
    lock."""
    if a.dry_run:
        _sync_one(a)
        return
    lb = Logbook.find()
    name = "drive-videos" if getattr(a, "videos", False) else a.name  # its own state file
    with lb.reading(name, wait=getattr(a, "wait_for_source", None)):
        if getattr(a, "wrote", None) is not None:
            _sync_one(a)
            return
        with lb.writer():
            _sync_one(a)


def _sync_one(a: argparse.Namespace) -> None:
    """Pull from a live source since its stored watermark (or --since), append, advance the watermark.
    The watermark is the source's own clock (adapter.watermark), not the event time, so late uploads of
    old items are still picked up. It lives in <root>/state/<name>.json — bookkeeping, not the record."""
    from ..contrib import adapters
    from ..contrib.adapters import ais
    from ..contrib.adapters import weather as weather_adapter

    adapter = _videos_adapter(a) if getattr(a, "videos", False) else adapters.live(a.name)
    if adapter is None:
        known = ", ".join(x.NAME for x in adapters.live_adapters()) or "none"
        print(f"sync: no live source named {a.name!r} (known: {known})", file=sys.stderr)
        sys.exit(2)
    if adapter.NAME == weather_adapter.NAME:  # a window of local days from the record, not a watermark pull
        _sync_weather(a)
        return
    if getattr(a, "relations_backfill", False):  # `cmd_sync` let it through for notion alone
        _sync_relations_backfill(a, adapter)
        return
    listens = _takes(adapter, "listen_s", live=True)  # a source that listens to a stream for a window (ais)
    listen_s = _listen_flag(a, listens)
    networks = getattr(a, "networks", None)  # `setup` builds its own namespace without the flag
    if networks is not None and not _takes(adapter, "networks", live=True):
        print(
            f"sync: --networks is for a source that bridges several networks (beeper), not {a.name}",
            file=sys.stderr,
        )
        sys.exit(2)
    lb = Logbook.find()
    if _say_disabled(lb, adapter.NAME):  # before the variables: a switched-off source needs none
        return
    if getattr(a, "videos", False):  # its own name from here on: its lines, its watermark, its summary
        a = argparse.Namespace(**{**vars(a), "name": adapter.NAME})
    try:
        config = adapter.configure(os.environ)
    except ValueError as e:
        print(f"sync: {a.name}: {e}", file=sys.stderr)
        sys.exit(2)
    if config is None:
        print(f"sync: {a.name}: set {adapters.needs(adapter, os.environ)}", file=sys.stderr)
        sys.exit(2)
    if a.since is not None and not _is_rfc3339(a.since):
        print(
            f"sync: --since must be RFC3339 UTC, e.g. 2026-03-01T00:00:00Z, not {a.since!r}", file=sys.stderr
        )
        sys.exit(2)
    if not a.dry_run:  # before a request: a dry run writes nothing, so it needs no identity
        _require_identity_for_mixed_tiers(lb, adapter, "sync")
    state_path = lb.root / "state" / f"{a.name}.json"
    state = _read_state(state_path)
    stored = state.get("since")
    since, resumed_from_record = _start(lb, adapter, config, a.since, stored)
    walks = _takes(adapter, "walk", live=True)
    resumes = walks and bool(getattr(adapter, "RESUMES", False))  # the checkpoint is its lasting resume state
    restart = bool(getattr(a, "restart", False))  # `setup` builds its own namespace without the flag
    if restart and not walks:
        print(
            f"sync: --restart is for a source that walks a library (immich, mail, gmail), not {a.name}",
            file=sys.stderr,
        )
        sys.exit(2)
    if restart and a.since is not None:
        print("sync: give --restart (the whole library again) or --since, not both", file=sys.stderr)
        sys.exit(2)
    if restart:  # the whole library again, whatever the watermark says; the checkpoint goes too
        since, resumed_from_record = None, None
    own_state = resumes and bool(state.get(ResumeState.KEY))  # it carries on from its own marks
    bound: first_run.Window | None = getattr(a, "first_run", None)  # given by `sync --scheduled` alone
    from_bound = False  # this run starts where a first scheduled run was bounded to
    if bound is not None and a.since is None and not restart and bool(getattr(adapter, "HISTORY", True)):
        begin = first_run.start(state, since, resumed_from_record, bound, resumes)
        since, resumed_from_record = begin.since, begin.resumed_from_record
        from_bound = begin.bounded is not None or begin.from_mark
        if begin.bounded is not None and not a.dry_run:  # before the pull: a run that fails leaves it
            _write_state(state_path, {**state, first_run.KEY: {"from": bound.since, "day": bound.day}})
            print(
                f"{a.name}: first scheduled run read from {bound.day}; for the history run"
                f" `logbook sync {a.name} --since <date>`"
            )
    seen: dict[str, Any] = {
        "count": 0,
        "first": None,
        "last": None,
        "watermark": None,
        "provenance": Counter(),
        "kinds": Counter(),
    }
    counts: dict[str, int] = {}
    unit = str(getattr(adapter, "UNIT", "assets"))
    item = unit.removesuffix("s")  # one of them: a point, a message, an asset
    options: dict[str, Any] = {}
    total: int | None = None
    walk: WalkState | None = None
    if walks:  # before the walk: how many there are, how many are here, and where it resumes
        total = _total(adapter, config)
        source = _source(adapter)  # `gmail` writes `mail` lines
        with lb.index() as idx:
            in_record = next((int(s["lines"]) for s in idx.sources() if s["source"] == source), 0)
        if resumes:  # the source never claims a total: what it holds is said per folder as it goes
            print(f"{a.name}: {in_record:,} {unit} already in the record")
        else:
            on_server = "total unknown" if total is None else f"{total:,} {unit} on the server"
            print(f"{a.name}: {on_server}, {in_record:,} already in the record")
        walk = (
            ResumeState(state_path, since, restart=restart)
            if resumes
            else WalkState(state_path, since, restart=restart)
        )
        options["walk"] = walk
        for text in walk.notices(unit, total):
            print(f"  {text}", file=sys.stderr)
        if walk.checkpoint is not None and walk.checkpoint.get("watermark"):
            seen["watermark"] = str(walk.checkpoint["watermark"])
    if _takes(adapter, "store", live=True) and not a.dry_run:
        options["store"] = lb.attach
    if _takes(adapter, "lookup", live=True):
        options["lookup"] = _lookup(lb)
    if _takes(adapter, "existing", live=True):
        options["existing"] = _existing(lb)
    if _takes(adapter, "lines", live=True):  # heard: the record's own listens and watches
        options["lines"] = _lines(lb)
    if _takes(adapter, "fetch_entry", live=True):  # heard: what the policy lets it fetch (S9)
        options["fetch_entry"] = policy.heard_fetch(lb.root)
    if _takes(adapter, "held", live=True):  # mail: what any mail road wrote, by Message-ID
        from ..contrib import mail_lookup

        options["held"] = mail_lookup.Lookup(lb)
    if _takes(adapter, "previous", live=True):
        options["previous"] = _previous(lb, adapter)
    if _takes(adapter, "recorded", live=True):
        options["recorded"] = _recorded(lb, adapter)
    if _takes(adapter, "timezone", live=True):
        options["timezone"] = lb.meta["timezone"]
    if _takes(adapter, "owner_emails", live=True):
        options["owner_emails"] = list(lb.meta.get("owner_emails") or [])
    if _takes(adapter, "owner_aliases", live=True):
        options["owner_aliases"] = _owner_aliases(lb, "sync")
    if _takes(adapter, "agents", live=True):
        options["agents"] = _agents(lb, "sync")
    cache: dict[str, Any] | None = None  # what the source looked up and need not ask again; not the record
    cache_path = state_path.with_name(f"{a.name}-cache.json")
    if _takes(adapter, "cache", live=True):
        cache = _read_cache(cache_path)
        options["cache"] = cache
    if _takes(adapter, "notice", live=True):  # a line of its own on stderr, under the progress lines
        options["notice"] = lambda text: print(f"  {text}", file=sys.stderr)
    failed: list[str] = []  # one line per feed the adapter could not read, the others still pulled
    if _takes(adapter, "failed", live=True):
        options["failed"] = failed
    if _takes(adapter, "assets", live=True):
        options["assets"] = _registry(lb, "sync")
    if _takes(adapter, "wait_on_limits", live=True):  # a dry run stops on a quota answer, never waits
        options["wait_on_limits"] = not a.dry_run
    parse_networks = getattr(adapter, "networks", None)  # the adapter's own parser of the flag's value
    if networks is not None and parse_networks is not None:
        try:
            options["networks"] = parse_networks(networks)
        except ValueError as e:
            print(f"sync: {a.name}: {e}", file=sys.stderr)
            sys.exit(2)
    marks: dict[str, str] | None = None  # a watermark per conversation, the adapter's to raise
    if _takes(adapter, "marks", live=True):
        marks = _marks(state_path) if a.since is None else {}  # --since: every conversation starts there
        options["marks"] = marks
    status: dict[str, Any] = {}  # what a listening source reports: messages per asset, reconnects, Ctrl-C
    if listens:
        zone = ZoneInfo(str(lb.meta["timezone"]))
        if a.until is not None:
            try:
                listen_s = ais.seconds_until(a.until, zone, datetime.now(zone))
            except ValueError as e:
                print(f"sync: --until {e}", file=sys.stderr)
                sys.exit(2)
            print(
                f"  listening until {a.until.strip()} {zone.key} ({_window_text(listen_s)})", file=sys.stderr
            )
        else:
            listen_s = listen_s if listen_s is not None else float(getattr(config, "listen_s", 0.0))
            print(f"  listening for {_window_text(listen_s)}", file=sys.stderr)
        options["listen_s"] = listen_s
        options["status"] = status
    group: Callable[[dict[str, Any]], str] | None = getattr(adapter, "group", None)
    seen["groups"] = Counter()
    seen["group_marks"] = {}  # the largest watermark per group, kept in the state when GROUP_MARKS
    already_in_group: Counter[str] = Counter()
    report = _page_progress(unit, status, total=total, since=since, walks=walks)
    read = [0]  # what the progress lines counted: a source that yields only once every page is in

    def progress(count: int, elapsed: float) -> None:
        read[0] = count
        report(count, elapsed)

    drafts = _watch(
        adapter.pull(config, since, progress=progress, counts=counts, **options),
        adapter.watermark,
        seen,
        group,
    )
    try:
        if a.dry_run:
            for _ in drafts:
                pass
        else:
            skip = (lambda d: already_in_group.update([group(d)])) if group else None
            commit = walk.commit if walk is not None else None
            wrote: list[int] | None = getattr(a, "wrote", None)  # a scheduled run's: the record is shared
            if wrote is not None:
                n = lb.append_shared(drafts, skipped=skip, committed=commit, wrote=wrote.append)
            else:  # the page lines above are the progress; one stream, not two
                n = lb.append_many(drafts, skipped=skip, committed=commit)
    except (OSError, ValueError) as e:  # urllib's errors are OSErrors, a malformed page a ValueError;
        said = str(e)  # what was pulled before is checkpointed
        if a.dry_run and isinstance(e, adapters.LimitReached):  # told not to wait, and it did not
            so_far = f", {read[0]:,} {unit} read" if read[0] else ""
            said = f"dry run stopped at the source's limit after {seen['count']:,} lines{so_far}: {e}"
        print(f"sync: {a.name}: {said}", file=sys.stderr)
        sys.exit(1)
    if walk is not None and not a.dry_run:
        walk.finish()  # the walk completed: the checkpoint goes, the watermark below takes over
    if cache is not None and not a.dry_run:
        _write_state(cache_path, cache)
    for problem in failed:
        print(f"sync: {a.name}: {problem}", file=sys.stderr)
    where = f"since {since}" if since else "from the beginning"
    pending = counts.get("pending", 0)
    skipped = {k: v for k, v in counts.items() if k != "pending"}
    if resumed_from_record is not None:
        print(
            f"  starting from the record's newest {a.name} {item}, {resumed_from_record}, less the lookback"
        )
    if a.dry_run:
        print(f"{a.name}: {seen['count']:,} lines {where} (dry run, nothing written)")
        if seen["count"]:
            print(f"  first {seen['first']}  last {seen['last']}  watermark {seen['watermark'] or '-'}")
            for provenance, count in sorted(seen["provenance"].items()):
                if provenance != "-":
                    print(f"  {provenance}: {count}")
            if len(seen["kinds"]) > 1:
                for kind, count in sorted(seen["kinds"].items()):
                    print(f"  {kind}: {count}")
        for name, count in seen["groups"].items():
            print(f"  {name}: {count} seen")
        _report_skipped(skipped)
        _report_pending(pending)
        _report_listening(status)
        if failed:
            sys.exit(1)
        if status.get("interrupted"):
            sys.exit(130)
        return
    mark = seen["watermark"]
    if walk is not None and mark is not None and mark > walk.started:
        mark = walk.started  # never past the moment the walk began: what changed since is pulled next time
    if failed:  # a feed that was not read may hold changes older than the lookback: try again from here
        kept = f" (kept: {len(failed)} {'feed' if len(failed) == 1 else 'feeds'} failed)"
        mark = stored
    elif mark is not None and (stored is None or mark > stored or _marks_moved(state_path, marks)):
        kept = ""  # a watermark never moves backwards; one per conversation that did is written too
        _write_state(state_path, _state(state_path, adapter, mark, seen, marks))
        mark = max(mark, stored) if stored is not None else mark
    else:
        kept = ""
        mark = stored
    if not failed and not status.get("interrupted"):
        history_read = not from_bound and _reads_back(state_path, a.since, restart, since, stored, own_state)
        _settle_first_run(state_path, history_read)
    already = seen["count"] - n
    if isinstance(walk, ResumeState):  # the marks are the source's own, per folder, said below
        tail = f"; marks in {_under_root(lb, state_path)}"
    else:
        tail = f"; watermark {mark or since or '-'}{kept}"
    print(
        f"{a.name}: {n:,} new lines of {seen['count']:,} seen {where}"
        + (f" ({already:,} already in the record)" if already else "")
        + tail
    )
    if isinstance(walk, ResumeState):
        for text in walk.describe(getattr(adapter, "describe", None)):
            print(f"  {text}")
    for name, count in seen["groups"].items():
        print(f"  {name}: {count - already_in_group[name]} new of {count} seen")
    _report_skipped(skipped)
    _report_pending(pending)
    _report_listening(status)
    if failed:
        sys.exit(1)
    if status.get("interrupted"):  # what was heard is written and summed up above; the shell still learns
        sys.exit(130)


def _sync_relations_backfill(a: argparse.Namespace, adapter: adapters.LiveAdapter) -> None:
    """`sync notion --relations-backfill [--since DAY] [--dry-run]`: one `relations` line per
    database row whose relations the record does not hold yet (`adapters.notion.backfill`), for the
    rows last edited since the local day `--since` names (every row without it). A dry run counts
    them and writes nothing. The watermark and the state file are never touched: the sync's own
    walk goes on from where it was. A failure (Notion refusing the token, a rate limit that does not
    lift) stops on one line, exit 1, the lines already written kept: the next backfill writes only
    what is still missing."""
    from ..contrib import adapters
    from ..contrib.adapters import notion

    for flag, given in (
        ("--restart", getattr(a, "restart", False)),
        ("--listen", getattr(a, "listen", None)),
        ("--until", getattr(a, "until", None)),
        ("--networks", getattr(a, "networks", None)),
    ):
        if given:
            print(f"sync: {flag} does not go with --relations-backfill", file=sys.stderr)
            sys.exit(2)
    lb = Logbook.find()
    if _say_disabled(lb, adapter.NAME):
        return
    try:
        config = notion.configure(os.environ)
    except ValueError as e:
        print(f"sync: {a.name}: {e}", file=sys.stderr)
        sys.exit(2)
    if config is None:
        print(f"sync: {a.name}: set {adapters.needs(adapter, os.environ)}", file=sys.stderr)
        sys.exit(2)
    zone = ZoneInfo(str(lb.meta["timezone"]))
    since: str | None = None
    if a.since is not None:
        try:
            first = parse_day(a.since)
        except ValueError:
            print(
                f"sync: --since with --relations-backfill is a local day, YYYY-MM-DD, not {a.since!r}",
                file=sys.stderr,
            )
            sys.exit(2)
        midnight = datetime.combine(first, datetime.min.time(), tzinfo=zone)
        since = midnight.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    where = f"since {a.since}" if a.since is not None else "from the beginning"
    counts: dict[str, int] = {}
    seen = 0

    def counted(draft: dict[str, Any]) -> dict[str, Any]:
        nonlocal seen
        seen += 1
        return draft

    drafts = (
        counted(d)
        for d in notion.backfill(
            config,
            since,
            progress=_page_progress(str(notion.UNIT)),
            counts=counts,
            timezone=zone.key,
            previous=_previous(lb, adapter),
            notice=lambda text: print(f"  {text}", file=sys.stderr),
        )
    )
    try:
        if a.dry_run:
            for _ in drafts:
                pass
        else:
            n = lb.append_many(drafts)
    except (OSError, ValueError) as e:  # what was taken before is written: the next run carries on
        print(f"sync: {a.name}: {e}", file=sys.stderr)
        sys.exit(1)
    if a.dry_run:
        print(
            f"{a.name}: {seen:,} rows whose relations the record does not hold yet, {where}"
            " (dry run, nothing written)"
        )
    else:
        already = seen - n
        print(
            f"{a.name}: {n:,} new lines of {seen:,} rows whose relations the record did not hold, {where}"
            + (f" ({already:,} already in the record)" if already else "")
            + "; the watermark untouched"
        )
    _report_skipped(counts)


def _videos_adapter(a: argparse.Namespace) -> adapters.LiveAdapter:
    """`sync drive --videos`: the family's video folder (`logbook.contrib.adapters.drive_videos`), a
    source of its own (`drive-videos`) that `sync --all` does not run; refused, exit 2, for any other
    source."""
    from ..contrib.adapters import drive_videos

    if a.name != "drive":
        print(
            f"sync: --videos is drive's: `logbook sync drive --videos` lists the family's video folder,"
            f" not {a.name}",
            file=sys.stderr,
        )
        sys.exit(2)
    return drive_videos  # type: ignore[return-value]


WEATHER_LOOKBACK_DAYS = 7  # a run without --since starts this far before the last day it covered


def _sync_weather(a: argparse.Namespace) -> None:
    """`sync weather [--since DAY] [--until DAY] [--dry-run]`: for every local day of the window, the
    owner's overnight stay and every stay of three hours or more, each place rounded to a tenth of a
    degree (`weather.clusters`), the daily values fetched from Open-Meteo once per cluster and run of
    days and cached under `inbox/weather/` (`adapters.weather.pull`), one `weather/v1` line per
    cluster-day appended; a re-run refetches nothing and appends nothing already there. The window
    defaults to yesterday on the first run; after that, to the days since the last day covered
    (`state/weather.json`, less a week's lookback for points that arrive late, never before the first
    day a run covered, its `from`), up to yesterday. `--since` backfills. A dry run plans and counts
    and neither fetches nor writes. Nothing runs unless `LOGBOOK_WEATHER` is on, by name as in `sync
    --all`: it is the source's one setting, and without it nothing is asked of anyone."""
    from ..contrib.adapters import weather as weather_adapter

    if a.listen is not None:
        print("sync: --listen is for a source that listens to a stream (ais), not weather", file=sys.stderr)
        sys.exit(2)
    if getattr(a, "restart", False):
        print("sync: --restart is for a source that walks a library (immich), not weather", file=sys.stderr)
        sys.exit(2)
    lb = Logbook.find()
    if _say_disabled(lb, weather_adapter.NAME):
        return
    try:
        on = weather_adapter.configure(os.environ) is not None
    except ValueError as e:
        print(f"sync: weather: {e}", file=sys.stderr)
        sys.exit(2)
    if not on:
        print(
            f"sync: weather: off; set {weather_adapter.ENV[0]}=1 to fetch the weather of your days"
            " (nothing is asked without it)",
            file=sys.stderr,
        )
        sys.exit(2)
    state_path = lb.root / "state" / f"{weather_adapter.NAME}.json"
    state = _read_state(state_path)
    stored, covered_from = state.get("since"), state.get("from")
    try:
        window = _weather_window(
            lb,
            a.since,
            a.until,
            stored if isinstance(stored, str) else None,
            covered_from if isinstance(covered_from, str) else None,
        )
    except ValueError as e:
        print(f"sync: weather: {e}", file=sys.stderr)
        sys.exit(2)
    if window is None:
        print("weather: no days to cover (the record has no location lines, or none before today)")
        return
    first, last = window
    try:
        clusters = weather_reader.clusters(lb, first, last)
    except stays.SettingsError as e:
        print(f"sync: weather: {e}", file=sys.stderr)
        sys.exit(2)
    days = len(day_range(first, last))
    cache = lb.root.joinpath(*weather_adapter.CACHE_DIR.parts)
    tz = str(lb.meta["timezone"])
    today = date.fromisoformat(_today())
    span = f"{first} {EN_DASH} {last}"
    if a.dry_run:
        to_fetch = weather_adapter.outstanding(clusters, cache)
        requests = weather_adapter.plan(to_fetch, today)
        print(
            f"weather: {len(clusters)} cluster-days over {_plural(days, 'day')} {span}, "
            f"{len(clusters) - len(to_fetch)} cached, {len(to_fetch)} to fetch in "
            f"{_plural(len(requests), 'request')} (dry run, nothing written)"
        )
        return
    from_cache = len(clusters) - len(weather_adapter.outstanding(clusters, cache))
    counts: dict[str, int] = {}
    failed: list[str] = []
    seen = 0

    def counted(draft: dict[str, Any]) -> dict[str, Any]:
        nonlocal seen
        seen += 1
        return draft

    fetched: list[int] = [0]

    def progress(n: int, elapsed: float) -> None:
        fetched[0] = n
        _page_progress(weather_adapter.UNIT)(n, elapsed)

    drafts = (
        counted(d)
        for d in weather_adapter.pull(
            weather_adapter.Config(),
            progress=progress,
            counts=counts,
            clusters=clusters,
            cache=cache,
            timezone=tz,
            failed=failed,
            today=today,
        )
    )
    try:
        n = lb.append_many(drafts)
    except (OSError, ValueError) as e:
        print(f"sync: weather: {e}", file=sys.stderr)
        sys.exit(1)
    for problem in failed:
        print(f"sync: weather: {problem}", file=sys.stderr)
    already = seen - n
    print(
        f"weather: {n} new lines of {seen} seen for {_plural(days, 'day')} {span}"
        + (f" ({already} already in the record)" if already else "")
        + f"; {_plural(fetched[0], 'request')}, {from_cache} cluster-days from the cache"
    )
    _report_skipped(counts)
    if failed:
        sys.exit(1)
    since = last if stored is None or last > str(stored) else str(stored)
    begun = first if not isinstance(covered_from, str) else min(first, covered_from)
    if (since, begun) != (stored, covered_from):
        _write_state(
            state_path,
            {"source": weather_adapter.NAME, "since": since, "from": begun, "updated_at": now_utc()},
        )


def _weather_window(
    lb: Logbook, since: str | None, until: str | None, stored: str | None, covered_from: str | None = None
) -> tuple[str, str] | None:
    """The local days `sync weather` covers: `--since` to `--until`, each a day; without `--until`,
    yesterday; without `--since`, a week before the last day covered but never before the first day a
    run covered (`covered_from`), or yesterday alone on the first run — the record's past is asked
    about only by name, with `--since`. None when nothing is left to cover. ValueError for a day that
    is not one or a window that runs backwards."""
    for text in (since, until):
        if text is not None:
            try:
                parse_day(text)
            except ValueError:
                raise ValueError(f"days are YYYY-MM-DD, not {text!r}") from None
    yesterday = (date.fromisoformat(_today()) - timedelta(days=1)).isoformat()
    last = until if until is not None else yesterday
    if since is not None:
        first = since
    elif stored is not None:
        first = (date.fromisoformat(stored) - timedelta(days=WEATHER_LOOKBACK_DAYS)).isoformat()
        if covered_from is not None:
            first = max(first, covered_from)
    else:
        first = last
    if last < first:
        if since is not None and until is not None:
            raise ValueError(f"range runs backwards: {since} > {until}")
        return None
    return first, last


def _listen_flag(a: argparse.Namespace, listens: bool) -> float | None:
    """`--listen SECONDS` as a number, None when not given; exits 2 when the source does not listen,
    when both --listen and --until are given, or when the seconds are not a number above 0.
    `--until` is turned into seconds later, once the record's zone is known."""
    from ..contrib.adapters import ais

    if a.listen is None and a.until is None:
        return None
    if not listens:
        print(
            f"sync: --listen and --until are for a source that listens to a stream (ais), not {a.name}",
            file=sys.stderr,
        )
        sys.exit(2)
    if a.listen is not None and a.until is not None:
        print("sync: give --listen or --until, not both", file=sys.stderr)
        sys.exit(2)
    if a.listen is None:
        return None
    try:
        return ais.seconds(a.listen)
    except ValueError as e:
        print(f"sync: --listen {e}", file=sys.stderr)
        sys.exit(2)


def _report_listening(status: Mapping[str, Any]) -> None:
    """How a listening source's run went, after the counts: the reconnects, if any."""
    n = int(status.get("reconnects", 0))
    if n:
        print(f"  reconnected {'once' if n == 1 else f'{n} times'}")


def sources_arguments(sub: Subparsers) -> None:
    """`logbook doctor sources` (`logbook sources` until 0.6)."""
    s = sub.add_parser(
        "sources",
        help="every adapter, file and live, and whether policy/import.json has disabled it;"
        " --gaps: where each source went quiet",
    )
    s.add_argument(
        "--gaps",
        action="store_true",
        help="per source with lines: its last line's time, the longest silent stretch and the days with"
        " no line, from the index",
    )
    s.add_argument(
        "--since",
        metavar="YYYY-MM-DD",
        help="with --gaps: the range starts here (default: each source's first line)",
    )
    s.add_argument(
        "--expect",
        nargs="+",
        metavar="SOURCE",
        help="with --gaps: only these sources; one silent for a day or more, or with no line, is flagged"
        " and the command exits 1",
    )
    s.add_argument("--json", action="store_true", help="with --gaps: the report as JSON")
    s.set_defaults(fn=cmd_sources)


def cmd_sources(a: argparse.Namespace) -> None:
    """`sources`: every adapter this build has, file and live, with its state under
    `policy/import.json` — `enabled`, or `disabled (<reason>)`; then any disabled name that is no
    adapter, so a typo in the file is seen rather than silently ignored.

    `sources --gaps [--since DAY] [--expect SOURCE...] [--json]`: where each source went quiet, from
    the index alone (`gaps.report`, the rules are there) — per source its lines in the range, its
    last line's time, the longest silent stretch and the days with no line. With `--expect` only
    those sources are shown, a flagged one marked `!`, and the command exits 1 when any is flagged,
    so a cron job can say so. Nothing is written."""
    from ..contrib import adapters

    if not a.gaps and (a.since is not None or a.expect is not None or a.json):
        print("sources: --since, --expect and --json go with --gaps", file=sys.stderr)
        sys.exit(2)
    lb = Logbook.find()
    if a.gaps:
        try:
            data = gaps.report(lb, since=a.since, expect=a.expect)
        except ValueError as e:
            print(f"sources: {e}", file=sys.stderr)
            sys.exit(2)
        if a.json:
            print(json.dumps(data, indent=2))
        else:
            for text in gaps.rows(data):
                print(text)
        if data["flagged"]:
            sys.exit(1)
        return
    disabled = _disabled(lb)
    kinds: dict[str, list[str]] = {}
    for file_adapter in adapters.file_adapters():
        kinds.setdefault(file_adapter.NAME, []).append("file")
    for live_adapter in adapters.live_adapters():
        kinds.setdefault(live_adapter.NAME, []).append("live")
    for name in sorted(kinds):
        reason = disabled.get(name)
        state = "enabled" if reason is None else f"disabled ({reason})"
        print(f"{name:<20} {'+'.join(kinds[name]):<10} {state}")
    for name, reason in disabled.items():
        if name not in kinds:
            print(f"{name:<20} {'-':<10} disabled ({reason}); no adapter by that name in this build")
    n = len(kinds)
    off = sum(name in kinds for name in disabled)
    print(f"{n} adapters, {off} disabled; the list is {policy.import_path(lb.root)}")


def assets_arguments(sub: Subparsers) -> None:
    """`logbook setup assets` (`logbook assets` until 0.6)."""
    s = sub.add_parser("assets", help="the boats, aircraft and cars the record tracks (assets.json)")
    verbs = s.add_subparsers(dest="verb", required=True)
    v = verbs.add_parser("list", help="one line per registered asset")
    v.set_defaults(fn=cmd_assets)
    v = verbs.add_parser(
        "status", help="per asset, its last known position (time, place, speed) and how old that fix is"
    )
    v.add_argument("--json", action="store_true", help="the statuses as JSON")
    v.set_defaults(fn=cmd_assets)
    v = verbs.add_parser("add", help="register one asset")
    v.add_argument("id", help="the subject id its positions carry: lower-case letters, digits, hyphens")
    v.add_argument("--kind", required=True, choices=assets.KINDS)
    v.add_argument("--name", required=True, help="what you call it")
    v.add_argument("--mmsi", help="nine digits; `sync ais` asks aisstream.io for it")
    v.add_argument("--icao24", help="six hex digits; `sync adsb` asks OpenSky for it")
    v.add_argument("--registration", help="call sign or plate, free text")
    v.set_defaults(fn=cmd_assets)


def cmd_assets(a: argparse.Namespace) -> None:
    """`assets list`: one line per registered asset. `assets add`: register one (ADR 0018). The
    registry is <root>/assets.json, a setting of the record, outside the chain. `assets status`:
    per asset, its last known position (its latest standing location line, through the index,
    `logbook/contrib/asset_status.py`) and the age of that fix; a table in local time, or JSON."""
    lb = Logbook.find()
    try:
        if a.verb == "add":
            asset = assets.Asset(
                id=a.id, kind=a.kind, name=a.name, mmsi=a.mmsi, icao24=a.icao24, registration=a.registration
            )
            assets.add(lb.root, asset)
            print(_asset_row(asset))
            return
        registry = assets.read(lb.root)
        named = places.read(lb.root) if a.verb == "status" else []
    except (assets.AssetError, places.PlaceError) as e:
        print(f"assets: {e}", file=sys.stderr)
        sys.exit(2)
    if not registry:
        print(
            "no assets registered; register one with: logbook assets add <id> --kind "
            f"{'|'.join(assets.KINDS)} --name NAME [--mmsi N] [--icao24 HEX] [--registration REG]"
        )
        return
    if a.verb == "status":
        statuses = asset_status.read(lb, registry, named, datetime.now(UTC))
        if a.json:
            print(json.dumps({"assets": [s.to_json() for s in statuses]}, indent=2))
            return
        zone = ZoneInfo(str(lb.meta["timezone"]))
        for status in statuses:
            print(_status_row(status, zone))
        return
    for asset in registry:
        print(_asset_row(asset))


def _status_row(status: asset_status.Status, zone: ZoneInfo) -> str:
    """`<id> <kind> <name>  <local time>  <lat>,<lon>  near <place>, x km  <speed> m/s  <age> ago`,
    or `no fix yet`. The distance to the place is in metres under a kilometre."""
    head = f"{status.asset.id:<16} {status.asset.kind:<9} {status.asset.name:<24}"
    fix = status.fix
    if fix is None:
        return f"{head} no fix yet"
    when = datetime.fromisoformat(fix.at.replace("Z", "+00:00")).astimezone(zone).strftime("%Y-%m-%d %H:%M")
    parts = [when, f"{fix.lat:.4f},{fix.lon:.4f}"]
    if fix.near is not None:
        name, m = fix.near
        parts.append(f"near {name}, {m:.0f} m" if m < 1000 else f"near {name}, {m / 1000:.1f} km")
    if fix.speed_mps is not None:
        parts.append(f"{fix.speed_mps:.1f} m/s")
    parts.append(asset_status.age_text(fix.age_s))
    return f"{head} {'  '.join(parts)}"


def _asset_row(asset: assets.Asset) -> str:
    ids = [f"{key} {value}" for key in ("mmsi", "icao24") if (value := getattr(asset, key)) is not None]
    if asset.registration is not None:
        ids.append(asset.registration)
    return f"{asset.id:<16} {asset.kind:<9} {asset.name}" + (f"  ({', '.join(ids)})" if ids else "")


def _state(
    path: Path,
    adapter: adapters.LiveAdapter,
    mark: str,
    seen: dict[str, Any],
    marks: dict[str, str] | None = None,
) -> dict[str, Any]:
    """The state to store: the watermark and, for an adapter with GROUP_MARKS, one per group (per
    tracked asset), each merged with the stored one and never moved backwards; and, for a pull that
    took `marks`, the watermark per conversation it raised, merged the same way."""
    stored = _read_state(path).get("since")
    state: dict[str, Any] = {"since": mark if not isinstance(stored, str) else max(mark, stored)}
    bounded = first_run.mark(_read_state(path))  # until a run reads the history the bound left out
    if bounded is not None:
        state[first_run.KEY] = bounded
    if marks is not None:
        kept = _marks(path)
        for key, conversation_mark in marks.items():
            if key not in kept or conversation_mark > kept[key]:
                kept[key] = conversation_mark
        state["marks"] = dict(sorted(kept.items()))
    if getattr(adapter, "GROUP_MARKS", False):
        groups: dict[str, str] = dict(_read_state(path).get("groups") or {})
        for name, group_mark in seen["group_marks"].items():
            if name not in groups or group_mark > groups[name]:
                groups[name] = group_mark
        state["groups"] = dict(sorted(groups.items()))
    return state


def _reads_back(
    path: Path, given: str | None, restart: bool, since: str | None, stored: str | None, own_state: bool
) -> bool:
    """Whether this run, which completed, read the history a bounded first run left out
    (`first_run.reads_back`); False when the source has no such mark."""
    found = first_run.mark(_read_state(path))
    return found is not None and first_run.reads_back(found, given, restart, since, stored, own_state)


def _settle_first_run(path: Path, history_read: bool) -> None:
    """After a run that completed: the mark of a bounded first run goes when the run read the history
    (`doctor` names the source no more), else it says a run from it completed (`complete`), once."""
    state = _read_state(path)
    found = first_run.mark(state)
    if found is None:
        return
    if history_read:
        del state[first_run.KEY]
    elif found.get("complete"):
        return
    else:
        state[first_run.KEY] = {**found, "complete": True}
    _write_state(path, state)


def _marks(path: Path) -> dict[str, str]:
    """The stored watermark per conversation (`marks` in the state file), for a pull that takes it."""
    stored = _read_state(path).get("marks")
    return {str(k): str(v) for k, v in stored.items()} if isinstance(stored, dict) else {}


def _marks_moved(path: Path, marks: dict[str, str] | None) -> bool:
    """Whether a pull raised the watermark of any conversation past the stored one."""
    if not marks:
        return False
    kept = _marks(path)
    return any(key not in kept or mark > kept[key] for key, mark in marks.items())


def _lookup(lb: Logbook) -> Callable[[str, str], str | None]:
    """For a live adapter whose `pull` takes `lookup`: the id of the line with (source, raw_id), or
    None, read through the index, so a derived line can point at one already in the record."""

    def lookup(source: str, raw_id: str) -> str | None:
        with lb.index() as idx:
            return idx.line_id(source, raw_id)

    return lookup


def _lines(lb: Logbook) -> Callable[[str, str], list[dict[str, Any]]]:
    """For a live adapter whose `pull` takes `lines`: the record's lines of a kind from a local day on,
    in chain order, a retracted one left out, read through the index (`by_kind`, on kind and day), so
    a source of the record's own lines (`heard`: the listens and watches) never reads the log whole.
    A sealed line comes back opened when the identity is here."""

    def lines(kind: str, first_day: str) -> list[dict[str, Any]]:
        with lb.index() as idx:
            found = idx.by_kind(kind, first_day, None)
            retracted = retractions(idx.retractions())
        return [dict(line) for line in found if str(line["id"]) not in retracted]

    return lines


def _existing(lb: Logbook) -> Callable[[Iterable[tuple[str, str]]], set[tuple[str, str]]]:
    """For a live adapter whose `pull` takes `existing`: which of a batch of (source, raw_id) keys
    the record already holds, one SELECT through the index, so a source that can name its items
    before fetching them (`mail`: the Message-ID from the headers) never fetches a body the record
    would refuse."""

    def existing(keys: Iterable[tuple[str, str]]) -> set[tuple[str, str]]:
        with lb.index() as idx:
            return idx.existing(keys)

    return existing


def _previous(
    lb: Logbook, adapter: adapters.LiveAdapter
) -> Callable[[Iterable[str]], dict[str, list[dict[str, Any]]]]:
    """For a live adapter whose `pull` takes `previous`: per raw_id prefix of a batch, the payloads
    of the lines of its source (`_source`) and KIND the record holds under that prefix, in chain
    order, through the index, one opening per batch. What the record already says about an item,
    for a source that keeps no history of its own (`notion`: a page's parent, words and properties
    before this edit). Plain lines only: a sealed line's raw_id is blinded in the index, and no
    prefix finds it."""
    kind = str(getattr(adapter, "KIND", ""))

    def previous(prefixes: Iterable[str]) -> dict[str, list[dict[str, Any]]]:
        with lb.index() as idx:
            return {
                prefix: [
                    dict(line["payload"])
                    for line in idx.of_source(kind, _source(adapter), "0000-01-01", "9999-12-31", prefix)
                ]
                for prefix in prefixes
            }

    return previous


def _recorded(lb: Logbook, adapter: adapters.LiveAdapter) -> Callable[[str | None], list[dict[str, Any]]]:
    """For a live adapter whose `pull` takes `recorded`: the lines of its own source (`_source`) and
    KIND from the local day before `since` on (every one when None), read through the index, so a
    source that folds several items into one line (`drive`: a file's activities in an hour) leaves out
    the items a line already holds and never writes one twice, and one that writes snapshots (`gtasks`)
    finds a task's earlier ones. A sealed line comes back opened when the identity is here."""
    kind = str(getattr(adapter, "KIND", ""))

    def recorded(since: str | None) -> list[dict[str, Any]]:
        first = "0001-01-01"
        if since is not None:
            zone = ZoneInfo(str(lb.meta["timezone"]))
            local = datetime.fromisoformat(since.replace("Z", "+00:00")).astimezone(zone)
            first = (local - timedelta(days=1)).date().isoformat()
        with lb.index() as idx:
            return idx.of_source(kind, _source(adapter), first, "9999-12-31")

    return recorded


def _source(adapter: adapters.LiveAdapter) -> str:
    """The `source` a live adapter's lines carry: its `SOURCE` when it writes under the name of the
    file adapter it shares a mapping with (ADR 0017: `gtasks` writes `google-takeout`, as the Takeout
    Tasks adapter does, and `gmail` writes `mail`, so each dedupes against its file side), else its
    NAME."""
    return str(getattr(adapter, "SOURCE", None) or adapter.NAME)


def _start(
    lb: Logbook, adapter: adapters.LiveAdapter, config: object, given: str | None, stored: str | None
) -> tuple[str | None, str | None]:
    """Where a pull starts, and the record's newest line when that is what it started from.

    `--since` is used as given. Otherwise the stored watermark; an adapter with `resume` turns it
    into a start (a lookback before it, for a source whose items can arrive late) and, with no
    watermark yet, resumes from the record's newest line of its source and KIND, so a record seeded
    from an export carries on where the export ended."""
    if given is not None:
        return given, None
    resume = getattr(adapter, "resume", None)
    if resume is None:
        return stored, None
    if stored is not None:
        return str(resume(config, stored)), None
    with lb.index() as idx:
        newest = idx.newest(_source(adapter), str(getattr(adapter, "KIND", "")))
    if newest is None:
        return None, None
    return str(resume(config, newest)), newest


def _report_pending(pending: int) -> None:
    """Assets the source has not finished processing; the adapter left them for a later sync."""
    if pending:
        print(f"  {pending:,} pending (metadata not extracted yet; will arrive on a later sync)")


def _watch(
    drafts: Iterable[dict[str, Any]],
    watermark: Callable[[dict[str, Any]], str | None],
    seen: dict[str, Any],
    group: Callable[[dict[str, Any]], str] | None = None,
) -> Iterator[dict[str, Any]]:
    """Pass drafts through, noting count, earliest/latest `at`, the largest watermark, per-provenance
    counts and, given `group`, the count per group (per calendar, for `gcal`)."""
    for d in drafts:
        if group is not None:
            seen["groups"][group(d)] += 1
        seen["count"] += 1
        at = d["at"]
        if seen["first"] is None or at < seen["first"]:
            seen["first"] = at
        if seen["last"] is None or at > seen["last"]:
            seen["last"] = at
        mark = watermark(d)
        if mark is not None and (seen["watermark"] is None or mark > seen["watermark"]):
            seen["watermark"] = mark
        if mark is not None and group is not None:
            name = group(d)
            if name not in seen["group_marks"] or mark > seen["group_marks"][name]:
                seen["group_marks"][name] = mark
        seen["provenance"][d["payload"].get("provenance", "-")] += 1
        seen["kinds"][d["kind"]] += 1
        yield d


def _read_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _read_cache(path: Path) -> dict[str, Any]:
    """A source's cache, `state/<name>-cache.json`; empty when there is none or it is not a JSON object
    (it is only what the source would otherwise ask again)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_state(path: Path, state: dict[str, Any]) -> None:
    """The state file, whole, never half-written: a temporary beside it, then one rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _total(adapter: adapters.LiveAdapter, config: object) -> int | None:
    """What the source says it holds, or None when it cannot say (the adapter's `total` raised, or
    there is none): `sync` then says `total unknown` rather than a number that is not the total."""
    ask = getattr(adapter, "total", None)
    if ask is None:
        return None
    try:
        n = ask(config)
    except (OSError, ValueError):
        return None
    return int(n) if isinstance(n, int) and not isinstance(n, bool) else None


class WalkState:
    """A live source's walk through its whole library, checkpointed under `walk` in
    `state/<name>.json`, so a run interrupted after hours (Ctrl-C, a lost connection, a server
    error) carries on where it stopped instead of walking the library again (`immich`). The
    adapter's half (`adapters.Walk`): `start()` is the checkpoint it saved last time, a JSON object
    of its own (`cursor`, `fetched`, ...), or None; `reached(ordinal, checkpoint)` after a page
    says: once draft `ordinal` is in the record, `checkpoint` is where to resume. The consumer's
    half: `commit(taken)`, `append_many`'s `committed`, writes the latest checkpoint reached by
    then, so a checkpoint never runs ahead of the lines on disk; `finish()` removes it once the
    walk completed. A saved walk is for one `since`: a run with another, or `--restart`, drops it
    and begins again. `started` is when the walk began (the first run's clock), the latest the
    walk's watermark may be. Bookkeeping, not the record: nothing here is in the chain."""

    KEY = "walk"  # where the checkpoint lives in the state file
    LASTS = False  # a walk's checkpoint goes when the walk completes; a ResumeState's stays

    def __init__(self, path: Path, since: str | None, restart: bool = False) -> None:
        self.path = path
        self.since = since
        self.started = now_utc()
        self.pending: list[tuple[int, dict[str, Any]]] = []
        self.checkpoint: dict[str, Any] | None = None
        self.dropped: tuple[str, dict[str, Any]] | None = None  # (why, the walk) when one is left behind
        saved = _read_state(path).get(self.KEY)
        if isinstance(saved, dict) and isinstance(saved.get("checkpoint"), dict):
            if restart:
                self.dropped = ("--restart", saved)
            elif saved.get("since") != since and not self.LASTS:
                self.dropped = ("since", saved)
            else:
                self.checkpoint = dict(saved["checkpoint"])
                self.started = str(saved.get("started") or self.started)

    def notices(self, unit: str, total: int | None) -> list[str]:
        """What to say before the walk: that it resumes, or that a saved walk is dropped and why."""
        if self.checkpoint is not None:
            fetched = int(self.checkpoint.get("fetched") or 0)
            of = f"{fetched:,} {unit}" if total is None else f"{fetched:,} of {total:,} {unit}"
            return [
                f"resuming where the last run stopped, at {of} ({self.path.parent.name}/{self.path.name};"
                " --restart walks from the beginning)"
            ]
        if self.dropped is not None:
            why, walk = self.dropped
            fetched = int((walk.get("checkpoint") or {}).get("fetched") or 0)
            left = f"the walk interrupted at {fetched:,} {unit}"
            if why == "--restart":
                return [f"--restart: {left} is dropped; starting from the beginning"]
            return [f"{left} was for another --since; starting from the beginning"]
        return []

    # -- the adapter's half ----------------------------------------------------

    def start(self) -> dict[str, Any] | None:
        return dict(self.checkpoint) if self.checkpoint is not None else None

    def reached(self, ordinal: int, checkpoint: dict[str, Any]) -> None:
        self.pending.append((ordinal, dict(checkpoint)))

    # -- the consumer's half ---------------------------------------------------

    def commit(self, taken: int) -> None:
        """Every draft up to `taken` is in the record: the latest checkpoint reached by then is
        written; the ones after it wait for the next commit."""
        reached = [checkpoint for ordinal, checkpoint in self.pending if ordinal <= taken]
        self.pending = [(ordinal, checkpoint) for ordinal, checkpoint in self.pending if ordinal > taken]
        if not reached:
            return
        state = _read_state(self.path)
        state[self.KEY] = {
            "since": self.since,
            "started": self.started,
            "saved": now_utc(),
            "checkpoint": reached[-1],
        }
        _write_state(self.path, state)
        self.checkpoint = reached[-1]

    def finish(self) -> None:
        """The walk completed: no checkpoint to resume from."""
        self.pending = []
        if self.LASTS:
            return
        state = _read_state(self.path)
        if self.KEY in state:
            del state[self.KEY]
            _write_state(self.path, state)


class ResumeState(WalkState):
    """The lasting form of the checkpoint, for a source whose resume state is its own (`RESUMES`:
    `mail`, with a UIDVALIDITY and a highest UID per folder): kept under `resume` in
    `state/<name>.json`, written as a walk's is — only once the lines up to it are in the record,
    so an interrupted run leaves it at the last batch written — and never removed when a run
    completes, since the next run starts from it. `--since` narrows that one run and leaves the
    state alone; `--restart` drops it. The adapter's `describe(checkpoint)` says what it holds, one
    line per folder, after the summary."""

    KEY = "resume"
    LASTS = True

    def notices(self, unit: str, total: int | None) -> list[str]:
        if self.dropped is not None:
            return [f"--restart: the stored marks are dropped ({self.path.parent.name}/{self.path.name})"]
        return []

    def describe(self, describe: Callable[[dict[str, Any]], list[str]] | None) -> list[str]:
        """What the state holds now, in the adapter's words; nothing when there is none yet."""
        if self.checkpoint is None or describe is None:
            return []
        return list(describe(self.checkpoint))
