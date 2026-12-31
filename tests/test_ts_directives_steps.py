"""The group rule of C#'s second parse in steps linear in the groups (design K8, line L3 step 3; row C11-1).

ts_directives decides whether a record of the second parse (the copy with the directive lines blanked) is used: every
conditional group with a directive line inside the record's lines lies wholly inside them, and each branch of it is
balanced in braces. The rule scanned the text of every branch for its braces, and a nested group's branch holds the
inner groups' branches (the sum of the spans grows with the square of the depth); then it compared every record with
every group. After: the depth of the braces is summed once (prefix sums) and each branch asks the least depth over its
braces (a range minimum), and the groups are indexed by their directive lines.

The work is the Python lines the rule runs in ts_directives (tests/_steps.py lines_run: no clock), at n and 2n
groups: linear work grows two times, quadratic four; each test allows three. When the helper
tests/_timing.assert_linear (design K7, line L0) is on main, these counts move onto it. The answers are held at both
sizes here, and against the rule as it was written (a copy below) on many small files: the rule's results do not move
(tests/test_ts_directives.py, unchanged, holds its cases).
"""
import random
import re

import pytest

from _steps import lines_run
from headrace import ts_directives
from headrace.source_masking import line_at, newline_offsets
from headrace.ts_languages import TSFileResult

SMALL = 60


class _Fake:
    """A parser stand-in whose parse of the copy gives the records it was made with"""

    def __init__(self, records):
        self.records = records

    def parse_file(self, path, content, **_):
        return TSFileResult(path=path, language="c_sharp", functions=[dict(r) for r in self.records])


def _record(name, line, length):
    return {"name": name, "type": "function", "line": line, "end_line": line + length - 1, "length": length}


def _kept(content, records):
    """The keys of the records the group rule keeps, and the lines it ran in ts_directives"""
    first = TSFileResult(path="a.cs", language="c_sharp", functions=[])
    missing = {(r["name"], r["line"]) for r in records}
    kept = []

    def run():
        kept.extend(ts_directives.directive_details(_Fake(records), "a.cs", content, first, missing))
    steps = lines_run(run, ts_directives)
    return set(kept), steps


def _nested(n):
    """One method holding n nested groups, each branch with a brace pair around the inner groups: all balanced, so
    every branch is read to its end"""
    head = "class A\n{\n    void G() {\n        x();\n"
    opening = "".join(f"#if X{i}\n        if (a) {{\n" for i in range(n))
    closing = "        }\n#endif\n" * n
    code = head + opening + closing + "    }\n}\n"
    lines = code.count("\n")
    return code, [_record("G", 3, lines - 3)]


def _sequential(n):
    """n methods, each holding one group; the group of every third method opens a brace its branch does not close
    (that method's record is refused)"""
    parts, records, line = ["class A\n{\n"], [], 3
    for i in range(n):
        inner = "        if (a) {\n" if i % 3 == 2 else "        y();\n"
        parts.append(f"    void G{i}() {{\n        x();\n#if X\n{inner}#endif\n    }}\n")
        records.append(_record(f"G{i}", line, 6))
        line += 6
    parts.append("}\n")
    return "".join(parts), records


@pytest.mark.parametrize("make, refused", [
    (_nested, lambda n: set()),
    (_sequential, lambda n: {(f"G{i}", 3 + 6 * i) for i in range(n) if i % 3 == 2}),
], ids=["nested", "sequential"])
def test_the_group_rule_runs_in_steps_linear_in_the_groups(make, refused):
    """C11-1: at n and 2n groups the rule's steps grow two times, not four; its answers are the same at both sizes.
    Mutant: each branch's braces scanned from its start (the rule before), or every record compared with every group"""
    counts = []
    for n in (SMALL, 2 * SMALL):
        code, records = make(n)
        kept, steps = _kept(code, records)
        assert kept == {(r["name"], r["line"]) for r in records} - refused(n), n
        counts.append(steps)
    small, large = counts
    assert small > 0 and large <= 3 * small, (small, large)


# ---------- the rule as it was written before (C11-1), the one the results are held to ----------

def _old_balanced(masked, offsets):
    for start, end in zip(offsets, offsets[1:]):
        depth = 0
        for brace in re.finditer("[{}]", masked[masked.find("\n", start) + 1:end]):
            depth += 1 if brace.group() == "{" else -1
            if depth < 0:
                return False
        if depth:
            return False
    return True


def _old_groups(content, masked, spans):
    open_groups, groups, breaks = [], [], newline_offsets(masked)
    for start, end in spans:
        name = re.compile(r"\s*#\s*(\w*)").match(content, start, end)
        kind = name.group(1) if name else ""
        if kind == "if":
            open_groups.append([start])
        elif kind in ("elif", "else", "endif"):
            if not open_groups:
                groups.append(((-float("inf"), line_at(breaks, start)), False))
            elif kind == "endif":
                offsets = open_groups.pop() + [start]
                groups.append((tuple(line_at(breaks, o) for o in offsets), _old_balanced(masked, offsets)))
            else:
                open_groups[-1].append(start)
    for offsets in open_groups:
        groups.append((tuple(line_at(breaks, o) for o in offsets) + (float("inf"),), False))
    return groups


def _old_consistent(first, last, groups):
    for lines, balanced in groups:
        if any(first <= line <= last for line in lines) and not (balanced and first <= lines[0] and lines[-1] <= last):
            return False
    return True


_PIECES = ["#if A", "#elif B", "#else", "#endif", "  #  if C", "{", "}", "} else {", "x();", "if (a) {", "// #if D",
           '"#endif"', "void F() {", ""]
_BREAKS = ["\n"] * 8 + ["\r\n", "\r"]


@pytest.mark.parametrize("seed", range(40))
def test_the_rule_keeps_the_records_it_kept(seed):
    """On small files of directives, braces and line breaks of every kind (a lone carriage return included), with a
    record for every pair of lines, the rule keeps the records the rule as written before kept (a pin: green before and
    after)"""
    chance = random.Random(seed)
    for _ in range(10):
        pieces = [chance.choice(_PIECES) for _ in range(chance.randint(1, 14))]
        code = "".join(piece + chance.choice(_BREAKS) for piece in pieces)
        masked, spans = ts_directives._directives(code)
        if not spans:
            continue
        total = len(pieces) + 2  # each piece ends in one line break: the file has at most len(pieces) + 1 lines
        records = [_record(f"R{a}x{b}", a, b - a + 1) for a in range(1, total) for b in range(a, total)]
        groups = _old_groups(code, masked, spans)
        expected = {(r["name"], r["line"]) for r in records
                    if _old_consistent(r["line"], r["line"] + r["length"] - 1, groups)}
        kept, _ = _kept(code, records)
        assert kept == expected, (code, sorted(kept ^ expected)[:5])


# ---------- the class report's road: the records of C#'s second parse for methods per class ----------

class _ClassFake:
    """A parser stand-in whose parse of the copy gives the class records it was made with, and no error"""

    def __init__(self, records):
        self.records = records

    def parse_file(self, path, content, **_):
        from types import SimpleNamespace
        return SimpleNamespace(class_records=[dict(r) for r in self.records], has_error=False)


def _class(name, line, end):
    return {"keyword": "class", "name": name, "line": line, "end_line": end, "incomplete": False}


def _second_kept(content, records):
    """The keys of the second parse's class records ts_class_report takes (none given by the first parse, so each
    record the group rule keeps is added), and the lines the group rule ran in ts_directives"""
    from headrace import ts_class_report
    kept = []

    def run():
        chosen, _ = ts_class_report._second_parse(_ClassFake(records), "a.cs", content, [], True)
        kept.extend((r["name"], r["line"]) for r in chosen)
    steps = lines_run(run, ts_directives)
    return set(kept), steps


def _classes(n):
    """n classes, each holding one group; the group of every third class opens a brace its branch does not close"""
    parts, records, line = [], [], 1
    for i in range(n):
        inner = "    if (a) {\n" if i % 3 == 2 else "    int y;\n"
        parts.append(f"class C{i}\n{{\n#if X\n{inner}#endif\n}}\n")
        records.append(_class(f"C{i}", line, line + 5))
        line += 6
    return "".join(parts), records


def test_the_class_report_asks_the_group_rule_in_steps_linear_in_the_groups():
    """The class records of the second parse are judged by the same rule, asked once for the file: at n and 2n
    classes with a group each the rule's steps grow two times, not four, and the answers are the same at both sizes.
    Mutant: the rule asked record by record (each call reads every group)"""
    counts = []
    for n in (SMALL, 2 * SMALL):
        code, records = _classes(n)
        kept, steps = _second_kept(code, records)
        assert kept == {(r["name"], r["line"]) for i, r in enumerate(records) if i % 3 != 2}, n
        counts.append(steps)
    small, large = counts
    assert small > 0 and large <= 3 * small, (small, large)


@pytest.mark.parametrize("seed", range(20))
def test_the_class_report_keeps_the_records_it_kept(seed):
    """On small files of directives and braces, with a class record for every pair of lines, the class report takes
    the records the rule as written before took (a pin)"""
    chance = random.Random(1000 + seed)
    for _ in range(10):
        pieces = [chance.choice(_PIECES) for _ in range(chance.randint(1, 14))]
        code = "".join(piece + chance.choice(_BREAKS) for piece in pieces)
        masked, spans = ts_directives._directives(code)
        if not spans:
            continue
        total = len(pieces) + 2  # each piece ends in one line break: the file has at most len(pieces) + 1 lines
        records = [_class(f"R{a}x{b}", a, b) for a in range(1, total) for b in range(a, total)]
        groups = _old_groups(code, masked, spans)
        expected = {(r["name"], r["line"]) for r in records if _old_consistent(r["line"], r["end_line"], groups)}
        kept, _ = _second_kept(code, records)
        assert kept == expected, (code, sorted(kept ^ expected)[:5])
