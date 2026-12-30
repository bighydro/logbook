"""`/people/questions` (`logbook/contrib/questions_page.py`): at most five questions about people a day, one
at a time, each saying what its answer opens, then the end; and what is known of a person on their own page.
Nobody here exists: the review fixture's people (`review_people.py`)."""

from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import phone_width
import pytest
from circle import message
from persona import utc
from review_people import PEOPLE, jid, review_record

from logbook.contrib import door_people, facts, library_build, people_ahead, questions_page, serve
from logbook.core import store
from logbook.core.store import Logbook

KARI, OLA, PER = PEOPLE[1], PEOPLE[2], PEOPLE[3]
NOW = datetime(2026, 6, 25, 10, 0, tzinfo=UTC)
TOMORROW = NOW + timedelta(days=1)
PATH, ANSWER = questions_page.PATH, questions_page.ANSWER


def say(lb: Logbook, p: dict[str, Any], name: str, value: str, basis: str) -> None:
    with lb.index() as idx:
        person = facts.find(facts.people(lb, idx), p["id"])
    facts.write(lb, [facts.Draft(person, name, value, basis)], "test", str(lb.meta["head"]))


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """Seven people whose city two sources disagree on, and Ola, whom the owner wished on 21 April twice."""
    lb = review_record(tmp_path, monkeypatch)
    for n in (1, *range(3, 9)):
        say(lb, PEOPLE[n], "city", "Oslo", facts.CONTACTS)
        say(lb, PEOPLE[n], "city", "Bergen", facts.CALENDAR)
    chat = (jid(OLA), "direct", OLA["first"])
    lb.append_many([message(utc(f"{y}-04-21", "10:00"), chat, "Happy birthday!") for y in (2025, 2026)])
    lb.append_many(
        [message(utc("2026-06-24", "09:00"), chat, "Hei", {"name": OLA["first"], "phone": OLA["phone"]})]
    )
    return lb


def site_of(lb: Logbook, now: datetime = NOW, **kwargs: Any) -> serve.Site:
    return serve.Site(lb, now=lambda: now, **kwargs)


def get(site: serve.Site, target: str = PATH) -> str:
    path, _, query = target.partition("?")
    response = site.respond(path, query)
    assert response.status == 200, response.body.decode("utf-8")
    return response.body.decode("utf-8")


def post(site: serve.Site, act: str, question: str, text: str = "") -> serve.Response:
    return site.write(ANSWER, {"act": act, "id": question, "answer": text}, "127.0.0.1", None)


def asked(page: str) -> str:
    """The id of the one question the page asks."""
    (found,) = set(re.findall(r'name="id" value="([0-9a-f]{12})"', page))
    return found


def words(page: str) -> str:
    main = page[page.index("<main") : page.index("</main>")]
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", main)).split())


def facts_of(lb: Logbook, p: dict[str, Any]) -> dict[str, facts.Known]:
    with lb.index() as idx:
        return facts.people(lb, idx)[p["id"]].known()


def test_one_question_says_why_it_asks_and_what_it_opens(lb: Logbook) -> None:
    page = get(site_of(lb))
    said = words(page)
    assert "Is Ola Nordmann's birthday on 21 April?" in said  # heard from last, so asked first
    assert "2025 and 2026" in said and "What it opens." in said
    assert "Yes, 21 April" in said and "Don\u2019t know" in said
    assert "<script" not in page


def test_an_answer_is_written_says_what_it_opened_and_can_be_undone(lb: Logbook) -> None:
    site = site_of(lb)
    question = asked(get(site))
    response = post(site, "yes", question)
    assert (response.status, response.location) == (303, f"{PATH}?said={question}")
    known = facts_of(lb, OLA)["birthday"]
    assert (known.value, known.settled) == ("--04-21", True)
    said = words(get(site, str(response.location)))
    assert said.startswith("← People 21 April") and "Their day comes up before it is past." in said
    assert "Undo" in said and "Next" in said
    assert post(site, "undo", question).location == PATH
    assert facts_of(lb, OLA)["birthday"].value is None
    assert asked(get(site)) == question  # asked again, first as before
    assert post(site, "undo", question).status == 400


def test_the_owners_own_words_win_and_can_be_changed(lb: Logbook) -> None:
    site = site_of(lb)
    question = asked(get(site))
    post(site, "say", question, "12 March 1985")
    assert facts_of(lb, OLA)["birthday"].value == "1985-03-12"
    post(site, "say", question, "13 March")
    known = facts_of(lb, OLA)["birthday"]
    assert (known.value, known.others) == ("--03-13", ())


@pytest.mark.parametrize(
    ("act", "text", "status"),
    [("say", "", 400), ("say", "soon", 400), ("say", "x" * 201, 400), ("guess", "", 400)],
)
def test_what_is_no_answer_is_refused_and_nothing_is_written(
    lb: Logbook, act: str, text: str, status: int
) -> None:
    site = site_of(lb)
    question, seq = asked(get(site)), lb.meta["seq"]
    response = post(site, act, question, text)
    assert response.status == status and "nothing was written" in response.body.decode("utf-8")
    assert post(site, "yes", "0" * 12).status == 400
    assert lb.meta["seq"] == seq and asked(get(site)) == question


def test_dont_know_writes_no_line_and_goes_on(lb: Logbook) -> None:
    site = site_of(lb)
    question, seq = asked(get(site)), lb.meta["seq"]
    page = words(get(site, str(post(site, "leave", question).location)))
    assert "Left open" in page and "nothing is guessed" in page
    assert lb.meta["seq"] == seq and asked(get(site)) != question


def test_the_round_ends_at_five_and_nothing_new_comes_until_tomorrow(lb: Logbook) -> None:
    site = site_of(lb)
    seen = []
    for n in range(facts.ROUND):
        page = get(site)
        seen.append(asked(page))
        last = get(site, str(post(site, "leave" if n == 1 else "yes", seen[-1]).location))
        assert ("Finish" in words(last)) == (n == facts.ROUND - 1)
    assert len(set(seen)) == 5
    end = get(site)
    said = words(end)
    assert "That was all for today" in said and "Nothing is waiting." in said
    assert "Ola Nordmann birthday: 21 April" in said and 'class="answer"' not in end
    again = get(serve.Site(lb, now=lambda: NOW))  # a server started again asks nothing more today
    assert "That was all for today" in words(again)
    tomorrow = asked(get(site_of(lb, TOMORROW)))
    assert tomorrow not in seen  # three people are left, the one left open not among them


def test_nothing_on_the_page_keeps_a_score(lb: Logbook) -> None:
    site = site_of(lb)
    pages = [get(site)]
    for _ in range(facts.ROUND):
        pages += [get(site, str(post(site, "yes", asked(get(site))).location))]
    for page in [*pages, get(site)]:
        said = words(page).casefold()
        assert not re.search(r"\bscore|streak|points\b|%|\d+ of \d+|\d+/\d+|complete|well done", said)


def test_a_record_with_nothing_to_ask_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lb = review_record(tmp_path, monkeypatch)
    assert "Nothing to ask today" in words(get(site_of(lb)))


def test_the_close_reads_the_round_ahead(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    people_ahead.close(lb, lambda _argv: None, NOW, say=lambda _text: None)
    monkeypatch.setattr(facts, "questions", lambda *_a: pytest.fail("read again"))
    assert asked(get(site_of(lb)))


def test_every_page_of_the_round_fits_a_phone(lb: Logbook) -> None:
    say(lb, OLA, "company", "Nordmann Verft og Sønner Aksjeselskap", facts.CONTACTS)
    site = site_of(lb)
    pages = [get(site)]
    for _ in range(facts.ROUND):
        pages.append(get(site, str(post(site, "yes", asked(get(site))).location)))
    pages += [get(site), get(site, f"/people/{OLA['id']}")]
    for page in pages:
        assert phone_width.problems(page) == []


def test_the_page_is_live_and_never_kept(lb: Logbook) -> None:
    assert library_build.live(PATH, "2026-06-25")
    assert site_of(lb).respond(PATH).etag is None


def test_a_busy_record_is_said_and_the_answer_is_kept_in_the_form(lb: Logbook) -> None:
    site = site_of(lb)
    question, seq = asked(get(site)), lb.meta["seq"]
    lock = lb.root.joinpath(*store.LOCK_FILE.parts)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        holder = {"pid": other.pid, "command": "logbook sync", "since": "2026-06-25T09:59:00Z"}
        lock.write_text(json.dumps(holder), encoding="utf-8")
        response = post(site, "say", question, "12 March")
    finally:
        lock.unlink(missing_ok=True)
        other.kill()
        other.wait()
    page = response.body.decode("utf-8")
    assert response.status == 409 and serve.BUSY in html.unescape(page)
    assert "your answer" in page and "12 March" in page
    assert lb.meta["seq"] == seq and asked(get(site)) == question


def test_the_server_does_not_load_the_adapters_for_it() -> None:
    code = "import sys, logbook.contrib.serve; print([m for m in sys.modules if 'contrib.adapters.' in m])"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, encoding="utf-8", check=True)
    assert "linkedin" not in done.stdout


def test_a_form_from_another_site_is_refused(lb: Logbook) -> None:
    site = site_of(lb)
    question, seq = asked(get(site)), lb.meta["seq"]
    form = {"act": "yes", "id": question}
    assert site.write(ANSWER, form, "127.0.0.1", "https://elsewhere.example.org").status == 403
    assert site.write(ANSWER, form, "192.0.2.7", None).status == 403
    assert site.respond(ANSWER).status == 405 and lb.meta["seq"] == seq


@pytest.mark.parametrize("tiers", [(1,), (1, 2)])
def test_a_gate_below_every_tier_has_no_questions(lb: Logbook, tiers: tuple[int, ...]) -> None:
    site = site_of(lb, tiers=tiers)
    assert site.respond(PATH).status == 404
    assert post(site, "yes", "0" * 12).status == 404


# -- a person's page -----------------------------------------------------------------------------------------


def test_a_persons_page_says_what_is_known_and_from_whom(lb: Logbook) -> None:
    say(lb, KARI, "given", "Kari", facts.CONTACTS)
    say(lb, KARI, "company", "Nordmann Verft", facts.PROFILE)
    page = get(site_of(lb), f"/people/{KARI['id']}")
    said = words(page)
    assert "What is known First name Kari Your contacts," in said
    assert "Company Nordmann Verft Their LinkedIn profile," in said
    assert "City Oslo Your contacts," in said and "Your calendar says Bergen" in said
    assert "What is known" not in words(get(site_of(lb), f"/people/{PEOPLE[9]['id']}"))


def test_an_answered_birthday_comes_up_before_it_is_past(lb: Logbook) -> None:
    say(lb, OLA, "birthday", "--07-01", facts.OWNER)
    site = site_of(lb)
    page = words(get(site, f"/people/{OLA['id']}"))
    assert "Birthday 1 July You," in page and "Their birthday." in page
    assert page.count("1 July") >= 1 and "Birthday 07-01" not in page
    assert [b.name for b in serve.day_rhythm.birthdays(site._directory(), "2026-06-28", 7, None)] == [
        "Ola Nordmann"
    ]


def test_an_exported_page_and_a_lower_gate_say_none_of_it(lb: Logbook) -> None:
    say(lb, KARI, "company", "Nordmann Verft", facts.CONTACTS)
    static = site_of(lb, href=lambda path: path)
    assert "Nordmann Verft" not in get(static, f"/people/{KARI['id']}")
    assert static.respond(PATH).status == 404
    low = site_of(lb, tiers=(1,))
    response = low.respond(f"/people/{KARI['id']}")
    assert "Nordmann Verft" not in response.body.decode("utf-8")


def test_the_people_door_leads_to_the_questions(lb: Logbook) -> None:
    assert f'href="{PATH}"' in get(site_of(lb), "/people")
    assert PATH not in get(site_of(lb, tiers=(1, 2)), "/people")
    assert door_people.person_path(OLA["id"]) in get(site_of(lb))
