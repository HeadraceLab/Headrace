"""Every output of every entry point on the conformance projects, as a digest per output (test 1 of the second
opinion's design: a project whose rules name no command sees nothing of it, byte for byte).

collect(base) runs every variant of conformance.result_projects through every entry point of a file and of a
directory (run_all, shared with the other conformance tests of a session) and adds, per variant, the outputs that are
no check result: `rules check` in both formats, the MCP tool enforcement_status and the server's instructions. Each
output is made independent of the run (the temporary directory, the package's directory, a timestamp) and stored as
the SHA-256 of its canonical form.

second_opinion_base.json beside this file holds the digests of the program at the commit the second opinion was
built on, one table per environment (environment(): with the tree-sitter extra and without). It is written by running
this module, once with an interpreter of each environment, with the search path on a checkout of that program:

    PYTHONPATH=<a checkout of the base>/src:<that checkout>/tests python tests/conformance/base_outputs.py <out.json>

Under guard 2 of the systemic guards a branch never writes it: a branch that changes an output on purpose names the
change in tests/conformance/announced.json (tests/test_second_opinion_no_command.py holds every output to the table
or to an entry there), and only the merge into main writes the table again, this same way from the merged tree in
both environments, and empties announced.json in the merge commit. The tables were made on macOS.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict

FROZEN = Path(__file__).parent / "second_opinion_base.json"
# Other frozen records of the suite, held as outputs (guard 2): they change only with an announcement (queue entry
# frozen-invariants-file-guard: init's invariants frozen from main)
FROZEN_FILES = ("tests/init_invariants_main.json",)
_TIMESTAMP = re.compile(r'("timestamp": )[0-9.e+]+')
_GENERATED = re.compile(r"\b20\d\d-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?\b")
# The variants whose rules name a second opinion: no project of the base's, and none of test 1
NAMES_A_COMMAND = ("opinion",)
_PATH_LENGTH = 230  # of the directory the projects of the other outputs are built in (_padded)
_BELOW = re.compile(r"<root>[^\s\"'<)\\\\]*")
_PROJECT = re.compile(r"^(Headrace checks this project) \(.*?\) (against )", re.S)


def _independent(text: str, roots) -> str:
    """text without what differs from run to run: the directories of the run, timestamps"""
    for root in roots:
        text = text.replace(root, "<root>")
    text = _BELOW.sub("<root>", text)  # the project's own directory below it: named by the run that made it
    return _GENERATED.sub("<time>", _TIMESTAMP.sub(r"\g<1>0", text))


def canonical(output: Any, roots) -> str:
    """The text a digest is made of: the output as written (JSON, indented, for a structured one), run-independent"""
    text = output if isinstance(output, str) else json.dumps(output, sort_keys=True, ensure_ascii=False, default=str,
                                                             indent=1)
    return _independent(text, roots)


def digest(output: Any, roots) -> str:
    text = output if isinstance(output, str) else json.dumps(output, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(_independent(text, roots).encode("utf-8", "surrogatepass")).hexdigest()[:16]


def environment() -> str:
    """The name of the table of this interpreter: the outputs differ by whether the tree-sitter extra is installed
    (and by nothing else of the interpreter: the versions from 3.10 to 3.15 give the same digests)"""
    import importlib.util
    return "tree-sitter" if importlib.util.find_spec("tree_sitter") else "own"


def _roots(base: Path):
    """The spellings of the run's directories, longest first: the temporary directory with and without its links
    resolved, and the directory of the package"""
    import headrace
    found = {str(base), os.path.realpath(base), str(Path(headrace.__file__).resolve().parent),
             str(Path(headrace.__file__).parent)}
    return sorted(found, key=len, reverse=True)


def _others(root: Path) -> Dict[str, Any]:
    """The outputs of a project that are no check result, each with its side outputs under "<name>|side" (see
    _sides)"""
    from conformance.entry_calls import cli, instructions, recorded, tool
    from conformance.result_projects import side_outputs
    calls = {"rules check": lambda: cli(root, "rules", "check")[1],
             "rules check json": lambda: cli(root, "rules", "check", "--format", "json")[1],
             "enforcement_status": lambda: tool(root, "enforcement_status", {}),
             # the SARIF log as written (the check results read back from it are compared with the others): its
             # rules and their indexes (milestone 9 of the second opinion)
             "check sarif": lambda: cli(root, "check", ".", "--format", "sarif")[1],
             "instructions": lambda: _PROJECT.sub(r"\1 \2", instructions(root), count=1)}
    found: Dict[str, Any] = {}
    for name, call in calls.items():
        found[name], side = recorded(call)
        found[f"{name}|side"] = side_outputs(side, root)
    return found


# init's last lines depend on the host, not on the program: whether a headrace-mcp is on this host's PATH, and where
# (cli_init: "the MCP server found on PATH, ...: <path>" and a client configuration with that path, or "the MCP
# server: write the absolute path of headrace-mcp ..." when none is); a Mac with an installed tool and a container
# without one differ there for the base and the head alike. Those lines are one placeholder; every line before them
# and the files init writes are compared as written
_MCP_LINES = re.compile(r"^the MCP server.*\Z", re.S | re.M)
_MCP_SHOWN = "<the MCP server's lines: they depend on whether headrace-mcp is on this host's PATH>\n"


def _writers(root: Path) -> Dict[str, Any]:
    """The outputs of the commands that write a project's files, run on a project of their own: init (its output and
    the files it writes) and then baseline (its output and its file; the second review of the second opinion), each
    command with its side outputs under "<name>|side"
    """
    from conformance.entry_calls import cli, recorded
    from conformance.result_projects import side_outputs
    (code, out), side = recorded(cli, root, "init")
    found: Dict[str, Any] = {"init": (code, _MCP_LINES.sub(_MCP_SHOWN, out)), "init|side": side_outputs(side, root)}
    found["init files"] = {rel: (root / rel).read_text(encoding="utf-8")
                           for rel in (".headrace/rules.yaml", ".headrace/enforcement.json") if (root / rel).is_file()}
    found["baseline"], side = recorded(cli, root, "baseline")
    found["baseline|side"] = side_outputs(side, root)
    held = root / ".headrace" / "baseline.json"
    found["baseline file"] = re.sub(r'"created": "[^"]*"', '"created": ""', held.read_text(encoding="utf-8")) \
        if held.is_file() else None  # the time it was made
    return found


def _padded(base: Path) -> Path:
    """A directory under base whose path has _PATH_LENGTH characters whatever base's length: the instructions name the
    project's directory, shortened above a length, and what they have room for depends on it"""
    return base / ("p" * max(1, _PATH_LENGTH - len(str(base)) - 1))


def collect(tmp_path_factory, as_text: bool = False) -> Dict[str, str]:
    """key -> digest of every output: "<variant>|file|<entry point>|<path>", "<variant>|directory|<entry point>" and
    "<variant>|other|<name>\"; the instructions without the project's directory, which they shorten by its length;
    as_text: the canonical text of each output in place of its digest (scripts/outputs_diff.py)"""
    from conformance.result_projects import VARIANTS, build, run_all
    runs = run_all(tmp_path_factory)
    base = tmp_path_factory.mktemp("base-outputs")
    writers = tmp_path_factory.mktemp("base-writers")
    roots = _roots(tmp_path_factory.getbasetemp())
    made = canonical if as_text else digest
    found: Dict[str, str] = {}
    for variant in (name for name in VARIANTS if name not in NAMES_A_COMMAND):
        side = runs[variant]["side"]
        for (entry, rel), output in runs[variant]["file"].items():
            found[f"{variant}|file|{entry}|{rel}"] = made(output, roots)
            found.update(_sides(f"{variant}|file|{entry}|{rel}", side["file"][(entry, rel)], roots, made))
        for entry, output in runs[variant]["directory"].items():
            found[f"{variant}|directory|{entry}"] = made(output, roots)
            found.update(_sides(f"{variant}|directory|{entry}", side["directory"][entry], roots, made))
        for place in (_others(build(_padded(base), variant)), _writers(build(writers / variant, variant))):
            for name, output in place.items():
                if name.endswith("|side"):
                    found.update(_sides(f"{variant}|other|{name[:-5]}", output, roots, made))
                else:
                    found[f"{variant}|other|{name}"] = made(output, roots)
    found.update(_states(tmp_path_factory, made, roots))
    found.update({f"frozen-file|{rel}": made((Path(__file__).parents[2] / rel).read_text(encoding="utf-8"), roots)
                  for rel in FROZEN_FILES})
    return found


def _states(tmp_path_factory, made, roots) -> Dict[str, str]:
    """The outputs of the projects of the state grid (guard 1; conformance.states, the states alone), under
    "state:<name>|...", the entry points of the result table and the outputs that are no check result"""
    from conformance.states import STATES, build_state, run_states
    names = tuple(state.name for state in STATES)
    runs, base, found = run_states(tmp_path_factory, names), tmp_path_factory.mktemp("state-others"), {}
    for name in names:
        side, prefix = runs[name]["side"], f"state:{name}"
        for (entry, rel), output in runs[name]["file"].items():
            found[f"{prefix}|file|{entry}|{rel}"] = made(output, roots)
            found.update(_sides(f"{prefix}|file|{entry}|{rel}", side["file"][(entry, rel)], roots, made))
        for entry, output in runs[name]["directory"].items():
            found[f"{prefix}|directory|{entry}"] = made(output, roots)
            found.update(_sides(f"{prefix}|directory|{entry}", side["directory"][entry], roots, made))
        for other, output in _others(build_state(_padded(base) / name, name)).items():
            if other.endswith("|side"):
                found.update(_sides(f"{prefix}|other|{other[:-5]}", output, roots, made))
            else:
                found[f"{prefix}|other|{other}"] = made(output, roots)
    return found


def _sides(key: str, side: Dict[str, Any], roots, made=digest) -> Dict[str, str]:
    """The side outputs of one call as keys of their own (guard 2): "<key>|stderr", "<key>|exit" (a call that ran a
    command) and "<key>|.headrace"
    """
    return {f"{key}|{name}": made(value, roots) for name, value in side.items()}


class _Factory:
    """What collect needs of pytest's tmp_path_factory, for the run that writes the frozen file"""

    def __init__(self, base: Path):
        self.base, self.count = base, 0

    def getbasetemp(self) -> Path:
        return self.base

    def mktemp(self, name: str) -> Path:
        self.count += 1
        path = self.base / f"{name}{self.count}"
        path.mkdir(parents=True)
        return path


def main(argv) -> int:
    import tempfile
    for name in ("HEADRACE_PROJECT", "HEADRACE_CONFIG", "HEADRACE_LANGUAGE", "HEADRACE_AUTO_SENSING", "HEADRACE_PLAIN",
                 "HEADRACE_EXTERNAL_COMMANDS"):
        os.environ.pop(name, None)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
        found = collect(_Factory(Path(os.path.realpath(directory))), as_text="--text" in argv)
    out = Path(argv[1])
    if "--text" in argv:  # scripts/outputs_diff.py: the texts of this checkout's program, one file
        out.write_text(json.dumps(found, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    tables = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    tables[environment()] = found
    out.write_text(json.dumps(tables, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(found)} outputs of the environment {environment()!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
