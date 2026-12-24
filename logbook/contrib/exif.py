"""What a camera wrote inside its own file: when, where and with what, read on the standard library.

`read(path)` answers a `Shot` for the formats a phone or a camera leaves in a folder:

    JPEG                         the APP1 `Exif` segment
    HEIC, HEIF, AVIF             the `Exif` item of the `meta` box (`iinf` names it, `iloc` places it)
    PNG, WebP                    the `eXIf` chunk; the `EXIF` chunk
    TIFF, DNG, CR2, NEF, ARW     the file itself is the TIFF structure EXIF is made of
    MOV, MP4, M4V, 3GP           `moov`: Apple's own keys (creation date with its offset, place, make,
                                 model), else the place Android writes (`©xyz`) and `mvhd`'s UTC time

Only the headers are read, by seeking; the pixels never are. A file cut short, damaged or of another
format answers what could be read, down to an empty `Shot`: a photo with no metadata is still a photo.

EXIF writes the camera's wall clock. `Shot.taken` is therefore aware (it has an offset) when the file
says the offset (`OffsetTimeOriginal`), or when the GPS receiver's UTC stamp beside it settles one
(`_offset_by_gps`), and naive when the file does not say: the caller knows the owner's zone, this
module does not.
"""

from __future__ import annotations

import contextlib
import re
import struct
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import BinaryIO, NamedTuple

MAX_BLOCK = 16 << 20  # a metadata block larger than this is not one
MAX_ENTRIES = 4096  # entries in one directory, boxes in one container: past it the file is damaged
MAX_VALUE = 1 << 16  # bytes of one tag's value
FIRST_YEAR = 1900  # a scan may carry the year the picture was taken; nothing is older than this here
NEVER_SET = (date(1904, 1, 1), date(1970, 1, 1), date(1980, 1, 1))  # clocks that were never set
QUICKTIME_EPOCH = datetime(1904, 1, 1, tzinfo=UTC)
QUARTER = timedelta(minutes=15)  # every zone's offset is a multiple of it
GPS_SLACK = timedelta(minutes=2)  # how far the receiver's stamp may lie from the shutter
WIDEST_OFFSET = timedelta(hours=14)

MAKE, MODEL, EXIF_IFD, GPS_IFD = 0x010F, 0x0110, 0x8769, 0x8825
ORIGINAL, OFFSET_ORIGINAL, USER_COMMENT = 0x9003, 0x9011, 0x9286
GPS_LAT_REF, GPS_LAT, GPS_LON_REF, GPS_LON, GPS_TIME, GPS_DATE = 1, 2, 3, 4, 7, 29
SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}  # TIFF field type → bytes of one value

TIFF_MAGIC = (b"II*\x00", b"MM\x00*")
APPLE = "com.apple.quicktime."
ISO6709 = re.compile(r"([+-]\d{1,2}(?:\.\d+)?)([+-]\d{1,3}(?:\.\d+)?)")
STAMP = re.compile(r"(\d{4})[:-](\d{2})[:-](\d{2})[ T](\d{2}):(\d{2}):(\d{2})")
OFFSET = re.compile(r"([+-])(\d{2}):?(\d{2})")
DAMAGED = (OSError, ValueError, struct.error, OverflowError, IndexError, KeyError)


@dataclass(frozen=True)
class Shot:
    """What the file says of its own making. `taken` is naive when the file gives no offset."""

    taken: datetime | None = None
    lat: float | None = None
    lon: float | None = None
    camera: str | None = None
    duration_s: float | None = None
    screenshot: bool = False  # iOS says so in the EXIF comment


class Box(NamedTuple):
    kind: bytes
    start: int  # of the content, after the header
    end: int


def read(path: Path) -> Shot:
    """The `Shot` of the file at `path`; an empty one when it says nothing that can be read."""
    try:
        with path.open("rb") as fh:
            size = fh.seek(0, 2)
            head = _at(fh, 0, 12)
            if head.startswith(b"\xff\xd8"):
                return _tiff_in(fh, _jpeg(fh, size))
            if head.startswith(TIFF_MAGIC):
                return _tiff(fh, 0, size)
            if head.startswith(b"\x89PNG\r\n\x1a\n"):
                return _tiff_in(fh, _png(fh, size))
            if head.startswith(b"RIFF") and head[8:] == b"WEBP":
                return _tiff_in(fh, _webp(fh, size))
            if head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"):
                return _boxed(fh, size)
    except DAMAGED:
        pass
    return Shot()


def _at(fh: BinaryIO, offset: int, n: int) -> bytes:
    if n < 0 or n > MAX_BLOCK:
        raise ValueError("not a metadata block")
    fh.seek(offset)
    return fh.read(n)


def _tiff_in(fh: BinaryIO, span: tuple[int, int] | None) -> Shot:
    return Shot() if span is None else _tiff(fh, *span)


# -- where the TIFF structure is: (offset, length) --------------------------------------------


def _jpeg(fh: BinaryIO, size: int) -> tuple[int, int] | None:
    offset = 2
    while offset + 4 <= size:
        marker, kind, length = struct.unpack(">BBH", _at(fh, offset, 4))
        if marker != 0xFF or kind in (0xDA, 0xD9) or length < 2:  # the pixels begin, or it is no segment
            return None
        if kind == 0xE1 and _at(fh, offset + 4, 6) == b"Exif\x00\x00":
            return offset + 10, length - 8
        offset += 2 + length
    return None


def _png(fh: BinaryIO, size: int) -> tuple[int, int] | None:
    offset = 8
    while offset + 12 <= size:
        length, kind = struct.unpack(">I4s", _at(fh, offset, 8))
        if kind == b"eXIf":
            return offset + 8, length
        if kind == b"IEND":
            return None
        offset += 12 + length
    return None


def _webp(fh: BinaryIO, size: int) -> tuple[int, int] | None:
    offset = 12
    while offset + 8 <= size:
        kind, length = struct.unpack("<4sI", _at(fh, offset, 8))
        if kind == b"EXIF":
            skip = 6 if _at(fh, offset + 8, 6) == b"Exif\x00\x00" else 0
            return offset + 8 + skip, length - skip
        offset += 8 + length + (length & 1)
    return None


# -- the TIFF structure -------------------------------------------------------------------------


Tags = dict[int, bytes | tuple[float, ...]]


class Tiff:
    """One TIFF structure at `base` in the file: its directories, read an entry at a time."""

    def __init__(self, fh: BinaryIO, base: int, length: int):
        self.fh, self.base, self.length = fh, base, length
        head = self.cut(0, 8)
        if head[:4] not in TIFF_MAGIC:
            raise ValueError("no TIFF structure")
        self.order = "<" if head[:2] == b"II" else ">"
        (self.first,) = struct.unpack(self.order + "I", head[4:])

    def cut(self, offset: int, n: int) -> bytes:
        if offset < 0 or offset + n > self.length:
            raise ValueError("outside the structure")
        return _at(self.fh, self.base + offset, n)

    def directory(self, offset: int, wanted: tuple[int, ...]) -> Tags:
        """{tag: value} of the `wanted` tags in the directory at `offset`: text and opaque values as
        bytes, numbers as a tuple. A tag whose value cannot be read is left out."""
        (count,) = struct.unpack(self.order + "H", self.cut(offset, 2))
        found: Tags = {}
        for i in range(min(count, MAX_ENTRIES)):
            entry = self.cut(offset + 2 + 12 * i, 12)
            tag, kind, n = struct.unpack(self.order + "HHI", entry[:8])
            if tag in wanted and kind in SIZES:
                with contextlib.suppress(*DAMAGED):
                    found[tag] = self._value(kind, n, entry[8:])
        return found

    def _value(self, kind: int, n: int, inline: bytes) -> bytes | tuple[float, ...]:
        length = SIZES[kind] * n
        if length > MAX_VALUE:
            raise ValueError("not a value this module reads")
        raw = inline[:length]
        if length > 4:
            raw = self.cut(struct.unpack(self.order + "I", inline)[0], length)
        if kind in (1, 2, 7):
            return raw
        if kind in (5, 10):
            parts = struct.unpack(f"{self.order}{2 * n}{'I' if kind == 5 else 'i'}", raw)
            pairs = zip(parts[::2], parts[1::2], strict=True)
            return tuple(top / bottom if bottom else float("nan") for top, bottom in pairs)
        return struct.unpack(f"{self.order}{n}{ {3: 'H', 4: 'I', 9: 'i'}[kind] }", raw)


def _tiff(fh: BinaryIO, base: int, length: int) -> Shot:
    tiff = Tiff(fh, base, length)
    main = tiff.directory(tiff.first, (MAKE, MODEL, EXIF_IFD, GPS_IFD))
    exif = _sub(tiff, main, EXIF_IFD, (ORIGINAL, OFFSET_ORIGINAL, USER_COMMENT))
    gps = _sub(tiff, main, GPS_IFD, (GPS_LAT_REF, GPS_LAT, GPS_LON_REF, GPS_LON, GPS_TIME, GPS_DATE))
    lat, lon = _place(
        _degrees(gps.get(GPS_LAT), gps.get(GPS_LAT_REF), b"S"),
        _degrees(gps.get(GPS_LON), gps.get(GPS_LON_REF), b"W"),
    )
    comment = exif.get(USER_COMMENT)
    return Shot(
        taken=_taken(exif, gps),
        lat=lat,
        lon=lon,
        camera=_camera(_text(main.get(MAKE)), _text(main.get(MODEL))),
        screenshot=isinstance(comment, bytes) and b"Screenshot" in comment.replace(b"\x00", b""),
    )


def _sub(tiff: Tiff, main: Tags, pointer: int, wanted: tuple[int, ...]) -> Tags:
    """The directory `main` points at under `pointer`; empty when there is none or it is damaged."""
    at = main.get(pointer)
    if isinstance(at, tuple) and at:
        with contextlib.suppress(*DAMAGED):
            return tiff.directory(int(at[0]), wanted)
    return {}


def _taken(exif: Tags, gps: Tags) -> datetime | None:
    wall = _stamp(_text(exif.get(ORIGINAL)))
    if wall is None:
        return None
    zone = _offset(_text(exif.get(OFFSET_ORIGINAL))) or _offset_by_gps(wall, gps)
    return wall.replace(tzinfo=zone)


def _stamp(text: str | None) -> datetime | None:
    """`2026:03:01 10:12:00` → naive; None for zeros, blanks and a clock that was never set."""
    found = STAMP.match(text or "")
    if found is None:
        return None
    try:
        wall = datetime(*(int(part) for part in found.groups()))  # type: ignore[arg-type]
    except ValueError:
        return None
    return None if wall.year < FIRST_YEAR or wall.date() in NEVER_SET else wall


def _offset(text: str | None) -> timezone | None:
    if (text or "").strip() == "Z":
        return UTC
    found = OFFSET.match(text or "")
    if found is None:
        return None
    offset = timedelta(hours=int(found[2]), minutes=int(found[3]))
    if offset > WIDEST_OFFSET:
        return None
    return timezone(-offset if found[1] == "-" else offset)


def _offset_by_gps(wall: datetime, gps: Tags) -> timezone | None:
    """The offset the receiver's own UTC stamp settles: the wall clock lies a whole number of quarter
    hours from it, within `GPS_SLACK`. A stamp left from an earlier fix fits no quarter and settles
    nothing."""
    day, clock = _text(gps.get(GPS_DATE)), gps.get(GPS_TIME)
    if not day or not isinstance(clock, tuple) or len(clock) != 3:
        return None
    midnight = _stamp(f"{day} 00:00:00")
    if midnight is None or not all(0 <= part < 61 for part in clock):  # NaN fails this too
        return None
    fix = midnight + timedelta(hours=clock[0], minutes=clock[1], seconds=clock[2])
    apart = wall - fix
    offset = QUARTER * round(apart / QUARTER)
    if abs(apart - offset) > GPS_SLACK or abs(offset) > WIDEST_OFFSET:
        return None
    return timezone(offset)


def _degrees(value: bytes | tuple[float, ...] | None, ref: object, negative: bytes) -> float | None:
    if not isinstance(value, tuple) or len(value) != 3 or not isinstance(ref, bytes):
        return None
    degrees = value[0] + value[1] / 60 + value[2] / 3600
    return round(-degrees if ref[:1].upper() == negative else degrees, 7)


def _place(lat: float | None, lon: float | None) -> tuple[float | None, float | None]:
    """Both or neither; 0, 0 is a camera with no fix, and a number off the globe (or no number) is none."""
    if lat is None or lon is None or not (abs(lat) <= 90 and abs(lon) <= 180) or (lat == 0 and lon == 0):
        return None, None
    return lat, lon


def _text(value: object) -> str | None:
    if not isinstance(value, bytes):
        return None
    return value.split(b"\x00", 1)[0].decode("utf-8", "replace").strip() or None


def _camera(make: str | None, model: str | None) -> str | None:
    """Make and model as Immich joins them, so one camera has one name in the record."""
    return " ".join(part for part in (make, model) if part) or None


# -- ISO boxes: HEIC and the movie formats --------------------------------------------------------


def _boxes(fh: BinaryIO, start: int, end: int) -> Iterator[Box]:
    for _ in range(MAX_ENTRIES):
        if start + 8 > end:
            return
        length, kind = struct.unpack(">I4s", _at(fh, start, 8))
        header = 8
        if length == 1:
            (length,) = struct.unpack(">Q", _at(fh, start + 8, 8))
            header = 16
        elif length == 0:
            length = end - start
        if length < header:
            return
        yield Box(kind, start + header, min(start + length, end))
        start += length


def _child(fh: BinaryIO, parent: Box, kind: bytes, skip: int = 0) -> Box | None:
    return next((b for b in _boxes(fh, parent.start + skip, parent.end) if b.kind == kind), None)


def _boxed(fh: BinaryIO, size: int) -> Shot:
    for box in _boxes(fh, 0, size):
        if box.kind == b"meta":
            return _tiff_in(fh, _heif(fh, box))
        if box.kind == b"moov":
            return _movie(fh, box)
    return Shot()


def _heif(fh: BinaryIO, meta: Box) -> tuple[int, int] | None:
    names, places = _child(fh, meta, b"iinf", 4), _child(fh, meta, b"iloc", 4)
    if names is None or places is None:
        return None
    item = _exif_item(fh, names)
    span = _located(_at(fh, places.start, places.end - places.start), item) if item is not None else None
    if span is None:
        return None
    offset, length = span
    (skip,) = struct.unpack(">I", _at(fh, offset, 4))  # to the TIFF header, past an `Exif\0\0` if any
    return offset + 4 + skip, length - 4 - skip


def _exif_item(fh: BinaryIO, iinf: Box) -> int | None:
    wide = _at(fh, iinf.start, 1)[0] > 0
    for box in _boxes(fh, iinf.start + (8 if wide else 6), iinf.end):
        if box.kind != b"infe":
            continue
        body = _at(fh, box.start, min(box.end - box.start, 16))
        if body[0] == 2 and body[8:12] == b"Exif":
            return int.from_bytes(body[4:6], "big")
        if body[0] == 3 and body[10:14] == b"Exif":
            return int.from_bytes(body[4:8], "big")
    return None


def _located(iloc: bytes, wanted: int) -> tuple[int, int] | None:
    """The first extent of item `wanted`, when it lies in the file itself (construction method 0)."""
    version, cursor = iloc[0], 6
    offset_size, length_size = iloc[4] >> 4, iloc[4] & 15
    base_size, index_size = iloc[5] >> 4, iloc[5] & 15 if version in (1, 2) else 0

    def number(n: int) -> int:
        nonlocal cursor
        if cursor + n > len(iloc):
            raise ValueError("cut short")
        cursor += n
        return int.from_bytes(iloc[cursor - n : cursor], "big")

    id_size = 2 if version < 2 else 4
    for _ in range(min(number(id_size), MAX_ENTRIES)):
        item = number(id_size)
        method = number(2) & 15 if version in (1, 2) else 0
        number(2)  # the data reference
        base = number(base_size)
        extents = []
        for _extent in range(min(number(2), MAX_ENTRIES)):
            number(index_size)
            extents.append((base + number(offset_size), number(length_size)))
        if item == wanted:
            return extents[0] if extents and method == 0 else None
    return None


def _movie(fh: BinaryIO, moov: Box) -> Shot:
    shot = Shot()
    header = _child(fh, moov, b"mvhd")
    if header is not None:
        shot = _movie_header(_at(fh, header.start, min(header.end - header.start, 32)))
    keys: dict[str, str] = {}
    with contextlib.suppress(*DAMAGED):
        keys = _apple_keys(fh, moov)
    user = _child(fh, moov, b"udta")
    xyz = _child(fh, user, b"\xa9xyz") if user is not None else None
    where = keys.get("location.ISO6709")
    if where is None and xyz is not None:  # a length, a language, then the text
        where = _at(fh, xyz.start + 4, min(xyz.end - xyz.start - 4, 64)).decode("utf-8", "replace")
    lat, lon = _iso6709(where)
    said = keys.get("creationdate")
    wall = _stamp(said)
    zone = _offset(said[19:]) if said else None
    return replace(
        shot,
        taken=wall.replace(tzinfo=zone) if wall is not None and zone is not None else shot.taken,
        lat=lat,
        lon=lon,
        camera=_camera(keys.get("make"), keys.get("model")),
    )


def _movie_header(mvhd: bytes) -> Shot:
    created, scale, length = struct.unpack(*((">Q8xIQ", mvhd[4:32]) if mvhd[0] else (">I4xII", mvhd[4:20])))
    try:
        taken: datetime | None = QUICKTIME_EPOCH + timedelta(seconds=created)
    except OverflowError:
        taken = None
    if taken is not None and (taken.date() in NEVER_SET or taken > datetime(2100, 1, 1, tzinfo=UTC)):
        taken = None
    known = scale and length not in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF)
    return Shot(taken=taken, duration_s=round(length / scale, 3) if known else None)


def _apple_keys(fh: BinaryIO, moov: Box) -> dict[str, str]:
    """`keys` names them in order, `ilst` holds a `data` box under each one's number. They sit in `meta`:
    the iPhone's directly in `moov` and without a version word, other writers' in `udta` and with one."""
    for parent in (moov, _child(fh, moov, b"udta")):
        meta = _child(fh, parent, b"meta") if parent is not None else None
        if meta is None:
            continue
        skip = 0 if _at(fh, meta.start + 4, 4) == b"hdlr" else 4
        names, values = _child(fh, meta, b"keys", skip), _child(fh, meta, b"ilst", skip)
        if names is not None and values is not None:
            return _keyed(fh, names, values)
    return {}


def _keyed(fh: BinaryIO, names: Box, values: Box) -> dict[str, str]:
    order = [
        _at(fh, name.start, min(name.end - name.start, 256)).decode("utf-8", "replace")
        for name in _boxes(fh, names.start + 8, names.end)
    ]
    found = {}
    for box in _boxes(fh, values.start, values.end):
        n = int.from_bytes(box.kind, "big")
        data = _child(fh, box, b"data")
        if data is not None and 1 <= n <= len(order) and order[n - 1].startswith(APPLE):
            raw = _at(fh, data.start + 8, min(data.end - data.start - 8, 256))
            found[order[n - 1].removeprefix(APPLE)] = raw.decode("utf-8", "replace").strip()
    return found


def _iso6709(text: str | None) -> tuple[float | None, float | None]:
    """`+59.9139+010.7522+012.000/` → 59.9139, 10.7522."""
    found = ISO6709.match(text or "")
    return _place(float(found[1]), float(found[2])) if found else (None, None)
