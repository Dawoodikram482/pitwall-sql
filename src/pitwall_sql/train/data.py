"""Dataset rows as training records."""

from __future__ import annotations

from typing import Any

from pitwall_sql import prompt
from pitwall_sql.dataset.files import Example


def record(example: Example) -> dict[str, Any]:
    """A prompt-completion chat record: the loss is computed on the completion only."""
    return {"prompt": prompt.messages(example.question), "completion": prompt.completion(example.sql)}
