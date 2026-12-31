"""rules check on scan.detect_by_files (the designer's answer 31; config_lint_detection): the warning beside named
languages, one info per language the key added, the primary taken from the files, and the basis in --families. Each
test names the mutant it kills."""
from headrace.cli_rules import lint_rules
from test_cli_init_families import _write
from test_detected_by_files import OFF, ON, P1, P2, SNAKE, _messages, _rules

NO_EFFECT = ("scan.detect_by_files has no effect: the project languages are named (language key of "
             ".headrace/rules.yaml)")


GO_INFO = ("go is a project language by its own files (3 files, no marker; scan.detect_by_files): its files are "
           "checked; name the project languages in language to fix the set")
CPP_INFO = ("cpp is a project language by its own files (1 file, no marker; scan.detect_by_files): its files are "
            "checked; name the project languages in language to fix the set")
P2_INFO = ("no language marker: the primary language is javascript, by its own files (2 files; scan.detect_by_files); "
           "shared naming reaches its files; name the language in language to fix it")
FALLBACK_LINE = ("no language marker: the primary language is taken as python; shared naming reaches python files "
                 "only; name the language in `language`")



def test_rules_check_warns_that_the_key_has_no_effect_beside_named_languages(tmp_path):
    """Mutant: no warning; the warning without the key"""
    root = _write(tmp_path / "p", P1, _rules(ON + "language: python\n"))
    assert {"level": "warning", "message": NO_EFFECT, "file": ".headrace/rules.yaml"} in lint_rules(root)
    other = _write(tmp_path / "q", P1, _rules(OFF + "language: python\n"))
    assert NO_EFFECT not in _messages(other)


def test_rules_check_names_each_language_the_key_added(tmp_path):
    """Mutant: no info; an info for a language a marker named"""
    root = _write(tmp_path / "p", P1, _rules(ON))
    found = [f for f in lint_rules(root) if "by its own files" in f["message"]]
    assert found == [{"level": "info", "message": CPP_INFO, "file": None},
                     {"level": "info", "message": GO_INFO, "file": None}]


def test_rules_check_names_the_primary_taken_from_the_files(tmp_path):
    """The fallback's line is for the key off; with the key on, its new wording. Mutant: the old line kept"""
    root = _write(tmp_path / "p", P2, _rules(SNAKE + ON))
    for families in (False, True):
        messages = _messages(root, families=families)
        assert messages.count(P2_INFO) == 1 and FALLBACK_LINE not in messages
    off = _write(tmp_path / "q", P2, _rules(SNAKE))
    assert FALLBACK_LINE in _messages(off) and P2_INFO not in _messages(off)


def test_families_names_the_project_s_own_files_as_the_basis(tmp_path):
    """--families: the basis of a primary taken from the files. Mutant: "the scan" kept"""
    root = _write(tmp_path / "p", P2, _rules(SNAKE + ON))
    assert ("primary family js = JavaScript + TypeScript: taken from the project's own files; a check started with --language "
            "or HEADRACE_LANGUAGE may take another") in _messages(root, families=True)


def test_a_python_primary_with_files_keeps_the_fallback_s_line(tmp_path):
    """A Python file beside a JS file: the primary without the key, python, stands (the lead's ruling H1), and so does
    the fallback's line; no line of a primary taken from the files. Mutant: the files decide the primary"""
    root = _write(tmp_path / "p", {"a.py": "x = 1\n", "b.js": "var b;\n", "c.js": "var c;\n"}, _rules(ON))
    messages = _messages(root)
    assert FALLBACK_LINE in messages
    assert not any("by its own files" in message for message in messages)
