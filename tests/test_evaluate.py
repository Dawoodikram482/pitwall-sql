import json
from pathlib import Path
from typing import Any

import psycopg
import pytest

from pitwall_sql import evaluate, execute
from pitwall_sql.dataset.files import Example, write_jsonl

GOLD = "SELECT meeting_name FROM meetings ORDER BY meeting_name"


def _example(conn: psycopg.Connection[Any] | None, sql: str = GOLD, **fields: Any) -> Example:
    digest = execute.run(conn, sql).unordered_digest if conn else "0" * 64
    defaults: dict[str, Any] = {
        "id": "e1",
        "question": "Which races are there?",
        "category": "season",
        "difficulty": "easy",
        "unseen_template": False,
        "result": {"unordered_digest": digest},
    }
    return Example(sql=sql, **(defaults | fields))


def _prediction(sql: str, id_: str = "e1") -> evaluate.Prediction:
    return evaluate.Prediction(id=id_, output=sql, sql=sql)


def test_without_a_database_validity_and_exact_match_are_scored() -> None:
    example = _example(None)

    right = evaluate.judge(example, _prediction("select MEETING_NAME from meetings order by meeting_name"))
    other = evaluate.judge(example, _prediction("SELECT location FROM meetings"))
    unsafe = evaluate.judge(example, _prediction("DELETE FROM meetings"))

    assert (right.valid, right.exact, right.correct) == (True, True, None)
    assert (other.valid, other.exact) == (True, False)
    assert (unsafe.valid, unsafe.exact, unsafe.correct) == (False, False, None)
    assert unsafe.error


def test_normalise_returns_none_for_sql_that_does_not_parse() -> None:
    assert evaluate.normalise("SELECT FROM WHERE (") is None


def test_execution_accuracy_compares_results_not_wording(conn: psycopg.Connection[Any]) -> None:
    example = _example(conn)

    reworded = evaluate.judge(example, _prediction("SELECT m.meeting_name AS name FROM meetings m"), conn)
    wrong = evaluate.judge(example, _prediction("SELECT location FROM meetings ORDER BY 1"), conn)
    broken = evaluate.judge(example, _prediction("SELECT nope FROM meetings"), conn)
    unsafe = evaluate.judge(example, _prediction("DELETE FROM meetings"), conn)

    assert (reworded.correct, reworded.exact, reworded.drift) == (True, False, False)
    assert reworded.ordered in (True, False)
    assert wrong.correct is False
    assert (broken.valid, broken.correct) == (True, False)
    assert broken.error
    assert (unsafe.valid, unsafe.correct) == (False, False)


def test_drift_is_reported_when_the_database_changed(conn: psycopg.Connection[Any]) -> None:
    example = _example(conn).model_copy(update={"result": {"unordered_digest": "f" * 64}})

    assert evaluate.judge(example, _prediction(GOLD), conn).drift is True


def test_score_groups_and_counts_missing_predictions_as_wrong(conn: psycopg.Connection[Any]) -> None:
    examples = [
        _example(conn, id="a", category="season", difficulty="easy"),
        _example(conn, id="b", category="results", difficulty="hard", unseen_template=True),
    ]

    report, outcomes = evaluate.score(examples, [_prediction(GOLD, "a")], split="validation", conn=conn)

    assert report.count == 2
    assert report.execution_accuracy == 0.5
    assert report.exact_match == 0.5
    assert report.drift == 0
    assert report.by_category["season"].execution_accuracy == 1.0
    assert report.by_template_kind["unseen"].execution_accuracy == 0.0
    assert [o.id for o in outcomes] == ["a", "b"]
    assert "execution accuracy   50.0%" in evaluate.summary(report)


def test_score_without_a_database() -> None:
    report, _ = evaluate.score([_example(None)], [_prediction(GOLD)], split="test")

    assert (report.execution_accuracy, report.ordered_accuracy, report.drift) == (None, None, None)
    assert "not measured" in evaluate.summary(report)


def test_the_command_line_scores_a_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = Path(__file__).resolve().parents[1] / "data"
    from pitwall_sql.dataset.files import load

    first = load(data, "validation", limit=1)[0]
    write_jsonl(tmp_path / "p.jsonl", [_prediction(first.sql, first.id).model_dump()])

    count = len(load(data, "validation"))

    code = evaluate.main(
        [str(tmp_path / "p.jsonl"), "--data", str(data), "--output", str(tmp_path / "r.json")]
    )

    assert code == 0
    report = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert report["count"] == count
    assert report["exact_match"] == round(1 / count, 4)
    assert f"validation: {count} questions" in capsys.readouterr().out
