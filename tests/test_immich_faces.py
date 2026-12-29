"""`logbook import attachments immich-faces` (RFC 0052): who Immich says is in each photo now, on one
`faces/v1` line a day beside photo lines that are never rewritten, and the readers of faces that take it.

On the Oslo persona's fortnight (`persona_record`): the cafe photo of Wednesday 10 June carries Kari's face,
the three others nobody's. Immich is faked in process (`immich._post`, `immich._get`) under the network
guard; every person and id is invented."""

from __future__ import annotations

import json
import shutil
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

import pytest
from persona import CAFE, KARI, KARI_ID, persona_record, photo

from logbook import cli
from logbook.contrib.adapters import immich
from logbook.core import crossing, faces, people, reading
from logbook.core.chain import Line
from logbook.core.store import Logbook

URL, KEY = "http://immich.test:2283", "synthetic-read-only-key"  # .test is reserved: no such host
FACE, OTHER = KARI["face"], "face-2"


class Server:
    """The owner's Immich in process: `people` is asset id → the person ids it gives now; `without` are
    assets it holds with no face (never in the walk); any other asset is not on the server."""

    def __init__(self) -> None:
        self.people: dict[str, list[str]] = {}
        self.without: set[str] = set()
        self.walks: list[dict[str, Any]] = []
        self.asked: list[str] = []
        self.down = False
        self.page = 1000

    def post(self, config: immich.Config, body: dict[str, Any]) -> dict[str, Any]:
        assert config == immich.Config(URL, KEY)
        if self.down:
            raise URLError("connection refused")
        self.walks.append(body)
        span = body["filter"]["takenAt"]
        held = [
            {"id": a, "fileCreatedAt": a.removeprefix("p-"), "people": [{"id": i, "name": "x"} for i in ids]}
            for a, ids in sorted(self.people.items())
            if span["gte"] <= a.removeprefix("p-") < span["lt"]
        ]
        start = int(body.get("cursor") or 0)
        after = start + self.page
        return {
            "assets": {
                "items": held[start:after],
                "nextCursor": str(after) if after < len(held) else None,
            }
        }

    def get(self, config: immich.Config, path: str) -> dict[str, Any]:
        asset = path.removeprefix(immich.ASSET).replace("%3A", ":")
        self.asked.append(asset)
        if asset in self.people or asset in self.without:
            return {"id": asset, "people": [{"id": i} for i in self.people.get(asset, [])]}
        raise HTTPError(URL + path, 400, "Bad Request", Message(), None)


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Path:
    with pytest.MonkeyPatch.context() as mp:
        return persona_record(tmp_path_factory.mktemp("immich-faces"), mp).root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


@pytest.fixture
def server(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> Server:
    """Immich as the sync read it: the faces the photo lines carry, and no others."""
    fake = Server()
    for line in _photos(lb):
        asset, ids = line["payload"]["asset_id"], line["payload"]["people"]
        if ids:
            fake.people[asset] = list(ids)
        else:
            fake.without.add(asset)
    monkeypatch.setenv("LOGBOOK_IMMICH_URL", URL)
    monkeypatch.setenv("LOGBOOK_IMMICH_KEY", KEY)
    monkeypatch.setattr(immich, "_post", fake.post)
    monkeypatch.setattr(immich, "_get", fake.get)
    monkeypatch.setattr(immich, "_sleep", lambda seconds: None)
    return fake


def _of(lb: Logbook, kind: str) -> list[Line]:
    return [line for line in Logbook(lb.root).lines() if line["kind"] == kind]


def _photos(lb: Logbook) -> list[Line]:
    return [line for line in _of(lb, "photo") if line["source"] == immich.NAME]


def _photo_with_kari(lb: Logbook) -> Line:
    [line] = [line for line in _photos(lb) if line["payload"]["people"] == [FACE]]
    return line


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, dict[str, Any], str]:
    code = 0
    try:
        cli.main(["import", "attachments", "immich-faces", "--json", *args])
    except SystemExit as e:
        code = int(e.code or 0)
    out, err = capsys.readouterr()
    return code, json.loads(out) if out else {}, err


def _on_photos(lb: Logbook) -> int:
    """How many photo lines the people page counts for Kari."""
    whole = reading.record_days(lb)
    assert whole is not None
    kari = people.read(lb, *whole).known[KARI_ID]
    channel = kari.channels.get("faces")
    return 0 if channel is None else channel.lines


def _proposed(lb: Logbook, day: str) -> set[str]:
    """Who the photos of `day` propose at the owner's stays (the with module, through the reading)."""
    rd = reading.read(lb, day, day)
    ids = [i for line in rd.witnesses if line["kind"] == "photo" for i in line["payload"]["people"]]
    return set(ids)


def test_a_record_that_says_the_same_gets_no_line(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    code, got, _err = _run(capsys)
    assert (code, got["photos"], got["with_people"], got["differ"], got["lines"]) == (0, 4, 1, 0, 0)
    assert not _of(lb, faces.KIND)
    assert server.asked == [], "a photo nobody is in on either side is not asked for"


def test_a_face_found_after_the_sync_reaches_every_reader_and_the_photo_line_stands(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    late = next(line for line in _photos(lb) if not line["payload"]["people"])
    asset, day = late["payload"]["asset_id"], str(late["at"])[:10]
    server.people[asset] = [FACE, OTHER]
    assert _on_photos(lb) == 1 and FACE not in _proposed(lb, day)
    code, got, err = _run(capsys)
    assert (code, got["differ"], got["lines"]) == (0, 1, 1) and "nothing is changed there" in err
    [line] = _of(lb, faces.KIND)
    assert line["source"] == immich.NAME and line["tier"] == 1
    assert line["payload"]["photos"] == {asset: sorted([FACE, OTHER])}, "ids, and only what differs"
    assert "name" not in json.dumps(line["payload"]) and "supersedes" not in line["payload"]
    assert next(x for x in _photos(lb) if x["id"] == late["id"]) == late, "the photo line is never rewritten"
    assert _on_photos(lb) == 2 and FACE in _proposed(lb, day)
    rd = reading.read(lb, day, day)
    [shown] = [x for x in rd.lines if x["id"] == late["id"]]
    assert shown == late, "a line read to be shown or exported is the record's"
    assert _run(capsys)[1]["lines"] == 0, "the same answer is not written twice"


def test_the_day_proposes_a_face_found_after_the_sync(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    """The Day's own company (`present.company_and_on_call`) is read from the faces of now."""

    def proposed(day: str) -> set[str | None]:
        cli.main(["day", day, "--json"])
        found = json.loads(capsys.readouterr().out)
        return {who["person"] for entry in found["timeline"] for who in entry["with"]["proposed"]}

    late = next(x for x in _photos(lb) if x["payload"]["file_name"] == "IMG_161800.HEIC")
    day = str(late["at"])[:10]
    assert KARI_ID not in proposed(day)
    server.people[late["payload"]["asset_id"]] = [FACE]
    _run(capsys)
    assert KARI_ID in proposed(day)


def test_a_merge_in_immich_replaces_the_day_s_line(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    asset = _photo_with_kari(lb)["payload"]["asset_id"]
    server.people[asset] = [OTHER]
    _run(capsys)
    assert _on_photos(lb) == 0
    server.people[asset] = [FACE]  # and back to what the photo line says
    _run(capsys)
    first, second = _of(lb, faces.KIND)
    assert second["payload"]["supersedes"] == first["id"] and second["payload"]["photos"] == {}
    assert _on_photos(lb) == 1
    server.people[asset] = [OTHER]  # a state it had before is a line of its own
    assert _run(capsys)[1]["lines"] == 1 and _on_photos(lb) == 0


def test_a_photo_immich_knows_nobody_in_any_more_and_one_it_no_longer_holds(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    asset = _photo_with_kari(lb)["payload"]["asset_id"]
    del server.people[asset]
    _code, got, _err = _run(capsys)
    assert server.asked == [asset] and (got["gone"], got["lines"]) == (1, 0)
    assert _on_photos(lb) == 1, "a photo deleted there does not take back who was in it"
    server.without.add(asset)
    assert _run(capsys)[1]["lines"] == 1
    assert _of(lb, faces.KIND)[0]["payload"]["photos"] == {asset: []} and _on_photos(lb) == 0


def test_a_line_the_owner_retracted_is_not_said_again(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    asset = _photo_with_kari(lb)["payload"]["asset_id"]
    server.people[asset] = [OTHER]
    _run(capsys)
    [line] = _of(lb, faces.KIND)
    Logbook(lb.root).append(
        at=line["at"],
        source="manual",
        kind="retraction",
        tier=1,
        payload={"schema": "retraction/v1", "supersedes": line["id"], "reason": "not her"},
    )
    assert _on_photos(lb) == 1, "the photo line's own ids again"
    assert _run(capsys)[1]["lines"] == 0
    server.people[asset] = [OTHER, "face-3"]
    assert _run(capsys)[1]["lines"] == 1, "something new is said"


def test_a_dry_run_and_a_window_and_a_server_that_does_not_answer(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    line = _photo_with_kari(lb)
    server.people[line["payload"]["asset_id"]] = [OTHER]
    before = len(list(Logbook(lb.root).lines()))
    assert _run(capsys, "--dry-run")[1]["lines"] == 1
    assert _run(capsys, "--until", "2026-06-02")[1]["lines"] == 0
    server.down = True
    code, got, err = _run(capsys)
    assert code == 1 and "did not answer" in got["stopped"] and "stopped" in err
    assert len(list(Logbook(lb.root).lines())) == before
    assert _run(capsys, "--since", "June")[0] == 2


def test_the_walk_asks_for_faces_alone_page_by_page(server: Server) -> None:
    server.page = 2
    server.people = {f"p-2026-06-1{n}T10:00:00Z": [f"face-{n}"] for n in range(5)}
    found = immich.faces(immich.Config(URL, KEY), "2026-06-10", "2026-06-20")
    assert found == {a: tuple(i) for a, i in server.people.items()} and len(server.walks) == 3
    assert all(w["filter"]["hasPeople"] == {"eq": True} and "withExif" not in w for w in server.walks)


def test_a_faces_line_speaks_at_its_photo_s_tier_and_never_crosses(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    private = photo("2026-06-11T09:15:00Z", CAFE)
    private["tier"] = 2
    held = Logbook(lb.root).append(**private)
    server.people[held["payload"]["asset_id"]] = [FACE]
    _run(capsys)
    [line] = _of(lb, faces.KIND)
    assert line["tier"] == 2
    whole = reading.record_days(lb)
    assert whole is not None
    gated = reading.read(lb, *whole, tiers=(1,))
    assert not gated.faces.now, "a gate on the photo is the gate on its faces"
    policy = lb.root / "policy" / "crossing.json"
    policy.parent.mkdir(exist_ok=True)
    policy.write_text(json.dumps({"kari": {"max_tier": 2}}), encoding="utf-8")
    window = ("2026-06-11T00:00:00Z", "2026-06-12T00:00:00Z")
    for kinds in (None, frozenset({faces.KIND})):
        req = crossing.request(Logbook(lb.root), "kari", *window, (1, 2), kinds, signed_only=False)
        crossed = {str(x["id"]) for x in crossing.select(Logbook(lb.root), req).lines}
        assert line["id"] not in crossed


def test_the_kept_people_reading_takes_a_faces_line_of_an_old_day(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    assert people.read_whole(lb) is not None  # kept beside the index
    late = next(line for line in _photos(lb) if not line["payload"]["people"])
    server.people[late["payload"]["asset_id"]] = [FACE]
    _run(capsys)
    now = Logbook(lb.root)
    kept, whole = people.read_whole(now), reading.record_days(now)
    assert kept is not None and whole is not None
    full = people.read(now, *whole)
    assert json.dumps(kept.to_json(), sort_keys=True) == json.dumps(full.to_json(), sort_keys=True)
    assert kept.known[KARI_ID].channels["faces"].lines == 2
