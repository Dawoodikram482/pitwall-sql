"""The committed dataset in data/: structure, splits and safety, checked without a database."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from pitwall_sql.dataset.build import SPLITS, TEST_RACES, VALIDATION_RACES
from pitwall_sql.dataset.templates import TEMPLATES
from pitwall_sql.safety import check

DATA = Path(__file__).parents[2] / "data"
FIELDS = {
    "id", "split", "question", "sql", "template_id", "category", "difficulty", "unseen_template",
    "year", "race", "naming", "result",
}  # fmt: skip


def load(split: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (DATA / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def data() -> dict[str, list[dict[str, Any]]]:
    return {split: load(split) for split in SPLITS}


def test_every_row_is_complete_and_in_its_file(data: dict[str, list[dict[str, Any]]]) -> None:
    templates = {t.id: t for t in TEMPLATES}
    for split, rows in data.items():
        assert rows, split
        for row in rows:
            assert set(row) == FIELDS
            assert row["split"] == split
            template = templates[row["template_id"]]
            assert (row["category"], row["difficulty"], row["unseen_template"]) == (
                template.category, template.difficulty, template.unseen,
            )  # fmt: skip
            assert row["result"]["row_count"] >= 1
            assert len(row["result"]["digest"]) == 64


def test_ids_and_questions_are_unique(data: dict[str, list[dict[str, Any]]]) -> None:
    rows = [row for split in data.values() for row in split]
    ids = Counter(row["id"] for row in rows)
    questions = Counter(row["question"] for row in rows)

    assert max(ids.values()) == 1
    assert max(questions.values()) == 1


def test_held_out_races_never_reach_training(data: dict[str, list[dict[str, Any]]]) -> None:
    train_races = {row["race"] for row in data["train"]}

    assert not train_races & (TEST_RACES | VALIDATION_RACES)
    assert {row["race"] for row in data["test"] if not row["unseen_template"]} - {None} == TEST_RACES
    assert {row["race"] for row in data["validation"]} - {None} == VALIDATION_RACES


def test_unseen_templates_are_only_in_test(data: dict[str, list[dict[str, Any]]]) -> None:
    unseen = {t.id for t in TEMPLATES if t.unseen}

    assert {row["template_id"] for row in data["test"] if row["unseen_template"]} == unseen
    for split in ("train", "validation"):
        assert not {row["template_id"] for row in data[split]} & unseen


def test_every_query_passes_the_safety_check(data: dict[str, list[dict[str, Any]]]) -> None:
    for rows in data.values():
        for row in rows:
            check(row["sql"])


def test_stats_and_card_match_the_files(data: dict[str, list[dict[str, Any]]]) -> None:
    stats = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))
    card = (DATA / "README.md").read_text(encoding="utf-8")

    assert stats["examples"] == {split: len(rows) for split, rows in data.items()}
    for split, rows in data.items():
        assert f"| {split} | {len(rows):,} |" in card
