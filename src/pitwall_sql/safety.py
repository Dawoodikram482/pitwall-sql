"""Only read-only SELECT statements on the Pit Wall tables get through.

Used to validate every query in the dataset, and later by ``ask_sql`` before a model's
SQL touches the database (with a read-only role, a timeout and a row limit as well:
parsing is one layer, not the only one).
"""

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from pitwall_sql.schema import TABLES

_WRITES = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter,
    exp.Command, exp.Copy, exp.Grant, exp.TruncateTable, exp.Set, exp.Use,
)  # fmt: skip
_FUNCTION_PREFIXES = ("pg_", "lo_", "dblink", "set_config", "current_setting", "query_to_xml", "txid_")


class UnsafeSQLError(ValueError):
    """The SQL is not a single read-only SELECT on the allowed tables."""


def check(sql: str) -> exp.Query:
    """Parse ``sql`` and return it if it is one read-only SELECT on the Pit Wall tables.

    Raises:
        UnsafeSQLError: Not parseable, several statements, a write or DDL, a table outside
            :data:`~pitwall_sql.schema.TABLES`, or a system function (``pg_sleep``...).
    """
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except SqlglotError as error:  # ParseError, and TokenError for e.g. an unterminated string
        raise UnsafeSQLError(f"not valid SQL: {str(error).splitlines()[0]}") from error
    if len(statements) != 1:
        raise UnsafeSQLError(f"expected one statement, got {len(statements)}")
    (tree,) = statements
    if not isinstance(tree, exp.Query):
        raise UnsafeSQLError(f"only SELECT queries are allowed, got {tree.key.upper()}")
    for node in tree.walk():
        if isinstance(node, _WRITES):
            raise UnsafeSQLError(f"{node.key.upper()} is not allowed")
        if isinstance(node, exp.Select) and node.args.get("locks"):
            raise UnsafeSQLError("SELECT ... FOR UPDATE is not allowed")
    ctes = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if name in ctes:
            continue
        if table.db and table.db.lower() != "public":
            raise UnsafeSQLError(f"schema {table.db!r} is not allowed")
        if name not in TABLES:
            raise UnsafeSQLError(f"table {name!r} is not allowed; the tables are {', '.join(TABLES)}")
    for function in tree.find_all(exp.Anonymous, exp.Func):
        name = (function.name if isinstance(function, exp.Anonymous) else function.sql_name()).lower()
        if name.startswith(_FUNCTION_PREFIXES):
            raise UnsafeSQLError(f"function {name}() is not allowed")
    return tree
