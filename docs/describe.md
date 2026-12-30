# Describing keepers and moments

A keeper is one photo you marked; a [moment](#moments) is the photos you took together, whether you marked
one or not.

## Keepers

`logbook derive descriptions keepers [--since YYYY-MM-DD] [--limit N] [--photos DIR ...] [--model NAME] [--fetch-model]
[--dry-run] [--json]` has a local vision model look at each photo you marked a keeper (RFC 0024) and write
down what is in it: one factual sentence and a short list of the visible things. The words go into the
record as a derived note (RFC 0010), on the photo's day, beside the keeper. A photo is described once,
however many lanes it is in and however often the command runs. No model runs unless you ask, never a
cloud one, and nothing leaves the machine: the engine is `mlx-vlm` on Apple silicon, an optional extra,
with the Hugging Face hub told it is offline while it runs. The model is never told who is in the picture
or where it was taken, is told not to guess either, and an answer that names a face your library knows is
refused.

```bash
logbook derive descriptions keepers                                      # every keeper whose photo file is reachable, oldest first
logbook derive descriptions keepers --since 2026-06-01 --limit 20        # twenty this run; the next run carries on
logbook derive descriptions keepers --photos ~/Pictures/Photos\ Library.photoslibrary   # where the originals are
logbook derive descriptions keepers --photos ~/Pictures/Photos\ Library.photoslibrary --photos /Volumes/Archive/2026
logbook derive descriptions keepers --dry-run                            # what would be described; no engine needed, nothing written
logbook derive descriptions keepers --fetch-model                        # download the model first; the only time the command uses the network
logbook derive descriptions keepers --model mlx-community/Qwen2-VL-7B-Instruct-4bit   # a larger model
logbook show 2026-06-10                                       # the description under its keeper
```

Without the engine, or with a model not yet on this machine, the command prints the two lines that put
them there and exits 2:

```
describe: no vision engine is installed; install openlogbook[describe] (mlx-vlm, Apple silicon only)
  install:  pip install "openlogbook[describe]"      # or: uv tool install "openlogbook[describe]"; Apple silicon only
  fetch:    logbook describe keepers --fetch-model   # downloads mlx-community/Qwen2-VL-2B-Instruct-4bit once; the only network use
```

## What is written

One `note/v1` line per photo, `source` `description`, tier 2 (a note is tier 2, RFC 0010), `at` and `tz`
the photo line's, so the note sits on the photo's day at the photo's time:

```json
{"at":"2026-06-10T17:00:00Z","end":null,"tz":"Europe/Oslo","source":"description","kind":"note","tier":2,
 "payload":{"schema":"note/v1","raw_id":"01a0f6a2-068b-7572-94ea-f492e749c3d6",
  "text":"A wooden sailing boat moored at a stone quay under a grey sky.\nVisible: boat, quay, ropes, sky",
  "extra":{"derived":true,"engine":"mlx-vlm","model":"mlx-community/Qwen2-VL-2B-Instruct-4bit",
   "photo":{"line":"01a0f6a2-068b-7572-94ea-f492e749c3d6","asset_id":"9B4E2C10-5F3A-4D21-8A7B-000000000001","library":"apple-photos","file_name":"IMG_1700.HEIC"},
   "keeper":"01a0f6a2-1b2c-7d3e-9f40-5a6b7c8d9e0f","things":["boat","quay","ropes","sky"]}}}
```

- `raw_id` is the photo line's id: the `(source, raw_id)` dedupe of the store means a photo is described
  once, whatever model is set later and however many keepers point at it (a photo in both lanes has one
  description). A description you retract is never written again, as a retracted keeper is not.
- `text` is the sentence, then `Visible: …` on a second line, so `logbook search boat` finds the photo.
- `extra.derived` says the words are a model's, never yours; `extra.engine` and `extra.model` say which;
  `extra.photo` is the photo as the keeper names it (`{line, asset_id, library, file_name?}`);
  `extra.keeper` the keeper line the run read; `extra.things` the list, cleaned.
- The chain is appended to, one line per photo as soon as it is described, so an interrupted run keeps
  what it did. Nothing is ever rewritten.

`show <day>` prints the description under the first keeper row for its photo, indented to the text column
and without a clock of its own; when no keeper for the photo is standing on the day (you retracted it), the
note is a row of its own, `note  description  IMG_1700.HEIC: A wooden sailing boat …`.

```
2026-06-10
  hero  IMG_1700.HEIC, IMG_1030.HEIC
  10:30  photo      immich         camera=SimPhone 3, file_name=IMG_1030.HEIC, …
  10:30  keeper     keeper-inference hero photo (memory): IMG_1030.HEIC
                                   A table set for two with bread and coffee by a window. · table, bread, coffee, window
  17:00  keeper     keeper-inference hero photo (memory): IMG_1700.HEIC
                                   A wooden sailing boat moored at a stone quay under a grey sky. · boat, quay, ropes, sky
  17:00  keeper     keeper-inference hero photo (art): IMG_1700.HEIC
```

## What the model is asked, and what it may not say

The prompt is fixed (`describe.PROMPT`) and the model sees nothing but the pixels and that prompt: no file
name, no date, no location, no face, no caption. It is asked for one JSON object, `{"description": one
factual sentence, "things": [short lowercase noun phrases]}`, and told two things it must never do:

- **Never name or identify a person.** Faces are the photo library's job: the names it gave them are on
  the photo line (`extra.faces`) and `show keepers --people` reads them, proposed and never confirmed. The model
  writes "a person", "two people", "a child". An answer that carries any word of a face's name the library
  put on that photo is refused: counted (`N answers could not be read`), never written, tried again on the
  next run.
- **Never guess where the picture was taken.** No place, city, country, landmark, shop or brand. Where you
  were is what the location lines say; a model's guess from a skyline is not an observation and has no
  place in the record.

The answer is read as the first JSON object in it, fences and prose aside. The sentence has its whitespace
collapsed; the things are lowercased, trimmed, deduplicated, anything over four words dropped, at most
twelve kept; a `things` that came back as one comma-separated string is split. An answer with no sentence
is no description.

## Where the file is

A photo line points at pixels it does not hold (RFC 0002). The command looks in two places, in this order:

1. **The record's own store.** A `media`, `attachments`, `file` or `content` reference of the §1.1 shape
   whose `path` is `attachments/<sha256>` and whose file is there.
2. **The folders `--photos` names**, any number of them. An Apple Photos library (a folder ending in
   `.photoslibrary`) is read by the asset's UUID, which is the name of its original under
   `originals/<first character of the UUID>/`, so nothing is walked; any other folder is walked once per
   run into a map of file names (case aside, since both macOS and Windows ignore it) and the photo found
   by its `file_name`.

A keeper whose photo file is in neither is a counted skip (`skipped 3 without its photo file …`), never an
error; so is a keeper whose photo line is not in the record. Immich keeps its originals on the server; the
record has no path to them, so Immich keepers are described when a `--photos` folder holds a copy by file
name.

## The engine

`openlogbook[describe]` is `mlx-vlm` and `pillow-heif` (for the HEIC originals a phone takes), both on Apple
silicon only; elsewhere the extra installs nothing and the command says so. The model is any vision model
the hub serves in MLX format, by repository name (`--model`); the default is a 4-bit Qwen2-VL-2B, about
1.5 GB, which reads a photo in a second or two on a laptop. The model is sampled at temperature 0 for at
most 200 tokens. `--fetch-model` downloads it once; every run after that sets `HF_HUB_OFFLINE` for its
duration, so the engine cannot reach out whatever it would do. A faked engine in the tests asserts that no
socket is opened while a run is under way.

## What it does not do

- It does not pick keepers (RFC 0024 rule 1: a keeper is your act). It describes the ones you marked.
- `keepers` does not describe every photo; `moments` covers them all, a few looks for each moment.
- It does not caption with people or places, as above.
- It does not read a keeper's description back into the Day, the trip or the year pages yet; `show` and
  `search` do. A moment's note is on the Day under the stay it was taken in, and in the dream.

## Moments

`logbook derive descriptions moments [--since DAY] [--until DAY] [--limit N] [--photos DIR ...] [--model NAME]
[--fetch-model] [--dry-run] [--json]` does the same for all your photos. It takes every day there are any,
newest first, puts the photos taken together into one moment, looks at up to three of each, and writes one
derived note for the moment: what is in it, the visible things, and the words it could read on a sign, a
menu or a poster.

```bash
logbook derive descriptions moments --dry-run            # how many photos, moments and looks; nothing written, no engine
logbook derive descriptions moments --limit 50           # the newest fifty; the next run goes on
logbook derive descriptions moments                      # every day of the record
logbook derive descriptions moments --since 2026-06-01   # what the nightly run needs
```

A **moment** is a run of photos of one day with no pause over 200 seconds and no step over 150 metres (in
the air only the pause counts). Every photo of yours is in exactly one; the same photo from two libraries
counts once; videos, screenshots, received and hidden files are in none. Up to three photos are looked at:
one of each view, where the plate and, seconds later, the people around the table are two views, and a
favourite always among them.

```json
{"at":"2026-06-10T07:00:00Z","end":null,"tz":"Europe/Oslo","source":"photo-moment","kind":"note","tier":2,
 "payload":{"schema":"note/v1","raw_id":"01a0f6a2-068b-7572-94ea-f492e749c3d6:moment:5d41402abc4b2a76",
  "text":"3 photos, as a machine saw them: Two cups of coffee and a cinnamon bun on a tray. Two people at a table.\nVisible: coffee, bun, table\nWords: KAFFE",
  "extra":{"derived":true,"engine":"mlx-vlm","model":"mlx-community/Qwen2-VL-2B-Instruct-4bit","prompt":"photo-moment/1",
   "moment":{"photos":["01a0f6a2-…","01a0f6a3-…","01a0f6a4-…"],"count":3,"looked":["01a0f6a3-…","01a0f6a4-…"],"until":"2026-06-10T07:00:07Z"},
   "seen":["Two cups of coffee and a cinnamon bun on a tray.","Two people at a table."],
   "things":["coffee","bun","table"],"words":["KAFFE"]}}}
```

- **Who, where and what was going on are not in the line.** The model is told none of it, as above, and a
  reader joins them from the record when it reads: the faces your library knows now, the stay the moment
  lies in. A face you name next year is on a moment described today. [The dream](dream.md) reads the moments
  so.
- **Your dream's model is told nothing of this until you say so.** The pixels never leave the machine, and
  the words about them go to the model that writes your day only with `"photo_moments": true` in the `dream`
  entry of `policy/crossing.json`: what was seen, the words read, who the library's faces are and where you
  were. With a model of your own as the dream's, they stay at home too. Every other reader treats the notes
  as it treats any note of tier 2, the `mcp` door for your agents included.
- **Words are only words.** What a sign says is kept as read, never as a claim of where you were. Anything
  that looks like an account, a card, a phone number, a mail or a web address is dropped, and so is a phrase
  with the name of a face on the photos.
- **Only what is new or changed runs again.** A moment is looked at once. When a photo that synced late joins
  it, it is looked at again and the new note supersedes the old. A note you retract stays away.
- **Nothing is dreamed again because of it.** The notes are left out of what the catch-up compares.
- **A long run is in nobody's way.** Each moment is written by itself, no lock is held while the model looks,
  a stopped run keeps what it did and the next goes on. The record is read a month at a time.
- **The pixels must be here**: the photo's own file in the record's store, its preview (`logbook import
  attachments immich-previews`), or a file under a `--photos` folder. The rest is counted and left for later.
- **It is not a judgement.** A moment with forty photos is not worth more than one with none.
