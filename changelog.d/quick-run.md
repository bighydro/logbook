### Added
- `sync --install-schedule --quick` adds a run every ten minutes that reads the messages, the mail and the
  calendar alone (`imessage`, `beeper`, `telegram`, `mail`, `gmail`, `gcal`), so what happens is in the
  record soon after it does and not up to six hours later. `doctor` warns when it, or one of its sources,
  is an hour behind.

### Fixed
- A scheduled run no longer holds the record while it waits on a source's server: it takes the writer lock
  for each batch alone, so a long photo walk keeps neither another sync nor a signature waiting. One run at a
  time reads a source.
