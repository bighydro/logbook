### Fixed
- An index another writer holds (`database is locked`: a rebuild or a new index being written) is no
  longer taken for a file SQLite cannot read: it is never discarded from under its writer, and a
  reader gets the error as it is. The Library's rebuild that meets it says so and tries again 30 s
  later, instead of failing until a page asks again.
- The index is never deleted while another connection holds it. `migrate`, `seal --all`, the reseal
  after a recipient is added and `key init` wait for that writer, then delete it. A writer that finds
  the index stale looks at it again and deletes it under one lock, so a rebuild that starts in
  between waits for it instead of being lost.
- A rebuild waits for another writer of the index (SQLite's 5 s wait) before it reads `logbook.json`,
  and looks again once it has waited: an index that writer made current is read, not built again
  from the first line. `serve mcp` reads an index a live writer has not brought forward yet as it
  stands, as every other reader does.
- A line appended while another connection briefly writes the index (an append in another process,
  an index being added) waits for it and extends the index, instead of leaving it behind for the
  next reader to rebuild. A rebuild that takes longer than that wait is still left to finish
  without the new line, and the next reader then builds the index again.
