"""The code inside the hole of an interpolated string is read as code (the designer's answer 5 of 2026-12-12, C):
in JavaScript/TypeScript, Kotlin, C# and PHP as in Swift, in one change. The text of a string outside its holes stays
masked, a string nested in a hole is a string again, and a C# format clause is text.

"Make them one" needs a test that says so: for each of the four languages, the same forbidden dependency on its own
line and inside a hole, and the same dangerous call in both, give identical verdicts. Kotlin cannot hold an import
in a hole (an import is a header directive, and Headrace reads no qualified name as a Kotlin dependency): a test
below holds that fact, and the Kotlin pair that touches an import is the use of a wildcard import's name."""
import pytest

import _changelog
from headrace import Headrace
from headrace.checkers.js_source import mask_js
from headrace.js_scan import extract_js_imports
from headrace.jvm_symbols import referenced_names
from headrace.source_masking import mask_source

DANGEROUS = "forbidden_patterns:\n  dangerous_calls: true\n"


def _project(tmp_path, marker, files, rules=None):
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    (root / marker).write_text(files.pop(marker, ""), encoding="utf-8")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root))


def _verdict(guard, rel, code):
    """What a check says of code, without the line numbers: the findings (kind and message), the score, the go-ahead"""
    result = guard.check_new_code(rel, code)
    return sorted((v.type, v.message) for v in result.violations), result.risk_score, result.go_ahead


def _pair(guard, rel, line, hole, kind):
    """The verdicts of the same thing on its own line and in a hole; they must be identical and hold kind"""
    alone, inside = _verdict(guard, rel, line), _verdict(guard, rel, hole)
    assert any(found == kind for found, _ in alone[0]), alone
    assert inside == alone
    return alone


# ---------- JavaScript / TypeScript ----------

JS_FILES = {"package.json": "{}", "src/repositories/db.js": "export function get() { return 1; }\n"}


def test_js_a_require_in_a_hole_is_the_same_layer_finding_as_on_its_own_line(tmp_path):
    """No rules file: the built-in layers (views must not depend on repositories) judge both"""
    guard = _project(tmp_path, "package.json", dict(JS_FILES))
    verdict = _pair(guard, "src/views/page.js", 'const s = require("../repositories/db.js").get();\n',
                    'const s = `${require("../repositories/db.js").get()}`;\n', "dependency")
    assert verdict[2] is False


def test_js_an_eval_in_a_hole_is_the_same_dangerous_call_as_on_its_own_line(tmp_path):
    guard = _project(tmp_path, "package.json", dict(JS_FILES), DANGEROUS)
    _pair(guard, "src/lib/run.js", "const s = f(eval(p));\n", "const s = `${f(eval(p))}`;\n", "pattern")


def test_js_the_code_of_a_hole_is_read_and_the_text_around_it_is_not():
    code = 'const s = `see require("a") ${require("../repositories/db")} and ${`in ${eval(x)} "q"`} end`;\n'
    masked = mask_js(code)
    assert extract_js_imports(code) == [("../repositories/db", 1)]
    assert "require(" in masked and "eval(x)" in masked
    assert "see" not in masked and "and" not in masked and "end" not in masked and '"q"' not in masked
    assert len(masked) == len(code)


def test_js_a_string_or_comment_in_a_hole_is_masked_and_braces_balance():
    code = 'const s = `${ f("require(\'a\')", /* eval(x) */ {a: 1}) }`;\nimport y from "z";\n'
    masked = mask_js(code)
    assert "require" not in masked and "eval" not in masked
    assert "{a: 1}" in masked and masked.count("{") == masked.count("}")
    assert extract_js_imports(code) == [("z", 2)]


def test_js_a_regex_literal_in_a_hole_is_masked():
    masked = mask_js("const s = `${ x.replace(/eval\\(/g, '') }`;\n")
    assert "x.replace(" in masked and "eval" not in masked


def test_js_set_timeout_with_a_template_is_still_a_string_argument(tmp_path):
    guard = _project(tmp_path, "package.json", dict(JS_FILES), DANGEROUS)
    found = _verdict(guard, "src/lib/t.js", "setTimeout(`x${y}`, 1);\n")[0]
    assert any(kind == "pattern" and "setTimeout" in message for kind, message in found), found


# ---------- Kotlin ----------

KT_FILES = {"build.gradle.kts": "",
            "src/main/kotlin/com/acme/repositories/Db.kt": "package com.acme.repositories\nobject Db { fun get() = 1 }\n"}


def test_kotlin_an_exec_in_a_hole_is_the_same_dangerous_call_as_on_its_own_line(tmp_path):
    guard = _project(tmp_path, "build.gradle.kts", dict(KT_FILES), DANGEROUS)
    rel = "src/main/kotlin/com/acme/lib/Run.kt"
    _pair(guard, rel, "package com.acme.lib\nfun r(c: String) = f(Runtime.getRuntime().exec(c))\n",
          'package com.acme.lib\nfun r(c: String) = "${f(Runtime.getRuntime().exec(c))}"\n', "pattern")
    _pair(guard, rel, "package com.acme.lib\nfun r(c: String) = f(Runtime.getRuntime().exec(c))\n",
          'package com.acme.lib\nfun r(c: String) = """${f(Runtime.getRuntime().exec(c))}"""\n', "pattern")


KT_LAYERS = ('layers:\n  - name: views\n    pattern: "src/main/kotlin/com/acme/views/**"\n'
             '    forbidden_dependencies: [repositories]\n  - name: repositories\n'
             '    pattern: "src/main/kotlin/com/acme/repositories/**"\n    forbidden_dependencies: []\n')


def test_kotlin_no_import_pair_can_be_written(tmp_path):
    """Why the import pair of the other three languages has no Kotlin form: an import is a header directive, which
    no hole can hold, and a qualified name is no Kotlin dependency on its own line or in a hole (both pass), while a
    wildcard import is judged by its package, wherever its names are used (both fail on the import line). The row
    "an import in a hole" of Kotlin in the conformance table (tests/conformance/lexical_forms.py) names this test, so
    the absence is explained where the audit starts (the designer, 2026-12-18)"""
    guard = _project(tmp_path, "build.gradle.kts", dict(KT_FILES), KT_LAYERS)
    rel = "src/main/kotlin/com/acme/views/V.kt"
    qualified = _pair_any(guard, rel, "package com.acme.views\nfun s() = com.acme.repositories.Db.get()\n",
                          'package com.acme.views\nfun s() = "${com.acme.repositories.Db.get()}"\n')
    assert qualified[2] is True and not any(kind == "dependency" for kind, _ in qualified[0])
    wildcard = _pair_any(guard, rel, "package com.acme.views\nimport com.acme.repositories.*\nfun s() = Db.get()\n",
                         'package com.acme.views\nimport com.acme.repositories.*\nfun s() = "${Db.get()}"\n')
    assert wildcard[2] is False and any(kind == "dependency" for kind, _ in wildcard[0])


def _pair_any(guard, rel, line, hole):
    alone, inside = _verdict(guard, rel, line), _verdict(guard, rel, hole)
    assert inside == alone
    return alone


@pytest.mark.parametrize("hole", ['"${Db.get()}"', '"""${Db.get()}"""', '"$Db"', '"""$Db"""'])
def test_kotlin_a_name_used_only_in_a_hole_is_used_as_on_its_own_line(hole):
    """The use that links a wildcard import to its files: the same name on its own line and in a hole"""
    line = referenced_names("package v\nimport r.*\nfun s() = Db.get()\n", "kotlin")
    inside = referenced_names("package v\nimport r.*\nfun s() = " + hole + "\n", "kotlin")
    assert "Db" in line and "Db" in inside


def test_kotlin_the_code_of_a_template_is_read_and_the_text_around_it_is_not():
    code = 'val s = "exec( ${run("text exec(")} and $name.more \\$skip $$ end"\n'
    masked = mask_source(code, "kotlin")
    assert "run(" in masked and "name" in masked
    for text in ("text", "and", "more", "skip", "end"):
        assert text not in masked, text
    assert masked.count("exec") == 0 and len(masked) == len(code)


def test_kotlin_multi_dollar_strings_open_holes_with_their_count():
    code = 'val s = $$"""$x ${y} $$z $${w}"""\n'
    tail = mask_source(code, "kotlin")[code.index('"""'):]
    assert "z" in tail and "w" in tail and "x" not in tail and "y" not in tail


# ---------- C# ----------

CS_FILES = {"App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup><RootNamespace>App</RootNamespace>"
                          "</PropertyGroup></Project>",
            "src/repositories/Db.cs": "namespace App.Repositories { public class Db { public static string Get() "
                                      "=> \"\"; } }\n"}


def test_csharp_a_type_of_a_using_used_in_a_hole_is_the_same_layer_finding_as_on_its_own_line(tmp_path):
    """No rules file: the built-in layers judge both. A C# using counts by the types the file uses"""
    guard = _project(tmp_path, "App.csproj", dict(CS_FILES))
    head = "using App.Repositories;\nnamespace App.Views { public class P { public string S() { "
    verdict = _pair(guard, "src/views/P.cs", head + "return F(Db.Get()); } } }\n",
                    head + 'return $"{F(Db.Get())}"; } } }\n', "dependency")
    assert verdict[2] is False


@pytest.mark.parametrize("hole", ['$"{F(Process.Start("cmd", "/c " + c))}"',
                                  '$@"{F(Process.Start("cmd", "/c " + c))}"',
                                  '$$"""{{F(Process.Start("cmd", "/c " + c))}}"""'])
def test_csharp_a_process_start_in_a_hole_is_the_same_dangerous_call_as_on_its_own_line(tmp_path, hole):
    guard = _project(tmp_path, "App.csproj", dict(CS_FILES), DANGEROUS)
    head = "using System.Diagnostics;\nclass P { string S(string c) { return "
    _pair(guard, "src/lib/P.cs", head + 'F(Process.Start("cmd", "/c " + c)); } }\n', head + hole + "; } }\n", "pattern")


def test_csharp_the_code_of_a_hole_is_read_and_its_format_clause_is_not():
    code = 'var s = $"a {{x}} {Run(c),-10:exec(N2} b {{";\n'
    masked = mask_source(code, "csharp")
    assert "Run(c),-10" in masked
    for text in (" a ", "x", "exec", "N2", " b "):
        assert text not in masked, text
    assert masked.count("{") == masked.count("}") == 1


def test_csharp_raw_strings_open_holes_with_their_brace_count():
    code = 'var s = $$"""a {x} {{Run(c)}} {{{Go()}}} b""";\n'
    masked = mask_source(code, "csharp")
    assert "Run(c)" in masked and "Go()" in masked
    assert "x" not in masked and " a " not in masked and " b" not in masked
    assert masked.count("{") == masked.count("}") == 2


def test_csharp_a_string_nested_in_a_hole_is_a_string():
    masked = mask_source('var s = $"{F("exec(", $"{G()} text")}";\n', "csharp")
    assert "F(" in masked and "G()" in masked and "exec" not in masked and "text" not in masked


# ---------- PHP ----------

PHP_FILES = {"composer.json": "{}", "src/repositories/db.php": "<?php\nfunction get() { return 1; }\n"}


def test_php_an_include_in_a_hole_is_the_same_layer_finding_as_on_its_own_line(tmp_path):
    """No rules file: the built-in layers judge both"""
    guard = _project(tmp_path, "composer.json", dict(PHP_FILES))
    call = "$app->run(function () { require '../repositories/db.php'; })"
    verdict = _pair(guard, "src/views/page.php", "<?php\n" + call + ";\n", '<?php\n$s = "{' + call + '}";\n',
                    "dependency")
    assert verdict[2] is False


@pytest.mark.parametrize("hole", ['"{$o->m(system($c))}"', '"${o(system($c))}"', "<<<EOT\n{$o->m(system($c))}\nEOT"])
def test_php_a_system_in_a_hole_is_the_same_dangerous_call_as_on_its_own_line(tmp_path, hole):
    guard = _project(tmp_path, "composer.json", dict(PHP_FILES), DANGEROUS)
    line, inside = "<?php\n$s = $o->m(system($c));\n", "<?php\n$s = " + hole + ";\n"
    alone = _verdict(guard, "src/lib/run.php", line)
    found = _verdict(guard, "src/lib/run.php", inside)
    assert any(kind == "pattern" and "system" in message for kind, message in alone[0]), alone
    assert found == alone


def test_php_a_system_in_the_hole_of_a_shell_command_is_the_same_call_as_beside_that_command(tmp_path):
    """The backtick form of the pair (the look at repair/rf3, M3). A shell command is a dangerous call of its own, so
    the form that holds everything else equal is the same command with the call beside it on its line, against the
    call in the command's hole: identical verdicts, the command's own finding in both"""
    guard = _project(tmp_path, "composer.json", dict(PHP_FILES), DANGEROUS)
    alone = _verdict(guard, "src/lib/run.php", "<?php\n$s = `ls`; $t = $o->m(system($c));\n")
    found = _verdict(guard, "src/lib/run.php", "<?php\n$s = `ls {$o->m(system($c))}`;\n")
    for word in ("system", "backtick"):
        assert any(kind == "pattern" and word in message for kind, message in alone[0]), (word, alone)
    assert found == alone


def test_php_the_code_of_an_interpolation_is_read_and_the_text_around_it_is_not():
    code = '<?php\n$s = "exec( {$a->run("text")} and ${b} $c->d $e?->f $g[0] $h[k] \\$skip end";\n'
    masked = mask_source(code, "php")
    assert "$a->run(" in masked and "{b}" in masked
    for kept in ("$c->d", "$e?->f", "$g[0]", "$h[k]"):
        assert kept in masked, kept
    for text in ("exec", "text", "and", "skip", "end"):
        assert text not in masked, text


def test_php_a_heredoc_follows_its_holes_and_a_nowdoc_has_none():
    code = '<?php\n$s = <<<EOT\nexec( {$a->run()} "q" $b\nEOT;\n$t = <<<\'NOW\'\n{$c->run()}\nNOW;\n'
    masked = mask_source(code, "php")
    assert "$a->run()" in masked and "$b" in masked
    assert "exec" not in masked and '"q"' not in masked and "$c" not in masked


# The second look at rf3, M1: the heredoc's end is found by the lexer that reads its holes, not by a search for its
# label before them: a label line inside a string of a hole (PHP lexes a hole as code) does not end the heredoc
PHP_LABEL_IN_A_HOLE = "<?php\n$s = <<<EOT\n{$o->m(\"\nEOT\n\")}\nEOT;\n"


def test_php_a_heredoc_label_inside_a_string_of_a_hole_does_not_end_the_heredoc(tmp_path):
    """The look's probe: a forbidden require after the heredoc is the same layer finding as after a plain one"""
    guard = _project(tmp_path, "composer.json", dict(PHP_FILES))
    after = "require '../repositories/db.php';\n$t = '\"' . '';\n"
    alone = _verdict(guard, "src/views/page.php", "<?php\n$s = <<<EOT\nx\nEOT;\n" + after)
    inside = _verdict(guard, "src/views/page.php", PHP_LABEL_IN_A_HOLE + after)
    assert any(kind == "dependency" for kind, _ in alone[0]) and inside == alone


@pytest.mark.parametrize("code, kept, gone", [
    (PHP_LABEL_IN_A_HOLE + "run();\n", ["$o->m(", "run();"], ["EOT\n\""]),
    ("<?php\n$s = <<<EOT\nEOT;\nrun();\n", ["run();"], []),                       # an empty body
    ("<?php\n$s = <<<EOT\n  a {$b}\n  EOT;\nrun();\n", ["{$b}", "run();"], ["a "]),  # an indented label
    ("<?php\n$s = <<<EOT\r\nx\\\r\nEOT;\r\nrun();\r\n", ["run();"], ["x"]),  # a backslash, then CR LF
    ("<?php\n$s = <<<EOT\nx\\\nEOT;\nrun();\n", ["run();"], ["x"]),  # a backslash, then LF
    ("<?php\n$s = <<<\"EOT\"\nx {$b}\nEOTX\nEOT;\nrun();\n", ["{$b}", "run();"], ["EOTX"]),  # a longer name
    ("<?php\n$s = <<<EOT\nx {$b(\"\nEOT;\nrun();\n", ["{$b("], ["run();"]),     # a hole left open: to the end
])
def test_php_a_heredoc_ends_at_its_label_as_the_lexer_reads_it(code, kept, gone):
    masked = mask_source(code, "php")
    assert len(masked) == len(code)
    for piece in kept:
        assert piece in masked, (piece, masked)
    for piece in gone:
        assert piece not in masked, (piece, masked)


def test_php_a_single_quoted_string_in_an_interpolation_is_a_string():
    """The second look at rf3, L4: a } or a " inside it ends nothing, and its content is masked; the code around it
    and its quotes stay"""
    code = "<?php\n$s = \"{$a['exec(\"}']} text\";\nrun();\n"
    masked = mask_source(code, "php")
    assert "$a[''" not in masked and "$a['" in masked and "']}" in masked and "run();" in masked
    assert "exec" not in masked and "text" not in masked and len(masked) == len(code)


def test_php_backticks_keep_their_pairs_and_mask_their_shell_text():
    code = '<?php\n$s = `ls -l {$d->path()} $x`;\n'
    masked = mask_source(code, "php")
    assert "$d->path()" in masked and "$x" in masked and "ls" not in masked
    assert masked.count("`") == 2


def test_php_the_backtick_operator_is_counted_once_per_shell_command():
    """php.py reports each pair of backticks the masked source keeps: one per shell command, the one nested in an
    interpolation of another included (its text masked, its backticks kept)"""
    from headrace.checkers.patterns import ForbiddenPatternChecker
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    one = checker.check('<?php\n$s = `ls {$a->b("`")} -l`;\n', "php")
    two = checker.check('<?php\n$s = `ls {$a->b(`pwd`)} -l`;\n', "php")
    assert len([v for v in one if "backtick" in v.message]) == 1
    assert len([v for v in two if "backtick" in v.message]) == 2


def test_the_documents_say_the_code_of_a_hole_is_read():
    """The designer's conditions: GUIDE.md and CONFIG.md say it for the four languages, Swift's sentence stays as it
    was, and the release note announces the findings existing projects may gain"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    readme, config = (root / "docs/GUIDE.md").read_text("utf-8"), (root / "CONFIG.md").read_text("utf-8")
    for phrase in ("the code of a hole stays and is read as any other code",
                   "the code of the templates (`$name` and `${...}`",
                   "the code of the interpolations (`{$...}`, `${...}`, and the simple `$name`",
                   "the code of the holes staying (an alignment after a comma included) and read as any other code",
                   "are masked first, the code of the holes stays"):
        assert readme.count(phrase) == 1, phrase
    for phrase in ("the text of template literals around their `${...}` holes (whose code stays)",
                   "the text of Kotlin strings and raw strings around their templates (`${...}` and `$name`, whose code "
                   "stays)", "around their interpolations (`{$...}`, `${...}`, and `$name`, `$a[0]`, `$a->b`, `$a?->b`, whose "
                   "code stays)", "the text of interpolated strings around their holes (`{...}`, whose code stays; a "
                   "format clause after a `:` is text)"):
        assert readme.count(phrase) == 1, phrase
    assert "The code inside the hole of an interpolated string is code and takes part, in JavaScript/TypeScript, " \
           "Kotlin, C#, PHP, and Swift alike" in config
    assert "the code of a hole is read as code, so `` `${eval(p)}` `` is the call `eval`" in config
    note = _changelog.entry("**The code inside the hole of an interpolated string is read as code**", "0.1.0",
                            "Changed")
    for phrase in ("existing projects may gain findings", "stays off by default", "a project that wrote no rule",
                   "No `import` can be written in a Kotlin hole",
                   # the twin of the conformance row KOTLIN_SCRIPT_REMAINDER (tests/conformance/lexical_forms.py)
                   "One road is known and accepted: in a top-level statement before a file's first declaration (the "
                   "form of a Kotlin script), a `${...}` hole that spans lines and starts a line with `import` can "
                   "give a false import"):
        assert phrase in note, phrase


@pytest.mark.parametrize("language, code", [("csharp", "var s = $\"{Run('q')}\";\n"),
                                            ("kotlin", "val s = \"${run('q')}\"\n")])
def test_a_character_literal_in_a_hole_is_masked(language, code):
    masked = mask_source(code, language)
    assert "un(" in masked and "q" not in masked


def test_an_interpolation_left_open_at_the_end_is_code_and_said_not_to_close():
    for language, code in (("kotlin", 'val s = """${ run(c)'), ("csharp", 'var s = $"""{ Run(c)'),
                           ("php", '<?php $s = "{$a->run(c)')):
        unclosed: list = []
        masked = mask_source(code, language, unclosed=unclosed)
        assert "un(c)" in masked and unclosed, language


def test_a_one_line_string_cut_inside_its_hole_has_one_span_over_its_text_and_hole():
    """Its holes may not cross the line: the string ends at the line break, and what was read in the hole goes with
    it, so the spans stay disjoint (one span from the string's text to the line break)"""
    from headrace.masking_csharp import _csharp_string_end
    from headrace.masking_jvm_php import _kotlin_string_end
    spans: list = []
    assert _kotlin_string_end('"a ${f("x",\n1) b', 1, False, state={"multiline": False}, spans=spans) == (11, 11)
    assert spans == [(1, 11)]
    spans = []
    assert _csharp_string_end('$"a {f("x",\n1) b', 2, 1, "regular", state={"multiline": False}, spans=spans) == (11, 11)
    assert spans == [(2, 11)]


def test_kotlin_a_call_after_a_template_closed_on_a_cut_line_is_lost_and_said(tmp_path):
    """The case that keeps "forbidden patterns" in core_unclosed.AFFECTED["kotlin"][LINE]: a regular string whose
    template closes on a later line and which never closes ends at that line, so a call after the template's } on
    that line is the string's text, as Kotlin's lexer reads it; the check does not report it and says so"""
    guard = _project(tmp_path, "build.gradle.kts", {"build.gradle.kts": ""}, DANGEROUS)
    code = ('package a\nfun f(c: String) {\n    val s = "a ${ c.let {\n        it } } b; Runtime.getRuntime().exec(c)\n'
            '    val t = 1\n}\n')
    result = guard.check_new_code("src/main/kotlin/a/F.kt", code)
    assert not [v for v in result.violations if v.type == "pattern"]
    assert "forbidden patterns for Kotlin (the code's quoting does not close after line 3)" in result.skipped_checks


# ---------- the look at repair/rf3 (bugfix-queue/reports/repair-rf3-review.md) ----------

PHP_HOLE_COMMENTS = ["/* system($c) */", "# system($c)\n", "// system($c)\n"]


@pytest.mark.parametrize("comment", PHP_HOLE_COMMENTS)
def test_php_a_comment_in_an_interpolation_is_a_comment_as_on_its_own_line(tmp_path, comment):
    """H1 of the look: the code of {$...} is lexed as PHP lexes code, its comments included (the three forms), so a
    call in such a comment is no call, with the verdict of the same comment in code on its own line"""
    code = '<?php\n$s = "{$a->b(1 ' + comment + ', go())}";\n$t = run();\n'
    masked = mask_source(code, "php")
    assert "system" not in masked and "$a->b(1" in masked and "go()" in masked and "run()" in masked
    assert len(masked) == len(code) and masked.count("\n") == code.count("\n")
    guard = _project(tmp_path, "composer.json", dict(PHP_FILES), DANGEROUS)
    alone = _verdict(guard, "src/lib/run.php", "<?php\n$s = $a->b(1 " + comment + ", go());\n")
    inside = _verdict(guard, "src/lib/run.php", '<?php\n$s = "{$a->b(1 ' + comment + ', go())}";\n')
    assert inside == alone and not any(kind == "pattern" for kind, _ in alone[0])


@pytest.mark.parametrize("opening", ["{$a->b(1 ", "${a(1 "])
def test_php_a_commented_include_in_an_interpolation_is_no_dependency(tmp_path, opening):
    """H1, the reviewer's case: no rules file, the built-in layers; the include stands in a comment of the hole"""
    guard = _project(tmp_path, "composer.json", dict(PHP_FILES))
    code = '<?php\n$s = "' + opening + "/* require __DIR__ . '/../repositories/db.php'; */)}\";\n"
    found, _, go_ahead = _verdict(guard, "src/views/x.php", code)
    assert go_ahead is True and not any(kind == "dependency" for kind, _ in found), found


def test_php_a_backtick_in_a_comment_of_an_interpolation_opens_no_shell_command(tmp_path):
    """H2 of the look: a lone backtick in a hole's comment masked the rest of the file, and the include after it
    was lost; a pair of them was a shell command"""
    guard = _project(tmp_path, "composer.json", dict(PHP_FILES))
    code = "<?php\n$s = \"{$a /* a ` b */ }\";\nrequire '../repositories/db.php';\n"
    result = guard.check_new_code("src/views/page.php", code)
    assert [v.line for v in result.violations if v.type == "dependency"] == [3]
    assert not [note for note in result.skipped_checks if "does not close" in note]
    from headrace.checkers.patterns import ForbiddenPatternChecker
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    assert not [v for v in checker.check('<?php\n$s = "{$a /* see `man` */ }";\n', "php") if "backtick" in v.message]


def test_php_an_attribute_in_an_interpolation_is_code_and_a_line_comment_ends_at_a_close_tag():
    """#[ opens an attribute, not a comment, in a hole as in code; and a // or # comment of a hole ends at ?> as one
    in code does (masking_jvm_php._php_line_comment)"""
    masked = mask_source('<?php\n$s = "{$a->b(#[A] fn() => run())}";\n', "php")
    assert "#[A] fn() => run()" in masked
    from headrace.masking_jvm_php import _php_string_end
    code = '"{$a // c ?> }"'
    spans: list = []
    assert _php_string_end(code, 1, '"', spans) == (14, 15)
    assert (5, 10) in spans and "".join(code[a:b] for a, b in spans if b > a) == "// c "


def test_php_a_comment_left_open_in_an_interpolation_runs_to_the_end_and_is_said():
    unclosed: list = []
    code = '<?php $s = "{$a /* system($c) }";\nsystem($d);\n'
    masked = mask_source(code, "php", unclosed=unclosed)
    assert "system" not in masked and unclosed == [code.index('"')]


class _Counted(str):
    """A text that counts the characters its slices copy"""
    copied = 0

    def __getitem__(self, key):
        piece = str.__getitem__(self, key)
        if isinstance(key, slice):
            _Counted.copied += len(piece)
        return piece


def _copied_by_masking(heredocs):
    code = _Counted("<?php\n" + "$a = <<<E\nx {$b}\nE;\n" * heredocs)
    _Counted.copied = 0
    masked = mask_source(code, "php")
    assert masked.count("{$b}") == heredocs and "x" not in masked
    return _Counted.copied, len(code)


def test_php_heredocs_are_masked_without_copying_the_source_once_per_heredoc():
    """H3 of the look: the heredoc handler copied the source from its start to the heredoc's end for every heredoc,
    the square of the count. Held by two sizes and the characters copied (never the clock): twice the heredocs copy
    about twice the characters, and no more than a few times the length of the text"""
    small, size = _copied_by_masking(200)
    large, double = _copied_by_masking(400)
    assert double == 2 * size - len("<?php\n")
    assert large <= 2.5 * small, (small, large)
    assert small <= 4 * size and large <= 4 * double, (small, size, large, double)


def test_csharp_a_format_clause_cut_by_its_line_is_text_up_to_the_line_break():
    """M1 of the look: the clause is text from its : to the line break that cuts it (no valid C#: a format clause
    holds no new-line); the hole's code after the break stays code"""
    code = 'var s = $"{x:exec(\nRun(c)}";\n'
    masked = mask_source(code, "csharp")
    assert "exec" not in masked and "Run(c)" in masked
    assert len(masked) == len(code) and masked.count("\n") == code.count("\n")


@pytest.mark.parametrize("new_line", ["\u2028", "\u2029", "\u0085"])
@pytest.mark.parametrize("opening", ['$@"', '$"', '$$"""{'])
def test_csharp_a_line_comment_in_a_hole_ends_at_every_csharp_new_line(new_line, opening):
    """A // comment in the code of a hole ends where one in code does: at any new-line character of C# (the line
    R-F's 17-3, which masking_lexicon.LINE_ENDS holds for code; found while carrying the line, 2026-12-17). Before,
    it ran to the line feed and hid the rest of the hole, its closing brace included"""
    closing = '}}"""' if opening.endswith("{") else '"'
    code = "var s = " + opening + "{ 1 // exec(c" + new_line + "+ Run(c) }" + closing + ";\nusing A.B;\n"
    unclosed: list = []
    masked = mask_source(code, "csharp", unclosed=unclosed)
    assert "Run(c)" in masked and "using A.B" in masked and "exec" not in masked and not unclosed
    assert len(masked) == len(code)


# ---------- the look's L3: a Kotlin $name whose name is a hard keyword (the lead's ruling of 2026-12-17) ----------

KT_KEYWORD_FILES = {"build.gradle.kts": ""}
KT_OWN_LINE = "package a\nfun f(`class`: Int, foo: Int): String {\n    return `class`.toString() + foo\n}\n"
KT_IN_A_HOLE = 'package a\nfun f(`class`: Int, foo: Int): String {\n    return "$class$foo"\n}\n'


def test_kotlin_a_keyword_named_identifier_in_a_hole_is_read_as_the_backticked_one_on_its_own_line(tmp_path):
    """The designer's pair (answer 5: "the same ... on its own line and inside a hole ... with identical verdicts")
    for the one form the masked text cannot show: Kotlin reads the name of a $name template as an identifier, `this`
    alone as a keyword (Kotlin.flex, SHORT_TEMPLATE_ENTRY), so "$class" is the identifier that code writes `class`.
    The readers take neither for a declaration: the same symbols, the same verdict, no naming or duplicate finding"""
    from headrace.jvm_symbols import jvm_symbols
    own, hole = jvm_symbols(KT_OWN_LINE, "kotlin"), jvm_symbols(KT_IN_A_HOLE, "kotlin")
    assert [t.name for t in hole.types] == [t.name for t in own.types] == []
    assert [f.name for f in hole.functions] == [f.name for f in own.functions] == ["f"]
    guard = _project(tmp_path, "build.gradle.kts", dict(KT_KEYWORD_FILES))
    alone = _verdict(guard, "src/main/kotlin/a/F.kt", KT_OWN_LINE)
    inside = _verdict(guard, "src/main/kotlin/a/F.kt", KT_IN_A_HOLE)
    assert inside == alone
    assert not [kind for kind, _ in alone[0] if kind in ("naming", "duplicate", "duplicate_content")], alone


def test_kotlin_this_and_an_ordinary_name_still_show_in_a_hole():
    """`this` is the one keyword a $name template reads as a keyword, and a name that only starts with a keyword, or
    is a soft keyword or a modifier (an ordinary identifier in Kotlin), is a name"""
    for code, shown in (('val s = "$this"\n', "this"), ('val s = "$name"\n', "name"), ('val s = "$classy"\n', "classy"),
                        ('val s = "$data $value $open"\n', "data"), ('val s = """$this.x $name"""\n', "this")):
        masked = mask_source(code, "kotlin")
        assert shown in masked and len(masked) == len(code), code
    assert "{`class`}" in mask_source('val s = "${`class`}"\n', "kotlin")


def test_kotlin_a_hard_keyword_as_the_name_of_a_hole_is_blanked_with_the_text():
    from headrace.masking_lexicon import HARD_KEYWORDS, TEMPLATE_KEYWORDS
    for word in sorted(HARD_KEYWORDS["kotlin"] - TEMPLATE_KEYWORDS["kotlin"]):
        for code in ('val s = "$' + word + '$foo"\n', 'val s = """a $' + word + ' $foo"""\n',
                     'val s = $$"""$$' + word + ' $$foo"""\n'):
            masked = mask_source(code, "kotlin")
            assert word not in masked[code.index('"'):] and "foo" in masked and len(masked) == len(code), code


# THE PIN: Kotlin's hard keywords as its documentation lists them ("Keywords and operators", Hard keywords), copied
# here as written. The product holds them once, in the lexicon (masking_lexicon.HARD_KEYWORDS, with its source and
# the dates beside it); this copy is the pin that holds that table whole, so a word dropped or added there is caught
# (the second look at rf3, L3; the designer's answer of 2026-12-18, point 3). `as?`, `!in` and `!is` are operators,
# not words. When Kotlin adds a keyword, both change together, after the page is read again
KOTLIN_DOCUMENTED_HARD_KEYWORDS = ("as", "break", "class", "continue", "do", "else", "false", "for", "fun", "if",
                                   "in", "interface", "is", "null", "object", "package", "return", "super", "this",
                                   "throw", "true", "try", "typealias", "typeof", "val", "var", "when", "while")


def test_the_hard_keywords_of_kotlin_in_the_lexicon_are_exactly_the_documented_ones():
    from headrace import masking_lexicon
    assert sorted(getattr(masking_lexicon, "HARD_KEYWORDS", {}).get("kotlin", ())) == \
        sorted(KOTLIN_DOCUMENTED_HARD_KEYWORDS)


def test_the_one_keyword_a_kotlin_short_template_reads_as_a_keyword_is_this():
    """Kotlin.flex, SHORT_TEMPLATE_ENTRY: after a $ the lexer reads `this` as the keyword and every other word as an
    identifier; the lexicon holds it beside the hard keywords, as one of them"""
    from headrace import masking_lexicon
    templates = getattr(masking_lexicon, "TEMPLATE_KEYWORDS", {}).get("kotlin")
    assert templates == {"this"} and templates <= masking_lexicon.HARD_KEYWORDS["kotlin"]


def _string_words(module) -> set:
    """Every word of every string constant of a module's code, its docstrings left out: each run of word characters,
    a regex's escapes (a backslash and the character after it) read as a break, so a keyword inside a regex such as
    r"class|fun" or r"\\bclass" is a word too"""
    import re
    return {word for text in _code_strings(module) for word in re.findall(r"\w+", re.sub(r"\\.", " ", text))}


def test_the_kotlin_masker_asks_the_lexicon_for_kotlins_keywords_and_holds_none():
    """The user's reminder of 2026-12-18 (one fact in one place, no list of literals at a site): a fact of the
    language lives in the lexicon, and the masker reads it there. No string constant of masking_jvm_php's code is a
    Kotlin hard keyword"""
    from headrace import masking_jvm_php
    assert not _string_words(masking_jvm_php) & set(KOTLIN_DOCUMENTED_HARD_KEYWORDS)


def test_the_names_a_kotlin_template_cannot_show_are_read_from_the_lexicon():
    from headrace import masking_jvm_php, masking_lexicon
    shown = getattr(masking_jvm_php, "_KOTLIN_NAMES_NOT_SHOWN", frozenset())
    hard = getattr(masking_lexicon, "HARD_KEYWORDS", {}).get("kotlin", frozenset())
    templates = getattr(masking_lexicon, "TEMPLATE_KEYWORDS", {}).get("kotlin", frozenset())
    assert hard and hard - templates <= shown and not templates & shown


KT_IMPORT_HEAD = "package a\nval import = 1\nval foo = 2\n"


@pytest.mark.parametrize("hole, own", [('val s = """\n$import $foo\n"""\n', "val s = import.toString() +\n    foo\n"),
                                       ('val s = """\n$import\n"""\n', "val s =\n    import.toString()\n")])
def test_kotlin_an_identifier_named_import_in_a_hole_forms_no_import(tmp_path, hole, own):
    """The lead's ruling of 2026-12-17 next to L3, by the same condition of the designer (identical verdicts):
    import is a soft keyword, an ordinary identifier, and two names side by side are no Kotlin code, so no line of
    code can read "import foo" outside the header; "$import $foo" at the start of a line of a raw string would leave
    just that in the masked text, a false import. $import is blanked with the text: the same imports and the same
    verdict as the names on their own lines, and an honest "$import" alone on its line gives no import either way"""
    from headrace.jvm_symbols import jvm_symbols
    in_hole, on_lines = jvm_symbols(KT_IMPORT_HEAD + hole, "kotlin"), jvm_symbols(KT_IMPORT_HEAD + own, "kotlin")
    assert [i.name for i in in_hole.imports] == [i.name for i in on_lines.imports] == []
    guard = _project(tmp_path, "build.gradle.kts", dict(KT_KEYWORD_FILES))
    alone = _verdict(guard, "src/main/kotlin/a/F.kt", KT_IMPORT_HEAD + own)
    assert _verdict(guard, "src/main/kotlin/a/F.kt", KT_IMPORT_HEAD + hole) == alone
    assert not [kind for kind, _ in alone[0] if kind == "dependency"], alone


def test_the_word_blanked_beside_the_hard_keywords_is_the_head_of_the_kotlin_import_shape_alone():
    """One soft keyword forms a phrase the readers of the masked text read: "import name" at the start of a line
    (kotlin_symbols._KOTLIN_IMPORT, which the recognizer and the dangerous-call reader's aliases read, and the lines
    jvm_symbols leaves out of the names a file uses). The masker blanks the word that heads that shape, read from
    the lexicon as the shape is (the designer, 2026-12-18: "Restricting it to this one soft keyword follows from the
    reader"); it is no hard keyword and is a keyword of the family's table"""
    from headrace import masking_lexicon
    from headrace.content_keywords import KEYWORDS
    from headrace.masking_jvm_php import _KOTLIN_NAMES_NOT_SHOWN
    head = getattr(masking_lexicon, "IMPORT_HEAD", {}).get("kotlin")
    hard = masking_lexicon.HARD_KEYWORDS["kotlin"] - masking_lexicon.TEMPLATE_KEYWORDS["kotlin"]
    assert _KOTLIN_NAMES_NOT_SHOWN - hard == {head} and head in KEYWORDS["jvm"] and head not in hard
    masked = mask_source('val s = """\n$import $foo $imports $data\n"""\n', "kotlin")
    assert masked == 'val s = """\n         foo  imports  data\n"""\n'


# THE PIN of the Kotlin reader's import shape, as text: built from the lexicon's word, it is the pattern
# kotlin_symbols held until 2026-12-18 (the lead's ruling P2 of that day: nothing of what it reads changes)
KOTLIN_IMPORT_PATTERN = (r"(?:^|(?<=;))[ \t]*import[ \t]+((?:`[^`\n]+`|\w+)(?:\.(?:`[^`\n]+`|\w+))*(?:\.\*)?)"
                         r"[^\n;]*")


def _code_strings(module) -> list:
    """Every string constant of a module's code, its docstrings left out"""
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(module))
    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body
                  and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings]


def test_the_kotlin_import_shape_and_the_masker_are_built_from_the_lexicon_s_one_word():
    """The word is written once, in the lexicon (masking_lexicon.IMPORT_HEAD): the reader's import shape and the
    masker's blanking both read it, so the masker blanks exactly the word the shape takes for an import"""
    import re
    from headrace import kotlin_symbols, masking_jvm_php, masking_lexicon
    assert getattr(masking_lexicon, "IMPORT_HEAD", {}).get("kotlin") == "import"
    assert kotlin_symbols._KOTLIN_IMPORT.pattern == KOTLIN_IMPORT_PATTERN
    assert kotlin_symbols._KOTLIN_IMPORT.flags & re.MULTILINE
    word = re.compile(r"(?<![A-Za-z])import(?![A-Za-z])")
    assert not [text for text in _code_strings(kotlin_symbols) if word.search(text)]
    assert not [text for text in _code_strings(masking_jvm_php) if word.search(text)]


# The lines jvm_symbols left out of the names a file uses until 2026-12-19, as text (the third look at rf3, F3:
# the word is the lexicon's now; nothing of what the pattern reads changes)
DECLARATION_LINE_PATTERN = r"^[ \t]*(?:package|import)\b[^\n]*"


@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_the_lines_left_out_of_the_names_a_file_uses_are_headed_by_the_lexicon_s_word(language):
    """jvm_symbols leaves the package and import declarations out of the names a file uses (referenced_names); it
    asks the lexicon (masking_lexicon.IMPORT_HEAD) for the import word of the file's language and types none, and the
    pattern it reads is the one of before"""
    import re
    from headrace import jvm_symbols, masking_lexicon
    word = re.compile(r"(?<![A-Za-z])import(?![A-Za-z])")
    assert not [text for text in _code_strings(jvm_symbols) if word.search(text)]
    assert masking_lexicon.IMPORT_HEAD[language] == "import"
    pattern = jvm_symbols._DECLARATION_LINE[language]
    assert pattern.pattern == DECLARATION_LINE_PATTERN and pattern.flags & re.MULTILINE


# ---------- the masked text of a hole, character for character ----------

@pytest.mark.parametrize("language, code, masked", [
    ("php", '<?php\n$s = "{$a->b(1 /* c */, go())}";\n', '     \n$s = "{$a->b(1        , go())}";\n'),
    ("php", '<?php\n$s = "{$a->b(1 # c ?> x\n, go())}";\n', '     \n$s = "{$a->b(1     ?> x\n, go())}";\n'),
    ("php", '<?php\n$s = "{$a->b(1 // c\n, go())}";\n', '     \n$s = "{$a->b(1     \n, go())}";\n'),
    ("php", '<?php\n$s = "{$a->b(1 / 2, #[A] fn() => 3)}";\n', '     \n$s = "{$a->b(1 / 2, #[A] fn() => 3)}";\n'),
    ("kotlin", 'val s = "a${ f(1 /* c */) }b"\n', 'val s = "  { f(1        ) } "\n'),
    ("csharp", 'var s = $"a{ F(1 /* c */) }b";\n', 'var s = $" { F(1        ) } ";\n'),
])
def test_a_comment_in_a_hole_is_blanked_from_its_first_character_to_its_last(language, code, masked):
    """What the digests held without a name (the look at repair/rf3, its mutants 4 and 7): a comment in the code of
    a hole is blanked whole, its closing mark included, a division and a PHP attribute stay, and the text of the
    string resumes right after the hole's closing brace"""
    assert mask_source(code, language) == masked


def test_js_the_text_after_a_hole_is_masked_from_its_first_character():
    assert mask_js("s = `a${x}b${y}c`;\n") == "s = `  {x}  {y} `;\n"
