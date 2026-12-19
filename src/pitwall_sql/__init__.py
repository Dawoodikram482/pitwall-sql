"""Pit Wall text-to-SQL: dataset, fine-tuning and evaluation."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("pitwall-sql")
except PackageNotFoundError:  # pragma: no cover - only when running from an uninstalled checkout
    __version__ = "0.0.0"

__all__ = ["__version__"]
