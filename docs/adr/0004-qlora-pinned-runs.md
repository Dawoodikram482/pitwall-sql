# 4. QLoRA on Qwen2.5-Coder-1.5B, one pinned config per run

- **Status:** Accepted
- **Date:** 2026-12-21

## Context

PW-24 fine-tunes a small open model on the PW-23 dataset so that PW-25 can compare it with
a prompted baseline and PW-26 can serve it behind the `ask_sql` tool. The constraints:

- **Free compute.** Kaggle gives about 30 GPU hours a week on a 16 GB T4 (no bfloat16) or
  a P100, in sessions of at most 12 hours that can stop at any time. GCP credits are a
  later option, not a dependency.
- **Reproducible.** A model on the Hub must be traceable to exactly what produced it, and
  a rerun must give the same model.
- **Testable.** The training code has to be checked in CI, which has no GPU.

## Decision

**Base model: Qwen2.5-Coder-1.5B-Instruct**, pinned to commit `e3b2348`. It is trained on
code and SQL, has a chat template, an Apache 2.0 licence, and fits a T4 in 4-bit with
room for 2,000-token examples. It is a plain transformer, so the 4-bit kernels and LoRA
are well proven on it. Newer small models (Qwen3.5 0.8B to 4B) use a hybrid linear-
attention architecture whose fast kernels need newer GPUs than a T4; a later run can try
one by adding a config.

**Method: QLoRA.** The base weights are frozen in 4-bit NF4 with double quantisation; a
LoRA adapter (rank 16, alpha 32, dropout 0.05) on all seven projection types is the only
thing trained, in fp16 on a T4 (bf16 where supported), with the paged 8-bit AdamW
optimiser. The adapter is about 70 MB, so it is cheap to push, version and swap.

**Loss on the SQL only.** Examples are prompt-completion chat records; the system prompt
(instructions and schema) and the question are masked, so the model learns to write SQL,
not to reproduce the schema. The prompt is built by `pitwall_sql.prompt` and nowhere
else, and carries a version that the model card records, because a fine-tuned model only
works with the prompt it was trained on.

**One epoch, final weights.** The 2023 to 2026 dataset has 8,312 training examples from 41
templates, so a second pass mostly memorises phrasings, and one epoch (520 steps, about
four and a half hours with evaluation) fits a single Kaggle session. Validation loss is
logged every 100 steps on 256 validation examples sampled with the seed (the full 977
would add about an hour per run); every validation example is scored by generating its
SQL at the end. The final adapter is kept rather than the best checkpoint: the best one
may not exist on a new machine after a resume, and with a cosine schedule the last steps
change little.

**One TOML file per run.** The config pins the base model's commit, seed, every
hyperparameter and the SHA-256 of the training and validation files. It is validated
(unknown keys and unpinned Hub models are refused) and fingerprinted. After a rebuild of
the dataset, `poe pin-data` writes the new data fingerprints into the configs, and a
test fails until they match. Library versions
come from `uv.lock`; on Kaggle the image's torch is kept, because a locked torch may need
a newer GPU driver than the image has, and everything else is installed at the locked
versions from a file generated from the lock (CI checks it is current).

**A manifest with every adapter**: config and fingerprint, data fingerprints, git commit
(marked dirty if files were changed), prompt version, library versions, GPU and
precision, losses, and validation scores. The model card is rendered from it.

**Resumable through the Hub.** The trainer pushes its latest checkpoint to
`last-checkpoint/`; a `run.json` records which config it belongs to. A rerun of the same
config resumes; a different config, or a finished run, is refused instead of mixing two
runs in one repo.

**Tested on CPU.** All modules except `pitwall_sql.train.hf` and the command line are plain
Python and tested in every CI run. A separate CI job installs the train extra and trains a
tiny Qwen2-shaped model, built on the spot with a word-level tokenizer, through the real
pipeline, and checks that a rerun gives identical losses.

## Consequences

- A run is the same command on Kaggle, a GCP VM or a laptop; the notebook has no logic.
- Changing anything that affects the model means a new config file (or an edit that
  changes its fingerprint), so old results stay attributable.
- fp16 on a T4 is less stable than bf16; gradient clipping and a short warmup cover it,
  and the logged losses would show a problem.
- Validation execution accuracy needs a database reachable from Kaggle (the Neon
  read-only login as a Kaggle secret); without it, only validity and exact match are
  reported, and PW-25 runs the full evaluation.
- The full CUDA torch install makes the smoke job the slowest in CI (a few minutes).
