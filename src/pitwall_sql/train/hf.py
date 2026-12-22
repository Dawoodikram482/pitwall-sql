"""The GPU side of a run: load the base model, train the adapter, generate SQL.

This is the only module that imports torch, Transformers, PEFT and TRL (the ``train``
extra). It is exercised end to end on CPU by the smoke test, with a tiny model built on
the spot, and for real on a GPU by the Kaggle notebook.
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, cast

import torch
from datasets import Dataset
from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    PreTrainedModel,
    PreTrainedTokenizerBase,
    set_seed,
)
from trl import SFTConfig, SFTTrainer

from pitwall_sql import prompt
from pitwall_sql.train.config import TrainConfig
from pitwall_sql.train.manifest import EvalLoss, TrainingSummary

type Precision = Literal["bf16", "fp16", "fp32"]

_DTYPES: dict[Precision, torch.dtype] = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}


def accelerator() -> str:
    """The device a run will use, for the manifest: a GPU's name, or "cpu"."""
    if torch.cuda.is_available():
        name = torch.cuda.get_device_name(0)
        return f"{name} (CUDA {torch.version.cuda}, {torch.cuda.device_count()} visible)"
    return "cpu"


def ampere_or_newer() -> bool:
    """True on GPUs with compute capability 8.0 or higher (A100, L4, RTX 30xx), which run bf16 natively.

    ``torch.cuda.is_bf16_supported()`` is not enough: it also answers True on a T4 (7.5),
    where bf16 is only emulated and some kernels refuse it outright.
    """
    return bool(torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 8)


def precision(requested: str) -> Precision:
    """Resolve "auto": bf16 on Ampere and newer, fp16 on older GPUs (T4), fp32 on CPU."""
    if requested != "auto":
        if requested in ("bf16", "fp16") and not torch.cuda.is_available():
            raise ValueError(f"precision {requested} needs a GPU; use auto or fp32 on CPU")
        if requested == "bf16" and not ampere_or_newer():
            raise ValueError(
                "precision bf16 needs a GPU with compute capability 8.0 or higher; use auto or fp16"
            )
        return cast(Precision, requested)
    if not torch.cuda.is_available():
        return "fp32"
    return "bf16" if ampere_or_newer() else "fp16"


def adapt_kernels() -> None:
    """Make TRL's fused LM head work on GPUs older than Ampere (the T4).

    TRL computes the loss without materialising the full logits, multiplying 16-bit tiles
    into an fp32 accumulator with ``torch.addmm(..., out_dtype=torch.float32)``. PyTorch only
    supports that on compute capability 8.0 and higher. TRL already has a fallback that
    upcasts the tiles to fp32 first (the same result, a little slower); this switches it on
    where the fast path is not supported. ``_MM_OUT_DTYPE`` is private, so a TRL release that
    removes it stops the run here instead of failing in the middle of training.
    """
    if not torch.cuda.is_available() or ampere_or_newer():
        return
    from trl.kernels import chunked_logprob  # only needed on pre-Ampere GPUs

    if not hasattr(chunked_logprob, "_MM_OUT_DTYPE"):
        raise RuntimeError(
            "trl.kernels.chunked_logprob no longer has _MM_OUT_DTYPE: check adapt_kernels in "
            "pitwall_sql.train.hf against this TRL version before training on a pre-Ampere GPU"
        )
    chunked_logprob._MM_OUT_DTYPE = False  # see the docstring


def load_tokenizer(source: str, revision: str | None = None) -> PreTrainedTokenizerBase:
    """The base model's tokenizer, padding on the left so batched generation lines up."""
    tokenizer = AutoTokenizer.from_pretrained(source, revision=revision)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "left"
    return tokenizer


def load_base(config: TrainConfig, dtype: Precision) -> PreTrainedModel:
    """The frozen base model: 4-bit NF4 for QLoRA on a GPU, full precision otherwise."""
    quantization = None
    if config.quantization.load_in_4bit:
        if not torch.cuda.is_available():
            raise RuntimeError("4-bit loading needs a CUDA GPU; the smoke config turns it off for CPU")
        quantization = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type=config.quantization.quant_type,
            bnb_4bit_use_double_quant=config.quantization.double_quant,
            bnb_4bit_compute_dtype=_DTYPES[dtype],
        )
    # Quantised: the 4-bit weights compute in ``dtype``. Not quantised: bf16 weights train
    # as they are, but fp16 mixed precision needs fp32 weights for its loss scaling.
    weights = _DTYPES[dtype] if quantization is not None or dtype == "bf16" else torch.float32
    model = AutoModelForCausalLM.from_pretrained(
        config.model.id,
        revision=config.model.revision,
        dtype=weights,
        quantization_config=quantization,
        device_map={"": 0} if torch.cuda.is_available() else None,
    )
    model.config.use_cache = False
    return model


def with_adapter(config: TrainConfig, model: PreTrainedModel) -> PeftModel:
    """Freeze the base and add the LoRA adapter, the only weights that train."""
    if config.quantization.load_in_4bit:
        model = prepare_model_for_kbit_training(
            model, use_gradient_checkpointing=config.training.gradient_checkpointing
        )
    lora = LoraConfig(
        r=config.lora.r,
        lora_alpha=config.lora.alpha,
        lora_dropout=config.lora.dropout,
        target_modules=list(config.lora.target_modules),
        bias="none",
        task_type="CAUSAL_LM",
        revision=config.model.revision,
    )
    return get_peft_model(model, lora)


def trainer_arguments(
    config: TrainConfig, output_dir: Path, dtype: Precision, *, hub_repo: str | None, hub_token: str | None
) -> SFTConfig:
    """The TRL configuration for a run: loss on the SQL only, checkpoints pushed as they are saved."""
    training = config.training
    return SFTConfig(
        output_dir=str(output_dir),
        seed=config.run.seed,
        data_seed=config.run.seed,
        num_train_epochs=training.epochs,
        max_steps=training.max_steps,
        per_device_train_batch_size=training.batch_size,
        per_device_eval_batch_size=training.batch_size,
        gradient_accumulation_steps=training.gradient_accumulation,
        learning_rate=training.learning_rate,
        lr_scheduler_type=training.scheduler,
        warmup_steps=training.warmup_ratio,
        weight_decay=training.weight_decay,
        max_grad_norm=training.max_grad_norm,
        optim=training.optimizer if torch.cuda.is_available() else "adamw_torch",
        bf16=dtype == "bf16",
        fp16=dtype == "fp16",
        use_cpu=not torch.cuda.is_available(),
        activation_checkpointing=training.gradient_checkpointing,
        activation_checkpointing_kwargs={"use_reentrant": False} if training.gradient_checkpointing else None,
        max_length=training.max_length,
        packing=False,
        completion_only_loss=True,
        eval_strategy="steps",
        eval_steps=training.eval_steps,
        save_strategy="steps",
        save_steps=training.eval_steps,
        save_total_limit=1,
        logging_steps=training.logging_steps,
        logging_first_step=True,
        report_to="none",
        push_to_hub=hub_repo is not None,
        hub_model_id=hub_repo,
        hub_strategy="checkpoint",
        hub_private_repo=config.hub.private,
        hub_token=hub_token,
        dataloader_num_workers=0,
    )


class TooLongError(ValueError):
    """An example does not fit in max_length, so its SQL would be cut off or dropped."""


def longest(tokenizer: PreTrainedTokenizerBase, records: Sequence[dict[str, Any]]) -> int:
    """Tokens in the longest prompt-plus-completion, as the trainer will see it."""
    lengths = (
        len(tokenizer.apply_chat_template(r["prompt"] + r["completion"], tokenize=True, return_dict=False))
        for r in records
    )
    return max(lengths, default=0)


def train(
    config: TrainConfig,
    tokenizer: PreTrainedTokenizerBase,
    train_records: list[dict[str, Any]],
    validation_records: list[dict[str, Any]],
    output_dir: Path,
    *,
    hub_repo: str | None = None,
    hub_token: str | None = None,
    resume_from: Path | None = None,
) -> tuple[PeftModel, TrainingSummary]:
    """Train the adapter and return it with a summary of the run."""
    tokens = longest(tokenizer, [*train_records, *validation_records])
    if tokens > config.training.max_length:
        raise TooLongError(
            f"the longest example has {tokens} tokens but max_length is {config.training.max_length}; "
            "raise max_length, or the trainer would cut off its SQL"
        )
    dtype = precision(config.training.precision)
    adapt_kernels()
    set_seed(config.run.seed)
    model = with_adapter(config, load_base(config, dtype))
    trainer = SFTTrainer(
        model=model,
        args=trainer_arguments(config, output_dir, dtype, hub_repo=hub_repo, hub_token=hub_token),
        train_dataset=Dataset.from_list(train_records),
        eval_dataset=Dataset.from_list(validation_records),
        processing_class=tokenizer,
    )
    resumed = _step_of(resume_from) if resume_from else None
    started = time.monotonic()
    result = trainer.train(resume_from_checkpoint=str(resume_from) if resume_from else None)
    runtime = time.monotonic() - started
    history = trainer.state.log_history
    evals = [EvalLoss(step=int(e["step"]), loss=float(e["eval_loss"])) for e in history if "eval_loss" in e]
    final_eval = trainer.evaluate()
    if not evals or evals[-1].step != trainer.state.global_step:
        evals.append(EvalLoss(step=trainer.state.global_step, loss=float(final_eval["eval_loss"])))
    best = min(evals, key=lambda e: e.loss) if evals else None
    summary = TrainingSummary(
        steps=trainer.state.global_step,
        epochs=round(float(trainer.state.epoch or 0), 3),
        train_loss=float(result.training_loss) if result.training_loss is not None else None,
        best_eval_loss=best.loss if best else None,
        best_step=best.step if best else None,
        eval_losses=evals,
        runtime_s=round(runtime, 1),
        longest_example_tokens=tokens,
        resumed_from_step=resumed,
    )
    peft_model: PeftModel = trainer.model
    return peft_model, summary


def generate(
    model: PreTrainedModel | PeftModel,
    tokenizer: PreTrainedTokenizerBase,
    questions: Sequence[str],
    *,
    batch_size: int,
    max_new_tokens: int,
) -> list[str]:
    """The model's reply to each question, greedily decoded (deterministic)."""
    model.eval()
    model.config.use_cache = True
    device = next(model.parameters()).device
    replies: list[str] = []
    for start in range(0, len(questions), batch_size):
        batch = questions[start : start + batch_size]
        texts = [
            tokenizer.apply_chat_template(prompt.messages(q), tokenize=False, add_generation_prompt=True)
            for q in batch
        ]
        inputs = tokenizer(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(device)
        with torch.inference_mode():
            output = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id,
            )
        new_tokens = output[:, inputs["input_ids"].shape[1] :]
        replies.extend(tokenizer.batch_decode(new_tokens, skip_special_tokens=True))
    return replies


def _step_of(checkpoint: Path) -> int | None:
    state = checkpoint / "trainer_state.json"
    if not state.exists():
        return None
    return int(json.loads(state.read_text(encoding="utf-8")).get("global_step", 0))
