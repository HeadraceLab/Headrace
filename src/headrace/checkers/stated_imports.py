"""Stated imports - the line of an entry of `import_roots` or `installed_names` that took a Python import away from the
answer it has without the entry (ledger row C07-5; the designer, 2026-12-28: "A line for each entry that removes something,
naming the entry, the first import and file and how many more there are, is the visibility that makes the key honest").

Three kinds of line: an entry took the project file, or the layer, that the import has without it; an installed name has
no effect on an import that has a file or a layer; and two stated roots hold the module, so that the order of the entries
decides. The uses of a file are taken from its imports as the layer check reads them, whether or not a layer or a package
rule judges the file, and stand on one record for each entry (StatedCut). A result over many files joins the records of its
files into one for each entry (joined_records). A line moves no verdict, and no exemption takes it out."""
import posixpath
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

from ..language_table import read_by_ast
from ..result_notes import STATED_RULES, Cut
from ..visible import bounded_names, noun_for, visible
from .base import language_for_path
from .dependency_context import LOOKS_FOR, TAKES
from .path_globs import normalize_name

CHECKS = ("dependency", "dependency_cycle")  # KIND names: the checks layer cannot import the table (core_findings)
TAKEN, NO_EFFECT, TWO_FILES = "taken", "no effect", "two files"
_LEAD = {TAKEN: "`{entry}` (rules file): ", NO_EFFECT: "`{entry}` has no effect on ", TWO_FILES: "`{entry}` (rules file): "}


class Use(NamedTuple):
    """One import (one name of one module, on one line of one importing file) that an entry decided"""
    file: str
    line: int
    module: str  # the preferred reading: from pkg import name is pkg.name
    shown: str  # the import as the messages show it
    kind: str
    entry: str  # "installed_names: redis"
    fate: str  # what became of it, in the words of the line
    fits: str = ""  # a further file that another stated root holds, where fate does not name it

    def place(self) -> str:
        return f"{self.file}:{self.line}" if self.line else f"asked for {self.file}"


class StatedCut(Cut):
    """The record of the uses of one entry: a Cut of the cause stated, with the uses beside its fields, so that the records
    of several files can be joined"""
    uses: Tuple[Use, ...] = ()


def _record(uses: Sequence[Use], each: bool) -> StatedCut:
    """The record of uses of one kind and one entry, in path and line order; each: whether the line names every import (the
    imports of a change), within the usual bound"""
    uses = sorted(uses, key=lambda use: (use.file, use.line, use.module))
    first, others = uses[0], uses[1:]
    words = f"{_LEAD[first.kind].format(entry=first.entry)}`{first.shown}` ({first.place()})"
    words += f"{':' if first.kind == NO_EFFECT else ''} {first.fate}" + (f"; {first.fits} fits too" if first.fits else "")
    if not others:
        words += "; no other import"
    else:
        words += f"; {len(others)} more {noun_for(len(others), 'import')} likewise"
        if each:
            words += ": " + bounded_names([visible(use.place()) for use in others])
        second = next((use for use in others if use.fits), None) if not first.fits else None
        if second is not None:
            words += f"; for `{second.shown}` ({second.place()}) {second.fits} fits too"
    made = StatedCut(cause="stated", rule=first.entry.partition(":")[0], words=words, checks=CHECKS,
                     files=tuple(dict.fromkeys(use.file for use in uses)))
    made.uses = tuple(uses)
    return made


def records(uses: Iterable[Use], each: bool = False) -> List[StatedCut]:
    """One record for each entry and kind of line, in the order of the first uses"""
    grouped: Dict[Tuple[str, str], List[Use]] = {}
    once: Dict[Tuple, Use] = {}  # an import that the check of its file and the step of the cycles both name
    for use in uses:
        once.setdefault((use.file, use.line, use.module, use.kind, use.entry), use)
    for use in sorted(once.values(), key=lambda use: (use.file, use.line, use.module, use.entry)):
        grouped.setdefault((use.kind, use.entry), []).append(use)
    return [_record(held, each) for held in grouped.values()]


def joined_records(cuts: Iterable, each: bool = False) -> List[StatedCut]:
    """The records of one run over the files whose records these are: one for each entry and kind"""
    return records((use for cut in cuts for use in getattr(cut, "uses", ())), each)


def is_stated(cut) -> bool:
    return cut.rule in STATED_RULES


def restated(notes: Iterable[str], cuts: Iterable, each: bool = False) -> List:
    """notes (the lines of a run) with the lines of the records cuts of single files replaced, where the first stood, by
    those of the run's own records (joined_records)"""
    held = list(cuts)
    single = {record.line() for record in held if is_stated(record)}
    whole = [record.line() for record in joined_records(held, each)]
    found: List = []
    for note in notes:
        if str(note) in single:
            found += whole
            whole = []
        else:
            found.append(note)
    return found


def name_each(result, each: bool = True) -> None:
    """The lines and the records of the stated entries in the result of one file, made again: one for each entry, of the
    imports of the file and those the step of the cycles named; each: naming every import (a change: check <file> --base)"""
    cuts = list(result.skips)
    result.skipped_checks = restated(result.skipped_checks, cuts, each)
    result.skips = [record for record in cuts if not is_stated(record)] + joined_records(cuts, each)


# ---------- the uses of one file ----------

def uses_of_file(checker, rel: str, tree, project_map: Optional[Dict]) -> List[Use]:
    """The uses of the stated entries by the imports of a Python file (its syntax tree), with the checker of its layers"""
    ctx = checker._context(project_map, rel, tree)
    if not ctx.python_places.stated:
        return []
    found: Dict[Tuple, Use] = {}  # each name of a from import counts for itself: another entry may decide each
    for line, choices, shown in sorted(checker._python_imports(tree), key=lambda each: each[0]):
        if not choices[-1].startswith("."):
            for use in _uses(checker, ctx, rel, line, choices, shown):
                found.setdefault((use.kind, use.entry, use.line, use.module), use)
    return list(found.values())


def records_of_target(checker, source: str, target: str, project_map: Optional[Dict]) -> List[StatedCut]:
    """The records of what the entries make of one Python dependency that is asked about (check_dependency), read as
    DependencyChecker.layer_of_import reads it; [] for another language and where nothing is stated"""
    from .dependency import target_choices
    from .package_names import check_operation
    source = normalize_name(source)
    if not read_by_ast(language_for_path(source, checker.languages) or checker.language) or target.startswith("."):
        return []
    with check_operation():
        ctx, choices = checker._context(project_map, source), target_choices(target)
        if not ctx.python_places.stated:
            return []
        if checker._names_a_directory(ctx, source, choices):
            choices = choices[:1]
        return records(_uses(checker, ctx, source, 0, choices, target))


# ---------- the uses that keep a cycle open ----------

def without_entries(checker, project_map: Dict) -> Dict:
    """Scan results as a scan gives them where no entry is stated: each Python import recorded as the module that it names
    then (python_scan.recorded_imports)"""
    before = checker._context(project_map).without_statement
    named: Dict[Tuple, str] = {}  # which file an import loads depends on the importer's directory alone

    def module_of(importer: str, choices: Sequence[str]) -> str:
        key = (posixpath.dirname(importer), *choices)
        if key not in named:
            named[key] = next((module for module in choices if before.resolver.resolve(importer, module) in before.files),
                              choices[-1])
        return named[key]
    imports = dict(project_map["imports"])
    for path, candidates in project_map["python_import_candidates"].items():
        imports[path] = list(dict.fromkeys(module_of(path, choices) for choices in candidates))
    # a list of files of its own: the checkers keep the context of scan results by it (_context)
    return {**project_map, "files": list(project_map["files"]), "imports": imports, "python_start": None}


def _recorded(info) -> List[Tuple[int, List[str], str]]:
    """The imports of a Python file from its scan entry, as _python_imports gives them from its text; one that is no from
    import with names (import a, from a import *) is shown by its module alone, since the entry does not tell the two apart"""
    lines = list(info.import_lines or ()) or [0] * len(info.imports)
    found, done = [], 0
    for index, count, module, names in info.from_imports or ():
        found += [(lines[at], [info.imports[at]], info.imports[at]) for at in range(done, index)]
        prefix = module if module.endswith(".") else f"{module}."
        found += [(lines[index], [prefix + name, module], f"from {module} import {name}") for name in names]
        done = index + count
    return found + [(lines[at], [info.imports[at]], info.imports[at]) for at in range(done, len(info.imports))]


def uses_of_edges(core, after: Dict, infos: Dict, files: set, layers: set) -> List[Use]:
    """The uses that took one of these edges away: files, (importing file, file); layers, (layer, layer); infos, the scan
    entries of the files of after"""
    found: List[Use] = []
    sources, from_layers = {source for source, _ in files}, {source for source, _ in layers}
    for rel in sorted(infos):
        layer = core.dep_checker.layer_of(rel) if layers else None
        if not read_by_ast(infos[rel].language) or rel not in sources and layer not in from_layers:
            continue
        checker = core.checker_for(rel)
        ctx = checker._context(after)
        for line, choices, shown in _recorded(infos[rel]):
            said = None if choices[-1].startswith(".") else ctx.python_places.compared(rel, choices)
            if said is not None and ((rel, said.main) in files or layer in from_layers and (
                    layer, checker._classify_choices(ctx.without_statement, rel, choices, "python")) in layers):
                found += [use for use in _uses(checker, ctx, rel, line, choices, shown) if use.kind == TAKEN]
    return found


def _uses(checker, ctx, rel: str, line: int, choices: Sequence[str], shown: str) -> List[Use]:
    said = ctx.python_places.compared(rel, choices)
    if said is None:
        return []
    before = ctx.without_statement
    same = said.main is not None and said.file == said.main  # then the name may still lie at another path (from pkg import name)
    layer = "unknown" if said.main and not same else checker._classify_choices(before, rel, choices, "python")
    path = None if said.main or layer == "unknown" else _path_of(checker, before.python_places, choices[::-1], layer)
    found = []

    def use(kind: str, entry: str, fate: str, fits: str = "") -> None:
        found.append(Use(rel, line, choices[0], shown, kind, entry, fate, fits))
    if said.stop is not None and (said.main or path or checker._judged_above(ctx, rel, choices)):
        use(NO_EFFECT, said.stop.entry, said.stop.words())
    if not said.decided:
        return found
    others = [file for _, file in said.others]
    if same and layer != "unknown" and said.name.below and checker._classify_choices(ctx, rel, choices, "python") != layer:
        key, root = said.name.entry
        now = posixpath.join(root, choices[0].replace(".", "/")) + ".py"
        old = _path_of(checker, before.python_places, choices, layer)
        not_as = f"at {old}" if old else f"read as {said.main}"
        use(TAKEN, f"{key}: {root or '.'}", f"is looked for at {now} and not {not_as}", others[0] if others else "")
        return found
    taken = said.main is not None and said.file != said.main or (
        path is not None and checker._classify_choices(ctx, rel, choices, "python") != layer)
    key, entry = said.entry
    gone = None if taken else checker._place_gone(ctx, rel, choices, others)  # a place above the importing file
    if not taken and gone is None:
        if others:
            entries = ", ".join(root or "." for root in (entry, *(root for root, _ in said.others)))
            use(TWO_FILES, f"{key}: {entries}", f"is read as {said.file}, by the root written first", others[0])
        return found
    old, followed = said.main or path, bool(said.main)
    if gone is not None:
        old, followed = f"{gone.path}/" if gone.does == TAKES else gone.path, gone.does != LOOKS_FOR
    if said.installed:
        fate = f"is taken for the installed package and not {'for' if followed else 'looked for at'} {old}"
        use(TAKEN, f"{key}: {entry}", fate)
        return found
    now = f"is read as {said.file}" if said.file else f"is looked for at {said.path}"
    if others:
        now += ", by the root written first,"
    not_as = (f"read as {old}" if followed else f"at {old}") if not said.file else (
        f"as {old}" if followed else f"looked for at {old}")
    also = old in others
    fits = next((file for file in others if file != old), "")
    use(TAKEN, f"{key}: {entry or '.'}", f"{now} and not {not_as}" + (", which fits too" if also else ""), fits)
    return found


def _path_of(checker, places, choices: Sequence[str], layer: str) -> str:
    """The path at which a module that is not written has its layer without the statement: that of the first of choices, in
    their order, that lies in the layer, else the first of the first; "" where its first name stands neither at the project's
    top nor below src/"""
    for module in choices:
        for path in places.unwritten(module):
            if checker._get_layer(path) == layer:
                return path
    return next(iter(places.unwritten(choices[0])), "")
