"""Which text holds a whole conflict of an unfinished merge (source_decoding.whole_conflict; ledger row N-459): the three marks
of exactly seven characters in their order, one of them in code or code between the first and the last; and what the scan keeps
of it (file_info.FileInfo.conflict)."""
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import headrace

from conflict_texts import (base, closing, conflict, go_notice, in_comments, in_strings, js_notice, lines, middle,
                            opening)
from headrace import Headrace, file_info, scanner
from headrace.js_scan import extract_js_imports
from headrace.python_syntax import lex
from headrace.result_notes import check_in_hand
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.source_decoding import whole_conflict as whole_conflict_of, whole_conflicts
from old_side_unread import put

# language -> (what stands before the marks, our import, theirs, the rest)
IMPORTS = {
    "javascript": ("", "import { two } from './b.js';\n", "import { three } from './c.js';\n", "export const one = 1;\n"),
    "typescript": ("", "import { two } from './b';\n", "import { three } from './c';\n", "export const one: number = 1;\n"),
    "go": ("package a\n\nimport (\n", '\t_ "example.com/m/b"\n', '\t_ "example.com/m/c"\n', ")\n\nvar One = 1\n"),
    "python": ("", "import b\n", "import c\n", "\n\ndef one():\n    return 1\n"),
    "cpp": ("#pragma once\n", '#include "b.hpp"\n', '#include "c.hpp"\n', "struct One {};\n"),
    "java": ("package a;\n\n", "import b.B;\n", "import c.C;\n", "\npublic class A {\n}\n"),
}
JS = IMPORTS["javascript"]


def whole_conflict(text, language):
    """The rule as the scan asks it"""
    return whole_conflict_of(text, language, js_imports=extract_js_imports)


def _marked(language):
    before, ours, theirs, rest = IMPORTS[language]
    return before + conflict(ours, theirs) + rest


def _stands(text, language, first, last):
    """The rule finds the conflict, and the lines it gives are those of the marks"""
    assert whole_conflict(text, language) == (first, last)
    found = lines(text, first, last)
    assert found[0].startswith("<" * 7) and found[-1].startswith(">" * 7), found


# ---------- a conflict ----------

@pytest.mark.parametrize("language", IMPORTS)
def test_marks_round_an_import(language):
    first = IMPORTS[language][0].count("\n") + 1
    _stands(_marked(language), language, first, first + 4)


@pytest.mark.parametrize("language, text, last", [
    ("javascript", in_comments(js_notice, JS[1], JS[2], JS[3]), 14),
    ("go", in_comments(go_notice, 'import _ "example.com/m/b"\n', 'import _ "example.com/m/c"\n', "var One = 1\n"), 16),
    ("python", in_strings("import b\n", "import c\n", "\n\ndef one():\n    return 1\n"), 14),
], ids=["javascript", "go", "python"])
def test_marks_in_comments_or_strings_with_code_between_them(language, text, last):
    _stands(text, language, 2, last)


def test_a_file_with_windows_line_ends():
    assert whole_conflict(_marked("javascript").replace("\n", "\r\n"), "javascript") == (1, 5)


def test_a_line_is_counted_as_the_scan_counts_lines():
    """A lone CR ends a line, and a form feed ends none"""
    assert whole_conflict("// one\r// two\f\n" + _marked("javascript"), "javascript") == (3, 7)


def test_marks_of_three_parts():
    _stands(conflict(JS[1], JS[2], parent="import { old } from './d.js';\n") + JS[3], "javascript", 1, 7)


def test_a_label_that_opens_a_comment():
    _stands(conflict(JS[1], JS[2], label="feature/*", other="feature/*") + JS[3], "javascript", 1, 5)


def test_of_two_conflicts_the_first():
    _stands(JS[3] + 2 * conflict(JS[1], JS[2]), "javascript", 2, 6)


def test_a_conflict_after_a_literal_that_shows_one():
    shown = "const shown = `\n" + conflict("a\n", "b\n") + "`;\n"
    _stands(shown + _marked("javascript"), "javascript", 8, 12)


def test_a_python_text_that_cannot_be_lexed_and_no_word_of_it():
    """The masker of Python says a cut where it cannot read a text (python_syntax.say_unlexed); the rule asks and says nothing"""
    text = conflict("import b\n", "import c\n") + 'NOTES = """\nnever closed\n'
    with check_in_hand() as collector:
        _stands(text, "python", 1, 5)
    assert list(collector.notes()) == [] and list(collector.cuts()) == []


def test_open_a_sound_text_with_the_lines_in_two_comments_is_taken_for_a_conflict():
    """OPEN, a stated limit: the three lines stand in two comments of a sound text, and code stands between them"""
    text = "/*\n" + opening() + "*/\nexport const one = 1;\n/*\n" + middle() + closing() + "*/\n"
    _stands(text, "javascript", 2, 7)


def _in_a_template(ours, theirs, before="const view = html`\n", after="`;\n"):
    """A JavaScript text whose marks stand in the text of one template literal"""
    return before + conflict(ours, theirs) + after


@pytest.mark.parametrize("language, text", [
    ("javascript", "const view = html`<ul>${\n" + conflict("  rows(a)\n", "  rows(b)\n") + "}</ul>`;\n"),
    ("python", 'VIEW = f"""<ul>{\n' + conflict("rows(a)\n", "rows(b)\n") + '}</ul>"""\n')], ids=["javascript", "python"])
def test_marks_in_the_code_of_a_hole(language, text):
    _stands(text, language, 2, 6)


@pytest.mark.parametrize("language", ["javascript", "typescript"])
@pytest.mark.parametrize("ours, theirs", [
    ("<a @click=${() => import('./b.js')}>x</a>\n", "<a @click=${() => import('./c.js')}>x</a>\n"),
    ("${require('./b.js').name}\n", "${require('./c.js').name}\n"), ("nothing\n", "${import('./c.js')}\n")],
    ids=["import", "require", "on one side"])
def test_an_import_in_a_hole_between_the_marks_of_one_template(language, ours, theirs):
    """The scan reads the import, of both sides: without this a cycle that neither branch held would have no word"""
    _stands(_in_a_template(ours, theirs), language, 2, 6)


def test_marks_in_the_texts_of_templates_that_stand_in_each_other():
    """Each side opens a hole with a template of its own that the common text closes: three literals, and not even a sound text"""
    text = ("const view = html`\n" + opening() + " ${a ? html`<b>\n" + middle() + " ${b ? html`<i>\n" + closing()
            + " </b>` : ''}`;\n")
    _stands(text, "javascript", 2, 6)


def test_marks_in_the_texts_of_f_strings_that_stand_in_each_other():
    text = 'VIEW = f"""\n' + opening() + "{f\'\'\'\n" + middle() + '{f"""\n' + closing() + '"""}\'\'\'}"""\n'
    assert lex(text).failure is None and len(lex(text).strings) == 3, "the grammar of Python 3.14 reads it"
    _stands(text, "python", 2, 6)


def test_marks_in_three_comments_inside_a_hole():
    """Input 8 in the hole of a template: no mark stands in the text of the template"""
    text = ("const view = html`${\n/*\n" + opening() + " * Copyright 2025\n */\nrequire('./b.js')\n/*\n" + middle()
            + " * Copyright 2026\n */\n|| require('./c.js')\n/*\n" + closing() + " */\n}`;\n")
    _stands(text, "javascript", 3, 13)


@pytest.mark.parametrize("language, before, ours, theirs, after", [
    ("kotlin", 'val shown = """\n', "${ours}\n", "${theirs}\n", '"""\n'), ("csharp", 'var shown = $@"\n', "{ours}\n", "{theirs}\n", '";\n'),
    ("swift", 'let shown = """\n', "\\(ours)\n", "\\(theirs)\n", '"""\n'), ("php", '<?php $shown = "\n', "{$ours}\n", "{$theirs}\n", '";\n')],
    ids=["kotlin", "csharp", "swift", "php"])
def test_open_a_string_with_holes_in_four_other_languages_is_taken_for_a_conflict(language, before, ours, theirs, after):
    """OPEN, a stated limit: their maskers do not say to which string a piece of text belongs. Due: no conflict"""
    _stands(before + conflict(ours, theirs) + after, language, 2, 6)


@pytest.mark.parametrize("before, after", [("", ""), ("<h1>one</h1>\n", "<?php echo 1; ?>\n"), ("<?php echo '?>'; // x ?> <b>\n", "<?php\n"),
                                           ("<?= $t ?>\n<p>it's `\"</p>\n", "\n")],
                         ids=["no PHP at all", "before the first tag", "after a closing tag in a comment", "after a quote in the HTML"])
def test_marks_in_the_html_of_a_php_file(before, after):
    first = before.count("\n") + 1
    _stands(before + conflict("<p>one</p>\n", "<p>two</p>\n") + after, "php", first, first + 4)


@pytest.mark.parametrize("before, after", [("<?php\n$a = '\n", "';\n"), ('<?php\n$a = "\n', '";\n'), ("<?php\n/*\n", "*/\n"),
                                           ("<?php\n$a = <<<'T'\n", "T;\n"), ("<?php\n__halt_compiler();\n", "")],
                         ids=["a string", "a string with holes", "a comment", "a nowdoc", "data"])
def test_marks_that_php_does_not_put_out_by_themselves(before, after):
    assert whole_conflict(before + conflict("one\n", "two\n") + after, "php") is None


def test_the_conflict_in_the_html_after_a_string_that_shows_one():
    """The lines asked about once more leave the reading of the rest as it is"""
    text = "<?php\n$a = '\n" + conflict("one\n", "two\n") + "';\n?>\n" + conflict("<p>\n", "<b>\n") + "<?php\n$b = '\n" + conflict("", "") + "';\n"
    assert whole_conflicts(text, "php", js_imports=extract_js_imports) == [(10, 14)]


def test_a_conflict_after_a_template_with_holes_that_builds_one():
    _stands(_in_a_template("${ours}\n", "${theirs}\n") + _marked("javascript"), "javascript", 8, 12)


# ---------- no conflict ----------

@pytest.mark.parametrize("text", [
    opening() + JS[3], middle() + JS[3], closing() + JS[3], opening() + JS[1] + middle() + JS[3],
    opening() + JS[1] + closing() + JS[3], middle() + JS[1] + opening() + JS[2] + closing() + JS[3],
    closing() + JS[1] + middle() + JS[2] + opening() + JS[3], opening() + base() + closing() + JS[3],
    conflict(JS[1], JS[2]).replace("<" * 7 + " ", " " + "<" * 7 + " "), "", JS[3],
], ids=["the first alone", "the second alone", "the third alone", "no third", "no second", "the second first",
        "turned round", "the base part alone", "a mark inside a line", "an empty text", "a text without marks"])
def test_marks_that_are_no_whole_conflict(text):
    assert whole_conflict(text, "javascript") is None


@pytest.mark.parametrize("language, before, after", [("javascript", "const shown = `\n", "`;\n"), ("python", 'SHOWN = """\n', '"""\n'),
                                                     ("javascript", "/*\n", "*/\n")], ids=["a template", "a string", "a comment"])
def test_a_whole_literal_that_shows_a_conflict(language, before, after):
    shown = conflict("a\n", "b\n")
    assert whole_conflict(before + shown + after, language) is None


@pytest.mark.parametrize("language, before, ours, theirs, after", [
    ("javascript", "const shown = `\n", "${ours}\n", "${theirs}\n", "`;\n"),
    ("typescript", "const shown: string = `\n", "${ours}\n", "${theirs}\n", "`;\n"),
    ("python", 'SHOWN = f"""\n', "{ours}\n", "{theirs}\n", '"""\n'), ("python", "SHOWN = rt\'\'\'\n", "{ours}\n", "{theirs}\n", "\'\'\'\n"),
], ids=["a template literal", "a template in TypeScript", "an f-string", "a t-string"])
def test_one_literal_that_builds_a_conflict_text(language, before, ours, theirs, after):
    """A sound file: the three marks stand in the text of one literal, with holes between them"""
    assert whole_conflict(before + conflict(ours, theirs) + after, language) is None


def test_without_the_reader_of_imports_the_answer_is_a_conflict():
    """A caller that forgets it gets the answer that is safe"""
    assert whole_conflict_of(_in_a_template("${ours}\n", "${theirs}\n"), "javascript") == (2, 6)


def test_every_caller_hands_in_the_reader_of_imports():
    """A caller that forgets it would take a sound template with holes for a conflict, and nothing would say so. No caller in the
    package is left out: each can be given JavaScript or TypeScript"""
    package, calls, without = Path(headrace.__file__).parent, [], []
    for path in sorted(package.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in (
                    "whole_conflict", "whole_conflicts"):
                calls.append(path.name)
                if "js_imports" not in [keyword.arg for keyword in node.keywords]:
                    without.append(f"{path.relative_to(package).as_posix()}:{node.lineno}")
    assert calls and without == [], (calls, without)


def test_the_text_is_read_once_however_many_conflicts_it_shows(monkeypatch):
    """The question about one literal is asked for each three marks, and the text is lexed and its imports are read once"""
    from headrace import js_masking
    asked, real = [], js_masking.template_texts
    monkeypatch.setattr(js_masking, "template_texts", lambda text: asked.append("texts") or real(text))
    text = 50 * _in_a_template("${ours}\n", "${theirs}\n") + _marked("javascript")
    found = whole_conflicts(text, "javascript", js_imports=lambda code: asked.append("imports") or extract_js_imports(code))
    assert found == [(351, 355)] and sorted(asked) == ["imports", "texts"], (found, asked)


def test_open_a_real_conflict_in_the_text_of_one_template_is_not_found():
    """OPEN, a stated limit and the price of the cells above: nothing in the text tells the two apart. No import is lost by it"""
    text = _in_a_template("<li>${a}</li>\n", "<li>${b}</li>\n", "import { a, b } from './rows.js';\nconst view = html`<ul>\n", "</ul>`;\n")
    assert whole_conflict(text, "javascript") is None


@pytest.mark.parametrize("length", [6, 8, 10])
def test_open_marks_of_another_length_are_not_known(length):
    """OPEN, a stated limit (the designer's P4 of 2026-12-28): git writes marks of another length where a project sets
    conflict-marker-size"""
    assert whole_conflict(conflict(JS[1], JS[2], length=length) + JS[3], "javascript") is None


def test_a_language_that_the_table_does_not_hold():
    assert whole_conflict(_marked("javascript"), "no such language") is None


# ---------- what the scan keeps ----------

IN_STRINGS = in_strings("import b\n", "import c\n", "\n\ndef one():\n    return 1\n")


def _held(root, files, language="javascript"):
    """The per-file results of a scan of these files"""
    root.mkdir(exist_ok=True)
    put(root, {".headrace/rules.yaml": f"language: {language}\n", **files})
    guard = Headrace(str(root))
    guard.project_map
    return guard._scanner.held_infos()


def test_a_scan_keeps_where_the_conflict_stands(tmp_path):
    held = _held(tmp_path, {"src/a.js": JS[3] + _marked("javascript"), "src/b.js": JS[3]})
    assert held["src/a.js"].conflict == [2, 6] and held["src/a.js"].parse_error is None
    assert held["src/b.js"].conflict is None


@pytest.mark.parametrize("language, rel, beside", [("javascript", "src/a.js", {"src/b.js": JS[3]}), ("python", "a.py", {"b.py": "X = 1\n"})],
                         ids=["javascript", "python, which does not parse"])
def test_so_does_a_scan_that_another_process_stored(tmp_path, monkeypatch, language, rel, beside):
    files = {rel: _marked(language), **beside}
    root = put(tmp_path, {".headrace/rules.yaml": f"language: {language}\n", **files})
    for name in files:
        os.utime(root / name, (1_600_000_000, 1_600_000_000))
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))
    subprocess.run([sys.executable, "-m", "headrace", "check", "."], cwd=root, env=env, capture_output=True, timeout=120)
    read, parse = [], ProjectScanner.parse_path
    monkeypatch.setattr(ProjectScanner, "parse_path", lambda self, rel, *more: read.append(rel) or parse(self, rel, *more))
    held = _held(root, {}, language)
    assert read == [] and held[rel].conflict == [1, 5] and (held[rel].parse_error is not None) == (language == "python")


def test_so_does_the_entry_of_a_parallel_scan(tmp_path):
    put(tmp_path, {"src/a.js": _marked("javascript")})
    scanning = ProjectScanning(tmp_path, "javascript", gitignore=None)

    class Made:
        def add(self, *entry):
            pass
    entry = scanning._scan_single_file("src/a.js", [], Made())
    assert entry["conflict"] == [1, 5]
    assert scanning._info_from_cache("src/a.js", json.loads(json.dumps(entry))).conflict == [1, 5]


def test_a_python_file_that_parses_keeps_the_words_of_its_text(tmp_path):
    info = _held(tmp_path, {"a.py": IN_STRINGS}, "python")["a.py"]
    assert info.parse_error is None and info.conflict == [2, 14]
    assert info.unread_names is not None and file_info.names_word(info.unread_names, "c")
    assert not file_info.names_word(info.unread_names, "absent")


def test_where_its_text_is_not_known_whole_it_keeps_none(tmp_path):
    """A declaration that names no encoding: the text is the lenient one (source_decoding.Source.lenient)"""
    info = _held(tmp_path, {"a.py": "# coding: nosuchcodec\n" + IN_STRINGS}, "python")["a.py"]
    assert info.parse_error is None and info.conflict == [3, 15] and info.unread_names is None


def test_a_file_that_only_its_utf_8_text_parses_is_in_conflict_too(tmp_path):
    """By its declared encoding the name in full width is no name; the words of both readings count, as for an unread file"""
    text = "# coding: latin-1\n" + in_strings("import \uff42\n", "import c\n", "# caf\u00e9\n")
    info = _held(tmp_path, {"a.py": text}, "python")["a.py"]
    assert info.parse_error is None and info.conflict == [3, 15]
    assert all(file_info.names_word(info.unread_names, word) for word in ("b", "c"))


def test_a_python_file_that_does_not_parse_keeps_both(tmp_path):
    """Its parse_error, by which it is an unread old file, and where the conflict stands"""
    info = _held(tmp_path, {"a.py": _marked("python")}, "python")["a.py"]
    assert info.parse_error is not None and info.conflict == [1, 5] and file_info.names_word(info.unread_names, "c")


def test_a_python_text_that_does_not_parse_for_another_reason_has_no_conflict(tmp_path):
    assert _held(tmp_path, {"a.py": "def one(:\n"}, "python")["a.py"].conflict is None


def test_a_text_that_was_not_decoded_has_no_conflict(tmp_path):
    """A NUL in its code: nothing of the text is known"""
    info = _held(tmp_path, {"src/a.js": _marked("javascript") + "const a = \0;\n"})["src/a.js"]
    assert info.parse_error is not None and info.conflict is None


@pytest.mark.parametrize("rel, language, text", [("src/a.js", "javascript", _marked("javascript")), ("a.py", "python", IN_STRINGS)])
def test_no_result_of_a_scan_shows_it(tmp_path, monkeypatch, rel, language, text):
    """The scan results of a file in conflict, key by key, are those of a scan that knows no such rule"""
    def result(name):
        put((tmp_path / name), {".headrace/rules.yaml": f"language: {language}\n", rel: text})
        found = json.loads(json.dumps(Headrace(str(tmp_path / name)).project_map).replace(str(tmp_path / name), "ROOT"))
        return {key: value for key, value in found.items() if key not in ("scan_time", "timestamp")}
    known = result("known")
    monkeypatch.setattr(scanner, "whole_conflict", lambda *asked, **handed: None, raising=False)
    without = result("without")
    assert known.keys() == without.keys() and [key for key in known if known[key] != without[key]] == []
    assert all("conflict" not in entry for entry in known["files"])
