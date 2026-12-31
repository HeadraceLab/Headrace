"""Linear time of the C# project index (review finding 30): the referenced-names join tests each name against the
declared types of a namespace, the smaller side first; a project's global usings are joined into one table once per
project, so a file costs its referenced names, not its names times the project's global usings; the project files are
listed once per directory and each file's project found through a chain worked out once per directory; the Compile
Remove patterns are compiled once per project; the reader streams a one-line project file of thousands of items, and
carries per open element the count of its ancestors that are not evaluated and conditions built once from its
parent's (nested groups, items under deep conditions); the files of one type name are listed without a membership
test.
Four times the input in at most eight times the time, the fastest of five runs, the baseline counted as at least
100 milliseconds (the reference closure, computed once per project, is pinned by a count in
test_csharp_project_references.py)."""
from pathlib import Path

from headrace.csharp_projects import CsharpProjectIndex, build_project_model
from headrace.msbuild import msbuild_facts
from _timing import fastest_and_result as _best


def _ratio(small: float, large: float, what: str) -> None:
    assert large < 8 * max(small, 0.1), f"{what}: {large:.3f}s for four times the input, {small:.3f}s"


def _synthetic(count: int):
    """count files App.M<i>/C<i> in one project, each using the next namespace and referencing its type, a type of
    a type of an enclosing namespace and Shared; a GlobalUsings.cs with count global usings (one line), so a cost of
    names times global usings is quadratic"""
    entries, imports = [], {}
    for i in range(count):
        path = f"src/M{i}/C{i}.cs"
        entries.append({"path": path, "namespace": f"App.M{i}", "top_level_types": [f"App.M{i}.C{i}", f"App.M{i}.D{i}"],
                        "referenced_names": [f"C{(i + 1) % count}", "Shared", f"G{i % 50}"]})
        imports[path] = [f"App.M{(i + 1) % count}", "System.Linq"]
    entries.append({"path": "src/Shared.cs", "namespace": "App", "top_level_types": ["App.Shared"],
                    "referenced_names": []})
    imports["src/Shared.cs"] = []
    entries.append({"path": "src/GlobalUsings.cs", "namespace": "", "top_level_types": [], "referenced_names": []})
    imports["src/GlobalUsings.cs"] = [f"global:App.M{j}" for j in range(count)]
    for k in range(50):
        entries.append({"path": f"src/G/G{k}.cs", "namespace": f"App.M{k * 4}", "top_level_types": [f"App.M{k * 4}.G{k}"],
                        "referenced_names": []})
        imports[f"src/G/G{k}.cs"] = []
    model = {"projects": {"": {"name": "App", "references": [], "test": False, "global_usings": []}},
             "files": {entry["path"]: "" for entry in entries}}
    return model, entries, imports


def _resolve(count: int):
    model, entries, imports = _synthetic(count)

    def run():
        index = CsharpProjectIndex(model, entries, imports)
        return [(index.targets(using, path), index.implicit_targets(path)) for path, usings in imports.items()
                for using in usings[:1]]

    return _best(run)


def test_resolution_takes_linear_time_in_the_files_and_the_global_usings():
    """Mutant: look every name up in every global using of the project, per file"""
    small, _ = _resolve(750)
    large, found = _resolve(3000)
    assert found[0] == (["src/M1/C1.cs"], ["src/G/G0.cs", "src/Shared.cs"])
    assert large < 4.0, f"{large:.2f}s"
    _ratio(small, large, "resolution")


def _tree(root: Path, count: int) -> list:
    """count .cs files in count / 10 directories, four levels deep, below count / 50 projects, each with Compile
    Remove patterns"""
    paths = []
    for p in range(count // 50):
        project = root / f"src/P{p}"
        project.mkdir(parents=True, exist_ok=True)
        removes = "".join(f'<Compile Remove="Old{k}\\**" />' for k in range(20))
        (project / f"P{p}.csproj").write_text(f'<Project Sdk="Microsoft.NET.Sdk"><ItemGroup>{removes}'
                                              f'</ItemGroup></Project>', encoding="utf-8")
        for d in range(5):
            directory = project / f"a{d}/b/c"
            directory.mkdir(parents=True, exist_ok=True)
            for f in range(10):
                (directory / f"F{f}.cs").write_text("class F { }\n", encoding="utf-8")
                paths.append(f"src/P{p}/a{d}/b/c/F{f}.cs")
    return paths


def test_the_project_model_takes_linear_time_in_the_files(tmp_path):
    """Mutants: list the directories per file; compile the Compile Remove patterns per file"""
    small_paths = _tree(tmp_path / "small", 750)
    large_paths = _tree(tmp_path / "large", 3000)
    small, _ = _best(lambda: build_project_model(tmp_path / "small", small_paths))
    large, model = _best(lambda: build_project_model(tmp_path / "large", large_paths))
    assert len(model["files"]) == 3000 and model["files"]["src/P3/a1/b/c/F2.cs"] == "src/P3"
    _ratio(small, large, "project model")


def test_a_one_line_project_file_of_thousands_of_items_reads_in_linear_time():
    def text(count: int) -> bytes:
        items = "".join(f'<Using Include="App.N{i}" /><PackageReference Include="P{i}" />' for i in range(count))
        return f'<Project Sdk="Microsoft.NET.Sdk"><ItemGroup>{items}</ItemGroup></Project>'.encode()

    small_text, large_text = text(2500), text(10000)
    assert len(large_text) < 1 << 20
    small, _ = _best(lambda: msbuild_facts(small_text))
    large, facts = _best(lambda: msbuild_facts(large_text))
    assert len(facts.items) == 20000
    _ratio(small, large, "reader")


def _same_name(count: int):
    """count entries, each declaring App.Dup (one fully qualified name), in one project; half of them without
    top_level_types, whose classes repeat the name (a type declared in both branches of an #if)"""
    entries = []
    for i in range(count):
        entry = {"path": f"src/D{i}.cs", "namespace": "App", "referenced_names": []}
        if i % 2:
            entry["classes"] = ["Dup", "Dup"]
        else:
            entry["top_level_types"] = ["App.Dup"]
        entries.append(entry)
    model = {"projects": {"": {"name": "App", "references": [], "test": False, "global_usings": []}},
             "files": {entry["path"]: "" for entry in entries}}
    return _best(lambda: CsharpProjectIndex(model, entries))


def test_entries_declaring_one_name_index_in_linear_time():
    """RB-6: the files of a (namespace, name) are gathered without a list membership test per file, and a name an
    entry's classes repeat lists the file once; mutant: test membership in the list"""
    small, _ = _same_name(8000)
    large, index = _same_name(32000)
    files = index._types["App"]["Dup"]
    assert len(files) == 32000 and len(set(files)) == 32000
    assert index.locate("App.Dup", "src/Other.cs")[:2] == ["src/D0.cs", "src/D1.cs"]
    _ratio(small, large, "entries of one name")


def _reader_ratio(text, small_count: int, large_count: int, what: str):
    small_text, large_text = text(small_count), text(large_count)
    assert len(large_text) < 1 << 20, len(large_text)
    small, _ = _best(lambda: msbuild_facts(small_text))
    large, facts = _best(lambda: msbuild_facts(large_text))
    _ratio(small, large, what)
    return facts


def test_nested_groups_read_in_linear_time():
    """RB-4: whether an element lies directly in an evaluated group is a running count of the ancestors that are not
    evaluated, not a walk over the stack per element; mutant: test every ancestor per element"""
    def items(depth: int) -> bytes:
        return (b'<Project><ItemGroup><Compile Include="A.cs" />' + b"<ItemGroup>" * depth + b"</ItemGroup>" * depth
                + b"</ItemGroup></Project>")

    def properties(depth: int) -> bytes:
        return (b"<Project><PropertyGroup><X>1</X>" + b"<PropertyGroup>" * depth + b"</PropertyGroup>" * depth
                + b"</PropertyGroup></Project>")

    facts = _reader_ratio(items, 10000, 40000, "nested item groups")
    assert [item[0] for item in facts.items] == ["Compile"]
    facts = _reader_ratio(properties, 8000, 32000, "nested property groups")
    assert [prop[0] for prop in facts.properties] == ["X"]


def test_items_under_deep_conditions_read_in_linear_time():
    """RB-4: d nested conditioned When elements, then d items: the conditions of a frame are built once, from its
    parent's, when an item or property first needs them; d nested conditioned When elements without items cost no
    conditions at all; mutants: build the conditions from the whole stack per item, or copy them on every push"""
    def text(depth: int) -> bytes:
        whens = b"".join(b"<When Condition=\"'$(C%d)' == '1'\">" % i for i in range(depth))
        items = b'<Compile Include="A.cs" />' * depth
        return (b"<Project><Choose>" + whens + b"<ItemGroup>" + items + b"</ItemGroup>" + b"</When>" * depth
                + b"</Choose></Project>")

    facts = _reader_ratio(text, 2000, 8000, "items under deep conditions")
    assert len(facts.items) == 8000
    assert facts.items[-1][2] == tuple(f"'$(C{i})' == '1'" for i in range(8000))

    def bare(depth: int) -> bytes:
        return (b"<Project><Choose>" + b"".join(b"<When Condition=\"'$(C%d)' == '1'\">" % i for i in range(depth))
                + b"</When>" * depth + b"</Choose></Project>")

    # A file this small reads in milliseconds: forty reads per measurement lift the baseline above the floor
    small_text, large_text = bare(1500), bare(6000)
    small, _ = _best(lambda: [msbuild_facts(small_text) for _ in range(40)])
    large, _ = _best(lambda: [msbuild_facts(large_text) for _ in range(40)])
    _ratio(small, large, "deep conditions without items")
