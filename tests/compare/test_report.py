import json
from pathlib import Path

import pytest

from pitwall_sql import execute
from pitwall_sql.compare import predict, records, report, sample
from pitwall_sql.compare.report import Scored
from pitwall_sql.dataset.files import Example, load
from pitwall_sql.evaluate import Prediction
from tests.compare.helpers import config, dataset, row

ANSWERS = {f"SELECT {n} AS answer": [[n]] for n in range(20)}


def fake_database(sql: str) -> execute.Result:
    """Every gold query 'SELECT n AS answer' returns n; a few wrong answers fail or differ."""
    sql = sql.strip()
    if sql in ANSWERS:
        return execute.Result(columns=["answer"], rows=ANSWERS[sql])
    if "bogus" in sql:
        raise execute.ExecutionError('column "bogus" does not exist')
    if sql == "SELECT 1, 2":
        return execute.Result(columns=["a", "b"], rows=[[1, 2]])
    return execute.Result(columns=["answer"], rows=[[-1]])


def test_mcnemar_with_more_than_a_thousand_discordant_questions() -> None:
    """2,016 questions can disagree on well over 1,023 of them; 2**n must not become a float."""
    assert report.mcnemar(1800, 100) == 0.0  # far below the smallest p the report shows
    assert report.mcnemar(750, 750) == 1.0
    assert 0.0 < report.mcnemar(1000, 1100) < 0.05


def test_wilson_and_mcnemar() -> None:
    rate = report.wilson(90, 100)
    assert (rate.rate, rate.low, rate.high) == (0.9, 0.8256, 0.9448)
    assert report.wilson(0, 0).count == 0
    assert report.wilson(10, 10).high == 1.0
    assert report.mcnemar(0, 0) == 1.0
    assert report.mcnemar(10, 0) == 0.001953
    assert report.mcnemar(5, 5) == 1.0


@pytest.fixture
def setup(tmp_path: Path) -> tuple[Path, Path]:
    test = [
        row(n, category=["results", "pace"][n % 2], difficulty=["easy", "hard"][n % 3 == 0]) for n in range(8)
    ]
    test.append(row(8, category="tyres", unseen=True))
    return dataset(tmp_path, test), tmp_path / "results" / "test"


def _answer(folder: Path, sqls: dict[int, str], **record: object) -> None:
    from pitwall_sql.dataset.files import Example

    examples = {n: Example.model_validate(row(n)) for n in sqls}
    records.append_predictions(
        folder / records.PREDICTIONS,
        [predict._prediction(examples[n], sql, latency_ms=100.0 + n) for n, sql in sqls.items()],
    )
    if record:
        base = {
            "system": folder.name,
            "label": folder.name,
            "kind": "local",
            "split": "test",
            "subset": "all",
            "questions": 9,
            "model": "org/m",
            "prompt_version": "1",
            "hardware": "Tesla T4, fp16",
            "started_at": "t",
            "updated_at": "t",
        }
        records.write_run(folder / records.RUN, records.RunRecord.model_validate(base | record))


def test_the_comparison_end_to_end(setup: tuple[Path, Path]) -> None:
    data, results = setup
    cfg = config()
    right = {n: f"SELECT {n} AS answer" for n in range(9)}
    _answer(
        results / "finetuned",
        {**right, 2: "select bogus from laps", 5: "DELETE FROM laps"},
        timing={
            "answered": 9,
            "busy_s": 4.5,
            "batch_size": 8,
            "latency_ms_p50": 104.0,
            "latency_ms_p95": 108.0,
        },
    )
    _answer(results / "base", {**right, 0: "SELECT 1, 2", 1: "SELECT 7 AS answer", 3: ""} | {8: "SELECT 99"})
    examples = load(data, "test")
    hosted_ids = sorted(int(i[1:]) for i in sample.stratified(examples, 4, 1))
    _answer(
        results / "hosted",
        {n: right[n] for n in hosted_ids[:3]},
        kind="api",
        timing={"answered": 3, "busy_s": 1.2, "batch_size": 1},
        input_tokens=6000,
        output_tokens=300,
    )

    built, scored = report.build(cfg, data, results, fake_database, log=lambda _: None)
    report.write(built, scored, results)

    tuned, base, hosted = built.systems
    assert (tuned.accuracy.correct, tuned.accuracy.count) == (7, 9)
    assert tuned.errors == {"unknown_column": 1, "not_select": 1}
    assert base.accuracy.correct == 5
    assert base.errors == {"wrong_columns": 1, "wrong_values": 2, "no_sql": 1}
    assert (hosted.subset, hosted.questions, hosted.answered, hosted.complete) == ("sample", 4, 3, False)
    assert hosted.accuracy.correct == 3, "the unanswered one counts as wrong"
    assert tuned.on_sample.count == 4
    assert tuned.cost.usd_per_1000 == round(0.5 * 1000 / 3600 * 0.35, 4)
    assert hosted.cost.usd_per_1000 == round((6000 * 0.15 + 300 * 0.6) / 1e6 / 3 * 1000, 4)
    assert base.cost.basis == "not run"
    assert tuned.latency_ms_p50 == 104.0
    assert {s.name for s in tuned.by_category} == {"pace", "results", "tyres"}
    assert {s.name for s in tuned.by_template} == {"seen", "unseen"}

    first = built.head_to_head[0]
    assert (first.first, first.second, first.questions) == ("finetuned", "base", 9)
    assert first.both_right + first.only_first + first.only_second + first.both_wrong == 9
    assert built.head_to_head[1].questions == 4
    assert built.drift == 9, "the toy dataset stores no real digests"

    assert tuned.columns_accuracy is not None
    assert tuned.columns_accuracy.correct == tuned.accuracy.correct, "every strict answer is right on columns"
    assert tuned.strict_accuracy is None

    page = (results / "README.md").read_text(encoding="utf-8")
    assert "## Headline" in page
    assert "On the columns" in page
    assert "(incomplete)" in page
    assert "Database: unknown column" in page
    assert "-- finetuned\nselect bogus from laps" in page
    assert json.loads((results / "report.json").read_text())["questions"] == 9
    outcomes = (results / "base" / "outcomes.jsonl").read_text().splitlines()
    assert len(outcomes) == 9
    assert Scored.model_validate_json(outcomes[3]).kind == "no_sql"


def test_nothing_to_score(setup: tuple[Path, Path]) -> None:
    data, results = setup
    with pytest.raises(SystemExit, match="No predictions"):
        report.build(config(), data, results, fake_database, log=lambda _: None)


def test_a_failing_gold_query_is_a_wrong_database(setup: tuple[Path, Path]) -> None:
    data, results = setup
    _answer(results / "finetuned", {0: "SELECT 0 AS answer"})

    def broken(sql: str) -> execute.Result:
        raise execute.ExecutionError('relation "meetings" does not exist')

    with pytest.raises(SystemExit, match="is DATABASE_URL a Pit Wall database"):
        report.build(config(), data, results, broken, log=lambda _: None)


def test_scoring_on_a_real_database(conn: object) -> None:
    from pitwall_sql.dataset.files import Example

    gold = "SELECT meeting_name FROM meetings ORDER BY meeting_name"
    example = Example.model_validate(row(1, sql=gold))
    run = report.runner(conn)  # type: ignore[arg-type]
    answers = {
        "q001": predict._prediction(example, "SELECT meeting_name FROM meetings ORDER BY meeting_name DESC"),
    }

    scored = report.score_system([example], answers, {"q001": run(gold)}, run)

    assert (scored[0].correct, scored[0].ordered, scored[0].exact) == (True, False, False)


def test_a_strict_split_also_scores_the_columns() -> None:
    """A strictly judged answer with an extra column is wrong, but right on the columns."""
    example = Example.model_validate(row(0))
    gold = {example.id: execute.Result(columns=["answer"], rows=[[7]])}
    wide = execute.Result(columns=["driver", "answer"], rows=[["VER", 7]])
    answer = {example.id: Prediction(id=example.id, output="SELECT 1 FROM laps", sql="SELECT 1 FROM laps")}
    (scored,) = report.score_system([example], answer, gold, lambda _: wide)
    assert (scored.correct, scored.strict, scored.columns) == (False, False, True)
    assert scored.kind == "wrong_columns", "strictly, the extra column is the failure"


def test_the_column_judge() -> None:
    gold = execute.Result(columns=["name_acronym"], rows=[["VER"], ["NOR"]])
    answers = report.answers_columns

    assert answers(execute.Result(columns=["a"], rows=[["NOR"], ["VER"]]), gold), "any order"
    assert answers(execute.Result(columns=["team", "a"], rows=[["RBR", "VER"], ["MCL", "NOR"]]), gold), (
        "extra columns"
    )
    assert not answers(execute.Result(columns=["a"], rows=[["VER"]]), gold), "missing a row"
    assert not answers(execute.Result(columns=["a"], rows=[["VER"], ["PIA"]]), gold)
    pair = execute.Result(columns=["d", "p"], rows=[["VER", 25]])
    assert answers(execute.Result(columns=["p", "x", "d"], rows=[[25, 0, "VER"]]), pair), (
        "columns in another order"
    )
    assert not answers(execute.Result(columns=["d"], rows=[["VER"]]), pair), "fewer columns than the gold"


def test_a_freeform_comparison_is_judged_on_columns(tmp_path: Path) -> None:
    from pitwall_sql.dataset.files import write_jsonl

    gold = "SELECT 1 AS answer"
    rows = [row(n, sql=gold) for n in range(3)]
    rows[2] = row(2, sql=gold) | {"alternatives": ["SELECT 2 AS answer"]}
    data = tmp_path / "data"
    write_jsonl(data / "freeform.jsonl", [r | {"id": f"freeform.q{i}"} for i, r in enumerate(rows)])
    write_jsonl(data / "train.jsonl", [row(900), row(902, category="pace"), row(903, category="pit_stops")])
    results = tmp_path / "results" / "freeform"
    examples = {e.id: e for e in load(data, "freeform")}
    records.append_predictions(
        results / "finetuned" / records.PREDICTIONS,
        [
            predict._prediction(examples["freeform.q0"], "SELECT 1 AS answer"),
            predict._prediction(examples["freeform.q1"], "SELECT 1 AS answer, 2 AS extra"),
            predict._prediction(examples["freeform.q2"], "SELECT 2 AS answer"),
        ],
    )

    def database(sql: str) -> execute.Result:
        if sql == "SELECT 1 AS answer, 2 AS extra":
            return execute.Result(columns=["answer", "extra"], rows=[[1, 2]])
        return execute.Result(columns=["answer"], rows=[[int(sql.split()[1])]])

    built, _ = report.build(config().for_split("freeform"), data, results, database, log=lambda _: None)

    tuned = built.systems[0]
    assert built.judge == "columns"
    assert (tuned.accuracy.correct, tuned.strict_accuracy.correct if tuned.strict_accuracy else None) == (
        3,
        1,
    )
    page = report.render(built)
    assert "*Strict* also requires no extra columns." in page
    header = next(line for line in page.splitlines() if line.startswith("| System"))
    assert "| Strict |" in header
