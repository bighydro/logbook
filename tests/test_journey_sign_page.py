"""A journey signed from the Library in one act (RFC 0034 amendment 6, `logbook.contrib.journey_sign`):
the journey's page says how many of its days are signed and leads to `/journeys/FIRST/LAST/sign`, which
shows what `day sign --journey ID --dry-run` prints and one button; the button posts the digest of the
pages shown to `/journeys/sign`, which signs exactly those through `sign_run.sign`, or nothing. From this
machine and the owner's named phone only. One count, the days signed out of the record's days, on Life,
the journey's page and its signing page: `show progress`'s own. On the four synthetic years
(`library_record.py`); nobody here exists."""

from __future__ import annotations

import html
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import phone_width
import pytest
import test_library_walk as walk
import test_serve_phone as from_phone
from library_record import BERGEN_WINTER, library_record
from persona import note, utc

from logbook.contrib import journey_sign, library_build, phone, progress, serve, sign_run
from logbook.core import signing
from logbook.core.store import Logbook

FIRST, LAST = "2022-01-03", "2022-03-31"
JOURNEY = f"/journeys/{FIRST}/{LAST}"
PAGE = f"{JOURNEY}/sign"
HERE = f"http://{walk.LOOPBACK}:8765"
JOURNEY_DAYS = 89


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    root = tmp_path_factory.mktemp("journey-sign") / "lb"
    library_record(root)
    yield root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


def _site(lb: Logbook, **given: Any) -> serve.Site:
    return serve.Site(Logbook(lb.root), now=lambda: walk.OCTOBER, **given)


def _text(site: serve.Site, target: str) -> str:
    path, _, query = target.partition("?")
    response = site.respond(path, query)
    assert response.status == 200, (target, response.body[:400])
    return response.body.decode("utf-8")


def _words(page: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def _form(page: str) -> dict[str, str]:
    (form,) = walk._forms(page, "sign-journey")
    assert form.action == serve.JOURNEY_SIGN_PATH
    return form.fields


def _signatures(lb: Logbook) -> list[dict[str, Any]]:
    return [line for line in Logbook(lb.root).lines() if line["kind"] == signing.KIND]


# -- reading it --------------------------------------------------------------------------------------------


def test_the_journey_s_page_counts_its_days_and_leads_to_signing_it(lb: Logbook) -> None:
    page = _text(_site(lb), JOURNEY)
    assert f'href="{PAGE}' in page
    assert f"0 of {JOURNEY_DAYS} days signed" in _words(page)


def test_the_signing_page_shows_the_dry_run_and_writes_nothing(lb: Logbook) -> None:
    site = _site(lb)
    today = walk.OCTOBER.date().isoformat()
    run = sign_run.plan(lb, sign_run.JOURNEY, BERGEN_WINTER, today=today)
    counts = run.counts()
    assert counts[sign_run.SIGN] and counts[sign_run.NOT_READY], "both kinds of day are on it"
    page = _text(site, PAGE)
    for d in run.days:
        assert f'href="/day/{d.day}"' in page, d.day
    form = _form(page)
    assert form == {"act": "sign", "id": BERGEN_WINTER, "expect": run.digest, "unready": ""}
    assert f"Sign {counts[sign_run.SIGN]} days" in _words(page)
    assert "1 promise open" in _words(page)
    assert _signatures(lb) == []
    assert phone_width.problems(page) == []


def test_the_days_not_ready_are_included_only_when_asked(lb: Logbook) -> None:
    site = _site(lb)
    assert f'href="{PAGE}?unready=1"' in _text(site, PAGE)
    page = _text(site, f"{PAGE}?unready=1")
    assert _form(page)["unready"] == "1"
    assert f"Sign {JOURNEY_DAYS} days" in _words(page)


def test_a_journey_the_record_does_not_derive_has_no_signing_page(lb: Logbook) -> None:
    assert _site(lb).respond("/journeys/2022-01-04/2022-03-31/sign", "").status == 404


def test_a_page_through_a_gate_and_an_exported_one_offer_no_signing(lb: Logbook) -> None:
    gated = _site(lb, tiers=(1,))
    assert PAGE not in _text(gated, JOURNEY)
    assert gated.respond(PAGE, "").status == 404
    form = _form(_text(_site(lb), PAGE))
    refused = gated.write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, HERE)
    assert refused.status == 400 and _signatures(lb) == [], "a page that hides lines never signs them all"


# -- signing it --------------------------------------------------------------------------------------------


def test_one_act_signs_the_pages_shown_as_the_command_does(lb: Logbook, tmp_path: Path) -> None:
    other = tmp_path / "command"
    shutil.copytree(lb.root, other)
    site = _site(lb)
    form = _form(_text(site, f"{PAGE}?unready=1"))
    response = site.write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, HERE)
    assert (response.status, response.location) == (303, f"{JOURNEY}#sign")
    written = [line["payload"] for line in _signatures(lb)]
    today = walk.OCTOBER.date().isoformat()
    sign_run.sign(Logbook(other), sign_run.JOURNEY, BERGEN_WINTER, today=today, include_unready=True)
    assert written == [line["payload"] for line in _signatures(Logbook(other))]
    assert len(written) == JOURNEY_DAYS and all(p["run"]["trip"] == BERGEN_WINTER for p in written)
    after = _words(_text(site, JOURNEY))
    assert f"{JOURNEY_DAYS} of {JOURNEY_DAYS} days signed" in after
    done = _text(site, PAGE)
    assert walk._forms(done, "sign-journey") == [], "nothing left to sign: no button"


def test_a_page_changed_since_it_was_read_signs_nothing(lb: Logbook) -> None:
    site = _site(lb)
    form = _form(_text(site, f"{PAGE}?unready=1"))
    lb.append_many([note(utc("2022-02-01", "18:00"), "The ferry was late.")])
    response = site.write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, HERE)
    assert response.status == 409 and "nothing was signed" in _words(response.body.decode("utf-8"))
    assert _signatures(lb) == []


def test_the_button_pressed_twice_signs_once(lb: Logbook) -> None:
    site = _site(lb)
    form = _form(_text(site, f"{PAGE}?unready=1"))
    assert site.write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, HERE).status == 303
    assert site.write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, HERE).status == 409
    assert len(_signatures(lb)) == JOURNEY_DAYS


@pytest.mark.parametrize(
    "change",
    [{"expect": ""}, {"act": ""}, {"id": "2022-01-03"}, {"id": ""}],
    ids=["no-digest", "no-act", "not-a-journey", "no-journey"],
)
def test_a_form_that_is_not_the_page_s_is_refused(lb: Logbook, change: dict[str, str]) -> None:
    site = _site(lb)
    form = {**_form(_text(site, PAGE)), **change}
    assert site.write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, HERE).status == 400
    assert _signatures(lb) == []


def test_a_bad_owner_policy_refuses_before_anything_is_signed(lb: Logbook) -> None:
    site = _site(lb)
    form = _form(_text(site, PAGE))
    (lb.root / "policy").mkdir(exist_ok=True)
    (lb.root / "policy" / "owner.json").write_text("{", encoding="utf-8")
    assert site.write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, HERE).status == 400
    assert _signatures(lb) == []


def test_the_owner_s_named_phone_signs_and_no_other(lb: Logbook) -> None:
    form = _form(_text(_site(lb), PAGE))
    asked = from_phone._asked()

    def post(asked_: phone.Asked) -> int:
        return (
            _site(lb)
            .write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, from_phone.ORIGIN, asked=asked_)
            .status
        )

    assert post(asked) == 403, "no phone is named"
    Logbook(lb.root).set_meta(**{phone.KEY: from_phone.SETTING})
    assert post(from_phone._asked(login="ola@example.org")) == 403
    assert _signatures(lb) == []
    assert post(asked) == 303
    assert _signatures(lb)


# -- the count ---------------------------------------------------------------------------------------------


def test_one_count_of_days_signed_is_the_same_everywhere(lb: Logbook) -> None:
    site = _site(lb)
    form = _form(_text(site, f"{PAGE}?unready=1"))
    site.write(serve.JOURNEY_SIGN_PATH, form, walk.LOOPBACK, HERE)
    found = progress.read(Logbook(lb.root), today=walk.OCTOBER.date().isoformat())
    said = f"{found.signed:,} of {found.days:,} days signed"
    assert found.signed == JOURNEY_DAYS
    for target in ("/life", JOURNEY, PAGE):
        assert said in _words(_text(site, target)), target


def test_the_count_is_no_score(lb: Logbook) -> None:
    page = _words(_text(_site(lb), "/life"))
    said = page[page.index("days signed") - 20 : page.index("days signed") + 20]
    assert "%" not in said and "<progress" not in _text(_site(lb), "/life")
    assert "days signed" not in _text(_site(lb, tiers=(2,)), "/life"), "signatures are tier 1"


# -- the pages built ahead ---------------------------------------------------------------------------------


def test_signing_drops_the_built_pages_of_the_journey(lb: Logbook) -> None:
    pages = ["/", "/people", JOURNEY, PAGE, f"{PAGE}?unready=1", "/journeys/2022-11-03/2023-07-31"]
    mine = ["/", JOURNEY, PAGE, f"{PAGE}?unready=1"]
    form = {"id": BERGEN_WINTER}
    assert library_build.touched(pages, serve.JOURNEY_SIGN_PATH, 303, JOURNEY, form) == mine
    refused = library_build.touched(pages, serve.JOURNEY_SIGN_PATH, 409, "", form)
    assert set(mine) - {"/"} <= set(refused), "the reload is the page as it stands"
    assert journey_sign.path(BERGEN_WINTER) == PAGE
