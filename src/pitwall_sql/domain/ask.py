"""What ``POST /ask`` takes and gives back."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

MAX_QUESTION_CHARS = 500

Outcome = Literal["answered", "unavailable", "no_sql", "refused", "database_error"]
"""How one backend's try ended: ``answered`` stops the chain, the rest pass to the next."""


class AskRequest(BaseModel):
    """A question about the Pit Wall data, in plain words."""

    question: str = Field(min_length=3, max_length=MAX_QUESTION_CHARS)


class Attempt(BaseModel):
    """One backend's try at the question."""

    backend: str
    outcome: Outcome
    detail: str = ""
    sql: str | None = None
    latency_ms: float = 0.0
    input_tokens: int = 0
    cached_tokens: int | None = None
    """Prompt tokens the server reused from its cache instead of reading again (llama.cpp)."""
    output_tokens: int = 0


class AskAnswer(BaseModel):
    """The rows that answer the question, the SQL that produced them, and how it was made."""

    question: str
    sql: str
    backend: str
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    """True when the query returned more than ``max_rows`` rows and only the first are here."""
    attempts: list[Attempt]
    latency_ms: float


class AskFailure(BaseModel):
    """No backend produced a safe query that ran, or none could be reached."""

    detail: str
    attempts: list[Attempt]
