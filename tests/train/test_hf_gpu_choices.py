"""Precision and kernel choices per GPU generation, with the GPU faked (needs the train extra)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("trl")

from trl.kernels import chunked_logprob  # noqa: E402

from pitwall_sql.train import hf  # noqa: E402

pytestmark = pytest.mark.train


@pytest.fixture
def gpu(monkeypatch: pytest.MonkeyPatch) -> Callable[[tuple[int, int]], None]:
    """Pretend a GPU of the given compute capability is present."""

    def install(capability: tuple[int, int]) -> None:
        monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
        monkeypatch.setattr(torch.cuda, "get_device_capability", lambda device=None: capability)
        # A T4 claims bf16 support (emulated); the choice must not rely on it.
        monkeypatch.setattr(torch.cuda, "is_bf16_supported", lambda *a, **k: True)

    monkeypatch.setattr(chunked_logprob, "_MM_OUT_DTYPE", True)
    return install


def test_a_t4_trains_in_fp16_even_though_it_claims_bf16(gpu: Callable[[tuple[int, int]], None]) -> None:
    gpu((7, 5))

    assert hf.precision("auto") == "fp16"
    assert hf.precision("fp16") == "fp16"
    with pytest.raises(ValueError, match=r"compute capability 8\.0"):
        hf.precision("bf16")


def test_ampere_and_newer_train_in_bf16(gpu: Callable[[tuple[int, int]], None]) -> None:
    gpu((8, 9))

    assert hf.precision("auto") == "bf16"
    assert hf.precision("bf16") == "bf16"


def test_on_a_t4_the_fused_lm_head_upcasts_its_tiles(gpu: Callable[[tuple[int, int]], None]) -> None:
    gpu((7, 5))

    hf.adapt_kernels()

    assert chunked_logprob._MM_OUT_DTYPE is False


def test_on_ampere_the_fast_path_is_kept(gpu: Callable[[tuple[int, int]], None]) -> None:
    gpu((8, 0))

    hf.adapt_kernels()

    assert chunked_logprob._MM_OUT_DTYPE is True


def test_a_trl_without_the_switch_stops_the_run(
    gpu: Callable[[tuple[int, int]], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    gpu((7, 5))
    monkeypatch.delattr(chunked_logprob, "_MM_OUT_DTYPE")

    with pytest.raises(RuntimeError, match="_MM_OUT_DTYPE"):
        hf.adapt_kernels()


def test_the_fallback_gives_the_same_product() -> None:
    """The upcast path is what the T4 now runs: check it matches a plain fp32 matmul."""
    a = torch.randn(8, 16, dtype=torch.float16)
    b = torch.randn(16, 4, dtype=torch.float16)
    acc = torch.zeros(8, 4)

    chunked_logprob._addmm_fp32(acc, a, b)

    assert torch.allclose(acc, a.float() @ b.float(), atol=1e-3)
