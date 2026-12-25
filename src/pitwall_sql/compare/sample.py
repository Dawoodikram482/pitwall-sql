"""Which questions each system answers: the stratified sample, and the worked examples.

The sample keeps the split's mix: every (category, difficulty, seen or unseen template)
group gets one question when there is room for all of them, then a share of the rest in
proportion to its size (largest remainder), so a small group is never lost. The same seed gives the same
sample on any machine, so a run that stops and resumes answers the same questions.
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Sequence

from pitwall_sql.dataset.files import Example


def stratum(example: Example) -> tuple[str, str, bool]:
    """The group an example is sampled within."""
    return (example.category, example.difficulty, example.unseen_template)


def stratified(examples: Sequence[Example], size: int, seed: int) -> list[str]:
    """The ids of ``size`` examples, in dataset order, keeping each group's share."""
    if size >= len(examples):
        return [e.id for e in examples]
    groups: dict[tuple[str, str, bool], list[Example]] = defaultdict(list)
    for example in examples:
        groups[stratum(example)].append(example)
    keys = sorted(groups)
    quotas = _allocate([len(groups[k]) for k in keys], size)
    rng = random.Random(seed)  # noqa: S311 - a reproducible sample, not a secret
    chosen: set[str] = set()
    for key, quota in zip(keys, quotas, strict=True):
        members = sorted(groups[key], key=lambda e: e.id)
        chosen.update(e.id for e in rng.sample(members, quota))
    return [e.id for e in examples if e.id in chosen]


def _allocate(sizes: list[int], total: int) -> list[int]:
    """Split ``total`` places over groups in proportion to ``sizes`` (largest remainder).

    When there are at least as many places as groups, every group gets one first and the
    rest are shared in proportion, so a small group is always represented.
    """
    floor = [1] * len(sizes) if total >= len(sizes) else [0] * len(sizes)
    spare = [s - f for s, f in zip(sizes, floor, strict=True)]
    left = total - sum(floor)
    pool = sum(spare)
    exact = [left * s / pool if pool else 0.0 for s in spare]
    quotas = [f + int(x) for f, x in zip(floor, exact, strict=True)]
    remaining = total - sum(quotas)
    for index in sorted(range(len(sizes)), key=lambda i: (-(exact[i] - int(exact[i])), i)):
        if remaining == 0:
            break
        if quotas[index] < sizes[index]:
            quotas[index] += 1
            remaining -= 1
    return quotas


def few_shot(train: Sequence[Example], categories: Sequence[str], count: int) -> list[tuple[str, str]]:
    """Worked examples: the first easy train example of each category, in the order given.

    Easy ones show the expected form of an answer (aliases, ordering, the Race session)
    without giving a hard template away.
    """
    shots: list[tuple[str, str]] = []
    for category in categories[:count]:
        candidates = sorted(
            (e for e in train if e.category == category), key=lambda e: (e.difficulty != "easy", e.id)
        )
        if not candidates:
            raise ValueError(f"no train example in category {category!r} for the few-shot prompt")
        shots.append((candidates[0].question, candidates[0].sql))
    return shots
