"""The designer's pairs of answer 5 ("the same forbidden import on its own line and inside a hole, and the same
dangerous call in both, with identical verdicts") on every road a verdict takes, not on check_new_code alone (the
second look at rf3, M3; the lead's ruling of 2026-12-18): the API's check_new_code and check_file, the MCP tools
check_new_code, pre_flight_check and check_file, and the command line's check on the file and on its directory (the
directory scan and the cache read through other paths). For each language and each road, the code on its own line
and the code in a hole give the same findings for that file, the same score and the same go-ahead. Kotlin has no
import pair (an import is a header directive, which no hole can hold: tests/test_interpolation_holes.py holds why)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import headrace
from headrace import Headrace
from headrace.tools import get_all_tools

DANGEROUS = "forbidden_patterns:\n  dangerous_calls: true\n"
JS = {"package.json": "{}", "src/repositories/db.js": "export function get() { return 1; }\n"}
KT = {"build.gradle.kts": "",
      "src/main/kotlin/com/acme/repositories/Db.kt": "package com.acme.repositories\nobject Db { fun get() = 1 }\n"}
CS = {"App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup><RootNamespace>App</RootNamespace>"
                    "</PropertyGroup></Project>",
      "src/repositories/Db.cs": "namespace App.Repositories { public class Db { public static string Get() => \"\"; } }\n"}
PHP = {"composer.json": "{}", "src/repositories/db.php": "<?php\nfunction get() { return 1; }\n"}
CS_USING = "using App.Repositories;\nnamespace App.Views { public class P { public string S() { "
CS_START = "using System.Diagnostics;\nclass P { string S(string c) { return "
PHP_CALL = "$app->run(function () { require '../repositories/db.php'; })"

# name: (project files, rules, the file, the code on its own line, the code in a hole, the kind both must hold)
PAIRS = {
    "javascript import": (JS, None, "src/views/page.js", 'const s = require("../repositories/db.js").get();\n',
                          'const s = `${require("../repositories/db.js").get()}`;\n', "dependency"),
    "javascript call": (JS, DANGEROUS, "src/lib/run.js", "const s = f(eval(p));\n",
                        "const s = `${f(eval(p))}`;\n", "pattern"),
    "kotlin call": (KT, DANGEROUS, "src/main/kotlin/com/acme/lib/Run.kt",
                    "package com.acme.lib\nfun r(c: String) = f(Runtime.getRuntime().exec(c))\n",
                    'package com.acme.lib\nfun r(c: String) = "${f(Runtime.getRuntime().exec(c))}"\n', "pattern"),
    "csharp import": (CS, None, "src/views/P.cs", CS_USING + "return F(Db.Get()); } } }\n",
                      CS_USING + 'return $"{F(Db.Get())}"; } } }\n', "dependency"),
    "csharp call": (CS, DANGEROUS, "src/lib/P.cs", CS_START + 'F(Process.Start("cmd", "/c " + c)); } }\n',
                    CS_START + '$"{F(Process.Start("cmd", "/c " + c))}"; } }\n', "pattern"),
    "php import": (PHP, None, "src/views/page.php", "<?php\n" + PHP_CALL + ";\n",
                   '<?php\n$s = "{' + PHP_CALL + '}";\n', "dependency"),
    "php call": (PHP, DANGEROUS, "src/lib/run.php", "<?php\n$s = $o->m(system($c));\n",
                 '<?php\n$s = "{$o->m(system($c))}";\n', "pattern"),
    # A heredoc in the code of an interpolation is a literal there (ledger N-58, line LH of design K13): the call after
    # the string is judged as after a string whose interpolation holds none, a quote in the heredoc's body hiding
    # nothing
    "php call after a heredoc in a hole": (PHP, DANGEROUS, "src/lib/run.php",
                                           '<?php\n$s = "{$o->m(1)}";\nsystem($c);\n',
                                           "<?php\n$s = \"{$o->m(<<<E\nit's\nE)}\";\nsystem($c);\n", "pattern"),
}
ROADS = ("api.check_new_code", "api.check_file", "mcp.check_new_code", "mcp.pre_flight_check", "mcp.check_file",
         "cli.file", "cli.dir")
TOOLS = {tool.get_name(): tool for tool in get_all_tools()}
SRC = str(Path(headrace.__file__).resolve().parent.parent)


def _project(root: Path, files: dict, rules) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if rules:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")


def _found(violations, rel):
    """The findings of the file, without line numbers: (type, message)"""
    return sorted((v["type"], v["message"]) for v in violations if v.get("file", rel) in (rel, ""))


def _on_road(road: str, root: Path, rel: str, code: str):
    """(the file's findings, the score, the go-ahead) of code on one road; the file is written for the roads that
    read it from disk and removed afterwards"""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")
    try:
        if road.startswith("api."):
            guard = Headrace(str(root))
            result = guard.check_new_code(rel, code) if road == "api.check_new_code" else guard.check_file(rel)
            return sorted((v.type, v.message) for v in result.violations), result.risk_score, result.go_ahead
        if road.startswith("mcp."):
            name = road[4:]
            args = {"file_path": rel} if name == "check_file" else {"file_path": rel, "code": code}
            result = TOOLS[name].execute(Headrace(str(root)), args)
            return _found(result["violations"], rel), result["risk_score"], result["go_ahead"]
        target = str(path) if road == "cli.file" else str(root)
        env = {**os.environ, "PYTHONPATH": SRC}
        run = subprocess.run([sys.executable, "-m", "headrace", "check", target, "--format", "json"], cwd=str(root),
                             capture_output=True, text=True, timeout=120, env=env)
        data = json.loads(run.stdout)
        return _found(data["violations"], rel), data["risk_score"], data["go_ahead"]
    finally:
        path.unlink()


@pytest.mark.parametrize("road", ROADS)
@pytest.mark.parametrize("pair", sorted(PAIRS))
def test_the_pair_has_identical_verdicts_on_every_road(tmp_path, pair, road):
    files, rules, rel, alone, hole, kind = PAIRS[pair]
    _project(tmp_path, files, rules)
    own_line, in_hole = _on_road(road, tmp_path, rel, alone), _on_road(road, tmp_path, rel, hole)
    assert any(found == kind for found, _ in own_line[0]), own_line
    assert in_hole == own_line
