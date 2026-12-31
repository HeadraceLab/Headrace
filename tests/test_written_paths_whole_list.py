"""The list of the readers of a written path is whole (K2 line 3; the lead's ruling after the look k2l3g, whose three
readers outside the rule no reading had found: r.entry_points, baseline.file, the include directories of a
compile_commands.json).

A reader of a path that a configuration file, a manifest or a build file of the project writes goes through the rule
(headrace.project_paths), or stands in EXCEPTIONS with its reason. The readers are found in two ways:

- of a manifest, a build file or a compilation database: by following the text through the source, from the one reader of
  repository files to each function that makes a path of it or looks for a file at it (tests/_written_path_flow.py,
  whose cases, WAYS and LOST below, are what is known of it: of another shape nothing is claimed). NOT_SEEN below measures it
  on the package: each caller of the rule is asked again with the rule taken out, and all but those are found;
- of the rules file: by its key. Every kind of value of the table of keys (config_keys) is told apart here, and every key
  whose value is a free text or a glob is named, so a new kind fails, and so does a new key of such a kind, until it is.
  The keys inside r.require, r.artifacts, r.implicit_globals, r.side_effects and r.top_level have no row in that table:
  they are read out of the source of config_r, and named in INNER in the same way. The limits: which function reads a key is
  written here, not found, so a second reader of one is not seen; a key inside those five that its reader takes out before
  it asks _mapping, or that a helper reads one level further in, is not seen; and a key of the table whose kind is told in KINDS as one
  in which no path can stand passes without a name."""
import ast
import copy
import re

import pytest

import _written_path_flow as search
from headrace import config_keys
from test_written_paths_one_rule import CALLERS

_TREE = "a directory or a file of the scan, or one that holds a manifest found there, and a fixed file name"
_JUDGED = "a name the rule gave: judged where it was read, before it came here"
_NAME = "the name of a target, in the directory its format gives it; no path is written"
_KEY = "the key of a target, a product or a package in the model (<package>/<target>), no path"
_FORM = "the names of the scan brought to one form"
_DATABASE = ("a compile_commands.json: its format writes absolute paths, so an absolute one is judged by the place it "
             "leads to (CONFIG.md, section 2)")
_READ = "the one reader of repository files is handed "
_OWN = "a part of a name of the scan or of the model, put together again"
_TARGET_NAME = ("a directory by its fixed name, or by the name of a target, which its format calls no path: one written with .. "
                "is asked about where it leads, for one bit, the layout of a single target, as on main; no file is read there")

# (module, function) -> (what it does with the text, why that is no reading beside the rule)
EXCEPTIONS = {
    ("baseline", "inside_project"): (None, "baseline.file, by its key: normalised before it is judged, as from is; it "
                                     "names the file whose findings count as known, and a mistake in it must not take in "
                                     "a file it did not (CONFIG.md, section 2)"),
    ("core_second_opinion_run", "program_of"): (None, "second_opinion.command, by its key: a program as a person starts "
                                                "one, an absolute path among the ways to name it (CONFIG.md, section 18)"),
    ("checkers/r_structure", "project_findings"): (None, "r.require.gitignored, by its key: not under the rule yet, a "
                                                   "limit CONFIG.md, section 2, states (ledger row N-307)"),
    ("cpp_commands", "_project_dir"): ("isdir join normpath realpath", _DATABASE),
    ("cpp_commands", "_relative_inside"): ("relpath", _DATABASE),
    ("cpp_commands", "_within"): ("relpath", _DATABASE),
    ("cpp_projects", "_read_entries"): ("abspath join normpath", _DATABASE),
    ("cpp_projects", "_really_within"): ("realpath", _DATABASE),
    ("cpp_projects", "_abs"): ("join", _TREE),
    ("cpp_projects", "_cmake_dirs"): ("isfile join", _TREE),
    ("cpp_index", "CppProjectIndex._ancestor_ranks"): ("text", _OWN),
    ("cpp_projects", "read_compile_database"): ("read", _READ + _TREE),
    ("cpp_projects", "_existing_databases"): ("isfile lexists read", _TREE),
    ("cpp_projects", "_project_roots"): ("join", _TREE),
    ("cpp_projects", "_root_entries"): ("isdir", _TREE),
    ("cpp_projects", "_strong_build_file"): ("join scandir", _TREE),
    ("cpp_projects", "_subdirectories"): ("scandir", _TREE),
    ("cpp_projects", "cpp_manifest_signature"): ("join stat", _TREE),
    ("cpp_projects", "cpp_project_model"): ("isdir", _TREE),
    ("cpp_projects", "database_candidates.under"): ("join", _TREE),
    ("checkers/coverage_languages", "_CoverageLanguages._r_built_in"): ("/", _TREE),
    ("csharp_projects", "_nearest_props"): ("isfile join", _TREE + "; the directory of a ProjectReference: " + _JUDGED),
    ("csharp_projects", "build_project_model"): ("join", _TREE + "; the directory of a ProjectReference: " + _JUDGED),
    ("csharp_projects", "csharp_manifest_signature"): ("join stat", _TREE),
    ("csharp_projects", "find_csharp_manifests"): ("join scandir", _TREE),
    ("detection", "_detection_load"): ("abspath join read", _TREE),
    ("go_modules", "_normalize"): ("normpath", _FORM),
    ("go_modules", "_read_module_path"): ("join read", _TREE),
    ("go_modules", "_read_text"): ("join read", _TREE),
    ("js_aliases", "_Reader.regular"): ("join stat", _JUDGED),
    ("js_aliases", "_Reader._read"): ("read", _READ + _TREE + "; or, for an extends or a reference, " + _JUDGED),
    ("js_aliases", "_imports"): ("join", _TREE),
    ("js_aliases", "_paths"): ("normpath", _FORM),
    ("js_aliases", "_read_model"): ("join lexists", _TREE),
    ("js_aliases", "_stats"): ("join stat", _JUDGED),
    ("js_workspaces", "_join"): ("f", _TREE),
    ("js_workspaces", "_read"): ("read", _READ + _TREE),
    ("msbuild", "_load"): ("read", _READ + _TREE + "; or, for a ProjectReference, " + _JUDGED),
    ("msbuild", "_read_bytes"): ("read", _READ + _TREE),
    ("php_composer", "_normalize"): ("normpath", _FORM),
    ("php_composer", "_read_manifest"): ("join read", _TREE),
    ("php_packages", "PhpPackageIndex._candidate"): ("join", "the directory of a prefix, " + _JUDGED + ", and the file "
                                                     "PSR-4 or PSR-0 makes of a class name"),
    ("r_manifests", "_holds_workdir_marker"): ("join scandir", _TREE),
    ("r_manifests", "_read"): ("read", _READ + _TREE),
    ("r_manifests", "_normalize"): ("normpath", _FORM),
    ("r_manifests", "_subproject"): ("isdir join", _TREE),
    ("r_manifests", "r_manifest_signature"): ("join scandir", _TREE),
    ("rust_crates", "_package_roots"): ("exists f", _NAME + "; a [lib] path or a target's: " + _JUDGED),
    ("rust_crates", "_package_roots.add"): ("exists", _NAME + "; a [lib] path or a target's: " + _JUDGED),
    ("rust_crates", "_place_unreached.inner"): ("exists", _TREE),
    ("rust_crates", "_read_manifest"): ("join read", _TREE),
    ("rust_crates", "_discovered_targets"): ("text", _OWN),
    ("rust_crates", "_walk"): ("join", "the directory of an inline module, by the module's name; a #[path] goes through "
                               "the rule there"),
    ("rust_lints", "_candidate_roots"): ("f", _NAME + "; every root goes through the rule before it is looked for"),
    ("rust_lints", "rust_locations"): ("exists", _TREE),
    ("swift_index", "SwiftModuleIndex.__init__"): ("f", _KEY),
    ("swift_index", "SwiftModuleIndex._folder_module"): ("+", _TREE),
    ("swift_index", "SwiftModuleIndex._index_xcode_targets"): ("f", _KEY),
    ("swift_index_links", "_normalize"): ("normpath", _FORM),
    ("swift_index_modules", "_IndexModules._dependency_keys"): ("f", _KEY),
    ("swift_index_modules", "_IndexModules._index_edges"): ("f", _KEY),
    ("swift_index_modules", "_IndexModules._product_keys"): ("f", _KEY),
    ("swift_manifest", "_Manifest.dependencies"): ("f", _KEY),
    ("swift_package_files", "_claim_targets"): ("f", _KEY),
    ("swift_package_files", "_join"): ("join", _TREE + "; or " + _NAME),
    ("swift_package_files", "_lies_inside"): ("realpath", _TREE),
    ("swift_package_files", "_read_manifest"): ("read", _READ + _TREE),
    ("swift_package_files", "_read_pbxproj"): ("abspath join read stat", _TREE),
    ("swift_packages", "_directory_facts"): ("f join scandir", _TREE),
    ("swift_packages", "_implicit_module"): ("+", _TREE),
    ("swift_packages", "_is_dir"): ("isdir join", _TARGET_NAME),
    ("swift_packages", "_second_names"): ("f", _KEY),
    ("swift_packages", "_subdirectories"): ("join scandir", _TREE),
    ("swift_packages", "swift_manifest_signature"): ("join stat", _TREE),
    ("swift_xcode", "_clean"): ("normpath", _JUDGED),
}

# The callers of the rule that make a path beside it: what each does, and of what
BESIDE_THE_RULE = {
    ("js_aliases", "JsAliasIndex.steps"): ("join", "the import, judged above, below the baseUrl, " + _JUDGED),
    ("js_workspaces", "JsWorkspaceIndex._package_bases"): ("+", "the subpath of an import, which goes to join_made below"),
    ("swift_xcode", "_place"): ("join", "the path judged above, below its group's or the project's directory"),
}


@pytest.fixture(scope="module")
def found():
    return search.flow()


def test_every_reader_of_a_path_a_manifest_writes_asks_the_rule_or_is_an_exception(found):
    """A reader that is not listed, one that does more with the text than its line says, and a line whose reader is gone"""
    sites = {key: " ".join(sorted(made)) for key, made in found.sites().items() if not found.asks_the_rule(key)}
    assert sites == {key: made for key, (made, _) in EXCEPTIONS.items() if made is not None}


def test_a_caller_of_the_rule_makes_no_other_path_than_the_one_its_line_says(found):
    """That a function asks the rule of one text says nothing of a second (the look k2l3h-5)"""
    sites = {key: " ".join(sorted(made)) for key, made in found.sites().items() if found.asks_the_rule(key)}
    assert sites == {key: made for key, (made, _) in BESIDE_THE_RULE.items()}


def test_a_reader_that_asks_the_rule_is_a_caller_of_the_table(found):
    assert {key for key in found.sites() if found.asks_the_rule(key)} <= set(CALLERS)
    assert not set(EXCEPTIONS) & set(CALLERS)


def test_the_files_the_search_starts_from_are_those_that_write_paths(found):
    """The kinds of file it leaves out are kinds of the one reader's table, and it starts in every module that reads one"""
    from headrace.repository_files import FILE_KINDS
    assert search.OTHER_KINDS < set(FILE_KINDS)
    assert found.readers == {"checkers/naming", "cpp_projects", "detection", "go_modules", "js_aliases", "js_workspaces",
                             "jvm_detection", "msbuild", "php_composer", "r_manifests", "rust_crates", "rust_lints",
                             "swift_package_files"}


# --- what the search sees ---------------------------------------------------------------------------------------------

# The callers of the rule that the search does not find when they join by themselves, each with the reason
_SOURCE = "the path stands in a source file"
_ELSEWHERE = "it joins nothing: it asks the host about the name that its module's join gave, which is found"
NOT_SEEN = {
    ("cpp_index", "_IncludeLookup._through_roots"): _SOURCE,
    ("cpp_index", "_IncludeLookup._resolve"): _SOURCE,
    ("js_workspaces", "JsWorkspaceIndex.package_of"): _SOURCE,
    ("csharp_projects", "_project_items"): _ELSEWHERE,
    ("js_aliases", "_Chains._extended"): _ELSEWHERE,
}


class _WithoutTheRule(ast.NodeTransformer):
    """The package as if each caller joined by itself: join_written and join_made become posixpath.join, and
    absolute_as_written a look at the disk"""
    def visit_Call(self, node):
        self.generic_visit(node)
        name = search.called(node.func)
        if name in ("join_written", "join_made", "absolute_as_written"):
            node.func = ast.parse("os.path.exists" if name == "absolute_as_written" else "posixpath.join", mode="eval").body
        return node


def test_the_search_finds_every_caller_of_the_rule_once_it_joins_by_itself(found):
    changed = {module: _WithoutTheRule().visit(copy.deepcopy(tree)) for module, tree in search.trees().items()}
    sites = set(search.flow(changed).sites())
    assert {key for key in found.functions if found.asks_the_rule(key) and key not in sites} == set(NOT_SEEN)


_STAND_IN = "import json\nimport os\nfrom .repository_files import FILE_KINDS, read_repository_file\n" \
        "def _facts(root):\n    return json.loads(read_repository_file(root, 'm', FILE_KINDS['{}']).data)\n"


def _sites(code, kind="composer", **more):
    modules = {"reader": _STAND_IN.replace("{}", kind) + code, **more}
    return set(search.flow({module: ast.parse(text) for module, text in modules.items()}).sites())


@pytest.mark.parametrize("code", [
    "def look(root):\n    return os.path.isfile(os.path.join(root, _facts(root)['entry']))\n",
    "def look(root):\n    for item in _facts(root).get('entries') or ():\n        yield root / str(item).strip()\n",
    "def look(root):\n    return [os.path.normpath(item) for item in _facts(root)['entries']]\n",
    "def look(root):\n    return {f'{root}/{item}' for item in _facts(root)['entries']}\n",
    "def look(path):\n    return os.stat(path)\ndef model(root):\n    return [look(item) for item in _facts(root)]\n",
    "class Model:\n    def __init__(self, facts):\n        self.facts = facts\n    def look(self):\n"
    "        return os.path.join('d', self.facts['entry'])\ndef model(root):\n    return Model(_facts(root))\n",
    # the shapes of the look k2l3h-3: read with no join before, and the joins that name no module of paths
    "def look(root):\n    return read_repository_file(root, _facts(root).get('include'), FILE_KINDS['composer']).data\n",
    "def look(root):\n    return open(_facts(root)['include'])\n",
    "from pathlib import Path\ndef look(root):\n    return Path(root, _facts(root)['entry'])\n",
    "from posixpath import join\ndef look(root):\n    return join('d', _facts(root)['entry'])\n",
    "def look(root):\n    return '/'.join(['d', _facts(root)['entry']])\n",
    "def look(root):\n    return '%s/%s' % ('d', _facts(root)['entry'])\n",
    "def look(root):\n    return '{}/{}'.format('d', _facts(root)['entry'])\n",
    # the shapes of the looks k2l3i-1 and k2l3i-x1. By keyword
    "def look(root):\n    return read_repository_file(root, rel=_facts(root)['include'], kind=FILE_KINDS['composer']).data\n",
    "def look(root):\n    return os.stat(path=_facts(root)['entry'])\n",
    "def look(root):\n    return '{d}/{t}'.format(d='d', t=_facts(root)['entry'])\n",
    # a lambda, and a function handed as a value
    "def look(root):\n    return list(filter(lambda item: os.path.isfile(os.path.join(root, item)), _facts(root)['entries']))\n",
    "def look(root):\n    return sorted(_facts(root)['entries'], key=lambda item, root=root: os.stat(root + '/' + item).st_size)\n",
    "def look(root):\n    return (lambda item: os.stat(item))(_facts(root)['entry'])\n",
    "def look(root):\n    return any(map(os.path.isfile, _facts(root)['entries']))\n",
    "def look(path):\n    return os.stat(path)\ndef model(root):\n    return list(map(look, _facts(root)['entries']))\n",
    "from functools import partial\ndef look(root):\n    return list(map(partial(os.path.join, root), _facts(root)['entries']))\n",
    # looks the table did not hold
    "def look(root):\n    return list(os.walk(_facts(root)['entry']))\n",
    "import glob\ndef look(root):\n    return glob.glob(_facts(root)['entry'])\n",
    "def look(root):\n    return root.glob(_facts(root)['entry'])\n",
    "def look(root):\n    return os.access(_facts(root)['entry'], os.R_OK)\n",
    "def look(root):\n    return os.readlink(_facts(root)['entry'])\n",
    # the separator by its name
    "def look(root):\n    return root + os.sep + _facts(root)['entry']\n",
    "def look(root):\n    return f\"{root}{os.sep}{_facts(root)['entry']}\"\n",
    "def look(root):\n    return os.sep.join([root, _facts(root)['entry']])\n",
    "_SLASH = '/'\ndef look(root):\n    return root + _SLASH + _facts(root)['entry']\n",
    "_SLASH = '/'\ndef look(root):\n    return _SLASH.join(['d', _facts(root)['entry']])\n",
    "_BELOW = '%s/%s'\ndef look(root):\n    return _BELOW % ('d', _facts(root)['entry'])\n",
    # the package's own looks
    "from .repository_files import look_repository_file\ndef look(root):\n"
    "    return look_repository_file(root, _facts(root)['include'], FILE_KINDS['composer']) is None\n",
    "from .safe_io import path_is_file\ndef look(root):\n    return path_is_file(_facts(root)['include'])\n",
    "from .safe_io import is_real_dir\ndef look(root):\n    return is_real_dir(root, _facts(root)['include'])\n",
    "from . import unsearchable\ndef look(root):\n    return unsearchable.listing(_facts(root)['include']).names\n"])
def test_the_search_follows_a_text_to_where_it_is_made_a_path(code):
    assert {name.split(".")[-1] for _, name in _sites(code)} == {"look"}


@pytest.mark.parametrize("kind", ["FILE_KINDS['composer']", "kind=FILE_KINDS['composer']", "_KIND"])
def test_a_manifest_read_as_a_source_file_is_read_is_written(kind):
    """source_decoding.read_source_file with the kind of a manifest, in a module that reads one in this way alone"""
    given = kind if kind.startswith("kind=") else f"None, {kind}"
    found = search.flow({"reader": ast.parse(
        "import os\nfrom .repository_files import FILE_KINDS\nfrom .source_decoding import read_source_file\n"
        "_KIND = FILE_KINDS['composer']._replace(cap=9)\n"
        f"def look(root):\n    return os.path.join(root, read_source_file(root, 'm', {given}).strip())\n")})
    assert found.readers == {"reader"} and set(found.sites()) == {("reader", "look")}


def test_a_separator_of_another_module_is_read_there():
    code = "from .marks import SLASH\ndef look(root):\n    return root + SLASH + _facts(root)['entry']\n"
    assert _sites(code, marks="SLASH = '/'\n") == {("reader", "look")}


def test_the_looks_of_the_package_are_functions_of_the_modules_they_are_told_of():
    trees = search.trees()
    for module, names in search.OWN_LOOKS.items():
        assert module in search._THROUGH
        assert names <= {node.name for node in trees[module].body if isinstance(node, ast.FunctionDef)}, module


# THE CLAIM of the search is these cases: shapes in which it is known to follow a written text, by the numbers of its
# docstring. A case is lost when its way is taken out of the search. It is the text of the module that reads the manifest, or
# that and other modules by name; the function look makes the path
_OTHER = "import os\nfrom .reader import _facts\n"
WAYS = {
    "W1": ["def look(root):\n    return os.stat(_facts(root))\n"],
    "W2": ["def look(root):\n    text = _facts(root)\n    return os.stat(text)\n",
           "def look(root):\n    text: str = _facts(root)\n    return os.stat(text)\n",
           "def look(root):\n    text = ''\n    text += _facts(root)\n    return os.stat(text)\n",
           "def look(root):\n    if (text := _facts(root)):\n        return os.stat(text)\n",
           "def look(root):\n    one, two = _facts(root)\n    return os.stat(two)\n",
           "def look(root):\n    one, *rest = _facts(root)\n    return os.stat(rest)\n"],
    "W3": ["def model(root):\n    text = _facts(root)\n    def look():\n        return os.stat(text)\n    return look\n",
           "_KEPT = _facts('.')\ndef look(root):\n    return os.stat(_KEPT)\n"],
    "W4": ["def look(root):\n    for item in _facts(root):\n        os.stat(item)\n",
           "def look(root):\n    return [os.stat(item) for item in _facts(root)]\n"],
    "W5": ["def look(root):\n    return os.stat(_facts(root) + '.json')\n",
           "def look(root):\n    return os.stat(f'{_facts(root)}.json')\n",
           "def look(root):\n    return os.stat((_facts(root) or 'm', 1)[0])\n",
           "def look(root):\n    return os.stat(_facts(root) if root else 'm')\n",
           "def look(root):\n    return os.stat([_facts(place) for place in root][0])\n",
           "def look(root):\n    return os.stat({place: _facts(place) for place in root}['m'])\n",
           "def look(root):\n    return os.stat(text := _facts(root))\n"],
    "W6": ["def model(root):\n    return {'entry': _facts(root)}\ndef look(held):\n    return os.stat(held['entry'])\n",
           "def model(root):\n    return {'entry': _facts(root)}\ndef look(held):\n    return os.stat(held.get('entry'))\n",
           "def model(root, held):\n    held['entry'] = _facts(root)\ndef look(held):\n    return os.stat(held['entry'])\n",
           ("", {"model": _OTHER + "def model(root):\n    return {'entry': _facts(root)}\n",
                 "index": _OTHER + "def look(held):\n    return os.stat(held['entry'])\n"}),
           "def model(root):\n    return {'entry': _facts(root)}\ndef look(held):\n    return os.stat(held.pop('entry'))\n",
           "def model(root):\n    return {'entry': _facts(root)}\ndef look(held):\n    return os.stat(held.setdefault('entry'))\n",
           "def look(root, held):\n    return os.stat(held.get('entry', _facts(root)))\n"],
    "W7": ["def look(root):\n    held = {}\n    held[root] = _facts(root)\n    return os.stat(held['m'])\n",
           "def look(root):\n    return os.stat({root: _facts(root)}['m'])\n",
           "def look(root):\n    return os.stat(list({_facts(root): 1})[0])\n"],
    "W8": [f"def look(root):\n    held = made()\n    held.{fill}\n    return os.stat(held)\n" for fill in (
           "append(_facts(root))", "add(_facts(root))", "extend(_facts(root))", "update(_facts(root))",
           "insert(0, _facts(root))", "setdefault('m', _facts(root))")] + [
           "def model(root, held):\n    held.entry.append(_facts(root))\ndef look(held):\n    return os.stat(held.entry[0])\n",
           "def model(root, held):\n    held['entry'].append(_facts(root))\ndef look(held):\n    return os.stat(held['entry'][0])\n"],
    "W9": ["def model(root, held):\n    held.entry = _facts(root)\ndef look(held):\n    return os.stat(held.entry)\n",
           ("def model(root, held):\n    held.entry = _facts(root)\n",
            {"index": _OTHER + "def look(held):\n    return os.stat(held.entry)\n"})],
    "W10": ["def model(root):\n    return _facts(root)\ndef look(root):\n    return os.stat(model(root))\n",
            "def model(root):\n    yield _facts(root)\ndef look(root):\n    return os.stat(next(model(root)))\n",
            "def model(root):\n    yield from _facts(root)\ndef look(root):\n    return os.stat(next(model(root)))\n",
            "def look(root):\n    def model():\n        return _facts(root)\n    return os.stat(model())\n",
            "class Model:\n    def entry(self, root):\n        return _facts(root)\n"
            "def look(held, root):\n    return os.stat(held.entry(root))\n",
            ("", {"index": _OTHER + "def look(root):\n    return os.stat(_facts(root))\n"}),
            ("", {"index": "import os\nfrom . import reader\ndef look(root):\n    return os.stat(reader._facts(root))\n"}),
            "def model(root):\n    def text():\n        return _facts(root)\n    def look():\n        return os.stat(text())\n    return look\n",
            ("class Model:\n    def entry(self, root):\n        return _facts(root)\n",
             {"index": "import os\nfrom .reader import Model\ndef look(held, root):\n    return os.stat(held.entry(root))\n"})],
    "W11": ["def look(place, path):\n    return os.stat(path)\ndef model(root):\n    return look(root, _facts(root))\n",
            "def look(place, path):\n    return os.stat(path)\ndef model(root):\n    return look(root, path=_facts(root))\n",
            "def look(place, path):\n    return os.stat(path)\ndef model(root):\n    return look(*_facts(root))\n",
            "def look(place, path):\n    return os.stat(path)\ndef model(root):\n    return look(**_facts(root))\n",
            "def look(*paths):\n    return os.stat(paths[1])\ndef model(root):\n    return look(root, _facts(root))\n"],
    "W12": [head + f"def model(root):\n    return Model({handed}_facts(root))\ndef look(held):\n    return os.stat(held.entry)\n"
            for head in ("class Model:\n    def __init__(self, entry):\n        self.entry = entry\n",
                         "class Model(NamedTuple):\n    entry: str\n") for handed in ("", "entry=")],
    "W13": ["def look(root):\n    return os.stat(_facts(root).entry)\n", "def look(root):\n    return os.stat(_facts(root)['entry'])\n",
            "def look(root):\n    return os.stat(_facts(root).strip())\n"],
    "W14": ["def look(root):\n    return os.stat(str(_facts(root)))\n", "def look(root):\n    return os.stat(dict(m=_facts(root)))\n"],
    "W15": ["def look(root):\n    return each(lambda item: os.stat(item), _facts(root))\n",
            "def look(root):\n    return (lambda item: os.stat(item))(_facts(root))\n",
            "def look(root):\n    return _facts(root).each(lambda item: os.stat(item))\n"],
    "W16": ["def look(path):\n    return os.stat(path)\ndef model(root):\n    return list(map(look, _facts(root)))\n",
            "def look(place, path):\n    return os.stat(path)\ndef model(root):\n    return map(partial(look, root), _facts(root))\n",
            "def look(path):\n    return os.stat(path)\ndef model(root):\n    texts = _facts(root)\n    texts.sort(key=look)\n",
            "def look(root):\n    return any(map(os.path.isfile, _facts(root)))\n"],
    "W17": ["class Base:\n    def __init__(self, entry):\n        self.entry = entry\nclass Model(Base):\n    pass\n"
            "def model(root):\n    return Model(entry=_facts(root))\ndef look(held):\n    return os.stat(held.entry)\n"],
    "S1": ["def look(root):\n    return os.path.join(root, _facts(root))\n",
           "from posixpath import join\ndef look(root):\n    return join(root, _facts(root))\n",
           "def look(root):\n    return root.joinpath(_facts(root))\n"],
    "S2": ["def look(root):\n    return read_repository_file(root, _facts(root), FILE_KINDS['composer'])\n"],
    "S3": [f"def look(root):\n    return {name}(_facts(root))\n" for name in ("Path", "PurePath", "PurePosixPath", "open")],
    "S4": ["def look(root):\n    return '/'.join([root, _facts(root)])\n",
           "def look(root):\n    return '{}/{}'.format(root, _facts(root))\n"],
    "S5": ["from .safe_io import path_is_file\ndef look(root):\n    return path_is_file(_facts(root))\n",
           "from . import safe_io\ndef look(root):\n    return safe_io.path_is_file(_facts(root))\n"],
    "S6": ["def look(root):\n    return os.stat(_facts(root))\n", "def look(root):\n    return os.stat(path=_facts(root))\n",
           "def look(root):\n    return _facts(root).is_file()\n"],
    "S7": ["def look(root):\n    return '%s/%s' % (root, _facts(root))\n"],
    "S8": ["def look(root):\n    return root / _facts(root)\n"],
    "S9": ["def look(root):\n    return root + '/' + _facts(root)\n", "def look(root):\n    return 'd/' + _facts(root)\n"],
    "S10": ["def look(root):\n    return f'{root}/{_facts(root)}'\n"],
    "S11": ["def look(root):\n    return root + os.sep + _facts(root)\n",
            "_SLASH = '/'\ndef look(root):\n    return root + _SLASH + _facts(root)\n",
            ("from .marks import SLASH\ndef look(root):\n    return root + SLASH + _facts(root)\n", {"marks": "SLASH = '/'\n"})],
}


# Shapes in which the search is known to lose a text, or takes what it gives for no text, by the numbers of its docstring.
# One that is closed fails here, and goes to WAYS
LOST = {
    "L1": [
        "def model(root):\n    return {'lib': _facts(root)['lib']}\ndef look(root):\n    return [os.stat(path) for path in model(root).values()]\n",
        "def model(root):\n    return {'lib': _facts(root)['lib']}\ndef look(root, kind):\n    return os.stat(model(root)[kind])\n"],
    "L2": [
        "class Model:\n    def __init__(self, facts):\n        self.facts = facts\n    @property\n    def entry(self):\n"
        "        return self.facts['entry']\ndef look(root):\n    return os.stat(Model(_facts(root)).entry)\n"],
    "L3": [
        "class Base:\n    def __init__(self, facts):\n        self.facts = facts\n    def look(self):\n        return os.stat(self.facts['entry'])\n"
        "class Model(Base):\n    pass\ndef model(root):\n    return Model(_facts(root))\n",
        "class Base:\n    def __init__(self, entry):\n        self.facts = entry\nclass Model(Base):\n"
        "    pass\ndef model(root):\n    return Model(entry=_facts(root))\ndef look(held):\n"
        "    return os.stat(held.facts)\n"],
    "L4": [
        "import io\ndef look(root):\n    with io.StringIO(_facts(root)['list']) as lines:\n        return [os.stat(line) for line in lines]\n",
        "def look(root):\n    match _facts(root):\n        case {'entry': entry}:\n            return os.stat(entry)\n"],
    "L5": [
        "def _collect(facts, into):\n    into.append(facts['entry'])\n"
        "def look(root):\n    found = []\n    _collect(_facts(root), found)\n    return [os.stat(path) for path in found]\n"],
    "L6": [
        "def look(root):\n    found = []\n    def add(path):\n        found.append(path)\n    add(_facts(root)['entry'])\n    return os.stat(found[0])\n"],
    "L7": [
        "def look(root):\n    table = {}\n    table.setdefault(root, []).append(_facts(root)['entry'])\n    return os.stat(table[root][0])\n"],
    "L8": [
        "_KEPT = {}\ndef _fill(root):\n    _KEPT[root] = _facts(root)\ndef look(root):\n    return os.stat(_KEPT[root]['entry'])\n",
        "_KEPT = None\ndef _fill(root):\n    global _KEPT\n    _KEPT = _facts(root)\ndef look():\n    return os.stat(_KEPT['entry'])\n"],
    "L9": [
        ("from .shapes import Model\ndef make(root):\n    return Model(_facts(root))\n",
         {"shapes": "class Model:\n    def __init__(self, facts):\n        self.facts = facts\n",
          "index": "import os\nfrom .reader import make\ndef look(root):\n    return os.stat(make(root).facts['entry'])\n"})],
    "L10": [
        ("", {"middle": "from .reader import _facts\n",
              "index": "import os\nfrom .reader import FILE_KINDS\nfrom .middle import _facts\ndef look(root):\n"
              "    return os.stat(_facts(root))\n"})],
    "L11": [
        "def look(**paths):\n    return os.stat(paths['entry'])\ndef model(root):\n    return look(entry=_facts(root)['entry'])\n",
        "def look(*paths, **more):\n    return os.stat(paths[0])\ndef model(root):\n    return look(_facts(root)['entry'])\n",
        "def look(*paths):\n    return os.stat(paths[0])\ndef model(root):\n    return look(*_facts(root))\n",
        "def look(*, path):\n    return os.stat(path)\ndef model(root):\n    return look(**_facts(root))\n"],
    "L12": [
        "class Model:\n    def __init__(self, place, entry):\n        self.entry = entry\ndef model(root):\n"
        "    return Model(*_facts(root))\ndef look(held):\n    return os.stat(held.entry)\n",
        "class Model:\n    def __init__(self, entry):\n        self.entry = entry\ndef model(root):\n"
        "    return Model(**_facts(root))\ndef look(held):\n    return os.stat(held.entry)\n",
        "class Model:\n    def __init__(self, *entry):\n        self.entry = entry\ndef model(root):\n"
        "    return Model(_facts(root))\ndef look(held):\n    return os.stat(held.entry)\n"],
    "L13": [
        "def look(root):\n    held = {}\n    held.update(entry=_facts(root)['main'])\n    return os.stat(held['entry'])\n"],
    "L14": [
        "def look(root):\n    there = lambda item: os.stat(item)\n    return there(_facts(root)['entry'])\n"],
    "L15": [
        "def look(root):\n    return (lambda item=_facts(root)['entry']: os.stat(item))()\n",
        "def look(root, places):\n    return map(lambda place, item='': os.stat(item), places, _facts(root)['entries'])\n"],
    "L16": [
        "def look(root, each):\n    return each(os.stat, _facts(root)['entries'])\n"],
    "L17": [
        "from itertools import starmap\ndef look(root, rel):\n    return os.stat(rel)\n"
        "def model(root):\n    return list(starmap(look, [(root, item) for item in _facts(root)['entries']]))\n",
        "from functools import reduce\ndef look(base, part):\n    return base / part\n"
        "def model(root):\n    return reduce(look, _facts(root)['parts'], root)\n",
        "from functools import partial\ndef look(root, rel):\n    return os.stat(rel)\n"
        "def model(root):\n    return partial(look, rel=_facts(root)['entry'])\n",
        "def look(path):\n    return os.stat(path)\ndef model(root):\n    return min(root, _facts(root)['entry'], key=look)\n",
        "def look(path):\n    return os.stat(path)\ndef model(root):\n    texts = _facts(root)\n    texts.sort(key=look, reverse=True)\n",
        "from functools import partial\ndef look(root):\n"
        "    return list(map(partial(lambda base, item: os.path.join(base, item), root), _facts(root)['entries']))\n",
        "from functools import partial\ndef look(root):\n    return partial(os.path.join, root)(_facts(root)['entry'])\n",
        "def look(root):\n    for facts in map(_facts, [root]):\n        yield os.stat(facts['entry'])\n"],
    "L18": [
        "def look(root):\n    return each(lambda *, item: os.stat(item), item=_facts(root))\n",
        "def look(root):\n    return each(lambda **more: os.stat(more['item']), item=_facts(root))\n"],
    "L19": [
        "class Model:\n    def read(self, root):\n        return _facts(root)\ndef look(held, root):\n"
        "    return os.stat(held.read(root))\n",
        "class Model:\n    def add(self, path):\n        return os.stat(path)\ndef model(held, root):\n"
        "    held.add(_facts(root))\n"],
    "L20": [
        "def find(root):\n    return _facts(root)\ndef look(root):\n    return os.stat(find(root))\n"],
    "L21": [
        "def look(root):\n    return os.stat({0: _facts(root)}[0])\n"],
    "L22": [
        "_TABLE = {}\ndef look(root):\n    return os.stat(_TABLE.get(_facts(root)))\n"],
    "L23": [
        "class Model:\n    entry = _facts('.')\n    def look(self):\n        return os.stat(self.entry)\n"],
    "L24": [
        "def model(root):\n    class Model:\n        def __init__(self, entry):\n"
        "            self.entry = entry\n    return Model(_facts(root))\ndef look(held):\n"
        "    return os.stat(held.entry)\n"],
    "L25": [
        "if os.name == 'nt':\n    def look(root):\n        return os.stat(_facts(root))\nelse:\n"
        "    def look(root):\n        return None\n",
        "class Model:\n    @property\n    def entry(self):\n        return os.stat(_facts('.'))\n"
        "    @entry.setter\n    def entry(self, value):\n        pass\n"],
    "L26": [
        "class Model:\n    def look(self, path):\n        return os.stat(path)\ndef model(held, root):\n"
        "    return Model.look(held, _facts(root))\n",
        "class Base:\n    def __init__(self, path):\n        os.stat(path)\nclass Model(Base):\n"
        "    def __init__(self, path):\n        Base.__init__(self, path)\ndef model(root):\n"
        "    return Model(_facts(root))\n"],
    "L27": [
        "def look(root):\n    return os.stat(**{'path': _facts(root)['entry']})\n",
        "def look(root):\n    return '%(d)s/%(t)s' % {'d': root, 't': _facts(root)}\n"],
    "L28": [
        "def look(root):\n    return os.stat(_facts(root) == 'm')\n",
        "def look(root):\n    return os.stat(not _facts(root))\n",
        "def look(root):\n    return os.stat('a' if _facts(root) else 'b')\n",
        "def look(root):\n    return os.stat(len(_facts(root)))\n"],
    "L29": [
        "def _load(root, rel, kind=None):\n    return read_repository_file(root, rel, kind or FILE_KINDS['source']).data\n"
        "def look(root):\n    return os.path.join(root, _load(root, 'm', FILE_KINDS['composer']))\n",
        "def _load(root, rel, kind):\n    if rel.endswith('.c'):\n        return read_repository_file(root, rel, FILE_KINDS['source']).data\n"
        "    return read_repository_file(root, rel, kind).data\n"
        "def look(root):\n    return os.path.join(root, _load(root, 'm', FILE_KINDS['composer']))\n",
        "def _load(root, rel, kind):\n    if rel == 'b':\n        return read_repository_file(root, rel, FILE_KINDS['baseline']).data\n"
        "    return read_repository_file(root, rel, kind).data\n"
        "def look(root):\n    return os.path.join(root, _load(root, 'm', FILE_KINDS['composer']))\n"],
    "L30": [
        "from .repository_files import read_repository_file as read\ndef look(root):\n"
        "    return os.stat(read(root, 'm', FILE_KINDS['composer']).data)\n"],
    "L31": [
        "from headrace.safe_io import path_is_file\ndef look(root):\n    return path_is_file(_facts(root)['include'])\n"],
    "L32": [
        "def look(root):\n    return os.path.getsize(_facts(root)['entry'])\n"],
    "L33": [
        "def look(root):\n    return root.with_name(_facts(root)['entry'])\n",
        "def look(root):\n    return os.path.expanduser(_facts(root)['entry'])\n",
        "def look(root):\n    return os.path.commonpath([root, _facts(root)['entry']])\n",
        "from pathlib import PosixPath\ndef look(root):\n    return PosixPath(_facts(root)['entry'])\n"],
    "L34": [
        "from .unsearchable import missing_words\ndef look(root):\n    return missing_words(_facts(root)['include'])\n",
        "from .utils import is_real_dir\ndef look(root):\n    return is_real_dir(root, _facts(root)['include'])\n",
        "from .source_walk import walk_source_files\ndef look(root):\n    return walk_source_files(_facts(root)['include'])\n",
        "from .project_place import contains\ndef look(root):\n"
        "    return contains(root, _facts(root)['include'])\n"],
    "L35": [
        "def look(root):\n    return _facts(root)['entry'] + '/' + 'x.json'\n"],
    "L36": [
        "def look(root):\n    place = root\n    place /= _facts(root)['entry']\n",
        "def look(root):\n    return f\"{root}/lib{_facts(root)['entry']}\"\n",
        "def look(root):\n    return 'src/lib' + _facts(root)['entry']\n",
        "def look(root):\n    return ''.join([root, '/', _facts(root)['entry']])\n",
        "def look(root):\n    return f'{root}/' + _facts(root)['entry']\n",
        "def look(root):\n    return '%s%s%s' % (root, os.sep, _facts(root)['entry'])\n",
        "def look(root):\n    return 'src/*.c'.replace('*', _facts(root)['entry'])\n",
        "def look(root):\n    return b'd/' + _facts(root)['entry'].encode()\n"],
    "L37": [
        "def look(root):\n    return f'my files/{_facts(root)}'\n",
        "def look(root):\n    return 'my files/' + _facts(root)\n",
        "def look(root):\n    return 'my files/%s' % _facts(root)\n"],
    "L38": [
        "def look(root):\n    slash = '/'\n    return root + slash + _facts(root)['entry']\n",
        "from os import sep\ndef look(root):\n    return root + sep + _facts(root)['entry']\n",
        "_SLASH: str = '/'\ndef look(root):\n    return root + _SLASH + _facts(root)['entry']\n",
        "_ONE = '/'\n_SLASH = _ONE\ndef look(root):\n    return root + _SLASH + _facts(root)['entry']\n",
        "_SLASH, _DOT = '/', '.'\ndef look(root):\n    return root + _SLASH + _facts(root)\n",
        "if os.name:\n    _SLASH = '/'\ndef look(root):\n    return root + _SLASH + _facts(root)\n",
        "class Marks:\n    SLASH = '/'\ndef look(root):\n    return root + Marks.SLASH + _facts(root)\n"],
    "L39": [
        "from pathlib import Path as P\ndef look(root):\n    return P(_facts(root)['entry'])\n",
        "from posixpath import join as put\ndef look(root):\n    return put(root, _facts(root)['entry'])\n"],
}

# Shapes in which it names a function that makes no path of the text
TOO_MUCH = {
    "N1": [
        "def look(package):\n    return f\"{package}/{_facts(package)['name']}\"\n"],
    "N2": [
        "def look(root, item):\n    sorted(_facts(root), key=lambda item: len(item))\n"
        "    return os.stat(item)\n",
        "def look(root, item):\n    len([item for item in _facts(root)])\n    return os.stat(item)\n"],
    "N3": [
        "def look(root, stat):\n    return min(stat, _facts(root))\n"],
    "N4": [
        "def look(root):\n    return open(root, encoding=_facts(root))\n"],
    "N5": [
        "def look(root):\n    return _facts(root).walk()\n"],
    "N6": [
        "_SLASH = '/'\ndef look(root, _SLASH):\n    return root + _SLASH + _facts(root)\n"],
}


def _numbered(table):
    return [pytest.param(case, id=f"{way}-{number}") for way, cases in table.items() for number, case in enumerate(cases, 1)]


def _named(case):
    code, more = case if isinstance(case, tuple) else (case, {})
    return {name.split(".")[-1] for _, name in _sites(code, **more)}


@pytest.mark.parametrize("case", _numbered(WAYS))
def test_a_shape_the_search_is_known_to_follow(case):
    assert _named(case) == {"look"}


@pytest.mark.parametrize("case", _numbered(LOST))
def test_a_shape_the_search_is_known_to_lose(case):
    assert _named(case) == set()


@pytest.mark.parametrize("case", _numbered(TOO_MUCH))
def test_a_shape_in_which_the_search_names_too_much(case):
    assert _named(case) == {"look"}


def test_each_number_of_the_search_has_a_case_and_each_case_a_number():
    tables = {**WAYS, **LOST, **TOO_MUCH}
    assert re.findall(r"^([WSLN]\d+) ", search.__doc__, re.M) == list(tables)
    assert all(tables.values())


def test_the_search_follows_a_record_into_another_module():
    code = "def model(root):\n    return {'entry': _facts(root)['main']}\n"
    assert _sites(code, index="import os\nfrom .reader import model\ndef look(held):\n"
                              "    return os.path.join('d', held['entry'])\n") == {("index", "look")}


@pytest.mark.parametrize("code, kind", [
    ("def look(root, names):\n    return [os.path.join(root, name) for name in names if name in _facts(root)]\n", "composer"),
    ("from .project_paths import join_written\ndef look(root):\n    name = join_written('', _facts(root)['entry'])\n"
     "    return os.path.isfile(os.path.join(root, name))\n", "composer"),
    ("def look(root):\n    return os.path.join(root, _facts(root)['entry'])\n", "scan_cache"),
    ("from .source_decoding import read_source_file\n_KIND = FILE_KINDS['source']._replace(cap=9)\ndef look(root, rel):\n"
     "    return os.path.join(root, read_source_file(root, rel, None), read_source_file(root, rel, None, _KIND))\n", "composer"),
    ("import ast\ndef look(root):\n    return list(ast.walk(ast.parse(_facts(root)['code'])))\n", "composer")])
def test_a_name_of_the_scan_a_judged_name_and_a_file_of_our_own_are_no_site(code, kind):
    assert _sites(code, kind) == set()


# --- the rules file ---------------------------------------------------------------------------------------------------

# What a value of each kind of the table of keys can be. A glob is a pattern: it is compared with the names of the scan,
# and a leading / in it is the project root (CONFIG.md, section 2)
_NO_PATH, _GLOB, _BY_KEY = "no path: a number, a switch, or one of a list of words", "a glob", "the key says"
_REFUSED = "a file extension: one with a /, a backslash or a colon in it is refused where it is read"
_OF_THE_FILE = "the name of a layer of the same rules file, compared with those names"
KINDS = {
    **dict.fromkeys(("positive int", "soft limit", "optional limit", "range percent", "score", "threshold", "bool",
                     "level", "level or kinds", "style", "check type", "checks", "language names", "pattern languages"), _NO_PATH),
    "extensions": _REFUSED, "layer names": _OF_THE_FILE,
    **dict.fromkeys(("project path", "baseline path", "argument list", "strings", "text", "string", "names", "packages",
                     "source name", "regex", "any", "list", "mapping", "glob", "globs", "globs with exclusions",
                     "layer pattern", "test patterns", "import roots", "first names"), _BY_KEY),
    "family rules": "the same keys once more, for one language",
}
_WORDS = "a name or words for a person"
_INSIDE = "a mapping, or a list of them: INNER tells its keys"
# The keys of the kinds _BY_KEY, a free text or a glob, that hold no other key of the table: what each is, or the functions that read it as a path
KEYS = {
    "layers[].name": _WORDS, "layers[].allowed_dependencies[].to": _WORDS, "layers[].allowed_dependencies[].reason": _WORDS,
    "exemptions[].reason": _WORDS, "enforcement.rules[].name": _WORDS, "forbidden_patterns.custom[].id": _WORDS,
    "forbidden_patterns.custom[].message": _WORDS, "project": "read by nothing", "second_opinion.name": _WORDS,
    "size.overrides[].reason": _WORDS, "overrides[].reason": _WORDS, "enforcement.rules[].description": _WORDS,
    "forbidden_patterns.custom[].regex": "a pattern of the code", "forbidden_patterns.ignore_names": "names of the code",
    "forbidden_packages": "names of packages", "layers[].forbidden_packages": "names of packages",
    **dict.fromkeys(("layers[].pattern", "size.overrides[].pattern", "overrides[].pattern", "exemptions[].pattern", "scope",
                     "test_presence.patterns", "enforcement.ignore_patterns", "second_opinion.files",
                     "second_opinion.protect"), _GLOB),
    "naming.ignore": "names of the code", "naming.override_bases": "names of the code",
    "duplication.ignore": "names of the code", "duplication.content.ignore": "names of the code",
    "r.read_only": _GLOB, "r.numbered_files": _GLOB,
    **dict.fromkeys(("r.implicit_globals", "r.top_level", "r.side_effects", "r.artifacts", "r.require"), _INSIDE),
    "layers[].allowed_dependencies[].from": [("config_layers", "_inside")],
    "baseline.file": [("baseline", "inside_project")],
    "import_roots": [("config_python_start", "_place")], "installed_names": "names of the code",
    "second_opinion.command": [("core_second_opinion_run", "program_of")],
    "r.entry_points": [("checkers/r_structure", "_missing_entry_points"),
                       ("checkers/r_structure", "RStructureChecker._entry_files"),
                       ("checkers/r_structure", "RStructureChecker._entry_point")],
}
# The keys inside those of _INSIDE, which have no row of their own in the table of keys: config_r names them where it reads them
INNER = {
    "r.top_level.paths": _GLOB, "r.top_level.max_ratio": _NO_PATH, "r.top_level.min_statements": _NO_PATH,
    "r.implicit_globals.enabled": _NO_PATH, "r.implicit_globals.severity": _NO_PATH,
    "r.implicit_globals.nse_functions": "names of the code",
    "r.side_effects.paths": _GLOB, "r.side_effects.scope": _NO_PATH, "r.side_effects.calls": "names of the code",
    "r.artifacts.allowed": _GLOB, "r.artifacts.suffixes": "the ends of file names, compared with the names of the scan",
    "r.require.renv_lock": _NO_PATH, "r.require.gitignored": [("checkers/r_structure", "project_findings")],
}


def test_every_kind_of_value_of_the_rules_file_is_told_apart():
    assert set(KINDS) == set(config_keys.KINDS)


def test_every_key_of_the_rules_file_that_can_hold_a_path_is_named():
    paths = [key.path for key in config_keys.ROWS]
    alone = {key.path for key in config_keys.ROWS if KINDS[key.kind] == _BY_KEY
             and not any(other.startswith((key.path + ".", key.path + "[].")) for other in paths)}
    assert alone == set(KEYS)


def _inner_keys(tree):
    """The keys inside a key of the r section, out of the source of config_r: its table _READERS names the function that
    reads a key, and that function hands the keys inside it to _mapping. Keys that _mapping is handed in another way than as a
    tuple of texts give <key>.?, which no table tells. A key that never reaches that _mapping is not seen: one popped before
    it, or one that a helper reads one level further in"""
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    readers = next(node.value for node in tree.body if isinstance(node, ast.AnnAssign) and node.target.id == "_READERS")
    found = set()
    for key, reader in zip(readers.keys, readers.values):
        for node in ast.walk(functions[reader.id]):
            if isinstance(node, ast.Call) and search.called(node.func) == "_mapping":
                names = getattr(node.args[1], "elts", None) or [ast.Constant("?")]
                found |= {f"r.{key.value}.{getattr(name, 'value', '?')}" for name in names}
    return found


def test_every_key_inside_a_key_of_the_r_section_is_named():
    assert _inner_keys(search.trees()["config_r"]) == set(INNER)
    inside = {key for key, told in KEYS.items() if told == _INSIDE}
    assert inside == {key.rpartition(".")[0] for key in INNER}
    assert inside == {key.path for key in config_keys.ROWS if key.kind in ("list", "mapping") and key.path in KEYS}


@pytest.mark.parametrize("before, after, new", [
    ('("renv_lock", "gitignored")', '("renv_lock", "gitignored", "lock_file")', "r.require.lock_file"),
    ('("allowed", "suffixes")', "_KEYS", "r.artifacts.?")])
def test_a_new_key_inside_a_key_of_the_r_section_fails_until_it_is_named(before, after, new):
    text = (search.PACKAGE / "config_r.py").read_text(encoding="utf-8")
    assert text.count(before) == 1
    assert _inner_keys(ast.parse(text.replace(before, after))) - set(INNER) == {new}


def test_every_reader_of_such_a_key_asks_the_rule_or_is_an_exception():
    readers = {reader for told in [*KEYS.values(), *INNER.values()] if isinstance(told, list) for reader in told}
    assert readers <= set(CALLERS) | set(EXCEPTIONS)
    assert {key for key, (made, _) in EXCEPTIONS.items() if made is None} == readers - set(CALLERS)


def test_the_exceptions_that_read_a_path_are_functions_of_the_package():
    trees = search.trees()
    named = {(module, node.name) for module, tree in trees.items() for node in ast.walk(tree)
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert {(module, name.rpartition(".")[2]) for module, name in EXCEPTIONS} <= named
