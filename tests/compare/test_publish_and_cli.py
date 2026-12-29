from pathlib import Path

import pytest

from pitwall_sql.compare import publish, report
from pitwall_sql.compare.__main__ import main
from tests.compare.helpers import config, dataset, row

ROOT = Path(__file__).resolve().parents[2]


def _report() -> report.Report:
    rate = report.wilson(9, 10)
    summary = report.SystemSummary(
        name="finetuned",
        label="Tuned",
        kind="local",
        subset="all",
        questions=10,
        answered=10,
        complete=True,
        accuracy=rate,
        on_sample=report.wilson(4, 4),
        exact_match=0.5,
        valid=1.0,
        ordered=0.9,
        by_category=[],
        by_difficulty=[],
        by_template=[],
        errors={},
        latency_ms_p50=None,
        latency_ms_p95=None,
        seconds_per_question=None,
        batch_size=None,
        cost=report.Cost(usd_per_1000=None, basis="not run"),
        model="org/m",
        revision=None,
        adapter=None,
        adapter_revision=None,
        hardware="",
        prompt_version="1",
        few_shot=0,
    )
    return report.Report(
        split="test",
        questions=10,
        sample_size=4,
        drift=0,
        systems=[summary],
        head_to_head=[],
        examples=[],
        prices={},
    )


def test_the_card_section_is_added_once_and_then_replaced() -> None:
    card = "---\nlicense: apache-2.0\n---\n# Adapter\n\nTrained on Kaggle.\n"

    first = publish.with_section(card, _report())
    again = publish.with_section(first + "\nFooter.\n", _report())

    start, _ = publish._markers("comparison:test")
    limits, _ = publish._markers("limits")
    assert first.startswith(card.rstrip("\n"))
    assert first.count(start) == 1
    assert first.count(limits) == 1
    assert "| Tuned | 10 | 90.0% (59.6% to 98.2%) | 100.0% (51.0% to 100.0%) |" in first
    assert "not associated with Formula 1" in first
    assert again.count(start) == 1
    assert again.count(limits) == 1
    assert "Footer." in again

    freeform = _report().model_copy(update={"split": "freeform", "judge": "columns"})
    both = publish.with_section(again, freeform)
    assert both.count(start) == 1
    assert both.count(publish._markers("comparison:freeform")[0]) == 1
    assert "## Free-form questions (10, written by hand)" in both


class FakeHub:
    def __init__(self, card: Path) -> None:
        self.card = card
        self.calls: list[tuple[str, object]] = []

    def whoami(self) -> dict[str, object]:
        return {"name": "me"}

    def hf_hub_download(self, repo_id: str, filename: str) -> str:
        self.calls.append(("download", (repo_id, filename)))
        return str(self.card)

    def upload_folder(
        self, *, repo_id: str, folder_path: str, path_in_repo: str, commit_message: str
    ) -> object:
        self.calls.append(("folder", (repo_id, path_in_repo)))
        return None

    def upload_file(
        self, *, path_or_fileobj: bytes, path_in_repo: str, repo_id: str, commit_message: str
    ) -> object:
        self.calls.append(("file", (path_in_repo, path_or_fileobj.decode())))
        return None

    def update_repo_settings(self, repo_id: str, *, private: bool) -> object:
        self.calls.append(("settings", private))
        return None

    def snapshot_download(self, repo_id: str, *, allow_patterns: list[str], local_dir: str) -> str:
        """Lays out what the Hub holds: answers for finetuned only."""
        self.calls.append(("snapshot", allow_patterns))
        folder = Path(local_dir) / "eval" / "test" / "finetuned"
        folder.mkdir(parents=True)
        (folder / "predictions.jsonl").write_text(
            '{"id": "q1", "output": "x", "sql": "x"}\n', encoding="utf-8"
        )
        return local_dir


def test_publish_uploads_results_and_card_and_only_goes_public_when_asked(tmp_path: Path) -> None:
    card = tmp_path / "README.md"
    card.write_text("# Adapter\n", encoding="utf-8")
    hub = FakeHub(card)

    assert publish.repo_id(hub, "adapter") == "me/adapter"
    assert publish.repo_id(hub, "org/adapter") == "org/adapter"
    url = publish.publish(hub, "me/adapter", _report(), tmp_path)

    assert url == "https://huggingface.co/me/adapter"
    kinds = [kind for kind, _ in hub.calls]
    assert kinds == ["folder", "download", "file"]
    assert hub.calls[0][1] == ("me/adapter", "eval/test")
    assert publish._markers("comparison:test")[0] in str(hub.calls[2][1])

    publish.publish(hub, "me/adapter", _report(), tmp_path, public=True)
    assert hub.calls[-1] == ("settings", False)


def test_the_cli_writes_the_sample(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    results = tmp_path / "out"

    code = main(["--results", str(results), "sample"])

    assert code == 0
    assert '"size": 150' in (results / "sample.json").read_text(encoding="utf-8")
    assert "150 questions" in capsys.readouterr().out


def test_the_cli_says_what_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    results = ["--results", str(tmp_path)]

    assert main([*results, "report"]) == 2
    assert main([*results, "publish"]) == 2
    assert main([*results, "fetch"]) == 2
    assert main([*results, "upload", "--system", "finetuned"]) == 2
    (tmp_path / "report.json").write_text(_report().model_dump_json(), encoding="utf-8")
    assert main([*results, "publish"]) == 2
    output = capsys.readouterr().out
    assert "Set DATABASE_URL" in output
    assert "run `python -m pitwall_sql.compare report` first" in output
    assert "Set HF_TOKEN" in output
    with pytest.raises(SystemExit, match="Set GROQ_API_KEY"):
        main([*results, "predict", "--system", "gpt-oss-120b"])


def test_the_cli_runs_a_hosted_system(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from pitwall_sql.compare import predict
    from pitwall_sql.compare.api import Answer

    class Client:
        def ask(self, question: str, examples: object) -> Answer:
            return Answer(text="SELECT 1", input_tokens=1, output_tokens=1, latency_ms=1.0)

        def close(self) -> None:
            pass

    data = dataset(tmp_path, [row(n) for n in range(5)])
    cfg_file = tmp_path / "compare.toml"
    cfg_file.write_text(
        (ROOT / "configs" / "compare.toml")
        .read_text(encoding="utf-8")
        .replace('test_sha256 = "ebc14b88c6b8d7d14220649047ca226c44a6efcaedf3e09820ecd916f1af260b"', "")
        .replace(
            'categories = ["results", "pace", "pit_stops"]', 'categories = ["results", "pace", "pit_stops"]'
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(predict, "api_client", lambda system: Client())

    code = main(
        [
            "--config",
            str(cfg_file),
            "--data",
            str(data),
            "--results",
            str(tmp_path / "r"),
            "predict",
            "--system",
            "gpt-oss-120b",
        ]
    )

    assert code == 0
    assert len((tmp_path / "r" / "gpt-oss-120b" / "predictions.jsonl").read_text().splitlines()) == 5
    assert config().system("hosted").sample_only


def test_answers_go_up_after_each_system_and_come_back_on_another_machine(tmp_path: Path) -> None:
    hub = FakeHub(tmp_path / "README.md")
    results = tmp_path / "results" / "test"
    (results / "base").mkdir(parents=True)

    publish.upload_system(hub, "me/adapter", results, "test", "base")
    found = publish.fetch(hub, "me/adapter", results, "test", ["finetuned", "base"])

    assert hub.calls[0] == ("folder", ("me/adapter", "eval/test/base"))
    assert "eval/test/finetuned/predictions.jsonl" in hub.calls[1][1]  # type: ignore[operator]
    assert found == ["finetuned"]
    assert (results / "finetuned" / "predictions.jsonl").read_text(encoding="utf-8").startswith('{"id": "q1"')
    assert not (results / "finetuned" / "run.json").exists()
