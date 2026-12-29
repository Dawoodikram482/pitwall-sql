"""Runs a guarded query against the Pit Wall database, as narrowly as PostgreSQL allows.

Every query gets a fresh connection (the free database sleeps; a pool would hold dead
connections), a ``READ ONLY`` transaction that is always rolled back, a statement timeout,
and at most ``max_rows`` rows back (plus one, to know there were more). Long text values
are cut, so one huge cell cannot flood the reply.

Before the first query the login itself is checked: if it may insert, update, delete or
truncate any Pit Wall table, the service refuses to answer. A read-only transaction already
stops writes, but the right login is the layer that does not depend on this code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql as pgsql

from pitwall_sql.execute import ExecutionError, canonical
from pitwall_sql.schema import TABLES

MAX_CELL_CHARS = 200


class DatabaseUnavailableError(RuntimeError):
    """The database cannot be reached, or the login is not safe to answer with."""


@dataclass(frozen=True)
class Rows:
    """A query's columns and its first rows."""

    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class ReadOnlyDatabase:
    """The Pit Wall database, through a login that should only read."""

    def __init__(
        self, url: str, *, timeout_ms: int, max_rows: int, require_read_only_login: bool = True
    ) -> None:
        self._url = url.replace("postgresql+psycopg://", "postgresql://", 1)
        self._timeout_ms = timeout_ms
        self._max_rows = max_rows
        self._require_read_only = require_read_only_login
        self._login_checked = False

    def run(self, sql: str) -> Rows:
        """Run ``sql`` (already guarded) and return its first rows.

        Raises:
            DatabaseUnavailableError: Cannot connect, or the login can write.
            ExecutionError: The database refused or cancelled the query.
        """
        try:
            conn = psycopg.connect(self._url, connect_timeout=10, autocommit=False)
        except psycopg.Error as error:
            raise DatabaseUnavailableError("cannot connect to the database") from error
        with conn:
            if self._require_read_only and not self._login_checked:
                self._check_login(conn)
            try:
                with conn.transaction(force_rollback=True), conn.cursor() as cursor:
                    cursor.execute("SET TRANSACTION READ ONLY")
                    cursor.execute(
                        pgsql.SQL("SET LOCAL statement_timeout = {}").format(pgsql.Literal(self._timeout_ms))
                    )
                    cursor.execute(sql.encode())
                    columns = [c.name for c in cursor.description or []]
                    fetched = cursor.fetchmany(self._max_rows + 1)
            except psycopg.errors.QueryCanceled as error:
                raise ExecutionError(f"the query took longer than {self._timeout_ms} ms") from error
            except psycopg.OperationalError as error:
                raise DatabaseUnavailableError("lost the connection to the database") from error
            except psycopg.Error as error:
                raise ExecutionError(str(error).strip().splitlines()[0]) from error
        truncated = len(fetched) > self._max_rows
        rows = [[_cell(value) for value in row] for row in fetched[: self._max_rows]]
        return Rows(columns=columns, rows=rows, truncated=truncated)

    def _check_login(self, conn: psycopg.Connection[Any]) -> None:
        query = pgsql.SQL(
            "SELECT bool_or(has_table_privilege(current_user, t, 'INSERT,UPDATE,DELETE,TRUNCATE')) "
            "FROM unnest({}::text[]) AS t"
        ).format(pgsql.Literal(list(TABLES)))
        with conn.transaction(force_rollback=True), conn.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        if row and row[0]:
            raise DatabaseUnavailableError(
                "the database login can write to the Pit Wall tables; use the read-only login"
            )
        self._login_checked = True


def _cell(value: Any) -> Any:  # noqa: ANN401 - any database value
    value = canonical(value)
    if isinstance(value, str) and len(value) > MAX_CELL_CHARS:
        return value[:MAX_CELL_CHARS] + "..."
    return value
