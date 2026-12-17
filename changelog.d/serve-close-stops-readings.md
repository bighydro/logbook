### Fixed
- `serve` stops the pages it is reading when it closes, at once rather than at the limit, and their
  requests leave without an answer, so a closed server logs nothing more.
- A closing `serve` answers nothing after the close, not even a redirect, a built page or a reading
  that ended just then, and writes nothing: a form that arrives as it closes is refused unread, and one
  already being written is finished before the close ends, never answered. No access line is logged
  after the close.
- A closing `serve` shuts every connection still open, so one kept alive between requests or still
  sending a form ends at the close instead of at the 60 s idle limit.
