### Added
- A ceiling on what a model may cost ([what a model may cost](spend.md)): every command that calls the
  model (`dream` in all its forms, `transcript synthesize`, `people ask`, serve's *Dream the day so far*)
  runs under `ceiling_usd` of `policy/spend.json` or `--ceiling USD`, priced from the file's `prices`
  table. A run with no ceiling, or a model with no price, sends nothing. At the ceiling a run stops,
  keeps what it did, prints what is left and the command that goes on, and exits 3.
- An optional 7-day ceiling beside it, `ceiling_7_days_usd`, counted from what the runs spent: a run
  that finds it reached refuses, a call that would pass it is held as at the run's ceiling.
- One count line per run in `state/spend.jsonl` (calls, tokens, estimated cost, by command, and why a
  run was refused), never in the chain; `doctor` shows the spend of the last 7 and 30 days and the
  models the runs use, and warns in plain words when no ceiling or no price is set; Today shows one
  line when the morning's dream was refused or stopped.

### Changed
- `--dry-run` on `dream` and `transcript synthesize` now sends nothing: it prints the calls the run
  would make and their estimated tokens and cost. What it did before (ask the model, write nothing) is
  `--no-write`.
