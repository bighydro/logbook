### Fixed
- `verify`, and the record check of `doctor` that ends a `sync`, no longer call a record damaged because
  a line was written while they read it. On a long record the reading takes minutes; a line another
  command appended meanwhile was reported as "logbook.json says seq=N, files say seq=N+1". The new
  lines are now checked with the others. A tail no writer comes to name, a fork and a line that does
  not verify are reported as before.
