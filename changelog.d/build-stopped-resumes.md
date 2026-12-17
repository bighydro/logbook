### Fixed
- A build of the Library that does not end no longer looks like no build: `/gear/build` says how far
  it got (*Being built since 09:15: 150 of 300 pages so far*, or *stopped at …* once its process is
  gone), and the next build goes on from the pages it wrote instead of building every page again.
  A build's worker processes that do not leave when it is done are stopped after 30 s, so the build
  lock and its last write never wait on them. The server's log says when a build began, how far it is
  every 50 pages, and when it ended.
- A build that goes on from one that stopped never keeps a page an older build wrote under other
  settings or another logbook version: every page carries the stamp it was rendered under, and one of
  another stamp is rendered again. A year's page the stopped build had not reached names every year.
