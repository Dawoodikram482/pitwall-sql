import pytest
from pydantic import ValidationError

from pitwall_sql.settings import Settings


def test_settings_come_from_the_environment() -> None:
    settings = Settings.from_env(
        {
            "DATABASE_URL": "postgresql://reader@db/pitwall",
            "ASK_BACKENDS": "groq, finetuned",
            "GROQ_API_KEY": "k",
            "ASK_MAX_ROWS": "50",
            "ASK_REQUIRE_READ_ONLY_LOGIN": "false",
            "LLAMA_URL": "http://llm:8080/v1",
            "UNRELATED": "x",
        }
    )
    assert settings.backends == ("groq", "finetuned")
    assert settings.max_rows == 50
    assert settings.require_read_only_login is False
    assert settings.llama_url == "http://llm:8080/v1"
    assert settings.groq_api_key == "k"


def test_defaults_try_the_finetuned_model_first() -> None:
    settings = Settings.from_env({})
    assert settings.backends == ("finetuned", "groq")
    assert settings.require_read_only_login


@pytest.mark.parametrize(
    ("value", "reason"), [("finetuned,gpt5", "unknown backend 'gpt5'"), ("groq,groq", "twice")]
)
def test_bad_backend_lists_are_refused(value: str, reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        Settings.from_env({"ASK_BACKENDS": value})
