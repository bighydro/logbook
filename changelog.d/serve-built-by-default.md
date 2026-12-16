### Changed
- `logbook serve` answers from the pages built ahead by default (15 s limit); `--live` renders every page
  as it is asked for, and `--built` is still accepted. The server's rebuild renders in processes of its
  own, never in the server's. Today, `/today` and a Day are read in a slot of their own, never behind
  the doors that read the whole record. A built page's footer says when it was built as it is served,
  with the day once it is another day, and when the record changed after the build.
