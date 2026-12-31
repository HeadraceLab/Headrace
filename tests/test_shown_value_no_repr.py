"""Class E (text for a person escaped twice), the lead's ruling of 2026-12-01 18:25: a value taken from the
environment, the command line or the rules file is quoted in a message by visible.shown_value, as written; Python's
repr (`!r`, `repr(...)`) doubled every backslash of a Windows path and swapped the quotes of a value with an
apostrophe. Control characters stay the business of the one escape (visible, through the log or the printer).

The guard scans src/headrace for every `!r` conversion and `repr(...)` call. A site passes when it lies in a `raise`
statement (a message for a programmer of the API), in a `__repr__`, or in ALLOWED by its file and function, each
with its reason. An allowed site that is no longer in the source fails too (a stale allow-list)."""
import ast
import re
import string
from pathlib import Path

from headrace import visible

PACKAGE = Path(visible.__file__).parent

# (file, function): the reason a repr is the right form there
ALLOWED = {
    ("visible.py", "shown_value"): "a value that is not a string (a number, true, null of YAML) shown as a literal",
    ("core_second_opinion_answer.py", "_breach"): "a value of the provider's JSON answer, shown as a literal",
    ("core_second_opinion_answer.py", "read"): "a key of the provider's JSON answer, shown as a literal",
    ("json_schema_subset.py", "_errors"): "a JSON value of a schema, shown as a literal",
    ("json_schema_subset.py", "_check_node"): "a node of a schema (a programmer's error), shown as a literal",
    ("config_schema.py", "_description"): "a key's default, shown as a literal in the generated documentation",
    ("tools/base.py", "_check"): "the choices of a tool's schema, JSON literals",
    ("parse_isolation.py", "trial_parse"): "an argument of a child process, not text for a person",
    ("parse_isolation.py", "python_child_check"): "Python source run by a child process",
    ("plain_symbols.py", "plain_table"): "Python source of a hook script",
}


def _repr_nodes(tree):
    """The nodes of tree that write a value through repr: an `!r` conversion of an f-string, a `repr(...)` call, a
    string constant with an `!r` field (a template formatted here or later by name: `WRONG_ITEM.format(...)`), and a
    `%` formatting whose left string holds `%r` or `%(name)r`"""
    for node in ast.walk(tree):
        if isinstance(node, ast.FormattedValue) and node.conversion == ord("r"):
            yield node
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "repr":
            yield node
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and _has_r_field(node.value):
            yield node
        elif (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant)
              and isinstance(node.left.value, str) and PERCENT_R.search(node.left.value)):
            yield node


PERCENT_R = re.compile(r"(?<!%)(?:%%)*%(?:\([^)]*\))?[-#0 +]*(?:\*|\d+)?(?:\.(?:\*|\d+))?r")


def _has_r_field(text: str) -> bool:
    """Whether text, read as a str.format template, has a field converted with !r (a text that is no template:
    False)"""
    try:
        return any(conversion == "r" for _literal, field, _spec, conversion in string.Formatter().parse(text)
                   if field is not None)
    except ValueError:
        return False


def _sites_in(source: str, name: str):
    """(name, function, line) of each repr node of source that is neither in a raise nor in a __repr__, nor a
    docstring"""
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    docstrings = {id(body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                  for body in [node.body] if body and isinstance(body[0], ast.Expr)
                  and isinstance(body[0].value, ast.Constant)}

    def enclosing(node):
        function, raised = "<module>", False
        while node in parents:
            node = parents[node]
            raised = raised or isinstance(node, ast.Raise)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and function == "<module>":
                function = node.name
        return function, raised

    found = []
    for node in _repr_nodes(tree):
        if id(node) in docstrings:
            continue
        function, raised = enclosing(node)
        if not raised and function != "__repr__":
            found.append((name, function, node.lineno))
    return found


def _sites():
    """(file, function, line) of each repr site of the package"""
    return [site for path in sorted(PACKAGE.rglob("*.py"))
            for site in _sites_in(path.read_text(encoding="utf-8"), path.relative_to(PACKAGE).as_posix())]


def test_the_scan_sees_every_shape_of_repr():
    """L1 of the review: a template constant formatted later by name and a %r formatting are repr too"""
    source = (
        'WRONG = "{env} names {item!r}, which is not"\n'
        'def warn(env, item):\n'
        '    return WRONG.format(env=env, item=item)\n'
        'def percent(raw):\n'
        '    return "a value: %r" % (raw,)\n'
        'def named(raw):\n'
        '    return "a value: %(raw)r" % {"raw": raw}\n'
        'def plain(raw):\n'
        '    """a docstring that shows {x!r} and %r"""\n'
        '    return "100%% sure: %s, {{x!r}}" % (raw,)\n')
    assert [site[1:] for site in _sites_in(source, "sample.py")] == [("<module>", 1), ("percent", 5), ("named", 7)]


def test_no_value_reaches_a_person_through_repr():
    assert sorted({site for site in _sites() if site[:2] not in ALLOWED}) == []


def test_every_allowed_site_is_still_there():
    assert sorted(set(ALLOWED) - {site[:2] for site in _sites()}) == []


def test_a_value_is_shown_as_written():
    assert visible.shown_value("C:\\other") == "'C:\\other'"
    assert visible.shown_value("it's") == "'it's'"
    assert visible.shown_value(5) == "5" and visible.shown_value(None) == "None"


def test_a_message_of_the_environment_shows_the_value_as_written(monkeypatch, capsys):
    from headrace import ts_worker_io
    monkeypatch.setenv("HEADRACE_SMALL2_PROBE", "C:\\two")
    assert ts_worker_io.positive_setting("HEADRACE_SMALL2_PROBE", 3.0) == 3.0
    err = capsys.readouterr().err
    assert "using the default 3: 'C:\\two'" in err and "'C:\\\\two'" not in err, err


def test_an_unknown_language_name_reads_as_written_escaped_once_cut_once():
    """the lead's ruling of 21:05: languages._shown goes through shown_value and visible, the one escape; the cut to
    SHOWN_NAME_CHARS characters stays a length rule of its own"""
    import pytest
    from headrace.languages import SHOWN_NAME_CHARS, normalize_languages
    name = "py\\thon\x1b" + "x" * 50
    with pytest.raises(ValueError) as raised:
        normalize_languages(name)
    cut = name[:SHOWN_NAME_CHARS] + "..."
    assert str(raised.value).endswith(", not " + visible.visible("'" + cut + "'"))
    assert "'py\\\\thon\\x1b" in str(raised.value) and "\x1b" not in str(raised.value)
    with pytest.raises(ValueError) as plain:
        normalize_languages("it's\\here")
    assert str(plain.value).endswith(", not 'it's\\here'")
