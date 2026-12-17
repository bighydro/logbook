### Added
- `promises --judge --engine endpoint` judges the candidates with your own model, the one `dream` uses
  ([judging with your cloud model](promises.md#judging-with-your-cloud-model)), under a new
  `promise_judge` entry of `policy/crossing.json` that you write by hand and the spending ceiling. A
  candidate from a line above the entry's `max_tier` is never sent; it is counted and left for the
  local judge. `--dry-run` prints the calls and the cost, `--ceiling USD` sets the run's ceiling.
  Once the entry is written, `--judge` uses your model by default; `--engine local` stays.
- `promises --judge --compare` judges the same candidates with both engines and prints where they
  disagree, as counts and proposal ids.

### Fixed
- `promises --judge` no longer judges requests: the judge's question is whether a sentence is a
  commitment, as the documentation always said.
