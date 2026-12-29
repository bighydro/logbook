# The attachment store

`<root>/attachments/<sha256>` is where the record keeps the bytes a line points at: a photo, a voice
message, a transcript (SPEC §1.1, ADR 0015). One file per distinct content, named by the lowercase
hex SHA-256 of its exact bytes, no extension, no subdirectories. The store is write-once and never
pruned; a line that points at a file is the reason the file stays. The chain covers lines, not
bytes: the digest is in the line, so a changed file is detectable, and `verify` of the chain never
fails because a file is missing. It lists the missing ones and hashes the present ones against their
names, a sealed one with the identity ([When verify fails](recovery.md#the-files-the-lines-name)).

Four commands tend it. Only `immich-previews` appends a line: one beside each photo it fetches a
preview for. Two more under the same name leave the store alone: `immich-marks` carries the photo
review's marks to and from an album in your Immich ([the photo review](rfcs/0051-photo-review.md)), and
`immich-faces` asks it who is in each photo now ([the Immich page](adapters/immich.md#faces-who-is-in-the-photos-now)).

```bash
logbook import attachments import-backup <backup> --only whatsapp,imessage,photos            # fill it from the phone
logbook import attachments import-backup <backup> --only photos --since 2026-01-01 --dry-run  # what it would store
logbook import attachments immich-previews [--since 2026-01-01] [--until 2026-01-31] [--dry-run]  # Immich photos' previews
logbook import attachments status                                                           # referenced, present, missing
logbook import attachments verify                                                           # every file against its name
```

## Where the references come from

A phone adapter writes the line first and leaves the bytes on the phone. The line names the file by
digest and by where the phone keeps it, under `extra.media`, the same shape for every source:

| Source | `extra.media.local_path` | The file in the backup |
|---|---|---|
| `whatsapp` | `Media/<jid>/a/b/photo.jpg`, below the app's `Message/` folder | the WhatsApp app group, `Message/<local_path>` |
| `imessage` | `~/Library/SMS/Attachments/ab/12/<guid>/<name>`, or the same under `/var/mobile/` | `MediaDomain`, `Library/SMS/Attachments/<the part after Attachments>`; a message with several files keeps the rest under `extra.more_media` |
| `apple-photos` | `DCIM/100APPLE/IMG_0001.HEIC`, below the library's `Media/` folder (`ZDIRECTORY/ZFILENAME`) | `CameraRollDomain`, `Media/<local_path>`; the digest is also RFC 0002 `content_hash` |

`import-backup` hashes each file as it writes the line — WhatsApp's and Messages' from the copies it
made beside the store, the Photos library's straight from the backup, decrypted on the way when the
backup is and never copied — so the line carries `{local_path, sha256, bytes}`. A file that was not
there is `extra.media_missing` and counted; the line then names no digest, and no pass can fetch
what the backup does not hold. `LOGBOOK_WHATSAPP_HASH_MEDIA=0`, `LOGBOOK_IMESSAGE_HASH_MEDIA=0` and
`LOGBOOK_APPLE_PHOTOS_HASH_MEDIA=0` skip the hashing on a large store; such a line carries the path
alone and is counted as `without a digest` by the pass.

A synthetic line, the Oslo persona's:

```json
{"at":"2026-03-02T17:44:10Z","end":null,"tz":null,"source":"whatsapp","kind":"message","tier":2,
 "payload":{"schema":"message/v1","raw_id":"4790000001@s.whatsapp.net:3EB0A1F5C2D4E6B9","from_me":false,
  "media_kind":"image","extra":{"media":{"local_path":"Media/4790000001@s.whatsapp.net/a/b/photo.jpg",
  "sha256":"5f0c…a41e","bytes":21}}}}
```

## Transcripts: what the export holds

A transcript exported as transcript/v1 JSON (Granola's, Fireflies', or a crossing package's) names its text
by a reference, `content: {sha256, path, bytes, media_type}`, and the bytes sit beside it in the export.
`logbook add transcript <folder>` looks for them there, in this order, and nowhere else: the reference's
own `path` (read by its parts, never one that leaves the folder) below the JSON's folder and below the
folder you named, then `attachments/<sha256>` below each, then a file named `<sha256>` beside the JSON. A
spans file (`diarization.spans`, RFC 0038) is looked for the same way.

- A file whose bytes hash to the reference is **stored** under its digest, before the line is written.
- A file there under one of those names whose bytes hash to something else is **refused**: never stored,
  and counted.
- None found is **missing**: the line is written all the same, and names a file the store does not hold
  until an export that holds it is added.

```
added 0 lines from transcript
  60 already in the record (same source and raw_id), nothing written twice
  also 60 attachments stored
```

The same export added again finds its lines in the record (by `raw_id`) and writes none, but stores every
file it holds that the store lacks: that is how a transcript imported before its file was there gets it.

## The lines whose file is missing

`logbook doctor --attachments` lists every standing line whose attachment (the one `import attachments
status` counts) is not in the store, per source, the most first, then the count by source. Read from the index
when it is current, else from the month files; nothing is changed, and it exits 0, since SPEC §1.1 allows a
missing file.

```
granola: 41 lines whose file the store lacks
  019a3c2e-…  transcript  2026-03-02T08:00:00Z  7ed527057371…
fireflies: 30 lines whose file the store lacks
  019a3c2f-…  transcript  2026-03-04T14:00:00Z  2b81fe0c4d19…
71 lines name a file the store lacks: granola 41, fireflies 30. Adding the export that holds them again stores them (…); nothing was changed
```

## `import attachments import-backup`

`logbook import attachments import-backup <backup> --only <sources> [--since YYYY-MM-DD] [--dry-run]` reads, through
the index, every standing line of the sources named — `whatsapp`, `imessage`, `photos` (or
`apple-photos`); not a retracted line; from the local day `--since` on when given — and for every
digest they name:

- a file already under that name in the store is **present**: skipped without being read, which is
  what makes a run resumable — stop it anywhere, run it again, and it carries on with what is left;
- a file the backup's `Manifest.db` lists at the line's path, with its bytes there, is **stored**:
  streamed from the backup a chunk at a time — decrypted on the way when the backup is, with the
  password from `LOGBOOK_BACKUP_PASSWORD` exactly as `import backup` takes it, never a flag — into a
  temporary file beside the store, hashed as it goes, and renamed into place under the digest only
  when the bytes hash to it. A file is never held whole, and a crash leaves no half file under a
  digest;
- a stream whose bytes hash to another digest is **refused**: nothing lands under the name, one line
  on stderr names the file and both digests, the rest of the run goes on, and the command exits 1
  at the end. A blob the backup damaged, or one that does not decrypt, is treated the same;
- a path the backup does not list, or lists with no bytes, is **not in the backup**: an
  iCloud-optimised library keeps a thumbnail on the phone and the pixels elsewhere, and a message's
  file may have been deleted since.

The same bytes referenced by several lines, or by two sources (a photo forwarded from WhatsApp to
Messages), are one file: the second reference finds it present. `--only` is required, as every run
against a real backup should name what it reads (a source disabled in `policy/import.json` is skipped
and said so). `--dry-run` counts what would be stored and how many bytes, and writes nothing; on an
encrypted backup it decrypts `Manifest.db` into the inbox folder and nothing else. One line per
source closes the run, then the store's size:

```
whatsapp: 1 file referenced by 1 line: 1 stored, 0 present, 0 not in the backup, 0 refused; 1 line without a digest
imessage: 2 files referenced by 2 lines: 1 stored, 1 present, 0 not in the backup, 0 refused
apple-photos: 1 file referenced by 1 line: 1 stored, 0 present, 0 not in the backup, 0 refused
3 files stored (56 bytes); attachments/: 3 files, 56 bytes (56 B)
```

A progress line every 500 files, on stderr, so stdout stays the summary. The backup is only ever read.

## `import attachments immich-previews`

An Immich photo line keeps the asset's id and the original's path, never pixels: the original stays in
Immich, by design, and is never this store's. So the Day page, which draws only what the store holds and
never fetches, showed every Immich photo as a file name. This pass, run where the network is allowed,
asks the owner's own Immich for one **preview** of each Immich photo line whose pixels the store lacks
(`GET /api/assets/{id}/thumbnail?size=preview`, Immich's downscaled JPEG; never the original), under the
key `sync immich` uses, which needs `asset.view` as well as `asset.read`; one request at a time, at most
four a second. `--since` and `--until` keep it to some days, one trip's for example. For each:

- the bytes are stored under their digest, write-once, sealed when the photo's tier is (RFC 0029 §7),
  **before** anything names them;
- then one `preview/v1` line ([RFC 0049](https://github.com/bighydro/logbook/blob/main/rfcs/0049-preview-v1.md))
  is appended beside the photo line: the photo's `at`, `tz`, `source` and tier, `raw_id`
  `<photo line id>:preview`, the photo by id under `photo`, and the bytes as a §1.1 reference under
  `media`. The photo line is never rewritten, superseded or touched.

The Day page reads the day's lines, finds the preview standing beside a photo (not retracted, of the
photo's tier) and draws its file, as it draws a photo that brought its own pixels. Nothing in the Library
opens a socket.

Photos go a hundred to a page: each page's files are stored as they arrive and its lines appended
together, so a crash leaves files no line names yet (counted by `status` as files no line references),
never a line naming a file the store lacks. A run is resumed by running it again: a photo whose preview
line is in the record is **already stored** and not asked for; one whose preview the owner retracted is
never fetched again. A failure is counted by reason and the run goes on (`not on the server`, `not an
image a browser draws`, `too large`, `server error NNN`); a key without `asset.view` (401, 403) stops it
with one line naming the permission, exit 1. `--dry-run` asks nothing and writes nothing:

```
immich: 4 photo lines: 0 already stored, 4 without pixels; would fetch 4 previews, at most 4 a second (about 1 s); nothing asked, nothing written
immich: 4 photo lines: 0 already stored, 4 without pixels: 4 fetched (208 B), 0 failed
```

A preview crosses only where its photo line crosses: at its tier, and in a crossing package or a shared
page only beside the photo it shows, with its file. The [Immich page](adapters/immich.md) has the rest.

## `import attachments status`

Per source whose standing lines point at an attachment — the one a line points at, as `stats`
counts it: `payload.media`, else `payload.content`, else `extra.media` — the distinct digests
referenced, the lines naming one, how many are present and how many missing; then the store: files
and bytes, the files no standing line references (left by a line since retracted, or by a run that
stopped after the file and before anything pointed at it), and entries under a name that is not a
digest. Read from the index and one listing of the folder, nothing else; `--json` gives the same
as one object.

```
  source           referenced  present  missing  lines
  imessage                  2        2        0      2
  immich previews           4        3        1      4
  whatsapp                  1        1        0      1
  apple-photos              1        0        1      1
immich: 6 photo lines, the originals in Immich and never in this store; 3 with a preview here, 1 whose preview file the store lacks, 2 without one yet (`logbook import attachments immich-previews`)
attachments/: 6 files, 860 bytes (860 B)
```

A source's photo previews (RFC 0049) are a row of their own, `immich previews`, so `missing` there is a
preview file that has gone, and never an original. The Immich photo lines are counted on a line of their
own: their originals stay in Immich and are never missing here, and a photo without a preview yet is not
broken, only not fetched. `--json` carries the same under `immich`. `logbook doctor` says it in its
`previews` line, and `doctor --attachments` lists a preview whose file is gone under `immich previews`.

## `import attachments verify`

Every file under `attachments/` whose name is a digest is streamed through SHA-256 and compared with
its name. A file whose bytes hash to something else is listed and the command exits 1 (SPEC §1.1: a
present file whose bytes do not match its name is an error); an entry under another name — a
temporary file a run left behind — is counted and ignored. A progress line every 500 files. It walks
the store, every file whether a line names it or not; `logbook verify` walks the lines, every file one
names, and lists the ones the store does not hold.

```
attachments/: 3 files checked, 56 bytes, every file matches its name
```

## What it never does

No thumbnails made here, no derived files, no cache beside the store (ADR 0015: the store holds the
bytes a line names and nothing else). An Immich preview is not made here either: it is the library's own
rendition, fetched once, and it is in the store only because a `preview/v1` line names it. `import-backup`
appends no line, rewrites none and removes none: it writes files the lines already point at;
`immich-previews` appends one line per preview and rewrites nothing. Until it runs, and after a run that stopped, such a line names a file the
store does not hold — a missing attachment, which SPEC §1.1 allows: the chain's `verify` reports it
separately and exits 0, `status` counts it, and the next run fills it in. `import-backup` fetches
nothing from anywhere but the backup folder on this machine, `add transcript` reads nothing but the
export folder it is given, and `immich-previews` asks nothing of anyone but the Immich server you
configured, and only when you run it.
