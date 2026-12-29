"""`people facts` and `people questions`: what is known of a person, fact by fact with its source, and the
round of at most five questions that keeps it right (RFC 0053, `logbook.contrib.facts`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from ..core.policy import PolicyError
from ..core.store import Logbook
from .common import _plural

if TYPE_CHECKING:
    from ..contrib import facts as reader

FACTS = "facts"  # `people facts NAME | --from-contacts FILE [--dry-run] | --undo BATCH [--dry-run]`
QUESTIONS = "questions"  # `people questions [--yes ID | --say ID ANSWER | --dont-know ID]`
FORMS = (FACTS, QUESTIONS)
FACTS_FLAGS = ("from_contacts", "from_linkedin", "undo")
QUESTIONS_FLAGS = ("yes", "say", "dont_know")


def people_arguments(s: argparse.ArgumentParser) -> None:
    s.add_argument(
        "--from-contacts",
        metavar="FILE",
        help="facts: read an address book's .vcf export: names, birthday, company, role and city of the"
        " people the record names, each a line of its own; with --dry-run, only the counts",
    )
    s.add_argument(
        "--from-linkedin",
        metavar="FILE",
        help="facts: read LinkedIn's Connections.csv, or the export: names, company and position of the"
        " people whose LinkedIn profile the record has placed; with --dry-run, only the counts",
    )
    s.add_argument(
        "--undo",
        metavar="BATCH",
        help="facts: take back one answer, or everything one file gave, by its batch",
    )
    s.add_argument("--yes", metavar="ID", help="questions: yes, as the question suggests")
    s.add_argument("--say", nargs=2, metavar=("ID", "ANSWER"), help="questions: the answer in your words")
    s.add_argument(
        "--dont-know",
        metavar="ID",
        help="questions: leave it open; nothing is written, and it is not asked again",
    )


def refuse_flags(a: argparse.Namespace) -> None:
    for form, flags in ((FACTS, FACTS_FLAGS), (QUESTIONS, QUESTIONS_FLAGS)):
        if a.name != form and any(getattr(a, flag) is not None for flag in flags):
            shown = ", ".join("--" + flag.replace("_", "-") for flag in flags)
            print(f"people: {shown} go with `people {form}`", file=sys.stderr)
            sys.exit(2)


def people_form(a: argparse.Namespace) -> None:
    from ..contrib import facts

    try:
        if a.name == FACTS:
            _facts(Logbook.find(), a)
        else:
            _questions(Logbook.find(), a)
    except (facts.FactError, PolicyError) as e:
        print(f"people {a.name}: {e}", file=sys.stderr)
        sys.exit(2)


def _facts(lb: Logbook, a: argparse.Namespace) -> None:
    from ..contrib import facts

    asked = [a.place, a.from_contacts, a.from_linkedin, a.undo]
    if sum(x is not None for x in asked) != 1:
        raise facts.FactError("say one of NAME, --from-contacts FILE, --from-linkedin FILE and --undo BATCH")
    if a.dry_run and a.place is not None:
        raise facts.FactError("--dry-run goes with --from-contacts, --from-linkedin and --undo")
    if a.undo is not None:
        gone = facts.undo(lb, a.undo, a.dry_run)
        if a.json:
            print(json.dumps({"undone": len(gone), "written": not a.dry_run}))
            return
        print(f"{'would take back' if a.dry_run else 'took back'} {_plural(len(gone), 'fact')} of {a.undo}")
        return
    if a.from_contacts is not None or a.from_linkedin is not None:
        _from_file(lb, a)
        return
    with lb.index() as idx:
        person = facts.find(facts.people(lb, idx), a.place)
    if a.json:
        print(json.dumps(person.to_json(), indent=2, ensure_ascii=False))
        return
    print(person.label)
    for k in person.known().values():
        print(f"  {facts.WORDS[k.field]:<14}{_said(k)}")


def _said(k: reader.Known) -> str:
    from ..contrib import facts

    def value(text: str) -> str:
        return facts.spoken(text) if k.field == "birthday" else text

    if k.fact is None or k.value is None:
        return "not known" if k.placeholder is None else "not known (1 January, not confirmed)"
    text = f"{value(k.value)}  ({facts.FROM[k.fact.basis]}, {k.fact.at[:10]})"
    if k.disputed:
        text += "".join(f"; {facts.SAYS[o.basis]} {value(o.value)}" for o in k.others)
    return text


def _from_file(lb: Logbook, a: argparse.Namespace) -> None:
    from ..contrib import facts

    if a.from_linkedin is not None:
        found, name = facts.from_linkedin(lb, Path(a.from_linkedin)), "linkedin"
    else:
        found, name = facts.from_contacts(lb, Path(a.from_contacts)), "contacts"
    batch = f"{name}-{found.head[:12]}"
    by_field = {name: sum(d.field == name for d in found.drafts) for name in facts.FIELDS}
    people = len({d.person.entity for d in found.drafts})
    if not a.dry_run and found.drafts:
        facts.write(lb, found.drafts, batch, found.head)
    if a.json:
        print(
            json.dumps(
                {
                    "cards": found.counts,
                    "facts": len(found.drafts),
                    "people": people,
                    "fields": by_field,
                    "batch": None if a.dry_run or not found.drafts else batch,
                },
                indent=2,
            )
        )
        return
    cards = found.counts
    print(
        f"{_plural(cards.get(facts.CARDS, 0), 'card')} · {cards.get(facts.NOBODY, 0)} of {facts.NOBODY}"
        f" · {cards.get(facts.SEVERAL, 0)} {facts.SEVERAL}, left alone"
    )
    print(f"{_plural(len(found.drafts), 'new fact')} about {_plural(people, 'person', 'people')}")
    for name, n in by_field.items():
        if n:
            print(f"  {facts.WORDS[name]:<14}{n}")
    if a.dry_run:
        print("nothing written: run it again without --dry-run")
    elif found.drafts:
        print(f"written; take it all back with `logbook people facts --undo {batch}`")


def _questions(lb: Logbook, a: argparse.Namespace) -> None:
    from ..contrib import facts

    given = [a.yes, a.say, a.dont_know]
    if a.place is not None:
        raise facts.FactError("takes no second word")
    if a.dry_run or sum(x is not None for x in given) > 1:
        raise facts.FactError("say one of --yes ID, --say ID ANSWER and --dont-know ID")
    if a.dont_know is not None:
        q = facts.leave(lb, a.dont_know)
        print(json.dumps({"left": q.id}) if a.json else "Left open. Nothing is guessed.")
        return
    if a.yes is not None or a.say is not None:
        question_id, value = (a.yes, None) if a.yes is not None else a.say
        q, batch, lines = facts.answer(lb, question_id, value)
        if a.json:
            print(json.dumps({"answered": q.id, "batch": batch, "lines": [x["seq"] for x in lines]}))
            return
        print(q.opens)
        print(f"take it back with `logbook people facts --undo {batch}`")
        return
    found = facts.questions(lb)
    if a.json:
        print(json.dumps({"questions": [q.to_json() for q in found]}, indent=2, ensure_ascii=False))
        return
    if not found:
        print("Nothing to ask today.")
        return
    for q in found:
        print(f"{q.id}  {q.ask}")
        print(f"              {q.why}")
        print(f"              What it opens: {q.opens}")
