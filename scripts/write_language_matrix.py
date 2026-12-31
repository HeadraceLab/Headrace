#!/usr/bin/env python3
"""Write docs/LANGUAGES.md, the language-by-check matrix with the engine of every cell, from the program's facts.

Usage (from the repository root):
    python3 scripts/write_language_matrix.py

The script runs `python -m headrace.core_language_matrix` with the Headrace of this working tree (its src/, as a program:
the script imports nothing of Headrace) and the interpreter running the script, and writes what it prints into
docs/LANGUAGES.md when the file differs, with one line naming it; nothing is printed when the committed document is
already what the program prints. tests/test_write_language_matrix.py holds the committed document to it."""
import os
import subprocess
import sys
from pathlib import Path

TREE = Path(__file__).resolve().parent.parent
DOCUMENT = TREE / "docs" / "LANGUAGES.md"
COMMAND = "python3 scripts/write_language_matrix.py"


def program_output() -> str:
    """What docs/LANGUAGES.md is to hold: the output of the program's matrix module"""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join(filter(None, [str(TREE / "src"), os.environ.get("PYTHONPATH")])))
    run = subprocess.run([sys.executable, "-m", "headrace.core_language_matrix"], cwd=TREE, env=env,
                         capture_output=True, text=True, encoding="utf-8")
    if run.returncode != 0:
        raise SystemExit(f"python -m headrace.core_language_matrix failed:\n{run.stderr}")
    return run.stdout


def main() -> int:
    text = program_output()
    if not DOCUMENT.is_file() or DOCUMENT.read_text(encoding="utf-8") != text:
        DOCUMENT.write_bytes(text.encode("utf-8"))
        print(f"wrote {DOCUMENT.relative_to(TREE).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
