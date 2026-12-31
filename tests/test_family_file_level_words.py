"""What a key family rules may not hold names as in effect (queue notes N428 and N537 of 2026-11-29 and 2026-11-30).

N537: a key whose value holds keys (a section, by the key table's kind: config_family.SECTION_KINDS) met in a family's
rules is named as a section, `the <key> section in effect is that of the shared rules` (or of the built-in defaults),
whichever message says it is not read: a shared-only section of every kind, and `r` in the rules of another family.

N428: the per-path limits are written in one of two forms, the top-level `overrides` and `size.overrides`; written in
a family's rules, either form is a refusal of the file that holds it (the designer's letter 6 (b) of 2026-12-22; the
message of ruling L3 of q41 that named the other form is gone with it): the grid of the two written forms and the
three shared states (overrides, size.overrides, none), in a family file and in a languages section.
"""
import pytest

from headrace.cli_rules import lint_rules
from headrace.config_family import SECTION_KINDS
from headrace.config_keys import FAMILY_SECTIONS, KEY_PATHS, children, family_keys, row

LONG_FUNCTION = "def f():\n" + "    x = 1\n" * 60
SHARED = "the shared rules"
BUILT_IN = "the built-in defaults"


def _project(tmp_path, shared, family=None, layers="layers: []\n"):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(layers + shared, encoding="utf-8")
    if family is not None:
        (tmp_path / ".headrace" / "rules.python.yaml").write_text(family, encoding="utf-8")
    for name, text in {"src/a.py": "x = 1\n", "tests/test_a.py": LONG_FUNCTION}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _errors(root, lead):
    return [finding["message"] for finding in lint_rules(root) if finding["level"] == "error"
            and finding["message"].startswith(lead)]


def _refused(root, file, place) -> bool:
    """Whether rules check refuses file at place: a wrong value of a key that loosens (design K1, line A1), or a key of
    the shared rules written in family rules (the designer's letter 3 (b) of 2026-12-23)"""
    return any(message.startswith("rules file cannot be loaded") and f"{file} ({place} at line " in message
               for message in _errors(root, "rules file cannot be loaded"))


def _section_keys():
    """Every key of a section kind that a family's rules (python's) may not hold: shared-only top-level sections,
    shared-only sections inside a family section, and r (read in R's rules alone)"""
    top = [key for key in children("") if key not in FAMILY_SECTIONS or key == "r"]
    inner = [f"{section}.{name}" for section in FAMILY_SECTIONS for name in children(section)
             if name not in family_keys(section)]
    return sorted(key for key in top + inner if key in KEY_PATHS and row(key).kind in SECTION_KINDS
                  and key not in ("second_opinion", "languages"))


def _written(key, value=None):
    """A family file that writes key with a value of its kind (value: as written, such as null)"""
    value = value if value is not None else ("[]" if row(key).kind == "list" else "{}")
    if "." in key:
        section, name = key.split(".", 1)
        return f"{section}:\n  {name}: {value}\n"
    return f"{key}: {value}\n"


def test_the_section_keys_include_r_and_the_shared_only_sections():
    keys = _section_keys()
    assert "r" in keys and "layers" in keys and "size.overrides" in keys, keys


@pytest.mark.parametrize("key", _section_keys())
def test_a_section_a_family_may_not_hold_is_named_as_a_section(tmp_path, key):
    """N537: every "ignored" message of a family file for a section key says which section is in effect: a null, which
    is not written, is said; anything written refuses the family file whatever it holds (the designer's letter 3 (b)
    of 2026-12-23), but r written for another family than r, which is no key of the shared rules"""
    root = _project(tmp_path / "null", "size:\n  max_file_lines: 400\n", _written(key, "null"), layers="")
    found = _errors(root, f"rules file .headrace/rules.python.yaml: {key} ")
    # the layers beside a rules file without layers: none is configured (the designer's condition on letter 6 (b))
    tail = ("no layers are configured, so the layer dependency check is off" if key == "layers"
            else f"the {key} section in effect is that of {BUILT_IN}")
    assert key == "r" or (found and all(message.endswith(f"ignored; {tail}") for message in found)), found
    root = _project(tmp_path / "written", "size:\n  max_file_lines: 400\n", _written(key), layers="")
    if key != "r":
        assert _refused(root, ".headrace/rules.python.yaml", key), lint_rules(root)
        return
    found = _errors(root, f"rules file .headrace/rules.python.yaml: {key} ")
    assert found and all(message.endswith(f"ignored; the {key} section in effect is that of {BUILT_IN}")
                         for message in found), found


def test_r_in_another_family_names_the_shared_r_section(tmp_path):
    root = _project(tmp_path, "r:\n  structure: {}\n", "r: {}\n")
    assert _errors(root, "rules file .headrace/rules.python.yaml: r ") == [
        "rules file .headrace/rules.python.yaml: r is read in the rules of the family r only, ignored; "
        f"the r section in effect is that of {SHARED}"]


SHARED_FORMS = {
    "overrides": "overrides:\n  - {pattern: 'tests/**', max_function_lines: 80}\n",
    "size.overrides": "size:\n  overrides:\n    - {pattern: 'tests/**', max_function_lines: 80}\n",
    "none": "size:\n  max_function_lines: 50\n",
}
FAMILY_FORMS = {
    "overrides": "overrides:\n  - {pattern: 'x/**', max_file_lines: 3}\n",
    "size.overrides": "size:\n  overrides:\n    - {pattern: 'x/**', max_file_lines: 3}\n",
}


def _in_a_languages_section(text):
    return "languages:\n  python:\n" + "".join(f"    {line}\n" for line in text.splitlines())


@pytest.mark.parametrize("where", ["family file", "languages section"])
@pytest.mark.parametrize("shared", sorted(SHARED_FORMS))
@pytest.mark.parametrize("written", sorted(FAMILY_FORMS))
def test_per_path_limits_in_family_rules_are_a_refusal(tmp_path, written, shared, where):
    """N428: the grid of the two written forms and the three shared states; the shared limits are in effect"""
    # per-path limits are keys of the shared rules: a refusal of the file that holds them (letter 3 (b) of 2026-12-23)
    if where == "family file":
        root = _project(tmp_path, SHARED_FORMS[shared], FAMILY_FORMS[written])
        assert _refused(root, ".headrace/rules.python.yaml", written), lint_rules(root)
    else:
        root = _project(tmp_path, SHARED_FORMS[shared] + _in_a_languages_section(FAMILY_FORMS[written]))
        assert _refused(root, ".headrace/rules.yaml", f"languages.python.{written}"), lint_rules(root)
