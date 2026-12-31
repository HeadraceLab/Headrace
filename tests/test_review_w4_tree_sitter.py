"""Names and imports on the tree-sitter path (the tree-sitter part of review round 2, W4-5 and W4-6).

- tree-sitter reports byte offsets: names must come out right even when the source contains non-ASCII characters
  (e.g. Chinese comments);
- JS/TS imports always go through extract_js_imports (including export ... from, dynamic import() and require()),
  with the same result whether or not tree-sitter is installed.

Independent of whether tree-sitter is installed: uses stand-in nodes with the tree-sitter interface, and cross-checks
once with the real parser when tree-sitter is installed.
"""
from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import TSFileResult, TreeSitterParser

# CJK fixture: a comment of three-byte UTF-8 characters moves byte offsets away from character offsets
JS = ('// 中文注释：说明这个模块的用途\n'
      'import { x } from "./lib";\n'
      'export function hello(n) {\n'
      '  return n;\n'
      '}\n'
      'class Foo {}\n'
      'export * from "./util";\n')


class FakeNode:
    def __init__(self, data, node_type, text, children=(), occurrence=0):
        start = -1
        for _ in range(occurrence + 1):
            start = data.index(text.encode("utf-8"), start + 1)
        self.type = node_type
        self.start_byte = start
        self.end_byte = start + len(text.encode("utf-8"))
        self.start_point = (data.count(b"\n", 0, self.start_byte), 0)
        self.end_point = (data.count(b"\n", 0, self.end_byte), 0)
        self.children = list(children)
        # the rest of the interface the walks read (the class walk: ts_class_walk)
        self.is_named, self.has_error, self.is_missing, self.parent = True, False, False, None
        self.named_children = self.children

    def child_by_field_name(self, name):
        return None


class FakeTree:
    def __init__(self, root_node):
        self.root_node = root_node


class FakeJsParser:
    """Returns the syntax tree of the JS snippet through the tree-sitter interface (byte offsets)"""

    def parse(self, data):
        func = FakeNode(data, "function_declaration", "function hello(n) {\n  return n;\n}",
                        [FakeNode(data, "identifier", "hello")])
        cls = FakeNode(data, "class_declaration", "class Foo {}", [FakeNode(data, "identifier", "Foo")])
        imp = FakeNode(data, "import_statement", 'import { x } from "./lib";', [FakeNode(data, "string", '"./lib"')])
        root = FakeNode(data, "program", data.decode("utf-8"), [imp, func, cls])
        return FakeTree(root)


def _check(result):
    assert [f["name"] for f in result.functions] == ["hello"]
    assert result.functions[0]["line"] == 3 and result.functions[0]["length"] == 3
    assert [c["name"] for c in result.classes] == ["Foo"]
    assert "./lib" in [i["module"] for i in result.imports]


def test_names_use_byte_offsets_with_non_ascii_source():
    parser = TreeSitterParser(use_worker=False)  # the in-process extraction, as the worker process runs it
    parser._parsers = dict(parser._parsers, javascript=FakeJsParser())
    _check(parser.parse_file("a.js", JS))


def test_real_tree_sitter_names_with_non_ascii_source():
    parser = TreeSitterParser()
    if "javascript" not in parser.get_supported_languages():
        return  # tree-sitter not installed: covered by the stand-in tests above
    _check(parser.parse_file("a.js", JS))


class FakeTreeSitter:
    """A parser that only recognizes import statements and misses export ... from and require"""

    def is_available(self):
        return True

    def supports_file(self, path):
        return True

    def parse_file(self, path, content):
        return TSFileResult(path=path, language="javascript",
                            functions=[{"name": "hello", "line": 3, "length": 3}], classes=[{"name": "Foo"}],
                            imports=[{"module": "./lib"}])


def test_javascript_imports_do_not_depend_on_tree_sitter(tmp_path):
    (tmp_path / "a.js").write_text(JS + "const u = require('./req');\nimport('./dyn');\n", encoding="utf-8")
    plain = ProjectScanner(tmp_path, "javascript", gitignore=None)
    plain._use_tree_sitter = False
    with_ts = ProjectScanner(tmp_path, "javascript", gitignore=None)
    with_ts._ts_parser, with_ts._use_tree_sitter = FakeTreeSitter(), True
    expected = ["./lib", "./util", "./req", "./dyn"]
    assert plain.scan()["imports"]["a.js"] == expected
    result = with_ts.scan()
    assert result["imports"]["a.js"] == expected
    entry = result["files"][0]
    assert entry["functions"] == ["hello"] and entry["function_lines"] == {"hello": 3}
    assert entry["top_level_functions"] == ["hello"]
