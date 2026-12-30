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
| PW-24 | QLoRA fine-tune on Kaggle with config-pinned runs | Done (0.2.0) |
| PW-25 | Execution accuracy against prompted baselines; publish to Hugging Face Hub | Done (0.4.1): results below |
| PW-26 | `POST /ask` behind the `ask_sql` MCP tool: the fine-tune on llama.cpp, Groq as fallback, layered guards | Done (0.4.0) |

## The dataset

[`data/`](data/README.md) holds 11,305 questions about the 2023 to 2026 seasons, each with a
PostgreSQL query that answers it and a fingerprint of the query's result:

```json
{"question": "Who set the fastest lap at the 2026 race at Lusail, and what was the time?",
 "sql": "SELECT d.name_acronym, l.lap_number, l.lap_duration FROM laps l JOIN sessions s ON ... WHERE s.session_name = 'Race' AND m.year = 2026 AND m.circuit_short_name = 'Lusail' AND l.lap_duration IS NOT NULL ORDER BY l.lap_duration, l.lap_number LIMIT 1",
 "result": {"row_count": 1, "digest": "...", "preview": [["ANT", 37, 85.407]]}}
```

| Split | Examples | Races |
| --- | --- | --- |
| train | 8,312 | Every race except the six held out, in every season |
| validation | 977 | British, Qatar |
| test | 2,016 | Italian, Japanese, Las Vegas, Monaco; plus three templates never seen in training |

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

The committed build is from the Neon database, 2023 to 2026. After a rebuild,
`uv run poe pin-data` updates the data fingerprints in the training configs.

### The pieces

| Module | What it does |
| --- | --- |
| `pitwall_sql.schema` | The schema prompt every model sees: tables, columns and what values look like |
| `pitwall_sql.safety` | `check(sql)`: one read-only SELECT on the Pit Wall tables, or `UnsafeSQLError` |
| `pitwall_sql.execute` | `run(conn, sql)`: safety check, read-only transaction, timeout, row limit; result digests |
| `pitwall_sql.dataset` | Templates, naming forms, the validating builder and the dataset card |

## Fine-tuning

`Qwen2.5-Coder-1.5B-Instruct` learns the dataset with QLoRA: the base model is frozen in
4-bit NF4 and a rank-16 LoRA adapter on every projection is trained, with the loss on the
SQL only. It fits a single free 16 GB T4 on Kaggle; one epoch over the 8,312 training
examples takes about four and a half hours, in one session.

```bash
python -m pitwall_sql.train --config configs/qwen2.5-coder-1.5b-qlora.toml
```

- **One file pins the run.** [`configs/qwen2.5-coder-1.5b-qlora.toml`](configs/qwen2.5-coder-1.5b-qlora.toml)
  fixes the base model's commit, the seed, every hyperparameter and the fingerprints of
  the training and validation files; the run refuses data that does not match. Library
  versions come from `uv.lock` (on Kaggle, from the generated `requirements/kaggle.txt`).
- **Same command everywhere.** [`notebooks/kaggle-train.ipynb`](notebooks/kaggle-train.ipynb)
  only fetches a release tag and runs it; a GCP VM or any CUDA machine runs it with
  `uv sync --extra train`. See [docs/training.md](docs/training.md).
- **Survives a lost session.** Checkpoints are pushed to the Hub as they are saved, and a
  rerun of the same configuration resumes from the last one; a repo that belongs to
  another configuration is refused.
- **Evaluated on the way out.** After training, the adapter writes SQL for the validation
  split, scored for validity, exact match and, with `DATABASE_URL`, execution accuracy.
  The test split is never read: it is kept for PW-25.
- **Traceable.** Each adapter is uploaded with a model card and `manifest.json`: config
  and its fingerprint, data fingerprints, git commit, library versions, GPU, losses and
  validation scores.
- **Tested without a GPU.** The smoke test (`uv run poe smoke`, run by CI) trains a tiny
  model built on the spot through the same pipeline and checks that a rerun gives
  identical losses.

| Module | What it does |
| --- | --- |
| `pitwall_sql.prompt` | The one prompt for training, evaluation and serving; `extract_sql` |
| `pitwall_sql.train.config` | The run configuration: validated, frozen, fingerprinted |
| `pitwall_sql.train.hf` | Load in 4-bit, add the adapter, train with TRL, generate (the only torch code) |
| `pitwall_sql.train.hub` | Hub repo, resumable checkpoints, the final upload |
| `pitwall_sql.train.manifest`, `.card` | The run record and the model card |
| `pitwall_sql.evaluate` | Validity, exact match and execution accuracy, by category and difficulty |

## Fine-tuned against prompted (PW-25)

Is the 1.5B fine-tune worth it compared with prompting a model? Four systems answer two
question sets with the same instructions and schema, and every answer runs on the same
database. The sets are the 2,016 held-out template questions (in-domain) and 120 questions
written by hand ([freeform/](freeform/README.md)), the better guide to real use. The four
systems are the fine-tuned model, the same base without the adapter (what the adapter
bought), Qwen2.5-Coder-7B with three worked examples, and gpt-oss-120b on Groq.

```bash
uv run poe freeform verify                                 # once: the hand-written set on DATABASE_URL
python -m pitwall_sql.compare predict --system finetuned   # Kaggle: notebooks/kaggle-compare.ipynb
uv run poe compare fetch && uv run poe compare report      # DATABASE_URL: writes results/test/
uv run poe compare --split freeform report                 # the hand-written set: results/freeform/
uv run poe compare publish                                 # results and model-card section to the Hub
uv run poe compare predict --system gpt-oss-120b           # later: GROQ_API_KEY, resumable over days
```

The three GPU systems (the fine-tuned model and two prompted baselines, on every test
question) run in one Kaggle session and make the comparison; the hosted model is an extra
row that fills in over a few days of the free tier.

**Results** (execution accuracy, 95% intervals in [docs/comparison.md](docs/comparison.md#results-29-december-2026)):

| | Template test split (2,016) | Hand-written free-form (120) |
| --- | --- | --- |
| **Fine-tuned 1.5B** | **94.2%** | **27.5%** |
| Same 1.5B, no adapter | 1.5% | 0.0% |
| Qwen2.5-Coder-7B, three examples | 31.0% | 31.7% |
| The fine-tune as served: 4-bit GGUF, laptop CPU (PW-26) | 86.7% (sample of 150) | **35.8%** |

On the question types it was trained on, the fine-tune is far ahead of a model almost
five times its size; on new kinds of question (the unseen templates, the hand-written
set) the two are level, and the fine-tune costs under half as much to run. Without the
adapter the same 1.5B model scores almost nothing. Served on a laptop CPU it answers in
about 5 seconds and does best of all on the hand-written questions.

- **Fair.** One prompt (`pitwall_sql.prompt`), greedy decoding, 4-bit on the same T4 for
  the local systems, one judge, every model pinned to a commit in `run.json`.
- **Honest about the free tier.** The hosted model answers a fixed stratified sample of
  150 (200,000 tokens a day); everyone is scored on that sample too.
- **Says how sure it is.** 95% Wilson intervals, head-to-head tables with an exact
  McNemar test, slices by category, difficulty and unseen template.
- **Explains the misses.** Every wrong answer is classed by the first thing that went
  wrong (no SQL, refused, a database error, wrong rows), with examples.
- **Latency and cost.** One question on its own (p50 and p95), and the cost of a thousand
  at list price (T4 time or tokens), though every run here was free.

The method: [docs/comparison.md](docs/comparison.md). The full results:
[results/test/](results/test/README.md) and [results/freeform/](results/freeform/README.md). Why it is built this
way: [ADR 5](docs/adr/0005-comparison-design.md).

| Module | What it does |
| --- | --- |
| `pitwall_sql.compare.config` | `configs/compare.toml`: the split, the sample, the systems, prices |
| `pitwall_sql.compare.sample` | The stratified sample and the worked examples |
| `pitwall_sql.compare.predict` | Run one system, resumably; `local` (GPU) and `api` (Groq) |
| `pitwall_sql.compare.report`, `.analyse` | Scoring, statistics, the error funnel, the results page |
| `pitwall_sql.compare.publish` | Answers and results to the Hub, the model-card section |

## Serving: `POST /ask` (PW-26)

The service answers a question with one SQL query and its rows; pitwall-mcp's `ask_sql`
tool calls it. The fine-tuned model runs as a 4-bit GGUF in llama.cpp's `llama-server` on
the CPU, with the long schema prompt kept in its prompt cache (14.2 s cold, 4.7 s median
warm on an 8 GB laptop); gpt-oss-120b on Groq is the fallback. Whatever a model writes passes the same safety check the comparison used, a
serving guard, and a read-only transaction with a timeout and a row cap, as a login that
cannot write. Every answer says which model wrote it and what each backend tried.

```bash
python -m pitwall_sql.gguf build ...   # Kaggle CPU: notebooks/kaggle-gguf.ipynb
uv run poe run                         # POST http://127.0.0.1:8000/ask {"question": "..."}
```

The method, the guard rules, the prompt cache and how to run and measure it:
[docs/serving.md](docs/serving.md). Why it is built this way: ADR 6.

## Quickstart

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/). uv installs Python 3.12 itself if needed.

```bash
uv sync              # create .venv with all dependencies (add --extra train for fine-tuning)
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
| `uv run poe typecheck` | mypy --strict on `src`, `tests` and `tools` |
| `uv run poe test` | pytest with coverage |
| `uv run poe build-dataset` | Rebuild `data/` from `DATABASE_URL`, validating every query |
| `uv run poe train --config <file>` | Fine-tune (train extra, a GPU, `HF_TOKEN`) |
| `uv run poe smoke` | Train a tiny model end to end on CPU (train extra) |
| `uv run poe evaluate <predictions>` | Score a predictions file (`--split`, `DATABASE_URL` for execution) |
| `uv run poe pin-data` | Write the current data fingerprints into every config in `configs/` |
| `uv run poe kaggle-requirements` | Regenerate `requirements/kaggle.txt` from `uv.lock` |
| `uv run poe gguf build ...` | Merge, convert and quantize the fine-tune to a GGUF, and publish it (train extra) |
| `uv run poe smoke-gguf` | A tiny model through merge, quantize and llama-server, with the prompt cache (`LLAMA_CPP_DIR`) |
| `uv run poe run` | Start the service (`POST /ask`) |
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
tests/           Unit and API tests (tests/train: fine-tuning, with the CPU smoke test)
configs/         One TOML file per training run
notebooks/       The Kaggle notebooks: training, the comparison, the GGUF build (CPU)
requirements/    kaggle.txt: the locked training stack without torch (generated)
tools/           kaggle_requirements.py, pin_data.py
data/            The dataset and its card
docs/            training.md, comparison.md, serving.md and adr/ (architecture decisions)
```

Dependencies point inward: `api → services → domain ← adapters`. Services depend on
ports, not on adapters, so tests swap in fakes (see `FakeClock` in `tests/conftest.py`).

## Configuration

Copy `.env.example` to `.env` and adjust. `.env` is git-ignored.

| Variable | Default | Meaning |
| --- | --- | --- |
| `HOST` | `127.0.0.1` (Docker: `0.0.0.0`) | Address the server binds to |
| `PORT` | `8000` | Port the server listens on |
| `DATABASE_URL` | - | A Pit Wall database (read-only login): `build-dataset`, execution accuracy, `POST /ask` |
| `HF_TOKEN` | - | Hugging Face write token for `train`, `compare publish` and `gguf build` (never commit it) |
| `GROQ_API_KEY` | - | The prompted baseline, and `POST /ask`'s fallback |
| `ASK_BACKENDS`, `LLAMA_URL`, `ASK_*` | see `.env.example` | The ask service: [docs/serving.md](docs/serving.md#settings) |

## Design decisions

- [ADR 1: Record architecture decisions](docs/adr/0001-record-architecture-decisions.md)
- [ADR 2: Use poethepoet as the task runner](docs/adr/0002-poethepoet-task-runner.md)
- [ADR 3: A template dataset validated by execution, split by race](docs/adr/0003-execution-validated-template-dataset.md)
- [ADR 4: QLoRA on Qwen2.5-Coder-1.5B, one pinned config per run](docs/adr/0004-qlora-pinned-runs.md)
- [ADR 5: Comparing the fine-tuned model: same prompt, an ablation, and a sample for the API](docs/adr/0005-comparison-design.md)
- [ADR 6: Serving ask_sql: the fine-tune on llama.cpp first, Groq second, layered guards](docs/adr/0006-serving-ask-sql.md)

## License

[MIT](LICENSE)

## Terms

Built on [OpenF1](https://openf1.org) data, which is meant for educational, research and
non-commercial fan use; so is this project and the model it trains. An unofficial
project, not associated with Formula 1 or the FIA. F1, FORMULA 1 and related marks are
trademarks of Formula One Licensing B.V. The base model,
[Qwen2.5-Coder-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct), is
by the Qwen team under Apache-2.0.
