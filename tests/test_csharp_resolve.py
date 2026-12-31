"""C# resolution (csharp_resolve.py): the two steps _CsharpResolve._resolve hands on, the lookup of the remaining names
in one namespace (_link_names, a module function) and the file's own usings as written and as resolved (_own_usings)
(self-compliance design E-rest, section 5). The names are read through the module, so each test fails on its own; the
resolution itself is tested in tests/test_csharp_resolution.py."""
from headrace import csharp_resolve
from headrace.csharp_projects import CsharpProjectIndex, build_project_model

TYPES = {"App.Models": {"Order": ["a/Order.cs", "b/Order.cs"], "Line": ["a/Line.cs"], "Hidden": ["c/Hidden.cs"]}}


def _visible(path: str) -> bool:
    return not path.startswith("c/")


def test_the_remaining_names_a_namespace_declares_are_linked_to_the_files_the_importer_sees():
    """Planted change: a name linked to every file that declares it"""
    found = []
    linked = csharp_resolve._link_names(TYPES, "App.Models", "App.Models", {"Order", "Hidden", "Other"}, _visible,
                                        found)
    assert linked == {"Order"}
    assert found == [csharp_resolve.CsharpLink("App.Models", "App.Models", "Order", ("a/Order.cs", "b/Order.cs"))]


def test_the_links_of_a_namespace_are_added_in_name_order_whichever_side_is_smaller():
    """Planted change: the hits taken in the order of the set or of the table"""
    types = {"App": {name: [f"a/{name}.cs"] for name in ("Zeta", "Alpha", "Mid", "Beta", "Kappa")}}
    for remaining in ({"Zeta", "Alpha", "Mid"}, {"Zeta", "Alpha", "Mid", "Beta", "Kappa", "X", "Y"}):
        found = []
        assert csharp_resolve._link_names(types, "", "App", set(remaining), _visible, found) == remaining & {
            "Zeta", "Alpha", "Mid", "Beta", "Kappa"}
        assert [link.name for link in found] == sorted(remaining - {"X", "Y"})


def test_nothing_is_linked_without_a_table_or_without_remaining_names():
    found = []
    assert csharp_resolve._link_names(TYPES, "", "App.Other", {"Order"}, _visible, found) == set()
    assert csharp_resolve._link_names(TYPES, "", "App.Models", set(), _visible, found) == set()
    assert found == []


def test_the_own_usings_are_listed_once_as_written_and_as_resolved_from_their_namespace_block():
    """Planted change: a using resolved without the namespace block it is written in"""
    entries = [{"path": "a/Order.cs", "namespace": "App.Models", "classes": ["Order"]},
               {"path": "a/B.cs", "namespace": "App", "classes": ["B"]}]
    index = CsharpProjectIndex(build_project_model(None, ["a/Order.cs", "a/B.cs"]), entries)
    usings = ["Models", "System", "global:App.Models", "Models", "static:Models.Order"]
    own = index._own_usings("a/B.cs", usings, {0: "App", 3: "App", 4: "App"}, set(),
                            index.visible_projects(index.owner("a/B.cs")), False)
    assert own == [("Models", "App.Models"), ("System", "System"), ("global:App.Models", "App.Models"),
                   ("static:Models.Order", "static:App.Models.Order")]
