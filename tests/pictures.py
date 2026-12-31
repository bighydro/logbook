"""Invented picture files for the tests: a camera's metadata around no pixels, built byte by byte."""

from __future__ import annotations

import struct
from datetime import UTC, datetime

LAT = ((59, 1), (54, 1), (5004, 100))  # 59.9139 N, 10.7522 E: Oslo
LON = ((10, 1), (45, 1), (792, 100))


def _entries(order: str, at: int, rows: list[tuple[int, int, int, bytes]]) -> bytes:
    """One TIFF directory at `at`, its long values right behind it."""
    head, tail = struct.pack(order + "H", len(rows)), b""
    behind = at + 2 + 12 * len(rows) + 4
    for tag, kind, n, raw in rows:
        if len(raw) > 4:
            value = struct.pack(order + "I", behind + len(tail))
            tail += raw
        else:
            value = raw.ljust(4, b"\x00")
        head += struct.pack(order + "HHI", tag, kind, n) + value
    return head + struct.pack(order + "I", 0) + tail


def tiff(
    taken: str | None = "2026:03:01 10:12:00",
    offset: str | None = "+01:00",
    camera: tuple[str, str] | None = ("Apple", "SimPhone 3"),
    place: bool = True,
    south_west: bool = False,
    gps_stamp: tuple[str, tuple[int, int, int]] | None = None,
    comment: bytes | None = None,
    order: str = ">",
    at: tuple[float, float] | None = None,
) -> bytes:
    def degrees(value: float) -> tuple[tuple[int, int], ...]:
        return (round(abs(value) * 1_000_000), 1_000_000), (0, 1), (0, 1)

    def text(tag: int, value: str) -> tuple[int, int, int, bytes]:
        raw = value.encode() + b"\x00"
        return tag, 2, len(raw), raw

    def fractions(tag: int, pairs: tuple[tuple[int, int], ...]) -> tuple[int, int, int, bytes]:
        flat = [n for pair in pairs for n in pair]
        return tag, 5, len(pairs), struct.pack(f"{order}{len(flat)}I", *flat)

    exif, gps = [], []
    if taken is not None:
        exif.append(text(0x9003, taken))
    if offset is not None:
        exif.append(text(0x9011, offset))
    if comment is not None:
        exif.append((0x9286, 7, len(comment), comment))
    if place:
        south, west = (south_west, south_west) if at is None else (at[0] < 0, at[1] < 0)
        gps += [text(1, "S" if south else "N"), fractions(2, LAT if at is None else degrees(at[0]))]
        gps += [text(3, "W" if west else "E"), fractions(4, LON if at is None else degrees(at[1]))]
    if gps_stamp is not None:
        gps += [fractions(7, tuple((n, 1) for n in gps_stamp[1])), text(29, gps_stamp[0])]
    main = [text(0x010F, camera[0]), text(0x0110, camera[1])] if camera else []

    def pointer(tag: int, to: int) -> tuple[int, int, int, bytes]:
        return tag, 4, 1, struct.pack(order + "I", to)

    size = len(_entries(order, 8, [*main, pointer(0x8769, 0), pointer(0x8825, 0)]))
    exif_block = _entries(order, 8 + size, exif)
    gps_at = 8 + size + len(exif_block)
    first = _entries(order, 8, [*main, pointer(0x8769, 8 + size), pointer(0x8825, gps_at)])
    magic = b"II*\x00" if order == "<" else b"MM\x00*"
    return magic + struct.pack(order + "I", 8) + first + exif_block + _entries(order, gps_at, gps)


def jpeg(meta: bytes | None = None, salt: bytes = b"") -> bytes:
    """A JPEG's segments; `salt` makes two files with the same metadata differ, as two pictures do."""
    app1 = b"" if meta is None else b"\xff\xe1" + struct.pack(">H", len(meta) + 8) + b"Exif\x00\x00" + meta
    jfif = b"\xff\xe0" + struct.pack(">H", 7) + b"JFIF\x00"
    return b"\xff\xd8" + jfif + app1 + b"\xff\xda\x00\x02" + salt + b"\xff\xd9"


def png(meta: bytes | None = None, salt: bytes = b"") -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + b"\x00" * 4

    exif = b"" if meta is None else chunk(b"eXIf", meta)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", b"\x00" * 13)
        + exif
        + chunk(b"IDAT", salt)
        + chunk(b"IEND", b"")
    )


def webp(meta: bytes) -> bytes:
    body = (
        b"WEBP" + b"VP8 " + struct.pack("<I", 3) + b"abc\x00" + b"EXIF" + struct.pack("<I", len(meta)) + meta
    )
    return b"RIFF" + struct.pack("<I", len(body)) + body


def box(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body) + 8) + kind + body


def heic(meta: bytes) -> bytes:
    """An iPhone's shape: item 1 the picture, item 2 the EXIF, both in `mdat`, found through `meta`."""
    item = struct.pack(">I", 6) + b"Exif\x00\x00" + meta
    ftyp = box(b"ftyp", b"heic\x00\x00\x00\x00mif1heic")

    def index(at: int) -> bytes:
        infe = [
            box(b"infe", b"\x02\x00\x00\x00" + struct.pack(">HH", n, 0) + kind + b"\x00")
            for n, kind in ((1, b"hvc1"), (2, b"Exif"))
        ]
        iinf = box(b"iinf", b"\x00" * 4 + struct.pack(">H", 2) + b"".join(infe))
        rows = [
            struct.pack(">HHHHII", 1, 0, 0, 1, at, 4),
            struct.pack(">HHHHII", 2, 0, 0, 1, at + 4, len(item)),
        ]
        iloc = box(b"iloc", b"\x01\x00\x00\x00\x44\x00" + struct.pack(">H", 2) + b"".join(rows))
        return box(b"meta", b"\x00" * 4 + box(b"hdlr", b"\x00" * 24) + iinf + iloc)

    at = len(ftyp) + len(index(0)) + 8
    return ftyp + index(at) + box(b"mdat", b"pixl" + item)


def movie(
    seconds: float = 2.0,
    utc: datetime | None = datetime(2026, 3, 1, 9, 12, tzinfo=UTC),
    apple: dict[str, str] | None = None,
    xyz: str | None = None,
    salt: bytes = b"",
) -> bytes:
    created = 0 if utc is None else int((utc - datetime(1904, 1, 1, tzinfo=UTC)).total_seconds())
    body = box(b"mvhd", struct.pack(">IIIII", 0, created, created, 600, int(seconds * 600)) + b"\x00" * 80)
    if apple:
        names = b"".join(box(b"mdta", b"com.apple.quicktime." + k.encode()) for k in apple)
        values = b"".join(
            box(struct.pack(">I", n), box(b"data", struct.pack(">II", 1, 0) + v.encode()))
            for n, v in enumerate(apple.values(), start=1)
        )
        keys = box(b"keys", struct.pack(">II", 0, len(apple)) + names)
        body += box(b"meta", box(b"hdlr", b"\x00" * 24) + keys + box(b"ilst", values))
    if xyz:
        body += box(b"udta", box(b"\xa9xyz", struct.pack(">HH", len(xyz), 0x15C7) + xyz.encode()))
    return box(b"ftyp", b"qt  \x00\x00\x00\x00") + box(b"mdat", salt) + box(b"moov", body)
