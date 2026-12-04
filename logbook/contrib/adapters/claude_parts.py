"""The parts of the Claude apps' data export beside the conversations, as lines (`claude_export`).

Not an adapter of its own: `claude_export` finds the parts and hands each one's JSON here, and each
function below turns one part into `Found` lines, every one in the shape its profile gives and with
the bytes it stores. Nothing here opens a file, a zip or the network: it reads JSON already parsed,
and an artifact's files through the readers `claude_export` hands it.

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

- **Routines** (`claude_code_cloud/routines.json`): one `note/v1` line per routine, the owner's
  prompt to it as `text` (its name when `prompt_withheld`: a withheld prompt is never read), `title`
  its name, under `extra` its `schedule` (`cron`, `run_once_at`), `enabled`, `agent`, and when it
  was made, changed and ended; `raw_id` `claude:routine:<routine_id>`.
- **Runs** (`routine_runs.json`): one `event/v1` line per run, `at` when it started (else when it
  was due), `end` when it finished, `title` its routine's name, `calendar` `{id: claude-routines}`,
  under `extra` its `status`, `session_id`, `scheduled_for` and `routine` (the `raw_id` of its
  routine's line, which links them); no `location`, as a sign-in. `raw_id`
  `claude:run:<routine_id>:<session_id>`.
- **Artifact data** (`artifact_data`): one `document/v1` line per file (`type` `artifact-data`), the
  file kept verbatim by digest; `data` is never interpreted: only each collection's documents
  counted, and the first and last `updated_at` (`at` the last). Not marked machine.
- **Artifacts** (`frames`): one folder per artifact, `artifacts/<uuid>/`, and one `document/v1` line
  per artifact whose entry is there (`type` `artifact`, machine text): the entry is the metadata
  `.json` beside `versions/` (`{id, kind, visibility, versions, owner_account, updated_at,
  active_version}`; one that is an empty list is counted). Every file is placed by its path
  (`role`): its artifact by `<uuid>`, its version by `versions/<id>`. Of the active version (the
  entry's `active_version`) every file is stored by digest and listed under `extra` by group: the
  artifact's own content (`files`: the `.md` beside the entry, a version that is one page
  `versions/<id>.html`, a version folder's `project/`) apart from what its type provides
  (`type_files`: any other folder of the version, `app.js`, `i18n/`, `fonts/`, `reference/`,
  `thumbnail/`), the version folder's own top files (`version_files`: `index.html`, a `.md`) and
  `versions/<name>.json` (`metadata_files`). Older versions' files are counted, not kept; a file of
  a folder with no entry is counted, not read; a path of no known shape is counted by its `shape`,
  never its names. `content` is a manifest of the entry (without `owner_account`) and every group,
  so a changed page is a new version. `raw_id` `claude:artifact:<id>`.

A changed project, memory, reflection, routine, snapshot or artifact is a new version of its line
through the reader's one rule, `claude_code.versioned`: a document by the digest of its content, a
note and an event by the digest of their payload (`fingerprint`). Pure."""

from __future__ import annotations

import hashlib
import json
import re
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
CLOUD = "claude_code_cloud"  # the key routines.json and routine_runs.json keep their list under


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
    machine: bool = True,
) -> Found:
    """A document/v1 line (RFC 0050, draft): one Claude wrote (machine text, the default), or one an
    artifact stored, whoever typed it (`machine` False: no mark)."""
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
    extra: dict[str, Any] = {"machine": True, "counterpart": dict(COUNTERPART)} if machine else {}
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


# -- routines and their runs (claude_code_cloud) -----------------------------------------------------


ROUTINES = {"id": "claude-routines", "name": "Claude routines"}


def routines(found: Any, skip: Skip) -> Iterator[Found]:
    """One note/v1 line per routine of `routines.json` (`{claude_code_cloud: [...]}`): its name and
    the owner's prompt to it (the name alone when the export withholds the prompt)."""
    for routine in _listed(found, skip):
        ident = text(routine.get("routine_id"))
        name = cut(routine.get("name"))
        created = stamp(routine.get("created_at"))
        updated = stamp(routine.get("updated_at"))
        if ident is None:
            skip("malformed")
            continue
        if (created or updated) is None:
            skip("no time")
            continue
        withheld = routine.get("prompt_withheld") is True
        prompt = None if withheld else text(routine.get("prompt"))
        body = prompt or name
        if body is None:
            skip("empty")
            continue
        payload: dict[str, Any] = {"schema": NOTE_SCHEMA, "raw_id": f"{NAME}:routine:{ident}", "text": body}
        if name:
            payload["title"] = name
        if updated:
            payload["modified_at"] = updated
        extra: dict[str, Any] = {"routine": ident, "prompt_withheld": withheld}
        schedule = routine.get("schedule")
        if isinstance(schedule, Mapping):
            cron, once = text(schedule.get("cron")), schedule.get("run_once_at")
            extra["schedule"] = {
                **({"cron": cron} if cron else {}),
                **({"run_once_at": stamp(once) or text(once)} if text(once) else {}),
            }
        if isinstance(routine.get("enabled"), bool):
            extra["enabled"] = routine["enabled"]
        agent = text(routine.get("agent_id"))
        if agent:
            extra["agent"] = agent
        for key in ("created_at", "updated_at", "ended_at"):
            when = stamp(routine.get(key))
            if when:
                extra[key] = when
        payload["extra"] = extra
        at = str(created or updated)
        line = {"at": at, "end": None, "tz": None, "source": NAME, "kind": NOTE, "tier": NOTE_TIER}
        yield Found({**line, "payload": payload}, [], fingerprint)


def routine_names(found: Any) -> dict[str, str]:
    """Each routine's name by its id, for its runs' titles."""
    names = {}
    for routine in (
        found.get(CLOUD, []) if isinstance(found, Mapping) and isinstance(found.get(CLOUD), list) else []
    ):
        if isinstance(routine, Mapping) and (ident := text(routine.get("routine_id"))):
            name = cut(routine.get("name"))
            if name:
                names[ident] = name
    return names


def runs(found: Any, names: Mapping[str, str], tier: int, skip: Skip) -> Iterator[Found]:
    """One event/v1 line per run of `routine_runs.json`, linked to its routine's line by its raw_id."""
    for run in _listed(found, skip):
        routine, session = text(run.get("routine_id")), text(run.get("session_id"))
        scheduled, started = stamp(run.get("scheduled_for")), stamp(run.get("started_at"))
        at = started or scheduled
        if routine is None:
            skip("malformed")
            continue
        if at is None:
            skip("no time")
            continue
        end = stamp(run.get("finished_at"))
        extra: dict[str, Any] = {"routine": f"{NAME}:routine:{routine}", "routine_id": routine}
        status = cut(run.get("status"))
        if status:
            extra["status"] = status
        if session:
            extra["session_id"] = session
        if scheduled:
            extra["scheduled_for"] = scheduled
        key = session or hashlib.sha256(as_json([scheduled, started])).hexdigest()[:16]
        payload: dict[str, Any] = {
            "schema": EVENT_SCHEMA,
            "raw_id": f"{NAME}:run:{routine}:{key}",
            "title": names.get(routine, "Claude routine run"),
            "calendar": dict(ROUTINES),
            "all_day": False,
            "extra": extra,
        }
        line = {"at": at, "end": end if end and end >= at else None, "tz": None, "source": NAME}
        yield Found({**line, "kind": EVENT, "tier": tier, "payload": payload}, [], fingerprint)


def _listed(found: Any, skip: Skip) -> Iterator[Mapping[str, Any]]:
    items = found.get(CLOUD) if isinstance(found, Mapping) else None
    if not isinstance(items, list):
        skip("malformed")
        return
    for item in items:
        if isinstance(item, Mapping):
            yield item
        else:
            skip("malformed")


# -- artifact data -----------------------------------------------------------------------------------


def artifact_data(name: str, data: bytes, found: Any, tier: int, skip: Skip) -> Iterator[Found]:
    """One document/v1 line per `artifact_data` file: a snapshot of what one artifact stored, the
    file's JSON kept verbatim by digest; `data` is never interpreted, only its collections counted."""
    documents = found.get("documents") if isinstance(found, Mapping) else None
    if not isinstance(documents, list):
        skip("malformed")
        return
    collections: dict[str, int] = {}
    times: list[str] = []
    for document in documents:
        if not isinstance(document, Mapping):
            continue
        collection = cut(document.get("collection")) or "unnamed"
        collections[collection] = collections.get(collection, 0) + 1
        when = stamp(document.get("updated_at")) or stamp(document.get("created_at"))
        if when:
            times.append(when)
    if not times:
        skip("no time" if documents else "no documents")
        return
    stem = PurePosixPath(name).stem
    yield _document(
        raw_id=f"{NAME}:artifact_data:{stem}",
        kind="artifact-data",
        at=max(times),
        title=cut(stem),
        data=data,
        media=MEDIA_TYPES[".json"],
        tier=tier,
        path=name,
        machine=False,
        more={
            "documents": len(documents),
            "collections": dict(sorted(collections.items())),
            "first_updated_at": min(times),
            "last_updated_at": max(times),
            "updated_at": max(times),
        },
    )


# -- artifacts (frames) ------------------------------------------------------------------------------


FILE_TYPES = {
    ".md": "text/markdown",
    ".html": "text/html",
    ".htm": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".json": "application/json",
    ".txt": "text/plain",
    ".svg": "image/svg+xml",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
}


ARTIFACTS = "artifacts"  # the folder of `frames-000.zip` that holds one folder per artifact
VERSIONS = "versions"  # an artifact's versions: `<id>.html`, one page, or `<id>/`, a folder
PROJECT = "project"  # a version folder's own content; any other folder in it is its type's
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
CONTENT, TYPE, VERSION, METADATA = "files", "type_files", "version_files", "metadata_files"
GROUPS = (CONTENT, TYPE, VERSION, METADATA)  # how `extra` lists an artifact's files, own content first


@dataclass
class Artifact:
    """One artifact's folder, `artifacts/<uuid>/`: its entry (`{id, kind, visibility, versions,
    active_version, updated_at, …}`, the metadata `.json` beside its `versions/`), and the active
    version's files by group, each by its path inside the folder; older versions' files counted."""

    uuid: str
    path: PurePosixPath | None = None  # the entry's file
    entry: Mapping[str, Any] | None = None
    files: list[tuple[str, PurePosixPath, Callable[[], bytes]]] = field(default_factory=list)
    older: int = 0

    @property
    def active(self) -> str | None:
        """The active version's id: the entry's `active_version`, else its last version's."""
        if self.entry is None:
            return None
        named = text(self.entry.get("active_version"))
        if named:
            return named
        versions = [v for v in self.entry["versions"] if isinstance(v, Mapping) and text(v.get("id"))]
        return text(versions[-1].get("id")) if versions else None


def is_artifact(entry: object) -> bool:
    """An artifact's entry: an object with an `id` and a list of `versions`."""
    return (
        isinstance(entry, Mapping)
        and text(entry.get("id")) is not None
        and isinstance(entry.get("versions"), list)
    )


def locate(path: PurePosixPath) -> tuple[str, PurePosixPath] | None:
    """The artifact a file of `frames` is in, `artifacts/<uuid>/…`, and its path inside that folder;
    None when no part of its path is such a folder."""
    parts = path.parts
    for i in range(len(parts) - 2):
        if parts[i] == ARTIFACTS and UUID.match(parts[i + 1].casefold()):
            return parts[i + 1].casefold(), PurePosixPath(*parts[i + 2 :])
    return None


def role(inside: PurePosixPath) -> tuple[str, str | None] | None:
    """What a file is to its artifact, by its path inside the artifact's folder, and the version it is
    of (None for the artifact's own): a `.json` beside `versions/` is its metadata (the entry among
    them), a `.md` there its own content; `versions/<name>.json` the version list (metadata),
    `versions/<id>.<suffix>` a version that is one page (own content); in a version's folder
    `versions/<id>/`, `project/…` is the artifact's own content, a file at its top (`index.html`, a
    `.md`, a picture) the version's, and a file in any other folder (`app.js`, `i18n/`, `fonts/`,
    `reference/`, `thumbnail/`) what its type provides. None for a path of no such shape."""
    parts = inside.parts
    suffix = inside.suffix.casefold()
    if len(parts) == 1:
        return {".json": (METADATA, None), ".md": (CONTENT, None)}.get(suffix)
    if parts[0] != VERSIONS:
        return None
    if len(parts) == 2:
        if suffix == ".json":
            return METADATA, None
        return (CONTENT, inside.stem) if suffix else None
    version, rest = parts[1], parts[2:]
    if len(rest) == 1:
        return VERSION, version
    return (CONTENT if rest[0] == PROJECT else TYPE), version


def shape(path: PurePosixPath) -> str:
    """A path by its shape alone, never its names: `artifacts`, `versions` and `project` as they are,
    an artifact's folder `<uuid>`, a folder whose name holds a digit `<id>`, any other name `<name>`,
    the file's suffix kept."""

    def word(part: str) -> str:
        if part in (ARTIFACTS, VERSIONS, PROJECT):
            return part
        if UUID.match(part.casefold()):
            return "<uuid>"
        return "<id>" if any(c.isdigit() for c in part) and len(part) >= 12 else "<name>"

    *folders, name = path.parts
    stem = PurePosixPath(name)
    return "/".join([*(word(f) for f in folders), word(stem.stem) + stem.suffix.casefold()])


def artifact(found: Artifact, tier: int, skip: Skip) -> Found | None:
    """One document/v1 line per artifact: its active version's title and description, its kind,
    visibility and times; the active version's files stored by digest and listed under `extra` by
    group, the artifact's own content (`files`) before what its type provides (`type_files`), the
    version's own top files (`version_files`) and the version list (`metadata_files`); `content` a
    manifest of the entry and every group. `owner_account` is never read."""
    entry = found.entry
    if entry is None:
        return None
    ident = str(entry["id"])
    versions = [v for v in entry["versions"] if isinstance(v, Mapping)]
    active_id = found.active
    active = next((v for v in versions if text(v.get("id")) == active_id), None)
    updated = stamp(entry.get("updated_at"))
    created = stamp(active.get("created_at")) if active else None
    at = updated or created
    if at is None:
        skip("no time")
        return None
    groups: dict[str, list[dict[str, Any]]] = {}
    blobs: list[bytes] = []
    seen: set[str] = set()
    for group, path, read in sorted(found.files, key=lambda f: (GROUPS.index(f[0]), str(f[1]))):
        data = read()
        ref = reference(data, FILE_TYPES.get(path.suffix.casefold(), "application/octet-stream"))
        groups.setdefault(group, []).append({"name": str(path), **ref})
        if ref["sha256"] not in seen:  # the same font in two artifacts: stored once
            seen.add(ref["sha256"])
            blobs.append(data)
    kept = {k: v for k, v in entry.items() if k != "owner_account"}
    manifest = as_json(
        {
            "artifact": kept,
            **{
                g: [{"name": f["name"], "sha256": f["sha256"]} for f in groups[g]]
                for g in GROUPS
                if g in groups
            },
        }
    )
    more: dict[str, Any] = {"artifact": ident}
    for key in ("kind", "visibility"):
        if cut(entry.get(key)):
            more[key] = cut(entry.get(key))
    if active is not None and text(active.get("description")):
        more["description"] = text(active.get("description"))
    if active_id:
        more["version"] = active_id
    more["versions"] = len(versions)
    more[CONTENT] = groups.get(CONTENT, [])
    for group in (TYPE, VERSION, METADATA):
        if group in groups:
            more[group] = groups[group]
    if found.older:
        more["older_version_files"] = found.older
    if updated:
        more["updated_at"] = updated
    made = _document(
        raw_id=f"{NAME}:artifact:{ident}",
        kind="artifact",
        at=at,
        title=cut(active.get("title")) if active else None,
        data=manifest,
        media=MEDIA_TYPES[".json"],
        tier=tier,
        path=str(found.path) if found.path else f"{ARTIFACTS}/{found.uuid}",
        created=created,
        updated=updated,
        more=more,
    )
    made.blobs += blobs
    return made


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
