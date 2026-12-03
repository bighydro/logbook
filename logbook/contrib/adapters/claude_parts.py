"""The parts of the Claude apps' data export beside the conversations, as lines (`claude_export`).

Not an adapter of its own: `claude_export` finds the parts and hands each one's JSON here, and each
function below turns one part into `Found` lines, every one in the shape its profile gives and with
the bytes it stores. Nothing here reads a file, a zip or the network; it reads JSON already parsed.

- **Projects** (`projects/<uuid>.json`, or the older `projects.json`): one `note/v1` line per project
  (RFC 0010, the owner's words, tier 2 as that profile MUST be). `title` is the project's name,
  `text` its description and the owner's instructions to Claude (`prompt_template`), a blank line
  between them (the name when it has neither), each document of the project stored once by digest
  (SPEC §1.1) and named under `attachments`, its file name, digest and size under `extra.docs`.
  `at` is when the project was made, `modified_at` when it last changed; `raw_id`
  `claude:project:<uuid>`. The starter project the apps make for every account is skipped and
  counted, and so is the creator (the account, by name) and the privacy flag's absence: nothing else
  of a project is read.
- **Memories** (`memories`): one `document/v1` line per memory file (RFC 0050, draft: `type`
  `memory`, the file's `path`, its content stored by digest, `at` its `updated_at`) and one for the
  memory Claude keeps of the conversations (`conversations_memory`, `path` absent, `at` the latest
  memory file's time, since the export gives it none). This is Claude's text about the owner, never
  the owner's words: `extra.machine` is `true` and `extra.counterpart` names Claude
  (`logbook.core.machine`). `raw_id` `claude:memory:<path>` and `claude:memory:conversations`.
- **Reflections** (`feedback`): one `document/v1` line per reflection (`type` `reflection`), its
  `content` object stored as JSON by digest, `title` its `hero_title`, `at` its `updated_at` (else
  `created_at`), machine text as the memories are; `raw_id` `claude:reflection:<period>`. The
  part's `feedback` list is counted and never read: the export that was looked at had none, and
  nothing in its name says what an item holds.
- **Sign-ins** (`light_metadata`'s `login_history.json`, read by that name, its `login_events`;
  `users.json` beside it, the account's profile, is never opened): one `event/v1` line per sign-in (RFC 0009),
  `at` its time, `title` `Claude sign-in`, `calendar` `{id: claude-sign-ins}`, under `extra` the
  `method`, the `device` (family, operating system and browser with their versions), the `country`,
  `region` and `city` and the `ip_address`. No `location`: a sign-in happened on a screen, and
  ADR 0023 keeps such an event out of every stay. `raw_id`
  `claude:login:<time>:<first 16 hex of the sha256 of the address, the method and the device>`.

A changed project, memory or reflection is a new version of its line through the reader's one rule,
`claude_code.versioned`: a memory or a reflection by the digest of its content, a project and a
sign-in by the digest of their payload (`fingerprint`). Pure."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from ...core.attachments import reference
from .claude_code import stamp

NAME = "claude"
NOTE_TIER = 2  # RFC 0010: a note MUST be tier 2, whatever `--tier` says for the run
NAME_CHARS = 255
COUNTERPART = {"kind": "agent", "ref": {"kind": "provider_id", "value": NAME}, "name": "Claude"}
DOCUMENT, DOCUMENT_SCHEMA = "document", "document/v1"
NOTE, NOTE_SCHEMA = "note", "note/v1"
EVENT, EVENT_SCHEMA = "event", "event/v1"
SIGN_INS = {"id": "claude-sign-ins", "name": "Claude sign-ins"}
MEDIA_TYPES = {".md": "text/markdown", ".markdown": "text/markdown", ".json": "application/json"}
CONVERSATIONS_MEMORY = "conversations"  # the raw_id's last part for `conversations_memory`


@dataclass
class Found:
    """One line, the bytes it names (each stored before the line goes), and how its versions are
    told apart: by the digest of its `content` (None) or of its payload (`fingerprint`)."""

    line: dict[str, Any]
    blobs: list[bytes] = field(default_factory=list)
    digest: Callable[[Mapping[str, Any]], object] | None = None


Skip = Callable[[str], None]  # told the reason a part's item was skipped


def fingerprint(payload: Mapping[str, Any]) -> str:
    """The digest of a payload as the record would hold it, its `raw_id` and `supersedes` aside, so a
    line's later version and the line itself compare equal when nothing else changed."""
    kept = {k: v for k, v in payload.items() if k not in ("raw_id", "supersedes")}
    text = json.dumps(kept, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def as_json(value: object) -> bytes:
    """A part's JSON as stored: sorted keys, UTF-8, no spaces, so the same object is the same bytes."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


# -- projects ----------------------------------------------------------------------------------------


def project_names(projects: list[Any]) -> dict[str, str]:
    """Each project's name by its uuid, the starter project's too: what a conversation is linked by."""
    names = {}
    for project in projects:
        if isinstance(project, Mapping):
            uuid, name = text(project.get("uuid")), cut(project.get("name"))
            if uuid and name:
                names[uuid] = name
    return names


def projects(found: list[Any], skip: Skip) -> Iterator[Found]:
    for project in found:
        if not isinstance(project, Mapping) or text(project.get("uuid")) is None:
            skip("malformed")
            continue
        if project.get("is_starter_project") is True:
            skip("starter project")
            continue
        made = _project(project, skip)
        if made is not None:
            yield made


def _project(project: Mapping[str, Any], skip: Skip) -> Found | None:
    uuid = str(text(project.get("uuid")))
    created, updated = stamp(project.get("created_at")), stamp(project.get("updated_at"))
    at = created or updated
    if at is None:
        skip("no time")
        return None
    name = cut(project.get("name"))
    words = [w for w in (text(project.get("description")), text(project.get("prompt_template"))) if w]
    body = "\n\n".join(words) or name
    if body is None:
        skip("empty")
        return None
    blobs: list[bytes] = []
    attachments: list[dict[str, Any]] = []
    docs: list[dict[str, Any]] = []
    given = project.get("docs")
    for doc in given if isinstance(given, list) else []:
        if not isinstance(doc, Mapping) or not isinstance(doc.get("content"), str):
            skip("a document without content")
            continue
        data = doc["content"].encode("utf-8")
        filename = cut(doc.get("filename")) or "unnamed"
        ref = reference(data, media_type(filename))
        if ref["sha256"] not in {a["sha256"] for a in attachments}:  # the same document once
            attachments.append(ref)
            blobs.append(data)
        named: dict[str, Any] = {"name": filename, "sha256": ref["sha256"], "bytes": ref["bytes"]}
        if stamp(doc.get("created_at")):
            named["created_at"] = stamp(doc.get("created_at"))
        docs.append(named)
    payload: dict[str, Any] = {"schema": NOTE_SCHEMA, "raw_id": f"{NAME}:project:{uuid}", "text": body}
    if name:
        payload["title"] = name
    if updated:
        payload["modified_at"] = updated
    if attachments:
        payload["attachments"] = attachments
    extra: dict[str, Any] = {"project": uuid}
    if isinstance(project.get("is_private"), bool):
        extra["private"] = project["is_private"]
    extra["instructions"] = bool(text(project.get("prompt_template")))
    if created:
        extra["created_at"] = created
    if updated:
        extra["updated_at"] = updated
    extra["docs"] = docs
    payload["extra"] = extra
    line = {"at": at, "end": None, "tz": None, "source": NAME, "kind": NOTE, "tier": NOTE_TIER}
    return Found({**line, "payload": payload}, blobs, fingerprint)


# -- memories ----------------------------------------------------------------------------------------


def memories(found: Any, tier: int, skip: Skip) -> Iterator[Found]:
    """One line per memory file and one for `conversations_memory`; `account_uuid` is never read."""
    if not isinstance(found, Mapping):
        skip("malformed")
        return
    files = found.get("memory_files")
    times: list[str] = []
    for item in files if isinstance(files, list) else []:
        path, content = (
            (text(item.get("path")), item.get("content")) if isinstance(item, Mapping) else (None, None)
        )
        if path is None or not isinstance(content, str) or not content.strip():
            skip("malformed")
            continue
        when = stamp(item.get("updated_at"))
        if when is None:
            skip("no time")
            continue
        times.append(when)
        data = content.encode("utf-8")
        yield _document(
            raw_id=f"{NAME}:memory:{path}",
            kind="memory",
            at=when,
            title=cut(PurePosixPath(path).name) or cut(path),
            data=data,
            media=media_type(path),
            tier=tier,
            path=path,
            updated=when,
        )
    memory = found.get("conversations_memory")
    if isinstance(memory, str) and memory.strip():
        if not times:
            skip("no time")  # the export gives this memory no time; a memory file's is the only one
            return
        yield _document(
            raw_id=f"{NAME}:memory:{CONVERSATIONS_MEMORY}",
            kind="memory",
            at=max(times),
            title="Memory of the conversations",
            data=memory.encode("utf-8"),
            media=MEDIA_TYPES[".md"],
            tier=tier,
        )


# -- reflections -------------------------------------------------------------------------------------


def reflections(found: Any, tier: int, skip: Skip, unread: Callable[[str], None]) -> Iterator[Found]:
    """One line per reflection; the `feedback` list counted and named, never read."""
    if not isinstance(found, Mapping):
        skip("malformed")
        return
    feedback = found.get("feedback")
    if isinstance(feedback, list) and feedback:
        unread(f"{len(feedback)} feedback item{'s' if len(feedback) != 1 else ''} (a shape not yet known)")
    items = found.get("reflections")
    for item in items if isinstance(items, list) else []:
        content = item.get("content") if isinstance(item, Mapping) else None
        if not isinstance(item, Mapping) or not isinstance(content, Mapping):
            skip("malformed")
            continue
        created, updated = stamp(item.get("created_at")), stamp(item.get("updated_at"))
        at = updated or created
        period = text(item.get("period")) or text(content.get("period"))
        if at is None or period is None:
            skip("no time" if at is None else "malformed")
            continue
        sections = {k: len(v) for k, v in sorted(content.items()) if isinstance(v, list)}
        yield _document(
            raw_id=f"{NAME}:reflection:{period}",
            kind="reflection",
            at=at,
            title=cut(content.get("hero_title")) or f"Reflection, {period}",
            data=as_json(content),
            media=MEDIA_TYPES[".json"],
            tier=tier,
            created=created,
            updated=updated,
            more={"period": period, "sections": sections},
        )


def _document(
    *,
    raw_id: str,
    kind: str,
    at: str,
    title: str | None,
    data: bytes,
    media: str,
    tier: int,
    path: str | None = None,
    created: str | None = None,
    updated: str | None = None,
    more: Mapping[str, Any] | None = None,
) -> Found:
    """A document/v1 line (RFC 0050, draft) Claude wrote about the owner: machine text."""
    payload: dict[str, Any] = {"schema": DOCUMENT_SCHEMA, "raw_id": raw_id, "type": kind}
    if title:
        payload["title"] = title
    if path:
        payload["path"] = path
    payload["content"] = reference(data, media)
    if created:
        payload["created_at"] = created
    if updated:
        payload["modified_at"] = updated
    extra: dict[str, Any] = {"machine": True, "counterpart": dict(COUNTERPART)}
    if updated:
        extra["updated_at"] = updated
    extra.update(more or {})
    payload["extra"] = extra
    line = {"at": at, "end": None, "tz": None, "source": NAME, "kind": DOCUMENT, "tier": tier}
    return Found({**line, "payload": payload}, [data])


# -- sign-ins ----------------------------------------------------------------------------------------


DEVICE = (  # the export's user_agent field → the line's device field
    ("device_family", "family"),
    ("os_family", "os"),
    ("os_version", "os_version"),
    ("browser_family", "browser"),
    ("browser_version", "browser_version"),
)


def sign_ins(found: Any, tier: int, skip: Skip) -> Iterator[Found]:
    """One event/v1 line per entry of `login_events`; its `account_uuid` is never read."""
    events = found.get("login_events") if isinstance(found, Mapping) else None
    if not isinstance(events, list):
        skip("malformed")
        return
    for event in events:
        if not isinstance(event, Mapping):
            skip("malformed")
            continue
        at = stamp(event.get("timestamp"))
        if at is None:
            skip("no time")
            continue
        extra: dict[str, Any] = {}
        method = cut(event.get("method"))
        if method:
            extra["method"] = method
        agent = event.get("user_agent")
        device = {
            mine: value
            for theirs, mine in DEVICE
            if isinstance(agent, Mapping) and (value := cut(agent.get(theirs)))
        }
        if device:
            extra["device"] = device
        where = event.get("location_info")
        for key in ("country", "region", "city"):
            value = cut(where.get(key)) if isinstance(where, Mapping) else None
            if value:
                extra[key] = value
        address = cut(event.get("ip_address"))
        if address:
            extra["ip_address"] = address
        identity = as_json([address, method, device])
        raw_id = f"{NAME}:login:{at}:{hashlib.sha256(identity).hexdigest()[:16]}"
        payload: dict[str, Any] = {
            "schema": EVENT_SCHEMA,
            "raw_id": raw_id,
            "title": "Claude sign-in",
            "calendar": dict(SIGN_INS),
            "all_day": False,
            "extra": extra,
        }
        line = {"at": at, "end": None, "tz": None, "source": NAME, "kind": EVENT, "tier": tier}
        yield Found({**line, "payload": payload}, [], fingerprint)


# -- words -------------------------------------------------------------------------------------------


def media_type(name: str) -> str:
    return MEDIA_TYPES.get(PurePosixPath(name).suffix.casefold(), "text/plain")


def cut(value: object) -> str | None:
    """A name as `text` reads it, cut at NAME_CHARS: a name is never a way in for a document."""
    name = text(value)
    if name is None or len(name) <= NAME_CHARS:
        return name
    return name[: NAME_CHARS - 1].rstrip() + "…"


def text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None
