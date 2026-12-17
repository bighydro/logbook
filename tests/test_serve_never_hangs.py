"""The Library never hangs and never breaks (phase 6 of the Library's rebuild): a page read longer than
the limit is stopped and said so in one sentence, and built in the background when the server
builds; at most `RENDERS` pages are read at once, however many are asked for together; a browser that
leaves stops its reading and is sent nothing, with no traceback in the log; a page the build holds is
answered at once while others are read; an idle connection is closed. Over HTTP, on 127.0.0.1, on the
Oslo persona's fortnight (`persona.py`), who does not exist."""

from __future__ import annotations

import contextlib
import http.client
import io
import socket
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
import test_library_walk as walk
from persona import persona_record
from timing import within

from logbook.contrib import library_build, serve
from logbook.core import cancel
from logbook.core.store import Logbook

JUNE = datetime(2026, 6, 21, 10, 0, tzinfo=UTC)
LOOPBACK = "127.0.0.1"
SLOW = "/life"  # the page made slow here: it reads a line at a time, for ever, until it is stopped (`/days`
# until 1.1, which now leads to Life, RFC 0047 §9)


class Slow:
    """`Site._page` for `SLOW`: reads as a reader reads, a check a line, until it is stopped; how many
    are reading now, the most at once, and how many were stopped."""

    def __init__(self, page: Any):
        self.page = page
        self.lock = threading.Lock()
        self.now = self.most = self.stopped = self.started = 0

    def __call__(self, site: serve.Site, path: str, params: dict[str, str]) -> str:
        if path != SLOW:
            return str(self.page(site, path, params))
        with self.lock:
            self.now += 1
            self.started += 1
            self.most = max(self.most, self.now)
        try:
            while True:
                cancel.check()
                time.sleep(0.02)
        except cancel.Cancelled:
            with self.lock:
                self.stopped += 1
            raise
        finally:
            with self.lock:
                self.now -= 1


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    return persona_record(tmp_path, monkeypatch)


@pytest.fixture
def slow(monkeypatch: pytest.MonkeyPatch) -> Slow:
    found = Slow(serve.Site._page)

    def page(site: serve.Site, path: str, params: dict[str, str]) -> str:
        return found(site, path, params)

    monkeypatch.setattr(serve.Site, "_page", page)
    return found


@pytest.fixture
def stderr(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    """What the server logs (`BaseHTTPRequestHandler.log_message` writes to stderr)."""
    out = io.StringIO()
    monkeypatch.setattr("sys.stderr", out)
    return out


def _start(server: serve.Server) -> Iterator[int]:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield int(server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def port(lb: Logbook, slow: Slow) -> Iterator[int]:
    yield from _start(serve.Server(0, serve.Site(lb, now=lambda: JUNE), limit_s=1.0))


def _get(port: int, path: str, timeout: float = within(30)) -> tuple[int, bytes, float]:
    conn = http.client.HTTPConnection(LOOPBACK, port, timeout=timeout)
    began = time.monotonic()
    conn.request("GET", path)
    answer = conn.getresponse()
    body = answer.read()
    conn.close()
    return answer.status, body, time.monotonic() - began


def _asking(port: int, path: str) -> threading.Thread:
    """A browser asking for `path` in the background, until it is answered or the server closes."""

    def ask() -> None:
        with contextlib.suppress(OSError, http.client.HTTPException):
            _get(port, path)

    thread = threading.Thread(target=ask, daemon=True)
    thread.start()
    return thread


def _until(condition: Any, seconds: float = within(10)) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return bool(condition())


def test_check_outside_a_scope_does_nothing_and_a_stop_is_never_swallowed() -> None:
    cancel.check()
    token = cancel.Token()
    with cancel.scope(token):
        cancel.check()
        token.cancel("over the limit")
        with pytest.raises(cancel.Cancelled, match="over the limit"):
            try:
                cancel.check()
            except Exception:  # a reader's own broad catch: the stop passes through it
                pytest.fail("a stop was caught as an error")
    cancel.check()


def test_a_page_over_the_limit_is_stopped_and_says_so(port: int, slow: Slow) -> None:
    status, body, took = _get(port, SLOW)
    page = body.decode("utf-8")
    assert status == 503 and "Still reading" in page and "1 s" in page
    assert "spinner" not in page and "<script" not in page
    # the reading never ends of itself, so an answer is a limit's; well under the default limit
    # (`LIMIT_S`, 15 s), never scaled past it, so the one that stopped it was this server's own second
    assert took < serve.LIMIT_S / 2, "answered at the limit, not when the reading ends"
    assert _until(lambda: slow.stopped == 1), "the reading was stopped, not left running"


def test_other_pages_answer_while_one_is_read(lb: Logbook, slow: Slow) -> None:
    """The slow page is still being read when the Day answers: its limit is longer than the test, and
    its browser leaves only once the Day is in, so the reading the Day was answered beside is never
    one the limit already stopped, however slow the machine."""
    server = serve.Server(0, serve.Site(lb, now=lambda: JUNE), limit_s=within(60))
    for port in _start(server):
        with socket.create_connection((LOOPBACK, port), timeout=within(5)) as reading:
            reading.sendall(f"GET {SLOW} HTTP/1.1\r\nHost: {LOOPBACK}:{port}\r\n\r\n".encode())
            assert _until(lambda: slow.now == 1)
            status, _body, took = _get(port, "/day/2026-06-17")
            assert status == 200 and took < within(5)
            assert slow.now == 1 and slow.stopped == 0, "answered while the slow page was still read"
        assert _until(lambda: slow.stopped == 1), "the slow page's browser left: its reading stopped"


def test_a_whole_menu_at_once_reads_at_most_renders_pages_at_once(port: int, slow: Slow) -> None:
    asked = [_asking(port, SLOW) for _ in range(8)]
    for t in asked:
        t.join(within(30))
    assert slow.most <= serve.RENDERS, slow.most
    assert slow.started <= 8 and _until(lambda: slow.now == 0)


def test_a_browser_that_leaves_stops_its_reading_and_logs_no_traceback(
    lb: Logbook, slow: Slow, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The limit is longer than the test, so the reading is stopped by the browser's leaving and
    nothing else; the log is read once the connection's handler has finished, not after a pause."""
    handled = threading.Semaphore(0)
    real = serve.Server.process_request_thread

    def process_request_thread(self: serve.Server, *args: Any) -> None:
        try:
            real(self, *args)
        finally:
            handled.release()

    monkeypatch.setattr(serve.Server, "process_request_thread", process_request_thread)
    for port in _start(serve.Server(0, serve.Site(lb, now=lambda: JUNE), limit_s=within(60))):
        with socket.create_connection((LOOPBACK, port), timeout=within(5)) as conn:
            conn.sendall(f"GET {SLOW} HTTP/1.1\r\nHost: {LOOPBACK}:{port}\r\n\r\n".encode())
            assert _until(lambda: slow.now == 1)
        assert _until(lambda: slow.stopped == 1), "stopped when the browser left, before the limit"
        assert handled.acquire(timeout=within(5)), "the connection's handler finished"
    logged = stderr.getvalue()
    assert "Traceback" not in logged and "BrokenPipe" not in logged and "ConnectionReset" not in logged


def test_closing_the_server_stops_its_readings_and_logs_nothing_after(
    lb: Logbook, slow: Slow, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A server closed while a page is read stops that reading at once, not at the limit, and its
    request leaves without an answer: no line is logged after the close, so nothing a closed server
    did lands in whatever stderr comes next (a later test's, or the next run of a service)."""
    handled = threading.Semaphore(0)
    real = serve.Server.process_request_thread

    def process_request_thread(self: serve.Server, *args: Any) -> None:
        try:
            real(self, *args)
        finally:
            handled.release()

    monkeypatch.setattr(serve.Server, "process_request_thread", process_request_thread)
    server = serve.Server(0, serve.Site(lb, now=lambda: JUNE), limit_s=within(60))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    browser = _asking(int(server.server_address[1]), SLOW)
    assert _until(lambda: slow.now == 1)
    logged = stderr.getvalue()
    began = time.monotonic()
    server.shutdown()
    server.server_close()
    assert _until(lambda: slow.stopped == 1, within(5)), "the reading stopped when the server closed"
    assert handled.acquire(timeout=within(5)), "the request's handler finished, long before the limit"
    assert time.monotonic() - began < within(5)
    browser.join(within(5))
    assert not browser.is_alive()
    assert stderr.getvalue() == logged, "nothing logged after the close"


def test_a_broken_pipe_is_the_browser_leaving_never_an_error() -> None:
    handler = serve.Handler.__new__(serve.Handler)
    handler.request_version = "HTTP/1.1"
    handler.requestline = "GET / HTTP/1.1"
    handler.command = "GET"
    handler.close_connection = False
    handler.client_address = (LOOPBACK, 1)

    class Gone(io.RawIOBase):
        def writable(self) -> bool:
            return True

        def write(self, b: Any) -> int:
            raise BrokenPipeError(32, "Broken pipe")

    handler.wfile = Gone()  # type: ignore[assignment]
    handler.log_request = lambda *_a, **_k: None  # type: ignore[method-assign]
    handler._send(serve.Response(200, b"<p>x</p>"), body=True)
    assert handler.close_connection is True


def test_a_page_the_build_holds_answers_at_once_while_the_pool_is_full(lb: Logbook, slow: Slow) -> None:
    library = library_build.Library(lb, now=lambda: JUNE)
    library_build.build(lb, serve.Site(lb, now=lambda: JUNE), library, only=["/people"])
    server = serve.Server(0, serve.Site(lb, now=lambda: JUNE, library=library), limit_s=within(20))
    for port in _start(server):
        for _ in range(serve.RENDERS + 1):
            _asking(port, SLOW)
        assert _until(lambda: slow.now == serve.RENDERS)
        status, body, took = _get(port, "/people")
        assert status == 200 and b"built 12:00" in body and took < within(2)  # a tenth of the limit


def test_over_the_limit_with_a_build_the_page_is_built_in_the_background(lb: Logbook, slow: Slow) -> None:
    library = library_build.Library(lb, now=lambda: JUNE)
    site = serve.Site(lb, now=lambda: JUNE, library=library)
    server = serve.Server(0, site, limit_s=1.0)
    asked: list[str] = []

    class Builder:
        def ask(self, target: str) -> None:
            asked.append(target)

        def stop(self) -> None:
            pass

    server.rebuilder = Builder()  # type: ignore[assignment]
    for port in _start(server):
        status, body, _took = _get(port, SLOW + "?from=2026-06-10&to=2026-06-12")
        assert status == 503 and b"being built now, in the background" in body
    assert asked == [SLOW + "?from=2026-06-10&to=2026-06-12"]


def test_an_idle_connection_is_closed(lb: Logbook, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(serve.Handler, "timeout", 0.5)
    for port in _start(serve.Server(0, serve.Site(lb, now=lambda: JUNE))):
        with socket.create_connection((LOOPBACK, port), timeout=within(5)) as conn:
            began = time.monotonic()
            assert conn.recv(1) == b"", "closed by the server, not left waiting"
            assert time.monotonic() - began < within(4)


def test_today_and_the_days_are_read_in_a_slot_of_their_own(lb: Logbook, slow: Slow) -> None:
    """The heavy doors fill the pool (and one more waits its turn): Today, `/today` and a Day are still
    answered at once, in their own slot, never behind them past the limit (session 05: on a record of
    millions of lines the Days waited behind Life, People and Places and were stopped at 15 s)."""
    server = serve.Server(0, serve.Site(lb, now=lambda: JUNE), limit_s=within(60))
    for port in _start(server):
        for _ in range(serve.RENDERS + 1):
            _asking(port, SLOW)
        assert _until(lambda: slow.now == serve.RENDERS)
        for path in ("/day/2026-06-17", "/", "/today"):
            status, _body, took = _get(port, path)
            assert status in (200, 302) and took < within(5), (path, status, took)
        assert slow.now == serve.RENDERS, "the doors were still being read"


def test_which_pages_have_a_slot_of_their_own() -> None:
    assert serve.own_slot("/") and serve.own_slot("/today") and serve.own_slot("/day/2026-06-17")
    for path in ("/life", "/people", "/places", "/day/2026-06-17/reflect", "/days", "/ask", "/gear"):
        assert not serve.own_slot(path), path


# -- a closing server answers nothing and writes nothing after the close -----------------------------
# The owner's rule: "a closing serve answers nothing after the close and writes nothing; no request is
# left waiting". Each test holds a request at one step with an event, closes the server there, then
# lets it go on: the close lands between two lines of the handler every time, never by timing.

DAY = "/day/2026-06-17"  # a Day of the fortnight, read in the pool (`own_slot`)


def _handlers(monkeypatch: pytest.MonkeyPatch) -> threading.Semaphore:
    """Released once for every connection whose handler has finished."""
    handled = threading.Semaphore(0)
    real = serve.Server.process_request_thread

    def process_request_thread(self: serve.Server, *args: Any) -> None:
        try:
            real(self, *args)
        finally:
            handled.release()

    monkeypatch.setattr(serve.Server, "process_request_thread", process_request_thread)
    return handled


def _serving(lb: Logbook) -> serve.Server:
    """A server over the persona's record whose limit is never what ends a request here."""
    server = serve.Server(0, serve.Site(lb, now=lambda: JUNE), limit_s=within(60))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _close(server: serve.Server) -> None:
    server.shutdown()
    server.server_close()


def _held(
    monkeypatch: pytest.MonkeyPatch, owner: Any, name: str, then: Any = None
) -> tuple[threading.Event, threading.Event]:
    """`owner.name` held at its first line until `go` is set (`entered` says it got there); then the
    real one runs, or `then`, when given, answers in its place."""
    entered, go = threading.Event(), threading.Event()
    real = getattr(owner, name)

    def held(*args: Any, **kwargs: Any) -> Any:
        entered.set()
        go.wait(within(10))
        return then(*args, **kwargs) if then is not None else real(*args, **kwargs)

    monkeypatch.setattr(owner, name, held)
    return entered, go


def _received(sock: socket.socket) -> bytes:
    """Every byte the server sent on `sock` until it closed it (or reset it, or stopped sending)."""
    got = b""
    try:
        while chunk := sock.recv(65536):
            got += chunk
    except (ConnectionResetError, ConnectionAbortedError, TimeoutError):
        pass
    return got


def _get_line(port: int, path: str) -> bytes:
    return f"GET {path} HTTP/1.1\r\nHost: {LOOPBACK}:{port}\r\nConnection: close\r\n\r\n".encode()


@pytest.mark.parametrize("door", ["moved", "quick"])
def test_an_answer_that_reads_nothing_is_not_sent_once_the_server_closed(
    lb: Logbook, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    """`Site.moved` (an old address's door) and `Site.quick` (a built page) answer on the request's
    own thread, without a reading: a server that closes while either is found sends nothing, and logs
    nothing."""
    answers = {
        "moved": lambda *_a, **_k: serve.Response(301, b"", location="/life"),
        "quick": lambda *_a, **_k: serve.Response(200, b"<p>built</p>"),
    }
    entered, go = _held(monkeypatch, serve.Site, door, then=answers[door])
    handled = _handlers(monkeypatch)
    server = _serving(lb)
    port = int(server.server_address[1])
    with socket.create_connection((LOOPBACK, port), timeout=within(5)) as sock:
        sock.sendall(_get_line(port, "/days" if door == "moved" else "/people"))
        assert entered.wait(within(5)), f"the request reached Site.{door}"
        logged = stderr.getvalue()
        _close(server)
        go.set()
        got = _received(sock)
        assert handled.acquire(timeout=within(5)), "the request's handler finished"
    assert got == b"", f"answered after the close: {got[:80]!r}"
    assert stderr.getvalue() == logged, "nothing logged after the close"


@pytest.mark.parametrize("at", ["finished", "send_response"])
def test_a_reading_that_ends_as_the_server_closes_is_not_answered(
    lb: Logbook, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch, at: str
) -> None:
    """A page read to its end, the close coming after the reading's last look at `closing`: at the
    reading's end (`Server.finished`), or at the very first line of the answer (`send_response`). The
    page is never sent and its access line never written."""
    owner = serve.Server if at == "finished" else serve.Handler
    entered, go = _held(monkeypatch, owner, at)
    handled = _handlers(monkeypatch)
    server = _serving(lb)
    port = int(server.server_address[1])
    with socket.create_connection((LOOPBACK, port), timeout=within(5)) as sock:
        sock.sendall(_get_line(port, DAY))
        assert entered.wait(within(10)), f"the Day was read and reached {at}"
        logged = stderr.getvalue()
        _close(server)
        go.set()
        got = _received(sock)
        assert handled.acquire(timeout=within(5)), "the request's handler finished"
    assert got == b"", f"answered after the close: {got[:80]!r}"
    assert stderr.getvalue() == logged, "nothing logged after the close"


def _star(port: int) -> tuple[str, bytes]:
    """The Day's Star form as its page posts it: a body the Library acts on, a line written."""
    connection = http.client.HTTPConnection(LOOPBACK, port, timeout=within(30))
    try:
        connection.request("GET", f"/day/{walk.WEDNESDAY}", headers={"Host": f"{LOOPBACK}:{port}"})
        reply = connection.getresponse()
        page = reply.read().decode("utf-8")
    finally:
        connection.close()
    assert reply.status == 200
    star = walk._forms(page, "star")[0]
    return star.action, urlencode({**star.fields, "act": "star"}).encode("utf-8")


def _post(port: int, path: str, body: bytes, *extra: str) -> bytes:
    headers = [
        f"Host: {LOOPBACK}:{port}",
        f"Origin: http://{LOOPBACK}:{port}",
        "Content-Type: application/x-www-form-urlencoded",
        f"Content-Length: {len(body)}",
        "Connection: close",
        *extra,
    ]
    return f"POST {path} HTTP/1.1\r\n{''.join(h + chr(13) + chr(10) for h in headers)}\r\n".encode() + body


def test_a_form_that_arrives_as_the_server_closes_writes_nothing(
    lb: Logbook, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Star posted to a server that closes before the form is read: refused before its body is read
    or anything written (`Site.write` is never called, the record's head stays where it was), with no
    answer and no line in the log."""
    writes: list[str] = []
    real_write = serve.Site.write

    def write(self: serve.Site, path: str, *args: Any, **kwargs: Any) -> serve.Response:
        writes.append(path)
        return real_write(self, path, *args, **kwargs)

    monkeypatch.setattr(serve.Site, "write", write)
    handled = _handlers(monkeypatch)
    server = _serving(lb)
    port = int(server.server_address[1])
    path, body = _star(port)
    assert handled.acquire(timeout=within(5)), "the Day's GET finished"
    real_gate = serve.Site.gate
    entered, go = threading.Event(), threading.Event()

    def gate(self: serve.Site, asked: Any, port: int, post: bool = False) -> serve.Response | None:
        if post:  # the POST held at its first look, before its body is read
            entered.set()
            go.wait(within(10))
        return real_gate(self, asked, port, post=post)

    monkeypatch.setattr(serve.Site, "gate", gate)
    head = str(lb.meta["head"])
    with socket.create_connection((LOOPBACK, port), timeout=within(5)) as sock:
        sock.sendall(_post(port, path, body))
        assert entered.wait(within(5)), "the form reached the gate"
        logged = stderr.getvalue()
        _close(server)
        go.set()
        got = _received(sock)
        assert handled.acquire(timeout=within(5)), "the form's handler finished"
    assert writes == [], "Site.write was reached after the close"
    assert str(lb.meta["head"]) == head, "a line was written after the close"
    assert got == b"", f"answered after the close: {got[:80]!r}"
    assert stderr.getvalue() == logged, "nothing logged after the close"


def test_a_form_written_as_the_server_closes_is_done_before_the_close_ends_and_is_not_answered(
    lb: Logbook, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Star already being written when the close comes is let finish, never cut halfway, and
    `server_close` returns only once it has: nothing is written after the close. Its answer is never
    sent, nor logged."""
    handled = _handlers(monkeypatch)
    server = _serving(lb)
    port = int(server.server_address[1])
    path, body = _star(port)
    assert handled.acquire(timeout=within(5)), "the Day's GET finished"
    written = threading.Event()
    real_write = serve.Site.write

    def write(*args: Any, **kwargs: Any) -> serve.Response:
        try:
            return real_write(*args, **kwargs)
        finally:
            written.set()

    entered, go = _held(monkeypatch, serve.Site, "write", then=write)
    head = str(lb.meta["head"])
    closed_after_the_write: list[bool] = []

    def closer() -> None:
        _close(server)
        closed_after_the_write.append(written.is_set())

    with socket.create_connection((LOOPBACK, port), timeout=within(5)) as sock:
        sock.sendall(_post(port, path, body))
        assert entered.wait(within(5)), "the form reached Site.write"
        logged = stderr.getvalue()
        closing = threading.Thread(target=closer, daemon=True)
        closing.start()
        assert _until(server.closing.is_set, within(5)), "the server began to close"
        go.set()
        closing.join(within(10))
        assert not closing.is_alive(), "the close ended"
        got = _received(sock)
        assert handled.acquire(timeout=within(5)), "the form's handler finished"
    assert closed_after_the_write == [True], "server_close returned while the form was still written"
    assert str(lb.meta["head"]) != head, "the form under way when the close came was written"
    assert got == b"", f"answered after the close: {got[:80]!r}"
    assert stderr.getvalue() == logged, "nothing logged after the close"


@pytest.mark.parametrize("second", ["malformed", "expect-100"])
def test_a_kept_connection_is_answered_nothing_and_logs_nothing_after_the_close(
    lb: Logbook, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch, second: str
) -> None:
    """A connection kept alive across the close sends one more request: one `http.server` answers on
    its own (a 400 for a request line that is not one, which writes its access line, or the `100
    Continue` a POST that expects one is sent before its body). The closed server sends neither, and
    logs nothing."""
    handled = _handlers(monkeypatch)
    server = _serving(lb)
    port = int(server.server_address[1])
    connection = http.client.HTTPConnection(LOOPBACK, port, timeout=within(5))
    try:
        connection.request("GET", "/favicon.ico", headers={"Host": f"{LOOPBACK}:{port}"})
        reply = connection.getresponse()
        reply.read()
        assert reply.status == 204 and not reply.will_close
        sock = connection.sock
        assert sock is not None
        logged = stderr.getvalue()
        _close(server)
        if second == "malformed":
            sock.sendall(b"NOT A REQUEST AT ALL\r\n\r\n")
        else:
            sock.sendall(
                _post(port, "/star", b"", "Expect: 100-continue").replace(
                    b"Content-Length: 0", b"Content-Length: 5"
                )
            )
        got = _received(sock)
        assert handled.acquire(timeout=within(5)), "the connection's handler finished"
    finally:
        connection.close()
    assert got == b"", f"answered after the close: {got[:80]!r}"
    assert stderr.getvalue() == logged, "nothing logged after the close"


def test_a_kept_connection_waiting_for_its_next_request_ends_at_the_close(
    lb: Logbook, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A connection kept alive and idle when the server closes is shut by the close: its handler ends
    at once, not at the idle limit (`IDLE_S`, 60 s, never scaled here), and nothing is sent on it."""
    handled = _handlers(monkeypatch)
    server = _serving(lb)
    port = int(server.server_address[1])
    connection = http.client.HTTPConnection(LOOPBACK, port, timeout=within(5))
    try:
        connection.request("GET", "/favicon.ico", headers={"Host": f"{LOOPBACK}:{port}"})
        reply = connection.getresponse()
        reply.read()
        assert reply.status == 204 and not reply.will_close
        sock = connection.sock
        assert sock is not None
        logged = stderr.getvalue()
        began = time.monotonic()
        _close(server)
        assert handled.acquire(timeout=within(5)), "the kept connection's handler ended at the close"
        assert time.monotonic() - began < serve.IDLE_S / 2, "ended by the close, not the idle limit"
        got = _received(sock)
    finally:
        connection.close()
    assert got == b"", f"sent after the close: {got[:80]!r}"
    assert stderr.getvalue() == logged, "nothing logged after the close"


def test_a_form_whose_body_is_still_coming_at_the_close_ends_there_unwritten(
    lb: Logbook, stderr: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Star whose body has not all arrived when the server closes: the close cuts its reading off (the
    handler ends at once, not when the socket's idle limit runs out), nothing is written and nothing
    answered."""
    writes: list[str] = []
    real_write = serve.Site.write

    def write(self: serve.Site, path: str, *args: Any, **kwargs: Any) -> serve.Response:
        writes.append(path)
        return real_write(self, path, *args, **kwargs)

    monkeypatch.setattr(serve.Site, "write", write)
    handled = _handlers(monkeypatch)
    server = _serving(lb)
    port = int(server.server_address[1])
    path, body = _star(port)
    assert handled.acquire(timeout=within(5)), "the Day's GET finished"
    passed = threading.Event()
    real_gate = serve.Site.gate

    def gate(self: serve.Site, asked: Any, port: int, post: bool = False) -> serve.Response | None:
        try:
            return real_gate(self, asked, port, post=post)
        finally:
            if post:
                passed.set()

    monkeypatch.setattr(serve.Site, "gate", gate)
    head = str(lb.meta["head"])
    with socket.create_connection((LOOPBACK, port), timeout=within(5)) as sock:
        whole = _post(port, path, body)
        sock.sendall(whole[: len(whole) - len(body) // 2])  # the head and half the body
        assert passed.wait(within(5)), "the form passed the gate: its body is read next"
        logged = stderr.getvalue()
        began = time.monotonic()
        _close(server)
        assert handled.acquire(timeout=within(5)), "the form's handler ended at the close"
        assert time.monotonic() - began < serve.IDLE_S / 2, "ended by the close, not the idle limit"
        got = _received(sock)
    assert writes == [] and str(lb.meta["head"]) == head, "nothing written after the close"
    assert got == b"", f"answered after the close: {got[:80]!r}"
    assert stderr.getvalue() == logged, "nothing logged after the close"


def test_a_watchdog_stopped_while_it_asks_says_nothing_and_stays() -> None:
    """The server closes (and stops its watchdog) while the watchdog is asking it: the unanswered ask
    that follows is the close's, not a stuck server's, so the watchdog writes no stack and does not
    leave, even on the silence that would have been its last."""
    left = threading.Event()
    said: list[str] = []
    asked = threading.Event()
    dog = serve.Watchdog(1, stuck=left.set, every_s=0.01, after=1, say=said.append)

    def answers() -> bool:  # the close comes while it asks, and the ask goes unanswered
        dog.stop()
        asked.set()
        return False

    dog.answers = answers  # type: ignore[method-assign]
    dog.start()
    assert asked.wait(within(5))
    dog._thread.join(within(5))
    assert not dog._thread.is_alive()
    assert said == [] and not left.is_set(), "nothing said and no leaving after the stop"
