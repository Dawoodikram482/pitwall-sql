"""The hand-written free-form set: loading, driver variants, verification, pinning."""

from pathlib import Path

import pytest

from pitwall_sql import execute, freeform
from pitwall_sql.dataset.templates import TEMPLATES

ROOT = Path(__file__).resolve().parents[2]
SIMPLE = (
    "SELECT d.name_acronym, r.points FROM session_results r JOIN session_drivers d"
    " ON d.session_key = r.session_key AND d.driver_number = r.driver_number"
    " WHERE d.name_acronym = 'HAM' ORDER BY d.name_acronym"
)


def test_the_committed_questions_load_and_cover_every_category() -> None:
    questions = freeform.load(ROOT / "freeform" / "questions.toml")

    assert len(questions) == 120
    categories = {q.category for q in questions}
    assert categories == {t.category for t in TEMPLATES}
    assert {q.difficulty for q in questions} == {"easy", "medium", "hard"}
    phrasings = {p.lower() for t in TEMPLATES for p in t.questions}
    assert not any(q.question.lower() in phrasings for q in questions), "none is a template phrasing"


def test_duplicate_ids_are_refused(tmp_path: Path) -> None:
    entry = (
        '[[question]]\nid = "results.01"\ncategory = "results"\ndifficulty = "easy"\n'
        'question = "Q?"\nsql = "SELECT 1"\n'
    )
    path = tmp_path / "q.toml"
    path.write_text(entry * 2, encoding="utf-8")
    with pytest.raises(ValueError, match=r"duplicate question ids: results\.01"):
        freeform.load(path)


def test_driver_variants_change_only_the_output() -> None:
    by_name, by_number = freeform.driver_variants(SIMPLE)

    assert by_name.startswith("SELECT d.full_name, r.points FROM")
    assert "d.name_acronym = 'HAM'" in by_name, "the filter is untouched"
    assert by_name.endswith("ORDER BY d.full_name")
    assert by_number.startswith("SELECT d.driver_number, r.points FROM")
    grouped = freeform.driver_variants(
        "SELECT d.name_acronym, COUNT(*) AS n FROM session_drivers d GROUP BY d.name_acronym"
    )
    assert grouped[0].endswith("GROUP BY d.full_name")
    assert freeform.driver_variants("SELECT COUNT(*) AS n FROM laps") == []
    assert freeform.driver_variants("SELECT ((") == []
    assert freeform.driver_variants("SELECT 1 UNION SELECT 2") == []


def _question(n: int, sql: str) -> freeform.Question:
    return freeform.Question(
        id=f"results.{n:02d}", category="results", difficulty="easy", question=f"Q{n}?", sql=sql
    )


def fake(sql: str) -> execute.Result:
    if "boom" in sql:
        raise execute.ExecutionError('column "boom" does not exist')
    if "empty" in sql:
        return execute.Result(columns=["x"], rows=[])
    if sql.startswith("SELECT d.driver_number"):
        return execute.Result(columns=["driver_number", "points"], rows=[[44, 25]])
    if sql.startswith("SELECT d.full_name"):
        return execute.Result(columns=["full_name", "points"], rows=[["Lewis HAMILTON", 25], ["extra", 1]])
    return execute.Result(columns=["name_acronym", "points"], rows=[["HAM", 25]])


def test_verify_says_what_is_wrong_and_keeps_variants_of_the_same_length(tmp_path: Path) -> None:
    questions = [
        _question(1, SIMPLE),
        _question(2, "SELECT boom FROM laps"),
        _question(3, "SELECT lap_number AS empty FROM laps"),
        _question(4, "DELETE FROM laps"),
    ]

    checked = freeform.verify(questions, fake)

    assert checked[0].problem is None
    assert checked[0].alternatives == [freeform.driver_variants(SIMPLE)[1]], "the full-name one has more rows"
    assert "does not exist" in (checked[1].problem or "")
    assert checked[2].problem == "empty"
    assert "UnsafeSQLError" in (checked[3].problem or "")

    output, review = tmp_path / "data" / "freeform.jsonl", tmp_path / "freeform" / "REVIEW.md"
    assert freeform.write(checked, output, review) == 1
    line = output.read_text(encoding="utf-8").strip()
    assert '"id": "freeform.results.01"' in line
    assert '"unseen_template": true' in line
    sheet = review.read_text(encoding="utf-8")
    assert "1 of 4 questions pass." in sheet
    assert "| HAM | 25 |" in sheet
    assert "**Problem:** empty" in sheet
    assert "Also accepted: the drivers named by number." in sheet
    with pytest.raises(ValueError, match="no result"):
        freeform.row(checked[1])


def test_verify_pins_the_fingerprint_only_when_every_question_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "compare.toml"
    config.write_text('[comparison]\nfreeform_sha256 = ""\n', encoding="utf-8")
    questions = tmp_path / "q.toml"
    questions.write_text(
        '[[question]]\nid = "results.01"\ncategory = "results"\ndifficulty = "easy"\n'
        f'question = "Q?"\nsql = """{SIMPLE}"""\n',
        encoding="utf-8",
    )
    arguments = [
        "verify",
        "--questions", str(questions),
        "--output", str(tmp_path / "freeform.jsonl"),
        "--review", str(tmp_path / "REVIEW.md"),
        "--config", str(config),
    ]  # fmt: skip

    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert freeform.main(arguments) == 2

    class Connection:
        def __enter__(self) -> "Connection":
            return self

        def __exit__(self, *args: object) -> None:
            return None

    monkeypatch.setenv("DATABASE_URL", "postgresql://x")
    monkeypatch.setattr(execute, "connect", lambda url: Connection())
    monkeypatch.setattr(execute, "run", lambda conn, sql: fake(sql))
    assert freeform.main(arguments) == 0
    assert len(config.read_text().split('"')[1]) == 64
    assert "Pinned" in capsys.readouterr().out

    questions.write_text(questions.read_text().replace(SIMPLE, "SELECT boom FROM laps"), encoding="utf-8")
    assert freeform.main(arguments) == 1
    assert "Not pinned" in capsys.readouterr().out

    config.write_text("[comparison]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no freeform_sha256 line"):
        freeform.pin(config, tmp_path / "freeform.jsonl")


@pytest.mark.postgres
def test_every_gold_query_runs_on_the_real_schema(conn: object) -> None:
    """The test database has a slice of the data, so answers may be empty, but none may fail."""
    for question in freeform.load(ROOT / "freeform" / "questions.toml"):
        execute.run(conn, question.sql)  # type: ignore[arg-type]
