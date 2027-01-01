# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.2] - 2026-12-31

### Added

- The release now also builds the Docker image for linux/amd64 and linux/arm64 and pushes
  it to GitHub Container Registry as `ghcr.io/dawoodikram482/pitwall-sql:<version>`
  (also `<major>.<minor>` and `latest`), for the always-on stack on the Oracle Ampere VM
  (PW-28).

- The served model's results (PW-26): `finetuned-gguf`, the Q4_K_M GGUF in llama.cpp on
  a laptop CPU, scores 86.7% on the template sample and 35.8% on the free-form set, at
  4.7 s a question (median, warm cache). In `results/`, `docs/serving.md`, ADR 6, the
  comparison summary and the README.

### Fixed

- The served prompt is about 1,150 tokens, not 2,300 (measured).

## [0.4.1] - 2026-12-30

### Added

- The PW-25 results: `results/test/` and `results/freeform/` (every answer, every outcome,
  `report.json` and the page), from the Kaggle run at `627ed02`, and a summary in
  `docs/comparison.md` and the README. The fine-tuned 1.5B model: 94.2% on the template
  test split and 27.5% on the free-form set; the same model without its adapter 1.5% and
  0%; Qwen2.5-Coder-7B with three examples 31.0% and 31.7%.
- The model card's limits say the model is strong on the question types it was trained on
  and level with a prompted 7B model on new ones.

### Fixed

- `compare report` no longer crashes on SQL that cannot be tokenized (a reply cut off
  inside a string): the safety check catches every sqlglot error.
- The exact McNemar test no longer overflows past 1,023 discordant questions.
- A strictly judged split also reports accuracy on the columns, and with the column judge
  an answer with extra columns is classed by its rows and values.

### Changed

- The comparison's answer files are exempt from the 500 KB pre-commit limit, like the
  dataset. The Kaggle notebooks run the v0.4.1 tag.

## [0.4.0] - 2026-12-29

### Added

- `POST /ask` (PW-26): a question in plain words in, one SQL query and its rows out, with
  the backend that wrote it and every attempt (outcome, latency, tokens, cached tokens).
  400 for a question that cannot be sent, 422 when no backend wrote a safe query that ran,
  503 when none can be reached or the database is down. Optional bearer token
  (`ASK_API_TOKEN`).
- The backend chain: the fine-tuned model in llama.cpp's `llama-server` first (the trained
  prompt, `cache_prompt`), gpt-oss-120b on Groq second (the three worked examples PW-25
  used, frozen in `adapters/examples.json`). A backend that cannot be reached, gives no
  SQL, gives refused SQL or SQL the database rejects passes the question on.
- `pitwall_sql.guard`: serving-only rules on top of the shared safety check (a Pit Wall
  table must be read; unknown functions only from a short allowlist; no
  `current_user`, `version()`, `repeat`, `generate_series`; at most 4,000 characters), with
  over forty injection tests and a test that every gold query still passes.
- A read-only runner: a fresh connection per query, a `READ ONLY` transaction always rolled
  back, a statement timeout, a row cap (`truncated`), long cells cut, and a refusal to answer
  with a login that can write.
- `python -m pitwall_sql.gguf build` (`poe gguf`) and `notebooks/kaggle-gguf.ipynb` (CPU):
  merge the adapter, convert to GGUF, quantize to `Q4_K_M`, publish with a card and a
  manifest (revisions, prompt version, llama.cpp release, SHA-256).
- The `finetuned-gguf` comparison system: the served GGUF over llama-server's API, on the
  test sample and the free-form set, to measure its accuracy and latency on the CPU.
- A CPU smoke test (`poe smoke-gguf`, `LLAMA_CPP_DIR`): a tiny model and adapter merged,
  converted, quantized and served in llama-server; the second question reuses over 90% of
  the prompt from the cache, and the chain falls back end to end.
- `docs/serving.md` and ADR 6.

### Changed

- An API system in `configs/compare.toml` may leave out `api_key_env` (a local server).
- mypy treats the fine-tuning libraries as untyped whether or not the `train` extra is
  installed, so the pre-commit type check passes after `uv sync --extra train` too.
- The Kaggle notebooks run the v0.4.0 tag.

## [0.3.0] - 2026-12-25

### Added

- The comparison (PW-25): `python -m pitwall_sql.compare` (`poe compare`) with `sample`,
  `predict`, `upload`, `fetch`, `report` and `publish`. Four systems in
  `configs/compare.toml`: the fine-tuned adapter, the same base without it, Qwen2.5-Coder-7B
  with three worked examples, and gpt-oss-120b on Groq with the same examples.
- Local systems run on a GPU in 4-bit (`compare.local`); a timed sample of questions alone
  for latency, then batches. The hosted system runs one request at a time over an
  OpenAI-compatible API, waits out short rate limits and stops cleanly at a daily one.
  Both resume where they stopped.
- The report: execution accuracy with 95% Wilson intervals, on the whole split and on a
  fixed stratified sample of 150, by category, difficulty and seen or unseen template;
  head-to-head tables with an exact McNemar test; latency p50 and p95; cost per 1,000
  questions at list price; an error funnel with examples. Written to `results/<split>/`
  (`README.md`, `report.json`, per-system outcomes).
- `notebooks/kaggle-compare.ipynb`: the three GPU systems on Kaggle, each uploaded to the
  adapter's Hub repo when it finishes.
- `publish`: the results to `eval/<split>/` and a comparison section in the model card,
  replaced on every publish; the repo becomes public only with `--public`.
- `prompt.messages` takes worked examples; with none, the messages are the trained ones.
- The free-form set (`freeform/`): 120 questions written by hand, not from the templates,
  about the held-out races and whole seasons, with gold SQL and a note on how each open
  word was read. `python -m pitwall_sql.freeform verify` (`poe freeform verify`) runs every
  gold query on the database, stores variants naming drivers by full name and by number,
  writes `data/freeform.jsonl` and a review sheet, and pins the set's fingerprint.
- `--split freeform` for every comparison command; the free-form set is judged on the
  columns that answer the question (any order, extra columns allowed, a driver by code,
  name or number), and the strict result is reported beside it.
- The model card gets a section per set and a *Limits and terms* section (in-domain and
  free-form accuracy, OpenF1's non-commercial terms, not affiliated with Formula 1, the base
  model's licence); the README gets the same terms.
- The Kaggle notebook answers both sets.
- `docs/comparison.md` and ADR 5.

### Changed

- `poe pin-data` also pins the comparison's test-split fingerprint.
- `Prediction` records latency and tokens when known.
- The training notebook runs v0.3.0 (the training code is unchanged).

## [0.2.1] - 2026-12-22

### Fixed

- Training on a T4 (Kaggle) failed at the first step: `torch.cuda.is_bf16_supported()` is
  also true on a T4, where bf16 is only emulated, so "auto" chose bf16, and TRL's fused LM
  head then called a bf16-to-fp32 matmul that needs compute capability 8.0. "auto" now
  picks bf16 only on compute capability 8.0 and higher (fp16 on a T4), an explicit bf16 is
  refused on older GPUs, and on those GPUs TRL's fused LM head uses its fp32 fallback.

## [0.2.0] - 2026-12-21

### Added

- QLoRA fine-tuning (PW-24): `python -m pitwall_sql.train --config <file>` trains a LoRA
  adapter on a 4-bit base with TRL (loss on the SQL only), generates SQL for the
  validation split, scores it and uploads the adapter with a model card and a manifest.
- `configs/qwen2.5-coder-1.5b-qlora.toml`: Qwen2.5-Coder-1.5B-Instruct pinned to its
  commit, rank 16 on every projection, 1 epoch (520 steps), sized for one 16 GB T4;
  validation loss on 256 sampled examples, generated SQL scored on all 977.
- `poe pin-data`: writes the current data fingerprints into the configs after a rebuild.
- Runs are pinned and checked: data fingerprints, the config's own fingerprint, the git
  commit (marked dirty when uncommitted), library versions and the GPU are recorded; a
  run refuses data that does not match and examples longer than `max_length`.
- Resumable on Kaggle: checkpoints are pushed to the Hub's `last-checkpoint/` and a rerun
  of the same config continues from there; another config's repo is refused.
- `notebooks/kaggle-train.ipynb` and `requirements/kaggle.txt` (generated from `uv.lock`
  without torch, so the image's driver-matched torch is kept).
- `pitwall_sql.prompt`: the one prompt for training, evaluation and serving, and
  `extract_sql` for model replies.
- `pitwall_sql.evaluate`: validity, exact match and execution accuracy (both queries run on
  the same database, drift from the dataset reported), by category, difficulty and
  seen or unseen template; `poe evaluate`.
- The `train` extra, `poe train`, `poe smoke`, `poe kaggle-requirements`; a CI job that
  trains a tiny model end to end on CPU and checks a rerun is identical.
- ADR 4 and `docs/training.md`.

### Changed

- `data/` is the build from the Neon database: 11,305 examples from the 2023 to 2026
  seasons (train 8,312, validation 977, test 2,016). README updated to match.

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
