"""The people: `people`, `people --priority`, `people NAME` (the command `person` until 0.6), `people merge`,
`people review`, `people drift`, `people nearby`, `people mail` (`mail.py`), `people gifts`, and the
experimental `people ingest` and `people ask`; and who was there's forms, `people not-with`, `lives-with`,
`lives-in` and `city` (`who.py`, RFC 0043)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..core import gifts, people, policy, reading, stays
from ..core.store import Logbook
from . import spending
from .common import Subparsers, _plural
from .mail import cmd_people_mail
from .review import Queue

if TYPE_CHECKING:
    from ..contrib import google_contacts, people_merge


MERGE = "merge"  # `people merge`: never a person's name
REVIEW = "review"  # `people review`: nor this
DRIFT = "drift"  # `people drift`
NEARBY = "nearby"  # `people nearby`
MAIL = "mail"  # `people mail`: which mail is a person's (RFC 0045)
INGEST = "ingest"  # `people ingest NAME --window FROM TO`: the relationship reader, experimental
ASK = "ask"  # `people ask NAME QUESTION`: the same
GIFTS = "gifts"  # `people gifts [NAME]`: the gifts `add gift` writes (RFC 0043)
DETACH = "detach"  # `people detach IDENTIFIER [--from NAME]`: one line that undoes a placement
TIDY = "tidy"  # `people tidy [--dry-run | --move ID... | --name]`: what is no person, or has no name
MERGE_FLAGS = ("propose", "apply", "pair", "export_review", "apply_review")
DOCUMENT_FLAGS = ("export_review", "apply_review")  # merge's file, and review's: the queue as a document
REVIEW_FLAGS = ("accept", "reject", "all_above", "from_google", "auto", "create_above", "undo_auto")
DRIFT_FLAGS = ("min_days", "quiet_days", "show")
NEARBY_FLAGS = ("journey", "days", "radius")
MAIL_FLAGS = ("since", "until")


def people_arguments(sub: Subparsers) -> None:
    """`logbook people [NAME|merge|review|drift|nearby|mail|gifts|ingest|ask|not-with|lives-with|lives-in|
    city]`."""
    s = sub.add_parser(
        "people",
        help="who the record names; NAME, merge, review, drift, nearby, mail",
        description="everyone the record names, never the owner: channels, days together, last real contact;"
        " --priority: ranked by a plain score; NAME: one person's page; merge: the same person named twice;"
        " review: who the sources saw that the record has not placed, proposed against the people it names;"
        " drift: who you used to see and have drifted from; nearby PLACE: who has been seen where you go;"
        " mail: which mail is a person's (someone the record names sent it to you, or you sent it to one)"
        " and which is other mail, counted, never an address or a name (RFC 0045);"
        " facts NAME: first and last name, birthday, company, role, city, each with where it comes from;"
        " questions: at most five at a time, where the sources disagree or say nothing;"
        " gifts [NAME]: the gifts you gave and were given, `add gift` writes them;"
        " ingest NAME, ask NAME QUESTION: the relationship reader, experimental: a question answered by the"
        " model of LOGBOOK_DREAM_ENDPOINT under the `relationship` entry of policy/crossing.json, from the"
        " person's lines at or under its max_tier on signed days, every claim citing them or unsupported;"
        " not-with NAME --from D1 --to D2, lives-with NAME --from D [--until D], lives-in NAME CITY: your"
        " word on who was there, one note each; city CITY [--trip ID]: your people in a city, seen or"
        " not yet on a journey (RFC 0043)",
    )
    s.add_argument(
        "name",
        nargs="?",
        metavar="NAME|merge|review|facts|questions|drift|nearby|mail|gifts|ingest|ask|not-with|lives-with|"
        "lives-in|city",
        help="one person's page: a name, an entity id, an email address, a phone number or kind:value;"
        " `merge`: the same person named twice or more, proposals with the evidence, merged only when told;"
        " `review`: the observed people not yet placed, proposed against the canonical ones, numbered,"
        " accepted or rejected only when told; `drift`: many days together in a year, no real contact"
        " for long; `nearby PLACE`: the people seen at or near a place; `mail`: the window's mail, a"
        " person's or other mail, counted; `gifts [NAME]`: the gifts given and received, in the day's"
        " order, or one person's; `ingest NAME`: one person's"
        " lines read into the relationship reader's store; `ask NAME QUESTION`: a question answered"
        " from it by the model, every claim citing lines of it or listed as unsupported, nothing written"
        " (experimental); `not-with`, `lives-with`, `lives-in NAME CITY`, `city CITY`: who was there",
    )
    s.add_argument(
        "place",
        nargs="?",
        metavar="PLACE",
        help="nearby: lat,lon, a name of places.json, a city of the airports table, or an airport code;"
        " gifts, ingest, ask, not-with, lives-with, lives-in: the person, as `people NAME` finds them;"
        " city: the city",
    )
    s.add_argument(
        "question",
        nargs="?",
        metavar="QUESTION",
        help="ask: the question about the person; lives-in: the city",
    )
    s.add_argument(
        "--show-prompt", action="store_true", help="ask: print the prompt and the lines sent to the model"
    )
    s.add_argument(
        "--ceiling",
        type=float,
        metavar="USD",
        help="ask: what the question may spend on the model, in US dollars; else `ceiling_usd` of"
        " policy/spend.json",
    )
    s.add_argument(
        "--dry-run",
        action="store_true",
        help="ask: send nothing; print the call it would make and its estimated tokens and cost;"
        " review --auto: the counts per rule and per decision, nothing written; merge --pair: what it would"
        " write, nothing written",
    )
    s.add_argument(
        "--window",
        nargs=2,
        metavar=("FROM", "TO"),
        help="ingest: the local days read, both inclusive",
    )
    s.add_argument(
        "--year",
        metavar="YYYY",
        help="one year (default the whole record; --priority: the last year; drift: the year the days"
        " together are counted in)",
    )
    s.add_argument(
        "--min-days",
        type=int,
        metavar="N",
        help=f"drift: at least N days together in one year (default {people_drift_default('min')})",
    )
    s.add_argument(
        "--quiet-days",
        type=int,
        metavar="M",
        help=f"drift: no real contact in more than M days (default {people_drift_default('quiet')})",
    )
    s.add_argument(
        "--show", action="store_true", help="drift: the days together of each, with where; never a word"
    )
    s.add_argument(
        "--journey",
        metavar="ID",
        help="nearby: where this journey or flight line goes",
    )
    s.add_argument(
        "--since",
        metavar="YYYY-MM-DD",
        help="mail: the first local day (default: the 30 days ending --until, which who was there's"
        " options carry)",
    )
    s.add_argument(
        "--days",
        nargs=2,
        metavar=("FROM", "TO"),
        help="nearby: the places planned on these days: located calendar entries, flights, journeys",
    )
    s.add_argument(
        "--radius",
        type=float,
        metavar="KM",
        help=f"nearby: how near a stay must be to the place (default {people_drift_default('radius')} km)",
    )
    s.add_argument(
        "--json",
        action="store_true",
        help="the report, the page, the ranking, or merge's and review's proposals or lines written, as JSON",
    )
    s.add_argument(
        "--accept",
        action="append",
        metavar="N[,N]",
        help="review: accept these proposals: the alias lines `people merge` writes, one per identifier seen",
    )
    s.add_argument(
        "--reject",
        action="append",
        metavar="N[,N]",
        help="review: reject these proposals: one line each saying the two are not the same person",
    )
    s.add_argument(
        "--all-above", metavar="SCORE", help="review: accept every proposal at or above this score"
    )
    s.add_argument(
        "--from-google",
        action="store_true",
        help="review: your Google contacts and other contacts as a name source, read with the one Google key"
        " (LOGBOOK_DRIVE_SA_KEY, LOGBOOK_DRIVE_USER): evidence for a pair, a name for a new person, and the"
        " contacts that share an address or a number; never a line of them; kept 24 h in"
        " state/google-contacts.json; give it with --accept and --reject too",
    )
    s.add_argument(
        "--auto",
        action="store_true",
        help="review: accept and reject by the rules of policy/review.json, writing what --accept and"
        " --reject write; what no rule decides stays for you",
    )
    s.add_argument(
        "--undo-auto",
        action="store_true",
        help="review: take back every placement and refusal the rules wrote since --since DAY, one"
        " retraction each; what you decided yourself stands; --dry-run counts them",
    )
    s.add_argument(
        "--create-above",
        type=int,
        metavar="DAYS",
        help="review: a new person for each unplaced named identifier nobody is proposed for, seen on at"
        " least DAYS days since --since YEAR; prints a random sample of 20 to check",
    )
    s.add_argument(
        "--move",
        nargs="+",
        metavar="ID",
        help="tidy: make organisations of these entries of its list (a company resolution per ref)",
    )
    s.add_argument(
        "--name",
        dest="tidy_name",
        action="store_true",
        help="tidy: give the people named only by their id the name their identifiers say",
    )
    from .who import people_arguments as who_arguments

    who_arguments(s)
    from . import facts

    facts.people_arguments(s)
    g = s.add_mutually_exclusive_group()
    g.add_argument(
        "--priority",
        action="store_true",
        help="rank the people by a plain score: days together, messages both ways, meetings, recency",
    )
    g.add_argument(
        "--propose", action="store_true", help="merge: list the proposals with their evidence (the default)"
    )
    g.add_argument(
        "--apply",
        nargs="+",
        metavar="ID",
        help="merge: merge these proposals: one alias line per ref of a secondary",
    )
    g.add_argument(
        "--pair",
        nargs=2,
        metavar=("KEEP", "OTHER"),
        help="merge: make OTHER the same person as KEEP by hand, for two people of one name no evidence"
        " links; the alias lines --apply writes; with --dry-run, what it would write",
    )
    g.add_argument(
        "--export-review",
        metavar="FILE",
        help="merge: write the proposals as a CSV to mark, one row per secondary; review: the queue as a"
        " CSV, one row per proposal with its stable id, `decision` empty; nothing written to the record",
    )
    g.add_argument(
        "--apply-review",
        metavar="FILE",
        help="merge: merge the rows marked `yes` in a review file; review: apply the marked CSV by each"
        " pair's id at this head, `yes` or `accept` accepts, `no` or `reject` rejects, empty skips",
    )
    s.set_defaults(fn=cmd_people)


def cmd_people(a: argparse.Namespace) -> None:
    """`people [--year YYYY] [--json]`: every person the record's resolution lines name and has
    heard from in the window, never the owner — the channels, first and last contact, days
    together, nights under one roof, places shared, birthday and last real contact — read through
    the index (`logbook.core.people`). The window is the whole record, or one year, clipped to the days
    the record has a line on. Nothing is written. `people NAME` is one person's page (`cmd_person`);
    `people merge` the duplicates (`_people_merge`)."""
    from . import facts, who

    dry = (ASK, REVIEW, MERGE, TIDY, facts.FACTS)
    if (a.ceiling is not None and a.name != ASK) or (a.dry_run and a.name not in dry):
        print(
            "people: --ceiling and --dry-run go with `people ask NAME QUESTION`; --dry-run also with"
            " `people review --auto`, `--create-above` and `--undo-auto`, `merge --pair`, `tidy` and"
            " `facts`",
            file=sys.stderr,
        )
        sys.exit(2)
    facts.refuse_flags(a)
    if a.name != TIDY and (a.move is not None or a.tidy_name):
        print("people: --move and --name go with `people tidy`", file=sys.stderr)
        sys.exit(2)
    if a.name == DETACH:
        _people_detach(Logbook.find(), a)
        return
    if a.name in who.PEOPLE_FORMS:
        who.people_form(a)
        return
    if a.name == MAIL:  # its window's last day is who was there's --until, so before that refusal
        if a.from_ is not None or a.to is not None:
            print("people mail: --from and --to are not its window; --since and --until are", file=sys.stderr)
            sys.exit(2)
        if a.trip is not None:  # who was there's, refused here as on every other form
            print("people mail: --trip goes with `people city`", file=sys.stderr)
            sys.exit(2)
        cmd_people_mail(a)
        return
    who.refuse_people_flags(a)
    if a.name in facts.FORMS:
        if a.question is not None or a.since is not None or a.until is not None:
            print(f"people {a.name}: takes no window and no question", file=sys.stderr)
            sys.exit(2)
        facts.people_form(a)
        return
    if a.name in (INGEST, ASK):
        _relationship(Logbook.find(), a)
        return
    if a.question is not None or a.window is not None:
        print("people: QUESTION goes with `people ask`, --window with `people ingest`", file=sys.stderr)
        sys.exit(2)
    by_since = a.create_above is not None or a.undo_auto
    if a.name == REVIEW and a.since is not None and a.until is None and by_since:
        if a.place is not None:
            print(f"people: {a.place!r}: a second word goes with `people nearby PLACE` only", file=sys.stderr)
            sys.exit(2)
        _people_review(Logbook.find(), a)  # its --since is --create-above's year, --undo-auto's day
        return
    if any(getattr(a, flag) is not None for flag in MAIL_FLAGS):
        print(
            "people: --since and --until go with `people mail`",
            file=sys.stderr,
        )
        sys.exit(2)
    if a.name == TIDY:
        if a.place is not None:
            print("people tidy: takes no second word", file=sys.stderr)
            sys.exit(2)
        _people_tidy(Logbook.find(), a)
        return
    if a.name == GIFTS:
        _people_gifts(Logbook.find(), a)
        return
    if a.place is not None and a.name != NEARBY:
        print(f"people: {a.place!r}: a second word goes with `people nearby PLACE` only", file=sys.stderr)
        sys.exit(2)
    if a.name == MERGE:
        _people_merge(Logbook.find(), a)
        return
    if a.name == REVIEW:
        _people_review(Logbook.find(), a)
        return
    if a.name == NEARBY:
        _people_nearby(Logbook.find(), a)
        return
    if any(getattr(a, flag) is not None for flag in NEARBY_FLAGS):
        print("people: --journey, --days and --radius go with `people nearby`", file=sys.stderr)
        sys.exit(2)
    if a.name == DRIFT:
        _people_drift(Logbook.find(), a)
        return
    if any(getattr(a, flag) not in (None, False) for flag in DRIFT_FLAGS):
        print("people: --min-days, --quiet-days and --show go with `people drift`", file=sys.stderr)
        sys.exit(2)
    if any(getattr(a, flag) for flag in MERGE_FLAGS):
        print(
            "people: --propose, --apply and --pair go with `people merge`, --export-review and --apply-review"
            " with `people merge` or `people review`",
            file=sys.stderr,
        )
        sys.exit(2)
    if any(getattr(a, flag) for flag in REVIEW_FLAGS):
        print(
            "people: --accept, --reject, --all-above, --from-google, --auto, --create-above and"
            " --undo-auto go with `people review`",
            file=sys.stderr,
        )
        sys.exit(2)
    if a.name is not None:
        if a.priority:
            print("people: --priority ranks everyone; it takes no NAME", file=sys.stderr)
            sys.exit(2)
        cmd_person(a)
        return
    lb = Logbook.find()
    if a.priority:
        _people_priority(lb, a)
        return
    try:
        window = _people_window(lb, a.year)
        if window is None:
            print(json.dumps(people.empty(), indent=2) if a.json else f"no people: {_no_days(a.year)}")
            return
        report = people.read(lb, *window)
    except (ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people: {e}", file=sys.stderr)
        sys.exit(2)
    if a.json:
        print(json.dumps(report.to_json(), indent=2, ensure_ascii=False))
        return
    for text in people.rows(report):
        print(text)


def _people_merge(lb: Logbook, a: argparse.Namespace) -> None:
    """`people merge [--propose | --apply ID... | --pair KEEP OTHER [--dry-run] | --export-review FILE |
    --apply-review FILE] [--json]`:
    the same person named twice or more by the resolution lines (`logbook.contrib.people_merge`), proposed
    with the evidence and never merged on its own. `--apply` and `--apply-review` append the alias
    lines (RFC 0006) through `Logbook.append`; every id or row is checked before the first one."""
    from ..contrib import people_merge

    if any(getattr(a, flag) for flag in REVIEW_FLAGS):
        print(
            "people merge: --accept, --reject, --all-above and --from-google go with `people review`",
            file=sys.stderr,
        )
        sys.exit(2)
    if a.dry_run and not a.pair:
        print("people merge: --dry-run goes with --pair", file=sys.stderr)
        sys.exit(2)
    from ..contrib import people_ahead

    if people_ahead.answer(lb, "merge", a, ("apply", "pair", "export_review", "apply_review")):
        return  # the proposals as the close read them, at this head (`people_ahead`)
    try:
        report = people_ahead.once("merge", lambda: people_merge.read(lb))
        if a.pair:
            _say_merged([people_merge.pair(lb, report, a.pair[0], a.pair[1], a.dry_run)], a.json)
            return
        if a.apply:
            _say_merged(people_merge.apply(lb, report, a.apply), a.json)
            return
        if a.apply_review:
            rows = people_merge.read_review(Path(a.apply_review))
            applied, done = people_merge.apply_review(lb, report, rows)
            for row in done:
                print(f"row {row.line}: already merged, skipped")
            if not applied and not done:
                print(f"nothing marked in {a.apply_review}: write `yes` in `apply` on the rows to merge")
            _say_merged(applied, a.json)
            return
        if a.export_review:
            n = people_merge.export_review(report, Path(a.export_review))
            proposals = _plural(len(report.proposals), "proposal")
            count = _plural(n, "row")
            print(f"wrote {count} for {proposals} to {a.export_review}; mark `apply` and run --apply-review")
            return
    except (people_merge.MergeError, ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people merge: {e}", file=sys.stderr)
        sys.exit(2)
    if a.json:
        print(json.dumps(report.to_json(), indent=2, ensure_ascii=False))
        return
    for text in people_merge.rows(report):
        print(text)


def _say_merged(applied: list[people_merge.Applied], as_json: bool) -> None:
    from ..contrib import people_merge

    if as_json:
        print(json.dumps({"applied": [a.to_json() for a in applied]}, indent=2, ensure_ascii=False))
        return
    for text in people_merge.applied_rows(applied):
        print(text)


def _people_review(lb: Logbook, a: argparse.Namespace) -> None:
    """`people review [--from-google] [--accept N[,N]] [--reject N[,N]] [--all-above SCORE]
    | --export-review FILE | --apply-review FILE] [--json]`:
    the observed people the record has not placed, proposed against the canonical ones, ranked by the
    evidence and numbered (`logbook.contrib.people_review`); nothing is written unless told. `--accept`
    and `--all-above` append the alias lines `people merge` writes, `--reject` one `entity-review/v1`
    line of type person per pair, all through `Logbook.append`; every number is checked before the
    first line. With `--from-google` the owner's Google contacts are a name source too
    (`logbook.contrib.google_contacts`): read on the one Google key, or from the cache in state/ within
    its TTL, never a line of them. `--export-review FILE` writes the queue as a CSV to mark and
    `--apply-review FILE` applies it, every row matched by its pair's id at this head, checked before
    the first line (`people_review.read_review`, `decide`). The sitting is `review person`'s
    (`logbook.commands.review.sitting`), the book handed to `PersonQueue`."""
    from ..contrib import people_review
    from .review import sitting

    if any(getattr(a, flag) for flag in MERGE_FLAGS if flag not in DOCUMENT_FLAGS):
        print("people review: --propose, --apply and --pair go with `people merge`", file=sys.stderr)
        sys.exit(2)
    if a.undo_auto:
        _people_review_undo(lb, a)
        return
    if a.create_above is not None:
        _people_review_create(lb, a)
        return
    if a.auto:
        _people_review_auto(lb, a)
        return
    if a.dry_run:
        print("people review: --dry-run goes with --auto, --create-above or --undo-auto", file=sys.stderr)
        sys.exit(2)
    from ..contrib import people_ahead

    if people_ahead.answer(lb, "review", a, (*REVIEW_FLAGS, *DOCUMENT_FLAGS)):
        return  # the queue as the close read it, at this head (`people_ahead`)
    book = _google_contacts(lb) if a.from_google else None
    try:
        sitting(PersonQueue(book), lb, a)
        writes = (a.accept, a.reject, a.all_above, a.apply_review)
        if book is not None and any(x is not None for x in writes):
            _write_birthdays(lb, book, a.json)
    except (people_review.ReviewError, ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people review: {e}", file=sys.stderr)
        sys.exit(2)


def _people_review_auto(lb: Logbook, a: argparse.Namespace) -> None:
    """`people review --auto [--dry-run] [--json]`: the queue decided by the rules of
    `policy/review.json` (`logbook.contrib.review_rules`). The yeses get the lines `--accept` writes, the
    no's the lines `--reject` writes; what no rule decides stays for the owner. `--dry-run` prints the
    counts per rule and per decision and writes nothing. A record without the file is decided by the
    default rules, and the first `--auto` that writes writes the file, so the owner can read and change
    them."""
    from ..contrib import people_review, review_rules

    others = (a.accept, a.reject, a.all_above, a.export_review, a.apply_review)
    if any(x is not None for x in others):
        print(
            "people review: --auto decides by the rules; it goes with --dry-run, --from-google and --json"
            " alone",
            file=sys.stderr,
        )
        sys.exit(2)
    book = _google_contacts(lb) if a.from_google else None
    try:
        report = people_review.read(lb, book)
        decided = people_review.by_rules(lb, report)
        written = [] if a.dry_run else people_review.auto(lb, report, decided)
    except (people_review.ReviewError, ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people review: {e}", file=sys.stderr)
        sys.exit(2)
    made = None if a.dry_run else review_rules.write_default(lb.root)
    if a.json:
        found = decided.to_json()
        found["dry_run"] = bool(a.dry_run)
        found["not_people"] = dict(Counter(kind for kind, _o in report.not_people))
        found["written"] = [w.to_json() for w in written]
        print(json.dumps(found, indent=2, ensure_ascii=False))
        return
    for text in review_rules.rows(decided, a.dry_run):
        print(text)
    for text in people_review._not_people_rows(report):
        print(text)
    yes = len(decided.of(review_rules.YES_DECISION))
    no = len(decided.of(review_rules.NO_DECISION))
    left = len(decided.of(review_rules.OWNER_DECISION))
    if a.dry_run:
        print(
            f"nothing written: `people review --auto` accepts the {yes}, rejects the {no};"
            f" {left} stay for you in `people review`"
        )
        return
    lines = sum(len(w.lines) for w in written)
    print(
        f"written: {yes} accepted, {no} rejected, {_plural(lines, 'line')}; {left} for you in `people review`"
    )
    if made is not None:
        print(f"the rules are in {review_rules.REVIEW_FILE.as_posix()}, the defaults; change them there")
    if book is not None:
        _write_birthdays(lb, book, a.json, a.dry_run)


def _people_review_undo(lb: Logbook, a: argparse.Namespace) -> None:
    """`people review --undo-auto --since DAY [--dry-run] [--json]`: what the rules wrote since the day,
    placements and refusals, taken back by one retraction each (`people_tidy.undo_auto`)."""
    from ..contrib import people_tidy

    others = (a.accept, a.reject, a.all_above, a.export_review, a.apply_review, a.create_above)
    if any(x is not None for x in others) or a.auto or a.from_google or a.since is None:
        print(
            "people review: --undo-auto goes with --since YYYY-MM-DD, and --dry-run and --json alone",
            file=sys.stderr,
        )
        sys.exit(2)
    try:
        done = people_tidy.undo_auto(lb, a.since, a.dry_run)
    except people_tidy.TidyError as e:
        print(f"people review: {e}", file=sys.stderr)
        sys.exit(2)
    if a.json:
        data = {
            "since": a.since,
            "dry_run": bool(a.dry_run),
            "placements": done.placements,
            "refusals": done.refusals,
            "lines": [str(line["id"]) for line in done.lines],
            "retractions": [str(line["id"]) for line in done.retractions],
        }
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    if not done.lines:
        print(f"nothing to take back: no line a rule wrote since {a.since} stands")
        return
    what = f"{_plural(done.placements, 'placement')} and {_plural(done.refusals, 'refusal')}"
    if a.dry_run:
        print(f"would take back {what} the rules wrote since {a.since}; nothing written")
        return
    print(
        f"took back {what} the rules wrote since {a.since}: {_plural(len(done.retractions), 'line')};"
        " they are yours to decide now in `people review`, and no rule decides them again"
    )


def _people_review_create(lb: Logbook, a: argparse.Namespace) -> None:
    """`people review --create-above DAYS --since YEAR [--dry-run] [--json]`: a person for each unplaced,
    named identifier nobody is proposed for, seen on at least DAYS days since 1 January of YEAR; a random
    sample of 20 printed for the owner to check."""
    from ..contrib import people_review, people_tidy, review_rules

    others = (a.accept, a.reject, a.all_above, a.export_review, a.apply_review, a.auto or None)
    if any(x is not None for x in others) or a.since is None:
        print(
            "people review: --create-above DAYS goes with --since YEAR, and --dry-run and --json alone",
            file=sys.stderr,
        )
        sys.exit(2)
    try:
        report = people_review.read(lb, _google_contacts(lb) if a.from_google else None)
        rules, owner = review_rules.read(lb.root), people_review.owner_keys(lb, report)
        found = people_tidy.create_candidates(report, a.create_above, a.since, rules, owner)
    except (people_tidy.TidyError, ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people review: {e}", file=sys.stderr)
        sys.exit(2)
    shown = people_tidy.sample(found, report.head)
    created = [] if a.dry_run else people_tidy.create(lb, report, found, a.create_above, a.since)
    if a.json:
        data = {
            "candidates": len(found),
            "created": [{"id": c.entity, "name": c.observed.name, "lines": len(c.lines)} for c in created],
            "sample": [o.to_json() for o in shown],
        }
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    verb = "would create" if a.dry_run else "created"
    lines = sum(len(c.lines) for c in created)
    tail = "; nothing written" if a.dry_run else f", {_plural(lines, 'line')}"
    who = _plural(len(found), "person", "people")
    print(f"{verb} {who} seen on {a.create_above}+ days since {a.since}{tail}")
    if shown:
        print(f"a random sample of {len(shown)}, to check:")
        for o in shown:
            print(f"  {o.name}  {o.key[1]} · {_plural(len(o.days), 'day')} · {o.first} {EN_DASH} {o.last}")


EN_DASH = "\u2013"


def _write_birthdays(lb: Logbook, book: google_contacts.Book, as_json: bool, dry_run: bool = False) -> None:
    """The birthdays the owner's Google contacts hold for people who have none yet, written (one line
    each, `people_tidy.birthdays`), or counted with --dry-run."""
    from ..contrib import people_review, people_tidy

    report = people_review.read(lb, book)
    found = people_tidy.birthdays(report)
    if not found:
        return
    if dry_run:
        print(f"birthdays: {_plural(len(found), 'person', 'people')} would get one from your Google contacts")
        return
    lines = people_tidy.write_birthdays(lb, report, found)
    out = sys.stderr if as_json else sys.stdout
    print(f"birthdays: {_plural(len(lines), 'line')}, from your Google contacts", file=out)


def _people_detach(lb: Logbook, a: argparse.Namespace) -> None:
    """`people detach IDENTIFIER [--from NAME] [--json]`: one retraction of the line standing for the
    identifier, so a placement or an alias is undone (`people_tidy.detach`)."""
    from ..contrib import people_tidy

    if a.place is None or a.question is not None:
        print("people detach: say one identifier: an address, a +number or kind:value", file=sys.stderr)
        sys.exit(2)
    if a.to is not None or a.until is not None or a.trip is not None:
        print("people detach: --from NAME is its only option", file=sys.stderr)
        sys.exit(2)
    try:
        done = people_tidy.detach(lb, a.place, a.from_)
    except people_tidy.TidyError as e:
        print(f"people detach: {e}", file=sys.stderr)
        sys.exit(2)
    if a.json:
        print(
            json.dumps(
                {
                    "ref": {"kind": done.ref[0], "value": done.ref[1]},
                    "from": done.label,
                    "was": done.was,
                    "retraction": str(done.retraction["id"]),
                    "now": done.back,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return
    if done.was == "refused":
        print(
            f"took back the refusal of {done.ref[1]} for {done.label}: 1 line"
            f" (seq {done.retraction['seq']}); yours to decide in `people review`"
        )
        return
    now = f"; it is {done.back}'s again" if done.back else "; nobody's now, and no rule places it again"
    print(f"detached {done.ref[1]} from {done.label or 'nobody'}: 1 line (seq {done.retraction['seq']}){now}")


def _people_tidy(lb: Logbook, a: argparse.Namespace) -> None:
    """`people tidy [--dry-run] [--move ID...] [--name] [--json]`: the people that look like organisations,
    boats or places, the ones named only by their id, the ones holding an identifier of yours; `--move`
    makes organisations of listed ones, `--name` names the nameless."""
    from ..contrib import people_review, people_tidy

    review = people_review.read(lb)
    owner = review.owner.entities if review.owner is not None else frozenset()
    found = people_tidy.tidy(lb, people_review.owner_keys(lb, review), owner, people_review.observed(lb))
    try:
        lines = []
        if a.move:
            people_tidy.check_move(found, a.move)  # every id before the first line
            if not a.dry_run:
                lines += people_tidy.move(lb, found, a.move)
        if not a.dry_run and a.tidy_name:
            lines += people_tidy.name(lb, found)
    except people_tidy.TidyError as e:
        print(f"people tidy: {e}", file=sys.stderr)
        sys.exit(2)
    if a.json:
        print(
            json.dumps(
                {"entries": [u.to_json() for u in found], "written": [str(x["id"]) for x in lines]},
                indent=2,
                ensure_ascii=False,
            )
        )
        return
    if not found:
        print(
            "nothing to tidy: no entry looks like an organisation, a boat or a place, and everyone has a name"
        )
        return
    print(f"{_plural(len(found), 'entry', 'entries')} to look at again")
    width = max(len(u.kind) for u in found)
    for u in found:
        print(f"  {u.kind:<{width}}  {u.label}  {u.entity} · {u.why}")
    if lines:
        print(f"written: {_plural(len(lines), 'line')}")
    elif a.dry_run or not (a.move or a.tidy_name):
        print("nothing written: `people tidy --move ID...` makes organisations, `--name` names the nameless")


class PersonQueue(Queue):
    """The person's queue as `review` drives it (`logbook.commands.review.sitting`): people review's
    reading and writing (`logbook.contrib.people_review`), its numbers and its rows. `book` is the
    owner's Google contacts (`people review --from-google`), a name source the reading weighs; None
    without the flag, and always from `review person`."""

    kind = "person"

    def __init__(self, book: google_contacts.Book | None = None) -> None:
        from ..contrib import people_review

        self.module = people_review
        self.error = people_review.ReviewError
        self.book = book

    def named(self, a: argparse.Namespace) -> list[tuple[str, str]]:
        found = super().named(a)
        if found:
            raise self.error(
                "--name goes with a new org, idea, asset or place;"
                " a person's name is their resolution's label"
            )
        return found

    def read(self, lb: Logbook, a: argparse.Namespace) -> Any:
        return self.module.read(lb, self.book)

    def numbers(self, text: Sequence[str] | None) -> list[int]:
        return self.module.numbers(text)

    def pick(self, report: Any, wanted: Sequence[int]) -> list[Any]:
        return self.module.pick(report, wanted)

    def above(self, report: Any, score: str) -> list[Any]:
        return self.module.above(report, score)

    def write(
        self, lb: Logbook, report: Any, chosen: Sequence[tuple[Any, str | None]], rejected: Sequence[Any]
    ) -> list[Any]:
        return [
            *self.module.accept(lb, report, [p for p, _name in chosen]),
            *self.module.reject(lb, report, rejected),
        ]

    def rows(self, report: Any, shown: Sequence[Any], a: argparse.Namespace) -> Iterable[str]:
        return self.module.rows(report)

    def written_rows(self, written: Sequence[Any]) -> Iterable[str]:
        return self.module.written_rows(written)

    def export_review(self, report: Any, path: Path) -> int:
        return self.module.export_review(report, path)

    def decide(self, report: Any, path: Path) -> Any:
        return self.module.decide(report, self.module.read_review(path))


def _google_contacts(lb: Logbook) -> google_contacts.Book:
    """The owner's Google contacts for `people review --from-google`: the cache within its TTL, else read
    on the one Google key. Exit 2 when the key is not set or not good, 1 when Google cannot be read; a
    book whose scope is not delegated is said on stderr and left out."""
    import os

    from ..contrib import google_contacts
    from ..contrib.adapters import service_account

    try:
        account = service_account.configure(os.environ)
    except ValueError as e:
        print(f"people review: --from-google: {e}", file=sys.stderr)
        sys.exit(2)
    if account is None:
        print(f"people review: --from-google: set {' and '.join(service_account.ENV)}", file=sys.stderr)
        sys.exit(2)
    try:
        book = google_contacts.load(lb.root, account)
    except OSError as e:  # service_account.GoogleError is one
        print(f"people review: --from-google: {e}", file=sys.stderr)
        sys.exit(1)
    for name in book.refused:
        print(
            f"people review: --from-google: {name} not read; the delegation does not grant"
            f" {service_account.SCOPES[name]}",
            file=sys.stderr,
        )
    return book


def _relationship(lb: Logbook, a: argparse.Namespace) -> None:
    """`people ingest NAME --window FROM TO [--json]` and `people ask NAME QUESTION [--json]`, the
    relationship reader (EXPERIMENTAL, `logbook/contrib/relationship/README.md`), under the
    `relationship` entry of `policy/crossing.json`. `ingest` reads the person's authorized input set
    and writes their store under `state/relationship/`, never a line; `ask` answers from the store with
    every cited id resolved against the record, or marked unsupported, and writes nothing."""
    from ..contrib.relationship import ask, reader
    from ..contrib.relationship.model import AnswerFailed

    word = a.name
    try:
        if a.place is None:
            raise reader.RelationshipError(f"say whom: `people {word} NAME`")
        if word == INGEST:
            if a.question is not None or a.window is None:
                raise reader.RelationshipError("say the window, and only the window: --window FROM TO")
            if a.show_prompt:
                raise reader.RelationshipError("--show-prompt goes with `people ask`; ingest sends nothing")
            found, where = reader.ingest(lb, a.place, *a.window)
            if a.json:
                print(
                    json.dumps(
                        {
                            "person": found.person,
                            "read_count": len(found.items),
                            "held_back": found.held_back,
                            "peers": len(found.peers),
                        },
                        indent=2,
                    )
                )
                return
            held = f", {found.held_back} held back above the ceiling" if found.held_back else ""
            print(
                f"{found.label} · {found.span} · {_plural(len(found.items), 'line')}{held}"
                f" · {_plural(len(found.peers), 'peer')} · {where.relative_to(lb.root).as_posix()}"
            )
            return
        if a.window is not None:
            raise reader.RelationshipError("--window goes with `people ingest`; ask reads the store's window")
        if a.question is None:
            raise reader.RelationshipError("say the question: `people ask NAME QUESTION`")
        if a.show_prompt and a.json:
            raise reader.RelationshipError("--show-prompt prints the prompt as text; leave out --json")
    except (ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people {word}: {e}", file=sys.stderr)
        sys.exit(1 if isinstance(e, AnswerFailed) else 2)
    a.no_write = False  # `people ask` writes nothing either way
    with spending.metered(lb, "people ask", a, "people ask") as meter:
        try:
            answer = ask.ask(lb, a.place, a.question, say=print if a.show_prompt else None)
        except (ValueError, stays.SettingsError, policy.PolicyError) as e:
            spending.stopped(meter, spending.again(["people", ASK, a.place, a.question], a.ceiling))
            print(f"people {word}: {e}", file=sys.stderr)
            sys.exit(1 if isinstance(e, AnswerFailed) else 2)
        if a.json:
            print(json.dumps(answer.to_json(), indent=2, ensure_ascii=False))
            if meter.calls:
                print(meter.summary(), file=sys.stderr)  # stdout is the JSON
            return
        for text in ask.rows(answer):
            print(text)
        spending.spent(meter)


def people_drift_default(what: str) -> str:
    """The defaults the help names, without importing the readers at parser time."""
    return {"min": "20", "quiet": "365", "radius": "50"}[what]


def _people_drift(lb: Logbook, a: argparse.Namespace) -> None:
    """`people drift [--min-days N] [--quiet-days M] [--year YYYY] [--show] [--json]`: the canonical
    people with at least N days together in one year whose last real contact is more than M days
    ago (`logbook.contrib.people_drift`), most days together first. Nothing is written."""
    from ..contrib import people_drift

    if a.priority:
        print("people drift: --priority ranks everyone; drift is its own list", file=sys.stderr)
        sys.exit(2)
    try:
        found = people_drift.drift(
            lb,
            people_drift.DEFAULT_MIN_DAYS if a.min_days is None else a.min_days,
            people_drift.DEFAULT_QUIET_DAYS if a.quiet_days is None else a.quiet_days,
            a.year,
        )
    except (ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people drift: {e}", file=sys.stderr)
        sys.exit(2)
    if found is None:
        print(json.dumps({"window": None, "people": []}) if a.json else "no people: the record has no lines")
        return
    if a.json:
        print(json.dumps(found.to_json(a.show), indent=2, ensure_ascii=False))
        return
    for text in people_drift.drift_rows(found, a.show):
        print(text)


def _people_nearby(lb: Logbook, a: argparse.Namespace) -> None:
    """`people nearby PLACE | --journey ID | --days FROM TO [--radius KM] [--json]`: the canonical
    people seen at or near a place, or at each place the owner has planned on those days
    (`logbook.contrib.people_nearby`), with their last contact. Nothing is written."""
    from ..contrib import people_nearby
    from ..core.export import parse_day
    from ..core.flights import Airports

    asked = [x for x in (a.place, a.journey, a.days) if x is not None]
    if len(asked) != 1:
        print("people nearby: say one of PLACE, --journey ID or --days FROM TO", file=sys.stderr)
        sys.exit(2)
    if a.priority or any(getattr(a, flag) not in (None, False) for flag in DRIFT_FLAGS):
        print(
            "people nearby: --priority, --min-days, --quiet-days and --show do not go with it",
            file=sys.stderr,
        )
        sys.exit(2)
    radius = people_nearby.DEFAULT_RADIUS_KM if a.radius is None else a.radius
    try:
        airports = Airports.load()
        known = stays.read_places(lb.root, stays.read_settings(lb.root).radius_m)
        span = None
        unplaced: list[dict[str, object]] = []
        if a.place is not None:
            targets = [people_nearby.place(a.place, known, airports)]
        elif a.journey is not None:
            targets = [people_nearby.journey(lb, a.journey, known, airports)]
        else:
            span = (parse_day(a.days[0]).isoformat(), parse_day(a.days[1]).isoformat())
            targets, unplaced = people_nearby.planned(lb, *span, known, airports, radius)
        found = people_nearby.nearby(lb, targets, radius, airports, span, unplaced)
    except (ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people nearby: {e}", file=sys.stderr)
        sys.exit(2)
    if a.json:
        print(json.dumps(found.to_json(), indent=2, ensure_ascii=False))
        return
    for text in people_nearby.rows(found):
        print(text)


def render_listing(argv: Sequence[str]) -> str | None:
    """What `logbook <argv>` prints, run in this process with its output caught; None when the command
    exits with a status other than 0. The close reads the people's listings through it
    (`people_ahead.build`), so a kept listing is the command's own output, byte for byte."""
    import contextlib
    import io

    from .parser import build_parser

    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            a = build_parser().parse_args(list(argv))
            a.fn(a)
    except SystemExit as e:
        if e.code not in (None, 0):
            return None
    return out.getvalue()


def _people_priority(lb: Logbook, a: argparse.Namespace) -> None:
    """`people --priority [--year YYYY] [--json]`: the canonical people heard in the last year (or
    the year), ranked by the plain score `logbook.contrib.people_review.score` documents. Nothing
    is written."""
    from ..contrib import people_ahead, people_review

    if people_ahead.answer(lb, "priority", a, ("year",)):
        return  # the ranking as the close read it, at this head and today (`people_ahead`)
    try:
        ranked = people_ahead.once("priority", lambda: people_review.priority(lb, a.year))
    except (ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"people: {e}", file=sys.stderr)
        sys.exit(2)
    if ranked is None:
        print(json.dumps({"window": None, "people": []}) if a.json else f"no people: {_no_days(a.year)}")
        return
    if a.json:
        print(json.dumps(ranked.to_json(), indent=2, ensure_ascii=False))
        return
    for text in people_review.priority_rows(ranked):
        print(text)


def cmd_person(a: argparse.Namespace) -> None:
    """`people <name-or-ref> [--year YYYY] [--json]` (`person` until 0.6): one person's page — the
    same numbers as `people`, then the shared days, most recent first. The name is a label, a unique
    first or last name, an entity id, an email address, a phone number or `kind:value`. Nothing is
    written."""
    lb = Logbook.find()
    try:
        window = _people_window(lb, a.year)
        if window is None:
            raise ValueError(_no_days(a.year))
        report = people.read(lb, *window)
        who = people.find(a.name, report)
    except (ValueError, stays.SettingsError, policy.PolicyError) as e:
        print(f"person: {e}", file=sys.stderr)
        sys.exit(2)
    data = people.page(report, who)
    if a.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    for text in people.person_rows(data):
        print(text)


def _people_window(lb: Logbook, year: str | None) -> tuple[str, str] | None:
    """The whole record (the first to the last local day with a line of any kind), or `--year`
    clipped to it; None for an empty record or a year the record has no day in."""
    whole = reading.record_days(lb)
    if whole is None:
        return None
    if year is None:
        return whole
    if not re.fullmatch(r"\d{4}", year):
        raise ValueError(f"not a year (YYYY): {year!r}")
    first, last = max(f"{year}-01-01", whole[0]), min(f"{year}-12-31", whole[1])
    return None if last < first else (first, last)


def _no_days(year: str | None) -> str:
    return "the record has no lines" if year is None else f"the record has no days in {year}"


def _people_gifts(lb: Logbook, a: argparse.Namespace) -> None:
    """`people gifts [NAME] [--json]`: `gifts.gifts`, both ways, in the day's order (RFC 0043); a name
    the record cannot place is one sentence on stderr, exit 2. No number stands beside a name."""
    try:
        person = gifts.whose(lb, a.place) if a.place is not None else None
        found = gifts.gifts(lb, person=person)
    except gifts.GiftError as e:
        print(f"people: {e}", file=sys.stderr)
        sys.exit(2)
    if a.json:
        given = sum(1 for g in found if g.direction == gifts.GIVEN)
        data = {
            "person": person.entity if person else None,
            "name": person.name if person else None,
            "given": given,
            "received": len(found) - given,
            "gifts": [g.to_json() for g in found],
        }
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    if not found:
        whose = f" with {person.name}" if person else " in the record"
        print(f"no gifts{whose}; `logbook add gift DAY NAME WHAT` writes one")
        return
    if person:
        print(f"gifts with {person.name}")
    print(gifts.counts(found))
    for g in found:
        print(f"{g.day}  {gifts.said(g)}  #{g.line['seq']}")
