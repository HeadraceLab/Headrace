"""
The records and tables of the R recognizer: the RSymbols records (the contract the scan entry, the family index and
the R checks read; see r_symbols.r_symbols), the call and keyword tables, the token pattern and the bounds. It imports
nothing from Headrace, so the passes (r_reader, r_frames, r_calls, r_resolve) and content_hash read it without a cycle.
"""
import re
from typing import Dict, NamedTuple, Optional, Tuple


class RFunction(NamedTuple):
    """A named function: kind function, method (a member of an R6 or Reference class, container the class), s4
    (setMethod, setReplaceMethod, setValidity: named by the first literal, container the second for setMethod) or
    generic (setGeneric, or a function whose body calls UseMethod or standardGeneric)"""
    name: str
    line: int
    end_line: int
    kind: str
    container: Optional[str]
    top_level: bool
    parameters: Tuple[str, ...]
    # The nesting depth (braces only; r_frames._Brackets.nest_level), the measure behind size.max_nesting
    nesting_depth: int = 0

    @property
    def lines(self) -> int:
        return self.end_line - self.line + 1


class RClass(NamedTuple):
    name: str
    line: int
    kind: str  # R6, RefClass, S4 (setClass), S7 (new_class)


class RAssignment(NamedTuple):
    name: str
    line: int
    value_kind: str  # function, literal, alias (a bare name or pkg::name), value


class RCall(NamedTuple):
    name: str  # as written: f, pkg::f, obj$method
    line: int
    args_span: Tuple[int, int]  # offsets of the text between the parentheses
    top_level: bool  # in no function body: it runs when the file runs
    in_function: bool  # inside a named function
    enclosing_function: Optional[str]  # the innermost named function holding it


class RSource(NamedTuple):
    kind: str  # source, sys.source or tar_source (a directory loader: the function it applies)
    path: Optional[str]  # the evaluated literal path, None when it is not literal
    line: int
    top_level: bool
    envir: Optional[str]  # the text of sys.source's envir or source's local argument
    directory: bool
    recursive: bool


class RSave(NamedTuple):
    kind: str  # save, saveRDS, write_rds
    path: Optional[str]
    names: Tuple[str, ...]
    line: int


class RLoad(NamedTuple):
    kind: str  # load, readRDS
    path: Optional[str]
    line: int


class RPackage(NamedTuple):
    name: str
    line: int
    form: str  # library, require, requireNamespace, loadNamespace, ::, :::
    member: Optional[str]  # the name after :: or :::


class RSymbols(NamedTuple):
    functions: Tuple[RFunction, ...]
    classes: Tuple[RClass, ...]
    class_fields: Dict[str, Tuple[str, ...]]
    assignments: Tuple[RAssignment, ...]
    calls: Tuple[RCall, ...]
    sources: Tuple[RSource, ...]
    saves: Tuple[RSave, ...]
    loads: Tuple[RLoad, ...]
    packages: Tuple[RPackage, ...]
    free_names: Optional[Tuple[Tuple[str, int], ...]]
    global_writes: Tuple[Tuple[str, int], ...]
    closure_writes: Tuple[Tuple[str, int], ...]
    top_level: Tuple[Tuple[int, str], ...]
    s3_registrations: Tuple[Tuple[str, str, int], ...]
    opaque_from: Optional[int]
    document: bool
    # The free names with a use that runs when the file runs (no function around it but local() frames), each with
    # the line of its first such use; () when free_names is None
    free_now: Tuple[Tuple[str, int], ...] = ()


MAX_FREE_NAMES = 4000
# How many enclosing frames a name is looked up in (a deeper chain is treated as bound)
MAX_FRAME_CHAIN = 64
# How many tokens the literal evaluator reads in one argument, and how deep it nests
MAX_LITERAL_TOKENS, MAX_LITERAL_DEPTH = 64, 8

KEYWORDS = frozenset("if else repeat while function for in next break TRUE FALSE NULL Inf NaN NA NA_integer_ NA_real_ "
                     "NA_complex_ NA_character_".split())
_LITERAL_WORDS = frozenset("TRUE FALSE NULL Inf NaN NA NA_integer_ NA_real_ NA_complex_ NA_character_ T F".split())
# The operators after which a newline continues the statement (and every %op% operator, r_reader.newline)
_CONTINUE = frozenset("<- <<- = -> ->> |> + - * / ^ ~ && || & | , == != < > <= >= ! ? : $ @ :: ::: ( [ [[ { \\".split())
# 9b rule 2: the calls whose arguments hold no free use
QUOTE_CALLS = frozenset("quote bquote substitute expression alist library require requireNamespace data vars aes".split())
DEFINITION_CALLS = frozenset("setClass setGeneric setMethod setReplaceMethod setValidity setRefClass setOldClass "
                             "R6Class new_class new_generic".split())
# The wrappers whose single library() or require() call makes a library statement
QUIET_CALLS = frozenset("suppressPackageStartupMessages suppressMessages suppressWarnings".split())
REGISTRATION_CALLS = frozenset("on_load globalVariables delayedAssign makeActiveBinding registerS3method .S3method "
                               "s3_register".split())
# The signs of a data.table's [ (wave 4 ruling P2a), whose arguments are data masking: the special symbols anywhere
# inside it (and the call .()), the argument names at its own level (and :=, r_frames), and the calls of a file that
# uses data.table (with data.table:: or library(data.table), r_resolve), which make every [ of the file one
DATA_TABLE_SYMBOLS = frozenset(".N .SD .I .GRP .BY .EACHI".split())
DATA_TABLE_ARGUMENTS = frozenset("by keyby on .SDcols".split())
DATA_TABLE_CALLS = frozenset(("setDT", "fread"))
# The operators whose left operand, a foreach() call, binds its named arguments in the right operand
LOOP_OPERATORS = frozenset({"%do%", "%dopar%", "%dorng%", "%:%"})
_LOADERS = frozenset("lapply sapply vapply Map walk map".split())
_S4_KINDS = {"setGeneric": "generic", "setMethod": "s4", "setReplaceMethod": "s4", "setValidity": "s4"}
_CLASS_KINDS = {"R6Class": "R6", "setRefClass": "RefClass", "setClass": "S4", "new_class": "S7"}
# The names a class definition's methods see besides its fields
_FRAMEWORK_NAMES = {"R6": ("self", "private", "super"), "RefClass": (".self", "callSuper", "initFields")}
_MEMBER_ARGS = {"R6": {"public": True, "private": True, "active": True},
                "RefClass": {"methods": True, "fields": False}}
_DOTS = re.compile(r"\.\.\.|\.\.\d+")

_TOKEN = re.compile(r"""[^\S\n]*(?:
 (?P<nl>\n)
|(?P<str>[rR]["']-*[(\[{]\s*(?:[)\]}]-*["'])?|"[^"]*"?|'[^']*'?)
|(?P<num>0[xX][0-9a-fA-F]*L?|(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?[Li]?)
|(?P<id>(?:[^\W\d_]|\.)[\w.]*)
|(?P<bt>`(?:[^`\\]|\\.)*`?)
|(?P<op><<-|->>|<-|->|\|>|%[^%\n]*%|:::|::|==|!=|<=|>=|&&|\|\||\[\[|[-+*/^~?!&|:$@<>=,;(){}\[\]\\%])
|(?P<other>\S)
|(?P<end>\Z))""", re.X)  # blanks that end a range: one match, so they are not read again from each blank
_NAMES = ("id", "bt")


# The content hash's reading of R (content_hash): the name after $, @, :: or ::: is a member (. is part of a name,
# and -> assigns); names hold dots, a backtick name is one identifier, a raw string one string, and the operators
# are R's (<-, <<-, ->, |>, %op%, ::, :::, [[)
HASH_MEMBERS = frozenset({"$", "@", "::", ":::"})
HASH_TOKENS = re.compile(r"""\s*(?:(?P<s>[rR]["']-*[(\[{]\s*[)\]}]-*["']|"\s*"|'\s*')"""
                         r"""|(?P<n>\d\w*(?:\.\d\w*)*|\.\d\w*)|(?P<i>(?:[^\W\d_]|\.)[\w.]*|`[^`\n]*`)"""
                         r"""|(?P<o><<-|->>|<-|->|\|>|%[^%\n]*%|:::|::|==|!=|<=|>=|&&|\|\||\[\[|\S))""")
RAW_HEAD = re.compile(r"""[rR](["'])(-*)[(\[{]""")
NAME = re.compile(r"(?:[^\W\d_]|\.(?!\d))[\w.]*")


def _string_value(text: str) -> Optional[str]:
    """The value of a closed string literal as written in the source (raw strings included); None when unclosed"""
    raw = RAW_HEAD.match(text)
    if raw:
        closing = len(raw.group(2)) + 2
        return text[raw.end():-closing] if len(text) >= raw.end() + closing else None
    if len(text) < 2 or text[-1] != text[0]:
        return None
    return re.sub(r"\\(.)", r"\1", text[1:-1])
