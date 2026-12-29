"""POST /ask: status codes, the token, and the shape of an answer."""

from fastapi.testclient import TestClient

from pitwall_sql.adapters.writers import UnavailableError
from pitwall_sql.api.app import create_app
from pitwall_sql.services.ask import AskService
from pitwall_sql.settings import Settings
from tests.ask.test_service import GOOD, FakeDatabase, FakeWriter


def client(*writers: FakeWriter, token: str = "") -> TestClient:
    settings = Settings(api_token=token)
    return TestClient(create_app(ask_service=AskService(list(writers), FakeDatabase()), settings=settings))


def test_an_answer_has_the_rows_the_sql_and_the_backend() -> None:
    response = client(FakeWriter("finetuned", GOOD)).post("/ask", json={"question": "Who set lap one?"})
    assert response.status_code == 200
    body = response.json()
    assert body["sql"] == GOOD
    assert body["backend"] == "finetuned"
    assert body["columns"] == ["lap_number"]
    assert body["rows"] == [[1]]
    assert body["attempts"][0]["outcome"] == "answered"


def test_no_safe_query_is_422_with_the_attempts() -> None:
    response = client(FakeWriter("finetuned", "DROP TABLE laps")).post("/ask", json={"question": "drop it"})
    assert response.status_code == 422
    assert response.json()["attempts"][0]["outcome"] == "refused"


def test_nothing_reachable_is_503() -> None:
    response = client(FakeWriter("finetuned", UnavailableError("down"))).post(
        "/ask", json={"question": "who won"}
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "no backend could be reached"


def test_a_question_with_control_characters_is_400() -> None:
    response = client(FakeWriter("finetuned", GOOD)).post("/ask", json={"question": "who\x1b[2J won"})
    assert response.status_code == 400


def test_a_question_that_is_too_long_is_rejected_before_any_model() -> None:
    writer = FakeWriter("finetuned", GOOD)
    response = client(writer).post("/ask", json={"question": "x" * 501})
    assert response.status_code == 422
    assert writer.questions == []


def test_the_token_is_required_when_set() -> None:
    api = client(FakeWriter("finetuned", GOOD), token="s3cret")  # noqa: S106 - a test token
    assert api.post("/ask", json={"question": "who won"}).status_code == 401
    wrong = {"Authorization": "Bearer nope"}
    assert api.post("/ask", json={"question": "who won"}, headers=wrong).status_code == 401
    right = {"Authorization": "Bearer s3cret"}
    assert api.post("/ask", json={"question": "who won"}, headers=right).status_code == 200


def test_the_app_builds_from_settings_alone() -> None:
    app = create_app(settings=Settings(backends=("finetuned",)))
    with TestClient(app) as api:
        assert api.get("/health").status_code == 200
