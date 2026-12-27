"""`figures.beside_a_name` asks one question of thousands of names for every sentence of every draft a
reader prints: a name the sentence does not hold costs no pattern, and the answer is the plain rule's."""

from __future__ import annotations

import random
import re
import sys

import pytest

from logbook.core import figures

MANY = [f"Navn{a}{b} Etternavn{b}{a}" for a in "abcdefghijklmnopqrst" for b in "abcdefghijklmnopqrst"]


def test_a_name_the_sentence_does_not_hold_builds_no_pattern(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two patterns a name, more names than `re` keeps compiled, made a sentence cost seconds."""
    built: list[str] = []
    plain = figures.beside

    def counted(names: str, separators: str) -> str:
        built.append(names)
        return plain(names, separators)

    monkeypatch.setattr(figures, "beside", counted)
    names = [*MANY, "Ola Nordmann"]
    assert not figures.beside_a_name("A quiet day by the river, 3 km on foot.", names)
    assert built == []
    assert figures.beside_a_name("Lunch with ola, 14:00.", names)
    assert set(built) <= {"Ola"}
    built.clear()
    assert not figures.any_adjacent("A quiet day by the river, 3 km on foot.", names)
    assert built == []


def _plainly(text: str, names: list[str]) -> bool:
    """The rule with every name's patterns tried, none left out."""
    found = {n.strip() for n in names if n.strip()}
    found |= {n.split()[0] for n in list(found) if len(n.split()[0]) >= 3}
    if any(figures.adjacent(text, name) for name in found):
        return True
    before, after = figures.LETTER_BEFORE, figures.LETTER_AFTER
    named = any(re.search(before + re.escape(n) + after, text, re.IGNORECASE) for n in found)
    return named and bool(figures.figures(text))


def test_the_answer_is_the_plain_rule_s() -> None:
    names = ["Ola Nordmann", "Kari", "İda Ås", "Ilse Weiß", "Per", "Σοφός Ω", "Room 0 B", "Jo"]
    said = [*names, "ola", "KARI", "ida", "ıda", "ILSE WEIẞ", "Kari", "ΣΟΦΌΣ", "σοφός", "granola", "person"]  # noqa: RUF001
    between = [" ", ", ", " · ", "", "x", " at ", "2", " 14:00 ", " 16 June ", " 3 km ", "7", ". "]
    dice = random.Random(7)
    seen = set()
    for _ in range(4000):
        text = "".join(dice.choice(said) + dice.choice(between) for _ in range(dice.randint(1, 3)))
        text = dice.choice(between) + text
        answer = figures.beside_a_name(text, names)
        assert answer == _plainly(text, names), text
        assert figures.any_adjacent(text, names) == any(figures.adjacent(text, n) for n in names), text
        seen.add(answer)
    assert seen == {True, False}


def test_letters_a_pattern_takes_for_one_fold_to_one() -> None:
    """Every letter `re.IGNORECASE` matches with another folds to the same: no name is passed over."""
    cased = [
        c
        for c in map(chr, range(sys.maxunicode + 1))
        if not "\ud800" <= c <= "\udfff" and (c.lower() != c or c.upper() != c or c.casefold() != c)
    ]
    every = "".join(cased)
    for c in cased:
        for other in re.findall(re.escape(c), every, re.IGNORECASE):
            assert figures.fold(c) == figures.fold(other), (c, other)
