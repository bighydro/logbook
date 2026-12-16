### Added
- `videos infer` finds a tape's intro cards (a few seconds of flat colour with the year and the place),
  cuts the tape into recordings at them, and proposes the card's year and its place as written; a year
  said in the recording's first 30 seconds, in English or German, digits or words, is second evidence,
  and when the two disagree the card is proposed and both are shown. One small still per card is kept
  (tier 2). RFC 0040's amendment of 2026-12-16; the rules are `video-rules/2`.
- `logbook videos index [--json]`: every recording of every tape, oldest first, its date and place marked
  confirmed or proposed; the recordings with no date last, by tape.

### Changed
- `review video --place N NAME` takes a name that is in neither `places.json` nor `assets.json` as a
  `written` place, with no coordinate, where it refused it before.
