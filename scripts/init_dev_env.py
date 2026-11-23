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
    # One application-to-market service credential, independently generated from
    # every database password. Read only this key, never print any secret values.
    existing_keys = set()
    for candidate in ("RIA-DataPipeline", "RIA-App"):
        existing = root / candidate / "infrastructure" / ".env"
        if existing.exists():
            for line in existing.read_text(encoding="utf-8").splitlines():
                if line.startswith("RIA_MARKET_DATA_API_KEY="):
                    existing_keys.add(line.split("=", 1)[1])
    if len(existing_keys) > 1:
        raise SystemExit(
            "Market service keys differ; coordinate an explicit credential rotation"
        )
    service_key = next(iter(existing_keys)) if existing_keys else secrets.token_hex(32)
    if not service_key or service_key.startswith("GENERATE"):
        raise SystemExit("Configure the market service key before continuing")
    for solution in solutions:
        path = root / solution / "infrastructure" / ".env"
        template = path.with_name(".env.example")
        if not template.exists():
            raise SystemExit(f"Missing template: {template}")
        content = template.read_text(encoding="utf-8")
        original = path.read_text(encoding="utf-8") if path.exists() else ""
        current_keys = {
            line.split("=", 1)[0]
            for line in original.splitlines()
            if line and not line.startswith("#") and "=" in line
        }
        lines = []
        replaced = 0
        for line in content.splitlines():
            if line and not line.startswith("#") and "=" in line:
                key, _value = line.split("=", 1)
                if key in current_keys:
                    continue
                if key == "RIA_MARKET_DATA_API_KEY":
                    line = key + "=" + service_key
                    replaced += 1
                if "PASSWORD" in key or "SECRET" in key:
                    line = key + "=" + secrets.token_hex(24)
                    replaced += 1
            if not original or (line and not line.startswith("#") and "=" in line):
                lines.append(line)
        if not lines:
            print(f"Kept existing {path.relative_to(root)}")
            continue
        # Exclusive create prevents accidental overwrite even with concurrent invocations.
        with path.open(
            "a" if original else "x", encoding="utf-8", newline="\n"
        ) as handle:
            if original and not original.endswith("\n"):
                handle.write("\n")
            handle.write("\n".join(lines) + "\n")
        print(f"Configured ignored {path.relative_to(root)}; existing values preserved")


if __name__ == "__main__":
    main()
