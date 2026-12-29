"""The OpenAI-compatible writers: what they send, and what counts as unavailable."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from pitwall_sql import prompt
from pitwall_sql.adapters import writers
from pitwall_sql.compare import sample
from pitwall_sql.compare.config import load as load_comparison
from pitwall_sql.dataset.files import load
from pitwall_sql.settings import Settings

ROOT = Path(__file__).parents[2]


def recorder(response: httpx.Response | Exception) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    return httpx.MockTransport(handle), seen


def reply(content: str, **extra: Any) -> httpx.Response:
    body = {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 2310, "completion_tokens": 40},
    }
    return httpx.Response(200, json={**body, **extra})


def by_name(settings: Settings, transport: httpx.MockTransport) -> dict[str, writers.ChatWriter]:
    return {w.name: w for w in writers.build(settings, transport)}


def test_the_finetuned_writer_sends_the_trained_prompt_and_asks_for_the_cache() -> None:
    transport, seen = recorder(reply("SELECT 1", timings={"cache_n": 2290, "prompt_n": 20}))
    draft = by_name(Settings(llama_url="http://llm:8080/v1/"), transport)["finetuned"].write("who won?")
    (request,) = seen
    payload = json.loads(request.content)
    assert str(request.url) == "http://llm:8080/v1/chat/completions"
    assert "authorization" not in request.headers
    assert payload["messages"] == prompt.messages("who won?")  # exactly what it was trained on
    assert payload["cache_prompt"] is True
    assert payload["temperature"] == 0
    assert draft.text == "SELECT 1"
    assert draft.cached_tokens == 2290
    assert draft.input_tokens == 2310


def test_the_groq_writer_uses_the_examples_pw25_measured() -> None:
    transport, seen = recorder(
        reply("SELECT 1", usage={"prompt_tokens": 2600, "prompt_tokens_details": {"cached_tokens": 0}})
    )
    draft = by_name(Settings(groq_api_key="test-key"), transport)["groq"].write("who won?")
    payload = json.loads(seen[0].content)
    assert seen[0].headers["authorization"] == "Bearer test-key"
    assert payload["messages"] == prompt.messages("who won?", writers.examples())
    assert payload["reasoning_effort"] == "low"
    assert draft.cached_tokens == 0


def test_the_frozen_examples_are_the_ones_the_comparison_uses() -> None:
    config = load_comparison(ROOT / "configs" / "compare.toml").comparison.few_shot
    expected = sample.few_shot(load(ROOT / "data", "train"), config.categories, config.count)
    assert list(writers.examples()) == expected


def test_groq_is_left_out_without_a_key_and_the_order_is_kept() -> None:
    transport, _ = recorder(reply(""))
    assert [w.name for w in writers.build(Settings(), transport)] == ["finetuned"]
    order = Settings(backends="groq,finetuned", groq_api_key="k")
    assert [w.name for w in writers.build(order, transport)] == ["groq", "finetuned"]


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (httpx.Response(429, json={"error": {"message": "slow down"}}), "rate limited"),
        (httpx.Response(503, text="loading model"), "HTTP 503"),
        (httpx.Response(401, json={}), "HTTP 401"),
        (httpx.Response(200, text="<html>"), "not JSON"),
        (httpx.ConnectError("refused"), "cannot reach it"),
        (httpx.ReadTimeout("slow"), "no reply within"),
    ],
)
def test_every_failure_is_unavailable(response: httpx.Response | Exception, reason: str) -> None:
    transport, _ = recorder(response)
    writer = by_name(Settings(), transport)["finetuned"]
    with pytest.raises(writers.UnavailableError, match=reason):
        writer.write("who won?")
    writer.close()


def test_a_reply_without_content_is_an_empty_draft() -> None:
    transport, _ = recorder(httpx.Response(200, json={"choices": []}))
    draft = by_name(Settings(), transport)["finetuned"].write("who won?")
    assert draft.text == ""
    assert draft.cached_tokens is None
