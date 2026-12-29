"""Why an answer is wrong: one class per wrong answer, from what the database said.

The classes run from "never got to the database" through "the database refused it" to
"it ran but returned something else", so the counts read as a funnel. For a query that ran
but gave the wrong rows, a comparison of its structure with the gold query (tables,
filters, aggregates, ordering) says where the two part, as a hint for reading examples.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import expressions as exp

from pitwall_sql.execute import Result

CLASSES: dict[str, str] = {
    "no_sql": "No SQL in the reply",
    "not_select": "Refused before running: not one read-only SELECT on the Pit Wall tables",
    "unknown_column": "Database: unknown column",
    "unknown_table": "Database: unknown table",
    "syntax": "Database: syntax error",
    "grouping": "Database: GROUP BY error",
    "types": "Database: type or function error",
    "ambiguous": "Database: ambiguous column",
    "timeout": "Database: statement timeout",
    "too_many_rows": "Database: more rows than allowed",
    "other_error": "Database: other error",
    "wrong_columns": "Ran: different number of columns",
    "empty": "Ran: no rows, the answer has some",
    "wrong_row_count": "Ran: different number of rows",
    "wrong_values": "Ran: same shape, different values",
}
"""Every class, in funnel order, with the label the report uses."""

_DATABASE = [
    ("unknown_column", ("column", "does not exist")),
    ("unknown_table", ("relation", "does not exist")),
    ("syntax", ("syntax error",)),
    ("grouping", ("group by",)),
    ("ambiguous", ("is ambiguous",)),
    ("timeout", ("statement timeout",)),
    ("timeout", ("canceling statement",)),
    ("too_many_rows", ("more than", "rows")),
    ("types", ("operator does not exist",)),
    ("types", ("function", "does not exist")),
    ("types", ("invalid input",)),
    ("types", ("cannot cast",)),
    ("types", ("type",)),
]


@dataclass(frozen=True)
class Diagnosis:
    """Why one answer is wrong."""

    kind: str
    hint: str = ""


def database_error(message: str) -> str:
    """The class of a database error message."""
    text = message.lower()
    for kind, needles in _DATABASE:
        if all(needle in text for needle in needles):
            return kind
    return "other_error"


def diagnose(
    *,
    sql: str,
    gold_sql: str,
    valid: bool,
    error: str | None,
    expected: Result,
    actual: Result | None,
    extra_columns_allowed: bool = False,
) -> Diagnosis:
    """The class of a wrong answer (call it only for answers that were not correct).

    With ``extra_columns_allowed`` (the column judge), an answer with more columns than the
    gold one is not wrong for that, so it is classed by its rows and values instead.
    """
    if not sql.strip():
        return Diagnosis("no_sql")
    if not valid:
        return Diagnosis("not_select")
    if actual is None:
        return Diagnosis(database_error(error or ""))
    too_few = len(actual.columns) < len(expected.columns)
    if too_few or (len(actual.columns) > len(expected.columns) and not extra_columns_allowed):
        return Diagnosis("wrong_columns", structure(sql, gold_sql))
    if not actual.rows and expected.rows:
        return Diagnosis("empty", structure(sql, gold_sql))
    if len(actual.rows) != len(expected.rows):
        return Diagnosis("wrong_row_count", structure(sql, gold_sql))
    return Diagnosis("wrong_values", structure(sql, gold_sql))


def structure(sql: str, gold_sql: str) -> str:
    """Where a query's structure parts from the gold query's, e.g. "filters, ordering"."""
    try:
        ours, gold = (sqlglot.parse_one(q, read="postgres") for q in (sql, gold_sql))
    except sqlglot.errors.SqlglotError:
        return ""
    parts = [
        name
        for name, feature in (
            ("tables", _tables),
            ("filters", _filters),
            ("aggregation", _aggregates),
            ("grouping", _grouping),
            ("ordering", _ordering),
        )
        if feature(ours) != feature(gold)
    ]
    return ", ".join(parts)


def _tables(tree: exp.Expr) -> frozenset[str]:
    ctes = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    return frozenset(t.name for t in tree.find_all(exp.Table) if t.name not in ctes)


def _filters(tree: exp.Expr) -> frozenset[str]:
    columns: set[str] = set()
    for node in (*tree.find_all(exp.Where), *tree.find_all(exp.Having)):
        columns.update(c.name for c in node.find_all(exp.Column))
    return frozenset(columns)


def _aggregates(tree: exp.Expr) -> frozenset[str]:
    return frozenset(type(a).__name__.lower() for a in tree.find_all(exp.AggFunc))


def _grouping(tree: exp.Expr) -> frozenset[str]:
    return frozenset(c.name for group in tree.find_all(exp.Group) for c in group.find_all(exp.Column))


def _ordering(tree: exp.Expr) -> tuple[bool, bool]:
    return (tree.find(exp.Order) is not None, tree.find(exp.Limit) is not None)
