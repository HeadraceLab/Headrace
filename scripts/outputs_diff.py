"""The outputs of the conformance projects that differ between two checkouts, as text, each with the entry of the head's
tests/conformance/announced.json it matches, or "unannounced" (guard 2 of the systemic guards).

    python scripts/outputs_diff.py <base worktree> <head worktree> [--all]

Both sides run the head's conformance projects (tests/conformance of <head>) with their own program (<side>/src), in
the interpreter that runs this script; the environment (with the tree-sitter extra or without) is that interpreter's.
Each differing output is printed with its changed lines; a line that no pattern of its entries allows is marked
"stray". --all prints the texts of announced outputs too (default: their changed lines only up to 40 per output).
The last line gives the count of differing outputs and of those unannounced or with stray lines, then how many
outputs were compared and the commit of each checkout (the gate's base checkout is the merge base).
The frozen table (tests/conformance/second_opinion_base.json) must be the base's: the merge into main writes it.
Exit 0 when every difference is announced and has no stray line, 1 otherwise, 2 on a usage error.
"""
import difflib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def _texts(side: Path, head: Path, scratch: Path) -> dict:
    out = scratch / f"{side.name}-{abs(hash(str(side)))}.json"
    env = {**os.environ, "PYTHONPATH": f"{side / 'src'}{os.pathsep}{head / 'tests'}", "TMPDIR": str(scratch)}
    for name in ("HEADRACE_PROJECT", "HEADRACE_CONFIG", "HEADRACE_LANGUAGE", "HEADRACE_AUTO_SENSING",
                 "HEADRACE_STRUCTURED_RESULTS", "HEADRACE_EXTERNAL_COMMANDS"):
        env.pop(name, None)
    subprocess.run([sys.executable, str(head / "tests" / "conformance" / "base_outputs.py"), str(out), "--text"],
                   env=env, check=True, cwd=str(scratch))
    return json.loads(out.read_text(encoding="utf-8"))


def _commit(side: Path) -> str:
    done = subprocess.run(["git", "-C", str(side), "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else "not a git checkout"


def main(argv) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    base, head = Path(argv[1]).resolve(), Path(argv[2]).resolve()
    sys.path.insert(0, str(head / "tests"))
    from conformance.announced import load, matching, stray_lines
    entries = load(head / "tests" / "conformance" / "announced.json")
    with tempfile.TemporaryDirectory() as scratch:
        before, after = _texts(base, head, Path(scratch)), _texts(head, head, Path(scratch))
    bad = 0
    compared = set(before) | set(after)
    differing = sorted(key for key in compared if before.get(key) != after.get(key))
    for key in differing:
        found = matching(key, entries)
        old, new = before.get(key), after.get(key)
        if old is not None and new is not None:
            found = [entry for entry in found if not entry.get("new_only")]
        stray = stray_lines(old or "", new or "", found) if found else []
        name = ", ".join(entry["id"] for entry in found) or "unannounced"
        state = "new" if old is None else "gone" if new is None else "differs"
        bad += not found or bool(stray)
        print(f"== {key} ({state}): {name}" + (f"; {len(stray)} stray lines" if stray else ""))
        lines = [line for line in difflib.unified_diff((old or "").splitlines(), (new or "").splitlines(), lineterm="",
                                                       n=0) if not line.startswith(("---", "+++", "@@"))]
        shown = lines if "--all" in argv or not found or stray else lines[:40]
        for line in shown:
            print(("  stray " if line in stray else "        ") + line)
    frozen = Path("tests") / "conformance" / "second_opinion_base.json"
    if (base / frozen).read_bytes() != (head / frozen).read_bytes():  # written by the merge into main alone
        print(f"{frozen} differs from the base's: a branch does not write it, merge-to-main does")
        bad += 1
    print(f"{len(differing)} outputs differ; {bad} unannounced or with stray lines; {len(compared)} outputs compared, "
          f"the base {_commit(base)} against the head {_commit(head)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
