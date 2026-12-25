"""The GPU path of the comparison, on CPU with a tiny local model and adapter.

Needs the train extra (``uv sync --extra train``); skipped without it. CI runs it in the
smoke job, with the trainer's smoke test.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # everything is local; never reach the Hub

pytest.importorskip("torch")
pytest.importorskip("peft")

from pitwall_sql.compare import records
from pitwall_sql.compare.__main__ import main
from pitwall_sql.dataset.files import Example
from tests.compare.helpers import dataset, row
from tests.train import tiny

pytestmark = pytest.mark.train


def _adapter(model: Path, folder: Path) -> Path:
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM

    base = AutoModelForCausalLM.from_pretrained(model)
    lora = LoraConfig(r=2, lora_alpha=4, target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM")
    get_peft_model(base, lora).save_pretrained(folder)
    return folder


def test_predict_runs_a_local_model_with_and_without_its_adapter(tmp_path: Path) -> None:
    rows = [row(n, category=["results", "pace", "pit_stops"][n % 3]) for n in range(7)]
    data = dataset(tmp_path, rows)
    model = tiny.build(tmp_path / "tiny", [Example.model_validate(r) for r in rows])
    adapter = _adapter(model, tmp_path / "adapter")
    config = tmp_path / "compare.toml"
    config.write_text(
        f"""
[comparison]
split = "test"
[comparison.latency]
questions = 2
[[systems]]
name = "tuned"
label = "Tiny + adapter"
kind = "local"
model = "{model.as_posix()}"
adapter = "{adapter.as_posix()}"
load_in_4bit = false
batch_size = 3
max_new_tokens = 16
[[systems]]
name = "prompted"
label = "Tiny, 3 examples"
kind = "local"
model = "{model.as_posix()}"
load_in_4bit = false
few_shot = true
batch_size = 4
max_new_tokens = 16
""",
        encoding="utf-8",
    )
    results = tmp_path / "results"
    arguments = ["--config", str(config), "--data", str(data), "--results", str(results)]

    assert main([*arguments, "predict", "--system", "tuned"]) == 0
    assert main([*arguments, "predict", "--system", "prompted"]) == 0
    assert main([*arguments, "predict", "--system", "tuned"]) == 0, "a finished run is a no-op"

    tuned = records.read_run(results / "tuned" / records.RUN)
    prompted = records.read_run(results / "prompted" / records.RUN)
    assert tuned is not None
    assert prompted is not None
    assert (tuned.complete, tuned.revision, tuned.adapter_revision, tuned.hardware) == (
        True,
        "local",
        "local",
        "cpu, fp32",
    )
    assert (tuned.timing.answered, tuned.timing.batch_size, tuned.timing.latency_samples) == (5, 3, 2)
    assert prompted.few_shot == 3
    assert len(records.read_predictions(results / "tuned" / records.PREDICTIONS)) == 7
