"""The committed copy of the tools' answers to every unusable value of the table of tool arguments
(tool_answers.json beside this file): each case of each row and the unknown argument of each tool through the server, and
each sentence of sync_export's export location rule, in the trial project of the conformance list. tests/test_conformance_tool_defaults.py
holds the program to it, so that a sentence the table states (and the resolver builds from it) cannot change unnoticed.
Masked: the trial project's and the outside file's paths, and the file system's words after "invalid path: " (they
differ between Python versions). After a deliberate change of an answer, regenerate it from the repository root with:

    PYTHONPATH=src python tests/conformance/tool_answers.py
"""
import json
import re
import sys
import tempfile
from pathlib import Path

FILE = Path(__file__).with_name("tool_answers.json")
REGENERATE = "PYTHONPATH=src python tests/conformance/tool_answers.py"
# A value for each sentence of the export location rule: the baseline, not under .headrace/, not .json, enforcement.json,
# the cache directory, the place the external graph.json is read from
EXPORT_LOCATIONS = (".headrace/baseline.json", "out.json", ".headrace/x.txt", ".headrace/enforcement.json",
                    ".headrace/cache/x.json", ".headrace/external-graph.json")


def _text(response: dict, base: Path) -> str:
    text = response["result"]["content"][0]["text"] if "result" in response else json.dumps(response)
    text = text.replace(str(base.resolve()), "<base>").replace(str(base), "<base>")
    return re.sub(r"invalid path: [^\"]*", "invalid path: <reason>", text)


def answers(base: Path) -> dict:
    """{label: answer text} in a trial project made under base"""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from conformance import tool_arguments as listed
    from conformance.tool_calls import call
    from headrace import Headrace
    for rel, text in listed.PROJECT.items():
        (base / "project" / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / "project" / rel).write_text(text, encoding="utf-8")
    (base / "outside").mkdir(exist_ok=True)
    (base / "outside" / "x.py").write_text("x = 1\n", encoding="utf-8")
    guard, found = Headrace(str(base / "project")), {}

    def required(tool, but=""):
        return {row.name: listed.good(tool, row.name) for row in listed.ROWS
                if row.tool == tool and row.required and row.name != but}
    for row in listed.ROWS:
        for case in row.cases:
            args = {**required(row.tool, row.name), row.name: listed.good(row.tool, row.name)}
            if case == listed.MISSING:
                del args[row.name]
            else:
                args[row.name] = listed.unusable(row, case, str(base / "outside" / "x.py"))
            found[f"{row.key} | {case}"] = _text(call(guard, row.tool, args)[0], base)
    for value in EXPORT_LOCATIONS:  # each sentence of sync_export's export location rule
        found[f"sync_export.output_path | {value}"] = _text(call(guard, "sync_export", {"output_path": value})[0], base)
    for tool in listed.TOOL_NAMES:
        found[f"{tool} | unknown argument"] = _text(call(guard, tool, {**required(tool), "zz_unknown": 1})[0], base)
    return found


def serialised(base: Path) -> str:
    return json.dumps(answers(base), indent=1, ensure_ascii=True, sort_keys=True) + "\n"


if __name__ == "__main__":
    work = Path(__file__).resolve().parents[2] / "build"  # the repository's own build folder, ignored by Git
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as folder:
        FILE.write_text(serialised(Path(folder)), encoding="utf-8")
    print(f"wrote {FILE}")
