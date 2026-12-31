"""The signature of the alias model in a long-running process (the third review's probes, question 2, kept as pins):
one ProjectScanning, each access checks the signature first. An edit of any file a chain names, a file that appears
or disappears, rebuilds the results once (a to d); and after a rebuild the signature kept is the one the next access
computes, so an access with no edit between rebuilds nothing (e: the third review's L1)."""
import os
import time

from headrace.scanning import ProjectScanning

from _js_workspace_projects import write_files

_CLOCK = [time.time() + 10]


def _put(root, files):
    write_files(root, files)
    for rel in files:
        _CLOCK[0] += 5
        os.utime(root / rel, (_CLOCK[0], _CLOCK[0]))


def _paths(scanning, directory=""):
    return scanning.project_map["js_aliases"]["configurations"][directory]["paths"]


def _scanning(root):
    scanning = ProjectScanning(root, "typescript", gitignore=None)
    scanning.project_map
    return scanning


def test_a_a_nearer_configuration_that_appears_where_there_was_none(tmp_path):
    _put(tmp_path, {"tsconfig.json": {"compilerOptions": {"paths": {"@/*": ["src/*"]}}},
                    "src/app/a.ts": "export const a = 1;\n"})
    scanning = _scanning(tmp_path)
    assert set(scanning.project_map["js_aliases"]["configurations"]) == {""}
    _put(tmp_path, {"src/app/tsconfig.json": {"extends": "../../base.json"},
                    "base.json": {"compilerOptions": {"paths": {"@/*": ["lib/*"]}}}})
    assert _paths(scanning, "src/app") == [["@/*", ["lib/*"]]]
    _put(tmp_path, {"base.json": {"compilerOptions": {"paths": {"@/*": ["other/*"]}}}})  # the new chain's file alone
    assert _paths(scanning, "src/app") == [["@/*", ["other/*"]]]


def test_b_a_file_of_a_chain_deleted(tmp_path):
    _put(tmp_path, {"tsconfig.json": {"extends": "./t0.json"}, "t0.json": {"extends": "./t1.json"},
                    "t1.json": {"compilerOptions": {"paths": {"@/*": ["src/*"]}}}, "src/a.ts": "export const a = 1;\n"})
    scanning = _scanning(tmp_path)
    assert _paths(scanning) == [["@/*", ["src/*"]]]
    (tmp_path / "t1.json").unlink()
    assert scanning.project_map.get("js_aliases", {}).get("configurations", {}) == {}


def test_c_an_extends_target_missing_at_the_last_build_created_later(tmp_path):
    _put(tmp_path, {"tsconfig.json": {"extends": "./t0.json"}, "t0.json": {"extends": "./later"},
                    "src/a.ts": "export const a = 1;\n", "tsconfig.base.json": {}})
    scanning = _scanning(tmp_path)
    assert scanning.project_map.get("js_aliases", {}).get("configurations", {}) == {}
    _put(tmp_path, {"later.json": {"compilerOptions": {"paths": {"@/*": ["src/*"]}}}})
    assert _paths(scanning) == [["@/*", ["src/*"]]]


def test_d_a_mid_chain_file_edited_to_extend_a_file_not_named_before_then_that_file_alone(tmp_path):
    _put(tmp_path, {"tsconfig.json": {"extends": "./mid.json"},
                    "mid.json": {"compilerOptions": {"paths": {"@/*": ["a/*"]}}},
                    "base2.json": {"compilerOptions": {"paths": {"@/*": ["b/*"]}}}, "src/a.ts": "export const a = 1;\n"})
    scanning = _scanning(tmp_path)
    assert _paths(scanning) == [["@/*", ["a/*"]]]
    _put(tmp_path, {"mid.json": {"extends": "./base2.json"}})
    assert _paths(scanning) == [["@/*", ["b/*"]]]
    _put(tmp_path, {"base2.json": {"compilerOptions": {"paths": {"@/*": ["c/*"]}}}})
    assert _paths(scanning) == [["@/*", ["c/*"]]]


def test_e_after_a_rebuild_the_kept_signature_is_the_one_the_next_access_computes(tmp_path):
    """Not staleness but cost: _build_map takes the signature before the model is built, from the files the previous
    build named; when the edit names a new file, the next access without any edit sees another signature"""
    _put(tmp_path, {"tsconfig.json": {"extends": "./mid.json"},
                    "mid.json": {"compilerOptions": {"paths": {"@/*": ["a/*"]}}},
                    "base2.json": {"compilerOptions": {"paths": {"@/*": ["b/*"]}}}, "src/a.ts": "export const a = 1;\n"})
    scanning = _scanning(tmp_path)
    _put(tmp_path, {"mid.json": {"extends": "./base2.json"}})
    assert _paths(scanning) == [["@/*", ["b/*"]]]
    assert not scanning._manifests_changed()
