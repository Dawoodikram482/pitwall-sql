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
NOTEBOOKS = [ROOT / "notebooks" / "kaggle-train.ipynb", ROOT / "notebooks" / "kaggle-compare.ipynb"]
NOTEBOOK = NOTEBOOKS[0]
each_notebook = pytest.mark.parametrize("notebook_path", NOTEBOOKS, ids=lambda p: p.stem)


def _code(path: Path = NOTEBOOK) -> list[str]:
    notebook = json.loads(path.read_text(encoding="utf-8"))
    return ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]


@each_notebook
def test_the_notebook_is_valid_and_saved_without_outputs(notebook_path: Path) -> None:
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))

    assert notebook["nbformat"] == 4
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))
            assert cell["outputs"] == []
            assert cell["execution_count"] is None


@each_notebook
def test_the_notebook_runs_the_current_release_and_an_existing_configuration(notebook_path: Path) -> None:
    settings = _code(notebook_path)[0]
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


@each_notebook
def test_the_notebook_never_puts_a_token_in_a_url_or_the_output(notebook_path: Path) -> None:
    code = "\n".join(_code(notebook_path))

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


def test_the_comparison_notebook_runs_systems_that_exist_and_need_the_gpu() -> None:
    from pitwall_sql.compare.config import load

    settings = _code(NOTEBOOKS[1])[0]
    namespace: dict[str, object] = {}
    exec(settings, namespace)  # noqa: S102 - the notebook's own constants
    config = load(ROOT / str(namespace["CONFIG"]))
    systems = namespace["SYSTEMS"]

    assert isinstance(systems, list)
    assert [config.system(name).kind for name in systems] == ["local"] * len(systems)
    assert {s.name for s in config.systems if s.kind == "local"} == set(systems)
    assert '"upload", "--system", system' in "\n".join(_code(NOTEBOOKS[1]))
