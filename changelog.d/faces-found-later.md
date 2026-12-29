### Added
- `logbook import attachments immich-faces` asks your Immich who is in each photo now, and writes what
  differs from the record as one `faces/v1` line a day (RFC 0052, draft): person ids, never names. Immich
  finds faces after a photo is synced and merges people later, and the record never learned it. A person's
  page, a stay's company, the trips and the photo review read the faces of now; the photo lines are never
  rewritten. `--dry-run` writes nothing, and the key needs `asset.read` alone.
