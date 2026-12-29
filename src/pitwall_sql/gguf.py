"""Package the fine-tuned model for llama.cpp: merge, convert to GGUF, quantize, publish.

``ask_sql`` runs the model on a CPU in ``llama-server``, which reads one GGUF file. This
turns the base model plus the QLoRA adapter (PW-24) into that file:

1. **merge**: load the base in fp16 on the CPU and fold the adapter into its weights
   (``merge_and_unload``), so the model is one set of weights with no PEFT at run time;
2. **convert**: llama.cpp's ``convert_hf_to_gguf.py`` writes an f16 GGUF, with the
   tokenizer and the chat template inside it;
3. **quantize**: ``llama-quantize`` cuts it to 4 bits (``Q4_K_M``, about 1 GB, the usual
   balance of size and quality for a model this small);
4. **publish**: the GGUF goes to its own Hub repo with a card that records every
   revision, the prompt version, the llama.cpp version and the file's SHA-256.

The quantized model is not the one PW-25 measured (that was 4-bit NF4 on a GPU), so its
accuracy is measured again, with the ``finetuned-gguf`` comparison system, on the CPU it
will serve from. Run it on a CPU Kaggle notebook (``notebooks/kaggle-gguf.ipynb``) or any
machine with 8 GB of free memory: ``python -m pitwall_sql.gguf build --help``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pitwall_sql import prompt
from pitwall_sql.compare.config import SystemConfig
from pitwall_sql.compare.config import load as load_comparison

QUANT = "Q4_K_M"
REPO = "pitwall-sql-qwen2.5-coder-1.5b-gguf"
MANIFEST = "gguf.json"


@dataclass(frozen=True)
class Manifest:
    """What the GGUF file is made of, recorded next to it on the Hub."""

    file: str
    sha256: str
    size_bytes: int
    quant: str
    base_model: str
    base_revision: str
    adapter: str
    adapter_revision: str
    prompt_version: str
    llama_cpp: str


def filename(quant: str = QUANT) -> str:
    """The GGUF's name; llama-server's ``-hf repo:Q4_K_M`` finds a file by this suffix."""
    return f"pitwall-sql-qwen2.5-coder-1.5b-{quant}.gguf"


def merge(system: SystemConfig, output: Path, token: str | None) -> tuple[str, str, str]:
    """Fold the adapter into an fp16 base and save it to ``output``; returns the revisions.

    Returns:
        ``(base_revision, adapter, adapter_revision)``.
    """
    import torch
    from huggingface_hub import HfApi
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if not system.adapter:
        raise ValueError(f"system {system.name} has no adapter to merge")
    local = Path(system.model).is_dir()
    api = HfApi(token=token)
    base_revision = "local" if local else system.revision or api.model_info(system.model).sha or "unknown"
    revision = None if local else base_revision
    if Path(system.adapter).is_dir():
        adapter, adapter_revision = system.adapter, "local"
    else:
        adapter = system.adapter if "/" in system.adapter else f"{api.whoami()['name']}/{system.adapter}"
        adapter_revision = system.adapter_revision or api.model_info(adapter).sha or "unknown"
    model = AutoModelForCausalLM.from_pretrained(
        system.model, revision=revision, dtype=torch.float16, token=token
    )
    model = PeftModel.from_pretrained(
        model, adapter, revision=None if adapter_revision == "local" else adapter_revision, token=token
    )
    merged = model.merge_and_unload()
    merged.save_pretrained(output, safe_serialization=True)
    AutoTokenizer.from_pretrained(system.model, revision=revision, token=token).save_pretrained(output)
    return base_revision, adapter, adapter_revision


def convert(llama_cpp: Path, merged: Path, output: Path) -> Path:
    """An f16 GGUF of the merged model, written by llama.cpp's converter."""
    script = llama_cpp / "convert_hf_to_gguf.py"
    command = [sys.executable, str(script), str(merged), "--outtype", "f16", "--outfile", str(output)]
    _run(command)
    return output


def quantize(quantizer: Path, source: Path, output: Path, quant: str = QUANT) -> Path:
    """``source`` cut to ``quant`` by ``llama-quantize``."""
    _run([str(quantizer), str(source), str(output), quant])
    return output


def sha256(path: Path) -> str:
    """The file's SHA-256, read in chunks (the file is about a gigabyte)."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def card(manifest: Manifest, repo: str) -> str:
    """The README of the GGUF repo."""
    return f"""---
base_model: {manifest.base_model}
license: apache-2.0
tags: [text-to-sql, gguf, llama.cpp, formula-1, pit-wall]
---

# Pit Wall text-to-SQL, 1.5B, GGUF ({manifest.quant})

The fine-tuned model behind Pit Wall's `ask_sql` tool, packaged for
[llama.cpp](https://github.com/ggml-org/llama.cpp): `{manifest.base_model}` with the QLoRA
adapter `{manifest.adapter}` merged into it, then quantized to {manifest.quant}.

```bash
llama-server -hf {repo}:{manifest.quant} --jinja -c 4096 -np 1
```

It only works with the prompt it was trained on (version {manifest.prompt_version}): the
system message from `pitwall_sql.prompt`, then the question. Send `cache_prompt: true`, so
the server keeps the long system message and reads only the question each time.

| | |
| --- | --- |
| File | `{manifest.file}` ({manifest.size_bytes / 1e9:.2f} GB) |
| SHA-256 | `{manifest.sha256}` |
| Base model | `{manifest.base_model}` at `{manifest.base_revision}` |
| Adapter | `{manifest.adapter}` at `{manifest.adapter_revision}` |
| Prompt version | {manifest.prompt_version} |
| llama.cpp | {manifest.llama_cpp} |

Quantizing changes the weights, so the accuracy measured on a GPU (see the adapter's card)
does not carry over by itself; the `finetuned-gguf` system in Pit Wall's comparison
measures this file. Built on [OpenF1](https://openf1.org) data, for non-commercial use.
An unofficial project, not associated with Formula 1 or the FIA.
"""


def publish(api: Any, repo: str, folder: Path, manifest: Manifest, *, private: bool) -> None:  # noqa: ANN401
    """Upload the GGUF, its manifest and its card to ``repo``."""
    (folder / MANIFEST).write_text(json.dumps(asdict(manifest), indent=2) + "\n", encoding="utf-8")
    (folder / "README.md").write_text(card(manifest, repo), encoding="utf-8")
    api.create_repo(repo, private=private, exist_ok=True)
    api.upload_folder(
        repo_id=repo,
        folder_path=str(folder),
        allow_patterns=[manifest.file, MANIFEST, "README.md"],
        commit_message=f"{manifest.quant} GGUF of {manifest.adapter} at {manifest.adapter_revision[:12]}",
    )


def build(
    system: SystemConfig,
    *,
    llama_cpp: Path,
    quantizer: Path,
    llama_cpp_version: str,
    workdir: Path,
    token: str | None,
    quant: str = QUANT,
) -> tuple[Path, Manifest]:
    """Merge, convert and quantize; returns the GGUF and its manifest (nothing uploaded)."""
    workdir.mkdir(parents=True, exist_ok=True)
    base_revision, adapter, adapter_revision = merge(system, workdir / "merged", token)
    f16 = convert(llama_cpp, workdir / "merged", workdir / "model-f16.gguf")
    out = workdir / "out"
    out.mkdir(exist_ok=True)
    gguf = quantize(quantizer, f16, out / filename(quant), quant)
    f16.unlink()
    manifest = Manifest(
        file=gguf.name,
        sha256=sha256(gguf),
        size_bytes=gguf.stat().st_size,
        quant=quant,
        base_model=system.model,
        base_revision=base_revision,
        adapter=adapter,
        adapter_revision=adapter_revision,
        prompt_version=prompt.PROMPT_VERSION,
        llama_cpp=llama_cpp_version,
    )
    return gguf, manifest


def _run(command: Sequence[str]) -> None:
    result = subprocess.run(command, check=False, capture_output=True, text=True)  # noqa: S603 - our own tools
    if result.returncode != 0:
        tail = "\n".join((result.stderr or result.stdout).strip().splitlines()[-15:])
        raise RuntimeError(
            f"{Path(command[1] if command[0] == sys.executable else command[0]).name} failed:\n{tail}"
        )


def main(argv: list[str] | None = None) -> int:
    """``python -m pitwall_sql.gguf build``: make the GGUF and (with --publish) upload it."""
    parser = argparse.ArgumentParser(prog="python -m pitwall_sql.gguf", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("build", help="Merge, convert, quantize and optionally publish")
    make.add_argument("--config", type=Path, default=Path("configs/compare.toml"))
    make.add_argument("--system", default="finetuned", help="The comparison system to package")
    make.add_argument(
        "--llama-cpp", type=Path, required=True, help="A llama.cpp checkout (for the converter)"
    )
    make.add_argument("--quantizer", type=Path, required=True, help="The llama-quantize binary")
    make.add_argument("--llama-cpp-version", required=True, help="Its release tag, e.g. b13805")
    make.add_argument("--workdir", type=Path, default=Path("gguf-build"))
    make.add_argument("--quant", default=QUANT)
    make.add_argument("--publish", action="store_true", help="Upload to the Hub (HF_TOKEN)")
    make.add_argument("--repo", default=REPO, help="Repo name in your account, or owner/name")
    make.add_argument("--public", action="store_true", help="Make the repo public (default private)")
    args = parser.parse_args(argv)

    config = load_comparison(args.config)
    system = next((s for s in config.systems if s.name == args.system), None)
    if system is None:
        parser.error(f"no system {args.system!r} in {args.config}")
    token = os.environ.get("HF_TOKEN") or None
    gguf, manifest = build(
        system,
        llama_cpp=args.llama_cpp,
        quantizer=args.quantizer,
        llama_cpp_version=args.llama_cpp_version,
        workdir=args.workdir,
        token=token,
        quant=args.quant,
    )
    print(f"{gguf} ({manifest.size_bytes / 1e9:.2f} GB, sha256 {manifest.sha256})")
    if args.publish:
        from huggingface_hub import HfApi

        api = HfApi(token=token)
        repo = args.repo if "/" in args.repo else f"{api.whoami()['name']}/{args.repo}"
        publish(api, repo, gguf.parent, manifest, private=not args.public)
        print(f"Published to https://huggingface.co/{repo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
