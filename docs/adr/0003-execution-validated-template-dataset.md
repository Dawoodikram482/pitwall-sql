# 3. A template dataset validated by execution, split by race

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

PW-24 fine-tunes a small open model (0.5 to 3 billion parameters) to turn Formula 1
questions into SQL over the Pit Wall schema, and PW-25 compares it with a prompted
baseline. Both need a dataset of questions with correct SQL. No public dataset covers this
schema, there is no budget for annotators, and the free LLMs available are not reliable
enough to write gold SQL unchecked.

What matters for the comparison:

- **Correct labels.** A wrong gold query teaches the model to be wrong and scores right
  answers as failures.
- **Realistic naming.** People name races and drivers in many ways; matching those names
  to columns and values is the hard part of text-to-SQL on a real schema.
- **No leakage.** A model must not be tested on the races it was trained on, or the test
  measures memorised values.
- **Reproducible.** Anyone with the database should get the same files.

## Decision

- **Templates over real data.** Each template is one question with two to four
  hand-written phrasings and one SQL query with slots. The builder fills them with real
  races, drivers, teams, laps and compounds from the database.
- **Several names per thing, each tied to its column.** A race by full name, short name
  (ILIKE), location, circuit or country; a driver by code, surname or full name.
- **Validated by execution.** Every query must pass the SELECT-only safety check, run
  read-only within a timeout, and return a non-empty, not-all-NULL answer of at most 60
  rows. Every alternative name must return exactly the same rows as the canonical one,
  or that name is dropped. The result's digest is stored, so execution accuracy compares
  results, not SQL text.
- **Split by race.** All questions about the test races (Italian, Japanese, Las Vegas,
  Monaco) and the validation races (British, Qatar) stay out of training, in every season.
  Season-level questions are split by a stable hash. Three templates are test-only, to
  measure generalisation to queries the model never saw.
- **Deterministic and versioned.** A seeded build, rows ordered by every query, numbers
  rounded before hashing; the files are committed next to the code that builds them, and
  tests check them.

## Consequences

- Every label is known to run and to answer its question on this database; label noise
  comes only from a template's SQL being wrong for its phrasings, which a reviewer can
  check per template (41 queries, not 3,000).
- The language is less varied than real users' questions: hand-written phrasings, no typos
  or follow-ups. PW-25 should also report accuracy on a small set of free-form questions.
- The agreement check caught real ambiguity the strategist's resolver also had to handle:
  a country with two races in a season is never used as a race's name.
- The committed build covers 2026 (the local database); rebuilding on the Neon database
  covers 2023 to 2026 with the same code.

## Alternatives considered

- **LLM-generated question and SQL pairs**, filtered by execution: more varied, but a query
  that runs is not necessarily the right answer to its question; checking that needs the
  templates anyway.
- **Spider- or BIRD-style public datasets**: other schemas, so they teach SQL in general but
  not this schema's names and values.
- **Random split**: the test set would share races, drivers and values with training and
  overstate accuracy.
