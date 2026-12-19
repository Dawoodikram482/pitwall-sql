"""Shared test fixtures."""

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pytest

from pitwall_sql.execute import connect


class FakeClock:
    """Clock whose time only moves when a test advances it."""

    def __init__(self, start: datetime) -> None:
        self.current = start

    def now(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 10, 11, 12, 0, tzinfo=UTC))


# --- the fixture database -------------------------------------------------------------------------


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark every test that uses the database ``postgres``, so CI can run the others alone."""
    for item in items:
        if "database_url" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.postgres)


FIXTURE_SQL = Path(__file__).parent / "fixtures" / "pitwall.sql"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """A Postgres for the tests, which wipe it: never point this at real data.

    1. ``TEST_DATABASE_URL`` when set (your own throwaway database);
    2. otherwise a throwaway Postgres 16 started with Testcontainers (needs Docker running);
    3. otherwise the database tests are skipped.
    """
    if url := os.environ.get("TEST_DATABASE_URL"):
        yield url
        return
    try:
        from testcontainers.community.postgres import PostgresContainer

        container = PostgresContainer("postgres:16-alpine", driver=None)
        container.start()
    except Exception as exc:
        pytest.skip(f"no TEST_DATABASE_URL and no Docker for Testcontainers ({type(exc).__name__})")
    try:
        yield container.get_connection_url()
    finally:
        container.stop()


def load_fixture(url: str) -> None:
    """Recreate the public schema and load tests/fixtures/pitwall.sql (pitwall-mcp's fixture)."""
    with connect(url) as conn:
        conn.autocommit = True
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE")
        conn.execute("CREATE SCHEMA public")
        statement: list[str] = []
        lines = iter(FIXTURE_SQL.read_text(encoding="utf-8").splitlines())
        for line in lines:
            if line.startswith("--") or not line.strip():
                continue
            if line.startswith("COPY "):
                with conn.cursor().copy(line.removesuffix(";").encode()) as copy:
                    for data in lines:
                        if data == "\\.":
                            break
                        copy.write(data + "\n")
                continue
            statement.append(line)
            if line.rstrip().endswith(";"):
                conn.execute("\n".join(statement).encode())
                statement = []


@pytest.fixture(scope="session")
def loaded(database_url: str) -> str:
    """The fixture database's URL, once it is loaded."""
    load_fixture(database_url)
    return database_url


@pytest.fixture
def conn(loaded: str) -> Iterator[psycopg.Connection[Any]]:
    with connect(loaded) as connection:
        yield connection
