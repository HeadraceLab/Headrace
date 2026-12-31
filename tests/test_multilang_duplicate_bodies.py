"""The duplicate body check across sub-projects, the whole path with tree-sitter (multi-language design, section 7.2;
part of test 53): in a TypeScript repository with two Go modules, the scan hashes the Go bodies, and a body copied into
the other module is reported with the other file written "path:line (sub-project root)"; within one module the message
is as today."""
from pathlib import Path

import pytest

from headrace import Headrace

pytest.importorskip("tree_sitter", reason="the duplicate body check of Go files needs the tree-sitter extra")
pytest.importorskip("tree_sitter_go", reason="the duplicate body check of Go files needs the tree-sitter extra")

BODY = ("func {name}(path string) int {{\n"
        "\ttotal := 0\n"
        "\tfor i := 0; i < len(path); i++ {{\n"
        "\t\tif path[i] == '/' {{\n"
        "\t\t\ttotal += i * 3\n"
        "\t\t}}\n"
        "\t}}\n"
        "\treturn total\n"
        "}}\n")
FILES = {
    "package.json": "{}\n", "tsconfig.json": "{}\n", "web/a.ts": "export const a = 1;\n",
    "pkg/a/go.mod": "module example.com/a\n\ngo 1.21\n",
    "pkg/a/config.go": "package a\n\n" + BODY.format(name="Load"),
    "pkg/a/sub/other.go": "package sub\n\n" + BODY.format(name="Parse"),
    "pkg/b/go.mod": "module example.com/b\n\ngo 1.21\n",
    "pkg/b/config.go": "package b\n\n" + BODY.format(name="Read"),
    ".headrace/rules.yaml": "test_presence:\n  enabled: false\nduplication:\n  content:\n    min_lines: 3\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def test_a_duplicate_body_in_another_sub_project_names_it(tmp_path):
    guard = Headrace(str(_write(tmp_path, FILES)))
    assert guard.languages == ("typescript", "go")
    messages = [v.message for v in guard.check_file("pkg/a/config.go").violations if v.type == "duplicate_content"]
    assert len(messages) == 1, messages
    assert "pkg/b/config.go:3 (sub-project pkg/b)" in messages[0]
    assert "pkg/a/sub/other.go:3" in messages[0] and "pkg/a/sub/other.go:3 (" not in messages[0]
