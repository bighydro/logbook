### Changed
- The People reading kept beside the index (`people.read_whole`) is brought forward when a sync brings
  lines of days already read (a phone backup, a late import): those lines are read on their own and the
  days together from three days before the earliest of them, instead of the whole record. A line before
  the record's first day, a correction, a resolution or a retraction still reads the whole record.
