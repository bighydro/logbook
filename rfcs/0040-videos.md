# RFC 0040 — Videos: a recording file, its scenes, and the owner's attribution

Status: draft · 2026-10-14 · comment period: two weeks · implemented with `sync drive --videos`, `videos fetch`, `videos infer` and `review video` ([docs/adapters/videos.md](https://github.com/bighydro/logbook/blob/main/docs/adapters/videos.md))

A family's home videos are digitised tapes: one file of two to four gigabytes holds many recordings from different years and places, and nothing about the file says where or when any of them was made. Its storage's dates are when it was digitised or uploaded. The record needs four things to hold them honestly: a line that names the file without claiming a time it does not know (`video/v1`, §2); a way to name one stretch of it, a **scene**, that every other line can point at (§1); a model's proposal per scene that is a proposal and never a fact (`draft/v1`, RFC 0036, §3); and the owner's statement of where and when a scene was filmed, in a line of its own beside the file's, never inside it (`attribution/v1`, §4), with the scene's no, a line of its own (`scene-review/v1`, §5), and "ask the family" (§6) for the answers that are not a yes.

`video/v1`, `attribution/v1` and `scene-review/v1` are new profiles, not among RFC 0031's freezes: their schemas may change while this RFC is a draft. The envelope (SPEC §2–3) does not change: no spec version bump, no conformance fixture, no ADR. One draft is amended additively: RFC 0036's `draft/v1` (a scene as the subject of unit `event`). RFC 0037 is not amended: its `entity-review/v1` stays the no of the five kinds of thing the record names, and a scene is none of them.

## 1. Words

- A **video file** is one recording file the owner holds in a storage the record reads (Google Drive today), named by the storage's id.
- A **scene** is one continuous recording inside a video file: from one stop of the camera to the next, or a DVD chapter. It is named by a **scene ref**, the video line's `id` (SPEC §2) and the scene's offsets in seconds as a W3C Media Fragments temporal range, two decimals: `<line id>#t=<start>,<end>` (`019cadd3-6bc0-7dcd-9133-0000000005a0#t=40.00,90.00`). Like RFC 0038's `speaker` ref, it means something only through the line it names: the same tape listed again is a new line and its scenes new refs.
- An **attribution** is the owner's statement that a scene was filmed at a place, or on a date or within a range of dates, or both: one `attribution/v1` line (§4). The video line is never touched by it.

## 2. `video/v1`: the file, by its metadata

`kind` MUST be `video`. `source` is the reader of the storage (`drive-videos`). `tier` MUST be 2: a family's video holds other people's faces and voices, and its name and description may name them. `at` is when the record learned of the file (the listing that found it); `end` is null. **`at` is never a filming time and never the storage's own time**: when a scene was filmed is only ever an attribution.

| Field | Type | Req | Meaning |
|---|---|---|---|
| `schema` | `"video/v1"` | MUST | |
| `raw_id` | string | MUST | the storage's id of the file: the dedupe key (`(source, raw_id)`), so a file is written once however often it is listed |
| `library` | string | MUST | `google-drive` |
| `title` | string | SHOULD | the file's name as the storage shows it |
| `description` | string | MAY | the storage's description of it, when it has one |
| `file` | object | MUST | `{ id, name, path?, mime_type?, url?, resource_key? }`: the storage's id and name, the folders above it from the one listed down, its media type, a link that opens it, and Drive's resource key for an older file, kept so a reader of the bytes can send it |
| `bytes` | integer | SHOULD | the file's size as the storage reports it |
| `duration_s`, `width`, `height` | number, integer | MAY | from the storage's video metadata |
| `digest` | object | SHOULD | `{ md5 }`: the checksum the storage reports, against which a copy is verified. Not `content_hash` (RFC 0002 keeps that for a sha256 of the bytes) |
| `extra` | object | MAY | `drive_created`, `drive_modified`: the storage's own times, RFC 3339 UTC, recorded as what they are, the upload's |

The bytes are never in the record. A copy made to read a file lives in the bookkeeping under `state/` and is deleted once read.

```json
{"$schema":"https://json-schema.org/draft/2020-12/schema","title":"video/v1","type":"object",
 "required":["schema","raw_id","library","file"],
 "properties":{
  "schema":{"const":"video/v1"},
  "raw_id":{"type":"string","minLength":1},
  "library":{"enum":["google-drive"]},
  "title":{"type":"string"},"description":{"type":"string"},
  "file":{"type":"object","required":["id"],"properties":{
   "id":{"type":"string"},"name":{"type":"string"},"path":{"type":"array","items":{"type":"string"}},
   "mime_type":{"type":"string"},"url":{"type":"string"},"resource_key":{"type":"string"}}},
  "bytes":{"type":"integer","minimum":0},"duration_s":{"type":"number","minimum":0},
  "width":{"type":"integer","minimum":1},"height":{"type":"integer","minimum":1},
  "digest":{"type":"object","properties":{"md5":{"type":"string","pattern":"^[0-9a-f]{32}$"}}},
  "extra":{"type":"object"}}}
```

## 3. The scene's draft: `draft/v1`, unit `event`, a scene as its subject

RFC 0036's `draft/v1`, amended additively: for unit `event` the `subject` MAY be one scene ref (`[<video line id>#t=<start>,<end>]`) where it was the ids of the lines the unit is. The dedupe key of rule 1, `(source, unit, subject, read_head)`, then tells one scene from another. A reader that looks a subject up as a line id (`drafts.by_transcript`) finds no line by that string and passes it by.

`source` is `model:<name>` as for every draft; the reference writes `model:video-rules/1`, the rules that wrote the sentences on two local models' readings, which `extra.models` names. `tier` is the highest of the lines read (the video line and the file's transcript): 2. Every segment is supported or unsupported as RFC 0036 says; a supported segment's `evidence` is the video line (what the frames show) or the file's `transcript/v1` line (what was said), and which frames and which time range it rests on is kept beside the segments under `extra.segments`, `[{ part, frames?: [offset_s], speech?: [[from_s, to_s]] }]`, as a call's synthesis keeps its utterances. `extra` also carries `scene` (`{video, n, of, start_s, end_s, opened_by}`), `frames` (the frame descriptions, never pixels), `proposal` (`{place, when, confidence, when_confidence}` or null: `confidence` the weaker of the place's and the date's, `when_confidence` the date's own, present when there is a `when`), `inference` (the key of models, prompt, scene settings and the picture pass's revision), `models`, `prompt`, `rules` and `settings`. A proposal's `place` is `{type: place|asset, id, registry: logbook, label}`, an entity of RFC 0037 (a place by its `places.json` name, an asset by its `assets.json` id), never a coordinate; its `when` is `{from, to, precision}` (local days, both inclusive; `day`, `month`, `season`, `year` or `range`), never more precise than the evidence. A scene with nothing to go on has one segment that says so and `proposal` null.

The draft is a proposal (rule 4): no reader derives a place or a date from it. Nothing crossed to make it (the models run on the record's machine), so no `policy/crossing.json` entry governs it as the `dream` entry governs a dream's draft; a crossing carries it by its tier like any line.

The file's speech is one `transcript/v1` line (RFC 0004), source `video-transcription`, its content WebVTT whose cues carry their times in the file, `provenance.source` the video line's id, `at` the video line's, `end` null. It is no call: the synthesis of calls (`transcript synthesize`, the 06:00 close) leaves its source out, and refuses it when it is named by its id, so a home video's words reach no model endpoint.

## 4. `attribution/v1`: where and when a scene was filmed, by the owner

`kind` MUST be `attribution`. `source` MUST be `manual` and `method` `owner`: a model proposes, the owner binds; no adapter, model or tool writes one. `tier` is the highest tier of its evidence (SPEC §4): 2 for a family's video. `at` is when the owner said it; `end` is null.

| Field | Type | Req | Meaning |
|---|---|---|---|
| `schema` | `"attribution/v1"` | MUST | |
| `raw_id` | string | MUST | `<scene ref>@<first 12 hex of the SHA-256 of {place, when}>`: the same answer for the same scene is one line |
| `ref` | object | MUST | `{ kind: "scene", value: <scene ref> }` |
| `scene` | object | MUST | `{ video, start_s, end_s }`: the video line's id and the offsets, so a reader needs no parser |
| `place` | object | one of | `{ type, id, registry, label }`: `type` `place` (`id` the `places.json` name) or `asset` (`id` the `assets.json` id), `registry` `logbook` (RFC 0037 §3.3) |
| `when` | object | one of | `{ from, to, precision }`: two local days, both inclusive, and `day`, `month`, `season`, `year` or `range` |
| `method` | `"owner"` | MUST | |
| `draft` | string | MAY | the scene draft confirmed, when there was one |
| `evidence` | array of string | SHOULD | the draft, the video line, the transcript |
| `logbook_head` | hex sha256 | SHOULD | the head the owner answered against |
| `supersedes` | string | MAY | the standing attribution of the same scene this one corrects |
| `extra` | object | MAY | `proposal` (what was proposed) and `changed` (whether the owner's answer differs from it) |

A line carries `place`, `when`, or both, never neither.

**Rules.** 1. An attribution never modifies the line it names; readers join by `ref` (RFC 0006 rule 1, RFC 0038 §3.3 rule 1). 2. One standing line per scene: the last one not retracted and not superseded. 3. A correction is a new line with `supersedes`; the wrong one stays, superseded. 4. A place is an entity of the owner's registries, never a coordinate of the line's own: a map takes the place's coordinates from `places.json` and an asset's from its positions. 5. A scene ref that a later inference with other settings no longer cuts the same way still names its stretch of the file: the attribution stands.

**The review** is RFC 0037 §5's `review KIND` with `KIND` `video`: one more queue of the one review sitting, beside the person, the org, the idea, the asset and the place, and listed with them by `review` alone. `--accept N[,N]` takes what scene N's draft proposes, `--reject N[,N]` writes the scene's no (§5) and `--json` is the queue, or what was written, as for every kind. The scene's own answers are `review video`'s options, refused for every other kind as a place's are refused for the rest: `--place N NAME` and `--date N WHEN` confirm with the owner's own place or date, `--ask N[,N]` keeps the scene to ask the family (§6), `--asked` and `--answered` list the scenes kept to ask and those confirmed, and `--top N`, a place's option too, counts scenes. The lock is the sitting's, one rule for every queue: the queue is read and the owner asked with no lock held, and each answer's lines are appended under the record's writer lock, at once on a terminal; nothing about a scene needs more, and nothing the owner does while looking at one (playing the stretch of the file, say) waits on the lock or holds it.

```json
{"$schema":"https://json-schema.org/draft/2020-12/schema","title":"attribution/v1","type":"object",
 "required":["schema","raw_id","ref","scene","method"],
 "properties":{
  "schema":{"const":"attribution/v1"},
  "raw_id":{"type":"string"},
  "ref":{"type":"object","required":["kind","value"],"properties":{"kind":{"const":"scene"},
   "value":{"type":"string","pattern":"^[^#\\s]+#t=\\d+(\\.\\d+)?,\\d+(\\.\\d+)?$"}}},
  "scene":{"type":"object","required":["video","start_s","end_s"]},
  "place":{"type":"object","required":["type","id","registry"],"properties":{"type":{"enum":["place","asset"]},"registry":{"const":"logbook"}}},
  "when":{"type":"object","required":["from","to","precision"],"properties":{
   "from":{"type":"string","format":"date"},"to":{"type":"string","format":"date"},
   "precision":{"enum":["day","month","season","year","range"]}}},
  "method":{"const":"owner"},"draft":{"type":"string"},"evidence":{"type":"array","items":{"type":"string"}},
  "logbook_head":{"type":"string","pattern":"^[0-9a-f]{64}$"},"supersedes":{"type":"string"},"extra":{"type":"object"}},
 "anyOf":[{"required":["place"]},{"required":["when"]}]}
```

## 5. The scene's no: `scene-review/v1`

The owner's statement that a scene was **not** filmed where or when its draft proposed, or, for a scene with nothing proposed, that there is nothing to name. It is a line of its own, never RFC 0037's `entity-review/v1`: a scene is not an observed thing of RFC 0037's five kinds, and a no that named a place or an asset under that profile would be read by every reader of `entity-review` lines (`logbook.contrib.entities.reviews`, the person's, the org's, the idea's, the asset's and the place's queues) as a no about that place or asset. No such reader reads this kind.

`kind` MUST be `scene-review`. `source` MUST be `manual` and `method` `owner`: no adapter, model or tool writes one. `tier` MUST be the highest tier of the lines it answers (the draft, the video line, the transcript), and never under 2 (§7). `at` is when the owner said it; `end` is null.

| Field | Type | Req | Meaning |
|---|---|---|---|
| `schema` | `"scene-review/v1"` | MUST | |
| `raw_id` | string | SHOULD | `scene-review:<scene ref>@<first 12 hex of the SHA-256 of {proposal}>`: the same no on the same proposal of the same scene is one line |
| `ref` | object | MUST | the scene's id: `{ kind: "scene", value: <scene ref> }` (§1), as an attribution names it |
| `scene` | object | SHOULD | `{ video, start_s, end_s }`: the ref's video line id and offsets in seconds, so a reader needs no parser; when present, equal to the ref's, and `end_s` after `start_s` (the schema below cannot say either) |
| `verdict` | `"different"` | MUST | the scene was not filmed at the place or on the date or in the range `proposal` names; with `proposal` null, nothing the review offered names it. No other verdict is defined: a yes is an attribution (§4) |
| `proposal` | object or null | MUST | the proposal it answers, exactly as the draft carried it under `extra.proposal` (§3): `{place, when, confidence, when_confidence?}`, or null for a scene with nothing to go on |
| `draft` | string | MUST | the id of the scene draft whose proposal it answers |
| `supersedes` | string | MAY | the scene's standing no this one replaces: a later inference proposed something else for the same scene, and the owner refused that too |
| `method` | `"owner"` | MUST | |
| `evidence` | array of string | SHOULD | the draft, the video line, the transcript |
| `logbook_head` | hex sha256 | SHOULD | the head the owner answered against |
| `extra` | object | MAY | |

**Rules.** 1. A `scene-review` line binds nothing and changes no line: the scene's draft and the video line stand as they were. 2. While a no stands, a review never offers its scene the proposal it answered, from any later draft; a no whose `proposal` is null holds back a later draft with nothing to propose. 3. **One standing no per scene**, as SPEC §3 has every derived reader read a kind: the no not retracted and not named in a later no's `supersedes`. A no on a scene that has a standing no supersedes it: the scene's no is the new one, and the proposal the superseded one answered is held back no longer, so a later inference that proposes it again asks again; `show` lists the superseded no with a mark. 4. Retraction (RFC 0003) applies: a retracted no counts for nothing, the proposal it answered returns, and a no it superseded stands again. 5. A no on a scene with a standing attribution is refused: an attribution is corrected by a new one that supersedes it (§4 rule 3), or retracted. 6. No reader of `entity-review/v1` lines reads a `scene-review/v1` line, and no reader of this RFC reads an `entity-review/v1` line as a scene's no.

```json
{"$schema":"https://json-schema.org/draft/2020-12/schema","title":"scene-review/v1","type":"object",
 "required":["schema","ref","verdict","proposal","draft","method"],
 "properties":{
  "schema":{"const":"scene-review/v1"},
  "raw_id":{"type":"string"},
  "ref":{"type":"object","required":["kind","value"],"properties":{"kind":{"const":"scene"},
   "value":{"type":"string","pattern":"^[^#\\s]+#t=\\d+(\\.\\d+)?,\\d+(\\.\\d+)?$"}}},
  "scene":{"type":"object","required":["video","start_s","end_s"],"properties":{
   "video":{"type":"string"},"start_s":{"type":"number","minimum":0},"end_s":{"type":"number","minimum":0}}},
  "verdict":{"const":"different"},
  "proposal":{"type":["object","null"]},
  "draft":{"type":"string","minLength":1},
  "supersedes":{"type":"string"},
  "method":{"const":"owner"},
  "evidence":{"type":"array","items":{"type":"string"}},
  "logbook_head":{"type":"string","pattern":"^[0-9a-f]{64}$"},
  "extra":{"type":"object"}}}
```

## 6. Ask the family: an open `task/v1`

"Ask the family" is the owner's to-do, so it is RFC 0016's line, not a new one: `source` `manual`, tier 2, `list` `videos`, `status` `open`, `title` saying which file and which stretch, `raw_id` `videos-ask:<scene ref>@<time>` (rule 2), `extra.scene` the scene ref. A later page shared with the family reads the open ones. When the scene is answered, the task is written again, `done`, superseding it.

## 7. Tiers

| Line | Tier | Why |
|---|---|---|
| `video/v1` | 2, MUST | other people's faces and voices; a title or description may name them |
| `transcript/v1` of a video, and its WebVTT | 2 (RFC 0004) | spoken personal content |
| `draft/v1` of a scene, and its frame descriptions | 2: the highest of what it read | derived data inherits its evidence's tier |
| `attribution/v1` | 2 | its evidence is the draft, the video, the transcript |
| `scene-review/v1` | 2: the highest of the lines it answers, never under 2 | its evidence is the draft, the video, the transcript |
| `task/v1`, list `videos` | 2 (RFC 0016) | the owner's words |

Nothing derived from a family's video is written below 2, so none of it crosses a destination whose ceiling is 1.

## 8. Example (synthetic)

Ines Nordmann of Oslo, who does not exist, lists her family's folder; one tape, `Home 01`, digitised in 2019:

```json
{"at":"2026-10-14T19:30:00Z","end":null,"tz":"Europe/Oslo","source":"drive-videos","kind":"video","tier":2,
 "payload":{"schema":"video/v1","raw_id":"1HomeTape01SyntheticVideoId01","library":"google-drive","title":"Home 01",
 "file":{"id":"1HomeTape01SyntheticVideoId01","name":"Home 01","path":["Familiens videoer"],"mime_type":"video/mp4",
  "url":"https://drive.google.com/file/d/1HomeTape01SyntheticVideoId01/view"},
 "bytes":3221225472,"duration_s":4012.48,"width":720,"height":576,"digest":{"md5":"0f343b0931126a20f133d67c2b018a3b"},
 "extra":{"drive_created":"2019-03-02T10:00:00Z","drive_modified":"2019-03-02T10:41:12Z"}}}
```

Its second scene shows a sign on a pier; she confirms the place the draft proposed:

```json
{"at":"2026-10-15T18:02:11Z","end":null,"tz":"Europe/Oslo","source":"manual","kind":"attribution","tier":2,
 "payload":{"schema":"attribution/v1","raw_id":"019cadd3-6bc0-7dcd-9133-0000000005a0#t=40.00,90.00@5c1e0b2a7d43",
 "ref":{"kind":"scene","value":"019cadd3-6bc0-7dcd-9133-0000000005a0#t=40.00,90.00"},
 "scene":{"video":"019cadd3-6bc0-7dcd-9133-0000000005a0","start_s":40.0,"end_s":90.0},
 "place":{"type":"place","id":"Vollen Brygge","registry":"logbook","label":"Vollen Brygge"},
 "method":"owner","draft":"019cadd3-6bc0-7dcd-9133-0000000005b2",
 "evidence":["019cadd3-6bc0-7dcd-9133-0000000005b2","019cadd3-6bc0-7dcd-9133-0000000005a0","019cadd3-6bc0-7dcd-9133-0000000005a1"],
 "logbook_head":"34cb1808a3e7cf1e88351f1dedff1cfbc4ab0a3b1846d04150b8b707cc1d0f2c",
 "extra":{"proposal":{"place":{"type":"place","id":"Vollen Brygge","registry":"logbook","label":"Vollen Brygge"},"when":null,"confidence":"high"},"changed":false}}}
```

Its fourth scene, a snowy road, the draft placed at home; she says it was not, and the scene leaves the queue with its proposal, which no later draft brings back while the no stands:

```json
{"at":"2026-10-15T18:04:40Z","end":null,"tz":"Europe/Oslo","source":"manual","kind":"scene-review","tier":2,
 "payload":{"schema":"scene-review/v1","raw_id":"scene-review:019cadd3-6bc0-7dcd-9133-0000000005a0#t=130.00,170.00@a508e5d324d3",
 "ref":{"kind":"scene","value":"019cadd3-6bc0-7dcd-9133-0000000005a0#t=130.00,170.00"},
 "scene":{"video":"019cadd3-6bc0-7dcd-9133-0000000005a0","start_s":130.0,"end_s":170.0},
 "verdict":"different",
 "proposal":{"place":{"type":"place","id":"Hjem","registry":"logbook","label":"Hjem"},"when":null,"confidence":"medium"},
 "draft":"019cadd3-6bc0-7dcd-9133-0000000005b4","method":"owner",
 "evidence":["019cadd3-6bc0-7dcd-9133-0000000005b4","019cadd3-6bc0-7dcd-9133-0000000005a0","019cadd3-6bc0-7dcd-9133-0000000005a1"],
 "logbook_head":"4d0f6a2e9b18c3757e0a1d2c6b5f8e9a7c3b2d1e0f9a8b7c6d5e4f3a2b1c0d9e"}}
```

## 9. Open questions

1. **A model's proposals.** The reference proposes by rules over two local models' readings, so no sentence can claim more than its evidence. A local instruct model could read a scene's speech and frames together (a birthday song and a cake are a birthday), under the same evidence rule; whether that is worth its unpredictability is open.
2. **People in a scene.** Faces and voices are the people's, not the scene's place or time; binding a voice is RFC 0038's, and a face's is not yet anyone's. This RFC binds nothing to a person.
3. **The map and the family's page.** `export world` will read the standing attributions (a scene at a place, on a date) when a later change wires them in; the family's shared page will read the open asks. Neither is part of this RFC.
4. **A file replaced in the storage under the same id** keeps the md5 its line recorded, and no copy of the new bytes can be verified against it. Should a changed checksum be a new line superseding the old (and its scenes' attributions follow by offset), or a line of its own?
5. **The transcript's `at`.** Every transcript is presence evidence to the stays reader (SPEC §3.2.3 rule 5); a video's transcript has no known time, so it sits, as an instant, at the moment the record learned of the file. Should the stays reader leave out a transcript whose `extra.time_unknown` is true? (The readers of what was said already do: the synthesis never sends one to a model, and `promises` never reads one, both by its `source`.)

## Amendment 2026-12-16: intro cards

Status: accepted by the captain, 16 December 2026; built with `videos infer` (rules `video-rules/2`), `review video` and `videos index`. What the family's tapes are like, as the captain describes them (16 December 2026): every recording on a tape begins with an **intro card**, a few seconds of one flat colour with large text that gives the year and the place, visually unlike the footage; often someone also says the year at the start. Today `videos infer` cuts each card off as a short scene of its own (two to three seconds between two cuts), reads its year as "a year written in a frame" (`low`) and its place as "a sign that names none of your places", and proposes nothing for the recording the card labels. This amendment makes the card what opens a recording, reads it, and lets the owner confirm what it says in one answer. Three of its parts change this RFC's schemas or rules (3, 4 and 6); the rest is rules and readers, written here so they are decided together.

1. **A card.** A run of frames of at least 1 s and at most 20 s, read on the picture pass `videos infer` already makes (no model, no network): the picture still (each frame like the one before), mostly one colour (the luma's normalised entropy low, one hue over most of the frame), and with text in it (edges in rows, which a frame of one flat colour, a recorder's blue screen or black, has none of). The thresholds are hypotheses, as §3's scene settings are, and enter the inference key. A run that is flat with no text is **no card**: it is a gap, as today.
2. **A card opens a recording.** In §1, a scene is "one continuous recording inside a video file: from one stop of the camera to the next, a DVD chapter, **or the stretch an intro card opens, from the card's first frame to the next card**". `extra.scene.opened_by` gains the value `card`. On a file with a card, the cards cut it: the scene finder does not cut within a card's recording, and the stretch before the first card, when there is one of `merge_s` or more, is cut by the scene finder as today. A file with no card is cut exactly as today. Why the cards and not both: the cards are the family's own chapter marks, one per recording, and the scene finder leans toward cutting too often on purpose (§3's settings); cutting a card's recording again would put the same card before the owner once per camera stop. What this costs: a card's recording that holds two days is one scene. The card names one year for it anyway; the owner can still `--ask` it.
3. **Reading the card.** The card's middle frame is shown to the vision model `videos fetch --models` already brings, with a prompt of its own (`video-card/1`: copy every line of text exactly as written, nothing else). The rules, not the model, read the lines: a **date** as §3 reads a camera's stamp (a year alone is precision `year`; a month or day written is kept to that precision), `when_confidence` `high`: the card is the family's own label. A **place**: when the card's text names a place of `places.json` or an asset of `assets.json` (read whole, as §3's rules read a sign), that entity, `high`; else the card's text that is not the date, as written, as a **written place** (part 4), `high`.
   The speech of the recording's first 30 s is a second piece of evidence for the year: a year said in digits or in words, in English or German ("1994", "nineteen ninety-four", "neunzehnhundertvierundneunzig"); a year of two digits said alone ("ninety-four", "vierundneunzig") counts only beside a card, in the card's century. Agreeing with the card, one more sentence; the confidence stays. Disagreeing, **the card is proposed**, `when_confidence` `medium`, and both sentences are shown, the card's first. A card with no readable year and a spoken year: the spoken year is proposed, `low`, as today. `extra.card` holds `{start_s, end_s, frame_s, lines, year, place, image?}` (the lines as the model copied them, what the rules read, and part 5's still), and `extra.spoken_year` `{year, said: [[from_s, to_s]], agrees}` when a year was heard in the first 30 s.
4. **A written place** (changes §3 and §4). A proposal's or an attribution's `place` MAY be `{type: "written", label, source}`: the place's name as written on the card (`source` `card`) or as the owner gave it in the review (`owner`), with no `id`, no `registry` and never a coordinate. §4 rule 4 gains: a written place has no position; a map places a scene only when the owner later names that place in `places.json` and a new attribution supersedes the written one. In `attribution/v1`'s schema, `place.type` becomes `place | asset | written`, and `id` and `registry` are required only for `place` and `asset`. `review video --place N NAME` takes a name that is none of the registries' as a written place (today it refuses it). Without this part, a card's place could be proposed only when it is already a place of `places.json`, with coordinates: on the family's tapes, almost never.
5. **The card's still** (changes §3's "never pixels"). One still of the card's middle frame is kept, so `review video` and a later family page can show it: a JPEG at most 480 px wide, stored once in the attachment store (sealed at rest when the record names recipients, RFC 0029), tier 2, its reference under `extra.card.image`. It is the one picture kept from a video, and only of a frame part 1 judged a card: flat colour and text, so no footage. Every other frame is deleted once read, as today. Without this part, the review shows the card's lines as read and its offset, and the frame only while the file is still in the cache (`videos infer --keep`).
6. **One answer** (no change of profile). `review video --accept N` already writes one `attribution/v1` with the proposal's place and date together; with part 4 that holds for a card's written place too. `--date N none` or `--place N none` keeps one of the two, as today.
7. **The index, in the order of time** (a reader; no line). `logbook videos index` and its JSON twin (`--json`): every scene of each file's latest inference, oldest first, with its tape, its start and end, its date and place, each marked `confirmed` (the standing attribution) or `proposed` (the standing draft's proposal, unless a standing no holds it back), and its card. Ordered by the date's first day, then its last, then the tape's order in the folder, then the start; scenes with no date come last, by tape and start. A player walks it from the first recording to the last.
8. **The rules' version.** The rules become `video-rules/2` and the draft's source `model:video-rules/2`; the inference key changes, so a file inferred under `/1` is inferred again only when it is fetched again (`videos fetch --again`), and each new draft supersedes the earlier draft of a scene cut the same way (§3); a scene cut differently is a new scene, and an attribution of the old one stands (§4 rule 5).

Not proposed: a further model (the card is found by ffmpeg and read by the vision model already fetched); any network at inference; any change to who writes a place or a date (only the owner's answer in `review video`).

## Amendment 2026-12-16: who was in a scene, from the owner

Asked by the captain on 16 December 2026, for the labelling game (`/videos/label`): "add who to a scene's
answer. Names come only from me, never from faces." Additive: `attribution/v1` gains one field. It changes
no other field, no envelope and no SPEC, and a line written before it is read as it says.

| Field | Type | Req | Meaning |
|---|---|---|---|
| `who` | array of object | one of | `[{ type: "person", id, registry: "logbook", label }]`: the people the owner says were in the scene, each a canonical person of the record (an entity id the resolution lines name, RFC 0037 §3.3), in the order the owner gave them, each once |

1. **From the owner alone.** A `who` is written only by the owner's answer (`method` `owner`, `source`
   `manual`). No draft proposes one: `extra.proposal` never carries `who`, and no face, voice or model
   is read to fill it. A name the record does not already name, or that names several people or the
   owner, is refused, and nothing is written.
2. **A line carries `place`, `when` or `who`, at least one** (the schema's `anyOf` gains `who`).
3. **`raw_id`** hashes `{place, when}` as before, and `{place, when, who}` only when `who` is given, so
   an answer without it is the same line it always was.
4. **Not presence.** A scene's time is the owner's statement, never a stay's: `who` places nobody on a
   day, and the stays, Day and company readers do not read it. Open question 2 (§9) is answered for the
   owner's own word only; a face's binding stays nobody's.
