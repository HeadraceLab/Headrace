"""Helpers shared by tests/test_rust_duplication.py and tests/test_rust_duplication_platforms.py: writing a
Rust project, its duplicate findings and the files a name is reported in."""
import os
import time


def _write(tmp_path, files, rules=""):
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    if "Cargo.toml" not in files:
        (root / "Cargo.toml").write_text('[package]\nname = "app"\n', encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules + "test_presence:\n  enabled: false\n", encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def _dups(result):
    return [(v.line, v.message) for v in result.violations if v.type == "duplication"]


def _both(guard, rel):
    code = (guard.project_path / rel).read_text(encoding="utf-8")
    return [_dups(guard.check_file(rel)), _dups(guard.check_new_code(rel, code))]


def _function(name, others):
    return f"function name '{name}' is already defined in other files: {others}"


def _class(name, others):
    return f"class name '{name}' is already defined in other files: {others}"
