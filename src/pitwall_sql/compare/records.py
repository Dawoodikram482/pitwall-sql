"""What a prediction run leaves behind, and where.

``results/<split>/<system>/`` holds two files:

- ``predictions.jsonl``: one :class:`~pitwall_sql.evaluate.Prediction` per question,
  appended as they come, so a run that stops can carry on where it was.
- ``run.json``: a :class:`RunRecord`: what answered (model, exact revisions, prompt
  version, hardware) and what it cost (time, tokens).
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from pitwall_sql.evaluate import Prediction

PREDICTIONS = "predictions.jsonl"
RUN = "run.json"


class Timing(BaseModel):
    """How long the answers took."""

    model_config = ConfigDict(frozen=True)

    answered: int = 0
    """Questions answered in this record's runs."""
    busy_s: float = 0.0
    """Time spent generating, summed over the runs (waits for rate limits excluded)."""
    batch_size: int | None = None
    latency_ms_p50: float | None = None
    """Median time for one question on its own (local: the timed sample; api: every call)."""
    latency_ms_p95: float | None = None
    latency_samples: int = 0

    @property
    def seconds_per_question(self) -> float | None:
        """Generation time per question at the batch size used."""
        return self.busy_s / self.answered if self.answered else None


class RunRecord(BaseModel):
    """One system's answers to one split: what produced them, and at what cost."""

    model_config = ConfigDict(frozen=True)

    system: str
    label: str
    kind: str
    split: str
    subset: str
    """``all`` (the whole split) or ``sample`` (the stratified sample)."""
    questions: int
    model: str
    revision: str | None = None
    adapter: str | None = None
    adapter_revision: str | None = None
    prompt_version: str
    few_shot: int = 0
    hardware: str
    package_commit: str = "unknown"
    started_at: str
    updated_at: str
    complete: bool = False
    timing: Timing = Timing()
    input_tokens: int = 0
    output_tokens: int = 0
    notes: list[str] = Field(default_factory=list)


def now() -> str:
    """The time, as an ISO string in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def folder(results: Path, system: str) -> Path:
    """Where one system's files go."""
    return results / system


def read_predictions(path: Path) -> list[Prediction]:
    """The predictions in a file so far; a half-written last line (a stop mid-write) is dropped."""
    if not path.exists():
        return []
    predictions: list[Prediction] = []
    with path.open(encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            try:
                predictions.append(Prediction.model_validate_json(line))
            except ValueError:
                break
    return predictions


def append_predictions(path: Path, predictions: Iterable[Prediction]) -> None:
    """Add predictions to the file and flush, so nothing finished is lost if the run stops.

    A line cut off by an earlier stop is removed first, so the new lines do not join it.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    _drop_partial_line(path)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        for prediction in predictions:
            file.write(json.dumps(prediction.model_dump(exclude_none=True), sort_keys=True) + "\n")
        file.flush()


def _drop_partial_line(path: Path) -> None:
    """Cut the file back to its last complete line (every line is written whole, then flushed)."""
    if not path.exists() or path.stat().st_size == 0:
        return
    with path.open("rb+") as file:
        file.seek(-1, 2)
        if file.read(1) == b"\n":
            return
        file.seek(0)
        content = file.read()
        file.truncate(content.rfind(b"\n") + 1)  # -1 + 1: no complete line at all, so empty


def read_run(path: Path) -> RunRecord | None:
    """The run record, if there is one."""
    return RunRecord.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else None


def write_run(path: Path, record: RunRecord) -> None:
    """Write the run record."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")


def percentiles(values: Sequence[float]) -> tuple[float | None, float | None]:
    """The median and 95th percentile of ``values``, rounded to 0.1 ms."""
    if not values:
        return None, None
    ordered = sorted(values)
    p95 = ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]
    return round(statistics.median(ordered), 1), round(p95, 1)
