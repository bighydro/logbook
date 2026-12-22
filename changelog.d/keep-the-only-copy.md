### Fixed
- `add` no longer says an input can be deleted when the record names photos or files in it and holds no
  copy of them (a Google Photos export, a mailbox read without `--attachments`): it says to keep it.
  `import inbox clean --delete` keeps such an input too, and one imported by an earlier version until it
  is imported again; `--to DIR` still moves it.
- `add` on an export that needs the `stream` extra prints the line that adds it to this install (pipx, uv,
  a clone), not a `pip install` that a pipx install does not see.
