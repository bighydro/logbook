### Added
- The pages draw an iPhone's photos (HEIC) the record keeps, in every browser: a JPEG is made on this
  machine when the page asks for one, and the original and the record stay as they are. A Mac needs
  nothing installed; Windows and Linux take the new `photos` extra, and the Day page prints the line
  that adds it.

### Fixed
- A photo whose line was written before its file was kept is drawn once the file is in the record: an
  iPhone backup's after `logbook import attachments import-backup`, and a folder's after `logbook add
  <folder> --attachments` a second time.
- A photo is drawn as what its bytes are, so a JPEG an export named `.HEIC`, or a HEIC named `.jpg`, shows.
