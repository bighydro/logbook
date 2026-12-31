"""The picture of the typical year to share (`logbook.contrib.typical_picture`): what may be on it, and what
never is. The life is invented (`typical_life`)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
from typical_life import BERGEN, OSLO, busy

from logbook.contrib import serve, typical_year
from logbook.contrib import typical_picture as tp
from logbook.core.store import Logbook

PLACES = {
    "Storgata flat": {"lat": OSLO[0], "lon": OSLO[1], "radius_m": 200, "kind": "home"},
    "Ola's cabin": {"lat": BERGEN[0], "lon": BERGEN[1], "radius_m": 200, "kind": "other"},
}


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> serve.Site:
    root = tmp_path_factory.mktemp("picture") / "Kari"
    lb = Logbook.init(root, "Europe/Oslo")
    for n, (day, lat, lon, _source) in enumerate(busy().points()):
        payload = {"schema": "photo/v1", "raw_id": f"p{n}", "asset_id": f"p{n}", "media": "image"}
        payload |= {"lat": lat, "lon": lon, "provenance": "camera"}  # type: ignore[dict-item]
        lb.append(at=f"{day}T10:00:00Z", kind="photo", source="photo-folder", tier=1, payload=payload)
    (root / "places.json").write_text(json.dumps(PLACES), encoding="utf-8")
    return serve.Site(Logbook(root))


def _text(site: serve.Site, path: str, query: str = "") -> str:
    response = site.respond(path, query)
    assert response.status == 200
    return response.body.decode("utf-8")


def _words(svg: str) -> str:
    root = ElementTree.fromstring(svg)
    return " ".join(e.text or "" for e in root.iter("{http://www.w3.org/2000/svg}text"))


def test_no_place_of_your_own_and_no_point_is_in_it(site: serve.Site) -> None:
    assert "Ola's cabin" in " ".join(f["text"] for f in typical_year.read(site.lb)["findings"]), (
        "the page itself says it"
    )
    for said in (_text(site, tp.SVG_PATH), _text(site, tp.PATH), json.dumps(tp.read(site.lb))):
        assert "cabin" not in said and "Storgata" not in said
        assert not re.search(r"59\.9|10\.75|60\.39|5\.32", re.sub(r"base64,[^)]*", "", said))
    assert "near Bergen" in _words(_text(site, tp.SVG_PATH)) and "Oslo" not in _words(
        _text(site, tp.SVG_PATH)
    )


def test_it_speaks_in_your_own_voice() -> None:
    assert tp.mine("Around 22 June you are near Bergen: all 8 years.") == (
        "Around 22 June I am near Bergen: all 8 years."
    )
    assert tp.mine("In October 2022 you were in 6 countries.") == "In October 2022 I was in 6 countries."
    assert tp.mine("In November you stay in your own country.") == "In November I stay in my own country."
    source = Path(typical_year.__file__).read_text(encoding="utf-8")
    assert not re.search(r'text = f?".*(seen|keeps?|takes?|for|to) you\b', source), (
        "`you` as an object has no I"
    )


def test_nothing_runs_over_the_edge(site: serve.Site) -> None:
    data = tp.data_of(site)
    room = tp.WIDTH - 2 * tp.EDGE
    for text in data["sentences"].values():
        lines = tp.wrap(text)
        assert " ".join(lines) == text and all(tp.width(one) <= room for one in lines)
        assert len(lines) == 1 or tp.width(lines[-1]) > room / 4, "no word alone on the last line"
    root = ElementTree.fromstring(tp.picture(data))
    ys = [float(e.get("y", 0)) for e in root.iter("{http://www.w3.org/2000/svg}text")]
    assert max(ys) < tp.HEIGHT - tp.EDGE / 2
    assert 3 <= len(tp.chosen(data)) <= tp.MOST
    long = {f"s{n}": "A sentence of many words that goes on and on. " * 3 for n in range(9)}
    assert 1 <= len(tp.chosen({**data, "sentences": long})) < tp.MOST


def test_a_sentence_left_out_makes_room_for_the_next(site: serve.Site) -> None:
    data = tp.data_of(site)
    first, *_rest = tp.chosen(data)
    without = tp.chosen(data, [first])
    assert first not in without and len(without) >= len(_rest)
    svg = _text(site, tp.SVG_PATH, f"without={first}")
    assert data["sentences"][first] not in _words(svg)
    page = _text(site, tp.PATH, f"without={first}")
    assert f"{tp.SVG_PATH}?without={first}" in page and f"?without={first},{without[0]}" in page
    assert tp.left_out({"without": '"><script>,Easter,easter'}) == ["easter"]
    everything = ",".join(data["sentences"])
    assert "My typical year" in _words(_text(site, tp.SVG_PATH, f"without={everything}"))


def test_how_long_home_is_empty_is_kept_back(site: serve.Site) -> None:
    assert not {one for one in tp.read(site.lb)["sentences"] if one.startswith(("home-stays", "a-winter"))}
    assert {"home stays", "a winter skipped"} == set(tp.KEPT_BACK)


def test_it_asks_nobody_for_anything(site: serve.Site) -> None:
    svg = site.respond(tp.SVG_PATH)
    assert svg.content_type.startswith("image/svg+xml") and "'none'" in svg.csp and "script" not in svg.csp
    body = svg.body.decode("utf-8")
    assert "url(data:font/woff2" in body and not re.search(r'(href|src)="', body)
    assert not re.findall(r"https?://(?!www\.w3\.org/2000/svg)", body)
    page = site.respond(tp.PATH)
    assert serve.PICTURE_SCRIPT_HASH in page.csp and "connect-src" not in page.csp
    assert f'href="{tp.PATH}"' in _text(site, typical_year.PATH)


def test_an_exported_site_and_an_empty_record_have_none(site: serve.Site, tmp_path: Path) -> None:
    static = serve.Site(site.lb, href=lambda path: path)
    assert static.respond(tp.PATH).status == static.respond(tp.SVG_PATH).status == 404
    empty = serve.Site(Logbook.init(tmp_path / "Empty", "Europe/Oslo"))
    assert "There is no picture yet" in _text(empty, tp.PATH)
    assert empty.respond(tp.SVG_PATH).status == 404
