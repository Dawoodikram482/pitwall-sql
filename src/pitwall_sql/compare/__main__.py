"""The comparison's command line (PW-25).

    python -m pitwall_sql.compare sample                         # which questions the sample has
    python -m pitwall_sql.compare predict --system finetuned     # one system, resumable
    python -m pitwall_sql.compare upload --system finetuned      # its answers to the Hub (Kaggle)
    python -m pitwall_sql.compare fetch                          # the GPU systems' answers back
    python -m pitwall_sql.compare report                         # score all on DATABASE_URL
    python -m pitwall_sql.compare publish [--public]             # results and card to the Hub

Everything reads configs/compare.toml (``--config`` for another).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from pitwall_sql import execute
from pitwall_sql.compare import config as configuration
from pitwall_sql.compare import predict, records, report, sample
from pitwall_sql.dataset.files import load

DEFAULT_CONFIG = Path("configs/compare.toml")


def main(argv: list[str] | None = None) -> int:
    """Run a comparison command."""
    parser = argparse.ArgumentParser(
        prog="python -m pitwall_sql.compare", description=__doc__.splitlines()[0]
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--results", type=Path, help="default: the configuration's results folder")
    parser.add_argument(
        "--split",
        choices=["test", "freeform"],
        help="default: the configuration's (test); freeform: data/freeform.jsonl",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sample", help="write the sample's ids to results/<split>/sample.json")
    predict_ = commands.add_parser("predict", help="answer the questions with one system")
    predict_.add_argument("--system", required=True)
    upload_ = commands.add_parser(
        "upload", help="upload one system's answers to the adapter's repo (HF_TOKEN)"
    )
    upload_.add_argument("--system", required=True)
    commands.add_parser(
        "fetch", help="download the local systems' answers from the adapter's repo (HF_TOKEN)"
    )
    commands.add_parser("report", help="score every system on DATABASE_URL and write the comparison")
    publish_ = commands.add_parser("publish", help="upload the results and update the model card (HF_TOKEN)")
    publish_.add_argument("--public", action="store_true", help="also make the adapter's repo public")
    args = parser.parse_args(argv)

    config = configuration.load(args.config)
    if args.split:
        config = config.for_split(args.split)
    results: Path = args.results or config.results_dir()

    if args.command == "sample":
        split = config.comparison.split
        examples = load(args.data, split, sha256=config.comparison.fingerprint(split))
        ids = sample.stratified(examples, config.comparison.sample.size, config.comparison.sample.seed)
        results.mkdir(parents=True, exist_ok=True)
        payload = {"size": len(ids), "seed": config.comparison.sample.seed, "ids": ids}
        (results / "sample.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"{len(ids)} questions in {results / 'sample.json'}")
        return 0

    if args.command == "predict":
        return _predict(config, args.system, args.data, results)

    if args.command == "report":
        url = os.environ.get("DATABASE_URL")
        if not url:
            print("Set DATABASE_URL to a Pit Wall database (the read-only login is enough).")
            return 2
        with execute.connect(url) as conn:
            built, scored = report.build(config, args.data, results, report.runner(conn))
        report.write(built, scored, results)
        for summary in built.systems:
            print(f"{summary.name:16} {report._pct(summary.accuracy)} on {summary.questions:,}")
        print(f"Comparison written to {results / 'README.md'}")
        return 0

    if args.command in ("upload", "fetch"):
        return _hub(config, results, args.command, getattr(args, "system", None))

    return _publish(config, results, public=args.public)


def _predict(config: configuration.CompareConfig, name: str, data: Path, results: Path) -> int:
    system = config.system(name)
    plan = predict.questions_for(config, system, data)
    folder = records.folder(results, system.name)
    if system.kind == "api":
        client = predict.api_client(system)
        try:
            record = predict.run_api(config, system, plan, folder, lambda q: client.ask(q, plan.shots))
        finally:
            client.close()
    else:
        from pitwall_sql.compare import local  # torch: only on the GPU machine

        loaded = local.load(system, os.environ.get("HF_TOKEN"))
        print(f"{system.name}: {system.model}@{loaded.revision[:12]} on {loaded.hardware}")
        record = predict.run_local(
            config,
            system,
            plan,
            folder,
            lambda questions: local.generate(
                loaded, questions, plan.shots, max_new_tokens=system.max_new_tokens
            ),
            revision=loaded.revision,
            adapter=loaded.adapter,
            adapter_revision=loaded.adapter_revision,
            hardware=loaded.hardware,
        )
    return 0 if record.complete else 3


def _connect(config: configuration.CompareConfig) -> tuple[Any, str] | None:
    """The Hub client and the adapter's repo, or None after saying what is missing."""
    from pitwall_sql.compare import publish

    token = os.environ.get("HF_TOKEN")
    if not token:
        print("Set HF_TOKEN to a Hugging Face token with access to the adapter's repo (write, to upload).")
        return None
    adapter = next((s.adapter for s in config.systems if s.adapter), None)
    if adapter is None:
        print("No system in the configuration has an adapter repo to keep the results in.")
        return None
    try:
        from huggingface_hub import HfApi
    except ImportError:
        print("This needs huggingface_hub: uv sync --extra train")
        return None
    api = HfApi(token=token)
    return api, publish.repo_id(api, adapter)


def _hub(config: configuration.CompareConfig, results: Path, command: str, system: str | None) -> int:
    from pitwall_sql.compare import publish

    connected = _connect(config)
    if connected is None:
        return 2
    api, repo = connected
    split = config.comparison.split
    if command == "upload":
        assert system is not None  # noqa: S101 - required by the parser
        config.system(system)
        publish.upload_system(api, repo, results, split, system)
        print(f"Uploaded {system}'s answers to https://huggingface.co/{repo}/tree/main/eval/{split}/{system}")
        return 0
    local = [s.name for s in config.systems if s.kind == "local"]
    found = publish.fetch(api, repo, results, split, local)
    print(f"Fetched {', '.join(found) or 'nothing'} from {repo} into {results}")
    return 0 if found else 1


def _publish(config: configuration.CompareConfig, results: Path, *, public: bool) -> int:
    from pitwall_sql.compare import publish

    path = results / "report.json"
    if not path.exists():
        print(f"No {path}: run `python -m pitwall_sql.compare report` first.")
        return 2
    connected = _connect(config)
    if connected is None:
        return 2
    api, repo = connected
    built = report.Report.model_validate_json(path.read_text("utf-8"))
    url = publish.publish(api, repo, built, results, public=public)
    print(f"Published to {url}" + (" (now public)" if public else " (still private)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
