"""The Claude apps' data export as it comes now: one zip per part, for the `claude` adapter's tests.

Settings → Privacy → Export data delivers `<part>-000.zip` for each part (a big part goes on in
`-001`, …), downloaded into one folder. `split(folder)` writes Ines Nordmann's (Oslo; she does not
exist) export that way: her conversations (`claude_conversations`), her projects over two zips (the
Solvind project, the Oslo flat with a document given twice, the starter project every account
has), her memories, two sign-ins, one reflection, what two artifacts stored, two routines (one
whose prompt the export withholds) and their runs, her artifacts (one with an older version, a font
both use, an empty entry and a thumbnail no artifact's id places) and a part nobody knows
(`telemetry-000.zip`). The artifacts' layout inside `frames-000.zip` is this reader's best reading
(`frames/<artifact id>.json`, the files under `frames/<artifact id>/<version id>/`), not a known
one. `light_metadata` holds exactly two files, as the export gives them: `users.json`, the
account's profile (with the canaries of `claude_conversations`), never opened, and
`login_history.json`, the sign-ins. Every id is invented; every address is in a range reserved for
documentation."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

import claude_conversations as cc

FLAT = "0193c1a0-0000-7000-8000-00000000f002"
STARTER = "0193c1a0-0000-7000-8000-00000000f003"
FLAT_NAME = "Oslo flat"
FLAT_TEXT = "Moving into the new flat"
FLAT_PROMPT = "Answer in short lines."
FLAT_DOC = "Kitchen faces the fjord. The boxes go in the cellar, storage room 4."
STARTER_TEXT = "CANARY-starter-project-never-in-the-record"
MEMORY_PATH = "/topics/sailing.md"
MEMORY = "- [stated] Sails a small boat on the Oslofjord\n- [inferred] Plans passages a week ahead"
HOME_PATH = "/topics/home.md"
HOME_MEMORY = "- [stated] Moving into a flat in Oslo"
CONVERSATIONS_MEMORY = "Ines often asks about passages on the Oslofjord and about her brother Ola."
REFLECTION_TITLE = "A month on the water"
REFLECTION_BODY = "You planned three passages and asked about tides more than anything else."
IP_FIRST = "192.0.2.10"
IP_SECOND = "2001:db8::7"
PROFILE_CANARY = "CANARY-account-profile-never-in-the-record"
TELEMETRY = "telemetry-000.zip"
LOGIN_HISTORY = "login_history.json"
USERS = "users.json"
# artifact data: what two artifacts stored, never interpreted
PASSAGES = "0193c1a0-0000-7000-8000-0000000aa001"
DINNER = "0193c1a0-0000-7000-8000-0000000aa002"
# routines: one with its prompt, one whose prompt the export withholds, and their runs
TIDES = "routine_01TIDESexample000000"
BUDGET = "routine_01BUDGETexample00000"
TIDES_NAME = "Morning tide check"
TIDES_PROMPT = "Check the tide table for Drøbak and tell me when to leave on Saturday."
BUDGET_NAME = "Weekly flat budget"
WITHHELD = "CANARY-withheld-prompt-never-in-the-record"
SESSION_ONE = "session_01RUNexample0000000001"
SESSION_TWO = "session_01RUNexample0000000002"
# artifacts (frames): the passage planner with two versions, a packing list, and an empty entry
PLANNER = "0193c1a0-0000-7000-8000-0000000fa001"
PLANNER_OLD = "0193c1a0-0000-7000-8000-0000000fb001"
PLANNER_NOW = "0193c1a0-0000-7000-8000-0000000fb002"
PACKING = "0193c1a0-0000-7000-8000-0000000fa002"
PACKING_NOW = "0193c1a0-0000-7000-8000-0000000fb003"
PLANNER_PAGE = b"<!doctype html><title>Passage planner</title><p>Drobak, Saturday 09:00</p>"
OLD_PAGE = b"<!doctype html><title>Passage planner</title><p>first draft</p>"
FONT = bytes(range(256)) * 4  # one font, used by both artifacts: stored once
PHOTO = b"\xff\xd8\xff\xe0 synthetic jpeg"
PACKING_PAGE = b"# Packing\n- gloves\n- tide table\n"


def _bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def flat(**more: Any) -> dict[str, Any]:
    p: dict[str, Any] = {
        "uuid": FLAT,
        "name": FLAT_NAME,
        "description": FLAT_TEXT,
        "is_private": True,
        "is_starter_project": False,
        "prompt_template": FLAT_PROMPT,
        "created_at": cc.stamp(-3 * 86400),
        "updated_at": cc.stamp(-2 * 86400),
        "creator": {"uuid": cc.ACCOUNT, "full_name": cc.OWNER_NAME},
        "docs": [
            {
                "uuid": f"{FLAT[:-4]}d001",
                "filename": "floorplan-notes.md",
                "content": FLAT_DOC,
                "created_at": cc.stamp(-3 * 86400),
            },
            {
                "uuid": f"{FLAT[:-4]}d002",
                "filename": "floorplan-copy.md",
                "content": FLAT_DOC,
                "created_at": cc.stamp(-3 * 86400),
            },
        ],
    }
    p.update(more)
    return p


def starter() -> dict[str, Any]:
    return {
        "uuid": STARTER,
        "name": "How to use Claude",
        "description": STARTER_TEXT,
        "is_private": False,
        "is_starter_project": True,
        "prompt_template": "",
        "created_at": cc.stamp(-30 * 86400),
        "updated_at": cc.stamp(-30 * 86400),
        "creator": {"uuid": cc.ACCOUNT, "full_name": cc.OWNER_NAME},
        "docs": [],
    }


def memories(**more: Any) -> dict[str, Any]:
    m: dict[str, Any] = {
        "conversations_memory": CONVERSATIONS_MEMORY,
        "memory_files": [
            {"path": MEMORY_PATH, "content": MEMORY, "updated_at": cc.stamp(3600)},
            {"path": HOME_PATH, "content": HOME_MEMORY, "updated_at": cc.stamp(7200)},
        ],
        "account_uuid": cc.ACCOUNT,
    }
    m.update(more)
    return m


def sign_ins() -> dict[str, Any]:
    return {
        "login_events": [
            {
                "account_uuid": cc.ACCOUNT,
                "timestamp": cc.stamp(-600),
                "ip_address": IP_FIRST,
                "user_agent": {
                    "browser_family": "Firefox",
                    "browser_version": "140.0",
                    "os_family": "Linux",
                    "os_version": "",
                    "device_family": "Other",
                },
                "method": "magic_link",
                "location_info": {"country": "NO", "region": "Oslo", "city": "Oslo"},
            },
            {
                "account_uuid": cc.ACCOUNT,
                "timestamp": cc.stamp(86000),
                "ip_address": IP_SECOND,
                "user_agent": {
                    "browser_family": "Mobile Safari",
                    "os_family": "iOS",
                    "device_family": "iPhone",
                },
                "method": "google",
                "location_info": {"country": "NO"},
            },
            {"account_uuid": cc.ACCOUNT, "timestamp": None, "method": "google"},
        ]
    }


def feedback(items: list[Any] | None = None) -> dict[str, Any]:
    return {
        "account_uuid": cc.ACCOUNT,
        "reflections": [
            {
                "period": "2026-03",
                "content": {
                    "hero_title": REFLECTION_TITLE,
                    "hero_body": REFLECTION_BODY,
                    "period": "2026-03",
                    "about_your_time": ["Passages", "Presents"],
                    "expanding_your_skills": ["Tide tables"],
                    "stats": [{"label": "conversations", "value": 2}],
                    "topics": ["sailing"],
                    "worth_thinking_about": ["A winter berth"],
                },
                "created_at": cc.stamp(30 * 86400),
                "updated_at": cc.stamp(30 * 86400),
            }
        ],
        "feedback": items or [],
    }


def artifact_data() -> dict[str, dict[str, Any]]:
    """Two artifacts' stored documents, by the file each is in; `data` is the artifact's own."""
    return {
        PASSAGES: {
            "documents": [
                {
                    "collection": "passages",
                    "id": "p1",
                    "created_at": cc.stamp(100),
                    "updated_at": cc.stamp(200),
                    "data": {"at": "09:00", "lands": "Drøbak", "note": "leave on the ebb"},
                },
                {
                    "collection": "passages",
                    "id": "p2",
                    "created_at": cc.stamp(300),
                    "updated_at": cc.stamp(400),
                    "data": {"at": "14:00", "lands": "Oslo", "note": "home"},
                },
            ]
        },
        DINNER: {
            "documents": [
                {
                    "collection": "dinners",
                    "id": "d1",
                    "created_at": cc.stamp(500),
                    "updated_at": cc.stamp(600),
                    "data": {
                        "at": "19:00",
                        "date": "2026-03-07",
                        "loc": "the flat",
                        "name": "Housewarming",
                        "note": "bring chairs",
                        "guests": {"ola-nordmann": True, "kari-nordmann": False},
                    },
                },
                {
                    "collection": "settings",
                    "id": "s1",
                    "created_at": cc.stamp(500),
                    "updated_at": cc.stamp(550),
                    "data": {"theme": "dark"},
                },
            ]
        },
    }


def routines() -> dict[str, Any]:
    return {
        "claude_code_cloud": [
            {
                "routine_id": TIDES,
                "agent_id": None,
                "name": TIDES_NAME,
                "prompt": TIDES_PROMPT,
                "prompt_withheld": False,
                "enabled": True,
                "schedule": {"cron": "0 6 * * 6", "run_once_at": None},
                "created_at": cc.stamp(1000),
                "updated_at": cc.stamp(1100),
                "ended_at": None,
            },
            {
                "routine_id": BUDGET,
                "agent_id": "agent_01example",
                "name": BUDGET_NAME,
                "prompt": WITHHELD,
                "prompt_withheld": True,
                "enabled": False,
                "schedule": {"cron": None, "run_once_at": cc.stamp(9000)},
                "created_at": cc.stamp(2000),
                "updated_at": cc.stamp(9500),
                "ended_at": cc.stamp(9500),
            },
        ]
    }


def routine_runs() -> dict[str, Any]:
    return {
        "claude_code_cloud": [
            {
                "routine_id": TIDES,
                "scheduled_for": cc.stamp(3600),
                "started_at": cc.stamp(3605),
                "finished_at": cc.stamp(3700),
                "status": "completed",
                "session_id": SESSION_ONE,
            },
            {
                "routine_id": BUDGET,
                "scheduled_for": cc.stamp(9000),
                "started_at": None,
                "finished_at": None,
                "status": "failed",
                "session_id": SESSION_TWO,
            },
            {
                "routine_id": TIDES,
                "scheduled_for": None,
                "started_at": None,
                "finished_at": None,
                "status": "skipped",
                "session_id": "",
            },
        ]
    }


def frames() -> dict[str, bytes]:
    """The artifacts as this reader reads the part: `frames/<artifact id>.json` and each version's
    files under `frames/<artifact id>/<version id>/`; an empty entry and a thumbnail no id places."""
    planner = {
        "id": PLANNER,
        "kind": "html",
        "visibility": "private",
        "versions": [
            {
                "id": PLANNER_OLD,
                "title": "Passage planner",
                "description": "first draft",
                "created_at": cc.stamp(100),
            },
            {
                "id": PLANNER_NOW,
                "title": "Passage planner",
                "description": "Tides and times for Saturday",
                "created_at": cc.stamp(700),
            },
        ],
        "owner_account": cc.ACCOUNT,
        "updated_at": cc.stamp(700),
        "active_version": PLANNER_NOW,
    }
    packing = {
        "id": PACKING,
        "kind": "markdown",
        "visibility": "shared",
        "versions": [
            {"id": PACKING_NOW, "title": "Packing list", "description": "", "created_at": cc.stamp(800)}
        ],
        "owner_account": cc.ACCOUNT,
        "updated_at": cc.stamp(800),
        "active_version": PACKING_NOW,
    }
    return {
        f"frames/{PLANNER}.json": _bytes(planner),
        f"frames/{PLANNER}/{PLANNER_NOW}/index.html": PLANNER_PAGE,
        f"frames/{PLANNER}/{PLANNER_NOW}/fonts/inter.woff2": FONT,
        f"frames/{PLANNER}/{PLANNER_NOW}/chart.jpg": PHOTO,
        f"frames/{PLANNER}/{PLANNER_OLD}/index.html": OLD_PAGE,
        f"frames/{PACKING}.json": _bytes(packing),
        f"frames/{PACKING}/{PACKING_NOW}/index.md": PACKING_PAGE,
        f"frames/{PACKING}/{PACKING_NOW}/inter.woff2": FONT,
        "frames/0193c1a0-0000-7000-8000-0000000fa003.json": _bytes([]),
        "frames/thumbnails/0193c1a0-0000-7000-8000-0000000fc001.jpg": PHOTO,
    }


def profile() -> list[dict[str, Any]]:
    """The account's profile as `light_metadata` holds it (`users.json`): never opened."""
    return [{**cc.users()[0], "full_name": PROFILE_CANARY}]


def _zip(file: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(name, data)
    return file


def parts(
    chats: list[Any] | None = None,
    projects: list[dict[str, Any]] | None = None,
    memory: dict[str, Any] | None = None,
) -> dict[str, dict[str, bytes]]:
    """Each zip of the export by its name, and its members."""
    every = projects if projects is not None else [*cc.projects(), flat(), starter()]
    first, rest = every[:1], every[1:]
    return {
        "conversations-000.zip": {
            "conversations.json": _bytes(cc.conversations() if chats is None else chats)
        },
        "projects-000.zip": {f"projects/{p['uuid']}.json": _bytes(p) for p in first},
        "projects-001.zip": {f"projects/{p['uuid']}.json": _bytes(p) for p in rest},
        "memories-000.zip": {"memories.json": _bytes(memories() if memory is None else memory)},
        "light_metadata-000.zip": {
            USERS: _bytes(profile()),
            LOGIN_HISTORY: _bytes(sign_ins()),
        },
        "feedback-000.zip": {"feedback.json": _bytes(feedback())},
        "artifact_data-000.zip": {f"{name}.json": _bytes(data) for name, data in artifact_data().items()},
        "claude_code_cloud-000.zip": {
            "claude_code_cloud/routines.json": _bytes(routines()),
            "claude_code_cloud/routine_runs.json": _bytes(routine_runs()),
        },
        "frames-000.zip": frames(),
        TELEMETRY: {"events.json": _bytes({"events": []})},
    }


def split(folder: Path, **given: Any) -> Path:
    """The export in `folder`, one zip per part as downloaded."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, members in parts(**given).items():
        if members:
            _zip(folder / name, members)
    return folder


def one(folder: Path, name: str, **given: Any) -> Path:
    """One part's zip alone, in `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    return _zip(folder / name, parts(**given)[name])
