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

GITHUB = "https://github.com/Dawoodikram482/pitwall-sql"

LIMITS = """## Limits and terms

- **Two numbers, on purpose.** The test split comes from the same question templates the
  model was trained on (its races and three of its templates are held out), so its accuracy
  is in-domain. The free-form set was written by hand, not from the templates: it is the
  better guide to how the model copes with questions people actually type.
- **Strong on what it was trained on.** It is far ahead on familiar question types and
  level with a prompted 7B model on new ones; see the unseen-template slice and the
  free-form set. Check its answers before relying on them.
- **One database.** The adapter knows the Pit Wall schema (OpenF1 data, 2023 to 2026); on
  another schema it would need training again.
- **As measured.** 4-bit weights on a T4, greedy decoding, the prompt in `pitwall_sql.prompt`.
- **Data.** Built on [OpenF1](https://openf1.org) data, which is meant for educational,
  research and non-commercial fan use; so is this model.
- **Not affiliated.** An unofficial project, not associated with Formula 1 or the FIA.
  F1, FORMULA 1 and related marks are trademarks of Formula One Licensing B.V.
- **Base model.** [Qwen2.5-Coder-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct)
  by the Qwen team, Apache-2.0.
"""


def _markers(name: str) -> tuple[str, str]:
    return f"<!-- pitwall-sql:{name}:start -->", f"<!-- pitwall-sql:{name}:end -->"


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
    """The model card's section for one split's comparison."""
    start, end = _markers(f"comparison:{report.split}")
    if report.judge == "columns":
        title = f"## Free-form questions ({report.questions}, written by hand)"
        intro = [
            "Questions written by hand, not from the training templates: casual wording, circuit and",
            "first names, comparisons, yes/no and season-wide questions. Right when the answer's",
            "columns hold the gold rows (a driver may be named by code, name or number); *strict*",
            "also allows no extra columns.",
        ]
        header = "| System | Questions | Execution accuracy | Strict |"
        rows = [
            f"| {s.label} | {s.answered:,} | {_pct(s.accuracy)} | "
            f"{_pct(s.strict_accuracy) if s.strict_accuracy else '-'} |"
            for s in report.systems
        ]
    else:
        title = f"## Test split ({report.questions:,} template questions, held out)"
        intro = [
            f"The {report.questions:,} held-out test questions (races and three templates never seen in",
            "training): right when the answer returns the gold rows on the same database. The hosted",
            f"model answered a stratified sample of {report.sample_size}; every system is scored on it too.",
        ]
        header = f"| System | Questions | Execution accuracy | On the sample ({report.sample_size}) |"
        rows = [
            f"| {s.label} | {s.answered:,} | {_pct(s.accuracy)} | {_pct(s.on_sample)} |"
            for s in report.systems
        ]
    return "\n".join(
        [
            start,
            title,
            "",
            *intro,
            "95% Wilson intervals.",
            "",
            header,
            "| --- | --- | --- | --- |",
            *rows,
            "",
            "Latency, cost, error analysis and examples: "
            f"[results]({GITHUB}/blob/main/results/{report.split}/README.md)"
            f" and `eval/{report.split}/` here.",
            end,
        ]
    )


def _replace(card: str, name: str, block: str) -> str:
    start, end = _markers(name)
    if start in card and end in card:
        before, rest = card.split(start, 1)
        _, after = rest.split(end, 1)
        return before + block + after
    return card.rstrip("\n") + "\n\n" + block + "\n"


def with_section(card: str, report: Report) -> str:
    """``card`` with this split's section and the limits section, each replaced or added."""
    card = _replace(card, f"comparison:{report.split}", section(report))
    start, end = _markers("limits")
    return _replace(card, "limits", f"{start}\n{LIMITS.rstrip()}\n{end}")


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
