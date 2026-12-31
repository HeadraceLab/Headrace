"""One rule for a path written in a file of the project, at every reader and every level (K2 line 3; design K2, 2.2:
"None when it is absolute in any spelling (POSIX /, a drive, UNC, \\\\), or climbs above the root").

project_paths holds it in three functions, and a fourth for one kind of reader. absolute_as_written is the one
definition of an absolute text: a leading /, a leading backslash, or one letter and a colon. join_made makes a name of
the project from a directory and a path that was judged already, or that a model made: it asks nothing of the text, only
that the place stays below the root.
join_written is the first and then the second. All three answer by the text alone, so alike on every host. A site asks
with the text as written, before it joins, cuts or normalises it; what it made goes to join_made. drive_on_this_host is
for the readers that look for a file at the place (the chain of lints, extends and references of a tsconfig.json, a C#
ProjectReference, r.entry_points): whether this system reads a part of the place as a drive, as Windows does.

The table asks every reader for every form of tests/_written_paths.py at the root and below it, and compares the answer
with that module's oracle, which walks the steps of the form and uses no function of the product. MOVES of
tests/_written_paths_moves.py is the written list of the cells whose answer differs from main 60129f6f, by kind, with
main's answer: those cells, and no others, are red on main."""
import ast
import importlib
import json
import ntpath
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from _swift_xcode import FRAMEWORK, _file, _group, _listed, _object, _project, _ref, _target
from _written_paths import BY_TEXT, SITES, candidates, cell_id, cells, expected, written
import _written_paths_moves as moves
from _written_paths_moves import MOVES
from headrace import (Headrace, config_layers, config_python_start, cpp_index, csharp_projects, go_modules, js_aliases, js_workspaces,
                      php_composer, project_map, project_paths, rust_ancestor_globs, rust_crates, rust_lints,
                      rust_module_index, swift_package_files, swift_packages, swift_xcode)
from headrace.checkers import r_structure
from headrace.checkers.coverage import TestCoverageChecker
from headrace.checkers.naming import NamingChecker
from headrace.r_packages import RPackageIndex

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"


# --- how each site is asked: (tmp_path, the text as its file writes it, the directory, the known names) -> places -----

def _some(*places):
    return {place for place in places if place is not None}


def _swift_target(directory, **fields):
    record = {"kind": "target", "dependencies": [], **fields}
    targets = swift_packages._package_targets(Path("no-such-root"), directory, {"targets": {"T": record}}, set())
    return targets["T"].record


def _swift_path(tmp_path, text, where, known):
    path = _swift_target(where, path=text)["path"]   # Sources/T, its default directory, where the text names nothing
    return {"" if path == "." else path}


def _swift_items(key):
    def ask(tmp_path, text, where, known):
        package, _, target = where.rpartition("/")
        return set(_swift_target(package, path=target, **{key: [text]})[key])
    return ask


def _swift_local(tmp_path, text, where, known):
    record = {}
    swift_package_files._note_local_dependencies(record, where, {"local_dependencies": [("n", text)]}, known)
    return set(record.get("local_dependencies") or ())


def _xcode_place(where):
    """(the directory of the .xcodeproj, the path of the group the text stands in, None for none)"""
    parts = [part for part in where.split("/") if part]
    return ("D" if "D" in parts else ""), ("G" if "G" in parts else None)


def _xcode(objects, project_dir=""):
    """The App target of a project file whose main group holds the group OUTER"""
    text = _file(_object("PROJECT", "PBXProject", mainGroup="MAIN", projectDirPath=project_dir, targets=["APP"]),
                 _target("APP", "App", phases=["PHASE"], groups=["SYNC"]), _group("MAIN", ["OUTER"]), *objects,
                 *_listed(["FILE"]))
    return swift_xcode.read_pbxproj(text)["targets"]["App"]


def _placed(directory, paths):
    return _some(*(swift_package_files._in_project(directory, path) for path in paths))


def _above(places, name):
    """The directories that hold the file name, of places"""
    assert all(place == name or place.endswith("/" + name) for place in places)
    return {place[:-len(name) - 1] if place != name else "" for place in places}


def _xcode_file(tmp_path, text, where, known):
    directory, group = _xcode_place(where)
    return _placed(directory, _xcode([_group("OUTER", ["FILE"], path=group), _ref("FILE", text)])["files"])


def _xcode_group(tmp_path, text, where, known):
    directory, group = _xcode_place(where)
    found = _xcode([_group("OUTER", ["INNER"], path=group), _group("INNER", ["FILE"], path=text),
                    _ref("FILE", "x.swift")])
    return _above(_placed(directory, found["files"]), "x.swift")


def _xcode_folder(tmp_path, text, where, known):
    directory, group = _xcode_place(where)
    found = _xcode([_group("OUTER", ["SYNC"], path=group),
                    _group("SYNC", [], path=text, isa="PBXFileSystemSynchronizedRootGroup")])
    return _placed(directory, found["folders"])


def _xcode_project_dir(tmp_path, text, where, known):
    found = _xcode([_group("OUTER", []), _ref("FILE", "x.swift", tree="SOURCE_ROOT")], project_dir=text)
    return _above(_placed(where, found["files"]), "x.swift")


def _xcode_member(tmp_path, text, where, known):
    return _some(swift_xcode._member("Folder", text))


_EVERY_FILE = SimpleNamespace(regular=lambda rel: True, _log=lambda message: None)


def _ts_paths(tmp_path, text, where, known):
    rows = js_aliases._table({"base_url": None, "paths_dir": where, "paths": {"@/*": [text]}})
    return set(rows[0][1])


def _ts_paths_beside(tmp_path, text, where, known):
    options = js_aliases._own_options({"compilerOptions": {"baseUrl": text, "paths": {"@/*": ["target"]}}}, where)
    return _above(js_aliases._table(options)[0][1], "target")


def _json_imports(tmp_path, text, where, known):
    reader = SimpleNamespace(regular=lambda rel: True, data=lambda rel, lenient: {"imports": {"#a": text}})
    return set(js_aliases._imports(reader, where)[0][1])


def _js_import(tmp_path, text, where, known):
    index = js_aliases.JsAliasIndex({"configurations": {"": {"paths": [], "base_url": where}}})
    return {path for path, _ in index.steps(text, "main.ts")}


def _js_import_by_pattern(tmp_path, text, where, known):
    target = where + "/*" if where else "*"
    index = js_aliases.JsAliasIndex({"configurations": {"": {"paths": [["*", [target]]]}}})
    return {path for path, _ in index.steps(text, "main.ts")}


def _js_import_of_a_package(tmp_path, text, where, known):
    """The name of the package the import names, of a workspace whose one package has the import's first part as name"""
    name = text.split("/")[0]
    index = js_workspaces.JsWorkspaceIndex({"roots": {"": {}}, "packages": {"p": {"name": name, "root": ""}}})
    return {name} if index.package_of(text, "main.ts") is not None else set()


def _js_package(key):
    def ask(tmp_path, text, where, known):
        record = {"name": "p", "root": "", "entries": [], "exports": {}}
        record[key] = [text] if key == "entries" else {".": [text]}
        index = js_workspaces.JsWorkspaceIndex({"roots": {"": {}}, "packages": {where: record}})
        return {index._package_bases(where, "")[0]}   # what an import of the package is tried as first
    return ask


def _js_glob(tmp_path, text, where, known):
    return set(filter(js_workspaces._names([text]), known))


def _js_glob_out(tmp_path, text, where, known):
    return set(known) - set(filter(js_workspaces._names(["**", "!" + text]), known))


def _csharp_reference(tmp_path, text, where, known):
    """The directory of the project file p.csproj that the reference sends the model to read"""
    pending, include = [], (text if text[-1] in "/\\" else text + "/") + "p.csproj"
    csharp_projects._project_items([("ProjectReference", {"Include": include}, None)], where, {}, pending)
    return {directory for directory, _ in pending}


def _csharp_compile(sdk, key):
    def ask(tmp_path, text, where, known):
        found = csharp_projects._Compile(where, sdk, [("Compile", {key: text}, None)])
        return set(found.removed) | {place for _, place in found.included or ()}
    return ask


def _csharp_tails(sdk, key, tails):
    def ask(tmp_path, text, where, known):
        start = text if text[-1] in "/\\" else text + "/"
        answers = [_csharp_compile(sdk, key)(tmp_path, start + tail, where, known) for tail in tails]
        assert all(answer == answers[0] for answer in answers), answers
        return answers[0]
    return ask


def _composer(tmp_path, where, **autoload):
    facts = php_composer.parse_manifest(json.dumps({"autoload": autoload}))
    return php_composer.build_package_model({where: facts})


def _composer_list(key):
    return lambda tmp_path, text, where, known: {item[0] for item in _composer(tmp_path, where, **{key: [text]})[key]}


def _go(tmp_path, text, where, known):
    return _some(go_modules._local_dir(where, text, dict.fromkeys(known, "example.com/m")))


def _cpp(kind):
    def ask(tmp_path, text, where, known):
        importer = (where + "/" if where else "") + "main.cpp" if kind == "local" else "main.cpp"
        index = cpp_index.CppProjectIndex({"include_roots": [where] if kind == "system" else []},
                                          [{"path": path} for path in sorted(known) + [importer]])
        return _some(index._resolve(f"{kind}:{text}", importer))
    return ask


def _cpp_end(tmp_path, text, where, known):
    held = sorted(path for path in known if path.startswith(where + "/"))
    index = cpp_index.CppProjectIndex({"include_roots": []}, [{"path": path} for path in held + ["main.cpp"]])
    return _some(index._resolve("local:" + text, "main.cpp"))


def _r(tmp_path, text, where, known):
    importer = (where + "/" if where else "") + "main.R"
    return set(RPackageIndex(None, sorted(known) + [importer]).source_targets(text, importer))


_ABOVE_AN_ENTRY = ("../x.R", "../C:/x.R", "../../x.R")   # what a form that climbs would find above the project


def _r_entry(tmp_path, text, where, known):
    """The files at which the entry point is there, each put alone into a project of its own, or above it"""
    found = set()
    for number, place in enumerate([*sorted(known), *_ABOVE_AN_ENTRY]):
        root = tmp_path / str(number) / "above" / "project"
        root.mkdir(parents=True)
        _write(root, {place: ""})
        if not r_structure._missing_entry_points(root, [text]):
            found.add(place)
    return found


def _r_entry_of_the_globals(tmp_path, text, where, known):
    checker = SimpleNamespace(settings={"entry_points": [text]})
    return set(r_structure.RStructureChecker._entry_files(checker, [])) & set(known)


def _r_entry_that_sources(tmp_path, text, where, known):
    checker, symbols = SimpleNamespace(settings={"entry_points": [text]}), SimpleNamespace(sources=[SimpleNamespace(line=1)])
    return {place for place in known if not r_structure.RStructureChecker._entry_point(checker, place, symbols)}


def _made(places):
    """The places a site keys its answers by, without those above the root or of the disk, which no file ever has"""
    return {place for place in places if place is not None and not place.startswith(("../", "/"))}


def _rust_lib(tmp_path, text, where, known):
    roots = rust_crates._package_roots(where, {"name": "a", "lib_path": text}, [], lambda path: True)
    return _made(path for kind, _, path in roots if kind == "lib")


def _rust_dependency(tmp_path, text, where, known):
    return _made(rust_crates._path_dependencies(where, {"path_dependencies": {"d": text}}, {}, where).values())


def _rust_declared(tmp_path, text, where, known):
    return _made(rust_module_index._declared_targets({where: {"targets": [["bin", "tool", text]]}}))


def _rust_naming(tmp_path, text, where, known):
    (tmp_path / "Cargo.toml").write_text("[package]\n", encoding="utf-8")
    return _made(NamingChecker._manifest_targets(str(tmp_path / "Cargo.toml"),
                                                 lambda _: {"targets": [("bin", "tool", text)]}, str(tmp_path)))


def _workspace(facts, where, known):
    """The known packages below where that a workspace there holds"""
    packages = sorted(path for path in known if not where or path.startswith(where + "/"))
    held = rust_crates._workspaces({where: {"workspace": True, **facts}}, packages)
    return {path for path in packages if held[path] == where}, set(packages)


def _rust_members(tmp_path, text, where, known):
    return _workspace({"members": [text]}, where, known)[0]


def _rust_exclude(tmp_path, text, where, known):
    held, packages = _workspace({"members": ["**"], "exclude": [text]}, where, known)
    return packages - held


def _rust_walk(tmp_path, text, where, known):
    root = (where + "/" if where else "") + "lib.rs"
    return _some(rust_crates._walk(root, {root: [["m", "file", text]]}, lambda path: True).get("m"))


def _write(root: Path, files: dict) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _rust_chain_root(tmp_path, text, where, known):
    prefix = where + "/" if where else ""
    _write(tmp_path, {**dict.fromkeys(known, ""), prefix + "Cargo.toml": f"[lib]\npath = '{text}'\n"})
    return set(rust_lints._candidate_roots(str(tmp_path), prefix, "src/other.rs"))


def _rust_chain(tmp_path, text, where, known):
    root = (where + "/" if where else "") + "lib.rs"
    literal = text.replace("\\", "\\\\")   # as Rust writes a backslash in a string
    _write(tmp_path, {**dict.fromkeys(known, ""), root: f'#[path = "{literal}"]\nmod m;\n'})
    return {path for path in known if rust_lints._chain_lints(str(tmp_path), root, path) is not None}


def _rust_module_map(tmp_path, text, where, known):
    root = (where + "/" if where else "") + "lib.rs"
    files = {path: SimpleNamespace(crate="", module="", modules=()) for path in known}
    files[root] = SimpleNamespace(crate="", module="", modules=(("declared_here", "file", text),))
    project_map._locate_rust_files(files, files, None)
    return {path for path, info in files.items() if str(info.module).split("::")[-1] == "declared_here"}


def _rust_pointed(tmp_path, text, where, known):
    root = (where + "/" if where else "") + "lib.rs"
    index = SimpleNamespace(_locations={path: [("root.rs", ("m",))] for path in known},
                            _deepest=lambda crate_root, segments, minimum: ("root.rs", 0))
    return set(known) - set(rust_ancestor_globs._undeclared_files(index, {root: {"modules": [["m", "file", text]]}}))


ASK = {
    "Package.swift path": _swift_path,
    "Package.swift exclude": _swift_items("exclude"),
    "Package.swift sources": _swift_items("sources"),
    "Package.swift .package(path:)": _swift_local,
    "Xcode file": _xcode_file,
    "Xcode group": _xcode_group,
    "Xcode synchronized folder": _xcode_folder,
    "Xcode projectDirPath": _xcode_project_dir,
    "Xcode membership exception": _xcode_member,
    "tsconfig extends": lambda tmp_path, text, where, known: _some(
        js_aliases._Chains(_EVERY_FILE)._extended(where, text, "tsconfig.json")),
    "tsconfig references": lambda tmp_path, text, where, known: _some(
        js_aliases._Chains(_EVERY_FILE)._referenced(where, {"path": text})),
    "tsconfig baseUrl": lambda tmp_path, text, where, known: _some(
        js_aliases._own_options({"compilerOptions": {"baseUrl": text}}, where)["base_url"]),
    "tsconfig paths": _ts_paths,
    "tsconfig paths beside a baseUrl": _ts_paths_beside,
    "package.json imports": _json_imports,
    "JavaScript import below baseUrl": _js_import,
    "JavaScript import through paths": _js_import_by_pattern,
    "JavaScript import of a workspace package": _js_import_of_a_package,
    "package.json main": _js_package("entries"),
    "package.json exports": _js_package("exports"),
    "workspace glob": _js_glob,
    "workspace glob with !": _js_glob_out,
    "csproj ProjectReference": _csharp_reference,
    "csproj Compile Remove": _csharp_compile(True, "Remove"),
    "csproj Compile Include": _csharp_compile(False, "Include"),
    "csproj Compile Remove with a tail": _csharp_tails(True, "Remove", ("**", "**/*", "**/*.cs")),
    "csproj Compile Include with a tail": _csharp_tails(False, "Include", ("**", "**/*.cs", "*.cs")),
    "composer.json psr-4": lambda tmp_path, text, where, known: {
        item[2] for item in _composer(tmp_path, where, **{"psr-4": {"App\\": text}})["prefixes"]},
    "composer.json classmap": _composer_list("classmap"),
    "composer.json exclude-from-classmap": _composer_list("exclude-from-classmap"),
    "composer.json path repository": lambda tmp_path, text, where, known: set(
        php_composer._path_repository_packages(where, [text], known)),
    "PHP include": lambda tmp_path, text, where, known: _some(
        php_composer.include_target(text, (where + "/" if where else "") + "main.php")),
    "go.mod replace": _go,
    "C++ include beside the includer": _cpp("local"),
    "C++ include through the roots": _cpp("system"),
    "C++ include by the end of a path": _cpp_end,
    "R source()": _r,
    "Cargo.toml lib path": _rust_lib,
    "Cargo.toml path dependency": _rust_dependency,
    "Cargo.toml target path of the module index": _rust_declared,
    "Cargo.toml target path of the naming check": _rust_naming,
    "Cargo.toml lib path of the chain of lints": _rust_chain_root,
    "Cargo.toml members": _rust_members,
    "Cargo.toml exclude": _rust_exclude,
    "#[path] of the crate model": _rust_walk,
    "#[path] of the chain of lints": _rust_chain,
    "#[path] of the module map": _rust_module_map,
    "#[path] of the ancestor rule": _rust_pointed,
    "import_roots of the rules file": lambda tmp_path, text, where, known: _some(config_python_start._place(text)[0]),
    "from of allowed_dependencies": lambda tmp_path, text, where, known: _some(config_layers._inside(text)),
    "r.entry_points": _r_entry,
    "r.entry_points of the globals": _r_entry_of_the_globals,
    "r.entry_points of source()": _r_entry_that_sources,
}


# --- the table -------------------------------------------------------------------------------------------------------

def test_every_site_of_the_oracle_is_asked():
    assert list(ASK) == list(SITES)


@pytest.mark.parametrize("name, where, form", [pytest.param(*cell, id=cell_id(*cell)) for cell in cells()])
def test_a_written_path_names_what_the_one_rule_says(tmp_path, name, where, form):
    """Red on main for the cells of MOVES and for no other"""
    if SITES[name].on_disk and os.name == "nt":
        pytest.skip("no file on Windows has a colon or a backslash in its name")
    found = ASK[name](tmp_path, written(SITES[name], form), where, candidates(name, where, form))
    assert found == expected(name, where, form)


def test_the_list_of_moved_cells_holds_cells_that_move():
    """Every row is a cell of the table, written with main's answer, which is not the answer of the rule. That no cell
    is missing is what a run of the table on main says: its red cells are this list"""
    ids = {cell_id(*cell): cell for cell in cells()}
    listed = {f"{site}|{text}": (site.rsplit("|", 1), text, set(places))
              for site, rows in MOVES.items() for text, places in rows.items()}
    assert set(listed) <= set(ids), sorted(set(listed) - set(ids))
    for ident, ((name, where), text, places) in listed.items():
        assert places != expected(name, "" if where == "root" else where, BY_TEXT[text]), ident


KINDS = ("NOTHING_NOW", "HOLDS_NOTHING_BACK", "LEAVES_NOTHING_OUT", "ELSEWHERE_NOW", "ANOTHER_FILE_NOW", "READ_NOW")


def test_every_move_stands_under_the_kind_of_what_the_head_answers():
    """The kind of a cell is worked out here from main's answer, the answer now and what the site does with a text that
    names nothing (Site.kind, with its reason), and compared with the list the cell stands in: a row put under another
    kind fails, and so does one held twice or by none"""
    held = [(kind, site, text) for kind in KINDS for site, rows in getattr(moves, kind).items() for text in rows]
    worked_out = []
    for site, rows in MOVES.items():
        name, where = site.rsplit("|", 1)
        for text, places in rows.items():
            now = expected(name, "" if where == "root" else where, BY_TEXT[text])
            kind = SITES[name].kind if places else "READ_NOW"
            assert bool(now) == (kind in ("ELSEWHERE_NOW", "ANOTHER_FILE_NOW", "READ_NOW")), (site, text)
            worked_out.append((kind, site, text))
    assert sorted(held) == sorted(worked_out)


def test_a_site_that_goes_on_elsewhere_says_so():
    """Where a reader goes on to another place is an answer of the table, never an empty cell"""
    assert {name for name, site in SITES.items() if site.otherwise is not None} == \
        {name for name, site in SITES.items() if site.kind in ("ELSEWHERE_NOW", "ANOTHER_FILE_NOW")}
    assert {site.kind for site in SITES.values()} == set(KINDS) - {"READ_NOW"}


# --- the functions ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, absolute", [(form.text, form.absolute) for form in BY_TEXT.values()] + [
    ("", False), (".", False), ("..", False), ("C", False), (":x", False), ("ab:x", False), ("\u00e9:/x", False)])
def test_the_one_definition_of_an_absolute_text(text, absolute):
    assert project_paths.absolute_as_written(text) is absolute


@pytest.mark.parametrize("directory, path, place", [
    ("", "", ""), ("", ".", ""), ("pkg", "", "pkg"), ("pkg", "..", ""), ("pkg", "./a//b/", "pkg/a/b"),
    ("", "..", None), ("pkg", "../..", None), ("", "/x", None), ("pkg", "/x", None), ("", "//x", None),
    # a name that was made is not asked whether it looks like a drive or begins with a backslash
    ("", "C:/x", "C:/x"), ("C:", "x", "C:/x"), ("pkg", "../C:/x", "C:/x"), ("", "\\x", "\\x"), ("G", "\\x", "G/\\x")])
def test_a_made_name_is_joined_and_asked_only_whether_it_stays_below_the_root(directory, path, place):
    assert project_paths.join_made(directory, path) == place


@pytest.mark.parametrize("name, windows", [("C:/x", True), ("G/C:/x", True), ("C:", True), ("pkg/a:b", True), ("1:/x", True),
                                           ("a/b", False), ("", False), ("ab:x", False)])
def test_whether_a_part_of_a_name_is_a_drive_is_the_host_s_answer(monkeypatch, name, windows):
    monkeypatch.setattr(project_paths, "_split_drive", ntpath.splitdrive)
    assert project_paths.drive_on_this_host(name) is windows
    monkeypatch.setattr(project_paths, "_split_drive", lambda part: ("", part))   # as macOS and Linux read a name
    assert project_paths.drive_on_this_host(name) is False


@pytest.mark.parametrize("name", list(SITES))
def test_a_reader_answers_alike_whatever_the_host_reads_as_a_drive(monkeypatch, tmp_path, name):
    """The rule judges a text as it is written, so one tree has one answer on every host. The readers that look for a file
    at the place are the stated limit (CONFIG.md, section 2; ledger row N-326): where the host reads a part of the place
    as a drive they answer nothing, and nothing else of theirs depends on that reading. What separates the parts of an
    entry of r.entry_points is the host's too, a second limit: test_what_separates_an_entry_point_is_the_host_s"""
    if SITES[name].on_disk and os.name == "nt":
        pytest.skip("no file on Windows has a colon or a backslash in its name")
    for number, form in enumerate(BY_TEXT.values()):
        where, answers = SITES[name].where[-1], []
        for host, split in (("posix", lambda part: ("", part)), ("windows", ntpath.splitdrive)):
            place = tmp_path / f"{number}-{host}"
            place.mkdir()
            monkeypatch.setattr(project_paths, "_split_drive", split)
            answers.append(ASK[name](place, written(SITES[name], form), where, candidates(name, where, form)))
        named = expected(name, where, form)
        if SITES[name].looks:
            assert answers == [named, {place for place in named if ":" not in place}], form.text
        else:
            assert answers == [named, named], form.text


@pytest.mark.parametrize("text", ["../C:/x.rs", "./C:/x.rs", "a/../../C:/x.rs", "G/C:/x.rs"])
def test_the_chain_of_lints_asks_windows_for_no_file_of_another_disk(monkeypatch, tmp_path, text):
    """Ledger row 14-6 stays closed: with Windows' reading of a drive, no file is looked for at a path that holds one"""
    monkeypatch.setattr(project_paths, "_split_drive", ntpath.splitdrive)
    _write(tmp_path, {"src/lib.rs": f'#[path = "{text}"]\nmod m;\n', "src/m.rs": "",
                      "Cargo.toml": f"[lib]\npath = '{text}'\n"})
    asked, isfile = [], os.path.isfile
    monkeypatch.setattr(os.path, "isfile", lambda path: asked.append(str(path)) or isfile(path))
    assert rust_lints._chain_lints(str(tmp_path), "src/lib.rs", "src/m.rs") is None
    rust_lints._candidate_roots(str(tmp_path), "", "src/other.rs")
    assert asked and not [path for path in asked if "C:" in os.path.relpath(path, tmp_path)]


# --- every caller is a site, and nobody else spells a drive -----------------------------------------------------------

# (module, function) -> (the functions of project_paths it asks, the sites of the table that go through it). The three
# functions themselves aside, a caller that is not here, or no longer asks, fails; so does one without a site
CALLERS = {
    ("config_layers", "_inside"): ({"join_written"}, ("from of allowed_dependencies",)),
    ("config_python_start", "_place"): ({"join_written", "absolute_as_written", "drive_on_this_host"},
                                       ("import_roots of the rules file",)),
    ("cpp_index", "_join"): ({"join_written"}, ("C++ include beside the includer", "C++ include by the end of a path")),
    ("cpp_index", "_IncludeLookup._through_roots"): ({"absolute_as_written"}, ("C++ include beside the includer",
        "C++ include through the roots", "C++ include by the end of a path")),
    ("cpp_index", "_IncludeLookup._resolve"): ({"absolute_as_written"}, ("C++ include beside the includer",
        "C++ include through the roots", "C++ include by the end of a path")),
    ("csharp_projects", "_join_inside"): ({"join_written"}, ("csproj ProjectReference", "csproj Compile Remove",
        "csproj Compile Include", "csproj Compile Remove with a tail", "csproj Compile Include with a tail")),
    ("go_modules", "_local_dir"): ({"join_written"}, ("go.mod replace",)),
    ("js_aliases", "_join"): ({"join_written"}, ("tsconfig extends", "tsconfig references", "tsconfig baseUrl",
        "tsconfig paths", "tsconfig paths beside a baseUrl", "package.json imports")),
    ("js_aliases", "_inside"): ({"join_made"}, ("JavaScript import below baseUrl", "JavaScript import through paths")),
    ("js_aliases", "JsAliasIndex.steps"): ({"absolute_as_written"}, ("JavaScript import below baseUrl",
        "JavaScript import through paths")),
    ("js_workspaces", "_matchers"): ({"absolute_as_written"}, ("workspace glob", "workspace glob with !")),
    ("js_workspaces", "JsWorkspaceIndex.package_of"): ({"absolute_as_written"}, (
        "JavaScript import of a workspace package",)),
    ("js_workspaces", "JsWorkspaceIndex._package_bases"): ({"absolute_as_written", "join_made"}, (
        "package.json main", "package.json exports")),
    ("js_workspaces", "_export_targets"): ({"absolute_as_written"}, ("package.json exports",)),
    ("php_composer", "_join"): ({"join_written"}, ("composer.json psr-4", "composer.json classmap",
        "composer.json exclude-from-classmap", "composer.json path repository")),
    ("php_composer", "include_target"): ({"join_written"}, ("PHP include",)),
    ("project_map", "_locate_rust_files"): ({"join_written"}, ("#[path] of the module map",)),
    ("r_packages", "RPackageIndex.source_targets"): ({"join_written"}, ("R source()",)),
    ("rust_ancestor_globs", "_undeclared_files"): ({"join_written"}, ("#[path] of the ancestor rule",)),
    ("rust_crates", "_join"): ({"join_written"}, ("Cargo.toml lib path", "Cargo.toml path dependency",
        "#[path] of the crate model")),
    ("rust_crates", "_workspace_globs"): ({"absolute_as_written"}, ("Cargo.toml members", "Cargo.toml exclude")),
    ("csharp_projects", "_project_items"): ({"drive_on_this_host"}, ("csproj ProjectReference",)),
    ("js_aliases", "_Chains._extended"): ({"drive_on_this_host"}, ("tsconfig extends",)),
    ("js_aliases", "_Chains._referenced"): ({"drive_on_this_host"}, ("tsconfig references",)),
    ("rust_lints", "_in_project"): ({"join_written", "drive_on_this_host"}, ("Cargo.toml lib path of the chain of lints",
        "#[path] of the chain of lints")),
    ("rust_module_index", "_declared_targets"): ({"join_written"}, ("Cargo.toml target path of the module index",)),
    ("swift_package_files", "_in_project"): ({"join_made"}, ("Xcode file", "Xcode group",
        "Xcode synchronized folder", "Xcode projectDirPath")),
    ("swift_package_files", "_note_local_dependencies"): ({"join_written"}, ("Package.swift .package(path:)",)),
    ("swift_packages", "_written"): ({"join_written"}, ("Package.swift path", "Package.swift exclude",
        "Package.swift sources")),
    ("swift_xcode", "_member"): ({"join_written"}, ("Xcode membership exception",)),
    ("swift_xcode", "_place"): ({"absolute_as_written"}, ("Xcode file", "Xcode group", "Xcode synchronized folder",
        "Xcode projectDirPath")),
    ("swift_xcode", "read_pbxproj"): ({"absolute_as_written"}, ("Xcode file", "Xcode group",
        "Xcode synchronized folder", "Xcode projectDirPath")),
    ("checkers/naming", "NamingChecker._manifest_targets"): ({"join_written"}, (
        "Cargo.toml target path of the naming check",)),
    ("checkers/r_structure", "_missing_entry_points"): ({"join_written", "drive_on_this_host"}, ("r.entry_points",)),
    ("checkers/r_structure", "RStructureChecker._entry_files"): ({"join_written"}, ("r.entry_points of the globals",)),
    ("checkers/r_structure", "RStructureChecker._entry_point"): ({"absolute_as_written"}, ("r.entry_points of source()",)),
}
_ASKED = ("absolute_as_written", "join_made", "join_written", "drive_on_this_host")


def _trees():
    return {path.relative_to(PACKAGE).as_posix()[:-3]: ast.parse(path.read_text(encoding="utf-8"))
            for path in sorted(PACKAGE.rglob("*.py"))}


def _called(tree):
    """(function, name asked) of every place of a module that names one of the functions, called by name, by
    another name it is imported as, through its module, or handed over: function is the def or method that holds it, ""
    at module level. Its limit: a function put in a variable is seen where that is done, not where it is then called"""
    found = set()
    renamed = {alias.asname: alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
               for alias in node.names if alias.asname and alias.name in _ASKED}

    def visit(node, holder, inside):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not inside:
                name = f"{holder}.{child.name}" if holder else child.name
                visit(child, name, not isinstance(child, ast.ClassDef))
                continue
            named = renamed.get(child.id, child.id) if isinstance(child, ast.Name) else \
                child.attr if isinstance(child, ast.Attribute) else ""
            if named in _ASKED:
                found.add((holder, named))
            visit(child, holder, inside)

    visit(tree, "", False)
    return found


@pytest.mark.parametrize("code", [
    "from .project_paths import join_written\ndef f(text):\n    return join_written('', text)\n",
    "from .project_paths import join_written as judge\ndef f(text):\n    return judge('', text)\n",
    "from . import project_paths as held\ndef f(text):\n    return held.join_written('', text)\n",
    "from .project_paths import join_written as judge\ndef f(texts):\n    return map(judge, texts)\n"])
def test_the_collector_sees_a_caller_however_it_names_the_function(code):
    assert _called(ast.parse(code)) == {("f", "join_written")}


def test_the_callers_of_the_three_functions_are_the_callers_written_here():
    found = {}
    for module, tree in _trees().items():
        for function, name in _called(tree):
            found.setdefault((module, function), set()).add(name)
    assert found.pop(("project_paths", "join_written")) == {"absolute_as_written", "join_made"}
    assert found == {caller: asked for caller, (asked, _) in CALLERS.items()}


def test_every_caller_has_a_site_of_the_table_and_every_site_a_caller():
    """The callers found in the package are those of CALLERS (above); here CALLERS is joined to the table itself"""
    assert all(sites for _, sites in CALLERS.values())
    assert {site for _, sites in CALLERS.values() for site in sites} == set(SITES)


def test_the_sites_that_look_for_a_file_are_those_that_ask_the_host():
    assert {site for asked, sites in CALLERS.values() if "drive_on_this_host" in asked for site in sites} == \
        {name for name, site in SITES.items() if site.looks}


@pytest.mark.parametrize("name", list(SITES))
def test_a_site_goes_through_the_callers_it_is_written_under(monkeypatch, tmp_path, name):
    """That a caller stands beside a site is no claim of the list alone: the site is asked every form with every caller
    watched, and those seen asking project_paths are the callers written for it, no fewer and no more"""
    if SITES[name].on_disk and os.name == "nt":
        pytest.skip("no file on Windows has a colon or a backslash in its name")
    seen = set()

    def watched(module, function):
        def ask(*arguments):
            frame = sys._getframe(1)
            while frame.f_code.co_name.startswith("<"):   # a comprehension or a generator of the caller
                frame = frame.f_back
            seen.add((module, frame.f_code.co_name))
            return function(*arguments)
        return ask

    for (module, _), (asked, _) in CALLERS.items():
        held = importlib.import_module("headrace." + module.replace("/", "."))
        for function in asked:
            monkeypatch.setattr(held, function, watched(module, getattr(project_paths, function)))
    for number, form in enumerate(BY_TEXT.values()):
        where, place = SITES[name].where[-1], tmp_path / str(number)
        place.mkdir()
        ASK[name](place, written(SITES[name], form), where, candidates(name, where, form))
    assert seen == {(module, function.split(".")[-1]) for (module, function), (_, sites) in CALLERS.items()
                    if name in sites}


# The other modules that spell a drive, each for a text that is no path written in a file of the project, or as an
# exception of the rule (tests/test_written_paths_whole_list.py holds the list of those)
SPELL_A_DRIVE = {
    "baseline": "baseline.file, normalised before it is judged (CONFIG.md, section 2, beside from): an exception",
    "config_schema_kinds": "the schema of that kind",
    "core": "a path a person or a tool names",
    "core_naming": "a path a person or a tool names",
    "core_second_opinion_closed": "a place on disk",
    "cpp_commands": "the paths of a compile database, whose format writes absolute ones (CONFIG.md, section 2): an exception",
    "php_syntax": "a PHP include, judged when the file is scanned; it asks for a separator after the colon: not yet",
    "project_paths": "the one definition",
    "safe_io": "an absolute path in a sentence of git's or of an exception, which is cut to its last name",
}


_ASKS_WINDOWS = {"splitdrive", "PureWindowsPath", "WindowsPath"}


def _spells_a_drive(node):
    """The spellings known: Windows' own functions, by attribute or import; the set of letters; a pattern of one letter
    and a colon; a comparison of the second character with a colon"""
    if isinstance(node, ast.Attribute):
        return node.attr in _ASKS_WINDOWS or node.attr == "isabs" and ast.unparse(node.value) == "ntpath"
    if isinstance(node, ast.alias):
        return node.name in _ASKS_WINDOWS
    if isinstance(node, ast.Name):
        return node.id == "_DRIVE_LETTERS"
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return "A-Za-z]:" in node.value or "a-zA-Z]:" in node.value
    return isinstance(node, ast.Compare) and isinstance(node.left, ast.Subscript) and \
        ast.unparse(node.left.slice) in ("1", "1:2") and \
        any(isinstance(item, ast.Constant) and item.value == ":" for item in node.comparators)


def test_no_other_module_spells_a_drive():
    found = {module for module, tree in _trees().items() if any(map(_spells_a_drive, ast.walk(tree)))}
    assert found == set(SPELL_A_DRIVE)


@pytest.mark.parametrize("code", [
    "ntpath.splitdrive(path)", "from ntpath import splitdrive", "from pathlib import PureWindowsPath", "ntpath.isabs(path)",
    're.compile("[a-zA-Z]:")', 're.compile("^[A-Za-z]:")', 'path[1:2] == ":"', 'path[1] == ":"'])
def test_the_guard_sees_each_spelling(code):
    assert any(map(_spells_a_drive, ast.walk(ast.parse(code)))), code


# --- a directory whose name looks like a drive ------------------------------------------------------------------------

_POSIX_NAMES = pytest.mark.skipif(os.name == "nt", reason="no directory on Windows can be named C:")
_LIKE_A_DRIVE = "C:"   # the directory, written apart from what it holds: a path in it would read as one of a machine


@_POSIX_NAMES
def test_the_honest_paths_of_a_directory_named_like_a_drive_resolve(tmp_path):
    """As on main, at these three readers; the chain of lints, which refused such a crate on main, has its own tests
    below. The aliases of C:/tsconfig.json stopped resolving while a made name went to the judge of a written
    text (red on dd5197924)"""
    top = _LIKE_A_DRIVE
    _write(tmp_path / top, {"tsconfig.json": '{"compilerOptions": {"paths": {"@/*": ["./src/*"]}}}', "a.ts": "",
                            "src/b.ts": "", "Package.swift": 'let package = Package(name: "p", targets: '
                            '[.target(name: "Core", path: "Code")])', "Code/c.swift": ""})
    index = js_aliases.JsAliasIndex(js_aliases.js_alias_model(tmp_path, [f"{top}/a.ts", f"{top}/src/b.ts"]))
    assert [path for path, _ in index.steps("@/b", f"{top}/a.ts")] == [f"{top}/src/b"]
    model = swift_packages.swift_package_model(tmp_path, [f"{top}/Package.swift", f"{top}/Code/c.swift"])
    assert model["packages"][top]["targets"]["Core"]["path"] == f"{top}/Code"
    roots = rust_crates._package_roots(top, {"name": "a", "lib_path": "code/lib.rs"}, [], lambda path: True)
    assert ["lib", "a", f"{top}/code/lib.rs"] in roots


_BAD_NAME = "non_snake_case"


@_POSIX_NAMES
def test_the_chain_of_lints_follows_a_crate_below_a_directory_named_like_a_drive(tmp_path):
    """The case that takes a finding away: on main no chain was followed there, and the allow on a declaration with a
    #[path] did not reach the file it leads to"""
    _write(tmp_path / _LIKE_A_DRIVE, {"Cargo.toml": '[package]\nname = "a"\n', "src/gen/x.rs": "fn BadName() {}\n",
                                      "src/lib.rs": f'#[path = "gen/x.rs"]\n#[allow({_BAD_NAME})]\nmod x;\n'})
    assert rust_lints.module_allowed_lints(tmp_path, f"{_LIKE_A_DRIVE}/src/gen/x.rs") == (_BAD_NAME,)


@_POSIX_NAMES
def test_the_chain_of_lints_there_can_also_make_a_finding_appear(tmp_path):
    """The other direction: the file belongs to the crate of main.rs, which allows nothing. On main no chain was followed,
    and the #![allow] of lib.rs reached it by the layout. The twin: the same crate in a directory with another name"""
    for directory in (_LIKE_A_DRIVE, "crate"):
        _write(tmp_path, {f"{directory}/Cargo.toml": '[package]\nname = "a"\n', f"{directory}/src/main.rs": "mod m;\n",
                          f"{directory}/src/lib.rs": f"#![allow({_BAD_NAME})]\n",
                          f"{directory}/src/m.rs": "fn BadName() {}\n"})
    assert rust_lints.module_allowed_lints(tmp_path, "crate/src/m.rs") == ()
    assert rust_lints.module_allowed_lints(tmp_path, f"{_LIKE_A_DRIVE}/src/m.rs") == ()


@_POSIX_NAMES
def test_the_chain_of_lints_loses_an_allow_that_stood_on_such_a_path(tmp_path):
    """The reader that also reads more: where main followed an absolute path as a name of the project, the lints allowed
    on the way are lost, so a naming finding can appear"""
    _write(tmp_path / "one", {"Cargo.toml": '[package]\nname = "a"\n', "src/C:/x.rs": "fn BadName() {}\n",
                              "src/lib.rs": f'#[path = "C:/x.rs"]\n#[allow({_BAD_NAME})]\nmod x;\n'})
    assert rust_lints.module_allowed_lints(tmp_path / "one", "src/C:/x.rs") == ()
    _write(tmp_path / "two", {"D/Cargo.toml": '[package]\nname = "d"\n\n[lib]\npath = "/src/etc.rs"\n',
                              "D/src/etc.rs": f"#![allow({_BAD_NAME})]\nmod m;\n", "D/src/m.rs": "fn BadName() {}\n"})
    assert rust_lints.module_allowed_lints(tmp_path / "two", "D/src/m.rs") == ()


@_POSIX_NAMES
@pytest.mark.parametrize("written_path, cycle", [("C:/x.rs", True), ("./C:/x.rs", False)])
def test_a_file_no_path_points_at_any_more_can_let_a_file_cycle_appear(tmp_path, written_path, cycle):
    """The ancestor rule leaves an edge to a parent module out of the cycles only where nothing undeclared could bring
    the name. The file of an absolute #[path] is undeclared now; the twin, written relative, is declared as before"""
    _write(tmp_path, {"Cargo.toml": '[package]\nname = "demo"\n', "src/C:/x.rs": "pub struct X;\n",
                      "src/lib.rs": f'#[path = "{written_path}"]\nmod m;\nmod a;\nmod b;\n',
                      "src/a.rs": "mod c;\nuse crate::b::*;\nuse self::c::Bar;\npub struct Foo;\n",
                      "src/a/c.rs": "use super::Foo;\npub struct Bar;\n", "src/b.rs": "pub struct Q;\n"})
    guard = Headrace(str(tmp_path), language="rust")
    cycles = guard._checker.detect_file_cycles(guard.project_map)
    assert [sorted(files) for files in cycles] == ([["src/a.rs", "src/a/c.rs"]] if cycle else [])


@_POSIX_NAMES
@pytest.mark.parametrize("written_path, found", [("C:/my-tool.rs", True), ("./C:/my-tool.rs", False)])
def test_the_file_name_of_a_crate_root_that_is_named_no_more_is_checked(tmp_path, written_path, found):
    """The naming check leaves the name of a target's crate root alone; an absolute path names none, so the name of that
    file can be a finding"""
    _write(tmp_path, {"Cargo.toml": f'[package]\nname = "a"\n\n[[bin]]\nname = "my-tool"\npath = "{written_path}"\n',
                      "C:/my-tool.rs": "fn main() {}\n"})
    messages = [item.message for item in NamingChecker({}, "rust", tmp_path).check("fn main() {}\n", "C:/my-tool.rs")]
    assert any(message.startswith("file name 'my-tool") for message in messages) is found


# --- where an import goes on to another file --------------------------------------------------------------------------

def test_an_import_goes_on_past_an_entry_of_a_package_that_names_nothing(tmp_path):
    """The absolute main, module or exports target of a workspace package is passed over: the import is tried as the next
    path of the rule, another file of the package"""
    _write(tmp_path, {"package.json": '{"workspaces": ["packages/*"]}', "app/a.ts": "",
                      "packages/p/package.json": '{"name": "p", "main": "C:/x.js"}', "packages/p/src/index.ts": "",
                      "packages/q/package.json": '{"name": "q", "exports": {".": "C:/x.js", "./s": "C:/s.js"}}',
                      "packages/q/s.ts": ""})
    files = ["app/a.ts", "packages/p/src/index.ts", "packages/q/s.ts"]
    index = js_workspaces.JsWorkspaceIndex(js_workspaces.js_workspace_model(tmp_path, files))
    assert index.bases("p", "app/a.ts")[0] == "packages/p/src/index"
    assert index.bases("q", "app/a.ts")[0] == "packages/q/src/index"
    assert index.bases("q/s", "app/a.ts")[0] == "packages/q/s"


# --- what a path that names nothing does to the file it named ---------------------------------------------------------

@pytest.mark.parametrize("directory, judged", [("/", True), ("./", False)])
def test_an_import_left_without_its_file_can_count_as_one_of_an_outside_package(tmp_path, directory, judged):
    """The directory of a psr-4 prefix written / was the project root on main, so the class was the project's own. It
    names nothing now, the class is found nowhere, and forbidden_packages judges it; the twin, written ./, is own"""
    _write(tmp_path, {"composer.json": json.dumps({"autoload": {"psr-4": {"Acme\\Lib\\": directory}}}),
                      ".headrace/rules.yaml": "forbidden_packages: ['Acme\\Lib']\n",
                      "Tool.php": "<?php\nclass Tool {}\n", "app/a.php": "<?php\nuse Acme\\Lib\\Tool;\n"})
    found = Headrace(str(tmp_path), language="php").check_file("app/a.php").violations
    assert [(item.line, "Acme\\Lib" in item.message) for item in found if item.type == "dependency"] == \
        ([(2, True)] if judged else [])


@pytest.mark.parametrize("directory, tested", [("/", False), ("./", True)])
def test_a_file_can_lose_its_mark_as_test_code(tmp_path, directory, tested):
    """An autoload-dev directory written / made the files outside the autoload directories test code on main, and one of
    them the test of a class. It names nothing now, so the class has no test; the twin, written ./, keeps it"""
    source = "<?php\nnamespace App;\n\nfinal class Order\n{\n    public function total() {}\n}\n"
    _write(tmp_path, {"composer.json": json.dumps({"autoload": {"psr-4": {"App\\": "src/"}},
                                                   "autoload-dev": {"psr-4": {"App\\Qa\\": directory}}}),
                      "src/Order.php": source, "qa/OrderTest.php": "<?php\nclass OrderTest {}\n"})
    project_map = Headrace(str(tmp_path), language="php").scan_project()
    found = TestCoverageChecker(tmp_path, "php", None, gitignore=None).check("src/Order.php", source, project_map)
    assert (found == []) is tested


# --- one tree, one answer on every host -------------------------------------------------------------------------------

@pytest.mark.parametrize("split", [lambda part: ("", part), ntpath.splitdrive], ids=["macos-linux", "windows"])
def test_a_reader_that_goes_on_elsewhere_does_not_do_so_by_the_host(monkeypatch, tmp_path, split):
    """Two inputs that answered one way on Windows and another elsewhere, with no directory named like a drive in the
    project: there the name was none, and the reader went on to another place. ./C:/x is a name on every host, as on
    main; it names nothing that is there"""
    monkeypatch.setattr(project_paths, "_split_drive", split)
    index = _aliases(tmp_path, {"tsconfig.json": json.dumps({"compilerOptions": {"baseUrl": "./C:/x",
                                                                                "paths": {"@/*": ["lib/*"]}}}),
                                "a.ts": "", "lib/db.ts": ""})
    assert "lib/db" not in [path for path, _ in index.steps("@/db", "a.ts")]
    _write(tmp_path, {"Package.swift": 'let package = Package(name: "p", targets: [.target(name: "T", path: "./C:/x")])',
                      "Sources/T/a.swift": ""})
    model = swift_packages.swift_package_model(tmp_path, ["Package.swift", "Sources/T/a.swift"])
    assert model["packages"]["."]["targets"]["T"]["path"] == "C:/x"
    assert model["files"]["Sources/T/a.swift"] != "./T"


# --- a file looked for at a written name --------------------------------------------------------------------------------

_HOSTS = pytest.mark.parametrize("windows", [False, True], ids=["macos-linux", "windows"])


def _as_host(monkeypatch, windows):
    monkeypatch.setattr(project_paths, "_split_drive", ntpath.splitdrive if windows else lambda part: ("", part))


def _looked_for(monkeypatch):
    """The names below a directory C: that any call asks the file system about from here on (the first name below it)"""
    names = set()

    def watched(function):
        def ask(*arguments, **options):
            parts = os.fsdecode(arguments[0]).split("/") if arguments and isinstance(
                arguments[0], (str, bytes, os.PathLike)) else []
            if _LIKE_A_DRIVE in parts[:-1]:
                names.add(parts[parts.index(_LIKE_A_DRIVE) + 1])
            return function(*arguments, **options)
        return ask

    for name in ("stat", "lstat", "scandir", "listdir", "open"):
        monkeypatch.setattr(os, name, watched(getattr(os, name)))
    return names


def _tsconfig(tmp_path, written):
    files = {"tsconfig.json": json.dumps(written), "a.ts": "",
             f"{_LIKE_A_DRIVE}/x.json": '{"compilerOptions": {"baseUrl": "./inner"}}'}
    _write(tmp_path, files)

    def read():
        """Whether the model holds the alias that x.json alone writes. Without it no file of the project declares one, and
        the model is the empty one (js_alias_model); any third answer fails"""
        model = js_aliases.js_alias_model(tmp_path, ["a.ts"])
        if model == js_aliases.empty_js_alias_model():
            return False
        assert model["configurations"] == {"": {"file": "tsconfig.json", "paths": [], "base_url": "C:/inner"}}
        return True
    return read


def _csproj(tmp_path):
    _write(tmp_path, {"app/a.cs": "class A {}\n", f"app/{_LIKE_A_DRIVE}/x.csproj": '<Project Sdk="Microsoft.NET.Sdk" />',
                      "app/app.csproj": '<Project Sdk="Microsoft.NET.Sdk"><ItemGroup>'
                                        '<ProjectReference Include="./C:/x.csproj" /></ItemGroup></Project>'})
    return lambda: "app/C:" in csharp_projects.csharp_project_model(tmp_path, [{"path": "app/a.cs"}])["projects"]


@_POSIX_NAMES
@_HOSTS
@pytest.mark.parametrize("project, told", [
    (lambda tmp_path: _tsconfig(tmp_path, {"extends": "./C:/x.json"}),
     "the extends './C:/x.json' of tsconfig.json names no file; it gives no aliases"),
    (lambda tmp_path: _tsconfig(tmp_path, {"references": [{"path": "./C:/x.json"}]}), ""),
    (_csproj, "the ProjectReference 'app/C:/x.csproj' names no file this system can hold; it is not followed")],
    ids=["extends", "references", "project-reference"])
def test_a_file_at_a_name_like_a_drive_is_read_where_it_can_stand_and_not_looked_for_elsewhere(
        monkeypatch, capsys, tmp_path, project, windows, told):
    """macOS and Linux: the file under the project's own directory is read as written. Windows' reading: nothing is looked
    up there, which could be a place outside the project; and what is not followed is said where main said it, at an
    extends (CONFIG.md, section 2) and at a ProjectReference, while a reference of a tsconfig.json that names no file
    gives nothing"""
    read = project(tmp_path)
    _as_host(monkeypatch, windows)
    looked = _looked_for(monkeypatch)
    assert read() is not windows
    assert bool(looked) is not windows
    logged = capsys.readouterr().err
    assert (told in logged) if windows and told else "WARNING" not in logged


@_POSIX_NAMES
@_HOSTS
def test_every_reader_that_looks_for_a_file_at_a_written_name_asks_the_host(monkeypatch, tmp_path, windows):
    """The kind, held over one project whose files write such a name: the names looked for are those of the readers of
    Site.looks and no others, and where the host reads a drive there none is. One more reader of these files that looks
    for a file fails here, whether it asks the host (the first half) or not (both). Its limit: it sees what this project
    writes and what the eight scans and the two calls below ask, through five functions of os. It writes no go.work and
    no compile_commands.json (an exception: test_written_paths_whole_list.py, which finds the readers by their source)"""
    def at(name):
        return f"./{_LIKE_A_DRIVE}/{name}"

    _write(tmp_path, {
        "tsconfig.json": json.dumps({"extends": at("extends.json"), "references": [{"path": at("reference.json")}],
                                     "compilerOptions": {"baseUrl": at("base"), "paths": {"@/*": [at("alias/*")]}}}),
        "package.json": json.dumps({"name": "root", "workspaces": [at("packages/*")], "main": at("main.js"),
                                    "exports": at("exports.js"), "imports": {"#a": at("imports.js")}}),
        "a.ts": 'import "@/x";\nimport "#a";\n',
        "app.csproj": f'<Project Sdk="Microsoft.NET.Sdk"><ItemGroup><ProjectReference Include="{at("ref/p.csproj")}" />'
                      f'<Compile Remove="{at("gone/**")}" /></ItemGroup></Project>',
        "A.cs": "class A {}\n",
        "composer.json": json.dumps({"autoload": {"psr-4": {"App\\": at("php")}, "classmap": [at("map")],
                                                  "files": [at("f.php")]},
                                     "repositories": [{"type": "path", "url": at("repository")}]}),
        "a.php": f"<?php\nrequire '{at('inc.php')}';\n",
        "Package.swift": f'let package = Package(name: "p", dependencies: [.package(path: "{at("local")}")], targets: '
                         f'[.target(name: "T", path: "{at("target")}", exclude: ["{at("out")}"])])',
        "Sources/T/a.swift": "",
        "Cargo.toml": f'[package]\nname = "a"\n\n[[bin]]\nname = "b"\npath = "{at("bin.rs")}"\n\n'
                      f'[dependencies]\nd = {{ path = "{at("crate")}" }}\n',
        "src/lib.rs": f'#[path = "{at("chain.rs")}"]\nmod m;\n', "src/other.rs": "",
        "go.mod": f"module example.com/a\n\nreplace example.com/b => {at('module')}\n", "a.go": "package a\n",
        "a.cpp": f'#include "{at("inc.h")}"\n', "a.R": f'source("{at("inc.R")}")\n'})
    _as_host(monkeypatch, windows)
    looked = _looked_for(monkeypatch)
    for language in ("typescript", "csharp", "php", "swift", "rust", "go", "cpp", "r"):
        Headrace(str(tmp_path), language=language).scan_project()
    rust_lints.module_allowed_lints(tmp_path, "src/other.rs")
    r_structure._missing_entry_points(tmp_path, [at("entry.R")])
    assert looked == (set() if windows else {"extends.json", "reference.json", "ref", "bin.rs", "chain.rs", "entry.R"})


# --- the entry points of the r section ----------------------------------------------------------------------------------

@pytest.mark.parametrize("entry, there", [
    ("run.R", True), ("./run.R", True), ("R/run.R", True), ("/run.R", False), ("//run.R", False), ("../run.R", False),
    ("R/../../run.R", False), ("", False), (".", False), ("R", False),
    # what the name comes to is asked, as at every reader: the way there need not stand, and a / at the end adds nothing
    ("gone/../run.R", True), ("run.R/", True)])
def test_an_entry_point_is_a_file_of_the_project(tmp_path, entry, there):
    """The three spellings main answered by the disk: /run.R was the root's run.R, and ../run.R a file above the root"""
    project = tmp_path / "project"
    _write(tmp_path, {"run.R": "", "project/run.R": "", "project/R/run.R": ""})
    messages = [item.message for item in r_structure._missing_entry_points(project, [entry])]
    assert messages == ([] if there else [f"entry point {entry} does not exist"])


def test_what_separates_an_entry_point_is_the_host_s_where_it_is_looked_for_alone(monkeypatch, tmp_path):
    """As on main, at each of the three places: whether the file is there is asked as the system separates; the entry
    files of the globals read a backslash as a separator on every host; and which file may call source() is told by the
    entry as it is written, so by R\\run.R no file R/run.R, and by ./run.R no run.R"""
    _write(tmp_path, {"R/run.R": ""})
    entry, symbols = "R\\run.R", SimpleNamespace(sources=[SimpleNamespace(line=1)])
    assert len(r_structure._missing_entry_points(tmp_path, [entry])) == (0 if os.name == "nt" else 1)
    monkeypatch.setattr(os, "sep", "\\")
    assert r_structure._missing_entry_points(tmp_path, [entry]) == []
    checker = SimpleNamespace(settings={"entry_points": [entry]})
    assert r_structure.RStructureChecker._entry_files(checker, []) == ["R/run.R"]
    assert len(r_structure.RStructureChecker._entry_point(checker, "R/run.R", symbols)) == 1
    for written_path in ("./run.R", "gone/../run.R", "run.R/"):
        checker = SimpleNamespace(settings={"entry_points": [written_path]})
        assert [item.message for item in r_structure.RStructureChecker._entry_point(checker, "run.R", symbols)] == \
            [f"only {written_path} may source() files; call functions instead"]


@_POSIX_NAMES
@pytest.mark.parametrize("written_path, found", [("C:/helpers.R", True), ("./C:/helpers.R", False)])
def test_an_implicit_global_can_appear_where_a_source_reaches_nothing(tmp_path, written_path, found):
    """The first is moved: main.R sourced the file that defines the name. It reaches none now, and with
    r.implicit_globals on the name is reported"""
    _write(tmp_path, {".headrace/rules.yaml": "r:\n  implicit_globals:\n    enabled: true\n",
                      "main.R": f'source("{written_path}")\nclean_data(1)\n',
                      "C:/helpers.R": "clean_data <- function(x) x\n"})
    violations = Headrace(str(tmp_path), language="r").check_file("main.R").violations
    assert any("clean_data" in item.message for item in violations) is found


def test_an_entry_point_that_names_nothing_is_looked_for_nowhere(monkeypatch, tmp_path):
    asked, isfile, stat = [], os.path.isfile, os.stat
    monkeypatch.setattr(os.path, "isfile", lambda path: asked.append(path) or isfile(path))
    monkeypatch.setattr(os, "stat", lambda path, *given, **named: asked.append(path) or stat(path, *given, **named))
    found = r_structure._missing_entry_points(tmp_path, ["/run.R", "../run.R", "C:/run.R", "\\run.R"])
    assert (len(found), asked) == (4, [])
    monkeypatch.setattr(os, "sep", "\\")   # as Windows separates: a backslash climbs there, and is a character elsewhere
    assert (len(r_structure._missing_entry_points(tmp_path, ["..\\run.R", "R\\..\\..\\run.R"])), asked) == (2, [])


# --- where a finding of main goes, or a verdict turns with a link -----------------------------------------------------

# Four consequences beside the table: a cell holds what a reader makes of the text, not what then becomes of a finding.
# Each function gives main's or the line's answer for one project; main's own answers are asked by the line's
# main-column (the account of the line), and the cases marked here as moved are red on main

def _app_reaches_the_helper(tmp_path, written, place):
    """Whether App/Main.swift, a file of the target App, is reported for a type of Shared/<place>. The folder Shared is
    the target Core's, and an exception set adds the entry written to App, which stands first in the project file"""
    synchronized = "PBXFileSystemSynchronizedRootGroup"
    _write(tmp_path, {
        "Demo.xcodeproj/project.pbxproj": _file(
            _project(["APP", "CORE"]), _target("APP", "App", groups=["OWN"]),
            _target("CORE", "Core", FRAMEWORK, groups=["SHARED"]), _group("MAIN", ["OWN", "SHARED"]),
            _object("OWN", synchronized, path="App", sourceTree="<group>"),
            _object("SHARED", synchronized, path="Shared", sourceTree="<group>", exceptions=["ADDED"]),
            _object("ADDED", "PBXFileSystemSynchronizedBuildFileExceptionSet", membershipExceptions=[written],
                    target="APP")),
        ".headrace/rules.yaml": "layers:\n- {name: app, pattern: 'App/**', forbidden_dependencies: [shared]}\n"
                                "- {name: shared, pattern: 'Shared/**'}\n",
        "App/Main.swift": "struct Main {\n    let helper = Helper()\n}\n", f"Shared/{place}": "struct Helper {}\n"})
    found = Headrace(str(tmp_path), language="swift").check_file("App/Main.swift").violations
    return any(item.type == "dependency" for item in found)


_ADDED = [("C:/Helper.swift", "C:/Helper.swift", False), ("./C:/Helper.swift", "C:/Helper.swift", True),
          ("/Helper.swift", "Helper.swift", True)]   # the leading / is dropped, on main too


@_POSIX_NAMES
@pytest.mark.parametrize("written_path, place, found", _ADDED)
def test_an_xcode_exception_with_a_drive_adds_its_file_to_no_target(tmp_path, written_path, place, found):
    """The first is moved: on main the file is App's by the exception, and its use there is a finding. It is Core's now,
    which App does not import, and the finding goes"""
    assert _app_reaches_the_helper(tmp_path, written_path, place) is found


def _bad_name_is_reported(tmp_path, written, declared):
    """Whether BadName of D/src/m.rs is reported: the [lib] of D written so names a root that allows nothing, and
    D/src/main.rs, which allows it, declares the module or not"""
    _write(tmp_path, {"D/Cargo.toml": f'[package]\nname = "d"\n\n[lib]\npath = "{written}"\n', "D/src/etc.rs": "mod m;\n",
                      "D/src/main.rs": f"#![allow({_BAD_NAME})]\n" + ("mod m;\n" if declared else ""), "D/src/m.rs": "fn BadName() {}\n"})
    found = Headrace(str(tmp_path), language="rust").check_file("D/src/m.rs").violations
    return any("BadName" in item.message for item in found)


_LOST_ROOT = [("/src/etc.rs", True, False), ("/src/etc.rs", False, False), ("src/etc.rs", True, True),
              ("src/etc.rs", False, True)]


@pytest.mark.parametrize("written_path, declared, found", _LOST_ROOT)
def test_a_crate_root_that_is_lost_lets_the_allow_of_a_later_one_count(tmp_path, written_path, declared, found):
    """The first two are moved: main reaches the module from D/src/etc.rs, the first root, which allows nothing. That path
    names nothing now, so the module is reached from main.rs, by its declaration or, where no root declares it, by the
    file layout; its allow counts, and the finding goes"""
    assert _bad_name_is_reported(tmp_path, written_path, declared) is found


def _tool_counts_as_outside(tmp_path, written, directory):
    """Whether forbidden_packages judges the import of Tool, a class without a namespace in directory, which the classmap
    holds but for what exclude-from-classmap leaves out"""
    _write(tmp_path, {"composer.json": json.dumps({"autoload": {"classmap": ["./"], "exclude-from-classmap": [written]}}),
                      ".headrace/rules.yaml": "forbidden_packages: ['Tool']\n",
                      f"{directory}/Tool.php": "<?php\nclass Tool {}\n", "app/a.php": "<?php\nuse Tool;\n"})
    found = Headrace(str(tmp_path), language="php").check_file("app/a.php").violations
    return any(item.type == "dependency" for item in found)


_EXCLUDED = [("C:/", _LIKE_A_DRIVE, False), ("./C:/", _LIKE_A_DRIVE, True), ("/old/", "old", True), ("\\old", "old", True)]


@_POSIX_NAMES
@pytest.mark.parametrize("written_path, directory, found", _EXCLUDED)
def test_a_class_that_an_exclusion_with_a_drive_kept_out_is_the_projects_own(tmp_path, written_path, directory, found):
    """The first is moved: on main the class is left out of the classmap, nothing else finds it, and its import counts as
    one of an outside package. It is in the classmap now, and the finding goes. A leading / or backslash is dropped, on
    main too"""
    assert _tool_counts_as_outside(tmp_path, written_path, directory) is found


def _entry_past_a_link_is_reported(tmp_path, here, beside):
    """Whether old/../run.R is reported, where old is a link to a directory outside the project: here, the project holds
    run.R; beside, the directory that holds the one the link leads to does"""
    project = tmp_path / "project"
    _write(tmp_path, {"project/a.R": "", "other/directory/a.R": "", **({"project/run.R": ""} if here else {}),
                      **({"other/run.R": ""} if beside else {})})
    (project / "old").symlink_to(tmp_path / "other" / "directory", target_is_directory=True)
    messages = [item.message for item in r_structure._missing_entry_points(project, ["old/../run.R"])]
    assert messages in ([], ["entry point old/../run.R does not exist"])
    return bool(messages)


_PAST_A_LINK = [(True, False, False), (False, True, True), (True, True, False), (False, False, True)]


@pytest.mark.skipif(os.name == "nt", reason="symbolic links")
@pytest.mark.parametrize("here, beside, found", _PAST_A_LINK)
def test_an_entry_point_past_a_link_is_the_file_its_name_comes_to(tmp_path, here, beside, found):
    """The first two are moved, one in each direction: the system goes through the link, so main looks beside the directory
    it leads to; the rule takes old/.. away by the text and asks for the project's own run.R"""
    assert _entry_past_a_link_is_reported(tmp_path, here, beside) is found


@pytest.mark.parametrize("document, sentence", [
    ("CONFIG.md", "Where `old` is a symbolic link to another directory, `old/../run.R` is the project's `run.R` all the "
                  "same: the name is worked out by its text, and the link is not followed."),
    ("docs/CHANGELOG.md", "is found where it was reported (measured on macOS; what Windows answered before was not "
                          "determined)")])
def test_the_documents_say_what_a_link_on_the_way_does_and_where_the_change_was_measured(document, sentence):
    """The designer's conditions of 2026-12-25 on the entry points (Told 5, (i) and (ii))"""
    assert sentence in (Path(__file__).resolve().parents[1] / document).read_text(encoding="utf-8")


# --- a baseUrl that names nothing -------------------------------------------------------------------------------------

def _aliases(tmp_path, files):
    _write(tmp_path, files)
    return js_aliases.JsAliasIndex(js_aliases.js_alias_model(tmp_path, [rel for rel in files if rel.endswith(".ts")]))


@pytest.mark.parametrize("base", ["/work/app", f"{_LIKE_A_DRIVE}/work/app"])
def test_the_targets_of_paths_beside_an_absolute_base_url_are_read_from_the_tsconfig_s_directory(tmp_path, base):
    """A baseUrl that names nothing counts as none, so an alias can find a file it did not find: with a / as on main,
    with a drive by the one rule"""
    index = _aliases(tmp_path, {"tsconfig.json": json.dumps({"compilerOptions": {"baseUrl": base,
                                                                                "paths": {"@/*": ["lib/*"]}}}),
                                "src/a.ts": "", "lib/db.ts": ""})
    assert [path for path, _ in index.steps("@/db", "src/a.ts")] == ["lib/db"]


@pytest.mark.parametrize("base", ["/work/app", f"{_LIKE_A_DRIVE}/work/app"])
def test_an_absolute_base_url_leaves_that_of_an_extended_file_and_the_references(tmp_path, base):
    """It replaces no baseUrl of a file it extends, and a configuration that writes no other alias takes its references"""
    extended = _aliases(tmp_path / "one", {"base.json": '{"compilerOptions": {"baseUrl": "./app"}}', "a.ts": "",
                                           "tsconfig.json": json.dumps({"extends": "./base.json",
                                                                        "compilerOptions": {"baseUrl": base}})})
    assert extended.configurations[""]["base_url"] == "app"
    referring = _aliases(tmp_path / "two", {"app/tsconfig.json": '{"compilerOptions": {"baseUrl": "."}}', "a.ts": "",
                                            "tsconfig.json": json.dumps({"references": [{"path": "./app"}],
                                                                         "compilerOptions": {"baseUrl": base}})})
    assert referring.configurations[""]["base_url"] == "app"


# --- beside the table -------------------------------------------------------------------------------------------------

def test_a_source_root_reference_below_an_absolute_project_directory_names_nothing():
    """The place has nothing to start from then: no file, and no error"""
    for directory in ("/abs", "C:/abs", "\\abs"):
        found = _xcode([_group("OUTER", ["FILE"], path="G"), _ref("FILE", "x.swift", tree="SOURCE_ROOT")],
                       project_dir=directory)
        assert found["files"] == [], directory


def test_an_include_above_the_disk_s_root_through_the_roots_keeps_its_reading():
    """PIN: what is left of an absolute include goes on as it did (cpp_index._through_roots); only a drive or a
    backslash at its front names nothing"""
    index = cpp_index.CppProjectIndex({"include_roots": ["inc"]}, [{"path": "x.h"}, {"path": "main.cpp"}])
    assert index._resolve("system:/../x.h", "main.cpp") == "x.h"


def test_a_bare_javascript_import_that_begins_with_a_backslash_names_nothing(tmp_path):
    """The lead's ruling of 2026-12-24: an import's text is a text the reader turns into a place, so one that begins
    with a backslash names nothing, as one that begins with a / does; through the model a project reaches, below a
    baseUrl"""
    _write(tmp_path, {"tsconfig.json": '{"compilerOptions": {"baseUrl": "./app"}}', "main.ts": "", "app/lib/b.ts": ""})
    index = js_aliases.JsAliasIndex(js_aliases.js_alias_model(tmp_path, ["main.ts", "app/lib/b.ts"]))
    assert [path for path, _ in index.steps("lib/b", "main.ts")] == ["app/lib/b"]   # the twin: a relative text
    assert index.steps("/lib/b", "main.ts") == []
    assert index.steps("\\lib/b", "main.ts") == []


def test_a_key_of_paths_that_begins_with_a_backslash_matches_no_import(tmp_path):
    """An import is judged before the keys are looked at, so a key written \\lib/* is never met, as a key /lib/* is not;
    on main the first one worked, at the project root too"""
    index = _aliases(tmp_path, {"tsconfig.json": json.dumps({"compilerOptions": {"paths": {
        "\\lib/*": ["src/*"], "/lib/*": ["src/*"], "lib/*": ["src/*"]}}}), "a.ts": "", "src/b.ts": ""})
    assert [path for path, _ in index.steps("lib/b", "a.ts")] == ["src/b"]
    assert index.steps("/lib/b", "a.ts") == []
    assert index.steps("\\lib/b", "a.ts") == []


def test_an_alias_goes_on_to_the_next_target_of_its_key(tmp_path):
    """A target that names nothing is passed over, so the import names what the next target gives"""
    index = _aliases(tmp_path, {"tsconfig.json": json.dumps({"compilerOptions": {"paths": {"@/*": ["C:/*", "src/*"]}}}),
                                "a.ts": "", "src/b.ts": ""})
    assert [path for path, _ in index.steps("@/b", "a.ts")] == ["src/b"]


def test_an_explicit_folder_that_is_absolute_leaves_nothing_out():
    """The explicitFolders of a synchronized folder go the road of its membership exceptions"""
    found = _xcode([_group("OUTER", ["SYNC"]),
                    _object("SYNC", "PBXFileSystemSynchronizedRootGroup", path="App", sourceTree="<group>",
                            explicitFolders=["C:/x", "\\x", "x"])])
    assert found["folders"] == {"App": ["x"]}


def test_an_absolute_exclude_keeps_no_package_out_that_a_member_depends_on_by_its_path():
    """Cargo: a path dependency of a member is a member too, unless exclude names it. An absolute exclude names nothing,
    so the package joins the workspace though its members do not name it"""
    manifests = {"": {"workspace": True, "members": ["a"], "exclude": ["/x"]},
                 "a": {"path_dependencies": {"x": "../x"}}, "x": {}}
    assert rust_crates._workspaces(manifests, ["a", "x"])["x"] == ""
    manifests[""]["exclude"] = ["x"]
    assert rust_crates._workspaces(manifests, ["a", "x"])["x"] == "x"   # the twin: a relative exclude


def test_a_bare_javascript_import_that_begins_with_a_backslash_names_no_workspace_package():
    """The same text at the step after the aliases, where one that begins with a / names no package either"""
    index = js_workspaces.JsWorkspaceIndex({"roots": {"": {}}, "packages": {
        "p": {"name": "\\x", "root": ""}, "q": {"name": "x", "root": ""}}})
    assert index.package_of("x/sub", "main.ts") == ("q", "sub")
    assert index.package_of("\\x", "main.ts") is None


def test_a_target_of_exports_is_judged_as_written_not_as_its_star_was_filled():
    """A target written * is relative, whatever the import puts in its place; a target written /* is absolute"""
    exports = {"./*": ["*"], "./abs/*": ["/*"], "./drive/*": ["C:/*"]}
    assert js_workspaces._export_targets(exports, "./\\x") == ["\\x"]
    assert js_workspaces._export_targets(exports, "./drive/x")[:1] == ["drive/x"]
