"""The MSBuild reader (msbuild.py): msbuild_facts hands the expat events to a _Reader, whose handlers collect the
properties and items of the evaluated groups; _conditions builds a frame's conditions from the root down, and
_refuse turns a DTD or entity declaration into a refusal (self-compliance design E-rest, section 5). The names are
read through the module, so each test fails on its own."""
import pytest

from headrace import msbuild


def test_refuse_raises_the_refusal_whatever_expat_passes():
    """Planted change: the handler returns instead of raising"""
    with pytest.raises(msbuild._Refused):
        msbuild._refuse("Project", None, None, False)
    with pytest.raises(msbuild._Refused):
        msbuild._refuse()


def test_the_conditions_are_built_from_the_nearest_built_ancestor_outermost_first():
    """Planted change: the pending conditions joined innermost first. Every conditioned element on the way is built
    once and linked to the one above it, so nested groups keep each condition once (repair line R-E, 16-6; before,
    only the leaf was built, as a tuple of every condition above it)"""
    root = [("a",), None, None]
    middle = [("b", "c"), root, None]
    leaf = [("d",), middle, None]
    assert msbuild._conditions(None) == ()
    assert msbuild._conditions(leaf) == ("a", "b", "c", "d")
    assert middle[2] == ("a", "b", "c") and root[2] == ("a",)
    assert leaf[2].parent is middle[2] and middle[2].parent is root[2]
    built = [("x",), None, msbuild.Conditions(("kept",), None)]
    assert msbuild._conditions([("y",), built, None]) == ("kept", "y")


def test_the_conditions_of_a_node_are_built_once():
    """Planted change: the built conditions not stored in the node"""
    node = [("a",), None, None]
    first = msbuild._conditions(node)
    assert node[2] == ("a",)
    assert msbuild._conditions(node) is first


def test_the_reader_starts_empty_and_has_no_instance_dictionary():
    reader = msbuild._Reader()
    assert (reader.stack, reader.properties, reader.items) == ([], [], [])
    assert (reader.sdk, reader.root, reader.text) == (False, None, None)
    assert not hasattr(reader, "__dict__")


def test_in_group_needs_the_parent_to_be_an_evaluated_group_of_that_kind():
    """Planted change: a group below a Target counted as evaluated"""
    reader = msbuild._Reader()
    reader.stack[:] = [("Project", 0, None), ("ItemGroup", 0, None), ("Compile", 0, None)]
    assert reader.in_group("ItemGroup") and not reader.in_group("PropertyGroup")
    reader.stack[:] = [("Project", 0, None), ("ItemGroup", 1, None), ("Compile", 1, None)]
    assert not reader.in_group("ItemGroup")
    reader.stack[:] = [("Project", 0, None), ("ItemGroup", 0, None)]
    assert not reader.in_group("ItemGroup")


def test_the_handlers_collect_a_property_and_an_item_with_their_conditions():
    """Planted change: the property's text kept without stripping"""
    reader = msbuild._Reader()
    reader.start("Project", {"Sdk": "Microsoft.NET.Sdk"})
    reader.start("PropertyGroup", {"Condition": "'$(A)' == '1'"})
    reader.start("RootNamespace", {})
    reader.characters("  App")
    reader.characters(".Core \n")
    reader.end("RootNamespace")
    reader.end("PropertyGroup")
    reader.start("ItemGroup", {})
    reader.start("Compile", {"Include": "a.cs", "Condition": "'$(B)' == '2'"})
    reader.end("Compile")
    reader.end("ItemGroup")
    reader.end("Project")
    assert (reader.root, reader.sdk, reader.stack, reader.text) == ("Project", True, [], None)
    assert reader.properties == [("RootNamespace", "App.Core", ("'$(A)' == '1'",))]
    assert reader.items == [("Compile", {"Include": "a.cs"}, ("'$(B)' == '2'",))]


def test_an_sdk_element_or_import_directly_in_the_project_marks_it_sdk_style():
    """Planted change: an Sdk element read at any depth"""
    for name, attributes in (("Sdk", {"Name": "X"}), ("Import", {"Sdk": "X", "Project": "p"})):
        reader = msbuild._Reader()
        reader.start("Project", {})
        assert reader.sdk is False
        reader.start(name, attributes)
        assert reader.sdk is True
    reader = msbuild._Reader()
    reader.start("Project", {})
    reader.start("Target", {})
    reader.start("Sdk", {})
    assert reader.sdk is False


def test_a_group_nested_in_a_group_of_its_kind_is_descended_into():
    """Planted change: the nested group recorded as an item"""
    reader = msbuild._Reader()
    for name in ("Project", "ItemGroup", "ItemGroup", "Compile"):
        reader.start(name, {"Include": "b.cs"} if name == "Compile" else {})
    assert reader.items == [("Compile", {"Include": "b.cs"}, ())]


def test_msbuild_facts_reads_the_evaluated_groups_and_skips_a_target():
    data = (b'<Project Sdk="Microsoft.NET.Sdk"><Choose><When Condition="c1"><PropertyGroup><A>1</A>'
            b'</PropertyGroup></When><Otherwise><ItemGroup><Compile Include="o.cs"/></ItemGroup></Otherwise>'
            b'</Choose><Target Name="T"><PropertyGroup><B>2</B></PropertyGroup></Target></Project>')
    facts = msbuild.msbuild_facts(data)
    assert facts == msbuild.MsbuildFacts(True, [("A", "1", ("c1",))],
                                         [("Compile", {"Include": "o.cs"}, (msbuild._OTHERWISE,))])


def test_msbuild_facts_refuses_what_is_not_a_project_or_holds_a_declaration():
    """Planted change: the DOCTYPE handler of the parser left unset (the byte check cannot see UTF-16). The model
    raises; the one load makes each a refusal, said (msbuild._load)"""
    from xml.parsers.expat import ExpatError
    with pytest.raises(msbuild.NotAProject):
        msbuild.msbuild_facts(b"<Other/>")
    with pytest.raises(ExpatError):
        msbuild.msbuild_facts(b"<Project>")
    with pytest.raises(msbuild.DeclaresEntities):
        msbuild.msbuild_facts(b'<!DOCTYPE p><Project/>')
    hidden = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE Project []><Project/>'.encode("utf-16")
    with pytest.raises(msbuild.DeclaresEntities):
        msbuild.msbuild_facts(hidden)
    assert msbuild.msbuild_facts('<?xml version="1.0" encoding="UTF-16"?><Project/>'.encode("utf-16")) == \
        msbuild.MsbuildFacts(False, [], [])
