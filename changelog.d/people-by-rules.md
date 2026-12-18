### Fixed
- `people --priority` without `--year` ends its window today when a line is dated ahead of it: one line
  dated in 2612 had put the window in 2611 to 2612, where nobody is.

### Added
- `people review --auto [--dry-run]` accepts and rejects the review queue by the rule classes of
  `policy/review.json`, writing exactly what `--accept` and `--reject` write; what no rule decides stays
  for you. `--dry-run` prints the counts per rule and per decision (ADR 0027).
- The review's and `people merge`'s same-name evidence compares the transliterated spelling too:
  `Joergen Mueller` is `Jørgen Müller`.
- The review leaves out your own addresses case aside and your numbers as E.164, and reads again when
  `policy/owner.json` changes.
