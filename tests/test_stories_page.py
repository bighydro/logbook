"""The Stories page (`logbook.contrib.stories_page`): what people told, as they told it, and the same story
on the pages of the people in it. Synthetic: the Oslo persona and their people, who do not exist."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from persona import KARI, KARI_ID, OLA, OLA_ID, TZ, resolution

from logbook.contrib import serve, stories_page
from logbook.core import story
from logbook.core.store import Logbook

NOW = datetime(2026, 7, 1, 10, 0, tzinfo=UTC)
OWNER_ID = "019cadd3-6bc0-7dcd-9133-0000000000aa"
INES = "ines@example.org"
EVA, EVA_ID = "eva@example.org", "019cadd3-6bc0-7dcd-9133-000000000003"
FERRY = "We missed the last ferry and slept in the boathouse. Nobody was angry."


def _told(
    text: str, teller: str, listener: str, about: str | None, at: str = "2026-06-10T18:30:00Z", **more: Any
) -> dict[str, Any]:
    tier = more.pop("tier", 2)
    payload: dict[str, Any] = {
        "schema": story.SCHEMA,
        "raw_id": f"story:{text[:24]}",
        "text": text,
        "told_at": at,
        "teller": {"ref": {"kind": "email", "value": teller}},
        "listener": {"ref": {"kind": "email", "value": listener}},
        **more,
    }
    if about:
        payload["refers_to"] = story.parse_refers_to(about)
    return {"at": at, "source": "manual", "kind": "story", "tier": tier, "payload": payload}


def _wrote(who: str, text: str, n: int) -> dict[str, Any]:
    """A message from `who`, so the record has heard them and they have a page."""
    payload = {
        "schema": "message/v1",
        "raw_id": f"m{n}",
        "chat": {"id": f"c{n}", "type": "direct"},
        "sender": {"kind": "email", "value": who},
        "from_me": False,
        "text": text,
    }
    return {
        "at": "2026-06-09T08:00:00Z",
        "source": "whatsapp",
        "kind": "message",
        "tier": 2,
        "payload": payload,
    }


@pytest.fixture
def lb(tmp_path: Path) -> Iterator[Logbook]:
    lb = Logbook.init(tmp_path / "lb", TZ)
    (lb.root / "policy").mkdir(exist_ok=True)
    (lb.root / "policy" / "owner.json").write_text(json.dumps({"emails": [INES]}), encoding="utf-8")
    lb.append_many(
        [
            resolution(("email", INES), OWNER_ID, "Ines Nordmann"),
            resolution(("email", KARI["email"]), KARI_ID, "Kari Nordmann"),
            resolution(("email", OLA["email"]), OLA_ID, "Ola Nordmann"),
            resolution(("email", EVA), EVA_ID, "Eva Nordmann"),
            _wrote(KARI["email"], "Home soon.", 1),
            _wrote(OLA["email"], "Bring the map.", 2),
        ]
    )
    yield lb


def _site(lb: Logbook, **more: Any) -> serve.Site:
    return serve.Site(lb, now=lambda: NOW, **more)


def _get(site: serve.Site, path: str = stories_page.PATH) -> str:
    response = site.respond(path)
    assert response.status == 200, response.status
    return response.body.decode("utf-8")


def _words(page: str) -> str:
    """The page's own words: no tags, no style, one space between them."""
    body = page.partition("<main")[2].partition("</main>")[0]
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", body)).split()).replace(" .", ".").replace(" ,", ",")


def _section(page: str) -> str:
    found = re.search(r'<section class="part told">.*?</section>', page, re.S)
    return found.group(0) if found else ""


def test_a_story_is_shown_as_told_with_who_told_it_and_when_it_was(lb: Logbook) -> None:
    lb.append_many([_told(FERRY, OLA["email"], INES, "2012-09", title="The last ferry", confidence="sure")])
    page = _get(_site(lb))
    said = _words(page)
    assert "September 2012" in said and "The last ferry" in said and FERRY in said
    assert "Ola Nordmann told you this, and was sure of it." in said
    assert "Told on 10 June" in said
    assert f'href="/people/{OLA_ID}"' in page
    body = page.partition("<main")[2].partition("</main>")[0]
    assert "<script" not in page and "<form" not in body, "it is read, and asks for nothing"


@pytest.mark.parametrize(
    ("teller", "listener", "expected"),
    [
        (OLA["email"], INES, "Ola Nordmann told you this."),
        (INES, OLA["email"], "You told Ola Nordmann this."),
        (OLA["email"], KARI["email"], "Ola Nordmann told Kari Nordmann this."),
        (INES, INES, "You told this yourself."),
        ("unknown@example.org", INES, "Someone told you this."),
    ],
)
def test_who_told_whom_is_one_true_sentence(lb: Logbook, teller: str, listener: str, expected: str) -> None:
    lb.append_many([_told(FERRY, teller, listener, None)])
    page = _get(_site(lb))
    assert expected in _words(page)
    assert "unknown@example.org" not in page, "an address is not a name"


@pytest.mark.parametrize(
    ("about", "expected"),
    [
        ("2012", "2012"),
        ("2012-09-04", "4 September 2012"),
        ("1950s", "The 1950s"),
        ("before the war", "Before the war"),
        (None, "No time said"),
    ],
)
def test_the_time_is_said_as_precisely_as_the_teller_said_it(
    lb: Logbook, about: str | None, expected: str
) -> None:
    lb.append_many([_told(FERRY, OLA["email"], INES, about)])
    assert f'<p class="when">{expected}</p>' in _get(_site(lb))


def test_stories_run_in_the_order_they_happened_the_undated_last(lb: Logbook) -> None:
    lb.append_many(
        [
            _told("Undated.", OLA["email"], INES, "before the war"),
            _told("Later.", OLA["email"], INES, "2012"),
            _told("Earlier.", OLA["email"], INES, "1961"),
        ]
    )
    said = _words(_get(_site(lb)))
    assert said.index("Earlier.") < said.index("Later.") < said.index("Undated.")


def test_the_people_in_a_story_have_it_on_their_pages(lb: Logbook) -> None:
    lb.append_many(
        [
            _told(
                f"{FERRY} Kari\nNordmann rowed us home.", OLA["email"], INES, "2012", title="The last ferry"
            ),
            _told("The bank said no.", INES, OLA["email"], None),
        ]
    )
    site = _site(lb)
    ola = _section(_get(site, f"/people/{OLA_ID}"))
    assert "The last ferry" in ola and "Ola Nordmann told you this." in _words(f"<main>{ola}</main>")
    assert "The bank said no." in ola and f'href="{stories_page.PATH}#story-' in ola
    kari = _section(_get(site, f"/people/{KARI_ID}"))
    assert "The last ferry" in kari and "The bank said no." not in kari
    page = _get(site)
    assert "Kari Nordmann is in it." in _words(page)
    anchor = re.search(r"#(story-[^\"]+)", kari)
    assert anchor is not None and f'id="{anchor.group(1)}"' in page


def test_a_first_name_or_part_of_a_word_puts_nobody_in_a_story(lb: Logbook) -> None:
    lb.append_many([_told("Kari and the Kari Nordmannsen boat.", OLA["email"], INES, "2012")])
    site = _site(lb)
    assert "is in it" not in _words(_get(site))
    assert _section(_get(site, f"/people/{KARI_ID}")) == "", "no story, no section"


def test_a_story_said_to_be_about_someone_is_on_their_page(lb: Logbook) -> None:
    kari = {"ref": {"kind": "email", "value": KARI["email"]}, "name": "Kari Nordmann"}
    words = "Kari rowed us home, Kari Nordmann of all people."
    lb.append_many([_told(words, OLA["email"], INES, "2012", about_people=[kari])])
    site = _site(lb)
    said = _words(_get(site))
    assert "It is about Kari Nordmann." in said and "is in it" not in said, "said once"
    assert "Kari rowed us home" in _section(_get(site, f"/people/{KARI_ID}"))


def test_a_story_may_be_about_its_teller_you_and_someone_with_no_name(lb: Logbook) -> None:
    refs = [OLA["email"], INES, "unknown@example.org"]
    about = [{"ref": {"kind": "email", "value": r}} for r in refs]
    lb.append_many([_told(FERRY, OLA["email"], INES, "2012", about_people=about)])
    page = _get(_site(lb))
    assert "It is about Ola Nordmann, you and someone." in _words(page)
    assert "unknown@example.org" not in page


def test_two_people_of_one_name_are_neither(lb: Logbook) -> None:
    lb.append_many(
        [
            resolution(
                ("email", "kari.two@example.org"), "019cadd3-6bc0-7dcd-9133-000000000009", "Kari Nordmann"
            ),
            _told("Kari Nordmann rowed us home.", OLA["email"], INES, "2012"),
        ]
    )
    assert "is in it" not in _words(_get(_site(lb)))


def test_someone_known_only_from_a_story_is_named_and_not_linked(lb: Logbook) -> None:
    lb.append_many([_told("The bees lived in the attic.", EVA, INES, "1950s")])
    site = _site(lb)
    page = _get(site)
    assert "Eva Nordmann told you this." in _words(page)
    assert f"/people/{EVA_ID}" not in page and site.respond(f"/people/{EVA_ID}").status == 404


def test_a_retracted_or_retold_story_is_gone_and_the_gate_holds(lb: Logbook) -> None:
    lb.append_many(
        [
            _told("It was 1962.", OLA["email"], INES, "1962"),
            _told("Never said.", OLA["email"], INES, "1962"),
            _told("A private one.", OLA["email"], INES, "1962", tier=3),
        ]
    )
    first, wrong, private = (line for line in lb.lines() if line["kind"] == "story")
    lb.append_many([_told("It was 1961.", OLA["email"], INES, "1961", supersedes=first["id"])])
    lb.retract(wrong["seq"], "never said")
    said = _words(_get(_site(lb)))
    assert "It was 1961." in said and "It was 1962." not in said and "Never said." not in said
    assert "A private one." in said
    gated = _site(lb, tiers=(1, 2))
    assert "A private one." not in _get(gated) and "It was 1961." in _get(gated)
    assert "A private one." not in _get(gated, f"/people/{OLA_ID}")
    assert private["id"] not in _get(gated)


def test_a_long_story_opens_with_its_beginning(lb: Logbook) -> None:
    parts = [f"Part {n}. " + "The sea was calm and nobody spoke. " * 8 for n in range(6)]
    lb.append_many([_told("\n\n".join(parts), OLA["email"], INES, "2012")])
    page = _get(_site(lb))
    before, _, rest = page.partition("<summary>The rest of the story</summary>")
    assert "Part 0." in before and "Part 5." not in before and "Part 5." in rest


def test_the_words_are_escaped(lb: Logbook) -> None:
    lb.append_many([_told("<script>alert(1)</script>", OLA["email"], INES, "<b>then</b>", title="<i>x</i>")])
    for path in (stories_page.PATH, f"/people/{OLA_ID}"):
        page = _get(_site(lb), path)
        assert "<script" not in page and "<b>then" not in page and "<i>x" not in page


def test_no_story_yet_says_how_to_keep_one(tmp_path: Path) -> None:
    site = _site(Logbook.init(tmp_path / "Empty", TZ))
    page = _get(site)
    assert "logbook add story" in page
    assert f'href="{stories_page.PATH}"' in _get(site, "/life")


def test_an_exported_site_has_no_stories(lb: Logbook) -> None:
    lb.append_many([_told(FERRY, OLA["email"], INES, "2012")])
    static = _site(lb, href=lambda path: path)
    assert static.respond(stories_page.PATH).status == 404
    assert stories_page.PATH not in _get(static, "/life")
    assert _section(_get(static, f"/people/{OLA_ID}")) == ""


def test_reading_the_page_writes_nothing(lb: Logbook) -> None:
    lb.append_many([_told(FERRY, OLA["email"], INES, "2012")])
    before = lb.meta["head"]
    _get(_site(lb))
    assert Logbook(lb.root).meta["head"] == before
