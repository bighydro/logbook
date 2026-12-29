### Changed
- `logbook serve --built` leaves half an hour between two rebuilds that only new lines ask for. With
  `sync --quick` every ten minutes and a page open, one rebuild followed the other without a pause. An
  act on a page, and the end of the 06:00 close, are still built for at once, and every page's footer
  says when it was built.
