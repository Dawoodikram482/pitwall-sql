from pathlib import Path

import pytest

from pitwall_sql.dataset.files import DatasetMismatchError, fingerprint, load, write_jsonl

DATA = Path(__file__).resolve().parents[2] / "data"


def test_fingerprint_ignores_windows_line_endings(tmp_path: Path) -> None:
    (tmp_path / "unix.jsonl").write_bytes(b'{"a": 1}\n{"b": 2}\n')
    (tmp_path / "windows.jsonl").write_bytes(b'{"a": 1}\r\n{"b": 2}\r\n')

    assert fingerprint(tmp_path / "unix.jsonl") == fingerprint(tmp_path / "windows.jsonl")


def test_load_checks_the_fingerprint_and_applies_the_limit() -> None:
    expected = fingerprint(DATA / "validation.jsonl")

    examples = load(DATA, "validation", sha256=expected, limit=5)

    assert len(examples) == 5
    assert examples[0].question
    assert examples[0].sql.startswith(("SELECT", "WITH"))
    with pytest.raises(DatasetMismatchError, match="fingerprint"):
        load(DATA, "validation", sha256="0" * 64)


def test_write_jsonl_sorts_keys(tmp_path: Path) -> None:
    write_jsonl(tmp_path / "out" / "rows.jsonl", [{"b": 1, "a": "é"}])

    assert (tmp_path / "out" / "rows.jsonl").read_text(encoding="utf-8") == '{"a": "é", "b": 1}\n'
