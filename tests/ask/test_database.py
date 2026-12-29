"""The read-only runner, on a real Postgres: rows, caps, timeouts, and the login check."""

from collections.abc import Iterator
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest

from pitwall_sql.adapters.database import MAX_CELL_CHARS, DatabaseUnavailableError, ReadOnlyDatabase
from pitwall_sql.execute import ExecutionError, connect

READER = "pitwall_ask_test_reader"
READER_PASSWORD = "test-only-reader"  # noqa: S105 - a throwaway role in the test database


def database(url: str, **overrides: Any) -> ReadOnlyDatabase:
    options: dict[str, Any] = {"timeout_ms": 2_000, "max_rows": 5, "require_read_only_login": False}
    return ReadOnlyDatabase(url, **{**options, **overrides})


@pytest.fixture(scope="module")
def reader_url(loaded: str) -> Iterator[str]:
    """A login that can only SELECT, like pitwall_reader; skipped if roles cannot be created."""
    with connect(loaded) as conn:
        conn.autocommit = True
        try:
            conn.execute(f"DROP ROLE IF EXISTS {READER}")
            conn.execute(f"CREATE ROLE {READER} LOGIN PASSWORD '{READER_PASSWORD}'")
        except psycopg.Error as error:
            pytest.skip(f"cannot create a test role here ({type(error).__name__})")
        conn.execute(f"GRANT USAGE ON SCHEMA public TO {READER}")
        conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READER}")
    parts = urlsplit(loaded.replace("postgresql+psycopg://", "postgresql://", 1))
    host = parts.netloc.rsplit("@", 1)[-1]
    yield urlunsplit(parts._replace(netloc=f"{READER}:{READER_PASSWORD}@{host}"))
    with connect(loaded) as conn:
        conn.autocommit = True
        conn.execute(f"REASSIGN OWNED BY {READER} TO current_user")
        conn.execute(f"DROP OWNED BY {READER}")
        conn.execute(f"DROP ROLE {READER}")


def test_rows_come_back_canonical_and_capped(loaded: str) -> None:
    rows = database(loaded).run("SELECT lap_number, lap_duration FROM laps ORDER BY lap_number, lap_duration")
    assert rows.columns == ["lap_number", "lap_duration"]
    assert len(rows.rows) == 5
    assert rows.truncated
    few = database(loaded).run("SELECT lap_number FROM laps ORDER BY lap_number LIMIT 2")
    assert len(few.rows) == 2
    assert not few.truncated


def test_long_text_is_cut(loaded: str) -> None:
    (row,) = database(loaded).run("SELECT rpad('x', 1000, 'x') AS text FROM laps LIMIT 1").rows
    assert len(row[0]) == MAX_CELL_CHARS + 3
    assert row[0].endswith("...")


def test_a_slow_query_is_cancelled(loaded: str) -> None:
    """pg_sleep stands in for an expensive query: the guard would refuse it, the runner is the next layer."""
    with pytest.raises(ExecutionError, match="longer than 200 ms"):
        database(loaded, timeout_ms=200).run("SELECT pg_sleep(2)")


def test_writes_fail_even_as_a_login_that_could_write(loaded: str) -> None:
    """The owner login can write, but the transaction is read-only and rolled back."""
    before = database(loaded).run("SELECT COUNT(*) AS n FROM laps").rows
    for sql in ("DELETE FROM laps", "WITH x AS (DELETE FROM laps RETURNING 1) SELECT COUNT(*) FROM x"):
        with pytest.raises(ExecutionError, match="read-only transaction"):
            database(loaded).run(sql)
    assert database(loaded).run("SELECT COUNT(*) AS n FROM laps").rows == before


def test_a_database_error_is_an_execution_error(loaded: str) -> None:
    with pytest.raises(ExecutionError, match="bogus"):
        database(loaded).run("SELECT bogus FROM laps")


def test_a_login_that_can_write_is_refused(loaded: str) -> None:
    with pytest.raises(DatabaseUnavailableError, match="read-only login"):
        database(loaded, require_read_only_login=True).run("SELECT 1 AS one FROM laps LIMIT 1")


def test_the_read_only_login_answers(reader_url: str) -> None:
    runner = database(reader_url, require_read_only_login=True)
    assert runner.run("SELECT COUNT(*) AS n FROM laps").rows[0][0] > 0
    assert runner.run("SELECT 1 AS one FROM laps LIMIT 1").rows == [[1]]  # the check ran once


def test_an_unreachable_database_is_unavailable() -> None:
    url = "postgresql://nobody:nothing@127.0.0.1:1/pitwall"
    with pytest.raises(DatabaseUnavailableError, match="cannot connect"):
        database(url).run("SELECT 1 FROM laps")
