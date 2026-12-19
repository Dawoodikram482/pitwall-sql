import datetime as dt
import decimal
from typing import Any

import psycopg
import pytest

from pitwall_sql.execute import ExecutionError, Result, canonical, run
from pitwall_sql.safety import UnsafeSQLError


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (decimal.Decimal("97.2904"), 97.29),
        (decimal.Decimal("24.0000"), 24),
        (1.23456, 1.235),
        (7, 7),
        (True, True),
        (None, None),
        ("VER", "VER"),
        (dt.datetime(2026, 10, 11, 14, 0, tzinfo=dt.UTC), "2026-10-11T14:00:00+00:00"),
        (dt.timedelta(seconds=83.4567), 83.457),
        (b"\x00", "b'\\x00'"),
    ],
)
def test_canonical_values(value: Any, expected: Any) -> None:
    assert canonical(value) == expected


def test_digests_tell_order_apart_only_when_asked() -> None:
    a = Result(columns=["d"], rows=[["VER"], ["LEC"]])
    b = Result(columns=["d"], rows=[["LEC"], ["VER"]])

    assert a.digest != b.digest
    assert a.unordered_digest == b.unordered_digest


def test_a_query_runs_read_only(conn: psycopg.Connection[Any]) -> None:
    result = run(conn, "SELECT meeting_name FROM meetings WHERE year = 2026 ORDER BY date_start LIMIT 2")

    assert result.columns == ["meeting_name"]
    assert result.rows == [["Australian Grand Prix"], ["Chinese Grand Prix"]]


def test_unsafe_sql_never_reaches_the_database(conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(UnsafeSQLError):
        run(conn, "DELETE FROM laps")

    assert run(conn, "SELECT COUNT(*) FROM laps").rows[0][0] > 0


def test_database_errors_timeouts_and_long_answers(conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(ExecutionError, match="column"):
        run(conn, "SELECT no_such_column FROM laps")
    with pytest.raises(ExecutionError, match="statement timeout"):
        run(conn, "SELECT COUNT(*) FROM laps a, laps b, laps c", timeout_ms=1)
    with pytest.raises(ExecutionError, match="more than 5 rows"):
        run(conn, "SELECT lap_number FROM laps", max_rows=5)
    assert run(conn, "SELECT 1").rows == [[1]]  # the connection is still usable
