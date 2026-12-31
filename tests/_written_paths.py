"""The forms a path is written in, and the place each names, for tests/test_written_paths_one_rule.py (K2 line 3).

This is the oracle of that table. It holds the rule in its own words and asks nothing of the product, of posixpath or
of ntpath: each form is written as data beside its text (absolute or not, and the steps it takes), and the place it
names is found by walking the steps from a list of directory names. The rule: a text that begins with a /, with a
backslash or with a drive (one letter and a colon) names nothing; any other names the place its steps lead to from the
directory it is relative to, and nothing only when they lead above the project root. What a site's format says beside
that rule is a field of its Site, with the reason."""
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Sequence, Set, Tuple

UP = ".."


class Form(NamedTuple):
    """One text. steps: what it says where a backslash separates; as_character: where a backslash is a character of a
    name (None: the same steps). An absolute text has no steps; it has what is left where a format strips its leading /
    (after_slash) or its leading / and backslashes (after_both): None when what is left is absolute itself"""
    text: str
    steps: Optional[Tuple[str, ...]] = None
    as_character: Optional[Tuple[str, ...]] = None
    after_slash: Optional[Tuple[str, ...]] = None
    after_both: Optional[Tuple[str, ...]] = None

    @property
    def absolute(self) -> bool:
        return self.steps is None

    @property
    def named(self) -> bool:
        """Whether the text ends with a name, which a site that reads files of one extension gives its suffix"""
        return self.text[-1] not in "/\\"


FORMS = (
    Form("/etc", after_slash=("etc",), after_both=("etc",)),
    Form("//etc", after_slash=("etc",), after_both=("etc",)),
    Form("/", after_slash=(), after_both=()),
    Form("\\etc", after_both=("etc",)),
    Form("\\\\srv\\x", after_both=("srv", "x")),
    Form("\\", after_both=()),
    Form("C:/x"), Form("C:\\x"), Form("C:x"), Form("c:/x"),
    Form("/C:/x"), Form("/\\x", after_both=("x",)),
    Form("./C:/x", ("C:", "x")),
    Form("../C:/x", (UP, "C:", "x")),
    Form("a/../C:/x", ("a", UP, "C:", "x")),
    Form("G/C:/x", ("G", "C:", "x")),
    Form("./\\etc", ("etc",), ("\\etc",)),
    Form("./a:b", ("a:b",)),
    Form("1:x", ("1:x",)),
    Form("1:/x", ("1:", "x")),
    Form("a\\b", ("a", "b"), ("a\\b",)),
    Form("../x", (UP, "x")),
    Form("../../x", (UP, UP, "x")),
    Form("a/../../b", ("a", UP, UP, "b")),
)
BY_TEXT = {form.text: form for form in FORMS}


class Site(NamedTuple):
    """How one reader of a written path differs from the bare rule, each field for a reason of the format:
    where: the directories the path is relative to, one cell of the table each;
    suffix: the extension of the files the site reads;
    character: a backslash is a character of a name there, not a separator;
    strips: the leading characters the format strips before the rule is asked ("/" or "/\\");
    strips_to_root: what is left is then relative to the project root;
    only: the beginnings the format takes for a path at all (a text that begins otherwise names nothing there);
    within: the path must stay at or below the directory it is relative to;
    literal: no .. is followed (a glob matched as text, an end of a path);
    first: only the first name of the text counts (the name of a package);
    otherwise: where the reader goes when the text names nothing, a place below the directory it is written in ("" that
    directory itself); None: nowhere, the answer is empty;
    kind: the list of tests/_written_paths_moves.py that holds a cell of the site whose text names nothing any more: what
    that does to the reader's result, which the answer alone does not say;
    no_backslash: a text that holds one names no file there (the names it is looked up among hold none);
    also: the directories a relative text is tried from after its own; every: all of them count, not the first alone;
    refused: the forms the site refuses beside the rule;
    looks: the reader looks for a file at the place, so it asks the host whether a part of the place is a drive, and
    where it is one the answer is empty; on_disk: the table asks it with real files"""
    where: Sequence[str] = ("", "D")
    suffix: str = ""
    character: bool = False
    strips: str = ""
    strips_to_root: bool = False
    only: Tuple[str, ...] = ()
    within: bool = False
    literal: bool = False
    first: bool = False
    otherwise: Optional[str] = None
    kind: str = "NOTHING_NOW"
    no_backslash: bool = False
    also: Tuple[str, ...] = ()
    every: bool = False
    refused: Tuple[str, ...] = ()
    looks: bool = False
    on_disk: bool = False


_DOTTED = ("./", "../")
# A bare import of JavaScript: a relative one is read by the resolver of relative imports, and one that holds a : is a
# URL or a module of Node's
_NOT_BARE = tuple(form.text for form in FORMS if form.text.startswith(_DOTTED) or ":" in form.text)
_XCODE = ("", "D", "G", "D/G")   # the directory of the .xcodeproj ("" or D), and below a group G with a path in it

SITES: Dict[str, Site] = {
    "Package.swift path": Site(otherwise="Sources/T", kind="ELSEWHERE_NOW"),   # the target's default directory
    # Relative to the target's directory
    "Package.swift exclude": Site(where=("P", "D/P"), kind="LEAVES_NOTHING_OUT"),
    "Package.swift sources": Site(where=("P", "D/P")),
    "Package.swift .package(path:)": Site(),
    "Xcode file": Site(where=_XCODE, suffix=".swift", character=True),
    "Xcode group": Site(where=_XCODE, character=True),
    "Xcode synchronized folder": Site(where=_XCODE, character=True),
    "Xcode projectDirPath": Site(character=True),
    # Relative to its synchronized folder, which is its root; Xcode writes some with a leading /
    "Xcode membership exception": Site(where=("",), character=True, strips="/", refused=("/",),   # an empty name
                                       kind="LEAVES_NOTHING_OUT"),
    "tsconfig extends": Site(suffix=".json", only=_DOTTED, looks=True),   # any other text names an npm package
    "tsconfig references": Site(looks=True),
    "tsconfig baseUrl": Site(),
    "tsconfig paths": Site(),
    # What the targets of paths are relative to: the baseUrl, and without one the directory of the tsconfig.json
    "tsconfig paths beside a baseUrl": Site(otherwise="", kind="ELSEWHERE_NOW"),
    "package.json imports": Site(only=("./",)),   # Node's rule for a target of the package itself
    # A bare import, tried below the baseUrl in effect, and through a pattern of paths that is * alone
    "JavaScript import below baseUrl": Site(refused=_NOT_BARE),
    "JavaScript import through paths": Site(refused=_NOT_BARE),
    "JavaScript import of a workspace package": Site(where=("",), character=True, first=True, refused=_NOT_BARE),
    # Relative to the package, which it must not leave; a backslash is a character of a name there
    # The answer is the first path the import is tried as; where these name none, that is the source entry src/index
    "package.json main": Site(where=("D", "D/E"), character=True, within=True, otherwise="src/index",
                              kind="ANOTHER_FILE_NOW"),
    "package.json exports": Site(where=("D", "D/E"), character=True, within=True, otherwise="src/index",
                                 kind="ANOTHER_FILE_NOW"),
    "workspace glob": Site(where=("",), character=True, literal=True, within=True),
    "workspace glob with !": Site(where=("",), character=True, literal=True, within=True, kind="LEAVES_NOTHING_OUT"),
    "csproj ProjectReference": Site(looks=True),   # the directory of the project file it names
    "csproj Compile Remove": Site(within=True, kind="LEAVES_NOTHING_OUT"),
    "csproj Compile Include": Site(within=True),
    # The same two with each tail a pattern of theirs may have after the directory (/**, /**/*, /**/*.cs, /*.cs)
    "csproj Compile Remove with a tail": Site(within=True, kind="LEAVES_NOTHING_OUT"),
    "csproj Compile Include with a tail": Site(within=True),
    "composer.json psr-4": Site(),
    "composer.json classmap": Site(),
    # CONFIG.md, section 2: "with or without a leading `/`", and a backslash read as a /
    "composer.json exclude-from-classmap": Site(strips="/\\", kind="LEAVES_NOTHING_OUT"),
    "composer.json path repository": Site(),
    # The scan hands it ./ and ../ alone (php_syntax._include_path judges the rest); the function answers for every form
    "PHP include": Site(suffix=".php"),
    "go.mod replace": Site(only=_DOTTED),   # Go's rule: any other text is a module path
    "C++ include beside the includer": Site(suffix=".h"),
    # An absolute include names the same file under every root (cpp_index._through_roots)
    "C++ include through the roots": Site(where=("inc", "D/inc"), suffix=".h", strips="/", strips_to_root=True,
                                          no_backslash=True, refused=("/",)),   # the root is no file
    # The one scanned file whose path ends so (cpp_index._suffix_match): a path with a . or .. part ends no path
    "C++ include by the end of a path": Site(where=("v",), suffix=".h", literal=True, no_backslash=True,
                                             refused=tuple(form.text for form in FORMS if form.text[:2] == "./")),
    "R source()": Site(suffix=".R", also=("",)),
    "Cargo.toml lib path": Site(suffix=".rs"),
    "Cargo.toml path dependency": Site(),
    "Cargo.toml target path of the module index": Site(suffix=".rs"),
    # The name of the file it names is not checked
    "Cargo.toml target path of the naming check": Site(where=("",), suffix=".rs", kind="HOLDS_NOTHING_BACK"),
    # The lints allowed on the way to a file hold its findings back
    "Cargo.toml lib path of the chain of lints": Site(suffix=".rs", looks=True, on_disk=True, kind="HOLDS_NOTHING_BACK"),
    "Cargo.toml members": Site(within=True),
    "Cargo.toml exclude": Site(within=True, kind="LEAVES_NOTHING_OUT"),
    "#[path] of the crate model": Site(suffix=".rs"),
    "#[path] of the chain of lints": Site(suffix=".rs", looks=True, on_disk=True, kind="HOLDS_NOTHING_BACK"),
    "#[path] of the module map": Site(suffix=".rs"),
    # Both readings of a relative #[path] count (rust_ancestor_globs._undeclared_files); a backslash is a name's there
    # A file one points at is declared; one that nothing declares keeps an edge in the search for file cycles
    "#[path] of the ancestor rule": Site(suffix=".rs", character=True, also=("lib",), every=True,
                                         kind="HOLDS_NOTHING_BACK"),
    # A text with a backslash is refused; the loader looks for the directory (row C07-5)
    "import_roots of the rules file": Site(where=("",), no_backslash=True, looks=True),
    # An exception on a drive (baseline.file is another, beside the table): the text is normalised first, so that a setting which allows a dependency reads no
    # path it did not read before (a mistake in a gate setting never loosens the gate)
    "from of allowed_dependencies": Site(where=("",), refused=("./C:/x", "a/../C:/x", "./a:b")),
    # The file is looked for, and the finding that it does not exist is held back where it is there. A backslash is a
    # character of a name, as this reader reads it on macOS and Linux
    "r.entry_points": Site(where=("",), suffix=".R", character=True, looks=True, on_disk=True, kind="HOLDS_NOTHING_BACK"),
    # The files whose sources the check of implicit globals follows
    "r.entry_points of the globals": Site(where=("",), suffix=".R"),
    # The file that may call source(): the entry is compared with the name of the file, letter by letter
    "r.entry_points of source()": Site(where=("",), suffix=".R", character=True, literal=True, kind="HOLDS_NOTHING_BACK",
                                       refused=tuple(form.text for form in FORMS if form.text[:2] == "./")),
}


def written(site: Site, form: Form) -> str:
    """The text as the site's file writes it"""
    return form.text + site.suffix if form.named else form.text


def _walk(start: str, steps: Sequence[str]) -> Optional[str]:
    """The place the steps lead to from the directory start; None when they lead above the project root"""
    at = [name for name in start.split("/") if name]
    for step in steps:
        if step == UP:
            if not at:
                return None
            at.pop()
        else:
            at.append(step)
    return "/".join(at)


def _directories(site: Site, where: str) -> List[str]:
    """The directories a relative text is tried from: its own, then those of also ("" the project root, any other a
    directory below its own)"""
    return list(dict.fromkeys([where] + [(where + "/" + name).strip("/") if name else "" for name in site.also]))


def expected(name: str, where: str, form: Form) -> FrozenSet[str]:
    """The places the form names at the site, written in where: one, none, or each of several readings"""
    site = SITES[name]
    named = expected_of(site, where, form)
    if named or site.otherwise is None:
        return named
    return frozenset([(where + "/" + site.otherwise).strip("/")])


def expected_of(site: Site, where: str, form: Form) -> FrozenSet[str]:
    """expected, before the reader goes on elsewhere (Site.otherwise)"""
    if form.text in site.refused:
        return frozenset()
    if form.absolute:
        steps = {"": None, "/": form.after_slash, "/\\": form.after_both}[site.strips]
        starts = [""] if site.strips_to_root else [where]
    else:
        steps = form.as_character if site.character and form.as_character is not None else form.steps
        starts = _directories(site, where)
        if site.only and not form.text.startswith(site.only) or site.literal and UP in steps \
                or site.no_backslash and "\\" in form.text:
            steps = None
    if steps is None:
        return frozenset()
    if site.first:
        steps = steps[:1]
    if steps and site.suffix:
        steps = tuple(steps[:-1]) + (steps[-1] + site.suffix,)
    places = [place for place in (_walk(start, steps) for start in starts) if place is not None]
    if site.within:
        places = [place for place in places if not where or place == where or place.startswith(where + "/")]
    return frozenset(places if site.every else places[:1])


def candidates(name: str, where: str, form: Form) -> Set[str]:
    """Every place some reading of the text could take it for, right or wrong: the text with its backslashes as
    separators (and, where they are characters, as those), below each directory of the site and below the root. A site
    that looks its answer up among known names is given these, so a wrong reading finds what it names"""
    site, found = SITES[name], set()
    text = written(site, form)
    for spelled in {text.replace("\\", "/")} | ({text} if site.character else set()):
        steps = [part for part in spelled.split("/") if part not in ("", ".")]
        for start in _directories(site, where) + [""]:
            found.add(_walk(start, steps))
    return found - {None, ""} - set(_directories(site, where))


def cells():
    """(site, directory, form) of every cell of the table"""
    return [(name, where, form) for name, site in SITES.items() for where in site.where for form in FORMS]


def cell_id(name: str, where: str, form: Form) -> str:
    return f"{name}|{where or 'root'}|{form.text}"
