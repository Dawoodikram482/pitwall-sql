"""The record of a training run: what went in, what ran it, what came out.

A manifest is written next to every adapter and uploaded with it, so a model on the Hub
can be traced back to the exact configuration, data, code commit and library versions
that produced it, and compared with a rerun.
"""

from __future__ import annotations

import datetime as dt
import importlib.metadata
import os
import platform
import subprocess
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from pitwall_sql import prompt
from pitwall_sql.evaluate import Report
from pitwall_sql.train.config import TrainConfig

PACKAGES = (
    "pitwall-sql",
    "torch",
    "transformers",
    "peft",
    "trl",
    "accelerate",
    "bitsandbytes",
    "datasets",
    "huggingface-hub",
)
"""Libraries whose versions decide the result, recorded with every run."""


class EvalLoss(BaseModel):
    """The validation loss at one step."""

    step: int
    loss: float


class TrainingSummary(BaseModel):
    """What the trainer reports at the end."""

    model_config = ConfigDict(frozen=True)

    steps: int
    epochs: float
    train_loss: float | None
    best_eval_loss: float | None
    best_step: int | None
    eval_losses: list[EvalLoss]
    runtime_s: float
    longest_example_tokens: int | None = None
    resumed_from_step: int | None = None


class Environment(BaseModel):
    """Where the run happened."""

    python: str
    platform: str
    accelerator: str
    precision: str
    packages: dict[str, str]


class Manifest(BaseModel):
    """Everything needed to trace, compare or repeat a run."""

    run: str
    config_file: str
    config_fingerprint: str
    config: dict[str, Any]
    prompt_version: str
    commit: str
    data: dict[str, Any]
    environment: Environment
    started_at: str
    finished_at: str | None = None
    training: TrainingSummary | None = None
    validation: Report | None = None
    hub_repo: str | None = None


def versions(names: tuple[str, ...] = PACKAGES) -> dict[str, str]:
    """Installed versions of ``names``; missing packages are left out."""
    found: dict[str, str] = {}
    for name in names:
        try:
            found[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            continue
    return found


def commit(directory: Path | None = None) -> str:
    """The code's git commit, with "+dirty" when tracked files have uncommitted changes.

    PITWALL_SQL_COMMIT wins when set (for a copy of the code without .git); "unknown"
    when neither is available.
    """
    if value := os.environ.get("PITWALL_SQL_COMMIT"):
        return value
    head = _git(["rev-parse", "HEAD"], directory)
    if not head:
        return "unknown"
    changes = _git(["status", "--porcelain", "--untracked-files=no"], directory)
    return f"{head}+dirty" if changes else head


def _git(arguments: list[str], directory: Path | None) -> str:
    try:
        result = subprocess.run(  # noqa: S603 - fixed git subcommands
            ["git", *arguments],  # noqa: S607 - git from PATH
            cwd=directory,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip()


def start(
    config: TrainConfig,
    *,
    config_file: str,
    accelerator: str,
    precision: str,
    data: dict[str, Any],
    hub_repo: str | None,
    directory: Path | None = None,
) -> Manifest:
    """A manifest for a run that is about to begin."""
    return Manifest(
        run=config.run.name,
        config_file=config_file,
        config_fingerprint=config.fingerprint,
        config=config.model_dump(mode="json"),
        prompt_version=prompt.PROMPT_VERSION,
        commit=commit(directory),
        data=data,
        environment=Environment(
            python=platform.python_version(),
            platform=platform.platform(),
            accelerator=accelerator,
            precision=precision,
            packages=versions(),
        ),
        started_at=now(),
        hub_repo=hub_repo,
    )


def now() -> str:
    """The current UTC time, to the second, in ISO format."""
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()


def write(manifest: Manifest, path: Path) -> None:
    """Save the manifest as indented JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
