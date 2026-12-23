### Fixed

- `logbook dream` no longer sends a model every Google Drive event of a day. Each stay or move, and the
  events with no place, give the first twelve and the count of all, so a day on which a program edits
  thousands of files is small enough to send. What a draft records is unchanged, and no day is dreamed
  again for it.
- A model that refuses a request with HTTP 400 or 413 is reported with the request's size in tokens,
  estimated, so a day too long for the model says so.
