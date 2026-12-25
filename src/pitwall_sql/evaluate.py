"""Score a model's SQL against the dataset: validity, exact match and execution accuracy.

Execution accuracy is the measure that matters: a predicted query is right when it
returns the same rows as the gold query on the same database, whatever its wording.
Both queries are run on the database given, so a database that has moved on since the
dataset was built (new races, corrected data) does not count against the model; the
gold result is also checked against the digest stored in the dataset, and differences
are reported as drift.

Without a database only validity (the SQL parses and passes the safety check) and
exact match (equal after normalisation) are scored. PW-25 uses this module to compare
the fine-tuned model with the prompted baseline on the test split.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import psycopg
import sqlglot
from pydantic import BaseModel, ConfigDict

from pitwall_sql import execute
from pitwall_sql.dataset.files import Example, Split, load
from pitwall_sql.safety import UnsafeSQLError, check


class Prediction(BaseModel):
    """A model's reply to one question, and the SQL taken from it."""

    model_config = ConfigDict(frozen=True)

    id: str
    output: str
    sql: str
    latency_ms: float | None = None
    """Time to answer this question alone; None in a batched run (see the run record)."""
    input_tokens: int | None = None
    output_tokens: int | None = None


class Outcome(BaseModel):
    """How one prediction scored."""

    model_config = ConfigDict(frozen=True)

    id: str
    category: str
    difficulty: str
    unseen_template: bool
    valid: bool
    exact: bool
    correct: bool | None = None
    """Same rows as the gold query, in any order; None when not executed."""
    ordered: bool | None = None
    """Same rows in the same order."""
    drift: bool | None = None
    """The gold query's result differs from the dataset's digest on this database."""
    error: str | None = None


class Group(BaseModel):
    """Scores for a slice of the examples."""

    count: int
    valid: float
    exact_match: float
    execution_accuracy: float | None


class Report(BaseModel):
    """The scores of one set of predictions."""

    split: str
    count: int
    valid: float
    exact_match: float
    execution_accuracy: float | None
    ordered_accuracy: float | None
    drift: int | None
    by_category: dict[str, Group]
    by_difficulty: dict[str, Group]
    by_template_kind: dict[str, Group]


def normalise(sql: str) -> str | None:
    """A canonical rendering for exact match, or None when the SQL does not parse."""
    try:
        return sqlglot.parse_one(sql, read="postgres").sql(dialect="postgres", normalize=True)
    except sqlglot.errors.SqlglotError:
        return None


def judge(example: Example, prediction: Prediction, conn: psycopg.Connection[Any] | None = None) -> Outcome:
    """Score one prediction, running both queries when a connection is given."""
    fields = {
        "id": example.id,
        "category": example.category,
        "difficulty": example.difficulty,
        "unseen_template": example.unseen_template,
    }
    try:
        check(prediction.sql)
    except UnsafeSQLError as error:
        return Outcome(**fields, valid=False, exact=False, correct=False if conn else None, error=str(error))
    gold = normalise(example.sql)
    exact = gold is not None and normalise(prediction.sql) == gold
    if conn is None:
        return Outcome(**fields, valid=True, exact=exact)
    expected = execute.run(conn, example.sql)
    drift = expected.unordered_digest != example.result["unordered_digest"]
    try:
        actual = execute.run(conn, prediction.sql)
    except execute.ExecutionError as error:
        return Outcome(
            **fields, valid=True, exact=exact, correct=False, ordered=False, drift=drift, error=str(error)
        )
    return Outcome(
        **fields,
        valid=True,
        exact=exact,
        correct=actual.unordered_digest == expected.unordered_digest,
        ordered=actual.digest == expected.digest,
        drift=drift,
    )


def score(
    examples: Sequence[Example],
    predictions: Iterable[Prediction],
    *,
    split: str,
    conn: psycopg.Connection[Any] | None = None,
) -> tuple[Report, list[Outcome]]:
    """Score every example; a missing prediction counts as wrong."""
    by_id = {p.id: p for p in predictions}
    outcomes = [judge(e, by_id.get(e.id, Prediction(id=e.id, output="", sql="")), conn) for e in examples]
    executed = conn is not None

    def group(items: list[Outcome]) -> Group:
        return Group(
            count=len(items),
            valid=_rate(o.valid for o in items),
            exact_match=_rate(o.exact for o in items),
            execution_accuracy=_rate(bool(o.correct) for o in items) if executed else None,
        )

    def slices(key: str) -> dict[str, Group]:
        buckets: dict[str, list[Outcome]] = defaultdict(list)
        for outcome in outcomes:
            value = getattr(outcome, key)
            name = ("unseen" if value else "seen") if key == "unseen_template" else str(value)
            buckets[name].append(outcome)
        return {name: group(items) for name, items in sorted(buckets.items())}

    overall = group(outcomes)
    report = Report(
        split=split,
        count=overall.count,
        valid=overall.valid,
        exact_match=overall.exact_match,
        execution_accuracy=overall.execution_accuracy,
        ordered_accuracy=_rate(bool(o.ordered) for o in outcomes) if executed else None,
        drift=sum(bool(o.drift) for o in outcomes) if executed else None,
        by_category=slices("category"),
        by_difficulty=slices("difficulty"),
        by_template_kind=slices("unseen_template"),
    )
    return report, outcomes


def read_predictions(path: Path) -> list[Prediction]:
    """Predictions from a JSON-lines file written by the trainer or the baseline."""
    with path.open(encoding="utf-8") as file:
        return [Prediction.model_validate_json(line) for line in file if line.strip()]


def summary(report: Report) -> str:
    """A few lines for a log or a notebook."""
    lines = [f"{report.split}: {report.count} questions"]
    lines.append(f"  valid SQL           {report.valid:6.1%}")
    lines.append(f"  exact match         {report.exact_match:6.1%}")
    if report.execution_accuracy is not None:
        lines.append(f"  execution accuracy  {report.execution_accuracy:6.1%}")
        lines.append(f"  (same row order     {report.ordered_accuracy:6.1%})")
        if report.drift:
            lines.append(f"  note: {report.drift} gold answers differ from the dataset on this database")
    else:
        lines.append("  execution accuracy  not measured (no DATABASE_URL)")
    return "\n".join(lines)


def _rate(values: Iterable[bool]) -> float:
    items = list(values)
    return round(sum(items) / len(items), 4) if items else 0.0


def main(argv: list[str] | None = None) -> int:
    """Score a predictions file: ``python -m pitwall_sql.evaluate predictions.jsonl``."""
    parser = argparse.ArgumentParser(description="Score text-to-SQL predictions against the dataset.")
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--split", default="validation", choices=["train", "validation", "test"])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, help="write the report as JSON here")
    args = parser.parse_args(argv)
    split: Split = args.split
    examples = load(args.data, split)
    url = os.environ.get("DATABASE_URL")
    conn = execute.connect(url) if url else None
    try:
        report, _ = score(examples, read_predictions(args.predictions), split=split, conn=conn)
    finally:
        if conn is not None:
            conn.close()
    print(summary(report))
    if args.output:
        args.output.write_text(json.dumps(report.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
