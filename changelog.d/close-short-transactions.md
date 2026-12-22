### Fixed
- The 06:00 close no longer holds the index for hours. The index is built in batches of 5,000 lines or
  5 seconds, each its own transaction; a command that finds it a few lines behind adds those lines
  instead of building it again from the first; an append that finds it behind leaves it for the next
  reader instead of deleting it. Every connection waits up to 60 s for another's lock, and an append whose
  index stays held keeps its line and succeeds instead of failing with `database is locked`; so do a
  sync's checkpoint and `repair tail`.
- An index built while other commands append never says it is current when it misses a line, a sync whose
  index another command built again lets no line in twice, and a reader finishes an index barely begun
  instead of reading it as if it were the record.
- `backup` verifies while the close, or any other command, appends: the snapshot is the record at the
  seq `logbook.json` named when the copy began, the lines appended meanwhile cut from the copy.

### Added
- The close is timed stage by stage: a line at each stage's start and end (time, seq, lines appended),
  and `state/close.json`. `doctor` warns, naming the stage, when a close has run longer than 60 minutes.
- SIGTERM stops the close cleanly, inside a source's sync and between two days of the dream too: the batch
  in hand is committed, where it stopped is recorded, it exits 143, and the next close goes on from there.
- One builder of the index at a time, visibly: `index.lock` names the command and its start, and a second
  one says `waiting for <command>, running since <time>`, or exits with that sentence under `--no-wait`.
  A second writer of the record says the same.
