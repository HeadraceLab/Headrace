"""The one reader of what a local name holds where a dangerous call reads it (design K10, section 2, fact 2, Shape B;
Line 0, commit (1)): checkers.dangerous_calls.local_values.LocalValues(masked, grammar).values(name, place, start).

Held here, BEFORE any family asks it (commit (1) moves nothing):
- the walk serves each of the eight syntaxes the families will hand it (Rust, Swift, C++, C#, Java, Kotlin, JS/TS,
  PHP), on a test grammar of each written below (a family line writes its own in its family file), on two to four
  samples each, masked as the family masks them: block and function scope, shadowing, a declaration in a closed block,
  a field reaching a method (before it and after it), a parameter's declared type, the forward reach from a
  construction;
- "holds" is the lead's ruling (d) of 2026-12-22: the answer tells apart (i) the values of every declaration and
  assignment before the place, a null excepted (VALUES; e = eval; e = print gives both, and the family judges each),
  (ii) a declared type only (TYPE), (iii) unknown (UNKNOWN: not declared, the reach cut, or also changed in a way
  the reader does not follow);
- the reach is one row of budgets.TABLE, "local values"; where it ends before the scope does, the record of the cut is
  handed to the check in hand, said once, and a check's result names it in skips on the command line and in the MCP
  check_file with one answer; with the check off, no cut and no finding;
- the reader is the only module of the family files that imports budgets or result_notes.
"""
import json
import re
import sys

import pytest

from _split import headrace_imports

from headrace import Headrace, cli
from headrace.checkers.dangerous_calls.local_values import (CUT, FUNCTION, IN_ITS_OWN_VALUE, NO_VALUE, NOT_DECLARED,
                                                            NOT_FOLLOWED, TYPE, UNKNOWN, VALUES, Declaration, Grammar,
                                                            LocalValues)
from headrace.result_notes import check_in_hand, cuts_in_hand, notes_in_hand
from headrace.source_masking import mask_source

# ---------- a test grammar of each syntax ----------

_ASSIGN = r"(?<![\w$.]){name}\s*=(?![=>])\s*(?P<value>)"
_COMPOUND = r"(?<![\w$.]){name}\s*(?:[-+*/%&|^]|<<|>>|\?\?)="
_C_TYPED = (r"(?<![\w$.>:])(?!(?:return|throw|new|case|else|delete|out|ref|in|yield|await|goto)\b)(?P<type>(?:(?:const|final|static|private"
            r"|public|protected|readonly)\s+)*(?:\w+\s*::\s*|\w+\s*\.\s*)*\w+(?:\s*<[^;{}()]*>)?\??[\s*&]+){name}"
            r"\s*(?:=(?!=)\s*(?P<value>)|(?=[;,):]|\s+in\b))")
# A closure's parameter before its arrow: one name, or a list in parentheses (a type before the name allowed)
_LAMBDA = r"(?<![\w$.]){name}\s*ARROW"
_LAMBDA_LIST = r"\((?:[^()]*?,)?\s*(?:[\w.<>\[\]?]+\s+)?{name}\s*(?:,[^()]*)?\)\s*ARROW"

GRAMMARS = {
    "rust": Grammar(
        declarations=(Declaration(r"\blet\s+(?:mut\s+)?{name}\s*(?::\s*(?P<type>[^=;{}]*[^=;{}\s])\s*)?"
                                  r"(?:=(?!=)\s*(?P<value>))?"),
                      Declaration(r"(?<=[(,])\s*(?:mut\s+)?{name}\s*:\s*(?P<type>[^,)]*[^,)\s])", parameter=True),
                      Declaration(r"\|(?:[^|]*?,)?\s*(?:mut\s+)?{name}\s*(?::[^|,]*)?(?:,[^|]*)?\|", closure=True)),
        assignments=(_ASSIGN,), not_followed=(_COMPOUND, r"&\s*mut\s+{name}"), function_heads=r"\bfn\b"),
    "swift": Grammar(
        declarations=(Declaration(r"(?<!\bif )(?<!\bguard )\b(?:let|var)\s+{name}\s*"
                                  r"(?::\s*(?P<type>[^=\n{,)]*[^=\n{,)\s]))?\s*(?:=(?!=)\s*(?P<value>))?"),
                      Declaration(r"(?<=[(,])\s*(?:_\s+)?{name}\s*:\s*(?P<type>[^,)=]*[^,)=\s])", parameter=True),
                      Declaration(r"\bif\s+let\s+{name}\s*=\s*(?P<value>)", in_header=True),
                      Declaration(r"\{\s*{name}\s+in\b", closure=True)),
        assignments=(_ASSIGN,), not_followed=(_COMPOUND,), nulls=frozenset({"nil"}), line_ends=True,
        function_heads=r"\b(?:func|init)\b", member_heads=r"\b(?:class|struct|extension|enum|actor)\b",
        member_prefix=r"self\s*\.\s*"),
    "cpp": Grammar(
        declarations=(Declaration(r"(?<![\w$.>:])(?!return\b|throw\b|new\b|case\b|else\b|delete\b)"
                                  r"(?P<type>(?:const\s+)?(?:\w+\s*::\s*)*\w+(?:\s*<[^;{}()]*>)?[\s*&]+){name}"
                                  r"\s*(?:=(?!=)\s*(?P<value>)|(?=[;,):]|\s+in\b))"),),
        assignments=(r"(?<![\w$.>:]){name}\s*=(?!=)\s*(?P<value>)",),
        not_followed=(_COMPOUND, r"(?<![&\w])&\s*{name}"), nulls=frozenset({"nullptr", "NULL"}),
        function_heads=r"\)\s*(?:const\s*)?$", member_heads=r"\b(?:class|struct|union)\b", bound_at_name=True),
    "csharp": Grammar(
        declarations=(Declaration(_C_TYPED), Declaration(_LAMBDA.replace("ARROW", "=>"), closure=True),
                      Declaration(_LAMBDA_LIST.replace("ARROW", "=>"), closure=True)), assignments=(_ASSIGN,),
        not_followed=(_COMPOUND, r"\b(?:out|ref)\s+(?:var\s+)?{name}"), nulls=frozenset({"null"}),
        function_heads=r"\)\s*$", member_heads=r"\b(?:class|struct|record|interface)\b", member_prefix=r"this\s*\.\s*",
        bound_at_name=True),
    "java": Grammar(
        declarations=(Declaration(_C_TYPED), Declaration(_LAMBDA.replace("ARROW", "->"), closure=True),
                      Declaration(_LAMBDA_LIST.replace("ARROW", "->"), closure=True)),
        assignments=(_ASSIGN,), not_followed=(_COMPOUND,),
        nulls=frozenset({"null"}), function_heads=r"\)\s*(?:throws[^{]*)?$",
        member_heads=r"\b(?:class|interface|enum|record)\b", member_prefix=r"this\s*\.\s*", bound_at_name=True),
    "kotlin": Grammar(
        declarations=(Declaration(r"\b(?:val|var)\s+{name}\s*(?::\s*(?P<type>[^=\n{,)]*[^=\n{,)\s]))?\s*"
                                  r"(?:=(?!=)\s*(?P<value>))?"),
                      Declaration(r"(?<=[(,])\s*{name}\s*:\s*(?P<type>[^,)=]*[^,)=\s])", parameter=True),
                      Declaration(r"\bfor\s*\(\s*{name}\s+in\b"),
                      Declaration(r"\{\s*{name}\s*(?::[^,\-{}]*)?(?:,[^{}]*?)?->", closure=True)),
        assignments=(_ASSIGN,), not_followed=(_COMPOUND,), nulls=frozenset({"null"}), line_ends=True,
        function_heads=r"\bfun\b", member_heads=r"\b(?:class|object|interface)\b", member_prefix=r"this\s*\.\s*"),
    "javascript": Grammar(
        declarations=(Declaration(r"\b(?:let|const)\s+{name}\s*(?:=(?![=>])\s*(?P<value>))?"),
                      Declaration(r"\bvar\s+{name}\s*(?:=(?![=>])\s*(?P<value>))?", FUNCTION),
                      Declaration(r"(?<=[(,])\s*{name}\s*(?=[,)=])", parameter=True),
                      Declaration(_LAMBDA.replace("ARROW", "=>"), closure=True),
                      Declaration(_LAMBDA_LIST.replace("ARROW", "=>"), closure=True)),
        assignments=(_ASSIGN,), not_followed=(_COMPOUND,), nulls=frozenset({"null", "undefined"}),
        function_heads=r"\bfunction\b|=>\s*$", bound_at_name=True),
    "php": Grammar(
        declarations=(Declaration(r"(?<=[(,])\s*(?:(?P<type>\??[\w\\]+)\s+)?&?{name}", parameter=True),
                      Declaration(r"\bfn\s*\((?:[^()]*?,)?\s*(?:\??[\w\\]+\s+)?&?{name}\s*(?:,[^()]*)?\)\s*"
                                  r"(?::\s*\??[\w\\]+\s*)?=>", closure=True)),
        assignments=(r"(?<![\w$>]){name}\s*=(?![=>])\s*(?P<value>)",),
        not_followed=(r"(?<![\w$>]){name}\s*(?:\.|[-+*/%]|\?\?)=", r"&\s*{name}",
                      r"\bas\s+(?:&?\$\w+\s*=>\s*)?&?{name}"), nulls=frozenset({"null"}),
        function_heads=r"\b(?:function|fn)\b", member_heads=r"\bclass\b", member_prefix=r"\$this\s*->\s*",
        assignment_declares=True),
}


def _masked(code, language):
    if language == "javascript":
        from headrace.checkers.base import blank_js_strings
        from headrace.js_masking import _mask_js_comments
        masked_nc, strings = _mask_js_comments(code)
        return blank_js_strings(masked_nc, strings)
    return mask_source(code, language)


def _ask(language, code, name, at, start=None, shown="src/a"):
    """What name holds at the last occurrence of the text at (forward from the first occurrence of start): the kind,
    the values as the source writes them, the declared type and why"""
    masked = _masked(code, language)
    assert len(masked) == len(code)
    reader = LocalValues(masked, GRAMMARS[language], shown)
    held = reader.values(name, code.rindex(at), None if start is None else code.index(start))
    return held.kind, [code[a:b].strip() for a, b in held.values], held.declared, held.why


# (language, code, name, the text at the place, the text of a forward start, the answer)
SAMPLES = [
    # Rust
    ("rust", "fn f() {\n    let rt = good();\n    {\n        let rt = bad();\n        let _ = rt;\n    }\n"
             "    rt.run();\n}\n", "rt", "rt.run", None, (VALUES, ["good()"], "", "")),
    ("rust", "fn f() {\n    let mut rt = first();\n    rt = second();\n    rt.run();\n}\n", "rt", "rt.run", None,
     (VALUES, ["first()", "second()"], "", "")),
    ("rust", "fn f(rt: Runtime) {\n    rt.run();\n}\n", "rt", "rt.run", None, (TYPE, [], "Runtime", "")),
    ("rust", "fn f() {\n    let e = eval();\n    let e = print();\n    e.run();\n}\n", "e", "e.run", None,
     (VALUES, ["print()"], "", "")),
    # Swift
    ("swift", 'func run(c: String) {\n    let p = Process()\n    p.launchPath = "/bin/sh"\n    p.arguments = ["-c", c]\n'
              '    p.launch()\n}\n', "p.arguments", "p.launch", "let p", (VALUES, ['["-c", c]'], "", "")),
    ("swift", "func f(p: Process) {\n    p.run()\n}\n", "p", "p.run", None, (TYPE, [], "Process", "")),
    ("swift", "func f() {\n    var p: Process? = nil\n    p = Process()\n    p.run()\n}\n", "p", "p.run", None,
     (VALUES, ["Process()"], "Process?", "")),
    ("swift", "func f() {\n    if let q = make() {\n        q.run()\n    }\n}\n", "q", "q.run", None,
     (VALUES, ["make()"], "", "")),
    # C++
    ("cpp", 'void f(const char* c) {\n    std::string q = "a";\n    q = c;\n    run(q);\n}\n', "q", "run(q)", None,
     (VALUES, ['"a"', "c"], "std::string", "")),
    ("cpp", "void f(const char* c) {\n    auto run = ::system;\n    run(c);\n}\n", "run", "run(c)", None,
     (VALUES, ["::system"], "auto", "")),
    ("cpp", "void f(const char* c) {\n    {\n        auto run = ::system;\n    }\n    run(c);\n}\n", "run", "run(c)",
     None, (UNKNOWN, [], "", NOT_DECLARED)),
    ("cpp", 'void f(const char* c) {\n    std::string q = "a";\n    q += c;\n    run(q);\n}\n', "q", "run(q)", None,
     (UNKNOWN, ['"a"'], "std::string", NOT_FOLLOWED)),
    # C#
    ("csharp", 'class A {\n    void F(string x) {\n        var sql = "select " + x;\n        new SqlCommand(sql, c);\n'
               '    }\n}\n', "sql", "sql, c", None, (VALUES, ['"select " + x'], "var", "")),
    ("csharp", 'class A {\n    void F() {\n        string sql = null;\n        sql = "select 1";\n'
               '        new SqlCommand(sql, c);\n    }\n}\n', "sql", "sql, c", None,
     (VALUES, ['"select 1"'], "string", "")),
    ("csharp", "class A {\n    void F(JsonSerializer s) {\n        s.Deserialize(r);\n    }\n}\n", "s", "s.Deserialize",
     None, (TYPE, [], "JsonSerializer", "")),
    ("csharp", "class A {\n    void F() {\n        string sql;\n        TryGet(out sql);\n        new SqlCommand(sql, c);\n"
               "    }\n}\n", "sql", "sql, c", None, (UNKNOWN, [], "string", NOT_FOLLOWED)),
    # Java
    ("java", "class A {\n    private final Runtime rt = Runtime.getRuntime();\n    void f(String c) throws Exception {\n"
             "        rt.exec(c);\n    }\n}\n", "rt", "rt.exec", None,
     (VALUES, ["Runtime.getRuntime()"], "private final Runtime", "")),
    ("java", "class A {\n    void f(String c) throws Exception {\n        rt.exec(c);\n    }\n"
             "    Runtime rt = Runtime.getRuntime();\n}\n", "rt", "rt.exec", None,
     (VALUES, ["Runtime.getRuntime()"], "Runtime", "")),
    ("java", "class A {\n    void f(String c) {\n        Foo rt = new Foo();\n        rt.exec(c);\n    }\n}\n", "rt",
     "rt.exec", None, (VALUES, ["new Foo()"], "Foo", "")),
    ("java", "class A {\n    Runtime rt;\n    A() { this.rt = Runtime.getRuntime(); }\n"
             "    void f(String c) { rt.exec(c); }\n}\n", "rt", "rt.exec", None,
     (VALUES, ["Runtime.getRuntime()"], "Runtime", "")),
    # Kotlin
    ("kotlin", "fun f(c: String) {\n    val rt = Runtime.getRuntime()\n    rt.exec(c)\n}\n", "rt", "rt.exec", None,
     (VALUES, ["Runtime.getRuntime()"], "", "")),
    ("kotlin", "fun f() {\n    var e: Foo? = null\n    e = make()\n    e.run()\n}\n", "e", "e.run", None,
     (VALUES, ["make()"], "Foo?", "")),
    ("kotlin", "class A(val rt: Runtime) {\n    fun f(c: String) {\n        rt.exec(c)\n    }\n}\n", "rt", "rt.exec",
     None, (TYPE, [], "Runtime", "")),
    # JS/TS
    ("javascript", "const e = eval;\ne(s);\n", "e", "e(s)", None, (VALUES, ["eval"], "", "")),
    ("javascript", "let e = eval;\n{\n    let e = f;\n    e(s);\n}\n", "e", "e(s)", None, (VALUES, ["f"], "", "")),
    ("javascript", "function g(s) {\n    if (s) {\n        var e = eval;\n    }\n    e(s);\n}\n", "e", "e(s)", None,
     (VALUES, ["eval"], "", "")),
    ("javascript", "function g(s) {\n    if (s) {\n        let e = eval;\n    }\n    e(s);\n}\n", "e", "e(s)", None,
     (UNKNOWN, [], "", NOT_DECLARED)),
    ("javascript", "let e = eval;\ne = print;\ne(s);\n", "e", "e(s)", None, (VALUES, ["eval", "print"], "", "")),
    # PHP
    ("php", "<?php\nfunction run($c) {\n    $cmd = ['sh', '-c', $c];\n    proc_open($cmd, $d, $p);\n}\n", "$cmd",
     "$cmd, $d", None, (VALUES, ["['sh', '-c', $c]"], "", "")),
    ("php", "<?php\nfunction run($c) {\n    if ($c) {\n        $cmd = 'a';\n    }\n    proc_open($cmd, $d, $p);\n}\n",
     "$cmd", "$cmd, $d", None, (VALUES, ["'a'"], "", "")),
    ("php", "<?php\n$cmd = 'a';\nfunction g() {\n    $cmd = 'b';\n}\nproc_open($cmd, $d, $p);\n", "$cmd", "$cmd, $d",
     None, (VALUES, ["'a'"], "", "")),
    ("php", "<?php\nfunction run($c) {\n    $cmd = 'a';\n    $cmd .= $c;\n    proc_open($cmd, $d, $p);\n}\n", "$cmd",
     "$cmd, $d", None, (UNKNOWN, ["'a'"], "", NOT_FOLLOWED)),
]


@pytest.mark.parametrize("language, code, name, at, start, answer", SAMPLES,
                         ids=[f"{sample[0]}-{index}" for index, sample in enumerate(SAMPLES)])
def test_the_walk_serves_each_syntax(language, code, name, at, start, answer):
    with check_in_hand():
        assert _ask(language, code, name, at, start) == answer
        assert cuts_in_hand() == ()  # every sample is within the reach


def test_every_syntax_has_its_samples():
    assert sorted({sample[0] for sample in SAMPLES}) == sorted(GRAMMARS)
    assert len(GRAMMARS) == 8
    assert all(sum(sample[0] == language for sample in SAMPLES) >= 2 for language in GRAMMARS)


# ---------- the rows of the look of 2026-12-22 evening (k10l0-1 to k10l0-4), every grammar where the form exists ----------
# (key, language, code, name, the text at the place (its last occurrence), the answer)

_PAD = "        x();\n" * 70
FOUND_ROWS = [
    # k10l0-1: a PHP local in a class whose rest after the call is longer than the reach: the function's own
    # assignment is read, no member is searched (a bare PHP name is never a member) and no cut is said
    ("k10l0-1-php", "php", "<?php\nclass A {\n    function run($c) {\n        $cmd = ['sh', '-c', $c];\n"
                           "        proc_open($cmd, $d, $p);\n    }\n    function pad() {\n" + _PAD + "    }\n}\n",
     "$cmd", "$cmd, $d", (VALUES, ["['sh', '-c', $c]"], "", "")),
    # k10l0-2: a name passed to a call in a block's header, or the header's own condition, is no parameter of the
    # block (the form exists where a grammar's parameter form can match an argument: JS, Swift, PHP)
    ("k10l0-2-js-call", "javascript", "const e = eval;\nif (check(e)) {\n    e(s);\n}\n", "e", "e(s)",
     (VALUES, ["eval"], "", "")),
    ("k10l0-2-js-condition", "javascript", "const e = eval;\nif (e) {\n    e(s);\n}\n", "e", "e(s)",
     (VALUES, ["eval"], "", "")),
    ("k10l0-2-swift", "swift", "func f() {\n    let p = Process()\n    if check(p: x) {\n        p.run()\n    }\n}\n",
     "p", "p.run", (VALUES, ["Process()"], "", "")),
    ("k10l0-2-php", "php", "<?php\nfunction run($c) {\n    $cmd = 'a';\n    if (check($cmd)) {\n"
                           "        proc_open($cmd, $d, $p);\n    }\n}\n", "$cmd", "$cmd, $d", (VALUES, ["'a'"], "", "")),
    # k10l0-3 (a): the parameter of a closure without a brace body, or whose binder opens its braces, hides the
    # name within the closure: what the caller passes is not known
    ("k10l0-3-js-arrow", "javascript", "const e = eval;\nlist.map(e => e(s));\n", "e", "e(s)",
     (UNKNOWN, [], "", NO_VALUE)),
    ("k10l0-3-js-arrow-list", "javascript", "const e = eval;\nlist.map((x, e) => e(s));\n", "e", "e(s)",
     (UNKNOWN, [], "", NO_VALUE)),
    ("k10l0-3-js-arrow-after", "javascript", "const e = eval;\nlist.map(e => e(s));\ne(s);\n", "e", "e(s)",
     (VALUES, ["eval"], "", "")),
    ("k10l0-3-rust", "rust", "fn f() {\n    let rt = danger();\n    xs.iter().for_each(|rt| rt.run());\n}\n", "rt",
     "rt.run", (UNKNOWN, [], "", NO_VALUE)),
    ("k10l0-3-php", "php", "<?php\nfunction run($c) {\n    $cmd = 'a';\n    $f = fn($cmd) => proc_open($cmd, $d, $p);\n}\n",
     "$cmd", "$cmd, $d", (UNKNOWN, [], "", NO_VALUE)),
    ("k10l0-3-java", "java", "class A {\n    Runtime rt = Runtime.getRuntime();\n    void f(String c) {\n"
                             "        rts.forEach(rt -> rt.exec(c));\n    }\n}\n", "rt", "rt.exec",
     (UNKNOWN, [], "", NO_VALUE)),
    ("k10l0-3-csharp", "csharp", "class A {\n    JsonSerializer s;\n    void F() {\n"
                                 "        xs.ForEach(s => s.Deserialize(r));\n    }\n}\n", "s", "s.Deserialize",
     (UNKNOWN, [], "", NO_VALUE)),
    ("k10l0-3-kotlin", "kotlin", "fun f(c: String) {\n    val rt = Runtime.getRuntime()\n"
                                 "    rts.forEach { rt -> rt.exec(c) }\n}\n", "rt", "rt.exec", (UNKNOWN, [], "", NO_VALUE)),
    ("k10l0-3-swift", "swift", "func f() {\n    let p = Process()\n    ps.forEach { p in p.run() }\n}\n", "p", "p.run",
     (UNKNOWN, [], "", NO_VALUE)),
    # k10l0-3 (b): the variable of a loop without braces is the loop's own, not the enclosing scope's
    ("k10l0-3-js-for-after", "javascript", "const e = eval;\nfor (const e of hs) e(s);\ne(s);\n", "e", "e(s)",
     (VALUES, ["eval"], "", "")),
    ("k10l0-3-js-for-inside", "javascript", "const e = eval;\nfor (const e of hs) e(s);\n", "e", "e(s)",
     (UNKNOWN, [], "", NO_VALUE)),
    ("k10l0-3-java-for", "java", "class A {\n    Runtime rt = Runtime.getRuntime();\n    void f(String c) {\n"
                                 "        for (Foo rt : rts) rt.exec(c);\n        rt.exec(c);\n    }\n}\n", "rt",
     "rt.exec", (VALUES, ["Runtime.getRuntime()"], "Runtime", "")),
    ("k10l0-3-cpp-for", "cpp", "void f(const char* c) {\n    auto run = ::system;\n    for (auto run : runs) run(c);\n"
                               "    run(c);\n}\n", "run", "run(c)", (VALUES, ["::system"], "auto", "")),
    ("k10l0-3-csharp-foreach", "csharp", "class A {\n    JsonSerializer s;\n    void F() {\n"
                                         "        foreach (var s in xs) s.Deserialize(r);\n        s.Deserialize(r);\n"
                                         "    }\n}\n", "s", "s.Deserialize", (TYPE, [], "JsonSerializer", "")),
    ("k10l0-3-kotlin-for", "kotlin", "fun f(c: String) {\n    val rt = Runtime.getRuntime()\n"
                                     "    for (rt in rts) rt.exec(c)\n    rt.exec(c)\n}\n", "rt", "rt.exec",
     (VALUES, ["Runtime.getRuntime()"], "", "")),
    ("k10l0-3-php-foreach", "php", "<?php\nfunction run($xs) {\n    $cmd = 'a';\n    foreach ($xs as $cmd) x();\n"
                                   "    proc_open($cmd, $d, $p);\n}\n", "$cmd", "$cmd, $d",
     (UNKNOWN, ["'a'"], "", NOT_FOLLOWED)),
    # k10l0-4: a place inside the value of a declaration or assignment of the same name reads the binding before
    # it (Rust, Swift, Kotlin), or, where the name is bound from its declarator (C++, Java, C#, JS), its own
    # uninitialised binding: not known
    ("k10l0-4-rust", "rust", "fn f() {\n    let rt = danger();\n    let rt = rt.run();\n}\n", "rt", "rt.run",
     (VALUES, ["danger()"], "", "")),
    ("k10l0-4-swift", "swift", "func f() {\n    let p = make()\n    if c {\n        let p = p.child()\n    }\n}\n", "p",
     "p.child", (VALUES, ["make()"], "", "")),
    ("k10l0-4-kotlin", "kotlin", "fun f() {\n    val rt = make()\n    if (c) {\n        val rt = rt.wrap()\n    }\n}\n",
     "rt", "rt.wrap", (VALUES, ["make()"], "", "")),
    ("k10l0-4-js", "javascript", "const e = eval;\n{\n    let e = e(s);\n}\n", "e", "e(s)",
     (UNKNOWN, [], "", IN_ITS_OWN_VALUE)),
    ("k10l0-4-cpp", "cpp", "void f(const char* c) {\n    auto run = ::system;\n    {\n        auto run = run;\n    }\n}\n",
     "run", "run;\n    }", (UNKNOWN, [], "auto", IN_ITS_OWN_VALUE)),
    ("k10l0-4-java", "java", "class A {\n    Runtime rt = Runtime.getRuntime();\n    void f() {\n"
                             "        Runtime rt = rt.child();\n    }\n}\n", "rt", "rt.child",
     (UNKNOWN, [], "Runtime", IN_ITS_OWN_VALUE)),
    ("k10l0-4-csharp", "csharp", "class A {\n    JsonSerializer s;\n    void F() {\n        var s = s.Clone();\n    }\n}\n",
     "s", "s.Clone", (UNKNOWN, [], "var", IN_ITS_OWN_VALUE)),
    ("k10l0-4-js-assignment", "javascript", "let e = eval;\ne = e(s);\n", "e", "e(s)", (VALUES, ["eval"], "", "")),
    ("k10l0-4-php-assignment", "php", "<?php\nfunction run($c) {\n    $cmd = 'a';\n    $cmd = $cmd . $c;\n}\n", "$cmd",
     "$cmd . $c", (VALUES, ["'a'"], "", "")),
]


@pytest.mark.parametrize("language, code, name, at, answer", [row[1:] for row in FOUND_ROWS],
                         ids=[row[0] for row in FOUND_ROWS])
def test_the_rows_of_the_look(language, code, name, at, answer):
    with check_in_hand():
        assert _ask(language, code, name, at) == answer
        assert cuts_in_hand() == ()  # no false cut: every row is within the reach


def test_the_rows_of_the_look_cover_every_grammar_where_the_form_exists():
    """k10l0-1: PHP alone declares by assignment; k10l0-2: the grammars whose parameter form can match a call's
    argument (Rust's and Kotlin's need a colon, which no argument has; the typed forms of C++, Java and C# need a
    type before the name); k10l0-3 and k10l0-4: every grammar with the form"""
    held = {}
    for key, language, *_ in FOUND_ROWS:
        held.setdefault(key.split("-")[1], set()).add(language)
    assert held == {"1": {"php"}, "2": {"javascript", "swift", "php"},
                    "3": {"javascript", "rust", "php", "java", "csharp", "kotlin", "swift", "cpp"},
                    "4": {"rust", "swift", "kotlin", "javascript", "cpp", "java", "csharp", "php"}}


# ---------- the reach: one row of budgets.TABLE, its cut handed to the check in hand ----------

STATEMENTS = 64
CHARACTERS = 4096


def _many(count):
    return "x();\n" * count


def _reach(code, name, at, start=None, language="javascript"):
    with check_in_hand():
        answer = _ask(language, code, name, at, start, shown="src/a.js")
        return answer, cuts_in_hand(), notes_in_hand()


def test_the_reach_is_the_row_of_the_table():
    from headrace import budgets
    assert (budgets.limit("local values", "statements"), budgets.limit("local values", "characters")) == (
        STATEMENTS, CHARACTERS)
    assert budgets.checks_of("local values") == ("pattern",)


def test_a_declaration_further_back_than_the_statements_of_the_reach_is_a_cut_said_once():
    code = "let e = eval;\n" + _many(STATEMENTS + 5) + "e(s);\n"
    (kind, values, _, why), cuts, notes = _reach(code, "e", "e(s)")
    assert (kind, values, why) == (UNKNOWN, [], CUT)
    line = code.count("\n", 0, code.rindex("e(s)")) + 1
    assert [(cut.rule, cut.checks, cut.file, cut.at, cut.limit, cut.cause) for cut in cuts] == [
        ("local values", ("pattern",), "src/a.js", line, STATEMENTS, "budget")]
    assert notes == (f"src/a.js: the scope of a name at line {line} reaches more than 64 statements from it, the reach"
                     " of a local value; what the name holds there is not known, and a call on it is judged as one on a"
                     " name of unknown value",)


def test_within_the_statements_of_the_reach_there_is_no_cut():
    """The twin: the same declaration at the edge of the reach is read"""
    code = "let e = eval;\n" + _many(STATEMENTS - 2) + "e(s);\n"
    (kind, values, _, _), cuts, notes = _reach(code, "e", "e(s)")
    assert (kind, values, cuts, notes) == (VALUES, ["eval"], (), ())


def test_a_declaration_further_back_than_the_characters_of_the_reach_is_a_cut():
    code = "let e = eval;\nx = '" + "a" * (CHARACTERS + 10) + "';\ne(s);\n"
    (kind, _, _, why), cuts, _ = _reach(code, "e", "e(s)")
    assert (kind, why) == (UNKNOWN, CUT)
    assert [(cut.rule, cut.limit) for cut in cuts] == [("local values", CHARACTERS)]


def test_the_reach_counts_from_the_place_not_from_the_start_of_the_file():
    code = _many(5000) + "let e = eval;\ne(s);\n"
    (kind, values, _, _), cuts, _ = _reach(code, "e", "e(s)")
    assert (kind, values, cuts) == (VALUES, ["eval"], ())


def test_a_name_not_declared_in_a_file_read_to_its_start_is_unknown_with_no_cut():
    (kind, _, _, why), cuts, notes = _reach("x();\ne(s);\n", "e", "e(s)")
    assert (kind, why, cuts, notes) == (UNKNOWN, NOT_DECLARED, (), ())


def test_a_name_not_declared_in_reach_of_a_longer_file_is_a_cut():
    """A silence never reads as a pass: where the file is not read to its start, not finding the declaration is said"""
    (kind, _, _, why), cuts, _ = _reach(_many(STATEMENTS + 5) + "e(s);\n", "e", "e(s)")
    assert (kind, why, len(cuts)) == (UNKNOWN, CUT, 1)


def test_the_forward_reach_from_a_construction_is_cut_at_its_statements():
    head = "func run(c: String) {\n    let p = Process()\n"
    tail = '    p.arguments = ["-c", c]\n    p.launch()\n}\n'
    far = head + "    x()\n" * (STATEMENTS + 5) + tail
    near = head + "    x()\n" * (STATEMENTS - 5) + tail
    (kind, _, _, why), cuts, _ = _reach(far, "p.arguments", "p.launch", "let p", "swift")
    assert (kind, why) == (UNKNOWN, CUT)
    assert [(cut.rule, cut.at, cut.limit) for cut in cuts] == [("local values", 2, STATEMENTS)]
    (kind, values, _, _), cuts, _ = _reach(near, "p.arguments", "p.launch", "let p", "swift")
    assert (kind, values, cuts) == (VALUES, ['["-c", c]'], ())


def test_a_cut_asked_twice_is_named_once():
    code = "let e = eval;\n" + _many(STATEMENTS + 5) + "e(s);\n"
    masked = _masked(code, "javascript")
    with check_in_hand():
        reader = LocalValues(masked, GRAMMARS["javascript"], "src/a.js")
        reader.values("e", code.rindex("e(s)"))
        reader.values("e", code.rindex("e(s)"))
        assert len(cuts_in_hand()) == 1 and len(notes_in_hand()) == 1


# ---------- the cut on two roads with one answer, and nothing when the check is off ----------
# No family asks the reader in this commit; a test family stands in for one: Rust's reader of the checker asks what
# rt holds at each rt.run( and reports a finding where every value is danger(), as a family will (design K10, Line 0;
# a family keeps the gate of the check: it asks only when the dangerous calls are switched on)

_FAR = "fn far() {\n    let rt = danger();\n" + "    x();\n" * (STATEMENTS + 5) + "    rt.run();\n}\n"
_NEAR = "fn near() {\n    let rt = danger();\n    rt.run();\n}\n"
CARGO = '[package]\nname = "a"\nversion = "0.1.0"\n'
ON = "forbidden_patterns:\n  dangerous_calls: true\n"
CUSTOM_ONLY = "forbidden_patterns:\n  custom:\n    - id: keep\n      regex: 'keepme'\n"


@pytest.fixture
def asking(monkeypatch):
    from headrace.checkers.patterns import ForbiddenPatternChecker
    original = ForbiddenPatternChecker._found_rust
    asked = []

    def found_rust(self, code, language, file_path, project_map, customs, tree=None):
        found, lines = original(self, code, language, file_path, project_map, customs, tree)
        if self.dangerous_calls:
            masked = mask_source(code, "rust")
            reader = LocalValues(masked, GRAMMARS["rust"], file_path)
            for match in re.finditer(r"\brt\.run\(", masked):
                held = reader.values("rt", match.start())
                asked.append(held.kind)
                if held.kind == VALUES and all(code[a:b].strip() == "danger()" for a, b in held.values):
                    line = code.count("\n", 0, match.start()) + 1
                    found.append((line, (match.start(), 0), self._violation("danger", line, file_path, "no")))
        return found, lines

    monkeypatch.setattr(ForbiddenPatternChecker, "_found_rust", found_rust)
    return asked


def _project(root, rules):
    files = {"Cargo.toml": CARGO, "src/lib.rs": _FAR + _NEAR}
    if rules:
        files[".headrace/rules.yaml"] = rules
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _cli_answer(root, monkeypatch, capsys):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src/lib.rs", "--format", "json"])
    cli.main()
    return json.loads(capsys.readouterr().out)


def _mcp_answer(root):
    from headrace.tools import get_all_tools
    tool = {tool.get_name(): tool for tool in get_all_tools()}["check_file"]
    return tool.execute(Headrace(str(root)), {"file_path": "src/lib.rs"})


def _ours(answer):
    records = [record for record in answer["skips"] if record["rule"] == "local values"]
    findings = sorted((v["line"], v["message"]) for v in answer["violations"] if "danger" in v["message"])
    return records, findings


def test_the_cut_is_named_once_on_both_roads_with_one_answer(tmp_path, monkeypatch, capsys, asking):
    root = _project(tmp_path / "p", ON)
    on_the_command_line = _ours(_cli_answer(root, monkeypatch, capsys))
    in_the_mcp_answer = _ours(_mcp_answer(root))
    line = (_FAR + _NEAR).count("\n", 0, (_FAR + _NEAR).index("rt.run")) + 1
    records, findings = on_the_command_line
    assert [(record["file"], record["at"], record["checks"]) for record in records] == [
        ("src/lib.rs", line, ["pattern"])]
    assert records[0]["note"].startswith(f"src/lib.rs: the scope of a name at line {line} reaches more than 64")
    near = (_FAR + _NEAR).count("\n", 0, (_FAR + _NEAR).rindex("rt.run")) + 1
    assert [found_line for found_line, _ in findings] == [near]  # the near one is found, the far one is not known
    assert in_the_mcp_answer == on_the_command_line
    assert set(asking) == {UNKNOWN, VALUES}  # the far one cut, the near one read, on each road


@pytest.mark.parametrize("rules", [None, CUSTOM_ONLY], ids=["no rules file", "custom patterns only"])
def test_with_the_check_off_there_is_no_cut_and_no_finding(tmp_path, monkeypatch, capsys, asking, rules):
    root = _project(tmp_path / "p", rules)
    assert _ours(_cli_answer(root, monkeypatch, capsys)) == ([], [])
    assert _ours(_mcp_answer(root)) == ([], [])
    assert asking == []


# ---------- the one place ----------

def test_only_the_reader_imports_the_budgets_and_the_records_of_a_result():
    from pathlib import Path
    family = Path(__file__).resolve().parents[1] / "src" / "headrace" / "checkers" / "dangerous_calls"
    for path in sorted(family.glob("*.py")):
        imported = headrace_imports(path, top_level_only=False)
        if path.name == "local_values.py":
            assert imported == {"budgets"}, imported
        else:
            assert not imported & {"budgets", "result_notes"}, (path.name, imported)


def test_no_family_asks_the_reader_yet():
    """Commit (1) of Line 0: asked by nobody, so no verdict and no note of the check moves with it. A family that asks
    it does so in its own announced commit, and strikes itself out of this test"""
    from pathlib import Path
    package = Path(__file__).resolve().parents[1] / "src" / "headrace"
    asking = sorted(path.name for path in package.rglob("*.py") if path.name != "local_values.py" and re.search(
        r"(?:from|import)\s+[\w.]*local_values|\bLocalValues\b", path.read_text(encoding="utf-8")))
    assert asking == []
