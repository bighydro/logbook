"""WhatsApp's own "Export chat" → message/v1 (RFC 0008): one chat, as text, from the phone.

The app's *Export chat* gives one zip (or, from some Android phones, a text file) per chat:

    iPhone    `WhatsApp Chat - Ola Nordmann.zip`: `_chat.txt` and the media files
              [01/03/2026, 10:12:00] Ola Nordmann: mooring photos sent
    Android   `WhatsApp Chat with Ola Nordmann.zip`: a text file of that name and the media files
              01/03/2026, 10:12 - Ola Nordmann: mooring photos sent

Input is the zip, the unzipped folder or the text file. The file is written for people, in the phone's
own language and habits, so three things are worked out, and refused in one sentence (`Unreadable`,
nothing read) when they cannot be:

**The dates.** `01/03/2026` is 1 March or 3 January. An order (day, month or year first) is kept when it
makes every date of the file a real one, none before WhatsApp or after the export, and none more than a
day before the message above it; dots are always day first. A short chat can fit two orders:
`date_order` (`add --date-order`) says which. The clock is the phone's, with no zone: it is read in the
record's (`timezone`).

**Which one is the owner.** `me` (`add --me`), else a name in `policy/owner.json`; else, in a chat of two,
the one the file is not named after; else whoever the export says deleted a message as `You`.

**What is a message.** A line that begins with a date begins one, any other goes on with the one above. No
name before the text is the app's own note (someone joined, the encryption notice): counted, not a line. So
is a text the iPhone marks as the app's (a left-to-right mark first) that is no media, link or poll. Someone
can type a line that looks like another's message: the file does not tell the two apart, nor can this.

`raw_id` is `export:` and a digest of the chat's name, the minute, the sender and the text (for media, only
that it is one), numbered when one minute says the same thing twice: a later export of the chat, with or
without media, writes only what is new. The chat has no id in the file, so `chat.id` is `export:<name>`. A
sender saved in no address book is a number, `{phone}`, and meets the address book; a name is
`{provider_id, whatsapp:<name>}`, never resolved here.

Media: with the file in the export, `extra.media` is its name, digest, size and type; the bytes go into the
record's store only with `attachments`, and then `payload.media` is the reference (SPEC §1.1). Without it,
`extra.media_missing`.

**No doubles.** `add` passes `bridged`: a message Beeper or a phone backup brought already is left out
(`same_message`). Pure: reads the export, writes nothing but through `store_file`, no network.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import zipfile
import zlib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import IO, Any
from zoneinfo import ZoneInfo

from ...core import attachments as store
from . import Unreadable, phone, same_message
from .same_message import Bridged, fold
from .takeout.photos import IMAGE_TYPES, VIDEO_TYPES

__all__ = ["NAME", "TIER", "run", "sniff"]

NAME = "whatsapp-export"
NETWORK = "whatsapp"
HELD_SOURCES = ("whatsapp",)  # `add`: the readers besides Beeper that may hold these messages
KIND = "message"
TIER = 2
SCHEMA = "message/v1"

IPHONE_FILE = "_chat.txt"
TEXT_MAX_BYTES = 200 << 20  # WhatsApp stops at 40,000 messages; a bigger text is not one chat
CHUNK = 1 << 20
FIRST_DAY = date(2009, 1, 1)  # WhatsApp's first year
MARKS = "\u200e\u200f\u202a\u202c\ufeff"  # direction marks and a byte-order mark
LRM = "\u200e"
READ_ERRORS = (OSError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error, NotImplementedError)

_WHEN = (
    r"(?P<date>\d{1,4}(?P<sep>[./-])\s?\d{1,2}(?P=sep)\s?\d{1,4})\.?,?\s+"
    r"(?P<H>\d{1,2})[:.](?P<M>\d{2})(?:[:.](?P<S>\d{2}))?(?:\s?(?P<half>[ap])\.?\s?m\.?)?"
)
HEADER = re.compile(
    rf"[{MARKS}]*(?:\[{_WHEN}\]|{_WHEN.replace('?P<', '?P<a_').replace('(?P=sep)', '(?P=a_sep)')} -) ?", re.I
)
CHAT_NAME = re.compile(
    r"^WhatsApp[ -]Chat\s*(?:-|\u2013|with|mit|avec|con|com|met|med|z)\s+(?P<name>.+)$", re.I
)
COPY = re.compile(r"\s*\(\d+\)$")  # a browser's or a phone's second download

ATTACHED = re.compile(rf"[{MARKS}]*<[^<>:]{{2,30}}: (?P<name>[^<>/\\]+\.\w{{1,8}})>\s*$")  # iPhone
FILE_FIRST = re.compile(
    rf"^[{MARKS}]*(?P<name>[^/\\\n]+?\.\w{{1,8}}) \([^()\n]+\)(?:\n(?P<caption>.*))?$", re.S
)
ANDROID_FILE = re.compile(r"^(?:IMG|VID|PTT|AUD|STK|DOC)-\d{8}-WA\d+\.", re.I)
ANDROID_LEFT_OUT = re.compile(rf"^[{MARKS}]*<[^<>:\n]{{3,40}}>$")  # `<Media omitted>`, in any language
IPHONE_LEFT_OUT = re.compile(
    r"\b(?:omitted|weggelassen|ausgelassen|utelatt|utelämnad|udeladt|weggelaten|omes[so][ao]?|omitid[oa]"
    r"|ocultad[oa]|absente?|omise?)$",
    re.I,
)
EDITED = re.compile(rf"\s*{LRM}<[^<>:]+>$")  # `<This message was edited>`, in any language
DELETED_BY_ME = ("you deleted this message", "du hast diese nachricht gelöscht")
DELETED = (*DELETED_BY_ME, "this message was deleted", "diese nachricht wurde gelöscht")
PLACE = re.compile(r"https?://(?:maps\.google\.com|www\.google\.com/maps)/\S*?q=(-?\d+\.\d+),(-?\d+\.\d+)")
KINDS = (  # a word in the file's name or in the app's note → the RFC's media kind, first match
    (
        re.compile(r"-PHOTO-|^IMG-|\b(?:image|photo|bild|bilde|imagen|imagem|immagine|afbeelding)\b", re.I),
        "image",
    ),
    (re.compile(r"-GIF-|\bGIF\b", re.I), "gif"),
    (re.compile(r"-STICKER-|^STK-|\bsticker\b", re.I), "sticker"),
    (re.compile(r"-VIDEO-|^VID-|\bvideo\b", re.I), "video"),
    (re.compile(r"^PTT-|\.opus$", re.I), "voice"),
    (re.compile(r"-AUDIO-|^AUD-|\baudio\b", re.I), "audio"),
    (re.compile(r"\.vcf$|\b(?:contact|kontakt)", re.I), "contact"),
    (re.compile(r"^DOC-|\b(?:document|dokument|documento)\b", re.I), "document"),
)
MEDIA_TYPES = {
    **IMAGE_TYPES,
    **VIDEO_TYPES,
    ".opus": "audio/ogg",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".aac": "audio/aac",
    ".pdf": "application/pdf",
    ".vcf": "text/vcard",
    ".txt": "text/plain",
}
FALLBACK_TYPE = "application/octet-stream"

ORDERS = {"dmy": (0, 1, 2), "mdy": (1, 0, 2), "ymd": (2, 1, 0)}  # where day, month and year stand

# counts
NOTE = "skipped_app_note"
NO_BODY = "skipped_no_body"
OLDER = "skipped_older"
HELD = "skipped_held_in_record"
MISSING = "media_missing"
HELD_MEDIA = "media_of_messages_held"
# what the export holds and the record does not: with one of these it is never called deletable
LEFT_COUNTS = (OLDER, HELD_MEDIA)


@dataclass
class _Message:
    day: tuple[int, int, int]  # the date's three numbers as written
    sep: str
    clock: tuple[int, int, int]
    sender: str | None  # None: the app's own note
    text: str
    wall: datetime = field(default=datetime.min)


# -- the export: a zip, a folder or the text file -------------------------------------------------------


class _Export:
    """One chat's text and the media files beside it, by name; a zip's members are never extracted, save
    one at a time to a temporary file on its way into the record's store."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.zip: zipfile.ZipFile | None = None
        self.files: dict[str, Path | zipfile.ZipInfo] = {}
        if path.is_file() and path.suffix.lower() == ".zip":
            self.zip = zipfile.ZipFile(path)
            for info in self.zip.infolist():
                if not info.is_dir():
                    self.files.setdefault(PurePosixPath(info.filename).name, info)
        else:
            folder = path if path.is_dir() else path.parent
            self.files = {f.name: f for f in sorted(folder.iterdir()) if f.is_file()}
        texts = [n for n in self.files if _is_chat_name(n)]
        self.text: str | None = path.name if path.is_file() and self.zip is None else None
        if self.text is None and len(texts) == 1:
            self.text = texts[0]

    def __enter__(self) -> _Export:
        return self

    def __exit__(self, *exc: object) -> None:
        if self.zip is not None:
            self.zip.close()

    def open(self, name: str) -> IO[bytes]:
        found = self.files[name]
        if isinstance(found, Path):
            return found.open("rb")
        assert self.zip is not None
        return self.zip.open(found)

    @property
    def chat(self) -> str | None:
        """The name the export's file, zip or folder gives the chat; None when it says none."""
        for name in (self.text or "", self.path.name, self.path.parent.name):
            stem = name[: -len(".zip")] if name.lower().endswith((".zip", ".txt")) else name
            found = CHAT_NAME.match(COPY.sub("", stem))
            if found is not None:
                return found["name"].strip()
        return None

    def made(self) -> date:
        """The last day a message can be from: when the text was written, by the zip or the disk."""
        found = self.files[self.text or ""]
        if isinstance(found, Path):
            return datetime.fromtimestamp(found.stat().st_mtime, UTC).date()
        return date(*found.date_time[:3]) if found.date_time[0] > 1980 else datetime.now(UTC).date()

    def media(self, name: str) -> dict[str, Any]:
        digest, size = hashlib.sha256(), 0
        with self.open(name) as fh:
            while chunk := fh.read(CHUNK):
                digest.update(chunk)
                size += len(chunk)
        kind = MEDIA_TYPES.get(PurePosixPath(name).suffix.lower(), FALLBACK_TYPE)
        return {"local_path": name, "sha256": digest.hexdigest(), "bytes": size, "media_type": kind}

    def keep(self, name: str, store_file: Callable[[Path], object]) -> None:
        found = self.files[name]
        if isinstance(found, Path):
            store_file(found)
            return
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "media"
            with self.open(name) as src, copy.open("wb") as dst:
                shutil.copyfileobj(src, dst, CHUNK)
            store_file(copy)


def _is_chat_name(name: str) -> bool:
    low = name.lower()
    return low == IPHONE_FILE or (low.endswith(".txt") and "whatsapp" in low)


def sniff(path: Path) -> bool:
    """A zip or a folder with exactly one chat's text in it, or that text: named as WhatsApp names it
    (`_chat.txt`, or `WhatsApp` in the name) and beginning as its messages do. Never raises."""
    path = Path(path)
    try:
        if path.is_file() and path.suffix.lower() not in (".zip", ".txt"):
            return False
        with _Export(path) as export:
            if export.text is None or not _is_chat_name(export.text):
                return False
            with export.open(export.text) as fh:
                head = fh.read(8192).decode("utf-8", errors="replace")
    except READ_ERRORS:
        return False
    return any(HEADER.match(line) for line in head.splitlines()[:5])


# -- run ------------------------------------------------------------------------------------------------


def run(
    path: Path,
    since: str | None = None,
    counts: dict[str, int] | None = None,
    timezone: str = "UTC",
    owner_aliases: Mapping[str, Iterable[str]] | None = None,
    me: str | None = None,
    date_order: str | None = None,
    attachments: bool | None = None,
    store_file: Callable[[Path], object] | None = None,
    bridged: Bridged | None = None,
) -> Iterator[dict[str, Any]]:
    """The chat's messages in the file's order. `since` (RFC3339 UTC) leaves out one before it."""
    counts = counts if counts is not None else {}
    path = Path(path)
    try:
        with _Export(path) as export:
            drafts = _drafts(export, counts, ZoneInfo(timezone), owner_aliases or {}, me, date_order)
            if since:
                older = sum(d["at"] < since for d in drafts)
                drafts = [d for d in drafts if d["at"] >= since]
                _count(counts, OLDER, older)
            if bridged is not None:
                drafts.sort(key=lambda d: d["at"])
                drafts, held = same_message.not_held(drafts, NETWORK, bridged, _called)
                _count(counts, HELD, len(held))
                _count(counts, HELD_MEDIA, sum("media" in d["payload"]["extra"] for d in held))
            for draft in drafts:
                media = draft["payload"]["extra"].get("media")
                if media is not None:
                    media.update(export.media(media["local_path"]))
                    if attachments and store_file is not None:
                        export.keep(media["local_path"], store_file)
                        draft["payload"]["media"] = {
                            "sha256": media["sha256"],
                            "path": f"{store.DIR}/{media['sha256']}",
                            "bytes": media["bytes"],
                            "media_type": media["media_type"],
                        }
                        _count(counts, "media_stored")
                if not draft["payload"]["extra"]:
                    del draft["payload"]["extra"]
                yield draft
    except READ_ERRORS as e:
        raise Unreadable(f"{path.name}: the export could not be read ({type(e).__name__})") from None


def _count(counts: dict[str, int], key: str, n: int = 1) -> None:
    if n:
        counts[key] = counts.get(key, 0) + n


def _called(payload: Mapping[str, Any]) -> Iterable[object]:
    """What a message calls its conversation: the sender's name and number, and in a chat of two, or for
    one the owner sent, the chat's name."""
    chat, sender = payload.get("chat") or {}, payload.get("sender") or {}
    if payload.get("from_me") or chat.get("type") == "direct":
        yield chat.get("name")
    yield sender.get("name")
    if sender.get("kind") == "phone":
        yield sender.get("value")


def _drafts(
    export: _Export,
    counts: dict[str, int],
    zone: ZoneInfo,
    aliases: Mapping[str, Iterable[str]],
    me: str | None,
    date_order: str | None,
) -> list[dict[str, Any]]:
    messages = _messages(export)
    if not messages:
        raise Unreadable(
            f"{export.path.name}: no WhatsApp chat in it that this can read (one export, one chat);"
            " nothing read"
        )
    _date(messages, export.made(), date_order)
    chat_name = export.chat
    noted = [m for m in messages if m.sender is not None and not _is_note(m.text)]
    senders = list(dict.fromkeys(m.sender for m in noted if m.sender is not None))
    group = _group_name(messages, senders)
    owner = _owner(senders, noted, chat_name, aliases, me)
    others = [s for s in senders if s != owner]
    named_after = chat_name is not None and any(fold(s) == fold(chat_name) for s in others)
    nameless = group is None and chat_name is None
    direct = len(others) <= 1 and (named_after or nameless or not others)
    name = chat_name or group or (others[0] if direct and others else None)
    chat: dict[str, Any] = {"id": f"export:{name or 'chat'}", "type": "direct" if direct else "group"}
    if name is not None:
        chat["name"] = name
    drafts = []
    used: Counter[str] = Counter()
    for m in messages:
        if m.sender is None or _is_note(m.text):
            _count(counts, NOTE)
            continue
        payload = _payload(m, chat, owner, export, counts)
        if payload is None:
            _count(counts, NO_BODY)
            continue
        key = _raw_id(m, chat, payload)
        used[key] += 1
        payload["raw_id"] = key if used[key] == 1 else f"{key}:{used[key]}"
        at = m.wall.replace(tzinfo=zone).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        drafts.append(
            {
                "at": at,
                "end": None,
                "tz": None,
                "source": NAME,
                "kind": KIND,
                "tier": TIER,
                "payload": payload,
            }
        )
    return drafts


# -- the text -------------------------------------------------------------------------------------------


def _messages(export: _Export) -> list[_Message]:
    if export.text is None:
        return []
    with export.open(export.text) as fh:
        raw = fh.read(TEXT_MAX_BYTES + 1)
    if len(raw) > TEXT_MAX_BYTES:
        raise Unreadable(f"{export.text}: too large for one chat's text; nothing read")
    found: list[_Message] = []
    # only a line feed ends a line: a message may hold U+2028 and the like, which `splitlines` cuts at
    for line in raw.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").split("\n"):
        header = HEADER.match(line)
        begun = _begin(header, line[header.end() :]) if header is not None else None
        if begun is not None:
            found.append(begun)
        elif found:
            found[-1].text += "\n" + line
    for m in found:
        m.text = m.text.rstrip()
    return found


def _begin(header: re.Match[str], rest: str) -> _Message | None:
    given = {k.removeprefix("a_"): v for k, v in header.groupdict().items() if v is not None}
    hour, minute, second = int(given["H"]), int(given["M"]), int(given.get("S", 0))
    half = given.get("half")
    if half is not None:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half.lower() == "p" else 0)
    if hour > 23 or minute > 59 or second > 59:
        return None
    a, b, c = (int(part) for part in given["date"].split(given["sep"]))
    sender, colon, text = rest.partition(": ")
    if not colon and rest.endswith(":"):  # a message with nothing in it: a view-once photo
        sender, colon, text = rest[:-1], ":", ""
    if not colon or '"' in sender or "“" in sender:  # `Ola changed the subject to “Trip: Oslo”`
        return _Message((a, b, c), given["sep"], (hour, minute, second), None, rest)
    return _Message((a, b, c), given["sep"], (hour, minute, second), _sender_name(sender), text)


def _sender_name(text: str) -> str:
    """The name without marks; WhatsApp writes `~` before the name of someone not in the address book."""
    return text.strip(MARKS + " \u00a0\u202f").removeprefix("~").strip(MARKS + " \u00a0\u202f")


# -- the dates ------------------------------------------------------------------------------------------


def _date(messages: list[_Message], made: date, given: str | None) -> None:
    """Set each message's `wall`, by the one order that fits them all; `Unreadable` when two do."""
    first, sep = messages[0].day, messages[0].sep
    if given:
        orders = [given]
    elif first[0] > 31:
        orders = ["ymd"]
    elif sep == ".":
        orders = ["dmy"]
    else:  # a two-digit year comes first only between dashes
        orders = ["dmy", "mdy", *(["ymd"] if sep == "-" and first[2] < 100 else [])]
    fits: dict[tuple[date, ...], str] = {}
    for order in orders:
        days = _days(messages, order, made + timedelta(days=1))
        if days is not None:
            fits.setdefault(days, order)
    if not fits:
        raise Unreadable(
            "the dates of this chat cannot be read"
            + (f" as {given}" if given else "")
            + ", or some are later than the file itself; nothing read"
        )
    if len(fits) > 1:
        written = sep.join(str(n) for n in first)
        said = ", ".join(f"--date-order {order} for {days[0].isoformat()}" for days, order in fits.items())
        raise Unreadable(
            f"the first message's date, {written}, can be read two ways; say which: {said}; nothing read"
        )
    for m, day in zip(messages, next(iter(fits)), strict=True):
        m.wall = datetime(day.year, day.month, day.day, *m.clock)


def _days(messages: list[_Message], order: str, last: date) -> tuple[date, ...] | None:
    d, m, y = ORDERS[order]
    found: list[date] = []
    for message in messages:
        year = message.day[y]
        try:
            day = date(year + 2000 if year < 100 else year, message.day[m], message.day[d])
        except ValueError:
            return None
        if not FIRST_DAY <= day <= last or (found and day < found[-1] - timedelta(days=1)):
            return None
        found.append(day)
    return tuple(found)


# -- who ------------------------------------------------------------------------------------------------


def _is_note(text: str) -> bool:
    """The app's own note under a name: a text the iPhone marks as its own that is no media, link, poll or
    deleted message."""
    if not text.startswith(LRM):
        return False
    bare = text.strip(MARKS + " ")
    return not (
        ATTACHED.search(text)
        or FILE_FIRST.match(text)
        or IPHONE_LEFT_OUT.search(bare.rstrip("."))
        or _is_deleted(bare)
        or "://" in bare
        or bare.upper().startswith("POLL:")
    )


def _is_deleted(bare: str) -> bool:
    return bare.rstrip(".").casefold() in DELETED


def _group_name(messages: list[_Message], senders: list[str]) -> str | None:
    """An iPhone writes a group's own notes under the group's name, which then says nothing else."""
    first = messages[0]
    if first.sender is not None and _is_note(first.text) and first.sender not in senders:
        return first.sender
    return None


def _owner(
    senders: list[str],
    messages: list[_Message],
    chat: str | None,
    aliases: Mapping[str, Iterable[str]],
    me: str | None,
) -> str | None:
    if me is not None:
        found = [s for s in senders if fold(s) == fold(me)]
        if not found:
            raise Unreadable(f"nobody in this chat is called {me!r} (--me); nothing read")
        return found[0]
    names = {fold(n) for n in aliases.get("names") or []}
    named = [s for s in senders if fold(s) in names]
    if len(named) == 1:
        return named[0]
    if chat is not None and len(senders) <= 2:
        rest = [s for s in senders if fold(s) != fold(chat)]
        if len(rest) < len(senders):
            return rest[0] if rest else None  # None: only the other one wrote
    mine = {m.sender for m in messages if m.text.strip(MARKS + " ").rstrip(".").casefold() in DELETED_BY_ME}
    if len(mine) == 1:
        return mine.pop()
    raise Unreadable(
        "the export does not say which of its people is you: add it again with --me and your name as the"
        ' chat shows it, or put the name in policy/owner.json ({"names": ["…"]}); nothing read'
    )


# -- the line -------------------------------------------------------------------------------------------


def _payload(
    m: _Message, chat: dict[str, Any], owner: str | None, export: _Export, counts: dict[str, int]
) -> dict[str, Any] | None:
    assert m.sender is not None
    from_me = m.sender == owner
    payload: dict[str, Any] = {"schema": SCHEMA, "raw_id": "", "chat": chat, "from_me": from_me}
    if not from_me:
        payload["sender"] = _ref(m.sender)
    extra: dict[str, Any] = {}
    payload["extra"] = extra
    text = m.text
    if EDITED.search(text) and EDITED.sub("", text).strip(MARKS + " "):
        text = EDITED.sub("", text)
        payload["edited"] = True
    bare = text.strip(MARKS + " \n")
    if not bare:
        return None
    if _is_deleted(bare):
        extra["deleted"] = True
        return payload
    name, caption = _file(text, export)
    left_out = text.startswith(LRM) and IPHONE_LEFT_OUT.search(bare)
    if name is not None:
        payload["media_kind"] = _kind(name)
        if name in export.files:
            extra["media"] = {"local_path": name}
        else:
            extra["media_missing"] = True
            extra["file_name"] = name
            _count(counts, MISSING)
        if caption:
            payload["text"] = caption
    elif left_out or ANDROID_LEFT_OUT.match(text):
        payload["media_kind"] = _kind(bare)
        extra["media_missing"] = True
        _count(counts, MISSING)
    else:
        payload["text"] = bare
        place = PLACE.search(bare)
        if place is not None:
            payload["media_kind"] = "location"
            extra["lat"], extra["lon"] = float(place[1]), float(place[2])
    return payload


def _file(text: str, export: _Export) -> tuple[str | None, str]:
    """(the file a message names, its caption): the iPhone writes the caption before it, Android under."""
    found = ATTACHED.search(text)
    if found is not None:
        return found["name"].strip(), text[: found.start()].strip(MARKS + " \n")
    found = FILE_FIRST.match(text)
    if found is not None and (found["name"] in export.files or ANDROID_FILE.match(found["name"])):
        return found["name"], (found["caption"] or "").strip()
    return None, ""


def _kind(said: str) -> str:
    return next((kind for word, kind in KINDS if word.search(said)), None) or (
        "document" if PurePosixPath(said).suffix else "other"
    )


def _ref(sender: str) -> dict[str, str]:
    if sender.startswith("+"):
        value, unnormalised = phone.normalise("".join(sender.split()), "")
        if not unnormalised:
            return {"kind": "phone", "value": value}
    return {"kind": "provider_id", "value": f"{NETWORK}:{sender}", "name": sender}


def _raw_id(m: _Message, chat: Mapping[str, Any], payload: Mapping[str, Any]) -> str:
    what = (
        "media"
        if "media_kind" in payload and "lat" not in payload["extra"]
        else payload.get("text", "deleted")
    )
    who = "me" if payload["from_me"] else m.sender
    minute = m.wall.strftime("%Y-%m-%dT%H:%M")
    parts = json.dumps([chat["id"], minute, who, what], ensure_ascii=False)
    return f"export:{hashlib.sha256(parts.encode('utf-8')).hexdigest()[:24]}"
