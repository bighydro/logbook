# The signed day

Agents draft. The owner signs. Only signed days cross.

A record fills itself: the tracker writes the points, the mail import writes the threads, a
calendar sync writes the entries, and an agent with MCP may run the adapters and draft. None of
that is you reading the day. The signed day is: you open the page, you read it, and you say *these
are the day's facts*. That sentence is one line in the chain, and it is the gate on what leaves the
record.

```bash
logbook show 2026-06-09                 # read the page; the header says `unsigned`
logbook day 2026-06-09                  # the Day: the readiness row says whether every usual source is in
logbook day sign 2026-06-09             # sign it: every line on the page is confirmed, pencil aside
logbook day sign 2026-06-09 --confirm all          # signed before: confirm the whole page again
logbook day sign 2026-06-09 --note "Quiet day. The call with Kari was the thing."
logbook day sign 2026-06-09 --confirm 4181,4183   # only these lines, by seq or id as `show` lists them
logbook day sign 2026-06-09 --kept 4181 --carried 4183   # and what became of the commitments on them
logbook day sign 2026-06-09 --confirm none               # nothing on the page is a fact of the day
logbook day sign 2026-06-09 --at 2026-06-09T19:30:00+02:00   # signed when you clicked, not when this ran
logbook day reflect 2026-06-09 --audio evening.m4a --sign      # or close it by voice (below)
logbook serve                           # or on the Day page: Reflect, tick, Sign (below)
logbook show 2026-06-09                 # the header now says `signed 2026-06-10 08:15`
```

## What signing writes

One line, `signed-day/v1` (RFC 0034, `docs/rfcs/0034-the-signed-day.md`), tier 1, source
`manual`, appended through the same `append` every other line goes through. It carries:

- the day signed, and you as its subject (the record's `owner_id`);
- the ids of the lines you confirmed, in the page's order: every line on the page but pencil
  (below) unless `--confirm` names some, or none at all with `--confirm none` (below); a day you signed before
  keeps what you confirmed then (below);
- the digest of the page as shown: the SHA-256 over the hashes of the lines the page listed, in
  order. Not over the text: the words are a reader's own, the lines are the record's. Anyone with
  the record recomputes it, and a day that grew after you signed is seen to have;
- an optional one-line note, in your words, tier 1 because it crosses with the day;
- when the day was signed before, the id of the signature this one supersedes;
- optionally, what became of the commitments on the page (below): by line id, `kept`, `missed`,
  `dropped` or `carried`.

It rewrites nothing. A day that was wrong is corrected the way the record corrects anything, by
new lines, and then signed again; the later signature stands and the earlier stays in the chain.
Retracting a signature (`repair retract SEQ`) leaves the earlier one standing, or the day unsigned.

**Signing again keeps your confirmations** (RFC 0034 amendment 4). A day you signed before, signed
again without `--confirm`, confirms what the standing signature confirmed and is still on the page, not
retracted; a line added to the day since stays unconfirmed until you confirm it, so signing again never
confirms a line you have not read (a line the act itself writes, an event you `--accept` or the reflection
you sign with, is confirmed by it). The dispositions and the note come along too, and whatever you type
wins: `--kept 4183` on a line the earlier signature said was carried makes it kept, `--note` replaces the
note and `--note ""` clears it. `day sign` says what it kept (`keeps from the signature it supersedes (#812): 14 lines confirmed,
kept 1, the note`). `--confirm all` confirms the whole page, `--confirm none` nothing, and `--confirm
4181,4183` just those: each is a fresh reading and keeps nothing. The Day page's *Sign again*, `day
reflect --sign` and the door's `sign_day` follow the same rule.

Only you sign: here, on the Day page of `logbook serve`, or through the door when you allow it
(below).

## Signing on the Day page

`logbook serve` is the Library, and its Day page is your own Sign path. At its foot, *Reflect and
sign* takes your reflection (typed, the day's Wispr Flow draft offered prefilled, or a recording
where this machine can hear one), shows the proposals the rules read in it as boxes, none ticked,
and Sign signs the day through the code `day reflect --sign` runs: the ticked delegations written as
notes, then `signing.sign` with every line on the page confirmed but pencil, your reflection among them, and
the ticked dispositions in the signature. The line is byte for byte what `logbook day reflect DAY
--sign --accept N,N` writes for the same reflection and ticks. A day you signed before is signed
again, the new line superseding the standing one and keeping what it said, and the page then shows
the signature with its page digest. It answers this machine only, and nothing is written until you
click ([serve](serve.md#reflect-and-sign)).

It needs no policy. The page is not the door: it never reads `policy/crossing.json`, and the `write`
list there may stay empty. The Purser, the orchestrator that builds your Day page elsewhere, remains
an alternative front door, through `sign_day` below, and only when you name the tool in that list.

## Signing through the door

An orchestrator that builds your Day page somewhere else, on a phone or a VPS, used to print a `day sign`
command for you to run by hand. When you name it in `policy/crossing.json`, `{"mcp": {"max_tier": 1,
"write": ["sign_day", "note_day"]}}`, it carries your verdict back itself through the MCP tool `sign_day`
(ADR 0022, RFC 0034 amendment 3): the same arguments as the flags, `confirm`, `kept`, `missed`, `dropped`,
`carried`, `note` and `at`, the same checks, the same supersession, through the same code, and the same line
`day sign` would have written, byte for byte. It never waits for another writer and never signs a day more
than 60 days back (`write_window_days`); without the entry it is refused in one sentence. Its companion
`note_day` keeps the proposals and your notes on the day as `note/v1` lines, so the page can be rebuilt from
the record alone ([the MCP server](mcp.md#write-tools)).

## What the readers say

`logbook show DAY` prints the state in its header, `2026-06-09  unsigned` or `2026-06-09  signed
2026-06-10 08:15`, and lists a signature on the day it was written as any line. `logbook day DAY`
prints the same after the weekday, with `, the page has changed since` when a line was added to
the day after you signed, and carries it in `--json` under `signed`: when, which line, how many
lines were confirmed and on the page, the page digest, whether the page still matches, the note.

## Dispositions: what became of the commitments

A page has commitments on it: a note that says "I'll send the mooring photos by Friday", a
transcript in which you said you would book the crane. The evening you sign the day is when you
know what became of them, so the signature can say so (RFC 0034, amendment 1):

```bash
logbook day sign 2026-06-09 --kept 4181 --missed 4190 --dropped 4192 --carried 4183,4185
```

Each flag takes lines by seq or id as `show` lists them, and a line given one is confirmed by that,
whatever `--confirm` says. The four words:

- **kept**: it was done. `promises` closes it.
- **missed**: it was not, and you say so. `promises` closes it and says `missed on 2026-06-09`.
- **dropped**: you let it go on purpose. `promises` closes it, with nothing to flag.
- **carried**: still open, taken to a later day. `promises` keeps it open; you dispose of it when you
  sign the day it was kept or missed on.

A line that is not on the page, a retracted line, a line named twice (in one flag or two, by seq or
by id) and a flag that names no line are each refused in a sentence, and nothing is written. The
field is optional: a signature without it is what it always was.

On a signed day `logbook day` prints the symbol before each line you disposed of, on the line's
own row: ✓ kept, ✗ missed, – dropped, → carried; an unsigned day, and a line given none, print as
before. `--json` carries the map under `signed.dispositions`. `show` lists the counts on the
signature's row (`kept 2, missed 1`). `logbook promises` reads the standing signature of each
promise's day: kept and dropped are done, missed is done and flagged, carried is open, and
`--open` hides the first three. The crossing carries the field with the line.

## Confirming nothing, and the moment you signed

Two things a day signed from a phone needs (RFC 0034, amendment 2).

**`--confirm none`.** You read the page, you untick every proposed fact, and the day is still
signed: the line carries an empty `confirmed`, the page digest is still over what you were shown,
and the header says `signed` as for any signature. The day's lines cross with it, as the lines of
any signed day do: the gate is the signature, not the list. The word goes alone: `--confirm
none,4181` and `--confirm none --kept 4181` are each refused in one sentence, because a line given
a disposition is confirmed by that. `--confirm ""` is still refused as naming no line, so an empty
shell variable never signs a day by accident; you type the word.

**`--at RFC3339`.** The signature carries the moment you clicked, not the moment the command ran:
`--at 2026-06-09T19:30:00+02:00`, with an offset or `Z`, stored in UTC like every `at` in the
record and shown by `show` and `day` in the record's local time (`signed 2026-06-09 19:30`). Three
things are refused, each in a sentence with nothing written: a moment that is not RFC 3339 with an
offset or `Z` (the message shows the shape); a moment more than five minutes ahead of this
machine's clock (a phone runs a few minutes fast, never hours); and a moment before the day you
are signing starts, in the record's zone. Without `--at`, the signature is at now, as before.

**When the day begins at `day_start`.** The day starts where the record says it does
([settings](settings.md#where-your-day-begins-day_start)), and `--at` is checked by the same rule
the index puts every line on its day by, so the moment you sign and the page you sign agree. With
`"day_start": "06:00"`, 01:30 on the 10th is still the 9th: `day sign 2026-06-09 --at
2026-06-10T01:30:00+02:00` signs the 9th, whose page is its lines up to 06:00 on the 10th, the
lines `day 2026-06-09` shows, and the same moment for the 10th is refused, since the 10th has not
begun (`--at … is before 2026-06-10 starts at 06:00 in Europe/Oslo`). The check is made when a
signature is written and never again: a signature already in the record stands as it was written,
even one whose moment would be too early under a boundary set later. No signature records the
boundary it was signed under; one written before `day_start` was set was signed under midnight.
Its page is read under the boundary the record has now, so a page the move changed reads `the
page has changed since` until you sign it again (RFC 0036).

## Closing the day by voice

At the end of the day you say a few sentences about it: what went out, what did not, what you will do
tomorrow, what Ola should do. `logbook day reflect` makes that the close of the day. The words become
part of the record, and what you said about your commitments, and about what others should do, is
proposed to you, so that the day can be signed with it in one go.

```bash
logbook day reflect 2026-06-09 --audio evening.m4a        # a recording, heard on this machine
logbook day reflect 2026-06-09 --text "The photos went out. Ola should book the ferry."
logbook day reflect 2026-06-09 --mic 60                   # on macOS: sixty seconds from the microphone
logbook day reflect 2026-06-09                            # the Wispr Flow dictation that begins with "reflect"
logbook day reflect 2026-06-09 --from-wispr               # take that dictation as it is
logbook day reflect 2026-06-09 --dry-run                  # what it would write, and nothing written
logbook day reflect 2026-06-09 --sign --accept 3,6        # sign the day with the proposals you accept
```

**The reflection** is one `note/v1` line on the day (RFC 0010: tier 2, as every note is, whoever writes
it), source `reflect`, with `reflection` in its `labels`, the same convention `note_day` uses through the
door, and written through the same code. `--text` is typed; `--audio FILE` is heard by the local whisper
engine of the `openlogbook[transcribe]` extra, exactly as `derive transcripts` hears a voice memo: nothing
leaves the machine, the hub is offline while it listens, and a model that is not on the machine stops the
command until you run it once with `--fetch-model`. Without the extra, `--audio` says which extra to
install; `--text` always works. `--mic SECONDS` records from the default microphone on macOS with ffmpeg,
then hears it the same way, and keeps no recording; elsewhere, without ffmpeg, or with no microphone, it
says so in a sentence. The reflection is printed back a sentence a line, numbered. Without `--sign`,
nothing else is written. The same words already on the day are not written twice: run the command again
and it reads the reflection that is there.

**The Wispr Flow convention.** If you dictate with Wispr Flow all day, there is no new habit: a dictation
that begins with the word *reflect* is the reflection. The first word counts, in any case, after any
spaces and punctuation: "Reflect: a long day on the water...", "reflect, the photos went out...". The
word must be *reflect* itself; "reflection" or "reflecting" does not count, and neither does the word
later in a dictation. `logbook day reflect DAY` with no input offers the latest such dictation of the day
as the draft, without that word: on a terminal you answer y to take it, e to type it again as it should
read, or n to leave it; elsewhere it prints the draft and writes nothing until you say `--from-wispr`.
`--from-wispr SEQ` takes the dictation with that seq instead. The note keeps the dictation's id under
`extra.dictation` and the moment you spoke as its `at`, and a dictation taken up is not offered again.
The dictation itself stays what Wispr Flow made it, tier 3; the reflection is a note and tier 2, because
you confirmed it as one.

**The proposals** are read out of the reflection by rules, no model, with the cue tables `promises` uses,
and printed numbered, each with its evidence; every one is a guess until you accept it:

- **commitment** — a sentence that reads as your promise: "I'll fix the bilge pump on Saturday", "ich
  werde die Rechnung morgen bezahlen", with the day its date phrase names. The reflection is a note in
  your words, so `promises` lists it from the reflection itself; accepting it writes nothing more.
- **delegation** — what someone else should do: "ask Ola to ...", "tell Ines to ...", "Ola should ...",
  "Ola must ...", "Ola soll ...", "frag Ines, ob ...", "Ola, can you ...", with the name as you said it.
  A name is a capitalised word or two that is not a pronoun or a day and does not follow an article ("Die
  Fähre soll ..." asks no one). Accepted, it is one more `note/v1` line on the day, label `delegation`,
  `extra.to` the name and `extra.reflection` the reflection's id: no profile `promises` reads requests
  from fits a request you make of someone else, so it is a note, in your words.
- **kept, missed, dropped, carried** — a sentence that says what became of a commitment already on the
  day's page: "went out", "done", "sent" for kept; "didn't", "not yet" for missed; "drop", "forget it"
  for dropped; "tomorrow", "next week" for carried; and their German ("erledigt", "noch nicht", "vergiss
  es", "morgen"). The first such word in a sentence decides. The sentence must also be about the
  commitment: its words and the commitment's (casefolded, three letters or more, a plural *s* dropped,
  function words, days and the disposition's own words left out) overlap by a Dice coefficient of 0.5 or
  more, `reflect.MATCH`; the best match wins. "The mooring photos went out to the harbour office" matches
  "I'll send the mooring photos to the harbour office by Friday" at 0.89; "The harbour office sent a
  letter about the berth fee" shares two of its five words with it, 0.4, and is no reference. Accepted, the
  disposition goes into the signature.

**`--sign`** signs the day after the proposals are printed, in one go, through the same `signing.sign`
`day sign` calls. You say which proposals you accept with `--accept N,N` (or `--accept none`); on a
terminal it asks y or n for each delegation and disposition, and q stops with nothing written. Without a
terminal and without `--accept`, it prints the proposals and refuses, writing nothing. Then, under one
hold of the writer lock: the reflection is written (unless it is on the day already), each accepted
delegation is written, and the day is signed: the reflection and the delegations among the lines
confirmed, the accepted dispositions in the signature, and `--at` (the moment you spoke, with an offset or
`Z`, on the day) as both the reflection's moment and the signature's. The signature is byte for byte the
one `day sign DAY --kept ... --at ...` writes over the same page. A day you signed before is signed again,
superseding the standing signature as RFC 0034 allows, and keeping what it said: the lines it confirmed
that are still on the page, its dispositions (an accepted one wins on a line they share) and its note,
with the reflection added. Two accepted proposals that give one line two dispositions, a number no
proposal has and a moment off the day are each refused before anything is written. Another writer
holding the record (with `--no-wait`) and a head that moved while the page was read are the store's own
errors, said in one sentence; nothing is retried. `--note`, `--confirm` and the four disposition flags
stay with `day sign`.

**Where it shows.** `logbook day` prints the reflection in a section of its own, labelled `reflection`
with the time you spoke: your words in your voice, below the header and above the record, the timeline
and everything after it. The Day page of `logbook serve` shows it the same way, under *Reflection*, and
at its foot lets you write it and sign the day with it ([above](#signing-on-the-day-page)).
`day --json` carries it under `reflection` (`line`, `seq`, `at`, `at_local`, `source`, `text`), a key
that is there only on a day that has one, so every other Day's object, the conformance sample's among
them, is unchanged. The latest reflection standing is the one shown; retract it and the one before it
stands. The reflection is still a note of the day like any other: `show` lists it, and the MCP tool
`day_lines` returns it as it returns every note, under the ceiling.

## Events the dream proposed

When the morning's dream proposed events for the day ([the dream](dream.md#proposed-events)), `day sign`
and `day reflect` list them, numbered: from 1 under `day sign`, after the reflection's own proposals
under `day reflect`. Nothing of them is written until you say so:

```
logbook day sign 2026-06-10 --accept 1                       # write the dinner, then sign
logbook day reflect 2026-06-10 --text "..." --sign --accept 2,4
```

Each one you accept is one `event/v1` line, source `owner`, written before the signature and under the
same hold of the writer lock, and confirmed in it. A number that names no proposal, a proposal confirmed
already, one whose lines left the page since the dream, and `--confirm none` beside an accepted event are
refused before anything is written. On a terminal, `day reflect --sign` asks y or n for each open
proposal, the events among them.

The events listed are those of the draft the Day shows. A draft the `dream` entry of the crossing policy
no longer allows is withheld with its proposed events ([the dream](dream.md), *When the entry changes*):
none of them is listed, and `--accept` naming one is refused with the reason. When an earlier draft the
entry still allows stands in on the Day, its own proposals are the ones listed. An event you accepted
before the entry changed stays in the record: it is your line, not the model's.

## Keep and sign

Pencil is what a model or an agent wrote, and no signature confirms it, however it is signed
(`day sign`, `--confirm all`, `day reflect --sign`, the Library's Sign, an agent's `sign_day`): the
dream's draft, a note a model derived (a photo's description, a meeting's summary: `extra.derived`),
and any line with source `description` or `mcp`. Naming one in `--confirm` or a disposition, by id or
by its seq however written, is refused before anything is written; a disposition a signature made
before this rule gave one is not carried into the signature that supersedes it. The page's digest
still covers pencil: you signed what you were shown.

The dream's draft is pencil: nothing in it is yours until you keep it ([RFC
0043](https://github.com/bighydro/logbook/blob/main/rfcs/0043-the-day-page.md), §5). `logbook day DAY`
numbers what you can keep, after the proposed events: each proposed link keeps its own number (`link 2`), and each sentence learned, decided, about
an idea, and the photo of the day is numbered after the last proposal, at the end of its row (`keep
3`). The numbers are the draft's, so they read the same under `day sign` and `day reflect`.
`day sign` and `day reflect --sign` keep them, and more, before they sign:

```
logbook day sign 2026-10-20 --keep 3,5,2 --word calm
logbook day sign 2026-10-20 --keep 4 --revisit 4=2026-11-20 --mend 4="Kari sails on Saturday, not Sunday."
logbook day sign 2026-10-20 --done 1 --tomorrow 2 --let-go 3
logbook day reflect 2026-10-20 --text "..." --sign --accept 1 --keep 3 --word steady
```

- **`--keep N,N`**: a sentence learned, decided or about an idea becomes one `note/v1` line on the day,
  labelled `learned`, `decision` or `idea`, with `extra.from` the draft's id, `extra.segment` its part
  and place among the draft's sentences, and `extra.proposal` its part and the draft's words (so a
  later draft that says the same is shown kept, not proposed again); an idea's note carries the idea's
  id (`extra.entity`). A link becomes the `entity/v1` line `review idea` (or `review org`) writes for it,
  binding what the line shows to the entity, with `extra.from`. The photo of the day becomes a star
  with the sentence as its note, as `logbook star` writes one (a `keeper/v1` of lane `memory`).
- **`--mend N="…"`**: keep a sentence in your own words; the note carries them, and `extra.from` still
  names the draft.
- **`--revisit N=YYYY-MM-DD`**: on a decision you keep, the day it comes back: `extra.revisit`, a day
  after the day you sign, which Looking back reads.
- **`--word WORD`**: the day in a word, one of your own, as a `note/v1` labelled `word`. One word, not a
  number, and one a day: a re-sign keeps the first, and to change it you retract it (`logbook repair
  retract SEQ "another word"`) and sign again with `--word`.
- **`--done T,T`, `--tomorrow T,T`, `--let-go T,T`**: the plan's tasks of the day answered, by the
  numbers `logbook show plan DAY` prints. Each answer is one `note/v1` labelled `task`, the task's title
  its text ([the plan](plan.md#what-the-record-answers)).

Everything is checked before the first line is written, and one refusal writes nothing, in one
sentence: a number the draft does not give, an event (`--accept` writes it), a sentence with nothing
under it, one kept already, a photo starred already, `--mend` or `--revisit` for a sentence you did not
keep, a revisit that is not a later day, a word that is two words or a number, a second word on the day,
a task given two answers, one `show plan` does not list, one answered already. Then, under one hold of
the writer lock, the lines are written in that order (the sentences, the links, the photo, the word,
the answers), after the events you `--accept` and, under `day reflect`, after the reflection and before
its delegations (RFC 0043 §5); then the signature, which confirms them. Signing again keeps them, as it keeps any line it
confirmed, and never writes them twice. A busy record (another command writing) is said in one
sentence and nothing is written. Bare `logbook day DAY` refuses these flags; `day reflect` takes them
only with `--sign`.

**A signature never confirms the draft** (RFC 0043 §6 rule 3). A draft line on the page, the evening's
dream of the day, is left out of `confirmed` by `day sign`, `--confirm all`, `day reflect --sign`, the Day
page's Sign and the door's `sign_day`; `--confirm` or a disposition that names it is refused. The page
digest still covers it, so you signed what you were shown. A day signed before this rule that confirmed
its draft loses it on its next signature.

The Day page keeps and signs the same from one form, *Keep and sign*, in its evening shape and when a
signed day is signed again: every box, field and choice is one of these flags, and the page writes
these lines byte for byte ([serve](serve.md#keep-and-sign)). `--mend` stays at the command line.

`day sign` also takes **`--keep-sender ADDRESS[,ADDRESS]`**: senders of the day's mail your junk rules held
back, as the Day page lists them under *Held back*, each kept with one `keep` fate before the signature,
so their mail crosses from then on ([serve](serve.md#held-back), [Hold](hold.md#sender-fates)). A sender
the day did not hold back, or one kept already, is refused and nothing is written.

`--keep` sits one letter from `--kept`, the disposition: `--kept` says what became of a commitment on
the page, `--keep` keeps the dream's pencil in ink. The door's `sign_day` takes neither `--keep` nor
any of these: agents propose, you keep.

## A journey in one act

Going back through years of record, a fortnight away is fourteen evenings of `day sign`. A run signs a
whole journey, or the home days between two, in one act (RFC 0034 amendment 5):

```bash
logbook show trips                                               # the journeys and their ids
logbook day sign --journey trip:2022-01-03:2022-03-31 --dry-run  # every day: what it would write, nothing written
logbook day sign --journey trip:2022-01-03:2022-03-31 --expect 7ab3c37c…   # sign exactly the pages the dry run showed
logbook day sign --home-after trip:2022-01-03:2022-03-31         # the home days until the next journey
logbook day sign --home-before trip:2022-11-03:2023-07-31        # the home days before it (the first stretch too)
```

- **Which days.** A journey runs from its first day away to its return day; a home stretch from the day
  after one journey's return day to the day before the next one starts (from the record's first day,
  before the first journey; up to yesterday, after the last). Today is never in a run.
- **One signature per day.** Each day gets the signature `day sign DAY` writes over the same page: the
  whole page but pencil on a first signature, and on a day signed before, what its signature confirmed
  (a line added since stays unconfirmed), its dispositions and its note. One field more, `run`, says the
  signature was written by a run, so a day read alone and a day signed in a run can be told apart; `show`
  and `day` say `in a run`.
- **Skipped days.** A day signed and unchanged since is skipped: a second line would say the same. A day
  whose usual sources are not all in (*readiness*, below) is listed with what is missing and skipped,
  unless you add `--include-unready`.
- **The dry run.** `--dry-run` prints every day: sign, re-sign or skip and why, how many lines it would
  confirm, how much pencil is left out, and on every day, a skipped one too, the promises and requests
  made that day that are still open (or that none is).
  A run closes none of them: settle them on that day alone (`--kept`, `--missed`, …). It ends with the
  command that signs exactly these pages: `--expect DIGEST` refuses, writing nothing, when a page changed
  since. `--json` gives the same as one object.
- **What it refuses.** `--confirm` in every form, `--note`, the four dispositions, `--accept` and the keep
  flags each speak for one page, so beside a run each is refused in one sentence; sign that day alone with
  them, before or after. Two runs at once, or a run beside a day, are refused too, and `day reflect` takes no run.
- **By hand.** A run is your own act: the command signs only at a terminal. A schedule, a pipe or an
  agent's shell is refused with nothing written, and no MCP tool runs it; the dry run runs anywhere.
- **From the Library, and your phone.** A journey's page in `logbook serve` leads to *Sign this
  journey*: the dry run, and one button that signs exactly the pages shown
  ([serve](serve.md#sign-a-journey)). Home stretches stay at the command line.

Everything is checked before the first line is written (the moment `--at` against every day, the digest),
then every day is signed under one hold of the writer lock, in day order.

## Readiness: is the day all in?

Before signing you want to know whether everything that usually arrives has arrived. The Day's
`readiness` row says, for six classes of source, whether the day has lines of it and which usual
sources have not delivered:

```
  readiness     mail none · message present · meeting none · location present, missing dawarich · photo present · calendar present
```

The classes are mail, message, meeting (a transcript), location, photo and calendar. A source is
*usual* for a class when it delivered that class on four in five of the logged days of the last
four weeks and `policy/import.json` has not disabled it. `none` means nothing is in and nothing
usually is; `missing <source>` names what has not come. It is computed from the record and the
policy alone: no connection is opened, nothing is written. It is advice, not a gate: sign a day
with the tracker missing when you know the phone was off.

## The gate on the crossing

`logbook export crossing` (RFC 0005, the package a member of your circle pulls) crosses, by
default, only the lines of days you have signed: a line's day is the local day of its `at`, and a
signature crosses with the day it signs. The console says how many lines were held back on
unsigned days, and `--unsigned` crosses them too. The tier ceiling (ADR 0016) still applies on top:
a tier-3 line on a signed day never crosses without the policy and `--tier 1,2,3`. The manifest
records which it was (`policy.signed_days`, `only` or `any`), and so does the `crossing/v1` line
the export appends (`policy.signed_only`).

The shared page (`export share day`), the trip bundle, the vault and the site keep their own
selections and are not gated by signatures.

A destination that should see only what you have looked at lately gets `signed_within_days` on its
entry in `policy/crossing.json` (RFC 0036, draft): `{"cloud-model": {"max_tier": 2, "until":
"2026-12-31", "signed_within_days": 14}}` crosses, through that entry, only the lines of days whose
standing signature you wrote in the last fourteen days, today included; a day unsigned or signed
earlier crosses nothing but its header, the day and its signed state. Signing a day again
refreshes it. Absent, there is no restriction, which is the behaviour above. The key is the
entry's, not the command's, so it holds for every crossing that reads the entry, the shared page,
the bundle, the vault, the site and the MCP read tools included, and `--unsigned` does not lift it;
the tier ceiling and `until` apply on top, as always.

## How far you have come

`logbook show progress` counts, from the index and what is kept beside it:

```
progress on 2025-12-31: the record runs 2022-01-03 to 2025-12-31
  days signed    12 of 1,459
    2022         12 of 363
    2023         0 of 365
    2024         0 of 366
    2025         0 of 365
  journeys       1 of 3 named, 1 with a draft
  promises open  2 you made, 0 asked of you
    over 7 days  -1 you made, 0 asked of you (open on 2025-12-24: 3 and 0)
    over 30 days  -1 you made, 0 asked of you (open on 2025-12-01: 3 and 0)
```

- **days signed**: the days with a standing signature, out of the record's days from its first day to
  its last, never past today;
- **journeys**: those `show trips` derives over the whole track (begun by today), how many have a name,
  and how many a dream draft today's `dream` entry lets you see;
- **promises open**: what `logbook promises --open` lists, yours and those asked of you, and how each
  number moved: the count now against the count open at the end of the day 7 and 30 days ago, the
  record read as it stands now.

`--json` is the same as one object (`progress/v1`, a reader's shape, never a line). The
Library shows the first of them, the days signed out of the record's days, on Life, on a journey's page
and on its signing page; the rest is the command's only. They are
counts, not a score: no percentage, no streak (RULES 7). Deriving the journeys reads every point of the
track, so their bounds are kept beside the index and read again only when a location line or a
retraction comes in; the first count after an import takes as long as `show trips`.

## In the conformance sample

`conformance/sample-logbook` signs its first day on its last evening, so a verifier meets the
profile and `show 2026-03-01` prints `signed` in its header.
