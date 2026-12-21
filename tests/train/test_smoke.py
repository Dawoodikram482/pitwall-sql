"""End-to-end run of the trainer on CPU with a tiny model: the real pipeline, minus the GPU.

Needs the train extra (``uv sync --extra train``); skipped without it. CI runs it in its
own job.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # everything is local; never reach the Hub

pytest.importorskip("torch")
pytest.importorskip("trl")

from pitwall_sql.dataset.files import fingerprint, load
from pitwall_sql.train.__main__ import main
from tests.train import tiny

pytestmark = pytest.mark.train

DATA = Path(__file__).resolve().parents[2] / "data"


def _config(tmp_path: Path, model: Path, *, name: str = "smoke") -> Path:
    path = tmp_path / f"{name}.toml"
    path.write_text(
        f"""
[run]
name = "{name}"
seed = 7

[model]
id = "{model.as_posix()}"

[quantization]
load_in_4bit = false

[lora]
r = 4
alpha = 8
target_modules = ["q_proj", "v_proj"]

[training]
max_steps = 3
batch_size = 2
gradient_accumulation = 1
learning_rate = 1e-3
max_length = 4096
gradient_checkpointing = true
optimizer = "adamw_torch"
eval_steps = 2
logging_steps = 1

[data]
dir = "{DATA.as_posix()}"
train_sha256 = "{fingerprint(DATA / "train.jsonl")}"
validation_sha256 = "{fingerprint(DATA / "validation.jsonl")}"
train_limit = 8
validation_limit = 3

[evaluation]
max_new_tokens = 16
batch_size = 2

[hub]
repo = "unused"
""",
        encoding="utf-8",
    )
    return path


@pytest.fixture(scope="module")
def model(tmp_path_factory: pytest.TempPathFactory) -> Path:
    examples = load(DATA, "train", limit=8) + load(DATA, "validation", limit=3)
    return tiny.build(tmp_path_factory.mktemp("tiny"), examples)


def _run(tmp_path: Path, model: Path, name: str) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    output = tmp_path / name
    assert (
        main(["--config", str(_config(tmp_path, model, name=name)), "--output", str(output), "--no-push"])
        == 0
    )
    return output / "model"


def test_a_run_produces_an_adapter_card_manifest_and_scores(tmp_path: Path, model: Path) -> None:
    folder = _run(tmp_path, model, "smoke")

    assert (folder / "adapter_config.json").exists()
    assert (folder / "adapter_model.safetensors").exists()
    assert (folder / "tokenizer.json").exists()
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["training"]["steps"] == 3
    assert 0 < manifest["training"]["longest_example_tokens"] <= 4096
    assert manifest["data"]["train_examples"] == 8
    assert manifest["environment"]["precision"] == "fp32"
    assert manifest["validation"]["count"] == 3
    assert manifest["finished_at"]
    predictions = (folder / "eval" / "validation-predictions.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(predictions) == 3
    assert "# smoke" in (folder / "README.md").read_text(encoding="utf-8")


def test_the_same_configuration_gives_the_same_run(tmp_path: Path, model: Path) -> None:
    first = json.loads((_run(tmp_path, model, "again") / "manifest.json").read_text(encoding="utf-8"))
    second = json.loads((_run(tmp_path / "b", model, "again") / "manifest.json").read_text(encoding="utf-8"))

    assert first["training"]["eval_losses"] == second["training"]["eval_losses"]
    assert first["training"]["train_loss"] == second["training"]["train_loss"]
    assert first["config_fingerprint"] == second["config_fingerprint"]


def test_an_example_longer_than_max_length_is_refused(tmp_path: Path, model: Path) -> None:
    from pitwall_sql.train import hf

    config = (
        _config(tmp_path, model).read_text(encoding="utf-8").replace("max_length = 4096", "max_length = 128")
    )
    path = tmp_path / "short.toml"
    path.write_text(config, encoding="utf-8")

    with pytest.raises(hf.TooLongError, match="max_length is 128"):
        main(["--config", str(path), "--output", str(tmp_path / "out"), "--no-push"])
