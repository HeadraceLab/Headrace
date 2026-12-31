"""The normaliser and hasher of duplicate function bodies (content_hash; content-level duplicates design, sections 3
and 8; tests A-1 to A-8 of section 11). Tokens per family, the identifier rule, the own name, literals, the keyword
tables, eligibility and bounds, the golden hashes, and the time bounds (four times the input in at most eight times
the time, the fastest of five runs, the baseline counted as at least 100 milliseconds). Tests A-1 to A-5 are in
tests/test_content_hash_normalise.py."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import content_hash
from headrace.content_hash import CONTENT_MAX_NESTING, MAX_CONTENT_HASHES, function_hashes, takes_no_part
from _timing import fastest_and_result as _best

from _content_hash import toks, whole, py_hashes

SRC = Path(content_hash.__file__).resolve().parents[1]


# ---------- A-6 eligibility and bounds ----------

def _go_function(name, statements):
    return f"func {name}() {{\n" + "".join(f"\tx{i} = y{i} + {i}\n" for i in range(statements)) + "}\n"


def test_the_floor_is_recorded_and_below_it_is_not():
    floor_code = "func f() {\n\ta, b = x, y\n\tg(a, b, c);\n}\n"
    assert len(toks(floor_code, "go")) == 20
    floor = whole(floor_code, "go").records
    assert floor and floor[0][2:4] == [4, 20]
    three_lines = "func f() {\n\ta, b = x, y; g(a, b, c)\n}\n"
    assert len(toks(three_lines, "go")) == 20 and whole(three_lines, "go").records == []
    nineteen = "func f() {\n\ta, b = x, y\n\tg(a, b, c)\n}\n"
    assert len(toks(nineteen, "go")) == 19 and whole(nineteen, "go").records == []


def test_records_carry_name_line_lines_tokens_hash_and_the_test_mark():
    code = _go_function("A", 4) + _go_function("B", 4)
    result = function_hashes(code, "go", [("A", 1, 6), ("B", 7, 6)], tests=frozenset({("B", 7)}))
    first, second = result.records
    assert first[:3] == ["A", 1, 6] and len(first) == 5 and len(first[4]) == 32
    assert second[:3] == ["B", 7, 6] and second[5] == "test"
    assert first[3:5] == second[3:5]
    assert result.truncated is False and result.skipped is None


def test_the_record_bound_truncates():
    count = MAX_CONTENT_HASHES + 1
    code = "".join(_go_function(f"F{i}", 4) for i in range(count))
    result = function_hashes(code, "go", [(f"F{i}", 6 * i + 1, 6) for i in range(count)])
    assert len(result.records) == MAX_CONTENT_HASHES and result.truncated is True
    assert result.records[-1][0] == f"F{MAX_CONTENT_HASHES - 1}"
    exact = function_hashes(code, "go", [(f"F{i}", 6 * i + 1, 6) for i in range(MAX_CONTENT_HASHES)])
    assert exact.truncated is False


def _nested_js(levels, filler=11):
    """levels nested arrow functions (not indented, so the size grows linearly), each with filler statements of its
    own before the next level: the review's shape, 46 KB at 100 levels"""
    lines, ranges = [], []
    for level in range(levels):
        ranges.append([f"f{level}", len(lines) + 1])
        lines.append(f"const f{level} = (a, b) => {{")
        lines.extend(f"const v{level}_{i} = a.items[{i}] + b.count * {i};" for i in range(filler))
    for level in reversed(range(levels)):
        lines.append("};")
    total = len(lines)
    return "\n".join(lines) + "\n", [(name, start, total - level - start + 1)
                                     for level, (name, start) in enumerate(ranges)]


def test_the_nesting_cap():
    assert CONTENT_MAX_NESTING == 4
    code, ranges = _nested_js(5)
    result = function_hashes(code, "javascript", ranges)
    assert [record[0] for record in result.records] == ["f0", "f1", "f2", "f3"]
    assert result.skipped == "nesting" and result.truncated is False
    assert function_hashes(*_nested_js(4)[:1], "javascript", _nested_js(4)[1]).skipped is None


def test_functions_that_end_on_their_containers_last_line_count_as_nested():
    """Each level ends on the last line of the one around it (the JS closings on one line): the depth still grows"""
    code, ranges = _nested_js(5)
    code = code.rstrip("\n").rsplit("\n", 5)[0] + "\n" + "};" * 5 + "\n"
    ranges = [(name, line, code.count("\n") - line + 1) for name, line, _ in ranges]
    assert len({line + count - 1 for _, line, count in ranges}) == 1
    result = function_hashes(code, "javascript", ranges)
    assert [record[0] for record in result.records] == ["f0", "f1", "f2", "f3"] and result.skipped == "nesting"


def test_functions_that_start_on_their_containers_first_line_count_as_nested():
    """Ranges of one first line nest by their length, the longest outermost"""
    code, ranges = _nested_js(5)
    total = code.count("\n")
    same_start = [(name, 1, total - level) for level, (name, _, _) in enumerate(ranges)]
    result = function_hashes(code, "javascript", list(reversed(same_start)))
    assert [record[0] for record in result.records] == ["f0", "f1", "f2", "f3"] and result.skipped == "nesting"


def test_the_nesting_note_names_only_functions_that_could_take_part():
    """A function nested too deep that is shorter than min_lines could not take part anyway: no note for it"""
    code, ranges = _nested_js(5)
    short = ranges[:4] + [(ranges[4][0], ranges[4][1], 2)]
    result = function_hashes(code, "javascript", short)
    assert [record[0] for record in result.records] == ["f0", "f1", "f2", "f3"] and result.skipped is None
    python = "def a():\n def b():\n  def c():\n   def d():\n    def e():\n     return 1\n    return e\n" \
             "   return d\n  return c\n return b\n"
    result = py_hashes(python)
    assert "e" not in [record[0] for record in result.records] and result.skipped is None
    assert function_hashes(code, "javascript", short[:4] + [(ranges[4][0], ranges[4][1], 6)], min_lines=8).skipped \
        is None

def test_the_token_budget(monkeypatch):
    code = "".join(_go_function(f"F{i}", 4) for i in range(5))
    ranges = [(f"F{i}", 6 * i + 1, 6) for i in range(5)]
    tokens = function_hashes(code, "go", ranges).records[0][3]
    monkeypatch.setattr(content_hash, "CONTENT_TOKEN_BUDGET", 2 * tokens + 1)
    result = function_hashes(code, "go", ranges)
    assert [record[0] for record in result.records] == ["F0", "F1"]
    assert result.skipped == "budget" and result.truncated is True


def test_takes_no_part():
    assert takes_no_part("src/a.go", True, False)
    assert takes_no_part("third_party/a.cc", False, True)
    assert takes_no_part("types/index.d.ts", False, False)
    for directory in ("benchmark", "benchmarks", "bench", "example", "examples", "fuzz", "samples"):
        assert takes_no_part(f"pkg/{directory}/main.go", False, False), directory
    # compared case-sensitively at any depth, as cpp_symbols.is_cpp_untested_path compares the same names
    assert not takes_no_part("Examples/App/main.swift", False, False)
    assert takes_no_part("docs/conf.py", False, False)
    assert not takes_no_part("src/examples.py", False, False)
    assert not takes_no_part("src/a.go", None, None)


# ---------- A-7 golden hashes ----------

GOLDEN_SOURCES = {
    "python": ('def load(path, retries=3):\n    """Load it."""\n    # a comment\n    text = """first\nsecond"""\n'
               '    data = reader.open(path, timeout=5).read()\n    return parse_list[int](data, "x") + 1\n'),
    "javascript": ('function load(path) {\n  // a comment\n  const text = `first\nsecond`;\n'
                   '  const data = reader.open(path, { timeout: 5 });\n  return useState<number>(data, "x") + 1;\n}\n'),
    "typescript": ('function load(path: string): number {\n  /* a comment */\n  const text = `first\nsecond`;\n'
                   '  const data = reader.open(path, { timeout: 5 });\n  return useState<number>(data, "x") + 1;\n}\n'),
    "go": ('func load(path string) int {\n\t// a comment\n\ttext := `first\nsecond`\n'
           '\tdata := reader.Open(path, Options{Timeout: 5})\n\treturn Parse[int](data, "x") + 1\n}\n'),
    "java": ('int load(String path) {\n    // a comment\n    String text = """\n        first\n        second""";\n'
             '    var data = reader.open(path, 5);\n    return Parser.<Integer>parse(data, "x") + new ArrayList<>(1).size();\n}\n'),
    "kotlin": ('fun load(path: String): Int {\n    // a comment\n    val text = """first\nsecond"""\n'
               '    val data = reader.open(path, timeout = 5)\n    return listOf<Int>(data, "x").size + 1\n}\n'),
    "rust": ('fn load(path: &str) -> i32 {\n    // a comment\n    let text = "first\nsecond";\n'
             '    let data = reader.open(path, 5);\n    assert_eq!(data.len(), 1);\n    parse::<i32>(data, \'x\') + 1\n}\n'),
    "php": ('<?php function load($path) {\n    // a comment\n    $text = "first\nsecond";\n'
            '    $data = $this->reader->open($path, 5);\n    return Parser::parse($data, \'x\') + 1;\n}\n'),
    "csharp": ('int Load(string path) {\n    // a comment\n    var text = @"first\nsecond";\n'
               '    var data = reader.Open(path, timeout: 5);\n    return Parse<int>(data, \'x\') + new List<int>().Count;\n}\n'),
    "swift": ('func load(path: String) -> Int {\n    // a comment\n    let text = """\n    first\n    second\n    """\n'
              '    let data = reader.open(path, timeout: 5)\n    return parse<Int>(data, "x") + 1\n}\n'),
    "cpp": ('int load(const std::string& path) {\n    // a comment\n    auto text = R"(first\nsecond)";\n'
            '    auto data = reader.open(path, 5);\n    return std::make_unique<Parser>(data, \'x\')->size() + 1;\n}\n'),
}
GOLDEN_NAMES = {"csharp": "Load"}
# The expected hash of each golden source: a change of masking or normalisation that changes one
# renews these values in the same commit
GOLDEN = {
    "cpp": "06702b9d7963127972620c98e58ebc75",
    "csharp": "873922eb0906f13dcec092a607961cd7",
    "go": "e571bcdd6d751028ad5dc4e738a79b6f",
    "java": "05718468dfb94d956a9431ec3526b82c",
    "javascript": "8916bdef9f1ea372bd50e9935b7e5d40",
    "kotlin": "7d485fbe80eda67ba093bdcb6aec42d7",
    "php": "ed461392040e20ad4684746dbf8fdbe8",
    "python": "126e0383c1160176a849973d0ca825c1",
    "rust": "de8bcdcc1eab71eee5cc97923ba45716",
    "swift": "bf1316173e69a7f2086ef25b07cc3c5e",
    "typescript": "8c93a7207b9af64311e5c22c64b51914",
}


@pytest.mark.parametrize("language", sorted(GOLDEN_SOURCES))
def test_golden_hashes(language):
    code = GOLDEN_SOURCES[language]
    if language == "python":
        result = py_hashes(code)
    else:
        result = whole(code, language, GOLDEN_NAMES.get(language, "load"))
    assert len(result.records) == 1, (language, result)
    assert result.records[0][4] == GOLDEN.get(language), (language, result.records[0])


def test_hashes_are_the_same_across_calls_and_processes():
    code = GOLDEN_SOURCES["go"]
    first, second = whole(code, "go", "load").records, whole(code, "go", "load").records
    assert first == second
    script = ("import sys; from headrace.content_hash import function_hashes; "
              "code = sys.stdin.read(); n = len(code.rstrip('\\n').split('\\n')); "
              "print(function_hashes(code, 'go', [('load', 1, n)]).records[0][4])")
    for seed in ("1", "2"):
        env = dict(os.environ, PYTHONPATH=str(SRC), PYTHONHASHSEED=seed)
        out = subprocess.run([sys.executable, "-c", script], input=code, capture_output=True, text=True, env=env,
                             timeout=60)
        assert out.stdout.strip() == first[0][4], out.stderr


# ---------- A-8 time bounds (design section 8, tests 1, 2, 4 and 5) ----------
# Every small input below takes more than the 100 ms floor of TESTING.md, so the ratio of 8 at four times the input is
# a real bound and not an absolute one of 0.8 s: work quadratic in the input (per function range, per string, per
# line of a literal, per nesting level) makes four times the input cost sixteen times as much and fails it


def _ratio(small, large, what):
    assert large < 8 * max(small, 0.1), f"{what}: {large:.3f}s for four times the input, {small:.3f}s"


def _linear(make, check, what, base):
    small_input, large_input = make(base), make(4 * base)
    small, found = _best(lambda: function_hashes(*small_input))
    check(found, base)
    large, found = _best(lambda: function_hashes(*large_input))
    check(found, 4 * base)
    _ratio(small, large, what)


@pytest.fixture
def unbounded(monkeypatch):
    """The record bound and the token budget lifted, so that an input can grow past MAX_CONTENT_HASHES functions and
    CONTENT_TOKEN_BUDGET tokens"""
    monkeypatch.setattr(content_hash, "MAX_CONTENT_HASHES", 10 ** 6)
    monkeypatch.setattr(content_hash, "CONTENT_TOKEN_BUDGET", 10 ** 9)


MEDIUM = {
    "python": ("python", "def f{i}(a, b):\n    c = a.items[{i}] + b.count * 2\n    d = call(c, key=a)\n"
                         "    if c > d:\n        return {{'k': c, 'v': [d, 1, 2]}}\n    return d\n"),
    "js": ("javascript", "function f{i}(a, b) {{\n  const c = a.items[{i}] + b.count * 2;\n  const d = call(c, {{ key: a }});\n"
                         "  if (c > d) {{\n    return `x${{c}}`;\n  }}\n  return d;\n}}\n"),
    "go": ("go", "func f{i}(a A, b B) int {{\n\tc := a.Items[{i}] + b.Count*2\n\td := call(c, Opt{{Key: a}})\n"
                 "\tif c > d {{\n\t\treturn c\n\t}}\n\treturn d\n}}\n"),
    "jvm": ("java", "int f{i}(A a, B b) {{\n    int c = a.items[{i}] + b.count * 2;\n    int d = call(c, a);\n"
                    "    if (c > d) {{\n        return new ArrayList<>(c).size();\n    }}\n    return d;\n}}\n"),
    "rust": ("rust", "fn f{i}(a: &A, b: &B) -> i32 {{\n    let c = a.items[{i}] + b.count * 2;\n    let d = call(c, a);\n"
                     "    if c > d {{\n        assert_eq!(c, d);\n    }}\n    d\n}}\n"),
    "php": ("php", "function f{i}($a, $b) {{\n    $c = $a->items[{i}] + $b->count * 2;\n    $d = call($c, $a);\n"
                   "    if ($c > $d) {{\n        return 'x';\n    }}\n    return $d;\n}}\n"),
    "csharp": ("csharp", "int F{i}(A a, B b) {{\n    var c = a.Items[{i}] + b.Count * 2;\n    var d = Call(c, key: a);\n"
                         "    if (c > d) {{\n        return new List<int>(c).Count;\n    }}\n    return d;\n}}\n"),
    "swift": ("swift", "func f{i}(a: A, b: B) -> Int {{\n    let c = a.items[{i}] + b.count * 2\n    let d = call(c, key: a)\n"
                       "    if c > d {{\n        return \"x\\(c)\".count\n    }}\n    return d\n}}\n"),
    "cpp": ("cpp", "int f{i}(const A& a, B* b) {{\n    int c = a.items[{i}] + b->count * 2;\n    int d = call(c, a);\n"
                   "    if (c > d) {{\n        return std::make_unique<C>(c)->size();\n    }}\n    return d;\n}}\n"),
}
FUNCTIONS = 9000


@pytest.mark.parametrize("family", sorted(MEDIUM))
def test_time_grows_linearly_with_the_number_of_functions(family, unbounded):
    language, template = MEDIUM[family]
    size = template.count("\n")
    prefix = "<?php\n" if language == "php" else ""

    def make(count):
        code = prefix + "".join(template.format(i=i) for i in range(count))
        start = 1 + prefix.count("\n")
        return code, language, [(f"f{i}" if family != "csharp" else f"F{i}", start + size * i, size)
                                for i in range(count)]

    def check(found, count):
        assert len(found.records) == count and found.truncated is False

    _linear(make, check, f"{family} functions", FUNCTIONS)


PYTHON_KB, STRING_EVERY = 2048, 64


def test_time_grows_linearly_with_one_large_python_function(unbounded):
    """Many distinct names, and a short string literal (kept as written) every STRING_EVERY lines"""
    def make(kb):
        lines, i, size = ["def big(a):"], 0, 12
        while size < kb * 1024:
            short = ' + "<="' if i % STRING_EVERY == 0 else ""
            lines.append(f"    name_{i} = other_{i}.attr_{i} + call_{i}(name_{i - 1 if i else 0}, key={i}){short}")
            size += len(lines[-1]) + 1
            i += 1
        code = "\n".join(lines) + "\n"
        return code, "python", [("big", 1, len(lines))]

    def check(found, kb):
        assert len(found.records) == 1

    _linear(make, check, "one Python function", PYTHON_KB)


LITERAL_LINES = 600_000


def test_time_grows_linearly_with_one_multi_line_literal():
    def make(count):
        body = "".join(f"t{i}\n" for i in range(count))
        code = "func big() string {\n\tx := 1\n\ty := 2\n\treturn `" + body + "` + fmt.Sprint(x, y, x, y, x, y)\n}\n"
        return code, "go", [("big", 1, code.count("\n"))]

    def check(found, count):
        assert len(found.records) == 1 and found.records[0][3] >= 20

    _linear(make, check, "one multi-line literal", LITERAL_LINES)


TAIL_LINES, TAIL_KB = 60000, 8


def test_time_grows_linearly_with_a_long_blank_tail():
    """The token pass skips each run of blanks in one step; a range that ends in a long masked comment (blanks to
    its end) stays linear too. The body and the comment both grow four times"""
    def make(scale):
        body = "".join(f"\tx{i} := y{i} + {i}\n" for i in range(TAIL_LINES * scale))
        code = "func big() int {\n" + body + "\treturn x0\n} // " + "c" * (TAIL_KB * 1024 * scale) + "\n"
        return code, "go", [("big", 1, code.count("\n"))]

    def check(found, scale):
        assert len(found.records) == 1

    _linear(make, check, "a long blank tail", 1)


NESTED_JS_LEVELS = 700


def test_time_stays_linear_for_deeply_nested_arrow_functions(unbounded):
    small_input, large_input = _nested_js(NESTED_JS_LEVELS), _nested_js(4 * NESTED_JS_LEVELS)
    small, found = _best(lambda: function_hashes(small_input[0], "javascript", small_input[1]))
    assert len(found.records) == 4 and found.skipped == "nesting"
    large, found = _best(lambda: function_hashes(large_input[0], "javascript", large_input[1]))
    assert len(found.records) == 4
    _ratio(small, large, "nested arrow functions")


def _nested_python(levels, filler=4):
    """levels nested functions, indented by one space a level, with long statements so that the indentation (which
    grows with the square of the depth) stays a small part of the size"""
    statement = " + ".join(f"a.items[{i}] * b.count_{i}" for i in range(8))
    lines = []
    for level in range(levels):
        lines.append(" " * level + f"def f{level}(a, b):")
        lines.extend(" " * level + f" v{level}_{i} = {statement}" for i in range(filler))
    for level in reversed(range(levels)):
        lines.append(" " * level + f" return f{level}")
    total = len(lines)
    ranges = [(f"f{level}", (filler + 1) * level + 1, total - level - (filler + 1) * level) for level in range(levels)]
    return "\n".join(lines) + "\n", "python", ranges


NESTED_PYTHON_LEVELS, NESTED_PYTHON_FILLER = 25, 60


def test_time_stays_linear_for_deeply_nested_python_functions(unbounded):
    small_input = _nested_python(NESTED_PYTHON_LEVELS, NESTED_PYTHON_FILLER)
    large_input = _nested_python(4 * NESTED_PYTHON_LEVELS, NESTED_PYTHON_FILLER)
    small, found = _best(lambda: function_hashes(*small_input))
    assert len(found.records) == 4
    large, found = _best(lambda: function_hashes(*large_input))
    assert len(found.records) == 4
    _ratio(small, large, "nested Python functions")
