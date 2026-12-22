"""`Airports.nearest` and `Airports.within` beyond the nine cells: a radius over `CELL_KM` searches the
band of one-degree cells the radius can reach, not every airport of the table, and answers exactly what
the scan of the whole table answered: the same airport (of two equally near, the later row), the same
list in the same order. `rollup countries` asks for the nearest airport within 300 km of every night;
on a long record the scan was two fifths of its time.

Points over the whole globe, the poles and the date line among them; radii on both sides of the cell
search. The table is the built-in one with two rows added at one point (an override's case)."""

from __future__ import annotations

import random

import pytest

from logbook.core.flights import Airport, Airports, distance_km

RADII = (8.0, 100.0, 150.0, 300.0, 1000.0, 5000.0, 30000.0)


def _table() -> Airports:
    airports = Airports.load()
    airports._add(Airport("QQA", "QQQA", "Twin A", 10.0, 20.0, "Europe/Oslo"))
    airports._add(Airport("QQB", "QQQB", "Twin B", 10.0, 20.0, "Europe/Oslo"))  # as near as Twin A
    return airports


def _points() -> list[tuple[float, float]]:
    rng = random.Random(7)
    points = [(rng.uniform(-90, 90), rng.uniform(-180, 180)) for _ in range(300)]
    points += [(89.9, 10.0), (-89.9, -170.0), (0.0, 179.99), (0.0, -179.99), (64.1, -21.9), (10.0, 20.0)]
    points += [(10.2, 20.1), (-33.9, 151.2), (59.9, 10.75), (-34.9, -56.1)]
    return points


def _scan_nearest(airports: Airports, lat: float, lon: float, km: float) -> Airport | None:
    best, best_km = None, km
    for airport in airports:
        d = distance_km(lat, lon, airport.lat, airport.lon)
        if d <= best_km:
            best, best_km = airport, d
    return best


def _scan_within(airports: Airports, lat: float, lon: float, km: float) -> list[tuple[Airport, float]]:
    found = [(a, d) for a in airports if (d := distance_km(lat, lon, a.lat, a.lon)) <= km]
    return sorted(found, key=lambda pair: pair[1])


@pytest.mark.parametrize("km", RADII)
def test_nearest_is_the_scan_s_answer(km: float) -> None:
    airports = _table()
    for lat, lon in _points():
        assert airports.nearest(lat, lon, km) == _scan_nearest(airports, lat, lon, km), (lat, lon, km)


@pytest.mark.parametrize("km", RADII)
def test_within_is_the_scan_s_list(km: float) -> None:
    airports = _table()
    for lat, lon in _points()[::6]:
        assert airports.within(lat, lon, km) == _scan_within(airports, lat, lon, km), (lat, lon, km)


def test_of_two_equally_near_the_later_row_wins() -> None:
    assert _table().nearest(10.0, 20.0, 300.0).iata == "QQB"  # type: ignore[union-attr]


def test_a_radius_of_300_km_does_not_measure_the_whole_table(monkeypatch: pytest.MonkeyPatch) -> None:
    from logbook.core import flights

    airports = _table()
    calls = 0
    real = flights.distance_km

    def counted(*args: float) -> float:
        nonlocal calls
        calls += 1
        return real(*args)

    monkeypatch.setattr(flights, "distance_km", counted)
    airports.nearest(59.9, 10.75, 300.0)
    assert 0 < calls < len(airports) / 4, calls
