"""The differential grid of the presets and of the writers of a rules file (stream class-methods-rules; rounds 2 and
3): every writer alone and every ordered pair of writers, the second running in what the first left, over every project
state the briefs enumerate; the answers of a checkout recorded as data, so that a test can compare the tree's answers
with main's.

    python -I tests/conformance/preset_grid.py --src <checkout>/src --scratch <dir> --out <file.json> [--workers 4]

writes the record gzipped and compact (write_record: each distinct answer once, each cell its key and the answer's
index; read_record reads it); tests/conformance/preset_grid_main.json.gz is the record of main (0dac9fca; the same answers as on 465ac826), and
tests/test_preset_grid_against_main.py runs the grid on the tree and compares.

- STATES: no rules file; the shared file alone (without the key, with the key by hand, as init of main wrote it with
  the shared 20, with a languages.python section with and without the key); Python's file alone (with and without the
  key); both files (the family's file with the key, without it, with only another size key; an empty family file
  beside a languages.python section); a project with no Python file (with and without a shared file); a size.overrides
  entry and an overrides entry that write the key. Round 3 adds the states the second review found outside the grid:
  the shared file read-only (READ_ONLY), the pair already there (a languages.python section beside Python's file), the
  rules named by config_path / --config in another directory (ELSEWHERE), Python's file that cannot be read (bad YAML,
  a list), languages.python that is no mapping, and Python-level limits written by hand at 10, 30 and 60.
- WRITERS: headrace init (plain, --template strict, --template relaxed, relaxed with --single-file, --force plain and with
  each preset); RuleUI's apply_template (strict, relaxed), reset_config, save_config(load_config()), update_config (of
  another limit, and of the limit of methods per class) and import_config (a JSON file with the shared limit and a
  languages.python entry); generate_rules (plain, relaxed and strict), its answer written as returned into the rules
  file in use.
- A cell is a state and a sequence of writers: none (the state as it is), one writer, or an ordered pair.
An answer is what a person or a program reads of the cell: each writer's own answer (init's exit code and the lines
that name a rules file or are an error or a note, RuleUI's return value, generate_rules' size and languages and its
notes), headrace rules check's exit code and its error and warning lines, Python's limit of methods per class for
pkg/a.py and the finding of its class of 25 methods, and the rules files as written (their mappings), from which the
test asks the limit of each of the seven families (main has no such function)."""
import argparse
import contextlib
import io
import itertools
import json
import os
import shutil
import subprocess
import sys

PY = "class A:\n" + "".join(f"    def m{n}(self):\n        return {n}\n" for n in range(25))
TS = "export class B {\n  a(): number {\n    return 1;\n  }\n}\n"
PLAIN = "size:\n  max_file_lines: 400\n"
SECTION = "languages:\n  python:\n    size:\n      max_class_methods: {}\n"  # Python's limit by hand
# name: (the shared file's text or None, Python's family file's text or None, whether the project has a Python file)
STATES = {
    "no rules file": (None, None, True),
    "shared without the key": (PLAIN, None, True),
    "shared with the key by hand": ("size:\n  max_file_lines: 400\n  max_class_methods: 30\n", None, True),
    "shared as init of main wrote it": ("layers: []\nsize:\n  max_file_lines: 500\n  max_function_lines: 50\n"
                                        "  max_class_methods: 20\n", None, True),
    "shared with a languages.python section with the key": (
        PLAIN + "languages:\n  python:\n    size:\n      max_class_methods: 40\n", None, True),
    "shared with a languages.python section without the key": (
        PLAIN + "languages:\n  python:\n    naming:\n      classes: PascalCase\n", None, True),
    "python's file alone with the key": (None, "size:\n  max_class_methods: 30\n", True),
    "python's file alone without the key": (None, "naming:\n  classes: PascalCase\n", True),
    "both files, the family's with the key": (PLAIN, "size:\n  max_class_methods: 30\n", True),
    "both files, the family's without the key": (PLAIN, "naming:\n  classes: PascalCase\n", True),
    "both files, the family's with only another size key": (PLAIN, "size:\n  max_file_lines: 300\n", True),
    "an empty family file beside a languages.python section": (
        PLAIN + "languages:\n  python:\n    naming:\n      classes: PascalCase\n", "{}\n", True),
    "no python file, no rules file": (None, None, False),
    "no python file, shared without the key": (PLAIN, None, False),
    "a size.overrides entry writes the key": (
        "size:\n  max_file_lines: 400\n  overrides:\n  - pattern: pkg/**\n    max_class_methods: 30\n", None, True),
    "an overrides entry writes the key": (
        PLAIN + "overrides:\n- pattern: pkg/**\n  max_class_methods: 30\n", None, True),
    # round 3: the states of the second review (H1, H2, H3, M2, M3)
    "shared read-only": (PLAIN, None, True),
    "shared read-only, python's file 10 by hand": (PLAIN, "size:\n  max_class_methods: 10\n", True),
    "pair there: section 40 and file 30": (PLAIN + SECTION.format(40), "size:\n  max_class_methods: 30\n", True),
    "pair there: section 40 and file naming": (PLAIN + SECTION.format(40), "naming:\n  classes: PascalCase\n", True),
    "rules elsewhere, python's file without the key": (PLAIN, "naming:\n  classes: PascalCase\n", True),
    "rules elsewhere, python's file with the key": (PLAIN, "size:\n  max_class_methods: 30\n", True),
    "python's file cannot be read": (PLAIN, "size: [\n", True),
    "python's file a list": (PLAIN, "- size\n", True),
    "languages.python a list": (PLAIN + "languages:\n  python:\n  - naming\n", None, True),
    "python's file 10 by hand": (PLAIN, "size:\n  max_class_methods: 10\n", True),
    "python's file 60 by hand": (PLAIN, "size:\n  max_class_methods: 60\n", True),
    "languages.python 10 by hand": (PLAIN + SECTION.format(10), None, True),
    "languages.python 30 by hand": (PLAIN + SECTION.format(30), None, True),
    "languages.python 60 by hand": (PLAIN + SECTION.format(60), None, True),
}
READ_ONLY = ("shared read-only", "shared read-only, python's file 10 by hand")  # the shared file chmod 444
ELSEWHERE = ("rules elsewhere, python's file without the key", "rules elsewhere, python's file with the key")
OTHER_DIR = "conf"  # the rules of an ELSEWHERE state: conf/rules.yaml (config_path, --config), no .headrace
IMPORTED = {"size": {"max_file_lines": 400, "max_class_methods": 25},
            "languages": {"python": {"naming": {"classes": "PascalCase"}}}}
WRITERS = ("init", "init strict", "init relaxed", "init relaxed single-file", "init force", "init force strict",
           "init force relaxed", "ui strict", "ui relaxed", "ui reset", "ui save load", "ui update",
           "ui update classes", "ui import", "generate", "generate relaxed", "generate strict")
INIT_OPTIONS = {"init": (), "init strict": ("--template", "strict"), "init relaxed": ("--template", "relaxed"),
                "init force": ("--force",),
                "init relaxed single-file": ("--template", "relaxed", "--single-file"),
                "init force strict": ("--force", "--template", "strict"),
                "init force relaxed": ("--force", "--template", "relaxed")}
NOT_WRITTEN = ("notes", "proposals", "layer_inference")  # the keys of generate_rules' answer that are no rules


def sequences():
    return [()] + [(one,) for one in WRITERS] + list(itertools.product(WRITERS, repeat=2))


def cell_key(state: str, sequence) -> str:
    return f"{state} | {' then '.join(sequence) or 'nothing'}"


def _make(scratch: str, index: int, state: str) -> str:
    shared, family, python = STATES[state]
    root = os.path.join(scratch, f"p{index}")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, "pkg" if python else "web"))
    with open(os.path.join(root, "pkg/a.py" if python else "web/b.ts"), "w", encoding="utf-8") as handle:
        handle.write(PY if python else TS)
    directory = OTHER_DIR if state in ELSEWHERE else ".headrace"
    for name, text in (("rules.yaml", shared), ("rules.python.yaml", family)):
        if text is not None:
            os.makedirs(os.path.join(root, directory), exist_ok=True)
            with open(os.path.join(root, directory, name), "w", encoding="utf-8") as handle:
                handle.write(text)
    if state in READ_ONLY:
        os.chmod(os.path.join(root, directory, "rules.yaml"), 0o444)
    return root


def _config_path(root: str):
    """The rules file named by config_path / --config in an ELSEWHERE state, else None (<project>/.headrace)"""
    path = os.path.join(root, OTHER_DIR, "rules.yaml")
    return path if os.path.isdir(os.path.join(root, OTHER_DIR)) else None


def _cli(root: str, *argv) -> tuple:
    from headrace import cli
    old, cwd = sys.argv, os.getcwd()
    sys.argv = ["headrace", *argv]
    out = io.StringIO()
    try:
        os.chdir(root)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = cli.main()
            except SystemExit as stop:
                code = stop.code
    finally:
        sys.argv = old
        os.chdir(cwd)
    return code, out.getvalue()


def _lines(text: str, root: str, keep) -> list:
    shown = text.replace(os.path.realpath(root), "<root>").replace(root, "<root>")
    return [line.rstrip() for line in shown.splitlines() if keep(line)]


def _init_line(line: str) -> bool:
    return ".headrace/" in line or line.startswith(("error", "warning", "note")) or "family" in line


def write(root: str, writer: str) -> dict:
    """Run writer in the project root; its own answer"""
    if writer in INIT_OPTIONS:
        code, text = _cli(root, "init", *INIT_OPTIONS[writer], root)
        return {"exit": code, "lines": _lines(text, root, _init_line)}
    if writer.startswith("generate"):
        import yaml
        from headrace import Headrace
        config_path = _config_path(root)
        try:
            answer = Headrace(root, config_path=config_path).generate_rules(
                template=writer.split()[1] if " " in writer else None)
        except Exception as error:  # an answer of the cell, as a person reads it
            return {"raised": type(error).__name__}
        rules = {key: value for key, value in answer.items() if key not in NOT_WRITTEN}
        target = config_path or os.path.join(root, ".headrace", "rules.yaml")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        try:
            with open(target, "w", encoding="utf-8") as handle:
                handle.write(yaml.safe_dump(rules, sort_keys=False))
        except OSError as error:  # a read-only rules file: the proposal is not written
            return {"size": answer.get("size"), "languages": answer.get("languages"), "notes": answer.get("notes"),
                    "written": type(error).__name__}
        return {"size": answer.get("size"), "languages": answer.get("languages"), "notes": answer.get("notes")}
    from headrace.rule_ui import RuleUI
    ui = RuleUI(root)
    try:
        if writer in ("ui strict", "ui relaxed"):
            return {"ok": ui.apply_template(writer.split()[1])}
        if writer == "ui reset":
            return {"ok": ui.reset_config()}
        if writer == "ui save load":
            return {"ok": ui.save_config(ui.load_config())}
        if writer == "ui update classes":
            return {"ok": ui.update_config({"size": {"max_class_methods": 25}})}
        if writer == "ui import":
            path = root + ".import.json"
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(IMPORTED, handle)
            return {"ok": ui.import_config(path)}
        return {"ok": ui.update_config({"size": {"max_function_lines": 70}})}
    except Exception as error:
        return {"raised": type(error).__name__}


def measure(root: str) -> dict:
    """What is in effect after the writers: rules check, Python's limit and finding, the rules files as written"""
    import yaml
    from headrace import Headrace
    config_path = _config_path(root)
    code, text = _cli(root, "rules", "check", root, *(("--config", config_path) if config_path else ()))  # the
    # option after the path: the argparse of Python 3.10 and 3.11 takes no positional after an option of a subcommand
    answer = {"rules check": {"exit": code, "lines": _lines(text, root, lambda line: line.startswith(
        ("error", "warning")))}}
    files = {}
    for lead, folder in (("", ".headrace"), (OTHER_DIR + "/", OTHER_DIR)):
        directory = os.path.join(root, folder)
        for name in sorted(os.listdir(directory)) if os.path.isdir(directory) else ():
            if name.startswith("rules") and name.endswith(".yaml"):
                with open(os.path.join(directory, name), encoding="utf-8") as handle:
                    text = handle.read()
                try:
                    files[lead + name] = yaml.safe_load(text)
                except yaml.YAMLError:  # a file that cannot be read, as written
                    files[lead + name] = {"unreadable": text}
    answer["files"] = files
    if not os.path.exists(os.path.join(root, "pkg", "a.py")):  # a project with no Python file: the class is put
        os.makedirs(os.path.join(root, "pkg"), exist_ok=True)   # there after the writers, to ask Python's limit
        with open(os.path.join(root, "pkg", "a.py"), "w", encoding="utf-8") as handle:
            handle.write(PY)
    result = Headrace(root, config_path=config_path).check_file("pkg/a.py")
    answer["python"] = {"limit": result.thresholds.get("max_class_methods"),
                        "findings": [v.message for v in result.violations if "methods (" in v.message]}
    return answer


def run_cell(scratch: str, index: int, state: str, sequence) -> dict:
    root = _make(scratch, index, state)
    try:
        writers = [write(root, writer) for writer in sequence]
        return {"writers": writers, **measure(root)}
    finally:
        shutil.rmtree(root, ignore_errors=True)
        if os.path.exists(root + ".import.json"):
            os.remove(root + ".import.json")


def run(src: str, scratch: str, states) -> dict:
    sys.path.insert(0, src)
    os.makedirs(scratch, exist_ok=True)
    found = {}
    for state in states:
        for index, sequence in enumerate(sequences()):
            found[cell_key(state, sequence)] = run_cell(scratch, index, state, sequence)
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", required=True)
    parser.add_argument("--scratch", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--states", nargs="*")
    parser.add_argument("--commit", default="", help="the commit the checkout of --src is (for the record)")
    args = parser.parse_args()
    if args.states:
        cells = run(os.path.abspath(args.src), args.scratch, args.states)
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(cells, handle, indent=0, sort_keys=True)
        return 0
    names = list(STATES)
    groups = [names[index::args.workers] for index in range(args.workers)]
    workers = []
    for index, group in enumerate(groups):
        part = f"{args.out}.{index}"
        workers.append((part, subprocess.Popen(
            [sys.executable, "-I", os.path.abspath(__file__), "--src", args.src, "--scratch",
             os.path.join(args.scratch, str(index)), "--out", part, "--states", *group])))
    cells = {}
    for part, worker in workers:
        if worker.wait() != 0:
            raise SystemExit(f"preset_grid: a worker failed ({part})")
        with open(part, encoding="utf-8") as handle:
            cells.update(json.load(handle))
        os.remove(part)
    commit = args.commit or subprocess.run(["git", "-C", os.path.dirname(os.path.abspath(args.src)), "rev-parse",
                                            "--short=8", "HEAD"], capture_output=True, text=True).stdout.strip()
    write_record(args.out, commit, cells)
    return 0


def write_record(path: str, commit: str, cells: dict) -> None:
    """The record, compact and gzipped: each distinct answer once (answers), each cell its key and the index of its
    answer (cells); written without a time stamp or a file name, so that the same answers give the same bytes"""
    import gzip
    answers, index = [], {}
    for key in sorted(cells):
        text = json.dumps(cells[key], sort_keys=True, separators=(",", ":"))
        if text not in index:
            index[text] = len(answers)
            answers.append(text)
    body = json.dumps({"recorded_on": commit, "answers": [json.loads(text) for text in answers],
                       "cells": {key: index[json.dumps(cells[key], sort_keys=True, separators=(",", ":"))]
                                 for key in sorted(cells)}}, sort_keys=True, separators=(",", ":"))
    with open(path, "wb") as handle:
        with gzip.GzipFile(filename="", fileobj=handle, mode="wb", mtime=0) as packed:
            packed.write(body.encode("utf-8"))


def read_record(path: str) -> tuple:
    """(the commit it was recorded on, {cell key: answer}) of a record write_record wrote"""
    import gzip
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        record = json.load(handle)
    return record["recorded_on"], {key: record["answers"][index] for key, index in record["cells"].items()}


if __name__ == "__main__":
    sys.exit(main())
