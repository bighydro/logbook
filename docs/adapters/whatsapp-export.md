# WhatsApp's "Export chat" → `message/v1`

One chat, exported from the phone itself: no backup, no computer, no other app. The adapter is
`whatsapp-export`. (For every chat at once, from an iPhone backup: `logbook import backup … --only whatsapp`.)

## Export a chat

- **iPhone**: open the chat, tap its name at the top, scroll down, **Export Chat**.
- **Android**: open the chat, **⋮** → **More** → **Export chat**.

Choose with or without media. WhatsApp puts only the most recent media in, and may leave out the oldest
messages of a long chat. If the entry is missing, someone in the chat has switched exporting off
(*Advanced chat privacy*). Send the file to the computer as it comes, a zip or a text file, and keep its name:
it says whose chat it is.

## Import it

```bash
logbook add ~/Downloads/"WhatsApp Chat - Ola Nordmann.zip" --dry-run
logbook add ~/Downloads/"WhatsApp Chat - Ola Nordmann.zip"
logbook add ~/Downloads/"WhatsApp Chat - Ola Nordmann.zip" --attachments          # and keep the photos and voice notes
logbook add ~/Downloads/"WhatsApp Chat - Sommerhuset.zip" --me "Kari Nordmann"    # a group: which one is you
logbook day 2026-03-01
```

Add a later export of the same chat whenever you like: only what is new is written, as long as the chat
is still called the same. A person or a group you renamed since is another chat to the export.

## When it asks

The file is written for people to read, so two things may not be in it. Then nothing is read and `add`
says what to add:

- **Which one is you.** In a chat of two, it is the one the file is not named after. In a group, give your
  name as the chat shows it with `--me`, or put it in `policy/owner.json` once: `{"names": ["Kari Nordmann"]}`.
- **How the dates are written.** `01/03/26` is 1 March or 3 January. Most chats settle it by themselves; for a
  short one, `--date-order dmy` or `--date-order mdy`.

The times have no time zone: they are the phone's clock, read in the record's zone. Export while the phone
is on that zone's time.

## What it becomes

| What | Line |
|---|---|
| A message | `message/v1`, tier 2, `chat` named as the file is, `edited` when it was |
| A photo, voice note, video, document | the same with `media_kind`; `extra.media` is the file's name, digest and size when it is in the export, `extra.media_missing` when not |
| A deleted message | a line with `extra.deleted` and no text |
| A call, a join, the encryption notice | none, counted |

The words WhatsApp itself writes (`image omitted`, `This message was deleted`) are in the phone's language.
English and German are known, other languages in part: what is not recognised is kept as the message's text
on Android, and counted as one of the app's own notes on an iPhone.

A sender in your address book is a name, `whatsapp:<name>`; one who is not is a phone number, which meets the
people the record knows by it. Nobody is merged on import.

Anyone can type a message with a line in it that looks like the start of someone else's. The file does not
tell the two apart, and neither can this.

## If you also use Beeper or a phone backup

A message the record already holds through `logbook sync beeper` or an iPhone backup is left out and
counted, when the words, the side, the minute and the conversation are the same. This looks one way only:
run those first, then add the export.
