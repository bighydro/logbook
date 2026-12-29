# RFC 0051 — The photo review of a journey

Status: draft · 2026-12-23 · a mechanism: one page and its reader. No new payload profile, no change to the envelope.

A trip leaves hundreds or thousands of photos. Relive mode plays them all back, a cut plays the starred ones, the Day's review asks about them one day at a time. None helps the owner get from a thousand photos to the ten that carry the story, or gives the story and what it taught a place. This page does.

## Five steps, two of them the owner's

| Step | Who | What |
|---|---|---|
| Gather | the reader | the photos of a journey, or of any two days, each once |
| Suggest | the reader | about ten, one a moment, spread over the days |
| **Choose** | the owner | *Keep*, *Not this one*, *Take it out* |
| **Tell** | the owner | words on a photo, and what the trip taught them |
| Show | the reader | the kept photos in order, with the words |

Signing the journey (RFC 0034 amendment 6) comes after, since the words are lines of its days.

## Rules

1. **Any stretch.** FIRST and LAST are a journey's bounds or any two days. A derived journey can run two trips together or last a year; the review never depends on its bounds being right.
2. **One photo, once.** RFC 0002's merge rule, as amended with this RFC. A mark on either line is a mark on the photo, and *Take it out* takes back every one.
3. **Set aside, and said.** Videos, screenshots, received and hidden files are counted, never suggested. What the owner starred is kept whatever it is.
4. **A moment** ends at a pause of more than 30 minutes, a step of more than a kilometre, or the end of the day. Its size is its number of bursts (shots at most 10 seconds apart), not of photos.
5. **The suggestion is a rule, never a model.** A day's largest moment before its second; each week of the stretch in turn; then the largest. Within a moment a favourite, then a camera's photo, then one with people, then the one nearest its middle. The rule judges nothing about a picture, so three others of the moment always stand beside it when there are three.
6. **The owner's no is no line.** *Not this one* is the photo review's bookkeeping (`state/photo-review.json`), shared with the Day's. After two, the moment gives way.
7. **The owner's words are notes, not a star's note.** A keeper is at the photo's tier, 1, and its note travels with it. The words are `note/v1`, tier 2: label `caption`, `at` the photo's, the photo line's id under `extra.photo`; label `lesson`, dated in the stretch, its days under `extra.from` and `extra.to`. New words supersede. Blank words retract the note and the ones it superseded, which would otherwise stand again.
8. **A lesson belongs to a stretch** that holds at least half of the lesson's own days, so it survives a recompute of the journey's bounds and a year's lesson is not shown on one of its weeks.
9. **A face is a proposal.** A name on a photo is the library's guess, shown as one; a face without a name is not mentioned.
10. **The page opens no socket** (RFC 0049 rule 5). A photo without pixels here is counted, with the command that fetches the stretch's previews.
11. **The owner's page only.** Not through a tier gate, not in an export.

## Amendment, 2026-12-24: the photo library

The review ends in a curated photo library, not in ten photos. The marks are the library's own.

12. **Two marks, each without the other.** A *favourite* in the library is a photo the owner would show to anyone. An *album* is one trip or one theme. The record holds the story, the words and the lessons, and no line for a mark made this way.
13. **No limit.** Ten moments are suggested first and more for the asking, day by day. A day's own page shows every photo of it, the ones set aside at its foot.
14. **Chosen once.** A mark made on the page waits (`state/photo-library.json`) until `import attachments immich-marks FIRST LAST --write` tells the library. A mark made in the library shows here once it is asked again. A mark that waits wins until it is told, then the library's word stands.
15. **What is marked already is the start.** A star, a favourite and a photo in another album of the owner's are proposed for the trip's album and never put there by themselves.
16. **Nothing is deleted.** The pass can set or take off a favourite, make an album and put photos in it. It has no request that deletes, and none that takes a photo out of an album: the owner does that in the library. It fills no shared album.
17. **Its own key.** Writing needs a second key that holds `asset.update`, `album.create` and `albumAsset.create` and nothing else, and the pass refuses any other. `asset.update` allows more than a favourite and Immich has nothing narrower, so the pass sends `isFavorite` and no other field.
18. **Logged.** Each change is written to `state/photo-library-log.jsonl` before it is asked for and after it is answered, with what the mark was.

Without a shelf for the days (`--album NAME` makes one) the review is as above, and *Keep* is a star.

## Amendment, 2026-12-29: one photo, one heart

The first real trip made the page slow and hard to read: a journey derived from its whole track at every opening, a page loaded anew at every tap, and four choices beside each photo. Where this differs from the rules above, this stands.

19. **One photo at a time.** The page shows one photo of each moment, large, in the order of rule 5, up to 400 moments. The owner does one thing, a heart, or goes on. The others of the moment are on the day's page.
20. **One heart.** Without a shelf it is a star. With one it is a *favourite* and a place in the album together, so rule 12's two marks are one act; the pass that tells Immich is unchanged. Taking a heart off takes back the favourite and an album place not told yet. A photo already in the album stays there.
21. **Going on is no answer.** It is remembered in the browser alone, and *Not this one* leaves this page. What the Day's review passed over still counts (rule 6).
22. **The page's script sends the heart**, and only that, to this server, under every check a form has (the Origin, the Host, the phone's login). While the record is busy the heart waits in the browser and is sent again. The same heart twice writes once.
23. **Only what is shown is worked out.** Choosing derives no journey and names nobody. The words, the lessons, the names from faces and the way to the signature are under *Your hearts*.

## Example (synthetic)

```json
{"at":"2022-02-01T11:00:00Z","end":null,"tz":"Europe/Oslo","source":"manual","kind":"note","tier":2,
 "payload":{"schema":"note/v1","text":"The ferry was late, so we stayed for the soup.","labels":["caption"],
 "extra":{"photo":"019cadd3-6bc0-7dcd-9133-0000000002a2"}}}
```

## Open questions

1. **People named after the sync.** A library can recognise a person long after the photo was read, and need not mark the photo as changed. The record then never learns it, since a photo is written once. A line beside the photo, as RFC 0049 does for its pixels, would carry it. *Answered 2026-12-29 by [RFC 0052](https://github.com/bighydro/logbook/blob/main/rfcs/0052-faces-v1.md): one line a day, which this page reads.*
2. **Whole hours apart.** The same photo can carry instants a time zone apart in two libraries. It is shown twice today.
3. **A model's draft of the story.** `dream journey` reads the days' notes, so it can draft from the owner's words. Should this page show that draft?
