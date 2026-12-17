### Added
- The labelling game: `logbook serve`'s `/videos/label` is `review video` for the television, one scene at
  a time, large, with three fields: where, when and who. Opened on a laptop through Tailscale Serve, it
  asks once for the laptop's tape folder and plays each scene from the file there (found by name and
  size; nothing uploaded). The machine's proposal stays hidden until you answer, then shows beside your
  answer. Answers wait in the browser while the connection is down, and the page says how many. → next,
  ← back, s skip, r play again. An answer is `review video`'s own line, and it can now say who was there:
  `attribution/v1` gains `who`, names you give, never a face's (RFC 0040, amendment of 16 December 2026).
