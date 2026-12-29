"""Answer a question with SQL: write it, guard it, run it, and fall back when a step fails.

Each backend gets one try, in order. A try passes to the next backend when the model
cannot be reached, gives no SQL, gives SQL the guard refuses, or gives SQL the database
rejects (an unknown column, a timeout). An empty result is an answer, not a failure. When
the database itself is down, no backend can help, so the chain stops at once.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Protocol

from pitwall_sql import prompt
from pitwall_sql.adapters.database import DatabaseUnavailableError, Rows
from pitwall_sql.adapters.writers import Draft, UnavailableError
from pitwall_sql.domain.ask import MAX_QUESTION_CHARS, AskAnswer, Attempt
from pitwall_sql.execute import ExecutionError
from pitwall_sql.guard import UnsafeSQLError, guard


class Writer(Protocol):
    """A model that writes SQL for a question."""

    name: str

    def write(self, question: str) -> Draft:
        """The model's reply. Raises UnavailableError when it cannot answer now."""
        ...


class Database(Protocol):
    """Runs guarded SQL read-only."""

    def run(self, sql: str) -> Rows:
        """The first rows. Raises ExecutionError or DatabaseUnavailableError."""
        ...


class InvalidQuestionError(ValueError):
    """The question is empty, too long or not plain text."""


class NoAnswerError(RuntimeError):
    """Every backend was tried and none produced a safe query that ran."""

    def __init__(self, detail: str, attempts: list[Attempt], *, unavailable: bool) -> None:
        super().__init__(detail)
        self.attempts = attempts
        self.unavailable = unavailable
        """True when no backend could be reached at all (or the database is down)."""


class AskService:
    """The backend chain behind ``POST /ask`` and the ``ask_sql`` tool."""

    def __init__(
        self,
        writers: Sequence[Writer],
        database: Database,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._writers = list(writers)
        self._database = database
        self._clock = clock

    @property
    def backends(self) -> list[str]:
        """The backends, in the order they are tried."""
        return [w.name for w in self._writers]

    def ask(self, question: str) -> AskAnswer:
        """The rows that answer ``question``.

        Raises:
            InvalidQuestionError: The question cannot be sent to a model.
            NoAnswerError: No backend produced a safe query that ran.
        """
        question = clean(question)
        started = self._clock()
        attempts: list[Attempt] = []
        if not self._writers:
            raise NoAnswerError("no backend is configured", attempts, unavailable=True)
        for writer in self._writers:
            try:
                draft = writer.write(question)
            except UnavailableError as error:
                attempts.append(Attempt(backend=writer.name, outcome="unavailable", detail=str(error)))
                continue
            sql = prompt.extract_sql(draft.text)
            usage = {
                "latency_ms": draft.latency_ms,
                "input_tokens": draft.input_tokens,
                "cached_tokens": draft.cached_tokens,
                "output_tokens": draft.output_tokens,
            }
            if not sql:
                attempts.append(
                    Attempt(backend=writer.name, outcome="no_sql", detail="no SQL in the reply", **usage)
                )
                continue
            try:
                guard(sql)
            except UnsafeSQLError as error:
                attempts.append(
                    Attempt(backend=writer.name, outcome="refused", detail=str(error), sql=sql, **usage)
                )
                continue
            try:
                rows = self._database.run(sql)
            except ExecutionError as error:
                attempts.append(
                    Attempt(
                        backend=writer.name, outcome="database_error", detail=str(error), sql=sql, **usage
                    )
                )
                continue
            except DatabaseUnavailableError as error:
                raise NoAnswerError(str(error), attempts, unavailable=True) from error
            attempts.append(Attempt(backend=writer.name, outcome="answered", sql=sql, **usage))
            return AskAnswer(
                question=question,
                sql=sql,
                backend=writer.name,
                columns=rows.columns,
                rows=rows.rows,
                row_count=len(rows.rows),
                truncated=rows.truncated,
                attempts=attempts,
                latency_ms=round((self._clock() - started) * 1000, 1),
            )
        unavailable = all(a.outcome == "unavailable" for a in attempts)
        detail = "no backend could be reached" if unavailable else "no backend wrote a safe query that ran"
        raise NoAnswerError(detail, attempts, unavailable=unavailable)


def clean(question: str) -> str:
    """The question with its whitespace collapsed, or InvalidQuestionError.

    Control characters are refused rather than stripped: a question with escape codes or
    NUL bytes in it was not typed by a person.
    """
    if any(ord(char) < 32 and char not in "\t\n\r" for char in question):
        raise InvalidQuestionError("the question contains control characters")
    text = " ".join(question.split())
    if len(text) < 3:
        raise InvalidQuestionError("the question is empty")
    if len(text) > MAX_QUESTION_CHARS:
        raise InvalidQuestionError(f"the question is longer than {MAX_QUESTION_CHARS} characters")
    return text
