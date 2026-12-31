"""The Go symbol recognizer (headrace.go_symbols).

One regex recognizer serves both the scan index (scanner.parse_go_source) and the single-file checks (naming and the
checks built on it), with or without tree-sitter. Everything is matched on the masked source (comments and the
contents of string literals blanked), so look-alike text in comments, strings and raw strings is never a symbol.
"""
import random
import re

import pytest

from headrace import scanner
from headrace.scan_entries import go as scan_entries_go
from headrace.go_symbols import go_constants, go_functions, go_imports, go_types
from _timing import fastest as _fastest


# ---------- go_functions ----------

FUNCTIONS = '''package server

// func Commented(x int) {}
var s = "func InString(x int) {}"
var r = `func InRaw(x int) {}
func AlsoRaw() {}`

func Exported() {}

func unexported(a int) string { return "" }

func (s *Server) Serve(w http.ResponseWriter) error {
	go func() {
		done <- true
	}()
	handler := func(x int) int { return x }
	return call(func(T) U { return nil })
}

func (p *Pair[T]) Get() T { var z T; return z }

func (Value) String() string { return "" }

func Map[K comparable, V any](m map[K]V) []V { return nil }
'''


def test_functions_have_names_lines_and_receivers():
    found = go_functions(FUNCTIONS)
    assert [(f.name, f.line, f.receiver) for f in found] == [
        ("Exported", 8, None),
        ("unexported", 10, None),
        ("Serve", 12, "Server"),
        ("Get", 20, "Pair"),
        ("String", 22, "Value"),
        ("Map", 24, None),
    ]


def test_function_is_a_named_tuple():
    found = go_functions("func (s *Server) Serve() {}\n")[0]
    assert found == ("Serve", 1, "Server")
    assert (found.name, found.line, found.receiver) == ("Serve", 1, "Server")


@pytest.mark.parametrize("receiver, expected", [
    ("(s *Server)", "Server"),
    ("(s Server)", "Server"),
    ("(*Server)", "Server"),
    ("(Server)", "Server"),
    ("(p *Pair[T])", "Pair"),
    ("(m Map[K, V])", "Map"),
    ("( s  *  Server )", "Server"),
])
def test_receiver_type_name_drops_pointer_parameter_name_and_type_parameters(receiver, expected):
    assert go_functions(f"func {receiver} Method() {{}}\n") == [("Method", 1, expected)]


@pytest.mark.parametrize("code", [
    "var f = func(x int) int { return x }\n",
    "func init() { go func() {}() }\n",
    "type H func(T) U\n",
    "// func Hidden() {}\n",
    "/* func Hidden() {} */\n",
    'var s = "func Hidden() {}"\n',
    "var s = `\nfunc Hidden() {}\n`\n",
])
def test_literals_comments_and_strings_have_no_function_names(code):
    names = [f.name for f in go_functions(code)]
    assert "Hidden" not in names
    assert names in ([], ["init"])


# ---------- go_types ----------

TYPES = '''package store

type User struct {
	Name string
}

type Store interface {
	Get(id ID) User
}

type ID string

type Alias = int

type (
	A struct{}
	B interface{}
	C int
	D = map[string]int
)

type Pair[T any] struct {
	left, right T
}

// type Commented struct{}
var s = "type InString struct{}"
'''


def test_types_have_names_lines_and_kinds():
    assert [(t.name, t.line, t.kind) for t in go_types(TYPES)] == [
        ("User", 3, "struct"),
        ("Store", 7, "interface"),
        ("ID", 11, "other"),
        ("Alias", 13, "other"),
        ("A", 16, "struct"),
        ("B", 17, "interface"),
        ("C", 18, "other"),
        ("D", 19, "other"),
        ("Pair", 22, "struct"),
    ]


def test_scan_classes_are_still_only_structs_and_interfaces():
    assert scanner.parse_go_source(TYPES)[1] == ["User", "Store", "A", "B", "Pair"]


def test_struct_fields_and_interface_methods_are_not_types():
    code = "type (\n\tT struct {\n\t\tField int\n\t\tOther string\n\t}\n\tI interface {\n\t\tM() error\n\t}\n)\n"
    assert [t.name for t in go_types(code)] == ["T", "I"]


# ---------- go_constants ----------

CONSTANTS = '''package limits

const MaxRetries = 3

const (
	_ = iota
	KB Size = 1 << (10 * iota)
	MB
	GB
)

const a, b = 1, 2

const (
	Mode = Dir |
		Symlink
)

func f() {
	const local = 1
	const (
		inner = 2
	)
}

// const Commented = 1
var s = `
const InRaw = 1
`
'''


def test_package_level_constants_have_names_and_lines():
    assert go_constants(CONSTANTS) == [
        ("MaxRetries", 3),
        ("KB", 7),
        ("MB", 8),
        ("GB", 9),
        ("a", 12),
        ("b", 12),
        ("Mode", 15),
    ]


def test_constants_skip_the_blank_identifier_and_indented_declarations():
    names = [name for name, _ in go_constants(CONSTANTS)]
    assert "_" not in names
    assert "local" not in names and "inner" not in names
    assert "Symlink" not in names  # a continuation line of the value is not a new constant


def test_one_line_constant_group():
    assert go_constants("const (X = 1)\n") == [("X", 1)]


# ---------- go_imports ----------

IMPORTS = '''package m

import "fmt"
import alias "github.com/pkg/errors"
import _ "embed"
import (
	"os" // (see docs)
	log "log"
	. "math"
	_ `net/http/pprof`
)
'''


def test_imports_have_paths_lines_and_aliases():
    assert go_imports(IMPORTS) == [
        ("fmt", 3, None),
        ("github.com/pkg/errors", 4, "alias"),
        ("embed", 5, "_"),
        ("os", 7, None),
        ("log", 8, "log"),
        ("math", 9, "."),
        ("net/http/pprof", 10, "_"),
    ]


def test_import_order_matches_the_scan():
    assert [imp.path for imp in go_imports(IMPORTS)] == scanner.parse_go_source(IMPORTS)[2]


def test_import_is_a_named_tuple():
    found = go_imports('import e "os/exec"\n')[0]
    assert (found.path, found.line, found.alias) == ("os/exec", 1, "e")


# ---------- parse_go_source keeps its output ----------

def _old_parse_go_source(code):
    """parse_go_source as it was before go_symbols shared its regexes (verbatim apart from the names of the scanner
    helpers it calls), with the two later rules for types: a type parameter list starts with a name followed by
    whitespace or a comma (type rows []struct{} is no struct type), and only a type keyword at the start of a line
    declares a package-level type"""
    word = scanner._word
    go_func = re.compile(word("func") + r"\s+(?:\([^)]{0,300}\)\s*)?([A-Za-z_]\w*)\s*(?:\[[^\]]{0,300}\]\s*)?\(")
    params = r"\s*\[\s*[A-Za-z_]\w*[\s,][^\]]{0,300}\]\s*"
    go_type = re.compile(r"(?m)^" + word("type") + r"\s+([A-Za-z_]\w*)(?:" + params + r"|\s+)(?:struct|interface)\b")
    go_type_group = re.compile(word("type") + r"\s*\(")
    go_group_spec = re.compile(r"^\s*([A-Za-z_]\w*)(?:" + params + r"|\s+)(?:struct|interface)\b", re.MULTILINE)
    go_import = re.compile(word("import") + r"\s+(?:[\w.]+\s+)?(\"[^\"\n]*\"|`[^`]*`)")
    go_import_group = re.compile(word("import") + r"\s*\(")
    go_group_import = re.compile(r"(?:^|(?<=[(;]))[ \t]*(?:[\w.]+\s+)?(\"[^\"\n]*\"|`[^`]*`)", re.MULTILINE)
    masked = scanner.mask_source(code, "go")
    functions = [m.group(1) for m in go_func.finditer(masked)]
    classes = [(m.start(), m.group(1)) for m in go_type.finditer(masked)]
    covered = 0
    for group in go_type_group.finditer(masked):
        start = group.end() - 1
        if start < covered:
            continue
        end = scanner._matching(masked, start, "(", ")")
        covered = end
        if end >= len(masked):
            continue
        body = scanner._blank_nested(scanner._blank_nested(masked[start + 1:end], "{", "}"), "(", ")")
        if group.start() > 0 and masked[group.start() - 1] != "\n":
            continue
        classes += [(start + 1 + m.start(), m.group(1)) for m in go_group_spec.finditer(body)]
    imports = [(m.start(1), code[m.start(1) + 1:m.end(1) - 1]) for m in go_import.finditer(masked)]
    closers = scanner._Positions(masked, ")")
    covered = 0
    for group in go_import_group.finditer(masked):
        start = group.end()
        if start < covered:
            continue
        end = closers.next(start)
        if end == -1:
            break
        covered = end
        for m in go_group_import.finditer(masked, start, end):
            imports.append((m.start(1), code[m.start(1) + 1:m.end(1) - 1]))
    return functions, scanner._ordered(classes), scanner._ordered(imports)


SAMPLES = [FUNCTIONS, TYPES, CONSTANTS, IMPORTS,
           "package p\ntype (\n\tH\n\tstruct{}\n\tM[T\n any]\nstruct\n)\ntype X [5]struct{}\n",
           "type ( A struct{}; B interface{} )\nimport ( \"a\"; \"b\" )\n",
           "type (\nA struct{}\n", "import (\n\"a\"\n", "func (", "type a[", "import alias"]
PIECES = ["func ", "func (s *S) ", "M", "[T any]", "(", ")", "{", "}", "type ", "type (", "struct", "interface",
          "import ", "import (", '"p/q"', "`r`", "x ", "_ ", ". ", "\n", "\t", " ", "// c\n", "/* c */", '"s"', ";",
          "const ", "const (", "A", "b", "=", "iota", "[", "]"]


def _random_sources(count, seed):
    rng = random.Random(seed)
    for _ in range(count):
        yield "".join(rng.choice(PIECES) for _ in range(rng.randint(0, 40)))


@pytest.mark.parametrize("seed", range(3))
def test_parse_go_source_output_is_unchanged(seed):
    for code in SAMPLES + list(_random_sources(1500, seed)):
        assert scanner.parse_go_source(code) == _old_parse_go_source(code), repr(code)


def test_scanner_group_specs_skip_lines_that_declare_no_struct_or_interface():
    """The scanner's helper that a type ( ... ) group is scanned with: a line declaring neither a struct nor an
    interface yields nothing"""
    assert [m.group(1) for m in scanner._go_group_specs("A struct{}\nB int\nC interface{}\n")] == ["A", "C"]


@pytest.mark.parametrize("body", [
    "A struct{}\nB int\nC interface{}\n",
    "\n\n\tUser struct {\n\t}\n\n\n\tStore interface {\n\t}\n\tID int\n",
    "A struct{}; B interface{}",
    "\n   \n\t\n",
    "",
    "\tPair[T any] struct {\n\t}\n\tM[K comparable, V any] interface{}\n",
    "   X struct{}\n\n\n\n   Y interface{}\n   Z struct{}",
    "A\nstruct{}\nB interface{}",
])
def test_scanner_group_specs_give_the_matches_of_the_regex(body):
    """_go_group_specs tries fewer start positions than finditer, with the same matches (positions and names)"""
    expected = [(m.start(), m.end(), m.group(1)) for m in scanner._GO_GROUP_SPEC.finditer(body)]
    assert [(m.start(), m.end(), m.group(1)) for m in scanner._go_group_specs(body)] == expected


def test_group_specs_without_spaces_around_the_equals_sign_are_types():
    found = go_types("type (\n\tD=map[string]int\n\tE=int\n\tF struct{}\n)\n")
    assert [(t.name, t.line, t.kind) for t in found] == [("D", 2, "other"), ("E", 3, "other"), ("F", 4, "struct")]


def test_a_keyword_at_the_start_of_a_group_line_is_not_a_type():
    """Lines of a type group that start with a keyword (invalid Go, or a line of a value the masking left) name no
    type"""
    assert go_types("type (\n\tmap[string]int\n\tchan int\n\tfunc()\n)\n") == []


def test_constant_group_values_that_span_lines_inside_brackets_are_not_constants():
    """A value's continuation lines inside ( ... ) or { ... } may sit at the group's own indentation; the nested
    brackets are blanked before the specs are read"""
    code = "const (\n\tA = 1\n\tB = len(\n\tx,\n\t)\n\tC = T{\n\ty: 1,\n\t}.y\n\tD = 2\n)\n"
    assert go_constants(code) == [("A", 2), ("B", 3), ("C", 6), ("D", 9)]


def test_types_share_the_scan_group_spec_scan(monkeypatch):
    """go_types takes its struct and interface declarations from the scanner's own helpers: with the group scan
    replaced by plain finditer (as test_review9_misc_multistart does for parse_go_source) the result is the same"""
    code = "package p\n\ntype (\n\tUser struct {\n\t}\n\n\n\tStore interface {\n\t}\n\tID int\n)\n\ntype Z struct{}\n"
    current = go_types(code)
    old_spec = re.compile(r"^\s*([A-Za-z_]\w*)(?:\s*\[[^\]]{0,300}\]\s*|\s+)(?:struct|interface)\b", re.MULTILINE)
    monkeypatch.setattr(scan_entries_go, "_go_group_specs", old_spec.finditer)
    assert current == go_types(code)
    assert [(t.name, t.kind) for t in current] == [("User", "struct"), ("Store", "interface"), ("ID", "other"),
                                                   ("Z", "struct")]


# ---------- time stays linear on large inputs ----------


# A timing below this is scheduling noise rather than a measure of the recognizer, so it serves as no baseline
RATIO_FLOOR = 0.1
# Four times the input: a linear recognizer takes about four times as long, a quadratic one sixteen times; two
# full suites running at once once stretched a 1 MB run to 6.5 times a 256K run, so the bound leaves room for load
RATIO_BOUND = 8
SIZES = (1 << 16, 1 << 18, 1 << 20)


def _repeat(unit, size, head="", tail=""):
    return head + unit * max(1, (size - len(head) - len(tail)) // len(unit)) + tail


LARGE = {
    "functions": lambda n: _repeat("func (s *S) M() {}\n", n),
    "open-receivers": lambda n: _repeat("func (", n),
    "types": lambda n: _repeat("type T int\n", n),
    "type-group": lambda n: _repeat("\tA int\n", n, "type (\n", ")"),
    "type-group-blank-lines": lambda n: _repeat("\n", n, "type (", ")"),
    "open-type-params": lambda n: _repeat("type a[", n),
    "constants": lambda n: _repeat("const A = 1\n", n),
    "constant-group": lambda n: _repeat("\tA = iota\n", n, "const (\n", ")"),
    "constant-group-one-line": lambda n: _repeat(" a,", n, "const (", ")"),
    "unclosed-constant-groups": lambda n: _repeat("const (\n", n),
    "imports": lambda n: _repeat('\t"a/b"\n', n, "import (\n", ")"),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
@pytest.mark.parametrize("func", [go_functions, go_types, go_constants, go_imports],
                         ids=["functions", "types", "constants", "imports"])
def test_recognizers_are_linear(kind, func):
    """Four times the input takes at most RATIO_BOUND times as long. The ratio is taken from the first of 64K, 256K
    and 1 MB whose fastest time reaches RATIO_FLOOR against the next size, and 256K is compared with 1 MB on the same
    terms in every case, the baseline counted as at least RATIO_FLOOR (AZL-41: in place of an absolute bound, which a matrix lane's load comes within a factor of three of)"""
    make = LARGE[kind]
    timings = {}
    previous = SIZES[0]
    for size in SIZES:
        timings[size] = _fastest(func, make(size))
        if len(timings) > 1 and timings[previous] >= RATIO_FLOOR:
            assert timings[size] < timings[previous] * RATIO_BOUND, (
                f"{kind}: {previous >> 10}K took {timings[previous]:.4f}s, {size >> 10}K took {timings[size]:.4f}s")
            break
        previous = size
    if (1 << 20) not in timings:
        timings[1 << 20] = _fastest(func, make(1 << 20))
    assert timings[1 << 20] < RATIO_BOUND * max(timings[1 << 18], RATIO_FLOOR), (
        f"{kind}: 256K took {timings[1 << 18]:.4f}s, 1 MB took {timings[1 << 20]:.4f}s")
