"""Fail if a Python file has more than 300 lines. Runs in pre-commit and CI.

pre-commit passes the staged files; without arguments it checks every tracked .py file.
"""

import subprocess
import sys
from pathlib import Path

MAX_LINES = 300


def tracked_python_files() -> list[str]:
    result = subprocess.run(["git", "ls-files", "*.py"], capture_output=True, text=True, check=True)
    return result.stdout.split()


def main(paths: list[str]) -> int:
    too_long = 0
    for path in paths or tracked_python_files():
        lines = len(Path(path).read_text().splitlines())
        if lines > MAX_LINES:
            print(f"{path}: {lines} lines (max {MAX_LINES}). Split it by responsibility.")
            too_long += 1
    return 1 if too_long else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
