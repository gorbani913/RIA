"""Repository CLI wrapper for the independently installable discovery module."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ria_pipeline.discovery import SCHEMAS, digest, discover, main  # noqa: E402

__all__ = ["SCHEMAS", "digest", "discover", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
