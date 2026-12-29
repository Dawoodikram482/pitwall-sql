"""The backend chain: who answers, and when the next backend gets a try."""

from dataclasses import dataclass, field

import pytest

from pitwall_sql.adapters.database import DatabaseUnavailableError, Rows
from pitwall_sql.adapters.writers import Draft, UnavailableError
from pitwall_sql.execute import ExecutionError
from pitwall_sql.services.ask import AskService, InvalidQuestionError, NoAnswerError, clean

GOOD = "SELECT lap_number FROM laps ORDER BY lap_number LIMIT 1"


@dataclass
class FakeWriter:
    name: str
    reply: str | Exception
    questions: list[str] = field(default_factory=list)

    def write(self, question: str) -> Draft:
        self.questions.append(question)
        if isinstance(self.reply, Exception):
            raise self.reply
        return Draft(self.reply, latency_ms=12.0, input_tokens=2300, cached_tokens=2290, output_tokens=30)


@dataclass
class FakeDatabase:
    fail: dict[str, Exception] = field(default_factory=dict)
    ran: list[str] = field(default_factory=list)

    def run(self, sql: str) -> Rows:
        self.ran.append(sql)
        if sql in self.fail:
            raise self.fail[sql]
        return Rows(columns=["lap_number"], rows=[[1]], truncated=False)


def service(*writers: FakeWriter, database: FakeDatabase | None = None) -> AskService:
    ticks = iter(range(0, 1000, 25))
    return AskService(list(writers), database or FakeDatabase(), clock=lambda: next(ticks) / 1000)


def test_the_first_backend_answers_and_the_rest_are_not_asked() -> None:
    first, second = FakeWriter("finetuned", f"```sql\n{GOOD};\n```"), FakeWriter("groq", GOOD)
    answer = service(first, second).ask("  who set the  first lap? ")
    assert answer.backend == "finetuned"
    assert answer.sql == GOOD
    assert answer.rows == [[1]]
    assert answer.row_count == 1
    assert not answer.truncated
    assert first.questions == ["who set the first lap?"]
    assert second.questions == []
    (attempt,) = answer.attempts
    assert attempt.outcome == "answered"
    assert attempt.cached_tokens == 2290
    assert answer.latency_ms == 25.0


@pytest.mark.parametrize(
    ("reply", "outcome"),
    [
        (UnavailableError("rate limited"), "unavailable"),
        ("", "no_sql"),
        ("DELETE FROM laps", "refused"),
        ("SELECT bogus FROM laps", "database_error"),
    ],
)
def test_each_failure_passes_the_question_to_the_next_backend(reply: str | Exception, outcome: str) -> None:
    database = FakeDatabase(fail={"SELECT bogus FROM laps": ExecutionError('column "bogus" does not exist')})
    answer = service(FakeWriter("finetuned", reply), FakeWriter("groq", GOOD), database=database).ask("q?!")
    assert answer.backend == "groq"
    assert [a.outcome for a in answer.attempts] == [outcome, "answered"]
    assert "DROP" not in " ".join(database.ran)


def test_a_stacked_statement_is_cut_to_its_first_statement() -> None:
    """The extractor stops at the first semicolon, so a DROP after it never exists."""
    database = FakeDatabase()
    answer = service(FakeWriter("finetuned", f"{GOOD}; DROP TABLE laps"), database=database).ask("q?!")
    assert answer.sql == GOOD
    assert database.ran == [GOOD]


def test_a_refused_query_never_reaches_the_database() -> None:
    database = FakeDatabase()
    with pytest.raises(NoAnswerError) as caught:
        service(FakeWriter("finetuned", "DELETE FROM laps"), database=database).ask("delete everything")
    assert database.ran == []
    assert caught.value.attempts[0].outcome == "refused"
    assert not caught.value.unavailable


def test_no_backend_reachable_is_unavailable() -> None:
    with pytest.raises(NoAnswerError, match="no backend could be reached") as caught:
        service(
            FakeWriter("finetuned", UnavailableError("down")), FakeWriter("groq", UnavailableError("429"))
        ).ask("who won?")
    assert caught.value.unavailable


def test_no_backend_configured_is_unavailable() -> None:
    with pytest.raises(NoAnswerError, match="no backend is configured") as caught:
        service().ask("who won?")
    assert caught.value.unavailable


def test_a_database_outage_stops_the_chain() -> None:
    database = FakeDatabase(fail={GOOD: DatabaseUnavailableError("cannot connect to the database")})
    second = FakeWriter("groq", GOOD)
    with pytest.raises(NoAnswerError, match="cannot connect") as caught:
        service(FakeWriter("finetuned", GOOD), second, database=database).ask("who won?")
    assert caught.value.unavailable
    assert second.questions == []


@pytest.mark.parametrize(
    ("question", "reason"),
    [
        ("  ", "empty"),
        ("x" * 501, "longer than 500"),
        ("who won?\x1b[2J", "control characters"),
        ("a\x00b", "control"),
    ],
)
def test_questions_that_cannot_be_sent_are_refused(question: str, reason: str) -> None:
    with pytest.raises(InvalidQuestionError, match=reason):
        clean(question)


def test_a_question_keeps_its_words() -> None:
    assert clean("Who won\nat Monza\t2025?") == "Who won at Monza 2025?"
