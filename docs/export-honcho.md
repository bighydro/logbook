# Export for Honcho

`logbook export honcho FOLDER [--again] [--open] [--force] [--dry-run]` writes what a self-hosted
[Honcho](https://github.com/plastic-labs/honcho) may read about your people into one folder. Honcho is
people-memory software: it reads conversations and draws conclusions about the people in them, with a
model it sends what it reads to. So this export is a crossing like `export crossing`
([the crossing](crossing.md), [ADR 0016](adr/0016-tier-crossing-policy.md)), with gates no flag lifts.

```bash
logbook export honcho ~/Handover/honcho --dry-run    # count, write nothing
logbook export honcho ~/Handover/honcho              # the days signed since the last run
logbook export honcho ~/Handover/honcho --again      # every signed day again
```

## Who carries it

Nobody, as far as this command is concerned. It opens no connection and runs no model. It writes a
`crossing-package/v1` folder ([RFC 0005](https://github.com/bighydro/logbook/blob/main/rfcs/0005-crossing-package-v1.md))
and one `crossing/v1` line in the chain that says what left, and stops. A carrier outside the Logbook
puts the folder into Honcho. Nothing comes back: no line of the record is written from what Honcho
concludes.

## The policy entry

Nothing leaves without the `honcho` entry in `policy/crossing.json`:

```json
{"honcho": {"max_tier": 2, "until": "2027-12-31", "model": "claude-opus-5-5"}}
```

- `max_tier` is 1 or 2. An entry that says 3 is refused: tier 3 (money, health, and the transcripts
  written at 3) never leaves for Honcho, whatever the file says.
- `until` is the last day the entry holds; from the day after, nothing leaves until you write a new date.
- `model` names the model Honcho reasons with. It is part of the entry's version, which the crossing
  line records, so a change of model is visible in the record.
- An entry that names `write` tools, or says `"include_unsigned": true`, is refused.

Each refusal is one sentence that names the file. A record whose file has no entry is refused before
anything of it is read.

## What leaves

Four gates, all of them on every run:

1. **Signed days only** ([the signed day](signed-day.md)). There is no `--unsigned`.
2. **Tier 1 and 2 only**, as the entry allows. There is no `--tier`.
3. **Only people you confirmed.** A line crosses only when every person it names (by email, phone,
   handle or provider id), you aside, resolves to a person the record has placed
   ([people](people.md), "Review"): through `people review`, `people merge` or a contacts import. A line
   naming anyone else stays home and is counted as `held_back_unresolved`. One person seen by three
   addresses therefore never reaches Honcho as three.
4. **Only the kinds a conversation is in:** `message`, `mail`, `transcript`, `note`, `voice-memo`, `call`
   and `event`. Never a model's draft, never a location or a photo. Mail follows people's mail
   ([RFC 0045](https://github.com/bighydro/logbook/blob/main/rfcs/0045-peoples-mail.md)): only a mail a
   person is on.

The resolution lines that name the people on the lines that cross go with them (`resolution.jsonl`), at
the entry's tiers, so the carrier can make one Honcho peer per person, keyed by the record's entity id.

## Which days: by when you signed them

A run takes the days whose signature was written since the last run, whatever their date. When the life
review signs a day of 2014 today, the next run sends that day. The point where a run stopped is the `seq`
the record was at when it read the signatures, kept in `exports/crossing.json` under `honcho`, so no clock decides. A day you
sign again (after a change) goes again; the carrier keeps each line once by its `id`. The first run, and
`--again`, take every signed day.

A run with no new signed day writes nothing and says so.

## Sealed lines

In a record that seals tier 2 ([RFC 0029](https://github.com/bighydro/logbook/blob/main/rfcs/0029-encryption-at-rest.md)),
sealed lines cross resealed to the entry's `recipient` when it names one; without one, `--open` ships
them opened, as `export crossing` does. Honcho must read the words, so one of the two is needed.
