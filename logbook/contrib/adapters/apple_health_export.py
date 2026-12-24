"""Apple Health's own export (*Health app → your picture → Export All Health Data*) → health-sample/v1.

Not an adapter (no NAME): `apple_health` calls in here from its `sniff` and `run`, so a sample has the
source `apple-health` whichever road it came by. The export is a zip holding one folder,
`apple_health_export/`, with

    export.xml              every sample; the file's name is in the phone's language, so it is told by
                            its root element, `<HealthData>`
    export_cda.xml          the same again as a clinical document: not read
    workout-routes/*.gpx    where a workout went: not read, counted
    electrocardiograms/     not read, counted

Input is the zip, the unzipped folder or the XML file. The XML is read as a stream, whatever its size,
from its root element on: the document type Apple writes before it has been malformed in some versions
of iOS, and skipping it also means that no entity is ever declared. A file cut off in the middle raises
`Unreadable` before a line is yielded.

    <Record type="HKQuantityTypeIdentifierStepCount" sourceName="Apple Watch" device="<<HKDevice: 0x…>,
            name:Apple Watch, manufacturer:Apple Inc., model:Watch, hardware:Watch7,1, software:11.2>"
            unit="count" startDate="2026-03-02 08:00:10 +0100" endDate="…" value="120"/>
    <Workout workoutActivityType="HKWorkoutActivityTypeRunning" duration="30" durationUnit="min" …>
        <MetadataEntry key="HKTimeZone" value="Europe/Oslo"/>
        <WorkoutStatistics type="HKQuantityTypeIdentifierActiveEnergyBurned" sum="300" unit="kcal"/>
    </Workout>

Only the root's own children are samples; a `Record` inside a `Correlation` is written again beside it.
`ActivitySummary` (daily totals) and `Me` (birth date, sex, blood type) are not read.

A value is in the unit the owner's phone shows, named by `unit`, and is converted to the profile's
(`UNITS`); the value as exported goes under `extra.original` when that changed it. A unit this version
does not know is counted, never guessed. A percentage is exported as a fraction and written times 100.

The rules are those of the backup's reader (RFC 0014): counted types in quarter-hour buckets per
device, the first heart rate of a minute per device, a line per sleep stage and per workout. The export
is grouped by type and not by time, so all of it is read before the first line. A quarter hour that had not
ended when the export was made is left out and counted: a bucket is written once, and a later
export has all of it.

`device` is the hardware the export names (`Watch7,1`); a sample without one has its app's name as
`source_name` only. A bucket's `raw_id` is the backup's, `<type>:<bucket start>:<device>`, so a record that
has both roads holds it once. The export has no identifier for a sample, so any other `raw_id` is
`<type>:<start>:<device>` (a sleep stage: `sleep:<start>:<stage>:<device>`); `not_held` leaves out what
the record has from a backup, and `raw_id` lets the backup's reader do the same the other way round.
A stamp carries the offset of the day of the export, never a zone, so `tz` is the workout's or night's own
`HKTimeZone` when it has one, else None and the record's applies. No network.
"""

from __future__ import annotations

import re
import time
import zipfile
import zlib
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import IO, Any
from xml.parsers import expat

from . import Unreadable
from .health_export import count, number, rounded, stamp

SOURCE = "apple-health"
SCHEMA = "health-sample/v1"
ROOT = b"<HealthData"
HEAD = 1 << 18  # how far into a file its root element may start (Apple's document type is about 10 KB)
CHUNK = 1 << 20
PROGRESS_EVERY = 1_000_000
BUCKET_S = 15 * 60
EPOCH, SECOND = datetime(1970, 1, 1, tzinfo=UTC), timedelta(seconds=1)
PLACEHOLDER_BEFORE = (datetime(1900, 1, 1, tzinfo=UTC) - EPOCH) // SECOND
READ_ERRORS = (OSError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error, NotImplementedError)

Held = Callable[[str, str], Iterable[Mapping[str, Any]]]  # (first day, last day) → the record's lines
Progress = Callable[[int, int, float], None]

QUANTITY, CATEGORY = "HKQuantityTypeIdentifier", "HKCategoryTypeIdentifier"
SLEEP = f"{CATEGORY}SleepAnalysis"
TYPES = {
    f"{QUANTITY}StepCount": "steps",
    f"{QUANTITY}DistanceWalkingRunning": "distance",
    f"{QUANTITY}ActiveEnergyBurned": "active_energy",
    f"{QUANTITY}BasalEnergyBurned": "basal_energy",
    f"{QUANTITY}FlightsClimbed": "flights_climbed",
    f"{QUANTITY}HeartRate": "heart_rate",
    f"{QUANTITY}RestingHeartRate": "resting_hr",
    f"{QUANTITY}HeartRateVariabilitySDNN": "hrv",
    f"{QUANTITY}BodyMass": "weight",
    f"{QUANTITY}BodyFatPercentage": "body_fat_pct",
    f"{QUANTITY}BodyMassIndex": "bmi",
    f"{QUANTITY}VO2Max": "vo2_max",
}
BUCKETED = frozenset({"steps", "distance", "active_energy", "basal_energy", "flights_climbed"})
_LENGTH = {"m": 1.0, "km": 1000.0, "cm": 0.01, "mi": 1609.344, "yd": 0.9144, "ft": 0.3048}
_ENERGY = {"kcal": 1.0, "Cal": 1.0, "cal": 0.001, "kJ": 1 / 4.184, "J": 1 / 4184}
_RATE = {"count/min": 1.0, "count/s": 60.0}
_TIME = {"s": 1.0, "min": 60.0, "hr": 3600.0, "ms": 0.001}
UNITS: dict[str, tuple[str, dict[str, float]]] = {  # type → its unit, and what each exported unit is in it
    "steps": ("count", {"count": 1.0}),
    "flights_climbed": ("count", {"count": 1.0}),
    "distance": ("m", _LENGTH),
    "active_energy": ("kcal", _ENERGY),
    "basal_energy": ("kcal", _ENERGY),
    "heart_rate": ("bpm", _RATE),
    "resting_hr": ("bpm", _RATE),
    "hrv": ("ms", {"ms": 1.0, "s": 1000.0}),
    "weight": ("kg", {"kg": 1.0, "g": 0.001, "lb": 0.45359237, "st": 6.35029318}),
    "body_fat_pct": ("%", {"%": 100.0}),
    "bmi": ("kg/m2", {"count": 1.0}),
    "vo2_max": ("mL/kg/min", {"mL/min·kg": 1.0, "ml/(kg*min)": 1.0, "mL/kg*min": 1.0, "mL/kg·min": 1.0}),
}
STAGES = {
    "InBed": "in_bed",
    "Asleep": "asleep",
    "AsleepUnspecified": "asleep",
    "Awake": "awake",
    "AsleepCore": "core",
    "AsleepDeep": "deep",
    "AsleepREM": "rem",
}
STAGE_PREFIX = "HKCategoryValueSleepAnalysis"
ACTIVITY_PREFIX = "HKWorkoutActivityType"
ACTIVITIES = {"high_intensity_interval_training": "hiit"}  # Apple's word → the backup reader's; else as it is
WORKOUT_DISTANCE = f"{QUANTITY}Distance"  # …WalkingRunning, …Cycling, …Swimming: whichever the workout has
_HARDWARE = re.compile(r"hardware:(.+?)(?:, \w+:|>?$)")


# -- the export: a zip, a folder or the XML file --------------------------------------------------------


@dataclass(frozen=True)
class _Export:
    """Where the samples are, and how many files beside them this reader leaves."""

    path: Path
    member: str | None  # the zip's member; None when `path` is the XML itself
    routes: int = 0
    ecgs: int = 0

    def open(self) -> IO[bytes]:
        if self.member is None:
            return self.path.open("rb")
        return _Member(self.path, self.member)  # type: ignore[return-value]


class _Member:
    """A zip's member that closes the zip with itself (Windows deletes no open file)."""

    def __init__(self, path: Path, name: str):
        self._zip = zipfile.ZipFile(path)
        try:
            self._file = self._zip.open(name)
        except BaseException:
            self._zip.close()
            raise

    def read(self, n: int = -1) -> bytes:
        return self._file.read(n)

    def close(self) -> None:
        self._file.close()
        self._zip.close()


def find(path: Path) -> _Export | None:
    """The export at `path`, or None when it is none. Never raises."""
    path = Path(path)
    try:
        if path.is_dir():
            for file in sorted(path.glob("*.[xX][mM][lL]")):
                if file.is_file() and _is_health(_Export(file, None)):
                    beside = [f.relative_to(path).parts for f in path.glob("*/*") if f.is_file()]
                    return _Export(file, None, *_left(beside))
            return None
        if not path.is_file():
            return None
        if path.suffix.lower() == ".xml":
            export = _Export(path, None)
            return export if _is_health(export) else None
        if path.suffix.lower() != ".zip":
            return None
        with zipfile.ZipFile(path) as z:
            names = [PurePosixPath(i.filename).parts for i in z.infolist() if not i.is_dir()]
        names = [parts for parts in names if parts and parts[0] != "__MACOSX"]
        for parts in names:
            if len(parts) <= 2 and parts[-1].lower().endswith(".xml"):
                export = _Export(path, "/".join(parts), *_left(p[-2:] for p in names))
                if _is_health(export):
                    return export
    except (*READ_ERRORS, KeyError, ValueError):
        return None
    return None


def _left(files: Iterable[tuple[str, ...]]) -> tuple[int, int]:
    """(workout routes, electrocardiograms) among `files`, each its folder and its name."""
    pairs = [p for p in files if len(p) == 2]
    return (
        sum(name.lower().endswith(".gpx") for _folder, name in pairs),
        sum(folder == "electrocardiograms" and name.lower().endswith(".csv") for folder, name in pairs),
    )


def _is_health(export: _Export) -> bool:
    with closing(export.open()) as fh:
        return _root(fh) is not None


def _root(fh: IO[bytes]) -> bytes | None:
    """What was read of `fh` from its root element on, when that is `<HealthData>`."""
    head = b""
    while len(head) < HEAD:
        more = fh.read(1 << 14)
        head += more
        at = head.find(ROOT)
        if at >= 0:
            return head[at:]
        if not more or not head.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
            return None
    return None


# -- reading --------------------------------------------------------------------------------------------


@dataclass
class _Sample:
    """One sample that is a line of its own."""

    type: str
    start: int  # seconds since 1970, UTC
    end: int | None
    value: int | float
    device: str | None
    app: str | None
    tz: str | None = None
    stage: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class _Read:
    """What the file holds, gathered before a line is made of it."""

    counts: dict[str, int]
    exported: int | None = None  # when the export was made
    samples: list[_Sample] = field(default_factory=list)
    # (type, bucket start, device slot) → [sum, samples, device, app]
    buckets: dict[tuple[str, int, str], list[Any]] = field(default_factory=dict)
    # (minute, device slot) → (start, bpm, exported, unit, device, app): the first of the minute
    beats: dict[tuple[int, str], tuple[Any, ...]] = field(default_factory=dict)
    devices: dict[str, str | None] = field(default_factory=dict)

    def when(self, text: str | None) -> int | None:
        """`2026-03-02 08:00:10 +0100` as seconds since 1970; None when it is no such stamp."""
        try:
            parsed = datetime.fromisoformat((text or "").strip().replace(" +", "+").replace(" -", "-"))
            return (parsed - EPOCH) // SECOND if parsed.tzinfo is not None else None
        except (ValueError, OverflowError):
            return None

    def hardware(self, text: str | None) -> str | None:
        if not text:
            return None
        text = re.sub(r"0x[0-9a-fA-F]+", "", text)  # an address, another for each sample
        if text not in self.devices:
            found = _HARDWARE.search(text)
            self.devices[text] = found[1].strip() or None if found else None
        return self.devices[text]

    def span(self, a: Mapping[str, str]) -> tuple[int, int | None] | None:
        """A sample's start and end; None, counted, when its start is none."""
        start = self.when(a.get("startDate"))
        if start is None:
            count(self.counts, "skipped_no_date")
            return None
        if start < PLACEHOLDER_BEFORE:
            count(self.counts, "skipped_placeholder_date")
            return None
        return start, self.when(a.get("endDate"))


def _parse(export: _Export, read: _Read, progress: Progress | None) -> None:
    """The export's samples into `read`. Raises `Unreadable` when the file ends or breaks midway."""
    parser = expat.ParserCreate()
    parser.buffer_text = True
    depth, seen, taken = 0, 0, 0
    began = time.monotonic()
    held: tuple[str, dict[str, str]] | None = None  # the root's child now open
    zone: str | None = None
    totals: list[dict[str, str]] = []

    def opened(name: str, a: dict[str, str]) -> None:
        nonlocal depth, held, zone, totals
        depth += 1
        if depth == 2:
            held, zone, totals = (name, a), None, []
        elif depth == 3 and name == "MetadataEntry" and a.get("key") == "HKTimeZone":
            zone = _zone(a.get("value"))
        elif depth == 3 and name == "WorkoutStatistics":
            totals.append(a)

    def closed(_name: str) -> None:
        nonlocal depth, held, seen
        depth -= 1
        if depth != 1 or held is None:
            return
        name, a = held
        held = None
        if name == "ExportDate":
            read.exported = read.when(a.get("value"))
        elif name == "Record":
            _record(a, zone, read)
        elif name == "Workout":
            _workout(a, zone, totals, read)
        else:
            return
        seen += 1
        if progress is not None and seen % PROGRESS_EVERY == 0:
            progress(seen, taken, time.monotonic() - began)

    parser.StartElementHandler = opened
    parser.EndElementHandler = closed
    try:
        with closing(export.open()) as fh:
            chunk = _root(fh)
            if chunk is None:
                raise Unreadable(f"{export.path.name} is not an Apple Health export; nothing read")
            while chunk:
                taken += len(chunk)
                parser.Parse(chunk, False)
                chunk = fh.read(CHUNK)
            parser.Parse(b"", True)
    except (expat.ExpatError, *READ_ERRORS) as e:
        raise Unreadable(
            f"{export.path.name} is damaged or cut off ({e}); nothing read. Export it from the phone again"
        ) from e


def _record(a: dict[str, str], zone: str | None, read: _Read) -> None:
    kind = a.get("type", "")
    if kind == SLEEP:
        _sleep(a, zone, read)
        return
    type_ = TYPES.get(kind)
    if type_ is None:
        count(read.counts, "skipped_type_in_export")
        return
    span = read.span(a)
    if span is None:
        return
    start, _end = span
    exported = number(a.get("value"))
    if exported is None:
        count(read.counts, "skipped_no_value")
        return
    unit = a.get("unit", "")
    factor = UNITS[type_][1].get(unit)
    if factor is None:
        count(read.counts, "skipped_unknown_unit")
        return
    device, app = read.hardware(a.get("device")), a.get("sourceName", "").strip() or None
    slot = _slot(device, app)
    if type_ in BUCKETED:
        bucket = read.buckets.setdefault((type_, start - start % BUCKET_S, slot), [0.0, 0, device, app])
        bucket[0] += exported * factor
        bucket[1] += 1
        return
    if type_ == "heart_rate":
        key = (start // 60, slot)
        first = read.beats.get(key)
        if first is not None:
            count(read.counts, "skipped_over_cap")
        if first is None or start < first[0]:
            read.beats[key] = (start, rounded(exported * factor), exported, unit, device, app)
        return
    sample = _Sample(type_, start, None, rounded(exported * factor), device, app, zone)
    if factor != 1:
        sample.extra["original"] = {"quantity": rounded(exported), "unit": unit}
    read.samples.append(sample)


def _sleep(a: dict[str, str], zone: str | None, read: _Read) -> None:
    span = read.span(a)
    if span is None:
        return
    start, end = span
    stage = STAGES.get(a.get("value", "").removeprefix(STAGE_PREFIX))
    if stage is None:
        count(read.counts, "skipped_unknown_stage")
    elif end is None or end < start:
        count(read.counts, "skipped_bad_span")
    else:
        device, app = read.hardware(a.get("device")), a.get("sourceName", "").strip() or None
        read.samples.append(_Sample("sleep", start, end, end - start, device, app, zone, stage))


def _workout(a: dict[str, str], zone: str | None, totals: list[dict[str, str]], read: _Read) -> None:
    span = read.span(a)
    if span is None:
        return
    start, end = span
    if end is None or end < start:
        count(read.counts, "skipped_bad_span")
        return
    lasted = _in(a.get("duration"), a.get("durationUnit", "min"), _TIME)
    device, app = read.hardware(a.get("device")), a.get("sourceName", "").strip() or None
    sample = _Sample("workout", start, end, end - start if lasted is None else lasted, device, app, zone)
    activity = _snake(a.get("workoutActivityType", "").removeprefix(ACTIVITY_PREFIX))
    if activity:
        sample.extra["activity"] = ACTIVITIES.get(activity, activity)
    # iOS 15 and before put the totals on the workout, later ones in its statistics
    energy = _in(a.get("totalEnergyBurned"), a.get("totalEnergyBurnedUnit", ""), _ENERGY)
    distance = _in(a.get("totalDistance"), a.get("totalDistanceUnit", ""), _LENGTH)
    for total in totals:
        kind = total.get("type", "")
        if energy is None and kind == f"{QUANTITY}ActiveEnergyBurned":
            energy = _in(total.get("sum"), total.get("unit", ""), _ENERGY)
        elif distance is None and kind.startswith(WORKOUT_DISTANCE):
            distance = _in(total.get("sum"), total.get("unit", ""), _LENGTH)
    if energy is not None:
        sample.extra["energy_kcal"] = energy
    if distance is not None:
        sample.extra["distance_m"] = distance
    read.samples.append(sample)


def _in(text: str | None, unit: str, factors: Mapping[str, float]) -> int | float | None:
    value, factor = number(text), factors.get(unit)
    return None if value is None or value < 0 or factor is None else rounded(value * factor)


def _snake(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def _zone(name: str | None) -> str | None:
    """A `HKTimeZone` that looks like an IANA name, else None, as the backup's reader takes one."""
    name = (name or "").strip()
    return name if name and " " not in name and ("/" in name or name == "UTC") else None


def _slot(device: str | None, app: str | None) -> str:
    """The device's place in a `raw_id`: the hardware, else the app that wrote the sample, else `-`."""
    return device or app or "-"


# -- lines ------------------------------------------------------------------------------------------------


def run(
    export: _Export,
    since: str | None,
    counts: dict[str, int],
    tier: int,
    held: Held | None = None,
    progress: Progress | None = None,
) -> Iterator[dict[str, Any]]:
    """The export's lines in `at` order, a month at a time against what the record `held` of it."""
    read = _Read(counts)
    _parse(export, read, progress)
    if export.routes:
        count(counts, "skipped_workout_route", export.routes)
    if export.ecgs:
        count(counts, "skipped_ecg", export.ecgs)
    month: list[dict[str, Any]] = []
    for draft in _lines(read, tier):
        if since and draft["at"] < since:
            continue
        if month and month[0]["at"][:7] != draft["at"][:7]:
            yield from not_held(month, held, counts)
            month = []
        month.append(draft)
    yield from not_held(month, held, counts)


def _lines(read: _Read, tier: int) -> Iterator[dict[str, Any]]:
    order: list[tuple[int, str, str, Any]] = []
    for (type_, start, slot), bucket in read.buckets.items():
        if read.exported is not None and start + BUCKET_S > read.exported:
            count(read.counts, "skipped_open_bucket")
            continue
        order.append((start, type_, slot, bucket))
    for (_minute, slot), beat in read.beats.items():
        order.append((beat[0], "heart_rate", slot, beat))
    for sample in read.samples:
        slot = _slot(sample.device, sample.app)
        order.append((sample.start, sample.type, f"{sample.stage}:{slot}" if sample.stage else slot, sample))
    order.sort(key=lambda o: o[:3])
    for start, type_, slot, made in order:
        end: int | None = None
        tz = stage = None
        extra: dict[str, Any] = {}
        if isinstance(made, _Sample):
            end, value, device, app, tz, stage = (
                made.end, made.value, made.device, made.app, made.tz, made.stage,
            )  # fmt: skip
            extra = made.extra
        elif type_ == "heart_rate":
            _start, value, exported, unit, device, app = made
            if UNITS[type_][1][unit] != 1:
                extra = {"original": {"quantity": rounded(exported), "unit": unit}}
        else:
            total, samples, device, app = made
            end, value, extra = start + BUCKET_S, rounded(total), {"samples": samples}
        at = _at(start)
        payload: dict[str, Any] = {
            "schema": SCHEMA,
            "raw_id": f"{type_}:{at}:{slot}",
            "type": type_,
            "value": value,
            "unit": UNITS[type_][0] if type_ in UNITS else "s",
        }
        for name, given in (("stage", stage), ("device", device), ("source_name", app), ("extra", extra)):
            if given:
                payload[name] = given
        yield {
            "at": at,
            "end": _at(end) if end is not None else None,
            "tz": tz,
            "source": SOURCE,
            "kind": "health",
            "tier": tier,
            "payload": payload,
        }


def _at(seconds: int) -> str:
    return stamp(EPOCH + timedelta(seconds=seconds))


# -- the same sample by the other road ------------------------------------------------------------------


def not_held(
    drafts: list[dict[str, Any]], held: Held | None, counts: dict[str, int]
) -> Iterator[dict[str, Any]]:
    """The drafts, `at` order, that the record has not got from a backup: a line under the store's own
    number (`weight:1042`) with the same type, span, stage and value, and no other device named."""
    if held is None or not drafts:
        yield from drafts
        return
    first = datetime.fromisoformat(drafts[0]["at"]).date() - timedelta(days=1)
    last = datetime.fromisoformat(drafts[-1]["at"]).date() + timedelta(days=1)
    stored: dict[tuple[Any, ...], list[Mapping[str, Any]]] = {}
    for line in held(first.isoformat(), last.isoformat()):
        payload = line.get("payload") or {}
        if _numbered(str(payload.get("raw_id"))):
            stored.setdefault(_same(line), []).append(payload)
    for draft in drafts:
        payload = draft["payload"]
        if any(_agree(payload, other) for other in stored.get(_same(draft), ())):
            count(counts, "skipped_held_from_backup")
            continue
        yield draft


def _numbered(raw_id: str) -> bool:
    parts = raw_id.split(":")
    return len(parts) > 1 and parts[1].isdigit()


def _same(line: Mapping[str, Any]) -> tuple[Any, ...]:
    payload = line["payload"]
    return payload.get("type"), line.get("at"), line.get("end"), payload.get("stage")


def _agree(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    a, b = one.get("device"), other.get("device")
    if a and b and a != b:
        return False
    x, y = one.get("value"), other.get("value")
    if not isinstance(x, int | float) or not isinstance(y, int | float):
        return False
    return abs(x - y) <= max(0.01, abs(y) * 0.005)  # rounding on the way through another unit


def raw_id(draft: Mapping[str, Any]) -> str | None:
    """The `raw_id` an export gives the sample a backup's `draft` is; None for a bucket, which has the
    same one."""
    payload = draft["payload"]
    if payload["type"] in BUCKETED:
        return None
    slot = _slot(payload.get("device"), payload.get("source_name"))
    stage = f"{payload['stage']}:" if payload.get("stage") else ""
    return f"{payload['type']}:{draft['at']}:{stage}{slot}"
