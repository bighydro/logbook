#!/usr/bin/env python3
"""Regenerate logbook/tables/countries.csv from the zone database's iso3166.tab (public domain).

    uv run python scripts/make_countries.py [iso3166.tab]

Reads the file given, else the one this machine's zone database carries."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

SOURCE = Path("/usr/share/zoneinfo/iso3166.tab")
OUT = Path(__file__).resolve().parents[1] / "logbook" / "tables" / "countries.csv"
HEAD = (
    "# the zone database's iso3166.tab (public domain): ISO 3166-1 alpha-2 country, English name;"
    " scripts/make_countries.py\n"
)


def main() -> None:
    text = (Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE).read_text(encoding="utf-8")
    rows = [line.split("\t")[:2] for line in text.splitlines() if line and not line.startswith("#")]
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        fh.write(HEAD)
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["country", "name"])
        writer.writerows(sorted(rows))
    print(f"{len(rows)} countries -> {OUT}")


if __name__ == "__main__":
    main()
