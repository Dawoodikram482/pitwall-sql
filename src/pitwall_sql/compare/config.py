"""The comparison's configuration (configs/compare.toml): the questions and the systems."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pitwall_sql.dataset.files import Split


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SampleSection(_Section):
    """The fixed subset the rate-limited systems answer."""

    size: int = Field(150, ge=1)
    seed: int = 42


class FewShotSection(_Section):
    """Worked examples for the prompted systems that use them."""

    count: int = Field(3, ge=0)
    categories: tuple[str, ...] = ("results", "pace", "pit_stops")

    @model_validator(mode="after")
    def _enough(self) -> FewShotSection:
        if self.count > len(self.categories):
            raise ValueError("few_shot.count is larger than the categories it takes one example from")
        return self


class LatencySection(_Section):
    """How serving latency is measured on the local systems."""

    questions: int = Field(32, ge=0)


class ComparisonSection(_Section):
    """What is compared, and where the results go."""

    split: Split = "test"
    test_sha256: str | None = Field(None, description="Fingerprint of data/test.jsonl; refused if it differs")
    freeform_sha256: str | None = Field(None, description="Fingerprint of data/freeform.jsonl")

    @field_validator("test_sha256", "freeform_sha256", mode="before")
    @classmethod
    def _empty_is_unpinned(cls, value: object) -> object:
        return None if value == "" else value

    results: str = "results"
    sample: SampleSection = SampleSection()
    few_shot: FewShotSection = FewShotSection()
    latency: LatencySection = LatencySection()

    def fingerprint(self, split: Split) -> str | None:
        """The pinned fingerprint of a split's file, if there is one."""
        return {"test": self.test_sha256, "freeform": self.freeform_sha256}.get(split)


class PricesSection(_Section):
    """List prices, to put free runs on a common footing."""

    gpu_t4_per_hour: float = Field(0.35, ge=0)
    gpu_source: str = ""


class SystemConfig(_Section):
    """One system: a local Hugging Face model (optionally with an adapter) or a hosted API."""

    name: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    label: str
    kind: Literal["local", "api"]
    model: str
    few_shot: bool = False
    sample_only: bool = Field(False, description="Answer only the sample, not the whole split")
    max_new_tokens: int = Field(320, ge=16)
    # local
    revision: str | None = Field(None, description="Commit on the Hub; resolved and recorded when empty")
    adapter: str | None = Field(None, description="Adapter repo, 'name' (your account) or 'owner/name'")
    adapter_revision: str | None = None
    batch_size: int = Field(8, ge=1)
    load_in_4bit: bool = True
    # api
    base_url: str | None = None
    api_key_env: str | None = Field(None, description="Where the key is; none for a local server (llama.cpp)")
    options: dict[str, Any] = Field(
        default_factory=dict, description="Extra request fields, e.g. reasoning_effort"
    )
    price_input_per_million: float = Field(0.0, ge=0)
    price_output_per_million: float = Field(0.0, ge=0)
    price_source: str = ""

    @model_validator(mode="after")
    def _complete(self) -> SystemConfig:
        if self.kind == "api" and not self.base_url:
            raise ValueError(f"system {self.name}: an api system needs base_url")
        if self.kind == "local" and (self.base_url or self.api_key_env):
            raise ValueError(f"system {self.name}: base_url and api_key_env are for api systems")
        if self.revision is not None and len(self.revision) != 40:
            raise ValueError(f"system {self.name}: revision must be a full 40-character commit hash")
        return self


class CompareConfig(_Section):
    """The whole comparison."""

    comparison: ComparisonSection = ComparisonSection()
    prices: PricesSection = PricesSection()
    systems: tuple[SystemConfig, ...]

    @model_validator(mode="after")
    def _systems(self) -> CompareConfig:
        names = [s.name for s in self.systems]
        if len(set(names)) != len(names):
            raise ValueError("system names must be unique")
        if not any(not s.sample_only for s in self.systems):
            raise ValueError("at least one system must answer the whole split")
        return self

    def system(self, name: str) -> SystemConfig:
        """The system called ``name``."""
        for system in self.systems:
            if system.name == name:
                return system
        raise KeyError(f"no system {name!r}; the configuration has {', '.join(s.name for s in self.systems)}")

    def for_split(self, split: Split) -> CompareConfig:
        """The same comparison on another split (``--split``)."""
        return self.model_copy(update={"comparison": self.comparison.model_copy(update={"split": split})})

    def results_dir(self, root: Path | None = None) -> Path:
        """Where this split's predictions and reports are kept."""
        return (root or Path(".")) / self.comparison.results / self.comparison.split


def load(path: Path | str) -> CompareConfig:
    """Read and validate a comparison configuration."""
    with Path(path).open("rb") as file:
        return CompareConfig.model_validate(tomllib.load(file))
