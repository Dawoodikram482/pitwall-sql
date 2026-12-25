"""Small datasets and configurations for the comparison tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pitwall_sql.compare.config import CompareConfig
from pitwall_sql.dataset.files import write_jsonl


def row(
    n: int, *, category: str = "results", difficulty: str = "easy", unseen: bool = False, sql: str = ""
) -> dict[str, Any]:
    return {
        "id": f"q{n:03d}",
        "question": f"Question {n}?",
        "sql": sql or f"SELECT {n} AS answer",
        "category": category,
        "difficulty": difficulty,
        "unseen_template": unseen,
        "result": {"unordered_digest": "x"},
    }


def dataset(root: Path, test: list[dict[str, Any]], train: list[dict[str, Any]] | None = None) -> Path:
    data = root / "data"
    write_jsonl(data / "test.jsonl", test)
    write_jsonl(
        data / "train.jsonl",
        train
        or [
            row(900, category="results"),
            row(901, category="pace", difficulty="hard"),
            row(902, category="pace"),
            row(903, category="pit_stops"),
        ],
    )
    return data


def config(**overrides: Any) -> CompareConfig:
    base: dict[str, Any] = {
        "comparison": {"split": "test", "sample": {"size": 4, "seed": 1}, "latency": {"questions": 2}},
        "systems": [
            {"name": "finetuned", "label": "Tuned", "kind": "local", "model": "org/m", "batch_size": 3},
            {"name": "base", "label": "Base", "kind": "local", "model": "org/m", "few_shot": True},
            {
                "name": "hosted",
                "label": "Hosted",
                "kind": "api",
                "model": "org/big",
                "base_url": "https://api.example.com/v1",
                "api_key_env": "TEST_KEY",
                "few_shot": True,
                "sample_only": True,
                "price_input_per_million": 0.15,
                "price_output_per_million": 0.6,
            },
        ],
    }
    return CompareConfig.model_validate(base | overrides)
