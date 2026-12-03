### Added
- `logbook import attachments immich-previews [--since DAY] [--dry-run] [--json]`: one preview of each Immich
  photo whose pixels the record lacks, fetched from your own Immich server (`GET
  /api/assets/{id}/thumbnail?size=preview`, never the original; at most four a second, in resumable pages of
  100), stored in the attachment store under its SHA-256 and named by a `preview/v1` line beside the photo
  line (RFC 0049, draft), at the photo's tier and day. The photo line is never rewritten. The Day page's photo
  strips and photo review now draw those photos instead of their file names, still without opening a socket.
  The API key needs `asset.view` as well as `asset.read`; a 401 or 403 stops the run with one line naming it.
- A preview crosses only where its photo line crosses: at its tier, and in a crossing package or a shared
  page only beside the photo it shows.
- `import attachments status` and `logbook doctor` count Immich previews apart from originals: a row
  `immich previews`, and a line (a `previews` check in the doctor) saying how many Immich photos have a
  preview here, how many none yet, and how many a preview file that has gone; an original in Immich is never
  counted missing. `doctor --attachments` lists a missing preview under `immich previews`.

### Documentation
- A page for the Immich adapter (`docs/adapters/immich.md`): the key's permissions, previews, tiers and
  crossings, and what `status` and `doctor` say.
