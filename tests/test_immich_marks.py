"""The photo review's marks and the owner's Immich (`logbook.contrib.immich_marks`,
`logbook.contrib.photo_library`): what the pass asks, the three requests it may write with, and nothing
written without `--write`. Against an Immich made here, which refuses every other request. Nobody and
nothing here exists."""

from __future__ import annotations

import io
import json
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request

import pytest
import test_library_walk as walk
from library_record import BERGEN, library_record
from persona import photo, utc
from test_immich_previews import jpeg

from logbook.cli import main
from logbook.contrib import immich_marks, journey_photos, photo_library, serve
from logbook.contrib.adapters import immich
from logbook.core import attachments
from logbook.core.store import Logbook

FIRST, LAST = "2022-01-03", "2022-03-31"
PAGE = f"/journeys/{FIRST}/{LAST}/photos"
HERE = f"http://{walk.LOOPBACK}:8765"
CONFIG = immich.Config("https://photos.example.org", "read")
WRITE = "write"
READ_RIGHTS = ["album.read", "asset.read", "asset.view"]
ALBUM = "Bergen in winter"


class Immich:
    """A photo server of a few photos, which answers what the pass may ask and refuses the rest."""

    def __init__(self, *photos: str) -> None:
        self.photos = list(photos)
        self.favourites: set[str] = set()
        self.albums: dict[str, dict[str, Any]] = {}
        self.rights = {"read": READ_RIGHTS, WRITE: list(immich_marks.RIGHTS)}
        self.written: list[tuple[str, str, Any]] = []
        self.deaf = False  # it answers 200 and does nothing

    def album(self, name: str, *photos: str, **more: Any) -> str:
        id_ = f"album-{len(self.albums) + 1}"
        self.albums[id_] = {"albumName": name, "photos": set(photos), "albumUsers": [{}], **more}
        return id_

    def __call__(self, req: Request, timeout: float = 0) -> Any:
        url, method = urlsplit(req.full_url), req.get_method()
        key = str(req.get_header("X-api-key"))
        body = json.loads(req.data) if isinstance(req.data, bytes) else None
        answer = self.answer(method, url.path, key, body)
        return io.BytesIO(b"" if answer is None else json.dumps(answer).encode("utf-8"))

    def may(self, key: str, right: str) -> None:
        if right not in self.rights.get(key, []):
            raise HTTPError("", 403, "Forbidden", {}, None)  # type: ignore[arg-type]

    def answer(self, method: str, path: str, key: str, body: Any) -> Any:
        if (method, path) == ("GET", "/api/api-keys/me"):
            return {"permissions": self.rights[key]}
        if (method, path) == ("GET", "/api/albums"):
            self.may(key, "album.read")
            return [
                {
                    "id": id_,
                    "assetCount": len(a["photos"]),
                    "startDate": "2022-02-10T00:00:00Z",
                    "endDate": "2022-02-11T00:00:00Z",
                    **{k: v for k, v in a.items() if k != "photos"},
                }
                for id_, a in self.albums.items()
            ]
        if (method, path) == ("POST", "/api/search/metadata"):
            self.may(key, "asset.read")
            return self.search(body)
        self.written.append((method, path, body))
        if (method, path) == ("PUT", "/api/assets") and set(body) == {"ids", "isFavorite"}:
            self.may(key, "asset.update")
            if not self.deaf:
                change = self.favourites.update if body["isFavorite"] else self.favourites.difference_update
                change(body["ids"])
            return None
        if (method, path) == ("POST", "/api/albums") and set(body) == {"albumName"}:
            self.may(key, "album.create")
            return {"id": self.album(body["albumName"]), "albumName": body["albumName"]}
        parts = path.split("/")
        if method == "PUT" and parts[-1] == "assets" and set(body) == {"ids"}:
            self.may(key, "albumAsset.create")
            self.albums[parts[-2]]["photos"].update(body["ids"])
            return [{"id": i, "success": True} for i in body["ids"]]
        raise AssertionError(f"the pass may not ask {method} {path} {body}")

    def search(self, body: dict[str, Any]) -> dict[str, Any]:
        wanted = body["filter"]
        found = list(self.photos)
        if "isFavorite" in wanted:
            found = [p for p in found if p in self.favourites]
        if "albumIds" in wanted:
            found = sorted(self.albums[wanted["albumIds"]["any"][0]]["photos"])
        if "hasAlbums" in wanted:
            found = [p for p in found if any(p in a["photos"] for a in self.albums.values())]
        start = int(body.get("cursor") or 0)  # two a page, whatever was asked
        following = str(start + 2) if start + 2 < len(found) else None
        return {"assets": {"items": [{"id": p} for p in found[start : start + 2]], "nextCursor": following}}


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    root = tmp_path_factory.mktemp("immich-marks") / "lb"
    library_record(root)
    lb = Logbook(root)
    drafts = []
    for n in range(1, 6):
        draft = photo(utc(f"2022-02-1{n}", "10:00"), BERGEN)
        data = jpeg(f"marked {n}")
        lb.attach(data, 1)
        draft["payload"].update(
            asset_id=f"p{n}",
            library="immich",
            file_name=f"IMG_{n}.HEIC",
            attachment=attachments.reference(data, "image/jpeg"),
        )
        drafts.append(draft)
    lb.append_many(drafts)
    yield root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Immich:
    made = Immich("p1", "p2", "p3", "p4", "p5")
    monkeypatch.setattr(immich_marks, "urlopen", made)
    return made


def _run(lb: Logbook, **given: Any) -> immich_marks.Report:
    return immich_marks.run(Logbook(lb.root), CONFIG, FIRST, LAST, **given)


def _site(lb: Logbook) -> serve.Site:
    return serve.Site(Logbook(lb.root), now=lambda: walk.OCTOBER)


def _read(lb: Logbook, day: str | None = None) -> dict[str, Any]:
    return journey_photos.read(Logbook(lb.root), FIRST, LAST, day=day)


def _line(lb: Logbook, asset: str) -> str:
    return next(str(x["id"]) for x in lb.lines() if (x.get("payload") or {}).get("asset_id") == asset)


def _press(lb: Logbook, act: str, *assets: str, back: str = PAGE) -> serve.Response:
    form = {"act": act, "back": back, "photo": ",".join(_line(lb, a) for a in assets)}
    return _site(lb).write(journey_photos.POST, form, walk.LOOPBACK, HERE)


def _heart(lb: Logbook, asset: str, act: str) -> Any:
    form = {"photo": _line(lb, asset), "back": PAGE, "act": act}
    return _site(lb).write(serve.HEART_PATH, form, walk.LOOPBACK, HERE)


def _page(lb: Logbook, query: str = "") -> str:
    response = _site(lb).respond(PAGE, query)
    assert response.status == 200, response.body[:300]
    return response.body.decode("utf-8")


def _shelf(lb: Logbook) -> photo_library.Shelf:
    found = photo_library.shelf_of(lb.root, FIRST, LAST)
    assert found is not None
    return found


def test_the_two_marks_go_to_immich_and_each_without_the_other(lb: Logbook, server: Immich) -> None:
    _run(lb, album=ALBUM)
    head = Logbook(lb.root).meta["head"]
    assert _press(lb, "mark:album", "p1", "p2").status == 303
    assert _press(lb, "mark:favourite", "p2", "p3").status == 303
    asked = _run(lb)
    assert not server.written, "without the write key Immich is only read"
    assert (asked.plan.favourite, asked.plan.add) == (("p2", "p3"), ("p1", "p2")) and asked.makes
    done = _run(lb, write_key=WRITE)
    assert done.written and done.missed == 0
    assert server.favourites == {"p2", "p3"}
    (made,) = server.albums.values()
    assert made["albumName"] == ALBUM and made["photos"] == {"p1", "p2"}
    assert _shelf(lb).waiting == 0
    assert Logbook(lb.root).meta["head"] == head, "a mark is the library's, no line of the record"
    server.written.clear()
    assert _run(lb, write_key=WRITE).plan.empty and not server.written, "a second run changes nothing"


def test_what_is_marked_in_immich_shows_in_the_review(lb: Logbook, server: Immich) -> None:
    album = server.album(ALBUM, "p1")
    server.favourites = {"p4"}
    _run(lb, album=ALBUM)
    data = _read(lb)
    assert [p["name"] for p in data["kept"]] == ["IMG_1.HEIC", "IMG_4.HEIC"]
    assert [p["name"] for p in data["before"]] == ["IMG_4.HEIC"], "a favourite can join the album"
    server.albums[album]["photos"] = {"p2"}
    server.favourites = set()
    _run(lb)
    data = _read(lb)
    assert [p["name"] for p in data["kept"]] == ["IMG_2.HEIC"] and data["before"] == []


def test_a_mark_not_told_yet_wins_until_it_is_told(lb: Logbook, server: Immich) -> None:
    server.favourites = {"p1"}
    _run(lb, album=ALBUM)
    _press(lb, "unmark:favourite", "p1")
    assert _run(lb).plan.unfavourite == ("p1",)
    assert _shelf(lb).has("p1", "favourite") is False
    _press(lb, "mark:favourite", "p1")
    assert _shelf(lb).waiting == 0, "back to what Immich says: nothing to tell"


def test_an_old_star_and_another_album_are_where_the_choice_starts(lb: Logbook, server: Immich) -> None:
    form = {"day": "2022-02-11", "line": _line(lb, "p1"), "act": "star"}
    assert _site(lb).write(serve.STAR_PATH, form, walk.LOOPBACK, HERE).status == 303
    server.album("Harbours", "p2")
    _run(lb, album=ALBUM)
    data = _read(lb)
    assert [p["name"] for p in data["before"]] == ["IMG_1.HEIC", "IMG_2.HEIC"]
    assert [p["name"] for p in data["kept"]] == ["IMG_1.HEIC"]
    assert _shelf(lb).waiting == 0, "nothing is put in the album by itself"
    assert "Add all 2 to the album" in _page(lb, "view=hearts")


def test_the_heart_is_a_favourite_and_a_place_in_the_album(lb: Logbook, server: Immich) -> None:
    server.album(ALBUM, "p2")
    _run(lb, album=ALBUM)
    head = Logbook(lb.root).meta["head"]
    assert _heart(lb, "p1", "heart").status == 303 and _heart(lb, "p1", "heart").status == 303
    assert _heart(lb, "p2", "heart").status == 303
    plan = _run(lb).plan
    assert (plan.favourite, plan.add) == (("p1", "p2"), ("p1",))
    assert Logbook(lb.root).meta["head"] == head, "with an album the heart is the library's"
    _heart(lb, "p1", "unheart")
    _heart(lb, "p2", "unheart")
    assert _shelf(lb).waiting == 0, "p1 waits for nothing, and p2 stays in the album"
    assert [p["name"] for p in _read(lb)["kept"]] == ["IMG_2.HEIC"]


def test_a_star_from_before_the_album_is_taken_back_with_its_heart(lb: Logbook, server: Immich) -> None:
    assert _heart(lb, "p1", "heart").status == 303
    _run(lb, album=ALBUM)
    assert _shelf(lb).waiting == 0
    _heart(lb, "p1", "unheart")
    assert _read(lb)["kept"] == [] and _shelf(lb).waiting == 0


def test_a_limit_tells_immich_of_a_few_and_the_rest_wait(lb: Logbook, server: Immich) -> None:
    _run(lb, album=ALBUM)
    _press(lb, "mark:album", "p1", "p2", "p3")
    done = _run(lb, write_key=WRITE, limit=2)
    (made,) = server.albums.values()
    assert made["photos"] == {"p1", "p2"} and done.plan.held == 1 and _shelf(lb).waiting == 1


def test_a_key_that_may_do_more_or_less_is_refused(lb: Logbook, server: Immich) -> None:
    _run(lb, album=ALBUM)
    _press(lb, "mark:album", "p1")
    for rights, said in (
        ([*immich_marks.RIGHTS, "asset.delete"], "asset.delete"),
        (["all"], "all"),
        (["asset.update"], "lacks album.create"),
    ):
        server.rights[WRITE] = rights
        with pytest.raises(immich_marks.Stop, match=said):
            _run(lb, write_key=WRITE)
    assert not server.written


def test_a_shared_album_is_never_filled(lb: Logbook, server: Immich) -> None:
    for more in ({"shared": True}, {"hasSharedLink": True}, {"albumUsers": [{}, {}]}):
        server.albums.clear()
        lb.root.joinpath(*photo_library.STATE_FILE.parts).unlink(missing_ok=True)
        server.album(ALBUM, **more)
        _run(lb, album=ALBUM)
        _press(lb, "mark:album", "p1")
        with pytest.raises(immich_marks.Stop, match="shared"):
            _run(lb, write_key=WRITE)
    assert not server.written


def test_an_album_gone_or_named_twice_stops_the_pass(lb: Logbook, server: Immich) -> None:
    with pytest.raises(immich_marks.Stop, match="--album"):
        _run(lb)
    server.album(ALBUM)
    second = server.album(ALBUM)
    with pytest.raises(immich_marks.Stop, match="2 albums named"):
        _run(lb, album=ALBUM)
    del server.albums[second]
    _run(lb, album=ALBUM)
    server.albums.clear()
    with pytest.raises(immich_marks.Stop, match="no longer in Immich"):
        _run(lb)


def test_a_photo_the_server_did_not_list_is_left_alone(lb: Logbook, server: Immich) -> None:
    _run(lb, album=ALBUM)
    _press(lb, "mark:favourite", "p1", "p2")
    server.photos.remove("p1")
    done = _run(lb, write_key=WRITE)
    assert done.plan.gone == ("p1",) and server.favourites == {"p2"}


def test_a_change_is_logged_before_and_after_and_a_deaf_server_is_noticed(
    lb: Logbook, server: Immich
) -> None:
    _run(lb, album=ALBUM)
    _press(lb, "mark:favourite", "p1")
    server.deaf = True
    done = _run(lb, write_key=WRITE)
    assert done.missed == 1 and _shelf(lb).waiting == 1, "it still waits"
    text = lb.root.joinpath(*photo_library.LOG_FILE.parts).read_text(encoding="utf-8")
    rows = [json.loads(row) for row in text.splitlines()]
    assert [(r["act"], r["state"], r["photos"], r["was"]) for r in rows] == [
        ("favourite", "asked", ["p1"], False),
        ("favourite", "done", ["p1"], False),
    ]
    assert WRITE not in {r.get("key") for r in rows}


def test_the_page_shows_the_marks_and_every_photo_of_a_day(lb: Logbook, server: Immich) -> None:
    server.album(ALBUM, "p1")
    _run(lb, album=ALBUM)
    _press(lb, "mark:favourite", "p1")
    page = _page(lb, "view=hearts")
    assert ALBUM in page and "1 mark of yours waits to go to Immich" in page
    assert page.count('aria-pressed="true"') == 1
    day = _page(lb, "day=2022-02-12")
    assert f'src="/photo/{_line(lb, "p2")}"' in day and _line(lb, "p1") not in day
    back = f"{PAGE}?day=2022-02-12"
    marked = _press(lb, "mark:album", "p2", back=back)
    assert marked.location == f"{back}#m-{_line(lb, 'p2')}"
    assert _site(lb).respond(PAGE, "day=2021-01-01").status == 404
    taken = _press(lb, "unmark:album", "p1")
    assert taken.status == 409, "Immich has it in the album: it is taken out there"


def test_a_part_of_the_trip_fills_the_trip_s_album_and_another_trip_does_not(
    lb: Logbook, server: Immich
) -> None:
    _run(lb, album=ALBUM)
    assert photo_library.shelf_of(lb.root, "2022-02-01", "2022-02-14") == _shelf(lb)
    assert photo_library.shelf_of(lb.root, "2022-03-30", "2022-06-01") is None
    assert photo_library.shelf_of(lb.root, "2021-01-01", "2021-01-05") is None


def test_the_command_reads_by_default_and_needs_the_write_key_to_write(
    lb: Logbook, server: Immich, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["import", "attachments", "immich-marks", FIRST, LAST]
    for name in (*immich.ENV, immich_marks.WRITE_ENV):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit) as stopped:
        main(command)
    assert stopped.value.code == 2
    monkeypatch.setenv(immich.ENV[0], CONFIG.url)
    monkeypatch.setenv(immich.ENV[1], CONFIG.key)
    main([*command, "--album", ALBUM])
    assert f"there is no album '{ALBUM}' yet" in capsys.readouterr().out
    _press(lb, "mark:album", "p1")
    with pytest.raises(SystemExit) as stopped:
        main([*command, "--write"])
    assert stopped.value.code == 2 and immich_marks.WRITE_ENV in capsys.readouterr().err
    main(command)
    assert "nothing was changed" in capsys.readouterr().out and not server.written
    monkeypatch.setenv(immich_marks.WRITE_ENV, WRITE)
    main([*command, "--write"])
    assert "done, and Immich shows it" in capsys.readouterr().out
