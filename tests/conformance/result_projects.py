"""The scratch projects of list 2 (the fields of a check result) and the runs of every entry point over them.

Variants of one Python project, each giving a condition of a conditional field one value:
- plain: a file that does not pass (src/case.py: a naming warning, a dangerous call at error, a missing test file, in
  no layer), one that passes (src/fine.py), one too long (src/grow.py), a layer violation (src/views/show.py), and
  three files no check runs for (AZL-49): one exempt from every check (src/legacy.py, listed among a directory's
  files as not checked), one of a language the project does not check (src/tool.rs, counted in a directory's
  unread_sources) and a minified one (src/bundle.min.js, which a directory's result does not name);
- limits: the same without the layer violation, with a size limit of the Python family (languages.python) and an
  entry of size.overrides for src/case.py, so that thresholds carries sources, overrides and override, and a
  directory by_family;
- multi: the plain project with a Go and an R sub-project, and an artifact outside r.artifacts (a project
  finding), so that a directory's result carries languages, subprojects and project_findings (directory only);
- lenient: the plain project with the enforcement layer off, so that safe_write writes a file that does not pass;
- nesting: the plain project with size.max_nesting: 1 and Go named beside Python, src/case.py holding a function
  nested two levels deep and src/gen.go a generated Go file, so that thresholds carries max_nesting, src/case.py a
  nesting finding and a directory a note that begins "nesting depth" (the designer's answer 24; the lead's ruling on
  q24b's question: a variant of its own, the other variants and their pins unchanged); its src/grow.py has 42 lines,
  within the range above the limit of 40, so that its size finding carries within_range (design A);
- opinion: the plain project with a second opinion that is required, on a host that has enabled nothing (the
  designer's answer 40): every checked file carries Headrace's own finding of the kind second_opinion with its source,
  the note of an opinion that was not given and the field second_opinion (decides true for src/fine.py, which passes
  without it); a file no check runs for carries the field with the state not_asked. No program is started;
- baseline: the plain project with a baseline written by `headrace baseline`, after which src/grow.py grew, so that its
  size finding is worsened (was) and its test-file finding known; src/case.py was at src/origin.py when the baseline
  was taken and is at its path again, so that its result is judged as src/origin.py (baseline.moved_from).
Each entry point is called once per variant and file (module-scoped fixtures call run_variant)."""
from pathlib import Path
from typing import Dict

import yaml

from conformance.entry_calls import cli, recorded
from conformance.result_calls import DIRECTORY, ONE_FILE

RULES = {
    "layers": [{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]},
               {"name": "repositories", "pattern": "src/repositories/**"}],
    "size": {"max_file_lines": 40},
    "forbidden_patterns": {"dangerous_calls": True, "severity": "error"},
    "exemptions": [{"pattern": "src/legacy.py", "reason": "kept as it is"}],
}
LIMITS = {"languages": {"python": {"size": {"max_function_lines": 30}}},
          "size": {"max_file_lines": 40, "overrides": [{"pattern": "src/case.py", "max_file_lines": 45,
                                                        "reason": "the case of the conformance tests"}]}}
FILES = {
    "src/case.py": "def BadName(text):\n    return eval(text)\n",
    "src/fine.py": "def fine_value():\n    return 1\n",
    "tests/test_fine.py": "from src.fine import fine_value\n\n\ndef test_fine_value():\n    assert fine_value() == 1\n",
    "src/grow.py": "".join(f"VALUE_{i} = {i}\n" for i in range(45)),
    "src/repositories/store.py": "def load():\n    return 1\n",
    "src/views/show.py": "from src.repositories.store import load\n\n\ndef show():\n    return load()\n",
    "src/legacy.py": "def OldName(text):\n    return eval(text)\n",
    "src/tool.rs": "pub fn tool() -> i32 {\n    1\n}\n",
    "src/bundle.min.js": "var a=1;" * 400 + "\n",
}
# multi: the plain project with a Go and an R sub-project and an artifact outside r.artifacts (a project finding)
MULTI_FILES = {"svc/go.mod": "module example.com/svc\n\ngo 1.21\n", "svc/main.go": "package main\n\nfunc main() {}\n",
               "ana/DESCRIPTION": "Package: ana\nVersion: 0.1\n",
               "ana/R/model.R": "fit_model <- function() {\n  1\n}\n",
               "ana/plot.png": "x"}
MULTI_RULES = {"r": {"artifacts": {"allowed": ["ana/data/**"]}}}
# detected: multi with scan.detect_by_files true, so src/tool.rs makes rust a project language marked detected beside
# the named go and r and the last-line python (language_marks; the designer's answer 31)
DETECTED_RULES = {**MULTI_RULES, "scan": {"detect_by_files": True}}
# lenient: the enforcement layer off, so safe_write writes a file that does not pass
LENIENT_RULES = {"enforcement": {"enabled": False}}
# nesting: a nesting limit, a function over it and a file whose functions are not measured (answer 24)
NESTING_RULES = {"language": ["python", "go"], "size": {"max_file_lines": 40, "max_nesting": 1}}
NESTING_FILES = {"src/case.py": "def BadName(text):\n    if text:\n        if text:\n            return eval(text)\n"
                                "    return None\n",
                 "src/gen.go": "// Code generated by hand. DO NOT EDIT.\npackage src\n\nfunc gen() {\n}\n",
                 # within the range above the file limit of 40 (design A: up to 44 lines), an info with within_range
                 "src/grow.py": "".join(f"VALUE_{i} = {i}\n" for i in range(42))}
GROWN = "".join(f"VALUE_{i} = {i}\n" for i in range(60))
# opinion: a second opinion named and required, nothing enabled (answer 40)
OPINION_RULES = {"second_opinion": {"command": ["tools/second-opinion", "--strict"], "name": "reviewer",
                                    "required": True}}
VARIANTS = ("plain", "limits", "baseline", "multi", "lenient", "detected", "nesting", "opinion")
DIRECTORY_ONLY = ("multi", "detected")
CHECKED = ("src/case.py", "src/fine.py", "src/grow.py")  # the files every one-file entry point is called for
# The files no check runs for, which every one-file entry point is called for too (safe_write writes the exempt and
# the minified one and refuses the Rust file, no code file of a Python project)
NOT_CHECKED = ("src/legacy.py", "src/tool.rs", "src/bundle.min.js")
# The writes safe_write does not make, which the entry points that write (and the reference) are called for too: the
# write policy refuses an extension it does not write, a hidden path and a path outside the project (action
# "rejected"); the file system refuses a file in a directory that cannot be written (action "failed"); a content that
# cannot be encoded as UTF-8 is refused before any check (action "failed" too, kind "unencodable")
REFUSED = ("src/notes.cfg", ".hidden/x.py", "../outside.py")
FAILED = ("ro/x.py",)
WRITE_TARGETS = {"src/notes.cfg": "name = value\n", ".hidden/x.py": "def hidden_value():\n    return 3\n",
                 "../outside.py": "def outside_value():\n    return 4\n", "ro/x.py": "def ro_value():\n    return 5\n",
                 "src/odd.py": "def OddName(items):\n    total = sum(items)\n    return eval(str(total))\n"}
WRITING = ("api.safe_write", "api.safe_write_file", "api.safe_write.force", "mcp.safe_write", "api.check_file")
# A write whose content cannot be encoded as UTF-8 (AZL-54): the file holds a content that does not pass (a body of
# its own, so that no other file's result changes), and the entry points that write are given it with a lone
# surrogate added (the reference reads the file as it is)
UNENCODABLE = {"src/odd.py": "\ud800"}
WRITE_KINDS = {**{rel: "rejected" for rel in REFUSED}, **{rel: "failed" for rel in FAILED},
               **{rel: "unencodable" for rel in UNENCODABLE}}


def build(base: Path, variant: str, writes: bool = False) -> Path:
    root = base / variant
    rules = dict(RULES)
    rules.update({"limits": LIMITS, "multi": MULTI_RULES, "lenient": LENIENT_RULES,
                  "detected": DETECTED_RULES, "nesting": NESTING_RULES, "opinion": OPINION_RULES}.get(variant, {}))
    files = {rel: text for rel, text in FILES.items() if variant != "limits" or rel != "src/views/show.py"}
    files.update(MULTI_FILES if variant in ("multi", "detected") else {})
    files.update(NESTING_FILES if variant == "nesting" else {})
    for rel, text in {".headrace/rules.yaml": yaml.safe_dump(rules, sort_keys=False), **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if variant == "baseline":
        (root / "src" / "case.py").rename(root / "src" / "origin.py")
        cli(root, "baseline")
        (root / "src" / "origin.py").rename(root / "src" / "case.py")
        (root / "src" / "grow.py").write_text(GROWN, encoding="utf-8")
    if writes:  # the targets of the writes safe_write does not make, the read-only directory last
        for rel, text in WRITE_TARGETS.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "ro").chmod(0o555)  # run_variant gives the permission back when its calls end
    return root


def run_variant(base: Path, variant: str, builder=build, called=CHECKED + NOT_CHECKED) -> Dict:
    """{"file": {(entry point, rel): output}, "directory": {entry point: output}} of the variant; the one-file
    entry points each in a fresh copy of the project (pre-commit makes it a repository, safe_write may write); and
    under "side" the same keys with what each call printed to standard error, the exit codes of its commands and the
    listing of .headrace/ after it (side_outputs); under "envelope" the same keys with the whole result of each MCP tool
    call (entry_calls.tool), which base_outputs.collect does not read. builder(base, variant, writes) makes the project (the projects of the
    state grid, conformance.states, have a builder of their own) and called are the files the one-file entry points
    are called for"""
    found: Dict = {"file": {}, "directory": {}, "side": {"file": {}, "directory": {}},
                   "envelope": {"file": {}, "directory": {}}}
    root = builder(base / "dir", variant)
    for name, call in DIRECTORY.items():
        found["directory"][name], side = recorded(call, root)
        found["side"]["directory"][name] = side_outputs(side, root)
        found["envelope"]["directory"][name] = side["envelope"]
    for name, call in ({} if variant in DIRECTORY_ONLY else ONE_FILE).items():
        writes = name in WRITING
        copy = builder(base / name.replace(".", "_"), variant, writes)
        try:
            for rel in called + (tuple(WRITE_KINDS) if writes else ()):
                added = UNENCODABLE.get(rel, "") if name != "api.check_file" else ""
                found["file"][(name, rel)], side = recorded(
                    call, copy, rel, (copy / rel).read_text(encoding="utf-8") + added)
                found["side"]["file"][(name, rel)] = side_outputs(side, copy)
                found["envelope"]["file"][(name, rel)] = side["envelope"]
        finally:  # the read-only directory gets its permission back, also when a call fails, so pytest can remove it
            if writes:
                (copy / "ro").chmod(0o755)
    return found


def headrace_listing(root: Path) -> list:
    """The paths under root/.headrace, relative and sorted, a directory ending in a slash"""
    held = root / ".headrace"
    return sorted(f"{path.relative_to(held).as_posix()}{'/' if path.is_dir() else ''}" for path in held.rglob("*")) \
        if held.is_dir() else []


def side_outputs(side: Dict, root: Path) -> Dict:
    """What a call printed to standard error, the exit codes of its commands (absent when it ran none) and the files
    under .headrace/ after it"""
    found = {"stderr": side["stderr"], ".headrace": headrace_listing(root)}
    if side["exit"]:
        found["exit"] = side["exit"]
    return found


_RUNS: Dict = {}


def run_all(tmp_path_factory) -> Dict:
    """variant -> run_variant of every variant, run once in the session and shared by the test modules"""
    if not _RUNS:
        base = tmp_path_factory.mktemp("results")
        _RUNS.update({variant: run_variant(base / variant, variant) for variant in VARIANTS})
    return _RUNS
