"""
The class walk's report of a file (the design of methods per class, W4): the class records of a JavaScript,
TypeScript, Java, Kotlin, C#, Swift, PHP or C++ file by the parse that measures its function length (RD1: the same
parser and worker, the C++ pre-parse, the C# second parse of ts_directives), or the reason tree-sitter cannot read it
"""
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

from . import tree_sitter_parser
from .language_table import grammar_row
from .ts_class_walk import remembered_classes
from .ts_directives import _blanked, _consistent_records, _directives, _groups, copy_path
from .ts_kinds import UNREAD_TREE
from .ts_worker import TreeSitterFailure


class ClassReport(NamedTuple):
    """What tree-sitter's reading of a file gives the class walk: the records (None where it cannot read the file),
    the reason it cannot (tree_sitter_parser.function_lengths_unavailable's, or the worker's failure; None beside records
    None: the worker's answer does not carry the records, which core_class_methods says), and whether the tree holds
    an error node anywhere (a class can be lost in it whole); error_left: whether the reading of the file
    leaves an error, the tree's but for C#, whose reader is the two parses together (the lead's ruling NS3 B of
    2026-12-07: a file whose second tree is clean has lost no class)"""
    records: Optional[List[Dict]]
    reason: Optional[str]
    has_error: bool = False
    kinds: Optional[Tuple[str, ...]] = None  # JavaScript and TypeScript: the kinds of the same parse (js-kinds)
    error_left: bool = False


def class_method_report(file_path: str, content: str, parser=None) -> ClassReport:
    """The class records of a file of the seven languages by the parse that measures its function length (W4; RD1):
    the same parser, the C++ pre-parse, and for a C# class the first parse leaves incomplete the second parse of the
    copy with its directive lines blanked (ts_directives, under its group rule). The file is parsed whatever the regex
    rules declare in it (F16); a parse already made of the same text is not made again"""
    parser = parser or tree_sitter_parser.get_tree_sitter_parser()
    reason = tree_sitter_parser.function_lengths_unavailable(file_path, content, parser)
    if reason is not None:
        return ClassReport(None, reason)
    path = Path(file_path)
    parse_path = str(path.with_suffix(path.suffix.lower()))
    language = tree_sitter_parser.LANGUAGE_MAP.get(path.suffix.lower())
    remembered = remembered_classes(language or "", content, parse_path)
    if remembered is None:
        try:
            result = parser.parse_file(parse_path, content)
        except TreeSitterFailure as failure:
            return ClassReport(None, failure.reason)
        if result is None or result.class_records is None:
            return ClassReport(None, tree_sitter_parser.GRAMMAR_MISSING if result is None else None)
        remembered = (result.class_records, bool(result.has_error), result.unmeasured_kinds)
    records, has_error, kinds = remembered
    grammar = grammar_row(language)
    # as function length, the TSX grammar reads what JavaScript's cannot (the grammar rows' tsx_second_parse)
    if grammar is not None and grammar.tsx_second_parse and has_error:
        records, has_error, kinds = _tsx_parse(parser, path, content, remembered)
    error_left = has_error
    if grammar is not None and grammar.directive_second_parse and (
            has_error or any(record["incomplete"] for record in records)):
        records, error_left = _second_parse(parser, parse_path, content, records, has_error)
    return ClassReport([dict(record) for record in records], None, has_error,
                       None if kinds is None else tuple(kinds), error_left)


def _no_unread_error(parse: Tuple) -> bool:
    """Whether a parse (records, error, kinds) holds no error that ts_visit.holds_unread_error, the one place, calls
    unread: no error node at all, or its kinds named (ts_kinds_js.js_kinds names them only where holds_unread_error
    finds none and no form of JS_MISREADINGS is in the tree)"""
    _, has_error, kinds = parse
    return not has_error or (kinds is not None and UNREAD_TREE not in kinds)


def _tsx_parse(parser, path: Path, content: str, first: Tuple) -> Tuple:
    """A JavaScript file whose tree holds an error: the records and kinds of its TSX parse (the second parse of
    function length, ts_report._tsx_details) where that tree holds no unread error (_no_unread_error: a generator
    overload signature is a form, not an unread error), else the first parse's (records, error, kinds)"""
    tsx_path = str(path.with_suffix(".tsx"))
    remembered = remembered_classes("tsx", content, tsx_path)
    if remembered is None:
        try:
            result = parser.parse_file(tsx_path, content)
        except TreeSitterFailure:
            return first
        if result is None or result.class_records is None:
            return first
        remembered = (result.class_records, bool(result.has_error), result.unmeasured_kinds)
    return remembered if _no_unread_error(remembered) else first


def _second_parse(parser, parse_path: str, content: str, records: List[Dict],
                  has_error: bool) -> Tuple[List[Dict], bool]:
    """The records of a C# file whose tree holds an error, completed by the second parse of the copy with the
    directive lines blanked (ts_directives): a record of that parse that is complete and whose lines pass the group rule
    replaces the incomplete record of the same declaration (keyword, name, line), or is added where the first parse
    gave none (its error recovery lost the class whole); every other record of the first parse stays. With them,
    whether an error is left: the second tree's where it is made, else the first's (has_error)"""
    masked, spans = _directives(content)
    if not spans:
        return records, has_error
    try:
        result = parser.parse_file(copy_path(parse_path), _blanked(content, spans))
    except TreeSitterFailure:
        return records, has_error
    if result is None or getattr(result, "class_records", None) is None:
        return records, has_error
    groups = _groups(content, masked, spans)
    complete = [record for record in (getattr(result, "class_records", None) or []) if not record["incomplete"]]
    kept = _consistent_records([(record["line"], record["end_line"]) for record in complete], groups)
    second = {_key(record): record for record, keep in zip(complete, kept) if keep}
    chosen = [second.pop(_key(record), record) if record["incomplete"] else record for record in records]
    first = {_key(record) for record in records}
    chosen.extend(record for key, record in second.items() if key not in first)
    return sorted(chosen, key=lambda record: record["line"]), bool(result.has_error)


def _key(record: Dict) -> Tuple[str, str, int]:
    return record["keyword"], record["name"], record["line"]
