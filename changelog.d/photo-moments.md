### Added
- `logbook derive descriptions moments`: a vision model on your own machine looks at a few photos of every
  moment you photographed, on every day of the record, and writes one note for each: what is in it, the visible
  things and the words it could read. It names nobody and guesses no place; who and where come from the record
  when it is read. Only new or changed moments run again, a note you retract stays away, and `--dry-run` says
  how much there is to do ([docs/describe.md](docs/describe.md#moments)).
- The dream reads those moments (dream-day/5) once the `dream` entry of `policy/crossing.json` says
  `"photo_moments": true`, and not before: the day's story can say what you ate, saw and did, and the photo
  of the day is chosen by what it shows. Describing old photos never makes old days be dreamed again.
