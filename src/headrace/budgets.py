"""
Budgets - what may be BUILT from a text of the repository that was read: the one table of the expansion budgets and of
the weight of a name (repair line R-E, design-repair-re-20261212.md, its section on the one change; the lead's rulings
1 to 6 of 2026-12-12)

The package bounds the bytes it reads (each kind of file has its read cap); a short text may still imply something far
larger: an alias stands for a whole subtree, a Swift binding for a whole array given to every target, a Rust use tree
for every path it groups, a dotted name for all of its prefixes, a nested block for the names of all blocks above it.
The principle held here: what is built from a text is never larger than what the text could hold written out, and
where a representation can share instead of copy, it shares, except the records of the C++ and Rust walks, which still
copy each qualified name and are bounded instead by QualifiedWeight (sharing them is the ledger row qualified-share). Each budget is a row of TABLE, which names what it bounds,
its limit and what a reader says when it is met. A reader asks the table for a limit (limit(name, kind)) and passes no
number of its own. A limit is a value of the row, or, where the budget is a file's read cap, the words of where that cap
is held ('repository_files.FILE_KINDS["<kind>"]', the cap of a kind of file in line R-C's table; the read caps
themselves are not kept here, ruling 6): the reader of that kind of file passes it (limit(name, kind, held=<the cap>)),
and a test holds that it passes the cap the row names. Numbers flow down, never up: this module imports nothing of the package but log.py and result_notes.py, when it is loaded
and when it is called (the lead's ruling of 2026-12-18 on the work order w69).

ExpansionBudget counts what one expansion builds; say_over_budget is the one function by which a budget reached by a
reader of a manifest is said, in the words of its row: it makes the record of the cut (over_budget_cut, a
result_notes.Cut whose note is that sentence) and says it (say_cut: the log, and the collector of the check in hand).
Each row names the checks its cut leaves short (checks, by the KIND names of core_findings, the words the exemptions
use; design K3, the record of a cut, its second commit), and, where the part cut can hold a thing that leaves more of
them short, the checks of such a cut (holding). NameWeight holds the weight of the names one file builds, by Python's rule for dotted
import names (prescreen reads its numbers from here): a name of DOTTED_SEGMENTS or more separators, or whose separators
x characters x BYTES_PER_CHAR reach HEAVY_NAME_BUDGET, or a file whose names together reach HEAVY_FILE_BUDGET, is code
too complex (NameTooHeavy, recorded as parse_error). PrefixIndex is the other half of the principle, what is bounded by
never being built: it keeps each name once and answers whether a text is one of the names or a separator-prefix of one,
instead of keeping every prefix as a new string.
"""
import bisect
from typing import Dict, Iterable, List, NamedTuple, Optional, Set, Tuple, Union

# The two leaves this module reaches, imported here, where the import graph sees them: the logger and the records of
# the result (each budget reached is said through both); nothing else of the package, when loaded or when called
from .log import write_log
from .result_notes import Cut, cut


class Where(NamedTuple):
    """What holds a name a walker weighs, in that walker's own language's words: one (after "a name in" and "the name
    in": "the import statement", "a namespace declaration") and all of a file's (after "the names in": "the import
    statements"). Each walker that builds a weight gives its own (NameWeight, QualifiedWeight)"""
    one: str
    all: str


class Budget(NamedTuple):
    """A row of the table: its name, what it bounds, its limit, what a reader does when it is met, and the words by which
    it is said, the one copy of them (with {limit}, {at} for a place in the file, {measure} for what was reached, and
    {limit_mb} and {measure_mb} in MB; {kind: words} where the kinds of the row are said apart). The limit is a number decided here, the words
    'repository_files.FILE_KINDS["<kind>"]' of where a file's read cap is held (its reader passes it: limit(...,
    held=)), or {kind: either}
    where the kinds of file the budget serves have limits of their own. checks: the checks a cut of the row leaves
    short, by their KIND names (core_findings; () for every check), {kind: checks} where the kinds differ, or the
    words PASSED_BY_THE_READER for a row whose cut of a file's own content is no cut but a parse_error, and whose cut
    of ANOTHER file's content leaves short what its reader reads it for (symbols_of_another_file(checks=)), or
    OnTheRecord(<keys>) for a row whose bound shortens the text of a record that no check reads (no Cut: the record
    names its own). holding:
    {kind: {thing: checks}}, for a row whose cut leaves more short when the part cut holds a thing (an "include"): the
    checks it leaves short then, all of them, which a reader that met the thing there asks for by its name
    (checks_of(holding=)); what the thing is, the reader knows; which checks it costs is decided here alone.
    with_the_map: whether the record of a cut that leaves the dependency edges short is handed with every build of the
    scan's map, so that the result of every file checked with it names it (travels_with_the_map). False where the steps of
    another file's check that can be short by the cut are known and name it themselves, where they ran (the designer's
    letter (2) of 2026-12-24); True where the product cannot tell which result is short by it"""
    name: str
    bounds: str
    limit: Union[int, str, Dict[str, Union[int, str]]]
    said: str
    words: Union[str, Dict[str, str]] = ""
    checks: Union[Tuple[str, ...], Dict[str, Tuple[str, ...]], str, "OnTheRecord"] = ()
    holding: Dict[str, Dict[str, Tuple[str, ...]]] = {}
    with_the_map: bool = True


# The weight of a name: Python's rule (docs/GUIDE.md "Python parsing"), for every language. A name with at least
# DOTTED_SEGMENTS separators, or whose estimate (separators x characters x BYTES_PER_CHAR) is at least
# HEAVY_NAME_BUDGET, is code too complex; so is a file whose names' estimates add up to HEAVY_FILE_BUDGET. The reasons
# of these numbers are given at prescreen, where the rule was first measured.
DOTTED_SEGMENTS = 256
HEAVY_NAME_BUDGET = 1024 * 1024
BYTES_PER_CHAR = 16
HEAVY_FILE_BUDGET = 16 * 1024 * 1024
# The characters an Xcode project file may give the model, per byte of the file (Addendum 5, H2)
MODEL_OUTPUT_FACTOR = 16
# The characters a C++ or Rust walk may build for qualified names, per byte of the file (the lead's ruling (B) of
# 2026-12-18): what is built then grows with the file, never with its square. Its own fact, not the Xcode model's,
# though the number is the same: measured, honest code builds at most 0.40 a byte (492 C++ files) and 0.02 (139 Rust
# files), and the one honest shape that comes near, a class of short member declarations, needs a scope of about 220
# characters to reach it (out/repair-re/qualified-measure/measure3-after-M1.out)
QUALIFIED_CHARS_PER_BYTE = 16
# The characters of the text a tree-sitter record copies from a node (the row "tree-sitter record text")
RECORD_TEXT_CHARS = 4096
# The limit of a Rust statement, no file's read cap: a use or extern crate statement longer than it records nothing
# (the row "rust statements"), and so does a use tree whose paths would take more (the row "rust use trees"). One fact,
# two rows: the two cuts are said apart, each in its own words (the designer's "a row to close while here" under his
# answer 9 (c) of 2026-12-22), and their number is one
RUST_STATEMENT_CHARS = 20000
# The checks a cut leaves short when it leaves an import of a file unresolved or unrecorded (a manifest's targets,
# workspace packages or a use tree not used): the file's layer dependencies and forbidden packages (dependency), and the
# cycles found on the edges its imports give (dependency_cycle)
_IMPORTS = ("dependency", "dependency_cycle")
# The checks of a row whose cut of another file's content leaves short what its reader reads it for: that reader
# passes them (symbols_of_another_file(checks=)); the cut of the file's own content is a parse_error, no cut
PASSED_BY_THE_READER = "passed by the reader of another file (symbols_of_another_file(checks=))"


class OnTheRecord:
    """The checks of a row whose bound shortens the text of a record of an answer that no check reads (fields: the
    record's keys it shortens): no check runs on less, so no Cut is made; the record names its own cut ("cut": true;
    the lead's ruling (B) of 2026-12-22 on design K8, line L3). tests/test_limits_asked_of_the_table.py holds that no
    module of the package reads those keys: the day one does, the row needs a reader that hands a Cut"""
    __slots__ = ("fields",)

    def __init__(self, *fields: str):
        self.fields = fields

    def __eq__(self, other) -> bool:
        return isinstance(other, OnTheRecord) and other.fields == self.fields

    def __hash__(self) -> int:
        return hash(self.fields)

    def __repr__(self) -> str:
        return f"OnTheRecord{self.fields!r}"

TABLE = (
    Budget("yaml aliases", "what the aliases of a YAML document expand it to (each node counted at every place an alias "
           "reaches it: one for every mapping, list, key and value, and the characters of every key and value), and "
           "whether an alias leads back into the node it names",
           # Where the read caps of the two kinds of YAML file are held, not numbers: line R-C's table of file kinds;
           # each reader passes its kind's cap
           {"rules file": 'repository_files.FILE_KINDS["rules_file"]',
            "pnpm-workspace.yaml": 'repository_files.FILE_KINDS["js_manifest"]'},
           "the document is refused as one that cannot be parsed (yaml_reading.ExpansionError), when what it expands "
           "to is also more than its own content: a rules file then cannot be loaded, a manifest is not used",
           "its aliases, each replaced by what it names, give it more than {limit} characters of content, the size "
           "limit of the file",
           # a rules file that cannot be loaded leaves every check short (its finding says so, no cut); a pnpm
           # workspace file not used, the imports of the workspace packages
           {"rules file": (), "pnpm-workspace.yaml": _IMPORTS}),
    Budget("swift bound arrays", "the characters of the dependencies a Package.swift gives its targets through "
           "top-level array bindings, written in each target that names them",
           'repository_files.FILE_KINDS["swift_manifest"]',  # where the manifest's read cap is held: its reader passes it
           "the manifest is read as one over its size cap is: its targets are not used (say_over_budget)",
           "its bound arrays, given to each target that names them, come to more than {limit} characters, the size "
           "limit of the manifest", _IMPORTS),
    # The records of the two Rust rows travel with the map (with_the_map), a transitional state: the layer check of another
    # file can follow a name through the file that was cut (a pub use in a facade) and cannot say whether it did. They stay
    # so until it can say what it read (the designer's letter (2) of 2026-12-24); a removal is announced then
    Budget("rust use trees", "the characters of the paths one use tree expands to, the prefixes it builds included",
           RUST_STATEMENT_CHARS,  # the limit of a Rust statement, no file's read cap: its number is here
           "the statement records nothing, as one over the statement limit does",
           "the use tree at line {at} expands to more than {limit} characters, the limit of a statement", _IMPORTS),
    Budget("rust statements", "the characters of one use or extern crate statement, from after its keyword to its ;",
           RUST_STATEMENT_CHARS,  # the same limit of a Rust statement (rust_walk asks it of this row)
           "the statement records nothing, and its cut is said as a use tree's is",
           "the statement at line {at} is longer than {limit} characters, the limit of a statement", _IMPORTS),
    # The limit of a PHP statement, no file's read cap: its number is here (php_walk asks it); a use statement at the
    # level of a file or a namespace longer than it records nothing, and its cut is said in the Rust row's form (line
    # K16 Qt: ledger rows N-37, C10-1). Its record does not travel with the map: PHP has no re-exports, so of another
    # file's check only the cycle step can be short by it, and that step names every cut of the edges where it runs
    # (core_cycles, resolution.edge_cut)
    Budget("php statements", "the characters of one use statement at the level of a file or a namespace, from after "
           "its keyword to its ;", 20000, "the statement records nothing, and its cut is said",
           "the statement at line {at} is longer than {limit} characters, the limit of a statement", _IMPORTS,
           with_the_map=False),
    Budget("names", "the weight of each name a recognizer builds (a C# or PHP namespace, a Swift type path, a Go "
           "import path, a Python import name) and of all the names of one file",
           {"segments": DOTTED_SEGMENTS, "name": HEAVY_NAME_BUDGET, "file": HEAVY_FILE_BUDGET},
           "the file is code too complex: a parse_error, and it does not pass (NameWeight)",
           # The whole refusal, its verdict first (a NameTooHeavy says only these words): ONE sentence of each kind for
           # every language, with one slot, {where} (and {where_all} for a file), for what held the name, which the
           # walker that weighed it fills (Where), so that each refusal is true of what was weighed; the frame is
           # Python's, whose refusal reads as on main (the lead's word on ruling 5 of brief w76)
           {"segments": "code too complex: a name in {where} has more than {limit} segments (parsing memory grows "
                        "with the square of the number of segments)",
            "name": "code too complex: the name in {where} is estimated, in the worst case, to take {measure_mb} MB of "
                    "memory, not below the built-in budget of {limit_mb} MB",
            "file": "code too complex: the names in {where_all} are estimated, in the worst case, to take "
                    "{measure_mb} MB of memory in total, not below the built-in budget of {limit_mb} MB"},
           PASSED_BY_THE_READER),
    Budget("qualified names", "the characters a C++ or Rust walk builds for the qualified names it records (each "
           "record's path of namespaces, classes or inline modules, joined with its name), per byte of the file",
           QUALIFIED_CHARS_PER_BYTE, "the file is code too complex: a parse_error, and it does not pass (QualifiedWeight)",
           "code too complex: the qualified names of the file come to more than {limit} characters for each byte of the "
           "file ({measure} characters)", PASSED_BY_THE_READER),
    Budget("xcode model", "the characters of paths and names the model takes from one Xcode project file, per byte of "
           "the file (and the entries its read lists, at most one for each byte)", MODEL_OUTPUT_FACTOR,
           "the project file's targets are not used (say_over_budget)",
           "it lists more files, exclusions and dependencies than it has bytes, or its paths and names come to more "
           "than {limit} characters for each byte of the file", _IMPORTS),
    # The depth of #if nesting a C++ or Swift walk follows (line K16 Qt: ledger rows N-89, 14-7, C08-8): a record under
    # deeper nesting carries the outermost conditions and then the frame gates_truncated makes, which is exclusive with
    # every other; the walk keeps the record of the cut where it reaches the limit, once a file. The checks are those
    # whose answer the frame can change: duplicate names for both, and for C++ the cycles (holding), as an include under
    # the frame is exclusive in cpp_cycles. The cut stands wherever this limit is reached, and names the row's check; it
    # names the cycles too only where an #include lies past the limit, which can leave them short (the walk does not know
    # which file an include names). Its record does not travel with the map: of another file's check, the cycle step and
    # the check of duplicate names can be short by it, and each names it itself (core_cycles; checkers/duplication_families)
    Budget("#if depth", "the #if blocks nested one inside another that a C++ or Swift walk follows, whose conditions "
           "each declaration and include under them carries", {"cpp": 64, "swift": 64},
           "deeper blocks are not followed: a record under them carries the outermost conditions and then a frame "
           "that is exclusive with every other, and the walk keeps the record of the cut at the first #if past it",
           "the #if at line {at} is nested more than {limit} deep, the limit of #if nesting",
           {"cpp": ("duplication",), "swift": ("duplication",)},
           holding={"cpp": {"include": ("duplication", "dependency_cycle")}}, with_the_map=False),
    # The segments a C++ qualified path keeps (line K16 Qt: ledger row N-89, the lead's ruling 2 of 2026-12-23): a
    # namespace or class nested deeper adds none, so a declaration there is recorded with the outermost segments and
    # its own name, and two such declarations can be taken for one by duplicate names
    Budget("qualified segments", "the namespace and class segments a C++ walk keeps in a qualified path",
           {"cpp": 64}, "deeper namespaces and classes add no segment, and the walk keeps the record of the cut at the "
           "first one past it", "the namespace or class at line {at} is nested more than {limit} segments deep, the "
           "limit of a qualified name", {"cpp": ("duplication",)}),
    # The longest record text of the files measured, which hold no Python file, is 1,920 characters (17,742 files of
    # the reference repositories of the pregate read by tree-sitter, measured on 2026-12-22 by line K8 L1:
    # out/repair2-k8-l1/logs/measure-answer-2.json); the limit is about twice that (the lead's ruling of 2026-12-22).
    # It bounds the own text a record gains (callee, spec: past it, cut) and the old text a chained callee keeps
    # (function: past it, the own text and old_part), the texts added first (the designer's letter 1 (b) of 2026-12-23);
    # a record that is not chained keeps main's value at any length, because such a value travels in the worker's
    # answer, which the worker's answer limit bounds: only the texts this process rebuilds need bounds of their own
    Budget("tree-sitter record text", "the characters of the text a tree-sitter record copies from a node (the own "
           "text of a chained callee or of a Go spec of a block, and the old text of a chained callee)",
           RECORD_TEXT_CHARS,
           "the own text keeps its first {limit} characters and the record carries the key cut, true; an old text "
           "over it gives way to the own text and the record carries the key old_part, true (no check reads these "
           "texts: no Cut is made, the record names its own)",
           "its own text is longer than {limit} characters: its first {limit} are kept; an old text longer than "
           "{limit} characters, or past the file's bound, gives way to the own text",
           OnTheRecord("function", "callee", "spec")),
    # The reach of a local value (design K10, fact 2): how far the one reader of what a name holds
    # (checkers/dangerous_calls/local_values) reads from the place a dangerous call reads the name, the statements and
    # the characters of today's Swift and C++ scans; its cut leaves the dangerous calls short
    Budget("local values", "the statements and the characters the reader of a local name's values reads from the "
           "place the name is read, backward to its declaration or forward from it",
           {"statements": 64, "characters": 4096},
           "the name's value is not known there: each kind of dangerous call judges it as its family's table says of "
           "a name of unknown value, and the cut is named in the result",
           {"statements": "the scope of a name at line {at} reaches more than {limit} statements from it, the reach "
                          "of a local value",
            "characters": "the scope of a name at line {at} reaches more than {limit} characters from it, the reach "
                          "of a local value"},
           ("pattern",)),
    # K1 line B, the view of a side of git (cli_side_view; the lead's rulings of 2026-12-22 and 2026-12-23 on line S):
    # the bounds of a side's walk that are the package's own, not the system's a checkout lives on: of one lookup
    # (its steps), of one tree object, and of the whole (the trees one view reads in a run). A bound met is no cut of
    # a reading: the path is not told on that side at all (file_view.Untold, whose reason is the row's words and which
    # carries the record of the cut), and it leaves short every check that side's rules would decide
    Budget("steps of a side's walk", "the names of the texts read for one question about a path on a side of git (a "
           "revision, or the index): the path's own and those of every link that is followed, whoever reads them; a "
           "question may make more than one such count, and each is held against this bound",
           4096, "the path is not told on that side: no answer is made of the part that was walked",
           "more than {limit} steps on the way"),
    Budget("tree objects of a side", "the bytes of one tree object of git, a directory of a revision, that a side "
           "reads to look a name up in it or to list it (the index lists every path and holds no such object)",
           4 << 20, "what the directory holds is not told on that revision; the directory itself, and the way back "
           "out of it, are told",
           "a directory of more than {limit} bytes in git on the way"),
    # The bound of the whole. Chosen from the reference repositories, read with git on 2026-12-23: ALL the trees of
    # the largest of them come to 455,787 bytes (phpunit, 1,389 trees; Exposed 336,589 in 1,718; this repository
    # 134,444 in 248), and a view reads only the trees on the paths it is asked. 64 MiB is about 140 times the whole
    # of the largest, and sixteen trees at the cap of one.
    # What a run HOLDS at the bound is more than the bound (the second look's k1bsb-5; a count of the interpreter's
    # object sizes, not measured: the batch measures it). An entry is about 31 bytes in git (a tree at the cap of
    # 4 MiB holds about 135,000 short names). Parsed, it is a name, a mode, an id of 40 letters, their pair and a
    # slot of a dictionary: about 300 bytes; the names spelt alike add about 150 once a name of that tree is looked
    # up. 64 MiB are about 2.2 million entries: 0.7 to 1 GiB for ONE view at its bound, ten to fifteen times the
    # bound. Each view has its own bound, so two revisions that share no tree hold twice that, and nothing read is
    # dropped before the run ends. A blob whose bytes a view hands over is held whole beside the trees, by its id,
    # under no bound of this table: its cap is its reader's, who asks the size first
    Budget("trees a side reads", "the bytes of all the tree objects of git, the directories of a revision, that one "
           "view of that revision reads in a run, each counted once (the index lists every path and holds no such "
           "object); what is read is kept, parsed, to the end of the run, at ten to fifteen times its bytes",
           64 << 20, "a directory the view has not read yet is not told on that revision; what it has read stays "
           "answered, and so does every directory as an entry of the one above it",
           "more than {limit} bytes of directories read from git"),
    # The nesting of Python's f-strings and t-strings, one in a field of another (design K13, line L1; the lead's
    # ruling 5 of 2026-12-22): python_syntax keeps what is open on a stack of its own and reads no deeper than Python
    # 3.14's own tokenizer (measured with tokenize alone: 149 nested strings tokenize, 150 do not, "too many nested
    # f-strings or t-strings"). Past it the file's lines are read unmasked; its kinds are the roads that read Python's
    # masked text (python_syntax.ROADS), each with the checks its answer can change
    Budget("python string nesting", "the f-strings and t-strings of one Python file nested one in a field of another",
           149, "the file's lines are read unmasked (python_syntax), so a pattern may find text, and the cut is named "
           "in the result",
           "an f-string or t-string at line {at} is nested more than {limit} deep, the limit of Python 3.14's tokenizer",
           {"custom patterns": ("pattern",), "masked code": ("duplicate_content",)}),
)
_NAMED = {row.name: row for row in TABLE}


def _row(name: str) -> Budget:
    if name not in _NAMED:
        raise ValueError(f"no budget named {name!r} in budgets.TABLE")
    return _NAMED[name]


def held_at(name: str, kind: str = "") -> Optional[str]:
    """Where the read cap of the row name (for kind) is held, 'repository_files.FILE_KINDS["<kind>"]'; None for a row
    whose number is here"""
    value = _row(name).limit
    if isinstance(value, dict):
        if kind not in value:
            raise ValueError(f"the budget {name!r} has no limit for {kind!r}")
        value = value[kind]
    return value if isinstance(value, str) else None


def limit(name: str, kind: str = "", held: Optional[int] = None) -> int:
    """The limit of the row name (for kind, where the row has one per kind of file): its number, or, for a file's read
    cap held elsewhere, the cap its holder passes (held). A held row asked without a value, or a numbered row given
    one, is an error, never a guess"""
    where = held_at(name, kind)
    if where is not None:
        if held is None:
            raise ValueError(f"the budget {name!r} ({kind or 'any kind'}) is the read cap held in {where}: its holder "
                             "passes it (held=)")
        return held
    if held is not None:
        raise ValueError(f"the budget {name!r} has its number in budgets.TABLE: no value is passed (held={held!r})")
    value = _row(name).limit
    return value[kind] if isinstance(value, dict) else value


def checks_of(name: str, kind: str = "", passed: Optional[Iterable[str]] = None, holding: str = "") -> Tuple[str, ...]:
    """The checks a cut of the row name (for kind) leaves short, by their KIND names: the row's, or, for a row whose
    reader of another file passes them (PASSED_BY_THE_READER), passed; holding: the thing the reader met in the part
    cut, for which the row names the checks apart (Budget.holding). A row of its own checks given others, a passed row
    given none, or a thing the row does not name, is an error, never a guess"""
    if holding:
        held = _row(name).holding.get(kind, {})
        if holding not in held:
            raise ValueError(f"the budget {name!r} ({kind or 'any kind'}) names no checks for a cut that holds "
                             f"{holding!r}")
        value = held[holding]
    else:
        value = _row(name).checks
        if isinstance(value, dict):
            if kind not in value:
                raise ValueError(f"the budget {name!r} has no checks for {kind!r}")
            value = value[kind]
    if isinstance(value, OnTheRecord):
        raise ValueError(f"the budget {name!r} is said on the record it shortens, which no check reads: no cut is made")
    if value == PASSED_BY_THE_READER:
        if passed is None:
            raise ValueError(f"the cut of the budget {name!r} leaves short what its reader reads the file for: the "
                             "reader passes the checks (checks=)")
        return tuple(passed)
    if passed is not None:
        raise ValueError(f"the budget {name!r} names its checks in budgets.TABLE: none is passed")
    return tuple(value)


def travels_with_the_map(record: Cut) -> bool:
    """Whether the record of a cut that a scan entry keeps is handed with every build of the scan's map, and so stands in
    the result of every file checked with it: a record that leaves the dependency edges short (Cut.leaves_edges_short),
    unless its row says that the steps that can be short by it name it themselves (Budget.with_the_map). A record of no
    row, a file not used (a source link not read), always travels when it leaves them short"""
    row = _NAMED.get(record.rule) if record.cause == "budget" else None
    return record.leaves_edges_short() and (row is None or row.with_the_map)


def gates_truncated(kind: str) -> Tuple[int, int, str]:
    """The frame that ends an #if stack cut at the row "#if depth" for kind (cpp or swift): (0, -1, its text), the
    one place its text is built from the row's limit, so that the mark a record carries and the limit never disagree
    (cpp_gates.GATES_TRUNCATED, swift_records.GATES_TRUNCATED)"""
    return (0, -1, f"#if nested deeper than {limit('#if depth', kind)}")


class ExpansionTooLarge(Exception):
    """An expansion went past its budget: what (a row of TABLE) and the limit"""

    def __init__(self, what: str, limit: int):
        super().__init__(f"{what}: more than {limit} characters")
        self.what, self.limit = what, limit


class ExpansionBudget:
    """What one expansion may still build: spend(n) counts n more characters (or nodes) and raises ExpansionTooLarge
    past the limit of its row of TABLE (what), which it asks the table for (held: a read cap its holder passes)"""
    __slots__ = ("limit", "what", "spent")

    def __init__(self, what: str, kind: str = "", held: Optional[int] = None):
        self.limit, self.what, self.spent = limit(what, kind, held), what, 0

    def spend(self, amount: int) -> None:
        self.spent += amount
        if self.spent > self.limit:
            raise ExpansionTooLarge(self.what, self.limit)


def over_budget_words(what: str, kind: str = "", at: Optional[int] = None, held: Optional[int] = None,
                      measure: Optional[int] = None, where: Optional[Where] = None) -> str:
    """The words of a budget reached, after the name of its file or after "code too complex: ": its row's words (for
    kind, where the row says its kinds apart) with its limit, the line at, what was reached (measure) and what held
    the name (where: a row whose words have the slot is never said without it)"""
    words = _row(what).words
    if isinstance(words, dict):
        words = words[kind]
    if where is None and ("{where" in words):
        raise ValueError(f"the words of the budget {what!r} ({kind}) name what held the name: where= is given")
    bound, mb = limit(what, kind, held), 1024 * 1024
    return words.format(limit=bound, at=at, measure=measure, limit_mb=bound // mb,
                        measure_mb=None if measure is None else measure // mb,
                        where=where.one if where else None, where_all=where.all if where else None)


def _too_heavy(what: str, kind: str = "", measure: Optional[int] = None,
               where: Optional[Where] = None) -> "NameTooHeavy":
    """The refusal of a name, or of a file's names, too heavy to walk, in the words of its row (where: what held it),
    with its row, limit and measure (the record of a cut of another file: symbols_of_another_file)"""
    return NameTooHeavy(over_budget_words(what, kind, measure=measure, where=where), what, limit(what, kind), measure)


def over_budget_cut(shown: str, what: str, consequence: str, kind: str = "", at: Optional[int] = None,
                    held: Optional[int] = None, own: bool = False, holding: str = "") -> Cut:
    """The record of the budget what (for kind; at a line at) reached by a reader of the file shown (its
    project-relative path), and of what is not used because of it (consequence, as that reader says it): a manifest
    read for the checks of other files (its source), or, own, the file's own content (its file). holding: what the
    reader met in the part cut, where the row names its checks apart (checks_of). Its note is the sentence a budget
    reached has always been said in (result_notes.Cut.note)"""
    return Cut(cause="budget", rule=what, words=over_budget_words(what, kind, at, held), consequence=consequence,
               checks=checks_of(what, kind, holding=holding), file=shown if own else "",
               source="" if own else shown, at=at,
               limit=limit(what, kind, held))


def say_over_budget(shown: str, what: str, consequence: str, kind: str = "", at: Optional[int] = None,
                    held: Optional[int] = None) -> None:
    """Say that the manifest shown (its project-relative path) reached the budget what (for kind; at a line at), and
    what is not used because of it (consequence, as that reader says it): the one function every such refusal goes
    through (over_budget_cut, say_cut)"""
    say_cut(over_budget_cut(shown, what, consequence, kind, at, held))


def say_cut(record: Cut) -> None:
    """A cut of a budget said: its note as a warning and, with its record, to the collector of the check in hand, which
    names it in the result (result_notes.cut, line R-C's road; the designer: "a pattern dropped, a budget reached or a
    file not used must be named in the result")"""
    write_log(record.note(), "warning")
    cut(record)


class NameTooHeavy(MemoryError):
    """A name too heavy to walk (the weight rule): the caller records it as parse_error, "code too complex"; a definitive
    result (transient False), as Python's rejection of a heavy import name is. Its words are its message; row, limit and
    measure, the row of TABLE that refused it, its limit and what was reached (None when not counted)"""
    transient = False

    def __init__(self, words: str, row: str = "names", limit_reached: Optional[int] = None,
                 measure: Optional[int] = None):
        super().__init__(words)
        self.row, self.limit, self.measure = row, limit_reached, measure


def heavy_words(parse_error: Optional[str]) -> Optional[str]:
    """The words of a NameTooHeavy that a scan entry recorded as its parse_error (file_info.describe_error: "<the
    exception's name>: <its words>"), None for any other parse_error or none"""
    head = f"{NameTooHeavy.__name__}: "
    return parse_error[len(head):] if parse_error and parse_error.startswith(head) else None


class NotUsed(NamedTuple):
    """Another file than the one in hand, not used because it is too heavy to walk (symbols_of_another_file's answer):
    the record of the cut (its source the file's path; its words why; its consequence what is not used). It was said
    when it was found; a reader that keeps it in a memo says it again (say) to the check in hand of each later asking,
    so that nothing is walked twice and nothing is silent"""
    cut: Cut

    @property
    def shown(self) -> str:
        return self.cut.source

    @property
    def words(self) -> str:
        return self.cut.words

    @property
    def consequence(self) -> str:
        return self.cut.consequence

    def say(self) -> None:
        say_cut(self.cut)


def symbols_of_another_file(walk, text: str, shown: str, consequence: str, *, checks: Iterable[str]):
    """The symbols walk (a recognizer: cpp_symbols, rust_symbols) gives for text, the text of ANOTHER file than the one
    in hand (shown: its project-relative path), or a NotUsed, already said, when that file is too heavy to walk
    (NameTooHeavy): the one place where a reader of another file's symbols asks for them (H1 of the second look at
    line R-E). Too heavy is a value here, never an exception that each reader must remember to catch: the check in hand
    goes on without that file and says so (consequence: what is not used, as that reader says it; checks: the checks
    left short, by their KIND names, those the reader reads the file for); the heavy file itself is refused when it is
    checked, by its scan entry's verdict. tests/test_heavy_neighbour.py holds that no other call of a walker reaches a
    text that is not the file in hand's"""
    try:
        return walk(text)
    except NameTooHeavy as heavy:
        refused = NotUsed(Cut(cause="budget", rule=heavy.row, words=str(heavy), consequence=consequence,
                              checks=checks_of(heavy.row, passed=checks), source=shown, limit=heavy.limit,
                              measure=heavy.measure))
        refused.say()
        return refused


class NameWeight:
    """The weight of the names one file builds, held by where (what holds them, in the walker's language: Where):
    add(name, separator) raises NameTooHeavy for a name of DOTTED_SEGMENTS or more separators, for one whose estimate
    reaches HEAVY_NAME_BUDGET, and when the estimates of the file's names reach HEAVY_FILE_BUDGET"""
    __slots__ = ("total", "where")

    def __init__(self, where: Where):
        self.total = 0
        self.where = where

    def add(self, name: str, separator: str) -> None:
        estimate = self.check_one(name.count(separator) if separator else 0, len(name))
        self.total += estimate
        if self.total >= HEAVY_FILE_BUDGET:
            raise _too_heavy("names", "file", self.total, self.where)

    def check_one(self, separators: int, length: int) -> int:
        """The estimate of one name of separators separators and length characters; NameTooHeavy for one of
        DOTTED_SEGMENTS or more separators, or whose estimate reaches HEAVY_NAME_BUDGET"""
        if separators >= DOTTED_SEGMENTS:
            raise _too_heavy("names", "segments", where=self.where)
        estimate = separators * length * BYTES_PER_CHAR
        if estimate >= HEAVY_NAME_BUDGET:
            raise _too_heavy("names", "name", estimate, self.where)
        return estimate


class QualifiedWeight:
    """The weight of the qualified names a C++ or Rust walk builds, one per record (the lead's ruling (B) of 2026-12-18
    on the look's question of every language): each name by Python's rule for a name (NameWeight: DOTTED_SEGMENTS
    separators, HEAVY_NAME_BUDGET estimated), and for the file the characters built, at most the row "qualified names"
    of TABLE for each byte of the file (file_bytes), so that what is built grows with the file, never with the square
    of it. Python's total for a file (HEAVY_FILE_BUDGET) is not used here: these languages name every declaration, and
    honest files reach it (measured: about 0.8 MB of hand-written C++); add and add_parts raise NameTooHeavy"""
    __slots__ = ("allowed", "built", "_name")

    def __init__(self, file_bytes: int, where: Where):
        self.allowed = limit("qualified names") * max(file_bytes, 1)
        self.built = 0
        self._name = NameWeight(where)

    def add(self, name: str, separator: str) -> None:
        """A name built (a string the walk made)"""
        self.add_parts(None, separator, name)

    def add_parts(self, parts, separator: str, name: Optional[str] = None) -> None:
        """A name that a reader of the walk's record will build by joining parts with separator (counted without
        building it), or the name itself"""
        if name is None:
            if len(parts) < 2:
                return  # a path of one part is the part itself: nothing is built
            separators, length = len(parts) - 1, sum(map(len, parts)) + len(separator) * (len(parts) - 1)
        else:
            separators, length = name.count(separator) if separator else 0, len(name)
        self._name.check_one(separators, length)
        self.built += length
        if self.built > self.allowed:
            raise _too_heavy("qualified names", measure=self.built)


class PrefixIndex:
    """Names kept once each, and the question whether a text is one of them or a prefix of one that ends at a
    separator (A and A.B of A.B.C, never A.B.C.D or A.B of A.Bc): `text in index`. Memory is the names' own length;
    a question costs a set lookup and a binary search"""
    __slots__ = ("separator", "_names", "_sorted")

    def __init__(self, separator: str, names: Iterable[str] = ()):
        self.separator = separator
        self._names: Set[str] = set()
        self._sorted: List[str] = []
        self.update(names)

    def add(self, name: str) -> None:
        if name and name not in self._names:
            self._names.add(name)
            self._sorted = []

    def update(self, names: Iterable[str]) -> None:
        for name in names:
            self.add(name)

    def __iter__(self):
        return iter(self._names)

    def __len__(self) -> int:
        return len(self._names)

    def __contains__(self, text) -> bool:
        if not isinstance(text, str) or not text:
            return False
        if text in self._names:
            return True
        if not self._sorted and self._names:
            self._sorted = sorted(self._names)
        start = text + self.separator
        at = bisect.bisect_left(self._sorted, start)
        return at < len(self._sorted) and self._sorted[at].startswith(start)
