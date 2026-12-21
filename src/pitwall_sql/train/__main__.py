"""Run a training configuration end to end.

    python -m pitwall_sql.train --config configs/qwen2.5-coder-1.5b-qlora.toml

1. Check the data against the configuration's fingerprints.
2. Create the Hub repo, or resume from the checkpoint this run left there.
3. Train the adapter (checkpoints pushed as they are saved).
4. Generate SQL for the validation split and score it; execution accuracy too when
   DATABASE_URL points at a Pit Wall database (use the read-only login).
5. Write the adapter, model card, manifest and results to ``<output>/model`` and upload
   them.

HF_TOKEN (a write token) is needed unless ``--no-push`` is given. The test split is
never read here: it is kept for the comparison with the baseline (PW-25).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path

from pitwall_sql import evaluate, execute, prompt
from pitwall_sql.dataset.files import fingerprint, load, write_jsonl
from pitwall_sql.train import card, hub, manifest
from pitwall_sql.train import config as configuration
from pitwall_sql.train.data import record


def main(argv: list[str] | None = None) -> int:
    """Train, evaluate and publish one run."""
    parser = argparse.ArgumentParser(prog="python -m pitwall_sql.train", description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, required=True, help="the run's TOML file")
    parser.add_argument("--output", type=Path, help="working folder (default runs/<run name>)")
    parser.add_argument("--no-push", action="store_true", help="train locally; nothing goes to the Hub")
    args = parser.parse_args(argv)

    config = configuration.load(args.config)
    output = args.output or Path("runs") / config.run.name
    data_dir = Path(config.data.dir)
    train_examples = load(data_dir, "train", sha256=config.data.train_sha256, limit=config.data.train_limit)
    validation_examples = load(
        data_dir, "validation", sha256=config.data.validation_sha256, limit=config.data.validation_limit
    )
    print(
        f"Run {config.run.name} ({config.fingerprint[:12]}): {len(train_examples)} train, "
        f"{len(validation_examples)} validation examples."
    )

    token = os.environ.get("HF_TOKEN")
    if not args.no_push and not token:
        print("HF_TOKEN is not set. Add a write token (Kaggle: Add-ons > Secrets), or pass --no-push.")
        return 2

    # Imported here so --help and the checks above work without the train extra.
    from pitwall_sql.train import hf

    api = hub.client(token) if token and not args.no_push else None
    repo = hub.repo_id(api, config) if api else None
    resume = hub.prepare(api, repo, config, output / "resume") if api and repo else None
    if resume:
        print(f"Resuming from the checkpoint in {repo}.")

    dtype = hf.precision(config.training.precision)
    record_ = manifest.start(
        config,
        config_file=args.config.as_posix(),
        accelerator=hf.accelerator(),
        precision=dtype,
        data={
            "train_sha256": fingerprint(data_dir / "train.jsonl"),
            "validation_sha256": fingerprint(data_dir / "validation.jsonl"),
            "train_examples": len(train_examples),
            "validation_examples": len(validation_examples),
            "validation_loss_examples": min(
                len(validation_examples), config.evaluation.loss_examples or len(validation_examples)
            ),
        },
        hub_repo=repo,
    )
    print(f"Hardware: {record_.environment.accelerator}, {dtype}.")

    tokenizer = hf.load_tokenizer(config.model.id, config.model.revision)
    loss_examples = _sample(validation_examples, config.evaluation.loss_examples, config.run.seed)
    model, summary = hf.train(
        config,
        tokenizer,
        [record(e) for e in train_examples],
        [record(e) for e in loss_examples],
        output / "checkpoints",
        hub_repo=repo,
        hub_token=token,
        resume_from=resume,
    )
    record_.training = summary
    print(
        f"Trained {summary.steps} steps in {summary.runtime_s / 60:.1f} min; "
        f"validation loss {summary.eval_losses[-1].loss:.4f}."
        if summary.eval_losses
        else "Trained."
    )

    model_dir = output / "model"
    model.save_pretrained(model_dir)
    tokenizer.save_pretrained(model_dir)

    print(f"Generating SQL for {len(validation_examples)} validation questions...")
    replies = hf.generate(
        model,
        tokenizer,
        [e.question for e in validation_examples],
        batch_size=config.evaluation.batch_size,
        max_new_tokens=config.evaluation.max_new_tokens,
    )
    predictions = [
        evaluate.Prediction(id=e.id, output=reply, sql=prompt.extract_sql(reply))
        for e, reply in zip(validation_examples, replies, strict=True)
    ]
    write_jsonl(model_dir / "eval" / "validation-predictions.jsonl", [p.model_dump() for p in predictions])

    url = os.environ.get("DATABASE_URL")
    conn = execute.connect(url) if url else None
    try:
        report, outcomes = evaluate.score(validation_examples, predictions, split="validation", conn=conn)
    finally:
        if conn is not None:
            conn.close()
    write_jsonl(model_dir / "eval" / "validation-outcomes.jsonl", [o.model_dump() for o in outcomes])
    (model_dir / "eval" / "validation-report.json").write_text(
        json.dumps(report.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8"
    )
    record_.validation = report
    print(evaluate.summary(report))

    record_.finished_at = manifest.now()
    manifest.write(record_, model_dir / "manifest.json")
    (model_dir / "README.md").write_text(card.render(config, record_), encoding="utf-8")

    if api and repo:
        hub.publish(api, repo, config, model_dir)
        print(f"Uploaded to https://huggingface.co/{repo}")
    print(f"Adapter, card and results in {model_dir}")
    return 0


def _sample[T](items: list[T], size: int | None, seed: int) -> list[T]:
    """``size`` items picked with ``seed``, in their original order; all of them if size is None."""
    if size is None or size >= len(items):
        return items
    keep = set(random.Random(seed).sample(range(len(items)), size))  # noqa: S311 - not security
    return [item for index, item in enumerate(items) if index in keep]


if __name__ == "__main__":
    sys.exit(main())
