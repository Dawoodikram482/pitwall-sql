"""Write the current data fingerprints into the training configs.

A run refuses data whose fingerprint differs from its config, so a rebuilt dataset only
takes effect once the configs are updated on purpose:

    uv run poe build-dataset   # rebuild data/
    uv run poe pin-data        # update train_sha256 and validation_sha256 in configs/*.toml
    git add data configs       # commit them together

``--check`` reports configs that are out of date without changing them.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from pitwall_sql.dataset.files import fingerprint  # noqa: E402
from pitwall_sql.train.config import load  # noqa: E402

KEYS = {"train_sha256": "train.jsonl", "validation_sha256": "validation.jsonl"}


def pin(path: Path, root: Path | None = None) -> bool:
    """Bring one config's fingerprints up to date; True if it changed."""
    config = load(path)
    data = (root or ROOT) / config.data.dir
    text = path.read_text(encoding="utf-8")
    updated = text
    for key, file in KEYS.items():
        updated = re.sub(
            rf'^({key}\s*=\s*)"[0-9a-f]{{64}}"',
            rf'\g<1>"{fingerprint(data / file)}"',
            updated,
            flags=re.MULTILINE,
        )
    if updated == text:
        return False
    path.write_text(updated, encoding="utf-8", newline="\n")
    return True


def stale(path: Path, root: Path | None = None) -> bool:
    """True if a config's fingerprints do not match the data."""
    config = load(path)
    data = (root or ROOT) / config.data.dir
    return (config.data.train_sha256, config.data.validation_sha256) != (
        fingerprint(data / KEYS["train_sha256"]),
        fingerprint(data / KEYS["validation_sha256"]),
    )


def main(argv: list[str] | None = None) -> int:
    """Pin every config given, or all of configs/."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("configs", nargs="*", type=Path, help="default: configs/*.toml")
    parser.add_argument("--check", action="store_true", help="only report configs that are out of date")
    args = parser.parse_args(argv)
    paths = args.configs or sorted((ROOT / "configs").glob("*.toml"))
    if args.check:
        out_of_date = [p for p in paths if stale(p)]
        for path in out_of_date:
            print(f"{path.name}: data fingerprints are out of date (run uv run poe pin-data)")
        return 1 if out_of_date else 0
    for path in paths:
        print(f"{path.name}: {'updated' if pin(path) else 'already up to date'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
