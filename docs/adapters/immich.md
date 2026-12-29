# Immich: your photo server

`logbook sync immich` reads your own Immich server (3.2.x) and writes one `photo/v1` line per asset
([RFC 0002](https://github.com/bighydro/logbook/blob/main/rfcs/0002-photo-v1.md)): when it was taken, where, with which camera, how many faces and
Immich's ids for the people in it, whether you marked it a favourite, and the place Immich named. Never a
person's name, and never the pixels: the line keeps the asset's id and the original's path, and the photo
stays in Immich.

## The key

Two variables, in the environment or in `~/.config/logbook/sync.env` on a [home server](../home-server.md):

```
LOGBOOK_IMMICH_URL=http://127.0.0.1:2283
LOGBOOK_IMMICH_KEY=…
```

Make the key in Immich → Account settings → API keys, with only the permissions it needs:

| Permission | What uses it |
|---|---|
| `asset.read` | `logbook sync immich` (the walk, `POST /api/search/metadata`), `setup places review --ask-photos` and `import attachments immich-faces` (`GET /api/assets/{id}`) |
| `asset.view` | `logbook import attachments immich-previews` (`GET /api/assets/{id}/thumbnail?size=preview`) |
| `album.read` | `logbook import attachments immich-marks` (`GET /api/albums`), which writes only with a second key ([RFC 0051](../rfcs/0051-photo-review.md)) |
| `asset.statistics` | optional: lets `sync` say `x of N` before the first walk |

Never `asset.download` (the original) or anything that writes: nothing here asks for an original, and this
key changes nothing in your library. Only `immich-marks --write` does, with a key of its own.

## Faces: who is in the photos now

`logbook sync immich` reads a photo once. Immich finds the faces in it later, and when you merge two people
there the photo does not count as changed, so the record keeps no face, or the id of someone Immich no
longer has. This pass asks again:

```bash
logbook import attachments immich-faces --dry-run            # asks, and counts what differs; writes nothing
logbook import attachments immich-faces                      # the whole record
logbook import attachments immich-faces --since 2026-06-01   # every night, the last weeks
```

For each day whose photos differ from what the record says, it writes one `faces/v1` line
([RFC 0052](https://github.com/bighydro/logbook/blob/main/rfcs/0052-faces-v1.md)): the photos, and Immich's person ids for each. Ids alone, never
a name; the photo lines are never rewritten, and nothing is changed in Immich. A person's page, a stay's
company, the trips and the photo review read the faces of now. An id becomes a person when you say whose it
is, as any other: `logbook people` knows them by `provider_id:immich:<id>`.

- **A face is a proposal.** It never says that someone was there, only that a photo of that day shows them.
- **Nothing new, nothing written.** A second run over the same days adds no line. A line you retract is not
  written again until Immich says something else.
- **Deleted in Immich.** A photo no longer on the server keeps what the record last said of it.

## Previews: seeing the photo on the Day page

The Day page draws a photo only from pixels the record itself holds, and never opens a socket while you
read it. An Immich photo line holds none, so until a preview is here the Day page names the file
(`IMG_101030.HEIC`) and the photo review asks you to star a name.

```bash
logbook import attachments immich-previews --dry-run        # how many would be fetched; asks nothing
logbook import attachments immich-previews                  # fetch them
logbook import attachments immich-previews --since 2026-06-01
```

For each Immich photo line whose pixels the store lacks, the pass asks your server for its **preview**
(Immich's own downscaled JPEG, a few hundred KiB; never the original), stores the bytes in the
[attachment store](../attachments.md) under their SHA-256, and then writes one `preview/v1` line
([RFC 0049](https://github.com/bighydro/logbook/blob/main/rfcs/0049-preview-v1.md)) beside the photo line, naming it by id and the bytes by
digest. The photo line is never rewritten. The next Day page you open draws the preview, from the record.

```
logbook import attachments immich-previews: asking http://127.0.0.1:2283 for previews, one asset id a request, at most 4 a second; nothing else is sent
  immich previews: 100 of 1,204 in 25s
  …
immich: 1,310 photo lines: 106 already stored, 1,204 without pixels: 1,198 fetched (291.4 MiB), 6 failed (not on the server 6)
```

- **What is sent.** One asset id per request, under your key, to the server you configured; nothing else.
  At most four requests a second, one at a time.
- **Pages and resuming.** Photos are fetched a hundred at a time; each file is stored as it arrives and
  the page's lines are written together, so an interrupted run loses at most one page's lines and never
  leaves a line naming a file the store lacks. Run it again and it carries on: a photo with a preview is
  counted as already stored and not asked for.
- **Failures** are counted by reason and the run goes on: `not on the server` (an asset deleted since the
  sync), `not an image a browser draws`, `too large`, `server error NNN`. Twenty server errors in a row
  stop the run.
- **A key without `asset.view`** stops the run at the first photo, with one line: `stopped: immich refused
  the key a preview (403): give the API key the asset.view permission as well as asset.read`. Exit 1.
- **`--dry-run`** counts the photo lines, the ones already stored, retracted or sealed, and how many it
  would fetch, with the time it would take. It asks the server nothing and writes nothing.
- **`--json`** prints the counts as one object.

### Tiers and crossings

A preview is at its photo line's tier, on its day, and crosses only where that photo line crosses: a
crossing package or shared page that carries the photo carries its preview and the file; one that does
not, because of the tier, a signature or `--kinds`, carries neither. On a record that seals, a tier 2 or
3 photo's preview is sealed in the store like every attachment of its tier.

### A preview you do not want

Retract its line (`logbook repair retract SEQ`, the line's number): the Day page stops drawing it, and the pass never fetches
it again. The file stays in the store, as every attachment does.

### What `status` and `doctor` say

Previews are counted apart from everything else, so "missing" means a file that should be here and is
not:

```
$ logbook import attachments status
  source           referenced  present  missing  lines
  immich previews       1,198    1,198        0  1,198
immich: 1,310 photo lines, the originals in Immich and never in this store; 1,198 with a preview here, 112 without one yet (`logbook import attachments immich-previews`)
attachments/: 1,198 files, 305,553,817 bytes (291.4 MiB)
```

An original in Immich is never missing: it was never this store's. A photo without a preview yet is not
broken: the pass has not fetched it. A preview line whose file is gone is, and it is the only one counted
under `missing`; the next run puts the file back when the server still serves the same bytes. `logbook
doctor` says the same in its `previews` line, and `doctor --attachments` lists such lines under `immich
previews`.

### On the schedule

The pass is not part of `sync --all`. On a home server, run it after the sync, on the machine that can
reach Immich, as often as you add photos: it costs nothing when every photo has its preview.
