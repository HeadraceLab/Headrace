"""The keyword of a class-like type in its suggestion (the designer's answer 11b of 2026-12-07): "The suggestion says
`look at whether the extension holds more than one responsibility; if it is one unit, say so in overrides with a
reason`, with the keyword in place of "class," so that the finding and its suggestion name the same thing. One
placeholder, and "class" stays for a class". The keywords are the class walk's own (ts_languages.CLASS_RULES and the
keywords ts_class_walk._keyword reads from the tree), never a list of this file's. And the baseline reads a finding of
every keyword as it reads a class's: its subject is the keyword and the name, its measure the count (rule 3 of the
designer's answers: the kind does not explain a difference, so the identities are one)."""
import pytest

from headrace import tree_sitter_parser
from headrace.baseline import KNOWN, WORSENED, fingerprint, judge
from headrace.checkers.base import Violation
from headrace.checkers.size import CLASS_LIMIT_SUGGESTION, SizeChecker, class_limit_suggestion
from headrace.ts_languages import CLASS_RULES

from class_methods_fixtures import LANGUAGES, SEVEN

# The keywords ts_class_walk._keyword reads from a declaration's tokens (a Kotlin interface or enum, a C# record or
# record struct, a Swift declaration kind: Swift's actor is the one kind no table names)
READ_FROM_THE_TREE = ("class", "interface", "enum", "record", "record struct", "struct", "extension", "actor")
KEYWORDS = sorted({word for rules in CLASS_RULES.values() for word in rules.declarations.values() if word}
                  | {word for rules in CLASS_RULES.values() for word in rules.anonymous.values()}
                  | set(READ_FROM_THE_TREE))
WAY_OUT = "; if it is one unit, say so in overrides with a reason"
HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
needs_tree_sitter = pytest.mark.skipif(not HAS_TREE_SITTER, reason="the class records come from the tree-sitter tree")


def _record(keyword, name="Big", members=21):
    return {"keyword": keyword, "name": "" if keyword.startswith("anonymous") else name, "line": 1, "end_line": 30,
            "members": members, "bodies": members, "incomplete": False}


def test_the_designers_sentence_for_an_extension_word_for_word():
    assert class_limit_suggestion("extension") == ("look at whether the extension holds more than one "
                                                   "responsibility; if it is one unit, say so in overrides with a "
                                                   "reason")


def test_class_stays_for_a_class():
    assert class_limit_suggestion("class") == CLASS_LIMIT_SUGGESTION
    assert CLASS_LIMIT_SUGGESTION == f"look at whether the class holds more than one responsibility{WAY_OUT}"


@pytest.mark.parametrize("keyword", KEYWORDS)
def test_the_finding_and_its_suggestion_name_the_same_keyword(keyword):
    [finding] = SizeChecker({}).check_class_methods([_record(keyword)], 20, "src/a.swift")
    assert finding.message.startswith(f"{keyword} ")
    assert finding.suggestion == f"look at whether the {keyword} holds more than one responsibility{WAY_OUT}"


def test_pythons_finding_keeps_class():
    code = "class C:\n" + "".join(f"    def m{i}(self):\n        return {i}\n" for i in range(4))
    [finding] = SizeChecker({"max_class_methods": 3}).check(code, file_path="a.py")
    assert finding.message.startswith("class 'C' ") and finding.suggestion == CLASS_LIMIT_SUGGESTION


@needs_tree_sitter
@pytest.mark.parametrize("language, keyword", [("swift", "extension"), ("php", "trait"), ("cpp", "struct"),
                                               ("java", "class")])
def test_a_checked_file_gives_the_keyword_in_both(tmp_path, language, keyword):
    from headrace import Headrace
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(LANGUAGES + "size:\n  max_class_methods: 20\n", encoding="utf-8")
    rel = f"src/big{SEVEN[language][1]}"
    (tmp_path / "src").mkdir()
    (tmp_path / rel).write_text(SEVEN[language][2](21, keyword, "Foo"), encoding="utf-8")
    [finding] = [v for v in Headrace(str(tmp_path)).check_file(rel).violations if "method" in v.message]
    assert finding.message.startswith(f"{keyword} 'Foo' exceeds")
    assert finding.suggestion == f"look at whether the {keyword} holds more than one responsibility{WAY_OUT}"


# ---------- The baseline reads every keyword as it reads a class ----------

@pytest.mark.parametrize("keyword", KEYWORDS)
def test_the_baseline_subject_is_the_keyword_and_the_name_and_the_measure_the_count(keyword):
    [finding] = SizeChecker({}).check_class_methods([_record(keyword, members=24)], 20, "src/a.swift")
    subject = keyword if keyword.startswith("anonymous") else f"{keyword} 'Big'"
    assert fingerprint(finding) == (subject, 24)


def test_a_class_finding_keeps_its_subject():
    finding = Violation(type="size", severity="warning", message="class 'C' exceeds 20 methods (24 methods)", line=1)
    assert fingerprint(finding) == ("class 'C'", 24)


def test_a_struct_with_fewer_methods_than_recorded_stays_known_and_with_more_is_worsened():
    old = {"file": "a.cpp", "type": "size", "subject": "struct 'S'", "measure": 24, "severity": "warning"}
    fewer = Violation(type="size", severity="warning", message="struct 'S' exceeds 20 methods (23 methods)", line=1)
    more = Violation(type="size", severity="warning", message="struct 'S' exceeds 20 methods (25 methods)", line=1)
    assert fingerprint(fewer)[0] == old["subject"] and judge(fewer, fingerprint(fewer)[1], old)[0] == KNOWN
    assert judge(more, fingerprint(more)[1], old) == (WORSENED, 24)


def test_a_function_finding_is_not_read_as_a_class_like_type():
    finding = Violation(type="size", severity="warning", message="function 'f' exceeds 50 lines (60 lines)", line=1)
    assert fingerprint(finding) == ("function 'f'", 60)


# ---------- A nameless type, and explain_violation (the independent look, M1 and L1) ----------

@pytest.mark.parametrize("keyword", ["struct", "union", "class"])
def test_a_nameless_type_s_subject_is_its_keyword(keyword):
    [finding] = SizeChecker({}).check_class_methods([dict(_record(keyword, members=3), name="")], 2, "src/a.cpp")
    assert finding.message == f"{keyword} exceeds 2 methods (3 methods)"
    assert fingerprint(finding) == (keyword, 3)


@needs_tree_sitter
def test_the_walk_s_nameless_struct_pairs_in_the_baseline():
    from headrace.ts_class_report import class_method_report
    records = class_method_report("src/a.cpp", "class C { struct { void a(){} void b(){} void c(){} } s; };\n").records
    found = SizeChecker({}).check_class_methods(records, 2, "src/a.cpp")
    assert [fingerprint(finding) for finding in found] == [("struct", 3)]


@pytest.mark.parametrize("message, keyword", [("struct 'S' exceeds 1 method (2 methods)", "struct"),
                                              ("anonymous class exceeds 1 method (2 methods)", "anonymous class"),
                                              ("union exceeds 1 method (2 methods)", "union")])
def test_explain_violation_names_the_finding_s_keyword(message, keyword):
    """explain_violation explains the finding it is given: its fix for a class-like type over the limit names the
    finding's keyword, from the same sentence as the finding's suggestion (the lead's reading of 11b)"""
    from headrace.tools.explain_tools import ExplainViolationTool
    from headrace import Headrace
    fixes = ExplainViolationTool().execute_tool(Headrace.__new__(Headrace), {"violation_type": "size", "message": message})
    article = "an" if keyword in AN else "a"
    assert f"for {article} {keyword} with more methods than max_class_methods, {class_limit_suggestion(keyword)}" in \
        fixes["fixes"]
    assert not any(fix.startswith("for a class with more methods") for fix in fixes["fixes"])


def test_explain_violation_keeps_class_for_a_class_and_for_no_message():
    from headrace.tools.explain_tools import ExplainViolationTool
    from headrace import Headrace
    for message in ("class 'C' exceeds 1 method (2 methods)", ""):
        fixes = ExplainViolationTool().execute_tool(Headrace.__new__(Headrace), {"violation_type": "size", "message": message})
        assert f"for a class with more methods than max_class_methods, {CLASS_LIMIT_SUGGESTION}" in fixes["fixes"]


# The article before a keyword (the look's second read): an before a vowel sound, so "an extension", "a union"
AN = {"actor", "anonymous class", "anonymous object", "enum", "enum constant", "extension", "interface", "object"}


@pytest.mark.parametrize("keyword", KEYWORDS)
def test_the_article_follows_the_keyword_s_sound(keyword):
    from headrace.visible import with_article
    assert with_article(keyword) == f"{'an' if keyword in AN else 'a'} {keyword}"


@pytest.mark.parametrize("keyword", KEYWORDS)
def test_explain_violation_s_fix_takes_the_keyword_s_article(keyword):
    from headrace.tools.explain_tools import ExplainViolationTool
    from headrace import Headrace
    named = keyword if keyword.startswith("anonymous") else f"{keyword} 'X'"
    fixes = ExplainViolationTool().execute_tool(Headrace.__new__(Headrace), {"violation_type": "size",
                                                                        "message": f"{named} exceeds 1 method (2 methods)"})
    article = "an" if keyword in AN else "a"
    assert f"for {article} {keyword} with more methods than max_class_methods, {class_limit_suggestion(keyword)}" in \
        fixes["fixes"]
