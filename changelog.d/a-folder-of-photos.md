### Added
- `logbook add <folder>` reads a plain folder of photos and videos, with no account and no export: one
  `photo/v1` line per file, timed and placed by what the camera wrote inside it, and `--attachments`
  keeps a copy the Day page can draw ([docs/adapters/photo-folder.md](docs/adapters/photo-folder.md)).
  A folder that holds other files too is read with `logbook add photo-folder <folder>`.
