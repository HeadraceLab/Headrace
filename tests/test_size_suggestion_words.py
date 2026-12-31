"""The suggestion at the file-size signal, in the designer's words (his answer 3 of 2026-12-05): at the early signal
(info, size.warn_file_lines) `look at whether the file holds more than one responsibility`; at the limit (warning,
size.max_file_lines) the same with the way out, a recorded exception with a reason. The message is unchanged.

The words are written once (checkers.size) and every output that gives a person or an agent advice about a file's
length takes them from there: the finding's suggestion (check, pre_flight_check's recommendations, SARIF), the
large_file refactoring suggestion (suggest_refactoring, analyze_architecture, the reports) and explain_violation's
fixes for the kind size. The key the limit's sentence names is the one a person types for an exception to work: the
top-level `overrides` of the rules file (size.overrides is deprecated, and not read once `overrides` is used).

His answers of 2026-12-06, section 1, give the function and the class sentences of his own, in the same voice: a
function over its limit `look at whether the function does more than one thing; if it is one unit, say so in
overrides with a reason`, a function at the early signal `look at whether the function does more than one thing`, a
class over its methods limit `look at whether the class holds more than one responsibility; if it is one unit, say so
in overrides with a reason`. A container function gets the function's sentences (the lead's ruling A of 2026-12-06 on
his heading, which names it and gives no other sentence): for its own lines by the same code as a leaf, and for the
note of a container longer than the limit in all. The fix line for the early signal is dropped, and the two wordings
of the function's suggestion (the finding's, the report's) are these one sentences. His "Check against" is held for
each key a sentence sends a person to write: an entry under the key the sentence names, with that limit and a reason,
takes the finding off."""
import re
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers import size as size_words
from headrace.checkers.size import FILE_LIMIT_SUGGESTION, SizeChecker
from headrace.core_findings_texts import EXPLANATIONS
from headrace.tools.check_tools import PreFlightCheckTool
from headrace.tools.explain_tools import ExplainViolationTool

SOFT = "look at whether the file holds more than one responsibility"
LIMIT = "look at whether the file holds more than one responsibility; if it is one unit, say so in overrides with a reason"
LIMITS = {"max_file_lines": 10, "warn_file_lines": 8}
FUNCTION_SOFT = "look at whether the function does more than one thing"
FUNCTION_LIMIT = "look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"
CLASS_LIMIT = ("look at whether the class holds more than one responsibility; if it is one unit, say so in overrides "
               "with a reason")
# a container: one line of its own beside two helpers of four lines; and one with seven lines of its own
CONTAINER = ("def make():\n" + "".join(f"    def h{i}():\n        a = 1\n        b = 2\n        return a + b\n"
                                       for i in range(2)) + "    return h0, h1\n")
OWN_LINES = "def make():\n" + "    x = 1\n" * 7 + "    def h():\n        return 1\n    return h\n"
CLASS = "class C:\n" + "".join(f"    def m{i}(self):\n        pass\n" for i in range(4))


def _lines(count: int) -> str:
    return "x = 1\n" * count


def test_the_early_signal_says_the_first_sentence_and_the_message_is_unchanged():
    [violation] = SizeChecker(dict(LIMITS)).check_file_lines(_lines(9), "a.py")
    assert (violation.message, violation.severity, violation.suggestion) == (
        "file exceeds 8 lines (9 lines); the limit is 10", "info", SOFT)


def test_the_limit_says_the_second_sentence_and_the_message_is_unchanged():
    [violation] = SizeChecker(dict(LIMITS)).check_file_lines(_lines(11), "a.py")
    assert (violation.message, violation.suggestion) == ("file exceeds 10 lines (11 lines)", LIMIT)


def test_a_function_over_its_limit_and_at_the_early_signal_says_his_sentences_and_the_message_is_unchanged():
    checker = SizeChecker({"max_function_lines": 5, "warn_function_lines": 3})
    said = [(v.message, v.severity, v.suggestion)
            for v in checker.check_function_lengths([("f", 1, 6), ("g", 9, 4)], "a.py")]
    assert said == [("function 'f' exceeds 5 lines (6 lines)", "warning", FUNCTION_LIMIT),
                    ("function 'g' exceeds 3 lines (4 lines); the limit is 5", "info", FUNCTION_SOFT)]


def test_a_class_over_its_methods_limit_says_his_sentence_and_the_message_is_unchanged():
    [violation] = SizeChecker({"max_class_methods": 3}).check(CLASS, file_path="a.py")
    assert (violation.message, violation.severity, violation.suggestion) == (
        "class 'C' exceeds 3 methods (4 methods)", "warning", CLASS_LIMIT)


def test_a_container_function_gets_the_function_s_sentences():
    """The lead's ruling A: its own lines over the limit or the early signal are a function's, by the same code as a
    leaf; the note of a container longer than the limit in all says the limit's sentence too"""
    checker = SizeChecker({"max_function_lines": 5, "warn_function_lines": 3})
    said = {name: [(v.message, v.severity, v.suggestion) for v in checker.check(code, file_path="a.py")]
            for name, code in (("note", CONTAINER), ("own", OWN_LINES))}
    note = "container function 'make' spans {} lines and defines {}"
    assert said == {
        "note": [(note.format(10, "2 nested functions"), "info", FUNCTION_LIMIT),
                 ("function 'h0' exceeds 3 lines (4 lines); the limit is 5", "info", FUNCTION_SOFT),
                 ("function 'h1' exceeds 3 lines (4 lines); the limit is 5", "info", FUNCTION_SOFT)],
        "own": [("function 'make' has 9 lines of its own (11 lines in all, 1 nested function) and exceeds 5 lines",
                 "warning", FUNCTION_LIMIT),
                (note.format(11, "1 nested function"), "info", FUNCTION_LIMIT)]}, said
    soft = SizeChecker({"max_function_lines": 20, "warn_function_lines": 5}).check(OWN_LINES, file_path="a.py")
    assert [(v.message, v.suggestion) for v in soft] == [
        ("function 'make' has 9 lines of its own (11 lines in all, 1 nested function) and exceeds 5 lines; the limit "
         "is 20", FUNCTION_SOFT)], soft


def test_no_advice_on_a_length_or_a_count_tells_to_split():
    """ "it tells a person to split by a number": no suggestion the size check words for a file, a function, a
    container or a class says split, and every sentence at a limit names the way out"""
    checker = SizeChecker({"max_file_lines": 12, "warn_file_lines": 3, "max_function_lines": 5,
                           "warn_function_lines": 3, "max_class_methods": 3})
    found = [v for code in (CONTAINER, OWN_LINES, CLASS, "def f():\n" + "    x = 1\n" * 3, _lines(13))
             for v in checker.check(code, file_path="a.py")]
    assert {v.severity for v in found} == {"warning", "info"} and len(found) >= 9, found
    assert not [v.suggestion for v in found if "split" in v.suggestion], found
    assert all(v.suggestion.endswith("; if it is one unit, say so in overrides with a reason")
               for v in found if "the limit is" not in v.message), found


def _project(root, rules: str, files):
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def test_the_refactoring_suggestion_of_a_large_file_gives_the_limit_s_sentence(tmp_path):
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 10\n", {"src/big.py": _lines(12)})
    [large] = [item for item in Headrace(str(root)).suggest_refactoring() if item["type"] == "large_file"]
    assert large["suggestion"] == f"file exceeds 10 lines (12 lines), {LIMIT}"


def test_pre_flight_check_recommends_the_limit_s_sentence(tmp_path):
    """At the error level (a passing file at low risk gets no recommendation)"""
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 10\n  severity: error\n", {"src/app.py": "x = 1\n"})
    result = PreFlightCheckTool().execute(Headrace(str(root)), {"file_path": "src/big.py", "code": _lines(12)})
    assert LIMIT in result["recommendations"], result


def test_explain_violation_gives_his_sentence_for_a_file_a_function_a_container_and_a_class(tmp_path):
    """Each fix that words the advice of a finding words it as the finding does (the stream's accepted precedent for
    the file; the lead's rulings 1 and 3 of 2026-12-06); the fix line for a function's early signal is dropped (his
    section 1: "it tells a person to split by a number")"""
    fixes = EXPLANATIONS["size"]["common_fixes"]
    assert fixes[:5] == [
        f"for a function longer than max_function_lines, {FUNCTION_LIMIT}",
        f"for a class with more methods than max_class_methods, {CLASS_LIMIT}",
        f"for a file longer than max_file_lines, {LIMIT}",
        f"for a container function whose own lines exceed max_function_lines, {FUNCTION_LIMIT}",
        f"for a container function, {FUNCTION_LIMIT}"], fixes
    assert not [fix for fix in fixes if "warn_function_lines" in fix or "plan the split" in fix], fixes
    assert not [fix for fix in fixes if re.search(r"\bsplit\b|several modules|smaller (functions|classes)", fix)], fixes
    answer = ExplainViolationTool().execute(Headrace(str(tmp_path)), {"violation_type": "size", "message": ""})
    assert answer["fixes"] == fixes


def test_the_key_the_limit_s_sentence_names_is_the_one_that_records_an_exception(tmp_path):
    """The name in the sentence, typed as a person reads it (a top-level key with a pattern, a limit and a reason),
    takes the file out of the finding; and it is read where the deprecated size.overrides beside it is not"""
    key = re.search(r"say so in (\S+) with a reason$", FILE_LIMIT_SUGGESTION).group(1)  # the program's sentence
    rules = (f"{key}:\n  - pattern: src/big.py\n    max_file_lines: 20\n    reason: one parser, one unit\n"
             "size:\n  max_file_lines: 10\n  overrides:\n    - {pattern: src/other.py, max_file_lines: 20}\n")
    root = _project(tmp_path / "p", rules, {"src/big.py": _lines(15), "src/other.py": _lines(15)})
    guard = Headrace(str(root))
    assert [v.message for v in guard.check_file("src/big.py").violations if v.type == "size"] == []
    assert [v.message for v in guard.check_file("src/other.py").violations if v.type == "size"] == [
        "file exceeds 10 lines (15 lines)"]


def test_config_md_quotes_both_sentences():
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert f"`{SOFT}`" in text and f"`{LIMIT}`" in text
    assert "with the suggestion to split the file or function" not in text


def test_config_md_quotes_the_function_s_and_the_class_s_sentences_and_no_older_advice():
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert f"`{FUNCTION_SOFT}`" in text and f"`{FUNCTION_LIMIT}`" in text and f"`{CLASS_LIMIT}`" in text
    for older in ("the suggestion to split the function", "split the nested functions into a module",
                  "consider splitting it", "composition or extracting subclasses"):
        assert older not in text, older


def _sentences():
    """The sentences at a limit as the program words them, by the key a person is sent to write a limit of"""
    return {"max_file_lines": size_words.FILE_LIMIT_SUGGESTION,
            "max_function_lines": size_words.FUNCTION_LIMIT_SUGGESTION,
            "max_class_methods": size_words.CLASS_LIMIT_SUGGESTION}


CARRIED = {"max_file_lines": (_lines(15), "size:\n  max_file_lines: 10\n", ["file exceeds 10 lines (15 lines)"]),
           "max_function_lines": ("def f():\n" + "    x = 1\n" * 6, "size:\n  max_function_lines: 5\n",
                                  ["function 'f' exceeds 5 lines (7 lines)"]),
           "max_class_methods": (CLASS, "size:\n  max_class_methods: 3\n", ["class 'C' exceeds 3 methods (4 methods)"]),
           "max_function_lines, a container's note": (
               CONTAINER, "size:\n  max_function_lines: 5\n",
               ["container function 'make' spans 10 lines and defines 2 nested functions"]),
           "max_function_lines, a container's own lines": (
               OWN_LINES, "size:\n  max_function_lines: 5\n",
               ["function 'make' has 9 lines of its own (11 lines in all, 1 nested function) and exceeds 5 lines",
                "container function 'make' spans 11 lines and defines 1 nested function"])}


@pytest.mark.parametrize("case", list(CARRIED))
def test_the_key_each_sentence_names_carries_the_limit_it_speaks_of(tmp_path, case):
    """His "Check against": `overrides` can carry max_function_lines and the class-methods limit. The key's name is
    taken out of the program's sentence; an entry under it with the limit and a reason, as the sentence tells a person
    to write it, takes the finding off its file, and the same file beside it keeps the finding and the sentence"""
    limit = case.split(",")[0]
    code, rules, messages = CARRIED[case]
    sentence = _sentences()[limit]
    key = re.search(r"say so in (\S+) with a reason$", sentence).group(1)
    assert key == "overrides"
    rules = f"{key}:\n  - pattern: src/one.py\n    {limit}: 20\n    reason: one unit, said here\n" + rules
    guard = Headrace(str(_project(tmp_path / "p", rules, {"src/one.py": code, "src/other.py": code})))
    assert [v.message for v in guard.check_file("src/one.py").violations if v.type == "size"] == []
    kept = [(v.message, v.suggestion) for v in guard.check_file("src/other.py").violations if v.type == "size"]
    assert kept == [(message, sentence) for message in messages], kept


def test_the_refactoring_suggestion_of_a_large_function_ends_with_the_limit_s_sentence_in_every_form(tmp_path):
    """The two wordings of the function's suggestion (the finding's "consider splitting it into smaller functions", the
    report's "consider splitting it") are one sentence, for a leaf, a container's own lines and a container's note"""
    files = {"src/leaf.py": "def f():\n" + "    x = 1\n" * 6, "src/own.py": OWN_LINES, "src/note.py": CONTAINER}
    guard = Headrace(str(_project(tmp_path / "p", "size:\n  max_function_lines: 5\n", files)))
    said = {item["file"]: item["suggestion"] for item in guard.suggest_refactoring()
            if item["type"] == "large_function"}
    assert said == {
        "src/leaf.py": f"function 'f' exceeds 5 lines (7 lines), {FUNCTION_LIMIT}",
        "src/own.py": ("function 'make' has 9 lines of its own (11 lines in all, 1 nested function) and exceeds 5 "
                       f"lines, {FUNCTION_LIMIT}"),
        "src/note.py": f"container function 'make' spans 10 lines and defines 2 nested functions, {FUNCTION_LIMIT}"}


def test_a_family_s_own_thresholds_give_each_sentence_at_its_own_level(tmp_path):
    """A Go file under the go family's own limits (.headrace/rules.go.yaml): above the family's early signal it gets the
    first sentence, above the family's limit the second; the shared limit is not what decides"""
    go = "package a\n\n" + "".join(f"var x{i} = {i}\n" for i in range(10))
    files = {"go.mod": "module m\n\ngo 1.21\n", "src/soft.go": go, "src/limit.go": go + "var y = 1\nvar z = 2\nvar w = 3\n"}
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 500\n", files)
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 13\n  warn_file_lines: 11\n",
                                                    encoding="utf-8")
    guard = Headrace(str(root))
    said = {name: [(v.severity, v.message, v.suggestion) for v in guard.check_file(name).violations
                   if v.type == "size"] for name in ("src/soft.go", "src/limit.go")}
    assert said == {"src/soft.go": [("info", "file exceeds 11 lines (12 lines); the limit is 13", SOFT)],
                    "src/limit.go": [("warning", "file exceeds 13 lines (15 lines)", LIMIT)]}, said  # above the range


def test_the_limit_s_sentence_is_given_at_the_level_size_severity_sets(tmp_path):
    """The sentence follows the threshold, not the level: at size.severity info a file over its limit still gets the
    limit's sentence with the way out, and a file above the early signal the first sentence"""
    rules = "size:\n  max_file_lines: 10\n  warn_file_lines: 8\n  severity: info\n"
    root = _project(tmp_path / "p", rules, {"src/soft.py": _lines(9), "src/limit.py": _lines(11)})
    guard = Headrace(str(root))
    said = {name: [(v.severity, v.message, v.suggestion) for v in guard.check_file(name).violations
                   if v.type == "size"] for name in ("src/soft.py", "src/limit.py")}
    assert said == {"src/soft.py": [("info", "file exceeds 8 lines (9 lines); the limit is 10", SOFT)],
                    "src/limit.py": [("info", "file exceeds 10 lines (11 lines)", LIMIT)]}, said




def test_a_function_and_a_file_above_their_early_signals_each_get_their_own_advice_once(tmp_path):
    """A function above size.warn_function_lines gets the function's sentence and not the file's, a file above
    size.warn_file_lines the file's and not the function's, and a file with both gets both, each once;
    explain_violation gives no fix line for a function's early signal (his section 1: it is dropped)"""
    function = "def f():\n" + "    x = 1\n" * 6
    rules = ("size:\n  max_file_lines: 30\n  warn_file_lines: 20\n  max_function_lines: 10\n"
             "  warn_function_lines: 5\n")
    files = {"src/function.py": function, "src/file.py": _lines(21), "src/both.py": function + _lines(14)}
    guard = Headrace(str(_project(tmp_path / "p", rules, files)))
    said = {name: sorted((v.message, v.suggestion) for v in guard.check_file(name).violations if v.type == "size")
            for name in files}
    function_finding = ("function 'f' exceeds 5 lines (7 lines); the limit is 10", FUNCTION_SOFT)
    file_finding = ("file exceeds 20 lines (21 lines); the limit is 30", SOFT)
    assert said == {"src/function.py": [function_finding], "src/file.py": [file_finding],
                    "src/both.py": sorted([function_finding, file_finding])}, said
    fixes = EXPLANATIONS["size"]["common_fixes"]
    assert not [fix for fix in fixes if "size.warn_function_lines" in fix], fixes


def test_explain_violation_s_fixes_say_nothing_for_the_early_signal_of_a_file_either():
    """The lead's reading of "The fix line for the early signal ... is dropped from both" (both: the file and the
    function, the word of the lead's own paragraph he answers): the file's line goes as the function's does; his
    sentence for the early signal is in the finding itself. If he meant the two outputs, this test and the one commit
    that drops the line are reverted"""
    fixes = EXPLANATIONS["size"]["common_fixes"]
    assert not [fix for fix in fixes if "info-level notice" in fix or "warn_file_lines" in fix], fixes
    assert f"for a file longer than max_file_lines, {LIMIT}" in fixes
    text = (Path(__file__).resolve().parents[1] / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    [line] = [line for line in text.splitlines()
              if line.startswith("- The suggestion of a file's size finding asks a question")]
    assert "give both sentences for a file" not in line
    assert "give the limit's sentence for a file and no line for its early signal." in line, line


CHANGELOG_END = ("A function's size finding and a class's ask in the same voice (the designer's answers of 2026-12-06): "
                 f"a function above its limit gets `{FUNCTION_LIMIT}`, a function above `size.warn_function_lines` "
                 f"`{FUNCTION_SOFT}`, where both got `consider splitting it into smaller functions`, and a class above "
                 f"`size.max_class_methods` gets `{CLASS_LIMIT}`, where it got `consider using composition or "
                 "extracting subclasses`; the messages are unchanged. A container function gets the function's "
                 "sentences, for its own lines and for the note of a container longer than the limit in all, where "
                 "the note said `split the nested functions into a module`. The `large_function` refactoring "
                 "suggestion ends with the limit's sentence in each of its three forms, where a leaf and a "
                 "container's own lines ended `consider splitting it`, and `explain_violation`'s fixes word a "
                 "function over its limit, a class, and a container function with the same sentences; the fix line "
                 "for a function above `size.warn_function_lines` (`plan the split before the limit is reached`) is "
                 "dropped.")


def test_the_changelog_says_what_became_of_the_function_s_and_the_class_s_advice():
    """One line announces the stream's words; its second half is the round of 2026-12-06, every clause of it held by
    a test of this file"""
    text = (Path(__file__).resolve().parents[1] / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    [line] = [line for line in text.splitlines()
              if line.startswith("- The suggestion of a file's size finding asks a question")]
    assert "The advice on a function's length is as before" not in line
    assert CHANGELOG_END in line, line


def _passages():
    """What docs/API.md (the row of suggest_refactoring) and CONFIG.md (the paragraph on refactoring suggestions) say
    of the large_function suggestions"""
    root = Path(__file__).resolve().parents[1]
    [api] = [line for line in (root / "docs" / "API.md").read_text(encoding="utf-8").splitlines()
             if line.startswith("| `suggest_refactoring() -> List[Dict]` |")]
    [config] = [line for line in (root / "CONFIG.md").read_text(encoding="utf-8").splitlines()
                if line.startswith("Refactoring suggestions (`suggest_refactoring`) use the line counts")]
    return {"docs/API.md": api, "CONFIG.md": config}


def test_the_documents_say_the_one_sentence_the_suggestions_of_every_function_form_end_with(tmp_path):
    """The two wordings of the function's suggestion are one sentence (the designer's answers of 2026-12-06,
    section 1): suggest_refactoring and report give it for a leaf, a container whose own lines exceed the limit and
    another long container, and the two documents that describe the three forms say that sentence and no older
    advice (to split, or to move the nested functions to a module)"""
    from conformance.entry_calls import cli_json
    files = {"src/leaf.py": "def f():\n" + "    x = 1\n" * 6, "src/own.py": OWN_LINES, "src/note.py": CONTAINER}
    root = _project(tmp_path / "p", "size:\n  max_function_lines: 5\n", files)
    for suggestions in (Headrace(str(root)).suggest_refactoring(),
                        cli_json(root, "report", ".", "--format", "json")["suggestions"]):
        said = {item["file"]: item["suggestion"] for item in suggestions if item["type"] == "large_function"}
        assert sorted(said) == sorted(files) and all(text.endswith(f", {FUNCTION_LIMIT}") for text in said.values()), said
    for name, passage in _passages().items():
        assert f"`{FUNCTION_LIMIT}`" in passage, name
        for older in ("suggested to be split", "into a module", "to a module"):
            assert older not in passage, (name, older)


def _lines_with_the_sentences(root):
    """Every line of the outputs that carry the three sentences (check in its four formats for a directory and a file,
    report in three, pre_flight_check, explain_violation) for the project root, in the form each output prints it"""
    import json
    from conformance.entry_calls import cli
    found = []
    for argv in (["check", "src"], ["check", "src", "--format", "json"], ["check", "src", "--format", "markdown"],
                 ["check", "src", "--format", "sarif"], ["check", "src/big.py", "--format", "json"],
                 ["check", "src/big.py", "--format", "sarif"], ["report", "."], ["report", ".", "--format", "json"],
                 ["report", ".", "--format", "markdown"]):
        found += cli(root, *argv)[1].splitlines()
    guard = Headrace(str(root))
    for name in ("src/big.py", "src/leaf.py", "src/cls.py"):
        answer = PreFlightCheckTool().execute(guard, {"file_path": name, "code": (root / name).read_text("utf-8")})
        found += json.dumps(answer, indent=2, ensure_ascii=False).splitlines()
    found += json.dumps(ExplainViolationTool().execute(guard, {"violation_type": "size", "message": ""}), indent=2,
                        ensure_ascii=False).splitlines()
    return sorted({line for line in found if any(s in line for s in (LIMIT, FUNCTION_LIMIT, CLASS_LIMIT))})


def test_the_announced_entry_allows_the_round_s_lines_and_no_unrelated_change(tmp_path):
    """The entry size-words of tests/conformance/announced.json allows each line the round changes, in the form every
    output prints it, and not a line that carries the sentence beside an unrelated change: a size finding's message
    reworded, or the sentence in a line that is no suggestion of a size finding (the independent look's M1: its
    patterns matched anywhere in a line, so a reworded large_file message passed as announced)"""
    from conformance.announced import entry_or_skip, stray_lines
    entry = entry_or_skip("size-words")  # skips where the merge consumed it
    files = {"src/big.py": _lines(15), "src/leaf.py": "def f():\n" + "    x = 1\n" * 6, "src/own.py": OWN_LINES,
             "src/note.py": CONTAINER, "src/cls.py": CLASS}
    rules = "size:\n  max_file_lines: 10\n  max_function_lines: 5\n  max_class_methods: 3\n"
    lines = _lines_with_the_sentences(_project(tmp_path / "p", rules, files))
    assert len(lines) > 10 and stray_lines("", "\n".join(lines) + "\n", [entry]) == [], lines
    unrelated = [line.replace(old, new) for line in lines for old, new in (
        ("file exceeds", "file is over"), ("' exceeds", "' is over"), ("spans", "covers"), ("methods (", "methods, "))
        if old in line]
    unrelated += [f'  "summary": "file exceeds 10 lines (15 lines), {LIMIT}",', f'  "message": "{FUNCTION_LIMIT}",',
                  f"- **large_file**: {LIMIT}", f"Risk: {CLASS_LIMIT}"]
    assert len(unrelated) > 10
    for line in unrelated:
        assert stray_lines("", line + "\n", [entry]) == ["+" + line], line
