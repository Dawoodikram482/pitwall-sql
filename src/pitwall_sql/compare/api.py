"""A hosted model over an OpenAI-compatible chat API (Groq), for the prompted baseline.

Deliberately small and strict: one model, temperature 0, no fallback to another model (a
benchmark has to know exactly what answered). Free tiers limit requests and tokens per
minute and per day, so:

- a 429 asking to wait a short while (``max_wait_s`` or less) is waited out and retried;
- a 429 asking to wait longer (a daily limit) raises :class:`DailyLimitError`, so the run
  stops cleanly and can be resumed the next day where it stopped;
- a server error or a timeout is retried a few times with backoff.

Time spent waiting for a limit is not counted as latency.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from pitwall_sql import prompt


class APIError(RuntimeError):
    """The API refused the request in a way retrying will not fix."""


class DailyLimitError(RuntimeError):
    """The API's quota is used up for longer than a run should wait."""

    def __init__(self, wait_s: float, detail: str) -> None:
        self.wait_s = wait_s
        super().__init__(f"rate limit for about {wait_s / 3600:.1f} h more: {detail}")


@dataclass(frozen=True)
class Answer:
    """One reply, and what it took."""

    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float


_WAIT = re.compile(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", re.IGNORECASE)


class ChatClient:
    """Asks one model for SQL, one question at a time."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        max_tokens: int,
        options: dict[str, Any] | None = None,
        max_wait_s: float = 180.0,
        retries: int = 3,
        timeout_s: float = 120.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
            timeout=timeout_s,
            transport=transport,
        )
        self._model = model
        self._max_tokens = max_tokens
        self._options = dict(options or {})
        self._max_wait_s = max_wait_s
        self._retries = retries
        self._sleep = sleep
        self._clock = clock

    def close(self) -> None:
        """Close the HTTP connection pool."""
        self._http.close()

    def ask(self, question: str, examples: Sequence[tuple[str, str]] = ()) -> Answer:
        """The model's reply to ``question``, after the worked ``examples``."""
        payload = {
            "model": self._model,
            "messages": prompt.messages(question, examples),
            "temperature": 0,
            "max_tokens": self._max_tokens,
            **self._options,
        }
        failures = 0
        while True:
            started = self._clock()
            try:
                response = self._http.post("/chat/completions", json=payload)
            except httpx.TransportError as error:
                failures = self._backoff(failures, f"{type(error).__name__}: {error}")
                continue
            elapsed_ms = (self._clock() - started) * 1000
            if response.status_code == 429:
                self._wait_for_limit(response)
                continue
            if response.status_code >= 500:
                failures = self._backoff(failures, f"HTTP {response.status_code}")
                continue
            if response.status_code >= 400:
                raise APIError(f"HTTP {response.status_code}: {_detail(response)}")
            return _answer(response.json(), elapsed_ms)

    def _backoff(self, failures: int, reason: str) -> int:
        failures += 1
        if failures > self._retries:
            raise APIError(f"gave up after {failures} tries: {reason}")
        self._sleep(2.0**failures)
        return failures

    def _wait_for_limit(self, response: httpx.Response) -> None:
        detail = _detail(response)
        wait_s = _wait_seconds(response, detail)
        if wait_s > self._max_wait_s:
            raise DailyLimitError(wait_s, detail)
        self._sleep(wait_s)


def _answer(body: dict[str, Any], elapsed_ms: float) -> Answer:
    choice = (body.get("choices") or [{}])[0]
    usage = body.get("usage") or {}
    return Answer(
        text=(choice.get("message") or {}).get("content") or "",
        input_tokens=int(usage.get("prompt_tokens") or 0),
        output_tokens=int(usage.get("completion_tokens") or 0),
        latency_ms=round(elapsed_ms, 1),
    )


def _wait_seconds(response: httpx.Response, detail: str) -> float:
    """How long the API asks us to wait: ``retry-after``, else the message, else 10 s."""
    header = response.headers.get("retry-after")
    if header:
        try:
            return max(1.0, float(header))
        except ValueError:
            pass
    match = _WAIT.search(detail)
    if match and any(match.groups()):
        hours, minutes, seconds = (float(g) if g else 0.0 for g in match.groups())
        return max(1.0, hours * 3600 + minutes * 60 + seconds)
    return 10.0


def _detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:300]
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or error)[:300]
    return str(body)[:300]
