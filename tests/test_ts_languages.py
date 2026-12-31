"""The per-language tables of the tree-sitter parser (ts_languages.py). The declaration-level containers,
_TS_CONTAINER_TYPES, live here with the other per-language tables; the walk (ts_visit) and the parser module
(tree_sitter_parser) offer the very same object, and the walk binds it by assignment, so that its method call on the
table keeps the bytecode it had (Python 3.12 compiles a method call on a name bound by an import in another form)."""
import symtable

from _split import defined_names

from headrace import tree_sitter_parser, ts_languages, ts_visit

LANGUAGES = {"java", "c_sharp", "cpp"}


def test_the_container_table_is_defined_here_for_java_csharp_and_cpp():
    """Planted change: the table left in ts_visit"""
    assert "_TS_CONTAINER_TYPES" in defined_names(ts_languages.__file__)
    assert set(ts_languages._TS_CONTAINER_TYPES) == LANGUAGES
    assert all(isinstance(types, frozenset) for types in ts_languages._TS_CONTAINER_TYPES.values())


def test_the_walk_and_the_parser_module_offer_the_same_table():
    """Planted change: a copy of the table in ts_visit"""
    table = ts_languages._TS_CONTAINER_TYPES
    assert ts_visit._TS_CONTAINER_TYPES is table and tree_sitter_parser._TS_CONTAINER_TYPES is table


def test_a_few_container_types_of_each_language():
    """Planted change: the C++ friend declarations no longer a container"""
    table = ts_languages._TS_CONTAINER_TYPES
    assert {"program", "class_body", "enum_body_declarations"} <= table["java"]
    assert {"compilation_unit", "declaration_list", "preproc_region"} <= table["c_sharp"]
    assert {"translation_unit", "template_declaration", "friend_declaration", "field_declaration"} <= table["cpp"]
    assert "compound_statement" not in table["cpp"]


def test_the_walk_binds_the_table_by_assignment_not_by_an_import():
    """Planted change: the table imported into ts_visit by name"""
    with open(ts_visit.__file__, encoding="utf-8") as handle:
        name = symtable.symtable(handle.read(), ts_visit.__file__, "exec").lookup("_TS_CONTAINER_TYPES")
    assert name.is_assigned() and not name.is_imported()
