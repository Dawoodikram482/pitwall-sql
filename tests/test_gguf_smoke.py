"""The served path on CPU: a tiny model and adapter merged, converted, quantized and run in
llama-server, then asked through the backend chain twice to see the prompt cache work.

Needs the train extra and a llama.cpp build: set ``LLAMA_CPP_DIR`` to a checkout with
``build/bin/llama-server`` and ``build/bin/llama-quantize`` in it (skipped otherwise).
"""

from __future__ import annotations

import os
import socket
import subprocess
import textwrap
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from pitwall_sql import gguf, prompt
from pitwall_sql.adapters.database import ReadOnlyDatabase
from pitwall_sql.adapters.writers import ChatWriter
from pitwall_sql.compare.config import SystemConfig
from pitwall_sql.dataset.files import Example
from pitwall_sql.services.ask import AskService
from tests.ask.test_service import GOOD, FakeWriter
from tests.compare.helpers import row
from tests.train import tiny

pytestmark = pytest.mark.train
LLAMA_CPP = Path(os.environ.get("LLAMA_CPP_DIR", "/nonexistent"))
SERVER = LLAMA_CPP / "build" / "bin" / "llama-server"
QUANTIZER = LLAMA_CPP / "build" / "bin" / "llama-quantize"

if not SERVER.exists() or not QUANTIZER.exists():
    pytest.skip("set LLAMA_CPP_DIR to a llama.cpp build to run this test", allow_module_level=True)


def converter(folder: Path) -> Path:
    """llama.cpp's converter, taught that the tiny BPE tokenizer splits text like Qwen2's.

    The real converter recognises a tokenizer by hashing how it encodes a test string; a
    tokenizer trained in the test is new to it. The real model's tokenizer is Qwen2's own.
    """
    folder.mkdir()
    (folder / "convert_hf_to_gguf.py").write_text(
        textwrap.dedent(
            f"""
            import runpy, sys
            sys.path.insert(0, {str(LLAMA_CPP)!r})
            from conversion.base import TextModel
            TextModel.get_vocab_base_pre = lambda self, tokenizer: "qwen2"
            sys.argv[0] = {str(LLAMA_CPP / "convert_hf_to_gguf.py")!r}
            runpy.run_path(sys.argv[0], run_name="__main__")
            """
        ),
        encoding="utf-8",
    )
    return folder


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, gguf.Manifest]:
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM

    root = tmp_path_factory.mktemp("gguf")
    examples = [Example.model_validate(row(n)) for n in range(6)]
    model = tiny.build_bpe(root / "tiny", examples)
    lora = LoraConfig(r=2, lora_alpha=4, target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM")
    get_peft_model(AutoModelForCausalLM.from_pretrained(model), lora).save_pretrained(root / "adapter")
    system = SystemConfig(
        name="finetuned", label="tiny", kind="local", model=str(model), adapter=str(root / "adapter")
    )
    return gguf.build(
        system,
        llama_cpp=converter(root / "llama"),
        quantizer=QUANTIZER,
        llama_cpp_version="test",
        workdir=root / "work",
        token=None,
    )


@pytest.fixture(scope="module")
def server(built: tuple[Path, gguf.Manifest]) -> Iterator[str]:
    path, _ = built
    port = free_port()
    process = subprocess.Popen(  # noqa: S603
        [
            str(SERVER),
            "-m",
            str(path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "-c",
            "4096",
            "-np",
            "1",
            "--jinja",
            "-t",
            "2",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                if httpx.get(f"{url}/health", timeout=1).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            time.sleep(0.5)
        else:
            pytest.fail("llama-server did not start")
        yield f"{url}/v1"
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_the_gguf_is_quantized_and_described(built: tuple[Path, gguf.Manifest]) -> None:
    path, manifest = built
    assert path.name == gguf.filename() == manifest.file
    assert manifest.quant == "Q4_K_M"
    assert manifest.adapter_revision == "local"
    assert manifest.prompt_version == prompt.PROMPT_VERSION
    assert manifest.sha256 == gguf.sha256(path)
    assert manifest.size_bytes == path.stat().st_size
    assert not (path.parent.parent / "model-f16.gguf").exists()


def test_the_second_question_reuses_the_cached_system_prompt(server: str) -> None:
    writer = ChatWriter(
        "finetuned",
        base_url=server,
        model="pitwall-sql",
        max_tokens=16,
        timeout_s=60,
        options={"cache_prompt": True},
    )
    first = writer.write("Who won the 2025 Monaco Grand Prix?")
    second = writer.write("Who was fastest in Monza 2024?")
    writer.close()
    assert first.input_tokens > 500  # the schema is in the prompt
    assert second.cached_tokens is not None
    assert second.cached_tokens > 0.9 * first.input_tokens  # only the new question was read


def test_the_chain_falls_back_when_the_local_model_writes_nonsense(server: str, loaded: str) -> None:
    """A random tiny model cannot write SQL, so Groq's stand-in answers: the chain end to end."""
    local = ChatWriter("finetuned", base_url=server, model="pitwall-sql", max_tokens=16, timeout_s=60)
    database = ReadOnlyDatabase(loaded, timeout_ms=2000, max_rows=5, require_read_only_login=False)
    answer = AskService([local, FakeWriter("groq", GOOD)], database).ask("Which lap came first?")
    local.close()
    assert answer.backend == "groq"
    assert answer.rows == [[1]]
    assert answer.attempts[0].backend == "finetuned"
    assert answer.attempts[0].outcome != "answered"
