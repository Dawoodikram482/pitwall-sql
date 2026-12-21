import json
from pathlib import Path
from typing import Any

import pytest

from pitwall_sql.train import config, hub

ROOT = Path(__file__).resolve().parents[2]


class FakeHub:
    """An in-memory model repo with the methods a run calls."""

    def __init__(self, files: dict[str, bytes] | None = None) -> None:
        self.files = dict(files or {})
        self.created: list[tuple[str, bool]] = []
        self.uploads: list[dict[str, Any]] = []
        self.tmp: Path | None = None

    def whoami(self, token: str | None = None) -> dict[str, Any]:
        return {"name": "racer"}

    def create_repo(self, repo_id: str, *, private: bool, exist_ok: bool) -> object:
        self.created.append((repo_id, private))
        return None

    def list_repo_files(self, repo_id: str) -> list[str]:
        return sorted(self.files)

    def hf_hub_download(self, repo_id: str, filename: str) -> str:
        assert self.tmp is not None
        path = self.tmp / filename
        path.write_bytes(self.files[filename])
        return str(path)

    def upload_file(
        self, *, path_or_fileobj: bytes, path_in_repo: str, repo_id: str, commit_message: str
    ) -> object:
        self.files[path_in_repo] = path_or_fileobj
        return None

    def snapshot_download(self, repo_id: str, *, allow_patterns: list[str], local_dir: str) -> str:
        for name, content in self.files.items():
            if name.startswith(hub.CHECKPOINT + "/"):
                target = Path(local_dir) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
        return local_dir

    def upload_folder(
        self, *, repo_id: str, folder_path: str, commit_message: str, delete_patterns: list[str]
    ) -> object:
        self.uploads.append({"folder": folder_path, "delete": delete_patterns})
        self.files = {k: v for k, v in self.files.items() if not k.startswith(hub.CHECKPOINT + "/")}
        for path in Path(folder_path).rglob("*"):
            if path.is_file():
                self.files[path.relative_to(folder_path).as_posix()] = path.read_bytes()
        return None


@pytest.fixture
def run() -> config.TrainConfig:
    return config.load(ROOT / "configs" / "qwen2.5-coder-1.5b-qlora.toml")


def _run_file(run: config.TrainConfig, *, finished: bool = False, fingerprint: str | None = None) -> bytes:
    return json.dumps(
        {"run": run.run.name, "config_fingerprint": fingerprint or run.fingerprint, "finished": finished}
    ).encode()


def test_a_new_run_creates_a_private_repo_and_records_its_configuration(
    tmp_path: Path, run: config.TrainConfig
) -> None:
    api = FakeHub()
    repo = hub.repo_id(api, run)

    assert hub.prepare(api, repo, run, tmp_path) is None
    assert repo == "racer/pitwall-sql-qwen2.5-coder-1.5b-qlora"
    assert api.created == [(repo, True)]
    assert json.loads(api.files[hub.RUN_FILE])["config_fingerprint"] == run.fingerprint


def test_a_rerun_resumes_from_its_checkpoint(tmp_path: Path, run: config.TrainConfig) -> None:
    api = FakeHub({hub.RUN_FILE: _run_file(run), "last-checkpoint/trainer_state.json": b"{}"})
    api.tmp = tmp_path

    resume = hub.prepare(api, "racer/x", run, tmp_path / "resume")

    assert resume == tmp_path / "resume" / "last-checkpoint"
    assert (resume / "trainer_state.json").exists()


def test_a_repo_of_another_configuration_is_refused(tmp_path: Path, run: config.TrainConfig) -> None:
    api = FakeHub({hub.RUN_FILE: _run_file(run, fingerprint="0" * 64)})
    api.tmp = tmp_path

    with pytest.raises(hub.HubError, match="another configuration"):
        hub.prepare(api, "racer/x", run, tmp_path)


def test_a_finished_run_is_not_trained_again(tmp_path: Path, run: config.TrainConfig) -> None:
    api = FakeHub({hub.RUN_FILE: _run_file(run, finished=True)})
    api.tmp = tmp_path

    with pytest.raises(hub.HubError, match="already holds the finished run"):
        hub.prepare(api, "racer/x", run, tmp_path)


def test_publish_uploads_the_folder_and_drops_the_checkpoint(tmp_path: Path, run: config.TrainConfig) -> None:
    api = FakeHub({hub.RUN_FILE: _run_file(run), "last-checkpoint/optimizer.pt": b"x"})
    (tmp_path / "adapter_model.safetensors").write_bytes(b"weights")

    hub.publish(api, "racer/x", run, tmp_path)

    assert "last-checkpoint/optimizer.pt" not in api.files
    assert api.files["adapter_model.safetensors"] == b"weights"
    assert json.loads(api.files[hub.RUN_FILE])["finished"] is True
    assert api.uploads[0]["delete"] == ["last-checkpoint/*", "training_args.bin"]
