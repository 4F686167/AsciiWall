"""Reject static-analysis regressions against the reviewed baseline."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RUFF_BASELINE = {
    "BLE001": 10,
}

BANDIT_BASELINE = {
    ("B311", "LOW"): 14,
    ("B603", "LOW"): 6,
    ("B404", "LOW"): 3,
    ("B108", "MEDIUM"): 1,
    ("B606", "LOW"): 1,
}


def run_json(command):
    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    if result.stderr:
        print(result.stderr, file=sys.stderr)

    if result.returncode not in (0, 1):
        raise RuntimeError(
            f"Scanner failed with exit code {result.returncode}"
        )

    return json.loads(result.stdout)


def compare(name, actual, baseline):
    print(f"\n=== {name} ===")
    passed = True

    for rule in sorted(actual.keys() | baseline.keys()):
        count = actual.get(rule, 0)
        limit = baseline.get(rule, 0)
        status = "PASS" if count <= limit else "FAIL"

        print(f"{status}: {rule}: {count}/{limit}")

        if count > limit:
            passed = False

    return passed


def main():
    files = sorted(
        path.name for path in ROOT.glob("asciiwall*.py")
    )

    if len(files) < 5:
        raise RuntimeError("Expected source files are missing.")

    ruff = run_json([
        sys.executable, "-m", "ruff", "check",
        "--isolated", "--output-format", "json", *files,
    ])

    bandit = run_json([
        sys.executable, "-m", "bandit",
        "-f", "json", *files,
    ])

    if bandit.get("errors"):
        raise RuntimeError(
            f"Bandit scan errors: {bandit['errors']}"
        )

    ruff_counts = Counter(
        issue["code"] for issue in ruff
    )

    bandit_counts = Counter(
        (issue["test_id"], issue["issue_severity"])
        for issue in bandit["results"]
    )

    ruff_ok = compare("Ruff", ruff_counts, RUFF_BASELINE)
    bandit_ok = compare(
        "Bandit", bandit_counts, BANDIT_BASELINE
    )

    print(f"\nRuff findings: {sum(ruff_counts.values())}")
    print(f"Bandit findings: {sum(bandit_counts.values())}")

    if ruff_ok and bandit_ok:
        print("\nPASS: No static-analysis count regressions.")
        return 0

    print("\nFAIL: Static-analysis regression detected.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
