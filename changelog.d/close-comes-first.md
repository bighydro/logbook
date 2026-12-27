### Changed
- The Library's build no longer runs beside the 06:00 close. While a close runs, the server (`serve --built`)
  begins no build, and one under way stops, keeps the pages it made and goes on when the close has ended. The
  close leaves the pages to such a server instead of building them itself, and the server builds them
  once after it, before anyone opens a page. The old pages are answered meanwhile.
