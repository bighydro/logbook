"""The Health app's own export (Export All Health Data) → health-sample/v1, through `apple-health`. Every
sample here is invented: Kari's watch, phone and scale in Oslo."""

from __future__ import annotations

import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from test_apple_health import HEART_RATE, STEPS, WEIGHT, _apple, c, q
from test_apple_health import _store as backup_store

from logbook.contrib import adapters
from logbook.contrib.adapters import apple_health, apple_health_export
from logbook.core.store import Logbook

ROOT = Path(__file__).resolve().parents[1]
# as some versions of iOS wrote it: an ATTLIST that never closes, which no XML parser accepts
DOCTYPE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE HealthData [
<!-- HealthKit Export Version: 14 -->
<!ELEMENT HealthData (ExportDate,Me,(Record|Correlation|Workout|ActivitySummary)*)>
<!ATTLIST HealthData
  locale CDATA #REQUIRED
<!ELEMENT ExportDate EMPTY>
]>
"""
WATCH = (
    "&lt;&lt;HKDevice: 0x28{n:07x}&gt;, name:Apple Watch, manufacturer:Apple Inc., model:Watch,"
    " hardware:Watch7,1, software:11.2&gt;"
)
PHONE = (
    "&lt;&lt;HKDevice: 0x281234567&gt;, name:iPhone, manufacturer:Apple Inc., model:iPhone,"
    " hardware:iPhone14,2, software:19.2&gt;"
)
Q = "HKQuantityTypeIdentifier"


def rec(kind: str, start: str, value: object, unit: str = "", end: str | None = None, **more: str) -> str:
    app, device, inside = more.get("app", "Apple Watch"), more.get("device", WATCH), more.get("inside", "")
    named = f' device="{device.format(n=len(start + str(value)))}"' if device else ""
    return (
        f'<Record type="{kind}" sourceName="{app}" sourceVersion="11.2"{named} unit="{unit}"'
        f' creationDate="{start} +0100" startDate="{start} +0100" endDate="{end or start} +0100"'
        f' value="{value}">{inside}</Record>'
    )


def sleep(start: str, end: str, stage: str) -> str:
    zone = '<MetadataEntry key="HKTimeZone" value="Europe/Oslo"/>'
    return rec(
        "HKCategoryTypeIdentifierSleepAnalysis", start, f"HKCategoryValueSleepAnalysis{stage}", end=end,
        inside=zone,
    )  # fmt: skip


def export(*samples: str, exported: str = "2026-03-02 20:00:00") -> str:
    return (
        f'{DOCTYPE}<HealthData locale="nb_NO">\n <ExportDate value="{exported} +0100"/>\n'
        ' <Me HKCharacteristicTypeIdentifierDateOfBirth="1990-01-01"/>\n '
        + "\n ".join(samples)
        + "\n</HealthData>\n"
    )


NIGHT = [
    sleep("2026-03-01 23:00:00", "2026-03-02 01:00:00", "AsleepCore"),
    sleep("2026-03-02 01:00:00", "2026-03-02 02:00:00", "AsleepDeep"),
    sleep("2026-03-02 02:00:00", "2026-03-02 02:05:00", "Awake"),
    sleep("2026-03-02 02:05:00", "2026-03-02 06:35:00", "AsleepREM"),
]
MORNING = [
    rec(f"{Q}StepCount", "2026-03-02 08:00:10", 120, "count"),
    rec(f"{Q}StepCount", "2026-03-02 08:14:59", 80, "count"),
    rec(f"{Q}StepCount", "2026-03-02 08:15:00", 30, "count"),
]
RUN = """<Workout workoutActivityType="HKWorkoutActivityTypeRunning" duration="30.5" durationUnit="min"
 sourceName="Apple Watch" creationDate="2026-03-02 17:31:00 +0100" startDate="2026-03-02 17:00:00 +0100"
 endDate="2026-03-02 17:31:00 +0100">
  <MetadataEntry key="HKTimeZone" value="Europe/Oslo"/>
  <WorkoutStatistics type="HKQuantityTypeIdentifierActiveEnergyBurned" sum="300" unit="Cal"/>
  <WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="5.1" unit="km"/>
  <WorkoutRoute sourceName="Apple Watch"><FileReference path="/workout-routes/a.gpx"/></WorkoutRoute>
</Workout>"""


def _write(folder: Path, text: str, name: str = "export.xml") -> Path:
    path = folder / name
    path.write_bytes(text.encode("utf-8"))
    return path


def _zip(path: Path, text: str, name: str = "export.xml", routes: int = 0) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("apple_health_export/export_cda.xml", "<?xml version='1.0'?><ClinicalDocument/>")
        z.writestr(f"apple_health_export/{name}", text.encode("utf-8"))
        for n in range(routes):
            z.writestr(f"apple_health_export/workout-routes/route_{n}.gpx", "<gpx/>")
    return path


def _run(path: Path, **options: object) -> tuple[list[dict], dict[str, int]]:
    counts: dict[str, int] = {}
    return list(apple_health.run(path, counts=counts, **options)), counts


def _of(tmp_path: Path, *samples: str, **options: str) -> tuple[list[dict], dict[str, int]]:
    return _run(_write(tmp_path, export(*samples, **options)))


# -- what it is -------------------------------------------------------------------------------------------


def test_the_zip_the_folder_and_the_file_give_the_same_lines(tmp_path: Path):
    text = export(*NIGHT, *MORNING, RUN)
    folder = tmp_path / "apple_health_export"
    folder.mkdir()
    file = _write(folder, text)
    _write(folder, "<?xml version='1.0'?><ClinicalDocument/>", "export_cda.xml")
    zipped = _zip(tmp_path / "export.zip", text)
    for path in (file, folder, zipped):
        found = adapters.find(path)
        assert found is not None and found.NAME == "apple-health", path
    assert _run(file) == _run(folder) == _run(zipped)
    assert len(_run(file)[0]) == 7


def test_the_file_is_known_by_its_root_whatever_the_phones_language_calls_it(tmp_path: Path):
    assert apple_health.sniff(_zip(tmp_path / "Eksport.zip", export(*MORNING), name="eksportert.xml"))


def test_another_xml_or_zip_is_not_one(tmp_path: Path):
    assert not apple_health.sniff(_write(tmp_path, "<?xml version='1.0'?><gpx/>", "other.xml"))
    assert not apple_health.sniff(_write(tmp_path, "", "empty.xml"))
    assert not apple_health.sniff(_write(tmp_path, "not a zip", "broken.zip"))
    with zipfile.ZipFile(tmp_path / "cda.zip", "w") as z:
        z.writestr("apple_health_export/export_cda.xml", "<ClinicalDocument/>")
    assert not apple_health.sniff(tmp_path / "cda.zip")
    assert not apple_health.sniff(tmp_path / "missing.zip")


@pytest.mark.parametrize("zipped", [False, True])
def test_a_file_cut_off_in_the_middle_is_said_and_gives_no_line(tmp_path: Path, zipped: bool):
    text = export(*MORNING)[:-60]
    path = _zip(tmp_path / "export.zip", text) if zipped else _write(tmp_path, text)
    with pytest.raises(adapters.Unreadable, match="damaged or cut off"):
        next(apple_health.run(path))


# -- the mapping ------------------------------------------------------------------------------------------


def test_steps_are_summed_into_quarter_hours_as_the_backups_are(tmp_path: Path):
    lines, _ = _of(tmp_path, *reversed(MORNING))
    assert lines[0] == {
        "at": "2026-03-02T07:00:00Z",
        "end": "2026-03-02T07:15:00Z",
        "tz": None,
        "source": "apple-health",
        "kind": "health",
        "tier": 3,
        "payload": {
            "schema": "health-sample/v1",
            "raw_id": "steps:2026-03-02T07:00:00Z:Watch7,1",
            "type": "steps",
            "value": 200,
            "unit": "count",
            "device": "Watch7,1",
            "source_name": "Apple Watch",
            "extra": {"samples": 2},
        },
    }
    assert [ln["payload"]["value"] for ln in lines] == [200, 30]


def test_a_quarter_hour_still_running_waits_for_a_later_export(tmp_path: Path):
    lines, counts = _of(tmp_path, *MORNING, exported="2026-03-02 08:20:00")
    assert [ln["payload"]["value"] for ln in lines] == [200]
    assert counts == {"skipped_open_bucket": 1}


def test_two_devices_are_two_buckets_and_an_app_without_one_goes_by_its_name(tmp_path: Path):
    at = "2026-03-02 08:00:10"
    lines, _ = _of(
        tmp_path,
        rec(f"{Q}StepCount", at, 100, "count"),
        rec(f"{Q}StepCount", at, 90, "count", app="iPhone", device=PHONE),
        rec(f"{Q}StepCount", at, 95, "count", app="Pacer", device=""),
    )
    assert {ln["payload"]["raw_id"].split("Z:")[1]: ln["payload"].get("device") for ln in lines} == {
        "Watch7,1": "Watch7,1",
        "iPhone14,2": "iPhone14,2",
        "Pacer": None,
    }


@pytest.mark.parametrize(
    ("kind", "value", "unit", "type_", "expected", "written"),
    [
        ("BodyMass", "160", "lb", "weight", 72.575, "kg"),
        ("BodyMass", "72.5", "kg", "weight", 72.5, "kg"),
        ("BodyFatPercentage", "0.183", "%", "body_fat_pct", 18.3, "%"),
        ("BodyMassIndex", "22.4", "count", "bmi", 22.4, "kg/m2"),
        ("RestingHeartRate", "58", "count/min", "resting_hr", 58, "bpm"),
        ("HeartRateVariabilitySDNN", "41.25", "ms", "hrv", 41.25, "ms"),
        ("VO2Max", "44.1", "mL/min·kg", "vo2_max", 44.1, "mL/kg/min"),
        ("HeartRate", "61", "count/min", "heart_rate", 61, "bpm"),
        ("DistanceWalkingRunning", "0.5", "mi", "distance", 804.672, "m"),
        ("ActiveEnergyBurned", "41.84", "kJ", "active_energy", 10, "kcal"),
    ],
)
def test_the_phones_units_become_the_profiles(
    tmp_path: Path, kind: str, value: str, unit: str, type_: str, expected: float, written: str
):
    ((line,), counts) = _of(tmp_path, rec(Q + kind, "2026-03-02 08:00:10", value, unit))
    payload = line["payload"]
    assert (payload["type"], payload["value"], payload["unit"], counts) == (type_, expected, written, {})
    if type_ == "weight" and unit == "lb":
        assert payload["extra"] == {"original": {"quantity": 160, "unit": "lb"}}


def test_the_first_heart_rate_of_a_minute_stands_in_whatever_order_they_come(tmp_path: Path):
    beats = [
        rec(f"{Q}HeartRate", f"2026-03-02 08:00:{s}", v, "count/min") for s, v in (("40", 70), ("05", 62))
    ]
    lines, counts = _of(tmp_path, *beats)
    assert [(ln["at"], ln["payload"]["value"]) for ln in lines] == [("2026-03-02T07:00:05Z", 62)]
    assert counts == {"skipped_over_cap": 1}
    assert _of(tmp_path, *reversed(beats))[0] == lines


def test_a_night_is_a_line_per_stage_in_its_own_zone(tmp_path: Path):
    lines, _ = _of(tmp_path, *NIGHT, sleep("2026-03-02 13:00:00", "2026-03-02 13:20:00", "Asleep"))
    assert [(ln["payload"]["stage"], ln["payload"]["value"]) for ln in lines] == [
        ("core", 7200),
        ("deep", 3600),
        ("awake", 300),
        ("rem", 16200),
        ("asleep", 1200),
    ]
    assert {ln["tz"] for ln in lines} == {"Europe/Oslo"}
    assert lines[0]["payload"]["raw_id"] == "sleep:2026-03-01T22:00:00Z:core:Watch7,1"


def test_a_workout_has_its_totals_from_either_place(tmp_path: Path):
    older = (
        '<Workout workoutActivityType="HKWorkoutActivityTypeHighIntensityIntervalTraining" duration="10"'
        ' durationUnit="min" totalDistance="1" totalDistanceUnit="mi" totalEnergyBurned="100"'
        ' totalEnergyBurnedUnit="kcal" sourceName="Apple Watch" startDate="2020-03-02 17:00:00 +0100"'
        ' endDate="2020-03-02 17:10:00 +0100"/>'
    )
    lines, _ = _of(tmp_path, RUN, older)
    assert [ln["payload"]["extra"] for ln in lines] == [
        {"activity": "hiit", "energy_kcal": 100, "distance_m": 1609.344},
        {"activity": "running", "energy_kcal": 300, "distance_m": 5100},
    ]
    assert (lines[1]["payload"]["value"], lines[1]["end"], lines[1]["tz"]) == (
        1830,
        "2026-03-02T16:31:00Z",
        "Europe/Oslo",
    )


def test_an_activity_is_named_as_the_backups_reader_names_it():
    for name in ("Running", "TraditionalStrengthTraining", "MindAndBody", "HighIntensityIntervalTraining"):
        word = apple_health_export._snake(name)
        assert apple_health_export.ACTIVITIES.get(word, word) in apple_health.ACTIVITIES.values()


def test_what_is_left_out_is_counted(tmp_path: Path):
    at = "2026-03-02 08:00:10"
    nested = rec(f"{Q}StepCount", at, 5, "count")
    text = export(
        rec(f"{Q}BloodGlucose", at, 5, "mmol/L"),
        rec(f"{Q}BodyMass", at, 11, "stein"),
        rec(f"{Q}BodyMass", at, "", "kg"),
        rec(f"{Q}BodyMass", "soon", 70, "kg"),
        rec(f"{Q}BodyMass", "1899-01-01 00:00:00", 70, "kg"),
        sleep(at, "2026-03-02 07:00:00", "Asleep"),
        sleep(at, at, "Dreaming"),
        f'<Correlation type="HKCorrelationTypeIdentifierFood">{nested}</Correlation>',
        '<ActivitySummary dateComponents="2026-03-02" activeEnergyBurned="500"/>',
    )
    lines, counts = _run(_zip(tmp_path / "export.zip", text, routes=2))
    assert lines == []
    assert counts == {
        "skipped_type_in_export": 1,
        "skipped_unknown_unit": 1,
        "skipped_no_value": 1,
        "skipped_no_date": 1,
        "skipped_placeholder_date": 1,
        "skipped_bad_span": 1,
        "skipped_unknown_stage": 1,
        "skipped_workout_route": 2,
    }


def test_since_leaves_out_what_is_before_it(tmp_path: Path):
    path = _write(tmp_path, export(*NIGHT, *MORNING))
    assert [ln["at"] for ln in _run(path, since="2026-03-02T07:15:00Z")[0]] == ["2026-03-02T07:15:00Z"]


# -- through the command, and beside a backup -----------------------------------------------------------


def _cli(home: Path, *args: str) -> str:
    done = subprocess.run(
        [sys.executable, "-m", "logbook.cli", *args],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "LOGBOOK_HOME": str(home), "PYTHONPATH": str(ROOT)},
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def test_a_stranger_reads_their_day_back(tmp_path: Path):
    home = tmp_path / "log"
    Logbook.init(home, "Europe/Oslo")
    path = _zip(tmp_path / "export.zip", export(*NIGHT, *MORNING, RUN), routes=1)
    out = _cli(home, "add", str(path))
    assert "added 7 lines from apple-health" in out
    assert "1 workout routes, not read yet" in out
    assert "keep export.zip" in out and "can be deleted" not in out
    assert "added 0 lines" in _cli(home, "add", str(path))
    day = _cli(home, "day", "2026-03-02")
    assert "7 h 30 min · training 31 min" in day and "230 steps" in day, day


BOTH_EXPORT = [
    rec(f"{Q}StepCount", "2026-03-02 08:00:10", 120, "count"),
    rec(f"{Q}HeartRate", "2026-03-02 08:01:00", 62, "count/min"),
    rec(f"{Q}BodyMass", "2026-03-02 07:00:00", 159.8, "lb"),
    sleep("2026-03-01 23:00:00", "2026-03-02 01:00:00", "AsleepCore"),
]


def _backup(tmp_path: Path) -> Path:
    return backup_store(
        tmp_path,
        [
            q(1, STEPS, _apple("2026-03-02T07:00:10Z"), _apple("2026-03-02T07:00:10Z"), 120),
            q(2, HEART_RATE, _apple("2026-03-02T07:01:00Z"), _apple("2026-03-02T07:01:00Z"), 62 / 60),
            q(3, WEIGHT, _apple("2026-03-02T06:00:00Z"), _apple("2026-03-02T06:00:00Z"), 72.484),
            c(4, "2026-03-01T22:00:00Z", "2026-03-02T00:00:00Z", 3),
        ],
    )


@pytest.mark.parametrize("backup_first", [True, False])
def test_a_record_with_both_roads_holds_each_sample_once(tmp_path: Path, backup_first: bool):
    home = tmp_path / "log"
    lb = Logbook.init(home, "Europe/Oslo")
    roads = [_backup(tmp_path), _write(tmp_path, export(*BOTH_EXPORT))]
    first, second = roads if backup_first else reversed(roads)
    assert "added 4 lines" in _cli(home, "add", str(first))
    out = _cli(home, "add", str(second))
    assert "added 0 lines" in out
    word = "a phone backup" if backup_first else "the Health app's export"
    assert f"3 already in the record from {word}" in out
    assert len([ln for ln in lb.lines() if ln["kind"] == "health"]) == 4


def test_another_reading_at_the_same_second_is_kept(tmp_path: Path):
    held = [
        {"at": "2026-03-02T06:00:00Z", "end": None, "payload": {"raw_id": "weight:3", "type": "weight", **p}}
        for p in ({"value": 80, "device": "Watch7,1"}, {"value": 72.5, "device": "iPhone14,2"})
    ]
    path = _write(tmp_path, export(rec(f"{Q}BodyMass", "2026-03-02 07:00:00", 72.5, "kg")))
    lines, counts = _run(path, samples_held=lambda _first, _last: held)
    assert (len(lines), counts) == (1, {})


def test_looking_up_a_batch_of_keys_does_not_walk_the_whole_record(tmp_path: Path):
    """`existing` is asked for thousands of keys at a time against a record of hundreds of thousands."""
    lb = Logbook.init(tmp_path / "log", "Europe/Oslo")
    lb.append_many(_run(_write(tmp_path, export(*MORNING)))[0])
    asked: list[str] = []
    with lb.index() as idx:
        idx.db.set_trace_callback(asked.append)
        assert len(idx.lines_of([("apple-health", "steps:2026-03-02T07:00:00Z:Watch7,1"), ("x", "y")])) == 1
        idx.db.set_trace_callback(None)
        (select,) = [sql for sql in asked if sql.startswith("SELECT b.source")]
        plan = [row[3] for row in idx.db.execute(f"EXPLAIN QUERY PLAN {select}")]
    assert not [step for step in plan if step.startswith("SCAN l")], plan
