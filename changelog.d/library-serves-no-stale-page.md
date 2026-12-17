### Fixed
- The Library server never answers with a built page rendered under other settings or another
  logbook version: such a page is rendered as it is asked for, and the server starts a build when the
  settings or logbook change, both when it starts and while it runs. A build written before pages
  named their settings is built anew.
