# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-19

### Added

- The text-to-SQL dataset (PW-23): 2,952 questions about the 2026 season with PostgreSQL
  queries and result digests, in `data/` with a dataset card in Hugging Face's format.
  41 templates with two to four phrasings each, filled from real data; races and drivers
  named five and three ways; splits by race (test: Italian, Japanese, Las Vegas, Monaco;
  validation: British, Qatar) and three test-only templates.
- `pitwall_sql.schema`: the schema prompt for every model.
- `pitwall_sql.safety.check`: one read-only SELECT on the Pit Wall tables, or `UnsafeSQLError`.
- `pitwall_sql.execute.run`: read-only, with a timeout and a row limit; canonical results
  and ordered and unordered digests for execution accuracy.
- `uv run poe build-dataset`: rebuilds `data/`, validating every query by running it and
  dropping names that do not return the same rows.
- ADR 3.
- Project created from python-service-template: layered package, uv, ruff, mypy strict,
  pytest with an 80% coverage gate, pre-commit hooks, Dockerfile and CI.
