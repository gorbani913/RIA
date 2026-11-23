"""Validate project specialist files against the documented minimal schema."""

import tomllib
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    paths = sorted((root / ".codex" / "agents").glob("*.toml"))
    expected = {
        "software_architect",
        "financial_data_engineer",
        "quantitative_portfolio_engineer",
        "backend_engineer",
        "frontend_ux_engineer",
        "security_compliance_reviewer",
        "qa_test_automation_engineer",
        "devops_github_engineer",
    }
    actual = set()
    for path in paths:
        with path.open("rb") as handle:
            config = tomllib.load(handle)
        if set(config) != {"name", "description", "developer_instructions"}:
            raise ValueError(f"Unexpected schema in {path.name}")
        if not all(
            isinstance(value, str) and value.strip() for value in config.values()
        ):
            raise ValueError(f"Empty or invalid required field in {path.name}")
        if config["name"] in actual:
            raise ValueError(f"Duplicate agent name in {path.name}")
        actual.add(config["name"])
    if actual != expected:
        raise ValueError(f"Expected eight specialist roles; found {sorted(actual)}")
    print(f"Validated {len(paths)} documented specialist configurations.")


if __name__ == "__main__":
    main()
