### Fixed
- `people --priority` without `--year` ends its window today when a line is dated ahead of it: one line
  dated in 2612 had put the window in 2611 to 2612, where nobody is.

### Added
- `people review --auto [--dry-run]` accepts and rejects the review queue by the rule classes of
  `policy/review.json`, writing exactly what `--accept` and `--reject` write; what no rule decides stays
  for you. `--dry-run` prints the counts per rule and per decision (ADR 0027).
- The review's and `people merge`'s same-name evidence compares the transliterated spelling too:
  `Joergen Mueller` is `Jørgen Müller`.
- The review leaves out your own addresses case aside and your numbers as E.164, and reads again when
  `policy/owner.json` changes.
- `people merge --pair KEEP OTHER [--dry-run]` merges two people by hand with the lines `--apply` writes,
  for two people of one name that no evidence links; `people merge --propose` lists such groups as "same
  name only, merge by hand", and `--json` carries them under `same_name`.
- `doctor` names any person who carries an identifier of yours spelled another way, or your name
  (`owner-people`), by label and id; an address in `policy/owner.json` now counts as written too, so
  listing an old card's spelling there leaves that card out of `people`.
- The 06:00 close reads the people once: it places by `policy/review.json` when the file exists, keeps
  the review queue, the merge proposals and the priority ranking so `people review`, `people merge` and
  `people --priority` answer from them while the head and the day stand, and writes the Today page's
  line, `people: n placed by the rules, m for you`, to `state/people-today.json`.
- `people review --auto` has a yes class more, `work-address` (an address spelling the person's first name
  at a domain where they have another), and its `service-sender` class knows `notify`, `invite`, `jira`,
  `reply+…` and the relay and invitation services' domains. A middle name, `Surname, First`, an address
  that spells a name and a work address are evidence in the queue, so those pairs are proposed at all.
- Service senders and newsletters, group chats and bots are no longer proposed as people: they are
  counted as organisations, groups and agents (`not people, never proposed`). An owner's plus-alias is
  the owner's and never observed.
- `people review --create-above DAYS --since YEAR [--dry-run]` makes a person of each often-seen, named
  identifier nobody is proposed for, with a random sample of twenty to check; `--from-google` writes the
  birthdays your Google contacts hold, with anything that writes.
- `people detach IDENTIFIER [--from NAME]`, one retraction that undoes a placement or an alias; no rule
  accepts a detached pair again.
- `people tidy [--dry-run] [--move ID...] [--name]` lists what looks like an organisation, a boat or a
  place, the people named only by their id and those holding one of your identifiers; `--move` makes an
  organisation of one, `--name` names the nameless.
- The rules leave a doubt to you: an address that fits a person while a name shown with it is somebody
  else's (`other-name`) is not placed, and an address is refused as shared only when it was shown with
  several people's names, never because a relative's name would spell the same.
- Every line a rule writes names the rule (`extra.rule`), and `people review --undo-auto --since DAY
  [--dry-run]` takes back what the rules wrote since that day, one retraction each; what you decided
  yourself stands. `people detach` takes back a refusal too.
