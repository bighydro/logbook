### Fixed
- An index another writer holds (`database is locked`: a rebuild or a new index being written) is no
  longer taken for a file SQLite cannot read: it is never discarded from under its writer, and a
  reader gets the error as it is. The Library's rebuild that meets it says so and tries again 30 s
  later, instead of failing until a page asks again.
- A line appended while another process writes the index (a rebuild under way) no longer deletes the
  index from under it, which lost that rebuild and made the next reader start again from the first
  line; the line is appended and the index left for its writer. `serve mcp` reads an index a live
  writer has not brought forward yet as it stands, as every other reader does, instead of rebuilding
  it from the files.
