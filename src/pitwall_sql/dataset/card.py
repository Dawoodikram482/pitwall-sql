"""The dataset card (README.md in Hugging Face's format), written from the build's statistics."""

from typing import Any

from pitwall_sql.dataset.templates import TEMPLATES

SPLITS = ("train", "validation", "test")


def render(stats: dict[str, Any]) -> str:
    """The card: YAML metadata, then what the data is, how it was built and its limits."""
    total = sum(stats["examples"].values())
    counts = " | ".join(f"{split}: {stats['examples'].get(split, 0):,}" for split in SPLITS)
    seasons = ", ".join(str(s) for s in stats["seasons"])
    return f"""---
license: cc-by-4.0
language:
  - en
task_categories:
  - text-generation
tags:
  - text-to-sql
  - sql
  - postgresql
  - formula-1
  - motorsport
pretty_name: Pit Wall F1 text-to-SQL
size_categories:
  - 1K<n<10K
configs:
  - config_name: default
    data_files:
      - split: train
        path: train.jsonl
      - split: validation
        path: validation.jsonl
      - split: test
        path: test.jsonl
---

# Pit Wall F1 text-to-SQL

Questions about Formula 1 races in plain English, each paired with a PostgreSQL query that
answers it over the [Pit Wall](https://github.com/Dawoodikram482/agent-avenger) database,
and a fingerprint of the query's result. {total:,} examples ({counts}) from the {seasons}
season(s), built by `pitwall-sql` ({stats["builder"]}, seed {stats["seed"]}).

```json
{{"question": "Who set the fastest lap at the 2026 race at Lusail, and what was the time?",
 "sql": "SELECT d.name_acronym, l.lap_number, l.lap_duration FROM laps l JOIN sessions s ... WHERE s.session_name = 'Race' AND m.year = 2026 AND m.circuit_short_name = 'Lusail' AND l.lap_duration IS NOT NULL ORDER BY l.lap_duration, l.lap_number LIMIT 1",
 "result": {{"columns": ["name_acronym", "lap_number", "lap_duration"], "row_count": 1, "digest": "...", "preview": [["ANT", 37, 85.407]]}}}}
```

## Intended use

Fine-tuning and evaluating small models that turn F1 questions into SQL for the Pit Wall
schema (`pitwall_sql.schema.SCHEMA`, the prompt the model sees). Accuracy is measured by
**execution**: run the predicted SQL on the same database and compare its result digest
with the gold one (`result.digest` when order matters, `result.unordered_digest` otherwise),
not by comparing SQL text.

## How it was built

{len(TEMPLATES)} templates (results, grid, pace, pit stops, tyres, safety cars, flags, weather,
season totals), each with two to four hand-written phrasings, are filled with real races,
drivers, teams, laps and compounds from the database.

- **Several ways to name things.** A race is named by its full name ("the 2026 Singapore
  Grand Prix"), a short name ("the 2026 Singapore GP", matched with ILIKE), its location
  ("Marina Bay in 2026"), its circuit ("the 2026 race at Singapore") or its country ("the
  2026 race in Japan", only when one race of the season is there). A driver is named by code
  ("VER"), surname ("Verstappen") or full name ("Max Verstappen"). Each name filters on the
  column it comes from, so a model learns to link the question to the schema.
- **Execution-validated.** Every query passes a SELECT-only safety parser and runs read-only
  with a timeout. Every way of naming the same race or driver must return exactly the same
  rows as the canonical name; names that do not are dropped. Answers that are empty, all
  NULL or longer than {stats["max_rows"]} rows are dropped.
- **Deterministic.** Every query orders its rows; numbers are rounded to 3 decimals before
  hashing. The same database and seed give the same files.

## Splits

| Split | Examples | What is in it |
| --- | --- | --- |
| train | {stats["examples"].get("train", 0):,} | Every race except the held-out ones |
| validation | {stats["examples"].get("validation", 0):,} | {", ".join(stats["validation_races"])} |
| test | {stats["examples"].get("test", 0):,} | {", ".join(stats["test_races"])}; plus the unseen templates |

- **Held-out races:** questions about a test or validation race never appear in training,
  in any season. Season-level questions are split by a stable hash.
- **Unseen templates:** {", ".join(f"`{t}`" for t in stats["unseen_templates"])} appear only
  in test (at most {stats["max_unseen"]} examples each), to measure whether a model composes SQL it was
  never shown (`unseen_template: true`).

{_table("Category", stats["by_category"])}

{_table("Difficulty", stats["by_difficulty"])}

## Fields

| Field | Meaning |
| --- | --- |
| `id` | Stable id: template and a hash of the values and wording |
| `question` | The question |
| `sql` | A correct PostgreSQL query, on one line |
| `template_id`, `category`, `difficulty` | Where it comes from; easy = one table and a filter, medium = joins or an aggregate, hard = subqueries, comparisons or ranking |
| `unseen_template` | True for the test-only templates |
| `year`, `race` | Season and race (null for season questions) |
| `naming` | How the question names the race (`name`, `short`, `location`, `circuit`, `country`) and the driver (`code`, `surname`, `full_name`) |
| `result` | `columns`, `row_count`, `digest`, `unordered_digest`, and the first three rows |

## Limitations

- **Template-based.** The phrasings are varied but written by hand; real users write more
  freely (typos, follow-ups, vague references). Expect lower accuracy on free-form questions
  than on this test set, and evaluate on some of your own.
- **Races only.** Every question is about race sessions; qualifying, sprints and practice
  are not covered.
- **One database.** Results are fingerprints of the Pit Wall database at build time; data
  added later (new races) changes some season-level answers. Rebuild to refresh.
- **Unofficial.** Timing data comes from the OpenF1 API. This project is not associated with
  Formula 1. The questions, queries and code are released under CC BY 4.0 / MIT; check
  OpenF1's terms before reusing the result values.

## Rebuild

```bash
uv run poe build-dataset   # DATABASE_URL: a Pit Wall database (the read-only login is enough)
```
"""


def _table(label: str, rows: dict[str, dict[str, int]]) -> str:
    lines = [f"| {label} | " + " | ".join(SPLITS) + " |", "| --- |" + " --- |" * len(SPLITS)]
    lines += [
        f"| {name} | " + " | ".join(f"{row.get(s, 0):,}" for s in SPLITS) + " |" for name, row in rows.items()
    ]
    return "\n".join(lines)
