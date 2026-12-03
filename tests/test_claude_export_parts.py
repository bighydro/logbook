"""`logbook add claude-export`: the export as it comes now, one zip per part, and the parts beside the
conversations: projects as the owner's notes, memories and reflections as Claude's documents about
the owner (machine text), sign-ins as events. Synthetic: `claude_split` (the Oslo persona's export)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

import claude_conversations as cc
import claude_split as cs
import pytest

from logbook import cli
from logbook.contrib import adapters
from logbook.contrib.adapters import claude_export
from logbook.core import machine
from logbook.core.attachments import digest
from logbook.core.store import Logbook


@pytest.fixture
def split(tmp_path: Path) -> Path:
    return cs.split(tmp_path / "export")


def _run(path: Path, **options: Any) -> tuple[list[dict[str, Any]], list[bytes], list[str]]:
    """Every line, every stored blob, the report."""
    stored: list[bytes] = []
    report: list[str] = []
    lines = list(claude_export.run(path, store=stored.append, report=report, **options))
    return lines, stored, report


def _of(lines: list[dict[str, Any]], kind: str) -> dict[str, dict[str, Any]]:
    return {line["payload"]["raw_id"]: line for line in lines if line["kind"] == kind}


def _said(report: list[str], label: str) -> str:
    return next(line for line in report if line.startswith(f"{label}: "))


# -- the layout --------------------------------------------------------------------------------------


def test_the_folder_of_parts_and_each_part_alone_are_sniffed(split: Path, tmp_path: Path):
    assert claude_export.sniff(split) and adapters.find(split) is claude_export
    for name in (
        "conversations-000.zip",
        "projects-000.zip",
        "memories-000.zip",
        "light_metadata-000.zip",
        "feedback-000.zip",
    ):
        assert claude_export.sniff(split / name), name
        assert adapters.find(split / name) is claude_export, name
    assert not claude_export.sniff(split / cs.TELEMETRY)


def test_a_zip_named_like_a_part_that_holds_something_else_is_not_sniffed(tmp_path: Path):
    other = tmp_path / "memories-000.zip"
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("memories.json", json.dumps({"photos": []}))
    assert not claude_export.sniff(other)
    folder = tmp_path / "other"
    folder.mkdir()
    other.rename(folder / other.name)
    assert not claude_export.sniff(folder)


def test_the_parts_the_older_zip_and_its_folder_give_the_same_conversations(split: Path, tmp_path: Path):
    def conversations(path: Path) -> list[tuple[str, str]]:
        lines, _stored, _report = _run(path)
        return sorted(
            (line["payload"]["raw_id"], line["payload"]["content"]["sha256"])
            for line in lines
            if line["kind"] == "transcript"
        )

    older = conversations(cc.zipped(tmp_path / "data-2026-03-03.zip"))
    assert conversations(split) == older == conversations(cc.export(tmp_path / "unpacked"))
    assert conversations(split / "conversations-000.zip") == older


def test_a_conversation_names_its_project_through_projects_uuid_json(split: Path):
    lines, _stored, _report = _run(split)
    passage = _of(lines, "transcript")[f"claude:{cc.PASSAGE}"]
    assert passage["payload"]["extra"]["project"] == cc.PROJECT_NAME
    assert "project" not in _of(lines, "transcript")[f"claude:{cc.PRESENT}"]["payload"]["extra"]


def test_a_part_in_two_zips_is_read_from_both(split: Path):
    lines, _stored, report = _run(split)
    assert set(_of(lines, "note")) == {f"claude:project:{cc.PROJECT}", f"claude:project:{cs.FLAT}"}
    assert _said(report, "projects").startswith("projects: 3 found, 2 lines, 1 skipped (1 starter project)")


def test_a_part_this_version_does_not_read_is_named_never_an_error(split: Path):
    _lines, _stored, report = _run(split)
    unread = report[-1]
    assert unread.startswith("not read: ")
    for name in ("artifact_data-000.zip", "claude_code_cloud-000.zip", "frames-000.zip"):
        assert name in unread
    assert f"{cs.TELEMETRY} (not a part this version knows)" in unread


def test_a_part_zip_that_does_not_open_is_named_and_the_others_read(split: Path):
    (split / "feedback-000.zip").write_bytes(b"PK\x03\x04 not a zip")
    lines, _stored, report = _run(split)
    assert "feedback-000.zip (not a zip that opens)" in report[-1]
    assert _of(lines, "document") and not any(r.startswith("reflections: ") for r in report)


def test_one_part_alone_gives_its_own_lines(split: Path):
    lines, _stored, report = _run(split / "memories-000.zip")
    assert {line["kind"] for line in lines} == {"document"} and len(lines) == 3
    assert [r.split(":")[0] for r in report] == ["memories"]


def test_a_folder_of_parts_nobody_knows_is_one_sentence(tmp_path: Path):
    folder = tmp_path / "other"
    folder.mkdir()
    cs.one(folder, cs.TELEMETRY)
    with pytest.raises(adapters.Unreadable, match=r"telemetry-000\.zip"):
        list(claude_export.run(folder))


# -- projects ----------------------------------------------------------------------------------------


def test_a_project_is_a_note_in_the_owners_words_its_documents_stored_once(split: Path):
    lines, stored, _report = _run(split, tier=3)
    note = _of(lines, "note")[f"claude:project:{cs.FLAT}"]
    assert (note["kind"], note["source"], note["tier"]) == ("note", "claude", 2)  # RFC 0010: MUST be 2
    payload = note["payload"]
    assert payload["schema"] == "note/v1" and payload["title"] == cs.FLAT_NAME
    assert payload["text"] == f"{cs.FLAT_TEXT}\n\n{cs.FLAT_PROMPT}"
    assert note["at"] == cc.at(-3 * 86400) and payload["modified_at"] == cc.at(-2 * 86400)
    doc = cs.FLAT_DOC.encode("utf-8")
    assert payload["attachments"] == [
        {
            "sha256": digest(doc),
            "path": f"attachments/{digest(doc)}",
            "bytes": len(doc),
            "media_type": "text/markdown",
        }
    ]
    assert [d["name"] for d in payload["extra"]["docs"]] == ["floorplan-notes.md", "floorplan-copy.md"]
    assert payload["extra"]["instructions"] is True and payload["extra"]["private"] is True
    assert doc in stored and stored.count(doc) == 1


def test_the_starter_project_and_the_creator_never_reach_the_record(split: Path):
    lines, stored, _report = _run(split)
    text = json.dumps(lines, ensure_ascii=False) + b"".join(stored).decode("utf-8")
    assert cs.STARTER_TEXT not in text and cs.STARTER not in text and cc.OWNER_NAME not in text


def test_a_projects_words_never_reach_a_conversations_line_or_turns(split: Path):
    stored: list[bytes] = []
    for line in claude_export.run(split, store=stored.append):
        if line["kind"] == "transcript":
            said = json.dumps(line, ensure_ascii=False) + stored[-1].decode("utf-8")
            for words in (*cc.PROJECT_WORDS, cs.FLAT_TEXT, cs.FLAT_PROMPT, cs.FLAT_DOC):
                assert words not in said, words


# -- memories and reflections: Claude's text about the owner -----------------------------------------


def test_a_memory_file_is_a_document_marked_as_machine_text(split: Path):
    lines, stored, _report = _run(split)
    documents = _of(lines, "document")
    sailing = documents[f"claude:memory:{cs.MEMORY_PATH}"]
    assert (sailing["source"], sailing["tier"], sailing["at"]) == ("claude", 2, cc.at(3600))
    payload = sailing["payload"]
    assert payload["schema"] == "document/v1" and payload["type"] == "memory"
    assert payload["path"] == cs.MEMORY_PATH and payload["title"] == "sailing.md"
    assert payload["content"]["sha256"] == digest(cs.MEMORY.encode("utf-8"))
    assert cs.MEMORY.encode("utf-8") in stored and cs.MEMORY not in json.dumps(sailing, ensure_ascii=False)
    assert machine.is_machine(payload) and machine.agent_of(payload) == {
        "kind": "agent",
        "ref": {"kind": "provider_id", "value": "claude"},
        "name": "Claude",
    }
    memory = documents["claude:memory:conversations"]
    assert memory["at"] == cc.at(7200) and "path" not in memory["payload"]  # the latest memory file's time
    assert memory["payload"]["content"]["sha256"] == digest(cs.CONVERSATIONS_MEMORY.encode("utf-8"))
    assert cc.ACCOUNT not in json.dumps(lines)


def test_a_reflection_is_a_document_its_content_stored_as_json(split: Path):
    lines, stored, report = _run(split)
    reflection = _of(lines, "document")["claude:reflection:2026-03"]
    payload = reflection["payload"]
    assert payload["type"] == "reflection" and payload["title"] == cs.REFLECTION_TITLE
    assert machine.is_machine(payload) and reflection["at"] == cc.at(30 * 86400)
    content = json.loads(next(b for b in stored if digest(b) == payload["content"]["sha256"]))
    assert content["hero_body"] == cs.REFLECTION_BODY
    assert payload["extra"]["sections"] == {
        "about_your_time": 2,
        "expanding_your_skills": 1,
        "stats": 1,
        "topics": 1,
        "worth_thinking_about": 1,
    }
    assert _said(report, "reflections") == "reflections: 1 found, 1 lines"


def test_feedback_items_are_counted_and_named_never_read(tmp_path: Path):
    folder = tmp_path / "export"
    folder.mkdir()
    with zipfile.ZipFile(folder / "feedback-000.zip", "w") as z:
        z.writestr("feedback.json", json.dumps(cs.feedback([{"rating": "CANARY-feedback-never-read"}])))
    lines, stored, report = _run(folder)
    assert "CANARY" not in json.dumps(lines) + repr(stored)
    assert "1 feedback item (a shape not yet known)" in _said(report, "reflections")


# -- sign-ins ----------------------------------------------------------------------------------------


def test_a_sign_in_is_an_event_that_happened_on_a_screen(split: Path):
    lines, _stored, report = _run(split)
    events = sorted(_of(lines, "event").values(), key=lambda e: e["at"])
    assert [e["at"] for e in events] == [cc.at(-600), cc.at(86000)]
    first = events[0]["payload"]
    assert first["schema"] == "event/v1" and first["title"] == "Claude sign-in" and first["all_day"] is False
    assert (
        first["calendar"]["id"] == "claude-sign-ins" and "location" not in first and "attendees" not in first
    )
    assert first["extra"] == {
        "method": "magic_link",
        "device": {"family": "Other", "os": "Linux", "browser": "Firefox", "browser_version": "140.0"},
        "country": "NO",
        "region": "Oslo",
        "city": "Oslo",
        "ip_address": cs.IP_FIRST,
    }
    assert first["raw_id"].startswith(f"claude:login:{cc.at(-600)}:")
    assert events[1]["payload"]["extra"]["country"] == "NO" and "city" not in events[1]["payload"]["extra"]
    assert _said(report, "sign-ins").startswith("sign-ins: 3 found, 2 lines, 1 skipped (1 no time)")


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The name of every zip member opened for reading from here on."""
    names: list[str] = []
    real = zipfile.ZipFile.open

    def record(self: zipfile.ZipFile, name: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if mode == "r":
            names.append(PurePosixPath(name.filename if isinstance(name, zipfile.ZipInfo) else name).name)
        return real(self, name, mode, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", record)
    return names


def test_the_accounts_profile_is_never_opened(split: Path, opened: list[str]):
    assert claude_export.sniff(split) and claude_export.sniff(split / "light_metadata-000.zip")
    lines, stored, report = _run(split)
    _run(split / "light_metadata-000.zip")
    assert cs.LOGIN_HISTORY in opened and cs.USERS not in opened
    said = json.dumps(lines, ensure_ascii=False) + b"".join(stored).decode("utf-8")
    for canary in (cs.PROFILE_CANARY, cc.OWNER_EMAIL, cc.OWNER_PHONE, cc.ACCOUNT):
        assert canary not in said, canary
    assert "the account's profile (users.json) never opened" in _said(report, "sign-ins")


def test_the_sign_ins_are_read_by_their_files_name(tmp_path: Path, opened: list[str]):
    alone = tmp_path / "light_metadata-000.zip"
    with zipfile.ZipFile(alone, "w") as z:
        z.writestr(cs.USERS, json.dumps(cs.profile()))
        z.writestr("sign_ins.json", json.dumps(cs.sign_ins()))  # the sign-ins' shape, another name
    assert not claude_export.sniff(alone)
    lines, _stored, report = _run(alone)
    assert lines == [] and "1 other file not read (sign_ins.json)" in _said(report, "sign-ins")
    assert cs.USERS not in opened and "sign_ins.json" not in opened


def test_a_third_file_beside_the_sign_ins_is_counted_and_named_never_read(tmp_path: Path, opened: list[str]):
    third = "CANARY-a-third-file-never-in-the-record"
    alone = tmp_path / "light_metadata-000.zip"
    with zipfile.ZipFile(alone, "w") as z:
        z.writestr(cs.USERS, json.dumps(cs.profile()))
        z.writestr(cs.LOGIN_HISTORY, json.dumps(cs.sign_ins()))
        z.writestr(
            "devices.json", json.dumps({"login_events": [{"timestamp": cc.stamp(5), "method": third}]})
        )
    lines, stored, report = _run(alone)
    assert len(lines) == 2 and third not in json.dumps(lines) + repr(stored)
    assert "devices.json" not in opened and cs.USERS not in opened
    said = _said(report, "sign-ins")
    assert "1 other file not read (devices.json)" in said
    assert "the account's profile (users.json) never opened" in said


# -- through the command -----------------------------------------------------------------------------


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    lb = Logbook.init(tmp_path / "lb", "Europe/Oslo")
    monkeypatch.setenv("LOGBOOK_HOME", str(lb.root))
    return lb


def _cli(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str]:
    try:
        cli.main(list(args))
        code = 0
    except SystemExit as e:
        code = int(e.code or 0)
    return code, capsys.readouterr().out


def _lines(lb: Logbook, raw_id: str) -> list[dict[str, Any]]:
    with lb.index() as idx:
        found = [
            line
            for kind in ("note", "document", "event", "transcript")
            for line in idx.by_kind(kind)
            if line["source"] == "claude" and line["payload"]["raw_id"].startswith(raw_id)
        ]
    return sorted(found, key=lambda line: line["seq"])


def test_dry_run_says_each_part_and_writes_nothing(
    lb: Logbook, split: Path, capsys: pytest.CaptureFixture[str]
):
    seq = int(lb.meta["seq"])
    code, out = _cli(capsys, "add", "claude-export", str(split), "--dry-run")
    assert code == 0 and "claude: 10 lines would be added, 0 already in the record (dry run" in out
    assert "  conversations: 3 found, 2 new, 1 skipped (1 with no words)" in out
    assert "  projects: 3 found, 2 new, 1 skipped (1 starter project)" in out
    assert "  memories: 3 found, 3 new" in out
    assert (
        "  sign-ins: 3 found, 2 new, 1 skipped (1 no time), the account's profile (users.json) never opened"
        in out
    )
    assert "  reflections: 1 found, 1 new" in out
    assert "  not read: artifact_data-000.zip" in out and cs.TELEMETRY in out
    assert int(Logbook.find().meta["seq"]) == seq


def test_add_writes_every_part_once_and_a_second_run_nothing(
    lb: Logbook, split: Path, capsys: pytest.CaptureFixture[str]
):
    code, out = _cli(capsys, "add", "claude-export", str(split))
    assert code == 0 and "added 10 lines from claude" in out
    seq = int(lb.meta["seq"])
    code, out = _cli(capsys, "add", "claude-export", str(split))
    assert code == 0 and "added 0 lines from claude" in out and "10 already in the record" in out
    assert "  memories: 3 found, 3 unchanged" in out
    assert int(Logbook.find().meta["seq"]) == seq
    seq, _head, errors = lb.verify()
    assert not errors and seq == 10


def test_a_project_name_learnt_later_is_no_new_version_of_its_conversation(
    lb: Logbook, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """RFC 0004 and `versioned`: a version is a change of what was said. A conversation's text that
    is unchanged is the same line, though the export now names its project."""
    nameless = cc.export(tmp_path / "older")
    (nameless / "projects.json").unlink()
    assert _cli(capsys, "add", "claude-export", str(nameless))[0] == 0
    (before,) = _lines(lb, f"claude:{cc.PASSAGE}")
    assert "project" not in before["payload"]["extra"]
    code, out = _cli(capsys, "add", "claude-export", str(cs.split(tmp_path / "split")))
    assert code == 0 and "  conversations: 3 found, 2 unchanged" in out
    assert _lines(lb, f"claude:{cc.PASSAGE}") == [before]


def test_a_changed_memory_and_project_supersede_and_an_older_export_writes_nothing(
    lb: Logbook, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    first = cs.split(tmp_path / "first")
    assert _cli(capsys, "add", "claude-export", str(first))[0] == 0
    changed = cs.memories()
    changed["memory_files"][0] = {
        "path": cs.MEMORY_PATH,
        "content": cs.MEMORY + "\n- [stated] Keeps the boat in Drøbak over the winter",
        "updated_at": cc.stamp(90000),
    }
    changed["memory_files"][1]["updated_at"] = cc.stamp(90000)  # touched, not changed
    projects = [*cc.projects(), cs.flat(prompt_template="Answer in Norwegian.", updated_at=cc.stamp(90000))]
    later = cs.split(tmp_path / "later", memory=changed, projects=projects)
    code, out = _cli(capsys, "add", "claude-export", str(later))
    assert code == 0 and "  memories: 3 found, 1 grown, 2 unchanged" in out
    assert "  projects: 2 found, 1 grown, 1 unchanged" in out
    old, new = _lines(lb, f"claude:memory:{cs.MEMORY_PATH}")
    assert new["payload"]["raw_id"] == f"claude:memory:{cs.MEMORY_PATH}:v2"
    assert new["payload"]["supersedes"] == old["id"] and machine.is_machine(new["payload"])
    old, new = _lines(lb, f"claude:project:{cs.FLAT}")
    assert new["payload"]["supersedes"] == old["id"] and new["payload"]["text"].endswith(
        "Answer in Norwegian."
    )
    seq = int(lb.meta["seq"])
    code, out = _cli(capsys, "add", "claude-export", str(first))  # the earlier export, added again
    assert code == 0 and "added 0 lines from claude" in out
    # each item's text is a version the record holds already: the same line, nothing written back
    assert "  memories: 3 found, 3 unchanged" in out and "  projects: 3 found, 2 unchanged" in out
    assert int(Logbook.find().meta["seq"]) == seq
