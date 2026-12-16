"""`logbook videos index`: every recording of every tape in the order of time (RFC 0040, amendment of
2026-12-16, part 7). A reader: it writes nothing.

A recording is a scene of a file's latest inference (`videos infer` under its latest key), as
`review video` reads them. Its date and its place are each the owner's, when a standing attribution of
that scene gives it (`confirmed`), else the standing draft's proposal (`proposed`), unless a standing no
refused that proposal, and else none. Dated recordings come first, by the date's first day, then its
last, then the tape's place in the folder, then the start on the tape; the recordings with no date
follow, by tape and start. This is the order a player walks, from the first recording to the last.
A scene a later inference no longer cuts the same way is not listed; its attribution stands (RFC 0040
§4 rule 5) and `review video --answered` shows it."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from ..core.store import Logbook, retractions
from . import video_review, videos

CONFIRMED, PROPOSED = "confirmed", "proposed"


@dataclass(frozen=True)
class Entry:
    """One recording of the index."""

    video: videos.Video
    ref: str
    n: int
    start: float
    end: float
    when: Mapping[str, Any] | None
    when_status: str | None
    place: Mapping[str, Any] | None
    place_status: str | None
    card: Mapping[str, Any] | None
    draft: str

    def key(self) -> tuple[Any, ...]:
        tape = (self.video.order(), self.start)
        if self.when is None:
            return (1, "", "", *tape)
        return (0, str(self.when.get("from")), str(self.when.get("to")), *tape)

    def to_json(self) -> dict[str, Any]:
        return {
            "tape": self.video.name,
            "video": self.video.id,
            "scene": self.ref,
            "n": self.n,
            "start_s": self.start,
            "end_s": self.end,
            "date": None if self.when is None else {**self.when, "status": self.when_status},
            "place": None if self.place is None else {**self.place, "status": self.place_status},
            "card": self.card,
            "draft": self.draft,
        }


def read(lb: Logbook) -> list[Entry]:
    """Every recording of every tape, oldest first; those with no date last, by tape and start."""
    with lb.index() as idx:
        gone = set(retractions(idx.retractions()))
        listed = videos.standing_videos(
            video_review._opened(lb, idx.by_kind(videos.KIND)), gone, idx.superseded(videos.KIND)
        )
        scene_drafts = [
            d for d in video_review._opened(lb, idx.by_kind(videos.DRAFT_KIND)) if videos.is_scene_draft(d)
        ]
        attributions = video_review._opened(lb, idx.by_kind(videos.ATTRIBUTION_KIND))
        noes = video_review._opened(lb, idx.by_kind(videos.NO_KIND))
    answered = {
        ref: line
        for line in video_review._standing(attributions, gone)
        if (ref := video_review._ref(line)) is not None
        and (line.get("payload") or {}).get("schema") == videos.ATTRIBUTION_SCHEMA
    }
    refused: dict[str, list[Any]] = {}
    for line in video_review._standing(
        [n for n in noes if (n.get("payload") or {}).get("schema") == videos.NO_SCHEMA], gone
    ):
        no = (line.get("payload") or {}).get("proposal")
        refused.setdefault(str(video_review._ref(line)), []).append(no)
    by_video = {v.id: v for v in listed}
    latest: dict[str, str] = {}
    newest: dict[str, Any] = {}
    for line in sorted(scene_drafts, key=lambda line: int(line["seq"])):
        scene = videos.scene_of(line)
        if scene is None or scene[0] not in by_video or str(line["id"]) in gone:
            continue
        extra = (line.get("payload") or {}).get("extra")
        latest[scene[0]] = str(extra.get("inference")) if isinstance(extra, dict) else ""
        newest[str((line.get("payload") or {})["subject"][0])] = line
    entries = list(_entries(newest, latest, by_video, answered, refused))
    return sorted(entries, key=Entry.key)


def _entries(
    newest: Mapping[str, Any],
    latest: Mapping[str, str],
    by_video: Mapping[str, videos.Video],
    answered: Mapping[str, Any],
    refused: Mapping[str, list[Any]],
) -> Iterator[Entry]:
    for ref, line in newest.items():
        scene = videos.scene_of(line)
        assert scene is not None
        payload = line.get("payload") or {}
        extra: dict[str, Any] = payload["extra"] if isinstance(payload.get("extra"), dict) else {}
        if str(extra.get("inference")) != latest.get(scene[0]):
            continue  # a scene of an earlier inference only
        proposal = extra.get("proposal") if isinstance(extra.get("proposal"), dict) else None
        if proposal is not None and proposal in refused.get(ref, []):
            proposal = None
        bound = (answered[ref].get("payload") or {}) if ref in answered else {}
        when, when_status = _part(bound, proposal, "when")
        place, place_status = _part(bound, proposal, "place")
        info: dict[str, Any] = extra["scene"] if isinstance(extra.get("scene"), dict) else {}
        card = extra.get("card") if isinstance(extra.get("card"), dict) else None
        yield Entry(
            by_video[scene[0]],
            ref,
            int(info.get("n") or 0),
            scene[1],
            scene[2],
            when,
            when_status,
            place,
            place_status,
            card,
            str(line["id"]),
        )


def _part(
    bound: Mapping[str, Any], proposal: Mapping[str, Any] | None, name: str
) -> tuple[Mapping[str, Any] | None, str | None]:
    if isinstance(bound.get(name), dict):
        return bound[name], CONFIRMED
    if proposal is not None and isinstance(proposal.get(name), dict):
        return proposal[name], PROPOSED
    return None, None


def to_json(entries: list[Entry]) -> dict[str, Any]:
    return {
        "recordings": [e.to_json() for e in entries],
        "dated": sum(1 for e in entries if e.when is not None),
        "undated": sum(1 for e in entries if e.when is None),
    }


def lines(entries: list[Entry]) -> Iterator[str]:
    """The index as text: one recording a line, its date and place each marked."""
    for n, e in enumerate(entries, 1):
        date = f"{video_review._when_text(e.when)} ({e.when_status})" if e.when is not None else "no date"
        named = (e.place.get("label") or e.place.get("id")) if e.place is not None else None
        place = f" · {named} ({e.place_status})" if e.place is not None else ""
        card = f" · card: {' / '.join(str(x) for x in e.card.get('lines') or [])}" if e.card else ""
        yield f"{n:4}  {date}{place} · {e.video.name} {videos.span(e.start, e.end)}{card}"
    dated = sum(1 for e in entries if e.when is not None)
    yield f"{len(entries)} recordings, {dated} with a date, {len(entries) - dated} without"
