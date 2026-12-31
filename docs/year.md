# The Year

`logbook show year YYYY [--html PATH] [--json]` reads one calendar year back from the record: the days
per country, the nights home, away and aboard each asset, the trips in order with their nights and
companions, the flights and their kilometres, the places by nights, the people by days together,
the health lines by month, the weather of the year when the record has it (`adapters/weather.md`),
the keepers by month, and twelve picks, **one day each**: for every
month, the day with the most evidence, rendered with the day reader. It is a reader (ADR 0013): a
function of the record at its head, composed from the readers that already exist — `rollup`,
`trips`, `day` — over one reading of the year's days, derived every time and never written.

```bash
logbook show year 2026                     # the year as text
logbook show year 2026 --html ~/2026.html  # one self-contained page: inline CSS, no script, no asset; prints
logbook show year 2026 --json              # the same Year as one JSON object, the picks' Days inside
```

## The typical year

`logbook show year typical [--json]`, and `/life/typical-year` in `logbook serve` (linked from Life),
read what the years have in common: "Around 23 June you are near Bergen: all 7 years." It needs no
track. Photos that know where they were taken are enough, so a folder of them is a first hour's
worth: `logbook start`, or `logbook add ~/Pictures`, then `logbook show year typical`.

### From your photos, in the browser

`logbook start` needs no other command. It makes the record at `~/Logbook` when there is none and opens a
page that says which photos it found and how many:

- **Apple Photos** on a Mac, read from the library's own database, so photos kept in iCloud count too.
  macOS keeps the library closed to a terminal until you allow it (System Settings, *Privacy & Security*,
  *Full Disk Access*); the page says so when it is.
- **Google Photos**, from a Takeout unzipped in your Downloads, in one part or several.
- **Your Pictures folder**, and *Another folder*: any folder or disk, found by clicking.

It reads them as `logbook add` does (the same lines; the same photos again write nothing), shows how far it
is, and goes to the year. *Stop here* keeps what was read. When there is no year yet, it says what is
missing. No picture is copied, moved or changed. The pages are on the server `logbook start` runs and not on
`logbook serve`'s, and they answer this machine's own browser alone, never a phone.

A day is one point: the last fix of the day, else the last of your own photos with a point (never
one somebody sent you, nor a screenshot). Points within 25 km are one spot, called by your own place
in `places.json` within 5 km of its centre ("near" it when some of those days were further off),
else by the city of the nearest large airport within 60 km, else by its country. A year counts with
20 days in 7 months, once it is over, and with at least a third of the days your usual year has, so
a year that is hardly there does not speak for the others. Four such years are needed. A month
counts with three days in it, a country with two. A year's home is the spot with most of its days,
so a move is two homes and not a trip.

Each finding is one rule, and says nothing unless a second look agrees. There are 27; most years make
some of them speak and leave the others silent. They stand under four headings: what comes back, how you
move, what changed, what happened once.

| Rule | Says | Second look |
|---|---|---|
| the same days | a spot you are at around one date, in 60 % of the years or more | two thirds of the spot's years are around that date, and luck would give it less than once in a hundred times |
| every year | the countries in every year | at most a third of your countries |
| latitude | your northernmost and southernmost month, on average, from years with three days or more in it | ten degrees apart, in most years |
| a month abroad | a month that belongs to one country: three days there or more, and more than in any other country abroad | twice as likely as any day there in the other months |
| the return | the spot away from home in most years | it stands alone at the top |
| at home | the longest time with no day abroad | half as long again as the next, no silence over 30 days in it |
| first times | the year with most new countries | three or more, more than any other year, the first two years left out |
| furthest | the furthest from the nearest of that year's homes | two days there, so one wrong point says nothing; the homes of the years beside it give the same answer, so a move is not a journey |

| a feast | Easter, Christmas Eve or New Year's Eve at the same spot away from home, four years in a row or more | up to the last one; a year without a word of that day ends the run |
| a script | a month with two spots in it, always in the same order | five years, at most one the other way round |
| the same places | the spots away from home in every year | two to five of them, at most a third of your spots |
| the quiet month | the one month without a day abroad | you are abroad so often in the others that luck would give it less than once in a hundred times |
| the first move | the date your year leaves home for the first time, within one week in the last four years | the days before it are known, and you do not leave so often that luck gives it |
| easter | Easter somewhere else every time | six Easters known, no spot with more than two |
| new year | 1 January in several countries | five of them known, half as many countries as years |
| the camera day | the weekday most photographed, from years that rest on photos | 1.4 times the last weekday, first in most years, more than luck |
| the way | the way travelled most, from one day to the next | twenty times, and twice as often as the next |
| home stays | half of your stays at home end within so many days, a week at most | three years with 300 days, twenty stays, no silence in them |
| fewest | the fewest countries in any year | five or more even then |
| laps | the straight lines between your days, in laps of the Earth | two laps; a spot seen on one day alone is left out |
| equator | how often you crossed it, at least | six times; the same |
| weekends | weekends in two countries, more often than before | five years with thirty weekends known, each of the last two 1.6 times the ones before |
| shorter stretches | the longest time in one country in a year, shrunk to less than half | six years with 300 days, each of the last shorter than each of the first |
| a whole month | the last calendar month in one country, a year ago or more | every month since has two countries in the record |
| all months | the first year with your home country in every month | the four years before each have a month without it |
| the fullest month | the month with most countries, four or more | it stands alone at the top |
| a winter skipped | a winter with one day in twenty north of Madrid at most | twenty days known in it, and most of your other winters are up there |

It looks for no person and ranks nothing. A sentence does use your own place names, so a place you
called after somebody ("Ola's cabin") shows that name. It never points out a place that stopped
appearing: the reason may be a loss, and you did not ask. Countries are as coarse as `rollup
countries` says they are. A rule read it; it may be wrong, and you decide.

### A picture to share

`/life/typical-year/picture` in `logbook serve` (linked from the page) makes one picture for a friend: up to
five of the sentences in your own voice, "Around 23 June I am near Bergen", over the years as squares. It
holds less than the page does. The names of your own places are taken out before the rules run, so it says
countries and the large city nearby; home is only ever "home"; no point is in it; and the sentences about
how long you stay at home and about a winter skipped are kept back. It does show about when you are usually
away, which is for you to weigh. You see the picture as it will be, and can leave any sentence out.

Nothing is sent by the Logbook. On a phone the button opens the phone's own share sheet; on a computer it
saves a PNG. The share sheet needs a secure address (`https`, or the machine itself); elsewhere the picture
is saved. The picture alone is `/life/typical-year.svg`, with its typefaces inside.

## What a Year is

The window is the year's days the owner's track covers — the first to the last day with a
location line, clipped to the year, as `rollup --year` clips it — so a day the record knows
nothing about is nothing: not a night in transit, not a zero, not a pick. A year the record has
no day in says so and the page is empty.

One `reading.read` of the window serves every section, and each section is the reader it names,
for that year:

1. **Countries** — days per country from the overnight stay, in transit and unknown apart
   (`rollup countries`, and its rule: a place with a country in `places.json`, else the nearest
   large airport's zone).
2. **Nights** — home, away, in transit, and the nights aboard each asset (`rollup nights`).
3. **Trips** — every run of nights away from home, in order (`trips`): the dates, the nights
   (`aboard <asset>` for an asset trip), the route, the flights in and out, the named places
   visited and the people confirmed present.
4. **Flights** — the count, the kilometres, the long-haul count and the count by evidence, then
   every flight (`rollup flights`).
5. **Places, by nights** — every named place and asset, then the top unnamed clusters, each with
   its nights, stays, hours and the people confirmed there (`rollup places`), ordered by nights
   and then hours; the page says `0 nights` for an office, since that is the point.
6. **People** — by days together: days, nights, the last real contact and the places shared
   (`rollup people`, the confirmed set only; a tagged face is a proposal and not a day together).
7. **Health, by month** — sleep, steps, resting heart rate and HRV (`rollup health --by month`);
   a field no day of the month has a line for is an em dash, never a zero.
8. **Keepers, by month** — the `keeper/v1` lines standing (RFC 0024), by lane, for every month
   the window touches.
9. **One day each** — twelve picks, one per month, each rendered with the day reader exactly as
   `logbook day` prints it, the night before included.

## The pick

The evidence of a day is counted from its Day: the **attachments** across its rows — events,
transcripts, notes, mail threads, calls, messages, photos and keepers, as the Day counts them —
plus the **people confirmed** present (never a proposal), plus **one** when the day has a flight
or a new place. A new place is a named place not stayed at earlier in the year, or an unnamed
stay further than 300 m (the distance `setup places propose` groups by) from every earlier unnamed stay
of the year; home is never new, and a stay counts on the day it began.

```
score = attachments + people confirmed + (1 if a flight or a new place)
```

For each month, the pick is the day with the highest score; of equals, the day with more lines
logged; of equals still, the earlier day. A month with no line is no pick (`no days`), and a month
whose days have lines but no evidence shows its fullest day. Under `--json` every day of the window
is listed under `scored` with its evidence, so the choice can be checked.

On the persona's fortnight (`tests/persona.py`, nobody in it is real), the Wednesday lunch — an
event and a photo, Kari confirmed, the cafe a new place — scores four, and so does the Saturday
aboard Solvind — a note and a photo, Ola confirmed, the marina and the anchorage new; the Saturday
has the boat's own track in the record too, so it has more lines, and it is June's pick. The
Monday flight to Zürich scores two: the calendar entry attached to the move, and the flight; the
new places that day are not a second one.

## A synthetic example

The demo record (`logbook demo --days 365 --seed 7`), whose Oslo persona does not exist, read for
2026 — the record starts on 1 June, so the window is June to December and the first five months
have no days:

```
2026  2026-06-01 – 2026-12-31 · 214 days
  countries     NO 176 days · CH 24 days · DK 14 days · in transit 0
  nights        122 home · 92 away · 0 in transit · 46 nights aboard Nordlys
  trips         31 trips · 92 nights away
    2026-06-06 – 2026-06-06  1 night · route Cabin · places Cabin · with Ola Nordmann
    2026-06-08 – 2026-06-10  3 nights · route Zurich · in XY 561 OSL → ZRH · out XY 562 ZRH → OSL · with Marta Keller, Jonas Weber
    2026-06-15 – 2026-06-20  6 nights aboard Nordlys · route aboard Nordlys · places Marina · with Anders Vik, Ola Nordmann
    …
  flights       30 flights · 30,050 km · 0 long-haul · declared 7, inferred 8, tracked 15
    2026-06-08  XY 561  OSL → ZRH · 1,426 km · tracked
    2026-06-11  XY 562  ZRH → OSL · 1,426 km · inferred
    …
  places        by nights
    Home (home)                                 122 nights · 123 stays · 1,887 h
    Cabin (other)                               8 nights · 8 stays · 208 h · with Ola Nordmann
    Marina (asset-berth)                        7 nights · 23 stays · 194 h · with Anders Vik, Ola Nordmann, Sigrid Moen
    Office (other)                              0 nights · 91 stays · 672 h · with Liv Berg, Per Hansen
    Nordlys (yacht)                             46 nights · 62 stays · 963 h · with Anders Vik, Ola Nordmann, Sigrid Moen
    unnamed:
    47.3769,8.5417 (Zurich)                     24 nights · 24 stays · 468 h · with Marta Keller
    …
  people        by days together
    Liv Berg                                    last 2026-12-25 · Office
    Per Hansen                                  last 2026-12-25 · Office
    Ola Nordmann                                last 2026-12-28 · Cabin, Marina
    …
  health        by month
    2026-06  sleep 6.8 h (29 nights) · 8,425 steps (30 days) · resting 57 bpm (52–61, 30 days) · hrv —
    …
  keepers       by month
    2026-06  9 (8 memory, 1 art)
    …

  one day each
  January       no days
  …
  June          2026-06-03 · 10 attachments, 1 person, a new place
    2026-06-03  Wednesday
      night before  Home · home
      night after   Home · home
      country       NO (place Home)

      00:00–07:25  stay   Home · 7 h 25 min
      07:25–07:45  move   643 m · 20 min · walk
      07:45–11:45  stay   Office · 4 h · 1 event
          event        One to one 09:00–09:45
          with         Liv Berg (calendar)
      …
```

## The page

`--html PATH` writes the same Year as one HTML file and prints `year 2026: wrote PATH`. The page
is self-contained: its CSS is inline, it has no script, loads no font, image or stylesheet, and
links nowhere, so it reads the same in twenty years and offline, and it prints: the sections have
tables whose headers repeat on every sheet, the picks start on a fresh sheet and none of them is
split across two. Everything the record says is escaped; a note that reads `<b>` stays text. The
picks are the day reader's rows, in a monospace block, so the page shows exactly what the terminal
does.

`--html PATH --print` writes a Volume instead — a cover, a contents page and one spread
per month with the facts, a map drawn from the location lines and the keepers as hero photos, for
A4 and US Letter — and [On paper](print.md) says how to make the PDF.

The Year also prints: `--html PATH --print` is a Volume (a cover, contents, a spread a
month) and `--poster` one sheet, A2 or A3, a square a day in the ink of its night — both in
[On paper](print.md).

## The JSON

`--json` prints one object: `year`; `window` (`since`, `until`, `days`; `null` for a year the
record has no day in); `head`, the chain head the Year was read at; `warnings` (the trips reader's,
when `places.json` names no home); `countries` (`countries` as `{country, days}`, `in_transit`,
`unknown`); `nights` (`home`, `away`, `in_transit`, `aboard` as `{asset, name, nights}`); `trips`,
each as `show trips --json` gives it with `people` as names, without its `flights` and `lines` keys, and
with one key more, `asset_name`, the name of the asset the trip was aboard (`Nordlys`; `asset` stays
its id, `nordlys`), `null` for a trip on land; `flights`
(`count`, `km`, `long_haul`, `unmeasured`, `by_evidence`, `flights`); `places` (`places`, `assets`,
`unnamed`, each entry with `nights`, `stays`, `hours`, `first`, `last` and `people` as names; an
unnamed cluster with its `id`, the stay id `setup places name` takes, `label`, `lat`, `lon`, `aboard`
and `city`); `people` (`id`, `name`, `days`, `nights`, `stays`, `last_contact`, `places`,
`confirmed`); `health`, one entry per month with the rollup's `sleep`, `steps`, `resting_hr` and
`hrv`, their line ids inside; `keepers`, one entry per month with `count`, `memory` and `art`;
`picks`, twelve entries of `month`, `day`, `evidence` (`attachments`, `people`, `flight`,
`new_place`, `lines`, `score`) and `page`, the Day as `logbook day --json` gives it; and `scored`,
the evidence of every day of the window. Nothing is written.

## One trip

`logbook show trip <id-or-date> [--html PATH] [--json]` reads one trip back the same way: one of the
runs of nights away that `trips` lists, named by its derived id (`trip:2026-06-15:2026-06-20`, the
last part of every `trips` row) or by any day inside it, the return day included. It is a reader
too (ADR 0013, ADR 0019): composed from `trips`, `days`, `rollup health`, the keepers and the
transaction lines over one reading of the days around the trip — a week either side, widened
while the run of nights away touches the window's edge, so a week is read from a month and never
from a year — derived every time and never written.

```bash
logbook show trips --year 2026                         # every trip of the year, its id last on the row
logbook show trip trip:2026-06-15:2026-06-20           # the yacht week as text
logbook show trip 2026-06-17 --html ~/yacht-week.html  # the same trip, named by a day inside it, as one page
logbook show trip 2026-06-17 --json                    # the Trip as one JSON object
```

The sections, in order:

1. **Route** — the stays slept at, in night order, each with its nights and dates: a named place,
   else the coordinates labelled as the Day labels them (the airport, `near <place>, x km`, the
   city in parentheses). A week aboard is its anchorages, one stay each, with the asset beside
   them — where `trips` folds the week into `aboard Nordlys`, the page says where the boat lay
   each night. Consecutive nights at one point (within 200 m) are one stay; a night in transit is
   a stay with no place. The **legs** between consecutive located stays carry their great-circle
   kilometres, and a leg that crosses a night in transit says so.
2. **Flights** — in (dated the leaving day) and out (dated the return day), as `trips` has them.
3. **People** — the people confirmed present at the trip's stays (the calendar, a transcript, a
   note, a resolved face), and apart the ones only *proposed* (a tagged face the record does not
   confirm, an all-day entry's attendee); someone confirmed at one stay is never a proposal at
   another.
4. **Nights aboard** — per asset, when any night was spent on one; an asset trip says so in the
   header (`6 nights aboard Nordlys`).
5. **Days** — from the leaving day to the return day, one line each exactly as `logbook show days`
   prints it: the night, the kilometres moved, the flights, the stays and what attached, the
   people, the health triple, the gaps.
6. **Keepers** — per day of the span, by lane, with the photos' names (RFC 0024).
7. **Health** — sleep, steps, resting heart rate and HRV over the span as one period, the
   `rollup health` rule; a field no day has a line for is an em dash, never a zero.
8. **Spend** — every `transaction/v1` line (RFC 0021) dated inside the span, summed per currency
   with a minus sign for money that left (`−119 NOK (1 transaction)`), then each transaction with
   its merchant and category. The section is there only when the record holds a transaction in
   the span.

On the demo record's yacht week (`logbook demo`; nobody in it is real):

```
trip:2026-06-15:2026-06-20  2026-06-15 – 2026-06-20 · 6 nights aboard Nordlys · back on 21 June
  route
     1  2026-06-15               1 night   59.8500,10.6000 · aboard Nordlys
     2  2026-06-16               1 night   59.4300,10.4800 (Sandefjord) · aboard Nordlys
     3  2026-06-17 – 2026-06-18  2 nights  59.0500,10.0300 (Sandefjord) · aboard Nordlys
     4  2026-06-19               1 night   59.8500,10.6000 · aboard Nordlys
     5  2026-06-20               1 night   Marina · aboard Nordlys
  legs          1 → 2 47 km · 2 → 3 49 km · 3 → 4 95 km · 4 → 5 9.7 km
  flights       none
  with          Anders Vik, Ola Nordmann
  aboard        6 nights aboard Nordlys
  days
    2026-06-15  Mon  aboard Nordlys NO               11.1 km  2 stays (2 attached) · with 2 · sleep 6.2 h · 6,671 steps · resting 54 bpm · gap immich
    2026-06-16  Tue  aboard Nordlys NO               47.2 km  1 stay (4 attached) · sleep 6.2 h · 5,978 steps · resting 56 bpm
    …
    2026-06-21  Sun  Home                             1.4 km  2 stays (3 attached) · sleep 7.5 h · 6,703 steps · resting 55 bpm
  keepers       3 (3 memory, 0 art)
    2026-06-16  1 memory  IMG_06161730.HEIC
    …
  health        sleep 6.7 h (7 nights) · 6,417 steps (7 days) · resting 56 bpm (52–61, 7 days) · hrv —
  spend         −119 NOK (1 transaction)
    2026-06-18  Havnekiosken  −119 NOK  groceries
```

A day whose night was at home names no trip (`no trip on 2026-06-02: the night was at home`);
an id that names none says which trip its first day belongs to; without a place of kind `home`
in `places.json` nothing is away, as `trips` says.

### The trip page

`--html PATH` writes the Trip as one HTML file and prints `trip <id>: wrote PATH`. Like the
Year's it is self-contained — inline CSS, no script, no font, image or stylesheet fetched, nothing
linked — and prints with table headers on every sheet. Its route section opens with a **map**:
an inline SVG drawn from the stays' coordinates in an equirectangular projection about the
route's mean latitude (longitude scaled by the cosine of it, so a kilometre is the same length
either way), one `path` per leg — dashed when a night in transit lies between — one mark per
point with the numbers of the stays at it (a bay slept in on the way out and the way back is
one mark, `1, 4`), and a scale bar in whole kilometres. No tiles and no external map: the page
shows the shape of the trip, and the table under it says where each point is. A single stay is
still a map, drawn at a twentieth of a degree across. Everything the record says is escaped.

### The trip JSON

`--json` prints one object: `id`, `start`, `end`, `until` (the return day), `nights`,
`in_transit`, `asset` (the asset every night was aboard, else `null`) and `nights_aboard`
(`{asset, name, nights}`); `head`, the chain head it was read at; `window`, the reading's days;
`warnings`; `route`, one entry per stay with `n`, `first`, `last`, `nights`, `label`, `place`,
`lat`, `lon`, `aboard`, `asset`, `stay` (the stay id) and `in_transit`; `legs` (`from`, `to`, `km`,
`through_transit`); `places`; `days`, one object per day as `show days --json` gives it; `flights_in`,
`flights_out` and `flights`; `people` (`confirmed` and `proposed`, each `id`, `name`, `status`,
`confidence`, `sources`, `lines`); `keepers` (`count`, `memory`, `art`, and `days` with each day's
counts and `photos`); `health` (`sleep`, `steps`, `resting_hr`, `hrv`, the rollup's shape with
line ids); `spend` (`by_currency` as `{currency, amount, count}` and `transactions` with `date`,
`merchant`, `amount`, `currency`, `category`, `provider`, `line`; `null` when there is none); and
`lines`, the trip's line ids. Nothing is written.
