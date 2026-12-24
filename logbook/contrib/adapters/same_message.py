"""Which messages of an export the record already holds from another reader of the same network.

One message can reach the record twice: through an app's own export and through Beeper or a phone backup,
each under its own id, so `(source, raw_id)` cannot tell. `not_held` pairs them by what both must agree
on: both the owner's or both not, the same text (white space aside), at most `NEAR_S` apart, and the same
conversation: a name both have for it, or a chat already known to be this one by another message both
hold. One for one, the nearest in time first. When in doubt a message is written: a double can be
retracted, a message left out is not in the record.
"""

from __future__ import annotations

import unicodedata
from bisect import bisect_left
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

NEAR_S = 60  # how far apart one message's time may be in the two sources

Bridged = Callable[[str, str, str], Iterable[Mapping[str, Any]]]  # (network, first day, last day) → lines
Names = Callable[[Mapping[str, Any]], Iterable[object]]  # payload → what it calls the conversation


@dataclass(frozen=True)
class _Held:
    seconds: float
    chat: str
    names: frozenset[str]


def fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def _seconds(at: str) -> float:
    return datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()


def _said(payload: Mapping[str, Any]) -> tuple[bool, str]:
    text = payload.get("text")
    return payload.get("from_me") is True, fold(text) if isinstance(text, str) else ""


def _names(payload: Mapping[str, Any], names: Names) -> frozenset[str]:
    return frozenset(folded for name in names(payload) if name and (folded := fold(str(name))))


def not_held(
    drafts: list[dict[str, Any]], network: str, bridged: Bridged, names: Names
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(the drafts no line of the record holds, those one does). `drafts` oldest first. Two passes over
    the pairs, the nearest in time first: by name, then through the chats the first pass showed to be the
    same conversations."""
    if not drafts:
        return [], []
    first = date.fromisoformat(drafts[0]["at"][:10]) - timedelta(days=1)
    last = date.fromisoformat(drafts[-1]["at"][:10]) + timedelta(days=1)
    held: dict[tuple[bool, str], list[_Held]] = {}
    for line in bridged(network, first.isoformat(), last.isoformat()):
        payload = line.get("payload") or {}
        chat = payload.get("chat") or {}
        held.setdefault(_said(payload), []).append(
            _Held(_seconds(str(line["at"])), str(chat.get("id")), _names(payload, names))
        )
    for lines in held.values():
        lines.sort(key=lambda h: h.seconds)
    pairs: list[tuple[float, int, _Held, tuple[bool, str], int]] = []
    for n, draft in enumerate(drafts):
        said, at = _said(draft["payload"]), _seconds(draft["at"])
        lines = held.get(said, [])
        i = bisect_left(lines, at - NEAR_S, key=lambda h: h.seconds)
        while i < len(lines) and lines[i].seconds <= at + NEAR_S:
            pairs.append((abs(lines[i].seconds - at), n, lines[i], said, i))
            i += 1
    pairs.sort(key=lambda p: (p[0], p[1], p[4]))
    taken: set[tuple[tuple[bool, str], int]] = set()
    out: set[int] = set()
    same: set[tuple[str, str]] = set()  # (conversation, the other source's chat)
    for by_name in (True, False):
        for _apart, n, other, said, i in pairs:
            if n in out or (said, i) in taken:
                continue
            payload = drafts[n]["payload"]
            chat = str(payload["chat"]["id"])
            matches = bool(other.names & _names(payload, names))
            if matches if by_name else (chat, other.chat) in same:
                out.add(n)
                taken.add((said, i))
                same.add((chat, other.chat))
    return (
        [draft for n, draft in enumerate(drafts) if n not in out],
        [draft for n, draft in enumerate(drafts) if n in out],
    )
