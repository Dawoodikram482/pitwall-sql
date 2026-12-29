import pytest

from pitwall_sql.compare import analyse
from pitwall_sql.execute import Result

GOLD = "SELECT d.name_acronym FROM session_drivers d WHERE d.team_name = 'Ferrari' ORDER BY 1"
ROWS = Result(columns=["name_acronym"], rows=[["LEC"], ["HAM"]])


@pytest.mark.parametrize(
    ("message", "kind"),
    [
        ('column "lap_time" does not exist', "unknown_column"),
        ('relation "race_results" does not exist', "unknown_table"),
        ('syntax error at or near "FROM"', "syntax"),
        ('column "d.name" must appear in the GROUP BY clause', "grouping"),
        ('column reference "session_key" is ambiguous', "ambiguous"),
        ("canceling statement due to statement timeout", "timeout"),
        ("more than 1000 rows", "too_many_rows"),
        ("operator does not exist: text = integer", "types"),
        ("function avgg(numeric) does not exist", "types"),
        ('invalid input syntax for type integer: "x"', "types"),
        ("division by zero", "other_error"),
    ],
)
def test_database_errors_are_classed(message: str, kind: str) -> None:
    assert analyse.database_error(message) == kind


def _diagnose(
    sql: str, *, valid: bool = True, error: str | None = None, actual: Result | None = None
) -> analyse.Diagnosis:
    return analyse.diagnose(sql=sql, gold_sql=GOLD, valid=valid, error=error, expected=ROWS, actual=actual)


def test_the_funnel() -> None:
    assert _diagnose("  ").kind == "no_sql"
    assert _diagnose("DROP TABLE x", valid=False).kind == "not_select"
    assert _diagnose(GOLD, error='column "x" does not exist').kind == "unknown_column"
    wide = Result(columns=["a", "b"], rows=[["LEC", 1]])
    assert _diagnose(GOLD, actual=wide).kind == "wrong_columns"
    assert _diagnose(GOLD, actual=Result(columns=["a"], rows=[])).kind == "empty"
    assert _diagnose(GOLD, actual=Result(columns=["a"], rows=[["LEC"]])).kind == "wrong_row_count"
    other = _diagnose(
        "SELECT d.name_acronym FROM session_drivers d WHERE d.team_name = 'McLaren' ORDER BY 1",
        actual=Result(columns=["a"], rows=[["NOR"], ["PIA"]]),
    )
    assert (other.kind, other.hint) == ("wrong_values", "")


def test_the_structure_hint_says_where_the_queries_part() -> None:
    assert analyse.structure("SELECT name_acronym FROM laps l ORDER BY 1", GOLD) == "tables, filters"
    assert (
        analyse.structure(
            "SELECT count(*) FROM session_drivers d WHERE d.team_name = 'Ferrari' GROUP BY d.team_name", GOLD
        )
        == "aggregation, grouping, ordering"
    )
    with_cte = "WITH x AS (SELECT * FROM drivers) SELECT name_acronym FROM x"
    assert analyse.structure(with_cte, "SELECT name_acronym FROM drivers") == ""
    assert analyse.structure("SELECT ((", GOLD) == ""
    assert set(analyse.CLASSES) >= {"no_sql", "wrong_values"}


def test_with_the_column_judge_extra_columns_are_not_the_failure() -> None:
    """An answer with an extra column and the wrong rows is wrong for its rows, not its width."""
    wide_wrong = Result(columns=["team", "name_acronym"], rows=[["Ferrari", "LEC"], ["Ferrari", "SAI"]])
    narrow = Result(columns=[], rows=[[], []])

    def diagnose(actual: Result, *, extra: bool = False) -> str:
        return analyse.diagnose(
            sql=GOLD,
            gold_sql=GOLD,
            valid=True,
            error=None,
            expected=ROWS,
            actual=actual,
            extra_columns_allowed=extra,
        ).kind

    assert diagnose(wide_wrong) == "wrong_columns"
    assert diagnose(wide_wrong, extra=True) == "wrong_values"
    assert diagnose(narrow, extra=True) == "wrong_columns"
