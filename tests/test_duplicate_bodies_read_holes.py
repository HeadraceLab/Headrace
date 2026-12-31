"""The duplicate body check reads the code of an interpolation hole as code (the designer's answer 5 of 2026-12-12;
CHANGELOG [Unreleased], "The code inside the hole of an interpolated string is read as code": "duplicate detection
... read[s] the code of holes too"), for every language whose masker keeps that code: JavaScript/TypeScript (`${...}`
in a template), Kotlin (`${...}`), C# (`{...}` in `$"..."`), PHP (`{$...}`), Swift (`\\(...)`, read since before)
and Python (`{...}` in an f-string or a t-string, since line L1 of design K13).

The table of languages says which languages have holes whose code is read (LanguageRow.hole_notations, ledger row
N-53); each masker implements it in its own string lexer (source_masking.mask_source with masking_jvm_php,
masking_csharp, masking_swift; js_masking for JS/TS), and the body hash reads whatever source_decoding.masked_code
gives. HOLES holds a case for each of those languages, and test_the_languages_of_holes_are_the_column_s holds its
languages to the column; test_the_table_names_every_language_whose_masker_keeps_hole_code holds them to the maskers:
for every language of the table of languages, two bodies that differ only inside a string, written in every hole
notation the product knows, hash apart exactly when the language is in HOLES (notation by notation:
tests/test_hole_notations_ask_the_table.py).

Through the public check, for each language: two bodies that differ only in the code of a hole are not the same body;
two bodies equal with their holes are; and a body under duplication.content.min_tokens with its holes blank and over
it with their code takes part (the case of laravel/framework's SQLiteConnector.php, three methods that differ only in
a config key: brief w83, report repair-join-identity-php-20261219.md)."""
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.content_hash import CONTENT_DEFAULT_MIN_TOKENS, normalised_tokens
from headrace.language_table import ROWS
from headrace.source_decoding import masked_code

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
needs_tree = pytest.mark.skipif(not HAS_TREE_SITTER, reason="function ranges of these languages need the tree-sitter "
                                                            "extra")

RULES = "test_presence:\n  enabled: false\nduplication:\n  content:\n    min_lines: 3\n"


class Case:
    """One language: its project files, the file the functions go in (head, the functions, tail), a body whose hole
    holds the code HOLE ({hole}), and a short body ({key}) whose only hole is what lifts it over min_tokens"""

    def __init__(self, markers, path, head, tail, body, short, plain_short):
        self.markers, self.path, self.head, self.tail = markers, path, head, tail
        self.body, self.short, self.plain_short = body, short, plain_short

    def file(self, *functions):
        return self.head + "\n".join(functions) + self.tail


JS_BODY = ("function {name}(rows, limit) {{\n"
           "  let text = \"\";\n"
           "  for (const row of rows) {{\n"
           "    if (row.size > limit) {{\n"
           "      text += `item ${{{hole}}} done`;\n"
           "    }}\n"
           "    text = text.trim();\n"
           "  }}\n"
           "  return text;\n"
           "}}\n")
JS_SHORT = ("function {name}(conn, cfg) {{\n"
            "  if (!cfg.has(\"{key}\")) {{\n"
            "    return;\n"
            "  }}\n"
            "  conn.prepare(`set {key} = ${{cfg.get(\"{key}\")}}`).run();\n"
            "}}\n")

PY_SHORT = ("def {name}(conn, cfg):\n"
            "    if \"{key}\" not in cfg:\n"
            "        return\n"
            "    conn.prepare(f\"set {key} = {{cfg.get('{key}', cfg.get('default', 'none'))}}\").run()\n")

HOLES = {
    "python": Case({"pyproject.toml": "[project]\nname = \"a\"\n"}, "src/a/texts.py", "", "",
                   "def {name}(rows, limit):\n"
                   "    text = \"\"\n"
                   "    for row in rows:\n"
                   "        if row.size > limit:\n"
                   "            text += f\"item {{{hole}}} done\"\n"
                   "        text = text.strip()\n"
                   "    return text\n",
                   PY_SHORT, PY_SHORT.replace("{{cfg.get('{key}', cfg.get('default', 'none'))}}", "value")),
    "javascript": Case({"package.json": "{}\n"}, "src/a.js", "", "", JS_BODY,
                       JS_SHORT, JS_SHORT.replace('${{cfg.get("{key}")}}', "value")),
    "typescript": Case({"package.json": "{}\n", "tsconfig.json": "{}\n"}, "src/a.ts", "", "", JS_BODY,
                       JS_SHORT, JS_SHORT.replace('${{cfg.get("{key}")}}', "value")),
    "kotlin": Case({"settings.gradle.kts": "rootProject.name = \"a\"\n"}, "src/main/kotlin/a/A.kt",
                   "package a\n\n", "",
                   "fun {name}(rows: List<Row>, limit: Int): String {{\n"
                   "    var text = \"\"\n"
                   "    for (row in rows) {{\n"
                   "        if (row.size > limit) {{\n"
                   "            text += \"item ${{{hole}}} done\"\n"
                   "        }}\n"
                   "        text = text.trim()\n"
                   "    }}\n"
                   "    return text\n"
                   "}}\n",
                   "fun {name}(conn: Conn, cfg: Map<String, String>) {{\n"
                   "    if (!cfg.containsKey(\"{key}\")) {{\n"
                   "        return\n"
                   "    }}\n"
                   "    conn.prepare(\"set {key} = ${{cfg.getValue(\"{key}\")}}\").run()\n"
                   "}}\n",
                   "fun {name}(conn: Conn, cfg: Map<String, String>) {{\n"
                   "    if (!cfg.containsKey(\"{key}\")) {{\n"
                   "        return\n"
                   "    }}\n"
                   "    conn.prepare(\"set {key} = value\").run()\n"
                   "}}\n"),
    "csharp": Case({"A.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n"}, "src/A.cs",
                   "namespace A;\n\npublic static class Texts\n{\n", "}\n",
                   "    public static string {name}(List<Row> rows, int limit)\n"
                   "    {{\n"
                   "        var text = \"\";\n"
                   "        foreach (var row in rows)\n"
                   "        {{\n"
                   "            if (row.Size > limit)\n"
                   "            {{\n"
                   "                text += $\"item {{{hole}}} done\";\n"
                   "            }}\n"
                   "            text = text.Trim();\n"
                   "        }}\n"
                   "        return text;\n"
                   "    }}\n",
                   "    public static void {name}(Conn conn, Dictionary<string, string> cfg)\n"
                   "    {{\n"
                   "        if (!cfg.ContainsKey(\"{key}\"))\n"
                   "        {{\n"
                   "            return;\n"
                   "        }}\n"
                   "        conn.Prepare($\"set {key} = {{cfg[\"{key}\"]}}\").Run();\n"
                   "    }}\n",
                   "    public static void {name}(Conn conn, Dictionary<string, string> cfg)\n"
                   "    {{\n"
                   "        if (!cfg.ContainsKey(\"{key}\"))\n"
                   "        {{\n"
                   "            return;\n"
                   "        }}\n"
                   "        conn.Prepare(\"set {key} = value\").Run();\n"
                   "    }}\n"),
    "php": Case({"composer.json": "{\"autoload\": {\"psr-4\": {\"App\\\\\": \"src/\"}}}\n"}, "src/Texts.php",
                "<?php\n\nnamespace App;\n\nclass Texts\n{\n", "}\n",
                "    public function {name}($rows, $limit)\n"
                "    {{\n"
                "        $text = '';\n"
                "        foreach ($rows as $row) {{\n"
                "            if ($row->size > $limit) {{\n"
                "                $text .= \"item {{{hole}}} done\";\n"
                "            }}\n"
                "            $text = trim($text);\n"
                "        }}\n"
                "        return $text;\n"
                "    }}\n",
                "    protected function {name}($conn, array $cfg): void\n"
                "    {{\n"
                "        if (! isset($cfg['{key}'])) {{\n"
                "            return;\n"
                "        }}\n"
                "\n"
                "        $conn->prepare(\"set {key} = {{$cfg['{key}']}}\")->execute();\n"
                "    }}\n",
                "    protected function {name}($conn, array $cfg): void\n"
                "    {{\n"
                "        if (! isset($cfg['{key}'])) {{\n"
                "            return;\n"
                "        }}\n"
                "\n"
                "        $conn->prepare(\"set {key} = value\")->execute();\n"
                "    }}\n"),
    "swift": Case({"Package.swift": "// swift-tools-version:5.9\n"}, "Sources/App/A.swift", "", "",
                  "func {name}(rows: [Row], limit: Int) -> String {{\n"
                  "    var text = \"\"\n"
                  "    for row in rows {{\n"
                  "        if row.size > limit {{\n"
                  "            text += \"item \\({hole}) done\"\n"
                  "        }}\n"
                  "        text = text.trimmed()\n"
                  "    }}\n"
                  "    return text\n"
                  "}}\n",
                  "func {name}(conn: Conn, cfg: [String: String]) {{\n"
                  "    if cfg[\"{key}\"] == nil {{\n"
                  "        return\n"
                  "    }}\n"
                  "    conn.prepare(\"set {key} = \\(cfg[\"{key}\", default: \"\"])\").run()\n"
                  "}}\n",
                  "func {name}(conn: Conn, cfg: [String: String]) {{\n"
                  "    if cfg[\"{key}\"] == nil {{\n"
                  "        return\n"
                  "    }}\n"
                  "    conn.prepare(\"set {key} = value\").run()\n"
                  "}}\n"),
}
# The code of a hole in each language's own syntax: two pieces that differ in code, not only in a name or a literal
HOLE_A = {"php": "$row->total($limit)", "csharp": "row.Total(limit)"}
HOLE_B = {"php": "$row->total($limit + 1)", "csharp": "row.Total(limit + 1)"}


def _hole(language, which):
    table = HOLE_A if which == "a" else HOLE_B
    return table.get(language, "row.total(limit)" if which == "a" else "row.total(limit + 1)")


def _project(root: Path, case: Case, *functions) -> Path:
    files = dict(case.markers, **{".headrace/rules.yaml": RULES, case.path: case.file(*functions)})
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def _same_body_findings(root: Path, case: Case):
    return [v.message for v in Headrace(str(root)).check_file(case.path).violations if v.type == "duplicate_content"]


# --- which languages read their holes: the table against the maskers ------------------------------------------------

# Every hole notation the product reads, each in a double-quoted string; a backtick string is added where the
# language's masker blanks a backtick string's text (it is a string there, not a name or code)
_NOTATIONS = ('"${%s}"', '"{$q->%s}"', '"{%s}"', '"\\(%s)"', '$"{%s}"', '"$q->%s"', 'f"{%s}"')
_BACKTICK_NOTATIONS = ("`${%s}`", "`{$q->%s}`")


def _probe(language, code_in_hole):
    head = "<?php\n" if language == "php" else ""
    notations = list(_NOTATIONS)
    if "qzq" not in masked_code(head + "w(`qzq`);\n", language):
        notations += _BACKTICK_NOTATIONS
    lines = [f"  w({notation % code_in_hole});".replace("q->q.", "q->") for notation in notations]
    return head + "function g() {\n" + "\n".join(lines) + "\n}\n"


def test_the_table_names_every_language_whose_masker_keeps_hole_code():
    reads_holes = {row.name for row in ROWS
                   if normalised_tokens(_probe(row.name, "q.aa(1)"), row.name, "g")
                   != normalised_tokens(_probe(row.name, "q.aa(1, 2)"), row.name, "g")}
    assert reads_holes == set(HOLES)


def test_the_languages_of_holes_are_the_column_s():
    """The languages of HOLES are those whose row of the table of languages names hole notations
    (LanguageRow.hole_notations, ledger row N-53); tests/test_hole_notations_ask_the_table.py holds every masker to
    the column notation by notation"""
    assert set(HOLES) == {row.name for row in ROWS if row.hole_notations}


# --- through the check -----------------------------------------------------------------------------------------------

@needs_tree
@pytest.mark.parametrize("language", sorted(HOLES))
def test_bodies_that_differ_only_in_the_code_of_a_hole_are_not_the_same_body(tmp_path, language):
    case = HOLES[language]
    root = _project(tmp_path, case, case.body.format(name="first", hole=_hole(language, "a")),
                    case.body.format(name="second", hole=_hole(language, "b")))
    assert _same_body_findings(root, case) == []


@needs_tree
@pytest.mark.parametrize("language", sorted(HOLES))
def test_bodies_equal_with_their_holes_are_the_same_body(tmp_path, language):
    case = HOLES[language]
    root = _project(tmp_path, case, case.body.format(name="first", hole=_hole(language, "a")),
                    case.body.format(name="second", hole=_hole(language, "a")))
    findings = _same_body_findings(root, case)
    assert len(findings) == 2, findings
    assert "'first'" in findings[0] and "'second'" in findings[0]


@needs_tree
@pytest.mark.parametrize("language", sorted(HOLES))
def test_a_body_that_its_holes_lift_over_min_tokens_takes_part(tmp_path, language):
    case = HOLES[language]
    root = _project(tmp_path, case, case.short.format(name="first", key="alpha_key"),
                    case.short.format(name="second", key="beta_key"))
    findings = _same_body_findings(root, case)
    assert len(findings) == 2, findings
    assert "'first'" in findings[0] and "'second'" in findings[0]
    # The premise of the case: the same body with a string that has no hole (what the hole's code blank reads as) is
    # under the default min_tokens, and the body with its hole is at or over it
    head = "<?php\n" if language == "php" else ""
    with_holes = len(normalised_tokens(head + case.short.format(name="first", key="alpha_key"), language, "first"))
    blank = len(normalised_tokens(head + case.plain_short.format(name="first", key="alpha_key"), language, "first"))
    assert blank < CONTENT_DEFAULT_MIN_TOKENS <= with_holes, (blank, with_holes)
