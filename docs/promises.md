# Promises

`logbook promises [--since YYYY-MM-DD] [--mine | --theirs] [--source KIND] [--open] [--all] [--judge
[--engine local|endpoint] [--compare]] [--json]` reads the record's own words for two things: what you said you would do, and what other
people asked you to do. "I'll send you the photos by Friday", "ich melde mich bis Montag", "mach
ich" in a mail or a message you sent, in your turn of a meeting, in a note; "can you send me the
berth number", "kannst du mir die Liste schicken", "let me know by Thursday" in a mail or a message
you received, in someone else's turn. It looks in every `mail/v1` line (RFC 0015), every
`message/v1` line (RFC 0008: iMessage, WhatsApp, whatever the adapters import), every
`transcript/v1` line (RFC 0004) whose text is in the attachment store and every `note/v1` line
(RFC 0010). The **rules** find every sentence that carries a cue, by regular expressions alone, and
the direction comes from who wrote the line, never from the words. That is the whole reader by
default: no model runs, nothing leaves the machine. The **judge** is an opt-in second reading of your
own commitments (`--judge`): a local instruct model, or your own model once you write its policy
entry ([judging with your cloud model](#judging-with-your-cloud-model)). What the command prints are
**proposals**, never facts. A sentence that reads like a promise is one until you say so; the
command's job is to make sure you see it.

```bash
logbook promises                        # I promised / I was asked, by rules, oldest first
logbook promises --mine                 # only what you promised
logbook promises --theirs               # only what you were asked
logbook promises --source mail          # only the mail; `message`, `transcript`, `note`; comma-separate or repeat
logbook promises --since 2026-06-08     # from that local day on
logbook promises --open                 # without the ones you have marked done
logbook promises --all                  # every candidate: others' commitments, unresolved speakers, what the judge set aside
logbook promises --json                 # the report as one JSON object, every proposal with its line id
logbook promises done 7c1d2e3f4a5b6c7d  # it was kept: one task/v1 line, status done; --open hides it
logbook promises done 7c1d… --note "photos came Thursday"
logbook day sign 2026-06-11 --confirm 019e…   # the line a row names: the day's signature confirms it (RFC 0034)
logbook promises --judge                # read your commitments with a model first (local, or yours once allowed), then list
```

## The two sections

```
3 promises proposed: 2 you made, 1 asked of you; read by rules, not facts; confirm one with `logbook promises done <id>` or `logbook day sign DAY --confirm <line>`
I promised
  2026-06-08  09:10  to Ola Nordmann   “I'll send the mooring photos by Friday.”  due 2026-06-12? (by Friday)  3b9e5d0f2a71c846  line 019e…-…
  2026-06-11  14:00  to Ola Nordmann   “I will book the crane for next week.”  due 2026-06-15? (next week)  a1f0…  line 019e…-…
I was asked
  2026-06-10  09:20  by Kari Nordmann  “Kannst du mir die Flugnummer schicken?”  08c4…  line 019e…-…
```

**I promised** is every commitment cue in a line you wrote: a mail whose sender is one of your
addresses, a message with `from_me`, your turn of a transcript, a note. **I was asked** is every
request cue in a line a person wrote you: a person's mail, a message from a person, another's turn
([who wrote it](#who-wrote-it)). A request cue in your own words ("can you send me the invoice?" in a mail you sent) is you
asking, and is not proposed; a commitment cue in someone else's words ("I'll send you the photos"
from Ola) is theirs, and `--all` lists it in a third section with the candidates nobody resolves
and the ones the judge set aside. The order inside a section is the day's.

Each row is:

- **The day and time** of the line: a mail's `Date`, a message's own stamp, a transcript's start,
  a note's writing time, in the record's zone. A transcript's turns carry no time of their own, so
  every promise in a meeting is on the meeting's hour.
- **The counterpart**, `to` whom you promised or `by` whom you were asked: the person the record
  resolves (RFC 0006) behind the address, the number or the name, else the name the source wrote,
  else the address or number itself. In a mail you sent it is the first recipient who is not you;
  in a message you sent in a direct chat it is the one person the chat's id names (a WhatsApp JID
  is a phone number, iMessage names a chat by the address) or the chat's name; in a group chat the
  group's name; in your turn of a transcript the other participant; a note has none and says
  `(note)`.
- **The sentence** as written, whitespace collapsed, never paraphrased.
- **The due hint** when the sentence carries a date phrase, with a `?` because it is a reading of
  the words, not a deadline anyone agreed. It is resolved against the day the sentence was said: a
  weekday is the next one strictly after that day (`by Friday` on a Thursday is tomorrow; on a
  Friday it is next week's); `next week` is its Monday; `this week` and `by the end of the week`
  the Friday on or after the day; `tomorrow`, `morgen`, `übermorgen`, `tonight`, `heute Abend`,
  `in two weeks`, `in drei Tagen`, `next month`; a month and a day (`by June 20`, `20 June`, `bis
  20. Juni`, `bis zum 20.6.`) the next such date; `the 5th` and `am 5.` the next fifth.
- **The judgement**, when the judge has read it (below).
- **`done`** when you closed it; `--open` leaves those out.
- **`kept`, `missed on 2026-06-14`, `dropped`, `carried`** is what the signed day of the line the
  promise was read in says became of it ([the signed day](signed-day.md), RFC 0034 amendment 1):
  kept and dropped close the promise, missed closes and flags it, carried leaves it open; `--open`
  leaves the first three out. A request is a line's too: a kept request is one you did.
- **The proposal's id**: a digest of the origin line's id and the quoted sentence, case and
  whitespace aside, sixteen hex characters. The same sentence in the same line has the same id
  however often the command runs, and whichever extractor found it. `promises done` takes it.
- **The line** it was read in, by its id. `logbook day sign DAY --confirm <id>` takes it (RFC
  0034, [signed-day](signed-day.md)): a signed day confirms the lines you name, so the mail or the
  message that carries the promise can be among the day's confirmed facts while the promise itself
  stays a proposal.

## Who wrote it

Direction is never read from the words. A mail is yours when its `from` is one of your addresses:
`owner_emails` in `logbook.json`, the `emails` of `policy/owner.json`, or any address a resolution
line gives your `owner_id`; when none of those match but the import marked it `sent` (it knew the
mailbox), that counts too. A message is yours when the adapter stored `from_me`. A transcript's turn
is yours when its speaker resolves to you: the source's label (`Ola Nordmann:` in Markdown, `<v
Ola Nordmann>` in WebVTT, Granola's `speaker.name`) matched to the line's `participants` and their
email, phone or provider id to a person, `me` and your own names from `policy/owner.json` as you.
A transcript whose voices were separated is read voice by voice first, through its spans file: a
sentence is the voice's that spoke it, yours when the voice is yours (your microphone, or a voice you
named as you), a guest's (owed to you) when you named it someone else, as spoken (`S2`) while it is
not yet named ([who they are](speakers.md#who-they-are)).
A note is yours, except for text that carries its own labels (`Speaker 2:`, or a name the record
knows), which belongs to that speaker. A request from a diarizer's `Speaker A`, who is not you, is
counted as asked of you; a commitment from one is nobody's and shows under `--all`.

A request counts only when a person wrote it. A mail asks something of you when it is a person's mail
([people's mail](mail-people.md), RFC 0045): its sender resolves to a person, is no no-reply address,
no agent's, and not let go. A message asks something of you when its sender resolves to a person and
it is no conversation with an agent. A newsletter's "please let us know", a shop's "please confirm",
a notification, a company's mail and a message from a number nobody is named by ask you nothing and
are not proposed. To have a sender's requests counted, resolve the address or the number to a person
([people](people.md)); the next reading counts them. Read through tiers (a page's, a crossing's), only
the resolutions at those tiers name a person, so a request whose sender only a higher resolution names
is not proposed there. A commitment cue in the same lines is read as before.

An agent's words are nobody's ([your own agents](adapters/agents.md)). A message one of your bots
wrote (`extra.machine`), a turn of a transcript's participant marked `machine` (the assistant of a
Claude Code session or of a conversation in the Claude apps) and a message you forwarded (`extra.forwarded`, someone else's words) are never
read, and are counted under `skipped` (`messages_by_an_agent`, `forwarded_messages`). A bot's "I'll
have it ready by Friday" is not a promise, and its "can you send me the tide table?" is not a
request of you; your own reply to it is yours, as any message you sent. A line of an agent's turn
inside your own turn (`assistant: …`, or under the agent's own name, `Claude: …`, pasted back) is
the agent's and is dropped too, with the lines after it in that turn up to the next speaker's label.
A home video's soundtrack ([Videos](adapters/videos.md)) is nobody's word to you now, and is counted
under `video_soundtracks`.

A mail body is read up to the first reply header (`On … wrote:`, `Am … schrieb …:`, `-----Original
Message-----`, `From:`) or signature delimiter (`-- `), and lines that begin with `>` are left out,
so a reply that quotes your promise never proposes it again. A message is read whole; a transcript
is read by its media type as before (WebVTT and SRT cues, Granola's JSON segments, `Speaker: text`
prose). A transcript whose text is not in the store, and a mail or a message with no text, is
counted and skipped, never a traceback. A retracted line, and one a later line `supersedes`, is
not read.

## The cues

A sentence is proposed when it carries one of these. Only the first cue in a sentence counts, and
it decides the class. A commitment cue is ignored when it is negated right after (`I will not`,
`I'll never`, `ich werde nicht`, `mach ich nicht`) or the sentence ends in a question mark; a
request cue is read in a question or not, since most requests are questions.

| Class | English | German |
|---|---|---|
| `future` | `I'll`, `I will`, `I shall`, `I'm going to`, `we'll`, `we will`, `we're going to`, `I promise`; at the head of a sentence or after `ok`, `sure`, `yes`: `will do`, `on it`, `consider it done`, `leave it with me`, `count on me` | `ich werde`, `ich schicke`, `ich sende`, `ich melde mich`, `ich kümmere mich`, `ich rufe`, `ich bringe`, `ich liefere`, `ich erledige`, `ich besorge`, `ich übernehme`, `ich buche`, `ich bestelle`, `ich bezahle`, `ich prüfe`, `ich organisiere`, `ich hole`, `ich mache`, `ich verspreche`, `ich sage Bescheid`, the same with `wir`, and the verb first: `mach ich`, `schick ich dir`, `melde ich mich`, `erledige ich`, `kümmere ich mich`; `versprochen`, `wird gemacht`, `wird erledigt`, `geht klar` |
| `obligation` | `I need to`, `I have to`, `I must`, `I've got to`, `I ought to`, and with `we` | `ich muss`, `wir müssen` |
| `offer` | `let me` (not `let me know`), `I can send`, `I can bring`, `I can check`, `I can call`, `I can book`, `I can pay`, `I can fix`, `I can sort`, `I can look`, `I can do that` | |
| `deadline` | a sentence of at most eight words that is a date phrase beginning `by`, `before`, `until`: `By Friday.`, `Photos by Friday.` | the same with `bis`, `spätestens`: `Bis Freitag, versprochen.` |
| `request` | `can you`, `could you`, `would you`, `will you` (not `can you believe`, `imagine`, `will you be`, `would you like`), `would you mind`, `any chance you could`, `are you able to`; `please` with a verb of doing (`please send`, `please confirm`, `please let me know`, `please have a look`); at the head of a sentence: `send me`, `bring me`, `call me`, `forward me`, `remind me`, `tell me`, `show me`, `give me`, `get back to me`; `let me know`, `don't forget to`, `make sure you`, `remember to`, `I need you to`, `I'd appreciate it if you`, `it would be great if you`, `can I have`, `could we get`, `you need to`, `you have to`, `you must` | `kannst du`, `könntest du`, `würdest du`, `können Sie`, `könnten Sie`, `würden Sie`, `magst du` (not `kannst du dir vorstellen`, `glauben`, `erinnern`), `wärst du so nett`, `bist du so lieb`; `bitte` with a verb (`bitte schick`, `bitte bestätige`, `bitte überweise`); at the head of a sentence: `schick mir`, `bring mir`, `ruf mich`, `zeig mir`, `schreib mir`, `hol mir`, `leih mir`; `schicken Sie mir`, `rufen Sie mich`; `sag mir Bescheid`, `gib Bescheid`, `melde dich`, `vergiss nicht`, `denk dran`, `ich brauche von dir`, `wir bitten um`, `um Rückmeldung`, `schau mal`, `mach mal`, `du musst`, `Sie müssen` |

Only the first person counts for a commitment: `he will send`, `they'll get back` and `will you`
propose nothing of that class. The rules are plain regular expressions over sentences (cut at a
full stop, `!` or `?` that does not follow a digit, and at every line break); they will miss a
promise phrased another way ("expect the draft tomorrow morning") and propose a sentence that is
none ("bis Freitag dann!" as a farewell), which is why nothing here is a fact until you close it.
The list above is the whole list (`promises._CUES`, `promises._ASKS`); a cue you miss is a pull
request with a sentence in the recall test.

**How well it reads.** `tests/test_promises_wider_net.py` holds a synthetic fortnight of the Oslo
persona (`tests/fixtures/promises/wider-net.json`): 24 planted commitments and 12 planted requests
across mail, iMessage, WhatsApp and one transcript, among 60 distractor lines (others' promises,
your own questions, negations, quoted replies, newsletters, chit-chat). The test asserts recall of
at least 20 of 24 and 10 of 12 and precision of at least 0.8, and prints the numbers; the rules
read 22 of 24, 10 of 12, at precision 0.97. Three misses are the three sentences planted with no cue
on purpose; the fourth is the marina's "please confirm your crane booking", from an address the fixture
names nobody behind, so no person's request ([who wrote it](#who-wrote-it)); the one false proposal is
the farewell.

## The JSON

Under `--json` the report is one object: `since`, `open_only`, `mine_only`, `theirs_only`,
`sources` (the kinds read, in `mail`, `message`, `transcript`, `note` order), `all`, `threshold`
(0.6), `extractor` (`name`, `version`, and `languages` for the rules), `judge` (what a `--judge`
run just did; null when none ran), `unjudged` (how many commitments have no verdict yet),
`proposals` and `skipped`. Each proposal carries `id`, `status` (`open` or `done`), `closed_by` (the
task line's id), `disposition` (`value`, `day` and `line`, the signed-day line's, when the standing
signature of its day disposed of the line it was read in; null otherwise), `day`, `at`, `line` (the
origin, for `day sign --confirm`), `seq`, `kind` (`mail`,
`message`, `transcript` or `note`), `source` (the adapter), `title` (a transcript's or a note's
title, a mail's subject), `speaker` (`label`, `spoken`, `person`, `owner`, or null), `role`
(`promise` when you made it, `request` when you were asked, `theirs` when a resolved person made
it, null when nobody is behind the label), `counterpart`, `direction` (`owed_by_owner` for a
promise and a request, `owed_to_owner` for theirs, null otherwise), `certainty` (always
`inferred`), `language`, `cue`, `class`, `quote`, `due` (`phrase` and `date`, or null) and
`judgement` (below, or null). The fields are this reader's own; `commitment/v1` (RFC 0007), which
they once mirrored, was withdrawn by RFC 0031. The MCP tool `promises` returns the same proposals
([mcp](mcp.md)).

## The judge

`--judge` reads every commitment the rules found that has no verdict yet, oldest first, with a
local instruct model, and prints one progress line per candidate on stderr. A request is never
judged: the judge's question is whether a sentence is a commitment, and a request is not one. The
model sees the candidate sentence marked among the two sentences before and after it in the same
line, across turns, each with who said it as the report names them (`you`, `Ola Nordmann`, `Speaker
A`); the kind of line, its title or subject and the counterpart; the day; your name as the record
resolves it; and the names the record resolves in that line. It answers one JSON object, sampled at
temperature 0, so the same candidate gets the same verdict from the same model:

| Field | What |
|---|---|
| `is_commitment` | whether the sentence is a specific thing a specific person said they will or must do; "we'll see", "I'll have a look", "let me think" and reports of what someone else will do are not |
| `by` | who made it: `owner`, a name from the list, or `unknown` |
| `to` | whom it binds them to: `owner`, a name, or `unknown` |
| `what` | the commitment in one line, in the speaker's own words shortened |
| `due` | `YYYY-MM-DD`, resolved against the day it was said, or null when the words name no day |
| `confidence` | 0 to 1 |

A judged candidate **stays** in its section when the verdict is a commitment at confidence 0.6 or
above (`promises.THRESHOLD`) and is set aside otherwise; `--all` lists what was set aside, with the
verdict. A judged row carries the verdict after the due hint: the confidence, `by <name>` when it
is not the speaker, `to <name>` when known, and `no 0.95` for a judged non-commitment. The due hint
is the verdict's day when it gave one, else the rules' reading with its phrase. The quote stays the
sentence as written, since the id is a digest of it.

```
judged 10 candidates with mlx-lm (mlx-community/Qwen2.5-7B-Instruct-4bit)
2 promises proposed: 2 you made, 0 asked of you; read by rules, not facts; 10 judged (a commitment at confidence 0.6 or above stays); confirm one with `logbook promises done <id>` or `logbook day sign DAY --confirm <line>`
I promised
  2026-06-08  09:10  to Ola Nordmann  “I'll send the mooring photos by Friday.”  due 2026-06-12?  0.92 to Ola Nordmann  3b9e5d0f2a71c846  line 019e…-…
  2026-06-11  14:00  to Ola Nordmann  “I will book the crane for next week.”  due 2026-06-15? (next week)  0.8 to Ola Nordmann  a1f0…  line 019e…-…
I was asked
  none
```

**The verdicts are kept in the record**, outside the chain, in `policy/promises-cache.json`:
`{"version": 1, "judgements": {"<candidate id>": {"is_commitment", "by", "to", "what", "due",
"confidence", "engine", "model", "judged_at"}}}`, the ids sorted. A candidate is judged once,
however often the command runs and whatever `--model` is set later; the model that read it is in
its entry. The file is rewritten after every verdict, so an interrupted run keeps what it did and
the next carries on; `--limit N` judges at most N candidates in one run. An answer with no whole
verdict in it is counted, not kept, and the next `--judge` tries that candidate again. Delete an
entry, or the file, to have a candidate judged afresh.

**The engine** is `mlx-lm`, Apple's MLX runner for language models, with
`mlx-community/Qwen2.5-7B-Instruct-4bit` by default (`judge.DEFAULT_MODEL`); `--model` names any
instruct model the hub serves in MLX format. It needs the `judge` extra ([Optional extras](install.md#optional-extras)), Apple silicon only; without it `--judge` stops with the message that says
so, and everything else works. It is imported only when `--judge` runs, and while it runs the hub
is told it is offline (`HF_HUB_OFFLINE`), so no socket is opened for any reason. A model not yet on
the machine stops the command naming the one flag that fetches it, `--fetch-model`, which
downloads the model before the first candidate and nothing else, ever. The local engine sends
nothing anywhere; the one way a candidate leaves the machine is the endpoint engine below, which you
turn on by writing its policy entry.

The judge is a second reading of the rules' candidates, never a third extractor: it changes neither
a proposal, nor its id, nor what `done` writes, and it writes nothing to the chain.

## Closing one: `promises done <id>`

`done` appends one `task/v1` line (RFC 0016) and nothing else: `source` `manual`, `kind` `task`,
tier 2, `at` now. Its payload is the sentence as `title`, `status` `done`, the due hint as `due`
when there was one, `completed_at`, `list` `promises`, your `--note` as `notes`, and under `extra`
the proposal's `promise` id, its `origin` line, the `speaker` and the `extractor` that proposed it,
so a reader can trace the close back to the words. `raw_id` is `promise:<id>@<time>`, the snapshot
form the profile asks for. Nothing is edited: the mail, the message, the transcript and the note
stay as they were, and the close is a line beside them. A request closes the same way: you were
asked, you did it, one task line says so.

`--open` hides a proposal whose latest standing task line (by `extra.promise`) has status `done`
or `cancelled`, and one whose day's standing signature kept, missed or dropped the line it was read
in (a carried one is still open, and `done` closes it as any other). `done` on a proposal already
closed, by a task line or by the signed day, writes nothing and says so; an id the record
does not propose is refused with status 2. A proposal is yours to close only: the command never
closes one on its own, and nothing it reads can close another.

Why `task/v1`? `commitment/v1` and `commitment-close/v1` (RFC 0007) were the lines a confirmed
promise and its keeping would have become. Nothing ever wrote or read them, and RFC 0031 withdrew
them. The one act the owner takes is "that was done", and RFC 0016's task is the line that says
exactly that with a title and a status.

## Replacing the rules with a model

The command does not know the rules. `promises.extract(lb, since, extractor=RULES, sources=...)`
takes any object with a `name`, a `version` and `__call__(text) -> list[Match]`, where a `Match` is
the quoted sentence, the cue, the class (`future`, `obligation`, `offer`, `deadline` or `request`),
the language, the date phrase and, when the extractor resolved it itself, the due day. The
extractor sees text and returns sentences; the command owns the record, who wrote each line, the
counterparts, the days and the closes, and never lets an extractor write. A local model that reads
a text and returns the same shape slots in with no change to the report, the ids (a digest of line
and sentence, so a model quoting the same sentence agrees with the rules) or `done`, whose task
lines record which extractor proposed what.

## Judging with your cloud model

The local model is the weak link of the review: it takes "let me get back to you" for filler and
misses terse promises. `--engine endpoint` asks your own model instead, the one `dream` uses, at
`LOGBOOK_DREAM_ENDPOINT` and `LOGBOOK_DREAM_MODEL` ([the dream](dream.md)), through the same gate and
the same [spending ceiling](spend.md).

**Nothing goes until you write the entry.** Add a `promise_judge` entry to `policy/crossing.json` by
hand; no command writes it:

```json
{
  "promise_judge": {"max_tier": 2, "model": "claude-opus-5-5", "until": "2027-06-30"}
}
```

- `max_tier`: the highest tier of line a candidate may be read from. A candidate from a line above it
  is never sent: it is counted (`3 candidates above tier 2 not sent`) and left for `--engine local`.
  No name the record learned above it is in a prompt either: the candidates are read a second time
  through these tiers, and that reading is what is sent. Tier 3 (health, money) goes only when you
  write `"max_tier": 3`. A candidate whose own line is under the tier but whose speaker the record
  knows only from a line above it is not sent either; it is counted apart (`not sent: read through the
  entry's tiers…`).
- `model` (optional): the model's name as your endpoint knows it; it wins over `LOGBOOK_DREAM_MODEL`.
- `until` (optional): the last day the entry holds; from the next it sends nothing until you write a
  new date.
- No `write` list: the judge writes nothing, and an entry that names write tools is refused.

Without the entry, `--engine endpoint` stops before it reads anything and says what to add. Once the
entry is written, `--judge` uses your model by default; `--engine local` still runs the local one.

**What is sent** for each commitment the rules found and no verdict covers yet: the prompt above,
that is the candidate sentence, the two sentences before and after it in the same line, who said
each, the kind of line, its title or subject, the day, your name and the names the record resolves in
that line at or under `max_tier`. Never the whole thread, never a request (a request is not judged),
never a line above the entry's tier. Each candidate is one call.

**The ceiling.** The run is one metered run (`promises --judge` in `state/spend.jsonl`): it needs a
ceiling (`ceiling_usd` in `policy/spend.json`, or `--ceiling USD`) and a price for the model, and it
counts against the 7-day ceiling. At the ceiling it stops, keeps every verdict it got, prints what it
spent and the command that goes on, and exits 3. `--dry-run` sends nothing and prints the calls and
their estimated cost:

```sh
logbook promises --judge --engine endpoint --dry-run
logbook promises --judge --engine endpoint --ceiling 2
```

**The cost.** A call sends about 450 tokens and gets back about 60, plus whatever the model spends
thinking. At Claude Opus 5.5's list price ($4 per million tokens in, $20 out; put it in `prices` as
`{"input_usd_per_million": 4, "output_usd_per_million": 20}`) that is about $0.003 to $0.01 a
candidate: a few dollars for a thousand candidates, once, since a verdict is kept. The dry run's
figure is higher, because it assumes `reply_tokens` (2,000) for every reply. Opus 5.5 takes no
temperature: set `LOGBOOK_DREAM_TEMPERATURE=none`, as for the dream.

**The verdicts** are kept as the local judge's are, in `policy/promises-cache.endpoint.json`, the same
shape, with `"engine": "endpoint"` and the model's name. The report reads your model's verdict first
and the local one where yours has none (`--engine local` turns that round). A verdict is a proposal,
as every judgement is: it decides only whether a row shows, and `promises done` or your signed day
is what makes it a fact.

**Comparing the two.** `--judge --compare` judges the same candidates with both engines (each only
what it has not judged yet; `--limit N` is N for each) and prints how many both judged, how many they agree on, and the ids of
those they do not, by which engine shows it. It prints no words of the record; `promises --all
--engine local` and `--all --engine endpoint` show each reading of a row.

```
compared 28 of 38 candidates judged by both mlx-lm (mlx-community/Qwen2.5-7B-Instruct-4bit) and endpoint (claude-opus-5-5): 24 agree, 4 disagree
  0 mlx-lm (mlx-community/Qwen2.5-7B-Instruct-4bit) shows, endpoint (claude-opus-5-5) sets aside
  4 endpoint (claude-opus-5-5) shows, mlx-lm (mlx-community/Qwen2.5-7B-Instruct-4bit) sets aside: 1c0e… 5a92… 8b31… e07d…
```

## What it does not do

It does not read the free-text notes files (`notes/<YYYY>/<date>.md`) or calendar entries. It does
not know whether a promise was kept: that is `logbook promises tasks --propose-done`'s question
([tasks](tasks.md)), asked of the mail, the calendar and the transactions. The counterpart is whom
the line was with, not whom a promise binds in a group: a promise in a group chat is `to` the
group, and a request in one may have been to everyone. It does not write commitments, retract
anything, or run a model you did not ask for.
