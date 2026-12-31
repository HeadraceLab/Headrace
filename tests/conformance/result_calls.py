"""How each entry point of conformance.results is called for one file or for a directory, and where its result is
found in what it returns: a dictionary for the structured outputs, the text for the others."""
import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from conformance.entry_calls import cli, git_staged, inside, quiet, tool


def cut_record() -> Optional[Tuple[type, Callable]]:
    """(the program's record of a cut, the function that gives it as JSON carries it), or None when the program under
    test has no such record. The harness is run against a program older than itself (conformance/base_outputs.py: the
    base of a gate or a pregate runs the head's harness with its own src), and a program from before design K3 has no
    result_notes.Cut: there no value is one, so its absence is read as that and nothing else. The ImportError is
    caught here and nowhere else"""
    try:
        from headrace.result_notes import Cut
        from headrace.core_result_json import skip
    except ImportError:
        return None
    return Cut, skip


def _plain(value: Any) -> Any:
    """A result object as a dictionary of its attributes (its violations as theirs), as JSON would carry it (a note
    that is a str subclass with attributes, such as core_language_notes.NotMadeNote, as its text)"""
    if isinstance(value, str):
        return str(value)
    cut = cut_record()
    if cut is not None and isinstance(value, cut[0]):  # the record of a cut, as JSON carries it (core_result_json.skip)
        return cut[1](value)
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if hasattr(value, "__dict__") and not isinstance(value, type):
        return {key: _plain(item) for key, item in vars(value).items() if not key.startswith("_")}
    return value


def _api(method: str) -> Callable:
    def call(root: Path, rel: str, code: str):
        from headrace import Headrace
        with inside(root):
            guard = quiet(Headrace, str(root))
            args = {"check_file": (rel,), "check_file_incremental": (rel,), "check_new_code": (rel, code),
                    "auto_check": (rel, code), "check_bytes": (rel, code.encode("utf-8"))}[method]
            return _plain(quiet(getattr(guard, method), *args))
    return call


def _layer(method: str) -> Callable:
    def call(root: Path, rel: str, code: str):
        from headrace import Headrace
        from headrace.enforcement import get_enforcement
        with inside(root):
            layer = quiet(get_enforcement, str(root), guard=quiet(Headrace, str(root)))
            args = (rel, code) if method in ("check_before_write", "safe_write") else (rel,)
            return _plain(quiet(getattr(layer, method), *args))
    return call


def read_sarif(text: str) -> Dict:
    """check --format sarif read back as the result it renders (headrace.cli_sarif): the invocation's properties, the
    notifications without a location as skipped_checks, and each result as a violation"""
    from urllib.parse import unquote
    from headrace.cli_sarif import LEVELS
    severity = {level: name for name, level in LEVELS.items()}
    run = json.loads(text)["runs"][0]
    invocation = run["invocations"][0]
    found = dict(invocation["properties"])
    found["skipped_checks"] = [item["message"]["text"] for item in invocation["toolExecutionNotifications"]
                               if "locations" not in item]
    # the records of cuts, each the properties of the notification of its line (headrace.cli_sarif)
    found["skips"] = [{**item["properties"], "note": item["message"]["text"]}
                      for item in invocation["toolExecutionNotifications"] if "locations" not in item
                      and "properties" in item]
    violations = []
    for result in run["results"]:
        message, _, suggestion = result["message"]["text"].partition("\nSuggestion: ")
        physical = (result.get("locations") or [{}])[0].get("physicalLocation", {})
        violation = {"type": result["ruleId"], "severity": severity[result["level"]], "message": message,
                     "line": physical.get("region", {}).get("startLine", 0),
                     "file": unquote(physical.get("artifactLocation", {}).get("uri", "")), "suggestion": suggestion,
                     **result.get("properties", {})}
        if "baselineState" in result:
            violation["baseline"] = ("known" if result["baselineState"] == "unchanged"
                                     else "worsened" if "was" in violation else "new")
        violations.append(violation)
    found["violations"] = violations
    # The notifications of the files not checked: those the answer marks not checked (a directory's files, or the
    # file itself), each saying why in its text: the answer's summary for one file, and in a directory a summary of
    # the program's forms that names the file with its reason (core_not_checked.not_checked_reason; review F9). When
    # they differ, the fields that say which files were not checked and why are not read back, so that the cells of
    # files, risk_level and summary fail
    from headrace.core_not_checked import not_checked_reason
    directories = {item["path"] for item in found.get("directories_not_entered") or ()}  # (named, design K5 L1)
    located = {unquote(item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]): item["message"]["text"]
               for item in invocation["toolExecutionNotifications"] if "locations" in item}
    located = {path: text for path, text in located.items() if path not in directories}
    entries = found.get("files", [found])
    said = all(not_checked_reason({"file": file, "summary": text}) for file, text in located.items())
    if "files" not in found and located:
        said = said and list(located.values()) == [found.get("summary")]
    if set(located) != {entry.get("file") for entry in entries if entry.get("risk_level") == "not_checked"} or not said:
        for key in ("files", "risk_level") + (("summary",) if "files" not in found else ()):
            found.pop(key, None)
    return found


def _cli_file(fmt: str, command: str = "check") -> Callable:
    def call(root: Path, rel: str, code: str):
        text = cli(root, command, rel, "--format", fmt)[1]
        if fmt == "sarif":
            return read_sarif(text)
        if fmt != "json":
            return text
        return json.loads(text)  # report's answer of one file gives the result's fields at its top level
    return call


def _pre_commit(root: Path, rel: str, code: str):
    git_staged(root, ".headrace", forced=(rel,))
    return cli(root, "pre-commit", "--staged")[1]


def _pre_commit_worktree(root: Path, rel: str, code: str):
    """pre-commit without --staged: the file is staged empty and holds its content in the working tree"""
    (root / rel).write_text("", encoding="utf-8")
    git_staged(root, ".headrace", forced=(rel,))
    (root / rel).write_text(code, encoding="utf-8")
    return cli(root, "pre-commit")[1]


def _forced(root: Path, rel: str, code: str):
    """EnforcementLayer.safe_write(..., force=True): no pre-write check, the same answer builder"""
    from headrace import Headrace
    from headrace.enforcement import get_enforcement
    with inside(root):
        layer = quiet(get_enforcement, str(root), guard=quiet(Headrace, str(root)))
        return _plain(quiet(layer.safe_write, rel, code, force=True))


def _safe_write_file(root: Path, rel: str, code: str):
    from headrace import safe_write_file
    with inside(root):
        return _plain(quiet(safe_write_file, rel, code, str(root)))


def _api_naming(root: Path, rel: str, code: str):
    """Headrace.check_naming returns a list of violations: read as the violations of an answer"""
    from headrace import Headrace
    with inside(root):
        return {"violations": _plain(quiet(quiet(Headrace, str(root)).check_naming, code, rel))}


def _mcp(name: str) -> Callable:
    def call(root: Path, rel: str, code: str):
        args = {"check_file": {"file_path": rel}, "check_new_code": {"file_path": rel, "code": code},
                "pre_flight_check": {"file_path": rel, "code": code},
                "enforcement_check": {"file_path": rel, "content": code},
                "safe_write": {"file_path": rel, "content": code}, "check_naming": {"file_path": rel, "code": code},
                "check_dependency": {"source": rel, "target": "os"}}[name]
        return tool(root, name, args)
    return call


ONE_FILE: Dict[str, Callable] = {
    "api.check_file": _api("check_file"), "api.check_new_code": _api("check_new_code"),
    "api.check_bytes": _api("check_bytes"), "api.check_file_incremental": _api("check_file_incremental"),
    "api.auto_check": _api("auto_check"), "api.check_before_write": _layer("check_before_write"),
    "api.check_after_write": _layer("check_after_write"), "api.safe_write": _layer("safe_write"),
    "api.safe_write_file": _safe_write_file, "api.check_naming": _api_naming, "api.safe_write.force": _forced,
    "cli.check.json": _cli_file("json"), "cli.check.text": _cli_file("text"),
    "cli.check.markdown": _cli_file("markdown"), "cli.check.sarif": _cli_file("sarif"),
    "cli.report.json": _cli_file("json", "report"),
    "cli.report.markdown": _cli_file("markdown", "report"), "cli.report.html": _cli_file("html", "report"),
    "cli.pre-commit": _pre_commit, "cli.pre-commit.worktree": _pre_commit_worktree,
    **{f"mcp.{name}": _mcp(name) for name in ("check_file", "check_new_code", "pre_flight_check", "enforcement_check",
                                              "safe_write", "check_naming", "check_dependency")},
}


def _cli_dir(fmt: str, command: str) -> Callable:
    def call(root: Path):
        text = cli(root, command, ".", "--format", fmt)[1]
        return json.loads(text) if fmt == "json" else read_sarif(text) if fmt == "sarif" else text
    return call


def _check_project(detail) -> Callable:
    """The MCP tool check_project over the project: its summary (the default) or detail full"""
    def call(root: Path):
        return tool(root, "check_project", {"detail": detail} if detail else {})
    return call


DIRECTORY: Dict[str, Callable] = {
    "cli.check.json": _cli_dir("json", "check"), "cli.check.text": _cli_dir("text", "check"),
    "cli.check.markdown": _cli_dir("markdown", "check"), "cli.check.sarif": _cli_dir("sarif", "check"),
    "cli.report.json": _cli_dir("json", "report"),
    "cli.report.markdown": _cli_dir("markdown", "report"), "cli.report.html": _cli_dir("html", "report"),
    "mcp.check_project": _check_project("full"), "mcp.check_project.summary": _check_project(None),
}

MISSING = object()


def value_at(result: Any, path: str) -> Any:
    """The value of the field path in a structured result; for a field of the violations (violations[].x) or of the
    files (files[].x), the list of its values, MISSING where an entry lacks it; MISSING when absent"""
    if not isinstance(result, dict):
        return MISSING
    head, _, rest = path.partition(".")
    if head.endswith("[]"):
        entries = result.get(head[:-2], MISSING)
        if not isinstance(entries, list) or not entries:
            return MISSING
        return [value_at(entry, rest) for entry in entries]
    value = result.get(head, MISSING)
    return value if not rest or value is MISSING else value_at(value, rest)


def present(value: Any, on_some: bool = False) -> bool:
    """Whether value_at found the field: for a key of each violation or file, on every entry (on_some: on one)"""
    if value is MISSING:
        return False
    if isinstance(value, list) and value and any(v is MISSING for v in value):
        return on_some and any(v is not MISSING for v in value)
    return True


def key_paths(result: Any, prefix: str = "") -> set:
    """Every field path of a structured result, nested mappings and lists of mappings included"""
    found = set()
    if isinstance(result, dict):
        for key, value in result.items():
            path = f"{prefix}{key}"
            found.add(path)
            if isinstance(value, dict):
                found |= key_paths(value, f"{path}.")
            elif isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
                for item in value:
                    found |= key_paths(item, f"{path}[].")
    return found
