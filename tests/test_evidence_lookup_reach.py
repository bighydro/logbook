"""What is attached to a stay is found without scanning back by the record's longest span.

`stays._EvidenceLookup.attached(start, end)` counts the evidence inside a stay: a line with no end when
its instant is inside, a line with an end when the two spans overlap. It used to start its search the
longest span of the whole record before the stay's start, so one recording of 75 days made every stay
of a long record look at 75 days of evidence (on a real record: 21,524 stays, 95 seconds). Now the
lines with no end are found by their instant alone, and the lines with an end are kept in groups of
like length, each searched back by its own longest. The counts are what the test on every line gives.

Synthetic instants only; nobody is named."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

from logbook.core import stays
from logbook.core.stays import Evidence

T0 = datetime(2020, 1, 1, tzinfo=UTC)
KINDS = stays.EVIDENCE
LENGTHS = (
    None,
    0,
    60,
    3600,
    86_400,
    30 * 86_400,
    -120,
)  # no end, an instant, …, a month, one that ends early


def _every(evidence: list[Evidence], start: datetime, end: datetime) -> dict[str, int]:
    """The definition: the test on every line."""
    counts: dict[str, int] = {}
    for e in evidence:
        inside = start <= e.at <= end if e.end is None else e.at <= end and e.end >= start
        if inside:
            counts[e.kind] = counts.get(e.kind, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: KINDS.index(kv[0])))


def _evidence(rng: random.Random, n: int) -> list[Evidence]:
    out = []
    for _ in range(n):
        at = T0 + timedelta(seconds=rng.randrange(0, 400 * 86_400))
        length = rng.choice(LENGTHS)
        end = (
            None
            if length is None
            else at + timedelta(seconds=length + (rng.randrange(0, 50) if length else 0))
        )
        out.append(Evidence(at, end, rng.choice(KINDS)))
    return out


def test_the_counts_are_what_the_test_on_every_line_gives() -> None:
    rng = random.Random(11)
    evidence = _evidence(rng, 3000)
    lookup = stays._EvidenceLookup(evidence)
    for _ in range(400):
        start = T0 + timedelta(seconds=rng.randrange(-86_400, 401 * 86_400))
        end = start + timedelta(seconds=rng.choice((0, 30, 3600, 9 * 3600, 3 * 86_400, 40 * 86_400)))
        assert lookup.attached(start, end) == _every(evidence, start, end), (start, end)
    exact = evidence[17]
    assert lookup.attached(exact.at, exact.at) == _every(evidence, exact.at, exact.at), "the edges are inside"


def test_no_evidence_and_one_kind() -> None:
    assert stays._EvidenceLookup([]).attached(T0, T0 + timedelta(hours=1)) == {}
    one = [Evidence(T0 + timedelta(minutes=5), None, KINDS[0])]
    assert stays._EvidenceLookup(one).attached(T0, T0 + timedelta(hours=1)) == {KINDS[0]: 1}


def test_one_long_recording_does_not_make_every_stay_look_back_by_its_length() -> None:
    """A point of evidence every 45 seconds for 75 days, and one recording that runs the 75 days: an
    hour's stay looks at the hour's points and the one recording, not at 75 days of points."""
    points = [Evidence(T0 + timedelta(seconds=45 * i), None, KINDS[0]) for i in range(144_000)]
    long = Evidence(T0, T0 + timedelta(days=75), KINDS[-1])
    lookup = stays._EvidenceLookup([*points, long])
    start = T0 + timedelta(days=70)
    end = start + timedelta(hours=1)
    assert lookup.attached(start, end) == {KINDS[0]: 81, KINDS[-1]: 1}
    assert lookup.examined(start, end) <= 100, "the hour's 81 points and the recording"
