import pytest

from pitwall_sql.safety import UnsafeSQLError, check


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT * FROM laps WHERE lap_number = 1",
        "WITH best AS (SELECT MIN(lap_duration) AS t FROM laps) SELECT t FROM best",
        "SELECT session_key FROM laps UNION SELECT session_key FROM stints",
        "SELECT m.year FROM public.meetings m",
        "select count(*) from session_results r join session_drivers d using (session_key, driver_number)",
    ],
)
def test_read_only_selects_pass(sql: str) -> None:
    assert check(sql) is not None


@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        ("SELECT * FROM laps; DROP TABLE laps", "one statement"),
        ("DELETE FROM laps", "only SELECT"),
        ("INSERT INTO laps SELECT * FROM laps", "only SELECT"),
        ("UPDATE laps SET lap_duration = 0", "only SELECT"),
        ("COPY laps TO '/tmp/laps'", "only SELECT"),
        ("WITH gone AS (DELETE FROM laps RETURNING *) SELECT * FROM gone", "DELETE is not allowed"),
        ("SELECT * FROM laps FOR UPDATE", "FOR UPDATE"),
        ("SELECT pg_sleep(10)", "pg_sleep"),
        ("SELECT current_setting('server_version')", "current_setting"),
        ("SELECT * FROM ingestion_runs", "table 'ingestion_runs'"),
        ("SELECT * FROM pg_catalog.pg_user", "schema 'pg_catalog'"),
        ("SELECT * FROM information_schema.tables", "schema 'information_schema'"),
        ("SELEC * FRM laps", "only SELECT"),
        ("SELECT (", "not valid SQL"),
        ("", "one statement"),
    ],
)
def test_everything_else_is_refused(sql: str, reason: str) -> None:
    with pytest.raises(UnsafeSQLError, match=reason):
        check(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM laps l JOIN stints t ON l.driver_number = t.driver_number WHERE t.compound = '",
        "SELECT 'unterminated FROM laps",
        'SELECT "unterminated FROM laps',
        "SELECT $$ FROM laps",
    ],
)
def test_sql_that_cannot_be_tokenized_is_refused_not_raised(sql: str) -> None:
    """A model's reply cut off inside a string must score as invalid SQL, not crash the report."""
    with pytest.raises(UnsafeSQLError, match="not valid SQL"):
        check(sql)
