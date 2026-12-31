"""A grammar of the tree-sitter extra that is installed but cannot be loaded is recorded with its reason instead of
being swallowed (TreeSitterParser._init_languages), and the files of its language name it: function_lengths_unavailable
gives GRAMMAR_LOAD_FAILED, and the skipped-check note reads, with one template for every language label, "function
length for <Language> (the tree-sitter extra is installed, but its <Language> grammar could not be loaded:
<reason>)". The reason is "tree-sitter 0.25 or newer is required" when the installed tree-sitter rejects the grammar's
language version (tree-sitter-swift 0.7 needs ABI 15), else the error's text. The worker process reports its load
failures at the handshake the same way.

The grammar packages are stand-ins here (no grammar is loaded and nothing is parsed), so the tests run with or without
the extra."""
import sys
import types

import pytest

from headrace import core, tree_sitter_parser
from headrace.core import function_length_skip, grammar_load_failed_note
from headrace.tree_sitter_parser import GRAMMAR_LOAD_FAILED, TreeSitterParser
from headrace.ts_worker import TreeSitterWorker

VERSION_ERROR = "Incompatible Language version 15. Must be between 13 and 14"
SWIFT_SENTENCE = ("function length for Swift (the tree-sitter extra is installed, but its Swift grammar could not be "
                  "loaded: tree-sitter 0.25 or newer is required)")


class _Rejected:
    """What the stand-in grammar's language() returns: the stand-in Language refuses it with this error"""

    def __init__(self, error):
        self.error = error


def _fake_language(handle):
    if isinstance(handle, _Rejected):
        raise handle.error
    return ("language", handle)


@pytest.fixture
def stand_in_grammars(monkeypatch):
    """Three stand-in grammar packages: c_sharp loads, swift is refused for its language version, php fails for
    another reason"""
    packages = {"fake_ok": lambda: "ok", "fake_new_abi": lambda: _Rejected(ValueError(VERSION_ERROR)),
                "fake_broken": lambda: _Rejected(RuntimeError("symbol not found: tree_sitter_php"))}
    for name, factory in packages.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(language=factory))
    monkeypatch.setattr(tree_sitter_parser, "TS_LANGUAGE_PACKS", {
        "c_sharp": ("fake_ok", ("language",)), "swift": ("fake_new_abi", ("language",)),
        "php": ("fake_broken", ("language",)), "go": ("fake_not_installed_at_all", ("language",))})
    monkeypatch.setattr(tree_sitter_parser, "Language", _fake_language, raising=False)
    monkeypatch.setattr(tree_sitter_parser, "Parser", lambda language: ("parser", language), raising=False)
    monkeypatch.setattr(tree_sitter_parser, "TREE_SITTER_AVAILABLE", True)
    return TreeSitterParser(use_worker=False)


def test_a_grammar_that_fails_to_load_is_recorded_with_its_reason(stand_in_grammars):
    """Mutant: the old `continue` on a load failure records nothing and fails here"""
    parser = stand_in_grammars
    assert parser.load_failures() == {"swift": "tree-sitter 0.25 or newer is required",
                                      "php": "symbol not found: tree_sitter_php"}
    assert "c_sharp" in parser._parsers and "swift" not in parser._parsers
    assert parser.load_failure("Sources/A/a.swift") == "tree-sitter 0.25 or newer is required"
    assert parser.load_failure("a.cs") is None and parser.load_failure("a.go") is None  # loaded / not installed


def test_function_lengths_unavailable_names_the_load_failure(stand_in_grammars):
    """Mutant: GRAMMAR_LOAD_FAILED returned for a grammar that is not installed at all fails the .go line"""
    parser = stand_in_grammars
    assert tree_sitter_parser.function_lengths_unavailable("a.swift", "func a() {}\n", parser) == GRAMMAR_LOAD_FAILED
    assert tree_sitter_parser.function_lengths_unavailable("a.php", "<?php\n", parser) == GRAMMAR_LOAD_FAILED
    assert tree_sitter_parser.function_lengths_unavailable("a.go", "package a\n", parser) == \
        tree_sitter_parser.NOT_INSTALLED
    assert tree_sitter_parser.function_lengths_unavailable("a.cs", "class A {}\n", parser) is None


def test_one_template_serves_every_label():
    assert grammar_load_failed_note("Swift", "tree-sitter 0.25 or newer is required") == SWIFT_SENTENCE
    for label in set(core.FUNCTION_LENGTH_LABELS.values()):
        assert function_length_skip(label, GRAMMAR_LOAD_FAILED, detail="boom") == (
            f"function length for {label} (the tree-sitter extra is installed, but its {label} grammar could not "
            "be loaded: boom)")


def test_a_check_lists_the_load_failure_as_a_skipped_check(stand_in_grammars, tmp_path, monkeypatch):
    from headrace import Headrace
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", stand_in_grammars)
    (tmp_path / "composer.json").write_text('{"autoload": {"psr-4": {"App\\\\": "src/"}}}\n', encoding="utf-8")
    (tmp_path / "src").mkdir()
    code = "<?php\nnamespace App;\nfunction a() {\n    return 1;\n}\n"
    (tmp_path / "src" / "a.php").write_text(code, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    note = ("function length for PHP (the tree-sitter extra is installed, but its PHP grammar could not be loaded: "
            "symbol not found: tree_sitter_php)")
    assert note in guard.skipped_checks("src/a.php", code)
    assert note in guard.check_file("src/a.php").skipped_checks


def test_the_worker_reports_its_load_failures_at_the_handshake():
    code = ("import sys\nsys.path.insert(0, %r)\nfrom headrace.ts_worker import run_worker\n"
            "def parse(path, content):\n    return None\n"
            "run_worker(parse=parse, languages=['c_sharp'], load_failures={'swift': 'tree-sitter 0.25 or newer is "
            "required'})\n") % str(tree_sitter_parser.Path(__file__).resolve().parents[1] / "src")
    proxy = TreeSitterWorker(command=[sys.executable, "-c", code])
    try:
        assert proxy.languages() == {"c_sharp"}
        assert proxy.load_failures() == {"swift": "tree-sitter 0.25 or newer is required"}
    finally:
        proxy.shutdown()


def test_a_load_failure_only_the_worker_reports_is_named_too(stand_in_grammars):
    """This process loaded the grammar, the worker could not: the file names the worker's reason"""

    class Worker:
        def languages(self):
            return {"c_sharp"}

        def load_failures(self):
            return {"php": "tree-sitter 0.25 or newer is required"}

    parser = stand_in_grammars
    parser._use_worker, parser._worker = True, Worker()
    parser._load_failures.pop("php")
    parser._parsers["php"] = object()
    assert parser.load_failure("a.php") == "tree-sitter 0.25 or newer is required"
    assert tree_sitter_parser.function_lengths_unavailable("a.php", "<?php\n", parser) == GRAMMAR_LOAD_FAILED


def test_the_extra_requires_tree_sitter_0_25():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert '"tree-sitter>=0.25,<0.27"' in text and '"tree-sitter>=0.22"' not in text
    assert '"tree-sitter-swift>=0.7.4,<0.7.5"' in text  # the grammar joined with the tree-sitter wiring of Swift
