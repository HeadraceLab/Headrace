"""PHP packages across sub-projects (design test 36, section 6 "PHP", decision 5): an import resolves into another
Composer package of the repository only where Composer declares it.

- parse_manifest reads the "type": "path" repositories of a manifest (path_repositories, only when there is one), and
  the package model lists, per package, the package directories they name (path_repositories, a * matching within
  one path component; outside the repository left out);
- a file sees its own package (the nearest composer.json above it), every package enclosing it, and the
  path-repository packages of those, transitively; the classmap and the prefixes of the other packages are not used
  for it, and a name only they would own is external;
- the root package's autoload keeps a Symfony-style monorepo linked: its prefix covers the nested packages;
- a project with one package, and a file under no package, resolve as before.
"""
import json
from pathlib import Path

from headrace.php_packages import PhpPackageIndex, build_package_model, parse_manifest
from headrace.scanner import ProjectScanner


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _composer(**tables) -> str:
    return json.dumps(tables)


def _index(root: Path, files: dict) -> PhpPackageIndex:
    _write(root, files)
    project_map = ProjectScanner(root, "php", gitignore=None).scan()
    return PhpPackageIndex(project_map["php_packages"], project_map["files"], project_map["imports"])


def _class(namespace: str, name: str) -> str:
    return f"<?php\nnamespace {namespace};\n\nclass {name} {{}}\n"


SIBLINGS = {
    "a/composer.json": _composer(name="acme/a", autoload={"psr-4": {"A\\": "src/"}}),
    "a/src/Main.php": "<?php\nnamespace A;\n\nuse B\\Thing;\nuse B\\Missing;\n\nclass Main {}\n",
    "b/composer.json": _composer(name="acme/b", autoload={"psr-4": {"B\\": "src/"}, "classmap": ["lib/"]}),
    "b/src/Thing.php": _class("B", "Thing"),
    "b/lib/Legacy.php": "<?php\nclass Legacy {}\n",
}


def test_a_manifest_lists_its_path_repositories_only_when_it_has_some():
    facts = parse_manifest(_composer(name="x/y", repositories=[
        {"type": "path", "url": "packages/*"}, {"type": "vcs", "url": "https://example.com/r.git"},
        {"type": "path", "url": "../other", "options": {"symlink": True}}, {"type": "path"}]))
    assert facts["path_repositories"] == ["packages/*", "../other"]
    keyed = parse_manifest(_composer(repositories={"local": {"type": "path", "url": "lib/one"}}))
    assert keyed["path_repositories"] == ["lib/one"]
    assert "path_repositories" not in parse_manifest(_composer(name="x/y"))


def test_the_model_resolves_path_repositories_to_package_directories():
    manifests = {
        "": parse_manifest(_composer(name="r/root", repositories=[{"type": "path", "url": "packages/*"}])),
        "packages/one": parse_manifest(_composer(name="r/one", repositories=[{"type": "path", "url": "../../tools"}])),
        "packages/two": parse_manifest(_composer(name="r/two")),
        "packages/two/deep": parse_manifest(_composer(name="r/deep")),
        "tools": parse_manifest(_composer(name="r/tools", repositories=[{"type": "path", "url": "../../outside"}])),
    }
    packages = build_package_model(manifests)["packages"]
    assert packages[""]["path_repositories"] == ["packages/one", "packages/two"]
    assert packages["packages/one"]["path_repositories"] == ["tools"]
    assert "path_repositories" not in packages["packages/two"] and "path_repositories" not in packages["tools"]


def test_an_unrelated_sibling_package_is_external(tmp_path):
    index = _index(tmp_path, SIBLINGS)
    assert index.resolve("B\\Thing", "a/src/Main.php") == (False, [])
    assert index.resolve("B\\Missing", "a/src/Main.php") == (False, [])
    assert index.resolve("Legacy", "a/src/Main.php") == (False, [])
    # within its own package, as before
    assert index.resolve("B\\Thing", "b/lib/Legacy.php") == (True, ["b/src/Thing.php"])
    assert index.resolve("Legacy", "b/src/Thing.php") == (True, ["b/lib/Legacy.php"])


def test_a_path_repository_makes_its_packages_visible_transitively(tmp_path):
    files = dict(SIBLINGS, **{
        "a/composer.json": _composer(name="acme/a", autoload={"psr-4": {"A\\": "src/"}},
                                     repositories=[{"type": "path", "url": "../b"}]),
        "b/composer.json": _composer(name="acme/b", autoload={"psr-4": {"B\\": "src/"}, "classmap": ["lib/"]},
                                     repositories=[{"type": "path", "url": "../c"}]),
        "c/composer.json": _composer(name="acme/c", autoload={"psr-4": {"C\\": "src/"}}),
        "c/src/Deep.php": _class("C", "Deep")})
    index = _index(tmp_path, files)
    assert index.resolve("B\\Thing", "a/src/Main.php") == (True, ["b/src/Thing.php"])
    assert index.resolve("Legacy", "a/src/Main.php") == (True, ["b/lib/Legacy.php"])
    assert index.resolve("C\\Deep", "a/src/Main.php") == (True, ["c/src/Deep.php"])
    # the declaration has a direction: c does not see a
    assert index.resolve("A\\Main", "c/src/Deep.php") == (False, [])


def test_the_root_packages_autoload_keeps_a_monorepo_linked(tmp_path):
    # Symfony-style: the root package maps the whole namespace; each component is a package of its own
    files = {
        "composer.json": _composer(name="acme/mono", autoload={"psr-4": {"Acme\\": "src/Acme/"}}),
        "src/Acme/Http/composer.json": _composer(name="acme/http", autoload={"psr-4": {"Acme\\Http\\": ""}}),
        "src/Acme/Http/Request.php": "<?php\nnamespace Acme\\Http;\n\nuse Acme\\Cache\\Store;\n\nclass Request {}\n",
        "src/Acme/Cache/composer.json": _composer(name="acme/cache", autoload={"psr-4": {"Acme\\Cache\\": ""}}),
        "src/Acme/Cache/Store.php": _class("Acme\\Cache", "Store"),
    }
    index = _index(tmp_path, files)
    assert index.resolve("Acme\\Cache\\Store", "src/Acme/Http/Request.php") == (True, ["src/Acme/Cache/Store.php"])
    assert index.resolve("Acme\\Cache\\Gone", "src/Acme/Http/Request.php") == (True, [])


def test_a_file_under_no_package_sees_every_package(tmp_path):
    files = dict(SIBLINGS, **{"tools/run.php": "<?php\nuse B\\Thing;\n"})
    index = _index(tmp_path, files)
    assert index.resolve("B\\Thing", "tools/run.php") == (True, ["b/src/Thing.php"])


def test_functions_and_constants_of_an_unrelated_package_are_external(tmp_path):
    files = dict(SIBLINGS, **{
        "b/src/helpers.php": "<?php\nnamespace B;\n\nconst LIMIT = 3;\n\nfunction helper() {}\n"})
    index = _index(tmp_path, files)
    assert index.resolve("function:B\\helper", "a/src/Main.php") == (False, [])
    assert index.resolve("const:B\\LIMIT", "a/src/Main.php") == (False, [])
    assert index.resolve("function:B\\helper", "b/src/Thing.php") == (True, ["b/src/helpers.php"])
