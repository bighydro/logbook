"""LinkedIn's data export (CSV) → message/v1 and social/v1.

LinkedIn gives the account's data on request (Settings & Privacy → Data privacy → Get a copy of your
data; docs/adapters/linkedin.md): a zip of CSV files. `logbook add linkedin <zip|folder|file>` reads the
zip as it came (nothing is unpacked to disk), the folder it unpacks to, or `messages.csv` or
`Connections.csv` alone. Three files are read, found by their name wherever they sit, case aside, their
columns by their header, case aside, in any order; a column this does not need may be missing.

**`messages.csv`**: one `message/v1` line per message (RFC 0008), tier 2, source `linkedin`, `at` its
`DATE` (`2026-05-16 10:15:03 UTC`; a date in any other form is skipped and counted, never guessed at).
`chat` is the conversation: its `CONVERSATION ID`, `group` when more than two people take part, `name`
its title, else the other person of a direct one. The sender is `{handle, linkedin:<the name in the
profile's address>, name}`, or `{provider_id, linkedin:<name>, name}` for an account that is gone and has no
address. `text` is the `CONTENT`; `extra` holds the `folder`, the `subject` and the `attachments`, their
links without the query (it carries a token, and it expires); nothing is fetched. A draft, and a message
with no text, subject or attachment, is skipped and counted. `raw_id` is `<conversation>:<time>:<sha256 of
the subject and the text>[:16]`, `:<n>` added to a second message identical to the first: the export gives
a message no id, and nothing in the key changes when a person renames themselves or a link expires.

**The owner** is the person `Profile.csv` names (`First Name` and `Last Name`; nothing else of it is
read) or `policy/owner.json` does (`owner_aliases`); of two people by that name, the one in more
conversations. When neither names anyone in the messages, the one person in every conversation is the
owner, and said (`owner_in_every_chat`); when that is nobody or more than one, `run` raises
`Unreadable` and nothing is read.

**No doubles with Beeper.** Beeper bridges LinkedIn, so the record may hold some of these messages under
Beeper's ids. `add` passes `bridged`, which gives the record's Beeper lines of a network between two
days. A message is held by one of them, one for one and the nearest in time first, when both are the
owner's or both are not, the text is the same (white space aside), they are at most `NEAR_S` apart, and
the conversation is the same: the sender's name for a received message, the chat's name for a sent one,
or a Beeper chat already known to be this conversation by another message both hold. Such a message is
left out and counted (`skipped_held_by_beeper`). When in doubt it is written: a double can be retracted,
a message left out is not in the record.

**`Connections.csv`**: one `social/v1` line per connection (RFC 0048), `action` `connect`, tier 2, the
`counterpart` `{handle, linkedin:<…>}` and the profile's `url`. The export gives the day only, so `at` is that
day's start in the record's zone and `extra.date` the day. `extra` also holds the `name`, and the
`email`, `company` and `position` of an export made before LinkedIn dropped those columns (20 December
2026). `raw_id` is `connect:<day>:<sha256 of the handle, else of the url>[:16]`, so an export from
either side of that change gives the same ids.

Every other file is never opened. Pure: reads the export, writes nothing, no network.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
import zipfile
import zlib
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import IO, Any
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

from . import Unreadable

__all__ = ["NAME", "TIER", "run", "sniff"]

NAME = "linkedin"
TIER = 2
MESSAGE, MESSAGE_SCHEMA = "message", "message/v1"
SOCIAL, SOCIAL_SCHEMA = "social", "social/v1"

MESSAGES, CONNECTIONS, PROFILE = "messages.csv", "connections.csv", "profile.csv"
NEEDS = {  # file → the columns that make it LinkedIn's
    MESSAGES: frozenset({"conversation id", "from", "date", "content"}),
    CONNECTIONS: frozenset({"first name", "last name", "url", "connected on"}),
    PROFILE: frozenset({"first name", "last name"}),
}
PREAMBLE_ROWS = 20  # Connections.csv opens with a note before its header
SNIFF_BYTES = 8192
FIELD_LIMIT = 1 << 27  # csv's own 128 KB is less than a long message
EARLIEST = "2003-05-05"  # the day LinkedIn opened
NEAR_S = 60  # how far apart one message's time may be in the export and in Beeper
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
CONNECTED_ON = re.compile(r"^(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{4})$")
BETWEEN_LINKS = re.compile(r"[\s,;]+(?=https?://)")
READ_ERRORS = (OSError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error, UnicodeDecodeError, csv.Error)

Row = dict[str, str]  # column, folded → value, stripped
Bridged = Callable[[str, str, str], Iterable[Mapping[str, Any]]]  # (network, first day, last day) → lines


# -- the export: a zip, a folder or one file --------------------------------------------------------------


class _Export:
    """The export's files that are read, by their lower-case name; a zip's members are never extracted."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.zip: zipfile.ZipFile | None = None
        self.files: dict[str, list[str]] = {}
        if path.is_dir():
            names = [f.relative_to(path).as_posix() for f in path.rglob("*") if f.is_file()]
        elif zipfile.is_zipfile(path):
            self.zip = zipfile.ZipFile(path)
            names = [i.filename for i in self.zip.infolist() if not i.is_dir()]
        else:
            names = [path.name]
        for name in sorted(names):
            low = PurePosixPath(name).name.casefold()
            if low in NEEDS:
                self.files.setdefault(low, []).append(name)

    def __enter__(self) -> _Export:
        return self

    def __exit__(self, *exc: object) -> None:
        if self.zip is not None:
            self.zip.close()

    def open(self, name: str) -> IO[bytes]:
        if self.zip is not None:
            return self.zip.open(name)
        if self.path.is_dir():
            return self.path.joinpath(*PurePosixPath(name).parts).open("rb")
        return self.path.open("rb")

    def is_linkedins(self, low: str) -> bool:
        """Whether a file of this name has LinkedIn's columns, by its first bytes."""
        for name in self.files.get(low, []):
            with self.open(name) as fh:
                head = fh.read(SNIFF_BYTES).decode("utf-8-sig", errors="replace")
            if _header(csv.reader(io.StringIO(head, newline="")), low) is not None:
                return True
        return False

    def rows(self, low: str) -> list[list[Row]]:
        """The rows of each file of this name that has LinkedIn's columns."""
        found = []
        limit = csv.field_size_limit(FIELD_LIMIT)
        try:
            for name in self.files.get(low, []):
                with self.open(name) as raw, io.TextIOWrapper(raw, "utf-8-sig", newline="") as text:
                    reader = csv.reader(text)
                    header = _header(reader, low)
                    if header is not None:
                        found.append(
                            [
                                {k: _value(v) for k, v in zip(header, row, strict=False)}
                                for row in reader
                                if any(row)
                            ]
                        )
        except READ_ERRORS as e:
            raise Unreadable(f"{low} could not be read ({type(e).__name__}); nothing read") from None
        finally:
            csv.field_size_limit(limit)
        return found


def _value(text: str) -> str:
    """A cell stripped, its line endings `\\n` whatever wrote the file: they are no part of a message's id."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _header(reader: Iterator[list[str]], low: str) -> list[str] | None:
    """The columns, folded, of the first row that has the ones the file needs; None when none does."""
    for _n, row in zip(range(PREAMBLE_ROWS), reader, strict=False):
        columns = [c.strip().casefold() for c in row]
        if NEEDS[low] <= set(columns):
            return columns
    return None


def sniff(path: Path) -> bool:
    """`messages.csv` or `Connections.csv` with LinkedIn's columns: the file itself, in a zip, or at the
    top of a folder. A folder needs two of the export's files there, so one that merely holds a stray
    `Connections.csv` (`~/Downloads`) is walked, not claimed. Never raises."""
    try:
        path = Path(path)
        if path.is_dir():
            top = {f.name.casefold(): f for f in path.iterdir() if f.is_file()}
            return len(NEEDS.keys() & top.keys()) > 1 and any(
                sniff(top[low]) for low in (MESSAGES, CONNECTIONS) if low in top
            )
        if not path.is_file() or path.suffix.casefold() not in (".zip", ".csv"):
            return False
        with _Export(path) as export:
            return export.is_linkedins(MESSAGES) or export.is_linkedins(CONNECTIONS)
    except (*READ_ERRORS, ValueError):
        return False


# -- run ------------------------------------------------------------------------------------------------


def run(
    path: Path,
    since: str | None = None,
    counts: dict[str, int] | None = None,
    timezone: str = "UTC",
    owner_aliases: Mapping[str, Iterable[str]] | None = None,
    bridged: Bridged | None = None,
) -> Iterator[dict[str, Any]]:
    """The export's lines: the messages oldest first, then the connections. `since` (RFC3339 UTC) leaves
    out a line before it; `counts` tallies what was skipped and noted; `timezone` is the record's, for the
    day of a connection; `owner_aliases` (`policy/owner.json`) names the owner where the export does not;
    `bridged` gives the Beeper lines the record holds. Raises `Unreadable` for an input that is no LinkedIn
    export, a file that does not read, or messages with no owner to be found."""
    counts = counts if counts is not None else {}
    path = Path(path)
    try:
        with _Export(path) as export:
            messages = export.rows(MESSAGES)
            connections = export.rows(CONNECTIONS)
            profile = export.rows(PROFILE)
    except READ_ERRORS as e:
        raise Unreadable(
            f"{path.name}: the export could not be read ({type(e).__name__}); nothing read"
        ) from None
    if not messages and not connections:
        raise Unreadable(
            f"{path.name}: not a LinkedIn export (no messages.csv or Connections.csv with LinkedIn's"
            " columns); nothing read"
        )
    drafts = _messages(messages, profile, counts, owner_aliases or {})
    if bridged is not None and drafts:
        drafts = _not_held(drafts, bridged, counts)
    drafts += _connections(connections, ZoneInfo(timezone), counts)
    for draft in drafts:
        if not (since and draft["at"] < since):
            yield draft


def _count(counts: dict[str, int], key: str, n: int = 1) -> None:
    counts[key] = counts.get(key, 0) + n


def _fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def _digest(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _slug(url: str) -> str | None:
    """The name in a profile's address (`https://www.linkedin.com/in/<name>`), as a handle; None for any
    other link."""
    try:
        parts = [p for p in urlsplit(url.strip()).path.split("/") if p]
    except ValueError:
        return None
    if len(parts) < 2 or parts[0].casefold() != "in":
        return None
    return unicodedata.normalize("NFC", unquote(parts[1])).casefold()


def _draft(at: str, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"at": at, "end": None, "tz": None, "source": NAME, "kind": kind, "tier": TIER, "payload": payload}


# -- messages -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Person:
    """Someone in a conversation: by the name in their profile's address, else by their name."""

    slug: str | None
    name: str

    @property
    def key(self) -> str:
        return f"in/{self.slug}" if self.slug is not None else f"name/{_fold(self.name)}"


def _people(row: Row) -> list[_Person]:
    """The row's sender, then its recipients. A recipient's name is known when there is one recipient
    (a name may hold a comma, so several names are not told apart); else it is left empty."""
    found = []
    if row.get("from") or row.get("sender profile url"):
        found.append(_Person(_slug(row.get("sender profile url", "")), row.get("from", "")))
    slugs = [s for u in row.get("recipient profile urls", "").split(",") if (s := _slug(u)) is not None]
    names = row.get("to", "")
    if len(slugs) == 1:
        found.append(_Person(slugs[0], names))
    elif slugs:
        found.extend(_Person(slug, "") for slug in slugs)
    else:
        found.extend(_Person(None, name.strip()) for name in names.split(",") if name.strip())
    return found


def _messages(
    files: list[list[Row]],
    profile: list[list[Row]],
    counts: dict[str, int],
    aliases: Mapping[str, Iterable[str]],
) -> list[dict[str, Any]]:
    chats: dict[str, dict[str, _Person]] = {}  # conversation → its people, by key
    titles: dict[str, str] = {}
    for row in (row for rows in files for row in rows):
        chat = row.get("conversation id", "")
        people = chats.setdefault(chat, {})
        for person in _people(row):
            if person.key not in people or (person.name and not people[person.key].name):
                people[person.key] = person
        if row.get("conversation title"):
            titles.setdefault(chat, row["conversation title"])
    if not chats:
        return []
    owner = _owner(chats, profile, counts, aliases)
    drafts = []
    for rows in files:
        used: Counter[str] = Counter()  # per file: the same file twice in an export is the same messages
        for row in rows:
            chat = row.get("conversation id", "")
            draft = _message(row, chats[chat], titles.get(chat), owner, used, counts)
            if draft is not None:
                drafts.append(draft)
    drafts.sort(key=lambda d: str(d["at"]))
    return drafts


def _owner(
    chats: Mapping[str, Mapping[str, _Person]],
    profile: list[list[Row]],
    counts: dict[str, int],
    aliases: Mapping[str, Iterable[str]],
) -> frozenset[str]:
    """The keys the owner has in the conversations; `Unreadable` when they cannot be told."""
    names = {_fold(n) for n in aliases.get("names") or []}
    names |= {_fold(f"{r.get('first name', '')} {r.get('last name', '')}") for rows in profile for r in rows}
    names.discard("")
    handles = {h.removeprefix("@").removeprefix(f"{NAME}:").casefold() for h in aliases.get("handles") or []}
    in_chats = Counter(key for people in chats.values() for key in people)
    everyone = {key: person for people in chats.values() for key, person in people.items()}
    named = {
        key for people in chats.values() for key, p in people.items() if p.name and _fold(p.name) in names
    }
    by_handle = {key for key, p in everyone.items() if p.slug is not None and p.slug in handles}
    nameless = {key for key in named if everyone[key].slug is None}  # an older message, without an address
    if by_handle:
        return frozenset(by_handle | nameless)
    accounts = sorted(named - nameless, key=lambda key: -in_chats[key])
    if len(accounts) == 1 or (len(accounts) > 1 and in_chats[accounts[0]] > in_chats[accounts[1]]):
        return frozenset({accounts[0], *nameless})
    if nameless and not accounts:
        return frozenset(nameless)
    if not accounts:
        common = [key for key, n in in_chats.items() if n == len(chats)]
        if len(common) == 1:
            _count(counts, "owner_in_every_chat")
            return frozenset(common)
    raise Unreadable(
        "the export does not say which person in the messages is you: add the name in your LinkedIn"
        ' profile\'s address to policy/owner.json ({"handles": ["linkedin:…"]}); nothing read'
    )


def _message(
    row: Row,
    people: Mapping[str, _Person],
    title: str | None,
    owner: frozenset[str],
    used: Counter[str],
    counts: dict[str, int],
) -> dict[str, Any] | None:
    if any(
        row.get(f"is {what} draft", "").casefold() in ("yes", "true") for what in ("message", "conversation")
    ):
        _count(counts, "skipped_draft")
        return None
    text, subject = row.get("content", ""), row.get("subject", "")
    links = [_bare(link) for link in BETWEEN_LINKS.split(row.get("attachments", "")) if link.strip()]
    if not (text or subject or links):
        _count(counts, "skipped_no_body")
        return None
    at = _instant(row.get("date", ""))
    if at is None:
        _count(counts, "skipped_bad_date")
        return None
    chat_id = row.get("conversation id", "")
    raw_id = f"{chat_id}:{at}:{_digest(subject, text)}"
    used[raw_id] += 1
    if used[raw_id] > 1:
        raw_id = f"{raw_id}:{used[raw_id]}"
    chat: dict[str, Any] = {"id": chat_id, "type": "group" if len(people) > 2 else "direct"}
    others = [p.name for key, p in people.items() if key not in owner and p.name]
    if title is not None:
        chat["name"] = title
    elif chat["type"] == "direct" and others:
        chat["name"] = others[0]
    sender = _Person(_slug(row.get("sender profile url", "")), row.get("from", ""))
    payload: dict[str, Any] = {
        "schema": MESSAGE_SCHEMA,
        "raw_id": raw_id,
        "chat": chat,
        "from_me": sender.key in owner,
    }
    if sender.key not in owner and (sender.slug or sender.name):
        ref = {"kind": "handle", "value": f"{NAME}:{sender.slug}"}
        if sender.slug is None:
            ref = {"kind": "provider_id", "value": f"{NAME}:{sender.name}"}
        if sender.name:
            ref["name"] = sender.name
        payload["sender"] = ref
    if text:
        payload["text"] = text
    extra: dict[str, Any] = {}
    if row.get("folder"):
        extra["folder"] = row["folder"]
    if subject:
        extra["subject"] = subject
    if links:
        payload["media_kind"] = "other"
        extra["attachments"] = links
    if extra:
        payload["extra"] = extra
    return _draft(at, MESSAGE, payload)


def _bare(link: str) -> str:
    """The link without its query and fragment."""
    return link.strip().partition("?")[0].partition("#")[0]


def _instant(text: str) -> str | None:
    try:
        when = datetime.strptime(text, "%Y-%m-%d %H:%M:%S UTC")
    except ValueError:
        return None
    at = when.strftime("%Y-%m-%dT%H:%M:%SZ")
    return at if at >= EARLIEST else None


# -- what Beeper brought ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Held:
    seconds: float
    chat: str
    name: str  # the sender's of a received message, the chat's of a sent one


def _seconds(at: str) -> float:
    return datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()


def _said(payload: Mapping[str, Any]) -> tuple[bool, str]:
    text = payload.get("text")
    return payload.get("from_me") is True, _fold(text) if isinstance(text, str) else ""


def _not_held(drafts: list[dict[str, Any]], bridged: Bridged, counts: dict[str, int]) -> list[dict[str, Any]]:
    """The drafts no Beeper line holds. Two passes over the pairs, the nearest in time first: by name,
    then through the Beeper chats the first pass showed to be the same conversations."""
    first = date.fromisoformat(drafts[0]["at"][:10]) - timedelta(days=1)
    last = date.fromisoformat(drafts[-1]["at"][:10]) + timedelta(days=1)
    held: dict[tuple[bool, str], list[_Held]] = {}
    for line in bridged(NAME, first.isoformat(), last.isoformat()):
        payload = line.get("payload") or {}
        chat, sender = payload.get("chat") or {}, payload.get("sender") or {}
        said = _said(payload)
        name = chat.get("name") if said[0] else sender.get("name")
        held.setdefault(said, []).append(
            _Held(_seconds(str(line["at"])), str(chat.get("id")), _fold(str(name or "")))
        )
    for lines in held.values():
        lines.sort(key=lambda h: h.seconds)
    pairs: list[tuple[float, int, _Held, tuple[bool, str], int]] = []
    for n, draft in enumerate(drafts):
        said, at = _said(draft["payload"]), _seconds(draft["at"])
        lines = held.get(said, [])
        i = bisect_left(lines, at - NEAR_S, key=lambda h: h.seconds)
        while i < len(lines) and lines[i].seconds <= at + NEAR_S:
            pairs.append((abs(lines[i].seconds - at), n, lines[i], said, i))
            i += 1
    pairs.sort(key=lambda p: (p[0], p[1], p[4]))
    taken: set[tuple[tuple[bool, str], int]] = set()
    out: set[int] = set()
    same: set[tuple[str, str]] = set()  # (conversation, Beeper chat)
    for by_name in (True, False):
        for _apart, n, other, said, i in pairs:
            if n in out or (said, i) in taken:
                continue
            payload = drafts[n]["payload"]
            chat = payload["chat"]
            name = chat.get("name") if said[0] else (payload.get("sender") or {}).get("name")
            matches = bool(other.name) and _fold(str(name or "")) == other.name
            if matches if by_name else (chat["id"], other.chat) in same:
                out.add(n)
                taken.add((said, i))
                same.add((chat["id"], other.chat))
    if out:
        _count(counts, "skipped_held_by_beeper", len(out))
    return [draft for n, draft in enumerate(drafts) if n not in out]


# -- connections ----------------------------------------------------------------------------------------


def _connections(files: list[list[Row]], tz: ZoneInfo, counts: dict[str, int]) -> list[dict[str, Any]]:
    drafts = []
    for row in (row for rows in files for row in rows):
        url, slug = row.get("url", ""), _slug(row.get("url", ""))
        name = f"{row.get('first name', '')} {row.get('last name', '')}".strip()
        if not url:  # a closed account: a day and nothing to know it by
            _count(counts, "skipped_no_counterpart")
            continue
        day = _day(row.get("connected on", ""))
        if day is None:
            _count(counts, "skipped_bad_date")
            continue
        start = datetime(day.year, day.month, day.day, tzinfo=tz).astimezone(UTC)
        payload: dict[str, Any] = {
            "schema": SOCIAL_SCHEMA,
            "raw_id": f"connect:{day.isoformat()}:{_digest(slug or '', url if slug is None else '')}",
            "network": NAME,
            "action": "connect",
        }
        if slug is not None:
            payload["counterpart"] = {"kind": "handle", "value": f"{NAME}:{slug}"}
        payload["url"] = url
        extra = {"list": "connections", "date": day.isoformat()}
        given = {
            "name": name,
            "email": row.get("email address", ""),
            "company": row.get("company", ""),
            "position": row.get("position", ""),
        }
        payload["extra"] = {**extra, **{k: v for k, v in given.items() if v}}
        drafts.append(_draft(start.strftime("%Y-%m-%dT%H:%M:%SZ"), SOCIAL, payload))
    return drafts


def _day(text: str) -> date | None:
    """`14 Mar 2024`, the month in English whatever this machine's language."""
    given = CONNECTED_ON.match(text)
    if given is None or given[2].casefold() not in MONTHS:
        return None
    try:
        day = date(int(given[3]), MONTHS.index(given[2].casefold()) + 1, int(given[1]))
    except ValueError:
        return None
    return day if day.isoformat() >= EARLIEST else None
