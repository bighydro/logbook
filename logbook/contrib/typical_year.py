"""The typical year: `/life/typical-year` and `logbook show year typical`, what the years have in common.

The readers of one year ask for a track (`location` lines). Most people have none and have photos, and
a photo that carries a point says where a day was. This reader asks for no more than that: one point a
day, from the track where there is one, else from the owner's own photos, and says what repeats.

**A day** (`days`) is one point: the last fix of the day, else the last photo of the day that has a
point. A photo another person sent, a screenshot, and a line retracted or superseded say nothing. Every
line is read through the gate it is given. A point is put at a **spot**: the spots are the points
gathered within `SPOT_KM` of the busiest one; a spot is called by the owner's own place in
`places.json`, else `near` the city of the nearest large airport within `NEAR_KM`, else its country.

**Years** are the unit, never days: photos come in bursts, so forty pictures of one weekend are one
year's worth of evidence. A year counts when it has `YEAR_DAYS` days in `YEAR_MONTHS` months, and is not
`THIN` beside the others: a year that is hardly there would say what is missing from it. Findings need
`MIN_YEARS` of them. A month needs `MONTH_DAYS` days, and so does a stay that is to stand for it. A
year's home is the spot with the most days in it (and the owner's home places), so a life with a move in
it has two homes and neither is a trip.

**A finding** is a rule of its own below: a plain function of the table of days, which returns nothing
unless what it saw also passes a second look (`RULES`, docs/year.md). A sentence says how many years it
rests on. Three things no rule does: it never names a person, it never ranks one, and it never points
out a place that stopped appearing, because the reason may be a loss and the owner did not ask.

Nothing is written (ADR 0013: derived is disposable), no server is asked, and the page is the owner's:
an exported site has none."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from html import escape
from importlib import resources
from itertools import pairwise
from math import comb, exp
from statistics import mean, median
from typing import TYPE_CHECKING, Any

from ..core import places as registry_of_places
from ..core.countries import Countries, country_of
from ..core.flights import Airports, distance_km
from ..core.store import Logbook
from . import door_life, doors

if TYPE_CHECKING:
    from .serve import Site

PATH, LINK = door_life.TYPICAL_PATH, door_life.TYPICAL_LINK
TYPICAL = "typical"  # `logbook show year typical`

SPOT_KM = 25.0  # points this close to a spot's centre are at it
AT_KM = 5.0  # a spot is called by the owner's place this close to its centre, and `at` it only within this
NEAR_KM = 60.0  # a spot is `near` a city whose large airport is this close
CELL = 0.05  # degrees: points in one cell are placed together
YEAR_DAYS, YEAR_MONTHS = 20, 7  # a year counts with days in it on this many days, in this many months
THIN = 1 / 3  # and not with less than this share of the days its median year has
MONTH_DAYS = 3  # a month says something about a year with this many days in it, and so does a stay in it
MIN_YEARS = 4  # a finding rests on at least this many years
USUAL = 0.6  # a habit holds in this share of the years that could show it
WEEK_REACH = 7  # days either side of a date that still are `around` it
CHANCE = 0.01  # a date is said only when luck would give it less often than this, over all one could look at
YEAR_OVER = (
    "12-15"  # the last year counts once its days reach this one: a running year has not had its autumn
)
ABROAD_NOT = 180  # the shortest stretch at home worth saying
FULL_DAYS = 300  # a rule about how long a stay lasts reads only years with this many days in them
FEAST_YEARS = 4  # a feast has a home after this many years in a row, up to the last one
WHOLE_DAYS = 26  # a month spent in one country has this many days in the record, or nobody can say so
LAP_KM = 40_075  # once around the Earth
WINTER_NORTH = 40.0  # degrees: Madrid. Winters that reach no further north are a winter skipped
HOME = "home"
NOT_OWN = ("received", "screenshot")  # photos that do not say where the owner was
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# cities most people can place, for a latitude: name, degrees north
LATITUDES = (
    ("Tromsø", 69.6), ("Reykjavik", 64.1), ("Oslo", 59.9), ("Copenhagen", 55.7), ("London", 51.5),
    ("Paris", 48.9), ("Venice", 45.4), ("Rome", 41.9), ("Athens", 38.0), ("Marrakesh", 31.6),
    ("Cairo", 30.0), ("Dubai", 25.2), ("Mumbai", 19.1), ("Bangkok", 13.8), ("Panama City", 9.0),
    ("Singapore", 1.4), ("Nairobi", -1.3), ("Lima", -12.0), ("Rio de Janeiro", -22.9),
    ("Johannesburg", -26.2), ("Cape Town", -33.9), ("Melbourne", -37.8), ("Ushuaia", -54.8),
)  # fmt: skip


@dataclass(frozen=True)
class Day:
    day: str
    lat: float
    lon: float
    spot: int
    country: str | None  # ISO 3166-1 alpha-2
    source: str  # track or photo


@dataclass(frozen=True)
class Finding:
    rule: str
    text: str
    years: int  # how many years it rests on
    month: int | None = None  # the month it is about, so two rules do not say one thing twice
    where: str | None = None  # the country it is about
    group: str = ""  # the heading it stands under (`GROUPS`)


@dataclass
class Table:
    """The days, and what every rule needs of them."""

    days: list[Day]
    names: dict[int, str]  # spot → its name
    countries: dict[str, str]  # code → English name
    homes: dict[str, set[int]] = field(default_factory=dict)  # year → its home spots
    years: list[str] = field(default_factory=list)  # the years that count
    open_names: dict[int, str] = field(default_factory=dict)  # `names` without the owner's own places

    def country(self, code: str) -> str:
        return self.countries.get(code, code)

    def home_country(self, year: str) -> set[str | None]:
        return {d.country for d in self.days if d.day[:4] == year and d.spot in self.homes[year]}


# -- the days ----------------------------------------------------------------------------------------------


def country_names() -> dict[str, str]:
    text = (resources.files("logbook") / "tables" / "countries.csv").read_text(encoding="utf-8")
    rows = csv.DictReader(line for line in text.splitlines() if line and not line.startswith("#"))
    return {str(r["country"]): str(r["name"]) for r in rows}


def points(lb: Logbook, tiers: Sequence[int] | None = None) -> list[tuple[str, float, float, str]]:
    """(day, lat, lon, source) of every day the record can place, oldest first."""
    with lb.index() as idx:
        out = {day: (lat, lon, "track") for day, lat, lon in idx.last_points("location", tiers)}
        rows = [r for r in idx.photo_points(tiers) if r[1] not in out]
        own = {}
        for start in range(0, len(rows), 500):  # the payload says whose photo it is
            own.update(idx.by_seqs(r[0] for r in rows[start : start + 500]))
        for seq, day, lat, lon in rows:  # in order of time: the day's last own photo stays
            line = own.get(seq)
            if line is not None and (line.get("payload") or {}).get("provenance") not in NOT_OWN:
                out[day] = (lat, lon, "photo")
    return [(day, *out[day]) for day in sorted(out)]


def table(
    found: Iterable[tuple[str, float, float, str]],
    places: Sequence[registry_of_places.Place] = (),
    airports: Airports | None = None,
) -> Table:
    """The table of days: every point at a spot, in a country, and each year's home."""
    airports = airports or Airports.load()
    zones = Countries.load()
    found = list(found)
    cells: dict[tuple[int, int], list[tuple[float, float]]] = defaultdict(list)
    for _day, lat, lon, _source in found:
        cells[_cell(lat, lon)].append((lat, lon))
    centres: list[tuple[float, float]] = []
    spot_of: dict[tuple[int, int], int] = {}
    country: dict[tuple[int, int], str | None] = {}
    for cell, inside in sorted(cells.items(), key=lambda c: (-len(c[1]), c[0])):
        lat, lon = mean(p[0] for p in inside), mean(p[1] for p in inside)
        near = min(
            ((distance_km(lat, lon, *c), n) for n, c in enumerate(centres) if abs(c[0] - lat) < 1),
            default=(SPOT_KM + 1, -1),
        )
        if near[0] > SPOT_KM:
            centres.append((lat, lon))
            near = (0.0, len(centres) - 1)
        spot_of[cell] = near[1]
        country[cell] = country_of(lat, lon, places, airports, zones).code
    names_of = country_names()
    spots_country: dict[int, Counter[str]] = defaultdict(Counter)
    for cell, inside in cells.items():
        if (code := country[cell]) is not None:
            spots_country[spot_of[cell]][code] += len(inside)
    names, open_names = {}, {}
    for n, (lat, lon) in enumerate(centres):
        code = next(iter(c for c, _ in spots_country[n].most_common(1)), None)
        names[n] = _name(lat, lon, code, places, airports, names_of)
        open_names[n] = _name(lat, lon, code, (), airports, names_of)
    days = [
        Day(day, lat, lon, spot_of[_cell(lat, lon)], country[_cell(lat, lon)], source)
        for day, lat, lon, source in found
    ]
    t = Table(days, names, names_of, open_names=open_names)
    fixed = {
        n
        for n, c in enumerate(centres)
        for p in registry_of_places.home_places(places)
        if distance_km(*c, p.lat, p.lon) <= SPOT_KM
    }
    by_year: dict[str, list[Day]] = defaultdict(list)
    for d in days:
        by_year[d.day[:4]].append(d)
    for year, those in sorted(by_year.items()):
        most = Counter(d.spot for d in those).most_common(1)[0][0]
        t.homes[year] = {most} | fixed
        if len(those) >= YEAR_DAYS and len({d.day[5:7] for d in those}) >= YEAR_MONTHS:
            t.years.append(year)
    if t.years:
        usual = median(len(by_year[y]) for y in t.years)
        t.years = [y for y in t.years if len(by_year[y]) >= THIN * usual]
    if t.years and t.years[-1] == days[-1].day[:4] and days[-1].day[5:] < YEAR_OVER:
        t.years.pop()
    return t


def _cell(lat: float, lon: float) -> tuple[int, int]:
    return round(lat / CELL), round(lon / CELL)


def _name(
    lat: float,
    lon: float,
    code: str | None,
    places: Sequence[registry_of_places.Place],
    airports: Airports,
    names: Mapping[str, str],
) -> str:
    own = min(((distance_km(lat, lon, p.lat, p.lon), p.name) for p in places), default=None)
    if own is not None and own[0] <= AT_KM:
        return own[1]
    airport = airports.nearest(lat, lon, NEAR_KM)
    if airport is not None and airport.city:
        return f"near {airport.city}"
    return f"one spot in {names.get(code, code)}" if code else "one spot far from any city"


def _easter(year: int) -> str:
    """Easter Sunday in the Gregorian calendar (Meeus, Jones and Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    month, day = divmod(h + k - 7 * m + 114, 31)
    return f"{year}-{month:02d}-{day + 1:02d}"


FEASTS: tuple[tuple[str, Callable[[int], str]], ...] = (
    ("Easter", _easter),
    ("Christmas Eve", lambda year: f"{year}-12-24"),
    ("New Year's Eve", lambda year: f"{year}-12-31"),
)


# -- the rules --------------------------------------------------------------------------------------------
# Each reads the table and nothing else, and says nothing when its second look fails.


def every_year(t: Table) -> list[Finding]:
    """The countries in every year that counts. Second look: they are the exception, at most a third of
    the countries in the record."""
    seen: dict[str, set[str]] = defaultdict(set)
    known = _known_countries(t)
    for d in _counted(t):
        if d.country in known:
            seen[str(d.country)].add(d.day[:4])
    always = [c for c, years in seen.items() if len(years) == len(t.years)]
    if not always or len(seen) < 4 or len(always) > len(seen) / 3 or len(always) > 4:
        return []
    names = _and(sorted(t.country(c) for c in always))
    verb = "appears" if len(always) == 1 else "appear"
    text = f"Of the {len(seen)} countries in your record, only {names} {verb} in every single year."
    return [Finding("every year", text, len(t.years))]


def month_abroad(t: Table) -> list[Finding]:
    """A month that belongs to one country away from home: several days in it, and more than in any other
    country abroad. Second look: that is at least twice as likely as any day there in the other months."""
    could: dict[int, set[str]] = defaultdict(set)
    there: dict[tuple[str, int], set[str]] = defaultdict(set)
    seen: dict[tuple[str, int], set[str]] = defaultdict(set)  # with a single day too
    home = {y: t.home_country(y) for y in t.years}
    for (year, month), those in _by_month(t).items():
        could[month].add(year)
        abroad = [d.country for d in those if d.country and d.country not in home[year]]
        for one in set(abroad):
            seen[(one, month)].add(year)
        code = _most(abroad)
        if code is not None:
            there[(code, month)].add(year)
    found = []
    for (code, month), years in there.items():
        share = _share(years, could[month])
        others = [_share(seen.get((code, m), set()), could[m]) for m in could if m != month]
        if len(years) >= MIN_YEARS and share >= USUAL and share >= 2 * mean(others or [0.0]):
            found.append((share, len(years), code, month, len(could[month])))
    out = []
    for _s, n, code, month, of in sorted(found, key=lambda f: (-f[0], -f[1], f[3], f[2])):
        text = f"{MONTHS[month - 1]} means {t.country(code)}: {_of(n, of)}."
        out.append(Finding("a month abroad", text, n, month, code))
    return out[:2]


def same_days(t: Table) -> list[Finding]:
    """A spot away from home that comes back around one date. Second look: at least two thirds of the
    years the spot is seen in are seen around that date, so it is the date and not the spot; and luck
    would not give it (`_luck`), counted over every date and every spot one could have looked at."""
    at: dict[int, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    could: dict[str, set[int]] = defaultdict(set)
    for d in _counted(t):
        year, n = d.day[:4], _day_of_year(d.day)
        could[year].add(n)
        if d.spot not in t.homes[year]:
            at[d.spot][year].append(n)
    found = []
    for spot, years in at.items():
        if len(years) < MIN_YEARS:
            continue
        best: tuple[int, list[int]] = (0, [])
        for middle in range(1, 367):
            hits = [
                n
                for days in years.values()
                if (n := min(days, key=lambda x: _apart(x, middle))) and _apart(n, middle) <= WEEK_REACH
            ]
            if len(hits) > best[0]:
                best = (len(hits), [middle])
            elif len(hits) == best[0]:
                best[1].append(middle)
        n, middles = best
        middle = round(median(middles))
        of = sum(any(_apart(x, middle) <= WEEK_REACH for x in days) for days in could.values())
        if n >= MIN_YEARS and of and n / of >= USUAL and n / len(years) >= 2 / 3:
            days_a_year = median(len(set(days)) for days in years.values())
            visits = median(sum(b - a > 1 for a, b in pairwise(sorted(set(v)))) + 1 for v in years.values())
            reach = min(1.0, (visits * (2 * WEEK_REACH + 1) + days_a_year) / 366)
            if _luck(n, of, reach) * 366 / WEEK_REACH * len(at) > CHANCE:
                continue
            found.append((n / of, n, of, middle, spot))
    out = []
    for _s, n, of, middle, spot in sorted(found, key=lambda f: (-f[0], -f[1], f[3])):
        on = date(2024, 1, 1) + timedelta(days=middle - 1)
        code = next(d.country for d in t.days if d.spot == spot)
        text = f"Around {on.day} {MONTHS[on.month - 1]} you are {_at(t, spot)}: {_of(n, of)}."
        out.append(Finding("the same days", text, n, on.month, code))
    return out[:2]


def latitude(t: Table) -> list[Finding]:
    """The month spent furthest north and the one furthest south, on average. Second look: they are at
    least ten degrees apart, and in most years the one is north of the other."""
    per: dict[int, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for (year, month), those in _by_month(t).items():
        per[month][year] = [d.lat for d in those]
    yearly = {m: {y: mean(v) for y, v in years.items()} for m, years in per.items()}
    average = {m: mean(v.values()) for m, v in yearly.items() if len(v) >= MIN_YEARS}
    if len(average) < 6:
        return []
    north, south = max(average, key=lambda m: average[m]), min(average, key=lambda m: average[m])
    both = [y for y in yearly[north] if y in yearly[south]]
    right = [y for y in both if yearly[north][y] > yearly[south][y]]
    if average[north] - average[south] < 10 or len(both) < MIN_YEARS or len(right) / len(both) < USUAL:
        return []
    up, down = _level(average[north]), _level(average[south])
    if up == down:
        return []
    low, high = MONTHS[south - 1], MONTHS[north - 1]
    text = f"On average, you spend {low} level with {down} and {high} level with {up}."
    return [Finding("latitude", text, len(both))]


def most_returned(t: Table) -> list[Finding]:
    """The spot away from home in the most years. Second look: it stands alone at the top."""
    seen: dict[int, set[str]] = defaultdict(set)
    for d in _counted(t):
        if d.spot not in t.homes[d.day[:4]]:
            seen[d.spot].add(d.day[:4])
    top = sorted(((len(y), s) for s, y in seen.items()), reverse=True)
    if not top or top[0][0] < MIN_YEARS or (len(top) > 1 and top[1][0] == top[0][0]):
        return []
    n, spot = top[0]
    code = next(d.country for d in t.days if d.spot == spot)
    text = f"The place you return to most is {t.names[spot]}: {_of(n, len(t.years))}."
    return [Finding("the return", text, n, None, code)]


def first_times(t: Table) -> list[Finding]:
    """The year with the most countries for the first time. Second look: three at least and more than any
    other year; the record's first years are left out, since nearly everything is new in them."""
    first: dict[str, str] = {}
    known = _known_countries(t)
    for d in t.days:
        if d.country in known:
            first.setdefault(str(d.country), d.day[:4])
    if not t.days or len(t.years) < MIN_YEARS:
        return []
    per = Counter(y for y in first.values() if y in t.years[2:])
    top = per.most_common(2)
    if not top or top[0][1] < 3 or (len(top) > 1 and top[1][1] == top[0][1]):
        return []
    year, n = top[0]
    new = sorted(t.country(c) for c, y in first.items() if y == year)
    tail = f": {_and(new)}" if n <= 5 else ""
    return [
        Finding("first times", f"{year} opened the most doors, {n} countries for the first time{tail}.", 1)
    ]


def at_home(t: Table) -> list[Finding]:
    """The longest stretch with no day abroad. Second look: half a year at least, half as long again as
    the next one, and never more than thirty days of it without a word from the record."""
    home = {y: t.home_country(y) for y in t.homes}
    abroad = [d.day for d in t.days if d.country and d.country not in home[d.day[:4]]]
    every = [d.day for d in t.days]
    stretches = sorted(((_between(a, b), a, b) for a, b in pairwise(abroad)), reverse=True)
    if not stretches or stretches[0][0] < ABROAD_NOT:
        return []
    days, a, b = stretches[0]
    if len(stretches) > 1 and stretches[1][0] * 1.5 > days:
        return []
    inside = [d for d in every if a <= d <= b]
    if max(_between(x, y) for x, y in pairwise(inside)) > 30:
        return []
    text = f"Your longest time without leaving the country ran from {_month(a)} to {_month(b)}."
    return [Finding("at home", text, 1)]


def furthest(t: Table) -> list[Finding]:
    """The furthest from home, measured to the nearest home of that year, never to a point between two.
    Second look: two days there at least, so one wrong point in one photo says nothing; and the homes of
    the years beside it give the same answer, so a move is not a journey."""
    inside: dict[tuple[str, int], list[Day]] = defaultdict(list)
    for d in t.days:
        if d.spot in t.homes[d.day[:4]]:
            inside[(d.day[:4], d.spot)].append(d)
    centres: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for (year, _spot), those in inside.items():
        centres[int(year)].append((mean(d.lat for d in those), mean(d.lon for d in those)))
    count = Counter(d.spot for d in t.days)
    there = [d for d in t.days if count[d.spot] >= 2]

    def top(reach: int) -> tuple[float, Day]:
        def away(d: Day) -> float:
            year = int(d.day[:4])
            homes = [c for y in range(year - reach, year + reach + 1) for c in centres.get(y, ())]
            return min(distance_km(d.lat, d.lon, *c) for c in homes)

        return max(((away(d), d) for d in there), key=lambda f: (f[0], f[1].day))

    if not there:
        return []
    km, d = top(0)
    if km < 1000 or top(1) != (km, d):
        return []
    where = f"{t.names[d.spot]}, in {_month(d.day)}"
    return [
        Finding("furthest", f"The furthest you have been from home is {round(km, -2):,.0f} km: {where}.", 1)
    ]


def feasts(t: Table) -> list[Finding]:
    """A feast that has a home: the same spot away from home on that day, `FEAST_YEARS` years in a row up
    to the last one. Second look: a year without a word of that day ends the run."""
    of = {d.day: d for d in t.days}
    out = []
    for name, on in FEASTS:
        run: list[Day] = []
        for year in range(int(t.days[-1].day[:4]), int(t.days[0].day[:4]) - 1, -1):
            if on(year) > t.days[-1].day:
                continue
            d = of.get(on(year))
            if d is None or d.spot in t.homes[d.day[:4]] or (run and d.spot != run[0].spot):
                break
            run.append(d)
        if len(run) >= FEAST_YEARS:
            text = f"{name} has found a home: {_at(t, run[0].spot)}, {len(run)} years in a row."
            month = None if name == "Easter" else int(run[0].day[5:7])
            out.append(Finding("a feast", text, len(run), month, run[0].country))
    return out


def easter(t: Table) -> list[Finding]:
    """Easter somewhere else every time. Second look: six Easters known, no spot has more than two of
    them, and the spots are at least two thirds of the years."""
    of = {d.day: d.spot for d in t.days}
    known = [
        of[day]
        for y in range(int(t.days[0].day[:4]), int(t.days[-1].day[:4]) + 1)
        if (day := _easter(y)) in of
    ]
    spots = Counter(known)
    if len(known) < 6 or len(spots) < len(known) * 2 / 3 or max(spots.values()) > 2:
        return []
    text = f"Easter never found a home: {len(spots)} different places in {len(known)} years."
    return [Finding("easter", text, len(known))]


def new_year(t: Table) -> list[Finding]:
    """1 January in several countries. Second look: five of them known, in three countries at least, and
    at least half as many countries as years."""
    firsts = [str(d.country) for d in t.days if d.day[5:] == "01-01" and d.country in _known_countries(t)]
    n = len(set(firsts))
    if len(firsts) < 5 or n < 3 or n * 2 < len(firsts):
        return []
    text = f"In {len(firsts)} years you have spent 1 January in {n} different countries."
    return [Finding("new year", text, len(firsts))]


def month_script(t: Table) -> list[Finding]:
    """A month with two spots in it, always in the same order. Second look: five years at least, and at
    most one the other way round."""
    first: dict[tuple[int, int], dict[str, str]] = defaultdict(dict)
    could: dict[int, set[str]] = defaultdict(set)
    for (year, month), those in _by_month(t).items():
        could[month].add(year)
        for d in those:
            if d.spot not in t.homes[year]:
                first[(month, d.spot)].setdefault(year, d.day)
    found = []
    often = [(key, years) for key, years in first.items() if len(years) >= 5]
    for (month, a), at_a in often:
        for (other, b), at_b in often:
            if month != other or a == b:
                continue
            both = [y for y in at_a if y in at_b]
            n, of = sum(at_a[y] < at_b[y] for y in both), len(could[month])
            if n >= 5 and n / of >= USUAL and len(both) - n <= 1:
                found.append((n / of, n, -month, of, a, b))
    out = []
    for _s, n, month, of, a, b in sorted(found, reverse=True)[:1]:
        text = f"{MONTHS[-month - 1]} has a script: first {_at(t, a)}, then {_at(t, b)}, {_of(n, of)}."
        out.append(Finding("a script", text, n))
    return out


def every_year_spots(t: Table) -> list[Finding]:
    """The spots away from home in every year. Second look: there are two to five of them, in five years
    at least, and they are the exception: at most a third of the spots away."""
    seen: dict[int, set[str]] = defaultdict(set)
    lived = {s for spots in t.homes.values() for s in spots}
    for d in _counted(t):
        if d.spot not in lived:
            seen[d.spot].add(d.day[:4])
    always = [s for s, years in seen.items() if len(years) == len(t.years)]
    if len(t.years) < 5 or not 2 <= len(always) <= 5 or len(always) * 3 > len(seen):
        return []
    names = _and(sorted(t.names[s] for s in always))
    text = f"Only {len(always)} places away from home are in every one of your {len(t.years)} years: {names}."
    return [Finding("the same places", text, len(t.years))]


def quiet_month(t: Table) -> list[Finding]:
    """The month without a day abroad. Second look: it is one month alone, and luck would not give it:
    the other months are abroad too often for that."""
    could: dict[int, set[str]] = defaultdict(set)
    abroad: dict[int, set[str]] = defaultdict(set)
    home = {y: t.home_country(y) for y in t.years}
    for (year, month), those in _by_month(t).items():
        could[month].add(year)
        if any(d.country and d.country not in home[year] for d in those):
            abroad[month].add(year)
    quiet = [m for m in could if len(could[m]) >= MIN_YEARS and not abroad[m]]
    if len(quiet) != 1:
        return []
    (m,) = quiet
    rest = sum(len(years) for k, years in could.items() if k != m)
    p = sum(len(years) for years in abroad.values()) / rest if rest else 0.0
    if (1 - p) ** len(could[m]) * 12 > CHANCE:
        return []
    n = len(could[m])
    return [
        Finding("the quiet month", f"In {MONTHS[m - 1]} you stay in your own country: {_of(n, n)}.", n, m)
    ]


def first_move(t: Table) -> list[Finding]:
    """The day the year starts moving: the first day somewhere else than its first days, within one week
    in the last four years. Second look: the record knows the days before it, and luck would not give it
    to somebody who leaves as often as this owner does."""
    if len(t.years) < 4:
        return []
    moves, trips = [], 0
    for year in t.years[-4:]:
        those = [d for d in t.days if d.day[:4] == year]
        trips += sum(a.spot in t.homes[year] and b.spot not in t.homes[year] for a, b in pairwise(those))
        if _day_of_year(those[0].day) > 5 or those[0].spot not in t.homes[year]:
            return []
        pair = next(((a, b) for a, b in pairwise(those) if b.spot != those[0].spot), None)
        if pair is None or _between(pair[0].day, pair[1].day) > 4:
            return []
        moves.append(_day_of_year(pair[1].day))
    reach = max(moves) - min(moves)
    if reach > 7 or (1 - exp(-8 * trips / 4 / 365)) ** 3 > CHANCE:
        return []
    on = date(2024, 1, 1) + timedelta(days=round(median(moves)) - 1)
    text = f"Your year starts moving around {on.day} {MONTHS[on.month - 1]}: four years in a row."
    return [Finding("the first move", text, 4)]


def camera_day(t: Table) -> list[Finding]:
    """The weekday with a photo in most weeks, from the years that rest on photos. Second look: 1.4 times
    the last weekday, first in most years, and luck would not give it to one of seven."""
    per: dict[str, Counter[int]] = defaultdict(Counter)
    from_photos = Counter(d.day[:4] for d in _counted(t) if d.source == "photo")
    of_all = Counter(d.day[:4] for d in _counted(t))
    for d in _counted(t):
        if from_photos[d.day[:4]] >= 0.9 * of_all[d.day[:4]]:
            per[d.day[:4]][date.fromisoformat(d.day).weekday()] += 1
    if len(per) < MIN_YEARS:
        return []
    total = sum(per.values(), Counter())
    top = max(range(7), key=lambda w: total[w])
    first = sum(all(c[top] > c[w] for w in range(7) if w != top) for c in per.values())
    if total[top] < 1.4 * min(total[w] for w in range(7)) or first / len(per) < USUAL:
        return []
    if _luck(first, len(per), 1 / 7) * 7 > CHANCE:
        return []
    text = f"{WEEKDAYS[top]} is your camera day: first of the week in {_of(first, len(per))}."
    return [Finding("the camera day", text, first)]


def corridor(t: Table) -> list[Finding]:
    """The way travelled most, from one day to the next. Second look: twenty times at least, and twice as
    often as the next one."""
    ways: Counter[tuple[str, ...]] = Counter()
    for a, b in pairwise(t.days):
        if a.spot != b.spot and _between(a.day, b.day) == 1:
            ends = [HOME if d.spot in t.homes[d.day[:4]] else _area(t.names[d.spot]) for d in (a, b)]
            if ends[0] == ends[1]:  # two homes, or two spots with one name
                ends = [_area(t.names[d.spot]) for d in (a, b)]
            if ends[0] != ends[1]:
                ways[tuple(sorted(ends, key=lambda e: (e != HOME, e)))] += 1
    top = ways.most_common(2)
    if not top or top[0][1] < 20 or (len(top) > 1 and top[1][1] * 2 > top[0][1]):
        return []
    (one, other), n = top[0]
    return [Finding("the way", f"The way you travel most is between {one} and {other}: {n} times.", 1)]


def laps(t: Table) -> list[Finding]:
    """The straight lines between the days, in laps of the Earth: two at least. Second look: a spot seen
    on one day alone is left out, so a wrong point adds nothing, and the number is never too high."""
    km = sum(distance_km(a.lat, a.lon, b.lat, b.lon) for a, b in pairwise(_sure(t)))
    n = int(km // LAP_KM)
    if n < 2:
        return []
    return [Finding("laps", f"The straight lines between your days go around the Earth {n} times.", 1)]


def equator(t: Table) -> list[Finding]:
    """The times over the equator: six at least. Second look: as for the laps; a crossing and back between
    two days of the record is not seen, so it says `at least`."""
    n = sum((a.lat < 0) != (b.lat < 0) for a, b in pairwise(_sure(t)))
    return [Finding("equator", f"You have crossed the equator at least {n} times.", 1)] if n >= 6 else []


def fewest(t: Table) -> list[Finding]:
    """The year with the fewest countries, when even that one has five."""
    known = _known_countries(t)
    per: dict[str, set[str | None]] = {y: set() for y in t.years}
    for d in _counted(t):
        if d.country in known:
            per[d.day[:4]].add(d.country)
    n = min(len(c) for c in per.values())
    those = [y for y, c in per.items() if len(c) == n]
    if n < 5:
        return []
    text = (
        f"Even in {those[0]}, the year with the fewest, you were in {n} countries."
        if len(those) == 1
        else f"No year in your record has fewer than {n} countries."
    )
    return [Finding("fewest", text, len(t.years))]


def home_stays(t: Table) -> list[Finding]:
    """How long a stay at home lasts, in the last three full years: a week at most, for half of them.
    Second look: twenty stays at least, none of them with a silence of more than two days in it."""
    full = _full(t)[-3:]
    if len(full) < 3:
        return []
    stays: list[int] = []
    start: Day | None = None
    before: Day | None = None
    for d in t.days:
        if d.day[:4] < full[0] or d.day[:4] > full[-1]:
            continue
        home = d.spot in t.homes[d.day[:4]]
        if before is not None and _between(before.day, d.day) > 3:
            start, before = None, None  # nobody knows how that stay went on
        if home and before is not None and before.spot not in t.homes[before.day[:4]]:
            start = d
        elif not home and start is not None:
            stays.append(_between(start.day, d.day))
            start = None
        before = d
    if len(stays) < 20 or (n := round(median(stays))) > 7 or n < 1:
        return []
    return [Finding("home stays", f"Half of your stays at home end within {_days(n)}.", 3)]


def weekend_borders(t: Table) -> list[Finding]:
    """Weekends in two countries, more often than before. Second look: five years with thirty weekends
    known; each of the last two is 1.6 times the years before them, and one weekend in twenty."""
    known = _known_countries(t)
    weekends: dict[str, dict[date, list[str]]] = defaultdict(lambda: defaultdict(list))
    for d in _counted(t):
        on = date.fromisoformat(d.day)
        if on.weekday() >= 4 and d.country in known:
            weekends[d.day[:4]][on - timedelta(days=on.weekday())].append(str(d.country))
    share = {}
    for year, those in sorted(weekends.items()):
        seen = [c for c in those.values() if len(c) >= 2]
        if len(seen) >= 30:
            share[year] = sum(len(set(c)) > 1 for c in seen) / len(seen)
    if len(share) < 5:
        return []
    *early, one, two = share.values()
    if min(one, two) < 0.05 or min(one, two) < 1.6 * mean(early):
        return []
    now, then = round(1 / mean([one, two])), mean(early)
    some = f"One in {now} of your weekends crosses" if now > 1 else "Most of your weekends cross"
    was = "hardly ever before" if then < 0.02 else f"one in {round(1 / then)} before"
    return [Finding("weekends", f"{some} a border now, {was}.", len(share))]


def shorter_stretches(t: Table) -> list[Finding]:
    """The longest time in one country in each year, when it has shrunk to less than half. Second look: six
    full years, and each of the last ones is shorter than each of the first."""
    longest = []
    for year in _full(t):
        those = [d for d in t.days if d.day[:4] == year and d.country]
        best, start = 0, those[0]
        for a, b in pairwise(those):
            if b.country != start.country:
                best, start = max(best, _between(start.day, a.day) + 1), b
        longest.append(max(best, _between(start.day, those[-1].day) + 1))
    third = len(longest) // 3
    if len(longest) < 6 or max(longest[-third:]) >= min(longest[:third]):
        return []
    was, now = mean(longest[:third]), mean(longest[-third:])
    if now > 0.4 * was:
        return []
    text = f"Your longest time in one country has shrunk from {was:.0f} days a year to {now:.0f}."
    return [Finding("shorter stretches", text, len(longest))]


def whole_month(t: Table) -> list[Finding]:
    """The last calendar month spent in one country, a year ago or more. Second look: every month since has
    two countries in the record, so a silence never speaks."""
    known = _known_countries(t)
    per: dict[str, list[str]] = defaultdict(list)
    for d in t.days:
        if d.country in known:
            per[d.day[:7]].append(str(d.country))
    last = t.days[-1].day
    since = 0
    year, month = int(last[:4]), int(last[5:7])
    if (date.fromisoformat(last) + timedelta(days=1)).day != 1:  # a month not over says nothing
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    while there := per.get(f"{year}-{month:02d}"):
        if len(set(there)) == 1:
            break
        since += 1
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    if not there or since < 12 or len(there) < WHOLE_DAYS:
        return []
    text = f"Your last whole month in one country was {MONTHS[month - 1]} {year}."
    return [Finding("a whole month", text, 1)]


def all_months(t: Table) -> list[Finding]:
    """The home country in every month of the last year, for the first time. Second look: four years before
    it, and each has a month with days in it and none of them there."""
    *before, last = t.years
    code = Counter(d.country for d in t.days if d.day[:4] == last and d.spot in t.homes[last]).most_common(1)[
        0
    ][0]
    if code is None or len(before) < MIN_YEARS:
        return []
    if len({d.day[5:7] for d in t.days if d.day[:4] == last and d.country == code}) < 12:
        return []
    without = {year for (year, _m), those in _by_month(t).items() if all(d.country != code for d in those)}
    if not without.issuperset(before):
        return []
    return [Finding("all months", f"{last} is the first year with {t.country(code)} in every month.", 1)]


def fullest_month(t: Table) -> list[Finding]:
    """The month with the most countries: four at least. Second look: it stands alone at the top."""
    known = _known_countries(t)
    per: dict[str, set[str | None]] = defaultdict(set)
    for d in t.days:
        if d.country in known:
            per[d.day[:7]].add(d.country)
    top = sorted(((len(c), m) for m, c in per.items()), reverse=True)[:2]
    if not top or top[0][0] < 4 or (len(top) > 1 and top[1][0] == top[0][0]):
        return []
    n, month = top[0]
    text = f"In {_month(month)} you were in {n} countries, more than in any other month."
    return [Finding("the fullest month", text, 1)]


def skipped_winter(t: Table) -> list[Finding]:
    """A winter spent in the south: December to February with one day in twenty north of Madrid at most.
    Second look: twenty days known in it, some in each month; three other winters, and half of them have
    a quarter of their days or more up there. The latest one, when there are two."""
    winters: dict[int, list[Day]] = defaultdict(list)
    for d in t.days:
        month = int(d.day[5:7])
        if month in (12, 1, 2):
            winters[int(d.day[:4]) - (month < 3)].append(d)
    share = {
        y: sum(d.lat > WINTER_NORTH for d in those) / len(those)
        for y, those in winters.items()
        if len(those) >= 20
        and min(Counter(d.day[5:7] for d in those).values()) >= 3
        and len({d.day[5:7] for d in those}) == 3
    }
    skipped = [y for y, s in share.items() if s <= 0.05]
    others = [s for y, s in share.items() if y not in skipped]
    if not skipped or len(others) < 3 or len(skipped) > 2 or median(others) < 0.25:
        return []
    y = max(skipped)
    n = sum(d.lat > WINTER_NORTH for d in winters[y])
    few = "Not one" if n == 0 else f"Only {n}"
    text = f"{few} of {len(winters[y])} days in the winter of {y} to {y + 1} was north of Madrid."
    return [Finding("a winter skipped", text if n < 2 else text.replace(" was ", " were "), 1)]


# the headings of the page, and the rules under each, in the order they are said
GROUPS: tuple[tuple[str, tuple[Callable[[Table], list[Finding]], ...]], ...] = (
    (
        "What comes back",
        (
            same_days,
            every_year,
            month_abroad,
            feasts,
            month_script,
            every_year_spots,
            most_returned,
            quiet_month,
            first_move,
            easter,
            new_year,
        ),
    ),
    (
        "How you move",
        (latitude, corridor, camera_day, home_stays, fewest, laps, equator),
    ),
    ("What changed", (weekend_borders, shorter_stretches, whole_month, all_months)),
    ("What happened once", (at_home, first_times, fullest_month, skipped_winter, furthest)),
)
RULES = tuple(rule for _title, rules in GROUPS for rule in rules)


def findings(t: Table) -> list[Finding]:
    """What the rules found, in their order; a finding about the month and country another has already
    said is left out. None at all before the record has `MIN_YEARS` years that count."""
    if len(t.years) < MIN_YEARS:
        return []
    out: list[Finding] = []
    for title, rule in ((title, rule) for title, rules in GROUPS for rule in rules):
        for f in rule(t):
            said = {(g.month, g.where) for g in out if g.month is not None}
            places = {g.where for g in out if g.rule in ("the same days", "a month abroad")}
            if (f.month, f.where) in said or (f.rule == "the return" and f.where in places):
                continue
            out.append(replace(f, group=title))
    return out


def months(t: Table) -> list[dict[str, Any]]:
    """The twelve months of the typical year: where away from home at least half the years with that month
    have you for several days, and longer than anywhere else away, a country abroad or a spot in your own;
    else home; `None` when fewer than two years have the month."""
    could: dict[int, set[str]] = defaultdict(set)
    there: dict[int, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    home = {y: t.home_country(y) for y in t.years}
    for (year, month), those in _by_month(t).items():
        could[month].add(year)
        where = _most(
            t.country(d.country) if d.country and d.country not in home[year] else t.names[d.spot]
            for d in those
            if (d.country and d.country not in home[year]) or d.spot not in t.homes[year]
        )
        if where is not None:
            there[month][where].add(year)
    out = []
    for m in range(1, 13):
        n, where = max(((len(y), w) for w, y in there[m].items()), default=(0, ""))
        of = len(could[m])
        usual = None if of < 2 else where if n * 2 >= of else HOME
        out.append({"month": MONTHS[m - 1], "usual": usual, "years": n if usual == where else None, "of": of})
    return out


def weeks(t: Table) -> list[dict[str, Any]]:
    """Every year as fifty-three weeks: home, away (in the home country), abroad, or None with no day."""
    out = []
    by: dict[str, dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
    home = {y: t.home_country(y) for y in t.homes}
    for d in t.days:
        year = d.day[:4]
        kind = "home" if d.spot in t.homes[year] else "away" if d.country in home[year] else "abroad"
        by[year][(_day_of_year(d.day) - 1) // 7].add(kind)
    for year in sorted(by):
        cells = [next((k for k in ("abroad", "away", "home") if k in by[year][w]), None) for w in range(53)]
        out.append({"year": year, "weeks": cells})
    return out


def read(lb: Logbook, airports: Airports | None = None, tiers: Sequence[int] | None = None) -> dict[str, Any]:
    """The typical year as one JSON-ready object. `registry_of_places.PlaceError` when `places.json` is
    not what it should be."""
    t = table(points(lb, tiers), registry_of_places.read(lb.root), airports)
    sources = Counter(d.source for d in t.days)
    return {
        "kind": "typical-year",
        "days": len(t.days),
        "from_track": sources["track"],
        "from_photos": sources["photo"],
        "since": t.days[0].day if t.days else None,
        "until": t.days[-1].day if t.days else None,
        "years": t.years,
        "needs": MIN_YEARS,
        "findings": [
            {"rule": f.rule, "group": f.group, "text": f.text, "years": f.years} for f in findings(t)
        ],
        "months": months(t),
        "weeks": weeks(t),
    }


# -- words ------------------------------------------------------------------------------------------------


def _counted(t: Table) -> list[Day]:
    counts = set(t.years)
    return [d for d in t.days if d.day[:4] in counts]


def _by_month(t: Table) -> dict[tuple[str, int], list[Day]]:
    """The days of every month that has `MONTH_DAYS` of them, in the years that count."""
    out: dict[tuple[str, int], list[Day]] = defaultdict(list)
    for d in _counted(t):
        out[(d.day[:4], int(d.day[5:7]))].append(d)
    return {k: v for k, v in out.items() if len(v) >= MONTH_DAYS}


def _most(names: Iterable[str]) -> str | None:
    """The one named most, `MONTH_DAYS` times at least; None when two share the top."""
    top = Counter(names).most_common(2)
    if not top or top[0][1] < MONTH_DAYS or (len(top) > 1 and top[1][1] == top[0][1]):
        return None
    return top[0][0]


def _full(t: Table) -> list[str]:
    """The years that count with `FULL_DAYS` days in them: how long a stay lasts needs every day."""
    count = Counter(d.day[:4] for d in t.days)
    return [y for y in t.years if count[y] >= FULL_DAYS]


def _sure(t: Table) -> list[Day]:
    """The days at a spot the record has twice: one wrong point in one photo is not a journey."""
    count = Counter(d.spot for d in t.days)
    return [d for d in t.days if count[d.spot] >= 2]


def _area(name: str) -> str:
    return f"the {name[5:]} area" if name.startswith("near ") else name


def _days(n: int) -> str:
    return "a day" if n == 1 else f"{n} days"


def _known_countries(t: Table) -> set[str]:
    """The countries on two days or more: one wrong point in one photo is not a country."""
    return {c for c, n in Counter(d.country for d in t.days if d.country).items() if n >= 2}


def _luck(n: int, of: int, p: float) -> float:
    """The chance of `n` or more hits in `of` years when each year hits with the chance `p`."""
    return sum(comb(of, k) * p**k * (1 - p) ** (of - k) for k in range(n, of + 1))


def _share(part: set[str], whole: set[str]) -> float:
    return len(part) / len(whole) if whole else 0.0


def _of(n: int, of: int) -> str:
    return f"all {of} years" if n == of else f"{n} of {of} years"


def _at(t: Table, spot: int) -> str:
    """`at` the owner's own place when every day of the spot is there; `near` it when some are further."""
    name = t.names[spot]
    if name.startswith("near "):
        return name
    those = [d for d in t.days if d.spot == spot]
    lat, lon = mean(d.lat for d in those), mean(d.lon for d in those)
    there = all(distance_km(d.lat, d.lon, lat, lon) <= AT_KM for d in those)
    return f"at {name}" if there or name.startswith("one spot ") else f"near {name}"


def _and(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _day_of_year(day: str) -> int:
    """The day's number in a leap year, so 1 March is one number in every year."""
    return (date(2024, int(day[5:7]), int(day[8:10])) - date(2024, 1, 1)).days + 1


def _apart(a: int, b: int) -> int:
    return min(abs(a - b), 366 - abs(a - b))


def _between(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _month(day: str) -> str:
    return f"{MONTHS[int(day[5:7]) - 1]} {day[:4]}"


def _level(lat: float) -> str:
    return min(LATITUDES, key=lambda c: abs(c[1] - lat))[0]


def basis(data: Mapping[str, Any]) -> str:
    """What it rests on: `Read from 1,204 days between 2016 and 2026: 0 from a track, …`."""
    if not data["days"]:
        return "No day in this record has a place yet."
    parts = [
        f"{data[k]:,} from {w}"
        for k, w in (("from_track", "your track"), ("from_photos", "your photos"))
        if data[k]
    ]
    span = f"{str(data['since'])[:4]} and {str(data['until'])[:4]}"
    return f"Read from {data['days']:,} days between {span}: {_and(parts)}."


def missing(data: Mapping[str, Any]) -> str:
    """What is still needed, in one sentence; empty when there is something to read."""
    if not data["days"]:
        return "Add a folder of your photos: the ones your phone took know where they were taken."
    if len(data["years"]) < data["needs"]:
        return (
            f"A typical year needs {data['needs']} years with days in most months; this record has"
            f" {len(data['years'])}. Add older photos and it appears."
        )
    if not data["findings"]:
        return "Your years have little in common, as far as this record can see. That is a finding too."
    return ""


def rows(data: Mapping[str, Any]) -> list[str]:
    """The typical year as text."""
    out = [LINK.lower(), f"  {basis(data)}"]
    if said := missing(data):
        out.append(f"  {said}")
    out += [f"  - {f['text']}" for f in data["findings"]]
    if len(data["years"]) >= data["needs"]:
        out.append("")
        out += [f"  {m['month']:<10} {month_text(m)}" for m in data["months"] if m["usual"] != HOME]
        out.append(f"  {rest_text(data)}")
    return out


def rest_text(data: Mapping[str, Any]) -> str:
    """The months at home, in one line."""
    n = sum(m["usual"] == HOME for m in data["months"])
    return (
        "All twelve months: home."
        if n == 12
        else "No month is mostly home."
        if n == 0
        else "Otherwise: home."
    )


def month_text(m: Mapping[str, Any]) -> str:
    if m["usual"] is None:
        return "not enough days"
    return str(m["usual"]) if m["years"] is None else f"{m['usual']} ({_of(m['years'], m['of'])})"


# -- the page --------------------------------------------------------------------------------------------


def data(site: Site) -> dict[str, Any]:
    """The typical year of the site's record through its gate, read once for the record as it stands."""
    tiers = None if site.tiers is None else tuple(sorted({int(t) for t in site.tiers}))
    return site.shared(("typical year", tiers), lambda: read(site.lb, site.airports, tiers))


def page(site: Site) -> str:
    try:
        body = _body(data(site))
    except registry_of_places.PlaceError as e:
        body = f'<p class="empty">{escape(str(e))}</p>\n'
    if site.start is not None:  # `logbook start` runs this server, and can read more (`first_year`)
        body += '<p><a class="pill" href="/start">Add more photos</a></p>\n'
    out = (
        '<div class="door-life typical">\n'
        f"<p>{door_life._a(site, '← Life', '/life')}</p>\n<h1>{escape(LINK)}</h1>\n{body}</div>\n"
    )
    return doors.page(site, doors.LIFE, LINK, out, style_=door_life.STYLE + STYLE)


def _body(data: Mapping[str, Any]) -> str:
    out = []
    if said := missing(data):
        out.append(f'<p class="empty">{escape(said)}</p>\n')
    if data["findings"]:
        out.append(f'<p><a class="pill" href="{PATH}/picture">A picture to share</a></p>\n')
        for title, _rules in GROUPS:
            if texts := [f["text"] for f in data["findings"] if f["group"] == title]:
                out.append(f'<h2 class="group">{escape(title)}</h2>\n<ol class="findings">\n')
                out += [f"<li>{escape(text)}</li>\n" for text in texts]
                out.append("</ol>\n")
    if data["weeks"]:
        out.append(_weeks_svg(data["weeks"]))
    if len(data["years"]) >= data["needs"]:
        out.append("<h2>Months with a place of their own</h2>\n<dl>\n")
        for m in (m for m in data["months"] if m["usual"] != HOME):
            out.append(f"<dt>{m['month']}</dt><dd>{escape(month_text(m))}</dd>\n")
        out.append(f'</dl>\n<p class="rest">{rest_text(data)}</p>\n')
    if data["findings"]:
        out.append("<p>Which of these would surprise somebody who knows you? Tell them.</p>\n")
    out.append(f'<p class="prov">{escape(basis(data))} A rule read this; it may be wrong, you decide.</p>\n')
    return "".join(out)


def _weeks_svg(years: Sequence[Mapping[str, Any]]) -> str:
    """The years as rows of weeks: a square a week, by whether you were home, away or abroad."""
    left, step, high = 44, 12, 18
    width, height = left + 53 * step, len(years) * high + 20
    out = [
        "<h2>Your years, week by week</h2>\n"
        '<p class="key"><span class="home"></span>home <span class="away"></span>away, same country '
        '<span class="abroad"></span>abroad <span class="none"></span>no record</p>\n'
        f'<div class="grid" tabindex="0" role="region" aria-label="Your years, week by week">'
        f'<div class="wide"><svg viewBox="0 0 {width} {height}" role="img"'
        ' aria-label="A square a week for each year">\n'
    ]
    for m in range(12):
        out.append(f'<text x="{left + m * 53 * step / 12:.0f}" y="12">{MONTHS[m][:3]}</text>')
    for n, y in enumerate(years):
        top = 20 + n * high
        out.append(f'<text x="0" y="{top + 11}">{y["year"]}</text>')
        for w, kind in enumerate(y["weeks"]):
            out.append(
                f'<rect class="{kind or "none"}" x="{left + w * step}" y="{top}"'
                ' width="10" height="14" rx="2"/>'
            )
    out.append("</svg></div></div>\n")
    return "".join(out)


STYLE = """
.typical ol.findings{list-style:none;padding:0;margin:0 0 48px;max-width:44rem}
.typical ol.findings li{font:26px/1.3 var(--serif, Georgia, serif);padding:20px 0;
border-top:1px solid var(--line, #E3DED3)}
.typical ol.findings li:first-child{border-top:0;padding-top:0}
.typical h2{margin:0 0 12px}
.typical h2.group{font:500 15px var(--sans, system-ui, sans-serif);letter-spacing:0;
color:var(--pencil, #62666D);margin:28px 0 14px}
.typical .grid{overflow-x:auto;margin:0 0 44px}
.typical .wide{min-width:640px}
.typical svg{display:block;width:100%;max-width:100%;height:auto}
.typical svg text{font:11px var(--mono, ui-monospace, monospace);fill:var(--pencil, #62666D)}
.typical .home{fill:#BFD0C6;background:#BFD0C6}.typical .away{fill:#5E8C78;background:#5E8C78}
.typical .abroad{fill:#C2542D;background:#C2542D}
.typical .none{fill:var(--line, #E3DED3);background:var(--line, #E3DED3)}
.typical .key{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:center;font-size:13px;margin:0 0 12px}
.typical .key span{width:12px;height:12px;border-radius:2px;margin-left:8px}
.typical .key span:first-child{margin-left:0}
.typical dl{display:grid;grid-template-columns:7rem 1fr;gap:8px 12px;margin:0 0 8px;max-width:44rem}
.typical dt{color:var(--pencil, #62666D)}.typical dd{margin:0}
.typical p.rest{margin:0 0 32px}
.typical a{display:inline-flex;align-items:center;min-height:44px}
@media(max-width:600px){.typical h1{font-size:46px}.typical ol.findings li{font-size:22px}}
"""
