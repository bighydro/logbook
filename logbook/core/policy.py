"""The record's policies: settings the owner keeps in `<root>/policy/`, never constants in the code.

`crossing.json` (ADR 0016) maps a destination to the highest tier that may cross to it. The owner's
circumstances change, so the ceiling is theirs to raise. `logbook init` and the first export write the
default; nothing else writes it. Read-only from here on. An entry may carry an `until` date (ADR 0022:
a ceiling lent to a cloud model or service for a while, `{"max_tier": 2, "until": "2026-12-31"}`); it
holds through that day and from the next counts as `max_tier` 0, so nothing crosses until the owner
writes a new date or removes the line. `doctor` names an expired entry. The `mcp` entry may also
name the write tools the owner lets through the door by name (ADR 0022), `"write": ["sign_day",
"note_day"]`, and how far back they may write, `"write_window_days": 60` (`WRITE_WINDOW_DAYS`); none
is allowed by default, and none once the entry has expired. An entry has a version (`version`): the
SHA-256 of the three things that decide what crosses, `max_tier`, `until` and `model`, which a line
derived through the crossing records (`draft/v1` `extra.policy_version`), so a reader can tell the
material was made under another entry: derived material follows the policy, not the head. The `notion`
entry (`logbook export notion`) may say `"include_unsigned": true`, which lets `--include-unsigned`
lift the signed-day gate for it; without it only signed days leave, flag or no flag. The `dream` entry
may say `"photo_moments": true`, which gives the dream what a machine on this computer saw in the day's
photos (`logbook derive descriptions moments`); without it no word of them goes to the dream's model.

`import.json` lists the sources the owner has switched off: `{"disabled": [{"source", "reason"}]}`.
`add`, `sync` and `import-backup` skip a disabled source and say so; `logbook sources` lists every
adapter with its state. An adapter existing is not a decision to run it: demo, sample and placeholder
data never enters the record. `logbook init` writes the default list (`DEFAULT_IMPORT`: the noisy
Takeout products off, everything else on), and so does the first command that reads the file in a
record made before it existed.

`circle.json` (RFC 0025) maps a member of the owner's circle, by the name the owner calls them, to the
public half of their sharing key: `{"ola": {"key": "<64 hex>"}}`. `logbook circle add NAME KEY` adds
one, once; `logbook receive` verifies a page's signature under the key held here and never under a key
the page brought. Nothing else writes it.

`owner.json` lists the owner's own aliases beyond what the record resolves: `{"names": [...], "emails":
[...], "phones": [...], "handles": [...]}`. `handles` are the logins a service shows for the owner
(`ines-example`, `@ines-example`; `github:ines-example` for GitHub's alone): `sync github` and `add
github-export` mark the owner's own commits, issues and comments by them, and a handle listed here is
never an observed person (`handle` spells one as a ref carries it). Every key is optional: a file
written before `handles` existed lists none. The with module (`present.owner_of`) joins them with
`owner_id` and `owner_emails` from `logbook.json` and every resolution line that names the owner, so
the owner is never listed as their own company. The file lives in the record, never in the
repository; `logbook init` writes the empty one, and so does the first reading of a record made
before it existed.

`agents.json` names the owner's own agents by the sender id a source gives them: `{"senders": [{"id":
"@telegram_900000001:beeper.local", "name": "Fyr"}]}`, the name optional. The Beeper adapters
(`add beeper`, `sync beeper`) mark a named sender's lines as machine text and a direct chat with one
as a conversation with an agent (docs/adapters/agents.md); nothing is hard-coded, and no line already
written is changed when the list does. `logbook setup agents` edits it; a record without the file
names none, and reading it writes nothing."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from .chain import canonical_json

POLICY_FILE = PurePosixPath("policy/crossing.json")  # record-relative, as the manifest names it
MCP_DESTINATION = "mcp"  # `logbook mcp`: an agent on this machine, reading through the ceiling
MCP_DEFAULT_TIER = 1  # the ceiling for a record whose file does not name the mcp destination
VAULT_DESTINATION = "vault"  # `logbook export vault`: a folder of Markdown on the owner's own disk
VAULT_DEFAULT_TIER = 1  # the ceiling for a record whose file does not name it
SITE_DESTINATION = "site"  # `logbook export site`: a folder of static HTML the owner may publish anywhere
SITE_DEFAULT_TIER = 1  # the ceiling for a record whose file does not name it
FOLDER_DESTINATION = "folder"  # `logbook export --day`/`--days`: day packages in a folder the owner names
FOLDER_DEFAULT_TIER = 1  # the ceiling for a record whose file does not name it
WORLD_DESTINATION = "world"  # `logbook export world`: one page you can scrub, for the owner and the circle
WORLD_DEFAULT_TIER = 1  # the ceiling for a record whose file does not name it: fail closed (S9)
DREAM_DESTINATION = "dream"  # `logbook dream`: the model that reads a day and drafts it (RFC 0036)
HEARD_DESTINATION = "heard"  # `sync heard`'s fetches: each tells a transcript's host what the owner played
FETCH = "fetch"  # the `heard` entry's switch: true lets `sync heard` fetch a feed's transcript
PROMISE_JUDGE_DESTINATION = "promise_judge"  # `promises --judge --engine endpoint`: the owner's model
NOTION_DESTINATION = "notion"  # `logbook export notion`: the record's facts for the owner's Notion
HONCHO_DESTINATION = "honcho"  # `logbook export honcho`: what a self-hosted Honcho may read about people
INCLUDE_UNSIGNED = "include_unsigned"  # an entry's optional key: `--include-unsigned` may lift the gate
PHOTO_MOMENTS = "photo_moments"  # the `dream` entry's optional key: what a machine saw in the photos goes too
MODEL = "model"  # an entry's optional key: the one model the destination is
DEFAULT_POLICY: dict[str, Any] = {MCP_DESTINATION: {"max_tier": MCP_DEFAULT_TIER}}
# The names the policy keeps for its own readers and doors: never a person's or a package's destination,
# so `export crossing --to mcp` and `export share day --to vault` never write under an entry, a watermark
# or an `export/` folder that is a reader's own. `hermes`, `chat` and `phone` are the 1.1 doors' entries;
# `relationship` the person drafts' (`drafts.PERSON_ENTRY`), `letter` the letter's. Held in any case:
# `MCP` and `mcp` are one folder on a Mac or Windows disk.
RESERVED = (
    MCP_DESTINATION,
    "hermes",
    DREAM_DESTINATION,
    SITE_DESTINATION,
    VAULT_DESTINATION,
    WORLD_DESTINATION,
    FOLDER_DESTINATION,
    HEARD_DESTINATION,
    "chat",
    "phone",
    NOTION_DESTINATION,
    HONCHO_DESTINATION,
    PROMISE_JUDGE_DESTINATION,
    "letter",
    "relationship",
)
TIERS = (1, 2, 3)
UNTIL = "until"  # the last day an entry holds, `YYYY-MM-DD`; absent: for good
EXPIRED_TIER = 0  # what an entry past its `until` day counts as: nothing crosses
WRITE = "write"  # the write tools an entry lets through the door by name (ADR 0022); absent: none
# the tools `write` may name: the day's signature and its note, a note at an instant, a promise closed;
# every tool that writes a line through the door is here, so none writes without the owner naming it
WRITE_TOOLS = ("sign_day", "note_day", "add_note", "promise_done")
WINDOW = "write_window_days"  # how many days before today a write tool may still write to
WRITE_WINDOW_DAYS = 60  # the window when the entry does not set one
KEY = re.compile(r"[0-9a-fA-F]{64}")  # an Ed25519 public key as the circle file spells it
IMPORT_FILE = PurePosixPath("policy/import.json")
# Switched off until the owner says otherwise: the two Takeout products that record every sign-in
# and every search or app opened, which few owners want in the record unasked. `logbook init`
# writes them, and so does the first read of a record without the file; the owner removes an entry
# to opt in.
DEFAULT_IMPORT: dict[str, Any] = {
    "disabled": [
        {"source": "google-takeout-access-log", "reason": "every sign-in to every Google service; opt in"},
        {"source": "google-takeout-activity", "reason": "every search and app opened; opt in"},
    ]
}
CIRCLE_FILE = PurePosixPath("policy/circle.json")  # name → the sharing key a received page must verify under
OWNER_FILE = PurePosixPath("policy/owner.json")
OWNER_KEYS = ("names", "emails", "phones", "handles")
DEFAULT_OWNER: dict[str, list[str]] = {key: [] for key in OWNER_KEYS}
AGENTS_FILE = PurePosixPath("policy/agents.json")  # the owner's own agents, by the sender id a source gives


class PolicyError(ValueError):
    """The policy file refuses the request, or is not a policy; the message names the file."""


def check_destination(name: str) -> str:
    """`name` as a person's or a package's destination: one of `RESERVED`, in any case and with any
    trailing dots or spaces, is refused in one sentence (`PolicyError`)."""
    if name.casefold().rstrip(". ") in RESERVED:  # Windows drops a folder name's trailing dots and spaces
        raise PolicyError(
            f"{name!r} is a name {POLICY_FILE.as_posix()} keeps for its own reader, reserved, never a"
            " person's or a package's destination; give the person's own name to --to"
        )
    return name


def policy_path(root: Path) -> Path:
    return Path(root).joinpath(*POLICY_FILE.parts)


def write_default(root: Path) -> Path:
    """Write the default policy where none exists; never overwrite one. Returns the path."""
    path = policy_path(root)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_POLICY, indent=2) + "\n", encoding="utf-8")
    return path


def read(root: Path) -> dict[str, Any]:
    """The policy as written, or the default when the file does not exist yet."""
    path = policy_path(root)
    if not path.exists():
        default: dict[str, Any] = json.loads(json.dumps(DEFAULT_POLICY))
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise PolicyError(f"{path} is not JSON: {e}") from e
    if not isinstance(data, dict):
        raise PolicyError(f'{path} must map destination to {{"max_tier": N}}')
    return data


def today() -> date:
    """The calendar day an `until` date is held against: the machine's local date, as the owner
    who wrote the date meant it. Tests replace it."""
    return datetime.now().date()


@dataclass(frozen=True)
class Ceiling:
    """One entry of the policy as it counts today: `max_tier` is 0 when the entry has expired,
    `written` what the file says either way."""

    destination: str
    written: int
    until: date | None
    expired: bool
    write: tuple[str, ...] = ()  # the write tools the file names, expired or not
    window_days: int = WRITE_WINDOW_DAYS
    model: str | None = None  # the `model` the entry names, when it names one (`dream`)
    include_unsigned: bool = False  # whether `--include-unsigned` may lift the signed-day gate for it
    photo_moments: bool = False  # whether the dream's model is told what a machine saw in the photos

    @property
    def max_tier(self) -> int:
        return EXPIRED_TIER if self.expired else self.written

    @property
    def writes(self) -> tuple[str, ...]:
        """The write tools allowed today: those the file names, none once the entry has expired."""
        return () if self.expired else self.write


def version(entry: Ceiling) -> str:
    """The version of an entry, which a line derived through it records (`draft/v1`
    `extra.policy_version`): the SHA-256, lowercase hex, of the RFC 8785 JSON of `{"max_tier": <as
    written>, "model": <name or null>, "until": "YYYY-MM-DD" or null}`. The same three values give
    the same version however the file spells them and whatever else the entry says (`write`,
    `recipient`); a ceiling lowered or raised, an `until` moved or a model changed gives another."""
    held = {
        "max_tier": entry.written,
        "model": entry.model,
        "until": entry.until.isoformat() if entry.until is not None else None,
    }
    return hashlib.sha256(canonical_json(held).encode("utf-8")).hexdigest()


def _until(path: Path, destination: str, entry: dict[str, Any]) -> date | None:
    found = entry.get(UNTIL)
    if found is None:
        return None
    try:
        if not isinstance(found, str):
            raise ValueError
        return date.fromisoformat(found)
    except ValueError:
        raise PolicyError(
            f"{path}: {destination!r} has an until that is not a date; "
            "write it as YYYY-MM-DD, the last day the entry holds"
        ) from None


def _write(path: Path, destination: str, entry: dict[str, Any]) -> tuple[str, ...]:
    found = entry.get(WRITE, [])
    if not isinstance(found, list) or not all(
        isinstance(name, str) and name in WRITE_TOOLS for name in found
    ):
        raise PolicyError(
            f"{path}: {destination!r} has a write that is not a list of write tools;"
            f" the tools it may name are {', '.join(WRITE_TOOLS)}"
        )
    return tuple(dict.fromkeys(found))


def _window(path: Path, destination: str, entry: dict[str, Any]) -> int:
    found = entry.get(WINDOW, WRITE_WINDOW_DAYS)
    if isinstance(found, bool) or not isinstance(found, int) or found < 0:
        raise PolicyError(f"{path}: {destination!r} has a {WINDOW} that is not a whole number of days")
    return found


def _entry(path: Path, destination: str, entry: Any, on: date) -> Ceiling:
    """`entry` as a Ceiling held against the day `on`; the shape is the caller's to have checked."""
    until = _until(path, destination, entry)
    model = entry.get(MODEL)
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise PolicyError(f"{path}: {destination!r} has a model that is not a name; write the model's name")
    unsigned = entry.get(INCLUDE_UNSIGNED, False)
    if not isinstance(unsigned, bool):
        raise PolicyError(f"{path}: {destination!r} has an {INCLUDE_UNSIGNED} that is not true or false")
    seen = entry.get(PHOTO_MOMENTS, False)
    if not isinstance(seen, bool):
        raise PolicyError(f"{path}: {destination!r} has a {PHOTO_MOMENTS} that is not true or false")
    return Ceiling(
        destination,
        int(entry["max_tier"]),
        until,
        until is not None and on > until,
        _write(path, destination, entry),
        _window(path, destination, entry),
        model,
        unsigned,
        seen,
    )


def ceilings(root: Path) -> list[Ceiling]:
    """Every destination the policy names, in the file's order, each held against today: what the
    file says, its `until` day and whether it has expired. An entry that is not the documented shape
    is refused naming the file, as `ceiling` would refuse it."""
    path = policy_path(root)
    on = today()
    out: list[Ceiling] = []
    for destination, entry in read(root).items():
        if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
            raise PolicyError(
                f'{path}: {destination!r} must be {{"max_tier": 1, 2 or 3}}, with an optional "until" date'
            )
        out.append(_entry(path, destination, entry, on))
    return out


def ceiling(root: Path, destination: str) -> int:
    """The highest tier the policy lets cross to `destination`; a destination the file does not
    name is refused, naming the file, so a crossing never goes to an unnamed reader. An entry past
    its `until` day is 0: nothing crosses (ADR 0022)."""
    path = policy_path(root)
    entry = read(root).get(destination)
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
        raise PolicyError(
            f"{path} names no destination {destination!r} with a max_tier of 1, 2 or 3; "
            f'add {{"{destination}": {{"max_tier": 1}}}} to it to allow a crossing'
        )
    return _entry(path, destination, entry, today()).max_tier


def expired_on(root: Path, destination: str) -> date | None:
    """The `until` day of `destination`'s entry when that day has passed, else None: for a refusal
    that says why the ceiling is 0. A destination the file does not name is None too."""
    entry = read(root).get(destination)
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
        return None
    found = _entry(policy_path(root), destination, entry, today())
    return found.until if found.expired else None


def expiry_note(root: Path, destination: str) -> str:
    """`; its entry expired on <day> and counts as max_tier 0` when it has, else the empty string."""
    day = expired_on(root, destination)
    return f"; its entry expired on {day.isoformat()} and counts as max_tier 0" if day is not None else ""


def recipient(root: Path, destination: str) -> str | None:
    """The age recipient the policy names for `destination` (RFC 0029 §7), or None: a crossing
    package to it is then shipped opened, and only when the owner types `--open`."""
    entry = read(root).get(destination)
    found = entry.get("recipient") if isinstance(entry, dict) else None
    if found is None:
        return None
    if not isinstance(found, str) or not found.startswith("age1"):
        raise PolicyError(f"{policy_path(root)}: {destination!r} has a recipient that is not an age1… string")
    return found


def mcp_ceiling(root: Path) -> int:
    """The highest tier `logbook mcp` may hand to its client: the `mcp` entry of the policy, or
    tier 1 when the file does not name it — a destination with a default, since the client is an
    agent on the owner's own machine and tier 1 is what crosses on its own (ADR 0016). An entry
    that is there but not a tier of 1, 2 or 3 is refused naming the file, never read as a default."""
    return _ceiling_or_default(root, MCP_DESTINATION, MCP_DEFAULT_TIER)


def mcp_door(root: Path) -> Ceiling | None:
    """The `mcp` entry as it counts today, for the write tools (ADR 0022): which it allows by name
    (`Ceiling.writes`) and how far back (`window_days`); None when the file does not name `mcp`,
    which allows no write tool. An entry that is not the documented shape is refused naming the file."""
    path = policy_path(root)
    entry = read(root).get(MCP_DESTINATION)
    if entry is None:
        return None
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
        raise PolicyError(
            f'{path} names {MCP_DESTINATION!r} without a max_tier of 1, 2 or 3; make it {{"max_tier": 1}}'
        )
    return _entry(path, MCP_DESTINATION, entry, today())


def vault_ceiling(root: Path) -> int:
    """The highest tier `logbook export vault` may render: the `vault` entry of the policy, or tier 1
    when the file does not name it — the vault is a folder on the owner's own disk, like the `mcp`
    client, and tier 1 is what crosses on its own (ADR 0016). `--tier 1,2` needs the entry."""
    return _ceiling_or_default(root, VAULT_DESTINATION, VAULT_DEFAULT_TIER)


def site_ceiling(root: Path) -> int:
    """The highest tier `logbook export site` may render: the `site` entry of the policy, or tier 1
    when the file does not name it, as the vault. A site is pages the owner may publish anywhere, so
    tier 1 is what crosses on its own (ADR 0016) and `--tier 1,2` needs the entry; tier 3 never."""
    return _ceiling_or_default(root, SITE_DESTINATION, SITE_DEFAULT_TIER)


def folder_ceiling(root: Path) -> int:
    """The highest tier `logbook export --day` and `--days` may put in a folder: the `folder` entry of the
    policy, or tier 1 when the file does not name it, as the vault and the site (ADR 0016, ADR 0026).
    `--tier` may lower it, never raise it."""
    return _ceiling_or_default(root, FOLDER_DESTINATION, FOLDER_DEFAULT_TIER)


def world_ceiling(root: Path) -> int:
    """The highest tier `logbook export world` and the Library's `/world` may put in the page: the
    `world` entry of the policy, or tier 1 when the file does not name it, failing closed as the
    vault and the site do (S9): the page is handed to people, so tier 1, where the owner was, is what
    crosses on its own, and tier 2 (the chapters) and tier 3 need the entry."""
    return _ceiling_or_default(root, WORLD_DESTINATION, WORLD_DEFAULT_TIER)


def _ceiling_or_default(root: Path, destination: str, default: int) -> int:
    path = policy_path(root)
    entry = read(root).get(destination)
    if entry is None:
        return default
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
        raise PolicyError(
            f'{path} names {destination!r} without a max_tier of 1, 2 or 3; make it {{"max_tier": {default}}}'
        )
    return _entry(path, destination, entry, today()).max_tier


def dream_today(root: Path) -> Ceiling | None:
    """The `dream` entry as it counts today, expired or not; None when the file names none. What a
    reader of the drafts holds them against (`drafts.allowed`), since what the dream wrote follows
    the entry, not the head. An entry that is not the documented shape is refused naming the file."""
    path = policy_path(root)
    entry = read(root).get(DREAM_DESTINATION)
    if entry is None:
        return None
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
        raise PolicyError(
            f'{path}: {DREAM_DESTINATION!r} must be {{"max_tier": 1, 2 or 3}}, with an optional'
            ' "until" date and an optional "model"'
        )
    return _entry(path, DREAM_DESTINATION, entry, today())


def dream_entry(root: Path) -> Ceiling:
    """The `dream` entry of the policy, held against today (RFC 0036; `logbook dream`): sending a
    day to a model is a crossing like any other, so a record whose file does not name the
    destination, or whose entry has expired, lets nothing cross. The message says what to write.
    An entry may name the one `model` the day may go to."""
    path = policy_path(root)
    found = dream_today(root)
    if found is None:
        raise PolicyError(
            f"{path} names no {DREAM_DESTINATION!r} entry, so no day crosses to a model; add "
            f'{{"{DREAM_DESTINATION}": {{"max_tier": 2, "until": "YYYY-MM-DD"}}}} to it to allow the dream'
        )
    if found.expired and found.until is not None:
        raise PolicyError(
            f"{path}: the {DREAM_DESTINATION!r} entry expired on {found.until.isoformat()} and counts as"
            " max_tier 0, so no day crosses to a model and no reader shows a draft above it; write a new"
            " until there or remove the entry"
        )
    return found


PROMISE_JUDGE_DOCS = "docs/promises.md, Judging with your cloud model"


def promise_judge_entry(root: Path) -> Ceiling:
    """The `promise_judge` entry of the policy, held against today (`logbook promises --judge
    --engine endpoint`): sending a candidate sentence and the sentences around it to the owner's
    model is a crossing like the dream's, so a record whose file does not name the destination, or
    whose entry has expired, sends nothing. Shaped like the `dream` entry: `max_tier` (the gate is
    every tier from 1 to it), an optional `until` and an optional `model`. The judge writes nothing,
    so an entry that names write tools is refused. The owner writes it by hand; nothing here does."""
    path = policy_path(root)
    entry = read(root).get(PROMISE_JUDGE_DESTINATION)
    if entry is None:
        raise PolicyError(
            f"{path} names no {PROMISE_JUDGE_DESTINATION!r} entry, so no candidate goes to a model; add"
            f' {{"{PROMISE_JUDGE_DESTINATION}": {{"max_tier": 2, "model": "<your model>"}}}} to it to allow'
            f" the judge ({PROMISE_JUDGE_DOCS}), or judge on this machine with --engine local"
        )
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
        raise PolicyError(
            f'{path}: {PROMISE_JUDGE_DESTINATION!r} must be {{"max_tier": 1, 2 or 3}}, with an optional'
            ' "until" date and an optional "model"; or judge on this machine with --engine local'
        )
    found = _entry(path, PROMISE_JUDGE_DESTINATION, entry, today())
    if found.write:
        raise PolicyError(
            f"{path}: the {PROMISE_JUDGE_DESTINATION!r} entry names write tools; the judge writes nothing,"
            " so remove its write list; or judge on this machine with --engine local"
        )
    if found.expired and found.until is not None:
        raise PolicyError(
            f"{path}: the {PROMISE_JUDGE_DESTINATION!r} entry expired on {found.until.isoformat()} and counts"
            " as max_tier 0, so no candidate goes to a model; write a new until there or remove the entry,"
            " or judge on this machine with --engine local"
        )
    return found


def promise_judge_written(root: Path) -> bool:
    """Whether the owner has written a `promise_judge` entry at all, whatever its shape: what makes
    the owner's model the judge's default engine. A file that is not a policy counts as none."""
    try:
        return PROMISE_JUDGE_DESTINATION in read(root)
    except PolicyError:
        return False


@dataclass(frozen=True)
class Fetch:
    """What the `heard` entry lets `sync heard` fetch today: a feed's transcript of a listen at or
    under `max_tier`; 0 and `why_not`, one sentence saying what to write, when it lets none."""

    max_tier: int
    why_not: str | None = None


def heard_fetch(root: Path) -> Fetch:
    """The `heard` entry, for `sync heard`'s fetches (S9): a fetch tells the transcript's host which
    episode the owner played, a fact of the listen's tier, so it is a crossing like any other and the
    owner turns it on in the file, `{"heard": {"max_tier": 2, "fetch": true}}`, never through the
    environment alone. No entry, `fetch` not true, an entry that is not the documented shape (the file
    not a policy among them) or one past its `until` lets no fetch through; never raises."""
    path = policy_path(root)
    write = f'add {{"{HEARD_DESTINATION}": {{"max_tier": 2, "{FETCH}": true}}}} to {path} to allow them'
    try:
        entry = read(root).get(HEARD_DESTINATION)
    except PolicyError as e:
        return Fetch(EXPIRED_TIER, f"sync heard fetches no transcript: {e}")
    if entry is None:
        return Fetch(
            EXPIRED_TIER, f"sync heard fetches no transcript: no {HEARD_DESTINATION!r} entry; {write}"
        )
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS or entry.get(FETCH) is not True:
        return Fetch(
            EXPIRED_TIER,
            f"sync heard fetches no transcript: the {HEARD_DESTINATION!r} entry has no max_tier of 1, 2 or 3"
            f' and "{FETCH}": true; {write}',
        )
    try:
        found = _entry(path, HEARD_DESTINATION, entry, today())
    except PolicyError as e:
        return Fetch(EXPIRED_TIER, f"sync heard fetches no transcript: {e}")
    if found.expired and found.until is not None:
        return Fetch(
            EXPIRED_TIER,
            f"sync heard fetches no transcript: the {HEARD_DESTINATION!r} entry of {path} expired on"
            f" {found.until.isoformat()}; write a new until there or remove the entry",
        )
    return Fetch(found.max_tier)


def notion_entry(root: Path) -> Ceiling:
    """The `notion` entry of the policy, held against today (`logbook export notion`): handing the
    record's facts to the owner's Notion is a crossing like any other, so a record whose file does not
    name the destination, or whose entry has expired, lets nothing leave. The message is one sentence
    and says what to write."""
    path = policy_path(root)
    entry = read(root).get(NOTION_DESTINATION)
    if entry is None:
        raise PolicyError(
            f"{path} names no {NOTION_DESTINATION!r} entry, so nothing leaves for Notion; add"
            f' {{"{NOTION_DESTINATION}": {{"max_tier": 2}}}} to it to allow the export'
        )
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
        raise PolicyError(
            f'{path}: {NOTION_DESTINATION!r} must be {{"max_tier": 1, 2 or 3}}, with an optional "until" date'
        )
    found = _entry(path, NOTION_DESTINATION, entry, today())
    if found.expired and found.until is not None:
        raise PolicyError(
            f"{path}: the {NOTION_DESTINATION!r} entry expired on {found.until.isoformat()} and counts as"
            " max_tier 0, so nothing leaves for Notion; write a new until there or remove the entry"
        )
    return found


def honcho_entry(root: Path) -> Ceiling:
    """The `honcho` entry of the policy, held against today (`logbook export honcho`, #511): what a
    self-hosted Honcho reads goes on to the model it reasons with, so the entry may never widen what
    leaves. It must name `max_tier` 1 or 2: tier 3 is refused, as are `write` tools and
    `include_unsigned`, and an entry past its `until` lets nothing leave. Each refusal is one sentence
    that names the file and says what to write."""
    path = policy_path(root)
    entry = read(root).get(HONCHO_DESTINATION)
    shape = (
        f'{{"{HONCHO_DESTINATION}": {{"max_tier": 2, "until": "YYYY-MM-DD",'
        ' "model": "<the model Honcho uses>"}}'
    )
    if entry is None:
        raise PolicyError(
            f"{path} names no {HONCHO_DESTINATION!r} entry, so nothing leaves for Honcho; add {shape}"
        )
    if not isinstance(entry, dict) or entry.get("max_tier") not in TIERS:
        raise PolicyError(f"{path}: {HONCHO_DESTINATION!r} must be {shape}")
    if entry.get("max_tier") == 3:
        raise PolicyError(
            f"{path}: the {HONCHO_DESTINATION!r} entry says max_tier 3, and tier 3 never leaves for Honcho,"
            " which sends what it reads to a model; write max_tier 1 or 2"
        )
    if entry.get(WRITE):
        raise PolicyError(
            f"{path}: the {HONCHO_DESTINATION!r} entry names write tools; Honcho writes nothing to the"
            f" record, remove {WRITE!r}"
        )
    if entry.get(INCLUDE_UNSIGNED) is True:
        raise PolicyError(
            f"{path}: the {HONCHO_DESTINATION!r} entry says {INCLUDE_UNSIGNED}; only signed days leave for"
            f" Honcho, remove {INCLUDE_UNSIGNED!r}"
        )
    found = _entry(path, HONCHO_DESTINATION, entry, today())
    if found.expired and found.until is not None:
        raise PolicyError(
            f"{path}: the {HONCHO_DESTINATION!r} entry expired on {found.until.isoformat()} and counts as"
            " max_tier 0, so nothing leaves for Honcho; write a new until there or remove the entry"
        )
    return found


def import_path(root: Path) -> Path:
    return Path(root).joinpath(*IMPORT_FILE.parts)


def write_default_import(root: Path) -> Path:
    """Write the empty import policy where none exists; never overwrite one. Returns the path."""
    path = import_path(root)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_IMPORT, indent=2) + "\n", encoding="utf-8")
    return path


def disabled(root: Path) -> dict[str, str]:
    """The disabled sources as `{source: reason}`, as the file spells them (aliases are the
    caller's). A record without the file gets the empty one, so the owner finds it; a file that is
    not the documented shape raises PolicyError naming it, and the caller writes nothing."""
    write_default_import(root)
    return read_disabled(root)


def read_disabled(root: Path) -> dict[str, str]:
    """The disabled sources as `disabled` gives them, without writing the default: a record without
    the file reads as the default (`DEFAULT_IMPORT`), for a reader that writes nothing."""
    path = import_path(root)
    shape = f'{path} must be {{"disabled": [{{"source": "<adapter>", "reason": "<why>"}}, ...]}}'
    if not path.exists():
        data: Any = json.loads(json.dumps(DEFAULT_IMPORT))
    else:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise PolicyError(f"{path} is not JSON: {e}") from e
    if not isinstance(data, dict) or not isinstance(data.get("disabled"), list):
        raise PolicyError(shape)
    out: dict[str, str] = {}
    for entry in data["disabled"]:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("source"), str)
            or not isinstance(entry.get("reason"), str)
        ):
            raise PolicyError(shape)
        out[entry["source"]] = entry["reason"]
    return out


def owner_path(root: Path) -> Path:
    return Path(root).joinpath(*OWNER_FILE.parts)


def write_default_owner(root: Path) -> Path:
    """Write the empty owner aliases where none exist; never overwrite them, and never write through a
    link, a dangling one included (`owner_missing`: anything there is present). Returns the path."""
    path = owner_path(root)
    if owner_missing(root):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_OWNER, indent=2) + "\n", encoding="utf-8")
    return path


def owner_aliases(root: Path) -> dict[str, list[str]]:
    """The owner's extra aliases as `{"names": [...], "emails": [...], "phones": [...], "handles":
    [...]}`, every key present (an absent one is empty). A record without the file gets the empty
    one; a file that is not the documented shape raises PolicyError naming it."""
    path = write_default_owner(root)
    shape = (
        f'{path} must be {{"names": [...], "emails": [...], "phones": [...], "handles": [...]}}, each a list'
        " of strings"
    )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):  # a folder, a permission, bytes that are not text: never a byte
        problem = owner_problem(root) or f"{OWNER_FILE.as_posix()} cannot be read"
        raise PolicyError(f"{problem}; {OWNER_FIX}") from None
    except ValueError as e:
        raise PolicyError(f"{path} is not JSON: {e}") from e
    if not isinstance(data, dict):
        raise PolicyError(shape)
    out: dict[str, list[str]] = {}
    for key in OWNER_KEYS:
        values = data.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise PolicyError(shape)
        out[key] = [v.strip() for v in values if v.strip()]
    return out


OWNER_SHAPE = '{"names": [], "emails": [], "phones": [], "handles": []}'
OWNER_FIX = f"write it as {OWNER_SHAPE} with your own names, addresses, numbers and handles in the lists"


def owner_problem(root: Path) -> str | None:
    """What is wrong with `policy/owner.json`, as a clause of one sentence (`OWNER_FIX` says how to mend
    it), or None when it reads as `owner_aliases` reads it: missing, unreadable (a folder, a permission),
    not UTF-8, not JSON, or not the documented shape. Read only, never written, and never a byte of the
    file's contents in the words: a reader that cannot trust the owner's aliases falls back to the
    strictest thing it does and says this instead."""
    path = owner_path(root)
    name = OWNER_FILE.as_posix()
    if owner_missing(root):
        return f"{name} is missing"
    try:
        raw = path.read_bytes()
    except OSError as e:
        return f"{name} cannot be read ({e.strerror or type(e).__name__})"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return f"{name} is not UTF-8 text"
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return f"{name} is not valid JSON (line {e.lineno}, column {e.colno})"
    if not isinstance(data, dict) or not all(
        isinstance(values, list) and all(isinstance(v, str) for v in values)
        for values in (data.get(key, []) for key in OWNER_KEYS)
    ):
        return f"{name} is JSON but not {{key: a list of strings}} for each of {', '.join(OWNER_KEYS)}"
    return None


OWNER_ADD = "add one with `logbook setup --step owner`"


def owner_missing(root: Path) -> bool:
    """Whether there is no `policy/owner.json` at all: no file, no folder, no link, not even a dangling
    one. A record made before `init` wrote the file has none, and reads as main read it before all
    except junk (the owner, 29 November 2026). Anything there that cannot be looked at is not missing:
    it is present and cannot be read (`owner_problem`)."""
    path = owner_path(root)
    try:
        return not (path.is_symlink() or path.exists())
    except OSError:
        return False


def owner_missing_clause(problem: str) -> bool:
    """Whether `problem`, an `owner_problem` clause, is the one for a missing file (mended by adding one,
    `OWNER_ADD`, not by rewriting it, `OWNER_FIX`)."""
    return problem == f"{OWNER_FILE.as_posix()} is missing"


def owner_broken(root: Path) -> str | None:
    """What is wrong with `policy/owner.json` when it is there and cannot be trusted (`owner_problem`:
    unreadable, not UTF-8, not JSON, not the documented shape), as a clause; None when it reads, and
    None when it is missing, which is no fault (`owner_missing`)."""
    return None if owner_missing(root) else owner_problem(root)


def refuse_bad_owner(root: Path, refused: str) -> None:
    """The owner's ruling of 29 November 2026: a command that reads `policy/owner.json` and then writes
    or sends something refuses, before it writes or sends a byte, when the file is there and cannot be
    trusted (`owner_broken`): a PolicyError in one sentence that names what is wrong, what is `refused`
    (`2026-03-01 is not signed`, `nothing is exported`), that nothing was written, and how to mend it,
    never a byte of what the file holds. A missing file passes: it is no fault."""
    problem = owner_broken(root)
    if problem is not None:
        raise PolicyError(f"{problem}, so {refused} and nothing was written; {OWNER_FIX}")


def handle(text: str) -> str | None:
    """A handle as a ref carries it (RFC 0006 `handle`): stripped, without a leading `@`, case aside,
    since the services that show one (GitHub, X) read it so; a service prefix (`github:`) is kept.
    None for a blank one."""
    spelled = text.strip().removeprefix("@").strip().casefold()
    return spelled or None


def agents_path(root: Path) -> Path:
    return Path(root).joinpath(*AGENTS_FILE.parts)


def agent_senders(root: Path) -> dict[str, str | None]:
    """The owner's agents as `{sender id: name or None}`, in the file's order; empty when the file is
    not there (nothing is written). A file that is not the documented shape raises PolicyError
    naming it."""
    path = agents_path(root)
    if not path.exists():
        return {}
    shape = f'{path} must be {{"senders": [{{"id": "<sender id>", "name": "<optional>"}}, ...]}}'
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise PolicyError(f"{path} is not JSON: {e}") from e
    senders = data.get("senders", []) if isinstance(data, dict) else None
    if not isinstance(senders, list):
        raise PolicyError(shape)
    out: dict[str, str | None] = {}
    for entry in senders:
        sender = entry.get("id") if isinstance(entry, dict) else None
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(sender, str) or not sender.strip() or not (name is None or isinstance(name, str)):
            raise PolicyError(shape)
        out[sender.strip()] = name.strip() if isinstance(name, str) and name.strip() else None
    return out


def _write_agents(root: Path, senders: dict[str, str | None]) -> None:
    path = agents_path(root)
    entries = [{"id": sender, **({"name": name} if name else {})} for sender, name in senders.items()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"senders": entries}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def agent_add(root: Path, sender: str, name: str | None = None) -> bool:
    """Name `sender` one of the owner's agents, with `name` when given; False when the file already
    says so. A blank sender id is refused."""
    sender = sender.strip()
    if not sender:
        raise PolicyError(f"{agents_path(root)}: a sender id is needed, as the source gives it")
    known = agent_senders(root)
    name = name.strip() if name and name.strip() else None
    if sender in known and (name is None or known[sender] == name):
        return False
    known[sender] = name if name is not None else known.get(sender)
    _write_agents(root, known)
    return True


def agent_remove(root: Path, sender: str) -> bool:
    """Take `sender` off the list; False when the file does not name it."""
    known = agent_senders(root)
    if sender.strip() not in known:
        return False
    del known[sender.strip()]
    _write_agents(root, known)
    return True


def circle_path(root: Path) -> Path:
    return Path(root).joinpath(*CIRCLE_FILE.parts)


def circle(root: Path) -> dict[str, str]:
    """The circle as `{name: key}`, keys lowercase hex; empty when the file is not there. A file
    that is not the documented shape raises PolicyError naming it."""
    path = circle_path(root)
    if not path.exists():
        return {}
    shape = f'{path} must be {{"<name>": {{"key": "<64 hex characters>"}}, ...}}'
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise PolicyError(f"{path} is not JSON: {e}") from e
    if not isinstance(data, dict):
        raise PolicyError(shape)
    out: dict[str, str] = {}
    for name, entry in data.items():
        key = entry.get("key") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not isinstance(key, str) or not KEY.fullmatch(key):
            raise PolicyError(shape)
        out[name] = key.lower()
    return out


def circle_add(root: Path, name: str, key: str) -> bool:
    """Add `name` with `key` to the circle; False when the same pair is there already. A name that
    is there under another key is refused naming the file: a key is never swapped by mistake."""
    path = circle_path(root)
    known = circle(root)
    key = key.lower()
    if known.get(name) == key:
        return False
    if name in known:
        raise PolicyError(f"{path} already names {name!r} with another key; edit the file to change it")
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[name] = {"key": key}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return True
