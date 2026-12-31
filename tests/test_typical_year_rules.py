"""The later rules of the typical year (`logbook.contrib.typical_year`), each where it speaks and where its
second look keeps it quiet. The lives are invented (`typical_life`)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from typical_life import (
    BERGEN,
    BERLIN,
    CAPE_TOWN,
    COPENHAGEN,
    LISBON,
    LONDON,
    NICE,
    OSLO,
    PARIS,
    PRAGUE,
    ROME,
    STOCKHOLM,
    SYDNEY,
    TOKYO,
    VIENNA,
    YEARS,
    Life,
    busy,
)

from logbook.contrib import typical_year as ty


def _said(rule: object, life: Life) -> list[str]:
    return [f.text for f in rule(ty.table(life.points()))]  # type: ignore[operator]


def test_easter_is_computed() -> None:
    known = ("2019-04-21", "2020-04-12", "2021-04-04", "2022-04-17", "2024-03-31", "2038-04-25")
    assert all(ty._easter(int(day[:4])) == day for day in known)


def test_a_feast_has_a_home_after_four_years_in_a_row() -> None:
    life = Life().every(LONDON, "12-23", 3, range(2021, 2026))
    assert _said(ty.feasts, life) == ["Christmas Eve has found a home: near London, 5 years in a row."]
    assert _said(ty.feasts, life.forget("2023-12-24")) == [], "an unknown year ends the run"
    assert _said(ty.feasts, Life()) == [], "at home every year is no finding"
    moved = Life().every(LONDON, "12-24", 1, range(2018, 2025))
    assert _said(ty.feasts, moved) == [], "a feast that is elsewhere now is not pointed out"


def test_easter_never_found_a_home() -> None:
    places = (ROME, LISBON, VIENNA, PRAGUE, PARIS, BERLIN, LONDON, STOCKHOLM)
    life = Life()
    for year, at in zip(YEARS, places, strict=True):
        life.stay(at, ty._easter(year))
    assert _said(ty.easter, life) == ["Easter never found a home: 8 different places in 8 years."]
    assert _said(ty.easter, Life()) == []
    for year in (2018, 2019, 2020):
        life.forget(ty._easter(year))
    assert _said(ty.easter, life) == [], "five known Easters are too few"


def test_the_first_of_january_in_several_countries() -> None:
    life = Life().stay(ROME, "2019-01-01", 2).stay(LONDON, "2020-01-01", 2).stay(PARIS, "2021-01-01", 2)
    assert _said(ty.new_year, life) == ["In 8 years you have spent 1 January in 4 different countries."]
    assert _said(ty.new_year, Life().stay(ROME, "2019-01-01", 2)) == []


def test_a_month_has_a_script() -> None:
    life = Life().every(BERGEN, "06-10", 3).every(COPENHAGEN, "06-20", 3)
    assert _said(ty.month_script, life) == [
        "June has a script: first near Bergen, then near Copenhagen, all 8 years."
    ]
    for year in (2019, 2021):
        life.stay(OSLO, f"{year}-06-10", 3).stay(BERGEN, f"{year}-06-25", 3)
    assert _said(ty.month_script, life) == [], "twice the other way round is no script"


def test_the_places_of_every_year_are_the_exception() -> None:
    life = Life().every(BERGEN, "06-10", 3).every(COPENHAGEN, "09-20", 2)
    assert _said(ty.every_year_spots, life) == [], "the only two places there are"
    for n, at in enumerate((ROME, LISBON, VIENNA, PRAGUE)):
        life.stay(at, f"{2019 + n}-03-10", 2)
    (text,) = _said(ty.every_year_spots, life)
    assert text == (
        "Only 2 places away from home are in every one of your 8 years: near Bergen and near Copenhagen."
    )


def test_the_month_you_stay() -> None:
    life = Life()
    for month in (m for m in range(1, 13) if m != 11):
        life.every(COPENHAGEN, f"{month:02d}-12", 2)
    assert _said(ty.quiet_month, life) == ["In November you stay in your own country: all 8 years."]
    assert _said(ty.quiet_month, Life().every(COPENHAGEN, "05-12", 2)) == [], "one trip a year: eleven such"
    rare = Life()
    for month in (m for m in range(1, 13) if m != 11):
        rare.every(COPENHAGEN, f"{month:02d}-12", 2, range(2018, 2020))
    assert _said(ty.quiet_month, rare) == [], "somebody abroad this seldom misses a month by luck"


def test_the_year_starts_moving() -> None:
    life = Life().every(BERGEN, "02-07", 3).every(NICE, "08-03", 9)
    assert _said(ty.first_move, life) == ["Your year starts moving around 7 February: four years in a row."]
    unknown = Life().every(BERGEN, "02-07", 3).forget("2024-01-20", 18)
    assert _said(ty.first_move, unknown) == [], "nobody knows what came before that trip"
    often = Life()
    for month in range(1, 13):
        for day in (4, 14, 24):
            often.every(BERGEN, f"{month:02d}-{day:02d}", 2)
    assert _said(ty.first_move, often) == [], "who leaves every week starts early every year"


def _camera(life: Life, weekday: int) -> Life:
    for n, day in enumerate(sorted(life.at)):
        if date.fromisoformat(day).weekday() != weekday and n % 2:
            life.forget(day)
    return life


def test_the_camera_has_a_day() -> None:
    assert _said(ty.camera_day, _camera(Life(), 5)) == [
        "Saturday is your camera day: first of the week in all 8 years."
    ]
    assert _said(ty.camera_day, Life()) == [], "every day alike"
    track = _camera(Life(source="track"), 5)
    assert _said(ty.camera_day, track) == [], "a track says nothing about a camera"


def test_the_way_travelled_most() -> None:
    life = Life()
    for month in range(1, 13, 2):
        life.every(BERGEN, f"{month:02d}-12", 3)
    assert _said(ty.corridor, life) == [
        "The way you travel most is between home and the Bergen area: 96 times."
    ]
    for month in range(2, 13, 2):
        life.every(COPENHAGEN, f"{month:02d}-12", 3)
    assert _said(ty.corridor, life) == [], "two ways alike"


def test_laps_and_the_equator_leave_a_wrong_point_out() -> None:
    life = Life()
    for year in range(2019, 2025):
        life.stay(SYDNEY, f"{year}-02-01", 9)
    assert _said(ty.laps, life) == ["The straight lines between your days go around the Earth 4 times."]
    assert _said(ty.equator, life) == ["You have crossed the equator at least 12 times."]
    strays = Life()
    for n in range(8):  # eight wrong points, each in a place of its own
        strays.stay((-20.0 - n, -110.0 - 3 * n), f"{2018 + n}-05-05")
    assert _said(ty.laps, strays) == [] and _said(ty.equator, strays) == []


def test_the_year_with_the_fewest_countries_still_has_five() -> None:
    life = Life()
    for n, at in enumerate((COPENHAGEN, ROME, LONDON, PARIS, BERLIN)):
        life.every(at, f"{3 + n:02d}-10", 2)
    assert _said(ty.fewest, life) == ["No year in your record has fewer than 6 countries."]
    life.stay(OSLO, "2020-03-10", 2)
    assert _said(ty.fewest, life) == ["Even in 2020, the year with the fewest, you were in 5 countries."]
    life.stay(OSLO, "2020-04-10", 2)
    assert _said(ty.fewest, life) == []


def test_half_of_the_stays_at_home() -> None:
    life = Life()
    day = date(2023, 1, 6)
    while day.year < 2026:
        life.stay(BERGEN, day.isoformat(), 2)
        day += timedelta(days=7)
    assert _said(ty.home_stays, life) == ["Half of your stays at home end within 5 days."]
    for n, known in enumerate(sorted(life.at)):
        if n % 3 == 0:
            life.forget(known)
    assert _said(ty.home_stays, life) == [], "a year with a third of its days missing is not full"


def _weekends(life: Life, year: int, every: int) -> None:
    saturday = date(year, 1, 1) + timedelta(days=(5 - date(year, 1, 1).weekday()) % 7)
    while saturday.year == year:
        life.stay(COPENHAGEN, saturday.isoformat(), 1)
        saturday += timedelta(days=7 * every)


def test_weekends_cross_borders_more_often() -> None:
    life = Life()
    for year in YEARS:
        _weekends(life, year, 13 if year < 2024 else 4)
    assert _said(ty.weekend_borders, life) == [
        "One in 4 of your weekends crosses a border now, one in 13 before."
    ]
    steady = Life()
    for year in YEARS:
        _weekends(steady, year, 6)
    assert _said(ty.weekend_borders, steady) == []


def test_the_longest_time_in_one_country_has_shrunk() -> None:
    life = Life().every(COPENHAGEN, "07-01", 2, range(2018, 2022))
    for year in range(2022, 2026):
        for month in range(1, 13):
            life.stay(COPENHAGEN, f"{year}-{month:02d}-12", 2)
    (text,) = _said(ty.shorter_stretches, life)
    assert text == "Your longest time in one country has shrunk from 182 days a year to 29."
    assert _said(ty.shorter_stretches, Life().every(COPENHAGEN, "07-01", 2)) == []


def test_the_last_whole_month_in_one_country() -> None:
    life = Life()
    for year in (2024, 2025):
        for month in range(1, 13):
            life.stay(COPENHAGEN, f"{year}-{month:02d}-12", 2)
    assert _said(ty.whole_month, life) == ["Your last whole month in one country was December 2023."]
    life.forget("2023-12-05", 10)
    assert _said(ty.whole_month, life) == [], "a month half known may have had a border in it"
    assert _said(ty.whole_month, Life()) == []


def test_the_first_year_with_home_in_every_month() -> None:
    life = Life().every(ROME, "03-01", 31, range(2018, 2025))
    assert _said(ty.all_months, life) == ["2025 is the first year with Norway in every month."]
    assert _said(ty.all_months, life.stay(OSLO, "2020-03-09", 1)) == [], "2020 had it too"


def test_the_month_with_the_most_countries() -> None:
    life = Life().stay(ROME, "2022-10-02", 2).stay(PARIS, "2022-10-05", 2).stay(LONDON, "2022-10-08", 2)
    assert _said(ty.fullest_month, life) == [
        "In October 2022 you were in 4 countries, more than in any other month."
    ]
    life.stay(ROME, "2023-05-02", 2).stay(PARIS, "2023-05-05", 2).stay(LONDON, "2023-05-08", 2)
    assert _said(ty.fullest_month, life) == [], "two months alike"


def test_a_winter_skipped() -> None:
    life = Life().stay(CAPE_TOWN, "2022-11-28", 94)
    assert _said(ty.skipped_winter, life) == [
        "Not one of 90 days in the winter of 2022 to 2023 was north of Madrid."
    ]
    south = Life(home=TOKYO).stay(CAPE_TOWN, "2022-11-28", 94)
    assert _said(ty.skipped_winter, south) == [], "somebody who never winters up there skips nothing"


def test_a_busy_life_has_many_sentences_and_a_quiet_one_few() -> None:
    found = ty.findings(ty.table(busy().points()))
    assert len(found) >= 15
    assert [f.group for f in found] == sorted(
        (f.group for f in found), key=[title for title, _rules in ty.GROUPS].index
    )
    assert len({f.text for f in found}) == len(found)
    assert ty.findings(ty.table(Life().points())) == [], "at home every day: nothing is made up"


@pytest.mark.parametrize("rule", ty.RULES)
def test_every_rule_reads_a_thin_table(rule: object) -> None:
    """Four years with photos on a few days, one a country no table knows: no rule stumbles."""
    life = Life(range(2022, 2026))
    for n, day in enumerate(sorted(life.at)):
        if n % 11:
            life.forget(day)
    life.stay((0.0, -140.0), "2023-05-05", 2)
    _said(rule, life)
