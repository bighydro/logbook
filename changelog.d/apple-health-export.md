### Added
- `logbook add export.zip` reads what the iPhone's Health app gives under *Export All Health Data*, without
  a backup: steps, distance, energy, heart rate, weight, sleep and workouts as `health-sample/v1` lines. A
  sample a backup brought already is left out, and the other way round
  ([docs/adapters/health.md](docs/adapters/health.md)).

### Fixed
- Checking an export against what the record holds asks the index by key and no longer walks every line
  for each batch: 60,000 samples against a record of 160,000 lines take seconds.
