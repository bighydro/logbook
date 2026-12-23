"""`logbook import attachments immich-previews` (RFC 0049): one preview per Immich photo line, fetched from
the owner's own server where the network is allowed, stored under its digest, and a `preview/v1` line
beside the photo line, so the Day page draws it without ever opening a socket.

On the Oslo persona's fortnight (`persona_record`: four Immich photo lines, none of them with pixels in the
store). Immich is faked in process (`immich._fetch`) under the network guard, and once on the loopback, so
the real request is seen; every image is synthetic, made here."""

from __future__ import annotations

import io
import json
import shutil
import struct
import threading
import zlib
from collections.abc import Iterator
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote

import pytest
from persona import CAFE, persona_record, photo

from logbook import cli
from logbook.contrib import attach, day_photos, doctor, immich_previews, serve
from logbook.contrib.adapters import immich
from logbook.core import attachments, crossing, previews
from logbook.core.chain import Line
from logbook.core.store import Logbook

URL = "http://immich.test:2283"  # .test is reserved: no such host anywhere
KEY = "synthetic-read-only-key"
WEDNESDAY = "2026-06-10"
PATH = immich.ASSET + "{}" + immich.PREVIEW_PATH


def jpeg(label: str) -> bytes:
    """A tiny JPEG-shaped file, made here: SOI, a JFIF APP0, a comment carrying `label`, EOI."""
    app0 = b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    comment = label.encode("utf-8")
    return (
        b"\xff\xd8"
        + b"\xff\xe0"
        + struct.pack(">H", len(app0) + 2)
        + app0
        + b"\xff\xfe"
        + struct.pack(">H", len(comment) + 2)
        + comment
        + b"\xff\xd9"
    )


def png() -> bytes:
    """A one-pixel PNG, made here."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\x10\x20\x30"))
        + chunk(b"IEND", b"")
    )


class Server:
    """The owner's Immich in process: `GET /api/assets/{id}/thumbnail?size=preview` answers a synthetic
    JPEG of that asset; `answers` overrides one asset (an HTTP status, or `(bytes, media type)`);
    `denied` answers 403 to everything; `down_after` raises URLError once that many were asked."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.answers: dict[str, int | tuple[bytes, str]] = {}
        self.denied = False
        self.down_after: int | None = None

    def __call__(self, config: immich.Config, path: str) -> immich.Preview:
        assert config == immich.Config(URL, KEY), "only the configured server, with the configured key"
        if self.down_after is not None and len(self.asked) >= self.down_after:
            raise URLError("connection refused")
        self.asked.append(path)
        asset_id = unquote(path.removeprefix(immich.ASSET).removesuffix(immich.PREVIEW_PATH))
        if self.denied:
            raise HTTPError(URL + path, 403, "Forbidden", Message(), None)
        answer = self.answers.get(asset_id, (jpeg(asset_id), "image/jpeg"))
        if isinstance(answer, int):
            raise HTTPError(URL + path, answer, "status", Message(), None)
        return immich.Preview(*answer)

    @property
    def ids(self) -> list[str]:
        return [unquote(p.removeprefix(immich.ASSET).removesuffix(immich.PREVIEW_PATH)) for p in self.asked]


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Path:
    with pytest.MonkeyPatch.context() as mp:
        return persona_record(tmp_path_factory.mktemp("immich-previews"), mp).root


@pytest.fixture
def lb(pristine: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    root = tmp_path / "lb"
    shutil.copytree(pristine, root)
    monkeypatch.setenv("LOGBOOK_HOME", str(root))
    return Logbook(root)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Server:
    fake = Server()
    monkeypatch.setenv("LOGBOOK_IMMICH_URL", URL)
    monkeypatch.setenv("LOGBOOK_IMMICH_KEY", KEY)
    monkeypatch.setattr(immich, "_fetch", fake)
    monkeypatch.setattr(immich, "_sleep", lambda seconds: None)  # paced, never slept here
    return fake


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = 0
    try:
        cli.main(["import", "attachments", "immich-previews", *args])
    except SystemExit as e:
        code = int(e.code or 0)
    out, err = capsys.readouterr()
    return code, out, err


def _of(lb: Logbook, kind: str) -> list[Line]:
    return [line for line in Logbook(lb.root).lines() if line["kind"] == kind]


def _immich_photos(lb: Logbook) -> list[Line]:
    return [line for line in _of(lb, "photo") if line["source"] == immich.NAME]


def _files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _site(lb: Logbook) -> serve.Site:
    return serve.Site(Logbook(lb.root))


def _page(lb: Logbook, day: str = WEDNESDAY) -> str:
    response = _site(lb).respond(f"/day/{day}", "")
    assert response.status == 200, response.body[:300]
    return response.body.decode("utf-8")


# -- the pass ---------------------------------------------------------------------------------------------


def test_a_dry_run_counts_and_asks_nothing_and_writes_nothing(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str], no_network: list[str]
) -> None:
    before = _files(lb.root)
    code, out, _err = _run(capsys, "--dry-run")
    assert code == 0
    assert out.splitlines() == [
        "immich: 4 photo lines: 0 already stored, 4 without pixels; would fetch 4 previews, at most 4 a"
        " second (about 1 s); nothing asked, nothing written"
    ]
    assert server.asked == [] and no_network == []
    assert _files(lb.root) == before, "nothing written, not even a file"


def test_each_photo_gets_its_preview_stored_and_a_line_beside_it_never_a_rewrite(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str], no_network: list[str]
) -> None:
    lines_before = list(Logbook(lb.root).lines())
    photos = _immich_photos(lb)
    code, out, err = _run(capsys)
    assert code == 0, err
    size = attach.human(sum(len(jpeg(p["payload"]["asset_id"])) for p in photos))
    assert out.splitlines() == [
        f"immich: 4 photo lines: 0 already stored, 4 without pixels: 4 fetched ({size}), 0 failed"
    ]
    assert sorted(server.ids) == sorted(p["payload"]["asset_id"] for p in photos)
    assert all(p.endswith("/thumbnail?size=preview") for p in server.asked), "the preview, never the original"
    assert "/original" not in "".join(server.asked) and no_network == []
    after = list(Logbook(lb.root).lines())
    assert after[: len(lines_before)] == lines_before, (
        "every earlier line exactly as it was: nothing rewritten"
    )
    assert Logbook(lb.root).verify([])[2] == [], "the chain holds"
    shown = {line["payload"]["photo"]["line"]: line for line in _of(lb, previews.KIND)}
    assert sorted(shown) == sorted(p["id"] for p in photos)
    for p in photos:
        line = shown[p["id"]]
        assert (line["at"], line["tier"], line["source"], line["tz"]) == (
            p["at"],
            p["tier"],
            "immich",
            p["tz"],
        )
        payload = line["payload"]
        data = jpeg(p["payload"]["asset_id"])
        assert payload == {
            "schema": "preview/v1",
            "raw_id": f"{p['id']}:preview",
            "photo": {
                "line": p["id"],
                "asset_id": p["payload"]["asset_id"],
                "library": "immich",
                "file_name": p["payload"]["file_name"],
            },
            "size": "preview",
            "media": attachments.reference(data, "image/jpeg"),
        }
        assert (lb.root / "attachments" / payload["media"]["sha256"]).read_bytes() == data, "under its digest"


def test_the_day_page_draws_the_preview_and_never_opens_a_socket(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str], no_network: list[str]
) -> None:
    [cafe] = [p for p in _immich_photos(lb) if p["at"].startswith(WEDNESDAY)]
    page = _page(lb)
    assert f'src="/photo/{cafe["id"]}"' not in page and "not on this machine" in page, "before: a bare name"
    _run(capsys)
    asked = len(server.asked)
    page = _page(lb)
    assert f'src="/photo/{cafe["id"]}"' in page, "after: the preview, as a thumbnail"
    shown = _site(lb).respond(f"/photo/{cafe['id']}", "")
    assert shown.status == 200 and shown.body == jpeg(cafe["payload"]["asset_id"])
    assert len(server.asked) == asked and no_network == [], "the Library fetched nothing"
    assert day_photos.stored(Logbook(lb.root), cafe) is not None, "found through the index, one photo alone"


def test_a_second_run_fetches_nothing_and_a_stopped_run_is_resumed(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pages of one: the server goes down after two previews. Their files and lines stay; the next run
    fetches the other two; a third fetches nothing."""
    monkeypatch.setattr(immich_previews, "PAGE", 1)
    server.down_after = 2
    code, out, _err = _run(capsys)
    assert code == 1
    first = out.splitlines()[0]
    assert first.startswith("immich: 4 photo lines: 0 already stored, 4 without pixels: 2 fetched (")
    assert first.endswith("), 0 failed, 2 not fetched")
    assert out.splitlines()[1].startswith(f"stopped: immich at {URL} could not be reached")
    assert len(_of(lb, previews.KIND)) == 2
    server.down_after = None
    code, out, _err = _run(capsys)
    assert code == 0 and out.startswith(
        "immich: 4 photo lines: 2 already stored, 2 without pixels: 2 fetched"
    )
    assert len(server.asked) == 4 and len(set(server.ids)) == 4, "never one asked twice"
    code, out, _err = _run(capsys)
    assert out.startswith("immich: 4 photo lines: 4 already stored, 0 without pixels: 0 fetched")
    assert len(server.asked) == 4 and len(_of(lb, previews.KIND)) == 4


def test_a_key_without_asset_view_is_one_clear_line_naming_it(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    server.denied = True
    code, out, _err = _run(capsys)
    assert code == 1
    assert out.splitlines()[-1] == (
        "stopped: immich refused the key a preview (403): give the API key the `asset.view` permission as"
        " well as `asset.read` (Immich → Account settings → API keys)"
    )
    assert len(server.asked) == 1, "it stops at the first refusal"
    assert not _of(lb, previews.KIND) and not (lb.root / "attachments").exists()


def test_failures_are_counted_by_reason_and_the_run_goes_on(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    ids = [p["payload"]["asset_id"] for p in _immich_photos(lb)]
    server.answers = {
        ids[0]: 404,
        ids[1]: (b"<html>a login page</html>", "text/html"),
        ids[2]: (png(), "image/jpeg"),  # bytes that are not what the type says
    }
    code, out, _err = _run(capsys, "--json")
    assert code == 0
    report = json.loads(out)
    assert report["fetched"] == 1 and report["without_pixels"] == 4
    assert report["failed"] == {"not an image a browser draws": 2, "not on the server": 1}
    [line] = _of(lb, previews.KIND)
    assert line["payload"]["photo"]["asset_id"] == ids[3]
    server.answers = {ids[0]: 500}
    code, out, _err = _run(capsys, "--json")
    assert json.loads(out)["failed"] == {"server error 500": 1} and json.loads(out)["fetched"] == 2


def test_requests_are_paced(lb: Logbook, server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    """A clock that never moves: every request after the first waits the whole gap."""
    waits: list[float] = []
    monkeypatch.setattr(immich, "_sleep", waits.append)
    monkeypatch.setattr(immich, "_clock", lambda: 100.0)
    immich_previews.run(Logbook(lb.root), immich.Config(URL, KEY))
    assert waits == [pytest.approx(1 / immich.PREVIEWS_PER_S)] * 3


def test_since_takes_the_photos_from_that_local_day_on(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    later = [p for p in _immich_photos(lb) if p["at"] >= "2026-06-13"]
    assert 0 < len(later) < 4
    code, out, _err = _run(capsys, "--since", "2026-06-13")
    assert code == 0 and out.startswith(f"immich: {len(later)} photo line")
    assert sorted(server.ids) == sorted(p["payload"]["asset_id"] for p in later)


def test_until_ends_at_that_local_day_so_one_trip_is_fetched_alone(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    earlier = [p for p in _immich_photos(lb) if p["at"] < "2026-06-13"]
    assert 0 < len(earlier) < 4
    code, out, _err = _run(capsys, "--since", "2026-06-01", "--until", "2026-06-12")
    assert code == 0 and out.startswith(f"immich: {len(earlier)} photo line")
    assert sorted(server.ids) == sorted(p["payload"]["asset_id"] for p in earlier)
    code, _out, err = _run(capsys, "--until", "June")
    assert code == 2 and "--until takes a local day" in err


def test_a_retracted_preview_is_never_fetched_again_and_draws_nothing(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys)
    [cafe] = [p for p in _immich_photos(lb) if p["at"].startswith(WEDNESDAY)]
    [shown] = [x for x in _of(lb, previews.KIND) if x["payload"]["photo"]["line"] == cafe["id"]]
    Logbook(lb.root).append(
        shown["at"], "manual", "retraction", 1, {"schema": "retraction/v1", "supersedes": shown["id"]}
    )
    assert f'src="/photo/{cafe["id"]}"' not in _page(lb)
    assert _site(lb).respond(f"/photo/{cafe['id']}", "").status == 404
    asked = len(server.asked)
    _code, out, _err = _run(capsys)
    assert out.startswith("immich: 4 photo lines: 3 already stored, 1 retracted, 0 without pixels")
    assert len(server.asked) == asked


# -- tiers and crossings ------------------------------------------------------------------------------------


def test_a_preview_is_at_its_photo_s_tier_and_crosses_only_beside_it(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    private = photo("2026-06-11T09:15:00Z", CAFE)
    private["tier"] = 2
    held = Logbook(lb.root).append(**private)
    _run(capsys)
    [shown] = [x for x in _of(lb, previews.KIND) if x["payload"]["photo"]["line"] == held["id"]]
    assert shown["tier"] == 2, "tier-equal to its photo line"
    policy = lb.root / "policy" / "crossing.json"
    policy.parent.mkdir(exist_ok=True)
    policy.write_text(json.dumps({"kari": {"max_tier": 2}}), encoding="utf-8")
    window = ("2026-06-11T00:00:00Z", "2026-06-12T00:00:00Z")

    def crossed(tiers: tuple[int, ...], kinds: frozenset[str] | None = None) -> set[str]:
        req = crossing.request(Logbook(lb.root), "kari", *window, tiers, kinds, signed_only=False)
        return {str(line["id"]) for line in crossing.select(Logbook(lb.root), req).lines}

    sha = shown["payload"]["media"]["sha256"]
    assert held["id"] not in crossed((1,)) and shown["id"] not in crossed((1,)), "neither above the tier"
    both = crossed((1, 2))
    assert {held["id"], shown["id"]} <= both, "the two together"
    req = crossing.request(Logbook(lb.root), "kari", *window, (1, 2), None, signed_only=False)
    assert sha in {b["sha256"] for b in crossing.select(Logbook(lb.root), req).blobs}
    assert shown["id"] not in crossed((1, 2), frozenset({previews.KIND})), "never without its photo"


def test_a_preview_of_another_tier_than_its_photo_is_no_preview_of_it(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    [cafe] = [p for p in _immich_photos(lb) if p["at"].startswith(WEDNESDAY)]
    data = jpeg("another tier")
    Logbook(lb.root).attach(data, 2)
    draft = immich_previews.draft(cafe, attachments.reference(data, "image/jpeg"))
    draft["tier"] = 2
    Logbook(lb.root).append(**draft)
    assert day_photos.stored(Logbook(lb.root), cafe) is None
    assert f'src="/photo/{cafe["id"]}"' not in _page(lb)
    _code, out, _err = _run(capsys, "--json")
    report = json.loads(out)
    assert report["failed"] == {"a preview line of another tier": 1} and report["fetched"] == 3
    assert cafe["payload"]["asset_id"] not in server.ids, "its key is taken: nothing would be written"


# -- what status and doctor say ----------------------------------------------------------------------------


def test_status_and_doctor_count_previews_apart_from_the_originals(
    lb: Logbook, server: Server, capsys: pytest.CaptureFixture[str]
) -> None:
    before = attach.status(Logbook(lb.root))
    assert before["sources"] == [] and before["immich"] == {
        "photos": 4,
        "previews": 0,
        "present": 0,
        "missing": 0,
        "without": 4,
    }
    check = doctor.previews_check(Logbook(lb.root), doctor.index_state(lb)[0])
    assert check == doctor.Check(
        "previews",
        "pass",
        "immich: 4 photo lines, the originals in Immich and never in this store; 0 with a preview here,"
        " 4 without one yet (`logbook import attachments immich-previews`)",
    )
    _run(capsys)
    [cafe] = [p for p in _of(lb, previews.KIND) if p["at"].startswith(WEDNESDAY)]
    (lb.root / "attachments" / cafe["payload"]["media"]["sha256"]).unlink()  # a preview file gone
    after = attach.status(Logbook(lb.root))
    assert after["sources"] == [
        {"source": "immich previews", "referenced": 4, "present": 3, "missing": 1, "lines": 4}
    ]
    assert after["immich"] == {"photos": 4, "previews": 4, "present": 3, "missing": 1, "without": 0}
    rows = list(attach.status_rows(after))
    assert rows[2] == (
        "immich: 4 photo lines, the originals in Immich and never in this store; 3 with a preview here,"
        " 1 whose preview file the store lacks"
    )
    said = io.StringIO()
    doctor.report_attachments(Logbook(lb.root), said)
    assert said.getvalue().startswith("immich previews: 1 line whose file the store lacks")
    assert "`logbook import attachments immich-previews` fetches an Immich preview again" in said.getvalue()
    code, out, _err = _run(capsys)
    assert code == 0 and "3 already stored, 1 without pixels: 0 fetched (" in out and ", 1 restored" in out
    assert attach.status(Logbook(lb.root))["immich"]["present"] == 4, "put back under the same name"


# -- the request, on the loopback ---------------------------------------------------------------------------


class Loopback:
    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.seen: list[tuple[str, str | None]] = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                owner.seen.append((self.path, self.headers.get("x-api-key")))
                body = (
                    jpeg("loopback") if owner.status == 200 else b'{"message":"Missing required permission"}'
                )
                self.send_response(owner.status)
                self.send_header("Content-Type", "image/jpeg" if owner.status == 200 else "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def loopback() -> Iterator[Loopback]:
    fake = Loopback()
    yield fake
    fake.close()


def test_the_request_is_one_get_of_the_preview_with_the_key(loopback: Loopback) -> None:
    got = immich.preview(immich.Config(loopback.url, KEY), "a1/b")
    assert got == immich.Preview(jpeg("loopback"), "image/jpeg")
    assert loopback.seen == [("/api/assets/a1%2Fb/thumbnail?size=preview", KEY)]


def test_a_403_on_the_loopback_names_the_permission(loopback: Loopback) -> None:
    loopback.status = 403
    with pytest.raises(immich.PreviewDenied, match=r"`asset\.view` permission as well as `asset\.read`"):
        immich.preview(immich.Config(loopback.url, KEY), "a1")
