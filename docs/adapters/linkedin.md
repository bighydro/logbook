# LinkedIn → `message/v1`, `social/v1`

LinkedIn gives you a copy of your data as a zip of CSV files. The adapter is `linkedin`
(`linkedin-export` works too). It reads your messages and your connections from the zip as it comes, or
from the folder it unpacks to; nothing is unpacked to disk and nothing is fetched.

## Ask LinkedIn for the export

On a computer: **Me** → **Settings & Privacy** → **Data privacy** → **Get a copy of your data**. Choose the
larger archive, or tick at least Messages, Connections and Profile, then **Request archive**. LinkedIn
mails you a link when it is ready; the link stops working after a few days.

**Keep an export made before 20 December 2026.** Since that day LinkedIn leaves out your connections'
email addresses, companies and job titles. If you have an older export, add it first: a connection
already in the record is not written again, so what the first export says of it is what stays.

## Import it

```bash
logbook add linkedin ~/Downloads/Complete_LinkedInDataExport_05-20-2026.zip --dry-run
logbook add linkedin ~/Downloads/Complete_LinkedInDataExport_05-20-2026.zip
```

`--dry-run` counts what would be new and writes nothing. Adding the same export again writes nothing;
adding a newer one writes only what is new.

## What becomes a line

All at tier 2, source `linkedin`.

| What | Line | Notes |
|---|---|---|
| A message | `message/v1` | `chat` is the conversation (`group` when more than two people are in it); the folder, the subject and the attachments' links under `extra`, without the part of the link that carries a token |
| A connection | `social/v1`, `action` `connect` | on the day you connected (LinkedIn gives no time); the name, and in an older export the email, company and position, under `extra` |

Drafts, empty messages, and rows without a date this can read are skipped and counted. **Not read**, and
never opened: every other file, among them ads, logins, searches and invitations. Of `Profile.csv` only
your first and last name are read.

## If you also use Beeper

Beeper can bring LinkedIn chats too (`logbook sync beeper`). A message the record already holds through
Beeper is left out, and the count says how many (`already in the record through Beeper`). The two are taken
for the same message when both are yours or both are not, the words are the same, they are at most a
minute apart, and it is the same conversation. When that is not certain, the message is written.

This looks one way only: **run `logbook sync beeper` first, then add the export.** A message the export
wrote is written again if Beeper brings it later.

## Which one is you

Your messages are told from the others' by the name in `Profile.csv`. When that is missing, the one person
in every conversation is taken for you, and the import says so. When that cannot tell either, nothing is
read. Then add the name in your profile's address (`linkedin.com/in/<name>`) to `policy/owner.json`:

```json
{"handles": ["linkedin:kari-nordmann-example"]}
```

## People

A sender is `linkedin:<the name in their profile's address>`, with the name LinkedIn showed. Nobody is
merged on import: `logbook people review` proposes each sender against the people the record knows by the
same name. A connection is an account, never a person: it is not proposed and not listed on People.
