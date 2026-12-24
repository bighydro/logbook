"""A plain folder of photos and videos → photo/v1 (RFC 0002, `library: "folder"`).

Input is any folder of pictures: what AirDrop, a USB cable, Image Capture, a memory card or iCloud's
"Download" left on a disk, in subfolders or not; or one picture. One line per file, a live photo's still and
its motion half together. No account, no library and no export format: what the line knows is what
the camera wrote inside the file (`contrib/exif.py`: JPEG, HEIC, PNG, WebP, TIFF and most raw formats,
MOV and MP4).

`raw_id`, `asset_id` and `content_hash` are the file's SHA-256, so a folder moved, renamed or added
again writes nothing, and a picture kept in two subfolders is one line. `at` is, in this order:

    1. the camera's capture time, with the UTC offset the file gives (or its GPS stamp settles)
    2. the same without an offset (older cameras): read as a clock in the record's zone, counted
    3. a date and time in the file's name (`Screenshot 2026-03-01 at 10.12.00.png`), in the record's
       zone, a Pixel's `PXL_…` in UTC, counted
    4. the file's own time, counted: often the hour it was copied, not the hour it was taken

`extra.taken_from` says which. Provenance is RFC 0002's rule, with the Immich adapter's name patterns:
`camera` for a live photo, or a make or model with a capture time; `screenshot` when iOS or the name
says so; `received` for a messenger's file name with no capture time; else `other`.

**When it is chosen.** A folder of pictures looks like the media folder of every export there is, so
`logbook add` sniffs for this adapter last and only at the path the owner names (`GIVEN_ONLY`), never
in a folder it meets while walking one: an export's own reader, or nobody, reads the pictures in it.
And `sniff` says no to a folder that holds an export's files (`EXPORT_TYPES`) beside the pictures.
`logbook add photo-folder <folder>` reads any folder.

Media v1 rule, as for Takeout: the pixels are never copied and `extra.media` is the file's path below
the folder, its digest, size and type. With `--attachments` each file also goes into the record's
store (SPEC §1.1) and the reference carries its `path`, which is what the Day page draws. Hidden
files, and the inside of a photo library's own bundle, are never read. No network.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ...core import attachments as store
from .. import exif
from .immich import MESSENGER_NAMES, SCREENSHOT_NAMES
from .takeout.photos import IMAGE_TYPES, VIDEO_TYPES

NAME = "photo-folder"
KIND = "photo"
TIER = 1
SCHEMA = "photo/v1"
LIBRARY = "folder"
GIVEN_ONLY = True  # `adapters.find`: only for the path the owner names

MEDIA_TYPES = {**IMAGE_TYPES, **VIDEO_TYPES}
# Beside pictures, one of these is an export's index or a database: another reader's folder.
EXPORT_TYPES = frozenset(
    {".json", ".jsonl", ".html", ".htm", ".js", ".csv", ".xml", ".txt", ".mbox", ".db", ".sqlite"}
)
IGNORED = frozenset({"thumbs.db", "desktop.ini"})  # Windows leaves these in every folder
BUNDLES = frozenset({".photoslibrary", ".photolibrary", ".aplibrary", ".lrdata", ".app"})
SNIFF_BUDGET = 100_000  # files looked at (their names, not their bytes) before saying yes

LIVE_STILLS = frozenset({".heic", ".heif", ".jpg", ".jpeg"})
LIVE_VIDEOS = frozenset({".mov", ".mp4"})
LIVE_MAX_S = 6.0  # a live photo's motion half runs about three seconds; a longer video is its own

NAMED_TIME = re.compile(
    r"(?<!\d)(?P<y>(?:19|20)\d\d)(?P<s>[-_.]?)(?P<m>\d\d)(?P=s)(?P<d>\d\d)"
    r"(?:[ _-]+|T)(?:(?:at|um|kl\.?|à)[ _])?"
    r"(?P<H>\d{1,2})(?P<t>[-_.:]?)(?P<M>\d\d)(?P=t)(?P<S>\d\d)(?:\d{3})?(?!\d)(?:\s?(?P<half>[AP]M)\b)?",
    re.IGNORECASE,
)
PIXEL = "PXL_"  # Google's camera app names its files by UTC

# counts, in the order `logbook add` reports them
LIVE_PAIRS = "live_photo_pairs"
NO_OFFSET = "at_without_offset"
AT_FROM_NAME = "at_from_file_name"
AT_FROM_FILE = "at_from_file_time"
STORED = "media_stored"
SAME_FILE = "skipped_same_file"
UNREADABLE = "skipped_not_readable"
NOT_MEDIA = "skipped_not_media"
OLDER = "skipped_older"
# files in the folder the record holds nothing of: with one of these it is never called deletable
LEFT_COUNTS = (UNREADABLE, NOT_MEDIA, OLDER)
LEFT_HINT = (  # said after an import whose pictures the record does not hold
    "the pictures stay where they are and the Day page only counts them; `logbook add --attachments`"
    " keeps a copy of each in the record, and the page draws the JPEG and PNG ones"
)
COUNTS = (LIVE_PAIRS, NO_OFFSET, AT_FROM_NAME, AT_FROM_FILE, STORED, SAME_FILE, UNREADABLE, NOT_MEDIA, OLDER)


def is_media(path: Path) -> bool:
    return path.suffix.lower() in MEDIA_TYPES


def sniff(path: Path) -> bool:
    """One picture or video, or a folder that holds some, at any depth, and no export's files. Names
    only; nothing is opened. Never raises."""
    path = Path(path)
    if path.is_file():
        return is_media(path)
    if not path.is_dir() or path.suffix.lower() in BUNDLES:
        return False
    found = False
    for looked, file in enumerate(_files(path)):
        if looked >= SNIFF_BUDGET:
            break
        if file.suffix.lower() in EXPORT_TYPES:
            return False
        found = found or is_media(file)
    return found


def _files(root: Path) -> Iterator[Path]:
    """Every file below `root`, folder by folder in name order; no hidden one, no `IGNORED` one, and
    nothing inside a photo library's bundle. A folder that cannot be listed is passed over."""
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = sorted(
            d for d in subfolders if not d.startswith(".") and Path(d).suffix.lower() not in BUNDLES
        )
        for name in sorted(names):
            if not name.startswith(".") and name.lower() not in IGNORED:
                yield Path(folder) / name


def run(
    path: Path,
    since: str | None = None,
    counts: dict[str, int] | None = None,
    timezone: str | None = None,
    attachments: bool | None = None,
    store_file: Callable[[Path], object] | None = None,
) -> Iterator[dict[str, Any]]:
    """One photo/v1 draft per picture or video, folder by folder in name order.

    `since` is RFC3339 UTC and filters on `at`; a file it drops is not hashed. `timezone` is the
    record's zone, for a clock that says no offset (UTC without it). `attachments=True` puts each
    file through `store_file` just before its line. `counts` receives `COUNTS`."""
    path = Path(path)
    if counts is None:
        counts = {}
    for key in COUNTS:
        counts.setdefault(key, 0)
    if path.is_file():
        root, files = path.parent, [path]
    elif path.is_dir():
        root, files = path, list(_files(path))
    else:
        raise ValueError(f"{path}: not a folder of photos")
    media = [f for f in files if is_media(f)]
    counts[NOT_MEDIA] += len(files) - len(media)
    motion = _live_pairs(media)
    counts[LIVE_PAIRS] += len(motion)
    halves = set(motion.values())
    keep = bool(attachments) and store_file is not None
    seen: set[str] = set()
    for file in media:
        if file in halves:
            continue
        tally: dict[str, int] = {}
        try:
            draft = _draft(file, motion.get(file), root, timezone, since, keep, tally)
            if draft is None:
                counts[OLDER] += 1
                continue
            if draft["payload"]["raw_id"] in seen:
                counts[SAME_FILE] += 1
                continue
            if keep and store_file is not None:
                for one in (file, motion.get(file)):
                    if one is not None:
                        store_file(one)
                        counts[STORED] += 1
        except OSError:  # gone, not allowed, or still in the cloud
            counts[UNREADABLE] += 1
            continue
        seen.add(draft["payload"]["raw_id"])
        for key, n in tally.items():
            counts[key] += n
        yield draft


def _live_pairs(media: list[Path]) -> dict[Path, Path]:
    """{still: its motion half}: a HEIC or JPEG and a short video of one name in one folder."""
    videos = {(f.parent, f.stem.lower()): f for f in media if f.suffix.lower() in LIVE_VIDEOS}
    pairs: dict[Path, Path] = {}
    taken: set[Path] = set()
    for still in media:
        if still.suffix.lower() not in LIVE_STILLS:
            continue
        video = videos.get((still.parent, still.stem.lower()))
        if video is None or video in taken:
            continue
        length = exif.read(video).duration_s
        if length is not None and length <= LIVE_MAX_S:
            pairs[still] = video
            taken.add(video)
    return pairs


def _draft(
    file: Path,
    live_video: Path | None,
    root: Path,
    zone: str | None,
    since: str | None,
    keep: bool,
    tally: dict[str, int],
) -> dict[str, Any] | None:
    shot = exif.read(file)
    at, taken_from = _at(file, shot, ZoneInfo(zone) if zone else UTC, tally)
    if since and at < since:
        return None
    media = _media(file, root, keep)
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "asset_id": media["sha256"],
        "library": LIBRARY,
        "file_name": file.name,
        "media": "video" if file.suffix.lower() in VIDEO_TYPES else "image",
    }
    if shot.lat is not None and shot.lon is not None:
        payload["lat"], payload["lon"] = shot.lat, shot.lon
    if shot.camera:
        payload["camera"] = shot.camera
    if shot.duration_s is not None:
        payload["duration_s"] = shot.duration_s
    payload["live_photo"] = live_video is not None
    payload["provenance"] = _provenance(file.name, shot, live_video is not None)
    payload["content_hash"] = media["sha256"]
    payload["raw_id"] = media["sha256"]
    payload["extra"] = {"taken_from": taken_from, "media": media}
    if live_video is not None:
        payload["extra"]["live_video"] = _media(live_video, root, keep)
    return {
        "at": at,
        "end": None,
        "tz": zone,
        "source": NAME,
        "kind": KIND,
        "tier": TIER,
        "payload": payload,
    }


def _at(file: Path, shot: exif.Shot, zone: tzinfo, tally: dict[str, int]) -> tuple[str, str]:
    """(RFC3339 UTC, what it was taken from), counting in `tally` every way but the best."""
    if shot.taken is not None:
        if shot.taken.tzinfo is not None:
            return _utc(shot.taken), "camera"
        tally[NO_OFFSET] = 1
        return _utc(shot.taken.replace(tzinfo=zone)), "camera_clock"
    named = _named_time(file.name, zone)
    if named is not None:
        tally[AT_FROM_NAME] = 1
        return _utc(named), "file_name"
    tally[AT_FROM_FILE] = 1
    return _utc(datetime.fromtimestamp(int(file.stat().st_mtime), UTC)), "file_time"


def _named_time(name: str, zone: tzinfo) -> datetime | None:
    found = NAMED_TIME.search(name)
    if found is None:
        return None
    hour = int(found["H"])
    if found["half"]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if found["half"].upper() == "PM" else 0)
    try:
        wall = datetime(
            int(found["y"]), int(found["m"]), int(found["d"]), hour, int(found["M"]), int(found["S"])
        )
    except ValueError:
        return None
    return wall.replace(tzinfo=UTC if name.upper().startswith(PIXEL) else zone)


def _utc(instant: datetime) -> str:
    return instant.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _provenance(name: str, shot: exif.Shot, live: bool) -> str:
    if live or (shot.camera and shot.taken is not None and not shot.screenshot):
        return "camera"
    if shot.screenshot or SCREENSHOT_NAMES.match(name):
        return "screenshot"
    if shot.taken is None and MESSENGER_NAMES.match(name):
        return "received"
    return "other"


def _media(file: Path, root: Path, keep: bool) -> dict[str, Any]:
    """The §1.1 reference with where the file is below the folder; its store `path` only when kept."""
    reference = store.reference_path(file, MEDIA_TYPES[file.suffix.lower()])
    if not keep:
        del reference["path"]
    return {"local_path": file.relative_to(root).as_posix(), **reference}
