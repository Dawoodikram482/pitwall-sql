import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import pin_data  # noqa: E402

from pitwall_sql.dataset.files import fingerprint  # noqa: E402
from pitwall_sql.train.config import load  # noqa: E402

CONFIG = ROOT / "configs" / "qwen2.5-coder-1.5b-qlora.toml"


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    (tmp_path / "configs").mkdir()
    shutil.copytree(ROOT / "data", tmp_path / "data")
    config = tmp_path / "configs" / CONFIG.name
    text = CONFIG.read_text(encoding="utf-8")
    config.write_text(text.replace(load(CONFIG).data.train_sha256, "0" * 64), encoding="utf-8")
    return config


def test_pin_writes_the_fingerprints_and_keeps_the_rest(copy: Path) -> None:
    root = copy.parent.parent

    assert pin_data.stale(copy, root)
    assert pin_data.pin(copy, root) is True
    assert pin_data.pin(copy, root) is False
    assert not pin_data.stale(copy, root)
    pinned = load(copy)
    assert pinned.data.train_sha256 == fingerprint(root / "data" / "train.jsonl")
    assert pinned.model == load(CONFIG).model
    assert "# Pit Wall text-to-SQL" in copy.read_text(encoding="utf-8")


def test_the_committed_configs_match_the_committed_data(capsys: pytest.CaptureFixture[str]) -> None:
    assert pin_data.main(["--check"]) == 0
    assert capsys.readouterr().out == ""


def test_main_checks_then_pins(
    copy: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pin_data, "ROOT", copy.parent.parent)

    assert pin_data.main(["--check", str(copy)]) == 1
    assert "out of date" in capsys.readouterr().out
    assert pin_data.main([str(copy)]) == 0
    assert "updated" in capsys.readouterr().out
    assert pin_data.main(["--check"]) == 0


def test_the_comparison_config_is_pinned_to_its_split(tmp_path: Path) -> None:
    from pitwall_sql.compare.config import load as load_comparison

    source = ROOT / "configs" / "compare.toml"
    (tmp_path / "configs").mkdir()
    shutil.copytree(ROOT / "data", tmp_path / "data")
    config = tmp_path / "configs" / "compare.toml"
    old = load_comparison(source).comparison.test_sha256
    assert old is not None
    config.write_text(source.read_text(encoding="utf-8").replace(old, "0" * 64), encoding="utf-8")

    assert pin_data.stale(config, tmp_path)
    assert pin_data.pin(config, tmp_path) is True
    assert (
        load_comparison(config).comparison.test_sha256 == fingerprint(tmp_path / "data" / "test.jsonl") == old
    )
    assert not pin_data.stale(config, tmp_path)


def test_the_freeform_fingerprint_is_pinned_once_the_set_exists(tmp_path: Path) -> None:
    from pitwall_sql.compare.config import load as load_comparison

    source = ROOT / "configs" / "compare.toml"
    (tmp_path / "configs").mkdir()
    shutil.copytree(ROOT / "data", tmp_path / "data")
    config = tmp_path / "configs" / "compare.toml"
    config.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "data" / "freeform.jsonl").unlink(missing_ok=True)
    assert not pin_data.stale(config, tmp_path), "no set yet: nothing to pin"

    (tmp_path / "data" / "freeform.jsonl").write_text('{"id": "freeform.results.01"}\n', encoding="utf-8")
    assert pin_data.stale(config, tmp_path)
    assert pin_data.pin(config, tmp_path) is True
    pinned = load_comparison(config).comparison.freeform_sha256
    assert pinned == fingerprint(tmp_path / "data" / "freeform.jsonl")
