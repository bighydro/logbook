### Fixed
- `logbook dream --catch-up`, the 06:00 close's second step, no longer reads every message and mail of the
  record again for each week it compares: the promises open on the week's Sunday come from the reading
  kept beside the index, brought forward by the new lines. On a synthetic million lines a week that has not
  changed takes 3 s instead of 45 s. What a week's draft reads is the same.
