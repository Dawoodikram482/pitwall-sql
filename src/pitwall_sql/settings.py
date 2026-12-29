"""Settings for the ``ask`` service, read from the environment (and ``.env`` via poe or compose).

Secrets (the database login, the Groq key) come only from the environment, never from a
file in the repo. Every other setting has a default that works with the compose stack.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from pydantic import BaseModel, Field, field_validator

BACKENDS = ("finetuned", "groq")


class Settings(BaseModel):
    """Everything the service reads at start-up."""

    database_url: str = "postgresql://pitwall_reader@localhost:5432/pitwall"
    """The Pit Wall database, as the read-only login (``sql/read_only_role.sql`` in pitwall-mcp)."""
    require_read_only_login: bool = True
    """Refuse to answer if the login can write to a Pit Wall table."""
    backends: tuple[str, ...] = BACKENDS
    """The order the backends are tried in; leave one out to switch it off."""
    llama_url: str = "http://127.0.0.1:8081/v1"
    llama_model: str = "pitwall-sql"
    llama_timeout_s: float = Field(60.0, gt=0)
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_s: float = Field(30.0, gt=0)
    statement_timeout_ms: int = Field(5_000, ge=100, le=60_000)
    max_rows: int = Field(100, ge=1, le=1_000)
    api_token: str = ""
    """When set, ``POST /ask`` needs ``Authorization: Bearer <token>``."""

    @field_validator("backends", mode="before")
    @classmethod
    def _split(cls, value: object) -> object:
        if isinstance(value, str):
            value = tuple(part.strip() for part in value.split(",") if part.strip())
        return value

    @field_validator("backends")
    @classmethod
    def _known(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        unknown = [name for name in value if name not in BACKENDS]
        if unknown:
            raise ValueError(f"unknown backend {unknown[0]!r}; the backends are {', '.join(BACKENDS)}")
        if len(set(value)) != len(value):
            raise ValueError("a backend is listed twice")
        return value

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        """The settings from environment variables (``DATABASE_URL``, ``ASK_BACKENDS``, ...)."""
        env = os.environ if environ is None else environ
        names = {
            "database_url": "DATABASE_URL",
            "require_read_only_login": "ASK_REQUIRE_READ_ONLY_LOGIN",
            "backends": "ASK_BACKENDS",
            "llama_url": "LLAMA_URL",
            "llama_model": "LLAMA_MODEL",
            "llama_timeout_s": "LLAMA_TIMEOUT_S",
            "groq_api_key": "GROQ_API_KEY",
            "groq_base_url": "GROQ_BASE_URL",
            "groq_model": "GROQ_MODEL",
            "groq_timeout_s": "GROQ_TIMEOUT_S",
            "statement_timeout_ms": "ASK_STATEMENT_TIMEOUT_MS",
            "max_rows": "ASK_MAX_ROWS",
            "api_token": "ASK_API_TOKEN",
        }
        return cls.model_validate({field: env[name] for field, name in names.items() if env.get(name)})
