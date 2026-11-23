"""Refresh the isolated pipeline from a selected host dataset folder using Docker."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Folder containing the nine source CSV files",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and inventory only; no database writes",
    )
    parser.add_argument(
        "--as-of", help="Optional historical observation date YYYY-MM-DD"
    )
    parser.add_argument(
        "--no-promote",
        action="store_true",
        help="Publish a pinned historical version without changing latest",
    )
    parser.add_argument(
        "--compare-current",
        action="store_true",
        help="Compare a dry run with the running database; no writes",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    source = args.source.resolve(strict=True)
    if not source.is_dir():
        parser.error("--source must be a dataset directory")
    environment = dict(os.environ, RIA_SOURCE_DIR=source.as_posix())
    compose = [
        "docker",
        "compose",
        "--env-file",
        str(root / "RIA-DataPipeline/infrastructure/.env"),
        "-f",
        str(root / "RIA-DataPipeline/infrastructure/compose.yaml"),
    ]
    if not args.dry_run:
        prepared = subprocess.run(
            [sys.executable, str(root / "scripts/ensure_market_network.py")],
            cwd=root,
            check=False,
        )
        if prepared.returncode:
            return prepared.returncode
        result = subprocess.run(
            compose + ["up", "--build", "-d", "--wait", "api"],
            env=environment,
            cwd=root,
            check=False,
        )
        if result.returncode:
            return result.returncode
    command = compose + ["run", "--build", "--rm"]
    if args.dry_run:
        command += ["--no-deps"]
    command += ["refresh", "python", "-m", "ria_pipeline.refresh", "--source", "/data"]
    if args.dry_run:
        command.append("--dry-run")
    if args.compare_current:
        command.append("--compare-current")
    if args.as_of:
        command += ["--as-of", args.as_of]
    if args.no_promote:
        command.append("--no-promote")
    return subprocess.run(command, env=environment, cwd=root, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
