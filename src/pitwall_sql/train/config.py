"""A training run's configuration: one TOML file that pins everything the run depends on."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RunSection(_Section):
    """Names the run and fixes its randomness."""

    name: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$", description="Run name; names the output folder")
    seed: int = 42


class ModelSection(_Section):
    """The base model, pinned to an exact revision."""

    id: str = Field(description="Hugging Face model id, or a local folder for tests")
    revision: str | None = Field(
        default=None,
        description="Commit hash on the Hub; required for Hub models so a rerun gets the same weights",
    )

    @model_validator(mode="after")
    def _pinned(self) -> ModelSection:
        is_local = self.id.startswith((".", "/")) or Path(self.id).is_dir()
        if not is_local and (self.revision is None or len(self.revision) != 40):
            raise ValueError("a Hub model needs revision set to its full 40-character commit hash")
        return self


class QuantizationSection(_Section):
    """How the frozen base weights are stored (QLoRA: 4-bit NF4)."""

    load_in_4bit: bool = True
    quant_type: Literal["nf4", "fp4"] = "nf4"
    double_quant: bool = True


class LoraSection(_Section):
    """The trainable low-rank adapter."""

    r: int = Field(16, ge=1)
    alpha: int = Field(32, ge=1)
    dropout: float = Field(0.05, ge=0, lt=1)
    target_modules: tuple[str, ...] = (
        "q_proj",
        "k_proj",
        "v_proj",
        "o_proj",
        "gate_proj",
        "up_proj",
        "down_proj",
    )


class TrainingSection(_Section):
    """Optimiser and schedule. Steps are optimiser steps (after gradient accumulation)."""

    epochs: float = Field(2.0, gt=0)
    max_steps: int = Field(-1, description="Stop after this many steps; -1 runs the full epochs")
    learning_rate: float = Field(2e-4, gt=0)
    scheduler: Literal["cosine", "linear", "constant_with_warmup"] = "cosine"
    warmup_ratio: float = Field(0.05, ge=0, lt=1)
    weight_decay: float = Field(0.0, ge=0)
    max_grad_norm: float = Field(1.0, gt=0)
    batch_size: int = Field(4, ge=1, description="Examples per device per step")
    gradient_accumulation: int = Field(4, ge=1)
    max_length: int = Field(2048, ge=128, description="Tokens per example; longer ones are truncated")
    gradient_checkpointing: bool = True
    optimizer: Literal["paged_adamw_8bit", "adamw_torch"] = "paged_adamw_8bit"
    precision: Literal["auto", "bf16", "fp16", "fp32"] = Field(
        "auto", description="auto: bf16 where the GPU supports it (A100, L4), else fp16 (T4); fp32 on CPU"
    )
    eval_steps: int = Field(50, ge=1)
    logging_steps: int = Field(10, ge=1)

    @property
    def effective_batch_size(self) -> int:
        """Examples per optimiser step on one device."""
        return self.batch_size * self.gradient_accumulation


class DataSection(_Section):
    """Which dataset files to train on, pinned by fingerprint."""

    dir: str = "data"
    train_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    validation_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    train_limit: int | None = Field(None, ge=1, description="Use only the first N training examples")
    validation_limit: int | None = Field(None, ge=1)


class EvaluationSection(_Section):
    """Validation during training (loss) and after it (generated SQL, scored)."""

    loss_examples: int | None = Field(
        256,
        ge=1,
        description="Validation examples, sampled with the run's seed, for the loss during training; "
        "None uses all. SQL is generated and scored for every validation example after training.",
    )
    max_new_tokens: int = Field(320, ge=16)
    batch_size: int = Field(8, ge=1)


class HubSection(_Section):
    """Where checkpoints and the final adapter go on the Hugging Face Hub."""

    repo: str = Field(
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$", description="Repo name; owned by the token's user"
    )
    private: bool = True


class TrainConfig(_Section):
    """A complete, reproducible training run."""

    run: RunSection
    model: ModelSection
    quantization: QuantizationSection = QuantizationSection()
    lora: LoraSection = LoraSection()
    training: TrainingSection = TrainingSection()
    data: DataSection
    evaluation: EvaluationSection = EvaluationSection()
    hub: HubSection

    @property
    def fingerprint(self) -> str:
        """SHA-256 of the configuration's canonical JSON: equal fingerprints mean the same run."""
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


def load(path: Path | str) -> TrainConfig:
    """Read and validate a run configuration."""
    with Path(path).open("rb") as file:
        return TrainConfig.model_validate(tomllib.load(file))
