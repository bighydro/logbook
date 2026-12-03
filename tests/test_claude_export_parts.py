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
    projects = {raw_id for raw_id in _of(lines, "note") if raw_id.startswith("claude:project:")}
    assert projects == {f"claude:project:{cc.PROJECT}", f"claude:project:{cs.FLAT}"}
    assert _said(report, "projects").startswith("projects: 3 found, 2 lines, 1 skipped (1 starter project)")


def test_a_part_this_version_does_not_know_is_named_never_an_error(split: Path):
    _lines, _stored, report = _run(split)
    assert report[-1] == f"not read: {cs.TELEMETRY} (not a part this version knows)"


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
    text = json.dumps(lines, ensure_ascii=False) + b"".join(stored).decode("utf-8", errors="replace")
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
    events = sorted(
        (e for e in _of(lines, "event").values() if e["payload"]["calendar"]["id"] == "claude-sign-ins"),
        key=lambda e: e["at"],
    )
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
    said = json.dumps(lines, ensure_ascii=False) + b"".join(stored).decode("utf-8", errors="replace")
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
    assert code == 0 and "claude: 19 lines would be added, 0 already in the record (dry run" in out
    assert "  conversations: 3 found, 2 new, 1 skipped (1 with no words)" in out
    assert "  projects: 3 found, 2 new, 1 skipped (1 starter project)" in out
    assert "  memories: 3 found, 3 new" in out
    assert (
        "  sign-ins: 3 found, 2 new, 1 skipped (1 no time), the account's profile (users.json) never opened"
        in out
    )
    assert "  reflections: 1 found, 1 new" in out
    assert f"  not read: {cs.TELEMETRY} (not a part this version knows)" in out
    assert int(Logbook.find().meta["seq"]) == seq


def test_add_writes_every_part_once_and_a_second_run_nothing(
    lb: Logbook, split: Path, capsys: pytest.CaptureFixture[str]
):
    code, out = _cli(capsys, "add", "claude-export", str(split))
    assert code == 0 and "added 19 lines from claude" in out
    seq = int(lb.meta["seq"])
    code, out = _cli(capsys, "add", "claude-export", str(split))
    assert code == 0 and "added 0 lines from claude" in out and "19 already in the record" in out
    assert "  memories: 3 found, 3 unchanged" in out
    assert int(Logbook.find().meta["seq"]) == seq
    seq, _head, errors = lb.verify()
    assert not errors and seq == 19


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


# -- routines and their runs -------------------------------------------------------------------------


def test_a_routine_is_a_note_of_the_owners_prompt_and_a_withheld_prompt_is_never_read(split: Path):
    lines, stored, _report = _run(split)
    notes = _of(lines, "note")
    tides = notes[f"claude:routine:{cs.TIDES}"]
    assert (tides["kind"], tides["tier"], tides["at"]) == ("note", 2, cc.at(1000))
    payload = tides["payload"]
    assert payload["text"] == cs.TIDES_PROMPT and payload["title"] == cs.TIDES_NAME
    assert payload["extra"]["schedule"] == {"cron": "0 6 * * 6"} and payload["extra"]["enabled"] is True
    budget = notes[f"claude:routine:{cs.BUDGET}"]["payload"]
    assert budget["text"] == cs.BUDGET_NAME and budget["extra"]["prompt_withheld"] is True
    assert budget["extra"]["schedule"] == {"run_once_at": cc.at(9000)} and budget["extra"][
        "ended_at"
    ] == cc.at(9500)
    assert cs.WITHHELD not in json.dumps(lines) + repr(stored)


def test_a_run_is_an_event_linked_to_its_routines_line(split: Path):
    lines, _stored, report = _run(split)
    runs = {
        r["payload"]["extra"]["session_id"]: r
        for r in _of(lines, "event").values()
        if "routine" in r["payload"]["extra"]
    }
    one, two = runs[cs.SESSION_ONE], runs[cs.SESSION_TWO]
    assert (one["at"], one["end"]) == (cc.at(3605), cc.at(3700))
    assert one["payload"]["title"] == cs.TIDES_NAME and one["payload"]["calendar"]["id"] == "claude-routines"
    assert one["payload"]["extra"]["routine"] == f"claude:routine:{cs.TIDES}"
    assert one["payload"]["extra"]["status"] == "completed" and "location" not in one["payload"]
    assert (two["at"], two["end"]) == (cc.at(9000), None)  # never started: when it was due
    assert two["payload"]["extra"]["status"] == "failed"
    assert _said(report, "runs") == "runs: 3 found, 2 lines, 1 skipped (1 no time)"


# -- artifact data -----------------------------------------------------------------------------------


def test_an_artifacts_stored_data_is_a_snapshot_kept_verbatim_never_interpreted(split: Path):
    lines, stored, _report = _run(split)
    dinner = _of(lines, "document")[f"claude:artifact_data:{cs.DINNER}"]
    payload = dinner["payload"]
    assert payload["type"] == "artifact-data" and dinner["at"] == cc.at(600)
    assert (
        payload["extra"]["collections"] == {"dinners": 1, "settings": 1}
        and payload["extra"]["documents"] == 2
    )
    assert (payload["extra"]["first_updated_at"], payload["extra"]["last_updated_at"]) == (
        cc.at(550),
        cc.at(600),
    )
    verbatim = cs.parts()["artifact_data-000.zip"][f"{cs.DINNER}.json"]
    assert payload["content"]["sha256"] == digest(verbatim) and verbatim in stored
    assert "machine" not in payload["extra"]  # what the artifact stored, whoever typed it
    assert "kari-nordmann" not in json.dumps(dinner)  # its data is stored, never read into the line


def test_a_changed_snapshot_supersedes_and_the_same_one_writes_nothing(
    lb: Logbook, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    first = cs.split(tmp_path / "first")
    assert _cli(capsys, "add", "claude-export", str(first))[0] == 0
    later = tmp_path / "later"
    later.mkdir()
    data = cs.artifact_data()
    data[cs.PASSAGES]["documents"][1]["updated_at"] = cc.stamp(5000)
    with zipfile.ZipFile(later / "artifact_data-000.zip", "w") as z:
        for name, value in data.items():
            z.writestr(f"{name}.json", json.dumps(value, ensure_ascii=False, indent=2))
    code, out = _cli(capsys, "add", "claude-export", str(later))
    assert code == 0 and "added 1 lines from claude" in out
    assert "  artifact data: 2 found, 1 grown, 1 unchanged" in out
    old, new = _lines(lb, f"claude:artifact_data:{cs.PASSAGES}")
    assert new["payload"]["supersedes"] == old["id"] and new["at"] == cc.at(5000)


# -- artifacts (frames) ------------------------------------------------------------------------------


def _names(files: list[dict[str, Any]]) -> list[str]:
    return [f["name"] for f in files]


def test_an_artifact_is_a_document_of_its_active_version_own_content_apart_from_its_types(split: Path):
    lines, stored, _report = _run(split)
    documents = _of(lines, "document")
    planner = documents[f"claude:artifact:{cs.PLANNER}"]
    payload = planner["payload"]
    assert (
        payload["type"] == "artifact"
        and payload["title"] == "Passage planner"
        and planner["at"] == cc.at(700)
    )
    extra = payload["extra"]
    assert machine.is_machine(payload) and extra["kind"] == "html" and extra["visibility"] == "private"
    assert extra["description"] == "Tides and times" and extra["version"] == cs.PLANNER_NOW
    assert extra["versions"] == 2 and extra["older_version_files"] == 2
    now = f"versions/{cs.PLANNER_NOW}"
    assert _names(extra["files"]) == [  # its own content first: the .md beside it, its project/
        "notes.md",
        f"{now}/project/components/tides/tides.html",
        f"{now}/project/planner.html",
        f"{now}/project/planner.json",
    ]
    kit = f"{now}/passage-planner"
    assert _names(extra["type_files"]) == [  # what its type provides
        f"{kit}/app.js",
        f"{kit}/fonts/inter.woff2",
        f"{kit}/i18n/nb.js",
        f"{kit}/reference/guide.md",
        f"{kit}/style.css",
        f"{kit}/thumbnail/thumb.json",
    ]
    assert _names(extra["version_files"]) == [f"{now}/brief.md", f"{now}/index.html"]
    assert _names(extra["metadata_files"]) == ["versions/versions.json"]
    page = extra["files"][2]
    assert page["sha256"] == digest(cs.PLANNER_PAGE) and page["media_type"] == "text/html"
    assert page["path"] == f"attachments/{digest(cs.PLANNER_PAGE)}"
    assert extra["type_files"][1]["media_type"] == "font/woff2"
    for kept in (cs.PLANNER_PAGE, cs.PLANNER_NOTES, cs.APP, cs.SHELL, cs.THUMB):
        assert kept in stored
    assert (
        cs.OLD_PAGE not in stored and stored.count(cs.FONT) == 1
    )  # the older version counted; the font once
    manifest = json.loads(next(b for b in stored if digest(b) == payload["content"]["sha256"]))
    assert manifest["artifact"]["id"] == cs.PLANNER and "owner_account" not in manifest["artifact"]
    assert [f["name"] for f in manifest["files"]] == _names(extra["files"])
    assert [f["name"] for f in manifest["type_files"]] == _names(extra["type_files"])
    assert cc.ACCOUNT not in json.dumps(lines)


def test_a_version_that_is_one_page_is_one_file_of_its_own_content(split: Path):
    lines, stored, _report = _run(split)
    letter = _of(lines, "document")[f"claude:artifact:{cs.LETTER}"]["payload"]
    extra = letter["extra"]
    assert _names(extra["files"]) == ["letter.md", f"versions/{cs.LETTER_NOW}.html"]
    assert "type_files" not in extra and "version_files" not in extra and "description" not in extra
    assert extra["older_version_files"] == 1 and extra["version"] == cs.LETTER_NOW
    assert cs.LETTER_PAGE in stored and cs.LETTER_DRAFT not in stored
    packing = _of(lines, "document")[f"claude:artifact:{cs.PACKING}"]["payload"]["extra"]
    assert _names(packing["files"]) == [f"versions/{cs.PACKING_NOW}/project/packing.md"]
    assert _names(packing["type_files"]) == [f"versions/{cs.PACKING_NOW}/checklist/fonts/inter.woff2"]
    assert "older_version_files" not in packing


def test_what_no_artifact_places_is_counted_by_its_shape_never_read(split: Path):
    _lines, stored, report = _run(split)
    assert cs.PHOTO not in stored
    assert _said(report, "artifacts") == (
        "artifacts: 4 found, 3 lines, 1 skipped (1 empty), 3 files of older versions counted, not kept,"
        " 2 files no artifact places, not read (1 artifacts/<name>/<name>.jpg, 1 artifacts/<uuid>/<name>.png)"
    )


def test_an_artifacts_files_without_its_entry_are_counted_never_read(tmp_path: Path):
    members = {k: v for k, v in cs.frames().items() if k != f"artifacts/{cs.LETTER}/metadata.json"}
    members[f"artifacts/{cs.PACKING}/metadata.json"] = b"{ not json"
    alone = tmp_path / "frames-000.zip"
    with zipfile.ZipFile(alone, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    lines, stored, report = _run(alone)
    assert sorted(line["payload"]["raw_id"] for line in lines) == [f"claude:artifact:{cs.PLANNER}"]
    assert cs.LETTER_PAGE not in stored and cs.PACKING_PAGE not in stored
    said = _said(report, "artifacts")
    assert said.startswith("artifacts: 2 found, 1 lines, 2 skipped (1 a file that does not parse, 1 empty)")
    assert "5 files of artifacts with no entry counted, not read" in said


def test_the_artifacts_part_is_sniffed_by_an_artifacts_metadata_whatever_comes_first(tmp_path: Path):
    alone = tmp_path / "frames-000.zip"
    kit = f"artifacts/{cs.PLANNER}/versions/{cs.PLANNER_NOW}/passage-planner/reference"
    with zipfile.ZipFile(alone, "w") as z:
        for n in range(12):  # the type's reference files come first, as many as the export has
            z.writestr(f"{kit}/page-{n}.json", json.dumps({"page": n}))
        for name, data in cs.frames().items():
            z.writestr(name, data)
    assert claude_export.sniff(alone) and adapters.find(alone) is claude_export
    other = tmp_path / "other" / "frames-000.zip"
    other.parent.mkdir()
    with zipfile.ZipFile(other, "w") as z:
        z.writestr(f"artifacts/{cs.PLANNER}/metadata.json", json.dumps({"slides": []}))
    assert not claude_export.sniff(other)


def test_a_changed_page_is_a_new_version_of_its_artifact(
    lb: Logbook, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    assert _cli(capsys, "add", "claude-export", str(cs.split(tmp_path / "first")))[0] == 0
    later = tmp_path / "later"
    later.mkdir()
    members = cs.frames()
    members[f"artifacts/{cs.PACKING}/versions/{cs.PACKING_NOW}/project/packing.md"] = (
        b"# Packing\n- a spare line\n"
    )
    with zipfile.ZipFile(later / "frames-000.zip", "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    code, out = _cli(capsys, "add", "claude-export", str(later))
    assert (
        code == 0
        and "added 1 lines from claude" in out
        and "  artifacts: 4 found, 1 grown, 2 unchanged" in out
    )
    old, new = _lines(lb, f"claude:artifact:{cs.PACKING}")
    assert new["payload"]["supersedes"] == old["id"]
