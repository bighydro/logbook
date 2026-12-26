### Changed
- `logbook verify`, and `logbook doctor`, which the 06:00 close ends with, work out each line's hash in about a
  third of the time: on a synthetic million lines verifying the record takes 50 s instead of 70 s. Every
  line is still checked, and the canonical text and the hash rule (SPEC §3) are the same.
