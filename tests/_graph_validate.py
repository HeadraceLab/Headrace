"""Test support for headrace graph validate: the samples of docs/graph-json/, a file written from data, and one run of
the command line with its exit code and standard output (standard error kept for the usage errors)."""
import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Any, Tuple

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "docs" / "graph-json" / "samples" / "export"
READER = ROOT / "docs" / "graph-json" / "samples" / "reader"


def sample(name: str) -> Any:
    """The export sample of the project name, as data"""
    return json.loads((EXPORTS / f"{name}.json").read_text(encoding="utf-8"))


def write(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def run_all(*argv: str) -> Tuple[int, str, str]:
    """(exit code, standard output, standard error) of `headrace <argv>`"""
    from headrace import cli
    out, err, saved = io.StringIO(), io.StringIO(), sys.argv
    sys.argv = ["headrace", *argv]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main()
    finally:
        sys.argv = saved
    return code, out.getvalue(), err.getvalue()


def run(*argv: str) -> Tuple[int, str]:
    """(exit code, standard output) of `headrace <argv>`; standard error must be empty"""
    code, out, err = run_all(*argv)
    assert err == "", err
    return code, out
