"""Score every system's answers on the database and write the comparison.

Every gold query runs once, and every system's answer runs once, read-only, on the same
database, so all systems are judged against the same rows. An answer is correct when it
returns the gold rows in any order (execution accuracy, as in PW-24).

What comes out, in ``results/<split>/``:

- ``<system>/outcomes.jsonl``: one line per question: correct or not, and why not;
- ``report.json``: everything below, for tools;
- ``README.md``: the comparison as a reader sees it: accuracy with 95% intervals, the
  same on the sample, slices, latency, cost, the error funnel, head-to-head tables and
  examples.

The template split is judged strictly, as in PW-24: the answer's rows must equal the gold
rows. The free-form split (:data:`COLUMN_JUDGED`) is judged on the columns that answer the
question: the gold columns must be among the answer's columns, row for row, so "VER, 25"
answers "who won?" as well as "VER"; and a driver may be named by code, full name or
number (the set's ``alternatives``). The strict result is kept for those too.

The intervals are Wilson score intervals. A head-to-head counts the questions both systems
answered: those only one got right decide it, and an exact McNemar test says whether the
difference is more than chance.
"""

from __future__ import annotations

import itertools
import json
import math
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import psycopg
from pydantic import BaseModel, ConfigDict

from pitwall_sql import execute
from pitwall_sql.compare import analyse, records, sample
from pitwall_sql.compare.config import CompareConfig, SystemConfig
from pitwall_sql.dataset.files import Example, load
from pitwall_sql.evaluate import Prediction, normalise
from pitwall_sql.safety import UnsafeSQLError, check

COLUMN_JUDGED = frozenset({"freeform"})
"""Splits judged on the columns that answer the question, not on every column."""
MAX_COLUMN_ORDERS = 50_000
"""Most column assignments tried when matching an answer's columns to the gold ones."""


class Scored(BaseModel):
    """One system's answer to one question, judged."""

    model_config = ConfigDict(frozen=True)

    id: str
    category: str
    difficulty: str
    unseen_template: bool
    valid: bool
    exact: bool
    correct: bool
    strict: bool = False
    """Right by the strict judge: exactly the gold rows, no more columns."""
    columns: bool = False
    """Right by the column judge: the gold columns are among the answer's, row for row."""
    ordered: bool
    kind: str | None = None
    """Why it is wrong (an analyse.CLASSES key); None when correct."""
    hint: str = ""
    error: str | None = None
    latency_ms: float | None = None


class Rate(BaseModel):
    """A share of questions, with its 95% Wilson interval."""

    correct: int
    count: int
    rate: float
    low: float
    high: float


class Slice(BaseModel):
    """Accuracy on one slice of the questions."""

    name: str
    rate: Rate


class Cost(BaseModel):
    """What a thousand questions cost at list price."""

    usd_per_1000: float | None
    basis: str


class SystemSummary(BaseModel):
    """One system's scores."""

    name: str
    label: str
    kind: str
    subset: str
    questions: int
    answered: int
    complete: bool
    accuracy: Rate
    strict_accuracy: Rate | None = None
    """For a split judged on columns: the share right by the strict judge."""
    columns_accuracy: Rate | None = None
    """For a split judged strictly: the share right by the column judge, which forgives the
    columns a question did not ask for (the dataset's own column conventions)."""
    on_sample: Rate
    exact_match: float
    valid: float
    ordered: float
    by_category: list[Slice]
    by_difficulty: list[Slice]
    by_template: list[Slice]
    errors: dict[str, int]
    latency_ms_p50: float | None
    latency_ms_p95: float | None
    seconds_per_question: float | None
    batch_size: int | None
    cost: Cost
    model: str
    revision: str | None
    adapter: str | None
    adapter_revision: str | None
    hardware: str
    prompt_version: str
    few_shot: int


class HeadToHead(BaseModel):
    """Two systems on the questions both answered."""

    first: str
    second: str
    questions: int
    both_right: int
    only_first: int
    only_second: int
    both_wrong: int
    p_value: float


class WrongAnswer(BaseModel):
    """A question a system got wrong, for the error analysis."""

    system: str
    kind: str
    hint: str
    question: str
    gold: str
    predicted: str
    error: str | None


class Report(BaseModel):
    """The whole comparison."""

    split: str
    judge: str = "strict"
    """strict (the rows must equal the gold rows) or columns (see COLUMN_JUDGED)."""
    questions: int
    sample_size: int
    drift: int
    systems: list[SystemSummary]
    head_to_head: list[HeadToHead]
    examples: list[WrongAnswer]
    prices: dict[str, Any]


# --- statistics ---------------------------------------------------------------------------------


def wilson(correct: int, count: int, z: float = 1.959964) -> Rate:
    """The share ``correct / count`` with its Wilson score interval (95% by default)."""
    if count == 0:
        return Rate(correct=0, count=0, rate=0.0, low=0.0, high=0.0)
    p = correct / count
    centre = (p + z * z / (2 * count)) / (1 + z * z / count)
    margin = z * math.sqrt(p * (1 - p) / count + z * z / (4 * count * count)) / (1 + z * z / count)
    return Rate(
        correct=correct,
        count=count,
        rate=round(p, 4),
        low=round(max(0.0, centre - margin), 4),
        high=round(min(1.0, centre + margin), 4),
    )


def mcnemar(only_first: int, only_second: int) -> float:
    """Exact two-sided McNemar p-value: could the discordant questions split this way by chance?"""
    n = only_first + only_second
    if n == 0:
        return 1.0
    k = min(only_first, only_second)
    # int / int is exact and correctly rounded at any size; float(2 ** n) overflows past n = 1023
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (1 << n)
    return round(min(1.0, 2.0 * tail), 6)


# --- scoring ------------------------------------------------------------------------------------


type Runner = Callable[[str], execute.Result]


def runner(conn: psycopg.Connection[Any]) -> Runner:
    """Runs a query on ``conn``, read-only, with the PW-24 limits."""
    return lambda sql: execute.run(conn, sql)


def answers_columns(actual: execute.Result, expected: execute.Result) -> bool:
    """True if some of ``actual``'s columns, in some order, hold exactly ``expected``'s rows."""
    width = len(expected.columns)
    if len(actual.rows) != len(expected.rows) or len(actual.columns) < width:
        return False
    if len(actual.columns) == width and actual.unordered_digest == expected.unordered_digest:
        return True
    orders = itertools.islice(itertools.permutations(range(len(actual.columns)), width), MAX_COLUMN_ORDERS)
    for order in orders:
        projected = execute.Result(
            columns=[actual.columns[i] for i in order], rows=[[row[i] for i in order] for row in actual.rows]
        )
        if projected.unordered_digest == expected.unordered_digest:
            return True
    return False


def score_system(
    examples: Sequence[Example],
    predictions: dict[str, Prediction],
    gold: dict[str, execute.Result],
    run: Runner,
    *,
    accepted: dict[str, list[execute.Result]] | None = None,
) -> list[Scored]:
    """Judge one system's answers; a question it has not answered counts as wrong.

    With ``accepted`` (the gold result and its alternatives, per question), an answer is
    judged on its columns (see :func:`answers_columns`); without it, strictly.
    """
    scored: list[Scored] = []
    for example in examples:
        prediction = predictions.get(example.id, Prediction(id=example.id, output="", sql=""))
        expected = gold[example.id]
        fields = {
            "id": example.id,
            "category": example.category,
            "difficulty": example.difficulty,
            "unseen_template": example.unseen_template,
            "latency_ms": prediction.latency_ms,
        }
        sql = prediction.sql
        try:
            check(sql)
            valid = True
        except UnsafeSQLError:
            valid = False
        gold_normal = normalise(example.sql)
        exact = valid and gold_normal is not None and normalise(sql) == gold_normal
        actual: execute.Result | None = None
        error: str | None = None
        if valid:
            try:
                actual = run(sql)
            except execute.ExecutionError as failure:
                error = str(failure)
        strict = actual is not None and actual.unordered_digest == expected.unordered_digest
        options = accepted[example.id] if accepted is not None else [expected]
        columns = strict or (actual is not None and any(answers_columns(actual, o) for o in options))
        correct = columns if accepted is not None else strict
        ordered = actual is not None and actual.digest == expected.digest
        if correct:
            scored.append(
                Scored(
                    **fields,
                    valid=True,
                    exact=exact,
                    correct=True,
                    strict=strict,
                    columns=columns,
                    ordered=ordered,
                )
            )
            continue
        diagnosis = analyse.diagnose(
            sql=sql,
            gold_sql=example.sql,
            valid=valid,
            error=error,
            expected=expected,
            actual=actual,
            extra_columns_allowed=accepted is not None,
        )
        scored.append(
            Scored(
                **fields,
                valid=valid,
                exact=exact,
                correct=False,
                columns=columns,
                ordered=False,
                kind=diagnosis.kind,
                hint=diagnosis.hint,
                error=error,
            )
        )
    return scored


def _rate(items: Sequence[Scored]) -> Rate:
    return wilson(sum(s.correct for s in items), len(items))


def _slices(items: Sequence[Scored], key: Callable[[Scored], str]) -> list[Slice]:
    groups: dict[str, list[Scored]] = defaultdict(list)
    for item in items:
        groups[key(item)].append(item)
    return [Slice(name=name, rate=_rate(group)) for name, group in sorted(groups.items())]


def _cost(system: SystemConfig, record: records.RunRecord | None, gpu_per_hour: float) -> Cost:
    if record is None or not record.timing.answered:
        return Cost(usd_per_1000=None, basis="not run")
    if system.kind == "api":
        per_question = (
            (
                record.input_tokens * system.price_input_per_million
                + record.output_tokens * system.price_output_per_million
            )
            / 1e6
            / record.timing.answered
        )
        tokens = (record.input_tokens + record.output_tokens) / record.timing.answered
        return Cost(
            usd_per_1000=round(per_question * 1000, 4), basis=f"{tokens:,.0f} tokens a question, list price"
        )
    seconds = record.timing.seconds_per_question or 0.0
    return Cost(
        usd_per_1000=round(seconds * 1000 / 3600 * gpu_per_hour, 4),
        basis=(
            f"{seconds:.2f} GPU-seconds a question at batch {record.timing.batch_size}, "
            f"T4 at ${gpu_per_hour}/h"
        ),
    )


def summarise(
    system: SystemConfig,
    scored: Sequence[Scored],
    sample_ids: set[str],
    record: records.RunRecord | None,
    answered: int,
    gpu_per_hour: float,
    *,
    column_judged: bool = False,
) -> SystemSummary:
    """One system's numbers."""
    count = max(len(scored), 1)
    timing = record.timing if record else records.Timing()
    return SystemSummary(
        name=system.name,
        label=system.label,
        kind=system.kind,
        subset="sample" if system.sample_only else "all",
        questions=len(scored),
        answered=answered,
        complete=answered >= len(scored),
        accuracy=_rate(scored),
        strict_accuracy=wilson(sum(s.strict for s in scored), len(scored)) if column_judged else None,
        columns_accuracy=None if column_judged else wilson(sum(s.columns for s in scored), len(scored)),
        on_sample=_rate([s for s in scored if s.id in sample_ids]),
        exact_match=round(sum(s.exact for s in scored) / count, 4),
        valid=round(sum(s.valid for s in scored) / count, 4),
        ordered=round(sum(s.ordered for s in scored) / count, 4),
        by_category=_slices(scored, lambda s: s.category),
        by_difficulty=_slices(scored, lambda s: s.difficulty),
        by_template=_slices(scored, lambda s: "unseen" if s.unseen_template else "seen"),
        errors=dict(Counter(s.kind for s in scored if s.kind)),
        latency_ms_p50=timing.latency_ms_p50,
        latency_ms_p95=timing.latency_ms_p95,
        seconds_per_question=round(timing.seconds_per_question, 4) if timing.seconds_per_question else None,
        batch_size=timing.batch_size,
        cost=_cost(system, record, gpu_per_hour),
        model=system.model,
        revision=record.revision if record else system.revision,
        adapter=record.adapter if record else system.adapter,
        adapter_revision=record.adapter_revision if record else None,
        hardware=record.hardware if record else "",
        prompt_version=record.prompt_version if record else "",
        few_shot=record.few_shot if record else 0,
    )


def head_to_head(first: str, a: Sequence[Scored], second: str, b: Sequence[Scored]) -> HeadToHead:
    """Two systems on the questions both were asked."""
    right_b = {s.id: s.correct for s in b}
    pairs = [(s.correct, right_b[s.id]) for s in a if s.id in right_b]
    only_first = sum(x and not y for x, y in pairs)
    only_second = sum(y and not x for x, y in pairs)
    return HeadToHead(
        first=first,
        second=second,
        questions=len(pairs),
        both_right=sum(x and y for x, y in pairs),
        only_first=only_first,
        only_second=only_second,
        both_wrong=sum(not x and not y for x, y in pairs),
        p_value=mcnemar(only_first, only_second),
    )


def build(
    config: CompareConfig,
    data: Path,
    results: Path,
    run: Runner,
    *,
    examples_per_system: int = 6,
    log: Callable[[str], None] = print,
) -> tuple[Report, dict[str, list[Scored]]]:
    """Score every system that has answers in ``results`` and put the comparison together."""
    comparison = config.comparison
    examples = load(data, comparison.split, sha256=comparison.fingerprint(comparison.split))
    column_judged = comparison.split in COLUMN_JUDGED
    by_id = {e.id: e for e in examples}
    sample_ids = set(sample.stratified(examples, comparison.sample.size, comparison.sample.seed))
    present = [s for s in config.systems if (results / s.name / records.PREDICTIONS).exists()]
    if not present:
        raise SystemExit(
            f"No predictions under {results}: run `python -m pitwall_sql.compare predict` first."
        )

    log(f"Running {len(examples)} gold queries...")
    gold: dict[str, execute.Result] = {}
    for example in examples:
        try:
            gold[example.id] = run(example.sql)
        except execute.ExecutionError as error:
            raise SystemExit(
                f"Gold query {example.id} failed on this database ({error}): "
                "is DATABASE_URL a Pit Wall database?"
            ) from error
    drift = sum(gold[e.id].unordered_digest != e.result.get("unordered_digest") for e in examples)
    accepted: dict[str, list[execute.Result]] | None = None
    if column_judged:
        accepted = {}
        for example in examples:
            options = [gold[example.id]]
            for alternative in example.alternatives:
                try:
                    options.append(run(alternative))
                except execute.ExecutionError:
                    continue
            accepted[example.id] = options

    summaries: list[SystemSummary] = []
    scored_by: dict[str, list[Scored]] = {}
    for system in present:
        asked = [e for e in examples if e.id in sample_ids] if system.sample_only else examples
        predictions = {p.id: p for p in records.read_predictions(results / system.name / records.PREDICTIONS)}
        log(f"Scoring {system.name}: {len(predictions)} answers to {len(asked)} questions...")
        scored = score_system(asked, predictions, gold, run, accepted=accepted)
        scored_by[system.name] = scored
        summaries.append(
            summarise(
                system,
                scored,
                sample_ids,
                records.read_run(results / system.name / records.RUN),
                answered=sum(1 for e in asked if e.id in predictions),
                gpu_per_hour=config.prices.gpu_t4_per_hour,
                column_judged=column_judged,
            )
        )

    reference = present[0].name
    pairs = [
        head_to_head(reference, scored_by[reference], other.name, scored_by[other.name])
        for other in present[1:]
    ]
    wrong_examples: list[WrongAnswer] = []
    for system in present:
        by_kind: dict[str, list[Scored]] = defaultdict(list)
        for item in scored_by[system.name]:
            if item.kind:
                by_kind[item.kind].append(item)
        common = sorted(by_kind, key=lambda kind: -len(by_kind[kind]))
        picks = [by_kind[kind][0] for kind in common][:examples_per_system]
        predictions = {p.id: p for p in records.read_predictions(results / system.name / records.PREDICTIONS)}
        for item in picks:
            example = by_id[item.id]
            wrong_examples.append(
                WrongAnswer(
                    system=system.name,
                    kind=item.kind or "",
                    hint=item.hint,
                    question=example.question,
                    gold=example.sql,
                    predicted=predictions[item.id].sql if item.id in predictions else "",
                    error=item.error,
                )
            )
    report = Report(
        split=comparison.split,
        judge="columns" if column_judged else "strict",
        questions=len(examples),
        sample_size=len(sample_ids),
        drift=drift,
        systems=summaries,
        head_to_head=pairs,
        examples=wrong_examples,
        prices=config.prices.model_dump(),
    )
    return report, scored_by


def write(report: Report, scored_by: dict[str, list[Scored]], results: Path) -> None:
    """Write report.json, each system's outcomes and the README the repo shows."""
    results.mkdir(parents=True, exist_ok=True)
    for name, scored in scored_by.items():
        path = results / name / "outcomes.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as file:
            for item in scored:
                file.write(json.dumps(item.model_dump(exclude_none=True), sort_keys=True) + "\n")
    (results / "report.json").write_text(
        report.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (results / "README.md").write_text(render(report), encoding="utf-8", newline="\n")


# --- the README ---------------------------------------------------------------------------------


def _pct(rate: Rate) -> str:
    return f"{rate.rate:.1%} ({rate.low:.1%} to {rate.high:.1%})" if rate.count else "-"


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    return [_row(header), _row(["---"] * len(header)), *(_row(r) for r in rows)]


def render(report: Report) -> str:
    """The comparison as Markdown."""
    systems = report.systems
    columns = report.judge == "columns"
    judge = (
        [
            "The questions were written by hand, not from the dataset's templates",
            "([freeform/](../../freeform/README.md)). Execution accuracy on the columns that answer the",
            "question: the gold columns must be among the answer's, row for row, and a driver may be",
            "named by code, full name or number. *Strict* also requires no extra columns.",
        ]
        if columns
        else [
            "Execution accuracy: the answer returns the gold rows, in any order, on the same database.",
            "*On the columns* forgives columns the question did not ask for: the gold columns must be",
            "among the answer's, row for row. The fine-tuned model learned which columns this dataset",
            "returns; a prompted model has to guess, so the gap between the two judges is that habit.",
        ]
    )
    lines = [
        f"# Text-to-SQL comparison: {report.split} split",
        "",
        "Generated by `python -m pitwall_sql.compare report`; the method is in",
        "[docs/comparison.md](../../docs/comparison.md).",
        *judge,
        "Ranges are 95% Wilson intervals.",
        "",
        "## Headline",
        "",
        *_table(
            [
                "System",
                "Questions",
                "Execution accuracy",
                "Strict" if columns else "On the columns",
                f"On the sample ({report.sample_size})",
                "Latency p50 / p95",
                "Cost per 1,000",
            ],
            [
                [
                    f"**{s.label}**",
                    f"{s.answered:,} of {s.questions:,}" + ("" if s.complete else " (incomplete)"),
                    _pct(s.accuracy),
                    _pct(s.strict_accuracy)
                    if columns and s.strict_accuracy
                    else _pct(s.columns_accuracy)
                    if s.columns_accuracy
                    else "-",
                    _pct(s.on_sample),
                    f"{s.latency_ms_p50:,.0f} / {s.latency_ms_p95:,.0f} ms" if s.latency_ms_p50 else "-",
                    f"${s.cost.usd_per_1000:.3f}" if s.cost.usd_per_1000 is not None else "-",
                ]
                for s in systems
            ],
        ),
        "",
        "Latency is one question on its own: on the GPU, the timed questions run one at a time;",
        "for the hosted model, every request (network included, waits for rate limits not).",
        "Cost is at list price; every run here was free (Kaggle, Groq free tier).",
        "",
    ]
    for s in systems:
        lines.append(f"- **{s.name}**: {s.cost.basis}.")
    if report.drift:
        lines += [
            "",
            f"Note: {report.drift} gold answers differ from the dataset's stored results on this database.",
        ]

    lines += ["", "## Head to head", ""]
    if report.head_to_head:
        lines += _table(
            ["", "Questions", "Both right", "Only the first", "Only the second", "Both wrong", "p (McNemar)"],
            [
                [
                    f"{h.first} vs {h.second}",
                    f"{h.questions:,}",
                    f"{h.both_right:,}",
                    f"{h.only_first:,}",
                    f"{h.only_second:,}",
                    f"{h.both_wrong:,}",
                    "< 0.001" if h.p_value < 0.001 else f"{h.p_value:.3f}",
                ]
                for h in report.head_to_head
            ],
        )
        lines += ["", "Only the questions one system got right and the other wrong decide a head to head."]
    else:
        lines.append("One system so far.")

    for title, attribute in (
        ("By category", "by_category"),
        ("By difficulty", "by_difficulty"),
        ("Seen and unseen templates", "by_template"),
    ):
        names = sorted({sl.name for s in systems for sl in getattr(s, attribute)})
        lines += ["", f"## {title}", ""]
        lines += _table(
            ["", *[s.name for s in systems]],
            [
                [
                    name,
                    *[
                        next(
                            (
                                f"{sl.rate.rate:.1%} of {sl.rate.count}"
                                for sl in getattr(s, attribute)
                                if sl.name == name
                            ),
                            "-",
                        )
                        for s in systems
                    ],
                ]
                for name in names
            ],
        )

    lines += ["", "## Where each fails", "", "Every wrong answer, by the first thing that went wrong.", ""]
    lines += _table(
        ["", *[s.name for s in systems]],
        [
            [label, *[f"{s.errors.get(kind, 0):,}" for s in systems]]
            for kind, label in analyse.CLASSES.items()
            if any(s.errors.get(kind) for s in systems)
        ]
        + [["**Wrong in total**", *[f"**{sum(s.errors.values()):,}**" for s in systems]]],
    )
    lines += ["", "### Examples", ""]
    for item in report.examples:
        detail = f" ({item.hint} differ)" if item.hint else ""
        lines += [
            f"**{item.system}**: {analyse.CLASSES.get(item.kind, item.kind)}{detail}. {item.question}",
            "",
            "```sql",
            f"-- gold\n{item.gold}",
            f"-- {item.system}\n{item.predicted or '(no SQL)'}",
            "```",
        ]
        if item.error:
            lines += [f"Database: `{item.error}`"]
        lines.append("")

    lines += ["## What answered", ""]
    lines += _table(
        ["System", "Model", "Adapter", "Prompt", "Hardware"],
        [
            [
                s.name,
                f"`{s.model}`" + (f" @ `{s.revision[:12]}`" if s.revision else ""),
                f"`{s.adapter}` @ `{(s.adapter_revision or '')[:12]}`" if s.adapter else "-",
                f"v{s.prompt_version}, {s.few_shot} examples",
                s.hardware,
            ]
            for s in systems
        ],
    )
    return "\n".join(lines) + "\n"
