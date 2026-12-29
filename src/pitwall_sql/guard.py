"""The serving guard: what a model's SQL must pass before ``ask_sql`` runs it.

:func:`pitwall_sql.safety.check` is the shared first layer (one read-only SELECT on the Pit
Wall tables, no writes, no system functions); the dataset and the comparison use it too.
A query that reaches a database because a stranger typed a question needs more, so this
adds serving-only rules on top:

- it must read at least one Pit Wall table (no ``SELECT version()`` or ``SELECT 1``);
- functions sqlglot does not know are refused unless they are on a short list of
  harmless PostgreSQL ones (the gold queries use none at all);
- functions that reveal the server or the login, or exist to burn time and memory
  (``current_user``, ``version()``, ``repeat``, ``generate_series``), are refused;
- the bare keywords ``user``, ``current_user`` and the like, which PostgreSQL treats as
  functions, are refused as columns;
- a query longer than :data:`MAX_SQL_CHARS` is refused.

Parsing is one layer, not the only one: the query then runs in a read-only transaction,
as a login that cannot write, with a statement timeout and a row cap
(:mod:`pitwall_sql.adapters.database`).
"""

from __future__ import annotations

from sqlglot import exp

from pitwall_sql.safety import UnsafeSQLError, check
from pitwall_sql.schema import TABLES

MAX_SQL_CHARS = 4_000
"""Longest query accepted; the longest gold query is about a quarter of this."""

ALLOWED_UNTYPED_FUNCTIONS = frozenset(
    {
        "btrim",
        "date_part",
        "initcap",
        "justify_interval",
        "lpad",
        "rpad",
        "split_part",
        "to_char",
        "width_bucket",
    }
)
"""PostgreSQL functions sqlglot parses as unknown that are safe on these tables."""

_DENIED = (
    exp.CurrentUser, exp.SessionUser, exp.CurrentRole, exp.CurrentSchema, exp.CurrentDatabase,
    exp.CurrentVersion, exp.Repeat, exp.GenerateSeries, exp.ExplodingGenerateSeries,
)  # fmt: skip
_SESSION_KEYWORDS = frozenset(
    {"user", "current_user", "session_user", "current_role", "current_schema", "current_catalog"}
)

__all__ = ["MAX_SQL_CHARS", "UnsafeSQLError", "guard"]


def guard(sql: str) -> exp.Query:
    """``sql`` parsed, if it passes the shared safety check and the serving rules.

    Raises:
        UnsafeSQLError: The reason, in words a user (or a model retrying) can act on.
    """
    if len(sql) > MAX_SQL_CHARS:
        raise UnsafeSQLError(f"the query is longer than {MAX_SQL_CHARS} characters")
    tree = check(sql)
    ctes = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    tables = {t.name.lower() for t in tree.find_all(exp.Table)} - ctes
    if not tables & set(TABLES):
        raise UnsafeSQLError("the query reads none of the Pit Wall tables")
    for function in tree.find_all(exp.Func):
        if isinstance(function, _DENIED):
            raise UnsafeSQLError(f"function {function.sql_name().lower()}() is not allowed")
        if isinstance(function, exp.Anonymous) and function.name.lower() not in ALLOWED_UNTYPED_FUNCTIONS:
            raise UnsafeSQLError(f"function {function.name.lower()}() is not allowed")
    for column in tree.find_all(exp.Column):
        if not column.table and column.name.lower() in _SESSION_KEYWORDS:
            raise UnsafeSQLError(f"{column.name.lower()} is not allowed")
    return tree
