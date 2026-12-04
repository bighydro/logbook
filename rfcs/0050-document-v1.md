# RFC 0050 — payload profile `document/v1`: a document a service keeps for the owner

Status: draft · 2026-12-03 · comment period: two weeks

One document a service holds for the owner or about the owner, as an export of that service gave it: its bytes stored once under their digest (SPEC §1.1), its kind, its title and its own times. The first writer is the `claude` adapter (`logbook add claude-export`, the Claude apps' data export), for what Claude keeps for and about the owner: each memory file, the memory of the conversations, each periodic reflection (`memory`, `reflection`, marked as machine text), each artifact Claude made for the owner (`artifact`: its active version's files stored by digest and listed under `extra.files`, a manifest of them as `content`, marked as machine text), and what each artifact stored (`artifact-data`, kept verbatim and not marked: whoever typed it, it is not Claude's text about the owner).

`document/v1` is a new profile, not one of the RFC 0031 freezes: its schema may change while this RFC is a draft.

## Why a new profile

Claude's memory of the owner (`- [stated] Sails a small boat on the Oslofjord`) is a text a model wrote about a person. The record must keep it, and no reader may take it for the owner's words. Nothing standing fits:

- `note/v1` (RFC 0010) is the owner's words, by its rule 4, and `promises` and the company rule (SPEC §3.2.5 rule 3) read a note's `text` as such. A memory written as a note would make "plans passages a week ahead" a sentence of the owner's, and its `text` is inline, where a memory file can be long.
- `transcript/v1` (RFC 0004) is a spoken or written exchange with participants and turns. A memory is no exchange: there is one author and nobody it is said to.
- `message/v1` (RFC 0008) carries the machine mark (`extra.machine`) already, but a message has a chat, a sender and a recipient; a memory has none of them.
- `draft/v1` (RFC 0036) is what a model of the owner's own wrote about a unit of the record, every segment with its evidence; it is a proposal the owner confirms. A service's memory names no evidence in the record and is not the owner's to confirm.

One profile with a `type`, as `social/v1` has an `action`: a memory, a reflection, an artifact's stored data and an artifact are each a document as it stood on the day of the export, with the same fields, and a profile per kind would be one table four times.

## Line

`kind` MUST be `document`. `tier` SHOULD be 2: what a service keeps about the owner says as much about them as their notes do. `at` is when the document reached the content the line holds: its last change (`modified_at`), else its creation, else the latest time the export gives for its part; `end` is null. `source` is the adapter (`claude`); `tz` is the record's zone.

## Payload

| Field | Type | Req | Meaning |
|---|---|---|---|
| `schema` | `"document/v1"` | MUST | |
| `raw_id` | string | MUST | the source's stable id for the document, prefixed by the adapter's name and the document's type (`claude:memory:/topics/sailing.md`, `claude:reflection:2026-03`); a later version of it is `<raw_id>:v<n>` (rule 2) |
| `type` | string | MUST | what kind of document it is, in the source's terms: `memory`, `reflection`, `artifact`, `artifact-data`, … |
| `title` | string | SHOULD | the document's own title or file name |
| `path` | string | MAY | the document's path in the service, verbatim (`/topics/sailing.md`) |
| `content` | object | MUST | the document's bytes, an attachment reference per SPEC §1.1, `{ sha256, path, bytes, media_type }`; never inline |
| `created_at` | RFC3339 | MAY | when the service made the document |
| `modified_at` | RFC3339 | MAY | when the service last changed it |
| `supersedes` | string | MAY | id of the earlier line for the same document (rule 2) |

Anything else the source reports MAY be kept under `extra`. The machine mark (`logbook/core/machine.py`, docs/adapters/agents.md) rides there as it does on `message/v1`: `extra.machine` is `true` when an agent wrote the document, and `extra.counterpart` is the agent, an observed entity of kind `agent` (`{kind: agent, ref: {kind: provider_id, value: claude}, name: Claude}`).

## Rules

1. One line per document the export holds. The content is stored, never put inline: a memory file can be long, and a stored file is sealed with its line (SPEC §1.1, RFC 0029 §7).
2. A document changes, and the log does not. A later export whose content for the same document differs (another digest) is a new line, `raw_id` suffixed `:v2` (`:v3` …), that supersedes the line before; a content any version of it already holds is the same line, and nothing is written; an export older than the record's latest version (by `extra.updated_at`, else by `at`) never writes back over it. This is the rule `transcript/v1` lines of the same adapter follow (`claude_code.versioned`), not a second one.
3. A document marked `extra.machine` is never the owner's words: no reader counts it as something the owner said, promised or was with. Today no reader reads `document` lines at all, and `show` lists them on their day.
4. A `document` line is not an event, not company (SPEC §3.2.5) and not evidence of a stay (SPEC §3.2.3 rule 5 names the kinds that are; `document` is not one).

## Example (synthetic)

```json
{"at":"2026-03-02T10:00:00Z","end":null,"tz":"Europe/Oslo","source":"claude","kind":"document","tier":2,
 "payload":{"schema":"document/v1","raw_id":"claude:memory:/topics/sailing.md","type":"memory","title":"sailing.md",
 "path":"/topics/sailing.md","content":{"sha256":"5d1e…","path":"attachments/5d1e…","bytes":91,"media_type":"text/markdown"},
 "modified_at":"2026-03-02T10:00:00Z","extra":{"machine":true,"counterpart":{"kind":"agent",
 "ref":{"kind":"provider_id","value":"claude"},"name":"Claude"},"updated_at":"2026-03-02T10:00:00Z"}}}
```

## Open questions

1. Should `machine` be a field of the profile rather than a key under `extra`? It sits under `extra` so that `machine.is_machine` reads every profile the same way; a field would need that reader to know two places.
2. A document the owner wrote in a service (a page in a notes tool that is not a note) could be `document/v1` without the mark. Is that this profile's, or always `note/v1`'s?
3. Should `show` say a document in words of its own (`Claude's memory: sailing.md`), as `logbook.core.social` says a social act?
