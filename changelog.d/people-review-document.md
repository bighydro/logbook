### Added
- `people review --export-review FILE` writes the queue as a CSV, one row per proposal with its stable
  pair id, to mark in Numbers or Excel at your own pace; `--apply-review FILE` applies the marked file
  in one go, `yes` accepting and `no` rejecting each pair matched by its id at the current head, never
  by number: a pair no longer in the queue is skipped and listed, and a malformed row stops the run
  with nothing written. `review person` takes the same two.
