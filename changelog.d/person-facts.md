### Added
- `people facts NAME`: first and last name, birthday, company, role and city, each with where it comes from; your
  own word always wins (`person-fact/v1`, RFC 0053, draft).
- `people facts --from-contacts FILE.vcf [--dry-run]` reads them from an address book's export, for people the
  record already names; `--undo BATCH` takes a file or an answer back.
- `people facts --from-linkedin Connections.csv` reads names, company and position of the people whose LinkedIn
  profile the record has placed.
- `people questions`: at most five at a time, where the sources disagree or a last name is missing, each saying
  what the answer opens.
