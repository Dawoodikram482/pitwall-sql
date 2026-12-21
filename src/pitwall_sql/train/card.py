"""The model card uploaded with the adapter, written from the run's manifest."""

from __future__ import annotations

from pitwall_sql.evaluate import Report
from pitwall_sql.train.config import TrainConfig
from pitwall_sql.train.manifest import Manifest


def render(config: TrainConfig, manifest: Manifest) -> str:
    """The README.md for the adapter's Hub repo."""
    training = manifest.training
    packages = manifest.environment.packages
    local = config.model.revision is None
    base = (
        f"`{config.model.id}`" if local else f"[{config.model.id}](https://huggingface.co/{config.model.id})"
    )
    method = "QLoRA" if config.quantization.load_in_4bit else "LoRA"
    sections = [
        _front_matter(config),
        f"# {config.run.name}",
        (
            f"A LoRA adapter for {base} that turns "
            "questions about Formula 1 into one read-only PostgreSQL query over the "
            f"[Pit Wall](https://github.com/Dawoodikram482/agent-avenger) database. Trained with {method} "
            f"({'4-bit NF4 base' if config.quantization.load_in_4bit else 'full-precision base'}, "
            f"rank {config.lora.r}) on the Pit Wall text-to-SQL dataset (PW-23)."
        ),
        "## Use",
        (
            "The adapter only works with the prompt it was trained on: a system message with the "
            f"instructions and the schema, then the question (prompt version {manifest.prompt_version}). "
            "`pitwall_sql.prompt.messages(question)` builds it. Run every generated query through "
            "`pitwall_sql.safety.check` and a read-only database role before executing it."
        ),
        _usage(config, manifest.hub_repo or "<this repo>"),
        "## Training",
        _table(
            [
                ("Base model", f"`{config.model.id}` at `{config.model.revision or 'local'}`"),
                ("Method", f"{method} (TRL SFT, loss on the SQL only)"),
                (
                    "LoRA",
                    f"r={config.lora.r}, alpha={config.lora.alpha}, dropout={config.lora.dropout}, "
                    f"{len(config.lora.target_modules)} projection types",
                ),
                (
                    "Examples",
                    f"{manifest.data.get('train_examples')} train, "
                    f"{manifest.data.get('validation_examples')} validation",
                ),
                ("Steps", f"{training.steps} ({training.epochs} epochs)" if training else "-"),
                ("Effective batch", str(config.training.effective_batch_size)),
                (
                    "Learning rate",
                    f"{config.training.learning_rate:g}, {config.training.scheduler}, "
                    f"{config.training.warmup_ratio:.0%} warmup",
                ),
                ("Max length", f"{config.training.max_length} tokens"),
                ("Hardware", f"{manifest.environment.accelerator}, {manifest.environment.precision}"),
                ("Runtime", f"{training.runtime_s / 60:.0f} min" if training else "-"),
                (
                    "Final train loss",
                    f"{training.train_loss:.4f}" if training and training.train_loss else "-",
                ),
                ("Validation loss", _eval_losses(manifest)),
            ]
        ),
        "## Validation results",
        _results(manifest.validation),
        "## Reproducibility",
        _table(
            [
                ("Code", f"pitwall-sql {packages.get('pitwall-sql', '?')}, commit `{manifest.commit}`"),
                (
                    "Configuration",
                    f"`{manifest.config_file}`, fingerprint `{manifest.config_fingerprint[:16]}`",
                ),
                (
                    "Data",
                    f"train `{str(manifest.data.get('train_sha256'))[:16]}`, "
                    f"validation `{str(manifest.data.get('validation_sha256'))[:16]}`",
                ),
                ("Libraries", ", ".join(f"{k} {v}" for k, v in packages.items() if k != "pitwall-sql")),
                ("Seed", str(config.run.seed)),
            ]
        ),
        (
            "`manifest.json` in this repo records the full configuration and environment; "
            "`eval/` holds the validation predictions and scores."
        ),
        "## Limitations",
        (
            "- Knows one database: the Pit Wall schema (OpenF1 data), PostgreSQL dialect.\n"
            "- Trained on template questions about the seasons in the dataset; phrasings far from the templates "
            "and question types the templates do not cover are less reliable.\n"
            "- The test split (four held-out races, three held-out templates) is kept for the comparison "
            "with the prompted baseline (PW-25) and is not reported here."
        ),
    ]
    return "\n\n".join(sections) + "\n"


def _front_matter(config: TrainConfig) -> str:
    return "\n".join(
        [
            "---",
            f"base_model: {config.model.id}",
            "library_name: peft",
            "license: apache-2.0",
            "language:",
            "- en",
            "pipeline_tag: text-generation",
            "tags:",
            "- text-to-sql",
            "- formula-1",
            "- qlora",
            "- lora",
            "- trl",
            "- sft",
            "---",
        ]
    )


def _usage(config: TrainConfig, repo: str) -> str:
    return (
        "```python\n"
        "from peft import PeftModel\n"
        "from transformers import AutoModelForCausalLM, AutoTokenizer\n"
        "from pitwall_sql.prompt import extract_sql, messages\n\n"
        f'base = AutoModelForCausalLM.from_pretrained("{config.model.id}", device_map="auto")\n'
        f'model = PeftModel.from_pretrained(base, "{repo}")\n'
        f'tokenizer = AutoTokenizer.from_pretrained("{repo}")\n\n'
        'chat = messages("Who won the 2026 Monaco Grand Prix?")\n'
        'inputs = tokenizer.apply_chat_template(chat, add_generation_prompt=True, return_tensors="pt")\n'
        "output = model.generate(inputs.to(model.device), max_new_tokens=320, do_sample=False)\n"
        "print(extract_sql(tokenizer.decode(output[0, inputs.shape[1]:], skip_special_tokens=True)))\n"
        "```"
    )


def _eval_losses(manifest: Manifest) -> str:
    if not manifest.training or not manifest.training.eval_losses:
        return "-"
    losses = manifest.training.eval_losses
    best = manifest.training.best_step
    return f"{losses[0].loss:.4f} at step {losses[0].step} to {losses[-1].loss:.4f} at step {losses[-1].step} (best at {best})"


def _results(report: Report | None) -> str:
    if report is None:
        return "Not evaluated."
    rows = [
        ("Questions", str(report.count)),
        ("Valid, safe SQL", f"{report.valid:.1%}"),
        ("Exact match", f"{report.exact_match:.1%}"),
        (
            "Execution accuracy",
            f"{report.execution_accuracy:.1%}" if report.execution_accuracy is not None else "not measured",
        ),
    ]
    text = _table(rows)
    if report.execution_accuracy is not None:
        by_category = [
            (name, f"{g.execution_accuracy:.1%} of {g.count}") for name, g in report.by_category.items()
        ]
        text += "\n\nExecution accuracy by category:\n\n" + _table(
            by_category, header=("Category", "Accuracy")
        )
    return text


def _table(rows: list[tuple[str, str]], header: tuple[str, str] = ("", "")) -> str:
    lines = [f"| {header[0]} | {header[1]} |", "| --- | --- |"]
    lines += [f"| {key} | {value} |" for key, value in rows]
    return "\n".join(lines)
