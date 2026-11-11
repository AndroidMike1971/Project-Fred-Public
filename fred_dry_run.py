"""Command-line launcher for Project Fred dry-run production planning."""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
sys.path.insert(0, str(SRC))

from project_fred.dry_run import run_dry_run


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python fred_dry_run.py <completed-template.txt>")
        return 2

    source_path = Path(sys.argv[1])

    if not source_path.is_file():
        print(f"Source file not found: {source_path}")
        return 2

    text = source_path.read_text(encoding="utf-8")
    print(run_dry_run(text))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
