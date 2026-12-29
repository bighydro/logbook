"""RFC 0053 rule 7: what is known of a person leaves the record by no export unless its kind is named, and
reaches no model with a day. One fact on a signed day, looked for in all that each way out writes. Nobody
here exists."""

from __future__ import annotations

import json
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from persona import KARI_ID, persona_record
from shared_day import DAY, both, use

from logbook import cli
from logbook.contrib import dream, facts
from logbook.core import crossing, policy, reading, share
from logbook.core.store import Logbook

MARKER = "Fjellhestene"  # the company on the fact, a word nothing else in the records says


def fact(day: str = DAY, tier: int = 2) -> dict[str, Any]:
    payload = {
        "schema": facts.SCHEMA,
        "entity": {"type": "person", "id": KARI_ID, "registry": "logbook"},
        "label": "Kari Nordmann",
        "field": "company",
        "value": MARKER,
        "verdict": "is",
        "basis": "owner",
        "extra": {"batch": "test"},
    }
    assert facts.validate(payload) == []
    return {
        "at": f"{day}T12:00:00Z",
        "source": "manual",
        "kind": facts.KIND,
        "tier": tier,
        "payload": payload,
    }


def everything(path: Path) -> str:
    """Every byte written under `path`, a zip's members opened."""
    found = []
    for file in sorted(f for f in ([path] if path.is_file() else path.rglob("*")) if f.is_file()):
        if zipfile.is_zipfile(file):
            with zipfile.ZipFile(file) as zf:
                found += [zf.read(n).decode("utf-8", "replace") for n in zf.namelist()]
        else:
            found.append(file.read_bytes().decode("utf-8", "replace"))
    return "\n".join(found)


@pytest.fixture
def lb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Logbook:
    lb = persona_record(tmp_path, monkeypatch)
    lb.append_many([fact()])
    path = policy.policy_path(lb.root)
    path.parent.mkdir(exist_ok=True)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.update({name: {"max_tier": 2} for name in ("vault", "site", "dream", "notion", "per-hansen")})
    data["notion"]["include_unsigned"] = True
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(policy, "today", lambda: date(2026, 6, 20))
    return lb


@pytest.mark.parametrize("tier", [2, 3])
def test_a_shared_day_leaves_it_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tier: int) -> None:
    ines, _ola = both(tmp_path, monkeypatch)
    use(monkeypatch, ines)
    monkeypatch.setattr(crossing.SignedGate, "passes", lambda *_a: True)  # the day signed, this line on it
    ines.append_many([fact(tier=tier)])
    chosen = share.select(ines, DAY, tier).lines
    assert "note" in {line["kind"] for line in chosen}  # the day's other tier-2 lines are there
    assert facts.KIND not in {line["kind"] for line in chosen}


@pytest.mark.parametrize("what", ["vault", "site"])
def test_the_exported_pages_do_not_say_it(lb: Logbook, tmp_path: Path, what: str) -> None:
    out = tmp_path / what
    cli.main(["export", what, str(out), "--tier", "1,2"])
    text = everything(out)
    assert "Solvind" in text and MARKER not in text
    assert facts.KIND not in text


def test_a_day_package_says_a_line_is_there_and_never_what_it_holds(lb: Logbook, tmp_path: Path) -> None:
    cli.main(["export", "--day", DAY, "--out", str(tmp_path / "day")])
    assert MARKER not in everything(tmp_path / "day")


def test_the_people_sent_to_notion_do_not_carry_it(lb: Logbook, tmp_path: Path) -> None:
    out = tmp_path / "notion"
    lb.append_many([{**fact(), "payload": {**fact()["payload"], "field": "birthday", "value": "--03-12"}}])
    cli.main(["export", "notion", str(out), "--include-unsigned"])
    persons = json.loads((out / "persons.json").read_text(encoding="utf-8"))
    assert KARI_ID in json.dumps(persons)
    assert MARKER not in everything(out) and "--03-12" not in everything(out)


def test_a_days_dream_is_not_told(lb: Logbook) -> None:
    found = policy.dream_entry(lb.root)
    material = dream.material(lb, DAY, found)
    assert MARKER not in json.dumps(material.data, ensure_ascii=False)


def test_the_kind_is_about_the_record_and_not_about_a_day() -> None:
    assert facts.KIND in reading.BOOKKEEPING and facts.KIND in dream.EXCLUDED_KINDS
    assert crossing.NAMED_ONLY <= reading.BOOKKEEPING
