"""Adapters: one per source, export in → observations out (ARCHITECTURE layer 2, ADR 0012).

Two kinds share one registry. A *file* adapter reads an export you already hold:

    NAME: str                                   # the `source` it writes, e.g. "dawarich"
    sniff(path) -> bool                         # "is this file (or folder) mine?" — cheap, never raises
    run(path, since=None) -> Iterator[dict]     # line drafts: at, end, tz, source, kind, tier, payload

`run` may also take an optional `counts: dict[str, int]`; when it does, `logbook add` passes one and
reports what the adapter skipped (`skipped_no_timestamp`, `skipped_bad_coordinates`, `skipped_no_ref`, ...;
the phrases live in `cli.SKIP_PHRASES`). It may also take an optional `timezone: str`, the record's IANA
zone, for a source whose times are floating (an all-day calendar entry has a day, not an instant), or
`assets: list[Asset]`, the record's asset registry (`assets.json`, ADR 0018), for a source that reports
the positions of the owner's boats and aircraft rather than the owner's own. A source read front to back
from one big file (`mail`) may take `progress(items, bytes_read, elapsed)`, which `add` prints with the
rate, and `cursor`, the inbox manifest's (`logbook.contrib.inbox.Cursor`): `cursor.start(file)` is the byte
offset to begin at and `cursor.reached(file, ordinal, offset)` is told, before every draft, how far the
file is read, so an interrupted import resumes at the last draft the record holds; `places: list[Place]`, the
record's named places (`places.json`), for a source that positions a place by its name; or
`report: list[str]`, lines `logbook add` prints after the counts, for what a count cannot say (the
names of the places `passages` could not position); or `owner_aliases`, the owner's `handles`,
`emails` and `names` (`policy/owner.json`, its emails joined by `owner_emails` from `logbook.json`),
for a source that marks the owner's own acts (`github`); or `bridged(network, first_day, last_day)`, the
record's message lines Beeper brought from that network, for an export of the same chats (`linkedin`).
A `run` that meets an input it does not read raises `Unreadable`, one sentence `add` says before
exiting 2; an adapter whose input is a working copy rather than an
export (`KEEPS_INPUT = True`: `github`'s clone) is never said to be deletable once imported.

A *live* adapter pulls from a service you run, and only when `logbook sync <NAME>` asks it to:

    NAME: str
    ENV: tuple[str, ...]                        # the environment variables it reads
    configure(env) -> Config | None             # None when one of them is absent
    pull(config, since=None) -> Iterator[dict]  # the same line drafts, oldest first
    watermark(draft) -> str | None              # the `since` that would pull this draft again

and optionally:

    resume(config, mark) -> str                 # where to start given a watermark; its presence also
                                                # makes a first sync start from the record's newest
                                                # line of this source and KIND
    UNIT: str                                   # what the progress lines count ("assets" if absent)
    group(draft) -> str                         # `sync` then reports seen and new per group (a calendar)
    GROUP_MARKS: bool                           # with `group`: `sync` also keeps a watermark per group
                                                # in the state file (`groups`), one per tracked asset
    total(config) -> int | None                 # how many items the source holds, asked once before the
                                                # walk so `sync` says `N on the server` and `x of N`;
                                                # None when the source cannot say (`total unknown`)
    RESUMES: bool                               # with `walk`: the checkpoint is the source's lasting
                                                # resume state (`mail`: UIDVALIDITY and UID per folder),
                                                # kept under `resume` in the state file, never dropped
                                                # when a run completes; `describe(checkpoint)` then
                                                # says what it holds, one line per folder, after the summary
    needs(env) -> str                           # what to set, in words, for a source with two ways in
                                                # (`gcal`: the feeds, or the service account); without
                                                # it, every variable of ENV still unset, joined by `and`
    SOURCE: str                                 # the `source` its lines carry when it is not NAME
                                                # (`gmail` writes `mail` lines), for what `sync` counts
    HISTORY: bool                               # False for a source that holds no history to read: a
                                                # stream (`ais`), the present (`adsb`), what a server
                                                # keeps for a day (`telegram`); a first scheduled run
                                                # then has nothing to bound (True if absent)

`pull` may also take `timezone: str` (the record's IANA zone, as a file adapter's `run` may), `assets`
(the registry, as `run` may) and `failed: list[str]`: a source made of several feeds appends one line per
feed it could not read and still yields the others' drafts; `sync` prints each, keeps the watermark and
exits 1. A source whose first pull walks a whole library (`immich`) may take `walk: Walk`, the checkpoint
keeper `sync` drives (`logbook.commands.sync.WalkState`): `walk.start()` is the checkpoint the adapter
saved last time — a JSON object of its own making, with `fetched`, the count progress continues from —
or None, and `walk.reached(ordinal, checkpoint)` after a page says: once draft `ordinal` is in the
record, `checkpoint` is where to resume. An interrupted run then carries on where it stopped; the
record's dedupe by (source, raw_id) stays the safety net. `pull` may also take `owner_emails` (the
record's own addresses, as a file adapter's `run` may), `owner_aliases` (as `run` may),
`existing(keys) -> set` (which of a batch of
(source, raw_id) keys the record already holds, one SELECT, so a source that can name its items before
fetching them never fetches what would be refused), `held(asked) -> [Holder | None]` (the mail roads,
`run` and `pull` alike: which of a batch of messages the record holds by normalised Message-ID from any
mail road, `logbook.contrib.mail_lookup`) and `notice(text)` (one line of its own on stderr,
for a progress line that says what is true: fetched, new, already in the record, never a guessed total),
and `previous(prefixes) -> {prefix: [payload]}` (the payloads of the record's lines of its source and KIND
under each raw_id prefix, in chain order, so a source that keeps no history of its own — `notion` — can
tell a move or a changed property from the line before). A source that waits out a quota or rate
limit (a 429, Google's rate-limit 403s, GitHub's hourly limit) may take `wait_on_limits: bool`: `sync`
passes False on a dry run, and the first such answer then raises `LimitReached` with what the limit
said instead of being waited out; a run that writes passes True and waits as before.

A source can have both kinds under one NAME (`dawarich` reads an export and pulls live; `imessage`
reads a phone backup's sms.db and the Mac's own chat.db; `mail` reads a Takeout mbox and pulls the
mailbox over IMAP through the one parser); they write the same lines, so either dedupes the other. A
live source need not be a service: `imessage` reads a file on this machine and `ENV` names only
optional overrides, so its `configure` never returns None. Nor need it share the NAME: `gcal` pulls
Google Calendar's feeds, or its API, through the `ics` reader and writes `ics` lines, so a feed, the API
and an export of the same calendar dedupe each other; `gmail` reads the Gmail API through the `mail`
parser and writes `mail` lines, so it, the IMAP source and a Takeout export of one mailbox dedupe each
other. A pull may also take `cache`, a JSON object of its own that `sync` keeps in
`state/<name>-cache.json` between runs (written after a run that is not a dry run): what a source
looked up and need not ask again (`drive`: the names and parents of folders), never part of the record.

`since` and the watermark are in the *source's* clock (when it received or last changed the item),
not the event's: `logbook sync` stores the largest watermark of a completed pull and passes it back
as `since`, so an old photo uploaded tomorrow is picked up by tomorrow's sync. A line's `at` is the
event time regardless.

The registry is the `logbook.adapters` entry point group. Built-in adapters live in this package and
are listed in pyproject.toml, one entry per module, in the order `find` tries them; `BUILT_IN` below
is that table's copy, generated by `scripts/adapter_registry.py` because the installed metadata
sorts the table and loses the order (tests/test_adapter_registry.py fails when the two differ). A
third-party adapter is a separate package that registers under the same group (ADR 0012).
`all_adapters()` returns both kinds, built-ins first; `find(path)` asks only file adapters;
`named(name)` resolves a file adapter by NAME (or an alias: `flights` is `flighty`) and `live(name)`
a live one. No file adapter makes a network call, and a live adapter makes them only inside `pull`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from importlib import import_module
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

ENTRY_POINT_GROUP = "logbook.adapters"
BUILT_IN_PREFIX = f"{__name__}."  # an entry point of this package: pyproject.toml lists them
BUILT_IN = (  # generated from pyproject.toml by scripts/adapter_registry.py; never edited by hand
    "dawarich",
    "immich",
    "dawarich_live",
    "takeout.location",
    "takeout.photos",
    "takeout.keep",
    "takeout.tasks",
    "takeout.chrome",
    "takeout.youtube",
    "takeout.pay",
    "takeout.chat",
    "takeout.meet",
    "takeout.access_log",
    "takeout.activity",
    "takeout.contacts",
    "takeout.maps",
    "takeout.home",
    "takeout.fit",
    "ios_contacts",
    "whatsapp",
    "whatsapp_contacts",
    "imessage",
    "imessage_live",
    "ios_notes",
    "ios_calendar",
    "ios_calls",
    "apple_wallet",
    "easypark",
    "wispr_flow",
    "flighty",
    "apple_health",
    "ics",
    "transcript",
    "granola",
    "gcal",
    "drive",
    "gtasks",
    "meet",
    "gaudit",
    "ais",
    "adsb",
    "mail",
    "mail_imap",
    "gmail",
    "safari",
    "shazam",
    "apple_podcasts",
    "pocket",
    "apple_reminders",
    "copilot",
    "splitwise",
    "beeper",
    "beeper_live",
    "telegram",
    "telegram_live",
    "claude_code",
    "claude_export",
    "notion",
    "github",
    "github_live",
    "line",
    "twitter",
    "instagram",
    "linkedin",
    "apple_books",
    "voice_memos",
    "apple_photos",
    "withings",
    "myfitnesspal",
    "sbb",
    "passages",
    "spotify",
    "apple_music",
    "screentime",
    "weather",
    "whatsapp_export",
    "photo_folder",
)


# Built-in adapters that `pyproject.toml`'s table does not list yet, loaded after `BUILT_IN`: `heard`
# (RFC 0046), a live source of the record's own listens and watches, which therefore comes after every
# registered source in `sync --all`. The release moves each into the table (`tests/test_adapter_registry.py`
# names them as deliberately unregistered until then).
UNLISTED = ("heard",)


class Unreadable(ValueError):
    """The input is not what the adapter reads, or cannot be read: one sentence naming it, which
    `add` says before exiting 2 (`github`: a folder that is no clone and no account export)."""


class LimitReached(OSError):
    """The source answered that its quota or rate limit is spent, and the pull was told not to wait
    (`wait_on_limits=False`, a dry run): what the limit said, in one line that carries no token or key.
    An OSError, so a caller that does not know it says it on one line, as for a source not reached."""


@runtime_checkable
class Adapter(Protocol):
    """A file adapter."""

    NAME: str

    def sniff(self, path: Path) -> bool: ...

    def run(self, path: Path, since: str | None = None) -> Iterator[dict[str, Any]]: ...


class Walk(Protocol):
    """A live adapter's view of the checkpoint keeper `sync` drives for a library walk."""

    def start(self) -> dict[str, Any] | None: ...

    def reached(self, ordinal: int, checkpoint: dict[str, Any]) -> None: ...


@runtime_checkable
class LiveAdapter(Protocol):
    NAME: str
    ENV: tuple[str, ...]

    def configure(self, env: Mapping[str, str]) -> object | None: ...

    def pull(
        self,
        config: Any,
        since: str | None = None,
        progress: Callable[[int, float], None] | None = None,
        counts: dict[str, int] | None = None,
    ) -> Iterator[dict[str, Any]]: ...

    def watermark(self, draft: dict[str, Any]) -> str | None: ...


def is_built_in(ep: EntryPoint) -> bool:
    return ep.value.startswith(BUILT_IN_PREFIX)


def all_adapters() -> list[Adapter | LiveAdapter]:
    """Built-ins first, in `BUILT_IN`'s order, then third-party entry points; one file adapter and one
    live adapter per NAME (the first registered of each kind wins), so a source can be both read from
    an export and pulled live. This package's own entry points are the built-ins, loaded once above."""
    found: list[Adapter | LiveAdapter] = []
    for name in (*BUILT_IN, *UNLISTED):
        found.append(import_module(f"{__name__}.{name}"))
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        if is_built_in(ep):
            continue
        module = ep.load()
        if isinstance(module, Adapter | LiveAdapter):
            found.append(module)
    seen: set[tuple[bool, str]] = set()
    unique: list[Adapter | LiveAdapter] = []
    for a in found:
        key = (isinstance(a, LiveAdapter), a.NAME)
        if key not in seen:
            seen.add(key)
            unique.append(a)
    return unique


def file_adapters() -> list[Adapter]:
    return [a for a in all_adapters() if isinstance(a, Adapter)]


def live_adapters() -> list[LiveAdapter]:
    return [a for a in all_adapters() if isinstance(a, LiveAdapter)]


def find(path: Path, named_by_owner: bool = False) -> Adapter | None:
    """The first registered file adapter that recognises `path`, or None. An adapter marked `GIVEN_ONLY`
    (`photo-folder`: any folder of pictures) is asked only when the owner named this very path
    (`named_by_owner`), never for one met while walking a folder: an export's own pictures are not it. It is
    asked last, after every other adapter, a third party's too."""
    known = file_adapters()
    last = [a for a in known if getattr(a, "GIVEN_ONLY", False)]
    asked = [a for a in known if a not in last] + (last if named_by_owner else [])
    return next((a for a in asked if a.sniff(Path(path))), None)


TAKEOUT = (
    "location",
    "photos",
    "keep",
    "tasks",
    "chrome",
    "youtube",
    "pay",
    "chat",
    "meet",
    "access-log",
    "activity",
    "contacts",
    "maps",
    "home",
    "fit",
)
ALIASES = {  # `add flights <csv>` (RFC 0013); `add health`, `add calls`, … as `import-backup --only`
    "flights": "flighty",
    "health": "apple-health",
    "calls": "ios-calls",
    "contacts": "ios-contacts",
    "calendar": "ios-calendar",
    "notes": "ios-notes",
    "wallet": "apple-wallet",
    "ios-wallet": "apple-wallet",  # the adapter's name in 0.5.0, for `--only` and `add`
    "wispr": "wispr-flow",
    "reminders": "apple-reminders",
    "books": "apple-books",
    "photos": "apple-photos",
    # `add takeout-<product> <folder>`: the Google Takeout sub-adapters by their short names
    **{f"takeout-{short}": f"google-takeout-{short}" for short in TAKEOUT},
    "music": "apple-music",
    "telegram-export": "telegram",  # `add telegram-export <folder>`: Telegram Desktop's JSON export
    "claude-sessions": "claude-code",  # `add claude-sessions <folder>`: Claude Code's session transcripts
    "claude-export": "claude",  # `add claude-export <zip|folder>`: the Claude apps' data export
    "github-export": "github",  # `add github-export DIR`: a clone or an account export (the export's word)
    "instagram-export": "instagram",  # `add instagram-export <zip|folder>`: Meta's "Export your information"
    "linkedin-export": "linkedin",  # `add linkedin-export <zip|folder>`: LinkedIn's "Get a copy of your data"
}


def named(name: str) -> Adapter | None:
    """The file adapter called `name` (or by an alias in `ALIASES`), or None."""
    name = ALIASES.get(name, name)
    return next((a for a in file_adapters() if name == a.NAME), None)


def needs(adapter: LiveAdapter, env: Mapping[str, str]) -> str:
    """What to set before `adapter` runs, in words: its own `needs(env)` when it has one, else every
    variable of its ENV still unset, joined by `and`. Names only, never a value."""
    own = getattr(adapter, "needs", None)
    if callable(own):
        return str(own(env))
    return " and ".join(v for v in adapter.ENV if not env.get(v, "").strip())


def live(name: str) -> LiveAdapter | None:
    """The live adapter called `name`, or None."""
    return next((a for a in live_adapters() if name == a.NAME), None)
