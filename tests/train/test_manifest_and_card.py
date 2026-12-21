import json
from pathlib import Path

import pytest

from pitwall_sql.evaluate import Group, Report
from pitwall_sql.train import card, config, manifest
from pitwall_sql.train.manifest import EvalLoss, TrainingSummary

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def run() -> config.TrainConfig:
    return config.load(ROOT / "configs" / "qwen2.5-coder-1.5b-qlora.toml")


def _manifest(run: config.TrainConfig, *, validation: Report | None = None) -> manifest.Manifest:
    record = manifest.start(
        run,
        config_file="configs/qwen2.5-coder-1.5b-qlora.toml",
        accelerator="Tesla T4",
        precision="fp16",
        data={"train_sha256": "a" * 64, "validation_sha256": "b" * 64, "train_examples": 2097},
        hub_repo="someone/pitwall-sql-qwen2.5-coder-1.5b-qlora",
    )
    record.training = TrainingSummary(
        steps=262,
        epochs=2.0,
        train_loss=0.0123,
        best_eval_loss=0.01,
        best_step=250,
        eval_losses=[EvalLoss(step=50, loss=0.05), EvalLoss(step=262, loss=0.011)],
        runtime_s=5400,
    )
    record.validation = validation
    return record


def test_start_records_the_configuration_and_environment(run: config.TrainConfig) -> None:
    record = _manifest(run)

    assert record.config_fingerprint == run.fingerprint
    assert record.config["model"]["revision"] == run.model.revision
    assert record.prompt_version == "1"
    assert "pitwall-sql" in record.environment.packages
    assert record.commit


def test_write_round_trips(tmp_path: Path, run: config.TrainConfig) -> None:
    manifest.write(_manifest(run), tmp_path / "m" / "manifest.json")

    loaded = manifest.Manifest.model_validate(json.loads((tmp_path / "m" / "manifest.json").read_text()))
    assert loaded.training is not None
    assert loaded.training.steps == 262


def test_commit_prefers_the_environment_and_marks_uncommitted_changes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PITWALL_SQL_COMMIT", "abc123")
    assert manifest.commit() == "abc123"
    monkeypatch.delenv("PITWALL_SQL_COMMIT")
    assert manifest.commit(tmp_path) == "unknown"  # not a git checkout


def test_versions_skip_missing_packages() -> None:
    assert manifest.versions(("pydantic", "no-such-package-x")).keys() == {"pydantic"}


def test_the_card_describes_the_run(run: config.TrainConfig) -> None:
    group = Group(count=251, valid=0.99, exact_match=0.8, execution_accuracy=0.9)
    report = Report(
        split="validation",
        count=251,
        valid=0.99,
        exact_match=0.8,
        execution_accuracy=0.9,
        ordered_accuracy=0.88,
        drift=0,
        by_category={"results": group},
        by_difficulty={"easy": group},
        by_template_kind={"seen": group},
    )

    text = card.render(run, _manifest(run, validation=report))

    assert text.startswith("---\nbase_model: Qwen/Qwen2.5-Coder-1.5B-Instruct\nlibrary_name: peft")
    assert "QLoRA (TRL SFT, loss on the SQL only)" in text
    assert "| Execution accuracy | 90.0% |" in text
    assert "| results | 90.0% of 251 |" in text
    assert 'PeftModel.from_pretrained(base, "someone/pitwall-sql-qwen2.5-coder-1.5b-qlora")' in text
    assert "0.0500 at step 50 to 0.0110 at step 262 (best at 250)" in text
    assert "90 min" in text


def test_the_card_without_evaluation(run: config.TrainConfig) -> None:
    text = card.render(run, _manifest(run))

    assert "Not evaluated." in text
