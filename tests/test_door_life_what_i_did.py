"""What I did, a section of the Life door (`/life`): the owner's life as a CV, by chapter.

For each chapter the owner named (`chapter/v1`, ink): the organisations, with the owner's own word on
each (RFC 0037 `entity/v1` and `status/v1` lines), the projects (the named ideas), the places lived (the
most nights), the journeys, and how many people first appeared in it (a count, never beside a name).
Every row links to the record lines behind it. A model's draft of a chapter is pencil, apart from the
ink. What the record lacks is a question to the owner, never invented.

The record is the Life door's own (`test_door_life.life_record`: the persona's fortnight, 8 to 21 June
2026, two chapters, the Zürich trip named) and, written through the product's payload builders, two
orgs and an idea: the yard, Nordmann Verft AS, with the owner's `hold` (tier 3); the kiosk, Fjordkiosk
AS, with no word from the owner; and the idea "the tide clock", being built. Nobody here exists: the
Oslo persona, addresses at example.org."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

import pytest
import test_door_life as life
from test_door_life import CHAPTER, EARLIER, NAMES, TRIP_NAME, _page, _read, _site

from logbook.contrib import entities
from logbook.core.store import Logbook

YARD = ("019cadd3-6bc0-7dcd-9133-000000000201", "Nordmann Verft AS")
KIOSK = ("019cadd3-6bc0-7dcd-9133-000000000202", "Fjordkiosk AS")
IDEA = ("019cadd3-6bc0-7dcd-9133-000000000301", "the tide clock")
LINE = re.compile(r'href="/line/([^"?#]+)"')


def _first_line(lb: Logbook, day: str, kinds: tuple[str, ...]) -> str:
    with lb.index() as idx:
        row = idx.db.execute(
            f"SELECT id FROM lines WHERE day_local = ? AND kind IN ({','.join('?' * len(kinds))})"
            " ORDER BY at LIMIT 1",
            [day, *kinds],
        ).fetchone()
    assert row is not None, (day, kinds)
    return str(row[0])


def _entity(lb: Logbook, kind: str, who: tuple[str, str], evidence: list[str]) -> dict[str, Any]:
    return lb.append(
        at="2026-06-20T20:00:00Z",
        source="manual",
        kind="entity",
        tier=2,
        payload=entities.entity_payload(kind, who[0], who[1], evidence=evidence),
    )


def cv_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drafted: bool = False) -> Logbook:
    lb = life.life_record(tmp_path, monkeypatch)
    if drafted:
        lb = life._drafted(lb, {"max_tier": 2, "until": "2026-12-31"})
    seen = _first_line(lb, "2026-06-10", ("mail", "message", "event", "call"))
    _entity(lb, "org", YARD, [seen])
    lb.append(
        at="2026-06-20T20:01:00Z",
        source="manual",
        kind="status",
        tier=3,
        payload=entities.status_payload("org", YARD[0], YARD[1], "hold", since="2026-05-20"),
    )
    _entity(
        lb, "org", KIOSK, [_first_line(lb, "2026-06-12", ("mail", "message", "event", "call", "location"))]
    )
    _entity(lb, "idea", IDEA, [])
    lb.append(
        at="2026-06-20T20:02:00Z",
        source="manual",
        kind="status",
        tier=2,
        payload=entities.status_payload("idea", IDEA[0], IDEA[1], "build", since="2026-06-01"),
    )
    return Logbook(lb.root)


def _cv(text: str) -> str:
    found = re.search(r'<section class="[^"]*\bcv\b[^"]*".*?</section>', text, re.S)
    assert found is not None, "the page has a What I did section"
    return found.group(0)


def _chapters(section: str) -> dict[str, str]:
    """Each chapter's block by its name, in the order shown."""
    blocks = re.findall(r'<article class="cv-chapter">(.*?)</article>', section, re.S)
    out: dict[str, str] = {}
    for block in blocks:
        name = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S)
        assert name is not None
        out[html.unescape(re.sub(r"<[^>]*>", "", name.group(1))).replace("Chapter: ", "").strip()] = block
    return out


def _ids(text: str) -> list[str]:
    return [html.unescape(i) for i in LINE.findall(text)]


def _rows(block: str, cls: str) -> list[str]:
    return re.findall(rf'<li class="[^"]*\b{cls}\b[^"]*">(.*?)</li>', block, re.S)


# -- the section ---------------------------------------------------------------------------------------------


def test_what_i_did_is_the_life_by_chapter_newest_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = cv_record(tmp_path, monkeypatch)
    section = _cv(_page(_site(lb)))
    assert "<h2" in section and "What I did" in section
    found = _chapters(section)
    assert list(found) == [CHAPTER, EARLIER], "the chapters the owner named, the latest first"
    with lb.index() as idx:
        chapters = {str(line["payload"]["name"]): str(line["id"]) for line in idx.by_kind("chapter")}
    for name, block in found.items():
        head = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S)
        assert head is not None and chapters[name] in _ids(head.group(1)), "a chapter links to its own line"
        assert 'class="ink' in block.split("</h3>")[0], "the chapter's name is the owner's: ink"
    assert "from 3 May 2026" in found[CHAPTER]


def test_an_organisation_and_the_owner_s_word_on_it_link_to_their_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = cv_record(tmp_path, monkeypatch)
    block = _chapters(_cv(_page(_site(lb))))[CHAPTER]
    yard = [r for r in _rows(block, "org") if YARD[1] in r]
    assert len(yard) == 1, "the yard, once, in the chapter its lines fall in"
    assert "invested, holding" in yard[0], "the owner's hold, in words"
    with lb.index() as idx:
        entity = next(str(x["id"]) for x in idx.by_kind("entity") if x["payload"]["label"] == YARD[1])
        status = next(str(x["id"]) for x in idx.by_kind("status") if x["payload"]["entity"]["id"] == YARD[0])
        evidence = idx.by_ids([entity])[entity]["payload"]["evidence"]
    assert {entity, status, *evidence} <= set(_ids(yard[0])), "every line behind the row is linked"


def test_what_the_record_lacks_is_a_question_never_an_invention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = cv_record(tmp_path, monkeypatch)
    found = _chapters(_cv(_page(_site(lb))))
    kiosk = [r for r in _rows(found[CHAPTER], "org") if KIOSK[1] in r]
    assert len(kiosk) == 1
    questions = " ".join(_rows(found[CHAPTER], "question"))
    assert f"What was your role at {KIOSK[1]}?" in html.unescape(questions)
    assert YARD[1] not in questions, "the yard has the owner's word: no question about it"
    earlier = found[EARLIER]
    assert _rows(earlier, "org") == [], "no organisation is made up for a chapter the record has none for"
    assert "Where did you work from 2019 to 2026?" in html.unescape(" ".join(_rows(earlier, "question")))
    for row in _rows(found[CHAPTER], "question") + _rows(earlier, "question"):
        assert "/line/" not in row, "a question rests on no line"


def test_a_gate_without_tier_3_says_so_and_asks_nothing_it_cannot_see(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = cv_record(tmp_path, monkeypatch)
    block = _chapters(_cv(_page(_site(lb, tiers=(1, 2)))))[CHAPTER]
    yard = next(r for r in _rows(block, "org") if YARD[1] in r)
    assert "invested" not in yard and "holding" not in yard, "an org's status is tier 3"
    assert "tier 3" in yard
    assert YARD[1] not in " ".join(_rows(block, "question")), "nothing asked that the gate hides"
    assert KIOSK[1] not in " ".join(_rows(block, "question")), "nor of an org whose word may be sealed"
    with lb.index() as idx:
        status = next(str(x["id"]) for x in idx.by_kind("status") if x["payload"]["entity"]["id"] == YARD[0])
    assert status not in _ids(block)


def test_at_tier_one_the_section_says_why_and_names_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = cv_record(tmp_path, monkeypatch)
    section = _cv(_page(_site(lb, tiers=(1,))))
    words = _read(section)[0]
    for secret in (CHAPTER, EARLIER, YARD[1], KIOSK[1], IDEA[1], TRIP_NAME):
        assert secret not in words, secret
    assert "tier 2" in words
    assert "<article" not in section


def test_the_projects_the_places_lived_and_the_journeys_of_a_chapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = cv_record(tmp_path, monkeypatch)
    block = _chapters(_cv(_page(_site(lb))))[CHAPTER]
    project = [r for r in _rows(block, "project") if IDEA[1] in r]
    assert len(project) == 1 and "building" in project[0]
    with lb.index() as idx:
        idea_lines = {
            str(x["id"])
            for x in [*idx.by_kind("entity"), *idx.by_kind("status")]
            if x["payload"]["entity"]["id"] == IDEA[0]
        }
    assert idea_lines <= set(_ids(project[0]))
    lived = _rows(block, "lived")
    assert lived and "Home" in lived[0], "the place with the most nights first"
    assert "nights" in lived[0]
    journeys = [r for r in _rows(block, "journey") if TRIP_NAME in html.unescape(r)]
    assert len(journeys) == 1, "the trip, by the owner's name for it"
    assert "from 15 June 2026" in journeys[0]
    with lb.index() as idx:
        for cls, kinds in (("lived", {"location"}), ("journey", {"location", "note"})):
            for row in _rows(block, cls):
                ids = _ids(row)
                assert ids, (cls, row)
                assert {str(x["kind"]) for x in idx.by_ids(ids).values()} <= kinds, (cls, row)
                assert len(idx.by_ids(ids)) == len(set(ids)), "every id is a line of the record"
    earlier = _chapters(_cv(_page(_site(lb))))[EARLIER]
    assert _rows(earlier, "lived") == [] and _rows(earlier, "journey") == [], "before the record, nothing"


def test_the_people_who_first_appeared_are_a_count_never_a_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = cv_record(tmp_path, monkeypatch)
    block = _chapters(_cv(_page(_site(lb))))[CHAPTER]
    rows = _rows(block, "newcomers")
    assert len(rows) == 1
    text = html.unescape(re.sub(r"<[^>]*>", " ", rows[0]))
    assert re.search(r"\b2 people first appeared\b", text), text
    for name in NAMES:
        assert name not in text
    ids = _ids(rows[0])
    assert len(ids) == 2, "each one's first line"
    with lb.index() as idx:
        assert len(idx.by_ids(ids)) == 2
        days = {str(r[0]) for r in idx.db.execute(
            f"SELECT day_local FROM lines WHERE id IN ({','.join('?' * len(ids))})", ids
        )}  # fmt: skip
    assert all("2026-05-03" <= d <= "2026-06-21" for d in days)
    assert _rows(_chapters(_cv(_page(_site(lb))))[EARLIER], "newcomers") == []


def test_a_model_s_draft_of_a_chapter_is_pencil_apart_from_the_ink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lb = cv_record(tmp_path, monkeypatch, drafted=True)
    block = _chapters(_cv(_page(_site(lb))))[CHAPTER]
    pencil = re.search(r'<p class="pencil" title="([^"]*)">(.*?)</p>', block, re.S)
    assert pencil is not None and life.DRAFTED in pencil.group(2)
    assert "not your words" in pencil.group(1)
    assert _ids(pencil.group(2)), "the draft's evidence is linked"
    for ink in re.findall(r'<[a-z0-9]+ class="[^"]*\bink\b[^"]*">(.*?)</', block, re.S):
        assert life.DRAFTED not in ink
    assert life.DRAFTED not in _page(_site(lb, with_drafts=False))


def test_every_row_links_to_lines_that_open(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lb = cv_record(tmp_path, monkeypatch)
    site = _site(lb)
    section = _cv(_page(site))
    rows = re.findall(r'<li class="([^"]*)">(.*?)</li>', section, re.S)
    assert rows
    for cls, row in rows:
        if "question" in cls:
            continue
        ids = _ids(row)
        assert ids, (cls, row)
        for i in ids:
            assert site.respond(f"/line/{i}").status == 200, (cls, i)


def test_the_section_holds_to_the_door_s_rules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Main's guard (no number beside a name), no link where a static site has no page, and 44 px targets."""
    import test_no_count_beside_a_name as guard
    import test_phone_targets as phone

    lb = cv_record(tmp_path, monkeypatch)
    text = _page(_site(lb))
    assert guard.beside(_cv(text)) == []
    static = _site(lb, href=lambda path: None, nav="").respond("/life").body.decode("utf-8")
    assert "<a href" not in static and YARD[1] in static
    assert phone._tall(text, phone._within(phone._tag("a"), phone._tag("section", "cv"))) == []
