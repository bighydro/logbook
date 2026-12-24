"""A plain folder of photos → photo/v1 lines, and what `logbook add` takes for one (`photo-folder`).
Every picture here is invented: metadata built by `pictures.py` around no pixels."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pictures
import pytest
from hypothesis import given
from hypothesis import strategies as st

from logbook.contrib import adapters, exif
from logbook.contrib.adapters import photo_folder
from logbook.core.store import Logbook

ROOT = Path(__file__).resolve().parents[1]
CET = timezone(timedelta(hours=1))
SHUTTER = datetime(2026, 3, 1, 10, 12, tzinfo=CET)
FILE_TIME = datetime(2026, 4, 2, 6, 0, tzinfo=UTC).timestamp()


def _put(folder: Path, name: str, data: bytes) -> Path:
    file = folder / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)
    os.utime(file, (FILE_TIME, FILE_TIME))
    return file


def _run(path: Path, **options: object) -> tuple[list[dict], dict[str, int]]:
    counts: dict[str, int] = {}
    options.setdefault("timezone", "Europe/Oslo")
    lines = list(photo_folder.run(path, counts=counts, **options))
    return lines, {k: n for k, n in counts.items() if n}


# -- what the file says -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("a.jpg", pictures.jpeg(pictures.tiff())),
        ("little-endian.jpg", pictures.jpeg(pictures.tiff(order="<"))),
        ("a.heic", pictures.heic(pictures.tiff())),
        ("a.png", pictures.png(pictures.tiff())),
        ("a.webp", pictures.webp(pictures.tiff())),
        ("a.dng", pictures.tiff(order="<")),
    ],
)
def test_every_still_format_gives_the_time_the_place_and_the_camera(tmp_path: Path, name: str, data: bytes):
    shot = exif.read(_put(tmp_path, name, data))
    assert shot.taken == SHUTTER and shot.taken.utcoffset() == timedelta(hours=1)
    assert (shot.lat, shot.lon) == (59.9139, 10.7522)
    assert shot.camera == "Apple SimPhone 3"


def test_south_and_west_are_negative(tmp_path: Path):
    shot = exif.read(_put(tmp_path, "a.jpg", pictures.jpeg(pictures.tiff(south_west=True))))
    assert (shot.lat, shot.lon) == (-59.9139, -10.7522)


def test_an_iphone_video_gives_apples_own_keys_before_the_header(tmp_path: Path):
    keys = {
        "creationdate": "2026-03-01T10:12:00+0100",
        "location.ISO6709": "+59.9139+010.7522+012.000/",
        "make": "Apple",
        "model": "SimPhone 3",
    }
    later = datetime(2026, 3, 5, tzinfo=UTC)  # the header holds when the file was written out
    shot = exif.read(_put(tmp_path, "a.mov", pictures.movie(seconds=12.5, utc=later, apple=keys)))
    assert shot == exif.Shot(SHUTTER, 59.9139, 10.7522, "Apple SimPhone 3", 12.5)


def test_an_android_video_gives_the_headers_utc_time_and_its_place(tmp_path: Path):
    shot = exif.read(_put(tmp_path, "a.mp4", pictures.movie(xyz="+59.9139+010.7522/")))
    assert shot.taken == SHUTTER and (shot.lat, shot.lon) == (59.9139, 10.7522)
    assert exif.read(_put(tmp_path, "b.mp4", pictures.movie(utc=None))).taken is None


def test_the_gps_stamp_settles_an_offset_the_camera_did_not_write(tmp_path: Path):
    def taken(stamp: tuple[str, tuple[int, int, int]]) -> datetime | None:
        meta = pictures.tiff(offset=None, gps_stamp=stamp)
        return exif.read(_put(tmp_path, "a.jpg", pictures.jpeg(meta))).taken

    assert taken(("2026:03:01", (4, 26, 58))) == datetime(2026, 3, 1, 4, 27, tzinfo=UTC)  # +05:45
    assert taken(("2026:03:01", (9, 5, 0))) == datetime(2026, 3, 1, 10, 12)  # an old fix settles nothing
    assert taken(("2026:02:20", (9, 12, 0))) == datetime(2026, 3, 1, 10, 12)


@pytest.mark.parametrize(
    "stamp", ["0000:00:00 00:00:00", "1980:01:01 00:00:00", "    :  :  ", "2026:13:41 10:00:00"]
)
def test_a_clock_that_was_never_set_is_no_time(tmp_path: Path, stamp: str):
    assert exif.read(_put(tmp_path, "a.jpg", pictures.jpeg(pictures.tiff(taken=stamp)))).taken is None


WHOLE = [
    pictures.jpeg(pictures.tiff()),
    pictures.heic(pictures.tiff()),
    pictures.png(pictures.tiff()),
    pictures.webp(pictures.tiff()),
    pictures.tiff(),
    pictures.movie(apple={"creationdate": "2026-03-01T10:12:00+0100"}, xyz="+59.9+010.7/"),
]


@given(st.sampled_from(WHOLE), st.data())
def test_a_damaged_file_is_read_as_far_as_it_goes_and_never_raises(
    tmp_path_factory: pytest.TempPathFactory, whole: bytes, data: st.DataObject
):
    broken = bytearray(whole[: data.draw(st.integers(0, len(whole)))])
    for _ in range(data.draw(st.integers(0, 6)) if broken else 0):
        broken[data.draw(st.integers(0, len(broken) - 1))] = data.draw(st.integers(0, 255))
    file = tmp_path_factory.mktemp("damaged") / "a.jpg"
    file.write_bytes(bytes(broken))
    shot = exif.read(file)
    assert shot.lat is None or (-90 <= shot.lat <= 90 and shot.lon is not None and -180 <= shot.lon <= 180)
    (line,) = photo_folder.run(file, timezone="Europe/Oslo")
    json.dumps(line, allow_nan=False)


# -- the line -----------------------------------------------------------------------------------


def test_a_photo_is_one_line_with_what_the_camera_wrote(tmp_path: Path):
    data = pictures.jpeg(pictures.tiff())
    _put(tmp_path, "2026/IMG_0001.JPG", data)
    digest = hashlib.sha256(data).hexdigest()
    (line,), counts = _run(tmp_path)
    media = {
        "local_path": "2026/IMG_0001.JPG",
        "sha256": digest,
        "bytes": len(data),
        "media_type": "image/jpeg",
    }
    assert line == {
        "at": "2026-03-01T09:12:00Z",
        "end": None,
        "tz": "Europe/Oslo",
        "source": "photo-folder",
        "kind": "photo",
        "tier": 1,
        "payload": {
            "schema": "photo/v1",
            "asset_id": digest,
            "library": "folder",
            "file_name": "IMG_0001.JPG",
            "media": "image",
            "lat": 59.9139,
            "lon": 10.7522,
            "camera": "Apple SimPhone 3",
            "live_photo": False,
            "provenance": "camera",
            "content_hash": digest,
            "raw_id": digest,
            "extra": {"taken_from": "camera", "media": media},
        },
    }
    assert counts == {}


def test_a_clock_without_an_offset_is_read_in_the_records_zone_and_counted(tmp_path: Path):
    _put(tmp_path, "DSC_0001.JPG", pictures.jpeg(pictures.tiff(offset=None, place=False)))
    (line,), counts = _run(tmp_path)
    assert (line["at"], line["payload"]["extra"]["taken_from"]) == ("2026-03-01T09:12:00Z", "camera_clock")
    assert counts == {"at_without_offset": 1}


@pytest.mark.parametrize(
    ("name", "at"),
    [
        ("Screenshot 2026-03-01 at 10.12.00.png", "2026-03-01T09:12:00Z"),
        ("Screenshot 2026-03-01 at 9.12.00\u202fPM.png", "2026-03-01T20:12:00Z"),
        ("Skjermbilde 2026-03-01 kl. 10.12.00.png", "2026-03-01T09:12:00Z"),
        ("20260301_101200.jpg", "2026-03-01T09:12:00Z"),
        ("PXL_20260301_091200123.jpg", "2026-03-01T09:12:00Z"),  # a Pixel names its files by UTC
        ("photo_2026-03-01_10-12-00.jpg", "2026-03-01T09:12:00Z"),
    ],
)
def test_a_time_in_the_files_name_is_taken_before_the_files_own(tmp_path: Path, name: str, at: str):
    _put(tmp_path, name, pictures.jpeg())
    (line,), counts = _run(tmp_path)
    assert (line["at"], line["payload"]["extra"]["taken_from"]) == (at, "file_name")
    assert counts == {"at_from_file_name": 1}


@pytest.mark.parametrize(
    "name", ["IMG-20260301-WA0012.jpg", "1234567890123456789.jpg", "IMG_20261341_101200.jpg"]
)
def test_with_no_time_anywhere_the_files_own_is_used_and_counted(tmp_path: Path, name: str):
    _put(tmp_path, name, pictures.jpeg())
    (line,), counts = _run(tmp_path)
    assert (line["at"], line["payload"]["extra"]["taken_from"]) == ("2026-04-02T06:00:00Z", "file_time")
    assert counts == {"at_from_file_time": 1}


def test_provenance_follows_the_rfcs_rule(tmp_path: Path):
    ios = pictures.tiff(camera=None, place=False, comment=b"ASCII\x00\x00\x00Screenshot")
    files = {
        "IMG_1.HEIC": pictures.heic(pictures.tiff()),
        "IMG_2.PNG": pictures.png(ios),
        "Screenshot 2026-03-01 at 10.12.00.png": pictures.png(),
        "IMG-20260301-WA0012.jpg": pictures.jpeg(),
        "scan.jpg": pictures.jpeg(salt=b"scan"),
    }
    for name, data in files.items():
        _put(tmp_path, name, data)
    lines, _ = _run(tmp_path)
    assert {ln["payload"]["file_name"]: ln["payload"]["provenance"] for ln in lines} == {
        "IMG_1.HEIC": "camera",
        "IMG_2.PNG": "screenshot",
        "Screenshot 2026-03-01 at 10.12.00.png": "screenshot",
        "IMG-20260301-WA0012.jpg": "received",
        "scan.jpg": "other",
    }


def test_a_live_photo_is_one_line_and_a_long_video_of_the_same_name_is_its_own(tmp_path: Path):
    _put(tmp_path, "IMG_1.HEIC", pictures.heic(pictures.tiff()))
    _put(tmp_path, "IMG_1.MOV", pictures.movie(seconds=2.9))
    _put(tmp_path, "IMG_2.JPG", pictures.jpeg(pictures.tiff()))
    _put(tmp_path, "IMG_2.MOV", pictures.movie(seconds=40))
    lines, counts = _run(tmp_path)
    assert [(ln["payload"]["file_name"], ln["payload"]["live_photo"]) for ln in lines] == [
        ("IMG_1.HEIC", True),
        ("IMG_2.JPG", False),
        ("IMG_2.MOV", False),
    ]
    assert lines[0]["payload"]["extra"]["live_video"]["local_path"] == "IMG_1.MOV"
    assert (lines[2]["payload"]["media"], lines[2]["payload"]["duration_s"]) == ("video", 40.0)
    assert counts == {"live_photo_pairs": 1}


def test_the_same_picture_twice_is_one_line_and_what_is_no_picture_is_counted(tmp_path: Path):
    data = pictures.jpeg(pictures.tiff())
    _put(tmp_path, "a/IMG_1.JPG", data)
    _put(tmp_path, "b/IMG_1 copy.JPG", data)
    _put(tmp_path, "b/IMG_1.AAE", b"edits")
    _put(tmp_path, "b/Thumbs.db", b"windows")
    _put(tmp_path, ".hidden/IMG_9.JPG", data)
    lines, counts = _run(tmp_path)
    assert [ln["payload"]["extra"]["media"]["local_path"] for ln in lines] == ["a/IMG_1.JPG"]
    assert counts == {"skipped_same_file": 1, "skipped_not_media": 1}


def test_since_leaves_out_what_is_older(tmp_path: Path):
    _put(tmp_path, "old.jpg", pictures.jpeg(pictures.tiff(taken="2025:01:01 10:00:00")))
    _put(tmp_path, "new.jpg", pictures.jpeg(pictures.tiff()))
    lines, counts = _run(tmp_path, since="2026-01-01T00:00:00Z")
    assert counts == {"skipped_older": 1}
    assert [ln["payload"]["file_name"] for ln in lines] == ["new.jpg"]


# -- what is taken for a folder of photos -----------------------------------------------------------


def test_a_folder_of_pictures_is_taken_only_when_the_owner_names_it(tmp_path: Path):
    file = _put(tmp_path, "2026/03/IMG_1.JPG", pictures.jpeg(pictures.tiff()))
    for path in (tmp_path, file):
        found = adapters.find(path, named_by_owner=True)
        assert found is not None and found.NAME == "photo-folder"
        assert adapters.find(path) is None


@pytest.mark.parametrize("beside", ["index.html", "messages.json", "_chat.txt", "sub/export.csv", "x.sqlite"])
def test_pictures_beside_an_exports_files_are_not_a_folder_of_photos(tmp_path: Path, beside: str):
    _put(tmp_path, "media/IMG_1.JPG", pictures.jpeg(pictures.tiff()))
    assert photo_folder.sniff(tmp_path)
    _put(tmp_path, beside, b"")
    assert not photo_folder.sniff(tmp_path)


def test_a_photo_librarys_bundle_is_not_opened(tmp_path: Path):
    bundle = tmp_path / "Photos Library.photoslibrary"
    _put(bundle, "originals/0/0A.heic", pictures.heic(pictures.tiff()))
    assert not photo_folder.sniff(bundle) and not photo_folder.sniff(tmp_path)
    _put(tmp_path, "IMG_1.JPG", pictures.jpeg(pictures.tiff()))
    lines, _ = _run(tmp_path)
    assert [ln["payload"]["file_name"] for ln in lines] == ["IMG_1.JPG"]


# -- the command ------------------------------------------------------------------------------------


@pytest.fixture
def lb(tmp_path: Path) -> Logbook:
    return Logbook.init(tmp_path / "lb", "Europe/Oslo")


def _cli(lb: Logbook, *args: str) -> str:
    env = {**os.environ, "LOGBOOK_HOME": str(lb.root), "PYTHONPATH": str(ROOT)}
    done = subprocess.run(
        [sys.executable, "-m", "logbook.cli", *args], env=env, capture_output=True, encoding="utf-8"
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_add_a_folder_then_read_the_day_back(lb: Logbook, tmp_path: Path):
    folder = tmp_path / "From my phone"
    _put(folder, "IMG_1.JPG", pictures.jpeg(pictures.tiff()))
    _put(folder, "trip/IMG_2.HEIC", pictures.heic(pictures.tiff(taken="2026:03:01 14:30:00")))
    out = _cli(lb, "add", str(folder))
    assert "added 2 lines from photo-folder" in out
    assert "--attachments" in out and "From my phone: read 1 folder" in out
    assert "can be deleted" not in out
    day = _cli(lb, "day", "2026-03-01")
    assert re.search(r"10:12 +photos? +1\b", day) and re.search(r"14:30 +photos? +1\b", day), day
    folder.rename(tmp_path / "Moved")
    assert "added 0 lines from photo-folder" in _cli(lb, "add", str(tmp_path / "Moved"))
    assert "valid — 2 lines" in _cli(lb, "verify")


def test_add_with_attachments_keeps_the_pictures(lb: Logbook, tmp_path: Path):
    data = pictures.jpeg(pictures.tiff())
    _put(tmp_path / "p", "IMG_1.JPG", data)
    digest = hashlib.sha256(data).hexdigest()
    out = _cli(lb, "add", str(tmp_path / "p"), "--attachments")
    assert "1 with media stored" in out
    assert (lb.root / "attachments" / digest).read_bytes() == data
    (line,) = lb.lines()
    assert line["payload"]["extra"]["media"]["path"] == f"attachments/{digest}"


def test_a_folder_is_called_deletable_only_when_the_record_holds_every_file_in_it(
    lb: Logbook, tmp_path: Path
):
    folder = tmp_path / "p"
    _put(folder, "IMG_1.JPG", pictures.jpeg(pictures.tiff()))
    _put(folder, "IMG_2.JPG", pictures.jpeg(pictures.tiff(taken="2025:01:01 10:00:00")))
    assert "can be deleted" not in _cli(lb, "add", str(folder))
    assert "can be deleted" not in _cli(lb, "add", str(folder), "--attachments", "--since", "2026-01-01")
    assert "can be deleted" in _cli(lb, "add", str(folder), "--attachments")
    _put(folder, "letter.pdf", b"not a picture, and not in the record")
    out = _cli(lb, "add", str(folder), "--attachments")
    assert "1 files that are not media" in out and "can be deleted" not in out and "keep p:" in out


def test_a_dry_run_keeps_nothing(lb: Logbook, tmp_path: Path):
    _put(tmp_path / "p", "IMG_1.JPG", pictures.jpeg(pictures.tiff()))
    out = _cli(lb, "add", str(tmp_path / "p"), "--attachments", "--dry-run")
    assert "photo-folder: 1 lines would be added" in out
    assert lb.meta["seq"] == 0 and not list((lb.root / "attachments").glob("*"))


def test_a_mixed_folder_says_how_to_read_its_pictures_and_reads_none_unasked(lb: Logbook, tmp_path: Path):
    mixed = tmp_path / "Downloads"
    _put(mixed, "IMG_1.JPG", pictures.jpeg(pictures.tiff()))
    _put(mixed, "sub/IMG_2.JPG", pictures.jpeg(pictures.tiff(), salt=b"2"))
    _put(mixed, "report.html", b"<html></html>")
    out = _cli(lb, "add", str(mixed))
    assert "Downloads: nothing read; 3 files with no adapter" in out
    assert f'2 of them are photos or videos: `logbook add photo-folder "{mixed}"`' in out
    assert lb.meta["seq"] == 0
    assert "added 2 lines from photo-folder" in _cli(lb, "add", "photo-folder", str(mixed))
