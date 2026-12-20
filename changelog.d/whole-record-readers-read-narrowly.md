### Fixed
- `rollup countries`, `nights`, `flights`, `places` and `people` no longer parse every line of the
  window: the stays come from the index and each reads only the kinds of line it quotes. `people drift`
  reads the kept reading of the people, so a second run reads the last weeks only. On a million
  synthetic lines: `rollup countries` 35 s to 7 s, `people drift` 21 s to 2 s. What they print is
  unchanged.
