"""Run a query read-only and fingerprint its result.

A query's result is reduced to a canonical form (numbers rounded to 3 decimals, times
as ISO strings) and hashed. Two queries are equivalent on this database when their
digests match, which is how the dataset checks that every way of naming a race gives
the same answer, and how execution accuracy compares a model's SQL with the gold SQL.
"""

import datetime as dt
import decimal
import hashlib
import json
from dataclasses import dataclass
from typing import Any

import psycopg

from pitwall_sql.safety import check


@dataclass(frozen=True)
class Result:
    """A query's columns and rows, in canonical form."""

    columns: list[str]
    rows: list[list[Any]]

    @property
    def digest(self) -> str:
        """SHA-256 of the rows in their order: equal for the same answer in the same order."""
        return _sha(self.rows)

    @property
    def unordered_digest(self) -> str:
        """SHA-256 of the rows sorted: equal for the same answer in any order."""
        return _sha(sorted(self.rows, key=lambda row: json.dumps(row)))


class ExecutionError(RuntimeError):
    """The database refused or failed the query (syntax, unknown column, timeout...)."""


def run(conn: psycopg.Connection[Any], sql: str, *, timeout_ms: int = 5_000, max_rows: int = 1_000) -> Result:
    """Check ``sql`` with the safety parser, then run it in a read-only transaction.

    Raises:
        pitwall_sql.safety.UnsafeSQLError: The SQL is not a read-only SELECT.
        ExecutionError: The database failed it, or it returned more than ``max_rows`` rows.
    """
    check(sql)
    try:
        with conn.transaction(force_rollback=True), conn.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(f"SET LOCAL statement_timeout = {int(timeout_ms)}")
            cursor.execute(sql.encode())
            columns = [c.name for c in cursor.description or []]
            rows = cursor.fetchmany(max_rows + 1)
    except psycopg.Error as error:
        raise ExecutionError(str(error).strip().splitlines()[0]) from error
    if len(rows) > max_rows:
        raise ExecutionError(f"more than {max_rows} rows")
    return Result(columns=columns, rows=[[canonical(value) for value in row] for row in rows])


def canonical(value: Any) -> Any:  # noqa: ANN401 - any database value
    """A database value as stable JSON: numbers rounded to 3 decimals, times as ISO strings."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, decimal.Decimal | float):
        number = round(float(value), 3)
        return int(number) if number.is_integer() else number
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, dt.timedelta):
        return round(value.total_seconds(), 3)
    return str(value)


def connect(url: str) -> psycopg.Connection[Any]:
    """A connection for ``postgresql://`` or SQLAlchemy-style ``postgresql+psycopg://`` URLs."""
    return psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1))


def _sha(rows: list[list[Any]]) -> str:
    payload = json.dumps(rows, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()
