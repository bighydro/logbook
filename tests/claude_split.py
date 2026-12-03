"""The Claude apps' data export as it comes now: one zip per part, for the `claude` adapter's tests.

Settings → Privacy → Export data delivers `<part>-000.zip` for each part (a big part goes on in
`-001`, …), downloaded into one folder. `split(folder)` writes Ines Nordmann's (Oslo; she does not
exist) export that way: her conversations (`claude_conversations`), her projects over two zips (the
Solvind project, the Oslo flat with a document given twice, the starter project every account
has), her memories, two sign-ins, one reflection, the parts a later version reads (artifact data,
routines, artifacts) and a part nobody knows (`telemetry-000.zip`). `light_metadata` holds exactly
two files, as the export gives them: `users.json`, the account's profile (with the canaries of
`claude_conversations`), never opened, and `login_history.json`, the sign-ins. Every id is
invented; every address is in a range reserved for documentation."""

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
        "artifact_data-000.zip": {"artifact_data/passages.json": _bytes({"documents": []})},
        "claude_code_cloud-000.zip": {
            "claude_code_cloud/routines.json": _bytes({"claude_code_cloud": []}),
            "claude_code_cloud/routine_runs.json": _bytes({"claude_code_cloud": []}),
        },
        "frames-000.zip": {"frames/empty.json": _bytes([])},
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
