"""The subject of a method's size finding carries its class in every language whose recognizer knows it, as Python's
does (wishlist F13, ruling R2 iii): two methods of one name in two classes of a file are two subjects, so a grown
method cannot pass as known behind a shrunk one of another class. A baseline written before keeps working exactly as
today: a bare name matches as it does on main (OLD below was written by main fef627ee from the BEFORE files).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys

import pytest

from headrace import cli
from headrace.guard import Headrace

BASELINE = ".headrace/baseline.json"


def _body(statement, count):
    return "".join(f"        {statement.format(i=i)}\n" for i in range(count))


def _sources(language, a, b):
    """(markers, path, text): a file whose two classes A and B each hold a method run (Run) of a + 2 and b + 2 lines"""
    if language == "go":
        return ({"go.mod": "module example.com/p\n\ngo 1.21\n"}, "m.go",
                "package p\n\ntype A struct{}\ntype B struct{}\n\nfunc (a A) Run() {\n" + _body("x{i} := {i}; _ = x{i}", a)
                + "}\n\nfunc (b *B) Run() {\n" + _body("y{i} := {i}; _ = y{i}", b) + "}\n")
    if language == "java":
        return ({"pom.xml": "<project><modelVersion>4.0.0</modelVersion><groupId>g</groupId><artifactId>a</artifactId>"
                            "<version>1</version></project>\n"}, "src/main/java/p/M.java",
                "package p;\n\nclass A {\n    void run() {\n" + _body("int x{i} = {i};", a) + "    }\n}\n\nclass B {\n"
                "    void run() {\n" + _body("int y{i} = {i};", b) + "    }\n}\n")
    if language == "kotlin":
        return ({"settings.gradle.kts": "rootProject.name = \"p\"\n", "build.gradle.kts": "\n"}, "src/main/kotlin/p/M.kt",
                "package p\n\nclass A {\n    fun run() {\n" + _body("val x{i} = {i}", a) + "    }\n}\n\nobject B {\n"
                "    fun run() {\n" + _body("val y{i} = {i}", b) + "    }\n}\n")
    if language == "rust":
        return ({"Cargo.toml": "[package]\nname = \"p\"\nversion = \"0.1.0\"\n"}, "src/lib.rs",
                "pub struct A;\npub struct B;\n\nimpl A {\n    pub fn run(&self) {\n" + _body("let _x{i} = {i};", a)
                + "    }\n}\n\nimpl B {\n    pub fn run(&self) {\n" + _body("let _y{i} = {i};", b) + "    }\n}\n")
    if language == "php":
        return ({"composer.json": '{"name": "p/p"}\n'}, "src/M.php",
                "<?php\n\nclass A {\n    public function run() {\n" + _body("$x{i} = {i};", a) + "    }\n}\n\n"
                "class B {\n    public function run() {\n" + _body("$y{i} = {i};", b) + "    }\n}\n")
    if language == "csharp":
        return ({"p.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n"}, "M.cs",
                "namespace P {\n    class A {\n        void Run() {\n" + _body("int x{i} = {i};", a) + "        }\n    }\n\n"
                "    class B {\n        void Run() {\n" + _body("int y{i} = {i};", b) + "        }\n    }\n}\n")
    if language == "swift":
        return ({"Package.swift": "// swift-tools-version:5.5\nimport PackageDescription\n"
                                  "let package = Package(name: \"P\", targets: [.target(name: \"P\")])\n"},
                "Sources/P/M.swift",
                "class A {\n    func run() {\n" + _body("let x{i} = {i}", a) + "    }\n}\n\nstruct B {\n    func run() {\n"
                + _body("let y{i} = {i}", b) + "    }\n}\n")
    if language == "cpp":
        return ({"CMakeLists.txt": "project(p)\n"}, "m.cpp",
                "class A {\npublic:\n    void run() {\n" + _body("int x{i} = {i};", a) + "    }\n};\n\nclass B {\npublic:\n"
                "    void run() {\n" + _body("int y{i} = {i};", b) + "    }\n};\n")
    assert language == "r"
    return ({"DESCRIPTION": "Package: p\nVersion: 0.1\n"}, "R/m.R",
            "A <- R6::R6Class(\"A\", public = list(\n  run = function() {\n" + _body("x{i} <- {i}", a) + "  }\n))\n\n"
            "B <- R6::R6Class(\"B\", public = list(\n  run = function() {\n" + _body("y{i} <- {i}", b) + "  }\n))\n")


LANGUAGES = ("go", "java", "kotlin", "rust", "php", "csharp", "swift", "cpp", "r")
NAMES = {"go": "Run", "csharp": "Run"}
BEFORE, AFTER = (100, 10), (10, 95)  # A.run long and known, B.run short; then A.run short and B.run long

# The baselines main fef627ee wrote from the BEFORE files (with the tree-sitter extra): (file, subject, measure)
OLD = {
    "go": ("m.go", "function 'Run'", 102),
    "java": ("src/main/java/p/M.java", "function 'run'", 102),
    "kotlin": ("src/main/kotlin/p/M.kt", "function 'run'", 102),
    "rust": ("src/lib.rs", "function 'run'", 102),
    "php": ("src/M.php", "function 'run'", 102),
    "csharp": ("M.cs", "function 'Run'", 102),
    "swift": ("Sources/P/M.swift", "function 'run'", 102),
    "cpp": ("m.cpp", "function 'run'", 102),
    "r": ("R/m.R", "function 'run'", 102),
}


def _write(root, language, sizes):
    markers, path, text = _sources(language, *sizes)
    for rel, content in {**markers, path: text}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(content, encoding="utf-8")
    return path


def _needs_measure(language):
    if language != "r":
        pytest.importorskip("tree_sitter")


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def _size_marks(root, path):
    result = Headrace(str(root)).check_file(path)
    return result, [(v.line, v.baseline) for v in result.violations if v.type == "size"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_new_snapshot_names_the_class_of_each_method(tmp_path, monkeypatch, capsys, language):
    """Mutant: no owners for the language (killed: the two subjects are one)"""
    _needs_measure(language)
    root = tmp_path / "p"
    path = _write(root, language, (80, 80))  # past the range of every family's function limit (design A)
    monkeypatch.chdir(root)
    _run(monkeypatch, capsys, "baseline")
    name, joint = NAMES.get(language, "run"), "::" if language == "cpp" else "."  # C++: its container as written
    entries = json.loads((root / BASELINE).read_text(encoding="utf-8"))["findings"]
    subjects = sorted(e["subject"] for e in entries if e["type"] == "size" and e["file"] == path)
    assert subjects == [f"function 'A{joint}{name}'", f"function 'B{joint}{name}'"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_grown_method_does_not_hide_behind_a_shrunk_one_of_another_class(tmp_path, monkeypatch, capsys, language):
    """The collision of the review (L1-3) in each language: B.run grown to 97 lines is new, not known"""
    _needs_measure(language)
    root = tmp_path / "p"
    path = _write(root, language, BEFORE)
    monkeypatch.chdir(root)
    _run(monkeypatch, capsys, "baseline")
    _write(root, language, AFTER)
    result, marks = _size_marks(root, path)
    assert [mark for _, mark in marks] == ["new"] and result.risk_score >= 10


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_snapshot_written_by_main_keeps_working_as_on_main(tmp_path, monkeypatch, capsys, language):
    """OLD (bare names, written by main) read by this code: the BEFORE files are known, and after the change the grown
    method pairs with the bare entry in line order, exactly as main pairs it; --update keeps the bare subject.
    Mutant: the bare-name fallback removed (killed: the BEFORE file's finding becomes new)"""
    _needs_measure(language)
    root = tmp_path / "p"
    path = _write(root, language, BEFORE)
    file, subject, measure = OLD[language]
    assert file == path
    (root / ".headrace").mkdir()
    (root / BASELINE).write_text(json.dumps({"headrace_baseline": 2, "created": "2026-11-15T00:00:00Z", "tree_sitter": True,
                                             "thresholds": {"max_file_lines": 500, "max_function_lines": 50,
                                                            "max_class_methods": 20, "warn_file_lines": None,
                                                            "warn_function_lines": None},
                                             "findings": [{"file": file, "type": "size", "subject": subject,
                                                           "measure": measure, "severity": "warning"}]}),
                                 encoding="utf-8")
    assert [mark for _, mark in _size_marks(root, path)[1]] == ["known"]
    _write(root, language, AFTER)
    marks = _size_marks(root, path)[1]
    assert [mark for _, mark in marks] == ["known"]  # as main: B.run behind A.run's entry
    monkeypatch.chdir(root)
    code, out = _run(monkeypatch, capsys, "baseline", "--update")
    assert out.startswith("updated .headrace/baseline.json: removed 0 fixed, lowered 1;")
    data = json.loads((root / BASELINE).read_text(encoding="utf-8"))
    assert [(e["subject"], e["measure"]) for e in data["findings"] if e["type"] == "size"] == [(subject, 97)]
    assert data["headrace_baseline"] == 2  # format 2 stays format 2 under --update (review M2)


@pytest.mark.parametrize("language", LANGUAGES)
def test_check_counts_a_method_of_a_new_snapshot_as_known(tmp_path, monkeypatch, capsys, language):
    """Review M1: baseline writes the class-named subjects and check works out the same classes, so both methods are
    known. Mutant: check without the owners (core_baseline._apply_baseline, owners = None) (killed: both new)"""
    _needs_measure(language)
    root = tmp_path / "p"
    path = _write(root, language, (80, 80))  # past the range of every family's function limit (design A)
    monkeypatch.chdir(root)
    _run(monkeypatch, capsys, "baseline")
    code, out = _run(monkeypatch, capsys, "check", path, "--format", "json")
    data = json.loads(out)
    assert [v["baseline"] for v in data["violations"] if v["type"] == "size"] == ["known", "known"]
    assert data["go_ahead"] and data["baseline"]["new"] == 0


# Review M2: format 3, exact subjects. The holder with its nesting where the recognizer knows it, read without
# tree-sitter (core_baseline.method_owners), one case per construct the review's surviving mutants named
OWNER_CASES = {
    "kotlin-nested": ("kotlin", "class Outer {\n    class Inner {\n        fun go() {\n        }\n    }\n"
                      "    fun go() {\n    }\n}\nfun go() {\n}\n",
                      {("go", 3): "Outer.Inner.go", ("go", 6): "Outer.go"}),
    "java-nested": ("java", "class Outer {\n    class Inner {\n        void go() {\n        }\n    }\n    void go() {\n"
                    "    }\n}\nclass Inner {\n    void go() {\n    }\n}\n",
                    {("go", 3): "Outer.Inner.go", ("go", 6): "Outer.go", ("go", 10): "Inner.go"}),
    "csharp-nested": ("csharp", "namespace N {\nclass A {\n  class In {\n    void M() {\n    }\n  }\n  void M() {\n  }\n}\n"
                      "class In {\n  void M() {\n  }\n}\n}\n",
                      {("M", 4): "A.In.M", ("M", 7): "A.M", ("M", 11): "In.M"}),
    "swift-extension": ("swift", "struct S {\n}\nextension S {\n    func run() {\n    }\n}\nfunc run() {\n}\n",
                        {("run", 4): "S.run"}),
    "r-s4": ("r", 'setMethod("show", "B", function(object) {\n  1\n})\nshow2 <- function() {\n  1\n}\n',
             {("show", 1): "B.show"}),
    "php-trait-enum": ("php", "<?php\ntrait T {\n    function t() {\n    }\n}\nenum E {\n    case X;\n    function e() {\n"
                       "    }\n}\nfunction t() {\n}\n", {("t", 3): "T.t", ("e", 8): "E.e"}),
    "rust-trait-impl": ("rust", "struct S;\ntrait T {\n    fn a(&self) {\n    }\n}\nimpl T for S {\n    fn a(&self) {\n    }\n}\n"
                        "fn a() {\n}\n", {("a", 3): "T.a", ("a", 7): "S.a"}),
}


@pytest.mark.parametrize("case", sorted(OWNER_CASES))
def test_the_holder_is_named_with_its_nesting(case):
    """Mutants of the review (Kotlin outermost class, Swift extensions, R S4, PHP traits, Rust trait impls) and the
    innermost type alone for Java, Kotlin and C# (killed each); a free function has no holder"""
    from headrace.core_baseline import method_owners
    language, code, expected = OWNER_CASES[case]
    assert dict(method_owners(code, language)) == expected


def test_a_format_3_snapshot_keeps_a_free_function_and_a_method_of_one_name_apart(tmp_path, monkeypatch, capsys):
    """Go: the free function Run long and recorded, the method A.Run short; when the method grows it is new in a
    format 3 snapshot (in a format 2 one it would pair with the free function's bare entry, as on main). Mutant: the
    bare-name fallback applied to format 3 (killed)"""
    _needs_measure("go")
    root = tmp_path / "p"

    def write(method):
        (root / "go.mod").write_text("module example.com/p\n\ngo 1.21\n", encoding="utf-8")
        # The method above the free function: a bare-name pairing in line order would give it the free one's entry
        (root / "m.go").write_text("package p\n\ntype A struct{}\n\nfunc (a A) Run() {\n" + _body("y{i} := {i}; _ = y{i}", method)
                                   + "}\n\nfunc Run() {\n" + _body("x{i} := {i}; _ = x{i}", 80) + "}\n", encoding="utf-8")
    root.mkdir()
    write(5)
    monkeypatch.chdir(root)
    _run(monkeypatch, capsys, "baseline")
    assert json.loads((root / BASELINE).read_text(encoding="utf-8"))["headrace_baseline"] == 4
    write(80)  # past the range of Go's function limit (design A)
    assert [mark for _, mark in sorted(_size_marks(root, "m.go")[1])] == ["new", "known"]  # A.Run, then Run


def test_force_rewrites_format_2_as_the_format_written_and_a_part_keeps_format_2(tmp_path, monkeypatch, capsys):
    """--force on the whole project writes the format written (4); --force on a part of a format 2 file keeps format
    2, whose other entries are bare names that only format 2 pairs"""
    root = tmp_path / "p"
    path = _write(root, "r", BEFORE)
    file, subject, measure = OLD["r"]
    (root / ".headrace").mkdir()
    old = {"headrace_baseline": 2, "created": "2026-11-15T00:00:00Z", "tree_sitter": False, "thresholds": {},
           "findings": [{"file": file, "type": "size", "subject": subject, "measure": measure, "severity": "warning"}]}
    (root / BASELINE).write_text(json.dumps(old), encoding="utf-8")
    monkeypatch.chdir(root)
    (root / "R" / "z.R").write_text("z <- 1\n", encoding="utf-8")
    _run(monkeypatch, capsys, "baseline", "--force", "--only", "R/z.R")
    assert json.loads((root / BASELINE).read_text(encoding="utf-8"))["headrace_baseline"] == 2
    assert [mark for _, mark in _size_marks(root, path)[1]] == ["known"]
    _run(monkeypatch, capsys, "baseline", "--force")
    data = json.loads((root / BASELINE).read_text(encoding="utf-8"))
    assert data["headrace_baseline"] == 4 and [mark for _, mark in _size_marks(root, path)[1]] == ["known"]
    assert "function 'A.run'" in {e["subject"] for e in data["findings"]}


def test_force_keeps_format_2_while_it_carries_entries_of_a_file_not_fully_checked(tmp_path, monkeypatch, capsys):
    """Found on the clones (newtonsoft, okhttp, alamofire): --force keeps the old entries of a file this run did not
    fully check, and those bare names pair only in format 2; written into a later format they came back as new. So
    --force writes the format written only when no format 2 entry is carried over. Mutant: the new format whenever
    --force covers the whole project (killed)"""
    root = tmp_path / "p"
    path = _write(root, "r", BEFORE)
    file, subject, measure = OLD["r"]
    (root / ".headrace").mkdir()
    (root / BASELINE).write_text(json.dumps({"headrace_baseline": 2, "created": "2026-11-15T00:00:00Z", "tree_sitter": False,
                                             "thresholds": {}, "findings": [{"file": file, "type": "size",
                                             "subject": subject, "measure": measure, "severity": "warning"}]}),
                                 encoding="utf-8")
    monkeypatch.chdir(root)
    from headrace import cli_baseline
    monkeypatch.setattr(cli_baseline, "fully_checked", lambda result: result.file != path)  # as a partly read file
    code, out = _run(monkeypatch, capsys, "baseline", "--force")
    assert "not fully checked" in out
    data = json.loads((root / BASELINE).read_text(encoding="utf-8"))
    assert data["headrace_baseline"] == 2 and [e["subject"] for e in data["findings"] if e["type"] == "size"] == [subject]
    monkeypatch.undo()
    monkeypatch.chdir(root)
    assert [mark for _, mark in _size_marks(root, path)[1]] == ["known"]
