"""Forbidden patterns for PHP.

- custom patterns apply to PHP files: matched line by line on the masked source (the text outside <?php ... ?>,
  comments, and the contents of strings, heredocs, nowdocs and backtick strings blanked, see source_masking), so a
  pattern finds code, not text about code; a pattern without languages applies to PHP too, and languages accepts php
  (also in `headrace rules check`).
- dangerous_calls: true reports, case-insensitively, the calls eval, exec, shell_exec, system, passthru, popen,
  proc_open (unless its command is an argument array), pcntl_exec, unserialize without an allowed_classes option,
  create_function, and the backtick operator, each as "forbidden pattern '<name>': dangerous call" with a safer form.
  A method call (->exec(, ?->exec(), a static call (Process::exec(), a declaration (function exec(), an
  instantiation (new System(, new \\System(), a name inside an attribute group (#[Exec('x')]), the data after
  __halt_compiler(); and a namespace-qualified call (App\\exec(, namespace\\exec() are never reported; a
  use function X\\exec; import or a function exec declared in the file's namespace shadows the global function for
  the unqualified call, while \\exec( always is the global one; an import of the global function itself (use function
  exec;, use function \\exec;) shadows nothing, and its alias (use function exec as run;) is reported as exec.
- No JS/TS rule reads a PHP file.
"""
import logging
import time

import pytest

from headrace import Headrace
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.cli_commands import lint_rules

NO_TESTS = "test_presence:\n  enabled: false\n"
NO_DUMP = ("forbidden_patterns:\n  custom:\n    - id: no-dump\n      regex: '\\bvar_dump\\('\n      languages: php\n"
           "      message: remove debugging output\n" + NO_TESTS)
ANY_LANGUAGE = "forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'legacy_api'\n" + NO_TESTS
PRESET = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS
COMPOSER = '{"autoload": {"psr-4": {"App\\\\": "src/"}}}'

EVAL_SUGGESTION = "remove the dynamic code; use a data format or a dispatch table"
SHELL_SUGGESTION = ("pass the program and its arguments without a shell, for example through proc_open with an "
                    "argument array, and validate every argument")
UNSERIALIZE_SUGGESTION = "pass ['allowed_classes' => false] or use json_decode"
CREATE_FUNCTION_SUGGESTION = "use a closure"


def _message(name):
    return f"forbidden pattern '{name}': dangerous call"


def _guard(tmp_path, rules):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "composer.json").write_text(COMPOSER, encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root))


def _found(guard, rel, code):
    return [(v.line, v.message) for v in guard.check_new_code(rel, code).violations if v.type == "pattern"]


def _calls(code):
    return [(v.line, v.message) for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "php")]


def _names(code):
    return [message.split("'")[1] for _, message in _calls(code)]


PHP_CODE = (
    "<?php\n"                                       # 1
    "// var_dump($x) in a comment\n"                # 2
    "# var_dump($x) in a hash comment\n"            # 3
    "/* var_dump($x)\n"                             # 4
    "   var_dump($x) */\n"                          # 5
    "$s = 'var_dump($x)';\n"                        # 6
    "$t = \"var_dump($x)\";\n"                      # 7
    "$h = <<<EOT\n"                                 # 8
    "var_dump($x)\n"                                # 9
    "EOT;\n"                                        # 10
    "var_dump($x);\n"                               # 11
    "?>\n"                                          # 12
    "<p>var_dump($x)</p>\n"                         # 13
)


# ---------- 1. Custom patterns ----------

def test_php_is_a_pattern_language():
    assert "php" in PATTERN_LANGUAGES
    assert ForbiddenPatternChecker.supports("php")


def test_custom_pattern_reports_php_code_line_by_line(tmp_path):
    guard = _guard(tmp_path, NO_DUMP)
    assert guard.language == "php"
    assert _found(guard, "src/a.php", PHP_CODE) == [(11, "forbidden pattern 'no-dump': remove debugging output")]


def test_check_file_applies_custom_patterns_to_php(tmp_path):
    guard = _guard(tmp_path, NO_DUMP)
    (guard.project_path / "src").mkdir()
    (guard.project_path / "src" / "a.php").write_text(PHP_CODE, encoding="utf-8")
    assert [(v.line, v.type) for v in guard.check_file("src/a.php").violations if v.type == "pattern"] == [
        (11, "pattern")]


def test_php_pattern_does_not_apply_to_other_languages(tmp_path):
    guard = _guard(tmp_path, NO_DUMP)
    assert _found(guard, "tools/a.py", "var_dump(1)\n") == []


def test_custom_pattern_without_languages_applies_to_php(tmp_path):
    guard = _guard(tmp_path, ANY_LANGUAGE)
    assert _found(guard, "src/a.php", "<?php\n// legacy_api\nlegacy_api();\n") == [
        (3, "forbidden pattern 'no-legacy'")]


def test_pattern_limited_to_python_does_not_apply_to_php(tmp_path):
    guard = _guard(tmp_path, NO_DUMP.replace("languages: php", "languages: python"))
    assert _found(guard, "src/a.php", PHP_CODE) == []


def test_crlf_and_lone_cr_line_endings_keep_php_line_numbers(tmp_path):
    guard = _guard(tmp_path, NO_DUMP)
    assert [line for line, _ in _found(guard, "src/a.php", PHP_CODE.replace("\n", "\r\n"))] == [11]
    assert [line for line, _ in _found(guard, "src/a.php", PHP_CODE.replace("\n", "\r"))] == [11]


def test_languages_php_is_accepted_without_a_warning(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, NO_DUMP.replace("languages: php", "languages: [php, python]"))
    assert guard.config["forbidden_patterns"]["custom"][0]["languages"] == ["php", "python"]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING and "languages" in r.getMessage()]


def test_rules_check_accepts_languages_php(tmp_path):
    guard = _guard(tmp_path, NO_DUMP)
    findings = lint_rules(guard.project_path)
    assert not [f for f in findings if f["level"] != "info" and "languages" in f["message"]]


def test_a_php_file_lists_no_forbidden_patterns_note(tmp_path):
    guard = _guard(tmp_path, NO_DUMP)
    assert not any(n.startswith("forbidden patterns") for n in guard.check_new_code("src/a.php", PHP_CODE)
                   .skipped_checks)


def test_no_js_rule_reads_a_php_file(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = "<?php\n$f = new Function('z');\nsetTimeout('y', 1);\n$cp->execSync('ls');\n"
    assert _found(guard, "src/a.php", code) == []


# ---------- 2. Dangerous calls: true positives and false-positive probes per call ----------

@pytest.mark.parametrize("name, call, suggestion", [
    ("eval", "eval($code);", EVAL_SUGGESTION),
    ("exec", "exec('ls ' . $dir, $out);", SHELL_SUGGESTION),
    ("shell_exec", "$r = shell_exec($cmd);", SHELL_SUGGESTION),
    ("system", "system('rm -rf ' . $path);", SHELL_SUGGESTION),
    ("passthru", "passthru($cmd);", SHELL_SUGGESTION),
    ("popen", "$p = popen($cmd, 'r');", SHELL_SUGGESTION),
    ("proc_open", "$p = proc_open($cmd, $spec, $pipes);", SHELL_SUGGESTION),
    ("pcntl_exec", "pcntl_exec('/bin/sh', ['-c', $cmd]);", SHELL_SUGGESTION),
    ("unserialize", "$o = unserialize($data);", UNSERIALIZE_SUGGESTION),
    ("create_function", "$f = create_function('$a', 'return $a;');", CREATE_FUNCTION_SUGGESTION),
    ("backtick operator", "$out = `ls $dir`;", SHELL_SUGGESTION),
])
def test_dangerous_calls_are_reported_with_their_suggestion(tmp_path, name, call, suggestion):
    guard = _guard(tmp_path, PRESET)
    code = f"<?php\nnamespace App;\n\nfunction run($code, $cmd, $dir, $data, $path, $spec) {{\n    {call}\n}}\n"
    violations = [v for v in guard.check_new_code("src/a.php", code).violations if v.type == "pattern"]
    assert [(v.line, v.message, v.suggestion, v.severity) for v in violations] == [
        (5, _message(name), suggestion, "warning")]


@pytest.mark.parametrize("name, probe", [
    ("eval", "$this->eval($x); $engine?->eval($x); Expression::eval($x); $evaluate($x); evaluate($x);"),
    ("exec", "$pdo->exec($sql); $db -> exec($sql); Process::exec($cmd); static::exec(1); $exec($x); execute($x);"),
    ("shell_exec", "$ssh->shell_exec($c); Remote::shell_exec($c); my_shell_exec($c);"),
    ("system", "$os->system(); new System(); new \\Acme\\System(1); System::boot(); $system(1); subsystem(1);"),
    ("passthru", "$io->passthru($x); Stream::passthru($x);"),
    ("popen", "$fs->popen($x); File::popen($x); fopen($x, 'r');"),
    ("proc_open", "$p->proc_open($x); proc_open(['ls', '-l', $dir], $spec, $pipes); "
                  "proc_open(array('ls', $dir), $spec, $pipes);"),
    ("pcntl_exec", "$proc->pcntl_exec($x); Pcntl::pcntl_exec($x);"),
    ("unserialize", "unserialize($data, ['allowed_classes' => false]); unserialize($d, [\"allowed_classes\" => [A::class]]);"
                    " $s->unserialize($data); Serializer::unserialize($data); igbinary_unserialize($d);"),
    ("create_function", "$factory->create_function($x); Builder::create_function($x); my_create_function($x);"),
    ("backtick operator", "$s = 'a `b` c'; $t = \"`ls`\"; // `ls`\n# `rm`\n/* `x` */"),
])
def test_false_positive_probes_are_not_reported(name, probe):
    assert _calls(f"<?php\nnamespace App;\n\nfunction run() {{\n    {probe}\n}}\n") == [], name


@pytest.mark.parametrize("code", [
    "<?php\nnamespace App;\nfunction exec($x) {}\n",
    "<?php\nclass A {\n    public function system() {}\n    public static function\n    unserialize($d) {}\n}\n",
    "<?php\nabstract class A {\n    abstract protected function popen($x);\n}\n",
    "<?php\ninterface I {\n    public function &passthru($x);\n}\n",
])
def test_declarations_are_not_calls(code):
    assert _calls(code) == []


@pytest.mark.parametrize("code", [
    "<?php\n$s = new System(); $t = new \\System(); $u = NEW \\System; $v = new\n    \\Exec(1);\n",
    "<?php\n#[Exec('x')]\nfunction f() {}\n",
    "<?php\n#[\\Exec('x'), System(1)]\nclass A {}\n",
    "<?php\nclass A {\n    #[Route('/a'),\n      Exec(\n        'x')]\n    public function a() {}\n}\n",
    "<?php\nfunction g(#[Unserialize('x')] $a) {}\n",
    # An attribute group nested in another: the outer group runs on after the inner one closes
    "<?php\n#[A(static function () { #[B] fn() => 1; }, exec('x'))]\nfunction f() {}\n",
])
def test_instantiations_and_attributes_are_not_calls(code):
    assert _calls(code) == []


def test_the_data_after_a_halt_compiler_call_is_no_code():
    assert _calls("<?php\nexec($a);\n__halt_compiler();\neval($x); `ls` system($y);\n") == [(2, _message("exec"))]


def test_a_call_after_an_attribute_is_reported():
    code = "<?php\n#[Pure] function f() { exec($x); }\n#[A(1)]\nfunction g() { \\system($y); }\n#[\nB]"
    assert _calls(code) == [(2, _message("exec")), (4, _message("system"))]
    nested = "<?php\n#[A(static function () { #[B] fn() => 1; })] function f() {\n    exec($x);\n}\n"
    assert _calls(nested) == [(3, _message("exec"))]


# ---------- 3. Masking and case ----------

def test_no_match_in_strings_comments_heredocs_and_html():
    code = ("<?php\n"
            "$a = 'exec($x)'; $b = \"system($y)\"; $c = \"{$o->x} eval($z)\";\n"
            "// exec($x)\n"
            "# system($x)\n"
            "/* eval($x)\n   passthru($x) */\n"
            "/** @see unserialize($x) */\n"
            "$h = <<<EOT\nexec($x)\n`ls`\nEOT;\n"
            "$n = <<<'EOT'\n    system($x)\n    EOT;\n"
            "?>\n<p>exec($x) and `ls`</p>\n")
    assert _calls(code) == []


def test_text_before_the_open_tag_is_no_code():
    assert _calls("#!/usr/bin/env php\nexec($x)\n<?php\nexec($y);\n") == [(4, _message("exec"))]


@pytest.mark.parametrize("call", ["EXEC($x);", "Shell_Exec($x);", "System($x);", "EVAL($x);", "UnSerialize($x);",
                                  "Proc_Open($c, $s, $p);", "\\EXEC($x);"])
def test_calls_are_matched_without_regard_to_case(call):
    assert len(_calls(f"<?php\n{call}\n")) == 1


@pytest.mark.parametrize("code", ["\u017fystem($x);", "un\u017ferialize($x);", "create_funct\u0131on($x);",
                                  "CREATE_FUNCT\u0130ON($x);", "\\\u017fystem($x);"])
def test_a_long_s_a_dotless_or_a_dotted_i_makes_another_function(code):
    """PHP matches the case of ASCII letters only: with \u017f (long s) for s or \u0131, \u0130 for i the name is
    another function's, no dangerous call (Python's case-insensitive matching took it for one, and the check raised)"""
    assert _calls(f"<?php\n{code}\nexec($y);\n") == [(3, _message("exec"))]


@pytest.mark.parametrize("keyword", ["funct\u0131on", "FUNCT\u0130ON"])
def test_a_dotless_or_a_dotted_i_makes_no_function_keyword(keyword):
    """A name spelled like function with \u0131 or \u0130 is no declaration keyword: the call after it is reported"""
    assert _calls(f"<?php\n{keyword} exec($x);\n") == [(2, _message("exec"))]


def test_the_reported_name_is_the_lower_case_function_name():
    assert _names("<?php\nSHELL_EXEC($x);\n\\System($y);\n") == ["shell_exec", "system"]


def test_whitespace_and_comments_between_name_and_parenthesis():
    assert _names("<?php\nexec ($a);\nsystem\n($b);\npassthru/* x */($c);\n") == ["exec", "system", "passthru"]


def test_a_backtick_pair_is_one_operator_at_its_opening_line():
    assert _calls("<?php\n$a = `ls\n -l`;\n$b = `pwd`;\n") == [(2, _message("backtick operator")),
                                                               (4, _message("backtick operator"))]


def test_an_allowed_classes_option_in_a_comment_does_not_count():
    assert _names("<?php\nunserialize($data /* allowed_classes */);\nunserialize($data, $options);\n") == [
        "unserialize", "unserialize"]


@pytest.mark.parametrize("call", [
    "unserialize($d['allowed_classes']);",
    "unserialize(f($d), g(['allowed_classes' => false]));",
    "unserialize($d, ['x' => ['allowed_classes' => false]]);",
    "unserialize($d, ['allowed_classes']);",
    "unserialize($d, $o['allowed_classes']);",
    "unserialize($d, f(['allowed_classes' => false]));",
    "unserialize(['allowed_classes' => false]);",
])
def test_an_allowed_classes_key_outside_the_options_array_does_not_count(call):
    assert _names(f"<?php\n{call}\n") == ["unserialize"]


@pytest.mark.parametrize("call", [
    "unserialize($d, ['allowed_classes' => false]);",
    "unserialize($d, ['allowed_classes' => true]);",
    "unserialize($d, array('max_depth' => 2, \"allowed_classes\" => [A::class]));",
    "unserialize(f($a, $b), [\n    // the classes\n    'max_depth' => 2,\n    'allowed_classes'\n        => false,\n]);",
    "unserialize( $d , [ 'allowed_classes'=>false ] );",
])
def test_an_allowed_classes_key_of_the_options_array_counts(call):
    assert _calls(f"<?php\n{call}\n") == []


def test_an_unserialize_that_never_closes_is_reported():
    assert _names("<?php\nunserialize($data,\n") == ["unserialize"]


def test_proc_open_with_a_command_string_is_reported_and_with_an_array_is_not():
    assert _names("<?php\nproc_open('ls ' . $d, $s, $p);\nproc_open($command, $s, $p);\n"
                  "proc_open([ 'ls', $d ], $s, $p);\nproc_open( array('ls'), $s, $p);\n") == ["proc_open", "proc_open"]


# ---------- 4. Name binding ----------

def test_a_use_function_import_shadows_the_global_function():
    code = ("<?php\nnamespace App;\n\nuse function Acme\\Process\\exec;\nuse function Acme\\Shell\\run as system;\n\n"
            "exec($cmd);\nsystem($cmd);\n\\exec($cmd);\n\\system($cmd);\npassthru($cmd);\n")
    assert _calls(code) == [(9, _message("exec")), (10, _message("system")), (11, _message("passthru"))]


def test_a_use_function_import_shadows_without_regard_to_case():
    assert _calls("<?php\nnamespace App;\nuse function Acme\\EXEC;\nexec($c);\nExec($c);\n") == []


@pytest.mark.parametrize("code", [
    "<?php\nnamespace App;\nuse function exec;\nexec($c);\n",
    "<?php\nnamespace App;\nuse function \\exec;\nexec($c);\n",
    "<?php\nnamespace App;\nuse function sprintf, exec;\nexec($c);\n",
    "<?php\nuse function exec;\nexec($c);\n",
    "<?php\nnamespace App;\nuse function EXEC;\nExec($c);\n",
])
def test_an_import_of_the_global_function_itself_shadows_nothing(code):
    """use function exec; (as PHP-CS-Fixer's global_namespace_import writes it) binds the global exec"""
    assert _calls(code) == [(code.count("\n"), _message("exec"))]


def test_a_global_import_of_each_dangerous_function_leaves_its_calls_reported():
    code = ("<?php\nnamespace App;\nuse function exec;\nuse function \\unserialize;\nuse function proc_open;\n\n"
            "exec($cmd);\nunserialize($data);\nproc_open($cmd, [], $pipes);\n")
    assert _calls(code) == [(7, _message("exec")), (8, _message("unserialize")), (9, _message("proc_open"))]


def test_an_alias_of_a_global_import_is_reported_as_the_global_function():
    code = ("<?php\nnamespace App;\nuse function exec as run;\nuse function \\shell_exec as Sh;\n"
            "use function system as exec;\n\nrun($c);\nRUN($c);\nsh($c);\nexec($c);\n$o->run($c);\nfunction_run($c);\n"
            "\\run($c);\nunserialize($d);\n")
    assert _calls(code) == [(7, _message("exec")), (8, _message("exec")), (9, _message("shell_exec")),
                            (10, _message("system")), (14, _message("unserialize"))]


def test_an_alias_of_a_global_import_holds_in_its_own_namespace_only():
    code = ("<?php\nnamespace App\\One {\n    use function exec as run;\n    run($a);\n}\n"
            "namespace App\\Two {\n    run($b);\n}\n")
    assert _calls(code) == [(4, _message("exec"))]


@pytest.mark.parametrize("imported", ["EXEC", "Exec"])
def test_an_alias_of_a_global_function_named_only_in_capitals_is_reported(imported):
    """The file's only mention of the dangerous function is in capitals: the alias is still found"""
    assert _calls(f"<?php\nuse function {imported} as run;\nrun($x);\n") == [(3, _message("exec"))]


def test_an_alias_of_a_global_unserialize_keeps_the_option_rule():
    code = "<?php\nnamespace App;\nuse function unserialize as load;\nload($d, ['allowed_classes' => false]);\nload($d);\n"
    assert _calls(code) == [(5, _message("unserialize"))]


def test_a_class_import_of_the_same_name_does_not_shadow():
    assert _names("<?php\nnamespace App;\nuse Acme\\exec;\nuse const Acme\\system;\nexec($c);\nsystem($c);\n") == [
        "exec", "system"]


def test_a_function_declared_in_the_files_namespace_shadows_the_global_function():
    code = ("<?php\nnamespace App\\Support;\n\nfunction exec(string $cmd) { return $cmd; }\n\n"
            "exec($cmd);\nEXEC($cmd);\n\\exec($cmd);\nsystem($cmd);\n")
    assert _calls(code) == [(8, _message("exec")), (9, _message("system"))]


def test_a_method_of_the_same_name_does_not_shadow():
    code = "<?php\nnamespace App;\nclass Runner {\n    public function exec() {\n        exec($this->cmd);\n    }\n}\n"
    assert _calls(code) == [(5, _message("exec"))]


def test_a_function_in_the_global_namespace_does_not_shadow():
    """In the global namespace a function exec would redeclare the global one: the call is still the global one"""
    assert _names("<?php\nfunction exec($x) {}\nexec($y);\n") == ["exec"]


def test_shadowing_holds_only_in_its_own_namespace_block():
    code = ("<?php\nnamespace App\\One {\n    use function Acme\\exec;\n    function system() {}\n    exec($a);\n"
            "    system($a);\n}\nnamespace App\\Two {\n    exec($b);\n    system($b);\n}\n")
    assert _calls(code) == [(9, _message("exec")), (10, _message("system"))]


@pytest.mark.parametrize("call", ["App\\exec($c);", "\\App\\Shell\\system($c);", "namespace\\exec($c);",
                                  "Vendor\\Lib\\unserialize($d);"])
def test_namespace_qualified_calls_are_not_the_global_function(call):
    assert _calls(f"<?php\nnamespace App;\n{call}\n") == []


def test_the_global_qualified_call_is_always_reported():
    code = "<?php\nnamespace App;\nfunction exec() {}\nuse function Acme\\system;\n\\exec($a);\n\\system($b);\n"
    assert _names(code) == ["exec", "system"]


# ---------- 5. Order, the preset, linear time ----------

def test_dangerous_calls_and_custom_patterns_come_out_in_line_order(tmp_path):
    rules = ("forbidden_patterns:\n  dangerous_calls: true\n  custom:\n    - id: no-dump\n      regex: 'var_dump'\n"
             + NO_TESTS)
    guard = _guard(tmp_path, rules)
    assert _found(guard, "src/a.php", "<?php\nvar_dump(1);\nexec($a);\nvar_dump(2); system($b);\n") == [
        (2, "forbidden pattern 'no-dump'"), (3, _message("exec")), (4, _message("system")),
        (4, "forbidden pattern 'no-dump'")]


def test_php_dangerous_calls_are_off_without_the_preset(tmp_path):
    guard = _guard(tmp_path, NO_TESTS)
    assert _found(guard, "src/a.php", "<?php\neval($x);\nexec($y);\n$a = `ls`;\n") == []


def _fastest(code, runs=3):
    checker = ForbiddenPatternChecker({"dangerous_calls": True, "custom": [{"id": "x", "regex": "var_dump"}]})
    best = found = None
    for _ in range(runs):
        started = time.perf_counter()
        found = checker.check(code, "php")
        took = time.perf_counter() - started
        best = took if best is None else min(best, took)
    return best, found


@pytest.mark.parametrize("shape, reported", [
    # Calls that never close
    ("unserialize($a, " * 8000 + "\n", 8000),
    # Options arrays with many keys
    (("unserialize($a, [" + "'k' => 1, " * 4000 + "'allowed_classes' => false]);\n") * 3, 0),
    # Options arrays nested in options arrays
    ("unserialize($a, [" * 6000 + "]" * 6000 + ")" * 6000 + ";\n", 6000),
    # Many calls, each reported
    ("exec($a);\n" * 20000, 20000),
    # Many method calls behind long runs of whitespace
    (("$pdo->" + " " * 200 + "exec($a);\n") * 2000, 0),
    # Names followed by long runs of whitespace without a parenthesis
    (("exec" + " " * 500 + ";\n") * 500, 0),
    # Many backticks
    ("$a = `x`;\n" * 20000, 20000),
    # Many attributes, each holding a name of a dangerous function
    ("#[Exec('x')] function f() {}\n" * 5000, 0),
    # Many instantiations of a fully qualified class
    ("$s = new \\System();\n" * 8000, 0),
    # Many use function imports and declarations
    ("".join(f"use function Acme\\f{i};\n" for i in range(5000)) + "exec($a);\n" * 1000, 1000),
    # Many aliases of global functions, each called
    ("".join(f"use function exec as r{i};\n" for i in range(5000)) + "".join(f"r{i}($a);\n" for i in range(5000)), 5000),
])
def test_php_dangerous_calls_take_linear_time(shape, reported):
    code = "<?php\nnamespace App;\n\n" + shape
    assert len(code) > 100_000
    took, found = _fastest(code)
    assert len(found) == reported
    assert took < 2.0, f"{took:.2f}s for {len(code) // 1024} KB"


def test_a_call_before_the_first_namespace_is_in_the_global_namespace():
    """Not valid PHP, but read as written: the import of the namespace after the call does not cover it"""
    assert _calls("<?php\nexec($a);\nnamespace App;\nuse function Acme\\exec;\nexec($b);\n") == [(2, _message("exec"))]
