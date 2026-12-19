# pitwall-sql

[![CI](https://github.com/Dawoodikram482/pitwall-sql/actions/workflows/ci.yml/badge.svg)](https://github.com/Dawoodikram482/pitwall-sql/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![mypy strict](https://img.shields.io/badge/mypy-strict-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

Text-to-SQL for [Pit Wall](https://github.com/Dawoodikram482/agent-avenger), an AI race
strategist for Formula 1: a small open model fine-tuned with QLoRA to turn Formula 1 questions
into SQL over the Pit Wall database, the execution-validated dataset it learns from, and the
evaluation that compares it with a prompted baseline.

## Status

| Story | What | State |
| --- | --- | --- |
| PW-23 | Execution-validated text-to-SQL dataset with splits and a dataset card | Done (0.1.0) |
| PW-24 | QLoRA fine-tune on Kaggle with config-pinned runs | Next |
| PW-25 | Execution accuracy against a prompted baseline; publish to Hugging Face Hub | Planned |

## The dataset

[`data/`](data/README.md) holds 2,952 questions about the 2026 season, each with a
PostgreSQL query that answers it and a fingerprint of the query's result:

```json
{"question": "Who set the fastest lap at the 2026 race at Lusail, and what was the time?",
 "sql": "SELECT d.name_acronym, l.lap_number, l.lap_duration FROM laps l JOIN sessions s ON ... WHERE s.session_name = 'Race' AND m.year = 2026 AND m.circuit_short_name = 'Lusail' AND l.lap_duration IS NOT NULL ORDER BY l.lap_duration, l.lap_number LIMIT 1",
 "result": {"row_count": 1, "digest": "...", "preview": [["ANT", 37, 85.407]]}}
```

| Split | Examples | Races |
| --- | --- | --- |
| train | 2,097 | 17 races |
| validation | 251 | British, Qatar |
| test | 604 | Italian, Japanese, Las Vegas, Monaco; plus three templates never seen in training |

- **From templates over real data.** 41 templates (results, grid, pace, pit stops, tyres,
  safety cars, flags, weather, season totals), each with two to four phrasings, are filled
  with real races, drivers, teams, laps and compounds.
- **Named the way people name things.** A race is "the 2026 Singapore Grand Prix", "the
  2026 Singapore GP", "Marina Bay in 2026", "the 2026 race at Singapore" or "the 2026 race
  in Japan"; a driver is "VER", "Verstappen" or "Max Verstappen". Each name filters on its
  own column, so the model learns to link the question to the schema.
- **Execution-validated.** Every query passes the SELECT-only safety check and runs
  read-only with a timeout. Every name of the same race or driver must return exactly the
  same rows; a name that does not (a country with two races) is dropped, not guessed.
- **Generalisation, measured.** Test races are never seen in training, and three
  templates are test-only, to see whether the model composes SQL it was never shown.
- **Reproducible.** The same database and seed give byte-identical files; tests check the
  committed files (unique ids and questions, held-out races, safe SQL, stats in step).

The [dataset card](data/README.md) has the details, statistics and limitations. Rebuild
from a Pit Wall database (the read-only login is enough):

```bash
uv run poe build-dataset    # DATABASE_URL from the environment or .env
```

On your Neon database this covers 2023 to 2026; the committed build is the 2026 season.

### The pieces

| Module | What it does |
| --- | --- |
| `pitwall_sql.schema` | The schema prompt every model sees: tables, columns and what values look like |
| `pitwall_sql.safety` | `check(sql)`: one read-only SELECT on the Pit Wall tables, or `UnsafeSQLError` |
| `pitwall_sql.execute` | `run(conn, sql)`: safety check, read-only transaction, timeout, row limit; result digests |
| `pitwall_sql.dataset` | Templates, naming forms, the validating builder and the dataset card |

## Quickstart

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/). uv installs Python 3.12 itself if needed.

```bash
uv sync              # create .venv with all dependencies
uv run poe check     # lint, type check and tests
uv run poe run       # start the service on http://127.0.0.1:8000
```

Then open <http://127.0.0.1:8000/health> or the API docs at <http://127.0.0.1:8000/docs>.

With Docker:

```bash
docker build -t pitwall-sql .
docker run --rm -p 8000:8000 pitwall-sql
```

## Tasks

Run `uv run poe` to list them.

| Task | What it does |
| --- | --- |
| `uv run poe check` | Everything CI runs: lint, type check, tests |
| `uv run poe lint` | ruff lint and format check |
| `uv run poe format` | Fix lint issues and format the code |
| `uv run poe typecheck` | mypy --strict on `src`, `tests` and `scripts` |
| `uv run poe test` | pytest with coverage |
| `uv run poe run` | Start the service |
| `uv run poe dev` | Start with auto-reload |
| `uv run poe hooks` | Install the pre-commit hooks |

## Project layout

```text
src/pitwall_sql/
├── api/         HTTP routes: turn requests into service calls
├── services/    Use cases: orchestrate domain logic through ports
├── domain/      Business models and ports (interfaces); depends on nothing else
├── adapters/    Implementations of ports: databases, HTTP clients, clocks
└── __main__.py  Entry point: python -m pitwall_sql
tests/           Unit and API tests
docs/adr/        Architecture decision records
```

Dependencies point inward: `api → services → domain ← adapters`. Services depend on
ports, not on adapters, so tests swap in fakes (see `FakeClock` in `tests/conftest.py`).

## Configuration

Copy `.env.example` to `.env` and adjust. `.env` is git-ignored.

| Variable | Default | Meaning |
| --- | --- | --- |
| `HOST` | `127.0.0.1` (Docker: `0.0.0.0`) | Address the server binds to |
| `PORT` | `8000` | Port the server listens on |

## Design decisions

- [ADR 1: Record architecture decisions](docs/adr/0001-record-architecture-decisions.md)
- [ADR 2: Use poethepoet as the task runner](docs/adr/0002-poethepoet-task-runner.md)
- [ADR 3: A template dataset validated by execution, split by race](docs/adr/0003-execution-validated-template-dataset.md)

## License

[MIT](LICENSE)
