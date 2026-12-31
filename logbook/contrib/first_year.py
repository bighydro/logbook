"""The first five minutes: `logbook start`, a page that asks where your photos are, reads them, and opens
your typical year (`typical_year`). Everything after the command happens in the browser.

**The pages**, on the server `logbook start` runs and on no other (`Site.start`; plain `serve` has none):

- `/start` the choice: the photos found on this computer (`sources`), each with what is in it and one
  button, and *Another folder*;
- `/start/folder?in=PATH` one folder, its folders as links, and the button that reads it;
- `/start/reading` how far the reading is, a page that asks for itself again until the year is there and
  then goes to it, or says what is missing.

They list folders of this computer, so they answer this machine's own browser alone: never a phone
through Tailscale Serve, which reads the Library's other pages (`phone.here`).

**What is found**, by looking at names, never into a picture: Apple's photo library on a Mac (its own
database says how many photos know their place; closed until macOS is told otherwise, and then the page
says how), Google Photos in an unzipped Takeout under Downloads, and the Pictures folder. A folder the
owner names is read by the reader it needs (`what_is`): the library's, Google's, or a plain folder's.

**The reading** (`Start.begin`) is `logbook add`'s own, handed in by the command (`reader`), on one thread
of its own: the lines are the same lines, so the same photos chosen again write nothing. While it runs the
Library's forms wait (`Site._write_lock`; `serve` answers them with a sentence). *Stop here* keeps what
was read; so does closing the program. No picture is copied, moved or changed, and nothing is sent."""

from __future__ import annotations

import contextlib
import os
import re
import sqlite3
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, quote

from . import doors, typical_year
from .adapters import apple_photos, photo_folder
from .adapters.takeout import photos as takeout_photos

if TYPE_CHECKING:
    from .serve import Response, Site

PATH, FOLDER_PATH, READING_PATH = "/start", "/start/folder", "/start/reading"
READ_PATH, STOP_PATH = "/start/read", "/start/stop"  # the two forms
POSTS = (READ_PATH, STOP_PATH)

APPLE, GOOGLE, PICTURES, FOLDER = "apple", "google", "pictures", "folder"
LIBRARY_SUFFIX = ".photoslibrary"
COUNT_S = 1.5  # how long a page counts pictures before it says `more than`
AGAIN_S = 1  # how often the reading page asks for itself
SETTINGS = "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"  # Full Disk Access

Drafts = Iterable[dict[str, Any]]
#: one input read into the record: the adapter's name, its path, and what every draft passes through
Reader = Callable[[str, Path, Callable[[Drafts], Drafts]], object]


@dataclass(frozen=True)
class Source:
    """Photos that can be read: which reader, where, and what the page says of them."""

    key: str
    title: str
    adapter: str
    paths: tuple[Path, ...]
    about: str = ""
    closed: bool = False  # there, and this program may not open it


# -- what is on this computer ------------------------------------------------------------------------------


def shown(path: Path) -> str:
    """`~/Pictures` for a folder under the home directory, else the path: never the user's name."""
    try:
        return "/".join(("~", *path.relative_to(Path.home()).parts))
    except ValueError:
        return str(path)


def sources(home: Path) -> list[Source]:
    """The photos this computer has where photos usually are, the likeliest first."""
    found: list[Source] = []
    pictures = [p for p in pictures_folders(home) if p.is_dir()]
    for folder in pictures:
        found += [apple(p) for p in _entries(folder) if p.suffix.lower() == LIBRARY_SUFFIX and _has_store(p)]
    takeouts = google_folders(home)
    if takeouts:
        n, more = count(takeouts)
        found.append(Source(GOOGLE, "Google Photos", takeout_photos.NAME, takeouts, _photos(n, more)))
    for folder in pictures:
        n, more = count([folder])
        if n:
            about = f"{_photos(n, more)} in {shown(folder)}"
            found.append(Source(PICTURES, "Your Pictures folder", photo_folder.NAME, (folder,), about))
    return found


def pictures_folders(home: Path) -> list[Path]:
    """Where this system keeps pictures: `Pictures`, OneDrive's on Windows, and the name a Linux desktop
    gives it in the owner's language (`user-dirs.dirs`)."""
    folders = [home / "Pictures", home / "OneDrive" / "Pictures"]
    with contextlib.suppress(OSError):
        said = (home / ".config" / "user-dirs.dirs").read_text(encoding="utf-8")
        if (m := re.search(r'^XDG_PICTURES_DIR="\$HOME/([^"]+)"', said, re.MULTILINE)) is not None:
            folders.append(home / m.group(1))
    return list(dict.fromkeys(folders))


def google_folders(home: Path) -> tuple[Path, ...]:
    """Each unzipped Takeout under Downloads that holds Google Photos (a large export comes in several)."""
    out = []
    for child in _entries(home / "Downloads"):
        if child.is_dir() and child.name.casefold().startswith("takeout"):
            inner = child / "Takeout"
            out += _google_in(inner if inner.is_dir() else child)
    return tuple(out)


def _google_in(root: Path) -> list[Path]:
    """Google Photos in the folder a Takeout unzips to: itself, or under the name another language gives
    it (`Google Fotos`)."""
    if takeout_photos.sniff(root):
        return [root]
    named = (p for p in _entries(root) if p.name.casefold().startswith("google "))
    return [p for p in named if takeout_photos.sniff(p)]


def google_zips(home: Path) -> int:
    return sum(
        p.suffix.casefold() == ".zip" and p.name.casefold().startswith("takeout")
        for p in _entries(home / "Downloads")
    )


def _has_store(library: Path) -> bool:
    """Whether a `.photoslibrary` holds the database read here; one that may not be looked into does."""
    try:
        apple_photos.library_store(library).stat()
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def apple(library: Path) -> Source:
    """Apple's photo library: how many photos, how many know their place, and from when to when, asked of
    its own database; `closed` when macOS does not let this program read it."""
    store = apple_photos.library_store(library)
    source = Source(APPLE, "Apple Photos", apple_photos.NAME, (store,))
    try:
        with store.open("rb") as fh:
            fh.read(16)
    except OSError:
        return Source(**{**source.__dict__, "closed": True})
    about = ""
    with contextlib.suppress(sqlite3.Error, ValueError, OSError), contextlib.closing(_open(store)) as con:
        columns = {str(row[1]) for row in con.execute("PRAGMA table_info(ZASSET)")}
        if columns:
            kept = "WHERE ZTRASHEDSTATE IS NOT 1" if "ZTRASHEDSTATE" in columns else ""
            (n,) = con.execute(f"SELECT COUNT(*) FROM ZASSET {kept}").fetchone()
            about = _photos(int(n))
            if "ZLATITUDE" in columns:
                also = "AND" if kept else "WHERE"
                (placed,) = con.execute(
                    f"SELECT COUNT(*) FROM ZASSET {kept} {also} ZLATITUDE BETWEEN -90 AND 90"
                ).fetchone()
                about += f", {int(placed):,} know where they were taken"
    return Source(**{**source.__dict__, "about": about})


def _open(store: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{store.resolve().as_uri()}?mode=ro&immutable=1", uri=True)


def what_is(path: Path) -> Source:
    """The reader a path the owner chose needs. `ValueError`, in words for the page, when it is not one
    to read: gone, or so wide that it holds every other program's pictures too."""
    if path.suffix.lower() == LIBRARY_SUFFIX and _has_store(path):
        return apple(path)
    if not path.is_dir():
        raise ValueError(f"{shown(path)} is not a folder on this computer.")
    if path == Path.home() or path in Path.home().parents:
        raise ValueError(f"{shown(path)} holds much more than your photos. Choose a folder inside it.")
    for root in (path, path / "Takeout"):
        if found := _google_in(root):
            return Source(GOOGLE, "Google Photos", takeout_photos.NAME, tuple(found))
    return Source(FOLDER, shown(path), photo_folder.NAME, (path,))


def count(folders: Iterable[Path], limit_s: float = COUNT_S) -> tuple[int, bool]:
    """(the photos and videos at or below `folders`, whether time ran out before the last one)."""
    n, until = 0, time.monotonic() + limit_s
    for folder in folders:
        for looked, file in enumerate(photo_folder._files(folder)):
            n += photo_folder.is_media(file)
            if looked % 500 == 499 and time.monotonic() > until:
                return n, True
    return n, False


def _photos(n: int, more: bool = False) -> str:
    return f"{'more than ' if more else ''}{n:,} photo{'' if n == 1 else 's'} and videos"


def _entries(folder: Path) -> list[Path]:
    """What a folder holds, by name; nothing for one that is not there or may not be opened."""
    try:
        return sorted(folder.iterdir(), key=lambda p: p.name.casefold())
    except OSError:
        return []


# -- the reading -------------------------------------------------------------------------------------------


COUNTING, READING, FINDING, DONE, FAILED = "counting", "reading", "finding", "done", "failed"


@dataclass
class State:
    """How far the reading is. Written by its thread, read by the pages."""

    phase: str
    title: str = ""
    total: int = 0
    read: int = 0
    placed: int = 0
    first_year: str = ""  # of the photos that know their place
    stopped: bool = False
    said: str = ""  # why it failed, or what is missing, in words


class Start:
    """The first-run pages of one server, and the one reading they start."""

    def __init__(self, site: Site, reader: Reader) -> None:
        self.site = site
        self.reader = reader
        self.state: State | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @staticmethod
    def answers(path: str) -> bool:
        """Whether `path` is one of the first-run pages."""
        return path == PATH or path.startswith(f"{PATH}/")

    @staticmethod
    def takes(path: str) -> bool:
        """Whether `path` takes one of their forms."""
        return path in POSTS

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def begin(self, source: Source) -> None:
        """Read `source` on a thread of its own; nothing when a reading runs already."""
        with self._lock:
            if self.running:
                return
            self._stop.clear()
            self.state = State(COUNTING, source.title)
            self._thread = threading.Thread(target=self._run, args=(source, self.state), daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """No photo more: what was read is written, then the year is looked for in it."""
        self._stop.set()

    def close(self, timeout: float | None = None) -> None:
        """The program ends: stop, and wait until the last lines are whole."""
        self.stop()
        if self._thread is not None and self.state is not None and self.state.phase == READING:
            self._thread.join(timeout)

    def _run(self, source: Source, state: State) -> None:
        try:
            state.total = _total(source)
            state.phase = READING
            with self.site._write_lock:  # one writer in this process at a time (`Site._write`)
                for path in source.paths:
                    if not self._stop.is_set():
                        self.reader(source.adapter, path, lambda drafts: self._watched(drafts, state))
            state.phase, state.stopped = FINDING, self._stop.is_set()
            data = typical_year.data(self.site)
            state.said = typical_year.missing(data) if len(data["years"]) < data["needs"] else ""
            state.phase = DONE
        except SystemExit:  # the reader said why on the terminal
            state.said = "These photos could not be read. The Terminal window says why."
            state.phase = FAILED
        except Exception as e:  # said on the page, never a page that waits for a thread that is gone
            print(f"start: {source.adapter}: {type(e).__name__}: {e}", file=sys.stderr)
            state.said = f"These photos could not be read: {e}"
            state.phase = FAILED

    def _watched(self, drafts: Drafts, state: State) -> Iterator[dict[str, Any]]:
        for draft in drafts:
            if self._stop.is_set():
                return
            state.read += 1
            if "lat" in draft["payload"]:
                state.placed += 1
                year = str(draft["at"])[:4]
                state.first_year = min(state.first_year or year, year)
            yield draft

    # -- the requests ----------------------------------------------------------------------------------

    def get(self, path: str, query: str) -> Response:
        """The page at `path`; the caller has made sure that this machine asks."""
        from .serve import Response

        if path == READING_PATH:
            if self.state is None:
                return Response(303, b"", location=PATH)
            if self.state.phase == DONE and not self.state.said:
                return Response(303, b"", location=typical_year.PATH)
            return self._answer("Your photos", self._reading(self.state), again=self.running)
        if path == PATH and self.running:
            return Response(303, b"", location=READING_PATH)
        if path == PATH:
            return self._answer("See your typical year", self._choice(Path.home()))
        if path == FOLDER_PATH:
            asked = parse_qs(query).get("in", [""])[-1]
            return self._answer("Choose a folder", self._folder(Path(asked) if asked else Path.home()))
        return self._answer("Not here", f'<h1>Not here</h1>\n<p><a href="{PATH}">Start</a></p>\n', status=404)

    def post(self, path: str, form: Mapping[str, str]) -> Response:
        """The two forms; `Site._write` has made sure that this machine's own page sent them."""
        from .serve import Response

        if path == STOP_PATH:
            self.stop()
            return Response(303, b"", location=READING_PATH)
        try:
            source = self._chosen(form)
        except ValueError as e:
            body = (
                f'<h1>Not that one</h1>\n<p>{escape(str(e))}</p>\n<p><a href="{PATH}">Choose again</a></p>\n'
            )
            return self._answer("Not that one", body, status=400)
        self.begin(source)
        return Response(303, b"", location=READING_PATH)

    def _chosen(self, form: Mapping[str, str]) -> Source:
        path = Path(form.get("path", ""))
        if not form.get("path") or not path.is_absolute():
            raise ValueError("No folder was named.")
        for source in sources(Path.home()):  # one of the page's own: a Takeout in several parts is read whole
            if path == source.paths[0]:
                break
        else:
            source = what_is(path)
        if source.closed:
            raise ValueError("macOS keeps Apple Photos closed to this program until you allow it.")
        return source

    # -- the pages -------------------------------------------------------------------------------------

    def _answer(self, title: str, body: str, status: int = 200, again: bool = False) -> Response:
        from .serve import Response

        refresh = f'<meta http-equiv="refresh" content="{AGAIN_S}">\n' if again else ""
        html = (
            '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"{refresh}<title>{escape(title)} · Logbook</title>\n<style>{doors.style()}{STYLE}</style>\n"
            f'</head>\n<body>\n<main class="door start">\n<p class="wordmark">Logbook</p>\n{body}</main>\n'
            '<footer class="door">Your pictures are only read, never moved, copied or changed. Nothing leaves'
            f" this computer. What is read goes into {escape(shown(self.site.lb.root))}.</footer>\n"
            "</body>\n</html>\n"
        )
        return Response(status, html.encode("utf-8"), csp=doors.CSP)

    def _choice(self, home: Path) -> str:
        found = sources(home)
        out = [
            "<h1>See your typical year</h1>\n"
            '<p class="lead">From the photos you already have. A photo your phone took usually knows'
            " when and where it was. Choose them, wait a moment, and see what your years share.</p>\n"
        ]
        if found:
            out.append("<h2>On this computer</h2>\n")
            out += [_closed(s) if s.closed else _card(s.title, s.about, s.paths[0]) for s in found]
        else:
            out.append(
                '<p class="none">No photos where photos usually are. Choose the folder they are in, or'
                " bring some here first.</p>\n"
            )
        if zips := google_zips(home):
            out.append(
                f'<p class="note">Your Downloads hold {zips} zip file{"" if zips == 1 else "s"} from Google.'
                f" Double-click {'it' if zips == 1 else 'each'} to unzip, then"
                f' <a href="{PATH}">look again</a>.</p>\n'
            )
        out.append(
            f'<p><a class="other" href="{FOLDER_PATH}">{"Another folder" if found else "Choose a folder"}</a>'
            "</p>\n"
        )
        out.append(HELP)
        return "".join(out)

    def _folder(self, folder: Path) -> str:
        try:
            folder = folder.expanduser().resolve()
            inside = sorted(folder.iterdir(), key=lambda p: p.name.casefold())
        except OSError as e:
            why = (
                "This computer does not let Logbook open it."
                if isinstance(e, PermissionError)
                else "It is not there."
            )
            return (
                f"<h1>Choose a folder</h1>\n<p>{escape(shown(folder))}: {why}</p>\n"
                f'<p><a href="{FOLDER_PATH}">Your own folders</a></p>\n'
            )
        out = [
            f'<p><a href="{PATH}">← Start</a></p>\n<h1>Choose a folder</h1>\n'
            f'<p class="trail">{_trail(folder)}</p>\n'
        ]
        try:
            source = what_is(folder)
        except ValueError:
            source = None  # the home folder and above: a place to go on from, never to read
        if source is not None:
            n, more = count([folder])
            if n:
                out.append(_card(folder.name, f"{_photos(n, more)}, here and in the folders inside", folder))
            else:
                out.append('<p class="none">No photos here, or in the folders inside.</p>\n')
        rows = [p for p in inside if not p.name.startswith(".") and _is_dir(p)]
        libraries = [p for p in rows if p.suffix.lower() == LIBRARY_SUFFIX and _has_store(p)]
        for library in libraries:
            s = apple(library)
            out.append(_closed(s) if s.closed else _card(s.title, s.about, library))
        links = [(p.name, p) for p in rows if p.suffix.lower() not in photo_folder.BUNDLES]
        if folder == Path.home():
            links += [(shown(p), p) for p in drives()]
        if links:
            out.append('<ul class="folders">\n')
            out += [f'<li><a href="{_in(p)}">{escape(name)}</a></li>\n' for name, p in links]
            out.append("</ul>\n")
        return "".join(out)

    def _reading(self, s: State) -> str:
        if s.phase in (DONE, FAILED):
            return self._not_yet(s)
        if s.phase == FINDING:
            return "<h1>Finding your year</h1>\n<progress></progress>\n" + _so_far(s)
        if s.phase == COUNTING or not s.read:
            return "<h1>Looking at your photos</h1>\n<progress></progress>\n<p>One moment.</p>\n"
        total = max(s.total, s.read)
        stop = (
            '<p class="fact">Stopping.</p>\n'
            if self._stop.is_set()
            else f'<form method="post" action="{STOP_PATH}"><button class="quiet">Stop here, and see what'
            " there is</button></form>\n"
        )
        return (
            f'<h1>Reading your photos</h1>\n<progress max="{total}" value="{s.read}">'
            f"{s.read:,} of {total:,}</progress>\n{_so_far(s, total)}{stop}"
        )

    def _not_yet(self, s: State) -> str:
        """The reading ended and there is no year to show: what was read, and what would help."""
        failed = s.phase == FAILED
        out = [f"<h1>{'That did not work' if failed else 'Not a year yet'}</h1>\n"]
        if s.read:
            out.append(_so_far(s))
        out.append(f'<p class="lead">{escape(s.said)}</p>\n')
        if not failed and s.placed < s.read / 2:
            out.append(
                "<p>Most of these photos do not know where they were taken. A picture sent by WhatsApp, or"
                " saved from a website, loses its place; the original on the phone that took it has it.</p>\n"
            )
        out.append(
            f'<p><a class="other" href="{PATH}">{"Choose again" if failed else "Add more photos"}</a></p>\n'
        )
        if s.read and not failed:
            out.append(f'<p><a href="{typical_year.PATH}">See what there is so far</a></p>\n')
        return "".join(out)


def _total(source: Source) -> int:
    """How many photos the reading will meet, for its bar."""
    if source.key != APPLE:
        return count(source.paths, limit_s=60.0)[0]
    with contextlib.suppress(sqlite3.Error, OSError), contextlib.closing(_open(source.paths[0])) as con:
        return int(con.execute("SELECT COUNT(*) FROM ZASSET").fetchone()[0])
    return 0


def drives() -> list[Path]:
    """Where other disks and memory cards appear, and the drives of a Windows machine."""
    if sys.platform == "win32":
        return [Path(d) for d in os.listdrives()]
    user = Path.home().name
    parents = (Path("/Volumes"), Path("/media") / user, Path("/run/media") / user, Path("/mnt"))
    return [p for parent in parents for p in _entries(parent) if _is_dir(p)]


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _in(folder: Path) -> str:
    return escape(f"{FOLDER_PATH}?in={quote(str(folder), safe='')}")


def _trail(folder: Path) -> str:
    """The way to `folder`, each step a link: from the home folder when it is below it."""
    home = Path.home()
    below = folder == home or home in folder.parents
    steps = [p for p in (*reversed(folder.parents), folder) if not below or p == home or home in p.parents]
    names = ["Your folders" if p == home else p.name or str(p) for p in steps]
    out = [f'<a href="{_in(p)}">{escape(n)}</a>' for p, n in zip(steps[:-1], names[:-1], strict=True)]
    return " / ".join([*out, f"<b>{escape(names[-1])}</b>"])


def _card(title: str, about: str, path: Path) -> str:
    return (
        f'<form class="source" method="post" action="{READ_PATH}"><div><h3>{escape(title)}</h3>\n'
        f'<p>{escape(about)}</p></div>\n<input type="hidden" name="path" value="{escape(str(path))}">'
        f'<button aria-label="Use {escape(title)}">Use these</button></form>\n'
    )


def _closed(source: Source) -> str:
    """Apple's library when macOS keeps it closed: how to open it, in the words of the settings."""
    return (
        f'<div class="source closed"><div><h3>{escape(source.title)}</h3>\n'
        "<p>Your photos are here, and macOS asks you first. Open"
        f' <a href="{SETTINGS}">System Settings, Privacy &amp; Security, Full Disk Access</a> and switch on'
        " Terminal. Then quit Terminal, open it again and type <code>logbook start</code>.</p></div></div>\n"
    )


def _so_far(s: State, total: int | None = None) -> str:
    of = f" of {total:,}" if total else ""
    since = f", back to {s.first_year}" if s.first_year else ""
    return f'<p class="far">{s.read:,}{of} read. {s.placed:,} know where they were taken{since}.</p>\n'


HELP = """<details><summary>My photos are somewhere else</summary>
<dl>
<dt>On an iPhone, with a Mac</dt><dd>Open the Photos app on the Mac and turn on iCloud Photos in its
settings, as on the phone. Once your photos are listed there, come back here. They need not be
downloaded.</dd>
<dt>In Google Photos</dt><dd>At <b>takeout.google.com</b>, choose only Google Photos. Google sends a link;
it can take hours, or days. Download, unzip, and come back here.</dd>
<dt>On a phone, a card or a disk</dt><dd>Copy them into a folder on this computer, or plug it in and choose it
under <i>Another folder</i>.</dd>
</dl></details>
"""

STYLE = """
.start{padding-top:3rem}
.start .wordmark{font:1.6rem/1 var(--serif);margin:0 0 3rem}
.start h1{font:400 clamp(40px,9vw,64px)/1.05 var(--serif);margin:0 0 1rem;letter-spacing:-.01em;
overflow-wrap:anywhere}
.start h2{font:500 1rem var(--sans);margin:2.2rem 0 .8rem;color:var(--pencil)}
.start h3{font:400 1.6rem/1.2 var(--serif);margin:0 0 .2rem;overflow-wrap:anywhere}
.start .lead{font-size:1.15rem;max-width:34rem}
.start .source{display:flex;flex-wrap:wrap;gap:1rem;align-items:center;justify-content:space-between;
background:var(--surface);border:1px solid var(--line);border-radius:20px;
padding:1.2rem 1.4rem;margin:0 0 .8rem}
.start .source>div{flex:1 1 14rem;min-width:0}
.start .source p{margin:0;color:var(--pencil)}
.start .source.closed p{color:var(--ink)}
.start button,.start a.other{display:inline-flex;align-items:center;justify-content:center;min-height:48px;
padding:0 1.4rem;border-radius:24px;font:500 1rem var(--sans);cursor:pointer;text-decoration:none}
.start button{background:var(--ink);color:var(--paper);border:0}
.start button.quiet,.start a.other{background:transparent;color:var(--ink);
border:1px solid var(--pencil-rule)}
.start progress{display:block;width:100%;height:12px;margin:1.8rem 0 1rem;accent-color:var(--signal)}
.start .far{font-size:1.15rem;font-variant-numeric:tabular-nums}
.start form:not(.source){margin:1.6rem 0}
.start .trail{color:var(--pencil);overflow-wrap:anywhere}
.start .trail b{color:var(--ink);font-weight:500}
.start .trail a,.start p>a:not(.other){display:inline-flex;align-items:center;min-height:44px}
.start ul.folders{list-style:none;margin:1.4rem 0;padding:0;border-top:1px solid var(--line)}
.start ul.folders a{display:flex;align-items:center;min-height:48px;border-bottom:1px solid var(--line);
text-decoration:none;overflow-wrap:anywhere}
.start ul.folders a:hover{background:var(--tint)}
.start details{margin:2rem 0 0}
.start summary{min-height:44px;display:flex;align-items:center;cursor:pointer;color:var(--pencil);
text-decoration:underline;text-underline-offset:.2em}
.start dt{font-weight:500;margin-top:.8rem}.start dd{margin:0;color:var(--pencil);max-width:36rem}
"""
