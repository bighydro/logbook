### Fixed
- `serve` stops the pages it is reading when it closes, at once rather than at the limit, and their
  requests leave without an answer, so a closed server logs nothing more.
