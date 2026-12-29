"""The GGUF packaging without torch: the card, the upload, the CLI and tool failures."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from pitwall_sql import gguf
from pitwall_sql.compare.config import SystemConfig

MANIFEST = gguf.Manifest(
    file=gguf.filename(),
    sha256="ab" * 32,
    size_bytes=1_020_000_000,
    quant="Q4_K_M",
    base_model="Qwen/Qwen2.5-Coder-1.5B-Instruct",
    base_revision="e3b2",
    adapter="me/pitwall-sql-qwen2.5-coder-1.5b-qlora",
    adapter_revision="0123456789abcdef",
    prompt_version="1",
    llama_cpp="b13805",
)


class FakeHub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def create_repo(self, repo: str, **kwargs: Any) -> None:
        self.calls.append(("create_repo", {"repo": repo, **kwargs}))

    def upload_folder(self, **kwargs: Any) -> None:
        self.calls.append(("upload_folder", kwargs))

    def whoami(self) -> dict[str, str]:
        return {"name": "me"}


def test_the_file_name_ends_with_the_quant_llama_server_looks_for() -> None:
    assert gguf.filename().endswith("-Q4_K_M.gguf")
    assert gguf.filename("Q8_0").endswith("-Q8_0.gguf")


def test_the_card_records_every_revision_and_how_to_run_it() -> None:
    card = gguf.card(MANIFEST, "me/pitwall-sql-qwen2.5-coder-1.5b-gguf")
    assert "llama-server -hf me/pitwall-sql-qwen2.5-coder-1.5b-gguf:Q4_K_M" in card
    for value in ("e3b2", "0123456789abcdef", "b13805", "ab" * 32, "1.02 GB", "cache_prompt", "OpenF1"):
        assert value in card


def test_publish_uploads_the_gguf_its_manifest_and_card(tmp_path: Path) -> None:
    hub = FakeHub()
    gguf.publish(hub, "me/repo", tmp_path, MANIFEST, private=True)
    assert hub.calls[0] == ("create_repo", {"repo": "me/repo", "private": True, "exist_ok": True})
    upload = hub.calls[1][1]
    assert upload["allow_patterns"] == [MANIFEST.file, gguf.MANIFEST, "README.md"]
    assert json.loads((tmp_path / gguf.MANIFEST).read_text())["sha256"] == MANIFEST.sha256
    assert "Pit Wall text-to-SQL" in (tmp_path / "README.md").read_text()


def test_sha256_reads_the_file(tmp_path: Path) -> None:
    path = tmp_path / "x.gguf"
    path.write_bytes(b"abc")
    assert gguf.sha256(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_a_failing_tool_shows_the_end_of_its_output() -> None:
    with pytest.raises(RuntimeError, match="boom"):
        gguf._run([sys.executable, "-c", "import sys; print('boom', file=sys.stderr); sys.exit(3)"])


def test_merge_needs_an_adapter() -> None:
    pytest.importorskip("torch")
    with pytest.raises(ValueError, match="no adapter"):
        gguf.merge(SystemConfig(name="b", label="b", kind="local", model="m"), Path("x"), None)


def test_the_cli_builds_the_configured_system(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: dict[str, Any] = {}

    def fake_build(system: SystemConfig, **kwargs: Any) -> tuple[Path, gguf.Manifest]:
        seen.update(system=system.name, **kwargs)
        return tmp_path / MANIFEST.file, MANIFEST

    monkeypatch.setattr(gguf, "build", fake_build)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    arguments = [
        "build",
        "--llama-cpp",
        "/llama",
        "--quantizer",
        "/q",
        "--llama-cpp-version",
        "b1",
        "--workdir",
        str(tmp_path),
    ]
    assert gguf.main(arguments) == 0
    assert seen["system"] == "finetuned"
    assert seen["llama_cpp_version"] == "b1"
    assert seen["token"] is None
    assert "1.02 GB" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        gguf.main([*arguments, "--system", "nope"])
