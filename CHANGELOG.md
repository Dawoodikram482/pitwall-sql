# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
