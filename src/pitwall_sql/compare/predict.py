"""Run one system over its questions, resumably.

The answers are appended to ``predictions.jsonl`` as they come and ``run.json`` is rewritten
after each step, so a run that stops (a Kaggle session ending, a daily rate limit) loses at
most the batch in progress; running the same command again carries on.

A local system first answers ``latency.questions`` questions one at a time, to measure what
one user would wait, then the rest in batches. A hosted system answers one question per
request, and every request is timed.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pitwall_sql import prompt
from pitwall_sql.compare import records, sample
from pitwall_sql.compare.api import Answer, ChatClient, DailyLimitError
from pitwall_sql.compare.config import CompareConfig, SystemConfig
from pitwall_sql.dataset.files import Example, load
from pitwall_sql.evaluate import Prediction
from pitwall_sql.train.manifest import commit

type Generate = Callable[[Sequence[str]], tuple[list[str], float]]
"""Answers a batch of questions: the replies, and the seconds it took."""

type Ask = Callable[[str], Answer]
"""Answers one question."""


@dataclass(frozen=True)
class Plan:
    """What a system answers."""

    subset: str
    examples: list[Example]
    shots: list[tuple[str, str]]


def questions_for(config: CompareConfig, system: SystemConfig, data: Path) -> Plan:
    """The questions ``system`` answers, and the worked examples it is shown."""
    comparison = config.comparison
    examples = load(data, comparison.split, sha256=comparison.fingerprint(comparison.split))
    if system.sample_only:
        chosen = set(sample.stratified(examples, comparison.sample.size, comparison.sample.seed))
        examples = [e for e in examples if e.id in chosen]
    shots: list[tuple[str, str]] = []
    if system.few_shot and comparison.few_shot.count:
        shots = sample.few_shot(
            load(data, "train"), comparison.few_shot.categories, comparison.few_shot.count
        )
    return Plan("sample" if system.sample_only else "all", examples, shots)


def _start(
    config: CompareConfig,
    system: SystemConfig,
    plan: Plan,
    folder: Path,
    *,
    model_revision: str | None,
    adapter: str | None = None,
    adapter_revision: str | None = None,
    hardware: str,
) -> tuple[records.RunRecord, list[Prediction]]:
    done = records.read_predictions(folder / records.PREDICTIONS)
    previous = records.read_run(folder / records.RUN)
    if previous and previous.revision and model_revision and previous.revision != model_revision:
        raise RuntimeError(
            f"{folder} was started with {system.model}@{previous.revision[:12]}, not {model_revision[:12]}: "
            "delete the folder to start again with the new weights."
        )
    record = records.RunRecord(
        system=system.name,
        label=system.label,
        kind=system.kind,
        split=config.comparison.split,
        subset=plan.subset,
        questions=len(plan.examples),
        model=system.model,
        revision=model_revision,
        adapter=adapter,
        adapter_revision=adapter_revision,
        prompt_version=prompt.PROMPT_VERSION,
        few_shot=len(plan.shots),
        hardware=hardware,
        package_commit=commit(),
        started_at=previous.started_at if previous else records.now(),
        updated_at=records.now(),
        timing=previous.timing if previous else records.Timing(),
        input_tokens=previous.input_tokens if previous else 0,
        output_tokens=previous.output_tokens if previous else 0,
        notes=previous.notes if previous else [],
    )
    return record, done


def _save(
    folder: Path, record: records.RunRecord, done: Sequence[Prediction], total: int
) -> records.RunRecord:
    latencies = [p.latency_ms for p in done if p.latency_ms is not None]
    p50, p95 = records.percentiles(latencies)
    timing = record.timing.model_copy(
        update={"latency_ms_p50": p50, "latency_ms_p95": p95, "latency_samples": len(latencies)}
    )
    updated = record.model_copy(
        update={"timing": timing, "updated_at": records.now(), "complete": len(done) >= total}
    )
    records.write_run(folder / records.RUN, updated)
    return updated


def run_local(
    config: CompareConfig,
    system: SystemConfig,
    plan: Plan,
    folder: Path,
    generate: Generate,
    *,
    revision: str,
    adapter: str | None,
    adapter_revision: str | None,
    hardware: str,
    log: Callable[[str], None] = print,
) -> records.RunRecord:
    """Answer the plan's questions with a local model: a timed sample alone, then batches."""
    record, done = _start(
        config,
        system,
        plan,
        folder,
        model_revision=revision,
        adapter=adapter,
        adapter_revision=adapter_revision,
        hardware=hardware,
    )
    answered = {p.id for p in done}
    todo = [e for e in plan.examples if e.id not in answered]
    timed_ids = {e.id for e in plan.examples[: config.comparison.latency.questions]}
    path = folder / records.PREDICTIONS
    log(f"{system.name}: {len(answered)} of {len(plan.examples)} answered; {len(todo)} to go.")

    for example in [e for e in todo if e.id in timed_ids]:
        replies, seconds = generate([example.question])
        prediction = _prediction(example, replies[0], latency_ms=round(seconds * 1000, 1))
        records.append_predictions(path, [prediction])
        done.append(prediction)
        record = _save(folder, record, done, len(plan.examples))

    batched = [e for e in todo if e.id not in timed_ids]
    for start in range(0, len(batched), system.batch_size):
        batch = batched[start : start + system.batch_size]
        replies, seconds = generate([e.question for e in batch])
        predictions = [_prediction(e, r) for e, r in zip(batch, replies, strict=True)]
        records.append_predictions(path, predictions)
        done.extend(predictions)
        timing = record.timing.model_copy(
            update={
                "answered": record.timing.answered + len(batch),
                "busy_s": round(record.timing.busy_s + seconds, 3),
                "batch_size": system.batch_size,
            }
        )
        record = _save(folder, record.model_copy(update={"timing": timing}), done, len(plan.examples))
        if (start // system.batch_size) % 25 == 0:
            log(f"{system.name}: {len(done)} of {len(plan.examples)}")
    record = _save(folder, record, done, len(plan.examples))
    log(f"{system.name}: done, {len(done)} answers in {folder}.")
    return record


def run_api(
    config: CompareConfig,
    system: SystemConfig,
    plan: Plan,
    folder: Path,
    ask: Ask,
    *,
    log: Callable[[str], None] = print,
) -> records.RunRecord:
    """Answer the plan's questions one request at a time; stop cleanly at a daily limit."""
    record, done = _start(
        config, system, plan, folder, model_revision=None, hardware=f"hosted: {system.base_url}"
    )
    answered = {p.id for p in done}
    todo = [e for e in plan.examples if e.id not in answered]
    path = folder / records.PREDICTIONS
    log(f"{system.name}: {len(answered)} of {len(plan.examples)} answered; {len(todo)} to go.")
    for example in todo:
        try:
            answer = ask(example.question)
        except DailyLimitError as error:
            record = _save(folder, record, done, len(plan.examples))
            log(
                f"{system.name}: stopped at {len(done)} of {len(plan.examples)}: {error}. Run it again later."
            )
            return record
        prediction = _prediction(
            example,
            answer.text,
            latency_ms=answer.latency_ms,
            input_tokens=answer.input_tokens,
            output_tokens=answer.output_tokens,
        )
        records.append_predictions(path, [prediction])
        done.append(prediction)
        timing = record.timing.model_copy(
            update={
                "answered": record.timing.answered + 1,
                "busy_s": round(record.timing.busy_s + answer.latency_ms / 1000, 3),
                "batch_size": 1,
            }
        )
        record = _save(
            folder,
            record.model_copy(
                update={
                    "timing": timing,
                    "input_tokens": record.input_tokens + answer.input_tokens,
                    "output_tokens": record.output_tokens + answer.output_tokens,
                }
            ),
            done,
            len(plan.examples),
        )
        if len(done) % 10 == 0:
            log(f"{system.name}: {len(done)} of {len(plan.examples)}")
    record = _save(folder, record, done, len(plan.examples))
    log(f"{system.name}: done, {len(done)} answers in {folder}.")
    return record


def _prediction(
    example: Example,
    reply: str,
    *,
    latency_ms: float | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> Prediction:
    return Prediction(
        id=example.id,
        output=reply,
        sql=prompt.extract_sql(reply),
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def api_client(system: SystemConfig) -> ChatClient:
    """The HTTP client for an API system, with its key (if it needs one) from the environment."""
    if not system.base_url:
        raise ValueError(f"{system.name} is not an api system")
    key = ""
    if system.api_key_env:
        key = os.environ.get(system.api_key_env, "")
        if not key:
            raise SystemExit(f"Set {system.api_key_env} (in .env or the environment) to run {system.name}.")
    return ChatClient(
        base_url=system.base_url,
        api_key=key,
        model=system.model,
        max_tokens=system.max_new_tokens,
        options=system.options,
    )
