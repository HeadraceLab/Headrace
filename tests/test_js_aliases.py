"""The readers, the model and the index of the JS/TS import aliases (design of the JS/TS import aliases, section 2):
the lenient reading of a configuration file, the configuration of a file, the chains of extends and references, the
package.json imports, the matching of a key, the steps an import is tried by, and the signature that makes an edit of
a configuration file alone rebuild the scan results."""
import json
import os
from pathlib import Path

import pytest

from headrace import js_aliases
from headrace.js_aliases import (CONFIGURATION_FILES, MAX_CHAIN, JsAliasIndex, empty_js_alias_model, js_alias_model,
                               js_alias_signature, parse_lenient_json)
from headrace.js_workspaces import JsWorkspaceIndex
from headrace.source_walk import is_configuration_name

from _js_workspace_projects import write_files

NOT_USED = "its aliases are not used to resolve JS/TS imports"


@pytest.mark.parametrize("text, expected", [
    ('{"a": 1}', {"a": 1}),
    ('\ufeff{"a": 1}', {"a": 1}),
    ('// first\n{"a": 1 // after\n}', {"a": 1}),
    ('{/* one */"a": /* two\n lines */ 1}', {"a": 1}),
    ('{"a": [1, 2,], "b": {"c": 3,},}', {"a": [1, 2], "b": {"c": 3}}),
    ('{"a": [1, 2, /* x */ ], }', {"a": [1, 2]}),
    ('{"a": "x//y", "b": "/* not a comment */", "c": "q\\"//"}', {"a": "x//y", "b": "/* not a comment */", "c": 'q"//'}),
    ('{"a": ",}"}', {"a": ",}"}),
])
def test_a_configuration_is_read_as_json_with_comments_trailing_commas_and_a_byte_order_mark(text, expected):
    assert parse_lenient_json(text) == expected


@pytest.mark.parametrize("text", ['{ not json', '{"a": 1', '{"a": "open}', "{'a': 1}", '{"a": 1} /* open'])
def test_a_text_that_is_no_json_of_that_kind_cannot_be_parsed(text):
    with pytest.raises(ValueError):
        parse_lenient_json(text)


def test_the_configuration_files_are_tsconfig_then_jsconfig():
    assert CONFIGURATION_FILES == ("tsconfig.json", "jsconfig.json")


def _model(tmp_path, files, sources=("src/main.ts",)):
    write_files(tmp_path, {**files, **{source: "export {};\n" for source in sources}})
    return js_alias_model(tmp_path, list(sources))


def test_the_model_is_empty_when_nothing_declares_an_alias(tmp_path):
    files = {"tsconfig.json": {"compilerOptions": {"strict": True}}, "package.json": {"name": "a"},
             "jsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./src/*"]}}}}
    assert _model(tmp_path, files) == empty_js_alias_model() == {"configurations": {}, "imports": {}, "files": []}
    assert js_alias_model(None, ["src/main.ts"]) == empty_js_alias_model()
    assert js_alias_model(tmp_path, ["README.md", "src/x.py"]) == empty_js_alias_model()


def test_the_model_holds_each_configuration_on_the_ways_up_and_each_package_json(tmp_path):
    files = {"tsconfig.json": {"compilerOptions": {"baseUrl": "src", "paths": {"@/*": ["./*"], "x": ["lib/x"]}}},
             "sub/jsconfig.json": {}, "package.json": {"name": "a", "imports": {"#db": "./src/db.js"}},
             "sub/package.json": {"name": "b"}, "other/tsconfig.json": {"compilerOptions": {"baseUrl": "."}}}
    model = _model(tmp_path, files, ("src/main.ts", "sub/deep/x.js"))
    assert model["configurations"] == {
        "": {"file": "tsconfig.json", "paths": [["@/*", ["src/*"]], ["x", ["src/lib/x"]]], "base_url": "src"},
        "sub": {"file": "sub/jsconfig.json", "paths": [], "base_url": None}}
    assert model["imports"] == {"": [["#db", ["src/db.js"]]], "sub": []}
    assert model["files"] == ["sub/jsconfig.json", "tsconfig.json"]
    json.dumps(model)  # the scan result holds it as JSON


def test_tsconfig_json_comes_before_jsconfig_json_in_one_directory(tmp_path):
    files = {"tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./t/*"]}}},
             "jsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./j/*"]}}}}
    assert _model(tmp_path, files)["configurations"][""]["paths"] == [["@/*", ["t/*"]]]


def test_after_an_odd_tsconfig_json_the_jsconfig_json_beside_it_is_used(tmp_path):
    """An odd tsconfig.json (a directory) is refused and named by the one reader, and the next name is tried: the
    jsconfig.json beside it gives the directory's aliases (the fifth look's o5-06)"""
    from headrace.repository_files import FILE_KINDS
    from headrace.result_notes import check_in_hand
    (tmp_path / "tsconfig.json").mkdir()
    with check_in_hand() as collected:
        model = _model(tmp_path, {"jsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./j/*"]}}}})
    assert model["configurations"] == {"": {"file": "jsconfig.json", "paths": [["@/*", ["j/*"]]], "base_url": None}}, \
        model
    assert collected.notes() == (f"cannot read tsconfig.json: not a regular file; {FILE_KINDS['js_config'].what}",)


def test_base_url_is_relative_to_the_file_that_writes_it_and_paths_to_the_base_url_in_effect(tmp_path):
    files = {"configs/base.json": {"compilerOptions": {"baseUrl": "../src", "paths": {"@b/*": ["./b/*"]}}},
             "tsconfig.json": {"extends": "./configs/base.json"},
             "app/tsconfig.json": {"extends": "../configs/base.json", "compilerOptions": {"paths": {"@a/*": ["a/*"]}}},
             "lib/tsconfig.json": {"extends": "../configs/base", "compilerOptions": {"baseUrl": "."}}}
    model = _model(tmp_path, files, ("src/m.ts", "app/m.ts", "lib/m.ts"))["configurations"]
    assert model[""] == {"file": "tsconfig.json", "paths": [["@b/*", ["src/b/*"]]], "base_url": "src"}
    assert model["app"] == {"file": "app/tsconfig.json", "paths": [["@a/*", ["src/a/*"]]], "base_url": "src"}
    assert model["lib"] == {"file": "lib/tsconfig.json", "paths": [["@b/*", ["lib/b/*"]]], "base_url": "lib"}


def test_paths_without_base_url_are_relative_to_the_file_that_writes_them(tmp_path):
    files = {"configs/base.json": {"compilerOptions": {"paths": {"@b/*": ["../shared/*"]}}},
             "tsconfig.json": {"extends": "./configs/base.json"}}
    assert _model(tmp_path, files)["configurations"][""]["paths"] == [["@b/*", ["shared/*"]]]


def test_a_list_of_extends_takes_the_later_over_the_earlier_and_the_own_values_over_all(tmp_path):
    files = {"one.json": {"compilerOptions": {"baseUrl": "one", "paths": {"@1/*": ["./x/*"]}}},
             "two.json": {"compilerOptions": {"paths": {"@2/*": ["./y/*"]}}},
             "tsconfig.json": {"extends": ["./one.json", "./two"]},
             "src/tsconfig.json": {"extends": ["../one.json", "../two.json"], "compilerOptions": {"baseUrl": "."}}}
    model = _model(tmp_path, files, ("m.ts", "src/m.ts"))["configurations"]
    # paths replaces paths whole: the earlier @1/* is gone; the base url of one.json stays in effect
    assert model[""] == {"file": "tsconfig.json", "paths": [["@2/*", ["one/y/*"]]], "base_url": "one"}
    assert model["src"] == {"file": "src/tsconfig.json", "paths": [["@2/*", ["src/y/*"]]], "base_url": "src"}


def test_extends_of_a_package_name_is_not_read_and_a_loop_ends_the_chain(tmp_path, caplog):
    files = {"tsconfig.json": {"extends": "@sindresorhus/tsconfig", "compilerOptions": {"paths": {"@/*": ["./*"]}}},
             "node_modules/@sindresorhus/tsconfig/tsconfig.json": {"compilerOptions": {"baseUrl": "nm"}},
             "d/tsconfig.json": {"extends": "./loop.json", "compilerOptions": {"baseUrl": "."}},
             "d/loop.json": {"extends": "./tsconfig.json", "compilerOptions": {"paths": {"@d/*": ["./src/*"]}}}}
    model = _model(tmp_path, files, ("m.ts", "d/m.ts"))
    assert model["configurations"][""] == {"file": "tsconfig.json", "paths": [["@/*", ["*"]]], "base_url": None}
    assert model["configurations"]["d"]["paths"] == [["@d/*", ["d/src/*"]]]
    assert not [record for record in caplog.records if record.levelname == "WARNING"]


@pytest.mark.parametrize("declaring, read", [(MAX_CHAIN - 1, True), (MAX_CHAIN, False)])
def test_a_chain_ends_at_sixteen_files(tmp_path, declaring, read):
    """tsconfig.json and the fifteen files it extends one after another are read; the seventeenth is not"""
    files = {"tsconfig.json": {"extends": "./c1.json"}}
    for number in range(1, MAX_CHAIN + 2):
        files[f"c{number}.json"] = {"extends": f"./c{number + 1}.json"}
    files[f"c{declaring}.json"]["compilerOptions"] = {"paths": {"@/*": ["./*"]}}
    assert MAX_CHAIN == 16
    found = _model(tmp_path, files, ("m.ts",))
    assert found["configurations"].get("", {}).get("paths") == ([["@/*", ["*"]]] if read else None)


def test_references_are_read_in_written_order_when_the_configuration_declares_no_alias(tmp_path):
    files = {"tsconfig.json": {"files": [], "references": [{"path": "./tsconfig.node.json"}, {"path": "./app"},
                                                           {"path": "./tsconfig.web.json"}, {"path": "./missing"}]},
             "tsconfig.node.json": {"compilerOptions": {"types": ["node"]}},
             "app/tsconfig.json": {"compilerOptions": {"baseUrl": ".", "paths": {"@/*": ["src/*"]}}},
             "tsconfig.web.json": {"compilerOptions": {"paths": {"@/*": ["./web/*"], "#w": ["./w.ts"]}}}}
    model = _model(tmp_path, files, ("m.ts",))
    # each with its own base; the first wins where two give one pattern
    assert model["configurations"][""] == {"file": "tsconfig.json", "base_url": "app",
                                           "paths": [["@/*", ["app/src/*"]], ["#w", ["w.ts"]]]}
    assert {"missing", "missing/tsconfig.json", "tsconfig.web.json", "app/tsconfig.json"} <= set(model["files"])


def test_references_are_not_read_when_the_configuration_declares_an_alias(tmp_path):
    files = {"tsconfig.json": {"compilerOptions": {"baseUrl": "."}, "references": [{"path": "./app"}]},
             "app/tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./src/*"]}}}}
    assert _model(tmp_path, files, ("m.ts",))["configurations"][""] == {"file": "tsconfig.json", "paths": [],
                                                                       "base_url": ""}


def test_a_target_outside_the_project_root_and_a_key_with_two_stars_give_none(tmp_path):
    files = {"tsconfig.json": {"compilerOptions": {"paths": {"@out/*": ["../elsewhere/*", "./in/*"],
                                                             "@two/*/*": ["./x/*/*"], "@abs": ["/abs/x"]}}}}
    assert _model(tmp_path, files, ("m.ts",))["configurations"][""]["paths"] == [["@out/*", ["in/*"]], ["@abs", []]]


def test_imports_are_read_as_exports_are_and_only_a_target_that_starts_with_dot_slash_is_a_path(tmp_path):
    files = {"package.json": {"name": "a", "imports": {
        "#a": "./a.js", "#c": {"types": "./c.d.ts", "browser": "./b.js", "node": "./c.node.js", "default": "./c.js"},
        "#l": ["lodash", "./l.js"], "#n": None, "#dep": "lodash", "#x/*": "./x/*.js", "nohash": "./n.js",
        "#out": "../out.js", "#two/*/*": "./two/*/*.js"}}}
    model = _model(tmp_path, files, ("m.js",))
    assert model["imports"][""] == [["#a", ["a.js"]], ["#c", ["c.node.js", "c.js"]], ["#l", []], ["#n", []],
                                    ["#dep", []], ["#x/*", ["x/*.js"]], ["#out", []]]


# ---------- warnings ----------

def test_a_configuration_that_cannot_be_parsed_is_logged_and_holds_no_alias(tmp_path, caplog):
    files = {"tsconfig.json": "{ not json", "package.json": {"name": "a", "imports": {"#a": "./a.js"}}}
    model = _model(tmp_path, files, ("m.ts",))
    assert model["configurations"][""] == {"file": "tsconfig.json", "paths": [], "base_url": None}
    assert [record.getMessage() for record in caplog.records if record.levelname == "WARNING"] == [
        f"cannot parse tsconfig.json; {NOT_USED}"]


def test_a_configuration_larger_than_the_cap_is_logged_and_not_used(tmp_path, caplog, monkeypatch):
    from headrace import js_aliases
    monkeypatch.setattr(js_aliases, "_MAX_CONFIGURATION_BYTES", 10)
    _model(tmp_path, {"tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./*"]}}}}, ("m.ts",))
    assert [record.getMessage() for record in caplog.records if record.levelname == "WARNING"] == [
        f"tsconfig.json is larger than 10 bytes; {NOT_USED}"]


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="file permissions do not keep this user out")
def test_a_configuration_that_cannot_be_read_is_logged_and_not_used(tmp_path, caplog):
    write_files(tmp_path, {"tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./*"]}}}, "m.ts": "x;\n"})
    os.chmod(tmp_path / "tsconfig.json", 0)
    try:
        assert js_alias_model(tmp_path, ["m.ts"]) == empty_js_alias_model()
    finally:
        os.chmod(tmp_path / "tsconfig.json", 0o644)
    assert [record.getMessage() for record in caplog.records if record.levelname == "WARNING"] == [
        f"cannot read tsconfig.json: Permission denied; {NOT_USED}"]


def test_a_relative_extends_that_names_a_missing_file_is_logged(tmp_path, caplog):
    """Ruling 2: Nuxt's tsconfig.json before the framework's prepare step has run"""
    files = {"tsconfig.json": {"extends": "./.nuxt/tsconfig.json", "compilerOptions": {"baseUrl": "."}}}
    model = _model(tmp_path, files, ("m.ts",))
    assert model["configurations"][""]["base_url"] == ""
    assert ".nuxt/tsconfig.json" in model["files"]
    assert [record.getMessage() for record in caplog.records if record.levelname == "WARNING"] == [
        "the extends './.nuxt/tsconfig.json' of tsconfig.json names no file; it gives no aliases"]



# AZL-68, review L3: a reference that names no file gives nothing and logs no warning (CONFIG.md section 2), as in a
# Nuxt project before its prepare step has run (the fixture of tests/fixtures/js_generators/nuxt, as Nuxt 4.7.0 writes it)
NUXT = Path(__file__).resolve().parent / "fixtures" / "js_generators" / "nuxt"
NUXT_REFERENCED = ("app", "server", "shared", "node")


@pytest.mark.parametrize("present", [(), ("server", "shared", "node"), ("app",)])
def test_a_nuxt_reference_that_names_no_file_gives_nothing_and_no_warning(present, tmp_path, caplog):
    import shutil
    root = tmp_path / "nuxt"
    shutil.copytree(NUXT, root)
    for name in NUXT_REFERENCED:
        if name not in present:
            (root / ".nuxt" / f"tsconfig.{name}.json").unlink()
    model = _model(root, {}, ("app/probe.ts",))
    assert [record.getMessage() for record in caplog.records if record.levelname == "WARNING"] == []
    expected = {pattern for name in present for pattern in js_aliases.parse_lenient_json(
        (root / ".nuxt" / f"tsconfig.{name}.json").read_text(encoding="utf-8"))["compilerOptions"]["paths"]}
    found = model["configurations"].get("", {}).get("paths") or []
    assert {pattern for pattern, _ in found} == expected and bool(model["configurations"]) == bool(present)

# ---------- the index ----------

def _index(configurations=None, imports=None):
    return JsAliasIndex({"configurations": configurations or {}, "imports": imports or {}, "files": []})


NEXT = {"": {"file": "tsconfig.json", "paths": [["@/*", ["src/*"]], ["@/lib", ["src/lib/main"]]], "base_url": None}}


@pytest.mark.parametrize("imp, importer, found", [
    ("@/a/b", "src/x.ts", [("src/a/b", None)]),
    ("@/lib", "src/x.ts", [("src/lib/main", None)]),
    ("@/lib", "deep/er/x.tsx", [("src/lib/main", None)]),
    ("./a", "src/x.ts", []), ("../a", "src/x.ts", []), (".", "src/x.ts", []), ("..", "src/x.ts", []),
    ("/abs", "src/x.ts", []), ("node:fs", "src/x.ts", []), ("@/a:b", "src/x.ts", []), ("", "src/x.ts", []),
    ("@/a", "src/x.py", []), ("@/a", "src/x.vue", []), ("react", "src/x.ts", [])])
def test_which_imports_the_rule_reads(imp, importer, found):
    assert _index(NEXT).steps(imp, importer) == found


def test_an_exact_key_comes_before_a_star_key_and_the_longest_prefix_wins():
    index = _index({"": {"file": "tsconfig.json", "base_url": None, "paths": [
        ["@a/*", ["a/*"]], ["@a/deep/*", ["deep/*"], ], ["@a/exact", ["exact"]], ["*.css", ["styles/*.css"]],
        ["@a/deep/*.js", ["js/*.js"]]]}})
    assert index.steps("@a/exact", "m.ts") == [("exact", None)]
    assert index.steps("@a/x", "m.ts") == [("a/x", None)]
    assert index.steps("@a/deep/x", "m.ts") == [("deep/x", None)]
    assert index.steps("@a/deep/x.js", "m.ts") == [("deep/x.js", None)]  # equal prefixes: the first written
    assert index.steps("theme.css", "m.ts") == [("styles/theme.css", None)]


def test_several_targets_are_tried_in_written_order_and_then_base_url():
    index = _index({"": {"file": "tsconfig.json", "base_url": "src", "paths": [["@m/*", ["first/*", "second/*"]]]}})
    assert index.steps("@m/a", "m.ts") == [("first/a", None), ("second/a", None), ("src/@m/a", "src/@m")]
    assert index.steps("components/Button", "m.ts") == [("src/components/Button", "src/components")]


def test_a_star_alone_and_base_url_carry_the_path_their_first_segment_must_name():
    index = _index({"": {"file": "tsconfig.json", "base_url": "", "paths": [["*", ["src/*", "types/*.d"]]]}})
    assert index.steps("react/x", "m.ts") == [("src/react/x", "src/react"), ("types/react/x.d", "types/react.d"),
                                              ("react/x", "react")]


def test_a_hash_import_tries_paths_then_the_nearest_package_json_s_imports():
    index = _index({"": {"file": "tsconfig.json", "base_url": None, "paths": [["#cfg", ["cfg/paths"]]]}},
                   {"": [["#cfg", ["cfg/imports.js"]], ["#x/*", ["x/*.js"]]], "nested": []})
    assert index.steps("#cfg", "m.js") == [("cfg/paths", None), ("cfg/imports.js", None)]
    assert index.steps("#x/a/b", "src/m.js") == [("x/a/b.js", None)]
    assert index.steps("#x/a", "nested/m.js") == []  # the nearest package.json ends the search
    assert index.steps("#y", "m.js") == []


def test_a_nearer_configuration_without_aliases_ends_the_search():
    index = _index({**NEXT, "sub": {"file": "sub/tsconfig.json", "paths": [], "base_url": None}})
    assert index.steps("@/a", "sub/deep/m.ts") == [] and index.steps("@/a", "subway/m.ts") == [("src/a", None)]


def test_the_workspace_index_holds_the_aliases_and_tries_them_before_the_workspace_names():
    workspaces = {"roots": {"": {"manifest": "package.json", "globs": ["packages/*"]}},
                  "packages": {"packages/shared": {"name": "shared", "root": "", "entries": [], "exports": {}}}}
    aliases = {"configurations": {"": {"file": "tsconfig.json", "base_url": None,
                                       "paths": [["shared/*", ["aliased/*"]], ["*", ["src/*"]]]}},
               "imports": {}, "files": ["tsconfig.json"]}
    index = JsWorkspaceIndex(workspaces, aliases)
    assert index.steps("shared/x", "app/m.ts") == [
        ("aliased/x", None), ("packages/shared/x", None), ("packages/shared/src/x", None)]
    assert index.reads("shared/x", "app/m.ts") and index.reads("react", "app/m.ts")
    assert not index.reads("./x", "app/m.ts") and not JsWorkspaceIndex(workspaces).reads("react", "app/m.ts")
    # the layer check takes a guarded candidate only when its first segment names a directory or file of the base
    assert index.layer_bases("react", "app/m.ts", {"src/main.ts"}, {"src"}) == []
    assert index.layer_bases("utils/x", "app/m.ts", {"src/utils/a.ts"}, {"src", "src/utils"}) == ["src/utils/x"]
    assert index.layer_bases("main/x", "app/m.ts", {"src/main.ts"}, {"src"}) == ["src/main/x"]
    assert index.layer_bases("react", "app/m.ts", None, set()) == ["src/react"]  # the project's files unknown
    assert JsWorkspaceIndex(workspaces).aliases.steps("shared/x", "app/m.ts") == []


# ---------- the signature ----------

def test_the_signature_lists_the_configurations_on_the_ways_up_and_the_files_their_chains_name(tmp_path):
    write_files(tmp_path, {"tsconfig.json": {"extends": ["./tsconfig.base.json", "./.nuxt/tsconfig.json"],
                                             "references": [{"path": "./app"}]},
                           "tsconfig.base.json": {"compilerOptions": {}}, "app/tsconfig.json": {},
                           "src/jsconfig.json": {}, "src/m.ts": "x;\n", "other/tsconfig.json": {}})
    signed = [item[0] for item in js_alias_signature(tmp_path, ["src/m.ts"])]
    assert signed == ["app/tsconfig.json", "src/jsconfig.json", "tsconfig.base.json", "tsconfig.json"]
    # a generated file that appears is seen
    write_files(tmp_path, {".nuxt/tsconfig.json": {"compilerOptions": {"paths": {"~/*": ["../*"]}}}})
    assert ".nuxt/tsconfig.json" in [item[0] for item in js_alias_signature(tmp_path, ["src/m.ts"])]
    assert js_alias_signature(None, ["src/m.ts"]) == ()


def test_the_text_after_the_star_must_end_the_import_and_a_slash_start_is_never_read():
    index = _index({"": {"file": "tsconfig.json", "base_url": "src", "paths": [["*.css", ["styles/*.css"]]]}})
    assert index.steps("theme.scss", "m.ts") == [("src/theme.scss", "src/theme.scss")]
    assert index.steps("/abs/x", "m.ts") == [] and index.steps("/", "m.ts") == []
    star = _index({"": {"file": "tsconfig.json", "base_url": None, "paths": [["*", ["src/*"]]]}})
    assert star.steps("/abs", "m.ts") == [] and star.steps("abs", "m.ts") == [("src/abs", "src/abs")]


def test_a_hand_made_mapping_of_files_reads_the_aliases_from_disk(tmp_path):
    from headrace.sync import ResolutionContext
    write_files(tmp_path, {"tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./src/*"]}}},
                           "src/a.ts": "x;\n", "src/b.ts": 'import a from "@/a";\n'})
    context = ResolutionContext.from_project_map({"files": [{"path": "src/a.ts"}, {"path": "src/b.ts"}]}, tmp_path)
    assert context.js_workspaces.steps("@/a", "src/b.ts") == [("src/a", None)]


def test_the_js_index_names_the_configuration_files_among_its_files_and_each_is_a_configuration_name():
    from headrace.resolution import RESOLUTION_INDEXES
    assert set(CONFIGURATION_FILES) <= set(RESOLUTION_INDEXES["js"].manifests)
    assert all(is_configuration_name(name) for name in CONFIGURATION_FILES)


def test_a_relative_extends_that_leaves_the_project_root_is_not_read(tmp_path):
    """Review 2 X35: to any file inside the project root"""
    write_files(tmp_path, {"outside/tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["./*"]}}},
                           "project/tsconfig.json": {"extends": "../outside/tsconfig.json"},
                           "project/src/a.ts": "x;\n",
                           "project/lib/tsconfig.json": {"extends": "../../outside/tsconfig.json",
                                                         "compilerOptions": {"baseUrl": "."}},
                           "project/lib/b.ts": "x;\n"})
    assert js_alias_model(tmp_path / "project", ["src/a.ts"]) == empty_js_alias_model()
    model = js_alias_model(tmp_path / "project", ["lib/b.ts"])
    assert model["files"] == ["lib/tsconfig.json", "tsconfig.json"] and model["configurations"]["lib"]["base_url"] == "lib"


def test_an_imports_key_with_two_stars_is_not_read_and_a_key_without_a_path_declares_nothing(tmp_path):
    """Review 2 X33 and N1: a key whose targets name only packages gives the project no alias, so no scan key"""
    files = {"package.json": {"name": "a", "imports": {"#a/*/*": "./x/*/*.js", "#dep": "lodash",
                                                       "#cond": {"browser": "./b.js"}}}}
    assert _model(tmp_path / "none", files, ("m.js",)) == empty_js_alias_model()
    paths = {"tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["../elsewhere/*"]}}}}
    assert _model(tmp_path / "paths", paths, ("m.ts",)) == empty_js_alias_model()
    files["package.json"]["imports"]["#ok"] = "./ok.js"
    assert _model(tmp_path / "one", files, ("m.js",))["imports"][""] == [["#dep", []], ["#cond", []], ["#ok", ["ok.js"]]]


def test_the_signature_uses_the_record_its_own_read_stored(tmp_path, monkeypatch):
    """Queue row AZL-58, N2: a build of another project on another thread may clear the records of the last builds
    between the signature's read of the chains and its use of what that read named; the signature uses the record its
    own read returned, so it neither raises nor loses a named file"""
    write_files(tmp_path, {"tsconfig.json": {"extends": "./base.json"},
                           "base.json": {"compilerOptions": {"paths": {"@/*": ["./src/*"]}}}, "src/m.ts": "export {};\n"})
    read = js_aliases._read_model

    def read_then_cleared(*args, **kwargs):
        result = read(*args, **kwargs)
        js_aliases._NAMED.clear()
        return result

    monkeypatch.setattr(js_aliases, "_read_model", read_then_cleared)
    js_aliases._NAMED.clear()
    signed = [item[0] for item in js_alias_signature(tmp_path, ["src/m.ts"])]
    assert "base.json" in signed and "tsconfig.json" in signed


def test_a_chain_past_sixteen_files_names_the_first_file_it_leaves_unread(tmp_path, caplog):
    """The third review's L2: the entries the limit leaves out are the ones that win, so the program says which, once
    per chain: three entries past the limit (queue row AZL-58, N3), so that a warning for each file left unread fails"""
    files = {"tsconfig.json": {"extends": [f"./p{number}.json" for number in range(18)]}}
    for number in range(18):
        files[f"p{number}.json"] = {"compilerOptions": {"paths": {"@/*": [f"./p{number}/*"]}}}
    assert _model(tmp_path, files, ("m.ts",))["configurations"][""]["paths"] == [["@/*", ["p14/*"]]]
    assert [record.getMessage() for record in caplog.records if record.levelname == "WARNING"] == [
        "the extends chain of tsconfig.json reads at most 16 files; p15.json is not read, nor what it extends"]
