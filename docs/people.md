# People

`logbook people [--year YYYY] [--json]` is everyone the record knows and what it knows of each;
`logbook people <name-or-ref> [--year YYYY] [--json]` is one of them on one page, with the timeline
of the days you spent together. Both are readers (ADR 0013): derived from the record at its head,
every time, and never written. The owner is never listed: the record is yours, and you are not
your own company. `people merge` finds the same person named twice, `people review` finds the people
the sources saw that the record has not placed, and `people --priority` ranks everyone by a plain
score; each writes only when you say so, and only through the record's own lines. `people drift`
answers "who did I use to see and have drifted from?" and `people nearby` "who is where I am about
to go?", from the record, with the evidence, by rules alone; neither writes anything.

```bash
logbook people                          # everyone with evidence in the record, most days together first
logbook people --year 2026              # one year
logbook people --json                   # the report as one JSON object
logbook people "Ola Nordmann"           # a label; a unique first or last name does too: `people Ola`
logbook people ola@example.org          # an address the resolution lines know
logbook people +447700900001            # a phone number
logbook people provider_id:immich:f_01  # any ref as kind:value; the entity id works too
logbook people --priority               # everyone heard in the last year, ranked, with the score
logbook people review                   # who the sources saw that the record has not placed
logbook people detach liv@example.org   # one line that undoes a placement or an alias
logbook people tidy --dry-run           # what looks like an organisation, a boat or a place
logbook people drift                    # many days together once, no real contact for a year
logbook people nearby Bergen            # who has been seen within 50 km of Bergen
logbook people nearby --days 2026-12-19 2026-12-23   # who is where you have planned to be
```

## Who is a person

A person is an entity the record's resolution lines mint (RFC 0006, `entity.type` `person`): a
contacts import, a `logbook add` of a name for an address, an alias that reaches one. The label of
the first standing line is the name; every ref that resolves to the entity is one of theirs. Nobody
the record has not named appears here: an attendee with a display name and no resolution line is
in `rollup people` under `unresolved`, not in `people`. A person with no evidence in the window is
not listed by `people`; `person` still prints their page and says there is no contact.

The owner is `owner_id` and `owner_emails` in `logbook.json`, every resolution that names those,
and the names, addresses and numbers of `policy/owner.json`, as the with module reads them
(`present.owner_of`). A ref of the owner's counts for nobody. An address in `policy/owner.json` counts
both as written and case aside; refs are otherwise compared as the lines write them (SPEC 3.2.2), so an
old card of yours that spells your address or number another way is a person until you list that
spelling. `logbook doctor` names every such person (`owner-people`: a ref that is yours with the case,
the spaces of a number or a handle's service aside, or a label that is your name) by label and id, never
the identifier, so you can add it as their line writes it; the review leaves such identifiers out of the
observed people already, and its `owner` rule says no to any that comes through.

An agent is never a person, whatever it is called ([your own agents](adapters/agents.md)): a line
of a conversation with one of the owner's bots (`extra.counterpart` of kind `agent`), whoever wrote
it, and a transcript's participant marked `machine` (the assistant of a Claude Code session) count
for nobody in `people`, `person`, `rollup people`, the company of a stay, drift and review, which
never observes one and never proposes one, even a bot named after someone the record knows.

## What is known

```
11 people · 2026-06-01 – 2026-06-21 · tier 2
  Ola Nordmann  messages 5 · calendar 1 · transcripts 1 · 3 days · 2 nights · last real contact 2026-06-16 (meeting) · birthday 1985-03-12 · Office, aboard Solvind, 47.3769,8.5417 (Zürich)
  Liv Berg      calendar 1 · 1 day · last real contact 2026-06-09 (meeting) · Office
  Eva Nordmann  calls 1 · last real contact 2026-06-17 (call)
  Jonas Weber   calendar 1
```

One row per person, most days together first, then the latest contact, then the name. The head
names the window and the **tier** of the report: the highest tier of any evidence it rests on
(SPEC §4). A person's own tier is the highest tier of the lines that put them there, the resolution
lines that name them included, so it is 2 in practice and 3 when a transcript was written at 3.

- **Channels**, each with how many lines, the first and last local day, the highest tier among
  them and, under `--json`, the id of the last line:
    - `messages`: a `message/v1` (RFC 0008) they sent, by `sender`; and one you sent in a
      **direct** chat with them. Your line in a direct chat goes to the one person who wrote in
      that chat; in a chat only you wrote in, to the person the chat's id names (a WhatsApp JID
      `447700900001@s.whatsapp.net` is the phone number; iMessage names a direct chat by the
      address). Your lines in a group name nobody.
    - `calls`: a `call/v1` (RFC 0012) whose `counterparty` they are, answered or not.
    - `mail`: a `mail/v1` (RFC 0015) from them, or to them (`to`, `cc`, `bcc`), by address.
    - `calendar`: an `event/v1` (RFC 0009) they attend and did not decline, timed or all-day,
      wherever it was held.
    - `transcripts`: a `transcript/v1` (RFC 0004) they are a participant of, by email, phone or
      provider id, else by the spoken name when the record labels exactly one person by it; or one
      in which a voice you named is theirs, the far end of a call included, adding `spoke_s`, the
      seconds they spoke ([who they are](speakers.md#who-they-are)). A person you bound a voice to
      and would not name is never a row: the head says `and 1 unnamed`, and how many voices are not
      yet named, `review speakers`; `--json` carries `unnamed` and `not_yet_named`.
    - `faces`: a `photo/v1` (RFC 0002) with their face tagged, through the library's person id
      (`provider_id`, `<library>:<id>`).
- **First and last contact**: the earliest and latest day over every channel and every day
  together.
- **Days together**: the confirmed set of the with module (`present`, the rules of
  `trips` and `rollup people`): an attendee of a timed calendar entry held at one of your stays, a
  speaker of a recording made inside it, a note written there that says "with <name>". Someone
  who was only on a call was not there ([the Day](day.md)): a contact, and no day together. The day is
  the evidence line's own. A tagged face and an all-day entry's attendee are proposals, not a day
  together. `logbook with DAY NAME [--at HH:MM]` writes that note for you when no source saw them:
  one line per person, `with <name>`, at the clock you give (noon without one), so the stay it falls
  in counts the day ([the acts](acts.md)).
- **Nights under one roof**: the nights whose overnight stay the person was confirmed at on that
  day — the night at anchor after the note says you grilled with them, the night of the dinner in
  the hotel.
- **Places**: where the days together were, by days there, most first: the stay's named place,
  `aboard <asset>`, or the coordinates with `near <place>, x km` or the city of the nearest large
  airport, as the rollups label an unnamed place.
- **Birthday**: when a standing resolution line of one of their refs carries one under
  `payload.extra.birthday`, as `YYYY-MM-DD` or `--MM-DD` (a year unknown), printed as stored.
  `people review --from-google` writes it there from your Google contacts ([birthdays](#names-from-google-contacts)).
- **Last real contact**: the latest of a message (either way), an answered call, or a day
  together, with how (`message`, `call`, `meeting`; on one day a meeting is named first). A mail is
  a channel and never a real contact: a newsletter is a mail too, and the record cannot tell it from
  a letter. A missed call, a tagged face and an all-day entry are not one either.

## What is known of a person

`logbook people facts NAME` is one person, field by field, each with where it comes from: first and last
name, nickname, birthday, company, role, city and first meeting ([RFC 0053](https://github.com/bighydro/logbook/blob/main/rfcs/0053-person-fact-v1.md)).
A field nobody has said is `not known`; nothing is guessed.

```
Kari Nordmann
  first name    Kari  (your contacts, 2026-07-01)
  last name     Nordmann  (your contacts, 2026-07-01)
  nickname      not known
  birthday      12 March  (you, 2026-07-02)
  company       Nordmann Verft  (your contacts, 2026-07-01); your calendar says Fjordkiosk
```

**Which source wins.** Your own word, always. Then what the person says of themselves, then your
contacts, then a LinkedIn profile they keep, then your calendar; within one source the newest. For company,
role and city the profile goes before your contacts, which nobody brings up to date. What loses is kept beside it. 1 January is
what services write when they know no birthday, so from anybody but you it counts as not known.

**From your contacts.** Export your address book as a `.vcf` file and read it:

```bash
logbook people facts --from-contacts contacts.vcf --dry-run   # counts, no names; nothing written
logbook people facts --from-contacts contacts.vcf             # one line per fact, each naming its batch
logbook people facts --undo contacts-8f1c00000000             # take the whole file back
```

A card counts for a person when its addresses and numbers belong to exactly one person the record names.
A card of nobody, or of two people, is counted and left alone; no person is made or joined here.

**From LinkedIn.** `logbook people facts --from-linkedin Connections.csv [--dry-run]` reads first name, last
name, company and position the same way, of the people whose LinkedIn profile you have joined to them (`people
review`); a name alone joins nobody.

**The questions.** `logbook people questions` asks at most five at a time, one per person, whoever you
heard from last first: where two sources disagree, where a birthday looks like a placeholder, where a last
name is missing, and where you wished somebody a happy birthday around the same day in two years or more
and the record holds another day or none. Each says what the answer opens. Then it ends.

```bash
logbook people questions                                # what is left of today's round
logbook people questions --yes 3f0c9a1d2b7e             # as it suggests
logbook people questions --say 3f0c9a1d2b7e "12 March"  # in your words
logbook people questions --dont-know 3f0c9a1d2b7e       # left open, and not asked again
```

**In the Library** the same round is the page `/people/questions`, a link on People: one question at a time,
with Yes, a field for your own words, Don't know, and Undo after an answer. The round is the day's: the 06:00
close reads it ahead, and when it is answered nothing new is asked until the next day. What is known of a
person stands on their own page, each with where it comes from, and a birthday you confirmed comes up in This
week and on the Day as any other. None of it is on an exported site.

An answer is your word. The values it rules out are written as your `not`, so the next import cannot bring
them back. Every answer prints the batch that takes it back. There is no score. A fact crosses to nobody
unless `--kinds person-fact` names it. The wishes are found through the search table, so a sealed record,
which has none, asks nothing from them.

## The person page

```
Ola Nordmann  (ola@example.org, +4790000001) · tier 2
  birthday 1985-03-12
  first contact 2026-06-09 · last 2026-06-16 · last real contact 2026-06-16 (meeting)
  channels  messages 5 (2026-06-09 – 2026-06-14) · calendar 1 (2026-06-16) · transcripts 1 (2026-06-11)
  3 days together · 2 nights under one roof
  places  Office (1 day), aboard Solvind (1 day), 47.3769,8.5417 (Zürich) (1 day)
  shared days
    2026-06-16  47.3769,8.5417 (Zürich) · attendee of Dinner · night
    2026-06-13  aboard solvind · note says with Ola Nordmann · night
    2026-06-11  Office · spoke in Boat plans
```

The same numbers, then every shared day, most recent first: where, what put them there (the with
module's reasons), and `night` when that night was spent under one roof. Under `--json` each shared
day carries the stay's id, its sources and the ids of its evidence lines.

`<name-or-ref>` is tried as a ref first — `kind:value`, an address, a `+` number — then as an
entity id, then as a label (case aside), then as a word of a label: `Ola` finds Ola Nordmann when
no one else is an Ola; `Nordmann` with three Nordmanns names several and is refused, as is a name
nobody has, and the owner's own. Exit status 2 with the reason on stderr.

## The friendship book

`/people/ID/book` in the Library is one person's years with you, a chapter a year, the latest first.
The person's page links to it ("Your years together, as a book"). Each chapter holds, through the page's
tier gate:

- the moments of their thread that begin in that year: the days together (a stay away as one span,
  with where), and the mail, messages, calls and recordings between you, each opening its Day;
- the photos of your days together, each a thumbnail linked to its line;
- the promises still open between you that were said that year, both ways, in pencil (a rule read them);
- the gifts you gave and were given that year (`logbook add gift`), in ink.

What a model drafted about them is pencil, above the chapters. The book grows as the record does: a
new year is a new chapter and the earlier ones stay. It is yours alone: an exported site has no book and
no link to one, and nothing in it is sent. A promise whose line names them only in its words, with no
resolution binding it to them, is in nobody's book.

## The same person twice

A record gets its people by several roads: the phone's address book mints an entity per card
(`ios-contacts`), a Takeout export mints one per card it cannot match (`google-takeout-contacts`),
and you name a calendar attendee, a mail sender or a transcript speaker by hand. The same person
can end up as two or three entities, each with its own refs, each a row of `people`.
`logbook people merge` finds them, shows why, and merges only when you say so.

```bash
logbook people merge                          # the proposals, with the evidence; nothing written
logbook people merge --json
logbook people merge --apply 5891928aa5523867 2f79068fab4863c9   # merge these, by the ids printed
logbook people merge --export-review review.csv                  # one row per secondary, to mark
logbook people merge --apply-review review.csv                   # merge the rows marked yes
```

```
4 proposals · 9 people named twice or more · tier 2
  5891928aa5523867  Kari Nordmann ← Kari
    phone +447700900101: +447700900101 (ios-contacts, seq 3) · 447700900101@s.whatsapp.net (manual, seq 6)
  2f79068fab4863c9  Per Hansen ← Per Hansen, Per Hansen
    email per.hansen@example.org: per.hansen@example.org (google-takeout-contacts, seq 7) · Per.Hansen@example.org (manual, seq 9)
    phone +447700900102: +447700900102 (google-takeout-contacts, seq 8) · 07700900102 (ios-contacts, seq 10)
  298bc7a7705e8fbc  Liv Berg ← Berg, Liv
    name Liv Berg ~ Berg, Liv · both on mail
nothing merged: `people merge --apply ID...`, or `--export-review FILE`, mark, `--apply-review`
```

Every person entity the resolution lines name, never you, is a candidate, with every ref that
resolves to it through the alias walk. Two candidates are one person when:

- **a phone meets**: a ref of each spells the same E.164 number — a `phone` ref as written, a
  number entered without a country code read with `LOGBOOK_DIAL_PREFIX` (as the adapters read
  it), or a WhatsApp JID handle (`447700900001@s.whatsapp.net`);
- **an email meets**: an `email` ref of each, or a `handle` that is an address, is the same
  address, case aside;
- **the names are one name and they share a channel**: the labels have the same words in any
  order, case, accents and punctuation aside (`Nordmann, Kari` is `Kari Nordmann`), or one spells
  a first name by its initial (`K. Nordmann`); both with two words at least — a first name alone
  names anyone — and never a word one letter off (`Anna` and `Anne` are two people); and both are
  heard on one of the channels above (both through mail, both in transcripts). A name alone is
  never enough.

A ref resolves to one entity only, so a number never meets itself: what meets is two spellings of
one identifier, which is what a second import leaves behind. Matches join (a number between A and
B and an address between B and C is one proposal of three). The **primary** is the candidate with
the most refs, then the most lines heard, then the one minted first; the others are secondary. A
proposal's id is a digest of its entity ids, the same on every run until something changes.

**Applying** writes alias lines and nothing else (RFC 0006, `alias_of`): for each ref of a
secondary whose own line names it, one `resolution/v1` line, `source` `manual`, `method` `owner`,
saying the ref is an alias of the primary's ref (a phone before an address). The ref, and every
ref already aliased to it (a WhatsApp linked-device id that `whatsapp-contacts` pointed at the
number), then resolve to the primary through the ordinary walk, which `people`, `person`, the with
module and every other reader take; a chain that would run past the walk's four hops gets a line
of its own. The line `supersedes` the line it replaces and carries both as `evidence`, the
primary's label, the head the proposal was read against (`logbook_head`), and under `extra` the
proposal id, the two entities and what matched. Nothing is retracted and no raw line is touched:
retract the alias line and the two are two again. `--apply` checks every id before writing the
first line; an id that is no proposal exits 2 and writes nothing. Under `--json`, `--apply`
prints the lines it wrote.

**By hand.** Two people of one name that no evidence links (two cards, no number or address in
common, never heard on one channel) are never a proposal: a name alone is never enough. `people merge`
lists them after the proposals, as groups of the same name only, each person by id and refs, and you
merge them when you know they are one:

```bash
logbook people merge --propose                                   # the proposals, then the same-name groups
logbook people merge --pair 019c…0255 019c…0256 --dry-run        # what it would write; nothing written
logbook people merge --pair 019c…0255 019c…0256                  # the second becomes the first
```

```
1 group of the same name only, merge by hand: `people merge --pair KEEP OTHER [--dry-run]`
  Nina Berg: 019c…0255 (phone:+447700900155) · 019c…0256 (phone:+447700900156)
```

A group is two people or more whose labels are the same words in the same order, case, accents and
umlaut spelling aside, two words at least, not all held by one proposal. `--pair KEEP OTHER` writes the
lines `--apply` writes for a secondary: OTHER's refs aliased to KEEP's, `extra.matched` saying
`by hand`, the proposal id the digest of the two ids. An id is the entity id as listed, or its start
when that names one person. Nobody, the owner, or one person twice exits 2 and writes nothing. Under
`--json`, `same_name` lists the groups, and `--pair` prints what `--apply` prints (with `--dry-run`, the
payloads it would write). Any two people can be paired: you know what the record does not.

**Reviewing** in a spreadsheet: `--export-review FILE` writes one CSV row per (proposal,
secondary) — `proposal`, `apply`, `primary_id`, `primary`, `primary_refs`, `secondary_id`,
`secondary`, `secondary_refs`, `matched` — with `apply` empty. Write `yes` (or `y`, `x`, `true`,
`1`) in `apply` on the rows to merge and run `--apply-review FILE`: each marked row is the merge
of its secondary into its primary. A row whose secondary already resolves to its primary is said
and skipped, so the same file applies twice without harm; a row naming an entity the record does
not know, or the same entity on both sides, is refused before anything is written. A file without
the three columns is not a review file.

## Review

The record has two layers of people, and the rule between them is the one lesson an earlier system
taught the hard way.

An **observed** person is what one source saw: the address a mail came from, the number a message
came from, the attendee on a calendar entry, the name a transcript gave a speaker. Nobody chose
them; they are in the record because a line names them. A **canonical** person is one you have
confirmed: an entity the resolution lines name (RFC 0006), minted by a contacts import, a
`logbook add` of a name for an address, or a `people merge`. `people` lists the canonical people and
nobody else; the observed people are the rest, waiting. There is no third store: a confirmation is
the alias line `people merge` writes, and a rejection is one line too.

**The strongest-identifier rule.** An observed person's identity is derived from the *strongest
identifier* the observation carries, in this order and never any other way:

1. the **email** address, case aside;
2. else the **phone** number in E.164 — a `+44…` as written, a WhatsApp JID
   (`447700900101@s.whatsapp.net`) read as the number it spells, a number entered without a country
   code read with `LOGBOOK_DIAL_PREFIX` as the adapters read it;
3. else a **handle** a service names, `github:<login>`, case aside: the organizer of a GitHub line
   ([GitHub](adapters/github.md)), named by the name the line gives (a commit's author); so are
   `instagram:`, `linkedin:`, `telegram:` and `twitter:` profiles, and the id a chat bridge gives one
   (`@instagramgo_…:beeper.local`): two profiles of one name are two observed people;
4. else the **name** as shown, its words folded and sorted (`Berg, Liv` and `Liv Berg` are one).

Never from the id a source gives one observation — a speaker id, a chat guid, a message id, a line
id. An address seen under three display names is one observed person with three names; a number
seen as `+447700900101` in one chat and as a JID in another is one. Keyed the other way, one person
explodes into a row per observation, and no queue survives that.

**The table.** Observed people are the person rows of the index's derived table,
`observed_entities` in `index.sqlite` (RFC 0037: one table for every kind the record names, read
here through its view `observed_people`, the table it replaces, for one release): one row per
strongest identifier with the display names and the identifiers as the
lines wrote them, counts per source and per kind, the days seen, first and last seen, the tier of
the evidence, a few line ids as evidence, and the canonical person the row resolves to when one of
its identifiers has a resolution standing *as written* — the readers look a ref up as the line
carries it, so `Per.Hansen@example.org` on a calendar entry is not placed by a line for
`per.hansen@example.org` — or, for a name alone, when the people reader would place a speaker of
that name. The table is built from the standing `mail/v1`, `message/v1`, `transcript/v1` and
`event/v1` lines through the index, your own identities left out (`owner_id`, `owner_emails`,
`policy/owner.json` and their closure), stamped with the head it was built at, served while the
head stands and rebuilt when the record grows. Its shape is checked with `PRAGMA table_info`; a
table of another shape is built again, never read. Nothing is written to the record.

**The queue.** `logbook people review` proposes each observed person not yet placed against each
canonical person, ranked by the evidence, numbered from 1, one line each:

```
15 proposals · 17 observed people not yet placed, 36 placed · tier 2
   1  [80]  eva.nordmann@example.org (Eva Nordmann; event 1) → Eva Nordmann: same email eva.nordmann@example.org · same name Eva Nordmann
   3  [22]  +447700900115 (Astrid Bakke; message 3) → Astrid Bakke: same name Astrid Bakke · together on 1 day
  11  [22]  maren.eide@example.org (Maren Eide; mail 3) → Maren Eide: same name Maren Eide · together on 1 day
  15  [20]  M. Eide (transcript 1) → Maren Eide: same name M. Eide ~ Maren Eide
nothing written: `people review --accept N[,N]`, `--reject N[,N]`, or `--all-above SCORE`
```

The score is a plain sum of what speaks for the pair:

| Evidence | Points | What it means |
|---|---|---|
| same email | 60 | an identifier of the observed person is an address a canonical ref spells, case aside |
| same phone | 50 | the same E.164 number, by the rules above |
| same name | 20, +5 per further source up to +10 | a display name and the canonical label are one name by `people merge`'s rule: the same words in any order, or an initial for a first name; two words at least, never a word one letter off |
| together on the same days | 2 per day, up to 20 | both were seen on the day; days alone never propose |

A pair you rejected is never proposed again. An observed person with no identifier a resolution
line can carry (a spoken name alone, matching nobody exactly) is listed under `observed.unplaced`
in `--json` and proposed nothing: there is nothing to write for it; name the speaker with
`logbook add` instead. The numbers are the queue's at this head and change when the record does;
`--json` carries a stable `id` per pair beside them, and [the queue as a
document](#review-as-a-document) is applied by it.

**Your say.** Nothing is promoted on its own; the owner decides, by number or by the rules the owner
wrote ([review by rules](#review-by-rules)), and only `Logbook.append` writes.

```bash
logbook people review --accept 1,3 --reject 11   # accept these, reject that; numbers from the listing
logbook people review --all-above 50            # accept every proposal at or above 50
logbook people review --json                    # the queue, the unplaced and the placed count
```

- `--accept N[,N]` writes, per identifier of the observed person as the lines wrote it, the line
  `people merge` writes: one `resolution/v1`, `source` `manual`, `method` `owner`, `alias_of` the
  canonical person's own ref (a phone before an address), the `logbook_head` the proposal was read
  against, the target's line and the observed lines as `evidence`, and under `extra` the proposal
  id, the entity, the score and what matched. The identifier, and every reader that looks it up,
  then resolves to the canonical person through the ordinary alias walk.
- `--reject N[,N]` writes one `entity-review/v1` line of type person (RFC 0037, `kind`
  `entity-review`; [the profiles](entities.md#entity-reviewv1)) saying the observed person and the
  canonical person are not the same: the strongest identifier as `ref`, the identifiers as written
  under `refs`, the display names, the entity, the same head and evidence, tier 2 at least. The
  pair never comes back; retract the line and it does. A `people-review/v1` line (RFC 0035), which
  `people review` wrote until 0.7, is read as the same no, forever.
- `--all-above SCORE` accepts every proposal at or above the score, a whole number.

Every number is checked before the first line is written; a number the queue does not have, a
number both accepted and rejected, or a score that is not a whole number exits 2 and writes nothing.
A second `people review` after accepting is shorter by what was accepted, numbered afresh, and the
`people` rows of the people already placed do not change: a review adds refs to a person, never a
person to the list. `logbook review person` is this sitting under the name every kind shares
([review](review.md)); the two print the same, byte for byte.


### Review by rules

Most proposals are plain, one way or the other. Write the plain cases down once, in
`policy/review.json`, and `people review --auto` accepts and rejects by them, writing exactly the lines
`--accept` and `--reject` write; whatever no rule decides stays in the queue for you
([ADR 0027](adr/0027-people-review-by-rules.md)).

```bash
logbook people review --auto --dry-run   # what the rules would do: counts per rule and per decision
logbook people review --auto             # do it; the rest stays in `people review`
logbook people review --auto --json      # each proposal's decision and rule, and the lines written
```

```
people review --auto --dry-run · 28 proposals
  yes      18  same-name 15 · surname-first 1 · middle-name 1 · email-spells-name 1
  no        6  name-for-many 3 · role-mailbox 1 · address-for-several 2
  for you   3  ambiguous 2 · none 1
not people, never proposed: organisation 1
nothing written: `people review --auto` accepts the 18, rejects the 6; 3 stay for you in `people review`
```

The file names the rule classes switched on; a class not listed is off:

```json
{
  "yes": ["same-name", "surname-first", "middle-name", "email-spells-name", "work-address"],
  "no": ["owner", "service-sender", "name-for-many", "role-mailbox", "address-for-several"],
  "many": 3,
  "service": ["noreply", "no-reply", "notifications", "mailer-daemon", "newsletter"],
  "role": ["accounting", "sales", "office", "info", "support", "billing"],
  "service_domains": ["hubspot.com", "substack.com", "e-junkie.com", "greenvelope.com", "evite.com"]
}
```

A record without the file is decided by the defaults (the classes above, with longer word lists), and
the first `--auto` that writes writes them to the file, so you can read and change what decided. A file
that is not this shape stops the run before anything is decided.

**No**, tried first; one is enough, whatever a yes says:

- `owner`: an identifier or a shown name is yours (`policy/owner.json`, `owner_emails`), an address
  case aside and without its `+tag` (`ines.nordmann+shop@` is `ines.nordmann@`), a number as E.164, a
  handle with or without its service. An identifier of yours is never observed in the first place.
- `service-sender`: an address whose local part is a service's (`noreply`, `notify`, `invite`, `jira`,
  `reply+…`, `notifications`, …), whose domain is in `service_domains`, or whose domain has `hubspot`,
  `substack`, `e-junkie`, `greenvelope` or `mailchimp` as one of its parts: a notifier, relay or
  invitation service, which shows whoever acted as its name. With this class on, such a sender is not
  proposed at all ([not people](#not-people)); off, it is proposed and yours to decide.
- `name-for-many`: an observed person shown with the names of `many` people or more: one address shown
  under many names, as a network writes "Ola via Network" for each. Names are counted, not entries: one
  person in the record three times is `ambiguous`, never refused.
- `role-mailbox`: an address whose local part is a role (`accounting`, `sales`, `office`, `info`, …),
  shared by whoever holds it.
- `address-for-several`: an observed person shown with the names of two people or more whose names are
  not one name. Somebody the address could spell but no name shown names does not count: `slunde@` shown
  as Sara Lunde is Sara's, whether or not the record knows a Siri Lunde.

**Yes**, comparing the shown names with the person's label, case, accents and umlaut spelling aside
(`ö` is `oe` and `o`, `ü` is `ue` and `u`, `ø` is `oe` and `o`, `å` is `aa` and `a`, `ß` is `ss`):

- `same-name`: the same words in the same order (`Joergen Mueller` is `Jørgen Müller`).
- `surname-first`: `Brekke, Ida` is `Ida Brekke`.
- `middle-name`: the same first and last name with a middle name or an initial on one side
  (`Pål A. Eriksen` is `Pål Eriksen`).
- `email-spells-name`: the address's local part is the first name or its initial and the surname
  (`sara.lunde@`, `slunde@`, `s_lunde+boat@`).
- `work-address`: an address at a domain where the person has another address, spelling their first
  name, or first name and surname (`liv@` beside `liv.berg@` at the same domain), never at a public mail
  domain (`gmail.com`, `icloud.com`, …).

The queue proposes these pairs in the first place: a shown name with a middle name or the surname first,
an address that spells a name (`+20`, `astrid.bakke@… spells Astrid Bakke`, with no name shown at all) and
a work address (`+30`, `work address liv@… beside liv.berg@…`) are evidence of their own.

**For you**: a yes that a name shown contradicts (`other-name`: `Stian Lunde` writing from `slunde@`, which
spells Sara Lunde; Liv Hansen at `liv@` beside `liv.berg@`; an address both Sara and Stian write from); a
profile on a network that only a name joins to somebody (`profile`: anybody may be called that there); an
observed person two yeses would place with two people (two people of one name:
`ambiguous`; merge them by hand with [`people merge --pair`](#the-same-person-twice) first, and the rules
decide it once they are one), a Google contact's new person (`contact`), a pair whose line you
took back, a yes or a no, with [`people detach`](#detach) or [`--undo-auto`](#undo-what-the-rules-wrote)
(`detached`: no rule decides it again), and everything no rule speaks for (`none`).

The 06:00 close reads the queue once a day ([built ahead](#built-ahead)); once `policy/review.json`
exists, it also places by it, as `--auto` would.

### Undo what the rules wrote

Every line a rule writes names the rule in `extra.rule` (`same-name`, `address-for-several`, …); a line
you decided yourself has none. So the two can be told apart, and one command takes the rules' back:

```bash
logbook people review --undo-auto --since 2026-06-18 --dry-run   # how many; nothing written
logbook people review --undo-auto --since 2026-06-18             # take them back
```

```
took back 18 placements and 6 refusals the rules wrote since 2026-06-18: 24 lines; they are yours to decide now in `people review`, and no rule decides them again
```

It writes one retraction (RFC 0003) per standing line a rule wrote on that day of the record or later, by
`--auto` or by the 06:00 close, and deletes nothing. What you accepted, rejected or merged stands, and so
does an address you have placed since. People made by `--create-above` stay too: that is a command you gave,
and `people detach` undoes one. The close goes on placing new people by the rules; delete
`policy/review.json`, or switch a class off in it, to stop that.

### Not people

A sender who is no person is not proposed as one: a service sender (above, while `service-sender` is
on) or newsletter is an **organisation**, a group chat (a WhatsApp group id, `…@g.us`) a **group**, a bot
(a handle ending in `bot`, a name whose last word is `Bot`, a sender `policy/agents.json` names) an
**agent**. `people review` and `--auto` count them in one line, `not people, never proposed:
organisation 2 · group 1 · agent 1`, and `--json` under `not_people`. Nothing is written and nothing
deleted: it is a reading, and a rule you change lets them back.

### New people by a rule

`people review --create-above DAYS --since YEAR [--dry-run] [--json]` makes a person of each observed
person nobody is proposed for, who shows a name, has an identifier a line can carry, is no service, role
mailbox or yours, and was seen on at least DAYS days since 1 January of YEAR: one `resolution/v1` per
identifier, a new entity, the name shown most as the label, `extra.created_by` the rule. It prints a
random sample of twenty, the same twenty for the same head, to check:

```
would create 1 person seen on 10+ days since 2026; nothing written
a random sample of 1, to check:
  Sofie Lie  sofie.lie@example.org · 12 days · 2026-03-01 – 2026-03-12
```

### Detach

`people detach IDENTIFIER [--from NAME] [--json]` undoes a placement or an alias that `people review`,
`--auto`, `--create-above` or `people merge` wrote: one retraction (RFC 0003) of the line standing for
the identifier (an address, a `+` number or `kind:value`). The line it superseded stands again, if any:
a merged person's address is theirs again. With `--from NAME` (a label or an entity id) the identifier
must be that person's now, or nothing is written. No rule decides a detached pair again.

An identifier no line places, but a no refused for somebody, has that refusal taken back instead, so it is
proposed to you again; refused for several people, `--from NAME` says whose.

```
detached liv@example.org from Liv Berg: 1 line (seq 4120); nobody's now, and no rule places it again
```

### Tidy

`people tidy [--dry-run] [--move ID...] [--name] [--json]` lists the people to look at again: those
holding an identifier of yours spelled another way (`holds yours`, with `people detach` to undo it),
those named only by their id (`named by id only`, with the name their identifiers give: the name shown
most where they were seen, else an address spelling two words), and those whose label reads as an
**organisation** (`AS`, `GmbH`, `Club`, `Hotel`, …), a **boat** (`SY`, `Yacht`, …) or a **place**
(`Marina`, `Harbour`, …). `--move ID...` makes an organisation of a listed one: a `company` resolution
per ref (RFC 0006), so it leaves `people` and is among the orgs. A boat or a place has no resolution type
yet and stays a person until it is in `assets.json` or `places.json`. `--name` gives the nameless the name
proposed. `--dry-run` writes nothing.

### Review as a document

The queue's numbers are the queue's at this head; they change whenever the record grows, so a list
marked by number today cannot be applied by number tomorrow. On a slow machine, where every run
takes minutes, export the queue once, mark it in a spreadsheet at your own pace, and apply it in one
go:

```bash
logbook people review --export-review queue.csv   # one row per proposal; nothing written to the record
# open queue.csv in Numbers or Excel, write yes or no in `decision`, save it as CSV
logbook people review --apply-review queue.csv    # the yeses accepted, the noes rejected, by id
```

`--export-review FILE` writes one row per proposal, in the queue's order, with a header row:
`decision` (empty), `id` (the pair's stable id, the one `--json` carries), `score`, `observed` (the
identifiers as the lines wrote them), `names` (the display names seen, the most shown first),
`sources` (each source and its lines), `canonical` (the person's label, or a contact's name as a new
person) and `evidence` (as the terminal row prints it). The file is UTF-8 with its byte order mark,
so Excel shows `Ø` as Numbers does; a name with commas or quotes is one quoted cell, and a cell a
spreadsheet would read as a formula (`=…`, `@…`, a `+` or `-` before anything but a number) gets an
apostrophe before it. It says how many rows it wrote, and nothing is written to the record.

`--apply-review FILE` reads the file back (comma- or semicolon-separated, as a spreadsheet in your
locale saves it) and reads the queue at the current head. A `decision` of `yes` or `accept` writes
what `--accept` writes; `no` or `reject` what `--reject` writes; empty leaves the pair, case and
spaces aside. Each row is matched by its `id`, never by its position or a number: a record that grew
since the export, its numbers shifted, still gets exactly the pairs you marked. A marked id the queue
no longer has, because the observed person was placed or the pair rejected since, or the observed
person is gone, is skipped and listed, never guessed; the same file applied twice writes nothing the
second time. Every row is checked before the first line is written: a decision that is none of
these, a decided row with no id or an id a spreadsheet turned into a number, an id decided twice, two
yeses that place one observed person with two people, or a file with no `decision` or `id` column
exits 2 with one sentence naming the row, and writes nothing. It prints the lines written and the
count, accepted, rejected, skipped and left unmarked, then the skipped ids:

```
accepted +447700900115 → Astrid Bakke: 1 line (seq 131)
rejected hanna.foss@example.org ≠ Hanna Foss: 1 line (seq 132)
queue.csv: 1 accepted, 1 rejected, 1 skipped, 12 left unmarked
skipped, not in the queue at this head (placed, rejected or gone): 3f0c9a1d2b7e4c55
```

`--json` prints `{"exported": N, "file": …}`, or the lines written with the skipped ids and the
unmarked count. The two go with `--from-google` (export and apply with it, so the contacts' pairs are
in the queue both times) and `--json`, and with neither `--accept`, `--reject` nor `--all-above`,
which take one listing's numbers. `logbook review person --export-review FILE` and
`--apply-review FILE` are the same sitting, the same file byte for byte.

### Built ahead

On a slow machine `people review`, `people merge` and `people --priority` each read the whole record.
The 06:00 close (`sync --scheduled --close`, [the schedule](schedule.md)) reads them once, after the sync,
the dream and the Library:

1. When `policy/review.json` exists, it decides the queue by it and writes what `--auto` writes. The
   file is there because you ran `--auto` once, or wrote it; delete it and the close writes nothing.
2. It reads the three listings, text and JSON, through the commands themselves, and keeps them beside
   the index with what they were read under: the head, the day, the dial prefix, the code,
   `logbook.json` and every policy file. While all of that stands, the three commands print the kept
   listing, byte for byte what they would print, in a second. A line appended since (the noon sync), a
   new day or a changed policy, and they read the record again, as before. `--year`, `--from-google`,
   `--auto` and every flag that writes always read the record.
3. It writes one line for your Today page to `state/people-today.json`, with the counts and no name:

```json
{"at": "2026-12-18T05:00:12Z", "day": "2026-12-18", "line": "people: 18 placed by the rules, 3 for you",
 "placed": 18, "rejected": 7, "would_place": 0, "for_you": 3}
```

Before `policy/review.json` exists the line says what the rules would do: `people: 0 placed by the rules
(18 would be, once policy/review.json exists: `people review --auto --dry-run`), 3 for you`. The listings
name people, so they are kept where every kept reading is (beside the index, 0600; on a sealed record in
memory only), never in the record's folder. Nothing here is ever the close's failure: a step that goes
wrong is one line, and the commands read the record as they always did.

## Names from Google contacts

A review can only propose what the record already says. Your address book knows more: who
`jakob.holm@example.org` is, that the number a message came from belongs to someone whose address
you already have. `logbook people review --from-google` reads your **Google contacts** and your
**other contacts** (the ones Google saved for you from mail exchanged) as a **name source** for the
review: names, addresses, phone numbers and the photo as a reference. A name source gives names to
the review, never lines to the record.

```bash
logbook people review --from-google                     # the queue, with what your contacts say
logbook people review --from-google --accept 4 --reject 9
logbook people review --from-google --json
```

It reads them with the one Google key ([the tour, *Google, on one key*](tour.md#google-on-one-key)),
read-only, through the People API: `contacts.readonly` for your contacts and
`contacts.other.readonly` for the other ones. A book whose scope the delegation does not grant is
left out and said on stderr; neither granted is one line and exit 1. Without the key's two
variables the command says what to set and exits 2.

What a contact does in the queue:

- **It links a pair.** A contact that holds an observed person's address or number *and* one of a
  canonical person's own adds 50 points to that pair, in words: `Google contact Maren Eide has
  maren.eide@example.org and +447700900119`. Its name alone, when it is the canonical person's, adds
  20: `Google contact Maren Eide has maren.eide@example.org`. The pair keeps its id, so accepting it
  writes what an accept always writes.
- **It names a new person.** A contact that touches no one the record names (none of its addresses
  or numbers is a canonical person's, its name is none of theirs) proposes to name the observed
  people it holds an address or a number of, or whose shown name is its own, scored as a pair is:
  same email 60, same phone 50, same name 20 (and 5 per further source). The line reads
  `→ Jakob Holm, new (Google contacts)`. Accepting it mints one person: one `resolution/v1` line per
  identifier the record saw, `entity` a new id, `label` the contact's name, `method` `owner`,
  `source` `manual`, tier 2 at least (the name is your address book's), `extra.named_from`
  `google contacts`. Two proposals of one contact accepted in one run are one person. Nothing else of
  the contact is written: not its other addresses or numbers, not its photo, not its id in Google.
- **It is proposed with its duplicates.** Contacts that share an address or a number are listed as
  one group with what they share, `J. Holm ↔ Jakob Holm: same email jakob.holm@example.org`, to merge
  in Google Contacts (*Merge & fix*): the key only reads, and a contact is not the record's to merge.

**Birthdays.** A contact with a birthday (the contacts book; other contacts carry none) that holds an
address or a number of exactly one person who has no birthday yet gives them one: one `resolution/v1`
for their own ref, the standing line restated with `extra.birthday` (`YYYY-MM-DD`, or `--MM-DD` with no
year), when `--from-google` goes with something that writes (`--auto`, `--accept`, `--reject`,
`--all-above`, `--apply-review`); with `--auto --dry-run` they are counted.

Nothing is merged on its own: every proposal waits for `--accept`, `--all-above`, `--reject` or a rule,
as any other does. Rejecting a contact's proposal writes no line, since the contact is not in the
record: its id, a digest that names no one, is kept in `state/google-contacts-review.json` and it is
not proposed again; delete the file and it comes back.

**The cache.** The contacts read are kept in `state/google-contacts.json`, the record's bookkeeping
like the sync watermarks, never the record, readable by you alone (mode 600), for **24 hours** and for
the user they were read as. Within that time `--from-google` asks Google nothing, so the numbers a
listing shows are the numbers an `--accept` that follows acts on; give `--from-google` to both. After
it, the next run reads the books again; delete the file to read them sooner. The cache is never
printed: the review shows a contact's name, the one identifier a proposal matched, the book and
whether it has a photo, and a count of what was read:

```
google contacts: 412 contacts, 1,038 other contacts, read 2026-10-13T18:02:00Z, kept 24 h in state/google-contacts.json
2 groups of duplicate contacts, to merge in Google Contacts (Merge & fix; the key only reads):
  J. Holm ↔ Jakob Holm: same email jakob.holm@example.org
  Nora Aas ↔ Nora Aas: same phone +447700900125
```

Under `--json` the report gains `contacts` (`read_at`, `cached`, `ttl_hours`, `books`, `refused`,
`duplicates`), and a proposal from a contact has `canonical` null and `contact` (`name`, `book`,
`photo`). Without `--from-google` the review is what it was, and Google is not asked.

## Priority

`logbook people --priority [--year YYYY] [--json]` ranks the canonical people heard in the last year
of the record (the 365 days ending on its last day, or today when a line is dated ahead of it,
clipped to the record; `--year` is that year) by a
score you can argue with, printed beside each name. The score is a sum, nothing more:

1. **3 per day together** in the window (the confirmed days of the with module, as `people` counts them).
2. **1 per message exchanged**, the smaller of the two directions (their lines to you, your lines to them in a direct chat), up to 50: a conversation, not a broadcast.
3. **2 per meeting**: a timed calendar entry they attended, a transcript they spoke in.
4. **10 when the last real contact** (a message either way, an answered call, a day together) is within 30 days of the window's end, **5** within 90, else 0.
5. Nothing else: no mail (a newsletter is a mail too), no faces, no model.

```
priority · 2025-06-22 – 2026-06-21 · 11 people
  47  Ola Nordmann  3 days together · messages 2 from them, 3 from you · meetings 2 · last real contact 2026-06-16
  10  Eva Nordmann  last real contact 2026-06-17
```

Under `--json`: `window` and `people`, each `id`, `name`, `score`, `days`, `messages` (`them`, `me`),
`meetings`, `last_real_contact` and `recency`. Nothing is written.

## Drift

`logbook people drift [--min-days N] [--quiet-days M] [--year YYYY] [--show] [--json]` lists the
people you used to see and have drifted from: the canonical people with at least **N days together
in one calendar year** (default 20) whose **last real contact** is more than **M days** before the
record's last day (default 365; today, when the record runs past it, since a planned entry has not
happened). Their best year counts, the year with most days together; `--year` counts that year
instead. Most days together first, then the longest silence, then the name.

A **real contact** is one of four things, and nothing else:

- **together**: a day together, as above: the with module confirmed them at one of your stays;
- **meeting**: a timed calendar entry they attended and did not decline, wherever it was held (a
  video call too), or a recording they spoke in;
- **call**: a call with them that was answered, whichever way it went;
- **message**: a message in a **direct** chat with them, theirs or yours.

A mail is never one, sent or received: a newsletter is a mail, and so is your note to forty people
about moving house, and the record cannot tell either from a letter. A line in a group chat is the
group's, not a contact with whoever wrote it, so a "happy new year" to the crew keeps nobody close.
A missed call, a tagged face and an all-day entry are not one either. On one day, a day together is
named before a meeting, a meeting before a call, a call before a message. This is stricter than the
`last real contact` of `people` and `--priority`, which count any message of theirs, in a group too.

```
drift · 4 people · 20+ days together in a year · no real contact in over 365 days · to 2025-12-31
  Elin Moe      2022: 25 days · last real contact 2022-06-12 (together, 1298 days ago)
  Astrid Bakke  2022: 24 days · last real contact 2022-03-13 (together, 1389 days ago)
  Dag Solberg   2023: 22 days · last real contact 2023-07-04 (together, 911 days ago)
  Bjørn Lie     2023: 22 days · last real contact 2024-03-10 (message, 661 days ago) · promises open: you owe 1, they owe 1
```

Each row: the name, the best year and its days together, the last real contact with what it was and
how long ago, and the **open promises** with them both ways, from `logbook promises`: what you
promised them and what they asked of you is **you owe**, what they promised you is **they owe**. A
promise is theirs when its speaker resolves to them, else when its counterpart is their name and
nobody else in the list has it. `--show` adds, under each row, the days together by year and the id
of the line of the last real contact: days, never a word of a message. Under `--json`: `window`,
`until`, `min_days`, `quiet_days`, `year` and `people`, each `id`, `name`, `best_year` (`year`,
`days`), `days` (in all), `last_real_contact` (`day`, `via`, `line`), `silent_days` and `promises`
(`you_owe`, `they_owe`); `--show` adds `days_together`, each `day`, `where` and the evidence `lines`.

Only canonical people are listed; an observed person, however many entries they attended, is
waiting in `people review`, not here.

## Nearby

`logbook people nearby PLACE | --journey ID | --days FROM TO [--radius KM] [--json]` is a list for a
trip: in this city, these people, last seen then. A person is **seen at** a place on a day together
at one of your stays whose centre lies within the **radius** of it (`--radius`, default 50 km).
Per place they are ranked by days together there, then days together anywhere, then the latest real
contact (as drift defines it), then the name.

```
Bergen · 60.2934,5.2181 · within 50 km · 3 people
  Astrid Bakke  24 days there, last seen 2022-03-13 · 24 days in all · last real contact 2022-03-13 (together)
  Dag Solberg   22 days there, last seen 2023-07-04 · 22 days in all · last real contact 2023-07-04 (together)
  Ingrid Aas    20 days there, last seen 2022-03-01 · 20 days in all · last real contact 2025-09-01 (meeting)
```

The place is one of three:

- **`PLACE`**, tried in this order: `lat,lon`; a place of `places.json` by its name, case aside; a
  city of the airports table (`logbook/tables/airports.csv`, the record's own gazetteer), by the
  city a row's municipality names, case and accents aside, at the airport's reference point
  (Bergen is Flesland, 12 km out, which the radius covers); an IATA or ICAO code of it. A name none
  of them knows is refused, exit 2.
- **`--journey ID`**: a `journey/v1` (or `trip/v1`) line, where its `to` is (its `from` for a
  parking), by coordinates when it has them, else by name as above; or a `flight/v1` line, its
  destination airport.
- **`--days FROM TO`**: the places you have planned on those days — every standing calendar entry
  with a location (its coordinates, else the location text, whole or any comma-separated part:
  `Solsiden, Trondheim` is Trondheim), every standing flight dated in them (its destination; a
  cancelled one left out), every standing journey line. A planned place within the radius of a home
  place of `places.json` is home, not a trip, and is left out. Two that share a name or lie within
  5 km are one place, listed with every line that planned it; the places come in the order planned.
  A location no rule places is listed as `unplaced`.

Under `--json`: `radius_km`, `days` (`since`, `until`, or `null`), `places`, each `label`, `lat`,
`lon`, `by` (`coordinates`, `places`, `airports`), `radius_km`, `from` (the planning lines: `kind`,
`day`, `line`, `what`) and `people`, each `id`, `name`, `days_there`, `last_there`, `days` and
`last_real_contact`; and `unplaced`.

What it cannot see: a day together is a stay of yours with evidence the person was there, so a
friend you met in Bergen with no calendar entry, no recording and no note saying "with" them was
never there as far as the record knows.

## The window

The whole record by default: the first to the last local day with a line of any kind, so a message
written before the tracker's first point is in. `--year` is that year, clipped to the record's days;
a year with none is `no people` (and `window: null` under `--json`).

## How it reads

Everything comes through `index.sqlite` and nothing sweeps the files. The resolution and retraction
lines are read whole (`Index.resolutions`, `Index.retractions`); your stays and nights come from the
index's own columns, no line read (`reading.owner_track`, the reader `setup places propose` uses); and the
lines of the six kinds above stream one kind at a time over the window (`Index.of_kind` with its day
bounds), each read once and kept only when it names someone — a year of messages is counted as it
streams and never held. A retracted line, and one another line of its kind `supersedes` (a calendar
entry edited since), counts for nothing.

## JSON

```json
{"window": {"since": "2026-06-01", "until": "2026-06-21"}, "tier": 2,
 "people": [{"id": "019c…", "name": "Ola Nordmann", "refs": [{"kind": "email", "value": "ola@example.org"}],
   "tier": 2, "birthday": "1985-03-12", "first_contact": "2026-06-09", "last_contact": "2026-06-16",
   "last_real_contact": {"day": "2026-06-16", "via": "meeting", "line": "019c…"},
   "channels": {"messages": {"lines": 5, "first": "2026-06-09", "last": "2026-06-14", "tier": 2, "last_line": "019c…"}},
   "days": 3, "nights": 2, "places": [{"where": "Office", "days": 1}], "lines": ["019c…"]}]}
```

`lines` are the ids of the shared days' evidence; a channel names its last line only, since a
year of messages is thousands. The page adds `page`, `window` and `shared_days`, each with `day`,
`stay`, `where`, `night`, `sources`, `reasons` and `lines`.
