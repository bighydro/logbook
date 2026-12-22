# RFC 0034 — The signed day: `signed-day/v1`, and the gate on the crossing

Status: draft · 2026-10-07 · comment period: two weeks · amendment 1 (dispositions) 2026-10-08 · amendment 2 (an empty confirmation and the owner's clock) 2026-10-09 · amendment 3 (signing through the door) 2026-10-12 · amendment 4 (a re-sign keeps your confirmations) 2026-10-18 · amendment 5 (a journey signed in one act) 2026-12-16 · amendment 6 (a journey signed from the Library) 2026-12-22

Agents draft; the owner signs; only signed days cross. This RFC adds one payload profile, `signed-day/v1`, the line the owner appends when they have read a day's page and confirm it as the day's facts; one default for the crossing package (RFC 0005, ADR 0016), which now crosses the lines of signed days unless the owner asks for the rest; one header for `show`; and one block in the Day reader, `readiness`, which says per class of source whether the day's lines are in and which usual sources have not delivered. Nothing in the envelope (SPEC §2–3) changes, nothing is rewritten, and no agent can sign.

`signed-day/v1` is a new profile, not one of the nineteen RFC 0031 freezes: its schema may change while this RFC is a draft, and it becomes frozen only by RFC 0031's process, a reader, a fixture in both implementations, a schema pass and one dated amendment to that RFC.

## Why

Adapters and agents fill the record: a tracker writes the points, a mail import the threads, an agent with MCP may run `add` and draft a note the owner then writes (ARCHITECTURE, layer 5: agents are operators, never authors). What crosses to a member of the circle is gated by tier (ADR 0016), which says how private a line is, not whether the owner has looked at it. A day whose photos came in overnight and whose calendar entry was a draft nobody read can cross at tier 1 on a nightly job before the owner has seen the page.

The signed day is the owner's reading of the page, recorded in the chain: *I have seen these lines, on this day, and they are the day's facts.* It is an act, so it is a line (SPEC §3: corrections are new lines; ADR 0004, ADR 0013). It rewrites nothing: a day that was wrong is corrected by new lines and signed again, and the later signature supersedes the earlier. A crossing then has a second gate beside the tier: a line crosses when its day is signed, and the owner opens the gate for the rest by typing so.

## The line

`kind` MUST be `signed-day`. `tier` MUST be 1: the line names a day, line ids, a digest and a count, never what any line said; the one free-text field is a one-line note the owner writes knowing it is tier 1. `source` MUST be `manual`: the owner signed it, not a tool and not an adapter. `at` is when the owner signed, not the day signed (so a signature written the morning after is on the morning after, and the index finds it by `payload.day`); `end` is null.

## Payload

| Field | Type | Req | Meaning |
|---|---|---|---|
| `schema` | `"signed-day/v1"` | MUST | |
| `day` | string | MUST | the local day signed, `YYYY-MM-DD`, in the record's zone (SPEC §3.2) |
| `subject` | string | MUST | who signed: the `owner_id` of `logbook.json`. A signature by anyone else is not one, and a reader ignores a line whose subject is not the record's owner |
| `confirmed` | array of string | MUST | the ids of the lines the owner confirmed as the day's facts, in the page's order; a subset of the page's lines (below). Empty is allowed: the owner signs that nothing on the page is a fact of the day, or that an empty day was empty |
| `page` | object | MUST | `{ sha256, lines }`: the digest of the page as shown (below) and how many lines were on it |
| `note` | string | MAY | one line in the owner's words, tier 1; a newline is refused by the writer |
| `supersedes` | string | MAY | the id of the earlier `signed-day` line for the same day this one replaces (SPEC §3) |
| `dispositions` | object | MAY | what became of the commitment on a confirmed line: line id → `kept`, `missed`, `dropped` or `carried` (amendment 1, below) |

Anything else MAY be kept under `extra`.

## The page as shown

A signature says what the owner saw. Text is a reader's own (SPEC §3.2.1), so the digest is not over text: it is over the lines the page listed, bound by their hashes, so that any implementation recomputes it from the record alone and the owner's words cannot be held to a wording.

The **page** of a day is every line SPEC §3.2.1 lists on it: every line whose `at` falls on the local day, of every kind but `retraction` (a mark on another line's day) and `signed-day` (a signature is about the page, never on it), a retracted line included (the page shows it, marked), in the day's order: by the instant of `at`, then `seq`.

```
page_sha256 = sha256( canonical_json({"day": "<YYYY-MM-DD>", "tz": "<the record's zone>",
                                      "lines": ["<hash of the first line>", "<hash of the second>", …]}) )
```

`canonical_json` is RFC 8785 as SPEC §3 uses it; the digest is lowercase hex. A reader that holds the record recomputes the page and compares: the page matches when the same lines in the same order are still on the day. A line appended later with an `at` on that day changes the page, and the day reads as signed with a page that no longer matches, which is the point: the owner is told the day grew after they signed, and signs again or does not.

## Rules

1. **Only the owner signs.** `logbook day sign` is the one producer. The MCP server (`logbook serve mcp`) signs only through the tool `sign_day`, which the owner allows by name and which runs the same writer (amendment 3); without that, an agent that wants a day signed asks the owner (ARCHITECTURE: a confirmation stays with the human, enforced in layer 1). A line whose `subject` is not the record's `owner_id` is not a signature.
2. **A signature appends; nothing is rewritten.** The writer appends one line through `Logbook.append` and touches no other line, no file of the record and no setting. Correcting a day is new lines and a new signature.
3. **Re-signing supersedes.** A day may be signed any number of times. The later line carries `supersedes` with the earlier line's id. The **standing signature** of a day is the latest `signed-day` line (by `seq`) naming that day whose subject is the owner and that is not retracted (RFC 0003); a retracted later signature leaves the earlier standing. A day with no standing signature is **unsigned**.
4. **The confirmed set defaults to the page.** Without `--confirm`, every line of the page not retracted is confirmed; a day signed before keeps what its standing signature confirmed instead (amendment 4), and `--confirm all` is the whole page. With `--confirm ID,ID,…`, each entry is a line id or a `seq`, resolved against the page; an entry that names a line not on the page, or a retracted line, is refused naming it, and nothing is written.
5. **The crossing crosses signed days.** `logbook export crossing` selects, within its window, tiers and kinds (RFC 0005, ADR 0016), the lines whose local day in the record's zone has a standing signature at the time of the export; a `signed-day` line crosses with the day it signs, wherever its own `at` falls. `--unsigned` lifts the gate and crosses the rest as before. The manifest's `policy` carries `signed_days`, `"only"` or `"any"`; `counts` gains `held_back_unsigned`, the lines the gate held back (counted in `held_back` too); the `crossing/v1` line's `policy` gains `signed_only`, a boolean, beside `file` and `max_tier` (RFC 0011, additive). A trip bundle (RFC 0030), a shared page (RFC 0025), the vault and the site keep their own selections and are not gated by this RFC; `signed_only` is `false` in the line they append.
6. **Readers say so.** `show <day>` prints the state in its header: `<day>  signed <when, local, to the minute>` or `<day>  unsigned`. The Day reader (`logbook day`) prints the same after the weekday and carries it in its JSON under `signed`: `null`, or `{ at, at_local, line, seq, confirmed, lines, page_sha256, page_matches, note, supersedes }` (`page_matches` is whether the page today digests to `page_sha256`; `null` when the reader is gated and cannot see the whole page). A `signed-day` line is listed on its own day by `show` as any line is. `days`, `digest`, `year` and the pages are unchanged.

## Readiness

The second thing the owner wants to know before signing is whether the day is all in. The Day reader gains `readiness`, computed from the record and the policy alone, with no network and nothing written. Six **classes** of source, in this order, each the kinds it covers:

| Class | Kinds |
|---|---|
| `mail` | `mail` |
| `message` | `message` |
| `meeting` | `transcript` |
| `location` | `location` |
| `photo` | `photo` |
| `calendar` | `event` |

For each class: `present` is whether the day has any line of its kinds; `lines` how many; `sources` which sources wrote them. A source is **usual** for a class when, over the window of the 28 local days ending on the day, it has a line of the class's kinds on at least four in five of the window's days that have any line (the rule of SPEC §3.2.7 `days`, per class) and `policy/import.json` has not disabled it. `missing` is the usual sources with no line of the class on the day. The block carries `window` (`since`, `until`, `logged_days`), `classes` (one object each: `name`, `kinds`, `present`, `lines`, `sources`, `usual`, `missing`), `missing` (the names of the classes with a missing source) and `ready` (no class is missing a source). The text form is one row, `readiness`, naming each class as `present`, `none` (nothing in, nothing expected) or `missing <source>` (`present, missing <source>` when the class is in from one source and a usual other is not).

Readiness is advice, never a gate: an owner signs a day with a source missing when they know the tracker was off. Its window and share are the reader's own; the JSON shape above is what a second implementation is held to once the profile freezes.

## Example (synthetic)

```json
{"at":"2026-03-08T19:30:00Z","end":null,"tz":"Europe/Oslo","source":"manual","kind":"signed-day","tier":1,
 "payload":{"schema":"signed-day/v1","day":"2026-03-01","subject":"00000000-0000-4000-8000-000000000001",
 "confirmed":["00000000-0000-4000-8000-000000000001","00000000-0000-4000-8000-000000000002",
 "00000000-0000-4000-8000-000000000003","00000000-0000-4000-8000-000000000004",
 "00000000-0000-4000-8000-000000000031","00000000-0000-4000-8000-000000000005",
 "00000000-0000-4000-8000-000000000006"],
 "page":{"sha256":"<the page digest of the seven lines>","lines":7},
 "note":"A quiet Sunday. Ines came for coffee."}}
```

## Amendment 1 — dispositions

Dated 2026-10-08. The owner reads the page and confirms its lines; on a page with a commitment on it, "I'll send the mooring photos by Friday", they also know what became of it, and the evening the day is signed is when they know. Amendment 1 adds one OPTIONAL field so that the signature can say so, without a second line and without a second reader:

| Field | Type | Req | Meaning |
|---|---|---|---|
| `dispositions` | object | MAY | a map from a line id to one of exactly four strings. Every key MUST be an id in `confirmed` (a line given a disposition is confirmed by that; the writer adds it); a key that is not in `confirmed`, or a value outside the four, makes the line invalid. The object MAY be empty. A line has one disposition: an object has one value per key by nature, and the writer refuses a line named twice |

The four values and their meaning:

| Value | Meaning |
|---|---|
| `kept` | the commitment was done: the promise is closed |
| `missed` | it was not done and the owner says so: the promise is closed, and a reader flags it |
| `dropped` | the owner let it go on purpose: the promise is closed, with nothing to flag |
| `carried` | still open, taken to a later day: the promise stays open, and the owner disposes of it on a later day's signature |

What the field is about is the line, not the reading: a disposition names a line of the page by id (RFC 0003's rule, SPEC §3), and the commitment is what that line said. A note that reads "I'll send the photos" is the line; `promises` (`docs/promises.md`) reads the sentence out of it and asks the standing signature of the line's day what became of it. A transcript with three promises in it has one disposition, the line's.

What does not change: the page digest is defined as above, over the hashes of the page's lines, and a signature's own content is never in it. The field is optional, so every `signed-day/v1` line written before this amendment is valid as it is and its hash does not move: the 32nd line of both conformance samples, and their heads, are what `conformance/README.md` records. A reader that meets a disposition it does not expect keeps the valid entries and never fails on the rest (SPEC §5).

The writer: `logbook day sign DAY --kept ID,ID --missed ID,ID --dropped ID,ID --carried ID,ID`, each entry a `seq` or an id as `--confirm` takes them; an entry that is not a line on the page, a retracted line, a line given twice (in one flag or two, by seq or by id) and a flag that names no line are each refused in a sentence, and nothing is written. The readers: `day` prints a symbol before each line the standing signature disposed of, a tick (✓) for `kept`, a cross (✗) for `missed`, a dash (–) for `dropped` and an arrow (→) for `carried`, on the row of the line, and carries the map under `signed.dispositions` in its JSON; an unsigned day, and a line given none, print as before. `show` lists the counts on the signature's row (`kept 2, missed 1`). `promises` treats `kept` and `dropped` as closed, `missed` as closed and flagged, `missed on <day>` in its row, and `carried` as still open; `--open` hides the first three; `promises done` on a kept, missed or dropped one writes nothing and says so. `export crossing` carries the field as it carries the line: a signature crosses with the day it signs, dispositions and all, and nothing in the crossing reads them.

`signed-day/v1` is, with this amendment, still a new profile and not a frozen one: its schema may change while this RFC is a draft, and it becomes frozen only by RFC 0031's process, a reader, a fixture in both implementations, a schema pass and one dated amendment to that RFC. This amendment is one of the changes that process is for.

## Amendment 2 — an empty confirmation and the owner's clock

Dated 2026-10-09. Two things the agent layer met when a day is signed from a phone: the owner
unticks every proposed fact and still wants the day signed, and the owner clicks hours before the
command runs. Neither changes a field; both change what the writer accepts.

**An empty confirmation.** The payload table above has allowed an empty `confirmed` from the
first draft (the owner signs that nothing on the page is a fact of the day, or that an empty day was
empty), and the reader has read one; only the writer refused it, by the rule that `--confirm` must
name a line. The writer now takes `--confirm none`: the line carries `"confirmed": []`, `page` is
the digest of the page as shown and its count as it is for any signature, `signed` shows in the
day's header as usual, and the day's lines cross as the lines of any signed day do (rule 5: the
gate is the standing signature, not the confirmed set). `none` goes alone: `--confirm none,ID`, and
`--confirm none` beside `--kept`, `--missed`, `--dropped` or `--carried`, are each refused in one
sentence, since a line given a disposition is confirmed by that and none is. Without `--confirm`,
every line of the page not retracted is confirmed, as before; `--confirm` with ids that name no
line is still refused.

**The owner's clock.** The line's `at` is when the owner signed (above), and on a phone that is
the moment they clicked, not the moment the command ran. The writer takes `--at RFC3339`, a moment
with a numeric offset or `Z`, and stores it in UTC as every `at` of the record is stored (SPEC
§2). Three checks, each refused in one sentence and nothing written: a moment that is not RFC 3339
with an offset or `Z` (the message carries an example); a moment more than five minutes ahead of
the writer's clock, five minutes being clock skew between two devices and no more; and a moment
before the day signed starts in the record's zone, since a day is signed on it or after it, never
before it was lived. A signature written the morning after is on the morning after, as before; a
signature written at 19:30 local on the day itself is listed by `show` on that day. Without
`--at`, `at` is now, unchanged. The readers print the moment in the record's local time (`signed
2026-06-09 19:30`), as they do for any signature. The readiness block and the crossing are
untouched.

What does not change: the page digest, the payload's fields, the hash of every line written
before. `signed-day/v1` is, with this amendment, still a new profile and not a frozen one: its
schema may change while this RFC is a draft, and it becomes frozen only by RFC 0031's process, a
reader, a fixture in both implementations, a schema pass and one dated amendment to that RFC.

## Amendment 3 — signing through the door

Dated 2026-10-12, after ADR 0022: *orchestrators reach the record only through the crossing: read tools
under the ceiling, and the few write tools the owner allows by name*, today the day's signature and its
note. Rule 1 said the MCP server would expose no tool that signs, now or later; this amendment replaces
that sentence and keeps its point. The owner still signs: an orchestrator that shows the owner the
Day page on a phone carries the owner's verdict back as `sign_day`, and only when the owner's own
`policy/crossing.json` names the tool under the `mcp` entry's `write` (docs/mcp.md, "Write tools"). The
tool has no implementation of its own: it calls the writer `day sign` calls, with the same validation of
ids against the page, the same `--at` rules, the same `--confirm none` and the same supersession, and
the line it writes is byte for byte the line the command writes with the same flags and `--at`,
`source` `manual` included. It holds the writer lock without waiting and refuses when another writer
holds it; the writer now reads the page and appends under one hold of the lock and reads the head again
before it appends, refusing when it moved, for the command and the tool alike. It refuses a day outside
the owner's write window (60 days unless the entry says otherwise), and an entry past its `until` allows
it no longer.

What does not change: the payload, the page digest, the readers and the crossing. A signature carried
through the door is a signature; nothing in the line says how it arrived, because the owner's reading of
the page is the same reading wherever they clicked.

## Amendment 4 — a re-sign keeps your confirmations

Dated 2026-10-18, the owner's decision for v1. Rule 4 said a signature without `--confirm` confirms every
line of the page not retracted, a re-sign as much as a first signature. The Day page's "Sign again" and
`day reflect --sign` never did: they kept what the standing signature said. `day sign DAY` and the tool
`sign_day` did, so the same owner signing the same day again confirmed a line they had left out, or one
added since that they had not read, depending on which way they signed. A confirmation is the owner's,
and a re-sign is not a reading of what they have not seen. The four ways are now one rule:

**Re-signing keeps the standing signature's confirmations.** A day with a standing signature (rule 3),
signed again without `--confirm`, confirms the lines that signature confirmed which are still on the page
and not retracted; a line added to the day since stays unconfirmed until the owner confirms it, but a line
the act itself writes is confirmed by it (an event the owner accepts with `--accept`, the reflection of
`day reflect --sign` and "Sign again"), as it is on a first signature. It keeps
the standing signature's dispositions on those lines and its note, as "Sign again" always has; what the
owner types wins: a disposition flag on a line replaces the one kept for it (and confirms the line, as
amendment 1 says), and `--note` replaces the note (`--note ""` clears it). A confirmed line retracted since, or no longer on the
page, is dropped, never refused. A standing signature that confirmed nothing is kept as nothing.

**`--confirm` is a fresh reading.** With `--confirm ID,ID`, `--confirm none` (amendment 2) or the new
word `--confirm all`, nothing is kept: the ids named, nothing, or every line of the page not retracted.
`all` goes alone, as `none` does: `--confirm all,4181` is refused in one sentence. A day not signed yet is
signed as before: without `--confirm`, the whole page; so is a day whose every signature was retracted, since it has no
standing signature to keep from (rule 3), and its new line supersedes nothing.

The tool `sign_day` takes the same rule through the same code (`confirm` absent keeps; `"all"` and
`"none"` are words), and still writes byte for byte the line the command writes; its answer carries
`kept`, the sentence the command prints about what it kept from the signature it supersedes.

*18 October 2026, the build chat's fix after S1's review:* through the door, `"all"` confirms only what the door can show, the page's lines at or under its ceiling (the `mcp` entry's `max_tier`), and the answer says how many lines above it were left unconfirmed (`2 lines above the door's ceiling left unconfirmed`, a count and never their content); the page signed is still the whole page, and `day sign --confirm all` and the Library's Sign, where the owner sees the whole page, are unchanged.

*19 October 2026, the owner's answer to #332's open question:* the door never confirms what it cannot show on a first signature either: `sign_day` without `confirm`, on a day not yet signed, confirms the page's lines at or under the door's ceiling, as `"all"` does, and says how many above it were left unconfirmed; `day sign` without `--confirm` and the Library's Sign still confirm the whole page.

What does not change: the payload, the page digest, the readers and the crossing (rule 5 gates on the
standing signature, not on its confirmed set). Every line written before this amendment stays as it was
written. `signed-day/v1` is, with this amendment, still a new profile and not a frozen one: its schema may
change while this RFC is a draft, and it becomes frozen only by RFC 0031's process, a reader, a fixture in
both implementations, a schema pass and one dated amendment to that RFC.

## Amendment 5 — a journey signed in one act

Dated 2026-12-16. The owner OK'd the proposal's three recommendations: a day already signed whose page has
not changed is skipped; the flag names stay; a dry run with `--expect` is enough of a reading. In his own words
the same day he added four changes, written into the text below: a signature written by a run says so in a
field of its own; `--confirm all` is refused in a run, like the other one-page flags; the dry run shows, per
day, the count of open promises and requests made that day, and signing closes none of them; and a run is the
owner's own act, by hand, which no schedule and no agent runs. The owner is going
through the record journey by journey, years of it, and today signs one day at a time: a fortnight away is
fourteen commands. Rule 1 names `logbook day sign` the one producer (and the door's `sign_day`, amendment 3),
and every rule above is about one page: one reading, one signature. This amendment lets one act write the
signatures of a run of days, and adds one optional field that says a signature was written so.

**A run is the owner's own act, by hand.** No schedule, no agent and no door runs it: the MCP server has
no tool for it, `sign_day` takes no run, and the writer signs only at a terminal (its standard input is
one), so a job, a pipe or an agent's shell is refused in one sentence with nothing written. The dry run
writes nothing and may run anywhere.

**What it signs.** Two runs of days, both derived by the readers that already exist and never written:

- a **journey**: a trip as `show trips` derives it (`trips.trips`, the id `trip:<start>:<end>`), its days
  from `start` to its return day `until`, both included (the return day is the trip's: its flights out are
  dated on it);
- a **home stretch**: the days after one journey's return day and before the next journey's first day,
  both excluded; before the record's first journey, from the record's first day; after its last, up to
  yesterday. A stretch with no day in it signs nothing and says so.

Today is never in the run (the day is not over), nor is a day after it.

**The writer.** Still `logbook day sign`, with a run in place of the day: `logbook day sign --journey
trip:2026-06-09:2026-06-14`, `logbook day sign --home-after trip:2026-06-09:2026-06-14` (the stretch that
follows that journey) and `--home-before ID` (the stretch that ends the day before it starts, the only way to
name the stretch before the first journey). One run per act: two of these flags, or one beside a day, are
refused. The id is the one `show trips` and the journeys shelf print; a journey that the
record no longer derives (the track changed and the trip with it) is refused in one sentence, naming the
trips nearest to it.

**One signature per day, the same reading.** For each day of the run, in day order, the act writes the
`signed-day/v1` line `logbook day sign DAY` writes over the same page at the same moment, through the same
code (`sign_again.again` then `signing.sign`), with one field more, `run` (below): the same page and digest,
the same pencil
rule (a draft, a derived note, a line of source `description` or `mcp` is never confirmed), the same
supersession, and amendment 4's rule for a day signed before, which keeps what its standing signature
confirmed and still on the page, its dispositions and its note, and confirms nothing added since. A day not
signed yet confirms its whole page but pencil, as `day sign DAY` does. No new profile, and no line for the run itself.

**A signature says it was written by a run.** The payload gains one OPTIONAL field:

| Field | Type | Req | Meaning |
|---|---|---|---|
| `run` | object | MAY | present only on a signature a run wrote: `{ kind, trip, first, last }`, `kind` `journey` or `home`, `trip` the journey's id the run was named by (for a home stretch, the journey it follows or precedes), `first` and `last` the run's first and last day. A signature `day sign DAY`, `day reflect --sign`, the Library's Sign or `sign_day` writes has none |

So a later reader tells a day read alone from a day signed in a run. A run's signature is otherwise
byte for byte the one `day sign DAY` writes over the same page at the same moment. The field is optional,
so every line written before stays valid and its hash does not move; it is not in the page digest. A day
signed in a run and then signed alone carries no `run` on its new signature; one signed alone and then in
a run carries it. `show` says `in a run` on the signature's row, `day` after the signed time, and `day
--json` carries it under `signed.run`, a key there only on such a signature, so every other Day's object
is unchanged.

**What a run takes, and what it refuses.** A run takes `--at` (one moment for every signature it writes,
checked by amendment 2's rule against each day; a run's days are all past, so only the clock check and the
shape bite), `--dry-run`, `--include-unready` and `--expect` (below). The flags that name lines or speak for
one page are refused beside a run, each in one sentence and nothing written: `--confirm` in every form
(`all`, `none`, ids: a fresh reading of a page is a reading of that page alone), `--kept`, `--missed`,
`--dropped`, `--carried`, `--note`, `--accept`, `--keep`, `--mend`, `--revisit`, `--word`, `--done`,
`--tomorrow` and `--let-go`. Those are a reading of one page; the owner signs that day alone with them, before
or after the run. `day reflect` and the door's `sign_day` take no run.

**Which days are signed, which are skipped.** Each day of the run is one of:

| State | What the run does |
|---|---|
| unsigned | signs it |
| signed, `page_matches` false (the day grew, or `day_start` moved its lines) | signs it again, keeping (amendment 4) |
| signed, the page unchanged | skips it, `signed, unchanged`: a second line would say nothing new; `day sign DAY` still re-signs it alone |
| not ready (the Day's `readiness.ready` is false: a usual source has not delivered) | skips it, listing the class and the source missing, unless `--include-unready` |

Readiness stays advice, never a gate on `day sign DAY` (the section above); a run only uses it to choose
which days to leave for the owner to look at, because a run is where an unread gap would slip through. The
empty day (no line on it) is signed like any other: an empty page, digest over nothing, as rule 4 allows.

**`--dry-run`.** Reads the run and prints, writing nothing: per day, its state from the table, how many lines
it would confirm of how many on the page and how many are pencil, the signature it would supersede, amendment
4's sentence about what it keeps, how many promises and how many requests made that day are open (as
`logbook promises --open` lists them; a run closes none of them, since a run gives no disposition, and the
owner disposes of them on that day alone), and why a skipped day is skipped; then the totals (`would sign 12, re-sign
1, skip 2: 1 signed and unchanged, 1 not ready`), and the run's digest, the SHA-256 of the canonical JSON of
the list of each day to be signed with its page digest. A run given `--expect DIGEST` (the dry run's) signs
only when the pages it reads under the lock give that same digest, and is refused in one sentence otherwise:
the pages signed are the pages the owner reviewed, not pages that grew between the review and the click.
`--expect` is optional, as `--at` is.

**One lock, all checked first.** Every refusal above is checked before the first line is written. Then,
under one hold of the writer lock, each day's page is read and its line appended, in day order, with the
head read again before each append as `signing.sign` does; the run's own signatures are on no page, so they
never change a later day's digest. A busy record (`--no-wait`, another writer) is refused in one sentence
and nothing is written. An append that fails partway (a full disk) stops the run: the days written are
signed, each a whole signature, the rest are not, and the command says which; running it again picks up
the rest, since a day signed and unchanged is skipped. The chain is append-only; there is no undo but
retracting each signature (`repair retract SEQ`), as for any signature.

**What it prints.** One row per day as the dry run does, with the seq of each line written, and the totals.
`--json` carries the same: `run` (`kind` `journey` or `home`, the trip id, `first`, `last`), `days` (each with
`day`, `state`, `line`, `seq`, `confirmed`, `lines`, `pencil`, `supersedes`, `kept`, `skipped`, `promises_open`,
`requests_open`), `totals` and `digest`.

What does not change: the payload but the optional `run`, the page digest, rule 3's standing signature, the crossing
(rule 5 gates on the standing signature of each day, however it was written), the door and the Library's
Sign. Every line written before this amendment stays as it was written. `signed-day/v1` is, with this
amendment, still a new profile and not a frozen one.

## Amendment 6 — a journey signed from the Library

Dated 2026-12-22, on the owner's word that a journey may be signed from his phone and the count of days
signed shown on the page. It changes one rule of amendment 5: a run is no longer signed at a terminal
only. The Library signs a **journey** too, from that journey's own signing page. No field, profile,
digest or signature changes, and every line written before stays as it was written.

- **The page is the dry run.** `/journeys/FIRST/LAST/sign` shows each day of the journey as `--dry-run`
  says it, each a link to its Day, and one button. Reading it writes nothing.
- **The digest is required.** At the command line `--expect` is optional; the page's form always carries
  it, and the server signs exactly the pages shown or, when one changed since, nothing.
- **Whose hand.** The form is answered as every form of the Library is: from this machine's own pages, or
  from the phone the owner named (ADR 0024). It is still the owner's own act: no schedule and no agent
  runs it, no MCP tool signs a run, and `sign_day` takes none.
- **Every line or none.** A signature speaks for the whole page, so a Library that reads through a tier
  gate, and an exported site, offer no signing of a journey.
- **What stays at the terminal.** Home stretches (`--home-after`, `--home-before`) and `--at`.
- **The count.** The days signed out of the record's days, as `show progress` counts them, stand on Life,
  on a journey's page and on its signing page: two numbers, never a percentage, a bar or a streak.

## Conformance

`conformance/sample-logbook` carries one `signed-day/v1` line, the first day of the week signed on its last evening, as its 32nd line; the sealed sample carries the same, with the page digest the sealed lines give (a sealed line's hash is of its reference, so the two samples' digests differ, as their heads do). An implementation that reproduces the head reproduces the line; one that carries `show` prints `signed` in the first day's header. Neither sample carries `dispositions`: the field is optional, and the heads recorded before amendment 1 stand.

## What this changes in SPEC §3.2, when adopted

Nothing in §2–3. In §3.2.1 (`show`), one sentence: the header says whether the day is signed. In §3.2.7, the Day's output gains `signed` and `readiness` as above; `days` is unchanged. The profile joins the tier-1 row of §4 and the draft list of `rfcs/README.md`; it freezes by RFC 0031's process, with a fixture under `conformance/profiles/signed-day/`, once a second reader exists.

## Notes

- **Why the digest is over hashes and not over text.** The owner saw text; two implementations print different text for the same day (SPEC §3.2.1: a reader's own). Hashes name the lines by content and are the same everywhere. What is verified is *which lines, with which content, were on the page*, which is what a signature should bind.
- **Why tier 1.** The crossing must be able to carry the signature with the day, to a member who crosses at tier 1 only; a tier-2 signature would be held back and the member could not tell a signed day from an unsigned one. Hence the line names nothing a line said, and the note is one line the owner writes knowing it crosses.
- **Why `at` is the signing moment.** The line records an act; the act happened when it happened (SPEC §2: `at` is when the thing happened). The day it names is in the payload, where the index and the readers look.
- **Why a gate on the crossing and not a tier.** Tier says how private; signed says whether read. A tier-3 line on a signed day still never crosses without the policy and `--tier 1,2,3`. The two gates are independent and both are the owner's.
- **Why readiness has no network.** Whether a source *should* have delivered is a question about the record's habit, not about the source's server. A source that is reachable and silent and one that is down look the same from the record, and the record is what is signed.
- **Why `none` is a word and not an empty flag (amendment 2).** `--confirm ""` is what a shell
  produces from an empty variable, and a signature that confirms nothing by accident is worse than
  one refused; the owner types the word. And it goes alone because a disposition confirms its
  line: `--confirm none --kept 4181` would confirm one line and say it confirms none.
- **Why five minutes and why not before the day (amendment 2).** A phone and a laptop disagree by
  seconds, not hours; a moment further ahead is a wrong clock or a wrong zone, and a signature
  from the future would stand ahead of the page it signs. A moment before the day starts is a
  moment at which the page was empty by definition.
- **Why a disposition is on the signature and not a line of its own (amendment 1).** The owner learns what became of a commitment while reading the day it was made, and that reading is the signature. A `task/v1` line (RFC 0016) says a task was done; a disposition says what the owner saw on the page, four words, by line id, in the one line that is already about the page. `promises done` remains for a promise closed on any other day, and the two never contradict: a task line closes a carried promise as it closes any other.
- **Why a re-sign keeps and does not ask (amendment 4).** The owner who signs a day again has
  usually come back for one thing: a line that came in late, a commitment they now know the end of.
  Confirming the whole page again would confirm the late line unread; confirming nothing would undo
  the reading they did. Keeping what they said and adding nothing is the one choice that never
  speaks for them, and `--confirm all` is one word away when the whole page is what they mean.
- **Why a run writes one line per day and not one line for the run (amendment 5).** Every reader, the
  crossing's gate and `signed_within_days` ask a day for its standing signature; a run line would be a second
  shape every one of them, and a second implementation, must learn, and retracting one day of it would mean
  retracting the run. N signatures each carrying `run` keep every reader as it is and still let one that cares
  tell a page read alone from a page signed in a run (the owner's change of 16 December).
- **Why a run skips a signed, unchanged day (amendment 5).** Its standing signature already says what a
  re-sign with amendment 4 would say; a second line adds a seq and refreshes `signed_within_days` without a
  new reading. The owner who wants the refresh signs that day alone.
- **Why exactly four values.** Kept and missed are the two outcomes; dropped is the owner's decision that there is no outcome to wait for; carried is the one that keeps the promise open. A fifth word would be a comment, and the note is for that.
