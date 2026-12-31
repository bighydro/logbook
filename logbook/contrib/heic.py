"""An iPhone's photo (HEIC), made into a JPEG a browser draws. The original is never changed.

An iPhone keeps its photos as HEIC, which Safari draws and Chrome, Edge and Firefox do not. So the page
is given a JPEG of one, made here when it is asked for (`jpeg_of`), at most `LONGEST` pixels on its
longer side, turned the way the phone was held. What makes it (`decoder`), the first this machine has:

- `pillow-heif`, the `openlogbook[photos]` extra, on any platform (`openlogbook[describe]` brings it too);
- `sips`, which is part of macOS, so a Mac needs nothing installed.

With neither there is no JPEG, and the page says how many photos it cannot draw and what to install.

A JPEG made once is kept (`kept_or_made`) in this user's cache folder beside the index, never in the
record: it is no line, no attachment, `verify` never sees it, and deleting the folder costs the time to
make it again. One made from a sealed file (RFC 0029 §7) is never kept, as its plaintext is never on the
disk. Nothing here opens a socket."""

from __future__ import annotations

import contextlib
import functools
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from ..core import sealing

EXTRA = "photos"  # `openlogbook[photos]`
MEDIA_TYPES = ("image/heic", "image/heif")
BRANDS = frozenset({b"heic", b"heix", b"heim", b"heis", b"mif1"})  # a still's `ftyp`; `avif` is another
LONGEST = 2048  # pixels: sharp across a laptop's window, a tenth of the original's bytes
QUALITY = 82
SIPS = Path("/usr/bin/sips")
SIPS_MOST_S = 60
FOLDER = "photos"  # in the cache folder, beside the index
KEPT_BYTES = 1 << 30  # what the kept JPEGs may take together; the oldest go first
_TURNS = threading.BoundedSemaphore(2)  # a phone's 48 megapixels take some 150 MB while they are open
_swept: set[Path] = set()  # the folders this process has measured


def is_heic(head: bytes) -> bool:
    """Whether a file beginning `head` (12 bytes) is a HEIC still."""
    return head[4:8] == b"ftyp" and head[8:12] in BRANDS


@functools.cache
def decoder() -> str | None:
    """What this machine makes a JPEG of a HEIC with, `pillow-heif` or `sips`; None when it has neither."""
    if importlib.util.find_spec("pillow_heif") is not None:
        return "pillow-heif"
    if sys.platform == "darwin" and SIPS.is_file():
        return "sips"
    return None


def jpeg_of(data: bytes) -> bytes | None:
    """The HEIC `data` as a JPEG; None when this machine has no decoder, or it cannot read these bytes."""
    make = {"pillow-heif": with_pillow, "sips": with_sips}.get(decoder() or "")
    if make is None:
        return None
    with _TURNS:
        try:
            made = make(data)
        except Exception:  # a damaged picture raises whatever its decoder does; it is one photo not drawn
            return None
    return made if made.startswith(b"\xff\xd8\xff") else None


def with_pillow(data: bytes) -> bytes:
    """By `pillow-heif`, in memory. It turns the picture as the phone was held; the colours keep their
    profile (an iPhone's are wider than a plain JPEG's), and the position and the camera are left out."""
    import pillow_heif
    from PIL import Image

    pillow_heif.register_heif_opener()
    with Image.open(io.BytesIO(data)) as picture:
        profile = picture.info.get("icc_profile")
        drawn = picture.convert("RGB")
    drawn.thumbnail((LONGEST, LONGEST))
    out = io.BytesIO()
    drawn.save(out, "JPEG", quality=QUALITY, icc_profile=profile, exif=b"")
    return out.getvalue()


def with_sips(data: bytes) -> bytes:
    """By macOS's own `sips`, which reads and writes files: both in a folder only this user can open,
    removed at once."""
    with tempfile.TemporaryDirectory(prefix="logbook-") as folder:
        original, made = Path(folder) / "photo.heic", Path(folder) / "photo.jpg"
        original.write_bytes(data)
        subprocess.run(
            [
                *(str(SIPS), "-s", "format", "jpeg", "-s", "formatOptions", str(QUALITY)),
                *("-Z", str(LONGEST), str(original), "--out", str(made)),
            ],
            check=True,
            capture_output=True,
            timeout=SIPS_MOST_S,
        )
        return made.read_bytes()


def folder_of(owner_id: str) -> Path:
    """`<cache dir>/<owner_id>/photos/`: never inside the record."""
    return sealing.cache_dir(os.environ) / owner_id / FOLDER


def kept_or_made(folder: Path, sha256: str, read: Callable[[], bytes | None]) -> bytes | None:
    """The JPEG of the plain HEIC whose digest is `sha256`: the one kept in `folder`, else made from
    `read()` and kept. A folder that cannot be written keeps nothing, and the photo is drawn all the same."""
    file = folder / f"{sha256}-{LONGEST}.jpg"
    with contextlib.suppress(OSError):
        return file.read_bytes()
    data = read()
    made = None if data is None else jpeg_of(data)
    if made is not None:
        with contextlib.suppress(OSError):
            _keep(file, made)
    return made


def _keep(file: Path, data: bytes) -> None:
    """`data` at `file`, readable by this user alone, moved into place whole."""
    file.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):  # Windows has no modes to speak of; the folder is the user's
        os.chmod(file.parent, 0o700)
    if file.parent not in _swept:
        _swept.add(file.parent)
        sweep(file.parent)
    fd, name = tempfile.mkstemp(dir=file.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(name, file)
    finally:
        Path(name).unlink(missing_ok=True)


def sweep(folder: Path, most: int = KEPT_BYTES) -> None:
    """Remove the oldest kept JPEGs until the rest take at most `most` bytes."""
    found = []
    for file in folder.glob("*.jpg"):
        with contextlib.suppress(OSError):
            st = file.stat()
            found.append((st.st_mtime_ns, st.st_size, file))
    total = sum(size for _at, size, _file in found)
    for _at, size, file in sorted(found):
        if total <= most:
            return
        with contextlib.suppress(OSError):
            file.unlink()
            total -= size
