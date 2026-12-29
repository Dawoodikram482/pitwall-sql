from pathlib import Path

import pytest
from pydantic import ValidationError

from pitwall_sql.compare import config as configuration
from pitwall_sql.compare import sample
from pitwall_sql.dataset.files import Example, load
from tests.compare.helpers import config, row

ROOT = Path(__file__).resolve().parents[2]


def test_the_committed_configuration_matches_the_committed_test_split() -> None:
    loaded = configuration.load(ROOT / "configs" / "compare.toml")

    examples = load(ROOT / "data", loaded.comparison.split, sha256=loaded.comparison.test_sha256)

    assert len(examples) == 2016
    assert [s.name for s in loaded.systems] == [
        "finetuned",
        "base-1.5b",
        "base-7b",
        "gpt-oss-120b",
        "finetuned-gguf",
    ]
    assert loaded.system("gpt-oss-120b").sample_only
    assert loaded.results_dir(Path("/x")) == Path("/x/results/test")
    with pytest.raises(KeyError, match="no system 'nope'"):
        loaded.system("nope")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"systems": [{"name": "a", "label": "A", "kind": "api", "model": "m"}]}, "needs base_url"),
        (
            {"systems": [{"name": "a", "label": "A", "kind": "local", "model": "m", "base_url": "http://x"}]},
            "are for api systems",
        ),
        (
            {"systems": [{"name": "a", "label": "A", "kind": "local", "model": "m", "revision": "abc"}]},
            "40-character",
        ),
        (
            {"systems": [{"name": "a", "label": "A", "kind": "local", "model": "m"}] * 2},
            "unique",
        ),
        (
            {"systems": [{"name": "a", "label": "A", "kind": "local", "model": "m", "sample_only": True}]},
            "whole split",
        ),
        ({"comparison": {"few_shot": {"count": 4, "categories": ["a"]}}}, "larger than"),
    ],
)
def test_bad_configurations_are_refused(change: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        config(**change)


def _examples() -> list[Example]:
    rows = [row(n, category="results") for n in range(60)]
    rows += [row(100 + n, category="pace", difficulty="hard") for n in range(30)]
    rows += [row(200 + n, category="tyres", unseen=True) for n in range(9)]
    rows += [row(300, category="season")]
    return [Example.model_validate(r) for r in rows]


def test_the_sample_keeps_each_group_and_its_share() -> None:
    examples = _examples()

    ids = sample.stratified(examples, 20, seed=7)

    assert len(ids) == 20
    assert ids == sample.stratified(examples, 20, seed=7), "the same seed gives the same sample"
    assert ids != sample.stratified(examples, 20, seed=8)
    picked = [e for e in examples if e.id in set(ids)]
    counts = {c: sum(e.category == c for e in picked) for c in ("results", "pace", "tyres", "season")}
    assert counts == {"results": 11, "pace": 6, "tyres": 2, "season": 1}, "the one-question group is kept"
    assert ids == [e.id for e in examples if e.id in set(ids)], "in dataset order"


def test_a_sample_as_big_as_the_split_is_the_split() -> None:
    examples = _examples()
    assert sample.stratified(examples, 500, seed=1) == [e.id for e in examples]


def test_allocation_adds_up() -> None:
    assert sample._allocate([5, 1, 1, 93], 10) == [1, 1, 1, 7]
    assert sample._allocate([3, 3, 3], 2) == [1, 1, 0], "fewer places than groups: by size, then order"
    assert sample._allocate([2, 2], 4) == [2, 2]


def test_few_shot_takes_an_easy_train_example_per_category() -> None:
    train = [
        Example.model_validate(r)
        for r in [
            row(1, category="pace", difficulty="hard"),
            row(2, category="pace"),
            row(3, category="results"),
        ]
    ]

    shots = sample.few_shot(train, ["results", "pace"], 2)

    assert shots == [("Question 3?", "SELECT 3 AS answer"), ("Question 2?", "SELECT 2 AS answer")]
    with pytest.raises(ValueError, match="no train example in category 'tyres'"):
        sample.few_shot(train, ["tyres"], 1)


def test_each_split_has_its_own_fingerprint_and_an_empty_one_is_unpinned() -> None:
    loaded = configuration.load(ROOT / "configs" / "compare.toml")
    freeform = loaded.for_split("freeform")

    assert loaded.comparison.fingerprint("test") == loaded.comparison.test_sha256
    assert freeform.comparison.split == "freeform"
    assert freeform.results_dir(Path("/x")) == Path("/x/results/freeform")
    assert loaded.comparison.fingerprint("train") is None
    assert config(comparison={"freeform_sha256": ""}).comparison.freeform_sha256 is None
