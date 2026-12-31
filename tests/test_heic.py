"""An iPhone's photos on the Day page (`contrib/heic.py`): a HEIC the record keeps is drawn as a JPEG made
of it on this machine, the right way up, without where it was taken; nothing in the record changes. The
pictures are drawn here: a red half and a blue half, no photo of anyone."""

from __future__ import annotations

import hashlib
import io
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

from logbook.cli import main
from logbook.contrib import day_photos, heic, library_build, serve
from logbook.core import attachments, sealing
from logbook.core.store import Logbook

DAY = "2026-03-01"
AT = f"{DAY}T09:12:00Z"
RED, BLUE = (200, 30, 30), (30, 30, 200)
MADE_HERE = [
    "with_pillow",
    pytest.param("with_sips", marks=pytest.mark.skipif(sys.platform != "darwin", reason="a Mac's own")),
]


def _iphone(size: tuple[int, int] = (640, 480), turned: int = 1) -> bytes:
    """A HEIC as a phone writes one: red on the left and blue on the right of what the sensor saw, the
    turn of the phone beside it, and where it was taken."""
    import pillow_heif

    pillow_heif.register_heif_opener()
    picture = Image.new("RGB", size, RED)
    ImageDraw.Draw(picture).rectangle((size[0] // 2, 0, *size), fill=BLUE)
    exif = Image.Exif()
    exif[0x0112], exif[0x9003] = turned, "2026:03:01 10:12:00"
    exif.get_ifd(0x8825)[1] = "N"
    out = io.BytesIO()
    picture.save(out, "HEIF", quality=60, exif=exif.tobytes())
    return out.getvalue()


def _is(pixel: Any, colour: tuple[int, int, int]) -> bool:
    return all(abs(a - b) < 40 for a, b in zip(pixel, colour, strict=True))


@pytest.fixture
def lb(tmp_path: Path) -> Logbook:
    return Logbook.init(tmp_path / "lb", "Europe/Oslo")


def _photo(lb: Logbook, n: int, extra: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "schema": "photo/v1",
        "raw_id": f"p{n}",
        "asset_id": f"p{n}",
        "library": "apple-photos",
        "file_name": f"IMG_000{n}.HEIC",
        "media": "image",
        "extra": extra,
    }
    return lb.append(at=AT, end=None, tz=None, source="apple-photos", kind="photo", tier=1, payload=payload)


def _kept(lb: Logbook, data: bytes, n: int = 1, media: str = "image/heic") -> dict[str, Any]:
    attachments.write(lb.root, data)
    return _photo(lb, n, {"media": attachments.reference(data, media)})


def _drawn(lb: Logbook) -> list[str]:
    page = serve.Site(lb).respond(f"/day/{DAY}", "").body.decode("utf-8")
    return sorted(set(re.findall(r'src="/photo/([^"]+)"', page)))


@pytest.mark.parametrize("make", MADE_HERE)
def test_a_heic_becomes_a_jpeg_turned_as_the_phone_was_held_and_no_larger_than_a_screen(make: str) -> None:
    def shown(data: bytes) -> Image.Image:
        from PIL import ImageOps

        picture = Image.open(io.BytesIO(getattr(heic, make)(data)))
        assert picture.format == "JPEG"
        return ImageOps.exif_transpose(picture)  # as a browser shows it

    flat = shown(_iphone())
    assert flat.width > flat.height
    assert _is(flat.getpixel((20, 20)), RED) and _is(flat.getpixel((flat.width - 20, 20)), BLUE)
    held = shown(_iphone(turned=6))  # upright: what the sensor saw on its left is at the top
    assert held.width < held.height
    assert _is(held.getpixel((held.width - 20, 20)), RED) and _is(held.getpixel((20, held.height - 20)), BLUE)
    assert max(shown(_iphone((4032, 3024))).size) == heic.LONGEST


def test_what_pillow_makes_says_nothing_of_where_or_with_what_it_was_taken() -> None:
    made = Image.open(io.BytesIO(heic.with_pillow(_iphone())))
    assert not dict(made.getexif())


def test_an_iphone_photo_the_record_keeps_is_drawn_and_the_record_is_not_changed(lb: Logbook) -> None:
    data = _iphone()
    line = _kept(lb, data)
    before = {p: p.read_bytes() for p in lb.root.rglob("*") if p.is_file()}
    assert _drawn(lb) == [line["id"]]
    shown = serve.Site(lb).respond(f"/photo/{line['id']}", "")
    assert (shown.status, shown.content_type) == (200, "image/jpeg")
    assert shown.body.startswith(b"\xff\xd8\xff")
    assert {p: p.read_bytes() for p in before} == before
    assert [p for p in (lb.root / "attachments").iterdir()] == [
        lb.root / "attachments" / hashlib.sha256(data).hexdigest()
    ]


def test_a_photo_is_made_once_and_kept_outside_the_record(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = _kept(lb, _iphone())
    first = day_photos.opened(lb, line)
    kept = list(heic.folder_of(str(lb.meta["owner_id"])).iterdir())
    assert len(kept) == 1 and lb.root not in kept[0].parents
    if sys.platform != "win32":
        assert kept[0].stat().st_mode & 0o077 == 0, "readable by this user alone"
    monkeypatch.setattr(heic, "jpeg_of", lambda data: pytest.fail("made a second time"))
    assert first is not None and day_photos.opened(lb, line) == first


def test_the_oldest_kept_go_first_when_they_take_too_much(tmp_path: Path) -> None:
    import os

    for n in range(4):
        file = tmp_path / f"{n}.jpg"
        file.write_bytes(b"x" * 10)
        os.utime(file, (n, n))
    heic.sweep(tmp_path, most=25)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2.jpg", "3.jpg"]


def test_a_damaged_heic_is_no_photo_and_no_error(lb: Logbook) -> None:
    line = _kept(lb, _iphone()[:200])
    assert serve.Site(lb).respond(f"/day/{DAY}", "").status == 200
    assert serve.Site(lb).respond(f"/photo/{line['id']}", "").status == 404


def test_a_sealed_iphone_photo_is_drawn_here_and_its_jpeg_is_never_kept(tmp_path: Path) -> None:
    secret, recipient = sealing.generate_identity()
    root = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    meta = root.meta
    meta["recipients"] = [recipient]
    root._save_meta(meta)
    sealing.write_identity_file(tmp_path / "key.txt", secret, "test")
    lb = Logbook(root.root, identity_file=tmp_path / "key.txt")
    data = _iphone()
    attachments.write(lb.root, data, [recipient])
    line = _photo(lb, 1, {"media": attachments.reference(data, "image/heic")})
    found = day_photos.opened(lb, line)
    assert found is not None and found[1].startswith(b"\xff\xd8\xff")
    assert not heic.folder_of(str(meta["owner_id"])).exists()
    stranger = Logbook(root.root, identity_file=tmp_path / "nowhere.txt")
    assert day_photos.stored(stranger, line) is None


def test_the_bytes_say_what_a_photo_is_not_its_name(lb: Logbook) -> None:
    """Google's export and some phones' name a JPEG `.HEIC`, or a HEIC `.jpg`: each is drawn as it is."""
    out = io.BytesIO()
    Image.new("RGB", (8, 8), RED).save(out, "JPEG")
    named_heic, named_jpeg = _kept(lb, out.getvalue(), 1), _kept(lb, _iphone(), 2, "image/jpeg")
    for line in (named_heic, named_jpeg):
        shown = serve.Site(lb).respond(f"/photo/{line['id']}", "")
        assert (shown.status, shown.content_type) == (200, "image/jpeg")
    video = b"\x00\x00\x00\x14ftypqt  " + b"\0" * 16
    assert day_photos.stored(lb, _kept(lb, video, 3)) is None


def test_a_phone_backup_s_photo_is_drawn_once_its_file_is_in_the_record(lb: Logbook) -> None:
    """The line an iPhone backup leaves names the file by its digest and its place on the phone, and no
    type (`apple_photos`); `logbook import attachments import-backup` stores the file later."""
    data = _iphone()
    media = {"local_path": "DCIM/100APPLE/IMG_0001.HEIC", "sha256": hashlib.sha256(data).hexdigest()}
    line = _photo(lb, 1, {"media": {**media, "bytes": len(data)}})
    assert _drawn(lb) == [] and not day_photos.refers(lb, line)
    attachments.write(lb.root, data)
    assert _drawn(lb) == [line["id"]] and day_photos.refers(lb, line)


def test_a_folder_added_again_with_attachments_is_drawn(
    lb: Logbook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    folder = tmp_path / "From my phone"
    folder.mkdir()
    (folder / "20260301_101200.HEIC").write_bytes(_iphone())
    main(["add", str(folder)])
    assert _drawn(lb) == []
    main(["add", str(folder), "--attachments"])
    assert "added 0 lines" in capsys.readouterr().out
    assert len(_drawn(lb)) == 1


def test_installing_what_draws_them_builds_the_pages_again(
    lb: Logbook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A page kept by the build says how many photos it could not draw: with the extra added since, it is
    not this machine's page any more."""
    _kept(lb, _iphone())
    monkeypatch.setattr(heic, "decoder", lambda: None)
    without = library_build.settled(lb, serve.Site(lb))
    assert _drawn(lb) == []
    monkeypatch.setattr(heic, "decoder", lambda: "pillow-heif")
    assert library_build.settled(lb, serve.Site(lb)) != without


def test_what_draws_them_here(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The extra when it is installed, else a Mac's own `sips`, else nothing."""
    sips = tmp_path / "sips"
    sips.write_text("", encoding="utf-8")
    try:
        for found, platform, tool, expected in (
            (object(), "linux", sips, "pillow-heif"),
            (None, "darwin", sips, "sips"),
            (None, "darwin", tmp_path / "gone", None),
            (None, "win32", sips, None),
        ):
            heic.decoder.cache_clear()
            monkeypatch.setattr(heic.importlib.util, "find_spec", lambda name, f=found: f)
            monkeypatch.setattr(heic.sys, "platform", platform)
            monkeypatch.setattr(heic, "SIPS", tool)
            assert heic.decoder() == expected
    finally:
        monkeypatch.undo()
        heic.decoder.cache_clear()
