#!/usr/bin/env python3
"""Write the rules files of the example projects under examples/ from the program.

Usage (from the repository root):
    python3 scripts/write_example_rules.py [--examples DIR]

For each example project, examples/<template>/project/, the script copies the project without its .headrace into a
temporary directory, runs `headrace init --template <template> .` there with the Headrace of this working tree (its src/,
as a program: the script imports nothing of Headrace) and the interpreter running the script, and writes what init wrote
into the project's .headrace: a file that differs is written, a file init no longer writes is removed, and a directory
there (the cache a check leaves) is left alone. One line names each file written or removed; nothing is printed when the
committed files are already what init writes. tests/test_write_example_rules.py holds the committed files to it, and
tests/test_examples.py holds the examples themselves. --examples names another directory of examples (for the tests)."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TREE = Path(__file__).resolve().parent.parent
EXAMPLES = TREE / "examples"
COMMAND = "python3 scripts/write_example_rules.py"
RULES_DIR = ".headrace"


def templates(examples: Path) -> list:
    """The templates that have an example project: the directories of examples/ with a project/"""
    return sorted(path.name for path in examples.iterdir() if (path / "project").is_dir())


def _left_out(directory: str, names) -> set:
    """What the copy leaves out: the rules files' directory at the project's top, and the interpreter's caches"""
    top = Path(directory).name == "project"
    return {name for name in names if name == "__pycache__" or (top and name == RULES_DIR)}


def init_output(project: Path, template: str, work: Path) -> dict:
    """file name -> contents of each file `headrace init --template <template>` writes into .headrace of a copy of
    project, made below work"""
    copy = Path(tempfile.mkdtemp(dir=work)) / "project"
    shutil.copytree(project, copy, ignore=_left_out)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join(filter(None, [str(TREE / "src"), os.environ.get("PYTHONPATH")])))
    run = subprocess.run([sys.executable, "-m", "headrace", "init", "--template", template, "."], cwd=copy, env=env,
                         capture_output=True, text=True)
    if run.returncode != 0:
        raise SystemExit(f"headrace init --template {template} failed in a copy of {project}:\n{run.stderr}")
    return {path.name: path.read_bytes() for path in sorted((copy / RULES_DIR).iterdir()) if path.is_file()}


def write(project: Path, files: dict) -> list:
    """Make the files of project/.headrace those of files; the lines that name what was written and removed"""
    rules_dir = project / RULES_DIR
    rules_dir.mkdir(exist_ok=True)
    lines = []
    for name, data in files.items():
        target = rules_dir / name
        if not target.is_file() or target.read_bytes() != data:
            target.write_bytes(data)
            lines.append(("wrote", target))
    for target in sorted(rules_dir.iterdir()):
        if target.is_file() and target.name not in files:
            target.unlink()
            lines.append(("removed", target))
    return [f"{verb} {target.relative_to(project.parents[2]).as_posix()}" for verb, target in lines]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--examples", type=Path, default=EXAMPLES, help="the directory of the examples")
    args = parser.parse_args(argv)
    args.examples = args.examples.resolve()
    with tempfile.TemporaryDirectory() as work:
        for template in templates(args.examples):
            project = args.examples / template / "project"
            for line in write(project, init_output(project, template, Path(work))):
                print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
