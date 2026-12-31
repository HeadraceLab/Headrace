"""Forbidden patterns for Java and Kotlin.

- custom patterns apply to Java and Kotlin files: matched line by line on the masked source (comments, and the
  contents of string, text block, raw string, template and character literals blanked; a lone CR ends a line), so a
  pattern finds code, not text about code. A pattern without languages applies to Java and Kotlin too (adding them
  to PATTERN_LANGUAGES widens every such pattern, as Go did), and languages accepts java and kotlin (also in
  `headrace rules check`); java and kotlin are separate values.
- dangerous_calls: true reports, for Java and Kotlin alike, each with a safer form:
  Runtime.getRuntime().exec(...); a ProcessBuilder whose first two arguments, given directly or as a list built with
  listOf / mutableListOf / arrayListOf / List.of / Arrays.asList, are a shell and its -c, /c or /C flag;
  readObject() in a file that constructs an ObjectInputStream or an XMLDecoder; and .eval( in a file that uses
  javax.script (ScriptEngine). The class names are the ones the file can use: java.lang's Runtime and
  ProcessBuilder unless an import of another class of that name hides them, java.io's ObjectInputStream and
  java.beans's XMLDecoder when imported (by name, by a wildcard, or under a Kotlin alias), and the qualified names in
  code.
"""
import logging
import time

import pytest

from headrace import Headrace
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.cli_commands import lint_rules

NO_TESTS = "test_presence:\n  enabled: false\n"
NO_EXIT = ("forbidden_patterns:\n  custom:\n    - id: no-exit\n      regex: 'System\\.exit\\('\n      languages: java\n"
           "      message: throw instead\n" + NO_TESTS)
ANY_LANGUAGE = "forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'legacyApi\\.'\n" + NO_TESTS
PRESET = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS
JAVA_FILE, KOTLIN_FILE = "src/main/java/a/A.java", "src/main/kotlin/a/B.kt"


def _guard(tmp_path, rules, marker="pom.xml"):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / marker).write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root))


def _found(guard, rel, code):
    return [(v.line, v.message) for v in guard.check_new_code(rel, code).violations if v.type == "pattern"]


JAVA_CODE = (
    "package a;\n"                                  # 1
    "\n"                                            # 2
    "// System.exit( in a comment\n"                # 3
    "/* System.exit(\n"                             # 4
    "   System.exit( */\n"                          # 5
    "class A {\n"                                   # 6
    "    String s = \"System.exit(1)\";\n"          # 7
    "    String t = \"\"\"\n"                       # 8
    "        System.exit(2)\n"                      # 9
    "        \"\"\";\n"                             # 10
    "    char c = '(';\n"                           # 11
    "    void run() { System.exit(3); }\n"          # 12
    "}\n"                                           # 13
)
KOTLIN_CODE = (
    "package a\n"                                   # 1
    "\n"                                            # 2
    "/* outer /* System.exit( nested */\n"          # 3
    "   System.exit( */\n"                          # 4
    "val s = \"${\"System.exit(1)\"} System.exit(\"\n"  # 5
    "val t = \"\"\"\n"                              # 6
    "System.exit(2)\n"                              # 7
    "\"\"\"\n"                                      # 8
    "fun run() { System.exit(3) }\n"                # 9
)


def _exit(line):
    return [(line, "forbidden pattern 'no-exit': throw instead")]


# ---------- custom patterns ----------

def test_java_and_kotlin_are_pattern_languages():
    assert {"java", "kotlin"} <= set(PATTERN_LANGUAGES)
    assert ForbiddenPatternChecker.supports("java") and ForbiddenPatternChecker.supports("kotlin")


def test_custom_pattern_reports_java_code_line_by_line(tmp_path):
    guard = _guard(tmp_path, NO_EXIT)
    assert guard.language == "java"
    assert [item["languages"] for item in guard.config["forbidden_patterns"]["custom"]] == [["java"]]
    assert _found(guard, JAVA_FILE, JAVA_CODE) == _exit(12)


def test_custom_pattern_reports_kotlin_code_line_by_line(tmp_path):
    guard = _guard(tmp_path, NO_EXIT.replace("languages: java", "languages: kotlin"))
    assert _found(guard, KOTLIN_FILE, KOTLIN_CODE) == _exit(9)


def test_java_and_kotlin_are_separate_values(tmp_path):
    guard = _guard(tmp_path, NO_EXIT)
    assert _found(guard, KOTLIN_FILE, KOTLIN_CODE) == []
    both = _guard(tmp_path / "both", NO_EXIT.replace("languages: java", "languages: [java, kotlin]"))
    assert _found(both, KOTLIN_FILE, KOTLIN_CODE) == _exit(9)
    assert _found(both, JAVA_FILE, JAVA_CODE) == _exit(12)


def test_check_file_applies_custom_patterns_to_java(tmp_path):
    guard = _guard(tmp_path, NO_EXIT)
    (guard.project_path / JAVA_FILE).parent.mkdir(parents=True)
    (guard.project_path / JAVA_FILE).write_text(JAVA_CODE, encoding="utf-8")
    result = guard.check_file(JAVA_FILE)
    assert [(v.line, v.suggestion) for v in result.violations if v.type == "pattern"] == [(12, "remove or replace it")]
    assert not any(note.startswith("forbidden patterns") for note in result.skipped_checks)


def test_custom_pattern_without_languages_applies_to_java_and_kotlin(tmp_path):
    guard = _guard(tmp_path, ANY_LANGUAGE)
    assert _found(guard, JAVA_FILE, "class A { void f() { legacyApi.call(); } }\n") == [(1, "forbidden pattern 'no-legacy'")]
    assert _found(guard, KOTLIN_FILE, "fun f() {\n    legacyApi.call()\n}\n") == [(2, "forbidden pattern 'no-legacy'")]
    assert _found(guard, KOTLIN_FILE, "// legacyApi.call()\n") == []
    assert _found(guard, "tool.py", "legacyApi.call()\n") == [(1, "forbidden pattern 'no-legacy'")]


def test_pattern_limited_to_python_does_not_apply_to_jvm_files(tmp_path):
    guard = _guard(tmp_path, NO_EXIT.replace("languages: java", "languages: [python]"))
    assert _found(guard, JAVA_FILE, JAVA_CODE) == []
    assert _found(guard, KOTLIN_FILE, KOTLIN_CODE) == []


@pytest.mark.parametrize("ending", ["\r\n", "\r"])
def test_crlf_and_lone_cr_line_endings_keep_the_line_numbers(tmp_path, ending):
    guard = _guard(tmp_path, NO_EXIT.replace("languages: java", "languages: [java, kotlin]"))
    assert _found(guard, JAVA_FILE, JAVA_CODE.replace("\n", ending)) == _exit(12)
    assert _found(guard, KOTLIN_FILE, KOTLIN_CODE.replace("\n", ending)) == _exit(9)


def test_languages_java_and_kotlin_are_accepted_without_a_warning(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, NO_EXIT.replace("languages: java", "languages: [java, kotlin, python]"))
    assert guard.config["forbidden_patterns"]["custom"][0]["languages"] == ["java", "kotlin", "python"]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING and "languages" in r.getMessage()]


def test_rules_check_accepts_languages_java_and_kotlin(tmp_path):
    guard = _guard(tmp_path, NO_EXIT.replace("languages: java", "languages: [java, kotlin]"))
    findings = lint_rules(guard.project_path)
    assert not [f for f in findings if f["level"] != "info" and "languages" in f["message"]]


def test_an_unknown_language_is_a_refusal(tmp_path, caplog):
    """A pattern's languages that name a language no pattern takes could check fewer files than written: a refusal
    (design K1, line A1), where the entry's languages were dropped with a warning that named java and kotlin"""
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, NO_EXIT.replace("languages: java", "languages: [scala]"))
    assert guard._config_manager.loaded_from is None
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING and "languages" in r.getMessage()]
    assert warnings and all("a mistake in it would loosen the gate" in w
                            and "(forbidden_patterns.custom[1].languages at line 5 is [scala]" in w
                            for w in warnings), warnings


def test_the_pattern_check_is_not_listed_as_skipped_for_jvm_files(tmp_path):
    guard = _guard(tmp_path, NO_EXIT)
    for rel, code, language in ((JAVA_FILE, JAVA_CODE, "java"), (KOTLIN_FILE, KOTLIN_CODE, "kotlin")):
        for notes in (guard.check_new_code(rel, code).skipped_checks, guard.skipped_checks(rel, code)):
            assert f"forbidden patterns (not checked for {language})" not in notes


# ---------- dangerous_calls: the built-in list ----------

SHELL_SUGGESTION = "pass the program and its arguments directly"
SUGGESTIONS = {
    "Runtime.exec": "use ProcessBuilder with a list of arguments",
    "ProcessBuilder with a shell": SHELL_SUGGESTION,
    "ObjectInputStream.readObject": ("use a data format such as JSON for data that may come from outside, or an "
                                     "ObjectInputFilter that allows only the expected classes"),
    "XMLDecoder.readObject": "use a data format such as JSON for data that may come from outside",
    "ScriptEngine.eval": "avoid evaluating strings as code",
}


def _dangerous(name):
    return f"forbidden pattern '{name}': dangerous call"


def _java(imports, body):
    """A Java class whose body starts on line 5 after up to two import lines"""
    assert imports.count("\n") <= 2
    return "package a;\n" + imports + "\n" * (2 - imports.count("\n")) + "class A {\n" + body + "}\n"


def _kotlin(imports, body):
    """A Kotlin function whose body starts on line 5 after up to two import lines"""
    assert imports.count("\n") <= 2
    return ("package a\n" + imports + "\n" * (2 - imports.count("\n"))
            + "fun run(cmd: String, input: java.io.InputStream) {\n" + body + "}\n")


def test_samples_put_the_body_on_line_5():
    for imports in ("", "import java.io.*;\n", "import java.io.*;\nimport java.util.*;\n"):
        assert _java(imports, "x\n").splitlines()[4] == "x"
        assert _kotlin(imports, "x\n").splitlines()[4] == "x"


JAVA_CASES = [
    ("", "    void f(String c) throws Exception { Runtime.getRuntime().exec(c); }\n", 5, "Runtime.exec"),
    ("", "    void f(String c) throws Exception {\n        Runtime.getRuntime()\n            .exec(c);\n    }\n",
     6, "Runtime.exec"),
    ("", "    void f(String c) throws Exception { java.lang.Runtime.getRuntime().exec(c); }\n", 5, "Runtime.exec"),
    ("", "    Process p = new ProcessBuilder(\"sh\", \"-c\", cmd).start();\n", 5, "ProcessBuilder with a shell"),
    ("", "    Process p = new ProcessBuilder(\"/bin/bash\", \"-c\", cmd).start();\n", 5, "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder b = new ProcessBuilder(\"cmd.exe\", \"/c\", cmd);\n", 5, "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder b = new ProcessBuilder(\"cmd\", \"/C\", cmd);\n", 5, "ProcessBuilder with a shell"),
    # Repair line R-F (ruling 6 (A)): a Unicode escape is translated as javac translates it, and the arguments are
    # read from the same translated text the masking gives, so the offsets agree on a line that holds an escape
    ("", "    Process p = new ProcessBuilder(\"\\u0073h\", \"-c\", cmd).start();\n", 5, "ProcessBuilder with a shell"),
    ("", "    String a = \"\\u0041\"; Process p = new ProcessBuilder(\"sh\", \"-c\", cmd).start();\n", 5,
     "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder b = new ProcessBuilder(\n        \"zsh\",\n        \"-c\",\n        cmd);\n", 5,
     "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder b = new java.lang.ProcessBuilder(\"sh\", \"-c\", cmd);\n", 5,
     "ProcessBuilder with a shell"),
    ("import java.util.List;\n", "    ProcessBuilder b = new ProcessBuilder(List.of(\"sh\", \"-c\", cmd));\n", 5,
     "ProcessBuilder with a shell"),
    ("import java.util.Arrays;\n", "    ProcessBuilder b = new ProcessBuilder(Arrays.asList(\"sh\", \"-c\", cmd));\n",
     5, "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder b = new ProcessBuilder(java.util.List.of(\"sh\", \"-c\", cmd));\n", 5,
     "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder b = new ProcessBuilder(java.util.Arrays.asList(\"bash\", \"-c\", cmd));\n", 5,
     "ProcessBuilder with a shell"),
    ("import java.io.ObjectInputStream;\n", "    Object f(java.io.InputStream in) throws Exception {\n"
     "        return new ObjectInputStream(in).readObject();\n    }\n", 6, "ObjectInputStream.readObject"),
    ("import java.io.*;\n", "    Object f(InputStream in) throws Exception {\n"
     "        ObjectInputStream stream = new ObjectInputStream(in);\n        return stream.readObject();\n    }\n",
     7, "ObjectInputStream.readObject"),
    ("", "    Object f(java.io.InputStream in) throws Exception {\n"
     "        return new java.io.ObjectInputStream(in).readObject();\n    }\n", 6, "ObjectInputStream.readObject"),
    ("import java.beans.XMLDecoder;\n", "    Object f(java.io.InputStream in) {\n"
     "        return new XMLDecoder(in).readObject();\n    }\n", 6, "XMLDecoder.readObject"),
    ("import javax.script.ScriptEngine;\n", "    Object f(ScriptEngine engine, String s) throws Exception {\n"
     "        return engine.eval(s);\n    }\n", 6, "ScriptEngine.eval"),
    ("import javax.script.*;\n", "    Object f(String s) throws Exception {\n"
     "        return new ScriptEngineManager().getEngineByName(\"js\").eval(s);\n    }\n", 6, "ScriptEngine.eval"),
]


@pytest.mark.parametrize("imports, body, line, name", JAVA_CASES)
def test_java_dangerous_calls_are_reported_with_their_line(tmp_path, imports, body, line, name):
    guard = _guard(tmp_path, PRESET)
    assert _found(guard, JAVA_FILE, _java(imports, body)) == [(line, _dangerous(name))]


KOTLIN_CASES = [
    ("", "    Runtime.getRuntime().exec(cmd)\n", "Runtime.exec"),
    ("import java.lang.Runtime as Rt\n", "    Rt.getRuntime().exec(cmd)\n", "Runtime.exec"),
    ("", "    Runtime.getRuntime()?.exec(cmd)\n", "Runtime.exec"),
    ("", "    java.lang.Runtime.getRuntime()!!\n        .exec(cmd)\n", "Runtime.exec"),
    ("", "    ProcessBuilder(\"bash\", \"-c\", cmd).start()\n", "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder(listOf(\"sh\", \"-c\", cmd)).start()\n", "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder(mutableListOf(\"sh\", \"-c\", cmd)).inheritIO().start()\n", "ProcessBuilder with a shell"),
    ("", "    ProcessBuilder(arrayListOf(\"sh\", \"-c\", cmd)).start()\n", "ProcessBuilder with a shell"),
    ("import java.io.ObjectInputStream\n", "    ObjectInputStream(input).use { it.readObject() }\n",
     "ObjectInputStream.readObject"),
    ("import java.io.ObjectInputStream as Ois\n", "    val o = Ois(input).readObject()\n", "ObjectInputStream.readObject"),
    ("import javax.script.ScriptEngineManager\n",
     "    ScriptEngineManager().getEngineByExtension(\"kts\")!!.eval(cmd)\n", "ScriptEngine.eval"),
]


@pytest.mark.parametrize("imports, body, name", KOTLIN_CASES)
def test_kotlin_dangerous_calls_are_reported_with_their_line(tmp_path, imports, body, name):
    guard = _guard(tmp_path, PRESET, marker="settings.gradle.kts")
    assert _found(guard, KOTLIN_FILE, _kotlin(imports, body)) == [(5, _dangerous(name))]


def test_each_dangerous_call_carries_its_safer_form(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = _java("import java.io.*;\nimport java.beans.XMLDecoder;\n",
                 "    Object f(String c, InputStream in, javax.script.ScriptEngine e) throws Exception {\n"   # 5
                 "        Runtime.getRuntime().exec(c);\n"                                    # 6
                 "        new ProcessBuilder(\"sh\", \"-c\", c);\n"                           # 7
                 "        Object a = new ObjectInputStream(in).readObject();\n"               # 8
                 "        e.eval(c);\n"                                                       # 9
                 "        return new XMLDecoder(in).readObject();\n"                          # 10
                 "    }\n")
    violations = [v for v in guard.check_new_code(JAVA_FILE, code).violations if v.type == "pattern"]
    assert [(v.line, v.message, v.suggestion, v.severity) for v in violations] == [
        (6, _dangerous("Runtime.exec"), SUGGESTIONS["Runtime.exec"], "warning"),
        (7, _dangerous("ProcessBuilder with a shell"), SUGGESTIONS["ProcessBuilder with a shell"], "warning"),
        (8, _dangerous("ObjectInputStream.readObject"), SUGGESTIONS["ObjectInputStream.readObject"], "warning"),
        (9, _dangerous("ScriptEngine.eval"), SUGGESTIONS["ScriptEngine.eval"], "warning"),
        (10, _dangerous("XMLDecoder.readObject"), SUGGESTIONS["XMLDecoder.readObject"], "warning"),
    ]


@pytest.mark.parametrize("imports, body", [
    ("", "    void f() { Runtime.getRuntime().availableProcessors(); }\n"),
    ("", "    // Runtime.getRuntime().exec(c);\n"),
    ("", "    String s = \"Runtime.getRuntime().exec(c)\";\n"),
    ("import com.acme.Runtime;\n", "    void f(String c) { Runtime.getRuntime().exec(c); }\n"),
    ("", "    void f(String c) { x.Runtime.getRuntime().exec(c); }\n"),
    ("", "    ProcessBuilder b = new ProcessBuilder(\"ls\", \"-l\");\n"),
    ("", "    ProcessBuilder b = new ProcessBuilder(\"sh\", \"script.sh\");\n"),
    ("", "    ProcessBuilder b = new ProcessBuilder(\"git\", \"-c\", \"core.pager=cat\", \"log\");\n"),
    ("", "    ProcessBuilder b = new ProcessBuilder(shell, \"-c\", cmd);\n"),
    ("", "    ProcessBuilder b = new ProcessBuilder(\"sh\");\n"),
    ("", "    ProcessBuilder b = new ProcessBuilder(\"sh\\n\", \"-c\", cmd);\n"),
    ("import java.util.List;\n", "    ProcessBuilder b = new ProcessBuilder(List.of(\"ls\", \"-c\"));\n"),
    ("import java.util.List;\n", "    ProcessBuilder b = new ProcessBuilder(cmd, List.of(\"sh\", \"-c\"));\n"),
    ("import com.acme.ProcessBuilder;\n", "    ProcessBuilder b = new ProcessBuilder(\"sh\", \"-c\", cmd);\n"),
    ("", "    /* new ProcessBuilder(\"sh\", \"-c\", cmd) */\n"),
    # Without an import of java.io's ObjectInputStream, or with another class of the name
    ("", "    Object f(InputStream in) throws Exception { return new ObjectInputStream(in).readObject(); }\n"),
    ("import com.acme.io.ObjectInputStream;\n",
     "    Object f(InputStream in) throws Exception { return new ObjectInputStream(in).readObject(); }\n"),
    # A file that is handed a stream (a custom readObject) constructs none
    ("import java.io.*;\n", "    private void readObject(ObjectInputStream in) throws Exception {\n"
     "        in.defaultReadObject();\n        Object x = in.readObject();\n    }\n"),
    ("import java.io.*;\n", "    Object f(InputStream in) throws Exception {\n"
     "        ObjectInputStream s = new ObjectInputStream(in);\n        return s.readUnshared();\n    }\n"),
    ("", "    Object f(Engine e, String s) { return e.eval(s); }\n"),
    ("import javax.script.ScriptEngine;\n", "    Object eval(String s) { return s; }\n"),
    ("import javax.script.ScriptEngine;\n", "    // engine.eval(s);\n"),
])
def test_java_calls_that_are_not_reported(tmp_path, imports, body):
    guard = _guard(tmp_path, PRESET)
    assert _found(guard, JAVA_FILE, _java(imports, body)) == []


@pytest.mark.parametrize("imports, body", [
    ("", "    ProcessBuilder(\"ls\", \"-l\").start()\n"),
    ("", "    ProcessBuilder(listOf(\"sh\", \"script.sh\")).start()\n"),
    ("", "    ProcessBuilder(\"$shell\", \"-c\", cmd).start()\n"),
    ("", "    val doc = \"\"\"ProcessBuilder(\"sh\", \"-c\", cmd)\"\"\"\n"),
    ("", "    val s = \"${Runtime.getRuntime()}\"\n"),
    ("import java.lang.Runtime as Rt\n", "    Rt.getRuntime().availableProcessors()\n"),
    ("", "    ObjectInputStream(input).use { it.readObject() }\n"),
    ("", "    engine.eval(cmd)\n"),
])
def test_kotlin_calls_that_are_not_reported(tmp_path, imports, body):
    guard = _guard(tmp_path, PRESET, marker="settings.gradle.kts")
    assert _found(guard, KOTLIN_FILE, _kotlin(imports, body)) == []


@pytest.mark.parametrize("language, rel, code", [
    ("java", JAVA_FILE, "package a;\n\nclass Runtime {\n    static Runtime getRuntime() { return null; }\n"
                        "    void exec(String s) {}\n}\nclass A {\n    void f() { Runtime.getRuntime().exec(\"x\"); }\n}\n"),
    ("java", JAVA_FILE, "package a;\n\nclass A {\n    static class ProcessBuilder {\n        ProcessBuilder(String... a) {}\n"
                        "    }\n    void f(String c) { new ProcessBuilder(\"sh\", \"-c\", c); }\n}\n"),
    ("kotlin", KOTLIN_FILE, "package a\n\nobject Runtime {\n    fun getRuntime() = this\n    fun exec(s: String) {}\n}\n"
                            "fun f() {\n    Runtime.getRuntime().exec(\"x\")\n}\n"),
    ("kotlin", KOTLIN_FILE, "package a\n\nclass Shell {\n    class ProcessBuilder(vararg a: String)\n}\n"
                            "fun f(c: String) = ProcessBuilder(\"sh\", \"-c\", c)\n"),
])
def test_a_type_the_file_declares_hides_the_java_lang_class(tmp_path, language, rel, code):
    """A type of the same simple name declared in the file, at the top level or nested, shadows java.lang's"""
    guard = _guard(tmp_path, PRESET, marker="settings.gradle.kts" if language == "kotlin" else "pom.xml")
    assert _found(guard, rel, code) == []
    # The qualified name still names java.lang's class
    qualified = code.replace("Runtime.getRuntime().exec", "java.lang.Runtime.getRuntime().exec").replace(
        "ProcessBuilder(\"sh\"", "java.lang.ProcessBuilder(\"sh\"")
    assert [message for _, message in _found(guard, rel, qualified)] in (
        [_dangerous("Runtime.exec")], [_dangerous("ProcessBuilder with a shell")])


def test_config_says_a_declared_type_hides_the_java_lang_class():
    from pathlib import Path
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert ("an import of another class of the same simple name hides it, and so does a type of that name the file "
            "declares, at the top level or nested") in config


def test_calls_outside_function_bodies_are_reported(tmp_path):
    guard = _guard(tmp_path, PRESET, marker="settings.gradle.kts")
    code = ("package a\n\n"
            "val builder = ProcessBuilder(\"sh\", \"-c\", \"ls\")\n"
            "val safe = ProcessBuilder(\"ls\", \"-l\")\n\n"
            "class Holder {\n    val process = Runtime.getRuntime().exec(\"ls\")\n}\n")
    assert _found(guard, KOTLIN_FILE, code) == [(3, _dangerous("ProcessBuilder with a shell")),
                                                (7, _dangerous("Runtime.exec"))]


def test_every_read_in_a_file_that_constructs_both_streams_is_named_by_the_construction_before_it(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = _java("import java.io.*;\nimport java.beans.XMLDecoder;\n",
                 "    Object early(ObjectInputStream s) throws Exception { return s.readObject(); }\n"  # 5
                 "    Object a(InputStream in) throws Exception {\n"                                    # 6
                 "        XMLDecoder d = new XMLDecoder(in);\n"                                         # 7
                 "        return d.readObject();\n"                                                     # 8
                 "    }\n"                                                                              # 9
                 "    Object b(InputStream in) throws Exception {\n"                                    # 10
                 "        ObjectInputStream s = new ObjectInputStream(in);\n"                           # 11
                 "        return s.readObject();\n"                                                     # 12
                 "    }\n")
    assert _found(guard, JAVA_FILE, code) == [(5, _dangerous("XMLDecoder.readObject")),
                                              (8, _dangerous("XMLDecoder.readObject")),
                                              (12, _dangerous("ObjectInputStream.readObject"))]


def test_dangerous_calls_and_custom_patterns_come_out_in_line_order(tmp_path):
    rules = PRESET.replace(NO_TESTS, "") + ("  custom:\n    - id: no-exit\n      regex: 'System\\.exit\\('\n"
                                            + NO_TESTS)
    guard = _guard(tmp_path, rules)
    code = _java("", "    void f(String c) throws Exception {\n        System.exit(1);\n"
                     "        Runtime.getRuntime().exec(c);\n        System.exit(2);\n    }\n")
    assert _found(guard, JAVA_FILE, code) == [(6, "forbidden pattern 'no-exit'"), (7, _dangerous("Runtime.exec")),
                                              (8, "forbidden pattern 'no-exit'")]


def test_jvm_dangerous_calls_are_off_without_the_preset(tmp_path):
    guard = _guard(tmp_path, ANY_LANGUAGE)
    assert _found(guard, JAVA_FILE, _java("", "    void f(String c) { Runtime.getRuntime().exec(c); }\n")) == []


def test_jvm_dangerous_calls_do_not_apply_to_other_languages(tmp_path):
    guard = _guard(tmp_path, PRESET)
    assert _found(guard, "web/a.js", "Runtime.getRuntime().exec(c);\nnew ProcessBuilder('sh', '-c', c);\n") == []


# ---------- Linear time on crafted input ----------

def _fastest(code, language, runs=3):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    best = None
    for _ in range(runs):
        started = time.perf_counter()
        found = checker.check(code, language, file_path="A.java" if language == "java" else "B.kt")
        took = time.perf_counter() - started
        best = took if best is None else min(best, took)
    return best, found


@pytest.mark.parametrize("language", ["java", "kotlin"])
@pytest.mark.parametrize("shape, reported", [
    # Nested constructions: every call's arguments span the calls inside it; no argument is a shell literal
    (("ProcessBuilder(" * 300 + ")" * 300 + "\n") * 60, 0),
    # Constructions that never close
    ("ProcessBuilder(\"sh\", " * 4000 + "\n", 0),
    # Many reads after a construction: every one is reported
    ("ObjectInputStream(s)\n" + "s.readObject()\n" * 20000, 20000),
    # Many chains, each reported
    ("Runtime.getRuntime().exec(c)\n" * 10000, 10000),
    ("e.eval(c)\n" * 20000, 20000),
])
def test_jvm_dangerous_calls_take_linear_time(language, shape, reported):
    head = "import java.io.ObjectInputStream\nimport javax.script.ScriptEngine\n"
    if language == "java":
        head = head.replace("\n", ";\n")
    code = head + "class A {\n" + shape + "}\n"
    took, found = _fastest(code, language)
    assert len(found) == reported
    assert took < 1.0, f"{took:.2f}s for {len(code) // 1024} KB"
