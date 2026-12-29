# RFC 0052 — payload profile `faces/v1`

Status: draft · 2026-12-29 · comment period: two weeks

Who a photo library says is in the photos of one day, as it stands now. A `photo/v1` line (RFC 0002) keeps the library's person ids for the faces it knew when the photo was read. A library learns faces later: it finds them after the upload, groups them again, merges two people into one. None of that changes the photo, so a sync never reads it again, and a photo line is never rewritten. A record whose photos were read before their faces were found knows almost nobody in them. This line is how it learns them, and it answers the first open question of [RFC 0051](../docs/rfcs/0051-photo-review.md).

## Line

`kind` MUST be `faces`. `source` MUST be the photo lines' `source`. `tier` MUST be the tier of the photo lines it speaks for: a day with photos at two tiers has a line for each. `at` SHOULD be noon of the local day, so the line is on that day under any `day_start`; `end` is null.

## Payload

| Field | Type | Req | Meaning |
|---|---|---|---|
| `schema` | `"faces/v1"` | MUST | |
| `raw_id` | string | MUST | the dedupe key: the day, the tier and a digest of what is said and of the line it is said after |
| `library` | string | MUST | the photo lines' `library` |
| `day` | string | MUST | the local day of the photos, `YYYY-MM-DD` |
| `photos` | object | MUST | asset id → the library's person ids for it now, sorted: ids, never names. Only the photos whose ids now are not those of their own line; empty when there are none any more |
| `supersedes` | string | MAY | the faces line of the same library, day and tier it replaces; MUST be there when one stands |

```json
{"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "faces/v1",
 "type": "object", "required": ["schema", "raw_id", "library", "day", "photos"],
 "properties": {
  "schema": {"const": "faces/v1"},
  "raw_id": {"type": "string"},
  "library": {"type": "string"},
  "day": {"type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}$"},
  "photos": {"type": "object", "additionalProperties": {"type": "array", "items": {"type": "string"}, "uniqueItems": true}},
  "supersedes": {"type": "string"}}}
```

## Rules

1. **The photo line is never rewritten.** A reader joins the two by library, asset id and tier. For a photo a standing faces line names, the ids under `photos` stand in the place of the photo line's `people`; for every other photo the line's own ids stand.
2. **The last one standing is read.** One faces line stands for a library, a day and a tier: the last not retracted. A new one names the one it replaces and says the whole difference again, so a reader needs no other.
3. **A face proposes, as before.** The with module (SPEC §3.2.5 rule 4) takes the ids as it takes a photo line's: a face proposes a person and never confirms one. An id is a person only through a `resolution/v1` line for `provider_id` `<library>:<id>` (RFC 0006); a faces line names nobody.
4. **Ids, never names.** A producer MUST NOT write the library's names, nor where in a picture a face is.
5. **Tier-equal, and it never crosses.** A faces line speaks for a photo only at the photo line's tier, so a gate on the photo is the gate on its faces. It names photos of a day whether or not they cross, so no crossing or shared page carries it.
6. **What the owner takes back stays back.** A producer does not write again what a retracted faces line of that day said last; it writes when the library says something else.
7. **A photo gone from the library keeps its faces.** Deleting a photo there says nothing about who was in it. A photo the library still holds, with nobody in it, is written with an empty list.

## The producer (reference)

`logbook import attachments immich-faces [--since DAY] [--until DAY] [--dry-run] [--json]`: month by month, `POST /api/search/metadata` for the assets with a face, in pages of up to 1,000, under the key and the `asset.read` of `logbook sync immich`; then `GET /api/assets/{id}`, at most ten a second, for a photo the record has someone in and the walk did not return. Run it every night over the last weeks, and over everything after a large merge.

## Example (synthetic)

```json
{"at":"2026-06-10T10:00:00Z","end":null,"tz":"Europe/Oslo","source":"immich","kind":"faces","tier":1,
 "payload":{"schema":"faces/v1","raw_id":"faces:2026-06-10:1:3f0c1a9be27d4c58","library":"immich","day":"2026-06-10",
 "photos":{"p-2026-06-10T10:30:00Z":["p_17","p_42"]}}}
```

## Notes: why one line a day

- **A correction of the photo line** (`payload.supersedes`). Rejected for RFC 0049's reason: every line that names the photo by id would point at a superseded one.
- **A line per photo**, as a preview is. Rejected: a first run writes one for nearly every photo with a face, and a merge of two people in the library writes one again for each photo of theirs. A day's line holds them together, and only what differs.
- **Asking the library while a page is read.** Rejected: the record would mean something else when the server is away, and a page never opens a socket.

The envelope (SPEC §2–3) is unchanged, so there is no spec version bump, conformance fixture or ADR.

## Open questions

1. **SPEC §3.2.5 rule 4** reads "each id under `people`". When this profile is adopted the rule should name it, so a second implementation proposes the same people.
2. **Other libraries.** Apple Photos learns faces late too. A producer reading its library would write the same line under its own `source`.
