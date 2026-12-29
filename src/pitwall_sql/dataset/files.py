"""The committed dataset files as training and evaluation read them, verified by fingerprint."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

type Split = Literal["train", "validation", "test", "freeform"]


class DatasetMismatchError(RuntimeError):
    """The data on disk is not the data the configuration was written for."""


class Example(BaseModel):
    """One dataset row, with the fields training and scoring use."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    id: str
    question: str
    sql: str
    category: str
    difficulty: str
    unseen_template: bool
    result: dict[str, Any]
    alternatives: tuple[str, ...] = ()
    """Other gold queries that answer it as well (the free-form set: a driver by name or number)."""
    note: str = ""
    """How an open word in the question was read (the free-form set)."""


def fingerprint(path: Path) -> str:
    """SHA-256 of a dataset file, with line endings normalised so a Windows checkout matches."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load(
    directory: Path, split: Split, *, sha256: str | None = None, limit: int | None = None
) -> list[Example]:
    """Read one split, refusing it if its fingerprint differs from ``sha256``."""
    path = directory / f"{split}.jsonl"
    if sha256 is not None and (actual := fingerprint(path)) != sha256:
        raise DatasetMismatchError(
            f"{path} has fingerprint {actual}, but the configuration expects {sha256}. "
            "Either the data was rebuilt (update the configuration on purpose) or this is the wrong checkout."
        )
    with path.open(encoding="utf-8") as file:
        examples = [Example.model_validate_json(line) for line in file if line.strip()]
    return examples[:limit] if limit else examples


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write rows as JSON lines, keys sorted, so equal content gives equal files."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
