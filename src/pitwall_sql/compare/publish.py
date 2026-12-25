"""Keep the comparison on the Hugging Face Hub, next to the adapter.

- :func:`upload_system`: one system's answers to ``eval/<split>/<system>/`` (the Kaggle
  notebook does this after each system, so the answers outlive the session);
- :func:`fetch`: those answers back into ``results/`` on another machine;
- :func:`publish`: every result to ``eval/<split>/``, and a section with the headline table
  in the model card, between two markers, so publishing again replaces it rather than
  adding another. The repo stays private unless ``public`` is asked for.
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from pitwall_sql.compare import records
from pitwall_sql.compare.report import Report, _pct

START = "<!-- pitwall-sql:comparison:start -->"
END = "<!-- pitwall-sql:comparison:end -->"
GITHUB = "https://github.com/Dawoodikram482/pitwall-sql"


class Hub(Protocol):
    """The parts of huggingface_hub.HfApi used here (a fake in the tests)."""

    def whoami(self) -> dict[str, object]: ...  # noqa: D102

    def hf_hub_download(self, repo_id: str, filename: str) -> str: ...  # noqa: D102

    def upload_folder(  # noqa: D102
        self, *, repo_id: str, folder_path: str, path_in_repo: str, commit_message: str
    ) -> object: ...

    def upload_file(  # noqa: D102
        self, *, path_or_fileobj: bytes, path_in_repo: str, repo_id: str, commit_message: str
    ) -> object: ...

    def update_repo_settings(self, repo_id: str, *, private: bool) -> object: ...  # noqa: D102

    def snapshot_download(self, repo_id: str, *, allow_patterns: list[str], local_dir: str) -> str: ...  # noqa: D102


def section(report: Report) -> str:
    """The model card's comparison section."""
    rows = [
        f"| {s.label} | {s.answered:,} | {_pct(s.accuracy)} | {_pct(s.on_sample)} |" for s in report.systems
    ]
    return "\n".join(
        [
            START,
            f"## Comparison on the {report.split} split (PW-25)",
            "",
            f"Execution accuracy on the {report.questions:,} held-out {report.split} questions (races and",
            "three templates never seen in training): the answer returns the gold rows on the same",
            f"database. The hosted model answered a stratified sample of {report.sample_size}; every system",
            "is scored on it too.",
            "95% Wilson intervals.",
            "",
            f"| System | Questions | Execution accuracy | On the sample ({report.sample_size}) |",
            "| --- | --- | --- | --- |",
            *rows,
            "",
            "Latency, cost, error analysis and examples: "
            f"[results]({GITHUB}/blob/main/results/{report.split}/README.md)"
            f" and `eval/{report.split}/` here.",
            END,
        ]
    )


def with_section(card: str, report: Report) -> str:
    """``card`` with the comparison section replaced, or added at the end."""
    block = section(report)
    if START in card and END in card:
        before, rest = card.split(START, 1)
        _, after = rest.split(END, 1)
        return before + block + after
    return card.rstrip("\n") + "\n\n" + block + "\n"


def publish(api: Hub, repo: str, report: Report, results: Path, *, public: bool = False) -> str:
    """Upload the results and update the card; returns the repo's URL."""
    split = report.split
    api.upload_folder(
        repo_id=repo,
        folder_path=str(results),
        path_in_repo=f"eval/{split}",
        commit_message=f"Comparison on the {split} split (PW-25)",
    )
    card = Path(api.hf_hub_download(repo, "README.md")).read_text(encoding="utf-8")
    api.upload_file(
        path_or_fileobj=with_section(card, report).encode(),
        path_in_repo="README.md",
        repo_id=repo,
        commit_message=f"Model card: comparison on the {split} split",
    )
    if public:
        api.update_repo_settings(repo, private=False)
    return f"https://huggingface.co/{repo}"


def repo_id(api: Hub, adapter: str) -> str:
    """The adapter's full repo id: ``owner/name`` as given, or ``name`` in your account."""
    return adapter if "/" in adapter else f"{api.whoami()['name']}/{adapter}"


def upload_system(api: Hub, repo: str, results: Path, split: str, system: str) -> None:
    """Upload one system's predictions and run record."""
    api.upload_folder(
        repo_id=repo,
        folder_path=str(records.folder(results, system)),
        path_in_repo=f"eval/{split}/{system}",
        commit_message=f"{system}: answers to the {split} split (PW-25)",
    )


def fetch(api: Hub, repo: str, results: Path, split: str, systems: Sequence[str]) -> list[str]:
    """Download the given systems' answers into ``results``; returns the systems found."""
    found: list[str] = []
    with tempfile.TemporaryDirectory() as scratch:
        api.snapshot_download(
            repo,
            allow_patterns=[
                f"eval/{split}/{s}/{name}" for s in systems for name in (records.PREDICTIONS, records.RUN)
            ],
            local_dir=scratch,
        )
        for system in systems:
            source = Path(scratch) / "eval" / split / system
            if not (source / records.PREDICTIONS).exists():
                continue
            target = records.folder(results, system)
            target.mkdir(parents=True, exist_ok=True)
            for name in (records.PREDICTIONS, records.RUN):
                if (source / name).exists():
                    shutil.copyfile(source / name, target / name)
            found.append(system)
    return found
