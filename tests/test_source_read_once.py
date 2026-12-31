"""The guard of the decoding half of line R-F (2026-12-12, ruling 10): the bytes of a source file become text in one
place, headrace.source_decoding (read_source, read_source_file), which reads them as the file's language reads them.
A search of the source (AST) finds every other place that turns bytes into text: a call of a `.decode(...)` method,
`codecs.decode(...)`, `codecs.getreader(...)`, a `.read_text(...)` method, `open(...)` / `io.open(...)` /
`codecs.open(...)` / `os.fdopen(...)` and the `.open(...)` method of any other owner (`Path.open`) without a `b` in a
literal mode (text mode), and `io.TextIOWrapper(...)`; and no call hands the source kind to the one reader's text
helper `repository_files.read_repository_text`. Each site is listed with its reason in the data file beside
this test (`_bytes_to_text_allowed.json`), one entry per site, keyed by module, function and kind; a new site fails,
and so does a stale entry.

What it does NOT see (read, not guarded): `json.loads` of bytes (it decodes them itself), `str(data, encoding)`, a
decode through a name bound elsewhere, and a mode that is not a literal."""
import ast
import json
from collections import Counter
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
ALLOWED = Path(__file__).resolve().parent / "_bytes_to_text_allowed.json"
OWN = "source_decoding.py"
KINDS = ("decode", "codecs.decode", "codecs.getreader", "read_text", "text open", "TextIOWrapper")


def _text_mode(call: ast.Call, position: int) -> bool:
    mode = call.args[position] if len(call.args) > position else next(
        (keyword.value for keyword in call.keywords if keyword.arg == "mode"), None)
    if mode is None:
        return True
    return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" not in mode.value


def _kind(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Name):
        if func.id == "open":
            return "text open" if _text_mode(call, 1) else ""
        return "TextIOWrapper" if func.id == "TextIOWrapper" else ""
    if not isinstance(func, ast.Attribute):
        return ""
    owner = func.value.id if isinstance(func.value, ast.Name) else None
    if owner == "codecs" and func.attr in ("decode", "getreader"):
        return f"codecs.{func.attr}"
    if owner in ("io", "codecs") and func.attr == "open" or owner == "os" and func.attr == "fdopen":
        return "text open" if _text_mode(call, 1) else ""
    if owner == "io" and func.attr == "TextIOWrapper":
        return "TextIOWrapper"
    if func.attr == "open" and owner != "os":  # Path.open and any other owner's open: its mode is its first argument
        return "text open" if _text_mode(call, 0) else ""
    return {"decode": "decode", "read_text": "read_text"}.get(func.attr, "")


class _Sites(ast.NodeVisitor):
    def __init__(self, module: str, found: Counter):
        self.module, self.found, self.stack = module, found, []

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()
    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Call(self, node):
        kind = _kind(node)
        if kind:
            self.found[(self.module, ".".join(self.stack) or "<module>", kind)] += 1
        self.generic_visit(node)


def sites() -> Counter:
    found: Counter = Counter()
    for path in sorted(SRC.rglob("*.py")):
        module = path.relative_to(SRC).as_posix()
        if module != OWN:
            _Sites(module, found).visit(ast.parse(path.read_text(encoding="utf-8")))
    return found


def _entries() -> list:
    return json.loads(ALLOWED.read_text(encoding="utf-8"))["entries"]


def allowed() -> Counter:
    return Counter((entry["module"], entry["function"], entry["kind"]) for entry in _entries())


def test_no_module_turns_bytes_into_text_but_the_one_place_unless_it_is_listed():
    assert sorted((sites() - allowed()).elements()) == [], \
        "decode a source file with source_decoding.read_source, or list the site with its reason"


def test_no_entry_of_the_list_is_stale():
    assert sorted((allowed() - sites()).elements()) == [], "a site that no longer decodes: remove its entry"


def test_every_entry_has_a_known_kind_and_a_reason():
    assert all(entry["kind"] in KINDS and entry["reason"].strip() for entry in _entries())


def test_a_new_reader_of_source_bytes_is_found(tmp_path):
    """The search sees a decode in a function of a module it has not seen (kills a guard that finds nothing)"""
    package = tmp_path / "headrace"
    package.mkdir()
    (package / "new_reader.py").write_text("def read(data):\n    return data.decode('utf-8', 'replace')\n",
                                           encoding="utf-8")
    globals()["SRC"], saved = package, SRC
    try:
        assert sites() == Counter({("new_reader.py", "read", "decode"): 1})
    finally:
        globals()["SRC"] = saved


def _planted(tmp_path, body: str) -> Counter:
    package = tmp_path / "headrace"
    package.mkdir()
    (package / "planted.py").write_text(body, encoding="utf-8")
    globals()["SRC"], saved = package, SRC
    try:
        return sites()
    finally:
        globals()["SRC"] = saved


@pytest.mark.parametrize("body, kind", [
    ("def read(p):\n    with p.open(encoding='utf-8') as f:\n        return f.read()\n", "text open"),
    ("def read(p):\n    return Path(p).open('r').read()\n", "text open"),
    ("import codecs\ndef read(p):\n    return codecs.open(p, 'r', 'utf-8').read()\n", "text open"),
    ("import codecs\ndef read(f):\n    return codecs.getreader('utf-8')(f).read()\n", "codecs.getreader"),
])
def test_a_text_open_on_any_owner_is_found(tmp_path, body, kind):
    """The review's M3 (a): a text-mode Path.open, codecs.open and codecs.getreader turn bytes into text as well"""
    assert _planted(tmp_path, body) == Counter({("planted.py", "read", kind): 1})


def test_a_binary_open_on_any_owner_is_not_text(tmp_path):
    assert _planted(tmp_path, "def read(p):\n    return p.open('rb').read()\n") == Counter()


def test_no_source_file_is_read_through_the_text_helper_of_the_one_reader():
    """The review's M3 (b): repository_files.read_repository_text decodes the bytes of any kind it is given; source
    is decoded by source_decoding alone, so no call hands it the source kind"""
    found = []
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == \
                    "read_repository_text":
                if any("FILE_KINDS" in ast.unparse(arg) and "source" in ast.unparse(arg)
                       for arg in [*node.args, *(keyword.value for keyword in node.keywords)]):
                    found.append(f"{path.relative_to(SRC)}:{node.lineno}")
    assert found == []


# ---------- the seam with R-C (the second look's L4): as_text_mode takes no bytes of a non-Python source file ----------

# The readers that read a source file with the source kind and hand its BYTES to as_text_mode: each reads Python as
# UTF-8, the text-mode open it made before the one reader; the scan and the checks read a Python file by the encoding it
# declares (source_decoding.decode_as_declared)
PYTHON_TEXT_MODE_READERS = {
    ("scanner.py", "ProjectScanner.get_function_body"): "the body of a Python function (the Python scan's own reader)",
    ("config_override_bases.py", "_file_table_imports"): "the Python files that import a module of the override table",
}


def _source_bytes_to_text_mode(tree: ast.AST, module: str) -> set:
    """(module, function) of each function that reads with the source kind (FILE_KINDS["source"]) and calls
    as_text_mode with anything but a str that source_decoding gave (a call of read_source_file, or the .text of a
    Source)"""
    found = set()

    def visit(node, stack):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = stack + [child.name]
                if not isinstance(child, ast.ClassDef):
                    reads_source = any(isinstance(sub, ast.Subscript) and getattr(sub.value, "id", "") == "FILE_KINDS"
                                       and isinstance(sub.slice, ast.Constant) and sub.slice.value == "source"
                                       for sub in ast.walk(child))
                    for call in ast.walk(child):
                        if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "as_text_mode" and call.args:
                            arg = call.args[0]
                            decoded = (isinstance(arg, ast.Call) and getattr(arg.func, "id", "") == "read_source_file") \
                                or (isinstance(arg, ast.Attribute) and arg.attr == "text")
                            if reads_source and not decoded:
                                found.add((module, ".".join(inner)))
                visit(child, inner)
            else:
                visit(child, stack)
    visit(tree, [])
    return found


def test_no_reader_hands_the_bytes_of_a_non_python_source_file_to_as_text_mode():
    """repository_files.as_text_mode decodes bytes as UTF-8 (the text-mode open of main); the allow-list's reason for
    it says that source of another language comes to it as a str source_decoding decoded. This holds the reason:
    a function that reads with the source kind gives as_text_mode the str of read_source_file or of Source.text,
    unless it is one of the Python readers listed above (the second look's L4)"""
    found = set()
    for path in sorted(SRC.rglob("*.py")):
        module = path.relative_to(SRC).as_posix()
        found |= _source_bytes_to_text_mode(ast.parse(path.read_text(encoding="utf-8")), module)
    assert found == set(PYTHON_TEXT_MODE_READERS)


def test_a_reader_that_hands_source_bytes_to_as_text_mode_is_found():
    """The finder sees the side door the look named: the bytes of the source kind handed to as_text_mode, directly or
    through a name; and it lets the decoded forms through"""
    planted = '''
def side_door(root, rel):
    return as_text_mode(read_repository_file(root, rel, FILE_KINDS["source"]).data)

def through_a_name(root, rel):
    data = read_repository_file(root, rel, FILE_KINDS["source"]).raise_for_refusal()
    return as_text_mode(data, "utf-8", "replace")

def decoded(root, rel):
    return as_text_mode(read_source_file(root, rel, "cpp"))

def decoded_text(root, rel):
    data = read_repository_file(root, rel, FILE_KINDS["source"]).data
    return as_text_mode(read_source(data, "rust", rel).text)
'''
    assert _source_bytes_to_text_mode(ast.parse(planted), "planted.py") == {
        ("planted.py", "side_door"), ("planted.py", "through_a_name")}
