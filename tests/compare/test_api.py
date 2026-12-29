from collections.abc import Callable
from typing import Any

import httpx
import pytest

from pitwall_sql.compare.api import APIError, ChatClient, DailyLimitError

REPLY = {
    "choices": [{"message": {"content": "SELECT 1"}}],
    "usage": {"prompt_tokens": 2100, "completion_tokens": 180},
}


def client(handler: Callable[[httpx.Request], httpx.Response], sleeps: list[float]) -> ChatClient:
    ticks = iter(float(n) * 0.25 for n in range(1000))
    return ChatClient(
        base_url="https://api.example.com/v1/",
        api_key="k",
        model="org/big",
        max_tokens=64,
        options={"reasoning_effort": "low"},
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
        clock=lambda: next(ticks),
    )


def test_an_answer_carries_its_tokens_and_time() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        seen.append(json.loads(request.content))
        assert request.headers["authorization"] == "Bearer k"
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(200, json=REPLY)

    answer = client(handler, []).ask("Who won?", [("Example?", "SELECT 2")])

    assert (answer.text, answer.input_tokens, answer.output_tokens, answer.latency_ms) == (
        "SELECT 1",
        2100,
        180,
        250.0,
    )
    body = seen[0]
    assert (body["model"], body["temperature"], body["max_tokens"], body["reasoning_effort"]) == (
        "org/big",
        0,
        64,
        "low",
    )
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]


def test_a_short_rate_limit_is_waited_out() -> None:
    replies = iter(
        [
            httpx.Response(429, headers={"retry-after": "7"}, json={"error": {"message": "slow down"}}),
            httpx.Response(429, json={"error": {"message": "Please try again in 1m2.5s."}}),
            httpx.Response(429, json={"error": {"message": "no hint"}}),
            httpx.Response(200, json=REPLY),
        ]
    )
    sleeps: list[float] = []

    answer = client(lambda _: next(replies), sleeps).ask("Q?")

    assert answer.text == "SELECT 1"
    assert sleeps == [7.0, 62.5, 10.0]


def test_a_daily_limit_stops_the_run() -> None:
    message = "Rate limit reached on tokens per day (TPD): Limit 200000. Please try again in 3h12m5s."

    with pytest.raises(DailyLimitError, match=r"3\.2 h") as caught:
        client(lambda _: httpx.Response(429, json={"error": {"message": message}}), []).ask("Q?")

    assert caught.value.wait_s == 3 * 3600 + 12 * 60 + 5


def test_server_errors_and_dropped_connections_are_retried_then_given_up() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("reset", request=request)
        if len(calls) == 2:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, json=REPLY)

    sleeps: list[float] = []
    assert client(handler, sleeps).ask("Q?").text == "SELECT 1"
    assert sleeps == [2.0, 4.0]

    with pytest.raises(APIError, match="gave up after 4 tries: HTTP 500"):
        client(lambda _: httpx.Response(500), []).ask("Q?")


def test_a_bad_request_is_not_retried() -> None:
    with pytest.raises(APIError, match="HTTP 400: model not found"):
        client(lambda _: httpx.Response(400, json={"error": {"message": "model not found"}}), []).ask("Q?")
    with pytest.raises(APIError, match="HTTP 401: nope"):
        client(lambda _: httpx.Response(401, text="nope"), []).ask("Q?")


def test_an_empty_reply_is_an_empty_answer() -> None:
    answer = client(lambda _: httpx.Response(200, json={"choices": [{"message": {}}]}), []).ask("Q?")
    assert (answer.text, answer.input_tokens) == ("", 0)


def test_a_local_server_needs_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """llama-server takes no key: the system has no api_key_env and no Authorization is sent."""
    from pitwall_sql.compare.config import SystemConfig
    from pitwall_sql.compare.predict import api_client

    system = SystemConfig(name="gguf", label="g", kind="api", model="m", base_url="http://127.0.0.1:8081/v1")
    client = api_client(system)
    assert "authorization" not in client._http.headers
    client.close()
