"""The builder on the fixture database (pitwall-mcp's: the 2026 calendar, laps for a few races)."""

import json
import random
from pathlib import Path
from typing import Any

import psycopg
import pytest

from pitwall_sql.dataset import build, forms
from pitwall_sql.dataset.build import Report, Values, split_of
from pitwall_sql.dataset.forms import Form, Race
from pitwall_sql.dataset.templates import TEMPLATES, Template
from pitwall_sql.execute import Result, run

MONACO = Race(11299, 2026, "Monaco Grand Prix", "Monaco", "Monte Carlo", "Monte Carlo")
BRITAIN = Race(11326, 2026, "British Grand Prix", "United Kingdom", "Silverstone", "Silverstone")
SINGAPORE = Race(11388, 2026, "Singapore Grand Prix", "Singapore", "Marina Bay", "Singapore")


@pytest.fixture(scope="module")
def built(loaded: str) -> tuple[list[dict[str, Any]], Report]:
    with psycopg.connect(loaded) as conn:
        return build.build(conn, seed=23, variants=2)


def test_every_example_reruns_to_its_digest(
    built: tuple[list[dict[str, Any]], Report], conn: psycopg.Connection[Any]
) -> None:
    examples, _ = built
    assert len(examples) > 300
    for example in random.Random(1).sample(examples, 60):
        assert run(conn, example["sql"]).digest == example["result"]["digest"], example["id"]


def test_the_build_covers_every_template_with_data(built: tuple[list[dict[str, Any]], Report]) -> None:
    examples, report = built
    assert {e["category"] for e in examples} == {t.category for t in TEMPLATES}
    assert sum(report.kept.values()) == len(examples)
    assert len({e["id"] for e in examples}) == len(examples)


def test_splits_hold_out_races_and_unseen_templates(built: tuple[list[dict[str, Any]], Report]) -> None:
    examples, _ = built
    for e in examples:
        if e["unseen_template"] or e["race"] in build.TEST_RACES:
            assert e["split"] == "test"
        elif e["race"] in build.VALIDATION_RACES:
            assert e["split"] == "validation"
        elif e["race"] is not None:
            assert e["split"] == "train"
    unseen = [e for e in examples if e["unseen_template"]]
    assert 0 < len(unseen) <= 3 * build.MAX_UNSEEN


def test_season_questions_split_by_a_stable_hash() -> None:
    template = next(t for t in TEMPLATES if t.id == "season.driver_wins")
    splits = {split_of(template, Values(year=2026, driver=(code, code))) for code in map(str, range(200))}

    assert splits == {"train", "validation", "test"}
    assert split_of(template, Values(year=2026, driver=("VER", "x"))) == split_of(
        template, Values(year=2026, driver=("VER", "x"))
    )
    race_template = next(t for t in TEMPLATES if t.id == "results.winner")
    assert split_of(race_template, Values(year=2026, race=MONACO)) == "test"
    assert split_of(race_template, Values(year=2026, race=BRITAIN)) == "validation"
    assert split_of(race_template, Values(year=2026, race=SINGAPORE)) == "train"


def test_a_naming_that_matches_other_rows_is_dropped(
    conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = forms.race_forms

    def with_a_bad_one(race: Race, season: list[Race]) -> list[Form]:
        return [*real(race, season), Form("too_broad", f"the {race.year} race", "{a}.year = 2026")]

    monkeypatch.setattr(build, "race_forms", with_a_bad_one)
    template = next(t for t in TEMPLATES if t.id == "results.winner")
    report = Report()

    kept = build._examples(
        conn, template, Values(year=2026, race=SINGAPORE), [SINGAPORE], random.Random(0), 9, report
    )

    assert report.ambiguous_forms == {"too_broad": 1}
    assert all(e["naming"]["race"] != "too_broad" for e in kept)
    assert len(kept) >= 2


def test_unusable_answers_are_dropped(conn: psycopg.Connection[Any]) -> None:
    template = Template("x.none", "results", "easy", ("Who won {race}?", "Winner of {race}?"),
                        "SELECT 1 FROM meetings m WHERE m.year = 1900 AND {race}", "race")  # fmt: skip
    report = Report()

    kept = build._examples(
        conn, template, Values(year=2026, race=SINGAPORE), [SINGAPORE], random.Random(0), 2, report
    )

    assert kept == []
    assert report.dropped == {"x.none: empty": 1}
    assert build.usable(Result(["a"], [[None]])) == "all null"
    assert build.usable(Result(["a"], [[1]] * (build.MAX_ROWS + 1))) == "too long"


def test_broken_sql_is_dropped_not_fatal(conn: psycopg.Connection[Any]) -> None:
    template = Template("x.broken", "results", "easy", ("Who won {race}?", "Winner of {race}?"),
                        "SELECT nothing FROM meetings m WHERE {race}", "race")  # fmt: skip
    report = Report()

    assert (
        build._examples(
            conn, template, Values(year=2026, race=SINGAPORE), [SINGAPORE], random.Random(0), 2, report
        )
        == []
    )
    assert report.dropped == {"x.broken: ExecutionError": 1}


def test_write_and_main(loaded: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert build.main(["--database-url", loaded, "--output", str(tmp_path), "--variants", "1"]) == 0

    summary = json.loads(capsys.readouterr().out)
    stats = json.loads((tmp_path / "stats.json").read_text())
    counted = {s: len((tmp_path / f"{s}.jsonl").read_text().splitlines()) for s in build.SPLITS}
    assert summary["examples"] == stats["examples"] == counted
    card = (tmp_path / "README.md").read_text()
    assert card.startswith("---\nlicense: cc-by-4.0")
    assert f"| train | {counted['train']:,} |" in card


def test_main_needs_a_database(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert build.main(["--database-url", ""]) == 2
    assert "set DATABASE_URL" in capsys.readouterr().err
