# RFC 0049 — payload profile `preview/v1`

Status: draft · 2026-12-03 · comment period: two weeks

One small image of a photo, kept in the record's attachment store (SPEC §1.1) and named by a line of its own beside the photo's line. A `photo/v1` line (RFC 0002) describes an asset and points at pixels it does not hold: an Immich asset's stay on the owner's server, by asset id. The Day page, which never opens a socket, can draw only pixels the record holds, so every such photo shows as a file name. A preview line is how a photo line written before its pixels were here gets them, without the photo line being rewritten.

## Line

`kind` MUST be `preview`. `tier` MUST be the tier of the photo line it shows. `at` MUST be the photo line's `at`, so the preview is on the photo's day; `end` is null; `tz` is the photo line's. `source` MUST be the photo line's `source` (the library that holds the asset, `immich`), so that `(source, raw_id)` keys one preview per photo.

## Payload

| Field | Type | Req | Meaning |
|---|---|---|---|
| `schema` | `"preview/v1"` | MUST | |
| `raw_id` | string | MUST | `<photo line id>:preview`; the dedupe key, so one photo has one preview and a run read twice writes one line |
| `photo` | object | MUST | the photo: `{ line, asset_id, library, file_name? }` — the `id` of the `photo/v1` line, and its `asset_id`, `library` and `file_name` as that line carries them, so the preview reads without the index (the shape of RFC 0024's `photo`) |
| `size` | string | MUST | `preview`: the library's own preview rendition. v1 names no other size; a library's thumbnail or original is never this profile's |
| `media` | object | MUST | the SPEC §1.1 reference to the bytes: `{sha256, path, bytes, media_type}`, `path` `attachments/<sha256>`; `media_type` one every browser draws (`image/jpeg`, `image/png`, `image/gif`, `image/webp`) |

```json
{"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "preview/v1",
 "type": "object", "required": ["schema", "raw_id", "photo", "size", "media"],
 "properties": {
  "schema": {"const": "preview/v1"},
  "raw_id": {"type": "string", "pattern": ":preview$"},
  "photo": {"type": "object", "required": ["line", "asset_id", "library"],
   "properties": {"line": {"type": "string"}, "asset_id": {"type": "string"},
    "library": {"type": "string"}, "file_name": {"type": "string"}}},
  "size": {"const": "preview"},
  "media": {"type": "object", "required": ["sha256", "path", "bytes", "media_type"],
   "properties": {"sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "path": {"type": "string"}, "bytes": {"type": "integer", "minimum": 0},
    "media_type": {"enum": ["image/jpeg", "image/png", "image/gif", "image/webp"]}}}}}
```

## Rules

1. **The photo line is never rewritten.** A preview is a second line beside the photo, as a keeper (RFC 0024) is; readers join the two by `photo.line`. No reader reads a preview into the photo's payload, and no producer writes a `supersedes` for a photo to give it pixels.
2. **The file before the line.** The producer stores the bytes under their digest (write-once) before it appends the line that names them (ADR 0015), so a crash leaves a file no line names yet, never a line naming a file the store lacks. A preview's file is record, not cache: never pruned while the line stands.
3. **One preview per photo, and a no is kept.** The producer skips a photo whose `(source, <id>:preview)` is in the record, retracted or not. The owner removes a bad preview by retracting its line (RFC 0003); it is never fetched again. A preview line whose file has gone MAY have its file put back, under the same name, when bytes fetched again hash to it; never under another name, and never by a second line.
4. **Tier-equal, and it crosses only beside its photo.** A preview stands for a photo only when it names the photo line by id, under the photo's `source` and `raw_id`, at the photo line's tier. A reader that finds a preview of another tier treats the photo as having none. A crossing (RFC 0005, the shared page of RFC 0025) carries a preview line, and its file, only in a package that carries the photo line it shows, as a star crosses only beside its line (RFC 0041 rule 5); a preview never crosses alone, whatever `--kinds` asks.
5. **A reader draws, never fetches.** A reader shows a photo's thumbnail from its own §1.1 reference when it has one, else from its standing preview's, when the store holds the file and its first bytes are what `media_type` says. The pixels are fetched by a producer that runs where the owner allows the network, never by a page while it is read.
6. **Never the original.** The producer asks the library for its preview rendition and nothing larger. An original is the library's to hold (RFC 0002: the pixels are never in the log).

## The producer (reference)

`logbook import attachments immich-previews [--since DAY] [--dry-run]`: for each standing `photo/v1` line of source `immich` without pixels in the store, `GET /api/assets/{asset_id}/thumbnail?size=preview` on the owner's Immich (3.2.x), under the key `logbook sync immich` uses, which needs the `asset.view` permission besides `asset.read`; one request at a time, at most four a second; in pages of 100, each page's lines appended together, so a run is resumed by running it again. See [the Immich page](../docs/adapters/immich.md).

## Example (synthetic)

```json
{"at":"2026-06-10T10:30:00Z","end":null,"tz":"Europe/Oslo","source":"immich","kind":"preview","tier":1,
 "payload":{"schema":"preview/v1","raw_id":"01a0f6a2-068b-7572-94ea-f492e749c3d6:preview",
 "photo":{"line":"01a0f6a2-068b-7572-94ea-f492e749c3d6","asset_id":"p-2026-06-10T10:30:00Z","library":"immich","file_name":"IMG_101030.HEIC"},
 "size":"preview",
 "media":{"sha256":"4edda1b2cc8b65e7e6031485d33ead1349d9e616d6289e49f4c85b886704eb4d","path":"attachments/4edda1b2cc8b65e7e6031485d33ead1349d9e616d6289e49f4c85b886704eb4d","bytes":32,"media_type":"image/jpeg"}}}
```

## Notes: why a line beside the photo

Three ways to point a photo line written before its pixels were here at a preview stored later:

- **A correction line that supersedes the photo** (SPEC §3: `payload.supersedes`). Rejected. The correction would be a second `photo/v1` with a new id, and every line that names the photo by id — its keeper (RFC 0024), a star (RFC 0041), a draft's evidence, the photo review's bookkeeping, a shared page already sent — would point at a superseded line. A supersede says the source revised what it said; Immich did not revise anything, the record only learned to hold a small copy of the pixels. It would also fold every photo twice in RFC 0002's merge rule until each reader learned to drop the superseded one.
- **An index the store keeps beside the lines** (a `state/` file or a table mapping photo id to digest). Rejected. ADR 0015 says the store holds the bytes a line names and nothing else, and a line that points at a file is the reason the file stays: a file only an index named would be an unreferenced file, counted as such by `import attachments status`, carried by no crossing package and lost with the index, which is disposable (ADR 0007). Nor could a second implementation built from SPEC.md alone find it.
- **A line of its own beside the photo**, this profile. It changes no envelope field and no frozen profile; it is the keeper's pattern (a later act on a photo, joined by id); the file is named by a line, so the store, `verify`, `status`, backups and crossings treat it as every other attachment; its tier is the photo's, and its retraction is the owner's no. Its cost is one line per photo, which is the cost of one keeper.

No amendment of RFC 0002 or RFC 0024 is needed: `photo/v1` still holds no pixels, and RFC 0024 rule 5 (a keeper carries no path to a thumbnail) holds; the thumbnail is this line's. The envelope (SPEC §2–3) is unchanged, so there is no spec version bump, conformance fixture or ADR.

## Open questions

1. **Another size.** A `thumbnail` size (Immich's 250-pixel WebP) for a grid of a year's photos. v1 names one size so a reader never has to choose; a later version may add a second with its own `raw_id` suffix.
2. **Replacing a preview.** v1 has no `supersedes`: a preview the owner retracted stays a no. Should a re-fetched preview (the owner edited the photo in Immich) be a new line with `supersedes`, under a new `raw_id`?
3. **Other libraries.** Apple Photos keeps derivatives in its library on the Mac; a producer reading them would write the same line under `source` `apple-photos`. Nothing in the profile is Immich's.
