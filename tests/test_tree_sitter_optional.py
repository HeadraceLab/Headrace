"""Optional dependency tree-sitter: once installed, every language loads and results are no worse than the regex
fallback; Python always uses the standard-library ast.

The whole module is skipped when tree-sitter is not installed; one environment in the internal test matrix has
tree-sitter installed to run it.
"""

import pytest

pytest.importorskip("tree_sitter")

from headrace.scanner import ProjectScanner  # noqa: E402
from headrace.tree_sitter_parser import TreeSitterParser  # noqa: E402


@pytest.fixture(scope="module")
def parser():
    return TreeSitterParser()


def test_typescript_and_tsx_load(parser):
    pytest.importorskip("tree_sitter_typescript")
    assert {"typescript", "tsx"} <= set(parser.get_supported_languages())
    ts = parser.parse_file("a.ts", "import { x } from './lib';\nexport function hello(n: number): number {\n  return n;\n}\nclass Foo {}\n")
    assert ts is not None
    assert [f["name"] for f in ts.functions] == ["hello"]
    assert [c["name"] for c in ts.classes] == ["Foo"]
    assert [i["module"] for i in ts.imports] == ["./lib"]
    tsx = parser.parse_file("App.tsx", "import React from 'react';\nexport function App() {\n  return <div>hi</div>;\n}\n")
    assert tsx is not None and [f["name"] for f in tsx.functions] == ["App"]
    assert [i["module"] for i in tsx.imports] == ["react"]


def test_php_loads(parser):
    pytest.importorskip("tree_sitter_php")
    assert "php" in parser.get_supported_languages()


def test_csharp_loads(parser):
    """The C# grammar of the extra, tree-sitter-c-sharp, loads under the tree-sitter name c_sharp and reads the .cs
    files"""
    pytest.importorskip("tree_sitter_c_sharp")
    assert "c_sharp" in parser.get_supported_languages()
    assert parser.supports_file("src/App/Order.cs")
    result = parser.parse_file("Order.cs", "namespace App;\npublic class Order\n{\n    public int Total() { return 1; }\n}\n")
    assert result is not None and [c["name"] for c in result.classes] == ["Order"]


def test_commonjs_require_is_an_import(parser):
    pytest.importorskip("tree_sitter_javascript")
    js = parser.parse_file("a.js", "const u = require('./util');\nimport z from \"zed\";\nfunction go() { return 1 }\n")
    assert js is not None
    assert {i["module"] for i in js.imports} == {"./util", "zed"}


def _scan(root, language, use_tree_sitter):
    scanner = ProjectScanner(root, language, gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    return scanner.scan()


def test_python_results_do_not_depend_on_tree_sitter(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text(
        "import os, sys\nfrom .mod import y\nfrom . import sibling\n\nclass K:\n    def m(self):\n        return 1\n\n"
        "def f(a):\n    if a:\n        return 2\n    return 3\n", encoding="utf-8")
    with_ts = _scan(tmp_path, "python", True)
    without_ts = _scan(tmp_path, "python", False)
    assert with_ts == without_ts
    assert with_ts["functions"]["f"]["lines"] == 4


def test_javascript_imports_not_worse_than_regex(tmp_path):
    pytest.importorskip("tree_sitter_javascript")
    (tmp_path / "app.js").write_text("const a = require('./a');\nimport b from './b';\nfunction main() { return a(b) }\n",
                                     encoding="utf-8")
    with_ts = _scan(tmp_path, "javascript", True)
    without_ts = _scan(tmp_path, "javascript", False)
    assert set(with_ts["imports"]["app.js"]) >= set(without_ts["imports"]["app.js"])
    assert "main" in with_ts["functions"]
