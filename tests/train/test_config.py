from pathlib import Path

import pytest
from pydantic import ValidationError

from pitwall_sql.dataset.files import fingerprint
from pitwall_sql.train import config
from pitwall_sql.train.data import record

ROOT = Path(__file__).resolve().parents[2]
KAGGLE = ROOT / "configs" / "qwen2.5-coder-1.5b-qlora.toml"


def test_the_kaggle_configuration_is_valid_and_matches_the_committed_data() -> None:
    run = config.load(KAGGLE)

    assert run.model.revision is not None
    assert len(run.model.revision) == 40
    assert run.quantization.load_in_4bit
    assert run.training.effective_batch_size == 16
    assert run.data.train_sha256 == fingerprint(ROOT / run.data.dir / "train.jsonl")
    assert run.data.validation_sha256 == fingerprint(ROOT / run.data.dir / "validation.jsonl")


def test_the_fingerprint_changes_with_any_setting() -> None:
    run = config.load(KAGGLE)
    changed = run.model_copy(update={"run": run.run.model_copy(update={"seed": 1})})

    assert run.fingerprint == config.load(KAGGLE).fingerprint
    assert run.fingerprint != changed.fingerprint


def _minimal(**model: object) -> dict[str, object]:
    return {
        "run": {"name": "x"},
        "model": model,
        "data": {"train_sha256": "a" * 64, "validation_sha256": "b" * 64},
        "hub": {"repo": "x"},
    }


def test_a_hub_model_must_be_pinned_to_a_commit() -> None:
    with pytest.raises(ValidationError, match="40-character commit"):
        config.TrainConfig.model_validate(_minimal(id="Qwen/Qwen2.5-Coder-1.5B-Instruct"))
    with pytest.raises(ValidationError, match="40-character commit"):
        config.TrainConfig.model_validate(_minimal(id="Qwen/Qwen2.5-Coder-1.5B-Instruct", revision="main"))


def test_a_local_model_needs_no_revision(tmp_path: Path) -> None:
    run = config.TrainConfig.model_validate(_minimal(id=str(tmp_path)))

    assert run.model.revision is None
    assert run.lora.target_modules[0] == "q_proj"


def test_unknown_settings_are_refused() -> None:
    settings = _minimal(id="./model")
    settings["training"] = {"learning_rte": 1e-4}

    with pytest.raises(ValidationError, match="learning_rte"):
        config.TrainConfig.model_validate(settings)


def test_a_record_is_prompt_and_completion() -> None:
    from pitwall_sql.dataset.files import load

    example = load(ROOT / "data", "train", limit=1)[0]
    row = record(example)

    assert [m["role"] for m in row["prompt"]] == ["system", "user"]
    assert row["completion"] == [{"role": "assistant", "content": example.sql}]
