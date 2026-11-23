"""Generate distinct local development credentials without overwriting existing files."""

import argparse
import secrets
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solution", choices=("RIA-DataPipeline", "RIA-App"))
    args = parser.parse_args()
    solutions = [args.solution] if args.solution else ["RIA-DataPipeline", "RIA-App"]
    for solution in solutions:
        path = root / solution / "infrastructure" / ".env"
        template = path.with_name(".env.example")
        if path.exists():
            print(f"Kept existing {path.relative_to(root)}")
            continue
        if not template.exists():
            raise SystemExit(f"Missing template: {template}")
        content = template.read_text(encoding="utf-8")
        lines = []
        replaced = 0
        for line in content.splitlines():
            if line and not line.startswith("#") and "=" in line:
                key, _value = line.split("=", 1)
                if "PASSWORD" in key or "SECRET" in key:
                    line = key + "=" + secrets.token_hex(24)
                    replaced += 1
            lines.append(line)
        if not replaced:
            raise SystemExit(f"No credential placeholders in {template}")
        # Exclusive create prevents accidental overwrite even with concurrent invocations.
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines) + "\n")
        print(f"Created ignored {path.relative_to(root)} with generated credentials")


if __name__ == "__main__":
    main()
