"""PHP compares names and keywords in either case of their ASCII letters only (queue row PHP-LOWER; class A of the
systemic guards plan: one fact, one function).

str.lower() is not that comparison: it maps the Kelvin sign (U+212A) to k, and every non-ASCII capital to its small
letter (A with diaeresis to a with diaeresis), so a name holding such a letter was taken for another name that PHP
keeps apart (U+0130 maps to i plus a combining dot, which never equals an ASCII name, but does equal that spelling).
The one comparison is php_syntax.php_lower; the guard below holds every PHP module to it, and the cases hold the
sites outside the PHP modules (the duplicate checker, the body hash) and one site of each PHP module.
"""
import ast
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import headrace

import _changelog

PACKAGE = Path(headrace.__file__).resolve().parent
KELVIN = "\u212a"
# The PHP modules: their every comparison of a name or keyword is PHP's (the source guard)
PHP_MODULES = sorted(PACKAGE.glob("php_*.py")) + [PACKAGE / "checkers" / "dangerous_calls" / "php.py"]
_CASE_METHODS = {"lower", "upper", "casefold", "swapcase", "capitalize", "title"}
_INLINE_UNICODE_CASE = re.compile(r"\(\?[a-zA-Z]*i[a-zA-Z]*[:)]")
# The sites that read no PHP name or keyword, each with its reason (a stale entry fails)
NOT_PHP_NAMES = {
    "php_symbols.py _GENERATED_MARKER": "the prose of a comment (@generated, do not edit), matched as the generated "
                                        "markers of Rust and C# are",
    "php_syntax.py php_lower": "the one comparison itself: str.lower() only on text that is all ASCII, where it lowers "
                               "the ASCII letters alone",
}


def _defined(node) -> str:
    """The name a module-level assignment or a function definition defines ("" for any other node)"""
    if isinstance(node, ast.FunctionDef):
        return node.name
    targets = node.targets if isinstance(node, ast.Assign) else []
    return next((target.id for target in targets if isinstance(target, ast.Name)), "")


def _case_sites(path: Path) -> list:
    """The calls of a Unicode case method, and the regexes that ignore case without the ASCII flag, of one module"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    exempt = {id(inner) for node in ast.walk(tree) if f"{path.name} {_defined(node)}" in NOT_PHP_NAMES
              for inner in ast.walk(node)}
    sites = []
    for node in ast.walk(tree):
        if id(node) in exempt:
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _CASE_METHODS:
            sites.append(f"{path.name}:{node.lineno} .{node.func.attr}()")
        if isinstance(node, ast.Call) and any(isinstance(arg, ast.Attribute) and arg.attr in ("IGNORECASE", "I")
                                              for arg in ast.walk(node) if arg is not node.func):
            flags = {arg.attr for arg in ast.walk(node) if isinstance(arg, ast.Attribute)}
            if not flags & {"ASCII", "A"}:
                sites.append(f"{path.name}:{node.lineno} IGNORECASE without ASCII")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for found in _INLINE_UNICODE_CASE.finditer(node.value):
                if "a" not in found.group():
                    sites.append(f"{path.name}:{node.lineno} inline {found.group()} without a")
    return sites


def test_the_guard_reaches_the_php_modules():
    names = {path.name for path in PHP_MODULES}
    assert {"php_guards.py", "php_packages.py", "php_walk.py", "php_syntax.py", "php.py"} <= names
    assert _case_sites(PACKAGE / "languages.py"), "the guard finds a .lower() where there is one"


def test_no_php_module_compares_case_by_unicode():
    assert [site for path in PHP_MODULES for site in _case_sites(path)] == []


def test_every_exemption_names_an_assignment_that_is_there():
    for key in NOT_PHP_NAMES:
        name, target = key.split(" ")
        assert re.search(rf"^(?:{target} = |def {target}\()", (PACKAGE / name).read_text(encoding="utf-8"),
                         re.MULTILINE), key


def test_php_lower_lowers_ascii_letters_alone():
    from headrace.php_syntax import php_lower
    assert php_lower("App\\Format") == "app\\format"
    assert php_lower(f"{KELVIN}ILL") == f"{KELVIN}ill"
    assert php_lower("\u00c4PFEL") == "\u00c4pfel"
    assert php_lower("\u0130X") == "\u0130x"


# ---------- The sites, each with a true collision ----------

def test_a_function_exists_guard_of_another_name_guards_nothing():
    """php_guards and php_walk: function_exists('Kill' with the Kelvin sign) does not guard function kill"""
    from headrace.php_walk import php_symbols
    symbols = php_symbols(f"<?php\nif (!function_exists('{KELVIN}ill')) {{\n    function kill() {{}}\n}}\n")
    assert [(function.name, function.guarded) for function in symbols.functions] == [("kill", False)]
    symbols = php_symbols("<?php\nif (!function_exists('KILL')) {\n    function kill() {}\n}\n")
    assert [(function.name, function.guarded) for function in symbols.functions] == [("kill", True)]


def test_the_function_index_keeps_names_that_php_keeps_apart():
    from headrace.php_packages import _note_functions
    found = {}
    _note_functions({"top_level_functions": [f"{KELVIN}ill", "\u00c4pfel"]}, "App\\\u00c4", "a.php", found)
    assert sorted(found) == [("app\\\u00c4", "\u00c4pfel"), ("app\\\u00c4", f"{KELVIN}ill")]


def _dangerous(code: str) -> list:
    from headrace.checkers.patterns import ForbiddenPatternChecker
    return [v.message for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "php")]


def test_an_alias_of_a_global_function_is_not_another_name():
    """use function exec as skill; binds skill alone: a call of the name with the Kelvin sign is another function"""
    assert _dangerous(f"<?php\nuse function exec as skill;\ns{KELVIN}ill($x);\n") == []
    assert _dangerous("<?php\nuse function exec as skill;\nSKILL($x);\n") == ["forbidden pattern 'exec': dangerous call"]


def test_a_namespace_that_shadows_exec_does_not_shadow_another_namespace():
    code = f"<?php\nnamespace A{KELVIN};\nuse function Acme\\exec;\nnamespace Ak;\nexec($x);\n"
    assert _dangerous(code) == ["forbidden pattern 'exec': dangerous call"]


@pytest.mark.parametrize("other", [f"{KELVIN}ill", "K\u00c4se"])
def test_duplicate_keys_tell_apart_the_names_php_keeps_apart(other):
    from headrace.checkers.duplication_keys import _php_key
    ascii_twin = other.replace(KELVIN, "k").replace("\u00c4", "\u00e4")
    assert _php_key("App", other) != _php_key("App", ascii_twin)
    assert _php_key("App", "Format") == _php_key("app", "format")


def test_duplication_ignore_compares_ascii_letters_alone():
    from headrace.checkers.duplication_families import _DuplicationFamilies
    ignored = _DuplicationFamilies._php_ignored
    assert ignored(SimpleNamespace(ignore=["kill*"]), f"{KELVIN}ill_all") is False
    assert ignored(SimpleNamespace(ignore=["\u00e4*"]), "\u00c4pfel") is False
    assert ignored(SimpleNamespace(ignore=["KILL*"]), "kill_all") is True


def test_duplicate_bodies_ignore_compares_ascii_letters_alone():
    from headrace.checkers.duplication_content import _DuplicationContent
    def takes_part(pattern, name):
        checker = SimpleNamespace(content={"min_lines": 1, "min_tokens": 1, "ignore": [pattern]}, language="php")
        return _DuplicationContent._content_takes_part(checker, name, 10, 100)
    assert takes_part("kill*", f"{KELVIN}ill_all") is True
    assert takes_part("\u00e4*", "\u00c4pfel") is True
    assert takes_part("KILL*", "kill_all") is False


def test_the_body_hash_reads_a_keyword_in_ascii_case_alone():
    """content_hash: brea + the Kelvin sign is a name, not the keyword break"""
    from headrace.content_hash import normalised_tokens
    kelvin = normalised_tokens(f"<?php\nfunction f() {{ brea{KELVIN}; return 1; }}\n", "php", "f")
    upper = normalised_tokens("<?php\nfunction f() { BREAK; return 1; }\n", "php", "f")
    assert "break" in upper and "break" not in kelvin


def test_the_documents_say_the_case_of_ascii_letters():
    """CONFIG.md's two sentences on PHP names compared without regard to case say which case (class I: a document
    no wider than the program), and the CHANGELOG names the repair under Fixed"""
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    assert ("The names are compared without regard to the case of their ASCII letters, as PHP resolves function, "
            "class, and namespace names") in config
    assert "a letter outside ASCII is compared as written" in config
    assert "PHP names without regard to the case of ASCII letters" in config
    assert "PHP names without regard to case)" not in config
    fixed = _changelog.since("internal 0.1.2", "Fixed")
    entry = next(line for line in fixed.splitlines() if "PHP-LOWER" in line)
    for words in ("`str.lower()`", "`function_exists`", "duplicate detection", "in the case of their ASCII letters "
                  "alone"):
        assert words in entry, words
