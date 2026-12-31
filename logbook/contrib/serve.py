"""`logbook serve [--port N]`: the record read in a browser, from this machine only.

A reader (ADR 0013) with another output: server-rendered HTML in place of text, one page per
reader the commands already have. `/day/YYYY-MM-DD` is the Day (`day.read`) as a timeline, each
row's attachments and company folded under a toggle; `/days?from=&to=` is a window one row per
day (`days.read`), each row a link to its Day; `/trips?year=` the trips of a year (`trips.trips`
over one `reading.read`); `/places` the named places of `places.json`; `/assets` the registered
assets and the last fix of each (`asset_status.read`); `/gaps` where each source went quiet
(`gaps.report`); `/world?from=&to=` the page `logbook export world` writes (`world.py`): the
globe, the places, the assets on their tracks, the stays, the journeys and a time scrubber; `/today`
redirects to the Day the owner is in now: the current date in the record's timezone, the date before
until the record's `day_start` (RFC 0036), whose Day then says where it begins. The Library's
shelves: `/journeys?year=` the journeys that began in a year, the latest first (`journeys.shelf`),
and `/journeys/FIRST/LAST` one journey (`journeys.read`): its days linking their Days, its stays as
dots on a plain canvas drawn here, the promises made on it; `/people` the People door (`door_people`,
RFC 0047 §4.3): everyone by closeness, each a thread, then the review queue of `people review`, and
`/people/ID` one person's whole thread; `/manifest?portfolio=` the orgs the owner named under
what they decided about them (`orgs.shelf_of`, RFC 0037 §11), or only those one portfolio holds, and
the review queue of `review org`, `/org/ID` one org (`orgs.page_of`) and `/manifest/people` the
people with more than one org, the money only when asked and the gate reads tier 3, and a portfolio
only when the gate reads tier 3; `/ideas` the ideas the owner named by stage (`ideas.shelf_of`, RFC
0037 §11) and the review queue of `review idea`, `/idea/ID` one idea (`ideas.page_of`). `/line/ID`
is one line as the record holds it, read-only, through the gate (`Site.page_line`): every Day row
that is a line links to it. `/photo/ID` is a photo line's pixels from the record's own attachment
store, the Day's thumbnails (`Site._photo`, `day_photos.stored`), through the gate too. Every
derived row on them carries its evidence folded:
what it rests on, the day, the ids of the lines. Every page is built from the index and the
readers, so a Day renders in the time `logbook day` takes whatever the record's length, and nothing
is written by a GET: every page is answered from the record at its head.

Nine pages write, on a POST. `/places` carries the review queue of `setup places review`
(`places_review.read`, the same order, `PAGE_SIZE` clusters a page), and its forms post to
`/places/review` (`Site.write`), which names a cluster or rejects it through the engine's own
`accept` and `reject`, so `places.json`, the naming note and `state/places-review.json` are what the
CLI writes. A journey's page posts its name to `/journeys/name` (`journeys.name`, what `logbook add --trip`
runs), and its signing page, `/journeys/FIRST/LAST/sign`, to `/journeys/sign`, which signs the days it
showed in one act (`journey_sign`, `day sign --journey ID --expect DIGEST`); the People page's queue posts
to `/people/review`, Merge through `people_review.accept` and Not the same person through
`people_review.reject` (`people review --accept`, `--reject`); the Manifest's queue posts to
`/manifest/review` (`entity_review.accept` and `reject`, `review org --accept`, `--name`, `--reject`) and an
org's page its status and its
portfolio to `/manifest/status` (`entity_status.write`, `status org … --portfolio`); the Ideas
shelf's queue posts to `/ideas/review` and an idea's page its status to `/ideas/status`, through the
same functions as `review idea` and `status idea`. The Day
carries the owner's two acts on it, Reflect and Sign (`Site._reflect`, `Site._sign`): the reflection posts to
`/day/YYYY-MM-DD/reflect` and is written through `day reflect`'s own `reflect.write` (the day's
Wispr Flow draft offered prefilled, a recording heard through `day reflect --audio`'s path when the
command wired one in, `Voice`), and the proposals the rules read in it are checkboxes whose form
posts to `/day/YYYY-MM-DD/sign`, which signs the day through `reflect.close`, the code `day reflect
--sign` runs: `signing.sign` with the lines confirmed, the accepted dispositions and the reflection,
a signed day signed again superseding its signature. In the evening and when signed again that form
is Keep and sign (RFC 0043 §5): the pencil's sentences kept, a decision's revisit day, the day in a
word and the day's tasks answered, parsed by `keep.asked` and written through `keep.prepared` and
`keep.write` inside `reflect.close`, the lines `day sign --keep` writes; and today's evening offers
*Dream the day so far*, `dream day TODAY --evening`, posted to the reflect route under the owner's
`dream` entry alone (`Site._dream`). The Day also carries the owner's two acts on
lines already in the record: a star on every row that is a line, posting to `/star` (`Site._star`:
`stars.star` and `stars.unstar`, the lines `logbook star` and `unstar` write; the photo review at the
Day's foot posts there too, its Star a star and its Not a keeper `day_photos.pass_over`, the review's
bookkeeping and no line), and a "with…" field
in the header's `with` row, its names completed from the canonical people by a `datalist`, posting
to `/with` (`Site._with`: `presence.state`, the lines `logbook with` writes). The Library's write
acts, allowed because the server binds 127.0.0.1 and runs as the record's own user: a POST is
answered only when the connection comes from this machine (the client address is loopback) and the
form was submitted from the server's own pages (the browser's `Origin`, when it sends one, names
127.0.0.1); a request that came through a proxy (`phone.proxied`: a Host that is not 127.0.0.1 or
[::1], or any proxy's header, `Forwarded` and `Via` among them) is answered only once `logbook setup phone`
names the owner's own phone in `logbook.json` and it is the phone's, through Tailscale Serve
(`phone.allows`: its origin, its Host and its login, all at once); anything else is a 403 and
nothing is written. Every write is one at a time
(`Site._write_lock`) and through the CLI's own function, under the record's writer lock and never
waiting for it: another command writing is one answer for every act, the shelves', the Manifest's
and the Day's alike (`Site._busy`): a 409, one sentence (`BUSY`), the form's input kept in a form
that sends it again, and nothing written. After a write the head has moved, and the next request
reads the record again as after a sync. The policy's `write` list (the MCP door, ADR 0022) is never
read: this is the owner's own page.

The server keeps nothing between requests but the head it last saw. When a sync moves the head
while it runs, the next request brings the index to the new head first (`Site.current`: once,
under a lock, so requests that arrive together wait for one rebuild instead of racing their own on
one file) and every page reads the new lines; no restart. A page that is the record's and nothing
else carries an ETag made from the head and what else it reads (`Site.etag`), sent with
`Cache-Control: no-cache`, so a browser keeps it and asks again each time, and a reload at the same
head is a 304 that renders nothing. `/assets` and `/gaps`, which the clock moves, carry none.

Three rules, each enforced here and tested in `tests/test_serve.py`:

- The server binds 127.0.0.1 and refuses any other host (`HostError`, raised before a socket is
  opened), so the record is readable from this machine and nowhere else. It never resolves a
  name, not even its own. A request is read only when it is this machine's (one Host, 127.0.0.1,
  [::1] or localhost with the server's port, or none, and no proxy's header) or the owner's named
  phone's through Tailscale Serve, never Funnel (`Site.gate`): any other Host is a 421 (DNS
  rebinding), any other proxied request a 403, nothing read. No page may be framed (`UNFRAMED` in
  every policy, `X-Frame-Options: DENY` on every answer).
- A page is one HTML document with one inline stylesheet: no font, no stylesheet link, no script
  fetched, and no reference to any URL but the server's own paths. The one image is a Day's
  thumbnail of a photo, from `/photo/ID`, the record's own attachment store and nothing else: the
  Day's policy allows images from the server alone (`DAY_IMAGES`), every other page's none, an
  `<img>` is written only for pixels the store holds in a type every browser draws, and any other
  photo is counted, never a broken image; a static page draws none. A journey's relive page
  (`/journeys/FIRST/LAST/relive?day=`, `relive`) allows images from the server too: its day's photos
  from `/photo/ID` and its day's map from `/journeys/FIRST/LAST/relive/map/DAY.svg`, the map file
  drawn here (`map.svg`). A script is inline on a few pages, each named in that page's
  Content-Security-Policy by its hash and by nothing else: the Places page's keys (`PLACES_SCRIPT`:
  Enter, n and Space), the Day page's record button (`DAY_SCRIPT`, only where the server can hear a
  recording: it records with the browser's own MediaRecorder and sends the recording with the form,
  never by a fetch), the World page's canvas (`world.SCRIPT`, its data in two JSON blocks a browser
  never runs), the relive page's keys and swipe (`relive.SCRIPT`: it follows the page's own links
  to the day before and after) and the voyage's slider, play and click (`voyage.SCRIPT`, its points in
  one JSON block a browser never runs, its map from `/life/voyage/map.svg`) and the typical year's
  picture (`typical_picture.SCRIPT`: it draws the picture on the page as a PNG for the share
  sheet); every other page's policy allows no script. The header tells the browser what the markup
  already does, so nothing a payload carried could make a page fetch from elsewhere even if the escaping
  here were wrong.
- Read-only but for the POSTs above. The pages call the readers; the readers never write (not
  even `policy/stays.json`), and a GET writes nothing: a draft is offered, a proposal is a box, and
  nothing is taken until the owner clicks.

The text grammar is the commands' own (`day.span_text`, `days.night_text`, `gaps.runs`, …), so a
row reads here as it prints there.

`logbook export site` writes the same pages as files (`logbook/contrib/site.py`): a `Site` made with `href`
renders every link through it (a relative path to a file, or None for plain text), through the gate
`tiers` (`reading.read`), with its own `nav` and `footer`, and without the forms and pagers a static
page has nothing to submit to. The rendering is this module's either way. The Day says in its footer
that no model touched it (`NO_MODEL`): its rows are computed and a model's draft is headed as one."""

from __future__ import annotations

import base64
import contextlib
import contextvars
import dataclasses
import email
import faulthandler
import functools
import hashlib
import http.client
import ipaddress
import json
import math
import os
import re
import secrets
import select
import signal
import socket
import socketserver
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from concurrent.futures import CancelledError as FuturesCancelled
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from datetime import UTC, date, datetime, timedelta
from email.utils import collapse_rfc2231_value
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Any, NamedTuple, TypeVar
from urllib.parse import parse_qs, quote, unquote, urlsplit
from zoneinfo import ZoneInfo

from ..core import (
    assets,
    cancel,
    chapter,
    day_start,
    drafts,
    goals,
    keepers,
    notes,
    people,
    places,
    policy,
    presence,
    present,
    previews,
    reading,
    resolve,
    sealing,
    share,
    signing,
    stars,
    stays,
    trips,
    weather,
)
from ..core import day as day_reader
from ..core import days as days_reader
from ..core.chain import Line
from ..core.export import day_range, parse_day
from ..core.flights import Airports
from ..core.index import Index
from ..core.store import NOT_WAITING, HeadMoved, Locked, Logbook, now_utc, retractions
from . import (
    asset_status,
    day_photos,
    day_rhythm,
    door_ask,
    door_gear,
    door_life,
    door_people,
    door_places,
    door_today,
    doors,
    dream,
    entities,
    entity_review,
    entity_status,
    friendship_book,
    gaps,
    heic,
    held_mail,
    ideas,
    journey_photos,
    journey_sign,
    journeys,
    keep,
    label_game,
    library_build,
    life_chapters,
    orgs,
    phone,
    photo_library,
    places_review,
    reflect,
    relive,
    relive_cut,
    search_page,
    shelf_agents,
    shelf_goals,
    shelf_promises,
    sign_run,
    spend,
    stories_page,
    timeline_page,
    together,
    trip_page,
    typical_picture,
    typical_year,
    voyage,
    week_close,
    week_page,
    week_paper,
    world,
)
from . import plan as plan_reader
from .map import MapError

if TYPE_CHECKING:  # both read the adapters: loaded by the People page and `logbook start`, never by `--help`
    from . import first_year, people_review

T = TypeVar("T")
HOST = "127.0.0.1"  # the one host the server binds; anything else is refused
PORT = 8765
SERVE_DREAM = "serve: dream the day so far"  # its command in state/spend.jsonl
LIMIT_S = 15.0  # a page read longer than this is stopped and said so (`serve --limit`)
RENDERS = 2  # pages read at once; the rest wait their turn, within their limit
# Today and the Days are read in a slot of their own (`own_slot`): never behind the heavy doors in the
# pool of `RENDERS`, which on a record of millions of lines can hold it past the limit (RFC 0047 §8)
DAY_RENDERS = 2
WATCH_S = 0.25  # how often a waiting request looks at its reading and its browser
IDLE_S = 60.0  # a kept-alive connection idle this long is closed
# a request answered before its body is read (a refusal, a form too large) is closed gracefully: after
# the answer, at most this much of the body is read and dropped, for at most this long, so the socket
# closes with nothing unread (a reset otherwise, which on Windows can reach the client before the answer)
DRAIN_BYTES = 64 * 1024
DRAIN_S = 1.0
# a closing server lets a form already being written finish, never cut halfway, for at most this long
# (a recording is heard before it is written: a minute of speech is a while); it answers none of them
WRITE_WAIT_S = 60.0
WATCH_EVERY_S = 30.0  # the server asks itself for its icon this often (`Watchdog`)
SILENT_S = 5.0  # an answer slower than this is no answer
STUCK_AFTER = 2  # this many in a row, and the server leaves for its service manager to start again
STUCK_EXIT = 70  # EX_SOFTWARE: a non-zero exit, which launchd's KeepAlive and systemd's on-failure restart
WINDOW_DAYS = 14  # `/days` without a window: the record's last fortnight
HEAD_CHARS = 12
UNFRAMED = "frame-ancestors 'none'"  # no page in another's frame, which could borrow the owner's click
CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; font-src 'self'; form-action 'self'; base-uri 'none';"
    f" {UNFRAMED}"
)  # every policy below is this one with a script or images allowed, and none is framed
SHOWN_MESSAGES, LONG_CONVERSATION = 10, 30  # a conversation of more than 30 shows 10, the rest folded
DAY_PATH = re.compile(r"^/day/(\d{4}-\d{2}-\d{2})$")
TODAY = "/today"
SHELVES = "/shelves"  # the shelves listed, as before: a link from the gear (`door_gear`)
# the record's pages, not the clock's (and every Day, journey, person and org)
RECORD_PAGES = frozenset(
    {"/", "/days", "/trips", "/places", "/world", "/journeys", "/people", "/manifest", "/manifest/people"}
    | {"/ideas"}
    | {"/promises", "/goals", "/agents"}  # the shelves' lists
    | {"/search"}  # the record's words (`search_page`)
    | {SHELVES}  # the shelves listed, the front page before Today
    | {"/life"}  # the Life door (`door_life`)
    | {voyage.PATH, voyage.TWIN, voyage.MAP_PATH}  # the voyage, on the Life door (`voyage`)
    | {stories_page.PATH}  # what people told (`stories_page`)
    | {typical_year.PATH}  # what the years have in common (`typical_year`)
    | {typical_picture.PATH, typical_picture.SVG_PATH}  # and a picture of it (`typical_picture`)
    | {life_chapters.PATH}  # the chapters the record suggests (`life_chapters`)
    | {door_ask.PATH}  # Ask v1, the record's words as moments (`door_ask`)
    | door_gear.RECORD_PAGES  # the gear's parts the record and its settings make (`door_gear`)
)
JOURNEY_PATH = re.compile(r"^/journeys/(\d{4}-\d{2}-\d{2})/(\d{4}-\d{2}-\d{2})$")  # its first and last day
SIGN_PAGE_PATH = re.compile(r"^/journeys/(\d{4}-\d{2}-\d{2})/(\d{4}-\d{2}-\d{2})/sign$")  # `journey_sign`
PHOTOS_PAGE_PATH, PHOTOS_TWIN = journey_photos.PATH, journey_photos.TWIN  # a journey's photo review
_RELIVE = (
    r"^/journeys/([0-9]{4}-[0-9]{2}-[0-9]{2})/([0-9]{4}-[0-9]{2}-[0-9]{2})/relive"  # a journey played back
)
RELIVE_PATH = re.compile(_RELIVE + "$")  # one day of it, `?day=` (`relive`)
RELIVE_TWIN = re.compile(_RELIVE + r"\.json$")  # the same day as JSON, for an agent
RELIVE_MAP = re.compile(
    _RELIVE + r"/map/([0-9]{4}-[0-9]{2}-[0-9]{2})\.svg$"
)  # its map, an image of this machine
CUT_PATH = "/relive/cut"  # a cut of relive mode, its presets when it names none (`relive_cut`)
CUT_TWIN = "/relive/cut.json"  # the same cut as JSON
CUT_MAP = re.compile(r"^/relive/cut/map/([0-9]{4}-[0-9]{2}-[0-9]{2})\.svg$")  # a day's map in a cut
RELIVE_BACK = re.compile(  # where a star on it returns: a day of it, from a person's side or the owner's
    _RELIVE + r"\?(?:with=[A-Za-z0-9._:-]+&)?day=[0-9]{4}-[0-9]{2}-[0-9]{2}\Z"
)
PERSON_PATH = re.compile(r"^/people/([^/]+)$")  # a canonical person, by entity id
PERSON_JOURNEYS_PATH = re.compile(r"^/people/([^/]+)/journeys$")  # the journeys you shared (`together`)
PERSON_TOGETHER = re.compile(r"^/people/([^/]+)/together\.json$")  # what you shared, as JSON (`together`)
PERSON_PLACES = re.compile(r"^/people/([^/]+)/places\.svg$")  # the places together on the map file
BOOK_PATH = re.compile(r"^/people/([^/]+)/book$")  # the friendship book of one person (`friendship_book`)
PLACE_PATH = re.compile(r"^/places/([^/]+)$")  # a named place, by its id (`door_places`, RFC 0047 §4.4)
ORG_PATH = re.compile(r"^/org/([^/]+)$")  # a named org, by entity id (RFC 0037 §11)
IDEA_PATH = re.compile(r"^/idea/([^/]+)$")  # a named idea, by entity id (RFC 0037 §11)
PROMISE_PATH = re.compile(r"^/promises/([0-9a-f]+)$")  # one promise, by its proposal id (`shelf_promises`)
GOAL_PATH = re.compile(r"^/goals/([^/]+)$")  # one goal, by the id of any line of its chain (`shelf_goals`)
TIMELINE_PATH = re.compile(r"^/timeline/(?:(?:day|week|month|year)/[0-9W-]+|life)$")  # a zoom (timeline_page)
REVIEW_PATH = "/places/review"  # the Places page's writes: POST only, from this machine only
NAME_PATH = "/journeys/name"  # the Journeys page's form: `add --trip`; likewise
JOURNEY_SIGN_PATH = journey_sign.POST  # a journey's signing page: `day sign --journey ID --expect DIGEST`
JOURNEY_PHOTOS_PATH = journey_photos.POST  # a journey's photo review: words on a photo, what it taught
HEART_PATH = journey_photos.HEART  # and the heart on a photo, which the page's own script may send
QUESTIONS_PATH = "/people/questions"  # the day's questions about people (`questions_page.PATH`), always live
QUESTIONS_ANSWER = "/people/questions/answer"  # its forms: POST only, as every act's
PEOPLE_REVIEW_PATH = "/people/review"  # the People page's queue: `people review --accept`, `--reject`
MANIFEST_REVIEW = "/manifest/review"  # the Manifest's queue: `review org --accept`, `--name`, `--reject`
MANIFEST_STATUS = "/manifest/status"  # an org's page: `status org ORG DISPOSITION`
MANIFEST_PATHS = (MANIFEST_REVIEW, MANIFEST_STATUS)  # under the writer lock, never waiting for it: a 409
IDEAS_REVIEW = "/ideas/review"  # the Ideas shelf's queue: `review idea --accept`, `--name`, `--reject`
IDEAS_STATUS = "/ideas/status"  # an idea's page: `status idea IDEA DISPOSITION`
IDEAS_PATHS = (IDEAS_REVIEW, IDEAS_STATUS)  # likewise: a 409 when another command writes
# the Library's forms
LABEL_PATH = "/videos/label"  # the labelling game for a television, scene mode (`label_game`)
LABEL_ANSWER = "/videos/label/answer"  # its form: POST only, as every act's
LABEL_TWIN = "/videos/label.json"  # the same scene, or the answered one, as JSON
WRITE_PATHS = (
    REVIEW_PATH,
    NAME_PATH,
    JOURNEY_SIGN_PATH,
    JOURNEY_PHOTOS_PATH,
    HEART_PATH,
    PEOPLE_REVIEW_PATH,
    QUESTIONS_ANSWER,
    *MANIFEST_PATHS,
    *IDEAS_PATHS,
    LABEL_ANSWER,
)
BY_SCRIPT = (LABEL_ANSWER, HEART_PATH)  # the acts a page's own script may send (`phone.by_script`)
DAY_ACT = re.compile(r"^/day/(\d{4}-\d{2}-\d{2})/(reflect|sign)$")  # the Day's two acts: POST only, likewise
REFLECT, HEAR, SIGN = "reflect", "hear", "sign"  # the acts a Day's forms name
DREAM = "dream"  # the evening's *Dream the day so far*, posted to the Day's reflect route (`Site._dream`)
REVISIT, TASK = "revisit-", "task-"  # Keep and sign's fields: a decision's day by number, a task by its id
PROPOSED = "Pencil: proposed by the review's rules, yours to accept, name or turn down"  # a queue's head
PENCIL = "pencil"  # the anchor of the evening's pencil, where Dream the day so far sends the owner back
STAR_PATH = "/star"  # the Day page's star on a row (RFC 0041), through `stars.star` and `stars.unstar`
WITH_PATH = "/with"  # the Day page's "with…" field, through `presence.state`
LINE_ACTS = (STAR_PATH, WITH_PATH)  # the Day's acts on its lines: POST only, likewise; a 409 when busy
PASS = "pass"  # the photo review's Not a keeper, posted to STAR_PATH: no line (`day_photos.pass_over`)
PHOTOS = "photos"  # the Day page's anchor of its photo review, where the review's acts send the owner back
WEEK = "week"  # the anchor of a Sunday's week draft (`dream week`), which the other six days link to
LINE_PATH = re.compile(r"^/line/([^/]+)$")  # one line as written, read-only, through the gate
PHOTO_PATH = re.compile(r"^/photo/([^/]+)$")  # a photo line's pixels from the attachment store, likewise
WEEK_PATH = re.compile(r"^/week/(\d{4}-W\d{2})$")  # the week page (RFC 0043 §8, `week_page`)
WEEK_ACT = re.compile(r"^/week/(\d{4}-W\d{2})/close$")  # its one act, Close the week: POST only, likewise
CLOSE = "close"  # the Day page's anchor of Reflect and sign, where a write sends the owner back
# pages the record's today moves too (this year, anniversaries, drift, the stale orgs and ideas): in the tag
# /goals: a goal goes past; /world: its window ends on today, whatever the calendar holds after it;
# /places: what comes next, and the last year its places are ordered by;
# and the gear's: its quiet sources, its Manifest's stale orgs (`door_gear`)
CLOCK_PAGES: tuple[str, ...] = (
    "/people",
    "/manifest",
    "/org/",
    "/ideas",
    "/idea/",
    "/goals",
    "/world",
    "/life",
    "/places",
)
CLOCK_PAGES += door_gear.CLOCK_PAGES
TRIP_KINDS: tuple[str, ...] | None = (
    trips.READ_KINDS
)  # the lines a year's trips parse; the rest from the index
SPILL_DAYS = 2  # a reading of days holds the night after the last and the morning after that
ID_SHOWN = 4  # line ids an evidence row prints; the rest are counted
PAGE_SIZE = 20  # clusters a page of the review queue; "more" is the next page
SHOWN = 30  # an org's timeline rows shown before the rest fold
PAGES_KEPT = 64  # pages the server keeps by their tag, the latest asked for last (`Site._keep`)
PAGE_BYTES_KEPT = 64 * 1024 * 1024  # and at most this many bytes of them
SHARED_KEPT = 32  # readings `Site.shared` keeps for the record as it stands, the oldest going first
DAY_KEPT = 48  # readings the Day keeps beside them (`Site._day_reading`): a few each for the days last read
DAY_LATER_KEPT = 12  # the Day's readings beyond the day (`Site._day_later`): today's, and a few before
FORM_BYTES = 64 * 1024  # the most a form may carry: a name, a reflection, the proposals accepted
# another command holds the writer lock: every act's one answer, a 409 (the owner's word of 14 Oct 2026)
BUSY = "Another command is writing to the record; nothing was written. Try again in a moment."
# the fields of the forms the owner types in, shown again in the busy answer's form; the rest kept hidden
TYPED = {
    "text": "your reflection",
    "answer": "your answer",
    "name": "the name",
    "names": "who was there",
    "reason": "the reason",
    "portfolio": "the portfolio",
    "intention": "next week's intention",
    "word": "the day in a word",
}
AUDIO_BYTES = 64 * 1024 * 1024  # the most a recording may carry: half an hour of speech, even as WAV
STATE_FILES = (
    places_review.STATE_FILE,
    day_photos.STATE_FILE,
    photo_library.STATE_FILE,  # the marks a journey's photo review shows
    *week_page.HOLD_FILES,  # Hold's reports, whose counts the week page reads
    spend.LOG_FILE,  # Today says when the morning's dream was refused
)  # record-relative bookkeeping the pages read, in the tag
NO_MODEL = "No model touched this page. What a model drafted is marked as a draft."  # the Day's footer
TIERS_SAID = (  # under the Day's header: what crosses where (SPEC §4), in the Library's words
    "Where you were (tier 1) may travel; what was said (tier 2) stays home unless a policy entry names"
    " where it may go, and money and health (tier 3) never leave without one."
)
NO_DEVICE_WITH = "no device saw this day: say who was there"  # the `with` row of a day with no stay
#: the Day page's footer in place of `read-only`: the forms on it that write a line, and only those
DAY_WRITES = "Reflect and Sign, the with field and the stars write to your record; nothing else here does"
NONE_CONFIRMED = "nobody confirmed; proposed below"  # the `with` row when only a row's proposals name anyone
TIER_TITLE = (  # a shelf header's tier, on hover; never the words of a tier a gated page does not read
    "The highest tier this page's gate reads (SPEC §4): 1 places, photos and the calendar;"
    " 2 notes, messages and mail; 3 money and health."
)
AUDIO_SUFFIXES = {
    "audio/webm": ".webm",
    "video/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/aac": ".aac",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/flac": ".flac",
}  # a recording's suffix when its name gives none, so the engine's decoder knows it
PLACES_SCRIPT = """
(function(){
var keys={Enter:"button[value=name]",n:"button[value=reject]",N:"button[value=reject]"," ":"a.skip"};
function current(){var all=document.querySelectorAll(".cluster");
for(var i=0;i<all.length;i++){if(all[i].getBoundingClientRect().bottom>60)return all[i];}return null;}
document.addEventListener("keydown",function(e){
var t=e.target,tag=t&&t.tagName;
if(e.altKey||e.ctrlKey||e.metaKey)return;
if(tag==="INPUT"||tag==="TEXTAREA"){if(e.key==="Escape")t.blur();return;}
if(tag==="BUTTON"||tag==="A"||tag==="SUMMARY")return;
var c=current(),sel=keys[e.key];if(!c||!sel)return;
var el=c.querySelector(sel);if(!el)return;
e.preventDefault();
if(el.tagName==="A")location.assign(el.getAttribute("href"));else el.click();
});
})();
"""
PLACES_SCRIPT_HASH = (
    "sha256-" + base64.b64encode(hashlib.sha256(PLACES_SCRIPT.encode("utf-8")).digest()).decode()
)
PLACES_CSP = CSP.replace("style-src", f"script-src '{PLACES_SCRIPT_HASH}'; style-src")
DAY_SCRIPT = """
(function(){
var form=document.querySelector("form.audio");if(!form)return;
var button=form.querySelector("button.record"),input=form.querySelector("input[type=file]");
var media=navigator.mediaDevices;
if(!button||!input||!window.MediaRecorder||!window.DataTransfer||!media||!media.getUserMedia)return;
button.hidden=false;
var recorder=null;
button.addEventListener("click",function(){
if(recorder){recorder.stop();return;}
media.getUserMedia({audio:true}).then(function(stream){
var parts=[];recorder=new MediaRecorder(stream);
recorder.ondataavailable=function(e){if(e.data&&e.data.size)parts.push(e.data);};
recorder.onstop=function(){
stream.getTracks().forEach(function(t){t.stop();});
var type=(recorder.mimeType||"audio/webm").split(";")[0];
var ext=/mp4|aac/.test(type)?"m4a":(/ogg/.test(type)?"ogg":"webm");
var t=new DataTransfer();t.items.add(new File(parts,"reflection."+ext,{type:type}));
input.files=t.files;recorder=null;button.disabled=true;button.textContent="Hearing it";form.submit();};
recorder.start();button.textContent="Stop, and hear it";
},function(){button.textContent="No microphone here";button.disabled=true;});
});
})();
"""
DAY_SCRIPT_HASH = "sha256-" + base64.b64encode(hashlib.sha256(DAY_SCRIPT.encode("utf-8")).digest()).decode()
DAY_IMAGES = CSP.replace("default-src 'none';", "default-src 'none'; img-src 'self';")  # a Day's thumbnails
DAY_CSP = DAY_IMAGES.replace("style-src", f"script-src '{DAY_SCRIPT_HASH}'; style-src")
WORLD_CSP = CSP.replace("style-src", f"script-src '{world.SCRIPT_HASH}'; style-src")
RELIVE_SCRIPT_HASH = (
    "sha256-" + base64.b64encode(hashlib.sha256(relive.SCRIPT.encode("utf-8")).digest()).decode()
)
# a journey's relive page: its keys and swipe, its photos and its map from this machine (RFC 0047, amended)
CUT_SCRIPT_HASH = (
    "sha256-" + base64.b64encode(hashlib.sha256(relive_cut.SCRIPT.encode("utf-8")).digest()).decode()
)
CUT_CSP = DAY_IMAGES.replace("style-src", f"script-src '{CUT_SCRIPT_HASH}'; style-src")  # the player
RELIVE_CSP = DAY_IMAGES.replace("style-src", f"script-src '{RELIVE_SCRIPT_HASH}'; style-src")
VOYAGE_SCRIPT_HASH = (
    "sha256-" + base64.b64encode(hashlib.sha256(voyage.SCRIPT.encode("utf-8")).digest()).decode()
)
# the voyage: the doors' policy (its fonts, its map from this machine) and its slider, play and click
VOYAGE_CSP = doors.CSP.replace("style-src", f"script-src '{VOYAGE_SCRIPT_HASH}'; style-src")
PICTURE_SCRIPT_HASH = (
    "sha256-" + base64.b64encode(hashlib.sha256(typical_picture.SCRIPT.encode("utf-8")).digest()).decode()
)
# the picture of the typical year: the doors' policy (the picture from this machine) and its one script,
# which draws that picture as a PNG and hands it to the device's share sheet
PICTURE_CSP = doors.CSP.replace("style-src", f"script-src '{PICTURE_SCRIPT_HASH}'; style-src")
# the picture itself: its two faces are inside it, and it may load nothing
PICTURE_SVG_CSP = "default-src 'none'; style-src 'unsafe-inline'; font-src data:; frame-ancestors 'none'"
SVG_TYPE = "image/svg+xml"
JSON_TYPE = "application/json"
# the relive page's additions to the stylesheet: the Day's strip of photos, flush left, and the map
RELIVE_STYLE = """
ul.strip{list-style:none;display:flex;flex-wrap:wrap;gap:.5rem;padding:0;margin:.35rem 0 0}
ul.strip li{display:flex;flex-direction:column;align-items:flex-start;max-width:8rem;font-size:14px}
ul.strip img{display:block;max-width:100%;width:8rem;height:auto;border-radius:12px}
ul.strip li.mute{align-self:center}
img.map{display:block;width:100%;max-width:30rem;height:auto;margin:.6rem 0;border:1px solid var(--line);
border-radius:16px}
"""
LABEL_SCRIPT_HASH = (
    "sha256-" + base64.b64encode(hashlib.sha256(label_game.SCRIPT.encode("utf-8")).digest()).decode()
)
# the labelling game: a tape the viewer picked on the laptop, played by the browser (`blob:`), and its
# answers sent to this server by the script (`connect-src 'self'`); nothing else
LABEL_CSP = CSP.replace(
    "default-src 'none';", "default-src 'none'; media-src blob:; connect-src 'self';"
).replace("style-src", f"script-src '{LABEL_SCRIPT_HASH}'; style-src")
PHOTOS_SCRIPT_HASH = (
    "sha256-" + base64.b64encode(hashlib.sha256(journey_photos.SCRIPT.encode("utf-8")).digest()).decode()
)
# the photo review: its photos from this machine, and its script, which sends a heart to this server
PHOTOS_CSP = DAY_IMAGES.replace("img-src 'self';", "img-src 'self'; connect-src 'self';").replace(
    "style-src", f"script-src '{PHOTOS_SCRIPT_HASH}'; style-src"
)
LABEL_STYLE = """
video.scene{display:block;width:100%;max-height:62vh;background:#000;border-radius:16px}
form.label{display:grid;gap:.6rem;margin:1rem 0;font-size:1.25rem}
form.label input{font-size:1.25rem;padding:.4rem .6rem}
div.beside{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:1rem}
"""
CUT_STYLE = """
div.cut{background:var(--bg);min-height:85vh}
div.cut:fullscreen{padding:2rem;overflow:auto}
div.cut section.slide{text-align:center}
div.cut img.photo{display:block;margin:0 auto;max-width:100%;max-height:72vh;height:auto;border-radius:16px}
div.cut p.caption{font-size:1.4rem;margin:.6rem 0 .2rem}
div.cut img.map{display:block;width:100%;margin:.6rem auto;max-width:20rem;height:auto;
border:1px solid var(--line);border-radius:16px}
"""
DOOR_CSP = doors.CSP.replace("style-src", f"script-src '{DAY_SCRIPT_HASH}'; style-src")  # Today, recording
# the Places door: the doors' policy and its queue's keys
PLACES_DOOR_CSP = doors.CSP.replace("style-src", f"script-src '{PLACES_SCRIPT_HASH}'; style-src")
YEAR = re.compile(r"^\d{4}$")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
EN_DASH, ARROW, DOT = day_reader.EN_DASH, day_reader.ARROW, day_reader.DOT
HTML = "text/html; charset=utf-8"
Cell = str | tuple[str, str]  # a table cell: text, or (text, css class)
Toggle = Callable[[Sequence[str], bool], str]  # a row's line ids (and: only when starred) → its star
Href = Callable[[str], str | None]  # a server path → the link to write, or None for plain text

DAY_STYLE = """
p.tiers{color:var(--pencil);font-size:14px;margin:0 0 1rem}
a.raw{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;
font-size:14px;font-family:var(--mono);margin-left:.35rem;vertical-align:middle;color:var(--pencil);
text-decoration:none;font-variant-numeric:tabular-nums}
ul.strip{list-style:none;display:flex;flex-wrap:wrap;gap:.5rem;padding:0;margin:.35rem 0 0 7.5rem}
ul.strip li{display:flex;flex-direction:column;align-items:flex-start;max-width:8rem;font-size:14px}
ul.strip img,ul.review img{display:block;max-width:100%;width:8rem;height:auto;border-radius:12px;
border:1px solid var(--line)}
ul.strip li.mute{align-self:center}
ul.strip span.name,ul.review span.name{overflow-wrap:anywhere}
section.review ul.review{list-style:none;display:flex;flex-wrap:wrap;gap:.9rem;padding:0;margin:.5rem 0 1rem}
ul.review li{display:flex;flex-direction:column;gap:.4rem;width:8.5rem;min-width:0}
form.keep{display:block;margin:0}
form.keep button{padding:0 .9rem}
ul.week{color:var(--pencil);font-size:14px;margin:.3rem 0 1rem}
div.outside ul.strip{margin-left:0}
ul.conversations,ol.messages{list-style:none;padding:0;margin:.2rem 0 0 .8rem}
ol.messages li{padding:.2rem 0;overflow-wrap:anywhere}
ol.messages .clock{min-width:3.2rem}
section.held td{overflow-wrap:anywhere;vertical-align:baseline}
section.held td.at{white-space:nowrap;font-variant-numeric:tabular-nums;font-family:var(--mono);
font-size:14px;
color:var(--pencil)}
details.conversation,details.all{margin:.2rem 0 0}
section.held details.held{margin:1.5rem 0 0}
section.held h3{margin:.8rem 0 .2rem}
span.way{font-weight:500;font-size:13px;font-family:var(--mono);text-transform:uppercase;letter-spacing:.12em;
color:var(--pencil)}
@media (max-width:40rem){ul.strip{margin-left:1rem}}
"""


class HostError(ValueError):
    """A host other than 127.0.0.1 was asked for."""


class NotFound(Exception):
    """No page at this path; the message says so, and why when there is a reason."""


class Redirect(Exception):
    """A page that is somewhere else: `/places?at=` landing on a cluster."""

    def __init__(self, location: str):
        super().__init__(location)
        self.location = location


class Voice(NamedTuple):
    """How the Day page hears a recording: `hear`, the path of `day reflect --audio` that the command
    wires in (`commands.day.voice`; contrib never imports labs), or None with `missing`, why this
    machine cannot (the extra, or its model, not here), which the page says in place of the form."""

    hear: Callable[[Path], reflect.Reflection] | None
    missing: str | None = None


class Upload(NamedTuple):
    """A file sent with a form (`multipart/form-data`): the Day page's recording."""

    filename: str
    content_type: str
    data: bytes


class DayMarks(NamedTuple):
    """What the Day page reads of a day's lines beside the Day (`Site._day_marks`), through its gate:
    the stars standing by the line each marks, the photos standing (id → name), the lines standing."""

    starred: dict[str, stars.Star]
    photos: dict[str, str]
    lines: dict[str, Line]
    drawn: dict[str, bool]  # photo id → whether the store holds pixels a browser draws, filled as asked
    previews: dict[str, Line]  # photo id → its preview line standing (RFC 0049), among the day's lines


class Rows(NamedTuple):
    """What a Day's rows draw beside the reader's words: `raw`, a row's link to its line as written
    (the first of its ids the page reads); `strip`, a row's photos under it; `lines`, the day's lines
    standing by id, which the Drive folds read (`_drive_folded`)."""

    raw: Callable[[Sequence[str]], str]
    strip: Callable[[Sequence[str]], str]
    lines: Mapping[str, Line]


class Closing(NamedTuple):
    """What the Day page's Reflect and Sign read of a day, at the head: its lines and those retracted,
    the reflection standing (as `day reflect` reads it with no input) and the proposals the rules
    read in it, the Wispr Flow draft not yet taken, the standing signature and what signing again
    would keep from it, and `digest`, the proposals as shown, which the Sign form carries back. For
    Keep and sign: `pencil`, the standing draft as `--keep` reads it (`drafts.for_day` under the `dream`
    entry and through the page's tier gate, its sentences and links numbered and marked kept), and
    `word`, the day in a word standing. `hidden`: the page reads no notes, so it shows, quotes,
    offers and numbers nothing of a reflection, nor whether there is one (no proposals, no dictation),
    and `named` is what the Sign form carries for it: its id, or, when hidden, the last line the page
    read (`_read_through`), the same with a reflection or without. A page that reads notes but not the
    tier a reflection is at reads the day as if it had none."""

    lines: list[Line]
    retracted: set[str]
    reflection: reflect.Reflection | None
    proposals: list[reflect.Proposal]
    draft: reflect.Dictation | None
    earlier: Line | None
    kept: str | None
    digest: str
    pencil: Mapping[str, Any] | None = None
    word: Line | None = None
    hidden: bool = False
    named: str = ""


class Stale(Exception):
    """A Day form older than the record: the reflection, its proposals or the draft it offered are
    not what the page showed; a 409, nothing written."""


_READS: contextvars.ContextVar[Reads | None] = contextvars.ContextVar("reads", default=None)
_PATH: contextvars.ContextVar[str] = contextvars.ContextVar("path", default="")  # the page being rendered
# whether the page being rendered was asked by the owner's login through Tailscale Serve (`Site.respond`'s
# `owner`, `phone.reads`): what a cut's tier 2 rests on
_OWNER: contextvars.ContextVar[bool] = contextvars.ContextVar("owner", default=False)


class Reads(NamedTuple):
    """What a page was made of, when it says (`Site.reads`): the lines of the local days `first` to
    `last`, and of `kinds` the lines of any day; the record's settings and who is who beside them. A
    built page that says it is rendered again only when a line comes for those (`library_build`)."""

    first: str
    last: str
    kinds: tuple[str, ...] = ()


class Response(NamedTuple):
    status: int
    body: bytes
    content_type: str = HTML
    etag: str | None = None  # a page of the record at its head: kept by the browser, asked again
    location: str | None = None  # a redirect's target
    csp: str = CSP  # the Places page names its one inline script; every other page allows none
    reads: Reads | None = None  # what the page was made of, when it says; None: the whole record

    @property
    def headers(self) -> dict[str, str]:
        found = {
            "Content-Type": self.content_type,
            "Content-Security-Policy": _unframed(self.csp),
            "Cache-Control": "no-store" if self.etag is None else "no-cache",
            "X-Content-Type-Options": "nosniff",
            # no referrer to any other site; to its own, the page's origin, which a form's POST
            # names (under `no-referrer` a browser sends `Origin: null`, and the write gate refuses it)
            "Referrer-Policy": "same-origin",
        }
        if self.etag is not None:
            found["ETag"] = self.etag
        if self.location is not None:
            found["Location"] = self.location
        if self.status not in (204, 304):
            found["Content-Length"] = str(len(self.body))
        return found


def refused(status: int, message: str) -> Response:
    """A request the Library does not read (`Site.gate`): one sentence on a page that reads nothing of
    the record, no header and no footer (each of which names the record's head and its doors)."""
    body = (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{status} · Logbook</title>\n</head>\n<body>\n<h1>{status}</h1>\n<p>{escape(message)}</p>\n"
        "</body>\n</html>\n"
    )
    return Response(status, body.encode("utf-8"))


def _seq(meta: Mapping[str, Any]) -> int | None:
    """The seq `logbook.json` (or the index, `Site.current`) names; None when it names none."""
    seq = meta.get("seq")
    return seq if isinstance(seq, int) and not isinstance(seq, bool) else None


def _unframed(csp: str) -> str:
    """`csp` forbidding every frame, as every policy here does: a page built before it did keeps its
    policy in the build's `pages.json`, and is sent with the clause added."""
    return csp if "frame-ancestors" in csp else f"{csp.rstrip().rstrip(';')}; {UNFRAMED}"


# -- the site --------------------------------------------------------------------------------------------


class Site:
    """The pages of one record. `respond(path, query)` is pure: the same record at the same head
    and the same request give the same page. The airports table is loaded once, here.

    `tiers` reads the record through that gate (`reading.read`); the server reads every tier, since
    nothing leaves the machine. `href` makes the site static (`logbook export site`): every link is
    written as `href(path)` says, a page carries `nav` and `footer` in place of the server's, and no
    form or pager is rendered. `voice` is how the Day page hears a recording (None: it offers none)."""

    def __init__(
        self,
        lb: Logbook,
        airports: Airports | None = None,
        now: Callable[[], datetime] | None = None,
        tiers: Sequence[int] | None = None,
        href: Href | None = None,
        nav: str | None = None,
        footer: str | None = None,
        voice: Voice | None = None,
        with_drafts: bool = True,
        library: library_build.Library | None = None,
        on_act: Callable[[], None] | None = None,
        read_later: bool = False,
        on_stale: Callable[[str], None] | None = None,
        on_restamp: Callable[[str], None] | None = None,
    ):
        self.lb = lb
        self.airports = airports or Airports.load()
        self.now = now or (lambda: datetime.now(UTC))
        self.tiers = tiers
        self._href = href
        self.static = href is not None
        self.nav = nav
        self.footer = footer
        self.voice = voice
        self.with_drafts = with_drafts  # False: no model's draft (pencil) on the Day (`export site`)
        # the pages built ahead (`library_build`): a GET is answered from them when they hold it, and a
        # page rendered here is added to them; None renders every page (the tests, `export site`)
        self.library = library
        self.on_act = on_act  # told after an act changed the record: the server's rebuild, in the background
        # told the record's head when a built page older than it is served: the server's rebuild, once a head
        self.on_stale = on_stale
        # told the stamp (`library_build.settled`) when it is not the build's: the rebuild, once a stamp
        self.on_restamp = on_restamp
        # the first-run pages, on the server `logbook start` runs and on no other (`first_year`)
        self.start: first_year.Start | None = None
        self._lock = threading.Lock()
        # the review queues are read (their tables built once) and acted on under it
        self._review_lock = threading.Lock()
        # one write at a time: the store's writer lock re-enters within a process, so it keeps out
        # another process's writer, never this server's other thread
        self._write_lock = threading.Lock()
        self._head: str | None = None  # the head the index was last brought to by `current`
        self._indexed: str | None = None  # the head `_add_indexes` last tried
        self._started = secrets.token_hex(4)  # in every tag: after a restart (a new version), every page anew
        self._form_key_bytes: bytes | None = None  # `_form_key`, read once
        # what is kept between requests (`_keep`, `shared`), under one lock held only to look and to put
        self._kept_lock = threading.Lock()
        self._kept: dict[str, Response] = {}  # a page by its tag, the latest asked for last
        self._kept_bytes = 0
        self._shared: dict[tuple[Any, ...], Any] = {}  # a reader's result, for `_shared_state`
        self._shared_state: str | None = None
        self._building: dict[tuple[Any, ...], threading.Lock] = {}  # one build of each result at a time
        self._day_kept: dict[tuple[str, ...], Any] = {}  # the Day's readings, a pool of their own
        self._day_state: str | None = None
        self.read_later = read_later  # the Day's whole-record readings on a thread (`logbook serve`)
        self._day_later_kept: dict[tuple[str, ...], Any] = {}  # by the day they are for: None while read
        self._day_later_threads: list[threading.Thread] = []
        self._day_later_queue: list[tuple[tuple[str, ...], Callable[[], Any]]] = []

    def href(self, path: str) -> str | None:
        """The link to write for a server path: the path itself, or what `href` makes of it."""
        return path if self._href is None else self._href(path)

    def link(self, text: str, path: str, cls: str = "") -> str:
        """`text` (already escaped) as a link to `path`, or as it is when the path has no page."""
        href = self.href(path)
        if href is None:
            return text
        attrs = f' class="{cls}"' if cls else ""
        return f'<a href="{escape(href)}"{attrs}>{text}</a>'

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(str(self.lb.meta["timezone"]))

    def quick(self, path: str, query: str = "", if_none_match: str | None = None) -> Response | None:
        """The answer that reads nothing of the record, or None: the icon, a form's address asked with
        a GET, and a page the build holds (`_built`). The server answers these on the request's own
        thread; everything else is a reading, under the limit (`Handler`)."""
        if path == "/favicon.ico":
            return Response(204, b"", "image/x-icon")
        if (face := doors.FONT_PATH.match(path)) is not None:
            return self._font(face.group(1), if_none_match)
        if path in WRITE_PATHS or path in LINE_ACTS:
            return self._error(405, f"{path} takes the forms of the server's own pages (POST), nothing else")
        if DAY_ACT.match(path) is not None:
            return self._error(405, f"{path} takes the Day page's forms (POST), nothing else")
        if WEEK_ACT.match(path) is not None:
            return self._error(405, f"{path} takes the week page's form (POST), nothing else")
        if self.library is not None and (built := self._built(path, query, if_none_match)) is not None:
            return built  # what the build wrote: no index opened, nothing read
        return None

    def owner_asks(self, asked: phone.Asked | None) -> bool:
        """Whether a request is the owner's own login through Tailscale Serve, the path `logbook setup
        phone` names (`phone.reads`: one Host, the setting's tailnet name; one `Tailscale-User-Login`, the
        setting's; never Funnel), from any of the owner's devices. What a cut's tier 2 rests on: every
        other request, this machine's own browser included, is tier 1 there. A `logbook.json` that
        cannot be read names no owner."""
        try:
            meta = self.lb.meta
        except (OSError, ValueError):
            return False
        return phone.reads(meta, asked)

    def gate(self, asked: phone.Asked, port: int, post: bool = False) -> Response | None:
        """Whether a request is read at all, before anything is (a POST's body too, and then the write
        gate, `write`, has its own say): None when it is this machine's
        (`phone.here`: no proxy, and a Host this machine reads the Library at, with the server's `port`,
        or none) or the owner's phone through Tailscale Serve (`phone.reads`: one Host, the setting's;
        one login, the setting's; never Funnel), the setting read from `logbook.json` with each
        request, as the write gate reads it; else the refusal (`refused`), and nothing of the record
        read. A website the owner opens that points its own name at 127.0.0.1 (DNS rebinding) names
        itself in the Host and is a 421; a request through a proxy that is not the phone's is a 403. A
        `logbook.json` that cannot be read names no phone. A refused POST says nothing was written."""
        if phone.here(asked, port):
            return None
        written = "; nothing was written" if post else ""
        if phone.looks_proxied(asked):
            try:
                meta = self.lb.meta
            except (OSError, ValueError):  # a logbook.json that cannot be read names no phone
                meta = {}
            if phone.reads(meta, asked):
                return None
            return refused(
                403,
                "This Library is read from this machine only, or from your phone through Tailscale Serve"
                f" once `logbook setup phone` names it, never through Funnel{written}.",
            )
        return refused(
            421,
            f"This server answers at http://{HOST}:{port} only, the address `logbook serve` names;"
            f" the name this page was asked at is not this machine's{written}.",
        )

    def moved(self, path: str, query: str) -> Response | None:
        """An old address of the Library (RFC 0047 §9, `doors.MOVED`): `doors.REDIRECT_STATUS` to its
        new home, the moment it named carried, on a page that reads nothing of the record; a 404 for a
        value its new home would refuse; None for every other address, answered as it always was. The
        handler asks it after the read gate (`gate`), so a request the gate refuses is refused here as
        at the new home, and before the build's pages, so a page built at an old address is never the
        answer. The Location is the table's path and the values it parsed, never the request's Host."""
        try:
            location = doors.moved(path, query)
        except ValueError as e:
            return refused(404, f"no page at {path}: {e}")
        if location is None:
            return None
        status = doors.REDIRECT_STATUS
        body = (
            '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            f"<title>{status} · Logbook</title>\n</head>\n<body>\n"
            f'<p>This page has moved: <a href="{escape(location)}">{escape(location)}</a></p>\n'
            "</body>\n</html>\n"
        )
        return Response(status, body.encode("utf-8"), location=location)

    def still_reading(self, path: str, query: str, limit_s: float) -> Response:
        """The page a reading over the limit is answered with (503): what happened and when the page
        will be there, in one sentence each, never a spinner. With the build, the page is being
        built in the background, but for a photo review, which no build holds; without it (live, the
        default), the reading was stopped."""
        target = path + (f"?{query}" if query else "")
        again = f'<a href="{escape(target)}">this page again</a>'
        if library_build.LIVE_REVIEW.match(path):  # always read as it stands, never built ahead
            said = (
                f"This page is read from the record each time you open it, and took longer than {limit_s:g}"
                f" s, so the reading was stopped. Every other door opens as usual."
                f" Try {again}, or fewer days."
            )
        elif self.library is not None:
            said = (
                f"This page reads more of the record than the server reads while you wait ({limit_s:g} s)."
                " It is being built now, in the background, and will be here as a page of its own in a"
                f" few minutes; every other door opens as usual. Try {again} then."
            )
        else:
            said = (
                f"This page took longer than {limit_s:g} s to read, so the reading was stopped and this"
                " machine is free for the other pages; `logbook serve` without `--limit` reads every page"
                f" to its end. Try {again}, or the front page."
            )
        body = f'<h1>Still reading</h1>\n<p class="busy">{said}</p>\n<p><a href="/">The front page</a></p>\n'
        return Response(503, self.document("still reading", body).encode("utf-8"))

    def respond(
        self, path: str, query: str = "", if_none_match: str | None = None, *, owner: bool = False
    ) -> Response:
        """The page at `path`. `if_none_match` is the request's header: when it names the page's
        tag, a 304 and nothing rendered. The tag is taken before the page is read, so a head that
        moves in between makes the tag older than the page, never newer: the next reload reads it
        again rather than keeping a stale page. `owner`: the request is the owner's login through
        Tailscale Serve (`Site.owner_asks`); only a cut reads it (`relive_cut.gate`), and a caller that
        does not say is not the owner."""
        if (found := self.quick(path, query, if_none_match)) is not None:
            return found
        meta = self.current()
        self._add_indexes(str(meta.get("head")))
        if path == TODAY:
            return self._today(meta)
        if (photo := PHOTO_PATH.match(path)) is not None:
            return self._photo(unquote(photo.group(1)), if_none_match)
        if path == LABEL_TWIN:
            return self._label_twin({k: v[-1] for k, v in parse_qs(query).items()})
        if path == CUT_TWIN or CUT_MAP.match(path) is not None:  # a cut's twin and maps: never kept
            return self._cut(path, {k: v[-1] for k, v in parse_qs(query).items()}, owner)
        etag = self.etag(path, query, meta)
        if etag is not None and if_none_match is not None and _matches(if_none_match, etag):
            return Response(304, b"", etag=etag)
        if etag is not None and (kept := self._kept_page(etag)) is not None:
            return kept  # the tag names the page: what the browser may keep, the server may keep too
        params = {k: v[-1] for k, v in parse_qs(query, keep_blank_values=True).items()}
        if RELIVE_TWIN.match(path) is not None or RELIVE_MAP.match(path) is not None:
            return self._relive_file(path, params, etag)
        if (m := PHOTOS_TWIN.match(path)) is not None:
            return self._journey_photos_twin(m.group(1), m.group(2), params)
        if PERSON_TOGETHER.match(path) is not None or PERSON_PLACES.match(path) is not None:
            return self._together_file(path, etag)
        if path in (voyage.TWIN, voyage.MAP_PATH):
            return self._voyage_file(path, params, etag)
        if path == typical_picture.SVG_PATH and not self.static:
            return self._typical_picture(params, etag)
        csp = PLACES_CSP if path == "/places" else WORLD_CSP if path == "/world" else CSP
        if RELIVE_PATH.match(path) is not None:  # its keys, its photos and its map
            csp = RELIVE_CSP
        if PHOTOS_PAGE_PATH.match(path) is not None:  # its photos, and its script
            csp = DAY_IMAGES if self.static else PHOTOS_CSP
        if path == LABEL_PATH:  # the game's keys and its scene's video
            csp = LABEL_CSP
        if path == CUT_PATH:  # the cut's player, its photos and maps
            csp = CSP if self.static else CUT_CSP
        if path == "/places" or PLACE_PATH.match(path) is not None:  # the Places door: the doors' policy
            csp = PLACES_DOOR_CSP if path == "/places" else doors.CSP
        if DAY_PATH.match(path) is not None:
            csp = DAY_CSP if self._records() else DAY_IMAGES
        if path == "/":  # Today: its fonts and its memory's thumbnail from here, the Day's forms
            csp = DOOR_CSP if self._records() else doors.CSP
        if (
            path in ("/life", life_chapters.PATH, stories_page.PATH, typical_year.PATH)
            or path in door_gear.FRAMED
        ):  # Life and the gear's own pages: fonts from here, no script
            csp = doors.CSP
        if path == typical_picture.PATH:  # the picture to share: the doors' policy, and its one script
            csp = doors.CSP if self.static else PICTURE_CSP
        if path == voyage.PATH:  # the voyage: the doors' policy, its map, and its one script
            csp = doors.CSP if self.static else VOYAGE_CSP
        if (
            path == "/people"
            or PERSON_PATH.match(path) is not None
            or PERSON_JOURNEYS_PATH.match(path) is not None
            or BOOK_PATH.match(path) is not None
        ):  # People (`door_people`), the journeys shared, a friendship book: fonts and photos from here
            csp = doors.CSP
        if path == door_ask.PATH:  # Ask: its fonts from here, nothing else
            csp = doors.CSP
        said = _READS.set(None)
        asked = _PATH.set(path)  # the header marks the door the page is in
        near = _OWNER.set(owner)
        # the stamp the page is rendered under, taken before it is read (`_build_too`)
        stamp = library_build.settled(self.lb, self) if self.library is not None else None
        beside = library_build.Beside(self.lb).of(path)
        try:
            rendered = self._page(path, params).encode("utf-8")
            response = Response(200, rendered, etag=etag, csp=csp, reads=_READS.get())
            if etag is not None:
                self._keep(etag, response)
            if self.library is not None and stamp is not None:
                self._build_too(path, query, meta, response, stamp, beside)
            return response
        except NotFound as e:
            return self._error(404, str(e))
        except Redirect as r:
            body = f'<p><a href="{escape(r.location)}">{escape(r.location)}</a></p>\n'
            return Response(302, self.document("places", body).encode("utf-8"), location=r.location)
        except (
            stays.SettingsError,
            places.PlaceError,
            assets.AssetError,
            places_review.ReviewError,
            day_start.DayStartError,
        ) as e:
            return self._error(500, str(e))
        except relive_cut.Refused as e:  # an export of a cut that would hold tier 2
            return self._error(403, str(e))
        except people.PersonError as e:  # nobody the record names, several, or the owner
            return self._error(404, f"no page at {path}: {e}")
        except orgs.OrgError as e:  # an org the record does not name
            return self._error(404, f"no page at {path}: {e}")
        except ideas.IdeaError as e:  # an idea the record does not name
            return self._error(404, f"no page at {path}: {e}")
        except entities.EntityError as e:  # policy/entities.json not what it should be
            return self._error(500, str(e))
        except ValueError as e:  # a day that is not one, a window that runs backwards, a year that is not
            return self._error(400, str(e))
        finally:
            _READS.reset(said)
            _PATH.reset(asked)
            _OWNER.reset(near)

    def reads(self, first: str, last: str, kinds: Sequence[str] = ()) -> None:
        """Say that the page being rendered is made of the lines of the local days `first` to `last`, of
        `kinds` those of any day, and the settings and who is who (`Reads`): its response carries it,
        and the build renders it again only when a line comes for those. A page that says nothing is
        made of the whole record."""
        _READS.set(Reads(first, last, tuple(kinds)))

    def _built(self, path: str, query: str, if_none_match: str | None) -> Response | None:
        """The page the build holds at this address, as it was written; None when it holds none, it
        was built through another gate than this site's (`Page.serves`), it was rendered under another
        stamp than the one the server reads under now (`library_build.settled`: the settings, logbook's
        version and its code) or names none, or the page is one the server always renders
        (`library_build.live`: today's Day, `/today`). A page of a build older than the record's head is
        still the answer, its footer saying when it was built, and the rebuild is told of the head
        (`on_stale`), which builds once for it. A build under another stamp is never the answer: the
        page is rendered, and the rebuild is told of the stamp (`on_restamp`), which builds once for it."""
        assert self.library is not None
        try:
            meta = self.lb.meta
            today = day_start.of(meta).today(self.now()).isoformat()
            stamp = library_build.settled(self.lb, self)
        except (day_start.DayStartError, KeyError, ValueError, OSError, ImportError):
            return None  # the page that says why is rendered
        if (
            self.on_restamp is not None
            and library_build.allowed(self.lb)  # a record that may keep no page: no build to ask for
            and self.library.built().get("settled") != stamp
        ):
            self.on_restamp(stamp)
        if library_build.live(path, today):
            return None
        found = self.library.page(library_build.address(path, query), stamp)
        if found is None:
            return None
        page, body = found
        if not page.serves(self.tiers):
            return None  # built through another gate: rendered through this one
        if path == "/" and not self._built_today(page.at, today):
            return None  # Today as of another day: rendered, as today's Day is
        head = str(meta.get("head") or "")
        if self.on_stale is not None and self.library.built().get("head") != head:
            self.on_stale(head)
        when, changed = self.library.said(page, head, self.lb.root / "logbook.json")
        said = library_build.restamp(body, when, changed)
        etag = page.etag  # the page as written; a note said otherwise now is another page to a browser
        if said != body:
            body, etag = said, f'{page.etag[:-1]}-{hashlib.sha256(said).hexdigest()[:8]}"'
        if if_none_match is not None and _matches(if_none_match, etag):
            return Response(304, b"", etag=etag)
        csp = page.csp if page.csp is not None else CSP
        return Response(page.status, body, etag=etag, location=page.location, csp=csp)

    def _built_today(self, at: str, today: str) -> bool:
        """Whether a page built `at` (the build's UTC stamp) was built on the record's `today`."""
        when = stays.instant(at)
        try:
            return when is not None and day_start.of(self.lb.meta).day(when).isoformat() == today
        except (day_start.DayStartError, KeyError, ValueError):
            return False

    def _font(self, name: str, if_none_match: str | None) -> Response:
        """`/font/NAME`: a face the doors are set in (`doors.FACES`), from the package's own folder;
        a 404 for any other name. It reads nothing of the record."""
        data = doors.font_bytes(name)
        if data is None:
            return self._error(404, f"no font at /font/{name}")
        etag = doors.font_tag(data)
        if if_none_match is not None and _matches(if_none_match, etag):
            return Response(304, b"", etag=etag)
        return Response(200, data, doors.FONT_TYPE, etag=etag)

    def _build_too(
        self, path: str, query: str, meta: Mapping[str, Any], response: Response, stamp: str, beside: str
    ) -> None:
        """A page the build did not hold, rendered for this request, added to it (`asked`): the next
        visit is a file. Never today's Day, and never a page the clock alone moves faster than a build.
        `stamp` is what it was rendered under (`library_build.settled`) and `beside` the files it alone
        reads (`library_build.Beside`), both taken before it was read: when
        the settings changed while it was read, it is not kept, so no build reuses it as of either."""
        assert self.library is not None
        try:
            today = day_start.of(meta).today(self.now()).isoformat()
        except (day_start.DayStartError, KeyError, ValueError):
            return
        if library_build.live(path, today) or not library_build.allowed(self.lb):
            return  # a sealed record turned off while the server runs: its next build removes the rest
        target, head = library_build.address(path, query), str(meta.get("head") or "")
        kept = self.library.pages().get(target)
        if kept is not None and kept.gated and not kept.serves(self.tiers):
            return  # a page another gate built: never kept over
        # a full disk or a cache folder gone, another process building, the record sealed since: the
        # page was answered, and is rendered again next time
        with contextlib.suppress(OSError, library_build.Busy, library_build.Sealed):
            if library_build.settled(self.lb, self) != stamp:
                return  # the settings changed while it was read: of neither stamp, never kept
            self.library.put(
                target,
                response,
                head,
                asked=True,
                tiers=self.tiers,
                seq=_seq(meta),
                settled=stamp,
                beside=beside,
            )

    def _after_act(self, path: str, form: Mapping[str, str], response: Response) -> None:
        """An act changed the record: the built pages it changed are dropped at once (the server renders
        them until the build writes them again, so the owner sees what was written), and the rebuild is
        asked for (`on_act`). Which pages: the page the act returns to and the front page; refused
        because the page was older than the record (409), the page the form was on, so the reload is
        the page as it stands (`library_build.touched`). A page the act returns to at an old address
        (`back=/org/ID`) is answered by its new home (`moved`), and that page is dropped too."""
        if self.library is None:
            return
        returned = urlsplit(response.location or "")
        pages = self.library.pages()
        dropped = library_build.touched(pages, path, response.status, returned.path, form)
        try:
            home = doors.moved(returned.path, returned.query) if returned.path else None
        except ValueError:
            home = None
        if home is not None:
            dropped += library_build.touched(pages, path, response.status, urlsplit(home).path, form)
        self.library.drop(dropped)
        if self.on_act is not None and response.status < 400:
            self.on_act()

    def write(
        self,
        path: str,
        form: Mapping[str, str],
        client: str,
        origin: str | None,
        upload: Upload | None = None,
        *,
        asked: phone.Asked | None = None,
    ) -> Response:
        """`_write`, and the built pages it changed dropped when it wrote (`_after_act`)."""
        response = self._write(path, form, client, origin, upload, asked=asked)
        # the act is written; a cache that cannot be told is the build's, a sealed record keeps none
        with contextlib.suppress(OSError, library_build.Sealed):
            self._after_act(path, form, response)
        return response

    def _write(
        self,
        path: str,
        form: Mapping[str, str],
        client: str,
        origin: str | None,
        upload: Upload | None = None,
        *,
        asked: phone.Asked | None = None,
    ) -> Response:
        """A POST: one of the forms of the server's own pages, each through the function the CLI
        runs for the same act. The Library's (`WRITE_PATHS`), under the record's writer lock: the
        Places page's (`_write_place`), the Journeys page's name (`_write_name`), a journey's signing
        page (`_write_journey_sign`), the People page's
        review (`_write_review`), the Manifest's queue and an org's status (`_write_manifest`), the
        Ideas shelf's queue and an idea's status (`_write_ideas`). A Day's: Reflect and Sign
        (`_reflect`, `_sign`), through `day reflect`'s own functions, and the star and the "with…"
        field (`_star`, `_with`), through `logbook star`, `unstar` and `with`'s. A week's: Close the
        week (`_close_week`), through `goal review`'s and `day reflect --intention`'s.
        Another command writing the record is the same answer on every one of them, caught here
        once (`_busy`: a 409, the form kept), and nothing is written. Refused (403, nothing
        written) unless `client`, the connection's address, is loopback and `origin`, the browser's
        Origin header when it sent one, names 127.0.0.1: this machine, the server's own pages. A
        request that came through a proxy (`phone.proxied`: `asked`, its headers, name a Host that is
        not 127.0.0.1 or [::1], or carry any proxy's header, `Forwarded` and `Via` among them) is
        answered only when `logbook.json` names the owner's phone (`phone`, off by default) and the
        headers are the phone's (`phone.allows`: the Origin, the Host and the login the setting names,
        read with each POST), and never by the Origin's absence. From this machine, a POST its browser
        says was sent from inside a frame or from another site (`phone.cross`: `Sec-Fetch-Dest` and
        `Sec-Fetch-Site`) is refused too, with an Origin or without one.
        A field sent more than once (the Sign form's boxes) arrives as its values joined with commas, as
        `--accept N,N` takes them; `upload` is the file a form carried, the Day's recording. One write at a
        time (`_write_lock`)."""
        day_act = DAY_ACT.match(path)
        week_act = WEEK_ACT.match(path)
        starting = self.start is not None and self.start.takes(path)
        if (
            path not in WRITE_PATHS
            and path not in LINE_ACTS
            and day_act is None
            and week_act is None
            and not starting
        ):
            posts = ", ".join(WRITE_PATHS)
            return self._error(
                404,
                f"nothing to post at {path}; the server's own forms post to {posts}, a Day's to"
                f" /day/YYYY-MM-DD/reflect and /day/YYYY-MM-DD/sign, {STAR_PATH} and {WITH_PATH}, a"
                " week's to /week/YYYY-Www/close",
            )
        if path in BY_SCRIPT and asked is not None and phone.by_script(asked):
            # the game's answers and a photo's heart, sent by the page's own script: as its form's,
            # and every other check stands (the Origin, the Host, the login, never Funnel)
            asked = asked._replace(dest=())
        # through Tailscale Serve (or any proxy): the phone's checks, or nothing
        proxied = phone.proxied(asked)
        if (
            not _loopback(client)
            or (proxied and (starting or not phone.allows(self.lb.meta, origin, asked)))
            or (not proxied and origin is not None and not _loopback_origin(origin))
            or (not proxied and phone.cross(asked))
        ):
            where = f"from {client!r}" + (f", origin {origin!r}" if origin is not None else "")
            what = {
                REVIEW_PATH: "a place is named from this machine only, through the server's own pages or"
                " `logbook setup places review`",
                NAME_PATH: "a journey is named from this machine only, through the server's own pages or"
                " `logbook add --trip`",
                JOURNEY_SIGN_PATH: "a journey is signed from this machine only, through the server's own"
                " pages or `logbook day sign --journey`",
                JOURNEY_PHOTOS_PATH: "a journey's story is told from this machine only, through the server's"
                " own pages",
                HEART_PATH: "a photo is given a heart from this machine only, through the server's own pages",
                PEOPLE_REVIEW_PATH: "a person is merged or told apart from this machine only, through the"
                " server's own pages or `logbook people review`",
                QUESTIONS_ANSWER: "a question about a person is answered from this machine only, through the"
                " server's own pages or `logbook people questions`",
                STAR_PATH: "a line is starred from this machine only, through the server's own pages or"
                " `logbook star` and `logbook unstar`",
                WITH_PATH: "company is stated from this machine only, through the server's own pages or"
                " `logbook with`",
                MANIFEST_REVIEW: "an org is named or told apart from this machine only, through the server's"
                " own pages or `logbook review org`",
                MANIFEST_STATUS: "an org's status is set from this machine only, through the server's own"
                " pages or `logbook status org`",
                IDEAS_REVIEW: "an idea is named or told apart from this machine only, through the server's"
                " own pages or `logbook review idea`",
                IDEAS_STATUS: "an idea's status is set from this machine only, through the server's own"
                " pages or `logbook status idea`",
                LABEL_ANSWER: "a scene is labelled from this machine only, through the server's own pages or"
                " `logbook review video`",
            }.get(
                path,
                "photos are chosen on this machine only, through the page `logbook start` opens"
                if starting
                else "a week is closed from this machine only, through the server's own pages or `logbook"
                " goal review` and `logbook day reflect --intention`"
                if week_act is not None
                else "a day is reflected on and signed from this machine only, through the server's own"
                " pages or `logbook day reflect`",
            )
            return self._error(403, f"refused {where}: {what}, {phone.FROM_PHONE}; nothing was written")
        if self.start is not None:
            if starting:
                return self.start.post(path, form)
            if self.start.running:  # it writes the record on a thread of its own, for minutes
                return self._error(
                    409, "Your photos are still being read; nothing was written. Try again when they are in."
                )
        try:
            if day_act is not None:
                day, act = day_act.group(1), day_act.group(2)
                return self._reflect(day, form, upload) if act == REFLECT else self._sign(day, form)
            if week_act is not None:
                return self._close_week(week_act.group(1), form)
            if path == STAR_PATH:
                return self._star(form)
            if path == WITH_PATH:
                return self._with(form)
            if path in MANIFEST_PATHS:
                return self._write_manifest(path, form)
            if path in IDEAS_PATHS:
                return self._write_ideas(path, form)
            if path == LABEL_ANSWER:
                return self._label(form)
            acts = {
                REVIEW_PATH: self._write_place,
                NAME_PATH: self._write_name,
                JOURNEY_SIGN_PATH: self._write_journey_sign,
                JOURNEY_PHOTOS_PATH: self._write_journey_photos,
                HEART_PATH: self._write_heart,
                PEOPLE_REVIEW_PATH: self._write_review,
                QUESTIONS_ANSWER: self._write_answer,
            }
            with self._write_lock, self._review_lock, self.lb.writer(command="logbook serve", wait=False):
                return acts[path](form)
        except Locked as e:  # every act's one answer, whichever took the lock
            return self._busy(path, form, e, upload)

    def _busy(self, path: str, form: Mapping[str, str], e: Locked, upload: Upload | None) -> Response:
        """Another command holds the record's writer lock: the one answer of every act (the owner's
        word of 14 October 2026), raised before anything is written. A 409; the one sentence (`BUSY`),
        who holds the lock in the store's words, and the form as it was sent, in a form that posts it
        to `path` again: the words the owner typed (`TYPED`) in plain fields (the page's completion
        of names and its language are not carried), the rest hidden. A recording cannot be put back
        by a page: its form asks for the file again."""
        held = escape(str(e).replace(NOT_WAITING, ""))
        out = [
            f'<h1>409</h1>\n<p class="busy">{escape(BUSY)}</p>\n<p class="mute">The lock: {held}.</p>\n'
            f'<form class="again" method="post" action="{escape(path)}"'
            + (' enctype="multipart/form-data"' if upload is not None else "")
            + ">\n"
        ]
        for name, value in form.items():
            if name == "text":
                out.append(
                    f'<textarea name="text" rows="6" aria-label="{TYPED[name]}">{escape(value, quote=False)}'
                    "</textarea>\n"
                )
            elif name in TYPED:
                out.append(
                    f'<input type="text" name="{name}" value="{escape(value)}" aria-label="{TYPED[name]}"'
                    ' autocomplete="off">\n'
                )
            else:
                out.append(f'<input type="hidden" name="{escape(name)}" value="{escape(value)}">\n')
        if upload is not None:
            out.append(
                '<label>the recording, again <input type="file" name="audio" accept="audio/*"></label>\n'
            )
        out.append("<button>Try again</button>\n</form>\n")
        return Response(409, self.document("409", "".join(out)).encode("utf-8"))

    def _write_place(self, form: Mapping[str, str]) -> Response:
        """The Places page's form: `act` `name` (the field `name`, else the name proposed) or
        `reject` on the cluster `id`, through `places_review.accept` and `reject`, the one path the
        CLI's `--name`, `--accept` and `--reject` take. A cluster no longer in the queue (named or
        rejected since the page was read) is a 409; a name the engine refuses a 400. Done, a 303 to
        the page the form came from, at the next cluster."""
        act, cluster = form.get("act", ""), form.get("id", "")
        page = form.get("page", "1")
        page = page if page.isdigit() and int(page) >= 1 else "1"
        if act not in ("name", "reject") or not cluster:
            return self._error(400, "the form names a cluster (id) and an act: name or reject")
        self.current()
        try:
            report = places_review.read(self.lb)
        except places_review.ReviewError as e:
            return self._error(500, str(e))
        found = [n for n, p in enumerate(report.proposals) if p.id == cluster]
        if not found:
            back = f"/places?page={page}"
            return self._error(
                409,
                f"{cluster} is not in the queue: named or rejected already, or the page was older than"
                f" the record; {back} is the queue as it stands",
            )
        n = found[0]
        proposal = report.proposals[n]
        try:
            if act == "name":
                given = " ".join(form.get("name", "").split()) or None
                places_review.accept(self.lb, [(proposal, given)])
            else:
                places_review.reject(self.lb, [proposal])
        except (places_review.ReviewError, places.PlaceError, stays.SettingsError) as e:
            return self._error(400, str(e))
        following = report.proposals[n + 1 : n + 2]
        location = f"/places?page={page}" + (f"#{following[0].id}" if following else "")
        return Response(303, b"", location=location)

    def _reflect(self, day: str, form: Mapping[str, str], upload: Upload | None) -> Response:
        """Reflect: the words of the field (`act` reflect), written as the day's reflection through
        `reflect.write`, the code `day reflect --text` runs; with `dictation`, the Wispr Flow draft
        the page offered is taken in the words the field holds, as `day reflect`'s y (or e, edited)
        takes it. Or a recording (`act` hear) heard through `Voice.hear`, the path of `day reflect
        --audio`, and written the same way. The same words on the day already are never written
        twice. Done, a 303 to the Day at Reflect and sign, where its proposals are now boxes."""
        act = form.get("act", "")
        if act == DREAM:
            return self._dream(day)
        if act not in (REFLECT, HEAR):
            return self._error(
                400,
                "the form names an act: reflect, with your words, hear, with a recording, or dream, the"
                " day so far",
            )
        if not self._notes_seen():  # the words would be compared with, and replace, what it cannot show
            return self._error(400, _reflect_elsewhere(day))
        try:
            day, today = self._closing_day(day)
        except ValueError as e:  # a day ahead, a day that is not one, a day_start that is not a clock
            return self._error(400, str(e))
        heard: reflect.Reflection | None = None
        if act == HEAR:
            if upload is None or not upload.data:
                return self._error(400, "no recording came with the form; choose one, or record one")
            hear = self.voice.hear if self.voice is not None else None
            if hear is None:
                missing = self.voice.missing if self.voice is not None else None
                return self._error(
                    400,
                    missing
                    or f"this server hears no recording; `logbook day reflect {day} --audio FILE` does",
                )
            try:  # heard before the lock is taken: a minute of speech is a while
                with tempfile.TemporaryDirectory(prefix="logbook-reflect-") as folder:
                    recording = Path(folder) / f"reflection{_suffix(upload)}"
                    recording.write_bytes(upload.data)
                    heard = hear(recording)
            except reflect.ReflectError as e:
                return self._error(400, str(e))
        with self._write_lock:
            try:
                with self.lb.writer(command="logbook serve", wait=False):
                    self.current()
                    lines, retracted = reflect.day_lines(self.lb, day)
                    r = heard if heard is not None else self._typed(day, form, lines, retracted)
                    if not r.text.strip():
                        raise reflect.ReflectError("the reflection is empty; say or type a few words")
                    standing = reflect.reflections(lines, retracted)
                    if reflect.same(r.text, standing, r.dictation) is None:  # never written twice
                        reflect.write(self.lb, day, r, None, today)
            except (HeadMoved, Stale) as e:
                return self._error(409, str(e))
            except ValueError as e:  # ReflectError, NoteError, SignError (the note's moment)
                return self._error(400, str(e))
        return Response(303, b"", location=f"/day/{day}#{CLOSE}")

    def _close_week(self, week: str, form: Mapping[str, str]) -> Response:
        """Close the week (`week_page.close_html`): each `verdict-GOAL` chosen, with its `note-GOAL`,
        and the `intention` when `keep` is ticked, through `week_close.close`, the writers `goal review
        GOAL VERDICT --period week --at SUNDAY` and `day reflect SUNDAY --intention` run: every item
        checked before the first line, under one writer lock, so a refusal (a 400) writes nothing.
        Your words on a goal given no verdict are refused, naming it, as `review goal`'s `--note` is.
        Done, a 303 to the week at Close the week."""
        if form.get("act", "") != "close":
            return self._error(400, "the form names an act: close")
        try:
            week = week_paper.parse_week(week)[0]
        except ValueError as e:
            return self._error(400, str(e))
        verdicts = []
        for name, value in form.items():
            goal = name.removeprefix("verdict-")
            said = form.get(f"note-{goal}", "").strip() or None
            if goal != name and (value.strip() or said is not None):  # words with no verdict: `close` refuses
                verdicts.append(week_close.Verdict(goal, value.strip(), said))
        intention = form.get("intention", "") if form.get("keep") == "1" else None
        with self._write_lock:
            try:
                with self.lb.writer(command="logbook serve", wait=False):
                    self.current()
                    today = day_start.of(self.lb.meta).today(self.now()).isoformat()
                    week_close.close(self.lb, week, verdicts, intention, today)
            except HeadMoved as e:
                return self._error(409, str(e))
            except (sealing.IdentityRequired, sealing.MissingExtra) as e:  # a sealed record's own rule
                return self._error(400, f"{e}; nothing was written")
            except ValueError as e:  # CloseError, GoalError, NoteError
                return self._error(400, str(e))
        return Response(303, b"", location=f"{week_page.week_path(week)}#{week_page.CLOSE}")

    def _typed(
        self, day: str, form: Mapping[str, str], lines: Sequence[Line], retracted: Collection[str]
    ) -> reflect.Reflection:
        """The reflection the field holds, its line ends plain newlines (a browser sends a field's as
        CRLF): typed, or the Wispr Flow dictation the form names taken in these words; `Stale` when
        that dictation is no longer on the day."""
        text = form.get("text", "").replace("\r\n", "\n").replace("\r", "\n").strip()
        named = form.get("dictation", "").strip()
        if not named:
            return reflect.Reflection(text, reflect.TYPED)
        seen = {str(line["id"]) for line in reading.crossing(lines, self.tiers)}  # the page's gate
        found = [d for d in reflect.dictations(self.lb, lines, retracted) if d.id == named and d.id in seen]
        if not found:
            raise Stale(
                f"the Wispr Flow dictation this page offered is no longer on {day}; /day/{day} is the day"
                " as it stands, and nothing was written"
            )
        return reflect.dictated(found[0], text)

    def _sign(self, day: str, form: Mapping[str, str]) -> Response:
        """Keep and sign (RFC 0043 §5): the day signed through `reflect.close`, the code `day reflect
        --sign` runs, with the reflection standing on the day, the proposals ticked (`accept`, N,N as
        `--accept` takes them; none ticked accepts none) and what the owner keeps (`_keeping`: the
        pencil's sentences and links `keep`, N,N as `--keep` takes them, a kept decision's day
        `revisit-N`, the day in a word `word`, a task's answer `task-ID`, by the task's Notion id, never
        the number the page does not show), all under one hold of the
        writer lock: every item checked and made before the first line (`keep.prepared`), then the
        delegations as notes, the kept lines (`keep.write`), and `signing.sign` with the lines
        confirmed, the accepted dispositions and the reflection, now. A day signed already is signed
        again, the new signature superseding it and keeping what it said. Refused (409, nothing
        written) when the reflection, its proposals, the pencil kept from (`draft`) or the tasks
        answered (`tasks`) are not those the page showed, and when there is no reflection to sign
        with; what Keep and sign refuses is a 400 in its one sentence (`keep.KeepError`)."""
        if form.get("act") != SIGN:
            return self._error(400, "the form names the act: sign")
        try:
            day, today = self._closing_day(day)
            # a bad policy/owner.json refuses Sign before anything is read or written (the owner, 29 Nov)
            policy.refuse_bad_owner(self.lb.root, f"{day} is not signed")
            wanted = reflect.numbers(form.get("accept") or reflect.NONE)
            asking, answering = _keeping(form)
            senders = held_mail.refs((form.get("sender") or "").split(","))
        except ValueError as e:
            return self._error(400, str(e))
        with self._write_lock:
            try:
                with self.lb.writer(command="logbook serve", wait=False):
                    self.current()
                    found = self._closing(day)
                    r = found.reflection
                    if r is None or r.note is None:
                        raise Stale(
                            f"nothing to sign {day} with: reflect first, and the day is signed with your"
                            f" reflection among the lines it confirms (`logbook day sign {day}` signs it"
                            " without one); nothing was written"
                        )
                    if found.hidden:
                        changed = self._reflection_since(found, form.get("reflection") or "", day)
                    else:
                        changed = form.get("reflection") != found.named
                    if changed or form.get("proposals") != found.digest:
                        raise Stale(
                            f"the reflection or its proposals changed since this page was read; /day/{day}"
                            " is the day as it stands, and nothing was written"
                        )
                    pencil = "" if found.pencil is None else str(found.pencil["line"])
                    if (asking.keep or asking.revisit) and form.get("draft", "") != pencil:
                        raise Stale(self._pencil_since(day, form.get("draft", "")))
                    if answering:
                        plan_now = self._plan_now(day)
                        if form.get("tasks", "") != _tasks_digest(plan_now):
                            raise Stale(
                                f"today's tasks changed since this page was read; /day/{day} is the day as"
                                " it stands, and nothing was written"
                            )
                        asking = dataclasses.replace(asking, tasks=_numbered(day, plan_now, answering))
                    if senders and form.get("held", "") != held_mail.read(self.lb, day, self.tiers).digest:
                        raise Stale(
                            f"the mail held back on {day} changed since this page was read; /day/{day} is"
                            " the day as it stands, and nothing was written"
                        )
                    accepted = reflect.chosen(found.proposals, wanted)
                    reflect.close(
                        self.lb, day, today, r, accepted, keeping=asking, tiers=self.tiers, senders=senders
                    )
            except (HeadMoved, Stale) as e:
                return self._error(409, str(e))
            except ValueError as e:  # ReflectError, SignError, NoteError
                return self._error(400, str(e))
        return Response(303, b"", location=f"/day/{day}#{CLOSE}")

    def _pencil_since(self, day: str, read: str) -> str:
        """Why a form that keeps from the pencil the page showed (`read`, its draft's id) is refused when
        that is no longer the pencil: a draft of the day superseded or retracted since says so and names
        the current draft (`keep.not_current`, through the page's gate); anything else, that the pencil
        changed. Either way nothing was written."""
        with self.lb.index() as idx:
            line = idx.by_id(read) if read else None
            payload = (line or {}).get("payload") or {}
            ours = (
                line is not None
                and line.get("kind") == drafts.KIND
                and payload.get("unit") == drafts.UNIT_DAY
                and payload.get("subject") == day
                and (self.tiers is None or int(line.get("tier") or 0) in {int(t) for t in self.tiers})
            )
            now = keep.current(idx, day) if ours else None
            retraction = retractions(idx.retractions()).get(read) if ours else None
        # a retraction above the gate is said by no one here (`_standing_line`); a draft that is still
        # current was withheld since, not superseded: either is the pencil changed, in those words
        hidden = retraction is not None and self.tiers is not None
        hidden = hidden and int((retraction or {}).get("tier") or 0) not in {int(t) for t in self.tiers or ()}
        still = now is not None and str(now["id"]) == read
        if line is None or not ours or hidden or still:
            return (
                f"the pencil changed since this page was read (dreamed again, or no longer shown); /day/{day}"
                " is the day as it stands, and nothing was written"
            )
        said = keep.not_current(self.lb, day, line, now, self.tiers, retracted=retraction is not None)
        return f"{said}, and nothing was written"

    def _plan_now(self, day: str) -> plan_reader.Plan | None:
        """Today's tasks as `keep` will read them when it answers one, read now under the lock: None
        for a mapping that cannot be read (`keep` says why in its own sentence)."""
        try:
            return plan_reader.read(self.lb, day)
        except plan_reader.PlanError:
            return None

    def _dream(self, day: str) -> Response:
        """*Dream the day so far* (RFC 0043 §6 rule 1): `dream day TODAY --evening` through
        `dream.dream`, the function the command runs, under the record's writer lock, the draft it
        writes shown in pencil above the form. Today only, and only under the owner's `dream` entry:
        no entry, an expired one, an endpoint not set, a day with nothing to dream, a 400 in the
        dream's own sentence, and nothing sent; the model's answer failing, a 502, nothing written.
        Done, a 303 to the Day at its pencil."""
        try:
            day, today = self._closing_day(day)
        except ValueError as e:
            return self._error(400, str(e))
        if day != today:
            return self._error(
                400,
                f"Dream the day so far is for today, {today}; `logbook dream day {day}` dreams {day} whole",
            )
        try:
            above = self._dream_above(policy.dream_today(self.lb.root))
        except policy.PolicyError:  # the dream says why in its own sentence
            above = None
        if above is not None:
            return self._error(400, above)
        with self._write_lock:
            try:
                with self.lb.writer(command="logbook serve", wait=False):
                    self.current()
                    # under the owner's ceiling, as `dream day` runs (docs/spend.md): none set, nothing sent
                    with spend.run(self.lb.root, SERVE_DREAM):
                        dream.dream(self.lb, day, airports=self.airports, evening=True)
            except HeadMoved as e:
                return self._error(409, str(e))
            except dream.AnswerError as e:
                return self._error(400 if spend.HELD in str(e) else 502, str(e))
            except (dream.DreamError, stays.SettingsError, ValueError) as e:
                return self._error(400, str(e))
        return Response(303, b"", location=f"/day/{day}#{PENCIL}")

    def _closing_day(self, day: str) -> tuple[str, str]:
        """The day and today as the record defines them (its zone and `day_start`); `ReflectError` for
        a day ahead of today, as `day reflect` refuses one."""
        day = parse_day(day).isoformat()
        today = day_start.of(self.lb.meta).today(self.now()).isoformat()
        reflect.on_or_before(day, today, str(self.lb.meta["timezone"]))
        return day, today

    def _closing(self, day: str) -> Closing:
        """What Reflect and Sign read of `day`, as `day reflect DAY --sign` reads it with no input."""
        lines, retracted = reflect.day_lines(self.lb, day)
        standing = reflect.reflections(lines, retracted)
        # through the page's gate, as every line on it: a reflection (tier 2) or its dictation (tier 3)
        # above it is signed with, never shown, quoted, offered or numbered
        seen = {str(line["id"]) for line in reading.crossing(lines, self.tiers)}
        dictated = [d for d in reflect.dictations(self.lb, lines, retracted) if d.id in seen]
        pending = reflect.drafts(dictated, standing)
        if self._notes_seen():  # the newest reflection the page reads: one above its gate is not there
            standing = [line for line in standing if str(line["id"]) in seen]
        r = reflect.on_the_day(standing[-1]) if standing else None
        # a page that reads no notes holds none of the day's reflections, nor whether there is one: its
        # Sign form carries how far it read (`_read_through`), never the reflection or a digest of it;
        # a page that reads notes and not the tier a reflection is at reads the day as if it had not that one
        hidden = not self._notes_seen()
        note = "" if r is None or r.note is None else str(r.note["id"])
        if hidden:
            with self.lb.index() as idx:
                named = _read_through(idx.indexed()[0], self._form_key(), day)
        else:
            named = note
        proposals: list[reflect.Proposal] = []
        if r is not None and r.note is not None and not hidden:
            mine = str(r.note["id"])
            proposals = reflect.propose(r.text, day, reflect.commitments(self.lb, day, {mine}))
        with self.lb.index() as idx:
            earlier = signing.signature_of(idx, day, str(self.lb.meta["owner_id"]))
            # through the page's gate, as the rest of the Day reads it: a draft above it is not there
            pencil, _withheld = drafts.for_day(idx, day, self.tiers, allowed=drafts.allowed(self.lb.root))
        kept = None
        if earlier is not None and r is not None and r.note is not None and not hidden:
            page = reflect.on_page(lines, retracted)
            kept = reflect.signature(earlier, page, [str(r.note["id"])], [], reflect.pencil(lines)).kept
        shown = json.dumps([p.to_json() for p in proposals], sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(shown.encode("utf-8")).hexdigest()[:16]
        draft = pending[-1] if pending else None
        # through the page's gate, as every line on it: a word above it is absent, never quoted
        words = reading.crossing(notes.standing(lines, keep.WORD, retracted), self.tiers)
        word = words[0] if words else None
        return Closing(
            lines, retracted, r, proposals, draft, earlier, kept, digest, pencil, word, hidden, named
        )

    def _form_key(self) -> bytes:
        """The key `_read_through` seals how far a page read with: this machine's own, beside the index
        (`FORM_KEY`, made once, readable by the owner alone), never in the record or on a page."""
        if self._form_key_bytes is None:
            self._form_key_bytes = _form_key(self.lb.index_path.parent / FORM_KEY)
        return self._form_key_bytes

    def _reflection_since(self, found: Closing, read: str, day: str) -> bool:
        """Whether the reflection Sign would sign with is not the one standing when a page that reads no
        notes was read (`read`, `_read_through`): it was written after the page's last line, or a line of
        the day was retracted after it; a value that is not one (`_read_back`) is a change."""
        found_seq = _read_back(read, self._form_key(), day)
        seq = -1 if found_seq is None else found_seq
        r = found.reflection
        if seq < 0 or r is None or r.note is None or int(r.note["seq"]) > seq:
            return True
        on_day = {str(line["id"]) for line in found.lines}
        with self.lb.index() as idx:
            later = [line for line in idx.retractions() if int(line["seq"]) > seq]
        return any(str((line.get("payload") or {}).get("supersedes")) in on_day for line in later)

    def _star(self, form: Mapping[str, str]) -> Response:
        """The Day page's star: `act` `star` or `unstar` on the `line` of a row of `day`, through
        `stars.star` and `stars.unstar`, the functions `logbook star` and `logbook unstar` run, so
        the line written is theirs. A star on a line starred already writes nothing; an unstar of a
        line no longer starred (the page was older than the record) is a 409, a line that takes no
        star a 400; another command writing the record the Library's one answer (`_busy`), and
        nothing written. The photo review posts here too (`from` photos): Star as any star, and Not a
        keeper (`act` pass) through `day_photos.pass_over`, which writes no line, only the review's
        bookkeeping, under the same lock; a line that is not a photo of the day standing is a 400.
        Done, a 303 to the Day at the row (`open` keeps an expanded page expanded), or at the review."""
        act, line, day = form.get("act", ""), form.get("line", "").strip(), form.get("day", "")
        if act not in ("star", "unstar", PASS) or not line:
            return self._error(400, "the form names a line and an act: star, unstar or pass")
        try:
            day = parse_day(day).isoformat()
        except ValueError as e:
            return self._error(400, str(e))
        with self._write_lock:
            try:
                with self.lb.writer(command="logbook serve", wait=False):
                    self.current()
                    if act == "star":
                        stars.star(self.lb, line)
                    elif act == "unstar":
                        stars.unstar(self.lb, line)
                    elif line not in self._day_marks(day).photos:
                        return self._error(
                            400,
                            f"{line} is not a photo of {day} standing; Not a keeper is for the day's photos",
                        )
                    else:
                        day_photos.pass_over(self.lb, line, now_utc())
            except stars.NotStarred as e:
                return self._error(409, f"{e}; /day/{day} is the day as it stands")
            except stars.StarError as e:
                return self._error(400, str(e))
            except HeadMoved as e:
                return self._error(409, str(e))
        if RELIVE_BACK.match(form.get("back", "")) is not None:  # a star from a journey's relive page
            return Response(303, b"", location=form["back"])
        anchor = PHOTOS if form.get("from") == PHOTOS else _row_id(line)
        back = f"/day/{day}" + ("?open=1" if form.get("open") == "1" else "") + f"#{anchor}"
        return Response(303, b"", location=back)

    def _with(self, form: Mapping[str, str]) -> Response:
        """The Day page's "with…" field: the `names` given (one, or several split at commas) on
        `day`, at `at` (`HH:MM`) when the clock was filled in, through `presence.state`, the function
        `logbook with` runs, so the lines written are its. A name the record does not place is a
        400 with the people-review hint; another command writing the record the Library's one
        answer (`_busy`); nothing is written either way. Done, a 303 to the Day."""
        day, at = form.get("day", ""), form.get("at", "").strip() or None
        names = [name for name in form.get("names", "").split(",") if name.strip()]
        try:
            day = parse_day(day).isoformat()
        except ValueError as e:
            return self._error(400, str(e))
        if not names:
            return self._error(400, "name at least one person in the field")
        with self._write_lock:
            try:
                with self.lb.writer(command="logbook serve", wait=False):
                    self.current()
                    presence.state(self.lb, day, names, at, now=self.now())
            except presence.WithError as e:
                return self._error(400, str(e))
            except HeadMoved as e:
                return self._error(409, str(e))
        return Response(303, b"", location=f"/day/{day}#with")

    def _records(self) -> bool:
        """Whether a Day page carries the recording form and its script: a server that can hear."""
        return not self.static and self.voice is not None and self.voice.hear is not None

    def _write_name(self, form: Mapping[str, str]) -> Response:
        """The Journeys page's form: the field `name` names the journey `id` through
        `journeys.name`, what `logbook add --trip ID "NAME"` runs. A journey that is no longer one
        (the record moved its bounds since the page was read) is a 409; no words a 400. Done, a 303
        to the journey's page, which reads the record again."""
        trip_id = form.get("id", "")
        bounds = trip_id.split(":")
        if len(bounds) != 3 or bounds[0] != "trip" or not all(DAY.fullmatch(b) for b in bounds[1:]):
            return self._error(400, "the form names a journey (id, trip:YYYY-MM-DD:YYYY-MM-DD) and its name")
        self.current()
        try:
            journeys.name(self.lb, trip_id, form.get("name", ""), self.airports)
        except journeys.JourneyError as e:
            return self._error(400, str(e))
        except stays.SettingsError as e:
            return self._error(500, str(e))
        except ValueError as e:
            back = f"/journeys?year={bounds[1][:4]}"
            return self._error(409, f"{trip_id} is not a journey of the record as it stands ({e}); {back}")
        return Response(303, b"", location=f"/journeys/{bounds[1]}/{bounds[2]}")

    def _write_journey_sign(self, form: Mapping[str, str]) -> Response:
        """A journey's signing page (`journey_sign`): every day it showed to be signed, signed in one
        act through `sign_run.sign`, what `logbook day sign --journey ID --expect DIGEST` runs. Pages
        changed since they were shown, or a journey the record no longer derives, are a 409 and nothing
        is signed; anything else refused a 400. Done, a 303 to the journey's page at its count."""
        self.current()
        try:
            return Response(303, b"", location=journey_sign.sign(self, form))
        except (sign_run.Changed, sign_run.NoJourney, HeadMoved) as e:
            again = "the journey was signed already, or a page changed since you read it"
            return self._error(409, f"{again}; nothing was signed; go back and read the page again ({e})")
        except stays.SettingsError as e:
            return self._error(500, str(e))
        except ValueError as e:  # RunError, SignError, a bad policy/owner.json
            return self._error(400, str(e))

    def _write_journey_photos(self, form: Mapping[str, str]) -> Response:
        """A journey's photo review (`journey_photos`): the owner's words on a photo, a lesson, a mark
        for the photo library, or a photo taken out of the story. A page older than the record is a 409,
        anything else refused a 400, and nothing is written. Done, a 303 to the page at what was written."""
        self.current()
        try:
            return Response(303, b"", location=journey_photos.write(self, form))
        except (journey_photos.Gone, HeadMoved) as e:
            return self._error(409, f"{e}; nothing was written; go back and read the page again")
        except ValueError as e:  # ReviewError, a bad day
            return self._error(400, str(e))

    def _write_heart(self, form: Mapping[str, str]) -> Response:
        """The heart on a photo of the photo review (`journey_photos.write_heart`): a 303 to the page, or
        with `reply=json` (the page's script, sending from the browser's waiting list) a 200. What is
        refused, a photo gone (409) or a form that is not one (400), is `{"error", "keep": false}` then,
        so the browser stops sending it; the Library's one 409 (`_busy`) is no JSON, and it tries again."""
        as_json = form.get("reply") == "json"

        def answer(status: int, said: Mapping[str, Any]) -> Response:
            body = json.dumps(said, ensure_ascii=False).encode("utf-8")
            return Response(status, body, f"{JSON_TYPE}; charset=utf-8")

        self.current()
        try:
            back = journey_photos.write_heart(self, form)
        except HeadMoved as e:  # read again and it is written: the browser keeps it
            return self._error(409, f"{e}; nothing was written; go back and read the page again")
        except ValueError as e:  # Gone, ReviewError, a star refused
            status = 409 if isinstance(e, journey_photos.Gone) else 400
            return (
                answer(status, {"error": str(e), "keep": False}) if as_json else self._error(status, str(e))
            )
        return answer(200, {"saved": True}) if as_json else Response(303, b"", location=back)

    def _write_review(self, form: Mapping[str, str]) -> Response:
        """The People page's review queue: `act` `merge` accepts the proposal `id` through
        `people_review.accept` (what `people review --accept N` writes: an alias line per
        identifier seen), `reject` writes through `people_review.reject` (`--reject N`: the two are
        not the same person). A proposal no longer in the queue is a 409; one the engine refuses a
        400. Done, a 303 to the queue on the page the form came from (`year`)."""
        from . import people_review

        act, proposal_id = form.get("act", ""), form.get("id", "")
        year = form.get("year", "")
        if act not in ("merge", "reject") or not proposal_id:
            return self._error(400, "the form names a proposal (id) and an act: merge or reject")
        back = "/people" + (f"?year={year}" if YEAR.fullmatch(year) else "") + "#review"
        self.current()
        report = people_review.read(self.lb)
        found = [p for p in report.proposals if p.id == proposal_id]
        if not found:
            return self._error(
                409,
                f"{proposal_id} is not in the queue: merged or told apart already, or the page was older"
                f" than the record; {back.partition('#')[0]} is the queue as it stands",
            )
        try:
            if act == "merge":
                people_review.accept(self.lb, report, found)
            else:
                people_review.reject(self.lb, report, found)
        except people_review.ReviewError as e:
            return self._error(400, str(e))
        return Response(303, b"", location=back)

    def _write_answer(self, form: Mapping[str, str]) -> Response:
        """The questions page's forms (`questions_page.write`): an answer, don't know or an undo, a 303 to
        the page. A question no longer of the day's round, or an answer that is none, is a 400, and
        nothing is written."""
        from . import facts, questions_page  # the review engine's readers: loaded when a page asks

        if not questions_page.readable(self):
            return self._error(404, f"no page at {QUESTIONS_PATH}")
        self.current()
        try:
            return Response(303, b"", location=questions_page.write(self, form))
        except facts.FactError as e:
            return self._error(400, f"{e}; nothing was written")

    def current(self) -> dict[str, Any]:
        """`logbook.json` as it is now. When its head has moved since the last request (a sync
        appended while the server runs), the index is brought to the new head here, once, under a
        lock, before any page reads it: the requests that arrive together wait for that one rebuild
        instead of each starting its own on the same file. While a writer is between `logbook.json`
        and the index, the index is read as it stands and never rebuilt (`Logbook.index`): the meta
        returned then names the last line the index holds, so a page's tag names what it read."""
        meta = self.lb.meta
        head = str(meta.get("head"))
        if head != self._head:
            with self._lock:
                if head != self._head:
                    with self.lb.index() as idx:
                        seq, indexed = idx.indexed()
                    if indexed != head:  # a writer between logbook.json and the index: what it holds
                        return {**meta, "seq": seq, "head": indexed}
                    self._head = head
                    with self._kept_lock:  # every kept page names the old head in its tag
                        self._kept.clear()
                        self._kept_bytes = 0
        return meta

    def _add_indexes(self, head: str) -> None:
        """An index built before `index.ADDED` is given them here, on a GET, once a head: never by an
        act, which reads `current` under the writer lock, and never while one of this server's own
        acts writes (`_write_lock`, not waited for: the next GET asks again). `Index.add_indexes` takes
        the record's writer lock without waiting; when another process holds it, the next head tries
        again, and when one of this server's readers held the file, the next GET."""
        if head == self._indexed or not self._write_lock.acquire(blocking=False):
            return
        try:
            if head != self._indexed:
                with Index.open(self.lb) as idx:  # never a rebuild here: `current` makes those
                    if idx.add_indexes():
                        self._indexed = head
        finally:
            self._write_lock.release()

    def _kept_page(self, etag: str) -> Response | None:
        with self._kept_lock:
            found = self._kept.pop(etag, None)
            if found is not None:
                self._kept[etag] = found  # the latest asked for last
            return found

    def _keep(self, etag: str, response: Response) -> None:
        """Keep a page by its tag, so the next request for it is answered without reading: the tag
        is the head, the request and everything else the page reads (`etag`), so the same tag is the
        same page, as the browser's `304` already holds. `PAGES_KEPT` pages and `PAGE_BYTES_KEPT`
        bytes at most, the one asked for longest ago going first; a head that moves drops them all."""
        with self._kept_lock:
            if etag in self._kept or len(response.body) > PAGE_BYTES_KEPT:
                return
            self._kept[etag] = response
            self._kept_bytes += len(response.body)
            while len(self._kept) > PAGES_KEPT or self._kept_bytes > PAGE_BYTES_KEPT:
                oldest = next(iter(self._kept))
                self._kept_bytes -= len(self._kept.pop(oldest).body)

    def shared(self, key: tuple[Any, ...], build: Callable[[], T]) -> T:
        """What `build` reads, read once for the record as it stands and handed to every request that
        asks for `key` until it moves: the same head, the same settings beside the chain and the same
        day (`_state`, what a page's tag digests besides the request). Requests that ask together wait
        for one build. A page reads it and never changes it. The head is the one the index holds
        (`current`): a reading made while a writer is between `logbook.json` and the index is kept
        under the head it read, never under the line not yet indexed."""
        state = self._state(self.current())
        with self._kept_lock:
            if state != self._shared_state:
                self._shared.clear()
                self._building.clear()
                self._shared_state = state
            building = self._building.setdefault(key, threading.Lock())
        with building:
            with self._kept_lock:
                if self._shared_state == state and key in self._shared:
                    found: T = self._shared[key]
                    return found
            found = build()
            with self._kept_lock:
                if self._shared_state == state:
                    self._shared[key] = found
                    while len(self._shared) > SHARED_KEPT:  # a `?since=` asked of every day: the oldest go
                        self._shared.pop(next(iter(self._shared)))
            return found

    def _day_reading(self, key: tuple[str, ...], build: Callable[[], T]) -> T:
        """What the Day reads beside the day (`day_rhythm`), kept for the record as it stands as
        `shared` keeps a page's readings, in a pool of its own (`DAY_KEPT`), so paging through days
        never pushes out what `shared` keeps for the other pages. By the head read, as `shared`."""
        state = self._state(self.current())
        with self._kept_lock:
            if state != self._day_state:
                self._day_kept.clear()
                self._day_state = state
            if key in self._day_kept:
                kept: T = self._day_kept[key]
                return kept
        found = build()
        with self._kept_lock:
            if self._day_state == state:
                self._day_kept[key] = found
                while len(self._day_kept) > DAY_KEPT:
                    self._day_kept.pop(next(iter(self._day_kept)))
        return found

    def _day_later(self, key: tuple[str, ...], build: Callable[[], T], stand_in: bool = True) -> T | None:
        """A reading the Day shows a part of that reads more than the day (the drift for one reconnect,
        the replies owed, the decisions to revisit), kept by `key`: the part, the day, and for one that a
        sync changes the head. Seconds to minutes on a record of millions of lines. With `read_later`
        (`logbook serve`) it is read off the request, on one thread started once the page is rendered
        (`_day_later_start`), so no page waits for it and none is slowed while it renders: until it has
        arrived, the latest reading of the same part and day stands in (None when there is none), and
        the Day's tag names what has arrived, so the page is read again once it has. Without it (a test,
        a script) it is read on the request. `DAY_LATER_KEPT` at most, the oldest going first. Without
        `stand_in`, nothing stands in: a form that answers what it shows waits for its own reading."""
        with self._kept_lock:
            if key in self._day_later_kept and self._day_later_kept[key] is not None:
                kept: T = self._day_later_kept[key]
                return kept
            if self.read_later:
                if key not in self._day_later_kept:
                    self._day_later_kept[key] = None
                    self._day_later_queue.append((key, build))
                    self._day_later_trim()
                if not stand_in:
                    return None
                earlier: T | None = next(
                    (
                        v
                        for k, v in reversed(self._day_later_kept.items())
                        if k[:2] == key[:2] and v is not None
                    ),
                    None,
                )
                return earlier
        now = build()
        with self._kept_lock:
            self._day_later_kept[key] = now
            self._day_later_trim()
        return now

    def _day_later_trim(self) -> None:
        while len(self._day_later_kept) > DAY_LATER_KEPT:  # under `_kept_lock`
            self._day_later_kept.pop(next(iter(self._day_later_kept)))

    def _day_later_start(self) -> None:
        """Read what the page asked to be read later (`_day_later`), one after the other, on one thread:
        no lock held but each reading's own, as every page's (a sync appends beside it, as beside any
        long page). A reading that fails is none for its key, not read again; its error goes to stderr."""
        with self._kept_lock:
            queue, self._day_later_queue = self._day_later_queue, []
            if not queue:
                return
        queue.sort(key=lambda item: item[0][0] == "drift")  # the whole record last: the rest in seconds

        def read() -> None:
            for key, build in queue:
                found: Any = ()
                try:
                    found = build()
                finally:
                    with self._kept_lock:
                        if key in self._day_later_kept:
                            self._day_later_kept[key] = found

        thread = threading.Thread(target=read, name="day-later", daemon=True)
        with self._kept_lock:
            self._day_later_threads = [t for t in self._day_later_threads if t.is_alive()]
            self._day_later_threads.append(thread)
        thread.start()

    def settle(self, timeout: float | None = None) -> None:
        """Wait for the readings the Day started off the request (`_day_later`): for a test, the bench."""
        with self._kept_lock:
            threads = list(self._day_later_threads)
        for thread in threads:
            thread.join(timeout)

    def _day_later_tag(self) -> str:
        with self._kept_lock:
            return ",".join(" ".join(k) for k, v in self._day_later_kept.items() if v is not None)

    def _state(self, meta: Mapping[str, Any]) -> str:
        """The record as the pages read it: `logbook.json`, the record's today, and the settings,
        bookkeeping and pages beside the chain that `etag` digests."""
        try:
            today = day_start.of(meta).today(self.now()).isoformat()
        except day_start.DayStartError:
            today = "-"
        parts = [json.dumps(meta, sort_keys=True), today, *self._beside()]
        return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()

    def etag(self, path: str, query: str, meta: Mapping[str, Any]) -> str | None:
        """The tag of a page that is the record's and nothing else: the head, then a digest of the
        request and what else the pages read — the rest of `logbook.json`, the settings beside the
        chain (`places.json`, `assets.json`, `policy/`), the review's bookkeeping in `state/`, the
        pages received from the circle, this server's start, and for a Day the day the owner is in
        (its forms are there from that day on). One page's tag never stands for
        another's, and a request that is an error is given none. None for a page the clock moves
        (`/assets`, `/gaps`) or a path with no page. The server keeps a page by its tag (`_keep`), so
        anything a page comes to read beside the chain must be digested here (`_beside`): what the tag
        does not name, a kept page never reads again until the head moves."""
        if path == QUESTIONS_PATH:  # the round moves with an answer that writes no line
            return None
        if (
            path not in RECORD_PAGES
            and DAY_PATH.match(path) is None
            and JOURNEY_PATH.match(path) is None
            and SIGN_PAGE_PATH.match(path) is None
            and RELIVE_PATH.match(path) is None
            and RELIVE_TWIN.match(path) is None
            and RELIVE_MAP.match(path) is None
            and PERSON_PATH.match(path) is None
            and PERSON_JOURNEYS_PATH.match(path) is None
            and PERSON_TOGETHER.match(path) is None
            and PERSON_PLACES.match(path) is None
            and BOOK_PATH.match(path) is None
            and PLACE_PATH.match(path) is None
            and ORG_PATH.match(path) is None
            and door_gear.ORG_PATH.match(path) is None
            and IDEA_PATH.match(path) is None
            and LINE_PATH.match(path) is None
            and WEEK_PATH.match(path) is None
        ):
            return None
        parts = [self._started, path, query, json.dumps(meta, sort_keys=True)]
        # a week's plan, and its trip's days to go, move with the record's today
        if (
            path == "/"
            or DAY_PATH.match(path) is not None
            or WEEK_PATH.match(path) is not None
            or JOURNEY_PATH.match(path) is not None  # a journey's days that are over, to sign
            or SIGN_PAGE_PATH.match(path) is not None
            or path.startswith(CLOCK_PAGES)
        ):
            # a Day's forms are there from the day the owner is in; this year, the coming
            # anniversaries and a silence move with it too
            try:
                parts.append(day_start.of(meta).today(self.now()).isoformat())
            except day_start.DayStartError:
                parts.append("-")
        if (day := DAY_PATH.match(path)) is not None:  # today's shape and its now line move with the clock
            parts.append(day_rhythm.clock_tag(day.group(1), meta, self.now()))
            parts.append(self._day_later_tag())  # a reconnect read off the request has arrived
        if path == "/" and self.read_later:  # Today's promises, plan and replies owed, read off the
            parts.append(self._day_later_tag())  # request, have arrived (on it, the page holds them)
        parts += self._beside()
        digest = hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
        return f'"{str(meta.get("head") or "")[:HEAD_CHARS]}-{digest[:16]}"'

    def _beside(self) -> list[str]:
        """What the pages read beside the chain, each file as its path and its stat: the places, the
        assets, the policies, the review's bookkeeping and the pages received from the circle."""
        root = self.lb.root
        read = [
            root / places.PLACES_FILE,
            root / assets.ASSETS_FILE,
            *sorted((root / "policy").glob("*.json")),
            *(root.joinpath(*f.parts) for f in STATE_FILES),
            *self._circle(),
        ]
        return [library_build.stat_of(file, file.relative_to(root).as_posix()) for file in read]

    def settings_stats(self) -> list[str]:
        """What `settings` reads, each file as its path and its stat: read again when one changed."""
        root = self.lb.root
        file = places_review.STATE_FILE
        return [
            library_build.stat_of(root.joinpath(*file.parts), file.as_posix()),
            *(library_build.stat_of(d, d.relative_to(root).as_posix()) for d in self._circle()),
        ]

    def settings(self) -> list[str]:
        """What every built page is read under beside `policy/`, the places and the assets
        (`library_build.settled`): the places the owner said no to, as they are said (`places_review`
        writes their cache again at each head the Places page reads, so when it was written says
        nothing), and the pages received from the circle."""
        root = self.lb.root
        return [
            places_review.said_no(root),
            *(library_build.stat_of(d, d.relative_to(root).as_posix()) for d in self._circle()),
        ]

    def _circle(self) -> list[Path]:
        """The circle's folder and each sender's in it."""
        circle = self.lb.root / share.CIRCLE_DIR
        return [circle, *(sorted(p for p in circle.iterdir() if p.is_dir()) if circle.is_dir() else [])]

    def _today(self, meta: Mapping[str, Any]) -> Response:
        """A redirect to the Day the owner is in now: the current date in the record's timezone,
        the date before until the record's `day_start` (RFC 0036); never kept, since it moves."""
        try:
            day = day_start.of(meta).today(self.now()).isoformat()
        except day_start.DayStartError as e:
            return self._error(500, str(e))
        body = f'<p><a href="/day/{day}">{day}</a></p>\n'
        return Response(302, self.document("today", body).encode("utf-8"), location=f"/day/{day}")

    def _standing_line(self, line_id: str) -> tuple[Line | None, Line | None]:
        """The line `line_id` through the gate `tiers`, and the retraction that took it back when
        one did; (None, None) for a line the record does not have, one the gate leaves out, one
        whose retraction it leaves out (the line no longer stands, and why is above the gate), and a
        model's draft the `dream` entry withholds (`drafts.allowed`: the Day shows its row, never
        its words): a page never tells these apart."""
        with self.lb.index() as idx:
            found = idx.by_id(line_id)
            if found is None or not reading.crossing([found], self.tiers):
                return None, None
            retraction = retractions(idx.retractions()).get(str(found["id"]))
        if retraction is not None and not reading.crossing([retraction], self.tiers):
            return None, None
        if found.get("kind") == drafts.KIND and not drafts.allowed(self.lb.root).allows(found):
            return None, None
        return found, retraction

    def _photo(self, line_id: str, if_none_match: str | None) -> Response:
        """`/photo/ID`: the pixels of the photo line `ID` from the record's own attachment store
        (`day_photos.opened`; an iPhone's HEIC as the JPEG made of it), as the Day page's thumbnail
        shows them: only for a photo line that
        stands and that the gate lets through, in a media type every browser draws; a 404 for
        anything else, a line or not, so a reader learns nothing of a line above its gate. Its tag is
        the file's digest: the same bytes, kept."""
        line, retraction = (None, None) if self.static else self._standing_line(line_id)
        found = day_photos.opened(self.lb, line) if line is not None and retraction is None else None
        if found is None:
            return self._error(404, f"no photo at /photo/{line_id} on this machine")
        stored, data = found
        etag = f'"photo-{stored.sha256[:32]}"'
        if if_none_match is not None and _matches(if_none_match, etag):
            return Response(304, b"", etag=etag)
        return Response(200, data, stored.media_type, etag=etag)

    def _label_read(self, params: Mapping[str, str]) -> tuple[int, dict[str, Any]]:
        """The game's reading for a query: the place `at` in the queue, and the scene there or, with
        `answered=REF`, the scene answered and the machine's proposal beside it."""
        from . import video_review

        text = params.get("at") or "1"
        if not text.isdigit() or int(text) < 1:
            raise NotFound(f"no scene at {text!r}: a scene's place in the queue is 1 or more")
        at = int(text)
        queue = video_review.read(self.lb)
        data = label_game.read(self.lb, at, queue)
        if params.get("answered"):
            data["answered"] = label_game.answered(self.lb, params["answered"], queue)
            if data["answered"] is None:
                raise NotFound(f"no answer for the scene {params['answered']}")
        return at, data

    def _label_twin(self, params: Mapping[str, str]) -> Response:
        """`/videos/label.json`: the game's reading as JSON (`label_game.read`, `answered`)."""
        try:
            _at, data = self._label_read(params)
        except NotFound as e:
            return self._error(404, str(e))
        body = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")
        return Response(200, body, "application/json; charset=utf-8")

    def page_label(self, params: Mapping[str, str]) -> str:
        """The labelling game, scene mode (`label_game`): one scene large and a form of three fields, where,
        when and who, that writes through `review video`'s writer. The page holds every open scene
        (`data-scenes`, no proposal) and a chooser of the laptop's tape folder, both for its script
        (`label_game.SCRIPT`), which shows the scenes in place, plays each from its file in that folder,
        and sends the answers, waiting in the browser while the connection is down (`waiting` counts
        them). Without the script it is one scene, its form and links. The machine's proposal is shown
        only once the scene is answered (`?answered=REF`, or the script's reply), beside the answer."""
        at, data = self._label_read(params)
        here = LABEL_PATH
        pager = []
        if data["previous"]:
            pager.append(
                f'<a rel="prev" href="{escape(self.href(f"{here}?at={data['previous']}") or "")}">← back</a>'
            )
        if data.get("answered"):
            parts = [self._label_answered(data["answered"])]
            nxt = at  # the answered scene left the queue: the next one is at its place now
            label = "next scene"
        else:
            parts = [self._label_scene(data)]
            nxt = data["next"]
            label = "next"
            if data["scene"] is not None and data["next"]:
                skip = self.href(f"{here}?at={data['next']}") or ""
                pager.append(f'<a id="skip" href="{escape(skip)}">skip</a>')
            if data["scene"] is not None and not self.static:  # for the script: the list and the folder
                scenes = escape(json.dumps(data["scenes"], ensure_ascii=False), quote=True)
                parts = [
                    f'<p id="folder" class="folder" hidden data-at="{at}" data-scenes="{scenes}">'
                    '<label>Your tape folder <input type="file" id="tapes" webkitdirectory multiple></label> '
                    f'<span id="found" class="mute">{escape(label_game.CHOOSE)}</span></p>\n'
                    '<p id="waiting" class="busy" hidden></p>\n',
                    *parts,
                    '<div id="last" class="beside" hidden></div>\n',
                ]
        if nxt and (data.get("answered") or data["scene"] is not None):
            pager.append(
                f'<a rel="next" href="{escape(self.href(f"{here}?at={nxt}") or "")}">{label} {ARROW}</a>'
            )
        parts.append(f'<p class="pager">{DOT.join(pager)}</p>\n')
        parts.append('<p class="mute">→ next · ← back · s skip · r play again</p>\n')
        return self.document(
            "label the videos",
            "".join(parts),
            script=None if self.static else label_game.SCRIPT,
            style=LABEL_STYLE,
            writes=None if self.static else "An answer writes one line to your record, as review video does",
        )

    def _label_scene(self, data: Mapping[str, Any]) -> str:
        s = data["scene"]
        if s is None:
            said = "No scene waits for an answer." if not data["of"] else "That was the last scene."
            return f"<h1>Label the videos</h1>\n<p>{said}</p>\n"
        head = f'<h1 id="scene-head">Scene {data["at"]} of {data["of"]}</h1>\n'
        place = f"{escape(s['name'])}{DOT}scene {s['n']} of {s['of']}{DOT}{escape(s['span'])}"
        where = f'<p id="scene-where" class="mute">{place}</p>\n'
        # the tape plays from the laptop's folder alone (`label_game.SCRIPT`); until then, the sentence
        player = f'<p id="not-here">{escape(label_game.NOT_HERE)}</p>\n' + (
            "" if self.static else '<video class="scene" hidden controls preload="metadata"></video>\n'
        )
        people = "".join(f'<option value="{escape(n)}">' for n in label_game.names(self.lb))
        form = (
            f'<form class="label" method="post" action="{LABEL_ANSWER}">'
            f'<input type="hidden" name="scene" value="{escape(s["ref"])}">'
            f'<input type="hidden" name="row" value="{escape(s["id"])}">'
            f'<input type="hidden" name="at" value="{int(data["at"])}">'
            '<label>Where <input name="where" autocomplete="off"></label>'
            '<label>When <input name="when" autocomplete="off"'
            ' placeholder="1994, 1994-07, summer 1994"></label>'
            '<label>Who <input name="who" list="people" autocomplete="off"'
            ' placeholder="names, with commas"></label>'
            f'<datalist id="people">{people}</datalist>'
            "<button>Answer</button></form>\n"
        )
        return head + where + player + ("" if self.static else form)

    def _label_answered(self, a: Mapping[str, Any]) -> str:
        """The answer and, beside it, the machine's proposal; the machine never proposes who."""
        you, machine = label_game.said(a["you"]), label_game.said(a["proposal"])

        def rows(said: Mapping[str, str | None], nobody: str) -> str:
            out = []
            for key, word in (("where", "Where"), ("when", "When"), ("who", "Who")):
                value = said[key]
                text = (
                    escape(value) if value else f'<span class="mute">{nobody if key == "who" else "—"}</span>'
                )
                out.append(f"<dt>{word}</dt><dd>{text}</dd>")
            return "<dl>" + "".join(out) + "</dl>"

        proposed = (
            rows(machine, escape(label_game.NOBODY))
            if a["proposal"] is not None
            else '<p class="mute">The machine had nothing to go on.</p>'
        )
        return (
            "<h1>Answered</h1>\n"
            '<div class="beside">'
            f'<section class="answer"><h2>You said</h2>{rows(you, "—")}</section>'
            f'<section class="proposal"><h2>The machine proposed</h2>{proposed}</section>'
            "</div>\n"
        )

    def _label(self, form: Mapping[str, str]) -> Response:
        """The game's answer (`label_game.answer`), written through `review video`'s writer
        (`video_review.write`) under the record's writer lock, never waiting for it: one `attribution/v1`
        line, the owner's. A scene answered since the page was read, or whose proposal changed, is a 409;
        an answer that cannot be written a 400, and nothing is written. Done, a 303 to the answer beside
        the proposal. With `reply=json` (the page's script, sending from the browser's waiting list) the
        same answers as JSON: written, a 200 with the answer and the proposal in words (`label_game.said`);
        a 400 or that 409, `{"error", "keep": false}`, so the browser stops sending it. Another command
        writing is the Library's one 409 (`_busy`), not JSON: the browser keeps the answer and sends it
        again."""
        from . import video_review

        ref, row_id, at = form.get("scene") or "", form.get("row") or "", form.get("at") or "1"
        at = at if at.isdigit() and int(at) >= 1 else "1"
        as_json = form.get("reply") == "json"

        def refused(status: int, said: str) -> Response:
            if not as_json:
                return self._error(status, said)
            body = json.dumps({"error": said, "keep": False}, ensure_ascii=False).encode("utf-8")
            return Response(status, body, "application/json; charset=utf-8")

        with self._write_lock, self._review_lock, self.lb.writer(command="logbook serve", wait=False):
            self.current()
            queue = video_review.read(self.lb)
            row = label_game.row_of(queue, ref, row_id)
            if row is None:
                return refused(
                    409,
                    "this scene was answered since the page was read, or its proposal changed;"
                    " nothing was written: read the page again",
                )
            try:
                today = datetime.now(ZoneInfo(str(self.lb.meta["timezone"]))).date()
                answer = label_game.answer(
                    self.lb,
                    row,
                    form.get("where") or "",
                    form.get("when") or "",
                    form.get("who") or "",
                    today,
                )
                video_review.write(self.lb, queue, [answer])
            except video_review.ReviewError as e:
                return refused(400, f"{e}; nothing was written")
        if as_json:
            found = label_game.answered(self.lb, ref)
            words = {
                "you": label_game.said(found["you"] if found else None),
                "proposal": label_game.said(found["proposal"]) if found and found["proposal"] else None,
            }
            body = json.dumps({"answered": words}, ensure_ascii=False).encode("utf-8")
            return Response(200, body, "application/json; charset=utf-8")
        location = f"{LABEL_PATH}?answered={quote(ref, safe='')}&at={at}"
        return Response(303, b"", location=location)

    def page_line(self, line_id: str) -> str:
        """`/line/ID`: one line as the record holds it, read-only: what it is, when, from which
        source and at which tier, the day it is on (a link to that Day), whether it was retracted,
        then the line itself as JSON. Through the gate `tiers`: a line above it is no line here
        (`NotFound`, the words a line the record does not have gets)."""
        line, retraction = self._standing_line(line_id)
        if line is None:
            raise NotFound(f"no line {line_id} on this page")
        tz = ZoneInfo(str(line.get("tz") or self.lb.meta["timezone"]))
        at = stays.instant(line.get("at"))
        day = day_start.of(self.lb.meta).day(at).isoformat() if at is not None else None
        payload = line.get("payload") or {}
        schema = str(payload.get("schema") or line.get("kind")) if isinstance(payload, dict) else "sealed"
        parts = [
            f"<h1>line #{int(line['seq'])} <small>{escape(schema)}</small></h1>\n",
            '<dl class="header">\n',
            _dt("at", _clock(str(line["at"]), tz) if at is not None else str(line.get("at"))),
            *([_dt("end", _clock(str(line["end"]), tz))] if line.get("end") else []),
            _dt("source", str(line.get("source"))),
            _dt("tier", str(line.get("tier"))),
        ]
        if day is not None:
            parts.append(f"<dt>day</dt><dd>{self.link(escape(day), f'/day/{day}')}</dd>\n")
        if retraction is not None:
            reason = (retraction.get("payload") or {}).get("reason")
            said = f"retracted by #{int(retraction['seq'])}" + (f": {reason}" if reason else "")
            parts.append(_dt("standing", said))
        parts.append("</dl>\n")
        parts.append(
            '<p class="mute">The line as the record holds it, read-only: nothing on this page writes,'
            " and the line is never rewritten.</p>\n"
        )
        shown = json.dumps(line, indent=2, ensure_ascii=False)
        parts.append(f'<pre class="line">{escape(shown)}</pre>\n')
        return self.document(f"line #{int(line['seq'])}", "".join(parts))

    def _page(self, path: str, params: Mapping[str, str]) -> str:
        if path == "/":
            return door_today.page_today(self)
        if path == "/shelves":  # SHELVES, the shelves listed
            return self.page_index()
        if (m := DAY_PATH.match(path)) is not None:
            return self.page_day(m.group(1), expanded=params.get("open") == "1", shape=params.get("shape"))
        if (m := LINE_PATH.match(path)) is not None:
            return self.page_line(unquote(m.group(1)))
        if path == "/days":
            return self.page_days(params.get("from") or None, params.get("to") or None)
        if path == "/timeline" or TIMELINE_PATH.match(path) is not None:
            return timeline_page.page(self, path)
        if path == "/trips":
            return self.page_trips(params.get("year") or None)
        if path == "/places":
            return self.page_places(
                params.get("page") or "1", params.get("at") or None, params.get("person") or None
            )
        if (m := PLACE_PATH.match(path)) is not None:
            return door_places.page_place(self, unquote(m.group(1)))
        if path == "/journeys":
            return self.page_journeys(params.get("year") or None)
        if (m := JOURNEY_PATH.match(path)) is not None:
            return self.page_journey(m.group(1), m.group(2))
        if (m := SIGN_PAGE_PATH.match(path)) is not None and journey_sign.offered(self):
            return self.page_journey_sign(m.group(1), m.group(2), params.get("unready") == "1")
        if (m := PHOTOS_PAGE_PATH.match(path)) is not None and journey_photos.offered(self):
            return self.page_journey_photos(m.group(1), m.group(2), params)
        if path == "/journeys/photos/of" and journey_photos.offered(self):  # `journey_photos.OF`: other days
            first, last = params.get("from", ""), params.get("to", "")
            if not first and not last:
                return journey_photos.page_of(self)
            if PHOTOS_PAGE_PATH.match(f"/journeys/{first}/{last}/photos") is None:
                raise NotFound("a photo review is of two days, from and to")
            raise Redirect(f"/journeys/{first}/{last}/photos")
        if (m := RELIVE_PATH.match(path)) is not None:
            return self.page_relive(
                m.group(1), m.group(2), params.get("day") or None, params.get("with") or None
            )
        if path == "/relive/cut":  # CUT_PATH: a cut of relive mode, or its presets
            return self.page_cut(params)
        if path == "/people":
            return self.page_people(params)
        if path == QUESTIONS_PATH:
            from . import questions_page

            if questions_page.readable(self):  # never on an exported site
                return questions_page.page(self, params)
        if (m := PERSON_PATH.match(path)) is not None:
            return self.page_person(unquote(m.group(1)), params)
        if (m := PERSON_JOURNEYS_PATH.match(path)) is not None:
            return together.journeys_page(self, unquote(m.group(1)))
        if (m := BOOK_PATH.match(path)) is not None:
            return friendship_book.page(self, unquote(m.group(1)))
        if path == "/manifest":
            asked = params.get("portfolio") or ""
            return self.page_manifest(params.get("page") or "1", asked if asked.strip() else None)
        if path == "/manifest/people":
            return self.page_manifest_people()
        if (m := ORG_PATH.match(path)) is not None:
            return self.page_org(unquote(m.group(1)), money=params.get("money") == "1")
        if path == "/ideas":
            return self.page_ideas(params.get("page") or "1")
        if (m := IDEA_PATH.match(path)) is not None:
            return self.page_idea(unquote(m.group(1)))
        if path == "/promises":
            return shelf_promises.page_promises(self, params.get("person") or None)
        if (m := PROMISE_PATH.match(path)) is not None:
            return shelf_promises.page_promise(self, m.group(1))
        if path == "/goals":
            return shelf_goals.page_goals(self)
        if (m := GOAL_PATH.match(path)) is not None:
            return shelf_goals.page_goal(self, unquote(m.group(1)))
        if path == "/agents":
            return shelf_agents.page_agents(self, params.get("page") or "1", params.get("day") or None)
        if path == "/search":
            return search_page.page_search(self, params)
        if path == "/ask":  # door_ask.PATH
            return self.page_ask(params)
        if path == "/assets":
            return self.page_assets()
        if path == "/gaps":
            return self.page_gaps(params.get("since") or None)
        if path == "/videos/label":  # LABEL_PATH: the labelling game, scene mode
            return self.page_label(params)
        if path == "/world":
            return self.page_world(params.get("from") or None, params.get("to") or None)
        if (m := WEEK_PATH.match(path)) is not None:
            return week_page.page_week(self, m.group(1), expanded=params.get("open") == "1")
        if path == "/life":
            return self.page_life(params)
        if path == "/life/voyage":  # `voyage.PATH`
            return voyage.page(self, params, self._voyage(params))
        if path == "/life/chapters" and not self.static:  # `life_chapters.PATH`; never on an exported site
            return life_chapters.page(self)
        if path == "/life/stories" and not self.static:  # `stories_page.PATH`; never on an exported site
            return stories_page.page(self)
        if path == "/life/typical-year" and not self.static:  # `typical_year.PATH`; never on an exported site
            return typical_year.page(self)
        if path == "/life/typical-year/picture" and not self.static:  # `typical_picture.PATH`; never exported
            return typical_picture.page(self, params)
        if path == door_gear.GEAR or path.startswith(f"{door_gear.GEAR}/"):
            return self.page_gear(path, params)
        raise NotFound(f"no page at {path}")

    def page_life(self, params: Mapping[str, str]) -> str:
        """`/life`: the Life door (RFC 0047 §4.2, `door_life`): the chapter, the year's goals, the
        timeline at the zoom and the moment the address names, and the Volumes."""
        return door_life.page(self, params)

    def _voyage(self, params: Mapping[str, str]) -> dict[str, Any]:
        """The voyage to the record's today, the whole life or `?year=` (`voyage.read`), read once for the
        record as it stands (`shared`). `ValueError` (a 400) for a year that is none of it."""
        year = params.get("year") or None
        if year is not None and not (len(year) == 4 and year.isascii() and year.isdigit()):
            raise ValueError(f"{year!r} is not a year")
        today = day_start.of(self.lb.meta).today(self.now()).isoformat()
        return self.shared(
            ("voyage", today, year), lambda: voyage.read(self.lb, today, self.tiers, year, self.airports)
        )

    def _voyage_file(self, path: str, params: Mapping[str, str], etag: str | None) -> Response:
        """The voyage's two files: its JSON twin (`voyage.json?year=`) and the map file under it
        (`voyage/map.svg?year=`, `voyage.map_svg`), each kept by its tag as a page is."""
        try:
            data = self._voyage(params)
            if path == voyage.MAP_PATH:
                frame = voyage.frame_of(data)
                if frame is None or voyage.drawn_on(self.lb, frame, None)[0] != voyage.MAP:
                    return self._error(404, f"no map at {path}: the voyage is drawn on the chart")
                body, kind = voyage.map_svg(self.lb, frame).encode("utf-8"), SVG_TYPE
            else:
                body, kind = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"), JSON_TYPE
        except MapError as e:
            return self._error(404, f"no map at {path}: {e}")
        except ValueError as e:
            return self._error(400, str(e))
        except (stays.SettingsError, day_start.DayStartError) as e:
            return self._error(500, str(e))
        response = Response(200, body, f"{kind}; charset=utf-8", etag=etag)
        if etag is not None:
            self._keep(etag, response)
        return response

    def _typical_picture(self, params: Mapping[str, str], etag: str | None) -> Response:
        """The picture of the typical year alone (`typical_picture`), without what `?without=` names."""
        try:
            data = typical_picture.data_of(self)
        except places.PlaceError as e:
            return self._error(500, str(e))
        if not data["sentences"]:
            return self._error(404, "no picture yet: the typical year has nothing to say so far")
        body = typical_picture.picture(data, typical_picture.left_out(params)).encode("utf-8")
        response = Response(200, body, f"{SVG_TYPE}; charset=utf-8", etag=etag, csp=PICTURE_SVG_CSP)
        if etag is not None:
            self._keep(etag, response)
        return response

    def page_ask(self, params: Mapping[str, str]) -> str:
        """`/ask?q=…`: Ask v1, the record's words answered with moments (`door_ask`)."""
        return door_ask.page_ask(self, params)

    def page_gear(self, path: str, params: Mapping[str, str]) -> str:
        """`/gear` and its parts (RFC 0047 §4.6): the machinery behind the header's icon (`door_gear`)."""
        return door_gear.page(self, path, params)

    def _error(self, status: int, message: str) -> Response:
        body = f"<h1>{status}</h1>\n<p>{escape(message)}</p>\n"
        return Response(status, self.document(str(status), body).encode("utf-8"))

    def document(
        self,
        title: str,
        body: str,
        script: str | None = None,
        footnote: str | None = None,
        style: str = "",
        writes: str | None = None,
    ) -> str:
        """One HTML document: the head, the header (`header`), `body`, the footer and `footnote` under
        it; `script` is the one inline script a page may carry (the Places page's keys, the Day's record
        button), named by hash in that page's policy; `style` what a page adds to the one inline
        stylesheet, after the header's (the Manifest's, the table pages', so every other page keeps its
        look); `writes`, on a page with forms that write, which of them do, said in place of `read-only`."""
        footer = self.footer_text(footnote, writes=writes)
        return (
            "<!doctype html>\n"
            '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{escape(title)} · Logbook</title>\n"
            f"<style>{doors.library_style(fonts=not self.static)}{style}</style>\n</head>\n<body>\n"
            f"{self.header()}<main>\n{body}</main>\n"
            f"<footer>{footer}</footer>\n{'' if script is None else f'<script>{script}</script>' + chr(10)}"
            "</body>\n</html>\n"
        )

    def header(self) -> str:
        """The header of the page being rendered: the doors' (`doors.header`, the door the page is in
        marked), or the navigation a static site gives (`nav`), as it was."""
        if self.nav is not None:
            return f"<header><nav>{self.nav}</nav></header>\n"
        path = _PATH.get()
        return doors.header(self, doors.GEAR if doors.in_gear(path) else doors.door_of(path) or "")

    def header_style(self) -> str:
        """What the header adds to a page's stylesheet: the doors' header (`doors.header_style`, its fonts
        but on a static page), or nothing beside a static site's own navigation."""
        return "" if self.nav is not None else doors.header_style(fonts=not self.static)

    def footer_text(self, footnote: str | None = None, door: bool = False, writes: str | None = None) -> str:
        """What every page's footer says: read-only, the head, the timezone, and that nothing leaves this
        machine (or the site's own footer), then `footnote` under it. A door (`doors.page`) carries forms,
        so it says nothing leaves this machine first and is not read-only; a page whose forms write says
        which (`writes`, the Day's `DAY_WRITES`) in place of `read-only`. The head is the one the page
        read (`current`), as its tag names it."""
        meta = self.current()
        head = f"head <code>{escape(str(meta.get('head') or '')[:HEAD_CHARS])}…</code>"
        zone = escape(str(meta.get("timezone")))
        footer = (
            self.footer
            if self.footer is not None
            else f"Nothing here leaves this machine{DOT}{zone}{DOT}{head}"
            if door
            else f"{escape(writes or 'read-only')}{DOT}{head}{DOT}{zone}{DOT}nothing here leaves this machine"
        )
        if footnote is not None:
            footer += f'<br><span class="footnote">{escape(footnote)}</span>'
        return footer

    def _whole(self) -> tuple[str, str] | None:
        """The days the owner's track covers, else any line's; None for an empty record. Through the
        page's gate: the days of the lines at its tiers alone, so no window opens on a day only a line
        above it is on."""
        return reading.record_days(self.lb, "location", self.tiers) or reading.record_days(
            self.lb, tiers=self.tiers
        )

    def tier_small(self, facts: str, tier: int | None) -> str:
        """A shelf header's `<small>`: its facts, then what is true of the page's tier — `read at tier
        N`, the tier its gate reads (`gate_words`), when it read lines (`tier`, the highest among them,
        is not none), or `no lines` — the scale on hover. Never the highest tier among its lines as a
        bound: a name on the page may rest on a line above it (a person a tier-2 contact resolved)."""
        words = f"read at {self.gate_words()}" if tier else "no lines"
        return f'<small title="{escape(TIER_TITLE)}">{escape(facts + DOT + words)}</small>'

    def gate_words(self) -> str:
        """The tiers the page's gate reads, in words: `tier 3` for every tier, `tier N` for a gate of
        every tier up to N (tier 0 with them or not), `tier 3 alone` for one tier above 1, `tiers 1 and
        3` for a gate with a gap, `tier 0` for a gate of tier 0 alone and `no tier` for an empty one."""
        if self.tiers is None:
            return "tier 3"
        given = {int(t) for t in self.tiers}
        read = sorted(t for t in given if t >= 1)
        if not read:
            return "tier 0" if 0 in given else "no tier"
        if read == list(range(1, read[-1] + 1)):
            return f"tier {read[-1]}"
        if len(read) == 1:
            return f"tier {read[0]} alone"
        return "tiers " + ", ".join(map(str, read[:-1])) + f" and {read[-1]}"

    def _size(self) -> int:
        """How many lines `page_index` says the record holds: the head's seq, else the lines at the
        page's tiers."""
        if self.tiers is None:
            return int(self.current().get("seq") or 0)
        gate = sorted({int(t) for t in self.tiers})
        if not gate:
            return 0
        with self.lb.index() as idx:
            (n,) = idx.db.execute(
                f"SELECT count(*) FROM lines WHERE tier IN ({', '.join('?' * len(gate))})", gate
            ).fetchone()
        return int(n)

    def _record_days(self) -> tuple[str, str] | None:
        """`_whole`, read once for the record as it stands (`shared`): `/assets` is never kept."""
        return self.shared(("whole",), self._whole)

    def _nothing_held(self, day: str) -> str:
        """The one sentence of a Day the record holds nothing for (`/today` on a record that ended long
        ago): the record's first and last day, each a link to its Day. Empty when the day holds lines
        the server's tier gate leaves out: the record is not empty there, only this reading (#418,
        `test_library_first_read`), and its first and last day are the whole record's, gate or none."""
        with self.lb.index() as idx:
            held, _per_source = idx.source_days(day, day)
        if held:
            return ""
        whole = self.shared(
            ("whole, every tier",),
            lambda: reading.record_days(self.lb, "location") or reading.record_days(self.lb),
        )
        if whole is None:
            return '<p class="mute">The record has no lines yet.</p>\n'
        first, last = whole
        return (
            f"<p>The record holds nothing for {escape(day)}: its days run from"
            f" {self.link(escape(first), f'/day/{first}')} to"
            f" {self.link(escape(last), f'/day/{last}')}.</p>\n"
        )

    def _last_spoke(self, said: str, last_day: str | None, today: str, runs: str) -> str:
        """The one line of `/gaps` and `/assets` on a record that went quiet before yesterday: `said`
        and when (`last_day`), and that what the page counts (`runs`) still runs to today. Empty
        otherwise."""
        if last_day is None or parse_day(last_day) >= parse_day(today) - timedelta(days=1):
            return ""
        return f'<p class="mute">{escape(said)} {escape(last_day)}; {escape(runs)}.</p>\n'

    # -- / --------------------------------------------------------------------------------------------------

    def page_index(self) -> str:
        """The record's size and days, then the shelves. The size is the head's seq (`current`, the
        count `doctor` prints), the days two steps down the day_local index (`Index.span`), both kept
        for the record as it stands (`shared`): ungated, never a pass over the lines, however many it
        holds. Through the page's gate, the lines at its tiers and their days (`_size`): one count over
        the index's rows (no index has the tier), once per head, and never the seq, which counts every
        line above it too."""
        total = self.shared(("size",), self._size)
        span = self.shared(("span",), lambda: reading.record_days(self.lb, tiers=self.tiers))
        whole = self._record_days()
        parts = ["<h1>Logbook</h1>\n"]
        if whole is None or span is None:
            parts.append("<p>The record has no lines yet.</p>\n")
            return self.document("Logbook", "".join(parts))
        days = day_start.of(self.lb.meta)
        parts.append(
            f"<p>{total:,} lines, {escape(span[0])} {EN_DASH} {escape(span[1])}"
            f" ({escape(str(days.zone))}{'' if days.midnight else f', the day begins at {days.text}'}).</p>\n"
        )
        a, b = _last_window(whole)
        year = whole[1][:4]
        manifest = (  # the owner's own shelves: never in an exported site, as the navigation has them
            ""
            if self.static
            else f"<li>{self.link('The Manifest', '/manifest')}: the orgs you named, under what you decided"
            " about them; the review of the ones the sources saw.</li>\n"
            f"<li>{self.link('Ideas', '/ideas')}: the ideas you named, by stage, each with its timeline;"
            " the review of the ones the sources saw.</li>\n"
            f"<li>{self.link('Promises', '/promises')}: what was promised in the messages, to whom and by"
            " whom, open first.</li>\n"
            f"<li>{self.link('Goals', '/goals')}: the goals you wrote, by horizon, and the chapter today is"
            " in.</li>\n"
            f"<li>{self.link('Agents', '/agents')}: the sessions with an agent, day by day.</li>\n"
            f"<li>{self.link('Search', '/search')}: the record's words, as logbook search finds them.</li>\n"
        )
        parts.append(
            '<ul class="plain">\n'
            f"<li>{self.link('The last day', f'/day/{whole[1]}')}, {whole[1]}: the Day as a timeline.</li>\n"
            f"<li>{self.link('The last fortnight', f'/days?from={a}&to={b}')}, one row per day.</li>\n"
            f"<li>{self.link('The timeline', '/timeline')}: moments beside the map, day to all years.</li>\n"
            f"<li>{self.link(f'Trips of {year}', f'/trips?year={year}')}: runs of nights away.</li>\n"
            f"<li>{self.link('Journeys', '/journeys')}: the trips one at a time, named, with their days,"
            " stays, photos and promises.</li>\n"
            f"<li>{self.link('People', '/people')}: the people the record names, by days together;"
            " the review of who it has not placed.</li>\n"
            f"{manifest}"
            f"<li>{self.link('Places', '/places')}: the named places of the record.</li>\n"
            f"<li>{self.link('Assets', '/assets')}: the assets tracked and the last fix of each.</li>\n"
            f"<li>{self.link('Gaps', '/gaps')}: where each source went quiet.</li>\n"
            f"<li>{self.link('The world', '/world')}: the places of the record on a map of the world.</li>\n"
            "</ul>\n"
        )
        return self.document("Logbook", "".join(parts))

    # -- /day/YYYY-MM-DD ------------------------------------------------------------------------------------

    def page_day(self, day: str, expanded: bool = False, shape: str | None = None) -> str:
        """The Day in its shape (`day_rhythm`): morning, live, evening or signed, computed from the
        clock, the evening hour and the signature on every request, or the one `shape` asks for, shown
        for reading. With `expanded` every toggle is open, so a page prints or saves whole. Each shape
        orders the same parts (`day_rhythm.ORDER`): the header (the eyebrow, the date, where, the
        weather and who, then the night before and after, the signature and the `with` row); what the
        day was for; Yesterday, Today and One person in the morning; the ribbon of the planned beside
        the lived; the owner's words; the pencil; the record, folded (Loose ends, People, the
        timeline under the day's track, each row that is a line linked to it as written, a row's
        photos a strip under it, many edits of one Drive file one row, a row's messages by
        conversation, Looking back, everything the day held, the sources); the photos, the starred
        and the review; every part with nothing named once; then Reflect and sign. A static page
        (`export site`) is the evening's or the signed day's, with no clock, no form and neither fold
        of a row's messages: its rows count the messages, as they did."""
        # the folds from the same reading; a static page (`export site`) keeps to the rows, as before
        data = self._day_reading(
            ("day", day),
            lambda: day_reader.read(self.lb, day, self.airports, self.tiers, held=not self.static),
        )
        tz = ZoneInfo(data["tz"])
        marks = self._day_marks(day)
        star = self._toggle(day, marks.starred, expanded)
        extras = Rows(self._raw(marks), self._strip(day, marks, expanded), marks.lines)
        d = date.fromisoformat(day)
        bounds = day_start.of(self.lb.meta)
        now = self.now().astimezone(tz)
        today = bounds.today(now)
        signed = data.get("signed")
        hour = day_rhythm.evening_hour()  # once a request: the live shape names it too
        if self.static:  # a file has no clock: the day as it closed, or as it was signed
            computed = day_rhythm.SIGNED if signed is not None else day_rhythm.EVENING
            shown = computed
        else:
            computed = day_rhythm.shape_of(
                d,
                now,
                signed=signed is not None,
                first_stay=day_rhythm.first_stay(data, tz),
                evening=hour,
                today=today,
            )
            shown = day_rhythm.asked(shape) or computed
        live = d == today and not self.static  # today's clock, and its now line

        def link(text: str, path: str) -> str:
            return self.link(escape(text), path)

        def person(c: Mapping[str, Any]) -> str:
            name = escape(str(c.get("name") or ""))
            href = self.href(_person_path(str(c["person"]))) if c.get("person") else None
            if href is None:
                return f'<span class="person">{name}</span>'
            return f'<a class="person" href="{escape(href)}">{name}</a>'

        pieces: dict[str, str] = {}
        company = day_reader.company_of_day(data)
        brow = day_rhythm.eyebrow(data["weekday"], shown, now if live else None, signed, day)
        pieces["header"] = (
            self._day_header(day, data, star, extras, expanded, company, shown, computed)
            .replace("<!--eyebrow-->", f'<p class="eyebrow">{escape(brow)}</p>\n')
            .replace("<!--meta-->", day_rhythm.meta_line(data, company, person))
        )
        shelf = self._day_reading(("goals", day), lambda: shelf_goals.read(self.lb, self.tiers, today=day))
        pieces["for"] = day_rhythm.for_html(shelf, day_rhythm.touched(shelf, marks.lines), link)
        pieces["tiers"] = f'<p class="tiers">{escape(TIERS_SAID)}</p>\n'
        near = (  # a static site's days keep to their rows: no promise read for each day exported
            []
            if self.static
            else self._day_reading(
                ("promises", day), lambda: day_rhythm.promises_near(self.lb, day, self.tiers)
            )
        )
        span = bounds.span(d)
        morning = shown == day_rhythm.MORNING
        empty_ahead: list[str] = []  # the morning's parts with nothing, named in Nothing from
        # the morning's plan from the task tool, tier 1 alone as `show plan` reads it: every `sync notion`
        # line, seconds on a record of millions, so beside the page on `logbook serve` (`_day_later`)
        plan = self._day_plan(day) if not self.static and morning else None
        ticks = day_rhythm.task_ticks(plan, tz)
        ribbon = day_rhythm.ribbon(data, marks.lines, span, now if live else None, ticks)
        pieces["the-day"] = ribbon
        pieces["so-far"] = ribbon
        directory = self._day_reading(("directory",), self._directory)
        intention = None  # kept on the Sunday before (RFC 0043 §8): under For, in ink, with its Sunday
        if morning and (self.tiers is None or notes.TIER in self.tiers):
            intention = self._day_reading(
                ("intention-for", day), lambda: week_close.for_day(self.lb, day, self.tiers)
            )
            if intention is not None:
                names = [p.name for p in directory.known.values() if p.name]
                pieces["for"] += day_rhythm.intention_html(
                    intention.text, intention.sunday, link, week_page.beside(intention.text, names)
                )
        if morning:
            entries = day_rhythm.planned(data, marks.lines)
            due = day_rhythm.due_on(near, day)
            all_day = [str(a["title"]) for a in data["all_day"]]
            today_parts = [ribbon + day_rhythm.today_html(entries, due, day, tz, person, all_day)]
            if plan is not None:
                said, body = day_rhythm.tasks_html(plan, tz, link)
                if body:
                    today_parts.append(day_rhythm.fold(day_rhythm.TASKS, said, body, True))
                else:
                    empty_ahead.append(day_rhythm.TASKS.lower())
            who = day_rhythm.seeing(entries, marks.lines, directory, self.tiers)
            if who:
                body = '<p class="seeing">' + ", ".join(person(w) for w in who) + "</p>\n"
                said = "from the calendar"  # the names inside, and no count
                today_parts.append(day_rhythm.fold(day_rhythm.SEEING, said, body, True))
            else:
                empty_ahead.append(day_rhythm.SEEING.lower())
            if self.with_drafts and intention is None:  # a model's proposal (pencil), until it is kept;
                # none on a site built without drafts (#364)
                proposal = self._day_reading(
                    ("proposal", day), lambda: day_rhythm.week_proposal(self.lb, day, self.tiers)
                )
                if proposal is not None:
                    today_parts.append(day_rhythm.proposal_html(proposal, link))
                else:
                    empty_ahead.append(day_rhythm.PROPOSAL)
            pieces["today"] = "".join(today_parts)
            found = self._day_reading(
                ("yesterday", day), lambda: day_rhythm.yesterday(self.lb, day, self.tiers)
            )
            pieces["yesterday"] = day_rhythm.yesterday_html(
                found, link, lambda y: self.link("Sign again", f"/day/{y}#{CLOSE}")
            )
        coming = day_rhythm.birthdays(directory, day, day_rhythm.WEEK, self.tiers)
        this_week = [b for b in coming if (b.on - d).days < day_rhythm.WEEK]
        if this_week:
            said = day_rhythm.birthday_said(this_week[0], day, person)
            pieces["one-person"] = f'<div class="card"><p class="ink">{said}</p></div>\n'
        elif morning and d == today and not self.static:  # one reconnect, the birthday's morning aside
            drifted = self._day_later(
                ("drift", day), lambda: day_rhythm.drifted(self.lb, day, self.airports, self.tiers)
            )
            pick = None if drifted is None else day_rhythm.reconnect(drifted, day, self.tiers)
            if pick is not None:
                said = day_rhythm.reconnect_said(pick, day, person)
                pieces["one-person"] = f'<div class="card"><p class="ink">{said}</p></div>\n'
            elif drifted is not None:
                empty_ahead.append("one person")
        # the morning's replies owed and decisions to revisit, read beyond the day, so beside the page on
        # `logbook serve` (`_day_later`), by the head a sync moves (the one read, `current`); never a
        # site's (a site has no morning)
        owed: Sequence[Mapping[str, Any]] | None = None
        revisit: Sequence[Mapping[str, Any]] | None = None
        if not self.static and morning:
            head = str(self.current().get("head"))
            owed = self._day_later(
                ("owed", day, head), lambda: day_rhythm.replies_owed(self.lb, day, directory, self.tiers)
            )
            revisit = self._day_later(
                ("revisit", day, head), lambda: day_rhythm.revisits(self.lb, day, self.tiers)
            )
        if data.get("reflection"):  # the owner's words, in ink
            pieces["words"] = _reflection_html(data["reflection"], tz)
        pencil = ""  # a model's words: none on a site built without its drafts (`with_drafts`, #364)
        if self.with_drafts and data.get("draft"):
            model = escape(day_rhythm.model_of(data["draft"]))
            pencil = (
                f'<div class="paper" title="Pencil: drafted by {model}">'
                f'<p class="eyebrow">Pencil <span class="sc">{model}</span></p>\n'
                f"{_draft_html(data['draft'], star)}</div>\n"
            )
        if self.with_drafts and data.get("draft_withheld"):  # the policy no longer allows it: the row
            pencil += _withheld_html(data["draft_withheld"], heading=not data.get("draft"))
        folds, empty = self._day_folds(
            day, data, marks, star, extras, expanded, tz, near, shown, link, person, coming, owed, revisit
        )
        empty[:0] = empty_ahead
        proposed = (data.get("draft") or {}).get("proposals") or ()
        confirmed = sum(1 for p in proposed if p.get("confirmed"))
        if pencil and shown in (
            day_rhythm.SIGNED,
            day_rhythm.MORNING,
        ):  # folded: at the foot, or in the record
            said = f"{confirmed} of {len(proposed)} proposals confirmed" if proposed else "the model's draft"
            folds["pencil"] = day_rhythm.fold("Pencil", said, pencil, expanded)
            pieces["pencil"] = folds["pencil"] if shown == day_rhythm.SIGNED else ""
        elif pencil:  # open, where Dream the day so far sends the owner back
            pieces["pencil"] = f'<span id="{PENCIL}"></span>{pencil}'
        pieces["photos"] = self._photos_html(day, marks, expanded)
        if not pieces["photos"]:
            empty.append("photos")
        elif shown == day_rhythm.MORNING:  # the morning's record holds them, so Add to today follows it
            n = len(marks.photos)
            said = f"{n} photo{'s' if n != 1 else ''}"
            folds["photos"] = day_rhythm.fold("Photos", said, pieces.pop("photos"), expanded)
        week = self._week_html(day, expanded) if self.with_drafts else ""
        pieces["record"] = week + "".join(folds[name] for name in day_rhythm.FOLDS[shown] if folds.get(name))
        pieces["nothing-from"] = day_rhythm.nothing_from(empty)
        asked_at = f" Your question comes at {hour:02d}:00." if hour is not None else ""
        reflect_now = f'<a href="#{CLOSE}">reflect now</a>'
        quiet = not pencil and self.with_drafts and not self.static  # a page that could hold a pencil
        pieces["quiet"] = f'<p class="quiet">No pencil yet.{asked_at} {reflect_now}</p>\n' if quiet else ""
        script = None
        if not self.static:
            closing, records = self._close_html(day, day_rhythm.CLOSE_HEADING[shown], shown)
            pieces["add" if shown in (day_rhythm.MORNING, day_rhythm.LIVE) else "close"] = closing
            script = DAY_SCRIPT if records else None
        pieces["foot"] = f'<p class="foot">{escape(day_rhythm.FOOTER)}</p>\n'
        parts = [
            day_rhythm.part(name, pieces[name], day_rhythm.HEADINGS.get((shown, name)))
            for name in day_rhythm.ORDER[shown]
            if pieces.get(name)
        ]
        self._day_later_start()  # what the page asked to read beside it, once it is rendered
        return self.document(
            f"{day} {data['weekday']}",
            "".join(parts),
            script,
            NO_MODEL,
            DAY_STYLE + day_rhythm.STYLE,
            writes=None if self.static else DAY_WRITES,
        )

    def _day_header(
        self,
        day: str,
        data: Mapping[str, Any],
        star: Toggle,
        extras: Rows,
        expanded: bool,
        company: Sequence[Mapping[str, Any]],
        shown: str,
        computed: str,
    ) -> str:
        """The Day's header: the eyebrow and the meta line (`<!--eyebrow-->`, `<!--meta-->`, put in
        by `page_day`), the date, the note of a shape shown for reading, the pager, then the night
        before and after, the country, the signature, the day's all-day entries and the `with` row."""
        d = date.fromisoformat(day)
        before, after = (d - timedelta(days=1)).isoformat(), (d + timedelta(days=1)).isoformat()
        a, b = (d - timedelta(days=6)).isoformat(), (d + timedelta(days=7)).isoformat()
        toggle = (  # a static page has no other state to toggle to
            ""
            if self.static
            else (
                self.link("collapse all", f"/day/{day}")
                if expanded
                else self.link("expand all", f"/day/{day}?open=1")
            )
            + DOT
        )
        held = f"{DOT}{chapter.header_text(data['chapter'])}" if data.get("chapter") else ""  # RFC 0036
        close = "" if self.static else f'<a href="/day/{day}#{CLOSE}">reflect and sign</a>{DOT}'
        asked = ""
        if shown != computed:
            own = self.link("its own", f"/day/{day}")
            asked = (
                f'<p class="asked">The {shown} shape, shown for reading; the day is in its {computed} '
                f"now ({own}).</p>\n"
            )
        parts = [
            "<!--eyebrow-->",
            asked,
            f"<h1>{day} <small>{escape(data['weekday'] + held)}</small></h1>\n",
            "<!--meta-->",
            f'<p class="pager">{self.link(f"← {before}", f"/day/{before}")}{DOT}'
            f"{self.link('the fortnight around', f'/days?from={a}&to={b}')}{DOT}"
            f"{week + DOT if (week := week_page.link_html(self, day)) else ''}{toggle}{close}"
            f"{self.link(f'{after} →', f'/day/{after}')}</p>\n",
            "" if self.static or data["sources"] else self._nothing_held(day),
            '<dl class="header">\n',
            *(
                [_dt("the day", day_start.span_words(data["day_start"]))]
                if data.get("day_start", day_start.MIDNIGHT) != day_start.MIDNIGHT
                else []
            ),
            _dt("night before", day_reader.night_said(data, "before")),
            _dt("night after", day_reader.night_said(data, "after")),
            _dt("country", day_reader.country_text(data["country"])),
            _signed_html(data.get("signed")),
        ]
        if data["all_day"]:
            entries = day_reader.ALL_DAY_AND.join(
                escape(a["title"] + day_reader.sources_text(a))
                + star([a["line"], *a["lines"]], False)
                + extras.raw([a["line"]])
                for a in data["all_day"]
            )
            parts.append(f"<dt>all day</dt><dd>{entries}</dd>\n")
        if company or not self.static:  # the "with" row: who was there, and the field to say so
            proposed = any((e.get("with") or {}).get("proposed") for e in data["timeline"])
            nobody = (
                NONE_CONFIRMED
                if proposed  # a row below proposes who: the header says nobody is confirmed, not seen
                else NO_DEVICE_WITH
                if self._unseen(day, data)
                else "nobody the record saw"
            )
            said = (
                escape(day_reader.company_text(company))
                if company
                else f'<span class="mute">{escape(nobody)}</span>'
            )
            field = "" if self.static else f"{DOT}{self._with_form(day)}"  # the words, then the field
            parts.append(f'<dt id="with">with</dt><dd>{said}{field}</dd>\n')
        if called := day_reader.on_call_of_day(data):  # in contact, not there
            parts.append(_dt(present.ON_CALL, ", ".join(called)))
        parts.append("</dl>\n")
        return "".join(parts)

    def _day_folds(
        self,
        day: str,
        data: Mapping[str, Any],
        marks: DayMarks,
        star: Toggle,
        extras: Rows,
        expanded: bool,
        tz: ZoneInfo,
        near: Sequence[Any],
        shown: str,
        link: Callable[[str, str], str],
        person: Callable[[Mapping[str, Any]], str],
        coming: Sequence[day_rhythm.Birthday],
        owed: Sequence[Mapping[str, Any]] | None = None,
        revisit: Sequence[Mapping[str, Any]] | None = None,
    ) -> tuple[dict[str, str], list[str]]:
        """The record's folds by name, each with its summary in counts, and the names of the parts
        with nothing for the day (`day_rhythm.nothing_from`). `owed` and `revisit` are None where the
        page does not read them (a site, a day not today), so not named as empty."""
        folds: dict[str, str] = {}
        empty: list[str] = []
        fold = day_rhythm.fold

        # the call syntheses' decisions are a model's (pencil): none without drafts (`with_drafts`)
        said_by_calls = data if self.with_drafts else {**data, "syntheses": []}
        summary, body = day_rhythm.loose_ends(
            near, said_by_calls, day, tz, person, owed or (), revisit or (), link
        )
        if body:
            folds["loose-ends"] = fold("Loose ends", summary, body, expanded)
        elif not self.static:  # a static day reads no promise: it cannot say there were none
            empty.append("loose ends")
        if owed is not None and not owed:
            empty.append("replies owed")
        if revisit is not None and not revisit:
            empty.append("decisions to revisit")
        who = day_rhythm.people_of_day(data, marks.lines)
        rows = [
            f'<li><span>{person(p)}<span class="sub">'
            + escape(DOT.join([*(f"at {w}" for w in p["where"][:3]), *(["you said"] if p["stated"] else [])]))
            + "</span></span></li>\n"
            for p in who
        ]
        if coming:
            rows.append(
                '<li class="birthdays"><span>Birthdays: '
                + " ".join(day_rhythm.birthday_said(b, day, person) for b in coming)
                + "</span></li>\n"
            )
        if rows:
            said = DOT.join(
                x
                for x in (
                    f"{len(who)} {'person' if len(who) == 1 else 'people'}" if who else "",
                    f"{len(coming)} {'birthday' if len(coming) == 1 else 'birthdays'}" if coming else "",
                )
                if x
            )
            folds["people"] = fold(
                "People", said, '<ul class="rows">\n' + "".join(rows) + "</ul>\n", expanded
            )
        else:
            empty.append("people")
        reviews = _owner_html({**data, "goals": [], "chapters": []}, star, extras.raw)
        if reviews:
            n = len(data.get("reviews") or ())
            folds["reviews"] = fold(
                "Reviews",
                f"{n} review{'s' if n != 1 else ''}",
                reviews.removeprefix("<h2>Reviews</h2>\n"),
                expanded,
            )
        written = _owner_html({**data, "reviews": []}, star, extras.raw)
        if written:
            n = len(data.get("goals") or ()) + len(data.get("chapters") or ())
            folds["goals"] = fold(
                "Goals and chapters",
                f"{n} line{'s' if n != 1 else ''}",
                written.removeprefix("<h2>Goals and chapters</h2>\n"),
                expanded,
            )
        # a call's synthesis, or the policy's row, under the call: none without drafts (`with_drafts`)
        syntheses = day_reader.syntheses_of(data) if self.with_drafts else {}
        unplaced = _drive_folded(data["unplaced"], marks.lines, "at")

        def unplaced_html(item: Mapping[str, Any]) -> str:
            span = day_reader.span_text(item["at"], item["end"], tz)
            blocks = syntheses.get(item["line"], []) if item["kind"] == "transcript" else []
            return (
                f'<li id="{_row_id(item["line"])}" title="line {escape(item["line"])}">'
                f'<span class="clock">{escape(span)}</span> '
                f'<span class="kind">{escape(item["kind"])}</span> '
                f"{escape(item['title'] + day_reader.sources_text(item) + day_reader.voices_text(item))}"
                f"{star([item['line'], *item.get('lines', ())], False)}{extras.raw([item['line']])}"
                f"{''.join(_synthesis_html(block, expanded) for block in blocks)}</li>\n"
            )

        clocked = day_reader.by_the_clock(data, unplaced)
        if clocked:  # no stay or move holds the day: one list in the order of the clock, each line once
            body = f'<p class="mute">{day_reader.NO_PLACE}; by the clock</p>\n<ol class="timeline">\n'
            for row in clocked:
                if "flight" in row:
                    body += _entry_html(row["flight"], tz, star=star, rows=extras)
                elif "item" in row:
                    body += unplaced_html(row["item"])
                else:
                    word, count = day_reader.counted_text(row)
                    span = day_reader.span_text(row["start"], row["end"], tz)
                    body += (
                        f'<li class="row"><span class="clock">{escape(span)}</span> '
                        f'<span class="kind">{escape(word)}</span> {count}{extras.strip(row["lines"])}</li>\n'
                    )
            body += "</ol>\n"
            folds["timeline"] = fold("Timeline", day_rhythm.clock_summary(clocked), body, expanded)
        elif data["timeline"]:
            name_this = None if self.static else self._name_this
            body = _track_svg(data["timeline"]) + '<ol class="timeline">\n'
            body += "".join(
                _entry_html(
                    entry,
                    tz,
                    expanded=expanded,
                    name_this=name_this,
                    syntheses=syntheses,
                    star=star,
                    photos=marks.photos,
                    rows=extras,
                )
                for entry in data["timeline"]
            )
            body += "</ol>\n"
            folds["timeline"] = fold(
                "Timeline", day_rhythm.timeline_summary(data, marks.photos), body, expanded
            )
        else:
            folds["timeline"] = fold(
                "Timeline", "nothing logged", '<p class="mute">nothing logged</p>\n', expanded
            )
        in_rows = [((e.get("attached") or {}).get("photos") or {}).get("lines", ()) for e in data["timeline"]]
        outside = [i for i in marks.photos if not any(i in ids for ids in in_rows)]  # in no row
        if outside and not clocked:
            folds["outside"] = fold(
                "Photos outside any stay",
                f"{len(outside)} photo{'s' if len(outside) != 1 else ''}",
                f'<div class="outside">{extras.strip(outside)}</div>\n',
                expanded,
            )
        if unplaced and not clocked:
            body = '<ul class="unplaced">\n' + "".join(map(unplaced_html, unplaced)) + "</ul>\n"
            n = len(data["unplaced"])
            folds["unplaced"] = fold("Unplaced", f"{n} line{'s' if n != 1 else ''}", body, expanded)
        found = (  # a static site's days keep to their rows: no year read again for each day exported
            None
            if self.static
            else self._day_reading(
                ("looking back", day),
                lambda: day_rhythm.looking_back(self.lb, day, self.airports, self.tiers),
            )
        )
        summary, body = day_rhythm.looking_back_html(found or [], link, person, revisit or (), day)
        if body:
            folds["looking-back"] = fold("Looking back", summary, body, expanded)
        elif found is not None:
            empty.append("looking back")
        if data["health"]:
            text = day_reader.health_text(data["health"])
            folds["health"] = fold("Health", text, f"<p>{escape(text)}</p>\n", expanded)
        else:
            empty.append("health")
        if data.get("weather"):
            text = weather.text(data["weather"], data["tz"])
            folds["weather"] = fold(
                "Weather", weather.short_text(data["weather"]), f"<p>{escape(text)}</p>\n", expanded
            )
        else:
            empty.append("weather")
        circle = []
        for page in data.get("received") or []:  # a page someone shared for the day (RFC 0025)
            body = f"<p>{escape(day_reader.received_text(page))}</p>\n"
            if page["named"]:
                body += '<ul class="unplaced">\n'
                for item in page["named"]:
                    line, kind, title = escape(item["line"]), escape(item["kind"]), escape(item["title"])
                    body += f'<li title="line {line}"><span class="kind">{kind}</span> {title}</li>\n'
                body += "</ul>\n"
            n = len(page["named"])
            circle.append(fold(f"From {page['from']}", f"{n} line{'s' if n != 1 else ''}", body, expanded))
        if circle:
            folds["circle"] = "".join(circle)
        else:
            empty.append("the circle")
        held = (
            data
            if self.with_drafts
            else {**data, "held": [r for r in data.get("held") or () if not _drafted(r)]}
        )
        folds["held"] = _held_html(held, tz, extras.raw, expanded)
        sources = [s for s in data["sources"] if self.with_drafts or not _drafted(s)]  # a model's row: #364
        if sources:
            rows_: list[list[Cell]] = [
                [
                    escape(s["source"]),
                    _num(s["lines"]),
                    escape(_clock(s["first"], tz)),
                    escape(_clock(s["newest"], tz)),
                ]
                for s in sources
            ]
            total = sum(int(s["lines"]) for s in sources)
            said = f"{len(sources)} source{'s' if len(sources) != 1 else ''}{DOT}{total:,} lines"
            folds["sources"] = fold(
                "Sources", said, _table(["source", ("lines", "num"), "first", "last"], rows_), expanded
            )
        else:  # the record's spine, as the timeline is: drawn on every day, a day with no line says so
            folds["sources"] = fold("Sources", "none", '<p class="mute">none</p>\n', expanded)
        return folds, empty

    def _photos_html(self, day: str, marks: DayMarks, expanded: bool) -> str:
        """The day's photos: how many and how many starred, the starred ones this machine holds the
        pixels of, then the review of the rest (`_photo_review_html`); nothing on a day with none."""
        if not marks.photos:
            return ""
        starred = [i for i in marks.photos if i in marks.starred]
        shown = [(i, self._thumbnail(i, marks)) for i in starred]
        drawn = [(i, img) for i, img in shown if img]
        n, k = len(marks.photos), len(starred)
        said = f"{n} photo{'s' if n != 1 else ''}" + (f"{DOT}{k} starred" if k else "")
        if len(drawn) < k:
            said += f"{DOT}{k - len(drawn)} starred not on this machine"
        out = [f'<p class="mute">{escape(said)}</p>\n']
        undrawn = sum(day_photos.undrawn(self.lb, marks.lines[i]) for i in marks.photos if i in marks.lines)
        if undrawn and not self.static:
            out.append(f'<p class="mute">{escape(_undrawn_words(undrawn))}</p>\n')
        if drawn:
            out.append('<ul class="gallery">\n')
            out.extend(f'<li class="starred">{img}</li>\n' for _i, img in drawn)
            out.append("</ul>\n")
        if not self.static:
            out.append(self._photo_review_html(day, marks))
        return "".join(out)

    def _close_html(
        self, day: str, heading: str = "Reflect and sign", shape: str | None = None
    ) -> tuple[str, bool]:
        """Reflect and sign, at the foot of the Day: the reflection's field (the Wispr Flow draft
        prefilled when one is waiting, else the reflection standing), the recording form when the
        server can hear one, then the standing signature as `day sign` prints it, and the Sign form:
        the proposals as boxes, none ticked. In the evening and signed shapes (`shape`) the form is
        Keep and sign (`_keep_html`), and today's evening opens with *Dream the day so far*, or the
        sentence that says how to allow it (`_dream_html`). Nothing here is written until a button is
        clicked. With it, whether the page carries the recording form (and so its script)."""
        tz = self.tz
        out = [f'<section class="close">\n<h2 id="{CLOSE}">{escape(heading)}</h2>\n']
        try:
            day, today = self._closing_day(day)
        except reflect.ReflectError:
            out.append(
                f'<p class="mute">{day} is ahead of today in {escape(str(tz))}; a day is reflected on and'
                " signed on it or after it</p>\n</section>\n"
            )
            return "".join(out), False
        keeping = shape in (day_rhythm.EVENING, day_rhythm.SIGNED)
        if shape == day_rhythm.EVENING and day == today:
            out.append(self._dream_html(day))
        found = self._closing(day)
        r = found.reflection
        if found.earlier is not None:  # the signature first: what Sign leaves the owner looking at
            out.append('<ul class="plain signed">\n')
            out.extend(f"<li>{escape(text.strip())}</li>\n" for text in signing.summary(found.earlier))
            out.append("</ul>\n")
        records = False
        if self._notes_seen():
            out.append(f'<form class="reflect" method="post" action="/day/{day}/reflect">\n')
            if found.draft is not None:
                d = found.draft
                out.append(
                    f'<p class="mute">The Wispr Flow dictation #{d.seq} of {escape(_clock(d.at, tz)[11:])}'
                    f" begins with \u201c{reflect.CUE}\u201d: its words are below, without that word, a draft"
                    " until Reflect takes them (change them first if they need it).</p>\n"
                    f'<input type="hidden" name="dictation" value="{escape(d.id)}">\n'
                )
                text = reflect.without_cue(d.text)
            elif r is not None and r.note is not None and not found.hidden:
                when = escape(_clock(str(r.note["at"]), tz)[11:])
                out.append(
                    f'<p class="mute">Your reflection #{r.note["seq"]} of {when}'
                    " is below; Reflect writes changed words as the day's reflection, the same words never"
                    " twice.</p>\n"
                )
                text = r.text
            else:
                out.append(
                    '<p class="mute">A few sentences about the day, in your words: what went out, what did'
                    " not, what you will do, what someone else should. Rules, no model, read them for"
                    " proposals.</p>\n"
                )
                text = ""
            language = dream.language_of(_texts(reading.crossing(found.lines, self.tiers), found.retracted))
            out.append(
                f'<textarea name="text" rows="6" lang="{escape(language)}" aria-label="your reflection"'
                f' spellcheck="true">{escape(text, quote=False)}</textarea>\n'
                '<button name="act" value="reflect">Reflect</button>\n</form>\n'
            )
            records = self._records()
            if records:
                out.append(
                    f'<form class="audio" method="post" action="/day/{day}/reflect"'
                    ' enctype="multipart/form-data">\n'
                    f'<input type="hidden" name="act" value="{HEAR}">\n'
                    "<label>or say it: a recording, heard on this machine "
                    '<input type="file" name="audio" accept="audio/*" capture></label>\n'
                    '<button>Hear it</button> <button type="button" class="record" hidden>Record</button>\n'
                    "</form>\n"
                )
            elif self.voice is not None and self.voice.missing:
                out.append(f'<p class="mute">To reflect by voice here: {escape(self.voice.missing)}.</p>\n')
        else:  # a reflection is a note, tier 2: this page neither takes one nor shows whether there is one
            out.append(f'<p class="mute">{escape(_reflect_elsewhere(day))}</p>\n')
        if (r is None or r.note is None) and not found.hidden:
            out.append(
                '<p class="mute">Reflect first: Sign signs the day with your reflection among the lines it'
                f" confirms, as <code>logbook day reflect {day} --sign</code> does; <code>logbook day sign"
                f" {day}</code> signs it without one.</p>\n</section>\n"
            )
            return "".join(out), records
        out.append(self._sign_html(day, found, None if r is None else r.note, keeping))
        out.append("</section>\n")
        return "".join(out), records

    def _sign_html(self, day: str, found: Closing, note: Line | None, keeping: bool = False) -> str:
        """The Sign form: with `keeping`, Keep and sign's controls first (`_keep_html`), then the
        proposals, a box each as `day reflect` numbers them (rules alone, none ticked: a guess until
        the owner accepts it), the reflection a sentence a line folded beside them, what signing
        confirms or keeps, and the button."""
        out = [
            f'<form class="sign" method="post" action="/day/{day}/sign">\n'
            f'<input type="hidden" name="reflection" value="{escape(found.named)}">\n'
            f'<input type="hidden" name="proposals" value="{escape(found.digest)}">\n'
        ]
        if keeping:  # the delegations follow the kept lines, under their own head (RFC 0043 §4.14)
            out.append(self._keep_html(day, found))
        if found.hidden:  # a reflection above the page's gate: none of its words, proposals or number
            return "".join(out) + self._sign_hidden_html(day, found, keeping)
        r = found.reflection
        assert r is not None and note is not None
        if keeping:
            out.append('<fieldset class="keep">\n<legend>Asked of you</legend>\n')
        if found.proposals:
            out.append(
                '<p class="mute">proposals, by rules alone; each is a guess until you accept it:</p>\n'
                '<ol class="proposals">\n'
            )
            for p in found.proposals:
                word, what = reflect.proposal_words(p)
                out.append(
                    f'<li><label><input type="checkbox" name="accept" value="{p.number}">'
                    f' <span><span class="kind">{escape(word)}</span> {escape(what, quote=False)}'
                    f" <small>(proposal {p.number}, line {p.sentence})</small></span></label></li>\n"
                )
            out.append("</ol>\n")
        else:
            out.append(
                '<p class="mute">no proposals: the rules read no commitment, delegation or disposition in'
                " it</p>\n"
            )
        if keeping:
            out.append("</fieldset>\n")
        sentences = "".join(f"<li>{escape(text)}</li>" for text in reflect.sentences(r.text))
        out.append(
            f'<details><summary>the reflection, a sentence a line</summary><ol class="sentences">{sentences}'
            "</ol></details>\n"
        )
        if found.earlier is None:
            said = (
                f"Sign confirms every line on the page, your reflection #{note['seq']} among them, writes"
                " the delegations you tick and puts the dispositions you tick in the signature."
            )
            button = "Sign"
        else:
            kept = found.kept or "keeps nothing from the one it supersedes"
            said = (
                f"Sign again, and the new signature {kept}; your reflection #{note['seq']} is among the"
                " lines it confirms."
            )
            button = "Sign again"
        if keeping:
            out.append(self._held_html(day))
        out.append(f'<p class="mute">{escape(said)}</p>\n')
        if keeping:
            out.append(_keep_cli_html(day))
        out.append(f'<button name="act" value="{SIGN}">{button}</button>\n</form>\n')
        return "".join(out)

    def _held_html(self, day: str) -> str:
        """Held back (RFC 0045, all except junk), in Keep and sign after the delegations: for every
        destination whose policy entry has a `mail_junk` rule and held some of the day's mail, its
        heading with no number beside it, the first-time senders (address and subject, a keep box
        each), then the other senders, one row each by address or domain with how many mails and a
        box (`held_mail.read`, through the page's gate). Only when the day held something; a policy file
        that cannot be read is said, and nothing is offered. A box ticked keeps the sender, written
        before the signature; untouched, the mail stays home. Nothing is fetched: an address is text."""
        found = held_mail.read(self.lb, day, self.tiers)
        if not found.shown:
            return ""
        out = [
            f'<fieldset class="held-mail">\n<legend>Held back</legend>\n'
            f'<input type="hidden" name="held" value="{escape(found.digest)}">\n'
        ]
        if found.problem is not None:
            out.append(f'<p class="mute">{escape(found.problem)}</p>\n</fieldset>\n')
            return "".join(out)
        out.append(
            '<p class="mute">mail your own junk rules keep home from a crossing; tick a sender to keep it,'
            " and its mail crosses from now on, this day's too. Untouched, it stays home.</p>\n"
        )
        for h in found.held:
            out.append(f"<h3>{escape(h.destination)}</h3>\n")
            if h.problem is not None:
                out.append(f'<p class="mute">{escape(h.problem)}</p>\n')
                continue
            if h.first:
                out.append('<p class="mute">writing for the first time:</p>\n<ul class="plain first">\n')
                ticked: set[str] = set()
                for f in h.first:
                    box = ""
                    if f.sender not in ticked:
                        ticked.add(f.sender)
                        value = escape(f"email:{f.sender}")
                        box = f'<input type="checkbox" name="sender" value="{value}"> keep '
                    out.append(
                        f"<li><label>{box}<span><code>{escape(f.sender)}</code>"
                        f" {escape(f.subject, quote=False)}</span></label></li>\n"
                    )
                out.append("</ul>\n")
            if h.others:
                out.append('<ul class="plain senders">\n')
                for sender in h.others:
                    kind, value = sender.ref
                    n, tick = sender.mails, escape(f"{kind}:{value}")
                    out.append(
                        f'<li><label><input type="checkbox" name="sender" value="{tick}">'
                        f" keep <span><code>{escape(value)}</code>"
                        f" <small>({n} mail{'s' if n != 1 else ''})</small></span></label></li>\n"
                    )
                out.append("</ul>\n")
        out.append("</fieldset>\n")
        return "".join(out)

    def _sign_hidden_html(self, day: str, found: Closing, keeping: bool) -> str:
        """The rest of the Sign form when the reflection it signs with is above the page's gate: what
        Sign does, in words that name, quote and count nothing of it, and the button."""
        if found.earlier is None:
            said = (
                "Sign confirms the day's lines, those this page does not show among them, and writes what"
                " you keep."
            )
            button = "Sign"
        else:
            said, button = "Sign again, and the new signature supersedes the one standing.", "Sign again"
        out = [self._held_html(day)] if keeping else []
        out.append(f'<p class="mute">{escape(said)}</p>\n')
        if keeping:
            out.append(_keep_cli_html(day))
        out.append(f'<button name="act" value="{SIGN}">{button}</button>\n</form>\n')
        return "".join(out)

    def _keep_html(self, day: str, found: Closing) -> str:
        """Keep and sign's controls (RFC 0043 §5), in the order they are written: the pencil's
        keepable sentences and links, a box each numbered as `--keep` takes them (`found.pencil`, read
        as `keep` reads it), the sentence in pencil until kept and in ink once it is, a kept decision's
        revisit day beside its box; the day in a word, one field, or the word standing; then today's
        tasks (`_tasks_html`). The hidden `draft` says which pencil the page showed."""
        pencil = found.pencil
        shown = "" if pencil is None else str(pencil["line"])
        out = [f'<input type="hidden" name="draft" value="{escape(shown)}">\n']
        items: list[str] = []
        with self.lb.index() as idx:
            now = keep.current(idx, day)
        # the pencil is superseded: nothing kept from it (no pencil at all is no newer draft, and says so)
        newer = pencil is not None and now is not None and str(now["id"]) != shown
        if pencil is not None and not newer:
            keepable: list[tuple[int, str, Mapping[str, Any]]] = [
                (int(segment["keep"]), str(segment["part"]), segment)
                for segment in pencil["segments"]
                if segment.get("keep") is not None
            ]
            keepable += [(int(link["keep"]), drafts.LINK, link) for link in pencil.get("links") or []]
            for n, part, block in sorted(keepable, key=lambda item: item[0]):
                if block.get("kept") or block.get("supported"):
                    items.append(_keep_item(day, n, part, block))
        out.append('<fieldset class="keep">\n<legend>Keep from the pencil</legend>\n')
        if items:
            out.append('<ol class="keep">\n' + "".join(items) + "</ol>\n")
        elif newer and now is not None:
            out.append(self._newer_html(day, now, pencil is not None))
        else:
            nothing = "nothing in it to keep" if pencil is not None else "no pencil on the day to keep from"
            out.append(f'<p class="mute">{nothing}</p>\n')
        out.append("</fieldset>\n")
        out.append('<fieldset class="keep">\n<legend>The day in a word</legend>\n')
        if found.word is not None:
            said = escape(str((found.word.get("payload") or {}).get("text") or ""))
            out.append(
                f'<p><span class="ink">“{said}”</span> <small class="mute">kept as'
                f" #{found.word['seq']}; a re-sign keeps it</small></p>\n"
            )
        else:
            out.append(
                '<input type="text" name="word" maxlength="60" autocomplete="off" spellcheck="true"'
                ' aria-label="the day in a word" placeholder="one word, or leave it empty">\n'
            )
        out.append("</fieldset>\n")
        out.append(self._tasks_html(day))
        return "".join(out)

    def _newer_html(self, day: str, now: Line, shown: bool) -> str:
        """In place of the keep boxes, when the day's current draft (`now`) is not the pencil the page
        shows: a newer draft exists, by its number and when it was written, with a link to it as written
        (`/line/ID`); through the page's gate, one above it is said to exist and never named or linked.
        Either way the command that keeps from it."""
        pencil = "the pencil above" if shown else "the pencil"
        command = f"<code>logbook day sign {escape(day)} --keep N,N</code> keeps from it"
        if self.tiers is not None and int(now.get("tier") or 0) not in {int(t) for t in self.tiers}:
            return (
                f'<p class="mute newer">A newer draft of {escape(day)} exists, at a tier this page does not'
                f" read, and supersedes {pencil}, so nothing is kept from it here; {command}.</p>\n"
            )
        written = escape(keep.written(self.lb, now))
        said = escape(f"draft #{int(now['seq'])}, written {written}")
        if drafts.allowed(self.lb.root).allows(now):
            link = self.link(said, f"/line/{quote(str(now['id']), safe='')}")
            why = ""
        else:  # its line's page reads it through the entry too: the link is to the row that says why
            link = self.link(said, f"/day/{day}#{PENCIL}")
            why = ", which the dream entry withholds,"
        return (
            f'<p class="mute newer">A newer draft of {escape(day)} exists, {link}{why} and supersedes'
            f" {pencil}, so nothing is kept from it here; {command}.</p>\n"
        )

    def _day_plan(self, day: str, stand_in: bool = True) -> object:
        """The task tool's plan for `day` as `show plan` reads it (tier 1 alone), beside the page on
        `logbook serve` (`_day_later`): a `Plan`, the mapping's error in a sentence, None while it is
        read (an earlier head's reading standing in, with `stand_in`), or when the page's gate holds
        no tier 1. By the head the index holds (`current`), as every reading beside the Day."""
        if not self._plan_seen():
            return None
        return self._day_later(
            ("plan", day, str(self.current().get("head"))), lambda: day_rhythm.plan_of(self.lb, day), stand_in
        )

    def _notes_seen(self) -> bool:
        """Whether the page's gate holds the tier of a note (2), and so of every reflection."""
        return self.tiers is None or notes.TIER in self.tiers

    def _plan_seen(self) -> bool:
        """Whether the page's gate holds tier 1, the plan's tier."""
        return self.tiers is None or 1 in self.tiers

    def _tasks_html(self, day: str) -> str:
        """Today's tasks answered (RFC 0043 §9): each by its title alone, no number on the page (a title
        may open or end with a name, and a number never sits beside one), with three choices, done,
        tomorrow and let go, none chosen, their field the task's id (`task-ID`); a task answered already
        says how, and offers none. Nothing but the hidden `tasks`, the tasks the page showed, when the
        record maps no tasks database or the page's gate holds no tier 1. The plan at this head alone:
        one read at an earlier head (before this close was signed) would offer a task answered since."""
        found = self._day_plan(day, stand_in=False)
        hidden = f'<input type="hidden" name="tasks" value="{escape(_tasks_digest(found))}">\n'
        if not self._plan_seen():
            return hidden
        if isinstance(found, str):
            body = f'<p class="mute">{escape(found)}</p>\n'
        elif found is None:
            body = (
                '<p class="mute">the tasks of the day are being read beside the page; reload to answer</p>\n'
            )
        elif not isinstance(found, plan_reader.Plan) or not found.mapped or not found.tasks:
            return hidden
        elif not found.tasks["rows"]:
            body = '<p class="mute">no task for the day</p>\n'
        else:
            rows = []
            for row in found.tasks["rows"]:
                title = escape(str(row.get("title") or plan_reader.UNTITLED))
                answered = row.get("answered")
                if answered:
                    said = plan_reader.ANSWERED[answered["outcome"]]
                    rows.append(
                        f'<li class="task kept"><span class="words">{title}</span>'
                        f' <small class="mute">{escape(said)}, #{answered["seq"]}</small></li>\n'
                    )
                    continue
                field = escape(f"{TASK}{row['id']}")
                choices = "".join(
                    f'<label><input type="radio" name="{field}" value="{outcome}"> {words}</label>'
                    for outcome, words in (
                        (plan_reader.DONE_TODAY, "done"),
                        (plan_reader.TOMORROW, "tomorrow"),
                        (plan_reader.LET_GO, "let go"),
                    )
                )
                rows.append(  # the title alone: the field carries the id, `keep` the number (`_numbered`)
                    f'<li class="task"><span class="words">{title}</span><span class="answers"'
                    f' role="radiogroup" aria-label="{title}">{choices}</span></li>\n'
                )
            body = '<ol class="keep">\n' + "".join(rows) + "</ol>\n"
        return f'{hidden}<fieldset class="keep">\n<legend>The tasks of the day</legend>\n{body}</fieldset>\n'

    def _dream_html(self, day: str) -> str:
        """Today's evening, before the close: *Dream the day so far* (`_dream`), only when the owner's
        `dream` entry stands; else the one sentence that says how to allow it, and no button, since
        nothing of the day is sent without the entry."""
        name = policy.POLICY_FILE.as_posix()
        try:
            entry = policy.dream_today(self.lb.root)
        except policy.PolicyError as e:
            return f'<p class="mute dream">{escape(str(e))}</p>\n'
        if entry is None:
            return (
                f'<p class="mute dream">No <code>"dream"</code> entry in <code>{name}</code>, so nothing of'
                " the day is sent to a model: add"
                ' <code>"dream": {"max_tier": 2, "until": "YYYY-MM-DD"}</code>'
                f" to dream the day so far here, as <code>logbook dream day {day} --evening</code>"
                " does.</p>\n"
            )
        above = self._dream_above(entry)
        if above is not None:
            return f'<p class="mute dream">{escape(above)}</p>\n'
        if entry.expired:
            until = entry.until.isoformat() if entry.until is not None else "its until"
            return (
                f'<p class="mute dream">The <code>"dream"</code> entry expired on {until}, so nothing of'
                f" the day is sent: give it a new <code>until</code> in <code>{name}</code> to dream the"
                " day so far here.</p>\n"
            )
        to = f"the model {escape(entry.model)}" if entry.model else "the model your endpoint names"
        return (
            f'<form class="dream" method="post" action="/day/{day}/reflect">\n'
            f'<button name="act" value="{DREAM}">Dream the day so far</button>\n'
            f'<p class="mute">Sends today so far, up to tier {entry.max_tier}, to {to}, as <code>logbook'
            f" dream day {day} --evening</code> does; its draft comes back in pencil above, and nothing"
            " of it is kept until you keep it.</p>\n</form>\n"
        )

    def _dream_above(self, entry: policy.Ceiling | None) -> str | None:
        """Why the page offers no dream when its gate is below what the `dream` entry lets the dream
        read: the draft would rest on lines the page never shows, so it would never be shown here, nor
        kept from; None when the gate holds every tier up to the entry's `max_tier`, or no entry."""
        if entry is None or self.tiers is None or set(range(1, entry.max_tier + 1)) <= set(self.tiers):
            return None
        gate = sorted({int(t) for t in self.tiers})
        reads = f"tier{'s' if len(gate) != 1 else ''} {', '.join(map(str, gate))}"
        return (
            f"The dream reads the day up to tier {entry.max_tier} and this page reads {reads} alone, so"
            " it would never show the draft written; `logbook serve` reads every tier"
        )

    def _day_marks(self, day: str) -> DayMarks:
        """What the Day page reads of the day's lines besides the Day, through the gate `tiers`: the
        stars standing on them, a photo's `memory` keeper among them, by the line each marks, each
        beside a line the page reads and never a model's draft (`stars.shown`); the day's photos
        standing, id → name; and the day's lines standing, by id (a row's link to its line, the
        Drive folds, the photos' pixels)."""
        with self.lb.index() as idx:
            lines = reading.crossing(idx.day(day), self.tiers)
            retracted = retractions(idx.retractions())
        marks = [line for line in lines if line.get("kind") in (stars.KIND, keepers.KIND)]
        photos = {
            str(line["id"]): stars.title(line)
            for line in lines
            if line.get("kind") == stars.PHOTO and str(line["id"]) not in retracted
        }
        by_id = {str(line["id"]): line for line in lines}
        standing = {id_: line for id_, line in by_id.items() if id_ not in retracted}
        # a preview is at its photo's `at` and tier (RFC 0049), so it is among the day's lines this
        # gate let through whenever its photo is
        shown = previews.by_photo(lines, {i: by_id[i] for i in photos}, retracted)
        return DayMarks(stars.shown(stars.standing(marks, retracted), by_id), photos, standing, {}, shown)

    def _unseen(self, day: str, data: Mapping[str, Any]) -> bool:
        """Whether the Day says no device saw it (`NO_DEVICE_WITH`): a served day that has begun and
        holds no line at all, under the page's gate: the night the phones were off."""
        if self.static or data["sources"]:
            return False
        try:
            return date.fromisoformat(day) <= day_start.of(self.lb.meta).today(self.now())
        except day_start.DayStartError:
            return False

    def _raw(self, marks: DayMarks) -> Callable[[Sequence[str]], str]:
        """The link of a row that is a line to the line as written (`/line/ID`), `#SEQ`: the first of
        `ids` the page reads. Nothing on a static page, which has no such page. Each link is made once
        a page: a message is linked under its row and again in "Everything this day held"."""
        made: dict[str, str] = {}

        def raw(ids: Sequence[str]) -> str:
            line = next((marks.lines[i] for i in ids if i in marks.lines), None)
            if line is None:
                return ""
            id_ = str(line["id"])
            if id_ in made:
                return made[id_]
            href = self.href(f"/line/{quote(id_, safe='')}")
            seq = int(line["seq"])
            link = (
                ""
                if href is None
                else f' <a class="raw" href="{escape(href)}" title="the line as written">#{seq}</a>'
            )
            made[id_] = link
            return link

        return raw

    def _thumbnail(self, line_id: str, marks: DayMarks) -> str | None:
        """The `<img>` of a photo whose pixels the store holds and a browser draws (`day_photos.stored`),
        from the server's own `/photo/ID`; None for any other, and always on a static page."""
        line = marks.lines.get(line_id)
        if line is None or self.static:
            return None
        if line_id not in marks.drawn:  # once a render: a sealed photo is opened to be judged
            marks.drawn[line_id] = day_photos.stored(self.lb, line, marks.previews) is not None
        if not marks.drawn[line_id]:
            return None
        href = self.href(f"/photo/{quote(line_id, safe='')}")
        if href is None:
            return None
        name = escape(marks.photos.get(line_id) or "a photo")
        return f'<img src="{escape(href)}" alt="{name}" loading="lazy">'

    def _strip(self, day: str, marks: DayMarks, expanded: bool) -> Callable[[Sequence[str]], str]:
        """A row's photos as a strip under it, starred first (RFC 0041): a thumbnail for each the store
        holds, the starred ones it does not by name, and the rest counted, never a broken image. Its
        star on each, and its link to its line. Nothing on a static page, whose rows name the photos."""
        star = self._toggle(day, marks.starred, expanded)
        raw = self._raw(marks)

        def strip(ids: Sequence[str]) -> str:
            ids = day_photos.starred_first([i for i in ids if i in marks.photos], marks.starred)
            if self.static or not ids:
                return ""
            items, missing, undrawn = [], 0, 0
            for id_ in ids:
                image = self._thumbnail(id_, marks)
                if image is None:
                    if day_photos.undrawn(self.lb, marks.lines[id_]):
                        undrawn += 1
                    else:
                        missing += 1
                    if id_ not in marks.starred:
                        continue
                    image = f'<span class="name">{escape(marks.photos[id_])}</span>'
                items.append(f'<li id="{_row_id(id_)}-strip">{image}{star([id_], False)}{raw([id_])}</li>')
            if missing:
                items.append(f'<li class="mute">{_plural(missing, "photo")} not on this machine</li>')
            if undrawn:
                items.append(
                    f'<li class="mute">{_plural(undrawn, "iPhone photo")} (HEIC) not drawn here</li>'
                )
            return f'\n<ul class="strip" aria-label="the photos">{"".join(items)}</ul>'

        return strip

    def _photo_review_html(self, day: str, marks: DayMarks) -> str:
        """The photo review at the foot of the Day: the day's photos with no star standing that the
        owner has not passed over (`day_photos.passed`), a thumbnail each when the store holds it,
        else the name; for each, Star (`stars.star`, a `memory` keeper) and Not a keeper (`PASS`,
        `day_photos.pass_over`, no line), both posting to `STAR_PATH`, so another command writing is
        the Library's one answer (`_busy`). Nothing on a day with no photo left to review."""
        passed = day_photos.passed(self.lb.root)
        waiting = [i for i in marks.photos if i not in marks.starred and i not in passed]
        if not waiting:
            return ""
        out = [
            f'<section class="review">\n<h2 id="{PHOTOS}">Photo review</h2>\n'
            f'<p class="mute">{_plural(len(waiting), "photo")} of the day not starred: Star makes one the'
            " day's hero and the Volume's pick; Not a keeper stops asking, and writes no line.</p>\n"
            '<ul class="review">\n'
        ]
        for id_ in waiting:
            image = self._thumbnail(id_, marks) or f'<span class="name">{escape(marks.photos[id_])}</span>'
            fields = (
                f'<input type="hidden" name="day" value="{day}">'
                f'<input type="hidden" name="line" value="{escape(id_)}">'
                f'<input type="hidden" name="from" value="{PHOTOS}">'
            )
            out.append(
                f"<li>{image}"
                f'<form class="keep" method="post" action="{STAR_PATH}">{fields}'
                '<button name="act" value="star">Star</button></form>'
                f'<form class="keep" method="post" action="{STAR_PATH}">{fields}'
                f'<button name="act" value="{PASS}">Not a keeper</button></form></li>\n'
            )
        out.append("</ul>\n</section>\n")
        return "".join(out)

    def _week_html(self, day: str, expanded: bool) -> str:
        """The week a day is in (`dream week`, RFC 0036 unit `week`): on its Sunday, its last day, the
        standing draft folded under its head, or the row that says the `dream` entry withholds it; on
        the six days before, a line linking to it. Through the gate `tiers`, as every draft on the
        page (`drafts.for_unit`): a draft above it is not there, so neither is the link. Nothing for a
        week with no draft."""
        week, monday, sunday = week_paper.parse_week(week_paper.week_of(day))
        with self.lb.index() as idx:
            retracted = frozenset(retractions(idx.retractions()))
            found = drafts.by_unit(idx.by_kind(drafts.KIND), retracted, drafts.UNIT_WEEK).get(week, [])
            if not found:
                return ""
            on_week = {
                str(line["id"])
                for d in day_range(monday, sunday)
                for line in idx.day(d)
                if str(line["id"]) not in retracted
            }
            people = drafts.people_of(idx)
        draft, withheld = drafts.for_unit(
            found, on_week, self.tiers, drafts.allowed(self.lb.root), drafts.NOT_ON_WEEK, people=people
        )
        if draft is None and withheld is None:
            return ""
        if day != sunday:
            href = self.href(f"/day/{sunday}")  # a static site maps the page, not its anchor
            said = escape(f"on its Sunday, {sunday}")
            link = said if href is None else f'<a href="{escape(href)}#{WEEK}">{said}</a>'
            return f'<p class="mute week">The week {escape(week)} has a draft: {link}.</p>\n'
        out = [f'<h2 id="{WEEK}">The week {escape(week)}</h2>\n']
        if page := week_page.link_html(self, day):
            out.append(f'<p class="mute">{page}: its ribbons, goals and proposal</p>\n')
        if draft is not None:
            href = self.href(f"/line/{quote(str(draft['line']), safe='')}")
            if href is not None:
                out.append(f'<p class="mute"><a href="{escape(href)}">the draft as written</a></p>\n')
            folded = _draft_folded(draft)
            out.append(folded.replace("<details", "<details open", 1) if expanded else folded)
            rows = list(drafts.extra_rows(draft, ""))
            if rows:
                out.append(
                    '<ul class="plain week">' + "".join(f"<li>{escape(r)}</li>" for r in rows) + "</ul>\n"
                )
        if withheld is not None:
            out.append(_withheld_html(withheld, heading=False))
        return "".join(out)

    def _toggle(self, day: str, starred: Mapping[str, stars.Star], expanded: bool) -> Toggle:
        """The star of a row whose lines are `ids`: a form that posts to `STAR_PATH`, ★ to unstar
        the line starred among them, else ☆ to star the first; a keeper's row (`only_on`) carries
        one only while it is a star. A static page shows ★ alone, and nothing for a line unstarred."""
        by_mark = {s.star: s for s in starred.values()}

        def toggle(ids: Sequence[str], only_on: bool) -> str:
            ids = [i for i in ids if i]
            on = next((starred.get(i) or by_mark.get(i) for i in ids if i in starred or i in by_mark), None)
            if not ids or (on is None and only_on):
                return ""
            said = f"starred: {on.note}" if on is not None and on.note else "starred"
            if self.static:
                return f' <span class="star on" title="{escape(said)}">{stars.SYMBOL}</span>' if on else ""
            target = on.line if on is not None else ids[0]
            act, symbol = ("unstar", stars.SYMBOL) if on is not None else ("star", "☆")
            title = f"{said}; unstar" if on is not None else "star this line"
            return (
                f'<form class="star" method="post" action="{STAR_PATH}">'
                f'<input type="hidden" name="day" value="{day}">'
                f'<input type="hidden" name="line" value="{escape(target)}">'
                + ('<input type="hidden" name="open" value="1">' if expanded else "")
                + f'<button name="act" value="{act}" aria-pressed="{"true" if on else "false"}"'
                f' title="{escape(title)}">{symbol}</button></form>'
            )

        return toggle

    def _with_form(self, day: str) -> str:
        """The "with…" field: names completed from the canonical people (a `datalist`, no script),
        a clock when the owner knows it, posting to `WITH_PATH`. Through the gate `tiers`, only the names
        the resolution lines at those tiers give (`resolve.at_tiers`, as the exports read them, #422): a
        page at tier 1 completes no name only a tier-2 line gives."""
        known = {p.name for p in people.directory(self.lb).known.values()}
        if self.tiers is not None:
            with self.lb.index() as idx:
                lines = [*idx.retractions(), *idx.resolutions()]
            labels, _identities = resolve.at_tiers(lines, self.tiers)
            known &= set(labels.values())
        options = "".join(f'<option value="{escape(name)}">' for name in sorted(known, key=str.casefold))
        return (
            f'<form class="with" method="post" action="{WITH_PATH}">'
            f'<input type="hidden" name="day" value="{day}">'
            '<input type="text" name="names" list="people" placeholder="with…" autocomplete="off"'
            ' aria-label="who was there: a name, or several with commas">'
            '<input type="time" name="at" aria-label="the clock, if you know it">'
            f'<button>add</button></form><datalist id="people">{options}</datalist>'
        )

    def _name_this(self, entry: Mapping[str, Any]) -> str:
        """The "name this place" link of a stay printed as coordinates: the Places page at its
        cluster (`/places?at=lat,lon`). Nothing for a named stay, a move, or a stay with no fix."""
        if entry["kind"] not in (stays.STAY, stays.STOP) or entry.get("place") or entry.get("lat") is None:
            return ""
        at = f"{entry['lat']:.4f},{entry['lon']:.4f}"
        return f' <a class="name" href="/places?at={at}">name this place</a>'

    # -- /days ----------------------------------------------------------------------------------------------

    def page_days(self, first: str | None, last: str | None) -> str:
        whole = self._whole()
        if whole is None:
            return self.document("days", "<h1>Days</h1>\n<p>no days: the record has no lines</p>\n")
        if last is None:
            last = whole[1] if first is None else _clip(first, WINDOW_DAYS - 1, whole)
        else:
            last = parse_day(last).isoformat()
        first = _clip(last, -(WINDOW_DAYS - 1), whole) if first is None else parse_day(first).isoformat()
        rows: list[list[Cell]] = []
        ids: list[str] = []
        for r in days_reader.read(self.lb, first, last, self.airports, tiers=self.tiers):
            people = ", ".join(r["people"]["names"])
            ids.append(str(r["day"]))
            rows.append(
                [
                    (self.link(str(r["day"]), f"/day/{r['day']}"), "day"),
                    escape(r["weekday"][:3]),
                    escape(days_reader.night_text(r)),
                    (escape(days_reader.km_text(r["moved_m"])), "num"),
                    escape(", ".join(days_reader.flight_text(f) for f in r["flights"])),
                    escape(days_reader.stays_text(r["stays"]) if r["sources"] else "nothing logged"),
                    escape(day_reader.health_text(r["health"]) if r["health"] is not None else ""),
                    escape(", ".join(r["gaps"])),
                    escape(people),  # last, as on Trips: a figure of the day never touches a name
                ]
            )
        span = (date.fromisoformat(last) - date.fromisoformat(first)).days + 1
        earlier = (
            (date.fromisoformat(first) - timedelta(days=span)).isoformat(),
            (date.fromisoformat(first) - timedelta(days=1)).isoformat(),
        )
        later = (
            (date.fromisoformat(last) + timedelta(days=1)).isoformat(),
            (date.fromisoformat(last) + timedelta(days=span)).isoformat(),
        )
        body = f"<h1>Days <small>{first} {EN_DASH} {last}</small></h1>\n"
        if not self.static:
            body += (
                f'<form class="window" action="/days" method="get">'
                f'<label>from <input type="date" name="from" value="{first}"></label> '
                f'<label>to <input type="date" name="to" value="{last}"></label> '
                f"<button>show</button></form>\n"
                f'<p class="pager"><a href="/days?from={earlier[0]}&amp;to={earlier[1]}">← earlier</a>{DOT}'
                f'<a href="/days?from={later[0]}&amp;to={later[1]}">later →</a>{DOT}'
                f"the record runs {whole[0]} {EN_DASH} {whole[1]}</p>\n"
            )
        body += _table(
            ["day", "", "night", ("moved", "num"), "flights", "stays", "health", "gaps", "with"],
            rows,
            ids if self.static else None,
        )
        body += self._starred(first, last)
        return self.document(f"days {first} {EN_DASH} {last}", body)

    def _starred(self, first: str, last: str) -> str:
        """The window's stars (RFC 0041), a photo's among them, in the order of the lines they mark:
        the day and clock, the kind, what the line is called, linked to its row, and the note."""
        found = stars.listed(self.lb, first, last, self.tiers)
        if not found:
            return ""
        tz = self.tz
        out = ["<h2>Starred</h2>\n", '<ul class="starred">\n']
        for s in found:
            note = f"{DOT}{escape(s['note'])}" if s["note"] else ""
            out.append(
                f'<li><span class="clock">{escape(s["day"])} {_instant(s["at"]).astimezone(tz):%H:%M}</span> '
                f'<span class="kind">{escape(s["kind"])}</span> {stars.SYMBOL} '
                f"{self.link(escape(s['title']), f'/day/{s["day"]}#{_row_id(s["line"])}')}{note}</li>\n"
            )
        out.append("</ul>\n")
        return "".join(out)

    # -- /trips ---------------------------------------------------------------------------------------------

    def page_trips(self, year: str | None) -> str:
        whole = self._whole()
        if whole is None:
            return self.document("trips", "<h1>Trips</h1>\n<p>no trips: the record has no days</p>\n")
        year = year or whole[1][:4]
        if not YEAR.fullmatch(year):
            raise ValueError(f"not a year (YYYY): {year!r}")
        years = range(int(whole[0][:4]), int(whole[1][:4]) + 1)
        links = DOT.join(
            f"<b>{y}</b>" if str(y) == year else self.link(str(y), f"/trips?year={y}") for y in years
        )
        parts = [f"<h1>Trips <small>{year}</small></h1>\n", f'<p class="pager">{links}</p>\n']
        first, last = max(f"{year}-01-01", whole[0]), min(f"{year}-12-31", whole[1])
        if last < first:
            parts.append(f"<p>no days in {year}: the record runs {whole[0]} {EN_DASH} {whole[1]}</p>\n")
            return self.document(f"trips {year}", "".join(parts))
        rd = self.shared(  # the door and its year's page are one reading
            ("trips", first, last),
            lambda: reading.read(self.lb, first, last, self.airports, self.tiers, TRIP_KINDS),
        )
        self.reads(first, (date.fromisoformat(last) + timedelta(days=SPILL_DAYS)).isoformat())
        found, warning = trips.trips(rd)
        if warning:
            parts.append(f"<p>{escape(warning)}</p>\n")
        elif not found:
            parts.append(f"<p>no trips {first} {EN_DASH} {last}</p>\n")
        else:
            parts.append(
                _table(
                    ["days", "nights", "route", "flights", "places", "with"],
                    [self.trip_row(t, rd) for t in found],
                )
            )
        return self.document(f"trips {year}", "".join(parts))

    def trip_row(self, trip: trips.Trip, rd: reading.Reading) -> list[Cell]:
        """One row of the trips table; the dates link the trip's days (`/days?from=&to=`, which a
        static site maps to the trip's own page)."""
        dates = self.link(f"{trip.start} {EN_DASH} {trip.end}", f"/days?from={trip.start}&to={trip.until}")
        return _trip_row(trip, rd, dates)

    # -- /places, /assets, /gaps ----------------------------------------------------------------------------

    def page_places(self, page: str = "1", at: str | None = None, person: str | None = None) -> str:
        """The Places door (`door_places.door`, RFC 0047 §4.4): the globe, what comes next, your
        places; `at=YYYY` turns the globe to that year, `person=ID` (People's link) to the places
        shared. Under it the register, the named places (name, nights, last visit: from the observed
        places), folded, then "Name this place": the
        review queue in the CLI's order, `PAGE_SIZE` a page, each cluster with a dot on a plain
        canvas, its counts, its evidence folded, and a form; all of it in the doors' frame
        (`door_places.page`). A static site gets the door and the register alone. `at=lat,lon` (the
        Day's link) is a redirect to the page the nearest cluster is on, at that cluster, or this page
        with a note when there is none."""
        if not page.isdigit() or int(page) < 1:
            raise ValueError(f"page must be a number from 1, not {page!r}")
        year = at if at is not None and YEAR.fullmatch(at) else None
        at = None if year is not None else at
        with self._review_lock:  # requests that arrive together wait for one build of the table
            report = places_review.read(self.lb)
        tz = report.tz
        note = ""
        if at is not None:
            lat, lon = places.parse_stay_id(at)
            near = [
                (m, p)
                for p in report.proposals
                if (m := places.distance_m(lat, lon, p.lat, p.lon)) <= places_review.MATCH_M
            ]
            if near:
                p = min(near, key=lambda pair: pair[0])[1]
                on = (report.proposals.index(p) // PAGE_SIZE) + 1
                raise Redirect(f"/places?page={on}#{p.id}")
            note = f"no place to name at {lat:.4f},{lon:.4f}: it is named or rejected, or it was never a stay"
        body = door_places.door(self, year, person)
        if note:
            body += f'<p class="mute">{escape(note)}</p>\n'
        body += '<section class="places-queue">\n'
        body += f'<details class="register"><summary>The register: {escape(places.PLACES_FILE)}</summary>\n'
        body += self._named_places(report) + "</details>\n"
        if self.static:
            return door_places.page(self, body)
        total = len(report.proposals)
        pages = max(1, math.ceil(total / PAGE_SIZE))
        n = min(int(page), pages)
        first = (n - 1) * PAGE_SIZE
        shown = report.proposals[first : first + PAGE_SIZE]
        body += f"<h2>Name this place <small>{escape(places_review.head(report))}</small></h2>\n"
        if not report.observed:
            body += "<p>no places observed: the record has no stays yet</p>\n"
            return door_places.page(self, body)
        if not shown:
            body += "<p>nothing to review: every place you return to is named</p>\n"
            return door_places.page(self, body)
        body += (
            '<p class="mute">The places you return to that have no name yet, by nights then hours, each'
            " with what the record already says about it. Name writes the field into places.json and the"
            " naming into the record, as <code>setup places review</code> does; Not a place keeps the"
            " spot out of the queue; Skip moves on. Keys: Enter names, n is not a place, Space skips.</p>\n"
        )
        body += f'<ol class="queue" start="{first + 1}">\n'
        for k, p in enumerate(shown):
            following = shown[k + 1 : k + 2]
            skip = (
                f"/places?page={n}#{following[0].id}"
                if following
                else (f"/places?page={n + 1}" if n < pages else "")
            )
            body += self._cluster_html(p, tz, n, skip)
        body += "</ol>\n"
        last = first + len(shown)
        pager = [f"{first + 1}{EN_DASH}{last} of {total}"]
        if n > 1:
            pager.insert(0, f'<a href="/places?page={n - 1}">← earlier</a>')
        if n < pages:
            pager.append(f'<a href="/places?page={n + 1}">more →</a>')
        body += f'<p class="pager">{DOT.join(pager)}</p>\n'
        return door_places.page(self, body, PLACES_SCRIPT)

    def _named_places(self, report: places_review.Report) -> str:
        found = report.places
        if not found:
            return (
                f"<p>no places ({escape(places.PLACES_FILE)}) yet: name one below, or"
                " `logbook setup places add`</p>\n"
            )
        nights: dict[str, int] = {}
        last: dict[str, str] = {}
        for o in report.observed:
            if o.place is None:
                continue
            nights[o.place] = nights.get(o.place, 0) + o.nights
            last[o.place] = max(last.get(o.place, ""), o.last)
        days = day_start.of(self.lb.meta)  # the last visit's day, by the record's own boundary
        rows: list[list[Cell]] = []
        for p in sorted(found, key=lambda p: (-nights.get(p.name, 0), p.name.casefold())):
            rows.append(
                [
                    escape(p.name),
                    _num(nights.get(p.name, 0)),
                    escape(days.day_of(last[p.name])) if p.name in last else "",
                    escape(p.kind),
                    (f"{p.lat:.4f},{p.lon:.4f}", "num"),
                    (escape(_number(p.radius_m)) + " m", "num"),
                    escape(", ".join(p.tags)),
                    escape(p.country or ""),
                ]
            )
        return _table(
            [
                "name",
                ("nights", "num"),
                "last visit",
                "kind",
                ("position", "num"),
                ("radius", "num"),
                "tags",
                "country",
            ],
            rows,
        )

    def _cluster_html(self, p: places_review.Proposal, tz: ZoneInfo, page: int, skip: str) -> str:
        """One cluster of the queue: the canvas, the facts (`places_review.summary`), the evidence
        folded (three lines, the rest behind a toggle), and the form."""
        lines = [places_review.group_text(g) for g in places_review.groups(p.observed.names)]
        out = [
            f'<li class="cluster" id="{escape(p.id)}">\n{_spot_svg(p)}\n',
            f'<p class="facts"><b>{p.number}.</b> {escape(places_review.summary(p, tz), quote=False)}</p>\n',
        ]
        if not lines:
            out.append('<ul class="evidence"><li>no source names it</li></ul>\n')
        else:
            out.append(_folded([escape(line, quote=False) for line in lines]))
        out.append(
            f'<form class="name" method="post" action="{REVIEW_PATH}">'
            f'<input type="hidden" name="id" value="{escape(p.id)}">'
            f'<input type="hidden" name="page" value="{page}">'
            f'<input type="text" name="name" value="{escape(p.name or "")}" placeholder="what you call it"'
            f' aria-label="name" autocomplete="off">'
            '<button name="act" value="name">Name</button>'
        )
        if skip:
            out.append(f'<a class="skip" href="{escape(skip)}">Skip</a>')
        out.append('<button name="act" value="reject">Not a place</button></form>\n</li>\n')
        return "".join(out)

    # -- /journeys ------------------------------------------------------------------------------------------

    def page_journeys(self, year: str | None) -> str:
        """The journeys that began in the year (default the record's last), the latest first, each
        a row: its name or dates linking its page, the bounds, the nights away, the places, the
        canonical people, the photos, the draft folded, and the evidence folded."""
        located = reading.record_days(self.lb, "location", self.tiers)
        this = year or (located[1][:4] if located is not None else None)  # the door is its year's page
        shelf = self.shared(
            ("journeys", this), lambda: journeys.shelf(self.lb, this, self.airports, self.tiers)
        )
        if shelf.reads is not None:  # its days, and a draft of any day may name one of its journeys
            self.reads(*shelf.reads, kinds=(drafts.KIND,))
        if shelf.year is None:
            return self.document("journeys", f"<h1>Journeys</h1>\n<p>{escape(shelf.warning or '')}</p>\n")
        links = DOT.join(
            f"<b>{y}</b>" if y == shelf.year else self.link(y, f"/journeys?year={y}") for y in shelf.years
        )
        parts = [f"<h1>Journeys <small>{shelf.year}</small></h1>\n", f'<p class="pager">{links}</p>\n']
        if journey_photos.offered(self):  # for a trip the record runs together with the next
            parts.append(f"<p>{self.link('Photos of any days', journey_photos.OF)}</p>\n")
        if shelf.warning:
            parts.append(f"<p>{escape(shelf.warning)}</p>\n")
        elif not shelf.journeys:
            parts.append(f"<p>no journeys began in {shelf.year}: every night was at home</p>\n")
        else:
            parts.append(
                '<p class="mute">The runs of nights away from home that began in this year, the latest'
                " first: derived from the nights every time, never written; a name is yours, written as"
                " a note on the journey's page or with <code>logbook add --trip</code>.</p>\n"
            )
            parts.append('<ol class="shelf">\n')
            parts.extend(self._journey_row(j) for j in shelf.journeys)
            parts.append("</ol>\n")
        return self.document(f"journeys {shelf.year}", "".join(parts))

    def _journey_row(self, j: journeys.Journey) -> str:
        t = j.trip
        dates = f"{t.start} {EN_DASH} {t.end}"
        title = escape(j.name.text) if j.name else _dates(dates)
        head = self.link(f"<b>{title}</b>", f"/journeys/{t.start}/{t.end}")
        facts = [journeys.nights_text(j.to_json()), f"home {t.until}"]
        if t.route:
            facts.append(f" {ARROW} ".join(trips.route_names(t.route)))
        facts.append(_plural(len(j.photos), "photo"))
        with_ = self._people_links(j.people, j.unplaced)
        out = [
            f'<li id="{escape(t.id.replace(":", "-"))}">\n<p class="head">{head}'
            + (f' <span class="mute">{_dates(dates)}</span>' if j.name else "")
            + "</p>\n",
            f'<p class="facts">{escape(DOT.join(facts))}</p>\n',
        ]
        if t.places:
            out.append(f'<p class="facts">places {escape(", ".join(t.places))}</p>\n')
        if with_:
            out.append(f'<p class="facts">with {with_}</p>\n')
        if j.draft is not None:
            out.append(_draft_folded(j.draft))
        if j.draft_withheld is not None:  # the policy no longer allows it: the row, never the text
            out.append(_withheld_html(j.draft_withheld, heading=False))
        out.append(self._evidence(self._journey_evidence(j)))
        out.append("</li>\n")
        return "".join(out)

    def _journey_evidence(self, j: journeys.Journey) -> list[Evidence]:
        """Where a journey row comes from: each run of nights at one place with the lines of its
        stays, the flights, each person with the lines that put them there, the photos, the name."""
        items: list[Evidence] = []
        runs: list[list[dict[str, Any]]] = []
        for night in j.nights_of:
            if runs and night["where"] == runs[-1][-1]["where"]:
                runs[-1].append(night)
            else:
                runs.append([night])
        for run, where in zip(runs, trips.route_names([r[0]["where"] for r in runs]), strict=True):
            first, last = run[0]["day"], run[-1]["day"]
            span = first if first == last else f"{first} {EN_DASH} {last}"
            lines = list(dict.fromkeys(i for n in run for i in n["lines"]))
            items.append((f"{_plural(len(run), 'night')} {span} {where}", lines, first))
        for f in j.trip.flights:
            name = f"{f['carrier']} {f['number']} " if f.get("number") else ""
            items.append((f"flight {name}{f['from']} {ARROW} {f['to']}", list(f["lines"]), str(f["date"])))
        for p in j.people:
            items.append((f"with {p['name']}", p["lines"], None))
        if j.photos:
            items.append((_plural(len(j.photos), "photo"), j.photos, None))
        if j.name is not None:
            items.append((f"named {j.name.text}", [j.name.line], None))
        return items

    def _people_links(self, found: Sequence[Mapping[str, Any]], unplaced: int = 0) -> str:
        """The canonical people, each a link to their page; the ones no line names counted, a link
        to the review queue."""
        names = [self.link(escape(str(p["name"])), _person_path(str(p["id"]))) for p in found]
        if unplaced:
            names.append(self.link(f"{unplaced} not placed", "/people#review"))
        return ", ".join(names)

    def page_journey(self, start: str, end: str) -> str:
        """One journey: its name (and the form that names it), its draft folded, its stays as dots
        on a plain canvas and one row each, its days one row each linking the Day, the promises
        made on it, its people and photos; every row with its evidence folded."""
        try:
            data = journeys.read(self.lb, f"trip:{start}:{end}", self.airports, self.tiers)
        except stays.SettingsError:
            raise
        except ValueError as e:
            raise NotFound(f"no journey at /journeys/{start}/{end}: {e}") from e
        row = data["journey"]
        named = row["name"]
        dates = f"{data['start']} {EN_DASH} {data['end']}"
        title = f"{escape(named['text'])} <small>{_dates(dates)}</small>" if named else _dates(dates)
        year = data["start"][:4]
        parts = [
            f"<h1>{title}</h1>\n",
            f'<p class="mute">{escape(trip_page.head_text(data))}{DOT}'
            f"{_plural(row['photos']['count'], 'photo')}</p>\n",
            f'<p class="pager">{self.link(f"← journeys of {year}", f"/journeys?year={year}")}{DOT}'
            f"{self.link('its days', f'/days?from={data["start"]}&to={data["until"]}')}"
            f"{DOT}{self.link('relive it', f'/journeys/{start}/{end}/relive')}</p>\n",
        ]
        if not self.static:
            parts.append(
                f'<form class="name" method="post" action="{NAME_PATH}">'
                f'<input type="hidden" name="id" value="{escape(data["id"])}">'
                f'<input type="text" name="name" value="{escape(named["text"] if named else "")}"'
                ' placeholder="what you call it" aria-label="name this journey" autocomplete="off">'
                "<button>Name this journey</button></form>\n"
            )
        if named:
            parts.append(self._evidence([("named", [named["line"]], None)], "the name"))
        parts.append(journey_sign.line(self, data["id"], str(data["until"])))
        parts.append(journey_photos.link(self, start, end, str(data["until"])))
        if row["draft"] is not None:
            parts.append(_draft_folded(row["draft"]))
        if row["draft_withheld"] is not None:  # the policy no longer allows it: the row, never the text
            parts.append(_withheld_html(row["draft_withheld"], heading=False))
        parts.append("<h2>Stays</h2>\n")
        parts.append(_stays_svg(data["route"]))
        parts.append('<ol class="shelf">\n')
        for s, name in zip(data["route"], trip_page.route_names(data["route"]), strict=True):
            span = s["first"] if s["first"] == s["last"] else f"{s['first']} {EN_DASH} {s['last']}"
            what = f"{s['n']}. {span}{DOT}{_plural(s['nights'], 'night')}{DOT}{trip_page.stay_text(s, name)}"
            evidence = [(f"stay {s['stay']}", s["lines"], s["first"])] if s["stay"] else []
            parts.append(f"<li><p>{escape(what)}</p>\n{self._evidence(evidence)}</li>\n")
        parts.append("</ol>\n")
        parts.append('<h2>Days</h2>\n<ol class="shelf">\n')
        for r in data["days"]:
            day = str(r["day"])
            parts.append(
                f'<li><p class="head">{self.link(day, f"/day/{day}")} <span class="mute">'
                f"{escape(r['weekday'][:3])}</span> {escape(days_reader.night_text(r))}</p>\n"
                f'<p class="facts">{escape(DOT.join(days_reader.parts(r)))}</p>\n'
                f"{self._evidence(self._day_evidence(r))}</li>\n"
            )
        parts.append("</ol>\n")
        parts.append("<h2>Promises made on it</h2>\n")
        if data["promises"]:
            parts.append('<ol class="shelf">\n')
            parts.extend(self._promise_row(p) for p in data["promises"])
            parts.append("</ol>\n")
        else:
            parts.append('<p class="mute">none: no sentence on its days reads like one</p>\n')
        parts.append("<h2>People</h2>\n")
        confirmed = [p for p in data["people"]["confirmed"] if p["id"]]
        if confirmed:
            parts.append('<ol class="shelf">\n')
            for p in confirmed:
                parts.append(
                    f"<li><p>{self.link(escape(p['name']), _person_path(p['id']))}"
                    f' <span class="mute">{escape(", ".join(p["sources"]))}</span></p>\n'
                    f"{self._evidence([(f'with {p["name"]}', p['lines'], None)])}</li>\n"
                )
            parts.append("</ol>\n")
        else:
            parts.append('<p class="mute">nobody the record names was confirmed on it</p>\n')
        unplaced = row["unplaced"]
        if unplaced:
            parts.append(
                f'<p class="mute">and {self.link(f"{unplaced} not placed", "/people#review")}: seen,'
                " named by no line of the record</p>\n"
            )
        if row["photos"]["count"]:
            parts.append(f"<h2>Photos</h2>\n<p>{_plural(row['photos']['count'], 'photo')} on its days</p>\n")
            parts.append(self._evidence([("photos", row["photos"]["lines"], None)]))
        return self.document(named["text"] if named else f"journey {dates}", "".join(parts))

    def page_journey_sign(self, start: str, end: str, unready: bool) -> str:
        """`/journeys/FIRST/LAST/sign`: the journey's days as signing would leave them, and the one button
        that signs them (`journey_sign`)."""
        try:
            return journey_sign.page(self, start, end, unready)
        except sign_run.RunError as e:
            raise NotFound(f"no journey to sign at /journeys/{start}/{end}: {e}") from e

    def page_journey_photos(self, start: str, end: str, params: Mapping[str, str]) -> str:
        """`/journeys/FIRST/LAST/photos`: the photos of a journey, or of any stretch of days, chosen and
        told (`journey_photos`)."""
        try:
            return journey_photos.page(self, start, end, params)
        except journey_photos.ReviewError as e:
            raise NotFound(f"no photo review at /journeys/{start}/{end}/photos: {e}") from e

    def _journey_photos_twin(self, start: str, end: str, params: Mapping[str, str]) -> Response:
        """The photo review as JSON (`photos.json`), for an agent of the owner's."""
        if not journey_photos.offered(self):
            return self._error(404, "no photo review here: it is the owner's, reading every tier")
        try:
            body = journey_photos.twin(self, start, end, params)
        except journey_photos.ReviewError as e:
            return self._error(404, str(e))
        except (stays.SettingsError, day_start.DayStartError) as e:
            return self._error(500, str(e))
        return Response(200, body, f"{JSON_TYPE}; charset=utf-8")

    # -- /journeys/FIRST/LAST/relive ------------------------------------------------------------------------

    def _relive(self, start: str, end: str, day: str | None, with_: str | None = None) -> dict[str, Any]:
        """One day of the journey from `start` to `end` (`relive.read`), its reading shared between its days,
        from the side of the person `with_` names when it names one; `NotFound` for no journey there, a day
        not one of its days, or a person with you on none of them."""
        ref = f"trip:{start}:{end}"
        try:
            found = self.shared(
                ("relive", ref), lambda: relive.located(self.lb, ref, self.airports, self.tiers)
            )
            if found[1].id != ref:
                raise ValueError(f"the journey there is {found[1].id}")
            side = None if with_ is None else together.days_with(self, with_)
            return relive.read(self.lb, ref, day, self.airports, self.tiers, found=found, with_=side)
        except stays.SettingsError:
            raise
        except ValueError as e:  # a person the page does not name is a PersonError, a ValueError too
            raise NotFound(f"no journey to relive at /journeys/{start}/{end}: {e}") from e

    def _relive_file(self, path: str, params: Mapping[str, str], etag: str | None) -> Response:
        """The relive page's two files: its JSON twin (`relive.json?day=`, the reader's answer) and a
        day's map (`relive/map/DAY.svg`, `relive.map_of`), each kept by its tag as a page is."""
        try:
            if (m := RELIVE_MAP.match(path)) is not None:
                data = self._relive(m.group(1), m.group(2), m.group(3))
                if data["map"]["drawn"] != relive.MAP:
                    raise NotFound(f"no map at {path}: {data['map']['said']}")
                body, kind = relive.map_of(self.lb, data["day"]).encode("utf-8"), SVG_TYPE
            else:
                m = RELIVE_TWIN.match(path)
                assert m is not None
                data = self._relive(
                    m.group(1), m.group(2), params.get("day") or None, params.get("with") or None
                )
                body, kind = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"), JSON_TYPE
        except NotFound as e:
            return self._error(404, str(e))
        except MapError as e:
            return self._error(404, f"no map at {path}: {e}")
        except (stays.SettingsError, day_start.DayStartError) as e:
            return self._error(500, str(e))
        response = Response(200, body, f"{kind}; charset=utf-8", etag=etag)
        if etag is not None:
            self._keep(etag, response)
        return response

    def _together_file(self, path: str, etag: str | None) -> Response:
        """A person's two files beside their page: what you shared as JSON (`together.json`,
        `together.read`) and the places together on the map file (`places.svg`, `together.map_svg`),
        each kept by its tag as a page is; a 404 for a person the page's gate does not name."""
        twin = PERSON_TOGETHER.match(path)
        found = twin or PERSON_PLACES.match(path)
        assert found is not None
        entity = unquote(found.group(1))
        try:
            if twin is not None:
                data = together.read(self, entity)
                body, kind = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"), JSON_TYPE
            else:
                body, kind = together.map_svg(self, entity).encode("utf-8"), SVG_TYPE
        except people.PersonError as e:
            return self._error(404, f"no page at {path}: {e}")
        except MapError as e:
            return self._error(404, f"no map at {path}: {e}")
        except (stays.SettingsError, day_start.DayStartError) as e:
            return self._error(500, str(e))
        response = Response(200, body, f"{kind}; charset=utf-8", etag=etag)
        if etag is not None:
            self._keep(etag, response)
        return response

    def page_relive(self, start: str, end: str, day: str | None, with_: str | None = None) -> str:
        """One day of a journey played back (`relive.read`): the day's track on the map file, or on a
        plain canvas and why; its photos numbered as their pins are, each loaded with its day from
        `/photo/ID` and starred from here; the people confirmed, the proposed ones apart in grey; the
        day's draft in pencil. The day before and the day after are links (`rel="prev"`, `rel="next"`),
        which the page's one script follows on an arrow key or a swipe (`relive.SCRIPT`). With `with_`, the
        journey from that person's side: only your days together, and every link keeps to them."""
        data = self._relive(start, end, day, with_)
        d = data["day"]
        here = f"/journeys/{start}/{end}/relive"
        person = data["with"]  # by their canonical id, however the address named them
        side = f"with={quote(str(person['id']), safe='')}&" if person else ""
        named = data["name"]
        title = escape(named["text"]) if named else _dates(f"{data['start']} {EN_DASH} {data['end']}")
        weekday = date.fromisoformat(d["day"]).strftime("%A")
        pager = []
        if d["previous"]:
            href = self.href(f"{here}?{side}day={d['previous']}")
            pager.append(f'<a rel="prev" href="{escape(href or "")}">← {d["previous"]}</a>')
        pager.append(self.link("the journey", f"/journeys/{start}/{end}"))
        pager.append(self.link("the Day", f"/day/{d['day']}"))
        pager.append(self.link("a cut", CUT_PATH))
        if d["next"]:
            href = self.href(f"{here}?{side}day={d['next']}")
            pager.append(f'<a rel="next" href="{escape(href or "")}">{d["next"]} {ARROW}</a>')
        parts = [
            f"<h1>{title} <small>day {d['n']} of {d['of']}</small></h1>\n",
            f'<p class="mute"><span class="dates">{d["day"]}</span> {escape(weekday)}</p>\n',
            self._relive_with(data["with"], here),
            f'<p class="pager">{DOT.join(pager)}</p>\n',
            self._relive_map(here, data),
            self._relive_photos(here, d, side),
            self._relive_people(d["people"]),
            self._relive_draft(d),
        ]
        return self.document(
            f"{named['text'] if named else 'journey'} · day {d['n']}",
            "".join(parts),
            script=None if self.static else relive.SCRIPT,
            style=RELIVE_STYLE,
            writes=None if self.static else "The stars write to your record; nothing else here does",
        )

    def _relive_map(self, here: str, data: Mapping[str, Any]) -> str:
        d = data["day"]
        if d["box"] is None:
            return f'<p class="mute">{escape(relive.NOWHERE)}</p>\n'
        if data["map"]["drawn"] == relive.MAP and not self.static:
            src = self.href(f"{here}/map/{d['day']}.svg")
            return f'<img class="map" src="{escape(src or "")}" alt="the map of {d["day"]}" loading="lazy">\n'
        said = data["map"]["said"] or relive.OUTSIDE
        return f'<p class="mute">{escape(said)}</p>\n{relive.canvas_of(d)}'

    def _relive_photos(self, here: str, d: Mapping[str, Any], side: str = "") -> str:
        photos = d["photos"]
        if not photos:
            return ""
        items, missing = [], 0
        for p in photos:
            href = None if self.static or not p["drawn"] else self.href(f"/photo/{quote(p['id'], safe='')}")
            if href is None:
                missing += 1
                continue
            items.append(
                f'<li><span class="mute">{int(p["n"])}</span>'
                f'<img src="{escape(href)}" alt="{escape(p["name"])}" loading="lazy">'
                f"{self._relive_star(here, d['day'], p, side)}</li>"
            )
        if missing:
            items.append(f'<li class="mute">{_plural(missing, "photo")} not on this machine</li>')
        return f'<h2>Photos</h2>\n<ul class="strip" aria-label="the photos">{"".join(items)}</ul>\n'

    def _relive_with(self, person: Mapping[str, str] | None, here: str) -> str:
        """Whose side the journey is played from: only your days together, and the way back to all of them."""
        if person is None:
            return ""
        who = self.link(escape(person["name"]), _person_path(person["id"]))
        return (
            f'<p class="with">Only your days together with {who}.{DOT}'
            f"{self.link('every day of it', here)}</p>\n"
        )

    def _relive_star(self, here: str, day: str, p: Mapping[str, Any], side: str = "") -> str:
        """A photo's star: the Day's form (`/star`, `stars.star` and `stars.unstar`), returning here."""
        on = bool(p["starred"])
        act, symbol, title = (
            ("unstar", stars.SYMBOL, "starred; unstar") if on else ("star", "☆", "star this photo")
        )
        return (
            f'<form class="star" method="post" action="{STAR_PATH}">'
            f'<input type="hidden" name="day" value="{day}">'
            f'<input type="hidden" name="line" value="{escape(p["id"])}">'
            f'<input type="hidden" name="back" value="{escape(f"{here}?{side}day={day}")}">'
            f'<button name="act" value="{act}" aria-pressed="{"true" if on else "false"}"'
            f' title="{title}">{symbol}</button></form>'
        )

    def _relive_people(self, people: Mapping[str, Sequence[Mapping[str, Any]]]) -> str:
        confirmed, proposed = people["confirmed"], people["proposed"]
        if not confirmed and not proposed:
            return '<h2>With</h2>\n<p class="mute">nobody the record names was with you</p>\n'
        items = [f"<li>{self.link(escape(p['name']), _person_path(p['id']))}</li>" for p in confirmed]
        items += [
            f'<li class="proposed mute">{escape(p["name"])} <small>proposed</small></li>' for p in proposed
        ]
        return f'<h2>With</h2>\n<ul class="people">{"".join(items)}</ul>\n'

    def _relive_draft(self, d: Mapping[str, Any]) -> str:
        """The day's draft under it, in pencil and headed as a model's draft, never as the record."""
        if d["draft"] is not None and self.with_drafts:
            return (
                f'<h2>Draft <small class="mute">{escape(drafts.head_text(d["draft"]))}</small></h2>\n'
                f'<div class="draft pencil">\n{_draft_body(d["draft"])}</div>\n'
            )
        if d["draft_withheld"] is not None:
            return _withheld_html(d["draft_withheld"], heading=False)
        return ""

    # -- a cut ----------------------------------------------------------------------------------------------

    def _cut(self, path: str, params: Mapping[str, str], owner: bool) -> Response:
        """A cut's JSON twin or a day's map (`relive_cut`; its page is `page_cut`), through the cut's gate
        (`relive_cut.gate`): tiers 1 and 2 to the owner's login through Tailscale Serve, else tier 1; in
        an export (a static site) tier 1, or a 403 when the site's gate would let tier 2 in, and nothing
        rendered.
        Never kept by its tag nor built: whose asking it is decides what it holds."""
        try:
            tiers = relive_cut.gate(owner, export=self.static, tiers=self.tiers)
        except relive_cut.Refused as e:
            return self._error(403, str(e))
        try:
            if (m := CUT_MAP.match(path)) is not None:
                if self.static:
                    raise NotFound("an export draws no map")
                svg_ = relive_cut.map_of(self.lb, m.group(1), tiers, self.airports)
                return Response(200, svg_.encode("utf-8"), f"{SVG_TYPE}; charset=utf-8")
            data = self._cut_read(relive_cut.of(self.lb, params), tiers)
            body = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")
            return Response(200, body, f"{JSON_TYPE}; charset=utf-8")
        except NotFound as e:
            return self._error(404, str(e))
        except MapError as e:
            return self._error(404, f"no map at {path}: {e}")
        except (stays.SettingsError, day_start.DayStartError) as e:
            return self._error(500, str(e))
        except ValueError as e:  # no such preset, a window that is not one
            return self._error(404, f"no cut at {path}: {e}")

    def _cut_read(self, cut: relive_cut.Cut, tiers: Sequence[int]) -> dict[str, Any]:
        """The cut read once per record state and gate (`shared`)."""
        key = ("cut", cut.first, cut.last, cut.person or "", cut.preset or "", tuple(tiers))
        return self.shared(key, lambda: relive_cut.read(self.lb, cut, tiers, self.airports))

    def page_cut(self, params: Mapping[str, str]) -> str:
        """A cut, one slide at a time (`relive_cut.SCRIPT`): an opening that says what it holds and the
        keys, one slide per day with its starred photos large, the day and who was there, its map when the
        map file holds it, and an end. Without a preset or a window, the presets to choose from. Through
        the cut's gate (`relive_cut.gate`, `_OWNER`): `relive_cut.Refused` in an export that would let tier
        2 in."""
        tiers = relive_cut.gate(_OWNER.get(), export=self.static, tiers=self.tiers)
        if not params.get("preset") and not params.get("from"):
            return self._cut_menu(tiers)
        try:
            cut = relive_cut.of(self.lb, params)
        except ValueError as e:  # no such preset, a window that is not one
            raise NotFound(f"no cut here: {e}") from e
        data = self._cut_read(cut, tiers)
        title = self._cut_title(data)
        gate = "tiers 1 and 2" if 2 in tiers else "tier 1 only"
        days = len(data["slides"])
        named = data["cut"]["person"] is not None  # a cut that names a person counts nothing on screen
        absent = any(not p["drawn"] for s in data["slides"] for p in s["photos"])
        if named:
            held = "Starred photos only"
            if days:
                held += f", from {data['slides'][0]['day']} to {data['slides'][-1]['day']}"
            away = "Some starred photos are not on this machine"
        else:
            held = f"{_plural(data['photos'], 'starred photo')} on {_plural(days, 'day')}"
            if days:
                held += f", {data['slides'][0]['day']} {EN_DASH} {data['slides'][-1]['day']}"
            away = f"{_plural(data['not_here'], 'starred photo')} not on this machine"
        hide = "" if self.static else " hidden"
        slides = [
            '<section class="slide">'
            f"<h1>{escape(title)}</h1>"
            f'<p class="mute">{escape(held)}{DOT}{gate}</p>'
            + (f'<p class="mute">{escape(away)}</p>' if absent else "")
            + (
                ""
                if self.static
                else '<p class="mute">Space pauses and plays, ← → move, f is full screen</p>'
            )
            + "</section>\n"
        ]
        for s in data["slides"]:
            weekday = date.fromisoformat(s["day"]).strftime("%A")
            who = ", ".join(p["name"] for p in s["people"])
            photos = "".join(
                f'<img class="photo" src="{escape(self.href("/photo/" + quote(p["id"], safe="")) or "")}"'
                f' alt="a starred photo of {s["day"]}" loading="lazy">'
                if p["drawn"] and not self.static
                else '<p class="mute">a starred photo not on this machine</p>'
                for p in s["photos"]
            )
            drawn = ""
            if s["map"] and not self.static:
                src = self.href(f"/relive/cut/map/{s['day']}.svg") or ""
                drawn = f'<img class="map" src="{escape(src)}" alt="the map of {s["day"]}" loading="lazy">'
            slides.append(
                f'<section class="slide"{hide}>{photos}'
                f'<p class="caption"><span class="dates">{s["day"]}</span> {escape(weekday)}</p>'
                + (f'<p class="mute">with {escape(who)}</p>' if who else "")
                + f"{drawn}</section>\n"
            )
        slides.append(f'<section class="slide"{hide}><p class="caption">The end</p></section>\n')
        paused = "" if self.static else '<p class="mute" id="paused" hidden>Paused</p>'
        body = (
            f'<div id="cut" class="cut" data-seconds="{int(data["seconds"])}">'
            f"{''.join(slides)}{paused}</div>\n"
            f'<p class="pager">{self.link("all cuts", CUT_PATH)}</p>\n'
        )
        return self.document(
            title,
            body,
            script=None if self.static else relive_cut.SCRIPT,
            style=RELIVE_STYLE + CUT_STYLE,
        )

    def _cut_title(self, data: Mapping[str, Any]) -> str:
        c = data["cut"]
        if c["preset"] == "life":
            return "The whole life"
        name = c["person_name"] or "someone the record names"
        if c["preset"] == "year":
            return f"{c['from'][:4]} with {name}"
        span = f"{c['from']} {EN_DASH} {c['to']}"
        return f"{span} with {name}" if c["person"] else span

    def _cut_menu(self, tiers: Sequence[int]) -> str:
        """The presets: the whole life, and each year with each person the life's starred days hold."""
        life = relive_cut.preset(self.lb, "life")
        data = self._cut_read(life, tiers)
        items = [f"<li>{self.link('The whole life', f'{CUT_PATH}?{life.query()}')}</li>"]
        for year, pid, name in relive_cut.offered(data):  # by name only: no count beside a person
            cut = relive_cut.Cut(f"{year}-01-01", f"{year}-12-31", pid, "year")
            items.append(f"<li>{self.link(escape(f'{year} with {name}'), f'{CUT_PATH}?{cut.query()}')}</li>")
        gate = "tiers 1 and 2" if 2 in tiers else "tier 1 only"
        body = (
            "<h1>A cut</h1>\n"
            f'<p class="mute">Starred photos only, no message, mail or call{DOT}{gate}</p>\n'
            # one item a line: a year never runs on from the name before it
            f'<ul class="people">\n{chr(10).join(items)}\n</ul>\n'
        )
        return self.document("a cut", body)

    def _day_evidence(self, r: Mapping[str, Any]) -> list[Evidence]:
        """Where a day row comes from: the night's stay and its lines, then each source's lines on
        the day, counted; a day with none says so."""
        items: list[Evidence] = []
        night = r["night"]
        if night.get("stay"):
            items.append((f"night: stay {night['stay']}", r.get("night_lines") or [], None))
        for source in r["sources"]:
            items.append((f"{source['source']}: {_plural(int(source['lines']), 'line')}", [], None))
        if not items:
            items.append(("no line on the day: nothing places the night", [], None))
        return items

    def _promise_row(self, p: Mapping[str, Any]) -> str:
        """One promise after the day it was said: a promise of theirs as `promised by NAME`, so the day's
        date never stands beside a name (the owner, 27 October)."""
        who = {
            "promise": "you",
            "request": f"asked of you{f' by {p["speaker"]}' if p.get('speaker') else ''}",
            "theirs": f"promised by {p.get('speaker') or '?'}",
        }.get(str(p.get("role")), f"promised by {p.get('speaker') or '?'}")
        to = f" to {p['counterpart']}" if p.get("counterpart") and p.get("role") == "promise" else ""
        due = f"{DOT}due {p['due']}" if p.get("due") else ""
        status = f"{DOT}{p['status']}" if p.get("status") else ""
        day = str(p["day"])
        return (
            f'<li><p class="head">{self.link(day, f"/day/{day}")} <span class="mute">{escape(who + to)}'
            f"{escape(due + status)}</span></p>\n"
            f'<p class="pencil" title="{shelf_promises.PENCIL}">{escape(str(p["quote"]))}</p>\n'
            f"{self._evidence([(f'{p["kind"]} ({p["source"]})', [p['line']], day)])}</li>\n"
        )

    # -- /people -------------------------------------------------------------------------------------------
    def _directory(self) -> people.Report:
        """Who the record names, each with the birthday their facts decide (RFC 0053), but on an exported
        site, which says none of them."""
        found = people.directory(self.lb)
        if self.static:
            return found
        from . import facts, questions_page

        return facts.with_birthdays(found, facts.birthdays(questions_page.everyone(self), self.tiers))

    def page_people(self, params: Mapping[str, str] | None = None) -> str:
        """The People door (RFC 0047 §4.3, `door_people`): everyone by closeness, each person a thread,
        then the review queue of `people review` (`_review_html`)."""
        return door_people.page(self, params or {})

    def page_person(self, name: str, params: Mapping[str, str] | None = None) -> str:
        """One person's whole thread on the People door (`door_people.page_person`), by id or by name."""
        return door_people.page_person(self, name, params or {})

    def _person_row(self, r: Mapping[str, Any]) -> str:
        """One person of the year, by name only (RFC 0043 §2.5): the days and nights together, a
        channel's lines and the evidence's count are never set beside the name; the shelf's order, the
        most days together first, says it, and the person's own page counts them."""
        contact = r["last_real_contact"]
        facts = f"last real contact {contact['day']} ({contact['via']})" if contact else "no real contact"
        items: list[Evidence] = [
            (f"together at {d['where']}", d["lines"], str(d["day"])) for d in reversed(r["together"])
        ]
        if contact:
            items.insert(0, (f"last real contact, {contact['via']}", [contact["line"]], str(contact["day"])))
        for name, c in r["channels"].items():
            span = c["first"] if c["first"] == c["last"] else f"{c['first']} {EN_DASH} {c['last']}"
            items.append((f"{name}: {span}, the last", [c["last_line"]], None))
        return (
            f'<li><p class="head">{self.link(f"<b>{escape(str(r['name']))}</b>", _person_path(str(r["id"])))}'
            f'</p>\n<p class="facts">{escape(facts)}</p>\n{self._evidence(items, counted=False)}</li>\n'
        )

    def _review_html(self, report: people_review.Report, year: str) -> str:
        """The review queue of `people review`, in its order: each proposal with its evidence and
        the two acts; then the observed people nobody matches, folded."""
        proposed = {p.observed.key for p in report.proposals}
        alone = [o for o in report.unplaced if o.key not in proposed]
        head = f"{_plural(len(report.proposals), 'proposal')}{DOT}{len(report.unplaced)} seen, not placed"
        out = [f'<h2 id="review">Review <small>{escape(head)}</small></h2>\n']
        if not report.proposals and not report.unplaced:
            out.append('<p class="mute">nothing to review: everyone the sources saw is placed</p>\n')
            return "".join(out)
        out.append(
            '<p class="mute">Who the sources saw that the record has not placed, proposed against the'
            " people it names, as <code>people review</code> ranks them. Merge writes what"
            " <code>--accept</code> writes, an alias line for each identifier seen; Not the same person"
            " what <code>--reject</code> writes, so the pair is never proposed again.</p>\n"
        )
        if report.proposals:
            out.append('<ol class="shelf queue">\n')
            for p in report.proposals:
                o = p.observed
                shown = o.key[1] if o.key[0] != "name" else o.name
                seen = ", ".join(f"{kind} {n}" for kind, n in sorted(o.kinds.items()))
                who = f"{shown} ({o.name}; {seen})" if o.name != shown else f"{shown} ({seen})"
                c = p.canonical  # None for a Google contact's name (`--from-google`), a new person
                into = (
                    self.link(escape(c.label), _person_path(c.entity)) if c is not None else escape(p.label)
                )
                items: list[Evidence] = [(why, [], None) for why in p.evidence]
                items.append(
                    (f"seen {o.first} {EN_DASH} {o.last}, {_plural(o.lines, 'line')}", o.samples, None)
                )
                out.append(
                    # words between the queue's number, the counts seen and either name: no figure
                    # stands beside a person (the People door, RFC 0047 §4.3; #423, #430)
                    f'<li class="proposal" id="{escape(p.id)}"><p class="head"><b>{p.number}.</b>'
                    f" seen as {escape(who)} {ARROW} may be {into}"
                    f' <span class="mute">score {p.score}</span></p>\n'
                    f"{self._evidence(items, open_=True)}"
                    f'<form method="post" action="{PEOPLE_REVIEW_PATH}">'
                    f'<input type="hidden" name="id" value="{escape(p.id)}">'
                    f'<input type="hidden" name="year" value="{escape(year)}">'
                    '<button name="act" value="merge">Merge</button>'
                    '<button name="act" value="reject">Not the same person</button></form>\n</li>\n'
                )
            out.append("</ol>\n")
        if alone:
            out.append(f"<details><summary>{_plural(len(alone), 'more seen')}, nobody matches</summary>\n")
            out.append('<ol class="shelf">\n')
            for o in alone:
                shown = o.key[1] if o.key[0] != "name" else o.name
                seen = ", ".join(f"{kind} {n}" for kind, n in sorted(o.kinds.items()))
                facts = f"{shown} ({seen}){DOT}{_plural(len(o.days), 'day')}{DOT}{o.first} {EN_DASH} {o.last}"
                out.append(
                    f"<li><p>{escape(facts)}</p>\n"
                    f"{self._evidence([(f'seen in {_plural(o.lines, "line")}', o.samples, None)])}</li>\n"
                )
            out.append("</ol>\n</details>\n")
        return "".join(out)

    # -- the evidence --------------------------------------------------------------------------------------

    def _evidence(
        self, items: Sequence[Evidence], label: str = "evidence", open_: bool = False, counted: bool = True
    ) -> str:
        """Where a derived row comes from, folded: a disclosure, closed unless `open_`, whose summary
        counts the lines (unless not `counted`: a person's row, where no count is set beside the name),
        and in it one row per piece of evidence, what it is, the day it links and the ids of the lines
        (the whole id on hover), `places_review.SHOWN` rows shown and the rest behind "… and N more"
        (`_folded`, the Places page's own). Nothing when there is none."""
        if not items:
            return ""
        lines = {i for _what, ids, _day in items for i in ids}
        rows = []
        for what, ids, day in items:
            if day and DAY.fullmatch(day):
                text = f"{escape(what)} {self.link(day, f'/day/{day}')}"
            else:
                text = escape(what) + (f" {escape(day)}" if day else "")
            shown = " ".join(
                f'<span class="id" title="line {escape(i)}">{escape(drafts.short_id(i))}</span>'
                for i in ids[:ID_SHOWN]
            )
            more = f" and {len(ids) - ID_SHOWN} more" if len(ids) > ID_SHOWN else ""  # words after a name
            rows.append(f"{text}{f' {drafts.EVIDENCE} {shown}' if shown else ''}{more}")  # a word before ids
        count = _plural(len(lines), "line") if lines else _plural(len(items), "row")
        summary = f"{escape(label)}{DOT}{count}" if counted else escape(label)
        return (
            f'<details class="evidence"{" open" if open_ else ""}>'
            f"<summary>{summary}</summary>\n{_folded(rows, counted)}</details>\n"
        )

    # -- /manifest, /org/<id>, /manifest/people (RFC 0037 §7, §11) -----------------------------------------

    def _acts(self) -> bool:
        """Whether the Manifest offers and takes its acts: a page the owner can write from (not an
        exported one) that reads tier 3, since an org's status is tier 3, a no on a merchant may be,
        and the queue's merchants rest on ledger lines. `logbook serve` reads every tier."""
        return not self.static and (self.tiers is None or orgs.MONEY_TIER in self.tiers)

    def _org_record(self, money: bool = False) -> orgs.Record:
        """The orgs as these pages read them: through the site's gate, money only when asked."""
        return self.shared(
            ("orgs", money), lambda: orgs.read(self.lb, orgs.gate(self.tiers, money), self._today_of())
        )

    def _review_of(self, kind: str) -> entity_review.Report:
        """The review queue of `kind` (an org's, an idea's) as the record stands: read once for every
        page that shows it; an act reads it again, under the lock it writes under."""
        return self.shared(("review", kind), lambda: entity_review.read(self.lb, kind))

    def _today_of(self) -> str:
        """The day the owner is in (the record's zone and `day_start`): what the stale flag counts to."""
        return day_start.of(self.lb.meta).today(self.now()).isoformat()

    def page_manifest(self, page: str = "1", portfolio: str | None = None) -> str:
        """The orgs the owner named, under what they decided about them (RFC 0037 §11: holding,
        exited, passed — the anti-portfolio, each reason in full —, let go, no status), the most
        recent touch first, each a link to its page with its evidence folded; a filter by the
        portfolios the record holds, when the page reads tier 3, and with `portfolio` only the orgs
        that one holds; then the review queue of `review org`, its order, `PAGE_SIZE` a page, with
        its acts. One column, no table. Through a gate without tier 3 no filter is offered and one
        asked for lists no org, the same page whichever portfolio is asked."""
        if not page.isdigit() or int(page) < 1:
            raise ValueError(f"page must be a number from 1, not {page!r}")
        with self._review_lock:  # the observed table is built once, as the other queues' are
            shelf = orgs.shelf_of(self.lb, self._org_record(), portfolio=portfolio)
            report = self._review_of(entities.ORG) if self._acts() else None
        filtered = portfolio is not None and shelf.portfolios_read
        count = _plural(len(shelf.rows), "org") + (f" in {portfolio}" if filtered else "")
        parts = [f"<h1>The Manifest {self.tier_small(f'{count}{DOT}{shelf.on}', shelf.tier)}</h1>\n"]
        if shelf.portfolios:
            here = None if portfolio is None else entities.fold(portfolio)
            links = ["<b>every org</b>" if here is None else self.link("every org", "/manifest")]
            for name in shelf.portfolios:
                if entities.fold(name) == here:
                    links.append(f"<b>{escape(name)}</b>")
                else:
                    links.append(self.link(escape(name), f"/manifest?portfolio={quote(name, safe='')}"))
            parts.append(f'<p class="pager">portfolio: {DOT.join(links)}</p>\n')
        if shelf.withheld:
            parts.append(
                f'<p class="mute">{_plural(shelf.withheld, "status line")} not shown: an org\'s status is'
                " tier 3, and this page reads no tier 3.</p>\n"
            )
        if portfolio is not None and not shelf.portfolios_read:
            parts.append(
                '<p class="mute">no org shown by portfolio: a portfolio is tier 3, on an org\'s status'
                " line, and this page reads no tier 3.</p>\n"
            )
        elif portfolio is not None and not shelf.rows:
            parts.append(f"<p>no org is in {escape(portfolio)}; {self.link('every org', '/manifest')}</p>\n")
        elif not shelf.rows:
            parts.append(
                "<p>no orgs named yet: name them below, from what the sources already saw, or with"
                " <code>logbook review org</code></p>\n"
            )
        else:
            parts.append(
                '<p class="mute">The orgs you named, under what you decided about them, the most recent'
                " touch first. A touch is a line that reaches the org through one of its refs: a mail at its"
                " domain, a meeting with its people, its group, its code, its merchant.</p>\n"
            )
        for name, rows in shelf.grouped():
            small = " <small>the anti-portfolio</small>" if name == "passed" else ""
            parts.append(f'<h2>{escape(name)}{small}</h2>\n<ol class="shelf">\n')
            parts.extend(self._org_row(r, [x.org for x in shelf.rows]) for r in rows)
            parts.append("</ol>\n")
        parts.append(
            f"<p>{self.link('People across orgs', '/manifest/people')}: who appears with more than one.</p>\n"
        )
        if report is not None:
            kept = f"&portfolio={quote(portfolio, safe='')}" if filtered and portfolio is not None else ""
            parts.append(self._org_queue_html(report, int(page), kept=kept))
        return self.document("manifest", "".join(parts))

    def _org_row(self, r: orgs.Row, among: Sequence[entities.Entity]) -> str:
        cls = ' class="stale"' if r.stale else ""
        link = self.link(f"<b>{escape(orgs.shown_name(r.org, among))}</b>", _org_path(r.org.id))
        head = [link, self._status_html(r.status, r.since)]
        if r.portfolio is not None:
            head.append(f'<span class="mute">portfolio {escape(r.portfolio)}</span>')
        if r.stale:
            head.append(f'<span class="stale-flag">stale: nothing since {escape(r.stale_since or "")}</span>')
        last = "no touch" if r.last is None else f"last touch {r.last.day} {r.last_text or r.last.kind}"
        facts = [last]
        if r.people:
            first = ", ".join(p.name for p in r.people[:2])
            facts.append(f"{orgs.plural(len(r.people), 'person', 'people')} ({first})")
        if r.documents:
            facts.append(_plural(r.documents, "document"))
        out = [
            f'<li id="{escape(r.org.id)}"{cls}><p class="head">{" ".join(head)}</p>\n',
            f'<p class="facts">{"<br>\n".join(escape(f) for f in facts)}</p>\n',  # a fact a line
        ]
        if r.status is not None and r.status.status in orgs.WITH_REASON and r.status.reason:
            out.append(f'<p class="reason">{escape(r.status.reason)}</p>\n')
        items: list[Evidence] = []
        if r.last is not None:
            kind = orgs.THE_LEDGER if r.last_text == orgs.THE_LEDGER else r.last.kind
            items.append((f"last touch, {kind} by its {r.last.via}", [r.last.line], r.last.day))
        if r.status is not None:
            items.append((f"{r.status.status}, the status line", [r.status.line], r.since))
        items.append((f"{_plural(r.touches, 'touch')} in all, tier {r.tier} at most", [], None))
        out.append(f"{self._evidence(items)}</li>\n")
        return "".join(out)

    def _status_html(self, status: entities.Status | None, since: str | None) -> str:
        if status is None:
            return '<span class="mute">no status</span>'
        who = status.proposed_by or "owner"
        return (
            f'<span class="badge {escape(status.status)}">{escape(status.status)}</span>'
            f' <span class="mute">since {escape(since or "")} ({escape(who)})</span>'
        )

    def _org_queue_html(
        self, report: entity_review.Report, page: int, into: str | None = None, kept: str = ""
    ) -> str:
        """The review queue of `review org`, or the part of it that would place something with the org
        `into`: each proposal with its evidence folded and its acts, through the functions `review
        org --accept`, `--name` and `--reject` call. `kept` is the shelf's filter as a query
        (`&portfolio=…`), kept on the pager and on the way back from an act."""
        proposals = [p for p in report.proposals if into is None or (p.canonical and p.canonical.id == into)]
        if into is not None and not proposals:
            return ""
        title = "Proposed for this org" if into is not None else "Name these orgs"
        counts = f"{_plural(len(proposals), 'proposal')}{DOT}{len(report.unplaced)} seen, not placed"
        out = [f'<h2 id="review">{title} <small>{escape(counts)}{DOT}{report.placed} placed</small></h2>\n']
        if not proposals:
            out.append(f'<p class="mute">{escape(_nothing_to_review(len(report.unplaced), "org"))}</p>\n')
            return "".join(out)
        if into is None:
            out.append(
                '<p class="mute">What the sources saw that is no org of yours yet, proposed against the orgs'
                " you named or as a new one, as <code>review org</code> ranks them. Accept writes what"
                " <code>--accept</code> writes, Name what <code>--name</code> writes, No what"
                " <code>--reject</code> writes, so the pair is never proposed again. The hint (company,"
                " community, brand, personal) ranks it and decides nothing.</p>\n"
            )
        size = PAGE_SIZE if into is None else max(1, len(proposals))  # an org's own: one page, all
        pages = max(1, math.ceil(len(proposals) / size))
        n = min(page, pages)
        first = (n - 1) * size
        shown = proposals[first : first + size]
        back = _org_path(into) if into is not None else f"/manifest?page={n}{kept}"
        out.append(f'<ol class="shelf queue" start="{first + 1}">\n')
        out.extend(self._org_proposal(p, back) for p in shown)
        out.append("</ol>\n")
        if pages > 1:
            pager = [f"{first + 1}{EN_DASH}{first + len(shown)} of {len(proposals)}"]
            if n > 1:
                pager.insert(0, f'<a href="/manifest?page={n - 1}{escape(kept)}#review">← earlier</a>')
            if n < pages:
                pager.append(f'<a href="/manifest?page={n + 1}{escape(kept)}#review">more →</a>')
            out.append(f'<p class="pager">{DOT.join(pager)}</p>\n')
        return "".join(out)

    def _org_proposal(self, p: entity_review.Proposal, back: str) -> str:
        o = p.observed
        shown = f'group "{o.key[1]}"' if o.key[0] == "group" else o.key[1]
        into = self.link(escape(p.canonical.label), _org_path(p.canonical.id)) if p.canonical else "a new org"
        score = "new" if p.score is None else f"score {p.score}"
        seen = ", ".join(f"{kind} {count}" for kind, count in sorted(o.kinds.items()))
        items: list[Evidence] = [(why, [], None) for why in p.evidence if why != "new"]
        items.append((f"seen on {seen}, {o.first} {EN_DASH} {o.last}", [i for i, _t in o.samples], None))
        # a sender's name is often a person's: the names it was seen under, the most often first, uncounted
        items.extend((f"named {label}", [], None) for label, _count in o.labels.most_common())
        items.append((f"hint {o.hint or '-'}: ranks it, decides nothing", [], None))
        form = [
            f'<form class="act" method="post" action="{MANIFEST_REVIEW}">',
            f'<input type="hidden" name="id" value="{escape(p.id)}">',
            f'<input type="hidden" name="back" value="{escape(back)}">',
        ]
        if p.canonical is None:
            form.append(
                f'<input type="text" name="name" value="{escape(o.name)}" aria-label="the org\'s name"'
                ' autocomplete="off"><button name="act" value="name">Name</button>'
                '<button name="act" value="reject">No, not an org</button>'
            )
        else:
            form.append(
                f'<button name="act" value="accept">Accept: {escape(p.canonical.label)}</button>'
                '<button name="act" value="reject">No, not this org</button>'
            )
        form.append("</form>\n")
        return (
            f'<li class="proposal" id="{escape(p.id)}"><p class="head" title="{PROPOSED}">'
            f"<b>{p.number}.</b> {escape(shown)}"
            f' {ARROW} {into} <span class="mute">{escape(score)}{DOT}{escape(o.hint or "-")}</span></p>\n'
            f"{self._evidence(items)}{''.join(form)}</li>\n"
        )

    def page_org(self, org_id: str, money: bool = False) -> str:
        """One org (RFC 0037 §7): its refs, its status and reason (or how many status lines this page may
        not show), the status form, money when asked and the gate reads tier 3, every touch newest
        first (the newest `SHOWN`, the rest folded), its people, who introduced whom, its documents as
        references, every status line, and the proposals that would place something with it."""
        with self._review_lock:
            rec = self._org_record(money and not self.static)
            page = orgs.page_of(self.lb, rec, org_id)
            report = self._review_of(entities.ORG) if self._acts() else None
        org = page.org
        parts = [f"<h1>{escape(org.label)} <small>org{DOT}tier {page.tier}</small></h1>\n"]
        refs = ", ".join(v for _k, v in org.refs)
        if refs:
            parts.append(f'<p class="mute">{escape(refs)}</p>\n')
        if page.status is not None:
            parts.append(f'<p class="head">{self._status_html(page.status, page.since)}</p>\n')
            if page.status.reason:
                parts.append(f'<p class="reason">{escape(page.status.reason)}</p>\n')
            if page.portfolio is not None:
                parts.append(f'<p class="mute">portfolio {escape(page.portfolio)}</p>\n')
        elif page.hidden:
            parts.append(f'<p class="mute">{escape(orgs.HIDDEN)}.</p>\n')
        else:
            parts.append('<p class="mute">no status yet</p>\n')
        if page.stale:
            parts.append(f'<p class="stale-flag">stale: nothing since {escape(page.stale_since or "")}</p>\n')
        if self._acts():
            parts.append(self._org_acts(org, page.status, page.portfolio, orgs.held(rec)))
        if page.money is not None:
            parts.append(
                '<h2>Money <small>tier 3, derived from the ledger now</small></h2>\n<ul class="plain">\n'
            )
            for year, currencies in page.money.items():
                for currency, cell in currencies.items():
                    parts.append(f"<li>{escape(year)} {escape(orgs.money_text(currency, cell))}</li>\n")
            if not page.money:
                parts.append('<li class="mute">no ledger line reaches it</li>\n')
            parts.append("</ul>\n")
        elif rec.gate.reads(orgs.MONEY_TIER) and not self.static:
            parts.append(f'<p class="mute"><a href="{escape(_org_path(org.id))}?money=1">show the money</a>'
                         " (tier 3, the ledger read now)</p>\n")  # fmt: skip
        parts.append(f"<h2>Timeline <small>{_plural(len(page.timeline), 'line')}</small></h2>\n")
        if not page.timeline:
            parts.append('<p class="mute">no line reaches it yet</p>\n')
        else:
            rows = [self._org_item(i) for i in page.timeline]
            parts.append('<ol class="shelf">\n' + "".join(rows[:SHOWN]) + "</ol>\n")
            if rows[SHOWN:]:
                parts.append(
                    f"<details><summary>{EN_DASH} and {len(rows) - SHOWN} earlier</summary>\n"
                    f'<ol class="shelf">\n{"".join(rows[SHOWN:])}</ol>\n</details>\n'
                )
        parts.append("<h2>People</h2>\n")
        if page.people:
            parts.append('<ul class="plain">\n')
            for person in page.people:
                when = f"the last {person.last}"  # the most days first, never their count
                parts.append(
                    f"<li>{self.link(escape(person.name), _person_path(person.person))}"
                    f' <span class="mute">{escape(when)}</span></li>\n'
                )
            parts.append("</ul>\n")
        else:
            parts.append('<p class="mute">nobody the record names</p>\n')
        if page.unplaced:
            parts.append(f'<p class="mute">and {page.unplaced} not yet placed</p>\n')
        if page.introductions:
            parts.append('<h2>Introductions</h2>\n<ul class="plain">\n')
            for intro in page.introductions:
                parts.append(
                    f'<li title="line {escape(intro.line)}">{escape(intro.by)} introduced'
                    f" {escape(', '.join(intro.introduced))}"
                    f' <span class="mute">on {escape(intro.day)}, “{escape(intro.subject)}”</span></li>\n'
                )
            parts.append("</ul>\n")
        parts.append("<h2>Documents <small>references, never copies</small></h2>\n")
        if page.documents:
            parts.append('<ol class="shelf">\n')
            for d in page.documents:
                parts.append(
                    f'<li title="line {escape(d.line)}"><span class="mute">{escape(d.day)}</span>'
                    f' <span class="badge">{escape(d.kind)}</span> {escape(d.name)}</li>\n'
                )
            parts.append("</ol>\n")
        else:
            parts.append('<p class="mute">none</p>\n')
        parts.append("<h2>Status lines</h2>\n")
        if page.history:
            parts.append('<ol class="shelf">\n')
            for s in page.history:
                text = escape(
                    f"{s.status} ({s.proposed_by or 'owner'})"
                    + (f": {s.reason}" if s.reason else "")
                    + orgs.portfolio_text(s.portfolio)
                )
                if not s.standing:
                    text = f'<s class="retracted">{text}</s> <span class="mute">retracted</span>'
                elif s.current:
                    text += ' <span class="mute">current</span>'
                day = f'<span class="mute">{escape(s.day)}</span>'
                parts.append(f'<li title="line {escape(s.line)}">{day} {text}</li>\n')
            parts.append("</ol>\n")
        else:
            parts.append(
                '<p class="mute">none this page may show</p>\n'
                if page.hidden
                else '<p class="mute">none yet</p>\n'
            )
        if report is not None:
            parts.append(self._org_queue_html(report, 1, into=org.id))
        parts.append(f"<p>{self.link('The Manifest', '/manifest')}</p>\n")
        return self.document(org.label, "".join(parts))

    def _org_item(self, item: orgs.Item) -> str:
        day = self.link(escape(item.day), f"/day/{item.day}")
        return (
            f'<li title="line {escape(item.line)}{DOT}{escape(item.source)}{DOT}by its {escape(item.via)}">'
            f'{day} <span class="badge">{escape(item.kind)}</span> {escape(item.what)}</li>\n'
        )

    def _org_acts(
        self,
        org: entities.Entity,
        status: entities.Status | None,
        portfolio: str | None,
        portfolios: Sequence[str],
    ) -> str:
        """The status form: what `logbook status org ORG DISPOSITION [--reason …] [--at DAY]
        [--portfolio …]` writes. The portfolio box shows the portfolio that holds the org, and a
        hidden field the same, so that a box left as it was writes no portfolio at all and an
        emptied one clears it (`_org_status`)."""
        current = None if status is None else status.status
        choices = "".join(
            f'<option value="{s}"{" selected" if s == current else ""}>{s}</option>'
            for s in entities.DISPOSITIONS[entities.ORG]
        )
        known = "".join(f'<option value="{escape(name)}">' for name in portfolios)
        shown = escape(portfolio or "")
        return (
            '<section class="acts">\n'
            f'<form class="act" method="post" action="{MANIFEST_STATUS}">'
            f'<input type="hidden" name="org" value="{escape(org.id)}">'
            f'<input type="hidden" name="back" value="{escape(_org_path(org.id))}">'
            f'<select name="status" aria-label="status">{choices}</select>'
            '<input type="text" name="reason" placeholder="why (passed and let-go need one)"'
            ' aria-label="reason" autocomplete="off">'
            '<input type="date" name="at" aria-label="the day you decided">'
            f'<input type="text" name="portfolio" value="{shown}" placeholder="portfolio (empty: none)"'
            ' aria-label="portfolio" list="portfolios" autocomplete="off">'
            f'<input type="hidden" name="portfolio_was" value="{shown}">'
            f'<datalist id="portfolios">{known}</datalist>'
            '<button name="act" value="status">Set status</button></form>\n'
            '<p class="mute">One <code>status/v1</code> line, tier 3, your reason on it and nowhere'
            " else, and the portfolio when you change it.</p>\n</section>\n"
        )

    def page_manifest_people(self) -> str:
        """The co-investor graph: everyone who appears with more than one org, the most orgs first,
        with the orgs they share and the tier of the lines that say so; then the anti-portfolio."""
        with self._review_lock:
            shelf = orgs.shelf_of(self.lb, self._org_record())
        graph = shelf.graph
        parts = [
            f"<h1>People across orgs <small>{orgs.plural(len(graph), 'person', 'people')}</small></h1>\n"
        ]
        if not graph:
            parts.append("<p>nobody appears with more than one org yet</p>\n")
        else:
            parts.append('<ol class="shelf">\n')
            for shared in graph:
                links = ", ".join(self.link(escape(o.label), _org_path(o.id)) for o in shared.orgs)
                name = self.link(f"<b>{escape(shared.name)}</b>", _person_path(shared.person))
                parts.append(
                    f'<li class="person"><p class="head">{name}'
                    f' <span class="mute">tier {shared.tier}</span></p>\n<p class="facts">{links}</p></li>\n'
                )
            parts.append("</ol>\n")
        passed = shelf.passed
        if passed:
            parts.append('<h2>passed <small>the anti-portfolio</small></h2>\n<ol class="shelf">\n')
            parts.extend(self._org_row(r, [x.org for x in shelf.rows]) for r in passed)
            parts.append("</ol>\n")
        parts.append(f"<p>{self.link('The Manifest', '/manifest')}</p>\n")
        return self.document("people across orgs", "".join(parts))

    # -- /ideas, /idea/<id> (RFC 0037 §7, §11) -------------------------------------------------------------

    def _idea_acts(self) -> bool:
        """Whether the Ideas pages offer and take their acts: a page the owner can write from (not an
        exported one) that reads tier 2, an idea's status's tier. `logbook serve` reads every tier."""
        return not self.static and (self.tiers is None or entities.TIER in self.tiers)

    def _idea_record(self) -> ideas.Record:
        """The ideas as these pages read them: through the site's gate, today the owner's day."""
        return self.shared(("ideas",), lambda: ideas.read(self.lb, self.tiers, self._today_of()))

    def page_ideas(self, page: str = "1") -> str:
        """The ideas the owner named, by stage (RFC 0037 §11: build, exploring, spark, built, killed, no
        status), the most recent touch first, each a link to its page with its evidence folded and its
        reason; the people it was discussed with counted, named only on its page. Then the review queue
        of `review idea`, its order, `PAGE_SIZE` a page, with its acts. One column, no table."""
        if not page.isdigit() or int(page) < 1:
            raise ValueError(f"page must be a number from 1, not {page!r}")
        with self._review_lock:  # the observed table is built once, as the other queues' are
            shelf = ideas.shelf_of(self._idea_record())
            report = self._review_of(entities.IDEA) if self._idea_acts() else None
        head = f"{_plural(len(shelf.rows), 'idea')}{DOT}{shelf.on}"
        parts = [f"<h1>Ideas {self.tier_small(head, shelf.tier)}</h1>\n"]
        if not shelf.rows:
            parts.append(
                "<p>no ideas named yet: name them below, from what Notion, the repositories, the calls and"
                " the tasks already hold, or with <code>logbook review idea</code></p>\n"
            )
        else:
            parts.append(
                '<p class="mute">The ideas you named, by stage, the most recent touch first. A touch is a'
                " line that reaches the idea through one of its refs: a Notion page under its root, its"
                " repository, a task or a call of its title; a bot's line never is. Who it was discussed with"
                " is on its own page.</p>\n"
            )
        for name, rows in shelf.grouped():
            parts.append(f'<h2>{escape(name)}</h2>\n<ol class="shelf">\n')
            parts.extend(self._idea_row(r, shelf.year) for r in rows)
            parts.append("</ol>\n")
        if report is not None:
            parts.append(self._idea_queue_html(report, int(page)))
        return self.document("ideas", "".join(parts))

    def _idea_row(self, r: ideas.Row, year: str) -> str:
        cls = ' class="stale"' if r.stale else ""
        link = self.link(f"<b>{escape(r.idea.label)}</b>", _idea_path(r.idea.id))
        head = [link, self._status_html(r.status, r.since)]
        if r.stale:
            head.append(f'<span class="stale-flag">stale: nothing since {escape(r.stale_since or "")}</span>')
        facts = ["no touch" if r.last is None else f"last touch {r.last.day} {r.last.what}"]
        if r.words:
            facts.append(f"{r.words:+,} words in {year}")
        facts.extend(r.repos)
        if r.people:
            facts.append(ideas.plural(r.people, "person", "people"))
        if r.days is not None:
            facts.append(f"{ideas.plural(r.days, 'day')} since spark")
        if r.titles:
            facts.append("titles " + ", ".join(f"“{t}”" for t in r.titles))
        out = [
            f'<li id="{escape(r.idea.id)}"{cls}><p class="head">{" ".join(head)}</p>\n',
            f'<p class="facts">{escape(DOT.join(facts))}</p>\n',
        ]
        reason = r.reason
        if reason is not None:
            out.append(f'<p class="reason">{escape(self._reason_text(r.status, reason))}</p>\n')
        items: list[Evidence] = []
        if r.last is not None:
            items.append((f"last touch, {r.last.kind} by its {r.last.via}", [r.last.line], r.last.day))
        if r.status is not None:
            items.append((f"{r.status.status}, the status line", [r.status.line], r.since))
        if reason is not None:
            items.append(("the reason's note", [reason.note], reason.day) if reason.note else ("", [], None))
        items.append(
            (f"{ideas.plural(r.touches, 'touch', 'touches')} in all, tier {r.tier} at most", [], None)
        )
        out.append(f"{self._evidence([i for i in items if i[0]])}</li>\n")
        return "".join(out)

    @staticmethod
    def _reason_text(status: entities.Status | None, reason: ideas.Reason) -> str:
        """The owner's words, and when a later status replaced the one they came with, which and when."""
        if status is not None and reason.line == status.line:
            return reason.reason
        return f"{reason.status} {reason.day}: {reason.reason}"

    def _idea_queue_html(self, report: entity_review.Report, page: int, into: str | None = None) -> str:
        """The review queue of `review idea`, or the part of it that would place something with the idea
        `into`: each proposal with its evidence folded and its acts, through the functions `review
        idea --accept`, `--name` and `--reject` call."""
        proposals = [p for p in report.proposals if into is None or (p.canonical and p.canonical.id == into)]
        if into is not None and not proposals:
            return ""
        title = "Proposed for this idea" if into is not None else "Name these ideas"
        counts = f"{_plural(len(proposals), 'proposal')}{DOT}{len(report.unplaced)} seen, not placed"
        out = [f'<h2 id="review">{title} <small>{escape(counts)}{DOT}{report.placed} placed</small></h2>\n']
        if not proposals:
            out.append(f'<p class="mute">{escape(_nothing_to_review(len(report.unplaced), "idea"))}</p>\n')
            return "".join(out)
        if into is None:
            out.append(
                '<p class="mute">What Notion pages, repositories, calls and tasks keep coming back to that is'
                " no idea of yours yet, proposed against the ideas you named or as a new one, as <code>review"
                " idea</code> ranks them. Accept writes what <code>--accept</code> writes, Name what"
                " <code>--name</code> writes, No what <code>--reject</code> writes, so the pair is never"
                " proposed again. A Notion row is proposed only when its <code>Type</code> is"
                " <code>Idea</code>.</p>\n"
            )
        size = PAGE_SIZE if into is None else max(1, len(proposals))  # an idea's own: one page, all
        pages = max(1, math.ceil(len(proposals) / size))
        n = min(page, pages)
        first = (n - 1) * size
        shown = proposals[first : first + size]
        back = _idea_path(into) if into is not None else f"/ideas?page={n}"
        out.append(f'<ol class="shelf queue" start="{first + 1}">\n')
        out.extend(self._idea_proposal(p, back) for p in shown)
        out.append("</ol>\n")
        if pages > 1:
            pager = [f"{first + 1}{EN_DASH}{first + len(shown)} of {len(proposals)}"]
            if n > 1:
                pager.insert(0, f'<a href="/ideas?page={n - 1}#review">← earlier</a>')
            if n < pages:
                pager.append(f'<a href="/ideas?page={n + 1}#review">more →</a>')
            out.append(f'<p class="pager">{DOT.join(pager)}</p>\n')
        return "".join(out)

    def _idea_proposal(self, p: entity_review.Proposal, back: str) -> str:
        o = p.observed
        shown = {"page": f"notion “{o.name}”", "title": f"title “{o.key[1]}”"}.get(o.key[0], o.key[1])
        into = (
            self.link(escape(p.canonical.label), _idea_path(p.canonical.id)) if p.canonical else "a new idea"
        )
        score = "new" if p.score is None else f"score {p.score}"
        seen = ", ".join(f"{kind} {count}" for kind, count in sorted(o.kinds.items()))
        items: list[Evidence] = [(why, [], None) for why in p.evidence if why != "new"]
        if p.call is not None:  # an idea a call's synthesis proposed: its name, and its words to answer
            shown = f"call “{p.call['name']}”"
            items.insert(0, (str(p.call["text"]), [], None))
        items.append((f"seen on {seen}, {o.first} {EN_DASH} {o.last}", [i for i, _t in o.samples], None))
        items.extend((f"named {label} ({count})", [], None) for label, count in o.labels.most_common())
        form = [
            f'<form class="act" method="post" action="{IDEAS_REVIEW}">',
            f'<input type="hidden" name="id" value="{escape(p.id)}">',
            f'<input type="hidden" name="back" value="{escape(back)}">',
        ]
        if p.canonical is None:
            form.append(
                f'<input type="text" name="name" value="{escape(o.name)}" aria-label="the idea\'s name"'
                ' autocomplete="off"><button name="act" value="name">Name</button>'
                '<button name="act" value="reject">No, not an idea</button>'
            )
        else:
            form.append(
                f'<button name="act" value="accept">Accept: {escape(p.canonical.label)}</button>'
                '<button name="act" value="reject">No, not this idea</button>'
            )
        form.append("</form>\n")
        return (
            f'<li class="proposal" id="{escape(p.id)}"><p class="head" title="{PROPOSED}">'
            f"<b>{p.number}.</b> {escape(shown)}"
            f' {ARROW} {into} <span class="mute">{escape(score)}</span></p>\n'
            f"{self._evidence(items)}{''.join(form)}</li>\n"
        )

    def page_idea(self, idea_id: str) -> str:
        """One idea (RFC 0037 §7): its refs, its status and reason, the status form, first said, every
        touch newest first (the newest `SHOWN`, the rest folded), the people it was discussed with by
        name, its documents as references, its title thread, the words by month, every status line,
        and the proposals that would place something with it."""
        with self._review_lock:
            page = ideas.page_of(self._idea_record(), idea_id)
            report = self._review_of(entities.IDEA) if self._idea_acts() else None
        idea = page.idea
        parts = [f"<h1>{escape(idea.label)} <small>idea{DOT}tier {page.tier}</small></h1>\n"]
        refs = ", ".join(v for _k, v in idea.refs)
        if refs:
            parts.append(f'<p class="mute refs">{escape(refs)}</p>\n')
        if page.status is not None:
            parts.append(f'<p class="head">{self._status_html(page.status, page.since)}</p>\n')
        else:
            parts.append('<p class="mute">no status yet</p>\n')
        if page.reason is not None:
            parts.append(f'<p class="reason">{escape(self._reason_text(page.status, page.reason))}</p>\n')
        if page.stale:
            parts.append(f'<p class="stale-flag">stale: nothing since {escape(page.stale_since or "")}</p>\n')
        if self._idea_acts():
            parts.append(self._idea_status_form(idea, page.status))
        if page.first is not None:
            since = "" if page.days is None else f"{DOT}{ideas.plural(page.days, 'day')} ago"
            parts.append(
                f'<p class="facts">first said {self.link(escape(page.first.day), f"/day/{page.first.day}")}'
                f" {escape(page.first.what)}{escape(since)}</p>\n"
            )
        parts.append(f"<h2>Timeline <small>{_plural(len(page.timeline), 'line')}</small></h2>\n")
        if not page.timeline:
            parts.append('<p class="mute">no line reaches it yet</p>\n')
        else:
            rows = [self._idea_item(i) for i in page.timeline]
            parts.append('<ol class="shelf">\n' + "".join(rows[:SHOWN]) + "</ol>\n")
            if rows[SHOWN:]:
                parts.append(
                    f"<details><summary>{EN_DASH} and {len(rows) - SHOWN} earlier</summary>\n"
                    f'<ol class="shelf">\n{"".join(rows[SHOWN:])}</ol>\n</details>\n'
                )
        parts.append("<h2>Discussed with</h2>\n")
        if page.people:
            parts.append('<ul class="plain">\n')
            for person in page.people:
                when = f"the last {person.last}"  # the most days first, never their count
                parts.append(
                    f"<li>{self.link(escape(person.name), _person_path(person.person))}"
                    f' <span class="mute">{escape(when)}</span></li>\n'
                )
            parts.append("</ul>\n")
        else:
            parts.append('<p class="mute">nobody the record names</p>\n')
        if page.unplaced:
            parts.append(f'<p class="mute">and {page.unplaced} not yet placed</p>\n')
        parts.append("<h2>Documents <small>references, never copies</small></h2>\n")
        if page.documents:
            parts.append('<ol class="shelf">\n')
            for d in page.documents:
                parts.append(
                    f'<li title="{escape(d.ref)}"><span class="mute">{escape(d.last)}</span>'
                    f' <span class="badge">{escape(d.kind)}</span> {escape(ideas.document_text(d))}</li>\n'
                )
            parts.append("</ol>\n")
        else:
            parts.append('<p class="mute">none</p>\n')
        if page.titles:
            parts.append('<h2>Title thread</h2>\n<ul class="plain">\n')
            parts.extend(f"<li>{escape(t)}</li>\n" for t in page.titles)
            parts.append("</ul>\n")
        if page.words:
            parts.append('<h2>Words <small>the Notion deltas, by month</small></h2>\n<ul class="plain">\n')
            parts.extend(f"<li>{escape(month)} {n:+,}</li>\n" for month, n in page.words.items())
            parts.append("</ul>\n")
        parts.append("<h2>Status lines</h2>\n")
        if page.history:
            parts.append('<ol class="shelf">\n')
            for s in page.history:
                text = escape(
                    f"{s.status} ({s.proposed_by or 'owner'})" + (f": {s.reason}" if s.reason else "")
                )
                if not s.standing:
                    text = f'<s class="retracted">{text}</s> <span class="mute">retracted</span>'
                elif s.current:
                    text += ' <span class="mute">current</span>'
                day = f'<span class="mute">{escape(s.day)}</span>'
                parts.append(f'<li title="line {escape(s.line)}">{day} {text}</li>\n')
            parts.append("</ol>\n")
        else:
            parts.append('<p class="mute">none yet</p>\n')
        if report is not None:
            parts.append(self._idea_queue_html(report, 1, into=idea.id))
        parts.append(f"<p>{self.link('Ideas', '/ideas')}</p>\n")
        return self.document(idea.label, "".join(parts))

    def _idea_item(self, item: ideas.Item) -> str:
        day = self.link(escape(item.day), f"/day/{item.day}")
        return (
            f'<li title="line {escape(item.line)}{DOT}{escape(item.source)}{DOT}by its {escape(item.via)}">'
            f'{day} <span class="badge">{escape(item.kind)}</span> {escape(item.what)}</li>\n'
        )

    def _idea_status_form(self, idea: entities.Entity, status: entities.Status | None) -> str:
        """The status form: what `logbook status idea IDEA DISPOSITION [--reason …] [--at DAY]` writes."""
        current = None if status is None else status.status
        choices = "".join(
            f'<option value="{s}"{" selected" if s == current else ""}>{s}</option>'
            for s in entities.DISPOSITIONS[entities.IDEA]
        )
        return (
            '<section class="acts">\n'
            f'<form class="act" method="post" action="{IDEAS_STATUS}">'
            f'<input type="hidden" name="idea" value="{escape(idea.id)}">'
            f'<input type="hidden" name="back" value="{escape(_idea_path(idea.id))}">'
            f'<select name="status" aria-label="status">{choices}</select>'
            '<input type="text" name="reason" placeholder="why, in your words (killed needs one)"'
            ' aria-label="reason" autocomplete="off">'
            '<input type="date" name="at" aria-label="the day you decided">'
            '<button name="act" value="status">Set status</button></form>\n'
            '<p class="mute">One <code>status/v1</code> line, tier 2; with a reason, first a note in your'
            " words, on the day and in search, as <code>status idea</code> writes them.</p>\n</section>\n"
        )

    def _write_ideas(self, path: str, form: Mapping[str, str]) -> Response:
        """An Ideas form, under the record's writer lock and never waiting for it: another command
        writing is the Library's one answer (`_busy`), and nothing is written (a head that moved under
        the act is a 409 too). The review acts on the proposal `id` (`act` `accept`, `name` with the
        field `name`, `reject`) through `entity_review.accept` and `reject`, what `review idea
        --accept`, `--name` and `--reject` call; an idea's status (`status`,
        `reason`, `at`) through `entity_status.write`, what `status idea IDEA DISPOSITION` calls. A
        proposal no longer in the queue, or an idea the record does not name, is a 409; an answer the
        record refuses a 400. Done, a 303 to `back` when it is one of the Ideas pages."""
        if not self._idea_acts():
            return self._error(
                403,
                "this page reads no tier 2, an idea's status's tier: it writes nothing; `logbook serve`"
                " reads every tier",
            )
        with self._write_lock, self._review_lock:
            try:
                with self.lb.writer(command="logbook serve", wait=False):
                    self.current()
                    if path == IDEAS_REVIEW:
                        return self._idea_review(form)
                    return self._idea_status(form)
            except HeadMoved as e:
                return self._error(409, str(e))
            except (
                entities.EntityError,
                stays.SettingsError,
                policy.PolicyError,
            ) as e:  # a setting, not the form
                return self._error(500, str(e))

    def _idea_review(self, form: Mapping[str, str]) -> Response:
        act, proposal_id = form.get("act", ""), form.get("id", "")
        if act not in ("accept", "name", "reject") or not proposal_id:
            return self._error(400, "the form names a proposal (id) and an act: accept, name or reject")
        report = entity_review.read(self.lb, entities.IDEA)
        found = [p for p in report.proposals if p.id == proposal_id]
        if not found:
            return self._error(
                409,
                f"{proposal_id} is not in the queue: answered already, or the page was older than the"
                " record; /ideas is the queue as it stands",
            )
        p = found[0]
        try:
            if act == "accept":
                entity_review.accept(self.lb, report, [(p, None)])
            elif act == "name":
                entity_review.accept(self.lb, report, [(p, form.get("name", ""))])
            else:
                entity_review.reject(self.lb, report, [p])
        except (entity_review.ReviewError, entities.EntityError) as e:
            return self._error(400, str(e))
        return Response(303, b"", location=_ideas_back(form.get("back"), "/ideas"))

    def _idea_status(self, form: Mapping[str, str]) -> Response:
        idea_id = form.get("idea", "")
        if idea_id not in ideas.named(self.lb):
            return self._error(
                409, "the form names no idea of this record: the page was older than the record"
            )
        reason = form.get("reason", "")
        at = form.get("at", "").strip()
        try:
            entity_status.write(
                self.lb,
                entities.IDEA,
                idea_id,
                form.get("status", ""),
                reason if reason.strip() else None,
                at or None,
            )
        except (entity_status.StatusError, entities.EntityError) as e:
            return self._error(400, str(e))
        return Response(303, b"", location=_ideas_back(form.get("back"), _idea_path(idea_id)))

    def _write_manifest(self, path: str, form: Mapping[str, str]) -> Response:
        """A Manifest form, under the record's writer lock and never waiting for it: another command
        writing is the Library's one answer (`_busy`), and nothing is written (a head that moved
        under the act is a 409 too). The review acts on the proposal `id` (`act` `accept`, `name`
        with the field `name`, `reject`) through `entity_review.accept` and `reject`, what `review
        org --accept`, `--name` and `--reject` call; an org's status (`status`, `reason`, `at`,
        `portfolio`) through `entity_status.write`, what `status org ORG DISPOSITION` calls. A
        proposal no longer in the queue, or an org the record does not name, is a 409; an answer the
        record refuses a 400. Done, a 303 to `back` when it is one of the Manifest's own pages."""
        if not self._acts():
            return self._error(
                403,
                "this page reads no tier 3, and an org's status, a no on a merchant and the queue's"
                " merchants are tier 3: it writes nothing; `logbook serve` reads every tier",
            )
        with self._write_lock, self._review_lock:
            try:
                with self.lb.writer(command="logbook serve", wait=False):
                    self.current()
                    if path == MANIFEST_REVIEW:
                        return self._org_review(form)
                    return self._org_status(form)
            except HeadMoved as e:
                return self._error(409, str(e))
            except (
                entities.EntityError,
                stays.SettingsError,
                policy.PolicyError,
            ) as e:  # a setting, not the form
                return self._error(500, str(e))

    def _org_review(self, form: Mapping[str, str]) -> Response:
        act, proposal_id = form.get("act", ""), form.get("id", "")
        if act not in ("accept", "name", "reject") or not proposal_id:
            return self._error(400, "the form names a proposal (id) and an act: accept, name or reject")
        report = entity_review.read(self.lb, entities.ORG)
        found = [p for p in report.proposals if p.id == proposal_id]
        if not found:
            return self._error(
                409,
                f"{proposal_id} is not in the queue: answered already, or the page was older than the"
                " record; /manifest is the queue as it stands",
            )
        p = found[0]
        try:
            if act == "accept":
                entity_review.accept(self.lb, report, [(p, None)])
            elif act == "name":
                entity_review.accept(self.lb, report, [(p, form.get("name", ""))])
            else:
                entity_review.reject(self.lb, report, [p])
        except (entity_review.ReviewError, entities.EntityError, assets.AssetError) as e:
            return self._error(400, str(e))
        return Response(303, b"", location=_back(form.get("back"), "/manifest"))

    def _org_status(self, form: Mapping[str, str]) -> Response:
        org_id = form.get("org", "")
        if org_id not in orgs.named(self.lb):
            return self._error(
                409, "the form names no org of this record: the page was older than the record"
            )
        reason = form.get("reason", "")
        at = form.get("at", "").strip()
        try:
            entity_status.write(
                self.lb,
                entities.ORG,
                org_id,
                form.get("status", ""),
                reason if reason.strip() else None,
                at or None,
                portfolio=_portfolio_asked(form),
            )
        except (entity_status.StatusError, entities.EntityError) as e:
            return self._error(400, str(e))
        return Response(303, b"", location=_back(form.get("back"), _org_path(org_id)))

    def page_assets(self) -> str:
        registry = assets.read(self.lb.root)
        body = "<h1>Assets</h1>\n"
        if not registry:
            body += f"<p>no assets registered ({escape(assets.ASSETS_FILE)}); `logbook assets add`</p>\n"
            return self.document("assets", body)
        named = places.read(self.lb.root)
        statuses = asset_status.read(self.lb, registry, named, self.now())
        tz = self.tz
        rows: list[list[Cell]] = []
        for status in statuses:
            asset, fix = status.asset, status.fix
            ids = ", ".join(f"{k} {v}" for k in assets.IDENTIFIERS if (v := getattr(asset, k)) is not None)
            row: list[Cell] = [escape(asset.id), escape(asset.kind), escape(asset.name), escape(ids)]
            if fix is None:
                row += [("no fix yet", ""), "", "", "", ""]
            else:
                near = "" if fix.near is None else f"near {fix.near[0]}, {_metres(fix.near[1])}"
                row += [
                    escape(_clock(fix.at, tz)),
                    (f"{fix.lat:.4f},{fix.lon:.4f}", "num"),
                    escape(near),
                    ("" if fix.speed_mps is None else f"{fix.speed_mps:.1f} m/s", "num"),
                    escape(asset_status.age_text(fix.age_s)),
                ]
            rows.append(row)
        whole = self._record_days()  # the days the Day and the front page give the record
        today = day_start.of(self.lb.meta).today(self.now()).isoformat()
        last = None if whole is None else whole[1]
        body += self._last_spoke("The record's last day is", last, today, "each fix's age here runs to now")
        body += _table(
            [
                "id",
                "kind",
                "name",
                "identifiers",
                "last fix",
                ("position", "num"),
                "near",
                ("speed", "num"),
                "age",
            ],
            rows,
        )
        return self.document("assets", body)

    def page_world(self, first: str | None, last: str | None) -> str:
        """`logbook export world`'s page, read as the export reads it by default (the `world` ceiling of
        the policy, the record's days or `from` and `to`): the same JSON, the same script, the
        Library's navigation above it and the policy in the header, not in the page."""
        found = world.library_page(
            self.lb,
            first,
            last,
            self.nav or "",
            self.airports,
            self._today_of(),
            self.header(),
            doors.ROOT + self.header_style(),
            self.tiers,
        )
        if found is None:
            return self.document(
                "world", "<h1>The world</h1>\n<p>the record has no day yet: nothing to draw</p>\n"
            )
        return found

    def _activity(self, first: str, last: str) -> list[dict[str, Any]]:
        """`Index.activity` of the record as it stands, read once per window: the page moves with the
        clock, what it counts only with the head. Through the page's gate, of the lines at its tiers
        alone (`gaps.activity_through`): a source, a count, a silence or a missing day never rests on
        a line above it."""
        if self.tiers is not None:
            gate = tuple(sorted({int(t) for t in self.tiers}))
            return self.shared(
                ("activity", first, last, *map(str, gate)),
                lambda: gaps.activity_through(self.lb, first, last, gate),
            )
        return self.shared(("activity", first, last), lambda: gaps.activity_of(self.lb, first, last))

    def page_gaps(self, since: str | None) -> str:
        data = gaps.report(self.lb, since=since, activity=self._activity, instant=self.now())
        tz = ZoneInfo(data["timezone"])
        body = (
            "<h1>Gaps <small>where each source went quiet</small></h1>\n"
            f'<form class="window" action="/gaps" method="get">'
            f'<label>since <input type="date" name="since" value="{escape(data["since"] or "")}"></label> '
            "<button>show</button></form>\n"
        )
        if not data["sources"]:
            body += "<p>no lines</p>\n"
            return self.document("gaps", body)
        rows: list[list[Cell]] = []
        for s in data["sources"]:
            if s["lines"] == 0:
                rows.append([escape(s["source"]), ("0", "num"), "", "", "no lines", ("0", "num"), ""])
                continue
            silence = s["silence"]
            if silence["to"] is None:
                stretch = f"{gaps.duration(silence['seconds'])} since {_clock(silence['from'], tz)}"
            else:
                ends = f"{_clock(silence['from'], tz)} {ARROW} {_clock(silence['to'], tz)}"
                stretch = f"{gaps.duration(silence['seconds'])} {ends}"
            missing = s["missing_days"]
            rows.append(
                [
                    (escape(s["source"]), "at"),  # kept whole: a source's name, its days and clocks
                    _num(s["lines"]),
                    (escape(_clock(s["first"], tz)), "at"),
                    (escape(_clock(s["last"], tz)), "at"),
                    (escape(stretch), "at"),
                    _num(len(missing)),
                    ", ".join(
                        f'<span class="run">{escape(r)}</span>' for r in gaps.runs(missing).split(", ")
                    ),
                ]
            )
        newest = max(s["last"] for s in data["sources"] if s["lines"])
        body += self._last_spoke(
            "The record's last line is from",
            day_start.of(self.lb.meta).day_of(newest),
            data["today"],
            f"every silence and every missing day here runs to today, {data['today']}",
        )
        body += _table(
            ["source", ("lines", "num"), "first", "last", "longest silence", ("missing days", "num"), ""],
            rows,
        )
        span = f"since {data['since']}" if data["since"] else "since each source's first line"
        read = "" if self.tiers is None else f" at {self.gate_words()}"
        body += (
            f'<p class="mute">{escape(span)}, today {escape(data["today"])} ({escape(data["timezone"])});'
            f" counted through the index, every line{escape(read)}, retracted or not</p>\n"
        )
        return self.document("gaps", body)


# -- the Day's rows ---------------------------------------------------------------------------------------


def _entry_html(
    entry: Mapping[str, Any],
    tz: ZoneInfo,
    inside: bool = False,
    expanded: bool = False,
    name_this: Callable[[Mapping[str, Any]], str] | None = None,
    syntheses: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    star: Toggle | None = None,
    photos: Mapping[str, str] | None = None,
    rows: Rows | None = None,
) -> str:
    """One timeline row: the clock, the kind, what it was; then an `aboard` entry's inner rows;
    then, behind a toggle, the attachments by name and the company. The grammar is `day.rows`'.
    `name_this` gives a stay printed as coordinates its link to the Places page; `syntheses` (by
    transcript line, `day.syntheses_of`) put a call's synthesis under the call, behind a toggle of its
    own, or the policy's row for one the `dream` entry withholds; `star` gives a row that is a line
    its star (a stay or a move is derived, not a line, and has none; a synthesis is a model's draft
    and has none); `photos` names the photos a row counts, each with its star; `rows` gives a row that
    is a line its link to the line as written and a row's photos their strip under it (`Rows`)."""
    if entry["kind"] == day_reader.FLIGHT:
        route = f"{entry['carrier']} {entry['number']}  {entry['from']} {ARROW} {entry['to']}"
        clock = day_reader.span_text(entry["start"], entry["end"], tz)
        line = str(entry["line"])
        return (
            f'<li class="row flight" id="{_row_id(line)}" title="line {escape(line)}">'
            f'<span class="clock">{escape(clock)}</span> <span class="kind">flight</span> '
            f"{escape(route)}{DOT}{escape(str(entry['evidence']))}"
            f"{star([line], False) if star is not None else ''}{rows.raw([line]) if rows is not None else ''}"
            "</li>\n"
        )
    clock = day_reader.span_text(entry["within_day"]["start"], entry["within_day"]["end"], tz, clip=True)
    kind = day_reader.GAP if entry["gap"] else str(entry["kind"])
    parts: list[str] = []
    if entry["kind"] == day_reader.ABOARD:
        asset = entry["asset"]
        head = asset["name"] + (f" ({asset['kind']})" if asset["kind"] else "")
        parts = [head, day_reader.duration_text(entry["within_day"]["duration_s"])]
    elif entry["kind"] == stays.MOVE:
        parts = [day_reader.duration_text(entry["within_day"]["duration_s"])]
        if entry["gap"]:
            parts.append("no points")
            parts.append(day_reader.distance_text(entry["distance_m"] or 0))
        else:
            parts.insert(0, day_reader.distance_text(entry["distance_m"] or 0))
            parts.append(entry["mode"] or "mode unknown")
            if entry["airports"]:
                parts.append(f"{entry['airports'][0]} {ARROW} {entry['airports'][1]}")
            if entry.get("aboard") and not inside:
                parts.append(f"aboard {entry['aboard']}")
    else:
        parts = [str(entry["where"]), day_reader.duration_text(entry["within_day"]["duration_s"])]
        if entry.get("aboard") and not inside:
            parts.append(f"aboard {entry['aboard']}")
    counts = day_reader.counts(entry.get("attached"))
    company = entry.get("with") or {}
    confirmed, proposed = company.get("confirmed") or [], company.get("proposed") or []
    if not counts and not confirmed and not proposed and entry["kind"] == stays.STOP and not inside:
        parts.append("nothing attached")
    out = [
        f'<li class="row {escape(kind)}"><span class="clock">{escape(clock)}</span> '
        f'<span class="kind">{escape(kind)}</span> {escape(DOT.join(parts))}'
        f"{name_this(entry) if name_this is not None else ''}"
    ]
    if entry.get("inside"):
        out.append('\n<ol class="inside">\n')
        out.extend(
            _entry_html(
                {**s, "attached": None, "with": None},
                tz,
                inside=True,
                expanded=expanded,
                name_this=name_this,
                star=star,
                photos=photos,
                rows=rows,
            )
            for s in entry["inside"]
        )
        out.append("</ol>")
    if counts or confirmed or proposed:
        summary = ", ".join(_plural(n, noun) for n, noun in counts)
        if confirmed or proposed:
            n = len(confirmed) + len(proposed)
            summary = f"{summary}{DOT}with {n}" if summary else f"with {n}"
        out.append(f"\n<details{' open' if expanded else ''}><summary>{escape(summary)}</summary>\n")
        out.append(_attached_html(entry.get("attached"), tz, syntheses, expanded, star, photos, rows))
        if confirmed or proposed:
            text = ", ".join(day_reader.companion_text(c) for c in confirmed)
            more = ", ".join(day_reader.companion_text(c) for c in proposed)
            if more:
                text = f"{text}{DOT}proposed {more}" if text else f"proposed {more}"
            out.append(f'<p class="with">with {escape(text)}</p>\n')
        if company.get("on_call"):
            text = ", ".join(day_reader.companion_text(c) for c in company["on_call"])
            out.append(f'<p class="with">{present.ON_CALL} {escape(text)}</p>\n')
        out.append("</details>")
    if rows is not None and entry.get("attached"):
        out.append(rows.strip(entry["attached"]["photos"]["lines"]))
    out.append("</li>\n")
    return "".join(out)


def _reflection_html(item: Mapping[str, Any], tz: ZoneInfo) -> str:
    """The reflection: when it was recorded and by which source, then the words, a paragraph each."""
    paragraphs = "".join(
        f"<p>{escape(text)}</p>\n" for text in str(item["text"]).splitlines() if text.strip()
    )
    when = f"{_clock(str(item['at']), tz)}{DOT}{item['source']}"
    return (
        f'<h2>Reflection</h2>\n<div class="reflection" title="line {escape(str(item["line"]))}">\n'
        f'<p class="mute">{escape(when)}</p>\n{paragraphs}</div>\n'
    )


def _owner_html(
    data: Mapping[str, Any], star: Toggle | None = None, raw: Callable[[Sequence[str]], str] | None = None
) -> str:
    """RFC 0036 on the Day: the reviews made on the day, the goal's current text beside each, and
    `written` when it was written later; then the goal and chapter lines written on the day, marked
    when superseded. Nothing on a day with none. Each is the owner's line and carries its star
    (`star`); a superseded one only while it is starred, since a star names the line that stands; and
    its link to the line as written (`raw`)."""
    parts: list[str] = []
    if data.get("reviews"):
        parts.append('<h2>Reviews</h2>\n<ul class="unplaced">\n')
        for row in data["reviews"]:
            text = goals.review_row_text(row, str(data["day"]), str(data["tz"]))
            line = str(row["line"])
            mark = (star([line], False) if star is not None else "") + (
                raw([line]) if raw is not None else ""
            )
            parts.append(f'<li id="{_row_id(line)}" title="line {escape(line)}">{escape(text)}{mark}</li>\n')
        parts.append("</ul>\n")
    rows = [
        *(("goal", row, goals.goal_text(row)) for row in data.get("goals") or ()),
        *(("chapter", row, chapter.row_text(row)) for row in data.get("chapters") or ()),
    ]
    if rows:
        parts.append('<h2>Goals and chapters</h2>\n<ul class="unplaced">\n')
        for kind, row, text in rows:
            mark = f"{DOT}superseded" if row.get("superseded") else ""
            line = str(row["line"])
            starred = star([line], bool(row.get("superseded"))) if star is not None else ""
            starred += raw([line]) if raw is not None else ""
            parts.append(
                f'<li id="{_row_id(line)}" title="line {escape(line)}"><span class="kind">{kind}</span> '
                f"{escape(text + mark)}{starred}</li>\n"
            )
        parts.append("</ul>\n")
    return "".join(parts)


def _draft_html(draft: Mapping[str, Any], star: Toggle | None = None) -> str:
    """The standing draft of the day (RFC 0036) above the timeline: headed as a draft, one
    paragraph per segment with its evidence ids (the whole id on hover), an unsupported segment a
    muted block marked with the word, never run into the prose around it; then the events it
    proposes, a proposed one greyed and marked, a confirmed one plain with the line it became (the
    event itself is in the timeline, among the day's events). A draft is a model's proposal and
    takes no star (`star`): the confirmed one carries the star of the event line it became."""
    return (
        f'<h2>Draft</h2>\n<p class="mute">{escape(drafts.head_text(draft))}</p>\n<div class="draft">\n'
        f"{_draft_body(draft, star)}</div>\n"
    )


def _draft_folded(draft: Mapping[str, Any]) -> str:
    """The standing draft of a unit other than the day (a journey), folded under its head: a
    proposal until the owner confirms it, never shown open as if it were the record."""
    return (
        f'<details class="draft"><summary>{escape(drafts.head_text(draft))}</summary>\n<div class="draft">\n'
        f"{_draft_body(draft)}</div>\n</details>\n"
    )


def _draft_body(draft: Mapping[str, Any], star: Toggle | None = None) -> str:
    """A draft's segments, one paragraph each with its evidence ids (the whole id on hover); an
    unsupported one a muted block marked with the word and why, never run into the prose; then the
    events it proposes and the earlier drafts."""
    parts: list[str] = []
    for segment in draft["segments"]:
        label = escape(drafts.PART_LABELS.get(str(segment.get("part")), "")) if segment.get("part") else ""
        head = f'<span class="kind">{label}</span> ' if label else ""
        if segment["supported"]:
            ids = ", ".join(
                f'<span class="id" title="line {escape(e)}">{escape(drafts.short_id(e))}</span>'
                for e in segment["evidence"]
            )
            parts.append(
                f'<p class="segment">{head}{escape(segment["text"])}'
                f" <small>{drafts.EVIDENCE} [{ids}]</small></p>\n"
            )
        else:
            why = f": {escape(str(segment['why']))}" if segment.get("why") else ""
            parts.append(
                f'<p class="segment unsupported mute">{head}~ {escape(segment["text"])}'
                f" <small>{drafts.UNSUPPORTED}{why}</small></p>\n"
            )
    if draft.get("proposals"):
        parts.append('<ul class="proposals">\n')
        parts.extend(_proposal_html(p, star) for p in draft["proposals"])
        parts.append("</ul>\n")
    if draft.get("earlier"):
        earlier = ", ".join(escape(drafts.short_id(e)) for e in draft["earlier"])
        parts.append(f'<p class="mute">earlier drafts: {earlier}</p>\n')
    return "".join(parts)


def _proposal_html(p: Mapping[str, Any], star: Toggle | None = None) -> str:
    """One proposed event: greyed and marked `proposed` with its evidence ids until the owner accepts
    it (`day sign --accept N`), then plain and marked with the event line it became, and that line's
    star (`star`); muted and marked `unsupported` when its evidence is no longer on the day. A
    proposal is the model's and takes no star until the owner has made it a line."""
    label = (
        f"{p.get('kind') or drafts.EVENT} {int(p['number'])}"  # after the words: a text may open with a name
    )
    head = f'{escape(drafts.proposal_text(p))} <span class="kind">({escape(label)})</span>'
    confirmed = p.get("confirmed")
    if confirmed:
        line = escape(str(confirmed["line"]))
        mark = star([str(confirmed["line"])], False) if star is not None else ""
        return (
            f'<li class="proposal confirmed" title="line {line}">{head}'
            f" <small>confirmed as #{int(confirmed['seq'])}</small>{mark}</li>\n"
        )
    if not p["supported"]:
        why = f": {escape(str(p['why']))}" if p.get("why") else ""
        return f'<li class="proposal unsupported mute">{head} <small>{drafts.UNSUPPORTED}{why}</small></li>\n'
    ids = ", ".join(
        f'<span class="id" title="line {escape(e)}">{escape(drafts.short_id(e))}</span>'
        for e in p["evidence"]
    )
    return f'<li class="proposal proposed mute">{head} <small>proposed [{ids}]</small></li>\n'


def _withheld_html(row: Mapping[str, Any], heading: bool = True) -> str:
    """A standing draft the `dream` entry no longer allows (`drafts.withheld_json`): one muted line
    that says so and why, and nothing of what the draft says; under the Draft heading of an earlier
    draft the entry does allow, when the Day shows one. A journey's row and page carry it without a
    heading, after the folded draft the entry does allow, when there is one."""
    line = escape(str(row["line"]))
    head = "<h2>Draft</h2>\n" if heading else ""
    return f'{head}<p class="mute" title="line {line}">{escape(drafts.withheld_text(row))}</p>\n'


def _synthesis_html(block: Mapping[str, Any], expanded: bool = False) -> str:
    """A call's synthesis (RFC 0036, `transcript synthesize`) under the call's row, behind a toggle
    closed unless the page is expanded: the summary says what it holds and which model wrote it;
    inside, one paragraph per segment, actions on top, an action with its assignee and due hint, each
    with where in the call it rests (the line on hover), an unsupported one a muted block marked with
    the word, never run into the prose around it. A synthesis the `dream` entry no longer allows
    (`drafts.withheld_json`) is one muted line that says so and why, and nothing of what it says."""
    if drafts.is_withheld(block):
        line = escape(str(block["line"]))
        return f'\n<p class="synthesis mute" title="line {line}">{escape(drafts.withheld_text(block))}</p>'
    parts = [
        f'\n<details class="synthesis"{" open" if expanded else ""}>'
        f"<summary>{escape(drafts.synthesis_summary(block))}</summary>\n"
    ]
    for segment in block["segments"]:
        label = drafts.SYNTHESIS_LABELS.get(str(segment.get("part")), "")
        head = f'<span class="kind">{escape(label)}</span> ' if label else ""
        assigned = drafts.assignment_text(segment)
        who = f" <em>{escape(assigned)}</em>" if assigned else ""
        if segment["supported"]:
            line = escape(str(block["transcript"]))
            where = f' <small title="line {line}">[{escape(drafts.where_text(segment))}]</small>'
            parts.append(f'<p class="segment">{head}{escape(segment["text"])}{who}{where}</p>\n')
        else:
            why = f": {escape(str(segment['why']))}" if segment.get("why") else ""
            parts.append(
                f'<p class="segment unsupported mute">{head}~ {escape(segment["text"])}{who}'
                f" <small>{drafts.UNSUPPORTED}{why}</small></p>\n"
            )
    parts.append("</details>")
    return "".join(parts)


def _attached_html(
    attached: Mapping[str, Any] | None,
    tz: ZoneInfo,
    syntheses: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    expanded: bool = False,
    star: Toggle | None = None,
    photos: Mapping[str, str] | None = None,
    rows: Rows | None = None,
) -> str:
    """A row's attachments, one item each, its star after it (`star`) and its link to its line
    (`rows`), then a call's synthesis under it, which has none; a keeper's row carries a star only
    while it is one, and the photos a row counts are named, each with its own; a Drive file's edits
    are one item (`_drive_folded`)."""
    if not attached:
        return ""
    raw = rows.raw if rows is not None else (lambda ids: "")
    items: list[tuple[str, str, Sequence[str]]] = []  # kind, text, the lines it points at
    for e in _drive_folded(attached["events"], rows.lines if rows is not None else {}, "start"):
        items.append(("event", day_reader.event_text(e, tz) + day_reader.sources_text(e), e["lines"]))
    for t in attached["transcripts"]:
        items.append(("transcript", t["title"] + day_reader.voices_text(t), [t["line"]]))
    for n in attached["notes"]:
        items.append(("note", n["text"], [n["line"]]))
    for m in attached["mail"]:
        items.append(("mail", f"{m['subject']} ({_plural(m['messages'], 'message')})", m["lines"]))
    for c in attached["calls"]:
        items.append(("call", day_reader.call_text(c), [c["line"]]))
    for k in attached["keepers"]:
        items.append(("keeper", f"{k['name']} ({k['lane']})", [k["line"]]))
    for key, noun in (("messages", "message"), ("photos", "photo")):
        if attached[key]["count"]:
            items.append((key, _plural(attached[key]["count"], noun), attached[key]["lines"]))
    if not items:
        return ""
    out = ['<ul class="attached">\n']
    for kind, text, lines in items:
        title = " ".join(lines[:3]) + (" …" if len(lines) > 3 else "")
        blocks = (syntheses or {}).get(lines[0], []) if kind == "transcript" and lines else []
        mark, named = "", ""
        if star is not None and kind not in ("messages", "photos"):
            mark = star(lines, kind == "keeper")
        if kind != "messages":
            mark += raw(lines[:1]) if kind != "photos" else ""
        if star is not None and kind == "photos" and photos:
            named = ": " + ", ".join(
                f'<span id="{_row_id(id_)}">{escape(photos[id_])}{star([id_], False)}{raw([id_])}</span>'
                for id_ in lines
                if id_ in photos
            )
        anchor = f' id="{_row_id(lines[0])}"' if lines and kind not in ("messages", "photos") else ""
        talk = (
            _conversations_html(attached[kind].get("conversations"), tz, raw, expanded)
            if kind == "messages"
            else ""
        )
        out.append(
            f'<li{anchor} title="{escape(_plural(len(lines), "line"))}: {escape(title)}">'
            f'<span class="kind">{escape(kind)}</span> {escape(text)}{named}{mark}{talk}'
            f"{''.join(_synthesis_html(block, expanded) for block in blocks)}</li>\n"
        )
    out.append("</ul>\n")
    return "".join(out)


def _conversations_html(
    found: Sequence[Mapping[str, Any]] | None,
    tz: ZoneInfo,
    raw: Callable[[Sequence[str]], str],
    expanded: bool,
) -> str:
    """A row's messages by conversation (`day.conversations`), each folded under who it was with, the
    network and how many; inside, the messages in time order (`_message_html`). A conversation of
    more than `LONG_CONVERSATION` shows its first `SHOWN_MESSAGES` and folds the rest under "show
    all N". Every fold closed, unless the page is `?open=1`."""
    if not found:
        return ""
    is_open = " open" if expanded else ""
    out = ['\n<ul class="conversations">\n']
    for c in found:
        said = f"{c['counterpart']}{DOT}{c['network']}{DOT}{_plural(int(c['count']), 'message')}"
        items = [_message_html(m, tz, raw) for m in c["messages"]]
        shown, rest = (
            (items[:SHOWN_MESSAGES], items[SHOWN_MESSAGES:])
            if len(items) > LONG_CONVERSATION
            else (items, [])
        )
        out.append(
            f'<li><details class="conversation"{is_open}><summary>{escape(said)}</summary>\n'
            f'<ol class="messages">\n{"".join(shown)}</ol>\n'
        )
        if rest:
            out.append(
                f'<details class="all"{is_open}><summary>show all {int(c["count"]):,}</summary>\n'
                f'<ol class="messages">\n{"".join(rest)}</ol>\n</details>\n'
            )
        out.append("</details></li>\n")
    out.append("</ul>")
    return "".join(out)


def _message_html(m: Mapping[str, Any], tz: ZoneInfo, raw: Callable[[Sequence[str]], str]) -> str:
    """One message: the clock, sent or received, who wrote it in a group, the text as far as
    `day.TEXT_CHARS` (cut with an ellipsis), and the link to its line, where the whole of it is."""
    way = "sent" if m["from_me"] else "received"
    who = f'<span class="who">{escape(str(m["who"]))}</span>: ' if m.get("who") else ""
    return (
        f'<li class="message"><span class="clock">{_hm(str(m["at"]), tz)}</span> '
        f'<span class="way">{way}</span> {who}{escape(str(m["text"]))}{raw([m["line"]])}</li>\n'
    )


def _held_html(
    data: Mapping[str, Any], tz: ZoneInfo, raw: Callable[[Sequence[str]], str], expanded: bool
) -> str:
    """ "Everything this day held", at the foot of the Day: every line of the day (`day.hold`), a table
    per source in the sources row's order, its lines in time order, each the clock, the kind, one
    line of what it was and the link to its line; folded, the counts per source on its summary, as
    the sources row has them. Closed, unless the page is `?open=1`. Nothing on a day with no line."""
    rows = data.get("held") or []
    if not rows:
        return ""
    by: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        by.setdefault(str(row["source"]), []).append(row)
    counts = DOT.join(f"{s['source']} {int(s['lines']):,}" for s in data["sources"])
    out = [
        f'<section class="held">\n<details class="held"{" open" if expanded else ""}>'
        f"<summary>{escape(f'Everything this day held{DOT}{counts}')}</summary>\n"
    ]
    for source in [*(str(s["source"]) for s in data["sources"]), *by]:
        found = by.pop(source, None)
        if not found:
            continue
        out.append(f"<h3>{escape(source)} <small>{escape(_plural(len(found), 'line'))}</small></h3>\n")
        cells: list[list[Cell]] = [
            [
                (_hm(str(row["at"]), tz), "at"),
                f'<span class="kind">{escape(str(row["kind"]))}</span>',
                f"{escape(str(row['what']))}{'' if row.get('withheld') else raw([row['line']])}",
            ]
            for row in found
        ]
        out.append(_table([("at", "at"), "kind", "what"], cells))
    out.append("</details>\n</section>\n")
    return "".join(out)


def _drafted(row: Mapping[str, Any]) -> bool:
    """Whether a sources row or a held row is a model's: its source is `model:<name>`
    (`drafts.SOURCE_PREFIX`)."""
    return str(row.get("source") or "").startswith(drafts.SOURCE_PREFIX)


@functools.lru_cache(maxsize=8192)
def _hm(stamp: str, tz: ZoneInfo) -> str:
    """The local clock of a stamp, escaped, once: a busy day's message is on the page twice, under its
    row and in "Everything this day held"."""
    return escape(day_reader.span_text(stamp, None, tz))


def _row_id(line: str) -> str:
    """The id of the row a line is listed in, the anchor a star's form comes back to."""
    return "l-" + re.sub(r"[^A-Za-z0-9-]", "", line)


DRIVE = "drive"  # the source of `sync drive`'s lines: a file's activities of an hour, one line with a count
DRIVE_NOUNS = {  # `extra.activity` → what the folded row counts
    "edit": "edit",
    "comment": "comment",
    "rename": "rename",
    "move": "move",
    "share": "share",
    "create": "creation",
    "trash": "trashing",
    "delete": "deletion",
    "restore": "restore",
}


def _drive_file(item: Mapping[str, Any], lines: Mapping[str, Line]) -> tuple[str, str] | None:
    """(the file's id, its name) of a Day item whose line is a Drive line (`sync drive`), else None."""
    ids = item.get("lines") or [item.get("line")]
    line = lines.get(str(ids[0])) if ids else None
    if line is None or line.get("source") != DRIVE or line.get("kind") != "event":
        return None
    extra = (line.get("payload") or {}).get("extra")
    file = extra.get("file") if isinstance(extra, dict) else None
    if not isinstance(file, dict) or not isinstance(file.get("id"), str) or not file["id"]:
        return None
    return file["id"], str(file.get("name") or file["id"])


def _drive_folded(
    items: Sequence[Mapping[str, Any]], lines: Mapping[str, Line], start: str
) -> list[Mapping[str, Any]]:
    """A Day's items (a row's events, or the unplaced, whose start is under `start`) with the many
    lines of one Drive file read as one item where the first of them was: `sync drive` writes a line
    per file, hour and activity, so a morning of editing is several; folded, the item is the file's
    name and what was done to it, counted (`Budget 2027 · 5 edits, 2 comments`), from the first
    start to the last end, standing for every line (its star and its link name the first). The fold
    is the page's alone: `logbook day` and the JSON list each line, as Notion's backfill folds in
    the reader (`events.backfilled`) and these do not. An item no other line of its file joins
    stays as it is."""
    groups: dict[str, list[int]] = {}
    for n, item in enumerate(items):
        found = _drive_file(item, lines)
        if found is not None:
            groups.setdefault(found[0], []).append(n)
    out: list[Mapping[str, Any]] = []
    for n, item in enumerate(items):
        found = _drive_file(item, lines)
        if found is None or len(groups[found[0]]) == 1:
            out.append(item)
            continue
        if groups[found[0]][0] != n:
            continue
        members = [items[i] for i in groups[found[0]]]
        ids = [str(i) for m in members for i in (m.get("lines") or [m["line"]])]
        counts: dict[str, int] = {}
        for id_ in ids:
            extra = ((lines.get(id_) or {}).get("payload") or {}).get("extra") or {}
            activity = str(extra.get("activity") or "edit")
            count = extra.get("count")
            counts[activity] = counts.get(activity, 0) + (
                count if isinstance(count, int) and count > 0 else 1
            )
        said = ", ".join(_plural(c, DRIVE_NOUNS.get(a, a)) for a, c in counts.items())
        ends = [str(m.get("end") or m[start]) for m in members]
        out.append(
            {
                **item,
                "title": f"{found[1]}{DOT}{said}",
                start: min(str(m[start]) for m in members),
                "end": max(ends, key=_instant),
                "line": ids[0],
                "lines": ids,
            }
        )
    return out


TRACK_W, TRACK_PAD = 320, 18


def _track_svg(timeline: Sequence[Mapping[str, Any]]) -> str:
    """The day's track on a plain canvas, drawn here from the record's own coordinates: the timeline's
    stays and stops with a position (an `aboard` entry by its own, when it has one) as dots numbered
    in the timeline's order, the stays at one point one dot, and the move between two of them a
    straight line, dashed where the track has a gap, a flight or a stay with no position between;
    an equirectangular projection about their mean latitude and a scale bar. No tile, no image, no
    fetch; nothing on a day with no stay that has a position."""
    located: list[tuple[int, float, float]] = []
    links: list[tuple[int, int, bool]] = []
    broken = False
    for entry in timeline:
        if entry["kind"] == day_reader.FLIGHT or entry.get("gap"):
            broken = True
            continue
        if entry["kind"] == stays.MOVE:
            continue
        if entry.get("lat") is None or entry.get("lon") is None:
            broken = True  # a stay with no position: what lies between is not drawn as one move
            continue
        located.append((len(located) + 1, float(entry["lat"]), float(entry["lon"])))
        if len(located) > 1:
            links.append((len(located) - 2, len(located) - 1, broken))
        broken = False
    if not located:
        return ""
    k = math.cos(math.radians(sum(lat for _, lat, _ in located) / len(located)))
    xs = [lon * k for _, _, lon in located]
    ys = [-lat for _, lat, _ in located]
    inner = TRACK_W - 2 * TRACK_PAD
    scale = inner / max(max(xs) - min(xs), (max(ys) - min(ys)) * 2, 0.005)  # px per degree; 500 m at least
    height = max(120, min(240, round((max(ys) - min(ys)) * scale) + 2 * TRACK_PAD))
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    at = [
        (round((x - cx) * scale + TRACK_W / 2), round((y - cy) * scale + height / 2))
        for x, y in zip(xs, ys, strict=True)
    ]
    out = [f'<svg class="track" viewBox="0 0 {TRACK_W} {height}" role="img" aria-label="the day\'s track">']
    for a, b, gap in links:
        (x1, y1), (x2, y2) = at[a], at[b]
        if (x1, y1) != (x2, y2):
            out.append(f'<line{' class="gap"' if gap else ""} x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/>')
    dots: dict[tuple[int, int], list[int]] = {}
    for (n, _, _), point in zip(located, at, strict=True):
        dots.setdefault(point, []).append(n)
    for x, y in dots:
        out.append(f'<circle cx="{x}" cy="{y}" r="5"/>')
    for (x, y), numbers in dots.items():
        anchor, tx = ("end", x - 8) if x > TRACK_W * 0.7 else ("start", x + 8)
        label = ", ".join(str(n) for n in numbers)
        out.append(f'<text x="{tx}" y="{y + 4}" text-anchor="{anchor}">{label}</text>')
    km = 111.2 / scale * (TRACK_W / 4)
    bar_km = max(
        (b for b in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000) if b <= km), default=0.1
    )
    bar = bar_km / 111.2 * scale
    out.append(f'<line x1="8" y1="{height - 8}" x2="{8 + bar:.1f}" y2="{height - 8}"/>')
    out.append(f'<text x="8" y="{height - 12}">{bar_km:g} km</text>')
    out.append("</svg>\n")
    return "".join(out)


def _trip_row(trip: trips.Trip, rd: reading.Reading, dates: str) -> list[Cell]:
    nights = _plural(trip.nights, "night")
    if trip.asset:
        asset = rd.assets.get(trip.asset)
        nights += f" aboard {asset.name if asset else trip.asset}"
    if trip.in_transit:
        nights += f" ({trip.in_transit} in transit)"
    flights = []
    for label, found in (("in", trip.flights_in), ("out", trip.flights_out)):
        for f in found:
            name = f"{f['carrier']} {f['number']} " if f["number"] else ""
            flights.append(f"{label} {name}{f['from']} {ARROW} {f['to']}")
    return [
        (dates, "day"),
        escape(nights),
        escape(f" {ARROW} ".join(trips.route_names(trip.route)))
        if trip.route
        else '<span class="mute">unknown</span>',
        escape(", ".join(flights)),
        escape(", ".join(trip.places)),
        escape(", ".join(c.name for c in trip.people)),
    ]


# -- the spot's canvas ------------------------------------------------------------------------------------

SVG_W, SVG_H = 160, 104


def _spot_svg(p: places_review.Proposal) -> str:
    """A dot on a plain canvas, drawn here: the cluster at the centre with the radius accepting it
    would write, and the nearest named place (within 5 km) as a ring where it lies, or at the edge
    in its direction when it is off the canvas, with its name and distance. No tile, no fetch."""
    cx, cy = SVG_W / 2, SVG_H / 2
    half_m = max(p.radius_m * 2.5, 150.0)
    near = p.nearest if p.nearest is not None and p.nearest[1] <= places_review.NEAR_KM * 1000 else None
    if near is not None and near[1] <= 1500:
        half_m = max(half_m, near[1] * 1.15 + near[0].radius_m)
    scale = (cx - 4) / half_m
    out = [
        f'<svg viewBox="0 0 {SVG_W} {SVG_H}" role="img" aria-label="the spot">',
        f'<circle class="ring" cx="{cx:.1f}" cy="{cy:.1f}" r="{max(p.radius_m * scale, 4):.1f}"/>',
        f'<circle class="spot" cx="{cx:.1f}" cy="{cy:.1f}" r="3.5"/>',
    ]
    if near is not None:
        place, metres = near
        east = (place.lon - p.lon) * math.cos(math.radians(p.lat)) * 111_320
        north = (place.lat - p.lat) * 111_320
        x, y = cx + east * scale, cy - north * scale
        inside = abs(x - cx) <= cx - 6 and abs(y - cy) <= cy - 6
        if not inside:  # at the edge, in its direction
            k = min((cx - 8) / abs(east * scale or 1e-9), (cy - 8) / abs(north * scale or 1e-9))
            x, y = cx + east * scale * k, cy - north * scale * k
            out.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x:.1f}" y2="{y:.1f}"/>')
        r = min(max(place.radius_m * scale, 3), 60) if inside else 3
        out.append(f'<circle class="near" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/>')
        label = escape(f"{place.name}, {_metres(metres)}")
        if inside:  # under its ring (above it near the foot), clear of the centre, kept on the canvas
            ty = y + r + 12 if y + r + 14 <= SVG_H - 14 else y - r - 4
            half = len(f"{place.name}, {_metres(metres)}") * 2.9 + 2  # about half the text's width
            tx = min(max(x, half), SVG_W - half)
            out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle">{label}</text>')
        else:  # the corner, clear of the line
            out.append(f'<text x="4" y="12">{label}</text>')
    out.append(f'<text x="4" y="{SVG_H - 5}">{escape(_metres(p.radius_m))} round</text>')
    out.append("</svg>")
    return "".join(out)


STAYS_W, STAYS_PAD = 320, 18


def _stays_svg(route: Sequence[Mapping[str, Any]]) -> str:
    """A journey's stays as dots on a plain canvas, drawn here: an equirectangular projection about
    their mean latitude, one dot per place slept at (its area by the nights there, the stays at one
    point one dot), each with the numbers of the stays at it, and a scale bar. No tile, no fetch."""
    located = [s for s in route if s["lat"] is not None and s["lon"] is not None]
    if not located:
        return '<p class="mute">no stay with a position to draw</p>\n'
    k = math.cos(math.radians(sum(float(s["lat"]) for s in located) / len(located)))
    xs = [float(s["lon"]) * k for s in located]
    ys = [-float(s["lat"]) for s in located]
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    inner = STAYS_W - 2 * STAYS_PAD
    scale = inner / max(span_x, span_y * 2, 0.02)  # px per degree; a canvas twice as wide as high at most
    height = max(120, min(240, round(span_y * scale) + 2 * STAYS_PAD))
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    dots: dict[tuple[int, int], list[Mapping[str, Any]]] = {}
    for s, x, y in zip(located, xs, ys, strict=True):
        at = (round((x - cx) * scale + STAYS_W / 2), round((y - cy) * scale + height / 2))
        dots.setdefault(at, []).append(s)
    out = [f'<svg class="stays" viewBox="0 0 {STAYS_W} {height}" role="img" aria-label="the stays">']
    for (x, y), found in dots.items():
        r = 3 + math.sqrt(sum(int(s["nights"]) for s in found)) * 1.2
        label = ", ".join(str(s["n"]) for s in found)
        anchor, tx = ("end", x - r - 3) if x > STAYS_W * 0.7 else ("start", x + r + 3)
        out.append(f'<circle cx="{x}" cy="{y}" r="{min(r, 14):.1f}"/>')
        out.append(f'<text x="{tx:.0f}" y="{y + 4}" text-anchor="{anchor}">{escape(label)}</text>')
    km = 111.2 / scale * (STAYS_W / 4)
    bar_km = max(
        (b for b in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000) if b <= km), default=0.1
    )
    bar = bar_km / 111.2 * scale
    out.append(f'<line x1="8" y1="{height - 8}" x2="{8 + bar:.1f}" y2="{height - 8}"/>')
    out.append(f'<text x="8" y="{height - 12}">{bar_km:g} km</text>')
    out.append("</svg>\n")
    return "".join(out)


def _dates(text: str) -> str:
    """A span of days that never breaks inside a day's hyphens, only at its dash."""
    return f" {EN_DASH} ".join(
        f'<span class="dates">{escape(day)}</span>' for day in text.split(f" {EN_DASH} ")
    )


def _loopback(client: str) -> bool:
    """The connection's address is this machine's loopback: 127.0.0.0/8 or ::1 (and ::1 mapped)."""
    try:
        address = ipaddress.ip_address(client.partition("%")[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback


def _loopback_origin(origin: str) -> bool:
    """The browser's Origin names the server as it is reached from this machine: `http://127.0.0.1`
    or `http://[::1]`, any port; a name (`localhost` included: it may resolve to anything), another
    scheme, another host, or `null` (an opaque origin) is not."""
    parts = urlsplit(origin.strip())
    if parts.scheme != "http" or parts.hostname is None:
        return False
    return _loopback(parts.hostname)


def _suffix(upload: Upload) -> str:
    """The recording's suffix, for the engine's decoder: its file name's, else its type's."""
    suffix = PureWindowsPath(upload.filename).suffix.lower()  # a name, perhaps with either separator
    if re.fullmatch(r"\.[a-z0-9]{1,5}", suffix):
        return suffix
    return AUDIO_SUFFIXES.get(upload.content_type.partition(";")[0].strip().lower(), ".audio")


def _multipart(body: bytes, content_type: str) -> tuple[dict[str, str], Upload | None]:
    """A `multipart/form-data` body (RFC 7578): the form's fields, a field sent more than once its
    values joined with commas, and its one file, the recording (None when none was chosen). Each
    part is cut at the boundary the header names and nowhere else, so a recording's bytes are kept
    as they were sent. ValueError for a body that is not one."""
    header = email.message.Message()
    header["content-type"] = content_type
    boundary = header.get_param("boundary")
    if not isinstance(boundary, str) or not boundary:
        raise ValueError("a multipart form names its boundary")
    parts = (b"\r\n" + body).split(b"\r\n--" + boundary.encode("latin-1"))
    if len(parts) < 3 or not parts[-1].startswith(b"--"):
        raise ValueError("the form's body is not what its boundary says")
    fields: dict[str, list[str]] = {}
    upload: Upload | None = None
    for part in parts[1:-1]:
        _padding, _, rest = part.partition(b"\r\n")
        head, found, data = rest.partition(b"\r\n\r\n")
        if not found:
            raise ValueError("a part of the form has no header")
        headers = email.message_from_bytes(head + b"\r\n\r\n")
        name = headers.get_param("name", header="content-disposition")
        if name is None:
            continue
        name = collapse_rfc2231_value(name)
        filename = headers.get_filename()
        if filename is None:
            fields.setdefault(name, []).append(data.decode("utf-8", "replace"))
        elif data:
            upload = Upload(filename, headers.get_content_type(), data)
    return {k: ",".join(v) for k, v in fields.items()}, upload


def _reflect_elsewhere(day: str) -> str:
    """Why a page whose gate holds no notes takes no reflection, and where one is written."""
    return (
        "a reflection is a note, tier 2, which this page does not read, so it takes none and shows none;"
        f" `logbook day reflect {day}` or the page of the whole record writes one"
    )


FORM_KEY = "form-key"  # beside the index: the key `_read_through` seals with (`Site._form_key`)
FORM_KEY_BYTES = 32


def _form_key(path: Path) -> bytes:
    """The key at `path`, made there (random, readable by the owner alone) when there is none or it is
    not one; a key made at once by another process wins or loses whole (moved into place), and a form
    sealed with the one that lost reads as a change (`_read_back`), as a form older than the page."""
    with contextlib.suppress(OSError):
        found = path.read_bytes()
        if len(found) == FORM_KEY_BYTES:
            return found
    key = secrets.token_bytes(FORM_KEY_BYTES)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".form-key-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temp)
    return key


def _sealed_part(key: bytes, purpose: bytes, data: bytes) -> bytes:
    return hashlib.blake2b(data, digest_size=8, key=key, person=b"logbook-" + purpose).digest()


def _read_through(seq: int, key: bytes, day: str) -> str:
    """What the Sign form of a page that reads no notes carries for the reflection it cannot show: how
    far the page read (the record's last seq), the same whether the day has a reflection or not (the
    desk, after the tag), so `Site._reflection_since` tells a form older than the reflection apart. It
    is sealed with this machine's key (`_form_key`): forty-eight hex digits a reader of the page
    cannot count the record's lines by, those above its gate among them (the review of 26 October),
    the same for the same seq and day. A nonce of the day and the seq, the seq masked with a stream of
    the nonce, and a tag of the day, the nonce and the body, each a keyed BLAKE2b (`_read_back` opens
    it): a form of one day's page never passes for another day's."""
    plain = max(seq, 0).to_bytes(8, "big")
    on = day.encode("utf-8")
    nonce = _sealed_part(key, b"nonce", on + b"\0" + plain)
    body = bytes(a ^ b for a, b in zip(plain, _sealed_part(key, b"mask", nonce), strict=True))
    return (nonce + body + _sealed_part(key, b"tag", on + b"\0" + nonce + body)).hex()


def _read_back(token: str, key: bytes, day: str) -> int | None:
    """The seq `_read_through` sealed in `token` with `key` for `day`; None for a token it did not seal
    (another key, another day, a form from before the seal, a token changed by hand)."""
    if re.fullmatch(r"[0-9a-f]{48}", token) is None:
        return None
    raw = bytes.fromhex(token)
    nonce, body, tag = raw[:8], raw[8:16], raw[16:]
    if not secrets.compare_digest(tag, _sealed_part(key, b"tag", day.encode("utf-8") + b"\0" + nonce + body)):
        return None
    plain = bytes(a ^ b for a, b in zip(body, _sealed_part(key, b"mask", nonce), strict=True))
    return int.from_bytes(plain, "big")


def _keep_cli_html(day: str) -> str:
    """Keep and sign at the command line, folded beside the form."""
    return (
        '<details class="cli"><summary>the same at the command line</summary><p class="mute">'
        "<code>logbook day reflect"
        f" {day} --sign --keep N,N --revisit N=YYYY-MM-DD --word WORD --done T,T --tomorrow T,T"
        " --let-go T,T --accept N,N</code>; or <code>logbook day sign"
        f" {day}</code> with the same flags but <code>--accept</code>.</p></details>\n"
    )


def _keep_item(day: str, n: int, part: str, block: Mapping[str, Any]) -> str:
    """One keepable sentence or link of the pencil in the Keep and sign form. Kept: in ink, with the
    line it became, and no box. Not yet: in pencil, its box numbered as `--keep` takes it, the number
    on the line above the words (never beside a name a sentence opens with), a decision's revisit day
    beside it (a later day than `day`), and what a photo's or a link's keeping writes."""
    label = escape(drafts.PART_LABELS.get(part, part))
    text = escape(str(block.get("text") or ""), quote=False)
    kept = block.get("kept")
    if kept:
        return (
            f'<li class="kept"><span class="head">{label}, kept</span> <span class="words">{text}</span>'
            f' <small class="mute">kept as #{int(kept["seq"])}</small></li>\n'
        )
    what = {drafts.PHOTO: "the photo starred, these words its note", drafts.LINK: "the link"}.get(part)
    sub = f' <small class="mute">{what}</small>' if what else ""
    revisit = ""
    if part == drafts.DECISION:
        after = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        revisit = (
            f'<label class="revisit">revisit on <input type="date" name="{REVISIT}{n}" min="{after}"></label>'
        )
    return (
        f'<li class="pencil"><label class="pick"><input type="checkbox" name="keep" value="{n}">'
        f'<span><span class="head">keep {n}{DOT}{label}</span> <span class="words">{text}</span>{sub}</span>'
        f"</label>{revisit}</li>\n"
    )


def _keeping(form: Mapping[str, str]) -> tuple[keep.Asked, dict[str, str]]:
    """What the Keep and sign form asks to keep, parsed by the function `day sign --keep` parses its
    flags with (`keep.asked`), so a click means what the command's flags mean: `keep` the numbers
    ticked, N,N; `revisit-N` a kept decision's day, a field left empty giving none; `word`, blank
    giving none. Beside it the tasks answered, task id → `done`, `tomorrow` or `let-go` (`task-ID`;
    none chosen, no line), numbered as `--done` takes them under the lock (`_numbered`). `KeepError`
    names a field the form never sends as it is."""
    revisit = [
        f"{name[len(REVISIT) :]}={value.strip()}"
        for name, value in form.items()
        if name.startswith(REVISIT) and value.strip()
    ]
    answering: dict[str, str] = {}
    for name, value in form.items():
        if not name.startswith(TASK):
            continue
        if value not in plan_reader.OUTCOMES:  # the three choices, as the form words them
            raise keep.KeepError(f"a task's answer is done, tomorrow or let go, not {value!r}")
        answering[name[len(TASK) :]] = value
    asked = keep.asked(
        keep=form.get("keep") or None,
        revisit=revisit,
        word=form.get("word") if (form.get("word") or "").strip() else None,
    )
    return asked, answering


def _numbered(day: str, found: object, answering: Mapping[str, str]) -> dict[str, tuple[int, ...]]:
    """The tasks the form answers by id, as `keep` takes them: outcome → the numbers `show plan` gives
    them (`--done 3`), from the plan read under the lock. A task the plan does not hold, or one
    answered since the page was read, is a `KeepError` naming it by its title alone."""
    rows = found.tasks["rows"] if isinstance(found, plan_reader.Plan) and found.tasks else []
    numbers = {str(row["id"]): (n, row) for n, row in enumerate(rows, 1)}
    by_outcome: dict[str, list[int]] = {}
    for task, outcome in answering.items():
        if task not in numbers:
            raise keep.KeepError(
                f"the form answers a task that is not among the tasks of {day}; /day/{day} lists them,"
                " and nothing was written"
            )
        n, row = numbers[task]
        if row.get("answered"):
            title = str(row.get("title") or plan_reader.UNTITLED)
            was = plan_reader.ANSWERED[row["answered"]["outcome"]]
            raise keep.KeepError(
                f"\u201c{title}\u201d is answered on {day} already ({was}); a re-sign keeps it"
            )
        by_outcome.setdefault(outcome, []).append(n)
    return {outcome: tuple(sorted(found_)) for outcome, found_ in by_outcome.items()}


def _tasks_digest(found: object) -> str:
    """The tasks the form answers, as the page showed them: their Notion ids in the order `show plan`
    numbers them, digested; "" for no tasks. The form carries it back, so a plan that moved since the
    page was read (a task done in Notion and synced, one added) is refused, never answered by number."""
    if not isinstance(found, plan_reader.Plan) or not found.tasks or not found.tasks["rows"]:
        return ""
    ids = json.dumps([str(row["id"]) for row in found.tasks["rows"]])
    return hashlib.sha256(ids.encode("utf-8")).hexdigest()[:16]


def _signed_html(signed: Mapping[str, Any] | None) -> str:
    """The Day's signature row: `unsigned`, or when (`signing.state_text`), which line, how many lines
    it confirmed of the page's, and the page digest whole."""
    if signed is None:
        return _dt("signature", signing.state_text(None))
    n, of = signed.get("confirmed"), signed.get("lines")
    text = f"{signing.state_text(dict(signed))}{DOT}#{signed['seq']}{DOT}{n} of {of} lines confirmed"
    digest = signed.get("page_sha256")
    sha = f'{DOT}page sha256 <code class="sha">{escape(str(digest))}</code>' if digest else ""
    return f"<dt>signature</dt><dd>{escape(text)}{sha}</dd>\n"


def _texts(lines: Iterable[Line], retracted: Collection[str]) -> list[str]:
    """The day's own words, for the language they are in: the text, title or subject of each line."""
    found = []
    for line in lines:
        if str(line["id"]) in retracted:
            continue
        payload = line.get("payload") or {}
        for key in ("text", "title", "subject"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                found.append(value)
    return found


# -- fragments --------------------------------------------------------------------------------------------

Evidence = tuple[str, Sequence[str], str | None]  # what (plain text), the line ids, the day it links


def _folded(rows: Sequence[str], counted: bool = True) -> str:
    """The evidence pattern every page shares (the Places page's first): rows already marked up,
    `places_review.SHOWN` of them in a list, the rest behind a toggle that counts them (unless not
    `counted`: in a person's row the count would follow their days together, RFC 0043 §2.5)."""
    out = ['<ul class="evidence">\n']
    out.extend(f"<li>{row}</li>\n" for row in rows[: places_review.SHOWN])
    out.append("</ul>\n")
    rest = rows[places_review.SHOWN :]
    if rest:
        more = f"… and {len(rest)} more" if counted else "… and more"
        out.append(f'<details><summary>{more}</summary>\n<ul class="evidence">\n')
        out.extend(f"<li>{row}</li>\n" for row in rest)
        out.append("</ul>\n</details>\n")
    return "".join(out)


def _org_path(entity: str) -> str:
    return f"/org/{quote(entity, safe='')}"


def _portfolio_asked(form: Mapping[str, str]) -> str | None:
    """The portfolio a status form asks for, as `status org … --portfolio` takes it: the box as typed
    when it differs from what the page showed (`portfolio_was`), its spaces aside, an emptied box
    asking to clear it and a respelled one asking for the new spelling; None, no portfolio at all,
    when the box is as the page showed it or the form carries none, so a box left alone moves
    nothing, however the record moved since."""
    if "portfolio" not in form:
        return None
    typed = form["portfolio"]
    if typed.split() == form.get("portfolio_was", "").split():
        return None
    return typed


def _back(back: str | None, default: str, prefixes: tuple[str, ...] = ("/manifest", "/org/")) -> str:
    """Where a Manifest form returns: `back` when it is one of the Manifest's own pages (a path from
    `/manifest` or `/org/`, or another form's `prefixes`, with nothing that could make it another
    host's), else `default`."""
    if (
        back
        and back.startswith(prefixes)
        and not back.startswith("//")
        and "\\" not in back
        and ":" not in back.split("#")[0].split("?")[0]
        and all(c.isprintable() and not c.isspace() for c in back)
    ):
        return back
    return default


def _idea_path(entity: str) -> str:
    return f"/idea/{quote(entity, safe='')}"


def _ideas_back(back: str | None, default: str) -> str:
    """Where an Ideas form returns: `back` when it is one of the Ideas pages, else `default` (`_back`)."""
    return _back(back, default, ("/ideas", "/idea/"))


def _person_path(entity: str) -> str:
    return "/people/" + quote(entity, safe="")


def _table(head: Sequence[Cell], rows: Iterable[Sequence[Cell]], ids: Sequence[str] | None = None) -> str:
    """A table from cells already escaped (or marked up): a cell is text, or (text, css class).
    `ids`, one per row, are the rows' anchors."""
    out = ["<table>\n<thead><tr>"]
    for cell in head:
        text, cls = cell if isinstance(cell, tuple) else (cell, "")
        out.append(f'<th class="{cls}">{text}</th>' if cls else f"<th>{text}</th>")
    out.append("</tr></thead>\n<tbody>\n")
    for n, row in enumerate(rows):
        out.append(f'<tr id="{escape(ids[n])}">' if ids is not None else "<tr>")
        for cell in row:
            text, cls = cell if isinstance(cell, tuple) else (cell, "")
            out.append(f'<td class="{cls}">{text}</td>' if cls else f"<td>{text}</td>")
        out.append("</tr>\n")
    out.append("</tbody>\n</table>\n")
    return "".join(out)


def _dt(term: str, text: str) -> str:
    return f"<dt>{escape(term)}</dt><dd>{escape(text)}</dd>\n"


def _num(n: int) -> Cell:
    return (f"{n:,}", "num")


@functools.cache
def _how_to_draw() -> str:
    """How to add what draws an iPhone's photos to this Logbook as it is installed (`doctor`)."""
    from . import doctor  # it reads the whole system, and most pages never need it

    return doctor.how_to_add(heic.EXTRA).replace("pipx inject ", "pipx inject --force ", 1)


def _undrawn_words(n: int) -> str:
    """What the day's photos say of `n` iPhone photos the record keeps and this machine cannot draw."""
    are, them = ("is", "it") if n == 1 else ("are", "them")
    return f"{_plural(n, 'iPhone photo')} (HEIC) {are} in the record; to see {them} here: {_how_to_draw()}"


def _plural(n: int, noun: str) -> str:
    return f"{n:,} {noun}" if n == 1 else f"{n:,} {noun}s"


def _nothing_to_review(unplaced: int, noun: str) -> str:
    """What a review queue with no proposal says under its counts, in agreement with them: with
    nothing seen and not placed, that everything is; else why what was seen is not proposed."""
    if not unplaced:
        return f"nothing to review: every {noun} the sources saw is placed or answered"
    return (
        f"nothing to review: the {unplaced:,} seen, not placed, match no {noun} you named"
        " or are ones you said no to"
    )


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def _metres(m: float) -> str:
    return f"{m:.0f} m" if m < 1000 else f"{m / 1000:.1f} km"


def _matches(header: str, etag: str) -> bool:
    """`If-None-Match` names `etag` among its tags, weak or strong (the weak comparison RFC 9110
    asks of a GET). `*` is not honoured: it would answer 304 for a request that is an error, and a
    browser revalidates with the tag it was given."""
    return etag in {tag.strip().removeprefix("W/") for tag in header.split(",")}


def _instant(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def _clock(stamp: str, tz: ZoneInfo) -> str:
    return _instant(stamp).astimezone(tz).strftime("%Y-%m-%d %H:%M")


def _clip(day: str, days: int, whole: tuple[str, str]) -> str:
    """`day` moved by `days`, kept inside the record's days."""
    moved = (parse_day(day) + timedelta(days=days)).isoformat()
    return min(max(moved, whole[0]), whole[1])


def _last_window(whole: tuple[str, str]) -> tuple[str, str]:
    return _clip(whole[1], -(WINDOW_DAYS - 1), whole), whole[1]


# -- the server -------------------------------------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    server_version = "logbook"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = IDLE_S  # a connection that sends nothing for this long is closed: no thread waits on it forever
    party: tuple[bool, tuple[str, ...]] | None = None  # whose this connection is: its first request's
    unread = 0  # the bytes of this request's body not yet read, as its Content-Length says

    def do_GET(self) -> None:
        self._answer(body=True)

    def do_HEAD(self) -> None:
        self._answer(body=False)

    def do_POST(self) -> None:
        """A page's form: read in full (a field sent more than once, its values joined with commas;
        a recording as `multipart/form-data`, to a Day only, up to `AUDIO_BYTES`), then `Site.write`
        with the connection's address and the Origin header, which decide whether it is answered at
        all. Before any of it, the request is this machine's or the phone's (`Site.gate`), or it is
        refused with nothing read. A closing server (`Server.closing`) answers nothing and writes
        nothing: a request that comes once it is closing has nothing read, a body being read when it
        closes is cut off there (the close shuts the connection), and a form it already writes is let
        finish (`Server.writes`), unanswered."""
        assert isinstance(self.server, Server)
        server = self.server
        if server.closing.is_set():  # closing: nothing read, nothing written, nothing answered
            self.close_connection = True
            return
        site = server.site
        asked = phone.Asked.of(self.headers)
        if (refusal := self._another(asked, post=True)) is not None:
            self._refuse(refusal, body=True)
            return
        if (refusal := site.gate(asked, server.server_port, post=True)) is not None:
            self._refuse(refusal, body=True)
            return
        self._taken(asked)
        if server.closing.is_set():  # it closed while the request was looked at: its body is never read
            self.close_connection = True
            return
        path = self.path.partition("?")[0]
        kind = self.headers.get("Content-Type") or ""
        multipart = kind.strip().lower().startswith("multipart/form-data")
        limit = AUDIO_BYTES if multipart and DAY_ACT.match(path) is not None else FORM_BYTES
        length = self.headers.get("Content-Length") or "0"
        size = int(length) if length.isascii() and length.isdigit() else 0
        if size > limit:
            self._refuse(site._error(413, f"a form is at most {limit:,} bytes"), body=True)
            return
        raw = self.rfile.read(size) if size > 0 else b""
        self.unread = 0
        upload: Upload | None = None
        if multipart:
            try:
                form, upload = _multipart(raw, kind)
            except ValueError as e:
                self._send(site._error(400, str(e)), body=True)
                return
        else:
            query = parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True)
            form = {k: ",".join(v) for k, v in query.items()}
        client, origin = str(self.client_address[0]), self.headers.get("Origin")
        if not server.writes():  # it closed while the form was read: nothing written
            self.close_connection = True
            return
        try:
            response = site.write(path, form, client, origin, upload, asked=asked)
        finally:
            server.wrote()
        self._send(response, body=True)

    def _answer(self, body: bool) -> None:
        """A GET: what reads nothing (`Site.quick`: a built page) on this thread at once; a reading in
        the server's pool (`Server.read`), at most `renders` at a time, under the limit. Over it, the
        reading is stopped and the page is the one that says so (`Site.still_reading`), with the page
        built in the background when the server builds; a browser that leaves stops its reading, and
        is sent nothing. Before any of it, the request is this machine's or the phone's (`Site.gate`),
        or it is refused with nothing read. A closing server (`Server.closing`) answers nothing: no
        reading starts, and an answer found already is never sent (`_send`)."""
        assert isinstance(self.server, Server)
        server = self.server
        if server.closing.is_set():  # closing: nothing read, nothing answered
            self.close_connection = True
            return
        asked = phone.Asked.of(self.headers)
        if (refusal := self._another(asked)) is not None:
            self._refuse(refusal, body)
            return
        if (refusal := server.site.gate(asked, server.server_port)) is not None:
            self._refuse(refusal, body)  # a refused party never keeps a connection a pool may lend on
            return
        self._taken(asked)
        path, _, query = self.path.partition("?")
        if server.site.start is not None and server.site.start.answers(path):
            if phone.here(asked, server.server_port):  # it lists this machine's folders: never a phone's
                self._send(server.site.start.get(path, query), body)
            else:
                self._send(refused(403, "Photos are chosen on this machine only."), body)
            return
        if (moved := server.site.moved(path, query)) is not None:  # an old address: its door (RFC 0047 §9)
            self._send(moved, body)
            return
        inm = self.headers.get("If-None-Match")
        quick = server.site.quick(path, query, inm)
        if quick is not None:
            self._send(quick, body)
            return
        token = cancel.Token()
        if not server.started(token):  # the server is closing: no reading starts
            self.close_connection = True
            return
        try:
            # the owner's login through Tailscale Serve: what a cut's tier 2 rests on (`relive_cut.gate`)
            response = self._read(server, path, query, inm, token, server.site.owner_asks(asked))
        finally:
            server.finished(token)
        if response is None:  # the server closed while it was read: no answer, nothing logged
            self.close_connection = True
            return
        self._send(response, body)

    def _read(
        self, server: Server, path: str, query: str, inm: str | None, token: cancel.Token, owner: bool = False
    ) -> Response | None:
        """The page read in its pool and waited for: the page, or the sentence a reading over the
        limit is answered with; None when the browser left or the server closed, which are answered
        with nothing."""
        pool = server.day_pool if own_slot(path) else server.pool
        try:
            future = pool.submit(server.read, path, query, inm, token, owner)
        except RuntimeError:  # the server is closing: no reading starts
            return None
        deadline = time.monotonic() + server.limit_s
        while True:
            try:
                response = future.result(timeout=WATCH_S)
                break
            except FuturesTimeout:
                pass
            except FuturesCancelled:  # the server closed with the reading still waiting its turn
                return None
            if server.closing.is_set():
                return None
            if self._gone():
                token.cancel("the browser left")
                return None
            if time.monotonic() >= deadline:
                token.cancel(f"over the limit of {server.limit_s:g} s")
                if server.rebuilder is not None and not library_build.LIVE_REVIEW.match(path):
                    server.rebuilder.ask(path + (f"?{query}" if query else ""))
                response = server.site.still_reading(path, query, server.limit_s)
                break
        if server.closing.is_set():
            return None
        if response is None:  # stopped before it was read: the limit, answered above
            response = server.site.still_reading(path, query, server.limit_s)
        return response

    def _another(self, asked: phone.Asked, post: bool = False) -> Response | None:
        """One login at a time: the first request on a connection says whose it is (`phone.party`:
        through a proxy or not, and the login it names); a later request on it of another party (another
        login, none, two, or this machine's own on the phone's connection) is refused before anything
        is read, and the connection closed, so nothing one login was answered is read by another on
        it. None when the request is the connection's own party's."""
        first = self.party
        if first is None or phone.party(asked) == first:
            return None
        self.close_connection = True
        written = "; nothing was written" if post else ""
        return refused(
            403,
            "This connection was opened for another login: one login at a time, and each on a"
            f" connection of its own{written}.",
        )

    def _taken(self, asked: phone.Asked) -> None:
        """The connection is the party's whose request the read gate let in first (`_another`): a
        request the gate refuses closes its connection and takes none, so a refused login, on a
        connection tailscaled pools, never holds it against the owner's next request."""
        if self.party is None:
            self.party = phone.party(asked)

    def parse_request(self) -> bool:
        """`http.server`'s reading of the request line and headers, and how much body the request says
        it carries (`unread`): a Content-Length of digits, else none (chunked, or not a number)."""
        self.unread = 0
        parsed = super().parse_request()
        if parsed:
            length = (self.headers.get("Content-Length") or "").strip()
            self.unread = int(length) if length.isascii() and length.isdigit() else 0  # never "²"
        return parsed

    def _refuse(self, response: Response, body: bool) -> None:
        """A request answered before its body is read, for any decision: the answer sent, then the
        connection closed gracefully (`_drain`). Every refusal of a request comes through here."""
        self.close_connection = True
        self._send(response, body)
        self._drain()

    def _drain(self) -> None:
        """Close gracefully a connection whose request's body was left unread: once the answer is
        written and flushed, read and drop at most `DRAIN_BYTES` of that body, as its Content-Length
        says, for at most `DRAIN_S` (never parsed, never kept, never logged), then shut the socket for
        writing; `socketserver` closes it. A socket closed with received bytes unread sends a reset
        instead of a close, and on Windows the reset can reach the client before it has read the
        answer. A body over the cap is read to the cap and the connection closed all the same: the
        client may then see a reset, which a refused request that large may. Once per request."""
        unread, self.unread = min(self.unread, DRAIN_BYTES), 0
        if unread <= 0 or self._closing():  # a closing server sent no answer to keep, and reads nothing
            return
        try:
            self.wfile.flush()
            deadline = time.monotonic() + DRAIN_S
            while unread > 0:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                self.connection.settimeout(left)
                dropped = len(self.rfile.read1(min(unread, 16 * 1024)))
                if dropped == 0:  # the client closed: nothing more is coming
                    break
                unread -= dropped
            self.connection.shutdown(socket.SHUT_WR)
        except (OSError, ValueError):  # a timeout, a reset, a closed file: the connection closes as it is
            pass

    def end_headers(self) -> None:
        """Every answer, `http.server`'s own errors among them, says no page may be framed."""
        self.send_header("X-Frame-Options", "DENY")
        super().end_headers()

    def _gone(self) -> bool:
        """Whether the browser closed the connection while its page is read: readable, and nothing to
        read (a request pipelined behind this one is left where it is)."""
        try:
            readable, _, _ = select.select([self.connection], [], [], 0)
            return bool(readable) and self.connection.recv(1, socket.MSG_PEEK) == b""
        except (OSError, ValueError):
            return True

    def _send(self, response: Response, body: bool) -> None:
        """The answer, or nothing when the browser has gone: a broken pipe (or any failure of the
        socket, a timeout among them) is the browser's leaving, never a traceback in the log. Nothing
        either once the server is closing (`_may_answer`)."""
        if not self._may_answer():
            return
        try:
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            if self.close_connection:  # the browser is told, so it sends nothing more on this one
                self.send_header("Connection", "close")
            self.end_headers()
            if body and response.status not in (204, 304):
                self.wfile.write(response.body)
        except OSError:
            self.close_connection = True

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """`http.server`'s own errors (a request line that is not one, a method it does not serve), as
        every answer: nothing once the server is closing, and no traceback for a browser that left."""
        if not self._may_answer():
            return
        try:
            super().send_error(code, message, explain)
        except OSError:
            self.close_connection = True

    def handle_expect_100(self) -> bool:
        """The `100 Continue` a request that expects one is sent before its body: an answer too, so
        none once the server is closing, and the request goes no further."""
        if not self._may_answer():
            return False
        try:
            return super().handle_expect_100()
        except OSError:
            self.close_connection = True
            return False

    def log_message(self, format: str, *args: Any) -> None:
        """The access line, and every line `http.server` logs: none once the server is closing, looked
        at under the lock `Server.server_close` sets it under, so no line is written after the close."""
        server = self._served()
        if server is None:
            super().log_message(format, *args)
            return
        if server.site.start is not None:  # someone's first Terminal: what they are told, and no more
            return
        with server.lock:
            if not server.closing.is_set():
                super().log_message(format, *args)

    def _served(self) -> Server | None:
        server = getattr(self, "server", None)
        return server if isinstance(server, Server) else None

    def _closing(self) -> bool:
        server = self._served()
        return server is not None and server.closing.is_set()

    def _may_answer(self) -> bool:
        """Whether this connection may be answered: `closing` looked at under the server's lock
        immediately before the answer (`Server.answers`). A close that comes after it has shut this
        connection, so nothing more is sent. False, and the connection closed, once the server is
        closing."""
        server = self._served()
        if server is None or server.answers():
            return True
        self.close_connection = True
        return False

    def setup(self) -> None:
        """The connection counted as open (`Server.opened`), so a close shuts it wherever its handler
        is: waiting for the next request, reading a body, or answering."""
        super().setup()
        if (server := self._served()) is not None:
            server.opened(self.connection)

    def finish(self) -> None:
        """A connection that ends with a request's body unread (`http.server`'s own errors, a 501 for
        a method it does not serve, close one so) is closed gracefully as a refusal is (`_drain`)."""
        try:
            if self.close_connection:
                self._drain()
            super().finish()
        finally:
            if (server := self._served()) is not None:
                server.ended(self.connection)


def own_slot(path: str) -> bool:
    """Whether a GET is read in the slot of Today and the Days (`Server.day_pool`): Today (`/`), the
    redirect to today's Day (`/today`) and a Day (`/day/YYYY-MM-DD`). They read a day or a few, so they
    answer in a second or two; in the pool with the doors that read the whole record they waited behind
    them, past the limit."""
    return path in ("/", "/today") or DAY_PATH.match(path) is not None


def _cut(connection: socket.socket) -> None:
    """A connection ended from another thread, wherever its handler is: shut both ways, which wakes a
    `recv` or `send` under way on Linux and macOS. On Windows a shutdown leaves a blocked `recv`
    waiting until the socket's timeout (`IDLE_S`); closing its handle is what wakes it there, so on
    Windows alone the handle is then closed, taken from the socket first (`detach`) so the handler's
    own close finds none and never closes a handle since given to another connection. Never on macOS:
    a descriptor closed under a thread blocked in `poll` there wakes nothing, and that thread would
    wait out the same timeout (both seen on CI, 17 Dec 2026)."""
    with contextlib.suppress(OSError):
        connection.shutdown(socket.SHUT_RDWR)
    if sys.platform == "win32":
        with contextlib.suppress(OSError):
            handle = connection.detach()
            if handle >= 0:
                socket.close(handle)


class Server(ThreadingHTTPServer):
    """A loopback-only HTTP server over one `Site`. Never resolves a name: `HTTPServer.server_bind`
    would look up the host's fully qualified name, and this one does not."""

    daemon_threads = True

    def __init__(self, port: int, site: Site, limit_s: float = LIMIT_S, renders: int = RENDERS):
        self.site = site
        self.rebuilder: library_build.Rebuilder | None = None
        self.limit_s = limit_s
        # the readings: at most `renders` at once, however many pages are asked for together, so a
        # whole menu opened at once never holds the record in memory a dozen times over
        self.pool = ThreadPoolExecutor(max_workers=renders, thread_name_prefix="logbook-read")
        # Today and the Days (`own_slot`): a pool of their own, so they never wait behind the doors
        self.day_pool = ThreadPoolExecutor(max_workers=DAY_RENDERS, thread_name_prefix="logbook-read-day")
        # set once, by `server_close`, under `lock`: from then on nothing is read, written, answered or
        # logged. Under the same lock, what is under way: the readings, each by its token (stopped at
        # the close), the connections open (shut at the close), the forms being written
        # (waited for, `WRITE_WAIT_S`)
        self.closing = threading.Event()
        self.lock = threading.Lock()
        self.quiet = threading.Condition(self.lock)  # a form's write ended
        self.reading: set[cancel.Token] = set()
        self.connections: set[socket.socket] = set()
        self.writing = 0
        super().__init__((HOST, port), Handler)

    def started(self, token: cancel.Token) -> bool:
        """`token`'s reading counted as under way; False when the server is closing, and it is not."""
        with self.lock:
            if self.closing.is_set():
                return False
            self.reading.add(token)
            return True

    def finished(self, token: cancel.Token) -> None:
        with self.lock:
            self.reading.discard(token)

    def answers(self) -> bool:
        """Whether an answer may go now: False once the server is closing. Looked at under `lock`, so
        an answer either begins before the close (which then shuts its connection) or not at all."""
        with self.lock:
            return not self.closing.is_set()

    def opened(self, connection: socket.socket) -> None:
        """`connection` counted as open, until `ended`; shut at once when the server is closing."""
        with self.lock:
            if self.closing.is_set():
                _cut(connection)
            else:
                self.connections.add(connection)

    def ended(self, connection: socket.socket) -> None:
        with self.lock:
            self.connections.discard(connection)

    def writes(self) -> bool:
        """A form's write counted as under way, until `wrote`; False when the server is closing, and
        nothing may be written."""
        with self.lock:
            if self.closing.is_set():
                return False
            self.writing += 1
            return True

    def wrote(self) -> None:
        with self.lock:
            self.writing -= 1
            self.quiet.notify_all()

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A handler's traceback, to the log; none once the server is closing (nothing is logged after
        the close)."""
        with self.lock:
            if not self.closing.is_set():
                super().handle_error(request, client_address)

    def read(
        self, path: str, query: str, if_none_match: str | None, token: cancel.Token, owner: bool = False
    ) -> Response | None:
        """One page read in the pool under `token`; None when it was stopped (`cancel.Cancelled`)
        before or while it was read."""
        if token.cancelled:
            return None
        try:
            with cancel.scope(token):
                return self.site.respond(path, query, if_none_match, owner=owner)
        except cancel.Cancelled:
            return None

    def server_close(self) -> None:
        """Closed: from here nothing is read, written, answered or logged (`closing`, set under `lock`,
        which every answer and every logged line looks at immediately before it goes). Every reading
        under way is stopped (its request leaves without an answer), every open connection is shut, so
        nothing more is sent on it, nor read (a kept connection's handler, waiting for its next request,
        ends at once; so does a body being read), and a form already being written is let
        finish, for at most `WRITE_WAIT_S`, and never answered. Then the pools shut and the socket
        closed."""
        with self.lock:
            self.closing.set()
            for token in self.reading:
                token.cancel("the server is closing")
            for connection in self.connections:
                _cut(connection)
            self.quiet.wait_for(lambda: self.writing == 0, timeout=WRITE_WAIT_S)
        if self.rebuilder is not None:
            self.rebuilder.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.day_pool.shutdown(wait=False, cancel_futures=True)
        super().server_close()

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)


def stacks() -> None:
    """Every thread's stack to stderr, the log of a service: `faulthandler`'s, which needs no lock and
    no allocation; `traceback`'s when stderr has no file under it."""
    try:
        faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
    except (AttributeError, ValueError, OSError):
        names = {t.ident: t.name for t in threading.enumerate()}
        for ident, frame in sys._current_frames().items():
            print(f"thread {names.get(ident, ident)}:", file=sys.stderr)
            print("".join(traceback.format_stack(frame)), file=sys.stderr)


class Watchdog:
    """The server asking itself, every `WATCH_EVERY_S`, for `/favicon.ico` (an empty 204 that reads
    nothing of the record), as `serve --status` asks it from outside. `STUCK_AFTER` silences in a row
    (no answer in `SILENT_S`) and it writes every thread's stack to the log, so the next hang says why,
    then `stuck`: by default the process exits (`STUCK_EXIT`), and the service manager that runs it
    starts it again. A process the system paused answers nothing and runs nothing, this thread
    included: the scheduled run restarts that one (`sync --scheduled`)."""

    def __init__(
        self,
        port: int,
        stuck: Callable[[], None] | None = None,
        every_s: float = WATCH_EVERY_S,
        silent_s: float = SILENT_S,
        after: int = STUCK_AFTER,
        say: Callable[[str], None] = lambda text: print(text, file=sys.stderr, flush=True),
    ):
        self.port, self.every_s, self.silent_s, self.after, self.say = port, every_s, silent_s, after, say
        self.stuck = stuck or self._leave
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="logbook-watchdog", daemon=True)
        self.misses = 0

    def start(self) -> Watchdog:
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def answers(self) -> bool:
        connection = http.client.HTTPConnection(HOST, self.port, timeout=self.silent_s)
        try:
            connection.request("HEAD", "/favicon.ico")
            return connection.getresponse().status == 204
        except (OSError, http.client.HTTPException):
            return False
        finally:
            connection.close()

    def _run(self) -> None:
        while not self._stop.wait(self.every_s):
            self.misses = 0 if self.answers() else self.misses + 1
            if self._stop.is_set():  # stopped while it asked: the server is closing, and says nothing
                return
            if self.misses >= self.after:
                self.say(
                    f"serve: no answer from itself in {self.silent_s:g} s, {self.misses} times running;"
                    " every thread's stack follows"
                )
                stacks()
                self.stuck()
                return

    def _leave(self) -> None:
        self.say("serve: leaving, for the service manager to start it again")
        sys.stderr.flush()
        os._exit(STUCK_EXIT)


def make_server(
    lb: Logbook,
    host: str = HOST,
    port: int = PORT,
    airports: Airports | None = None,
    voice: Voice | None = None,
    built: bool = False,
    say: Callable[[str], None] | None = None,
    limit_s: float = LIMIT_S,
) -> Server:
    """The server, bound and ready to `serve_forever`. `HostError` for any host but 127.0.0.1,
    before a socket is opened; OSError when the port is taken. `voice`: how a Day hears a recording.
    `built`: answer from the pages built ahead (`library_build`; `logbook serve --built`, labs),
    rebuilt in the background after every act; False, the default, renders every page as it is asked
    for. `limit_s`: a page read longer is stopped and said so; `math.inf` reads every page to its end."""
    if host != HOST:
        raise HostError(
            f"serve binds {HOST} only, never {host!r}: the record is read from this machine, "
            "and nothing here leaves it"
        )
    if built and not library_build.allowed(lb):
        library_build.clear(lb)
        if say is not None:
            say(f"built pages: off; {library_build.SEALED}")
        built = False
    if not built:
        return Server(port, Site(lb, airports, voice=voice, read_later=True), limit_s)
    library = library_build.Library(lb)
    site = Site(lb, airports, voice=voice, library=library, read_later=True)
    server = Server(port, site, limit_s)
    server.rebuilder = library_build.Rebuilder(lb, site, library, say).start()
    site.on_act = server.rebuilder.kick
    site.on_stale = server.rebuilder.stale
    site.on_restamp = server.rebuilder.restamp
    built_at = library.built()
    try:
        stamp: str | None = library_build.settled(lb, site)
    except (OSError, ValueError, ImportError):
        stamp = None  # unreadable now: built anew, and the requests say why
    if not built_at.get("when") or library.underway() is not None or built_at.get("settled") != stamp:
        # never built, stopped before its end, or built under other settings or another logbook: it
        # starts, or goes on, now
        server.rebuilder.kick()
    return server


def serve(
    lb: Logbook,
    host: str = HOST,
    port: int = PORT,
    airports: Airports | None = None,
    announce: Callable[[str], None] = print,
    voice: Voice | None = None,
    built: bool = False,
    limit_s: float = LIMIT_S,
    start: Callable[[Site], first_year.Start] | None = None,
    ready: Callable[[str], None] | None = None,
) -> None:
    """Serve the record until Ctrl-C, every page rendered as it is asked for, or with `built`
    (`--built`, labs) from the pages built ahead; a page read longer than `limit_s` stopped and said so
    (`math.inf`: none). `start` gives the server its first-run pages (`logbook start`), and `ready` is
    then told the address in place of `announce`. `HostError` and OSError as `make_server`."""
    server = make_server(lb, host, port, airports, voice, built=built, say=announce, limit_s=limit_s)
    if start is not None:
        server.site.start = start(server.site)
    if sys.platform != "win32":  # `kill -USR1 <pid>`: every stack to the log, the server running on
        with contextlib.suppress(AttributeError, ValueError, OSError):  # a stderr with no file under it
            faulthandler.register(signal.SIGUSR1, file=sys.stderr, all_threads=True)
    watchdog = Watchdog(int(server.server_address[1])).start()
    try:
        bound = server.server_address[1]
        if ready is not None:
            ready(f"http://{HOST}:{bound}")
        else:
            announce(
                f"serving {_shown(lb.root)} at http://{HOST}:{bound}/  (Ctrl-C to stop; nothing is written"
                " but what you name, reflect or sign on a page)"
            )
        server.serve_forever()
    except KeyboardInterrupt:
        announce("stopped")
    finally:
        watchdog.stop()
        if server.site.start is not None:
            server.site.start.close()  # a reading under way ends on a whole line
        server.server_close()


def _shown(root: Path) -> str:
    """The record's folder as `~/Logbook` when it is under the home directory, never the user name."""
    try:
        return "~/" + root.resolve().relative_to(Path.home().resolve()).as_posix()
    except (ValueError, OSError):
        return str(root)
