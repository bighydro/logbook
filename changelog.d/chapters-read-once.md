### Fixed
- Life's page of suggested chapters no longer walks the whole record again for every trip, and reads only
  the kinds of line a chapter is cut from: on a synthetic million lines it takes 19 s instead of 117 s, and
  shows the same. It was most of a Library build, so every build after a sync is shorter by it. A list of trips
  over many years gains the same way.

### Added
- The Library build in the server's log and in the 06:00 close names the kinds of page that took longest,
  and `logbook dream --catch-up` says how long each of its steps took.
