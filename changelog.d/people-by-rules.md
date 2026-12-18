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
- `people merge --pair KEEP OTHER [--dry-run]` merges two people by hand with the lines `--apply` writes,
  for two people of one name that no evidence links; `people merge --propose` lists such groups as "same
  name only, merge by hand", and `--json` carries them under `same_name`.
- `doctor` names any person who carries an identifier of yours spelled another way, or your name
  (`owner-people`), by label and id; an address in `policy/owner.json` now counts as written too, so
  listing an old card's spelling there leaves that card out of `people`.
- The 06:00 close reads the people once: it places by `policy/review.json` when the file exists, keeps
  the review queue, the merge proposals and the priority ranking so `people review`, `people merge` and
  `people --priority` answer from them while the head and the day stand, and writes the Today page's
  line, `people: n placed by the rules, m for you`, to `state/people-today.json`.
