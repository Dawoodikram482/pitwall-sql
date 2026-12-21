"""The Hugging Face Hub side of a run: the model repo, resumable checkpoints, the upload.

Kaggle sessions end (the 12-hour limit, the weekly GPU quota, a lost connection), so
the trainer pushes its latest checkpoint to ``last-checkpoint/`` in the model repo as it
goes, and a rerun of the same configuration continues from there. A ``run.json`` in the
repo records which configuration the checkpoint belongs to; a rerun with a different
configuration is refused rather than silently mixing two runs. The finished upload
replaces the checkpoint with the adapter, its card, the manifest and the validation
results.

The API object is passed in, so this module is tested without the network, and
``huggingface_hub`` is imported only when the real client is needed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from pitwall_sql.train.config import TrainConfig

RUN_FILE = "run.json"
CHECKPOINT = "last-checkpoint"


class HubError(RuntimeError):
    """The model repo holds something this run must not overwrite or reuse."""


class Api(Protocol):
    """The part of ``huggingface_hub.HfApi`` a run uses."""

    def whoami(self, token: str | None = None) -> dict[str, Any]: ...  # noqa: D102

    def create_repo(self, repo_id: str, *, private: bool, exist_ok: bool) -> object: ...  # noqa: D102

    def list_repo_files(self, repo_id: str) -> list[str]: ...  # noqa: D102

    def hf_hub_download(self, repo_id: str, filename: str) -> str: ...  # noqa: D102

    def upload_file(  # noqa: D102
        self, *, path_or_fileobj: bytes, path_in_repo: str, repo_id: str, commit_message: str
    ) -> object: ...

    def snapshot_download(self, repo_id: str, *, allow_patterns: list[str], local_dir: str) -> str: ...  # noqa: D102

    def upload_folder(  # noqa: D102
        self, *, repo_id: str, folder_path: str, commit_message: str, delete_patterns: list[str]
    ) -> object: ...


def client(token: str) -> Api:
    """The real Hub client, authenticated with ``token``."""
    from huggingface_hub import HfApi

    api: Api = HfApi(token=token)
    return api


def repo_id(api: Api, config: TrainConfig) -> str:
    """``<token's user>/<hub.repo>``."""
    return f"{api.whoami()['name']}/{config.hub.repo}"


def prepare(api: Api, repo: str, config: TrainConfig, workdir: Path) -> Path | None:
    """Create the repo if needed and return a checkpoint to resume from, if this run left one.

    Raises:
        HubError: The repo belongs to another configuration, or already holds a finished run.
    """
    api.create_repo(repo, private=config.hub.private, exist_ok=True)
    files = api.list_repo_files(repo)
    if RUN_FILE in files:
        recorded = json.loads(Path(api.hf_hub_download(repo, RUN_FILE)).read_text(encoding="utf-8"))
        if recorded.get("config_fingerprint") != config.fingerprint:
            raise HubError(
                f"{repo} belongs to another configuration (run {recorded.get('run')!r}). "
                "Give this run its own hub.repo, or delete that repo first."
            )
        if recorded.get("finished"):
            raise HubError(
                f"{repo} already holds the finished run {config.run.name!r}. To train it again on purpose, "
                "delete the repo or use a new hub.repo; to evaluate it, load the adapter instead."
            )
    else:
        api.upload_file(
            path_or_fileobj=_run_file(config, finished=False),
            path_in_repo=RUN_FILE,
            repo_id=repo,
            commit_message=f"Start run {config.run.name}",
        )
    if not any(name.startswith(f"{CHECKPOINT}/") for name in files):
        return None
    api.snapshot_download(repo, allow_patterns=[f"{CHECKPOINT}/*"], local_dir=str(workdir))
    return workdir / CHECKPOINT


def publish(api: Api, repo: str, config: TrainConfig, folder: Path) -> None:
    """Upload the finished adapter folder and drop the resumable checkpoint."""
    (folder / RUN_FILE).write_bytes(_run_file(config, finished=True))
    api.upload_folder(
        repo_id=repo,
        folder_path=str(folder),
        commit_message=f"Finished run {config.run.name}",
        delete_patterns=[f"{CHECKPOINT}/*", "training_args.bin"],
    )


def _run_file(config: TrainConfig, *, finished: bool) -> bytes:
    payload = {"run": config.run.name, "config_fingerprint": config.fingerprint, "finished": finished}
    return (json.dumps(payload, indent=2) + "\n").encode()
