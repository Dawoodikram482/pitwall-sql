# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
