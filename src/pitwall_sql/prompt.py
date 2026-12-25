"""The text-to-SQL prompt: one definition for training, evaluation and serving.

A fine-tuned model only works with the prompt it was trained on, so the messages are
built here and nowhere else: the trainer (PW-24), the comparison (PW-25) and the ask_sql
tool (PW-26) all call :func:`messages`, and the version is recorded with every trained
model. Change the wording and :data:`PROMPT_VERSION` must change with it.

A prompted baseline may add worked examples (few-shot): question and SQL pairs between the
system message and the question. With none, the messages are exactly the trained ones.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pitwall_sql.schema import SCHEMA

PROMPT_VERSION = "1"
"""Bumped whenever the messages change; a model card names the version it was trained on."""

INSTRUCTIONS = """\
You write one PostgreSQL query that answers a question about Formula 1, using only the
tables below. Reply with the SQL query alone: no explanation and no Markdown.

Rules:
- Read only: a single SELECT (WITH ... SELECT is fine).
- Race results come from the session where session_name = 'Race'.
- Give every computed column a short snake_case alias.
- Order the rows so the answer is deterministic.
"""

SYSTEM_PROMPT = f"{INSTRUCTIONS}\nThe database:\n\n{SCHEMA}"
"""The system message: the instructions, then the schema."""

type Message = dict[str, str]

_FENCE = re.compile(r"```(?:[a-zA-Z]+)?\s*\n?(.*?)```", re.DOTALL)
_LABEL = re.compile(r"^\s*(?:sql|query|answer)\s*:\s*", re.IGNORECASE)


def messages(question: str, examples: Sequence[tuple[str, str]] = ()) -> list[Message]:
    """The chat messages that ask for the SQL of ``question``, after any worked ``examples``.

    Each example is a ``(question, sql)`` pair, shown as a user turn and the assistant's
    answer, so the model sees the exact form of reply wanted.
    """
    shots: list[Message] = []
    for shot_question, shot_sql in examples:
        shots.append({"role": "user", "content": shot_question.strip()})
        shots.append({"role": "assistant", "content": shot_sql.strip()})
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        *shots,
        {"role": "user", "content": question.strip()},
    ]


def completion(sql: str) -> list[Message]:
    """The assistant message a model is trained to produce."""
    return [{"role": "assistant", "content": sql.strip()}]


def extract_sql(text: str) -> str:
    """The SQL in a model's reply.

    Models are trained to answer with bare SQL, but a base model or a prompted baseline
    may wrap it in a Markdown fence or prefix it with a label. This takes the first fenced
    block if there is one, drops a leading "SQL:" label, stops at the first semicolon
    outside a string (anything after it is a second statement or prose), and joins the
    lines into one. It does not judge the SQL: the safety check does that.
    """
    fenced = _FENCE.search(text)
    sql = fenced.group(1) if fenced else text
    sql = _LABEL.sub("", sql.strip())
    sql = _first_statement(sql)
    return " ".join(sql.split())


def _first_statement(sql: str) -> str:
    """``sql`` up to its first semicolon outside a quoted string or identifier."""
    quote: str | None = None
    for index, char in enumerate(sql):
        if quote:
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char == ";":
            return sql[:index]
    return sql
