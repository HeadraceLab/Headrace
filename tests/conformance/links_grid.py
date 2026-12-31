"""The grid of the stream links-named (queue row AZ14-2, the designer's entry 2 B of 2026-12-04): every entry point that
says what a check did not look at, by the state of a symbolic link in the project.

A row: a link state (STATES: a small project with one link, made by its function), with the path the entry points are
asked about. A column: an entry point (ENTRIES), whose answer is cut to what it says of the files checked, the files
not checked and the links (its projection). Run as a script, it records every cell's projection into
links_grid_main.json beside it (it was run on main f65cd425, before the stream's code):

    PYTHONPATH=<tree>/src python tests/conformance/links_grid.py --record

The test (tests/test_links_named_grid.py) holds every cell of a row the ruling does not change at its recorded value,
and every cell of a changed row at the recorded value with the change the ruling names (CHANGED there)."""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Callable, Dict

if __name__ == "__main__":  # run as a script: the tests directory on the path, as pytest's rootdir puts it
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from conformance.entry_calls import cli, recorded, tool  # noqa: E402

RECORD = Path(__file__).parent / "links_grid_main.json"
CODE = "def f():\n    return 1\n"


def _real(root: Path, at: str = "real") -> None:
    (root / at).mkdir(parents=True, exist_ok=True)
    (root / at / "a.py").write_text(CODE, encoding="utf-8")


def _link(root: Path, rel: str, target: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, root / rel)


def _rules(root: Path, text: str) -> None:
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")


def _empty(root: Path) -> None:
    """The designer's example: a project that holds nothing but the link src to its sources outside it"""
    shutil.rmtree(root / "app")
    _real(root.parent, "real")
    _link(root, "src", "../real")


# A state: (what it makes in a project that holds app/main.py and pyproject.toml, with ../outside/o.py beside it; the
# path the entry points are asked about)
STATES: Dict[str, tuple] = {
    "no link": (lambda root: None, "."),
    "a directory inside": (lambda root: (_real(root), _link(root, "src", "real")), "."),
    "a directory outside": (lambda root: _link(root, "ext", "../outside"), "."),
    "a directory outside, absolute": (lambda root: _link(root, "ext", str(root.parent / "outside")), "."),
    "nowhere": (lambda root: _link(root, "gone", "nowhere"), "."),
    "a loop": (lambda root: _link(root, "loop", "loop"), "."),
    "a loop of two": (lambda root: (_link(root, "a", "b"), _link(root, "b", "a")), "."),
    "two levels deep": (lambda root: _link(root, "pkg/sub/l", "../../../outside"), "."),
    "the only sources": (_empty, "."),
    "a file inside": (lambda root: (_real(root), _link(root, "f.py", "real/a.py")), "."),
    "a file outside": (lambda root: _link(root, "fo.py", "../outside/o.py"), "."),
    "a file nowhere": (lambda root: _link(root, "d.py", "missing.py"), "."),
    "under an ignored directory": (lambda root: ((root / ".gitignore").write_text("vendor/\n", encoding="utf-8"),
                                                 _link(root, "vendor/l", "../../outside")), "."),
    "ignored itself": (lambda root: ((root / ".gitignore").write_text("ext\n", encoding="utf-8"),
                                     _link(root, "ext", "../outside")), "."),
    "under a default exclusion": (lambda root: _link(root, "node_modules/l", "../../outside"), "."),
    "named as a default exclusion": (lambda root: _link(root, "node_modules", "../outside"), "."),
    "hidden": (lambda root: _link(root, ".ext", "../outside"), "."),
    "under .git": (lambda root: _link(root, ".git/l", "../../outside"), "."),
    "outside the scope": (lambda root: (_rules(root, "scope:\n  - 'app/**'\n"), _link(root, "lib/l", "../../outside")),
                          "."),
    "inside the scope": (lambda root: (_rules(root, "scope:\n  - 'app/**'\n"), _link(root, "app/l", "../../outside")),
                         "."),
    "below the target": (lambda root: _link(root, "app/l", "../../outside"), "app"),
    "beside the target": (lambda root: (_link(root, "lib/l", "../../outside")), "app"),
    "named as the path": (lambda root: (_real(root), _link(root, "src", "real")), "src"),
    # Round 2 (the designer's reading 8: a link is counted unless the scan enters its target)
    "inside, the target ignored": (lambda root: ((root / ".gitignore").write_text("gen/\n", encoding="utf-8"),
                                                 _real(root, "gen/sub"), _link(root, "src", "gen/sub")), "."),
    "inside, the target under a default exclusion": (lambda root: (_real(root, "node_modules/pkg"),
                                                                   _link(root, "src", "node_modules/pkg")), "."),
    "inside, the target outside the scope": (lambda root: (_rules(root, "scope:\n  - 'app/**'\n"), _real(root, "lib"),
                                                           _link(root, "app/l", "../lib")), "."),
    "inside, a chain of two": (lambda root: (_real(root), _link(root, "b", "real"), _link(root, "a", "b")), "."),
    "inside, a chain to an excluded target": (lambda root: (_real(root, "node_modules/pkg"),
                                                            _link(root, "b", "node_modules/pkg"), _link(root, "a", "b")),
                                              "."),
    "inside, the target exempt": (lambda root: (_rules(root, "exemptions:\n  - pattern: 'gen/**'\n    reason: generated\n"),
                                                _real(root, "gen"), _link(root, "src", "gen")), "."),
    "the project root": (lambda root: _link(root, "self", "."), "."),
    "the parent of the root": (lambda root: _link(root, "up", ".."), "."),
}


def make(base: Path, state: str) -> Path:
    """A fresh project of the state under base (base/proj, with base/outside beside it); its root"""
    root = base / "proj"
    (root / "app").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "app" / "main.py").write_text(CODE, encoding="utf-8")
    (base / "outside").mkdir()
    (base / "outside" / "o.py").write_text("def g():\n    return 2\n", encoding="utf-8")
    STATES[state][0](root)
    return root


def _clean(text: str, root: Path) -> str:
    return text.replace(str(root.parent), "<base>")


def _counts(answer: dict) -> dict:
    """What a structured directory answer says of the files and the links"""
    files = answer.get("files") or []
    return {"checked": sorted(entry["file"] for entry in files if entry.get("risk_level") != "not_checked"),
            "files_not_checked": answer.get("files_not_checked"), "summary": answer.get("summary"),
            "links_not_entered": answer.get("links_not_entered")}


def _lines(text: str) -> dict:
    """What a text for a person says: its verdict line, its count line of the files not checked, and every line that
    names a symbolic link"""
    lines = [line.strip().lstrip("-* ").strip() for line in text.splitlines()]
    verdict = next((line for line in lines if "Verdict" in line), None)
    return {"verdict": verdict, "count": next((line for line in lines if " not checked (" in line
                                               and "Verdict" not in line), None),
            "links": [line.split("**: ", 1)[-1] for line in lines if "the scan did not enter" in line
                      and "Verdict" not in line]}


def _cli(fmt: str, command: str = "check") -> Callable:
    def call(root: Path, target: str):
        (code, out), side = recorded(cli, root, command, target, "--format", fmt)
        if fmt == "json":
            answer = json.loads(out)
            if command == "report":  # its summary is the deprecated object; the verdict is the result's sentence
                answer = {**answer, "summary": answer["summary"]["verdict"]}
            return {"exit": code, **_counts(answer)}
        if fmt == "sarif":
            run = json.loads(out)["runs"][0]["invocations"][0]
            notes = [note["message"]["text"] for note in run["toolExecutionNotifications"]
                     if "symbolic link" in note["message"]["text"]]
            return {"exit": code, **_counts(run["properties"]), "notes": notes}
        warned = [line for line in side["stderr"].splitlines() if "symbolic link" in line or "no python" in line
                  or "no code files" in line]
        return {"exit": code, **_lines(out), "stderr": warned}
    return call


def _check_project(detail) -> Callable:
    def call(root: Path, target: str):
        answer = recorded(tool, root, "check_project", {"path": target, **({"detail": detail} if detail else {})})[0]
        return _counts(answer)
    return call


def _scan_project(root: Path, target: str):
    answer = recorded(tool, root, "scan_project", {})[0]
    return {"warnings": answer.get("warnings")}


def _baseline(root: Path, target: str):
    (code, out), side = recorded(cli, root, "baseline", target)
    return {"exit": code, "stderr": [line for line in side["stderr"].splitlines() if "symbolic link" in line
                                     or "no python" in line]}


ENTRIES: Dict[str, Callable] = {
    "cli.check.text": _cli("text"), "cli.check.markdown": _cli("markdown"), "cli.check.json": _cli("json"),
    "cli.check.sarif": _cli("sarif"), "cli.report.json": _cli("json", "report"),
    "cli.report.markdown": _cli("markdown", "report"), "mcp.check_project": _check_project("full"),
    "mcp.check_project.summary": _check_project(None), "mcp.scan_project": _scan_project, "cli.baseline": _baseline,
}


def cell(base: Path, state: str, entry: str):
    """The projection of the answer of entry over a fresh project of state, made under base (emptied first)"""
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    root = make(base, state)
    found = ENTRIES[entry](root, STATES[state][1])
    return json.loads(_clean(json.dumps(found), root))


def record() -> Dict:
    with tempfile.TemporaryDirectory() as directory:
        return {state: {entry: cell(Path(directory) / "cell", state, entry) for entry in ENTRIES} for state in STATES}


if __name__ == "__main__" and sys.argv[1:] == ["--record"]:
    RECORD.write_text(json.dumps(record(), indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
