"""SQL writers: the models behind ``ask``, all over the OpenAI-compatible chat API.

llama.cpp's ``llama-server`` and Groq speak the same API, so one client serves both and a
backend is a URL, a model name and a prompt:

- ``finetuned``: the fine-tuned 1.5B model (PW-24) as a 4-bit GGUF in llama-server, with
  the exact prompt it was trained on and no examples. The system message (instructions and
  schema, about 2,300 tokens) is the same for every question and comes first, so the
  server keeps it in its prompt cache and reads only the question each time
  (``cache_prompt``); the reply reports how many prompt tokens came from the cache.
- ``groq``: gpt-oss-120b on Groq with three worked examples, the prompted system that
  PW-25 measured. It shares the free quota with the strategist, so it is the fallback.

A writer never waits out a rate limit: an interactive question should move on to the next
backend at once, so a 429, a timeout or a server error all mean "unavailable".
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from importlib import resources
from typing import Any

import httpx

from pitwall_sql import prompt
from pitwall_sql.settings import Settings


class UnavailableError(RuntimeError):
    """The backend cannot answer now (down, timing out, rate limited); try the next one."""


@dataclass(frozen=True)
class Draft:
    """A model's reply to one question."""

    text: str
    latency_ms: float
    input_tokens: int = 0
    cached_tokens: int | None = None
    output_tokens: int = 0


class ChatWriter:
    """Asks one model, once, over the OpenAI-compatible ``/chat/completions`` API."""

    def __init__(
        self,
        name: str,
        *,
        base_url: str,
        model: str,
        max_tokens: int,
        timeout_s: float,
        api_key: str = "",
        examples: tuple[tuple[str, str], ...] = (),
        options: dict[str, Any] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.name = name
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"), headers=headers, timeout=timeout_s, transport=transport
        )
        self._model = model
        self._max_tokens = max_tokens
        self._examples = examples
        self._options = dict(options or {})

    def close(self) -> None:
        """Close the connection pool."""
        self._http.close()

    def write(self, question: str) -> Draft:
        """The model's reply to ``question``.

        Raises:
            UnavailableError: Transport error, timeout, 429 or any HTTP error status.
        """
        payload = {
            "model": self._model,
            "messages": prompt.messages(question, self._examples),
            "temperature": 0,
            "max_tokens": self._max_tokens,
            **self._options,
        }
        started = time.perf_counter()
        try:
            response = self._http.post("/chat/completions", json=payload)
        except httpx.TimeoutException as error:
            raise UnavailableError(f"no reply within {self._http.timeout.read} s") from error
        except httpx.TransportError as error:
            raise UnavailableError(f"cannot reach it: {type(error).__name__}") from error
        if response.status_code == 429:
            raise UnavailableError("rate limited")
        if response.status_code >= 400:
            raise UnavailableError(f"HTTP {response.status_code}")
        try:
            body = response.json()
        except ValueError as error:
            raise UnavailableError("the reply is not JSON") from error
        return _draft(body, (time.perf_counter() - started) * 1000)


def _draft(body: dict[str, Any], latency_ms: float) -> Draft:
    choice = (body.get("choices") or [{}])[0]
    usage = body.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    timings = body.get("timings") or {}
    cached = details.get("cached_tokens")
    if cached is None and "cache_n" in timings:  # llama-server reports its cache here
        cached = timings["cache_n"]
    return Draft(
        text=(choice.get("message") or {}).get("content") or "",
        latency_ms=round(latency_ms, 1),
        input_tokens=int(usage.get("prompt_tokens") or 0),
        cached_tokens=int(cached) if cached is not None else None,
        output_tokens=int(usage.get("completion_tokens") or 0),
    )


def examples() -> tuple[tuple[str, str], ...]:
    """The prompted backend's worked examples: the three PW-25 used (a test keeps them equal)."""
    text = resources.files("pitwall_sql.adapters").joinpath("examples.json").read_text(encoding="utf-8")
    return tuple((shot["question"], shot["sql"]) for shot in json.loads(text))


def build(settings: Settings, transport: httpx.BaseTransport | None = None) -> list[ChatWriter]:
    """The configured writers, in order. Groq is left out when there is no key."""
    writers: list[ChatWriter] = []
    for name in settings.backends:
        if name == "finetuned":
            writers.append(
                ChatWriter(
                    "finetuned",
                    base_url=settings.llama_url,
                    model=settings.llama_model,
                    max_tokens=320,
                    timeout_s=settings.llama_timeout_s,
                    options={"cache_prompt": True},
                    transport=transport,
                )
            )
        elif name == "groq" and settings.groq_api_key:
            writers.append(
                ChatWriter(
                    "groq",
                    base_url=settings.groq_base_url,
                    model=settings.groq_model,
                    api_key=settings.groq_api_key,
                    max_tokens=1024,
                    timeout_s=settings.groq_timeout_s,
                    examples=examples(),
                    options={"reasoning_effort": "low"},
                    transport=transport,
                )
            )
    return writers
