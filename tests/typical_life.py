"""An invented life for the typical year's tests and pictures: Kari Nordmann of Oslo, who does not exist,
with a day in the record for nearly every day of eight years. Everything here is made up."""

from __future__ import annotations

import random
from datetime import date, timedelta

Point = tuple[float, float]
Points = list[tuple[str, float, float, str]]

OSLO, BERGEN, NICE = (59.91, 10.75), (60.39, 5.32), (43.70, 7.26)
COPENHAGEN, ROME, TOKYO, LISBON = (55.68, 12.57), (41.90, 12.49), (35.68, 139.69), (38.72, -9.14)
LONDON, STOCKHOLM, PARIS, VIENNA = (51.47, -0.45), (59.65, 17.92), (48.86, 2.35), (48.21, 16.37)
PRAGUE, BERLIN, CAPE_TOWN, SYDNEY = (50.08, 14.44), (52.52, 13.40), (-33.93, 18.42), (-33.87, 151.21)
YEARS = range(2018, 2026)


class Life:
    """The days of somebody at home every day, until `stay` says otherwise."""

    def __init__(self, years: range = YEARS, home: Point = OSLO, source: str = "photo") -> None:
        self.at: dict[str, Point] = {}
        self.source = source
        day = date(years[0], 1, 1)
        while day.year <= years[-1]:
            self.at[day.isoformat()] = home
            day += timedelta(days=1)

    def stay(self, at: Point, start: str, n: int = 1) -> Life:
        for i in range(n):
            self.at[(date.fromisoformat(start) + timedelta(days=i)).isoformat()] = at
        return self

    def every(self, at: Point, month_day: str, n: int = 1, years: range = YEARS) -> Life:
        for y in years:
            self.stay(at, f"{y}-{month_day}", n)
        return self

    def forget(self, start: str, n: int = 1) -> Life:
        for i in range(n):
            self.at.pop((date.fromisoformat(start) + timedelta(days=i)).isoformat(), None)
        return self

    def points(self) -> Points:
        return [(d, lat, lon, self.source) for d, (lat, lon) in sorted(self.at.items())]


def busy() -> Life:
    """Kari with a habit for most of the rules: midsummer in Bergen and then Copenhagen, August in Nice,
    Christmas in London, work in Stockholm, and more borders in the last years than in the first."""
    kari = Life()
    kari.every(BERGEN, "06-21", 4).every(COPENHAGEN, "06-27", 3).every(NICE, "08-03", 10)
    kari.every(LONDON, "12-22", 6, range(2020, 2026)).every(BERGEN, "02-07", 3)
    for year, where, on in (
        (2018, ROME, "03-30"),
        (2019, LISBON, "04-19"),
        (2020, VIENNA, "04-11"),
        (2021, PRAGUE, "04-02"),
        (2022, PARIS, "04-15"),
        (2023, BERLIN, "04-07"),
        (2024, ROME, "03-29"),
        (2025, STOCKHOLM, "04-18"),
    ):
        kari.stay(where, f"{year}-{on}", 4)
    dice = random.Random(3)
    for year in YEARS:  # Stockholm for work, one night, more often every year
        for _visit in range(2 if year < 2022 else 6):
            month = dice.choice((1, 3, 5, 9, 10))
            kari.stay(STOCKHOLM, f"{year}-{month:02d}-{dice.randrange(3, 27):02d}", 1)
    for year in (2024, 2025):  # a weekend across the border, twice a month but in November
        for month in (1, 2, 3, 5, 7, 9, 10):
            for week in (0, 2):
                first = date(year, month, 1)
                saturday = first + timedelta(days=(5 - first.weekday()) % 7 + 7 * week)
                kari.stay(COPENHAGEN, saturday.isoformat(), 2)
    kari.stay(TOKYO, "2022-10-04", 6).stay(SYDNEY, "2022-10-10", 8).stay(LISBON, "2022-10-19", 3)
    kari.stay(PRAGUE, "2022-10-22", 2).stay(CAPE_TOWN, "2023-01-04", 40)
    # some days have no photo, and most of them are weekdays
    for n, day in enumerate(sorted(kari.at)):
        if date.fromisoformat(day).weekday() != 5 and n % 9 in (2, 5, 7) and kari.at[day] == OSLO:
            kari.forget(day)
    return kari
