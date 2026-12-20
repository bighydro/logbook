### Fixed
- `rollup countries`, `nights`, `flights`, `places` and `people` no longer parse every line of the
  window: the stays come from the index and each reads only the kinds of line it quotes. `people drift`
  reads the kept reading of the people, so a second run reads the last weeks only. On a million
  synthetic lines: `rollup countries` 35 s to 7 s, `people drift` 21 s to 2 s. What they print is
  unchanged.
- The nearest airport within a radius over 100 km (the country of a night, a trip's city) is searched in
  the cells the radius reaches, not the whole table; the answer is the same.
- A stay's evidence is found without looking back by the record's longest span: one recording of
  months no longer makes every stay of a long record test months of evidence (on a real record of 2.1
  million points, 95 seconds of a reading). The counts are the same.
- A day of thousands of calendar-shaped events (a bulk upload seen by the Drive adapter) folds without
  normalising a title again for every pair; what is folded is the same.
