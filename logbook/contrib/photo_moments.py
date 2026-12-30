"""A photo moment: the photos taken together, and the one derived note that says what is in them.

Two hundred photos of a day are some twenty things the owner stopped for. A **photo moment** is a run of
photos of one local day with no pause over `PAUSE` and no step over `STEP_KM`; in the air, where every
second is a step, only the pause cuts. It is finer than a moment of the photo review (`journey_photos`,
half an hour and a kilometre: one thing to choose from), and it is not a moment of the timeline
(`core.moments`: a stay). Every photo that is the owner's to show is in exactly one, whatever the day and
however many libraries hold it (`journey_photos.shots`); videos, screenshots, received and hidden files
are in none.

`logbook derive descriptions moments` (`labs.describe_moments`) has a local vision model look at a few
photos of each and writes one `note/v1` line, `source` `SOURCE`. This module is what the readers need of
it and what the producer shares with them: the cut, which photos to look at, the shape of the line and
which of several stands. No model code, no socket.

**Who, where and what was going on are never in the line.** The model is told none of it and may not
guess. A reader joins them from the record when it reads (`people_on`, the stay the moment lies in), so a
face named next year is on a moment described today, and nothing said of a person is a model's guess."""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import timedelta
from typing import Any

from ..core import stays
from ..core.chain import Line, is_sealed
from . import journey_photos
from .journey_photos import Shot

SOURCE = "photo-moment"
KIND = "note"
SCHEMA = "note/v1"
TIER = 2  # RFC 0010: a note is tier 2, MUST
PAUSE = timedelta(seconds=200)
STEP_KM = 0.15
AFOOT = timedelta(seconds=60)  # a step is one only when more than this passed: a phone's position jumps
FLYING_KMH = 200.0
LOOKS = 3  # photos of one moment a model looks at, at most
MARK = ":moment:"  # in the `raw_id`, between the first photo line's id and the digest of them all


# -- the cut ----------------------------------------------------------------------------------------------


def cut(found: Iterable[Shot]) -> list[list[Shot]]:
    """`found`, oldest first, cut into photo moments; a photo set aside (`Shot.aside`) is in none."""
    out: list[list[Shot]] = []
    fix: Shot | None = None  # the moment's last photo with a position
    for shot in found:
        if shot.aside is not None:
            continue
        last = out[-1][-1] if out else None
        if last is None or shot.day != last.day or shot.instant - last.instant > PAUSE or _away(fix, shot):
            out.append([])
            fix = None
        out[-1].append(shot)
        if shot.where is not None:
            fix = shot
    return out


def _away(fix: Shot | None, shot: Shot) -> bool:
    """Whether `shot` was taken somewhere else than `fix`: a step on the ground, not a flight's."""
    if fix is None or fix.where is None or shot.where is None:
        return False
    passed = shot.instant - fix.instant
    km = journey_photos._km(fix.where, shot.where)
    if passed <= AFOOT or km <= STEP_KM:
        return False
    return km / (passed.total_seconds() / 3600) <= FLYING_KMH


# -- which photos to look at --------------------------------------------------------------------------------


def looks(moment: Sequence[Shot], drawn: Collection[str], most: int = LOOKS) -> list[Shot]:
    """The photos of a moment to look at, oldest first, at most `most`: one of each view, a view being a
    burst (`journey_photos.bursts`) cut again where faces come or go or the phone is turned, since the
    plate and then the table around it are seconds apart. A favourite stands for its view, else the
    middle one. Of more views than `most`, the favourites', then evenly from the first to the last. Only
    a photo whose pixels are here (`drawn`, line ids) is looked at."""
    chosen: list[Shot] = []
    for view in _views(moment):
        here = [s for s in view if s.on(drawn)]
        if here:
            chosen.append(next((s for s in here if s.favourite), here[len(here) // 2]))
    if len(chosen) <= most:
        return chosen
    kept = [s for s in chosen if s.favourite][:most]
    rest = [s for s in chosen if s not in kept]
    left = most - len(kept)
    if left == 1:
        kept.append(rest[len(rest) // 2])
    elif left > 1:
        kept += [rest[round(n * (len(rest) - 1) / (left - 1))] for n in range(left)]
    return sorted(kept, key=lambda s: (s.instant, s.id))


def _views(moment: Sequence[Shot]) -> list[list[Shot]]:
    out: list[list[Shot]] = []
    for burst in journey_photos.bursts(moment):
        last: tuple[bool, bool | None] | None = None
        for shot in burst:
            seen = (bool(shot.first("people", "faces")), _upright(shot))
            if last is None or seen != last:
                out.append([])
            out[-1].append(shot)
            last = seen
    return out


def _upright(shot: Shot) -> bool | None:
    width, height = shot.first("width"), shot.first("height")
    if not isinstance(width, int | float) or not isinstance(height, int | float):
        return None
    return height > width


# -- the line -----------------------------------------------------------------------------------------------


def ids_of(moment: Sequence[Shot]) -> list[str]:
    """Every photo line of a moment, a photo two libraries hold with both its lines, in time order."""
    return [i for shot in moment for i in shot.ids]


def raw_id_of(ids: Sequence[str]) -> str:
    """The dedupe key of a moment's note: its first photo line, and the digest of all of them, so the same
    photos are described once and a moment that grew is another."""
    return f"{ids[0]}{MARK}{hashlib.sha256(chr(10).join(sorted(ids)).encode('utf-8')).hexdigest()[:16]}"


def is_moment(line: Mapping[str, Any]) -> bool:
    """A `note/v1` line `derive descriptions moments` wrote."""
    return line.get("kind") == KIND and line.get("source") == SOURCE and bool(photos_of(line))


def _about(line: Mapping[str, Any]) -> Mapping[str, Any]:
    payload = line.get("payload")
    extra = payload.get("extra") if isinstance(payload, dict) else None
    about = extra.get("moment") if isinstance(extra, dict) and extra.get("derived") is True else None
    return about if isinstance(about, dict) else {}


def photos_of(line: Mapping[str, Any]) -> list[str]:
    """The photo line ids a moment's note is about; none for any other line, or one sealed here."""
    found = _about(line).get("photos")
    return [i for i in found if isinstance(i, str)] if isinstance(found, list) else []


def looked_of(line: Mapping[str, Any]) -> list[str]:
    """The photo line ids the model looked at."""
    found = _about(line).get("looked")
    return [i for i in found if isinstance(i, str)] if isinstance(found, list) else []


def count_of(line: Mapping[str, Any]) -> int:
    """How many photos the moment has, a photo two libraries hold once."""
    n = _about(line).get("count")
    return n if isinstance(n, int) and not isinstance(n, bool) else len(photos_of(line))


def said(line: Mapping[str, Any]) -> tuple[str, list[str], list[str]]:
    """What the model saw: the sentences, the visible things, the words it could read."""
    payload = line.get("payload") or {}
    extra = payload.get("extra") or {}

    def listed(key: str) -> list[str]:
        found = extra.get(key)
        return [s for s in found if isinstance(s, str)] if isinstance(found, list) else []

    return " ".join(listed("seen")), listed("things"), listed("words")


def standing(lines: Iterable[Line], retracted: Collection[str] = ()) -> list[Line]:
    """The moments' notes that stand among `lines`, in time order: not retracted, not superseded, and the
    last written for each photo, so two moments that became one when a late photo arrived are one."""
    found = [x for x in lines if is_moment(x) and str(x["id"]) not in retracted and not is_sealed(x)]
    found.sort(key=lambda x: int(x["seq"]))
    replaced = {(x.get("payload") or {}).get("supersedes") for x in found}
    owner = {i: str(x["id"]) for x in found for i in photos_of(x)}
    kept = [
        x
        for x in found
        if str(x["id"]) not in replaced and any(owner[i] == str(x["id"]) for i in photos_of(x))
    ]
    return sorted(kept, key=lambda x: (str(x["at"]), int(x["seq"])))


def until_of(line: Mapping[str, Any]) -> str | None:
    """When the moment's last photo was taken; None when it is the first."""
    found = _about(line).get("until")
    return found if isinstance(found, str) and stays.instant(found) is not None else None
