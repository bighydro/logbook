"""`/people/questions`: the day's round of at most five questions about people, one at a time (RFC 0053,
`facts.round_today`), and `known`, what is known of a person on their own page.

**The round.** One question fills the page: whose it is, what is asked, what the record found, and what the
answer opens. Yes says what the question suggests; a field takes the owner's own words; Don't know leaves it
open and writes nothing. After an answer the page says what it opened, with Undo and Next beside it. After
the last, it says what is known now, in the owner's words, and that nothing is waiting: no new question comes
until the next day. No score, no streak and no share of anything done is shown or kept (VISION.md): the marks
above the question say where in the round it is, and the round is short.

The page is always read as it stands (`library_build.LIVE_PAGES`), never built ahead and never tagged: the
round is kept beside the index, not in the record. It has no script; its forms post to `ANSWER` through the
server's write gate (`serve.Site.write`), and each writes what `people questions` and `people facts --undo`
write. It is not on an exported site, and a gate below `TIER` has no such page.

**On a person's page** (`known`): first and last name, birthday, company, role, city and how they met, each
with where it comes from, and beside it what another source says when they disagree and the owner has not
decided. Never on an exported site: what is known of a person stays home (RFC 0053 rule 7)."""

from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import TYPE_CHECKING
from urllib.parse import quote

from . import day_rhythm, door_people, doors, facts

if TYPE_CHECKING:
    from .serve import Site

PATH = "/people/questions"
ANSWER = "/people/questions/answer"  # POST only
TIER = 3  # a wish or a name may rest on a tier-3 line: the round is for a gate that reads them all
YES, SAY, LEAVE, UNDO = ACTS = ("yes", "say", "leave", "undo")
HINT = {
    "birthday": "12 March, or 12 March 1985",
    "city": "the city they live in",
    "met": "how or where you met",
}
STYLE = """
.door-people.round{max-width:40rem}
.door-people .marks-of{display:flex;gap:6px;list-style:none;padding:0;margin:18px 0}
.door-people .marks-of li{flex:1;height:5px;border-radius:3px;background:var(--dp-line)}
.door-people .marks-of li.said{background:var(--dp-ink)}
.door-people .marks-of li.now{background:var(--dp-rule)}
.door-people .ask{font:34px/1.12 var(--dp-serif);font-weight:400;margin:0 0 12px;overflow-wrap:anywhere}
.door-people .opens{border-top:1px solid var(--dp-line);padding:14px 0 0;margin:16px 0 0;
color:var(--dp-pencil)}
.door-people .opens b{color:var(--dp-ink);font-weight:500}
.door-people form.answer{display:grid;gap:10px;margin:18px 0 0}
.door-people.round .pills{margin:20px 0 0}
.door-people form.answer label{display:grid;gap:6px;font-size:14px;color:var(--dp-pencil)}
.door-people form.answer input[type=text]{width:100%;min-height:48px;padding:0 14px;border-radius:12px;
border:1px solid var(--dp-rule);background:var(--dp-paper);color:var(--dp-ink);font:16px var(--dp-sans)}
.door-people form.answer button{width:100%;min-height:48px;border-radius:24px;border:1px solid var(--dp-ink);
background:none;color:var(--dp-ink);font:16px var(--dp-sans);
font-weight:500;cursor:pointer}
.door-people form.answer button.first{background:var(--dp-ink);color:var(--dp-paper)}
.door-people form.answer button.quiet{border-color:var(--dp-line);color:var(--dp-pencil)}
.door-people ul.now-known{list-style:none;padding:0;margin:14px 0}
.door-people ul.now-known li{padding:10px 0;border-bottom:1px solid var(--dp-soft)}
.door-people .known-of dl{margin:0}
.door-people .known-of div{padding:10px 0;border-bottom:1px solid var(--dp-soft)}
.door-people .known-of dt{font-size:14px;color:var(--dp-pencil)}
.door-people .known-of dd{margin:0;overflow-wrap:anywhere}
.door-people .known-of dd small{display:block;font-size:14px;color:var(--dp-pencil)}
"""


def readable(site: Site) -> bool:
    return not site.static and day_rhythm.reads_up_to(TIER, site.tiers)


def everyone(site: Site) -> dict[str, facts.Person]:
    """The people and their facts, read once for the record as it stands."""

    def read() -> dict[str, facts.Person]:
        with site.lb.index() as idx:
            return facts.people(site.lb, idx)

    return site.shared(("facts",), read)


def page(site: Site, params: Mapping[str, str]) -> str:
    """The question asked now, the answer just given (`?said=ID`), or the end of the round."""
    with site._review_lock:  # the observed people are read once, as the review's queue is
        found = facts.round_today(site.lb, site.now())
    out = [
        '<div class="door-people round">\n',
        f"<p>{door_people._link(site, '← People', '/people', 'back mono')}</p>\n",
    ]
    if not found.asked:
        out.append("<h1>Nothing to ask today</h1>\n")
        out.append('<p class="lead">Your sources agree, or have said nothing new.</p>\n</div>\n')
        return _document(site, out)
    said = next((a for a in found.asked if a.question.id == params.get("said") and not a.open), None)
    asked = next((a for a in found.asked if a.open), None)
    here = said or asked
    out.append('<ul class="marks-of" aria-hidden="true">')
    out += [
        f'<li class="{"now" if a is here and a.open else "" if a.open else "said"}"></li>'
        for a in found.asked
    ]
    out.append("</ul>\n")
    if said is not None:
        out.append(_answered(site, said, asked is None))
    elif asked is not None:
        out.append(_question(site, asked.question))
    else:
        out.append(_end(site, found))
    out.append("</div>\n")
    return _document(site, out)


def _document(site: Site, out: list[str]) -> str:
    return doors.page(
        site, doors.PEOPLE, "Questions about people", "".join(out), style_=door_people.STYLE + STYLE
    )


def _form(question: facts.Question, body: str) -> str:
    return (
        f'<form class="answer" method="post" action="{ANSWER}">'
        f'<input type="hidden" name="id" value="{question.id}">{body}</form>\n'
    )


def _button(act: str, words: str, cls: str = "") -> str:
    marked = f' class="{cls}"' if cls else ""
    return f'<button{marked} name="act" value="{act}">{words}</button>'


def _question(site: Site, q: facts.Question) -> str:
    name = door_people._link(site, escape(q.person.label), door_people.person_path(q.person.entity))
    words = None if q.suggestion is None else escape(facts.shown(q.field, q.suggestion))
    label = f"Their {facts.WORDS[q.field]}" if words is None else "Something else"
    hint = escape(HINT.get(q.field, facts.WORDS[q.field]))
    own = (
        f'<label>{label}<input type="text" name="answer" maxlength="{facts.SAID_MAX}" autocomplete="off"'
        f' placeholder="{hint}" required></label>'
    )
    return (
        f'<p class="kicker">{name}</p>\n<h1 class="ask">{escape(q.ask)}</h1>\n<p>{escape(q.why)}</p>\n'
        f'<p class="opens"><b>What it opens.</b> {escape(q.opens)}</p>\n'
        + ("" if words is None else _form(q, _button(YES, f"Yes, {words}", "first")))
        + _form(q, own + _button(SAY, "Save", "first" if words is None else ""))
        + _form(q, _button(LEAVE, f"Don{chr(8217)}t know", "quiet"))
    )


def _answered(site: Site, a: facts.Asked, last: bool) -> str:
    q = a.question
    following = door_people._link(site, "Finish" if last else "Next", PATH, "pill dark")
    if a.left:
        return (
            '<h1 class="ask">Left open</h1>\n<p>Nothing was written, and nothing is guessed.</p>\n'
            f'<p class="pills">{following}</p>\n'
        )
    path = door_people.person_path(q.person.entity)
    name = door_people._link(site, escape(q.person.label), path)
    said = escape(facts.shown(q.field, a.said or ""))
    return (
        f'<h1 class="ask">{said}</h1>\n<p>{name}: {escape(facts.WORDS[q.field])}, in your words.</p>\n'
        f'<p class="opens">{escape(q.opens)}</p>\n<p class="pills">{following}</p>\n'
        + _form(q, _button(UNDO, "Undo", "quiet"))
    )


def _end(site: Site, found: facts.Round) -> str:
    said = [a for a in found.asked if a.said is not None]
    out = ['<h1 class="ask">That was all for today</h1>\n']
    if said:
        out.append('<p>What is known now, in your words:</p>\n<ul class="now-known">\n')
        for a in said:
            q = a.question
            name = door_people._link(site, escape(q.person.label), door_people.person_path(q.person.entity))
            again = door_people._link(site, "change", f"{PATH}?said={quote(q.id)}")
            value = escape(facts.shown(q.field, a.said or ""))
            out.append(f"<li>{name}<br>{escape(facts.WORDS[q.field])}: {value} · {again}</li>\n")
        out.append("</ul>\n")
    out.append('<p class="mute">Nothing is waiting.</p>\n')
    return "".join(out)


def write(site: Site, form: Mapping[str, str]) -> str:
    """One act of the page, and where it sends the owner back to; `facts.FactError` for what is refused,
    before anything is written."""
    act, question_id = form.get("act", ""), form.get("id", "")
    if act not in ACTS or not question_id:
        raise facts.FactError("the form names a question (id) and an act: yes, say, leave or undo")
    now = site.now()
    if act == UNDO:
        batch = facts.round_today(site.lb, now).find(question_id).batch
        if batch is None:
            raise facts.FactError("that answer was taken back already")
        facts.undo(site.lb, batch)
        return PATH
    if act == LEAVE:
        facts.leave(site.lb, question_id, now)
    else:
        text = form.get("answer", "")
        if act == SAY and not text.strip():
            raise facts.FactError("the answer is empty")
        facts.answer(site.lb, question_id, text if act == SAY else None, now)
    return f"{PATH}?said={quote(question_id)}"


def invitation(site: Site) -> str:
    """The way to the round from the People door."""
    if not readable(site):
        return ""
    link = door_people._link(site, "A few questions", PATH, "pill")
    return (
        '<section class="part"><p class="pills">' + link + "</p>\n"
        f'<p class="mute">At most {("no", "one", "two", "three", "four", "five")[facts.ROUND]} a day, where'
        " your sources disagree or say nothing.</p>\n</section>\n"
    )


def known(site: Site, entity: str) -> str:
    """What is known of a person, for their own page; nothing when nobody has said anything, or when the
    gate does not read every line it rests on."""
    if site.static:
        return ""
    person = everyone(site).get(entity)
    if person is None or not person.facts:
        return ""
    if not all(day_rhythm.reads_up_to(f.tier, site.tiers) for f in person.facts):
        return ""
    rows = []
    for name, k in person.known().items():
        if k.value is None or k.fact is None:
            continue
        said = f"{_cap(facts.FROM[k.fact.basis])}, {door_people.date_words(k.fact.at[:10])}"
        if k.disputed:
            said += "".join(f". {_cap(facts.SAYS[o.basis])} {facts.shown(name, o.value)}" for o in k.others)
        rows.append(
            f"<div><dt>{escape(_cap(facts.WORDS[name]))}</dt>"
            f"<dd>{escape(facts.shown(name, k.value))}<small>{escape(said)}</small></dd></div>\n"
        )
    if not rows:
        return ""
    return f'<section class="part known-of"><h2>What is known</h2>\n<dl>\n{"".join(rows)}</dl>\n</section>\n'


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]
