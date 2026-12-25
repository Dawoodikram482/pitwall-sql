from collections.abc import Sequence
from pathlib import Path

import pytest

from pitwall_sql.compare import predict, records
from pitwall_sql.compare.api import Answer, DailyLimitError
from pitwall_sql.compare.config import CompareConfig
from tests.compare.helpers import config, dataset, row


@pytest.fixture
def data(tmp_path: Path) -> Path:
    test = [row(n, category=["results", "pace"][n % 2]) for n in range(10)]
    return dataset(tmp_path, test)


def test_the_plan_is_the_split_or_its_sample_with_or_without_examples(data: Path) -> None:
    cfg = config()

    whole = predict.questions_for(cfg, cfg.system("finetuned"), data)
    hosted = predict.questions_for(cfg, cfg.system("hosted"), data)

    assert (whole.subset, len(whole.examples), whole.shots) == ("all", 10, [])
    assert (hosted.subset, len(hosted.examples)) == ("sample", 4)
    assert [q for q, _ in hosted.shots] == ["Question 900?", "Question 902?", "Question 903?"]


class FakeModel:
    """Answers with the question number; one batch takes a second per question."""

    def __init__(self) -> None:
        self.batches: list[int] = []

    def __call__(self, questions: Sequence[str]) -> tuple[list[str], float]:
        self.batches.append(len(questions))
        return [f"```sql\nSELECT {q.split()[1].rstrip('?')};\n```" for q in questions], float(len(questions))


def _run_local(
    cfg: CompareConfig, data: Path, folder: Path, model: FakeModel, revision: str = "r" * 40
) -> records.RunRecord:
    plan = predict.questions_for(cfg, cfg.system("finetuned"), data)
    return predict.run_local(
        cfg,
        cfg.system("finetuned"),
        plan,
        folder,
        model,
        revision=revision,
        adapter="me/adapter",
        adapter_revision="a" * 40,
        hardware="Tesla T4, fp16",
        log=lambda _: None,
    )


def test_a_local_run_times_a_few_alone_then_batches_the_rest(data: Path, tmp_path: Path) -> None:
    folder = tmp_path / "results" / "finetuned"
    model = FakeModel()

    record = _run_local(config(), data, folder, model)

    assert model.batches == [1, 1, 3, 3, 2], "two timed alone, then batches of three"
    answers = records.read_predictions(folder / records.PREDICTIONS)
    assert [p.sql for p in answers[:3]] == ["SELECT 0", "SELECT 1", "SELECT 2"]
    assert [p.latency_ms for p in answers[:3]] == [1000.0, 1000.0, None]
    assert record.complete
    assert (record.timing.answered, record.timing.busy_s, record.timing.batch_size) == (8, 8.0, 3)
    assert record.timing.seconds_per_question == 1.0
    assert (record.timing.latency_ms_p50, record.timing.latency_samples) == (1000.0, 2)
    assert (record.adapter, record.subset, record.prompt_version) == ("me/adapter", "all", "1")
    assert records.read_run(folder / records.RUN) == record


def test_a_local_run_resumes_and_refuses_other_weights(data: Path, tmp_path: Path) -> None:
    folder = tmp_path / "results" / "finetuned"
    records.append_predictions(
        folder / records.PREDICTIONS,
        [
            predict._prediction(e, "SELECT 1")
            for e in predict.questions_for(config(), config().system("finetuned"), data).examples[:5]
        ],
    )
    with (folder / records.PREDICTIONS).open("a", encoding="utf-8") as file:
        file.write('{"id": "half')  # a line cut off when the session stopped
    model = FakeModel()

    record = _run_local(config(), data, folder, model)

    assert model.batches == [3, 2], "the five answered and the timed ones are not asked again"
    assert all(line.endswith("}") for line in (folder / records.PREDICTIONS).read_text().splitlines())
    assert record.complete
    again = _run_local(config(), data, folder, model)
    assert again.complete, "a finished run stays complete when run again"
    assert model.batches == [3, 2]
    with pytest.raises(RuntimeError, match="delete the folder"):
        _run_local(config(), data, folder, model, revision="s" * 40)


def test_a_hosted_run_stops_at_the_daily_limit_and_carries_on(data: Path, tmp_path: Path) -> None:
    cfg = config()
    plan = predict.questions_for(cfg, cfg.system("hosted"), data)
    folder = tmp_path / "results" / "hosted"
    calls: list[str] = []

    def ask(question: str) -> Answer:
        calls.append(question)
        if len(calls) == 3:
            raise DailyLimitError(7200, "tokens per day")
        return Answer(text="SELECT 1", input_tokens=2000, output_tokens=100, latency_ms=400.0 + len(calls))

    stopped = predict.run_api(cfg, cfg.system("hosted"), plan, folder, ask, log=lambda _: None)

    assert not stopped.complete
    assert (stopped.timing.answered, stopped.input_tokens, stopped.output_tokens) == (2, 4000, 200)

    calls.append("reset")  # the limit has passed
    finished = predict.run_api(cfg, cfg.system("hosted"), plan, folder, ask, log=lambda _: None)

    assert finished.complete
    assert predict.run_api(cfg, cfg.system("hosted"), plan, folder, ask, log=lambda _: None).complete
    assert finished.timing.answered == 4
    assert finished.started_at == stopped.started_at
    assert finished.timing.latency_samples == 4
    answers = records.read_predictions(folder / records.PREDICTIONS)
    assert [p.input_tokens for p in answers] == [2000] * 4


def test_the_api_key_must_be_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TEST_KEY", raising=False)
    with pytest.raises(SystemExit, match="Set TEST_KEY"):
        predict.api_client(config().system("hosted"))
    with pytest.raises(ValueError, match="not an api system"):
        predict.api_client(config().system("base"))
    monkeypatch.setenv("TEST_KEY", "k")
    predict.api_client(config().system("hosted")).close()


def test_percentiles() -> None:
    assert records.percentiles([]) == (None, None)
    assert records.percentiles([float(n) for n in range(1, 101)]) == (50.5, 95.0)
