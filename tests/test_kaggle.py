"""The Kaggle notebook and its requirements file stay in step with the code."""

import ast
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "kaggle-train.ipynb"


def _code() -> list[str]:
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]


def test_the_notebook_is_valid_and_saved_without_outputs() -> None:
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))

    assert notebook["nbformat"] == 4
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))
            assert cell["outputs"] == []
            assert cell["execution_count"] is None


def test_the_notebook_runs_the_current_release_and_an_existing_configuration() -> None:
    settings = _code()[0]
    values: dict[str, str] = {
        node.targets[0].id: str(node.value.value)
        for node in ast.parse(settings).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant)
    }
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

    assert values["REF"] == f"v{version}"
    assert (ROOT / values["CONFIG"]).is_file()
    assert not values["WORKDIR"].startswith("/kaggle/working")


def test_the_notebook_never_puts_a_token_in_a_url_or_the_output() -> None:
    code = "\n".join(_code())

    assert "@github.com" not in code
    assert "print(github_token" not in code
    assert "print(env" not in code
    assert 'secret("HF_TOKEN")' in code


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv")
def test_the_kaggle_requirements_match_the_lockfile() -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(ROOT / "tools" / "kaggle_requirements.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    pins = (ROOT / "requirements" / "kaggle.txt").read_text(encoding="utf-8")
    for pinned in ("transformers==", "peft==", "trl==", "bitsandbytes=="):
        assert pinned in pins
    for left_out in ("\ntorch==", "nvidia-", "triton"):
        assert left_out not in pins
