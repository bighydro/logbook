# ADR 0027 — People are placed by rules the owner writes

Status: accepted · 2026-12-22 · the owner's decision of 18 December 2026 ("yes lets do it like this"), and of 22 December 2026 that the 06:00 close places by the rules without asking each time; builds on ADR 0013 (readers write nothing), RFC 0006 (`resolution/v1`) and RFC 0037 (`entity-review/v1`); changes no line, no profile, no envelope, no SPEC

**Context.** `people review` proposes each observed person not yet placed against the canonical people
it could be, and every proposal waits for the owner: "nothing is promoted on its own". On a real record
that is about nine hundred proposals, most of them plain: the same name spelled the same way, or a
newsletter's sender read as a person because a name was shown with its address. A queue that long is
not read, and the people stay unplaced. The owner sorted one such queue by hand and found three kinds:
pairs any reader would accept, pairs any reader would reject, and a few dozen that needed him.

**Decision.**

1. The owner writes the plain cases down once, in `policy/review.json` (the record's policy, never a
   constant in the code), as rule classes switched on: `yes` (`same-name`, `surname-first`,
   `middle-name`, `email-spells-name`) and `no` (`owner`, `service-sender`, `name-for-many`,
   `role-mailbox`, `address-for-several`), with the words the address classes use. A record without the
   file is decided by the defaults; the first `--auto` that writes writes the file, so the owner sees
   what decided.
2. `people review --auto` decides the queue by the file and writes exactly what `--accept` and
   `--reject` write: the alias lines of RFC 0006 for a yes, one `entity-review/v1` line for a no. No new
   kind of line: a line the rules wrote is the owner's line, and the owner retracts it as any other. Its
   `extra.rule` names the rule (amended below), which the owner's own say has not.
3. A no outranks a yes. An observed person a yes would place with two people is the owner's. A proposal
   that would mint a new person (a Google contact) is always the owner's. Everything else is the
   owner's.
4. `--dry-run` prints the counts per rule and per decision and writes nothing, so the owner can read
   what a run would do before it does it.
5. The daily close (06:00) reads the queue once and keeps it under `state/` with the merge proposals and
   the priority ranking, so the three commands answer in seconds. When `policy/review.json` exists, the
   close also runs the rules, writing what `--auto` writes: the file is there because the owner ran
   `--auto` once (or wrote it), and its presence is the owner's yes to the close placing by it. Without the
   file the close writes nothing. Either way it leaves one line for the owner's day page,
   `people: n placed by the rules, m for you` (`n would be placed` before the file exists). Deleting the
   file stops it.

**Consequences.** "Nothing is promoted on its own" still holds: the rules are the owner's, written by the
owner, run by the owner. The review's name evidence now compares the transliterated spelling too
(`Müller` is `Mueller`), and so does `people merge`. The observed table leaves out the owner's addresses
case aside and numbers as E.164, and is read again when `policy/owner.json` changes. No reader of SPEC
§3.2 changes: the owner's identities stay as SPEC 3.2.2 says, refs compared as written; a person named
with the owner's name and no identifier of the owner's is named by `doctor`, not left out, since
leaving out by name is a SPEC change.

**Amended the same day** (the brief's items 6 to 9). Service senders, group chats and bots are not
proposed as people: a reading, never a line, which the `service-sender` class switches. A plus-alias of
the owner's address is the owner's where a case variant already was (the observed table), and nowhere
else. Every line a rule, `--create-above`, a merge or a review wrote is undone by one retraction, `people
detach`, and a pair whose accepted line was retracted is never accepted by a rule again: what the owner
took back stays theirs to decide. Birthdays from the owner's contacts and names for the nameless are
restatements of a person's own resolution line (RFC 0006 rule 4), and an organisation made by `people tidy
--move` is a `company` resolution: no profile changes.

**Amended 22 December 2026** (a review before the merge, on invented people). The rules decided three things
they could not know, and nothing told their lines from the owner's. So: a yes that a name shown contradicts
is the owner's (`other-name`). `name-for-many` and `address-for-several` count the names an address was
shown with, not everybody it could spell or every entry of one person, since a wrong no hides the right
person for good. A line a rule wrote names the rule in `extra.rule`, a free field of both profiles, so
`people review --undo-auto --since DAY` retracts what the rules wrote and nothing of the owner's. `people
detach` takes back a no as well, and a pair taken back either way is never decided by a rule again.
