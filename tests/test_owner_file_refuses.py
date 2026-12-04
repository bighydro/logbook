"""The owner's ruling of 29 November 2026 on policy/owner.json (PR 472, the follow-up to RFC 0045's all
except junk):

1. present but unreadable or malformed: `day sign` refuses before it writes anything, on the command line
   (and `day reflect --sign`), through the Library's Sign form and through the door's `sign_day`: a
   refusal in one sentence naming what is wrong with the file and how to mend it, never a byte of what
   it holds, and nothing written (no signature, no note, no reflection). So does every command that
   reads the file and then writes or sends something: the crossing (`export crossing`, its dry run too)
   and `export share day` send nothing and write nothing.
2. missing: the day signs as main signed it before all except junk; the junk filter is off, and the
   held-mail part of the day says so in one plain line, with how to add the file.

Every string is synthetic: Ines Nordmann (the owner), Kari and Ola Nordmann of Oslo, who do not exist;
the addresses are example.org's."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path

import pytest
import test_day_page_reflect_sign as day_page
import test_mail_all_except_junk as junk
from test_mail_all_except_junk import DAY, DESTINATION, SINCE, UNTIL

from logbook import cli
from logbook.commands import day as day_command
from logbook.contrib import mcp_server, serve
from logbook.core import crossing, peoples_mail, policy
from logbook.core.store import Logbook

MALFORMED = ("a_folder", "not_utf8", "not_json", "wrong_shape")  # present, and not to be trusted
ADD = "logbook setup --step owner"


def _unreadable(lb: Logbook) -> Path:
    """policy/owner.json a good file the OS will not let this user read; the test is skipped only where
    the OS cannot make it so (Windows, or a user such as root whom no mode bit stops)."""
    path = policy.owner_path(lb.root)
    path.write_text(json.dumps({"names": [junk.SECRET], "emails": [junk.ALIAS]}), encoding="utf-8")
    os.chmod(path, 0)
    try:
        path.read_bytes()
    except OSError:
        return path
    os.chmod(path, 0o600)
    pytest.skip("this OS lets this user read a file with no read permission")


BAD = (*MALFORMED, "unreadable")


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    """The record of `test_mail_all_except_junk`: one signed day of mail, a destination with a rule."""
    return junk.record(tmp_path, monkeypatch)


def _spoil(lb: Logbook, how: str, request: pytest.FixtureRequest) -> Path:
    """policy/owner.json made present and not to be trusted, in one of the ways of `BAD`."""
    if how == "unreadable":
        path = _unreadable(lb)
        request.addfinalizer(lambda: os.chmod(path, 0o600))
        return path
    return junk._owner_file(lb, how)


@pytest.fixture(params=BAD)
def bad(request: pytest.FixtureRequest, lb: Logbook) -> Path:
    """policy/owner.json present and not to be trusted, each of the ways."""
    return _spoil(lb, str(request.param), request)


def _state(lb: Logbook) -> tuple[str, int, int, dict[str, bytes]]:
    """The head, the seq, the line count and every byte of the log: what a refusal leaves as it was."""
    read = Logbook(lb.root)
    log = {p.relative_to(lb.root).as_posix(): p.read_bytes() for p in (lb.root / "logbook").rglob("*.jsonl")}
    return str(read.meta["head"]), int(read.meta["seq"]), len(list(read.lines())), log


def _refusal(text: str) -> str:
    """The one sentence of a refusal: it names policy/owner.json and how to mend it, nothing it holds."""
    row = junk._one_sentence_on_the_owner_file(text)
    assert "policy/owner.json" in row and policy.OWNER_SHAPE in row, row
    assert "nothing" in row, row
    return row


def _exits(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    capsys.readouterr()
    with pytest.raises(SystemExit) as exited:
        cli.main(argv)
    said = capsys.readouterr()
    return int(exited.value.code or 0), said.out + said.err


# -- 1. present and not to be trusted: day sign refuses, nothing written ----------------------------------


def test_day_sign_refuses_a_bad_owner_file_and_writes_nothing(
    lb: Logbook,
    bad: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = _state(lb)
    code, text = _exits(["day", "sign", DAY, "--note", "Ines signs the day."], capsys)
    assert code != 0
    row = _refusal(text)
    assert DAY in row and "not signed" in row
    assert "held back" not in text  # nothing printed after it, no count of any kind
    assert _state(lb) == before


def test_day_reflect_sign_refuses_a_bad_owner_file_and_writes_no_reflection(
    lb: Logbook,
    bad: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(day_command, "_on_a_tty", lambda: False)
    before = _state(lb)
    code, text = _exits(["day", "reflect", DAY, "--text", "A quiet day at the harbour.", "--sign"], capsys)
    assert code != 0
    _refusal(text)
    assert _state(lb) == before


@pytest.mark.parametrize("how", BAD)
def test_the_library_s_sign_form_refuses_a_bad_owner_file_and_writes_nothing(
    lb: Logbook,
    request: pytest.FixtureRequest,
    how: str,
) -> None:
    """The reflection written while the file was good, the Sign form read; then the file goes bad and the
    form is posted: a 400 in the one sentence, and the record as it was (no signature, no note)."""
    site = serve.Site(lb)
    written = site.write(f"/day/{DAY}/reflect", {"text": "A quiet day at the harbour.", "act": "reflect"},
                         "127.0.0.1", None, None)  # fmt: skip
    assert written.status == 303
    page = site.respond(f"/day/{DAY}", "").body.decode("utf-8")
    form = {k: v for k, v in day_page._hidden(day_page._form(page, "sign")).items() if k != "act"}
    _spoil(lb, how, request)
    before = _state(lb)
    response = site.write(f"/day/{DAY}/sign", {**form, "act": "sign"}, "127.0.0.1", None, None)
    assert response.status == 400
    _refusal(html.unescape(response.body.decode("utf-8")))
    assert _state(lb) == before


def test_the_door_s_sign_day_refuses_a_bad_owner_file_and_writes_nothing(
    lb: Logbook,
    bad: Path,
) -> None:
    door = {"max_tier": 2, "write": ["sign_day"], "write_window_days": 3650}  # the fixture's day in reach
    junk._write_policy(lb, {DESTINATION: {"max_tier": 2, peoples_mail.JUNK_KEY: junk.RULE}, "mcp": door})
    before = _state(lb)
    with pytest.raises(ValueError) as refused:
        mcp_server.call(lb.root, "sign_day", {"day": DAY})
    _refusal(str(refused.value))
    assert _state(lb) == before


# -- 1. the crossing and its exports send nothing -----------------------------------------------------------


@pytest.mark.parametrize("mode", crossing.MAIL_MODES)
@pytest.mark.parametrize("dry", [False, True], ids=["export", "dry-run"])
def test_a_crossing_with_a_bad_owner_file_sends_nothing_and_writes_nothing(
    lb: Logbook,
    bad: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    mode: str,
    dry: bool,
) -> None:
    before = _state(lb)
    marks = crossing.watermark_path(lb.root)
    watermark = marks.read_bytes() if marks.exists() else None
    out = tmp_path / "out"
    argv = ["export", "crossing", "--to", DESTINATION, "--since", SINCE, "--until", UNTIL, "--tier", "1,2",
            "--out", str(out), "--mail", mode, *(("--dry-run",) if dry else ())]  # fmt: skip
    code, text = _exits(argv, capsys)
    assert code != 0
    _refusal(text)
    assert not out.exists()  # no package, no entry, no attachment: nothing sent
    assert not (lb.root / crossing.EXPORT_DIR).exists() or not any(
        (lb.root / crossing.EXPORT_DIR).rglob("*.jsonl")
    )
    assert (marks.read_bytes() if marks.exists() else None) == watermark
    assert _state(lb) == before


def test_share_day_with_a_bad_owner_file_sends_nothing_and_writes_nothing(
    lb: Logbook,
    bad: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = _state(lb)
    out = tmp_path / "page"
    code, text = _exits(
        ["export", "share", "day", DAY, "--to", "kari", "--tier", "1", "--out", str(out)], capsys
    )
    assert code != 0
    _refusal(text)
    assert not out.exists()
    assert _state(lb) == before


def test_a_trip_bundle_with_a_bad_owner_file_sends_nothing_and_writes_nothing(
    lb: Logbook,
    bad: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = _state(lb)
    out = tmp_path / "bundle"
    code, text = _exits(["export", "trip-bundle", DAY, "--to", "kari", "--out", str(out)], capsys)
    assert code != 0
    _refusal(text)
    assert not out.exists()
    assert _state(lb) == before


# -- 2. missing: the day signs as before, and one plain line says the junk filter is off ------------------


def test_day_sign_without_an_owner_file_signs_and_says_the_junk_filter_is_off(
    lb: Logbook,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = policy.owner_path(lb.root)
    path.unlink()
    head, seq, _count, _log = _state(lb)
    capsys.readouterr()
    cli.main(["day", "sign", DAY])
    text = capsys.readouterr().out
    after = Logbook(lb.root)
    assert int(after.meta["seq"]) == seq + 1 and str(after.meta["head"]) != head  # one line: the signature
    last = list(after.lines())[-1]
    assert last["kind"] == "signed-day" and last["payload"]["day"] == DAY
    rows = [row.strip() for row in text.splitlines() if "owner.json" in row]
    assert len(rows) == 1, text
    assert "junk filter is off" in rows[0] and "no policy/owner.json" in rows[0] and ADD in rows[0]
    assert "holds back" not in text  # no count: the filter is off
    assert not path.exists()  # signing writes no owner file


def test_a_fresh_record_without_an_owner_file_signs_as_it_did_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A record made before init wrote policy/owner.json, and no mail_junk rule: the day signs, and the
    signature is all it says, as main said before all except junk."""
    fresh = Logbook.init(tmp_path / "fresh", junk.TZ)
    monkeypatch.setenv("LOGBOOK_HOME", str(fresh.root))
    policy.owner_path(fresh.root).unlink()
    fresh.append(at="2026-03-01T09:00:00Z", source="manual", kind="note", tier=1,
                 payload={"schema": "note/v1", "text": "Ola Nordmann came by the harbour."})  # fmt: skip
    capsys.readouterr()
    cli.main(["day", "sign", DAY])
    text = capsys.readouterr().out
    assert f"{DAY}: signed" in text
    assert "owner.json" not in text and "held back" not in text
    assert list(Logbook(fresh.root).lines())[-1]["kind"] == "signed-day"


def test_a_dangling_link_for_an_owner_file_is_refused_and_never_written_through(
    lb: Logbook, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """policy/owner.json a link to nothing is there and cannot be read: `day sign` refuses, and no reader
    writes the default file through the link to wherever it points (the desk's review, 29 November)."""
    path = policy.owner_path(lb.root)
    path.unlink()
    target = tmp_path / "elsewhere" / "owner.json"
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("this OS does not let this user make a symbolic link")
    before = _state(lb)
    code, text = _exits(["day", "sign", DAY], capsys)
    assert code != 0
    _refusal(text)
    with pytest.raises(policy.PolicyError):
        policy.owner_aliases(lb.root)
    assert not target.exists() and not target.parent.exists()
    assert _state(lb) == before


def test_a_crossing_without_an_owner_file_says_how_to_add_one(
    lb: Logbook, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    policy.owner_path(lb.root).unlink()
    capsys.readouterr()
    junk._export(tmp_path / "out", "--mail", crossing.MAIL_EXCEPT_JUNK)
    rows = [row.strip() for row in capsys.readouterr().out.splitlines() if "owner.json" in row]
    assert len(rows) == 1 and "people's mail only" in rows[0] and ADD in rows[0], rows
