#!/usr/bin/env python3
"""
setup_env.py
------------
One-shot helper that copies .env.example → .env if .env does not yet exist,
then validates that every CHANGE_ME_* placeholder has been replaced.

Usage:
    python setup_env.py          # copy + validate
    python setup_env.py --check  # validate only (fail if placeholders remain)
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent
ENV_EXAMPLE = ROOT / ".env.example"
ENV_FILE = ROOT / ".env"


def copy_example() -> None:
    if ENV_FILE.exists():
        print(f"[skip]  {ENV_FILE} already exists — not overwriting.")
        return
    shutil.copy(ENV_EXAMPLE, ENV_FILE)
    print(f"[ok]    Created {ENV_FILE} from {ENV_EXAMPLE}.")
    print("        ➜  Open .env and replace every CHANGE_ME_* value.\n")


def validate() -> list[str]:
    """Return list of lines that still contain CHANGE_ME_ placeholders."""
    if not ENV_FILE.exists():
        print(f"[warn]  {ENV_FILE} not found — run without --check first.")
        return []
    flagged: list[str] = []
    for i, line in enumerate(ENV_FILE.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#") or not stripped:
            continue
        if "CHANGE_ME_" in line:
            flagged.append(f"  line {i:4d}: {line}")
    return flagged


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap .env for Investment Agent")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Only validate; do not copy .env.example",
    )
    args = parser.parse_args()

    if not args.check:
        copy_example()

    flagged = validate()
    if flagged:
        print(f"[warn]  {len(flagged)} placeholder(s) still need to be filled in:")
        print("\n".join(flagged))
        if args.check:
            sys.exit(1)
    else:
        print("[ok]    .env looks good — no CHANGE_ME_ placeholders found.")


if __name__ == "__main__":
    main()
