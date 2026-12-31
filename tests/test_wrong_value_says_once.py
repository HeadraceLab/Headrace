"""A key given a wrong value: its message says once what the key takes, then what was given (queue row LW-1, the
lead's ruling of 2026-12-02; classes A and K of the systemic guards plan).

The class: one message composed from two places that each say what the key takes (the rules file's frame "language
should be a language name or a list of them (...)" around normalize_languages' own "a language should be a name or a
list of names, not int"). The guard writes every leaf key of the key table (config_keys.ROWS, the keys of list
entries and of .headrace/enforcement.json among them) with each of a few wrong values and lints the project: no
message says "should be" (or "must be") twice, gives a second list of what is taken ("; use ..."), or names what was
given by a Python type name ("not int"); what was given is said in the words of visible.value_kind. The language key's sentence is built in one place
(languages.language_problem, carried by LanguageValueError.sentence) for the warning at load, the error of rules
check and the exception of the Python API, and every wrong value of the key is run through each of them.
"""
import json
import re

import pytest
import yaml

from headrace.cli_rules import lint_rules
from headrace.config_keys import ENFORCEMENT_FILE, ROWS, RULES_FILE
from headrace.languages import LANGUAGE_NAMES

import _changelog

NAMES = ", ".join(LANGUAGE_NAMES)
WRONG_VALUES = (3, {"x": 1}, [[1]], "zz-not-a-value", [3], True, -1, 0.5)
_TWICE = re.compile(r"\b(should|must) be\b.*\b(should|must) be\b|; use ")
_TYPE_NAME = re.compile(r"\bnot (int|dict|list|str|bool|float|NoneType|tuple)\b")


def _leaves(file: str):
    paths = [key.path for key in ROWS if file in key.files]
    return [path for path in paths if not any(other.startswith((path + ".", path + "[]")) for other in paths)]


def _tree(file: str, value) -> dict:
    """Every leaf key of the file set to value (a key under a list sits in the list's one entry)"""
    tree: dict = {}
    for path in _leaves(file):
        tokens = [token for token in re.split(r"(\[\])\.?|\.", path) if token]
        place = tree
        for index, token in enumerate(tokens):
            if token == "[]" or not isinstance(place, dict):
                continue
            last = index == len(tokens) - 1
            listed = not last and tokens[index + 1] == "[]"
            if last or (listed and index + 1 == len(tokens) - 1):
                place[token] = [value] if listed else value
                break
            place = place.setdefault(token, [{}])[0] if listed else place.setdefault(token, {})
    return tree


def _messages(root, value) -> list:
    (root / ".headrace").mkdir(parents=True)
    (root / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(_tree(RULES_FILE, value)), encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(_tree(ENFORCEMENT_FILE, value)), encoding="utf-8")
    return [finding["message"] for finding in lint_rules(root)]


def test_the_guard_writes_every_leaf_key_of_both_files():
    """the guard reaches the keys it names: language, a key under a list entry, a key of enforcement.json"""
    rules, enforcement = _tree(RULES_FILE, 3), _tree(ENFORCEMENT_FILE, 3)
    assert rules["language"] == 3 and rules["exemptions"][0]["checks"] == 3
    assert enforcement["safe_write"]["allow_extensions"] == 3


@pytest.mark.parametrize("value", WRONG_VALUES, ids=repr)
def test_no_wrong_value_message_says_what_its_key_takes_twice(tmp_path, value):
    messages = _messages(tmp_path, value)
    assert messages, "the wrong values gave no message at all"
    assert [message for message in messages if _TWICE.search(message) or _TYPE_NAME.search(message)] == []


# A wrong value of the language key and what was given, as every entry point says it: the warning at load and the
# error of rules check (one path, lint_rules), the exception of the Python API (normalize_languages and Headrace's
# language argument), and --language: one sentence for every wrong value, an unknown name included (queue row LW-2)
LANGUAGE_VALUES = [
    (5, "a number"),
    (1.5, "a number"),
    ({"go": {"size": {"max_file_lines": 80}}}, "a mapping"),
    (["go", 3], "a list holding a number"),
    ([["go"]], "a list holding a list"),
    ([None], "a list holding null"),
    (True, "true or false"),
    ("cobol", "'cobol'"),
    (["go", "cobol"], "a list holding 'cobol'"),
]


def _sentence(given: str, takes: str = f"a language name ({NAMES}) or a list of them") -> str:
    return f"language should be {takes}, not {given}"


def _refused(value) -> str:
    """The error of rules check for a wrong language key of the rules file (design K1, line A1)"""
    from headrace.languages import LANGUAGE_TAKES
    from headrace.config_not_read import _as_written  # the value as YAML writes it
    return ("rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml (language at line "
            f"1 is {_as_written(value)}; a right value is {LANGUAGE_TAKES})")


def _project(root, value):
    (root / ".headrace").mkdir()
    (root / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump({"language": value}), encoding="utf-8")
    return root


@pytest.mark.parametrize("value, given", LANGUAGE_VALUES, ids=repr)
def test_the_language_key_is_a_refusal_that_gives_the_value_and_what_the_key_takes(tmp_path, value, given):
    """A wrong language is a refusal (design K1, line A1: the detected languages can be fewer than the written ones):
    its reason gives the value as written and what the key takes"""
    errors = [finding["message"] for finding in lint_rules(_project(tmp_path, value)) if finding["level"] == "error"]
    assert errors == [_refused(value)]


@pytest.mark.parametrize("value, given", LANGUAGE_VALUES, ids=repr)
def test_the_api_says_the_same_value_as_it_was_given(tmp_path, value, given):
    """normalize_languages and Headrace(language=...) name the value as it was given, in the sentence of the warning
    (built in one place: LanguageValueError.sentence); the exception's sentence is the warning's"""
    from headrace.guard import Headrace
    from headrace.languages import normalize_languages
    root = _project(tmp_path, None)
    for entry in (normalize_languages, lambda language: Headrace(str(root), language=language, baseline=False)):
        with pytest.raises(ValueError) as raised:
            entry(value)
        assert (str(raised.value), raised.value.given, raised.value.sentence) == (
            _sentence(given), given, _sentence(given))


@pytest.mark.parametrize("value, given", [
    (5, "a number"), (1.5, "a number"), (None, "null"), (True, "true or false"), ({"a": 1}, "a mapping"),
    (["go"], "a list"), ([5], "a list"), (["go", 3], "a list"), ([["go"]], "a list"), (("go",), "a list"),
    ([], "an empty list"),
], ids=repr)
def test_rules_for_language_names_the_value_as_it_was_given(tmp_path, value, given):
    """rules_for_language takes one name: a value of another type is said as it was given (a number is "a number",
    not "a list holding a number"), after what the argument takes"""
    from headrace.guard import Headrace
    guard = Headrace(str(_project(tmp_path, None)), baseline=False)
    with pytest.raises(ValueError) as raised:
        guard.rules_for_language(value)
    assert str(raised.value) == _sentence(given, takes=f"a language name ({NAMES})")
    assert raised.value.given == given


@pytest.mark.parametrize("value", ["cobol", "python,go", ""], ids=repr)
def test_rules_for_language_says_an_unknown_name_in_the_one_sentence(tmp_path, value):
    from headrace.guard import Headrace
    guard = Headrace(str(_project(tmp_path, None)), baseline=False)
    with pytest.raises(ValueError) as raised:
        guard.rules_for_language(value)
    assert str(raised.value) == _sentence(f"'{value}'", takes=f"a language name ({NAMES})")
    assert raised.value.given == f"'{value}'"


def test_one_place_says_what_a_language_takes_and_the_api_raises_its_sentence():
    from headrace.config_infer import INVALID_LANGUAGE
    from headrace.languages import LANGUAGE_TAKES, normalize_languages
    assert LANGUAGE_TAKES == f"a language name ({NAMES}) or a list of them"
    assert INVALID_LANGUAGE == f"language should be {LANGUAGE_TAKES}, not {{given}}, detecting the languages instead"
    with pytest.raises(ValueError) as raised:
        normalize_languages(42)
    assert str(raised.value) == f"language should be {LANGUAGE_TAKES}, not a number"
    assert raised.value.given == "a number"


def test_the_words_of_what_was_given_are_one_function():
    """config_exemptions' warnings and the language key name a value's type in one vocabulary"""
    from headrace import config_exemptions
    from headrace.visible import value_kind
    assert [value_kind(value) for value in (None, True, 3, 0.5, "a", {}, [], [1])] == [
        "null", "true or false", "a number", "a number", "a string", "a mapping", "an empty list", "a list"]
    assert config_exemptions._kind is value_kind


def test_the_sentence_of_a_wrong_language_is_written_in_one_place():
    """no module but languages composes "language should be ..." (the warning and the exception were two places)"""
    from pathlib import Path
    import headrace
    places = [path.name for path in sorted(Path(headrace.__file__).parent.rglob("*.py"))
              if "language should be" in path.read_text(encoding="utf-8")]
    assert places == ["languages.py"]
    joined = [path.name for path in sorted(Path(headrace.__file__).parent.rglob("*.py"))
              if "an entry of its own" in path.read_text(encoding="utf-8")]
    assert joined == ["languages.py"]
    # the second sentence of an unknown name ("unknown language 'x'; use ...") is gone from every entry point
    assert [path.name for path in sorted(Path(headrace.__file__).parent.rglob("*.py"))
            if "unknown language {" in path.read_text(encoding="utf-8")] == []


# Accepted values do at every entry point what they do on main af4bfbdf (recorded there, round 3 of small-3), but one:
# a list element holding a comma (["python, go"]) is refused everywhere since LW-2. None: the entry point refuses it
ACCEPTED = [  # value, normalize_languages, named_languages and Headrace(language=...), rules_for_language's language
    ("python", ("python",), ("python",), "python"),
    ("Python", ("python",), ("python",), "python"),
    (" go ", ("go",), ("go",), "go"),
    ("CSharp", ("csharp",), ("csharp",), "csharp"),
    ("r", ("r",), ("r",), "r"),
    ("cpp,", ("cpp",), ("cpp",), "cpp"),
    ("python,python", ("python",), ("python",), "python"),
    ("python, go", ("python", "go"), ("python", "go"), None),
    ("typescript, javascript", ("typescript", "javascript"), ("typescript", "javascript"), None),
    (["typescript", "go"], ("typescript", "go"), ("typescript", "go"), None),
    (("go", "python"), ("go", "python"), ("go", "python"), None),
    (["Go ", " PYTHON"], ("go", "python"), ("go", "python"), None),
    (["", "go"], ("go",), ("go",), None),
    (["python, go"], None, None, None),
]


@pytest.mark.parametrize("value, normalized, named, one", ACCEPTED, ids=repr)
def test_an_accepted_value_does_what_it_does_on_main_at_every_entry_point(tmp_path, value, normalized, named, one):
    from headrace.guard import Headrace
    from headrace.languages import normalize_languages
    from headrace.scanning import named_languages
    root = str(_project(tmp_path, None))
    if normalized is None:
        with pytest.raises(ValueError):
            normalize_languages(value)
    else:
        assert normalize_languages(value) == normalized
    if named is None:
        with pytest.raises(ValueError):
            named_languages(value)
        with pytest.raises(ValueError):
            Headrace(root, language=value, baseline=False)
    else:
        assert named_languages(value) == named
        assert Headrace(root, language=value, baseline=False).languages == named
    guard = Headrace(root, baseline=False)
    if one is None:
        with pytest.raises(ValueError):
            guard.rules_for_language(value)
    else:
        assert guard.rules_for_language(value) == guard.rules_for_language(one)


# A list element is ONE language name (queue row LW-2, the lead's ruling of 2026-12-04): an element holding a comma is
# refused at every entry point that takes a list, in the one sentence, which names the element and says that each
# language is an entry of its own. The comma-separated string ("python, go", --language, HEADRACE_LANGUAGE) stays
JOINED = _sentence("a list holding 'python, go'") + " (each language is an entry of its own)"


# a comma at an element's edge is a comma too (["python,"] and [","], which main took as python and as detect; the
# independent review of small-4, L1, whose mutant strips the edges before the test for a comma)
@pytest.mark.parametrize("value", [["python, go"], ("go", "python, go"), ["typescript", " python, go "], ["python,"],
                                   [","]], ids=repr)
def test_a_list_element_holding_a_comma_is_refused_at_every_entry_point(tmp_path, value):
    from headrace.guard import Headrace
    from headrace.languages import normalize_languages
    from headrace.scanning import ProjectScanning, named_languages
    root = _project(tmp_path, None)
    shown = JOINED.replace("'python, go'", repr(next(item for item in value if "," in item)))
    entries = (normalize_languages, named_languages,
               lambda language: Headrace(str(root), language=language, baseline=False),
               lambda language: ProjectScanning(root, languages=language, gitignore=None))
    for entry in entries:
        with pytest.raises(ValueError) as raised:
            entry(value)
        assert (str(raised.value), raised.value.sentence) == (shown, shown)


def test_the_rules_file_refuses_a_list_element_holding_a_comma(tmp_path, caplog):
    import logging
    from headrace.config import ConfigManager
    root = _project(tmp_path, ["python, go"])
    errors = [finding["message"] for finding in lint_rules(root) if finding["level"] == "error"]
    assert errors == [_refused(["python, go"])]  # a refusal (design K1, line A1)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(str(root)).get_languages() == ()
    assert any(_refused(["python, go"]).split(": ", 1)[1].replace(".headrace/rules.yaml", "") in record.getMessage()
               .replace(str(root / ".headrace" / "rules.yaml"), "") for record in caplog.records)


@pytest.mark.parametrize("value, expected", [("python, go", "python,go"), ("go,cobol", None)], ids=repr)
def test_the_language_option_keeps_its_string_form_and_says_the_one_sentence(value, expected):
    import argparse
    from headrace.cli import _language_option
    if expected is not None:
        assert _language_option(value) == expected
        return
    with pytest.raises(argparse.ArgumentTypeError) as raised:
        _language_option(value)
    assert str(raised.value) == _sentence("'cobol'")


def test_the_documents_say_the_one_sentence_and_the_one_name_per_element():
    """every quoted sentence of the CHANGELOG's entry (under Changed) and of CONFIG.md and docs/API.md is the
    program's: the words are built by the one builder (languages.language_problem)"""
    from pathlib import Path
    from headrace.languages import EACH_ITS_OWN, language_problem
    root = Path(__file__).resolve().parents[1]
    changed = _changelog.since("internal 0.1.2", "Changed")
    entry = next(line for line in changed.splitlines() if "an entry of its own" in line)
    for sentence in (language_problem("<given>", "<takes>"), language_problem("<given>", "<one>"),
                     language_problem("<given>", "<takes>", joined=True)):
        assert f"`{sentence}`" in entry, sentence
    # the old sentence is described, not quoted (the quote guard reads every quote against the source)
    assert "unknown language" not in entry and "`a list holding`" in entry and "(`'pyhton'`)" in entry
    for words in ("`Headrace(project_path, language=...)`", "`normalize_languages`", "`Headrace.rules_for_language`",
                  "`--language`", "`HEADRACE_LANGUAGE`", "the rules file's `language` key",
                  # the scan's entry points say the same sentences (the independent review of small-4, N2)
                  "`ProjectScanning(project_path, language=..., languages=...)`", "`named_languages`",
                  'The comma-separated string (`"python, go"`, `-l python,go`, `HEADRACE_LANGUAGE=python,go`) is '
                  "taken as before"):
        assert words in entry, words
    assert "an unknown name keeps the words of `--language`" not in _changelog.text()
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    row = next(line for line in config.splitlines() if line.startswith("| `language` is not a language name"))
    assert "`a list holding` and the element as written, followed by `" + EACH_ITS_OWN.strip() + "`" in row
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    row = next(line for line in api.splitlines() if line.startswith("| `language` | str or list, optional |"))
    assert "each element of a list is one name" in row


# An unknown name is shown as given, lower-cased and without the blanks around it, at every entry point; a list
# element that holds a comma is shown as written (the second look at small-4, L2: the documents said "as written" of
# both; the lead's ruling: the documents say what the program does)
UNKNOWN_SHOWN = "as given, lower-cased and without the blanks around it (`'pyhton'`)"


@pytest.mark.parametrize("value", ["Pyhton", " PYHTON ", "go, Pyhton", ["Pyhton"], ["go", " PYHTON "]], ids=repr)
def test_an_unknown_name_is_shown_lower_cased_without_its_blanks_where_the_documents_say(tmp_path, value):
    import argparse
    from pathlib import Path
    from headrace.cli import _language_option
    from headrace.guard import Headrace
    from headrace.languages import normalize_languages
    from headrace.scanning import ProjectScanning, named_languages
    given = "'pyhton'" if isinstance(value, str) else "a list holding 'pyhton'"
    root = _project(tmp_path, None)
    entries = (normalize_languages, named_languages,
               lambda language: Headrace(str(root), language=language, baseline=False),
               lambda language: ProjectScanning(root, languages=language, gitignore=None))
    for entry in entries:
        with pytest.raises(ValueError) as raised:
            entry(value)
        assert str(raised.value) == _sentence(given)
    if isinstance(value, str):
        with pytest.raises(argparse.ArgumentTypeError) as raised:
            _language_option(value)
        assert str(raised.value) == _sentence(given)
        with pytest.raises(ValueError) as raised:
            Headrace(str(root), baseline=False).rules_for_language(value)
        assert str(raised.value) == _sentence(given, takes=f"a language name ({NAMES})")
    (tmp_path / "rules").mkdir()
    errors = [finding["message"] for finding in lint_rules(_project(tmp_path / "rules", value))
              if finding["level"] == "error"]
    assert errors == [_refused(value)]  # the rules file's: a refusal that gives the value as written (line A1)
    docs = Path(__file__).resolve().parents[1]
    unreleased = _changelog.since("internal 0.1.2")
    entry = next(line for line in unreleased.splitlines() if "an entry of its own" in line)
    assert f"`<given>` being the name {UNKNOWN_SHOWN}" in entry
    fixed = next(line for line in unreleased.splitlines() if line.startswith("- A wrong `language` key in the rules"))
    row = next(line for line in (docs / "CONFIG.md").read_text(encoding="utf-8").splitlines()
               if line.startswith("| `language` is not a language name"))
    for sentence in (fixed, row):
        assert f"`<given>` an unknown name {UNKNOWN_SHOWN}" in sentence
        assert "name as written" not in sentence


# An empty value ("", a string of blanks and commas alone, or a list of empty or blank strings) names no language:
# it is not a wrong name, and no ruling makes it
# one (the independent review of small-4, H2; the question is the lead's). The CHANGELOG says what each entry point
# does with it, as the program does it: --language refuses it in a sentence of its own, the Python API, the rules file
# and HEADRACE_LANGUAGE detect the languages, and rules_for_language, which takes one name, says the one sentence
EMPTY_LANGUAGE = f"no language named; use {NAMES}"


@pytest.mark.parametrize("value", ["", " ", ",", " , ,"], ids=repr)
def test_an_empty_language_value_is_said_where_the_changelog_says(tmp_path, value):
    import argparse
    from pathlib import Path
    from headrace.cli import _language_option
    from headrace.config import ConfigManager
    from headrace.config_infer import env_languages
    from headrace.guard import Headrace
    from headrace.languages import normalize_languages
    with pytest.raises(argparse.ArgumentTypeError) as raised:
        _language_option(value)
    assert str(raised.value) == EMPTY_LANGUAGE
    assert normalize_languages(value) == () and env_languages(value) is None
    root = _project(tmp_path, value)
    assert ConfigManager(str(root)).get_languages() == ()
    assert [finding for finding in lint_rules(root) if "language" in finding["message"]] == []
    guard = Headrace(str(root), baseline=False)
    assert Headrace(str(root), language=value, baseline=False).languages == guard.languages
    with pytest.raises(ValueError) as raised:
        guard.rules_for_language(value)
    assert str(raised.value) == _sentence(repr(value), f"a language name ({NAMES})")
    changelog = (Path(__file__).resolve().parents[1] / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = next(line for line in changelog.splitlines() if "an entry of its own" in line)
    assert entry.startswith("- A wrong `language` name is said in one sentence at every entry point")
    for words in ('An empty value (`""`, a string of blanks and commas alone, or a list of empty or blank strings) '
                  'names no language and keeps what it did: '
                  "`--language` refuses it in a sentence of its own, `no language named; use <names>` (exit code 2), "
                  "the Python API, the rules file and `HEADRACE_LANGUAGE` detect the languages, and "
                  "`Headrace.rules_for_language` says `language should be <one>, not <given>`.",):
        assert words in entry, words


# a list of empty or blank strings is an empty value too: it detects the languages where the CHANGELOG says (the second
# look at small-4, L3), while a list element of commas alone is refused (test_a_list_element_holding_a_comma_...)
@pytest.mark.parametrize("value", [[], [""], [" "], ["\t"], ["", " "]], ids=repr)
def test_a_list_of_empty_or_blank_strings_detects_the_languages(tmp_path, value):
    from headrace.config import ConfigManager
    from headrace.guard import Headrace
    from headrace.languages import normalize_languages
    from headrace.scanning import named_languages
    assert normalize_languages(value) == () and named_languages(value) == ()
    root = _project(tmp_path, value)
    assert ConfigManager(str(root)).get_languages() == ()
    assert [finding for finding in lint_rules(root) if "language" in finding["message"]] == []
    assert Headrace(str(root), language=value, baseline=False).languages == Headrace(str(root), baseline=False).languages
