"""The Claude apps' data export → transcript/v1 (RFC 0004), one line per conversation with the owner,
and its other parts (projects, memories, reflections, sign-ins, routines and their runs, the
artifacts and what they stored) → note/v1, document/v1 and event/v1 (`claude_parts`).

The owner talks to Claude in the apps (the web, the desktop and the phone), and those conversations
are part of the record in the shape Claude Code's sessions already are (`claude_code`, #279): the
owner's words at their tier, the assistant's beside them marked as machine text
(`logbook.core.machine`), never as a person's. The apps give the account's data on request
(Settings → Privacy → Export data).

**The layout.** The export comes now as one zip per part, named `<part>-000.zip` (a big part goes on
in `-001`, `-002` …) and downloaded into one folder: `conversations` (`conversations.json`),
`projects` (`projects/<uuid>.json`), `memories`, `artifact_data`, `claude_code_cloud`, `frames`,
`light_metadata` (`users.json`, the account's profile, and `login_history.json`, its sign-ins) and
`feedback` (Claude's reflections).
The older export was one zip of `conversations.json`, `projects.json` and `users.json`.
`logbook add claude-export <folder|zip|conversations.json>` reads the folder of parts, any one part's
zip alone, the older zip, the folder it unpacks to, or the file: every zip read as it came (nothing
is unpacked to disk), each sniffed (a part by its name and the head of one file it holds), so a bare
`add` finds them too. A zip is a part by its name; one named otherwise is the older export when it
holds `conversations.json`, else the part whose head it holds. A `<part>-000.zip` nobody knows, a zip
that does not open, a file of a part that is not JSON and a file of `frames` whose path fits no
shape this reader knows are named in the report (that last by its shape alone), never an error.
`frames` holds one folder per artifact, `artifacts/<uuid>/`: its metadata `.json`, its versions as
`versions/<id>.html` (one page) or `versions/<id>/` (a folder of the artifact's own `project/` and
the files its type provides), and every file is placed by that path (`claude_parts.role`).
`conversations.json` is read whole, as it always was. **Never opened**: `users.json`, the account's
profile, in whatever zip it lies. `light_metadata` is read by name: `login_history.json` is the
sign-ins, and any other file there is counted and named, never read. **Never read**: the account's
uuid, wherever it is.

**The conversations.** `conversations.json` is a JSON array with one object per conversation
(`uuid`, `name`, `created_at`, `updated_at`, `chat_messages`). A chat message has a `sender`
(`human` or `assistant`), `created_at`, `content` (blocks: `text`, `thinking`, `tool_use`,
`tool_result`, …), `text` (what the apps show, a placeholder for every block the export cannot
render), `attachments` (a file the owner gave, with the text extracted from it) and `files` or
`files_v2` (an image or a document uploaded, by name; the second with its kind, previews and links).
A conversation that is not an object with a `uuid` and a list of messages (each an object), or that
has no time, is skipped and counted (`skipped_malformed`); one with no words in it is counted
(`skipped_empty`). When the export gives the conversation's leaf (`current_leaf_message_uuid`) and
every message its parent (`parent_message_uuid`), only the branch the conversation stands on is
read, and a message left on another (a prompt edited, an answer asked for again) is counted
(`skipped_branch`); else every message, in the export's order.

**The turns.** The owner's turns are the `text` blocks of the `human` messages, the assistant's the
`text` blocks of the `assistant` messages; a message without blocks (an export older than them)
gives `text` alone, read without its placeholders. Never kept, and never anyone's words: thinking;
a tool call's input (an artifact's content, a search's query), counted by the tool's name
(`tool_calls`, `tools`); a tool's result; the thinking and the artifacts an export from before
artifacts were tool calls writes inline (`<antThinking>`, `<antArtifact>`), each artifact counted
under `artifacts`; an attachment's extracted text and an uploaded file, named and counted
(`attachments`: name, type — the export's, else the name's suffix — and size; `files_v2` in place of
`files` when a message has both, never its previews or links); the conversation's own summary; a
message from neither side, counted (`skipped_unknown_sender`). A name (a file's, a tool's, a
project's, the conversation's) is cut at 255 characters. A project's description, instructions and
documents go to the project's own line, never to a conversation's.

**The line.** As `claude_code` writes one: kind `transcript`, tier 2 (`--tier` sets another for a
run), source and provider `claude`, `participants` `[{"name": "owner"}, {"name": "assistant",
"machine": true}]`, `content` the turns as JSON stored once under their digest (SPEC §1.1), `at` and
`end` the first and last message (the conversation's own times when the messages have none),
`title` the conversation's name, else the first line of the owner's first turn, `raw_id`
`claude:<conversation uuid>`. Under `extra`: `conversation`, `project` (its name, when the
conversation names a project the export holds, by `projects/<uuid>.json` or `projects.json`),
`created_at` and `updated_at` (the conversation's), `tool_calls`, `tools`, `attachments`, `words`
(`{owner, machine}`), the counterpart (`{kind: agent, ref: {provider_id, claude}, name: Claude}`),
and the transcript counts every transcript has. The other parts' lines are `claude_parts`'s, their
`raw_id` `claude:<part>:<id>` so none collides with a conversation's.

**A conversation that grew.** Run with the record's `existing` lines (`claude_code.versioned`), a
conversation whose text differs from the line standing for it is a new line, `raw_id` suffixed
`:v2` (`:v3` …), that supersedes the line before (`grown`); an unchanged one is the same line and
nothing is written (`conversations_unchanged`, a text any of its versions holds included), nor for
one earlier than the record's latest version (by `updated_at`, else by where it ends: an earlier
export added after a later one, `conversations_older`), whose text is not stored either. A version
is a change of what was said: a conversation whose project the export names for the first time is
unchanged, and its line stays as it was. `conversations` counts every conversation of the export
and `conversations_new` those the record has no line for, so a dry run says them all; one that
ended before `since` is counted (`skipped_before_since`). Every other part follows the same rule
(`claude_parts`). `report` is given one line per part (found; new, grown, unchanged and older when
run against the record; skipped, by reason; what it did not read) and one naming the parts not
read. Pure: reads the export, writes nothing but through `store`, no network.
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
import zlib
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import IO, Any

from ...core.attachments import reference
from ...core.transcripts import Turn
from . import Unreadable, claude_parts
from .claude_code import (
    ASSISTANT,
    GROWN,
    MEDIA_TYPE,
    NEW,
    OLDER,
    OWNER,
    PARTICIPANTS,
    TIER,
    UNCHANGED,
    Existing,
    first_words,
    say,
    stamp,
    stored,
    versioned,
    words,
)
from .transcript import KIND, draft

__all__ = ["KIND", "NAME", "TIER", "run", "sniff"]

NAME = "claude"
COUNTERPART = {"kind": "agent", "ref": {"kind": "provider_id", "value": NAME}, "name": "Claude"}
CONVERSATIONS = "conversations.json"
PROJECTS = "projects.json"
SENDERS = {"human": OWNER, "assistant": ASSISTANT}
ROOT = "00000000-0000-4000-8000-000000000000"  # the parent of a conversation's first message
SNIFF_BYTES = 65536
SNIFF_KEY = b'"chat_messages"'
# what `text` holds in place of a block the export cannot render: never anyone's words
PLACEHOLDER = re.compile(
    r"```[^\n`]*\n\s*(?:This block is not supported on your current device yet\.|Viewing artifacts created"
    r" via the Analysis Tool web feature preview isn't yet supported on mobile\.)\s*\n```"
)
# what an export from before artifacts were tool calls writes in the text: the thinking and each
# artifact whole, never anyone's words (an artifact is counted as the tool call it later became)
THINKING = re.compile(r"<antThinking>[\s\S]*?(?:</antThinking>|\Z)")
ARTIFACT = re.compile(r"<antArtifact\b[^>]*>[\s\S]*?(?:</antArtifact>|\Z)")
ARTIFACTS = "artifacts"  # the tool's name for an artifact, as the export's tool_use blocks give it
NAME_CHARS = 255  # a file's, a tool's, a project's or a conversation's name, at most
NOTED = {
    NEW: "conversations_new",
    GROWN: "grown",
    UNCHANGED: "conversations_unchanged",
    OLDER: "conversations_older",
}
READ_ERRORS = (OSError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error)  # a damaged zip, a disk
USERS = "users.json"  # the account's profile: never opened
LOGIN_HISTORY = "login_history.json"  # light_metadata's sign-ins, read by this name only
# the parts of the export as it comes now, one zip each (`memories-000.zip`; a big one goes on in -001, …)
PART_ZIP = re.compile(r"^(?P<part>[a-z][a-z0-9_]*)-(?P<number>\d+)\b")
PARTS = (
    "conversations",
    "projects",
    "memories",
    "artifact_data",
    "claude_code_cloud",
    "frames",
    "light_metadata",
    "feedback",
)
READ = frozenset(PARTS)
UNREAD_PARTS: dict[str, str] = {}  # a part this version knows and does not read yet, in words
# the report's lines, in order: a part's own, `claude_code_cloud`'s two (its routines and their runs)
REPORTED = (
    "conversations",
    "projects",
    "memories",
    "artifact_data",
    "routines",
    "runs",
    "frames",
    "light_metadata",
    "feedback",
)
LABELS = {  # a part as its report line names it
    "artifact_data": "artifact data",
    "frames": "artifacts",
    "light_metadata": "sign-ins",
    "feedback": "reflections",
}
ROUTINES, RUNS = "routines.json", "routine_runs.json"  # claude_code_cloud's two files
MARKERS = {  # what the head of one of a part's JSON files holds, for a zip whose name does not say
    "projects": b'"prompt_template"',
    "memories": b'"memory_files"',
    "artifact_data": b'"documents"',
    "claude_code_cloud": b'"routine_id"',
    "frames": b'"active_version"',
    "feedback": b'"reflections"',
}
SNIFF_ZIPS = 16  # a folder: at most this many part zips looked into
SNIFF_FILES = 8  # a zip: at most this many JSON files looked into
SHOWN = 5  # names of files not read, at most, before "and n more"
CONVERSATION_SKIPS = {  # a conversation's own skip counts → the reason its part's line says
    "skipped_malformed": "malformed",
    "skipped_empty": "with no words",
}


# -- the export's parts ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Member:
    """One file of the export, read where it lies (a zip's member, or a file of a folder)."""

    part: str
    path: PurePosixPath  # inside its zip, or the file's name in its folder
    where: str  # the zip's name, or the folder's
    open: Callable[[], IO[bytes]]

    def read(self) -> bytes:
        with self.open() as fh:
            return fh.read()


@dataclass
class Export:
    """What `run` found at the path it was given: the members of each part it reads, and what it
    does not read, by name."""

    members: dict[str, list[Member]] = field(default_factory=dict)
    unread: list[str] = field(default_factory=list)  # parts and files never read, by name

    def add(self, member: Member) -> None:
        self.members.setdefault(member.part, []).append(member)


def part_of(name: str) -> str | None:
    """The part a zip's name says it holds (`memories-000.zip` holds `memories`), or None."""
    match = PART_ZIP.match(name.casefold())
    return match.group("part") if match else None


def sniff(path: Path) -> bool:
    """The export in either layout: a folder of its part zips (`conversations-000.zip`, …), one of
    them, the older single zip or the folder it unpacks to, or its `conversations.json`. Each part
    is known by its name and by the head of one file it holds (`chat_messages`, `memory_files`,
    `login_history.json`, …), so a zip of the same name from another app is not taken. Reads the
    heads of a few files at most, never `users.json`; never raises."""
    try:
        path = Path(path)
        if path.is_dir():
            if _looks(path / CONVERSATIONS):
                return True
            zips = sorted(f for f in path.iterdir() if f.is_file() and part_of(f.name) in PARTS)
            return any(_sniff_zip(f) for f in zips[:SNIFF_ZIPS])
        if not path.is_file():
            return False
        if path.name == CONVERSATIONS:
            return _looks(path)
        return zipfile.is_zipfile(path) and _sniff_zip(path)
    except (*READ_ERRORS, ValueError):
        return False


def _sniff_zip(file: Path) -> bool:
    with zipfile.ZipFile(file) as z:
        named = part_of(file.name)
        if named in PARTS:
            return _holds(z, named)
        member = _member(z, CONVERSATIONS)
        if member is not None:
            with z.open(member) as fh:
                return _is_head(fh.read(SNIFF_BYTES))
        return any(_holds(z, part) for part in (*MARKERS, "light_metadata"))


def _holds(z: zipfile.ZipFile, part: str) -> bool:
    """Whether the zip holds a file of `part`: by its path for the parts known by one (the
    conversations, the sign-ins), else by the head of one of the first JSON files it holds (an
    object, for the parts whose files are). `users.json` is never opened."""
    if part == "light_metadata":
        return _member(z, LOGIN_HISTORY) is not None
    if part == "conversations":
        member = _member(z, CONVERSATIONS)
        if member is None:
            return False
        with z.open(member) as fh:
            return _is_head(fh.read(SNIFF_BYTES))
    marker = MARKERS.get(part)
    if marker is None:
        return False
    files = [
        i
        for i in z.infolist()
        if not i.is_dir()
        and PurePosixPath(i.filename).suffix == ".json"
        and PurePosixPath(i.filename).name != USERS
        and (part != "frames" or _beside_versions(PurePosixPath(i.filename)))
    ]
    for info in files[:SNIFF_FILES]:
        with z.open(info) as fh:
            head = _object_head(fh)
        if marker in head:
            return True
    return False


def _beside_versions(path: PurePosixPath) -> bool:
    """A `.json` at the top of an artifact's folder (`artifacts/<uuid>/<name>.json`), where its
    metadata lies: the part's other JSON (a type's reference files, …) may come first in the zip."""
    located = claude_parts.locate(path)
    return located is not None and len(located[1].parts) == 1


def _object_head(fh: IO[bytes]) -> bytes:
    """The head of a JSON file that is an object, else nothing: a file that is a list is left at its
    first character."""
    first = fh.read(1)
    while first in (b"\xef", b"\xbb", b"\xbf", b" ", b"\t", b"\r", b"\n"):
        first = fh.read(1)
    return first + fh.read(SNIFF_BYTES) if first == b"{" else b""


def _looks(file: Path) -> bool:
    if not file.is_file():
        return False
    with file.open("rb") as fh:
        return _is_head(fh.read(SNIFF_BYTES))


def _is_head(head: bytes) -> bool:
    return head.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"[") and SNIFF_KEY in head


def _member(z: zipfile.ZipFile, name: str, beside: PurePosixPath | None = None) -> str | None:
    """The zip's member called `name` nearest its root (in the folder `beside`, when given), by its
    path's parts; never extracted."""
    found = [
        info.filename
        for info in z.infolist()
        if not info.is_dir()
        and PurePosixPath(info.filename).name == name
        and (beside is None or PurePosixPath(info.filename).parent == beside)
    ]
    return min(found, key=lambda f: (len(PurePosixPath(f).parts), f)) if found else None


def _export(path: Path, stack: ExitStack) -> Export:
    """The export's members at `path`, the zips held open on `stack` while the run reads them.
    Raises `Unreadable` when `path` holds no part this reader knows."""
    found = Export()
    try:
        if path.is_dir():
            if (path / CONVERSATIONS).is_file():  # the older export, unpacked
                _older_folder(path, found)
            for file in sorted(f for f in path.iterdir() if f.is_file() and part_of(f.name) is not None):
                _zip(file, stack, found)
        elif path.is_file() and path.name == CONVERSATIONS:
            _older_folder(path.parent, found, only=path)
        elif path.is_file() and zipfile.is_zipfile(path):
            _zip(path, stack, found)
        else:
            raise Unreadable(
                f"{path.name}: not a Claude export (its zips, its folder or {CONVERSATIONS}); nothing read"
            )
    except READ_ERRORS as e:
        raise Unreadable(
            f"{path.name}: the Claude export could not be read ({type(e).__name__}); nothing read"
        ) from None
    if not found.members:
        raise Unreadable(
            f"{path.name}: no part of a Claude export"
            + (f" this version reads (found {', '.join(found.unread)})" if found.unread else "")
            + f" and no {CONVERSATIONS}, so no Claude export; nothing read"
        )
    return found


def _older_folder(folder: Path, found: Export, only: Path | None = None) -> None:
    """The older export unpacked: `conversations.json` and the `projects.json` beside it; never
    `users.json`, the account."""
    for part, file in (("conversations", only or folder / CONVERSATIONS), ("projects", folder / PROJECTS)):
        if file.is_file():
            found.add(Member(part, PurePosixPath(file.name), folder.name, _file_opener(file)))


def _file_opener(file: Path) -> Callable[[], IO[bytes]]:
    return lambda: file.open("rb")


def _zip(file: Path, stack: ExitStack, found: Export) -> None:
    """The members of one zip: a part's (`<part>-000.zip`, by its name, else by what it holds) or
    the older export's (`conversations.json` and `projects.json`). A part this version does not
    read, and a zip that is not one, is named in `found.unread`."""
    if not zipfile.is_zipfile(file):
        found.unread.append(f"{file.name} (not a zip that opens)")
        return
    z = stack.enter_context(zipfile.ZipFile(file))
    part = part_of(file.name)
    if part not in PARTS:
        older = _member(z, CONVERSATIONS)
        if older is not None:  # the older export's one zip, under any name
            found.add(Member("conversations", PurePosixPath(older), file.name, _opener(z, older)))
            projects = _member(z, PROJECTS, beside=PurePosixPath(older).parent)
            if projects is not None:
                found.add(Member("projects", PurePosixPath(projects), file.name, _opener(z, projects)))
            return
        part = next((p for p in PARTS if _holds(z, p)), None)
    if part is None:
        found.unread.append(f"{file.name} (not a part this version knows)")
        return
    if part not in READ:
        found.unread.append(f"{file.name} ({UNREAD_PARTS.get(part, 'not read by this version')})")
        return
    for info in z.infolist():
        if not info.is_dir():
            found.add(Member(part, PurePosixPath(info.filename), file.name, _opener(z, info.filename)))


def _opener(z: zipfile.ZipFile, name: str) -> Callable[[], IO[bytes]]:
    return lambda: z.open(name)


# -- run ---------------------------------------------------------------------------------------------


class Tally:
    """What a run found of each part, for the lines `report` is given: found, new, grown,
    unchanged, older, skipped by reason, and what was not read."""

    def __init__(self) -> None:
        self.counts: dict[str, Counter[str]] = {}
        self.skips: dict[str, Counter[str]] = {}
        self.notes: dict[str, list[str]] = {}

    def count(self, part: str, key: str, n: int = 1) -> None:
        if n:
            self.counts.setdefault(part, Counter())[key] += n

    def skip(self, part: str, reason: str) -> None:
        self.skips.setdefault(part, Counter())[reason] += 1

    def note(self, part: str, text: str) -> None:
        self.notes.setdefault(part, []).append(text)

    def lines(self, unread: list[str], known: bool) -> list[str]:
        said = []
        for part in REPORTED:
            counts, skips = self.counts.get(part, Counter()), self.skips.get(part, Counter())
            if not counts and not skips and part not in self.notes:
                continue
            words = [f"{counts['found']:,} found"]
            if known:
                words += [f"{counts[how]:,} {how}" for how in (NEW, GROWN, UNCHANGED, OLDER) if counts[how]]
                if not any(counts[how] for how in (NEW, GROWN, UNCHANGED, OLDER)):
                    words.append("none to write")
            else:
                words.append(f"{counts['lines']:,} lines")
            if skips:
                reasons = ", ".join(f"{n:,} {reason}" for reason, n in sorted(skips.items()))
                words.append(f"{sum(skips.values()):,} skipped ({reasons})")
            words += self.notes.get(part, [])
            said.append(f"{LABELS.get(part, part)}: " + ", ".join(words))
        if unread:
            said.append("not read: " + "; ".join(unread))
        return said


def run(
    path: Path,
    since: str | None = None,
    counts: dict[str, int] | None = None,
    tier: int | None = None,
    store: Callable[[bytes], object] | None = None,
    existing: Existing | None = None,
    report: list[str] | None = None,
) -> Iterator[dict[str, Any]]:
    """The line drafts of the export at `path` (a folder of its part zips, one of them, the older
    zip or its folder, or `conversations.json`): one transcript/v1 line per conversation, in the
    export's order, then the other parts' (`claude_parts`). `since` (RFC3339 UTC) leaves out a line
    that ended before it; `tier` replaces 2 for the run (never for a note, which RFC 0010 holds at
    2); `store` is given each line's bytes just before it; `existing` (the record's lines by
    (source, raw_id)) makes a changed item a correction and says which are new, unchanged or older
    than the record's line (an earlier export, never written back over a later one); `report` is
    given one line per part, and one naming what was not read. Raises `Unreadable` for an input
    that holds no export, or whose conversations do not parse."""
    counts = counts if counts is not None else {}
    tally = Tally()
    tier = tier or TIER
    if store is not None:
        store = _once(store)
    with ExitStack() as stack:
        export = _export(Path(path), stack)
        projects = _projects(export.members.get("projects", []), tally)
        names = claude_parts.project_names(projects)
        for member in export.members.get("conversations", []):
            if member.path.name != CONVERSATIONS:
                tally.note("conversations", f"{member.path.name} not read")
                continue
            for conversation in _conversations(_bytes(member)):
                _count(counts, "conversations")
                tally.count("conversations", "found")
                before = {k: counts.get(k, 0) for k in CONVERSATION_SKIPS}
                found = _conversation(conversation, names, counts, tier)
                for key, reason in CONVERSATION_SKIPS.items():
                    if counts.get(key, 0) > before[key]:
                        tally.skip("conversations", reason)
                if found is None:
                    continue
                line, text = found
                yield from _emit(
                    "conversations", claude_parts.Found(line, [text]), since, existing, store, tally, counts
                )
        for found_line in claude_parts.projects(projects, lambda reason: tally.skip("projects", reason)):
            yield from _emit("projects", found_line, since, existing, store, tally, counts)
        for name in ("memories", "light_metadata", "feedback"):
            for obj in _objects(name, export.members.get(name, []), tally):
                tally.count(name, "found", _found(name, obj))
                for found_line in _part(name, obj, tier, tally):
                    yield from _emit(name, found_line, since, existing, store, tally, counts)
        for member, data, obj in _parsed("artifact_data", export.members.get("artifact_data", []), tally):
            tally.count("artifact_data", "found")
            made = claude_parts.artifact_data(
                str(member.path), data, obj, tier, lambda reason: tally.skip("artifact_data", reason)
            )
            for found_line in made:
                yield from _emit("artifact_data", found_line, since, existing, store, tally, counts)
        for found_line, cloud in _cloud(export.members.get("claude_code_cloud", []), tier, tally):
            yield from _emit(cloud, found_line, since, existing, store, tally, counts)
        for found_line in _frames(export.members.get("frames", []), tier, tally):
            yield from _emit("frames", found_line, since, existing, store, tally, counts)
    if report is not None:
        report.extend(tally.lines(export.unread, existing is not None))


def _part(name: str, obj: Any, tier: int, tally: Tally) -> Iterator[claude_parts.Found]:
    """The lines of one file of a part that is not the conversations nor the projects."""

    def skip(reason: str) -> None:
        tally.skip(name, reason)

    if name == "memories":
        return claude_parts.memories(obj, tier, skip)
    if name == "light_metadata":
        return claude_parts.sign_ins(obj, tier, skip)
    return claude_parts.reflections(obj, tier, skip, lambda text: tally.note(name, text))


def _emit(
    part: str,
    found: claude_parts.Found,
    since: str | None,
    existing: Existing | None,
    store: Callable[[bytes], object] | None,
    tally: Tally,
    counts: dict[str, int],
) -> Iterator[dict[str, Any]]:
    """The line as `versioned` makes it, its bytes stored first unless it is an older copy."""
    line = found.line
    if since and _last(line) < since:
        _count(counts, "skipped_before_since")
        tally.skip(part, "before --since")
        return
    line, how = versioned(line, existing, found.digest)
    tally.count(part, "lines")
    if existing is not None:
        tally.count(part, how)
        if part == "conversations":
            _count(counts, NOTED[how])
    if store is not None and how != OLDER:  # an older copy is never written: nor are its bytes
        for data in found.blobs:
            store(data)
    yield line


def _once(store: Callable[[bytes], object]) -> Callable[[bytes], object]:
    """`store`, given the same bytes once a run: a font two artifacts use, a document two projects hold."""
    seen: set[str] = set()

    def once(data: bytes) -> object:
        key = hashlib.sha256(data).hexdigest()
        if key in seen:
            return None
        seen.add(key)
        return store(data)

    return once


def _last(line: Mapping[str, Any]) -> str:
    """Where a line ends, for `since`: its `end`, else its `at`, else (a note) when it last changed."""
    payload = line.get("payload") or {}
    return max(str(t) for t in (line.get("end"), line.get("at"), payload.get("modified_at")) if t)


def _bytes(member: Member) -> bytes:
    try:
        return member.read()
    except READ_ERRORS as e:
        raise Unreadable(
            f"{member.where}: {member.path.name} could not be read ({type(e).__name__}); nothing read"
        ) from None


def _conversations(data: bytes) -> list[Any]:
    try:
        found = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise Unreadable(
            f"{CONVERSATIONS} does not parse as JSON ({type(e).__name__}); nothing read"
        ) from None
    if not isinstance(found, list):
        raise Unreadable(f"{CONVERSATIONS} is not a list of conversations; nothing read")
    return found


def _projects(members: list[Member], tally: Tally) -> list[Any]:
    """Every project of the export: one object per `projects/<uuid>.json`, or the older
    `projects.json`'s list. A file that does not parse names no project and is counted."""
    found: list[Any] = []
    for obj in _objects("projects", members, tally):
        found.extend(obj if isinstance(obj, list) else [obj])
    tally.count("projects", "found", len(found))
    return found


def _objects(part: str, members: list[Member], tally: Tally) -> Iterator[Any]:
    """The parsed JSON of each of a part's `.json` files, in path order (`_parsed`)."""
    for _member, _data, obj in _parsed(part, members, tally):
        yield obj


def _parsed(part: str, members: list[Member], tally: Tally) -> Iterator[tuple[Member, bytes, Any]]:
    """Each of a part's `.json` files, in path order: the file, its bytes and its parsed JSON. A
    file of another kind, and one that does not parse, is counted; `users.json`, the account's
    profile, is never opened, and of `light_metadata` only `login_history.json` is read (any other
    file there counted and named)."""
    others: list[str] = []
    for member in sorted(members, key=lambda m: (m.where, str(m.path))):
        if member.path.suffix.casefold() != ".json":
            others.append(member.path.name)
            continue
        if member.path.name == USERS:
            tally.note(part, f"the account's profile ({USERS}) never opened")
            continue
        if part == "light_metadata" and member.path.name != LOGIN_HISTORY:
            others.append(member.path.name)
            continue
        try:
            data = member.read()
            obj = json.loads(data.decode("utf-8-sig"))
        except (*READ_ERRORS, UnicodeDecodeError, ValueError, RecursionError):
            tally.skip(part, "a file that does not parse")
            continue
        yield member, data, obj
    if others:
        shown = ", ".join(others[:SHOWN]) + (
            f" and {len(others) - SHOWN:,} more" if len(others) > SHOWN else ""
        )
        tally.note(part, f"{len(others):,} other file{'s' if len(others) != 1 else ''} not read ({shown})")


def _cloud(members: list[Member], tier: int, tally: Tally) -> Iterator[tuple[claude_parts.Found, str]]:
    """`claude_code_cloud`: its routines (`routines.json`), then their runs (`routine_runs.json`),
    each run titled by its routine's name; any other file is named, never read."""
    by_name: dict[str, list[Any]] = {ROUTINES: [], RUNS: []}
    for member, _data, obj in _parsed("routines", members, tally):
        if member.path.name in by_name:
            by_name[member.path.name].append(obj)
        else:
            tally.note("routines", f"{member.path.name} not read")
    names: dict[str, str] = {}
    for obj in by_name[ROUTINES]:
        names.update(claude_parts.routine_names(obj))
    for part, file in (("routines", ROUTINES), ("runs", RUNS)):
        for obj in by_name[file]:
            items = obj.get(claude_parts.CLOUD) if isinstance(obj, Mapping) else None
            tally.count(part, "found", len(items) if isinstance(items, list) else 0)

            def skip(reason: str, part: str = part) -> None:
                tally.skip(part, reason)

            made = (
                claude_parts.routines(obj, skip)
                if part == "routines"
                else claude_parts.runs(obj, names, tier, skip)
            )
            for found_line in made:
                yield found_line, part


def _frames(members: list[Member], tier: int, tally: Tally) -> Iterator[claude_parts.Found]:
    """`frames`, the artifacts: one folder per artifact, `artifacts/<uuid>/`, each file placed by its
    path (`claude_parts.locate`, `claude_parts.role`). The `.json` files beside an artifact's
    `versions/` are read for its entry; one that is an empty list is counted. Of the active version
    every file is kept; an older version's files, and the files of a folder with no entry, are
    counted, never read; a file of no known shape is counted by its shape alone, never its names."""
    artifacts: dict[str, claude_parts.Artifact] = {}
    tops: list[Member] = []
    placed: list[tuple[claude_parts.Artifact, str, str | None, PurePosixPath, Member]] = []
    unplaced: Counter[str] = Counter()
    for member in sorted(members, key=lambda m: (m.where, str(m.path))):
        located = claude_parts.locate(member.path)
        found = claude_parts.role(located[1]) if located else None
        if located is None or found is None:
            unplaced[claude_parts.shape(member.path)] += 1
            continue
        uuid, inside = located
        artifact = artifacts.setdefault(uuid, claude_parts.Artifact(uuid))
        group, version = found
        if group == claude_parts.METADATA and len(inside.parts) == 1:
            tops.append(member)  # the entry, perhaps
        placed.append((artifact, group, version, inside, member))
    entries: set[str] = set()  # an entry, or one that is an empty list: not a file of the artifact
    unparsed = {str(m.path) for m in tops}  # a file that does not parse is counted by `_parsed`
    for member, _data, obj in _parsed("frames", tops, tally):
        unparsed.discard(str(member.path))
        located = claude_parts.locate(member.path)
        owner = artifacts[located[0]] if located else None
        if owner is None:
            continue
        if claude_parts.is_artifact(obj) and owner.entry is None:
            owner.path, owner.entry = member.path, obj
            entries.add(str(member.path))
            tally.count("frames", "found")
        elif obj == []:
            tally.count("frames", "found")
            tally.skip("frames", "empty")
            entries.add(str(member.path))
    orphans = 0
    for artifact, group, version, inside, member in placed:
        if str(member.path) in entries or str(member.path) in unparsed:
            continue
        if artifact.entry is None:
            orphans += 1
        elif version is not None and version != artifact.active:
            artifact.older += 1
        else:
            artifact.files.append((group, inside, member.read))
    for artifact in artifacts.values():
        made = claude_parts.artifact(artifact, tier, lambda reason: tally.skip("frames", reason))
        if made is not None:
            yield made
    older = sum(a.older for a in artifacts.values())
    if older:
        tally.note("frames", f"{older:,} file{'s' if older != 1 else ''} of older versions counted, not kept")
    if orphans:
        tally.note(
            "frames",
            f"{orphans:,} file{'s' if orphans != 1 else ''} of artifacts with no entry counted, not read",
        )
    if unplaced:
        shapes = ", ".join(f"{n:,} {shape}" for shape, n in sorted(unplaced.items()))
        n = sum(unplaced.values())
        tally.note("frames", f"{n:,} file{'s' if n != 1 else ''} no artifact places, not read ({shapes})")


def _found(part: str, obj: Any) -> int:
    """How many items one file of a part holds: memory files and the conversations' memory, sign-ins,
    reflections."""
    if not isinstance(obj, Mapping):
        return 0
    if part == "memories":
        files = obj.get("memory_files")
        memory = obj.get("conversations_memory")
        return (len(files) if isinstance(files, list) else 0) + bool(
            isinstance(memory, str) and memory.strip()
        )
    key = {"light_metadata": "login_events", "feedback": "reflections"}[part]
    items = obj.get(key)
    return len(items) if isinstance(items, list) else 0


class _Conversation:
    """What one conversation holds, read message by message."""

    def __init__(self) -> None:
        self.turns: list[Turn] = []
        self.stamps: list[str] = []
        self.tools: Counter[str] = Counter()
        self.attachments: list[dict[str, Any]] = []


def _conversation(
    conversation: object, projects: Mapping[str, str], counts: dict[str, int], tier: int
) -> tuple[dict[str, Any], bytes] | None:
    if not isinstance(conversation, Mapping):
        _count(counts, "skipped_malformed")
        return None
    uuid = _text(conversation.get("uuid"))
    messages = conversation.get("chat_messages")
    if uuid is None or not isinstance(messages, list) or not all(isinstance(m, Mapping) for m in messages):
        _count(counts, "skipped_malformed")
        return None
    held = _Conversation()
    for message in _branch(conversation, messages, counts):
        _message(message, held, counts)
    created, updated = stamp(conversation.get("created_at")), stamp(conversation.get("updated_at"))
    stamps = sorted(held.stamps)
    first = stamps[0] if stamps else created
    last = stamps[-1] if stamps else updated or created
    if first is None:
        _count(counts, "skipped_malformed")
        return None
    if not held.turns:
        _count(counts, "skipped_empty")
        return None
    data = stored(held.turns)
    extra: dict[str, Any] = {"conversation": uuid}
    project = _project(conversation, projects)
    if project:
        extra["project"] = project
    if created:
        extra["created_at"] = created
    if updated:
        extra["updated_at"] = updated
    extra["tool_calls"] = sum(held.tools.values())
    extra["tools"] = dict(sorted(held.tools.items()))
    if held.attachments:
        extra["attachments"] = held.attachments
    extra["words"] = words(held.turns)
    extra["counterpart"] = dict(COUNTERPART)
    line = draft(
        source=NAME,
        at=first,
        end=last,
        raw_id=f"{NAME}:{uuid}",
        content=reference(data, MEDIA_TYPE),
        turns=held.turns,
        tier=tier,
        title=_name(conversation.get("name")) or first_words(held.turns),
        participants=[dict(p) for p in PARTICIPANTS],
        extra=extra,
    )
    return line, data


def _branch(
    conversation: Mapping[str, Any], messages: list[Mapping[str, Any]], counts: dict[str, int]
) -> list[Mapping[str, Any]]:
    """The messages of the branch the conversation stands on, oldest first: walked from its
    `current_leaf_message_uuid` up the `parent_message_uuid` links when the export gives the leaf
    and every message its parent, a message left on another branch (a prompt edited, an answer
    asked for again) counted (`skipped_branch`); else, and when the walk meets a parent the export
    does not hold before the root, every message, in the export's order."""
    leaf = _text(conversation.get("current_leaf_message_uuid"))
    by_uuid = {uuid: m for m in messages if (uuid := _text(m.get("uuid"))) is not None}
    if leaf not in by_uuid or not all(isinstance(m.get("parent_message_uuid"), str) for m in messages):
        return messages
    chain: list[Mapping[str, Any]] = []
    seen: set[str] = set()
    at: str | None = leaf
    while at is not None and at in by_uuid and at not in seen:
        seen.add(at)
        chain.append(by_uuid[at])
        at = _text(by_uuid[at].get("parent_message_uuid"))
    if at is not None and at != ROOT:  # a parent the export does not hold, or a loop: no branch to trust
        return messages
    if len(messages) > len(chain):
        counts["skipped_branch"] = counts.get("skipped_branch", 0) + len(messages) - len(chain)
    return chain[::-1]


def _message(message: Mapping[str, Any], held: _Conversation, counts: dict[str, int]) -> None:
    speaker = SENDERS.get(str(message.get("sender")))
    if speaker is None:
        _count(counts, "skipped_unknown_sender")  # never the owner's words, nor the assistant's
        return
    when = stamp(message.get("created_at"))
    if when is not None:
        held.stamps.append(when)
    files = _list(message.get("files_v2")) or _list(message.get("files"))  # two views of one upload
    for given in [*_list(message.get("attachments")), *files]:
        if isinstance(given, Mapping):
            held.attachments.append(_attachment(given))
    content = message.get("content")
    if not isinstance(content, list) or not content:  # an export older than the blocks: the text
        if isinstance(message.get("text"), str):
            _say(held, speaker, message["text"])
        return
    for block in content:
        if not isinstance(block, Mapping):
            continue
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            _say(held, speaker, block["text"])
        elif block.get("type") == "tool_use":
            held.tools[_name(block.get("name")) or "unnamed"] += 1
        # thinking, a tool's result and every other block: never kept


def _say(held: _Conversation, speaker: str, text: str) -> None:
    """`text` as `speaker`'s, without what is never anyone's words: the export's placeholders, and
    the thinking and the artifacts an older export writes inline (each artifact counted)."""
    text, placeholders = PLACEHOLDER.subn("", text)
    text, thoughts = THINKING.subn("", text)
    text, artifacts = ARTIFACT.subn("", text)
    if artifacts:
        held.tools[ARTIFACTS] += artifacts
    if placeholders or thoughts or artifacts:
        text = re.sub(r"\n[ \t]*(?:\n[ \t]*)+\n", "\n\n", text)  # the blank lines a block left behind
    say(held.turns, speaker, text)


def _attachment(given: Mapping[str, Any]) -> dict[str, Any]:
    """A file by its name, type and size as the export gives them (the type, when it gives none, the
    name's suffix); its extracted text, its previews and its links never."""
    name = _name(given.get("file_name"))
    named: dict[str, Any] = {"name": name or "unnamed"}
    suffix = PurePosixPath(name).suffix.lstrip(".").casefold() if name else ""
    kind = _name(given.get("file_type")) or _name(given.get("file_kind")) or _name(suffix)
    if kind:
        named["type"] = kind
    size = given.get("file_size")
    if isinstance(size, int) and not isinstance(size, bool) and size >= 0:
        named["bytes"] = size
    return named


def _project(conversation: Mapping[str, Any], projects: Mapping[str, str]) -> str | None:
    """The name of the project the conversation is in, when the export links one it lists: a
    `project_uuid`, or a `project` naming one by uuid."""
    project = conversation.get("project")
    uuid = _text(project.get("uuid")) if isinstance(project, Mapping) else None
    uuid = uuid or _text(conversation.get("project_uuid"))
    return projects.get(uuid) if uuid else None


def _name(value: object) -> str | None:
    """A name as `_text` reads it, cut at NAME_CHARS: a name is never a way in for a document."""
    name = _text(value)
    if name is None or len(name) <= NAME_CHARS:
        return name
    return name[: NAME_CHARS - 1].rstrip() + "…"


def _list(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def _count(counts: dict[str, int], name: str) -> None:
    counts[name] = counts.get(name, 0) + 1


def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None
