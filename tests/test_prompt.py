import pytest

from pitwall_sql import prompt
from pitwall_sql.schema import SCHEMA


def test_messages_carry_the_schema_and_the_question() -> None:
    chat = prompt.messages("  Who won the 2026 Monaco Grand Prix?\n")

    assert [m["role"] for m in chat] == ["system", "user"]
    assert SCHEMA in chat[0]["content"]
    assert chat[1]["content"] == "Who won the 2026 Monaco Grand Prix?"
    assert prompt.completion(" SELECT 1 ") == [{"role": "assistant", "content": "SELECT 1"}]


@pytest.mark.parametrize(
    ("reply", "sql"),
    [
        ("SELECT 1", "SELECT 1"),
        ("SELECT a\n  FROM t\n WHERE x = 1;", "SELECT a FROM t WHERE x = 1"),
        ("```sql\nSELECT a FROM t;\n```\nThis returns a.", "SELECT a FROM t"),
        ("```\nSELECT 2\n```", "SELECT 2"),
        ("SQL: SELECT 3", "SELECT 3"),
        ("SELECT 1; DROP TABLE laps", "SELECT 1"),
        ("SELECT 'a;b' AS x; SELECT 2", "SELECT 'a;b' AS x"),
        ('SELECT "odd;name" FROM t;', 'SELECT "odd;name" FROM t'),
        ("SELECT 'O''Brien'; x", "SELECT 'O''Brien'"),
        ("", ""),
    ],
)
def test_extract_sql(reply: str, sql: str) -> None:
    assert prompt.extract_sql(reply) == sql


def test_prompt_version_is_a_string() -> None:
    assert prompt.PROMPT_VERSION.isdigit()
