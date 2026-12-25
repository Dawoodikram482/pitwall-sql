"""A local Hugging Face model on a GPU, with or without the fine-tuned adapter.

Needs the train extra (torch, Transformers, PEFT, bitsandbytes), like the trainer. On a
GPU it loads Hub models; the CPU smoke test (``poe smoke``) runs it on a tiny local model
and adapter, without 4-bit.

The base is loaded the way the adapter was trained and evaluated: 4-bit NF4 weights that
compute in fp16 on a T4 (bf16 on newer GPUs). Every system on the GPU is loaded the same
way, so the comparison measures the weights and the prompt, not the number format.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from huggingface_hub import HfApi
from peft import PeftModel
from transformers import AutoModelForCausalLM, BitsAndBytesConfig

from pitwall_sql import prompt
from pitwall_sql.compare.config import SystemConfig
from pitwall_sql.train import hf

_DTYPES = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}


@dataclass(frozen=True)
class Loaded:
    """A model ready to answer, and exactly which weights it is."""

    model: Any
    tokenizer: Any
    revision: str
    adapter: str | None
    adapter_revision: str | None
    hardware: str


def _local(source: str) -> bool:
    return source.startswith((".", "/")) or Path(source).is_dir()


def load(system: SystemConfig, token: str | None) -> Loaded:
    """Load the system's base model (and adapter), resolving every revision to a commit.

    A local folder (a test model) has no commit and is recorded as ``local``.
    """
    api = HfApi(token=token)
    revision = (
        "local" if _local(system.model) else system.revision or api.model_info(system.model).sha or "unknown"
    )
    dtype = hf.precision("auto")
    if system.load_in_4bit and not torch.cuda.is_available():
        raise RuntimeError("4-bit loading needs a CUDA GPU; set load_in_4bit = false to run on a CPU")
    quantization = (
        BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=_DTYPES[dtype],
        )
        if system.load_in_4bit
        else None
    )
    model = AutoModelForCausalLM.from_pretrained(
        system.model,
        revision=None if revision == "local" else revision,
        dtype=_DTYPES[dtype],
        quantization_config=quantization,
        device_map={"": 0} if torch.cuda.is_available() else None,
        token=token,
    )
    tokenizer = hf.load_tokenizer(system.model, None if revision == "local" else revision)
    adapter = adapter_revision = None
    if system.adapter and _local(system.adapter):
        adapter, adapter_revision = system.adapter, "local"
        model = PeftModel.from_pretrained(model, adapter)
    elif system.adapter:
        adapter = system.adapter if "/" in system.adapter else f"{api.whoami()['name']}/{system.adapter}"
        adapter_revision = system.adapter_revision or api.model_info(adapter).sha or "unknown"
        model = PeftModel.from_pretrained(model, adapter, revision=adapter_revision, token=token)
    model.eval()
    model.config.use_cache = True
    return Loaded(model, tokenizer, revision, adapter, adapter_revision, f"{hf.accelerator()}, {dtype}")


def generate(
    loaded: Loaded,
    questions: Sequence[str],
    examples: Sequence[tuple[str, str]],
    *,
    max_new_tokens: int,
    clock: Callable[[], float] = time.perf_counter,
) -> tuple[list[str], float]:
    """Greedy replies to ``questions`` in one batch, and the seconds it took."""
    tokenizer = loaded.tokenizer
    texts = [
        tokenizer.apply_chat_template(
            prompt.messages(q, examples), tokenize=False, add_generation_prompt=True
        )
        for q in questions
    ]
    device = next(loaded.model.parameters()).device
    inputs = tokenizer(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(device)
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    started = clock()
    with torch.inference_mode():
        output = loaded.model.generate(
            **inputs, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tokenizer.pad_token_id
        )
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    elapsed = clock() - started
    new_tokens = output[:, inputs["input_ids"].shape[1] :]
    return tokenizer.batch_decode(new_tokens, skip_special_tokens=True), elapsed
