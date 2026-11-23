"""Create only the explicitly labeled API transport network, without changing others."""

import json
import subprocess

NAME = "ria-market-data-v1"
LABEL = "com.ria.boundary"


def main() -> None:
    inspected = subprocess.run(
        ["docker", "network", "inspect", "--format", "{{json .Labels}}", NAME],
        capture_output=True,
        text=True,
        check=False,
    )
    if inspected.returncode == 0:
        labels = json.loads(inspected.stdout) or {}
        if labels.get(LABEL) != "market-data":
            raise SystemExit("Network name is already owned elsewhere; no changes made")
        print("Kept existing RIA market API transport network")
        return
    if (
        "not found" not in inspected.stderr.lower()
        and "no such network" not in inspected.stderr.lower()
    ):
        raise SystemExit("Cannot inspect Docker networking; start Docker and retry")
    subprocess.run(
        ["docker", "network", "create", "--label", LABEL + "=market-data", NAME],
        check=True,
        capture_output=True,
        text=True,
    )
    print("Created isolated RIA market API transport network")


if __name__ == "__main__":
    main()
