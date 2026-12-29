"""The hand-written free-form questions (PW-25): load, check on the database, write.

The template dataset is generated from the same templates the model was trained on, so
its accuracy is in-domain. These questions were written by hand, freely: casual wording,
circuit names and first names, combined conditions, comparisons, yes/no and season-wide
questions. Their gold SQL lives in ``freeform/questions.toml``; this module checks it on a
real database and writes ``data/freeform.jsonl`` for the comparison::

    DATABASE_URL=... python -m pitwall_sql.freeform verify

Every gold query must run, read-only, and return a usable answer (not empty, not all NULL,
not longer than the dataset's limit). For a question whose answer names drivers, the
same query naming them by full name and by number is stored too (``alternatives``), so an
answer is not marked wrong for saying "Max VERSTAPPEN" instead of "VER". The run also
writes ``freeform/REVIEW.md``: each question with its reading, SQL and answer, for a
person to check that the gold answer is what a fan would mean.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal

import sqlglot
from pydantic import BaseModel, ConfigDict, Field
from sqlglot import expressions as exp

from pitwall_sql import execute
from pitwall_sql.dataset.build import usable
from pitwall_sql.dataset.files import fingerprint
from pitwall_sql.safety import UnsafeSQLError, check

QUESTIONS = Path("freeform/questions.toml")
OUTPUT = Path("data/freeform.jsonl")
REVIEW = Path("freeform/REVIEW.md")
CONFIG = Path("configs/compare.toml")
DRIVER_FORMS = ("full_name", "driver_number")
"""Other ways a driver can be named in an answer, besides the three-letter code."""


class Question(BaseModel):
    """One hand-written question and its gold query."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z_]+\.\d{2}$")
    category: str
    difficulty: Literal["easy", "medium", "hard"]
    question: str
    sql: str
    note: str = ""


class Checked(BaseModel):
    """A question after its run on the database: the row for data/freeform.jsonl, or a problem."""

    question: Question
    problem: str | None = None
    result: execute.Result | None = None
    alternatives: list[str] = Field(default_factory=list)

    model_config = ConfigDict(arbitrary_types_allowed=True)


def load(path: Path = QUESTIONS) -> list[Question]:
    """The questions, in file order; ids must be unique."""
    with path.open("rb") as file:
        questions = [Question.model_validate(q) for q in tomllib.load(file)["question"]]
    ids = [q.id for q in questions]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate question ids: {', '.join(duplicates)}")
    return questions


def driver_variants(sql: str) -> list[str]:
    """The query naming its drivers another way: by full name, then by number.

    Only the outermost SELECT's own columns change (and its GROUP BY and ORDER BY, so a
    grouped query stays valid); filters such as ``d.name_acronym = 'HAM'`` stay as they are.
    A query that does not output ``name_acronym`` has no variants.
    """
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except sqlglot.errors.SqlglotError:
        return []
    if not isinstance(tree, exp.Select) or not any(_is_code(e) for e in tree.expressions):
        return []
    variants: list[str] = []
    for form in DRIVER_FORMS:
        copy = tree.copy()
        for node in [*copy.expressions, *_clause(copy, "group"), *_clause(copy, "order")]:
            for column in [node] if _is_code(node) else list(node.find_all(exp.Column)):
                if _is_code(column):
                    column.set("this", exp.to_identifier(form))
        variants.append(copy.sql(dialect="postgres"))
    return variants


def _is_code(node: exp.Expr) -> bool:
    return isinstance(node, exp.Column) and node.name == "name_acronym"


def _clause(select: exp.Select, name: str) -> list[exp.Expr]:
    clause = select.args.get(name)
    return list(clause.expressions) if clause is not None else []


type Runner = Callable[[str], execute.Result]


def verify(questions: Sequence[Question], run: Runner) -> list[Checked]:
    """Run every gold query (and its driver variants) and say what is wrong with any."""
    checked: list[Checked] = []
    for question in questions:
        try:
            check(question.sql)
            result = run(question.sql)
        except (UnsafeSQLError, execute.ExecutionError) as error:
            checked.append(Checked(question=question, problem=f"{type(error).__name__}: {error}"))
            continue
        problem = usable(result)
        alternatives: list[str] = []
        for variant in driver_variants(question.sql):
            try:
                check(variant)
                if len(run(variant).rows) == len(result.rows):
                    alternatives.append(variant)
            except (UnsafeSQLError, execute.ExecutionError):
                continue
        checked.append(Checked(question=question, problem=problem, result=result, alternatives=alternatives))
    return checked


def row(item: Checked) -> dict[str, object]:
    """The data/freeform.jsonl line of a question that passed."""
    if item.result is None:
        raise ValueError(f"{item.question.id} has no result")
    q, result = item.question, item.result
    return {
        "id": f"freeform.{q.id}",
        "split": "freeform",
        "question": q.question,
        "sql": " ".join(q.sql.split()),
        "category": q.category,
        "difficulty": q.difficulty,
        "unseen_template": True,
        "note": q.note,
        "alternatives": item.alternatives,
        "result": {
            "columns": result.columns,
            "row_count": len(result.rows),
            "digest": result.digest,
            "unordered_digest": result.unordered_digest,
            "preview": result.rows[:3],
        },
    }


def write(checked: Sequence[Checked], output: Path = OUTPUT, review: Path = REVIEW) -> int:
    """Write the questions that passed and the review sheet; returns how many passed."""
    passed = [c for c in checked if c.problem is None]
    output.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(row(c), ensure_ascii=False, sort_keys=True, default=str) for c in passed]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    review.parent.mkdir(parents=True, exist_ok=True)
    review.write_text(render_review(checked), encoding="utf-8", newline="\n")
    return len(passed)


def render_review(checked: Sequence[Checked]) -> str:
    """The review sheet: every question, how it was read, its SQL and its answer."""
    lines = [
        "# Free-form questions: review sheet",
        "",
        "Written by `python -m pitwall_sql.freeform verify`. For each question: is it something a",
        "fan would ask, and is the answer what they would mean? Disagree with a reading in",
        "`freeform/questions.toml` (`note`), not here: this file is regenerated.",
        "",
        f"{sum(c.problem is None for c in checked)} of {len(checked)} questions pass.",
        "",
    ]
    for item in checked:
        q = item.question
        lines += [f"## {q.id} ({q.difficulty}): {q.question}", ""]
        if q.note:
            lines += [f"*Reading:* {q.note}", ""]
        lines += ["```sql", q.sql.strip(), "```", ""]
        if item.problem:
            lines += [f"**Problem:** {item.problem}", ""]
        if item.result is not None:
            rows = item.result.rows[:5]
            lines.append(f"Answer ({len(item.result.rows)} row{'s' if len(item.result.rows) != 1 else ''}):")
            lines.append("")
            lines.append("| " + " | ".join(item.result.columns) + " |")
            lines.append("| " + " | ".join("---" for _ in item.result.columns) + " |")
            lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in rows]
            if len(item.result.rows) > len(rows):
                lines.append(f"| ... {len(item.result.rows) - len(rows)} more |")
            lines.append("")
        if item.alternatives:
            forms = " or ".join(_form(sql) for sql in item.alternatives)
            lines += [f"Also accepted: the drivers named by {forms}.", ""]
    return "\n".join(lines)


def pin(config: Path, output: Path) -> str:
    """Write ``output``'s fingerprint into the comparison config's ``freeform_sha256``."""
    value = fingerprint(output)
    text = config.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'^(freeform_sha256\s*=\s*)"(?:[0-9a-f]{64})?"', rf'\g<1>"{value}"', text, flags=re.MULTILINE
    )
    if count != 1:
        raise ValueError(f"{config} has no freeform_sha256 line to pin")
    config.write_text(updated, encoding="utf-8", newline="\n")
    return value


def _form(variant: str) -> str:
    """How a variant names its drivers, for the review sheet."""
    head = variant.split(" FROM ", 1)[0]
    return "full name" if "full_name" in head else "number" if "driver_number" in head else "another column"


def main(argv: list[str] | None = None) -> int:
    """``verify``: check every question on DATABASE_URL and write the set."""
    parser = argparse.ArgumentParser(
        prog="python -m pitwall_sql.freeform", description=__doc__.splitlines()[0]
    )
    parser.add_argument("command", choices=["verify"])
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--review", type=Path, default=REVIEW)
    parser.add_argument("--config", type=Path, default=CONFIG, help="where to pin the set's fingerprint")
    args = parser.parse_args(argv)
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Set DATABASE_URL to a Pit Wall database (the read-only login is enough).")
        return 2
    questions = load(args.questions)
    with execute.connect(url) as conn:
        checked = verify(questions, lambda sql: execute.run(conn, sql))
    passed = write(checked, args.output, args.review)
    for item in checked:
        if item.problem:
            print(f"{item.question.id}: {item.problem}")
    print(f"{passed} of {len(checked)} questions pass; {args.output} and {args.review} written.")
    if passed != len(checked):
        print("Not pinned: send the problems above to be fixed, then run verify again.")
        return 1
    print(f"Pinned {pin(args.config, args.output)[:12]}... in {args.config}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
