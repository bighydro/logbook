"""A written name is looked up, not compared with every person the record knows: a full read of
People asks once for each name a photo, a note or a transcript carries (invented names)."""

from __future__ import annotations

import random
from collections.abc import Mapping

import pytest

from logbook.core import present
from logbook.core.resolve import Identity, Ref


class Counted(str):
    """A label that counts how often it is taken apart."""

    splits = 0

    def split(self, *args, **kwargs):  # type: ignore[no-untyped-def, override]
        Counted.splits += 1
        return super().split(*args, **kwargs)


def _table(labels: list[str]) -> dict[Ref, Identity]:
    return {
        ("email", f"p{n}@example.org"): Identity(f"e{n}", "person", label) for n, label in enumerate(labels)
    }


def test_many_names_asked_do_not_read_every_label_each_time() -> None:
    people = 300
    table = _table([Counted(f"First{n} Last{n}") for n in range(people)])
    Counted.splits = 0
    for n in range(200):
        assert present.by_name(f"first{n}  LAST{n}", table) == (f"e{n}", f"First{n} Last{n}")
        assert present.by_name(f"First{n}", table) == (f"e{n}", f"First{n} Last{n}")
        assert present.by_label(f"First{n}", table) == (None, None)
    assert Counted.splits <= 3 * people


def _compared(name: str, table: Mapping[Ref, Identity], *, loose: bool) -> tuple[str | None, str | None]:
    """The rule said plainly: every label compared with the name."""
    labels: dict[str, str] = {}
    for who in table.values():
        if who.entity and who.label and who.type in present.PERSON_TYPES:
            labels.setdefault(who.entity, who.label)
    wanted = " ".join(name.split()).casefold()
    found = [(e, x) for e, x in labels.items() if " ".join(x.split()).casefold() == wanted]
    if len(found) != 1 and loose:
        first = wanted.split(" ")[0]
        found = [(e, x) for e, x in labels.items() if x.split()[0].casefold() == first]
    return found[0] if len(found) == 1 else (None, None)


@pytest.mark.parametrize("seed", range(5))
def test_a_name_finds_who_a_plain_comparison_finds(seed: int) -> None:
    pick = random.Random(seed)
    words = ["Kari", "kari", "KARI", "Ola", "Straße", "STRASSE", "Åse", "Nordmann", "Li"]
    labels = [(" " * pick.randint(1, 2)).join(pick.choices(words, k=pick.randint(1, 3))) for _ in range(12)]
    table = _table(labels)
    # the same person under a second ref and label, a place, and a ref that names nobody
    table[("phone", "+4707700900123")] = Identity("e0", "person", "Another Name")
    table[("place", "x")] = Identity("place-1", "place", "Oslo")
    table[("email", "nobody@example.org")] = Identity(None, None, "Nobody")
    asked = [*labels, *words, "Another Name", "Another", "Oslo", "Nobody", "", "  ", "Kari Someone"]
    for name in asked:
        assert present.by_name(name, table) == _compared(name, table, loose=True), name
        assert present.by_label(name, table) == _compared(name, table, loose=False), name


def test_a_table_that_is_another_is_read_anew() -> None:
    one, two = _table(["Kari Nordmann"]), _table(["Ola Nordmann"])
    assert present.by_name("Kari", one)[0] == "e0"
    assert present.by_name("Kari", two) == (None, None)
    assert present.by_name("Ola", two)[0] == "e0"


def test_a_label_of_only_spaces_names_nobody() -> None:
    table = _table(["  ", "Kari Nordmann"])
    assert present.by_name("Kari", table) == ("e1", "Kari Nordmann")
