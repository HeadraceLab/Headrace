"""PHP dependencies.

Layer dependencies: a use import is resolved through the autoload index of the project's Composer packages (see
test_php_packages_resolution.py) to the file a PSR-4 or PSR-0 prefix or the classmap gives a class, or to the files that
declare a function or constant; an include to the file relative to the importer; its layer is that file's layer, and the
violation reads as for the other languages, with the import path as the scan records it. An include reaches exactly
the path it names (no JS/TS extension is tried). An import that is the project's own and names nothing found is judged
by no layer. forbidden_packages entries match PHP names by prefix on "\\"
segments, only for imports outside the project (vendor/ packages, also one under a prefix of the project, and global
classes); one leading "\\" of an entry is dropped. The single-file paths resolve
against the project's package model too: from the scan results, or from disk when there are none, and with a scope
from every PHP file and composer.json on disk (design section 2.3)."""
import json
import os
from pathlib import Path


from headrace import Headrace
from headrace.checker import DependencyChecker
from headrace.php_packages import PhpPackageIndex, build_package_model, parse_manifest
from headrace.sync import ResolutionContext

LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "src/services/**"
"""

COMPOSER = json.dumps({"name": "acme/app", "autoload": {"psr-4": {"App\\": "src/"}},
                       "autoload-dev": {"psr-4": {"App\\Tests\\": "tests/"}}})

VIEW = "src/views/Page.php"
VIEW_CODE = (
    "<?php\n"
    "namespace App\\views;\n"
    "\n"
    "use App\\services\\Mailer;\n"
    "use App\\services\\{Queue, Missing};\n"
    "use function App\\services\\send;\n"
    "use const App\\services\\LIMIT;\n"
    "use App\\views\\Layout;\n"
    "use Illuminate\\Support\\Str;\n"
    "use Exception;\n"
    "require_once __DIR__ . '/../services/boot.php';\n"
    "\n"
    "class Page {}\n"
)

LAYERED = {
    "composer.json": COMPOSER,
    ".headrace/rules.yaml": LAYER_RULES,
    VIEW: VIEW_CODE,
    "src/views/Layout.php": "<?php\nnamespace App\\views;\n\nclass Layout {}\n",
    "src/services/Mailer.php": ("<?php\nnamespace App\\services;\n\nconst LIMIT = 3;\n\nfunction send() {}\n\n"
                                "class Mailer {}\n"),
    "src/services/Queue.php": "<?php\nnamespace App\\services;\n\nclass Queue {}\n",
    "src/services/boot.php": "<?php\n$booted = true;\n",
    "tests/views/PageTest.php": "<?php\nnamespace App\\Tests\\views;\n\nuse App\\views\\Page;\n\nclass PageTest {}\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="php")


def _dependency(result):
    return [(v.line, v.message) for v in result.violations if v.type == "dependency"]


def _forbidden(imported: str, source: str = "views", target: str = "services") -> str:
    return f"dependency from the '{source}' layer on the '{target}' layer is forbidden ({imported})"


EXPECTED = [
    (4, _forbidden("App\\services\\Mailer")),
    (5, _forbidden("App\\services\\Queue")),
    (6, _forbidden("function:App\\services\\send")),
    (7, _forbidden("const:App\\services\\LIMIT")),
    (11, _forbidden("../services/boot.php")),
]


# ---------- Layer dependencies ----------

def test_the_layer_check_supports_php():
    assert DependencyChecker.supports("php")


def test_php_file_importing_a_forbidden_layer_is_reported(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_file(VIEW)) == EXPECTED


def test_a_file_being_written_is_checked_by_what_it_says(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    code = "<?php\nnamespace App\\views;\n\nuse App\\services\\Queue;\nuse App\\views\\Layout;\n"
    assert _dependency(guard.check_new_code("src/views/New.php", code)) == [(4, _forbidden("App\\services\\Queue"))]
    # The file on disk says otherwise: what is being written decides
    assert _dependency(guard.check_new_code(VIEW, "<?php\nnamespace App\\views;\n\nclass Page {}\n")) == []


def test_without_a_rules_file_the_default_layers_apply_to_a_file_being_written(tmp_path):
    files = {key: value for key, value in LAYERED.items() if key != ".headrace/rules.yaml"}
    guard = _guard(tmp_path, files)
    code = "<?php\nnamespace App\\services;\n\nuse App\\views\\Layout;\n"
    assert _dependency(guard.check_new_code("src/services/New.php", code)) == [
        (4, _forbidden("App\\views\\Layout", "services", "views"))]


def test_without_scan_results_the_package_model_is_read_from_disk(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard._checker.check_new_code(VIEW, VIEW_CODE, {})) == EXPECTED


def test_dependency_checker_on_its_own_takes_a_resolution_context():
    layers = [{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["services"]},
              {"name": "services", "pattern": "src/services/**"}]
    entries = [{"path": "src/services/Queue.php", "namespace": "App\\services", "classes": ["Queue"]}]
    model = build_package_model({"": parse_manifest(COMPOSER)})
    context = ResolutionContext(php_packages=PhpPackageIndex(model, entries))
    code = "<?php\nuse App\\services\\Queue;\n"
    for resolution in (context, lambda: context):
        checker = DependencyChecker(layers, "php", resolution=resolution)
        assert [(v.line, v.message) for v in checker.check("src/views/V.php", code, {})] == [
            (2, _forbidden("App\\services\\Queue"))]
    assert DependencyChecker(layers, "php").check("src/views/V.php", code, {}) == []
    # Scan results without a package model: their files, over the manifests of the context given
    checker = DependencyChecker(layers, "php", resolution=context)
    assert [(v.line, v.message) for v in checker.check("src/views/V.php", code, {"files": entries})] == [
        (2, _forbidden("App\\services\\Queue"))]


def test_imports_of_allowed_layers_external_names_and_unresolved_paths_are_not_reported(tmp_path):
    code = ("<?php\nnamespace App\\views;\n\nuse App\\views\\Layout;\nuse App\\services\\Missing;\n"
            "use Monolog\\Logger;\nuse DateTimeImmutable;\nuse App\\Tests\\views\\PageTest;\n")
    guard = _guard(tmp_path, {**LAYERED, VIEW: code})
    assert _dependency(guard.check_file(VIEW)) == []
    assert guard.dep_checker.layer_of_import(VIEW, "App\\services\\Missing", guard.project_map) == "unknown"


def test_layer_of_import_and_layer_cycles_for_php(tmp_path):
    files = {**LAYERED, "src/services/Queue.php": ("<?php\nnamespace App\\services;\n\nuse App\\views\\Layout;\n\n"
                                                   "class Queue {}\n")}
    guard = _guard(tmp_path, files)
    checker = guard.dep_checker
    assert checker.layer_of_import(VIEW, "App\\services\\Mailer", guard.project_map) == "services"
    assert checker.layer_of_import(VIEW, "\\App\\services\\Mailer", guard.project_map) == "services"
    assert checker.layer_of_import(VIEW, "function:App\\services\\send", guard.project_map) == "services"
    assert checker.layer_of_import(VIEW, "../services/boot.php", guard.project_map) == "services"
    assert checker.layer_of_import(VIEW, "Illuminate\\Support\\Str", guard.project_map) == "unknown"
    assert ("services", "views") in checker.layer_edges(guard.project_map)
    assert guard.get_dependency_report()["layer_cycles"] == [["services", "views"]]


# ---------- Forbidden packages ----------

PACKAGE_RULES = LAYER_RULES.replace(
    "    forbidden_dependencies: [services]\n",
    "    forbidden_dependencies: [services]\n    forbidden_packages: [GuzzleHttp]\n",
) + "forbidden_packages: ['Illuminate\\Support', Symfony, 'Illuminate\\Sup', App, Exception]\n"

PACKAGE_CODE = (
    "<?php\n"
    "namespace App\\views;\n"
    "\n"
    "use Illuminate\\Support\\Str;\n"
    "use Illuminate\\Supported\\Thing;\n"
    "use Symfony\\Component\\Console\\Application;\n"
    "use function Symfony\\Component\\String\\u;\n"
    "use App\\services\\Mailer;\n"
    "use GuzzleHttp\\Client;\n"
    "use Illuminate\\Support;\n"
    "use Exception;\n"
    "use const Illuminate\\Support\\VERSION;\n"
)


def test_forbidden_packages_match_php_names_on_namespace_segments(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES, "src/views/Repo.php": PACKAGE_CODE}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/views/Repo.php")) == [
        # The layer dependencies first, then the packages; App is the project's own, so no package
        (8, _forbidden("App\\services\\Mailer")),
        (4, "no file may import the package 'Illuminate\\Support' (imported as 'Illuminate\\Support\\Str')"),
        (6, "no file may import the package 'Symfony' (imported as 'Symfony\\Component\\Console\\Application')"),
        (7, "no file may import the package 'Symfony' (imported as 'function:Symfony\\Component\\String\\u')"),
        (9, "layer 'views' must not import the package 'GuzzleHttp' (imported as 'GuzzleHttp\\Client')"),
        (10, "no file may import the package 'Illuminate\\Support' (imported as 'Illuminate\\Support')"),
        (11, "no file may import the package 'Exception' (imported as 'Exception')"),
        (12, "no file may import the package 'Illuminate\\Support' (imported as "
             "'const:Illuminate\\Support\\VERSION')"),
    ]


def test_top_level_forbidden_packages_apply_to_php_files_in_no_layer(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES,
             "src/Tools.php": "<?php\nnamespace App;\n\nuse GuzzleHttp\\Client;\nuse Symfony\\Yaml\\Yaml;\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/Tools.php")) == [
        (5, "no file may import the package 'Symfony' (imported as 'Symfony\\Yaml\\Yaml')")]


def test_forbidden_packages_apply_to_a_file_being_written(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_new_code("src/views/New.php", "<?php\nuse GuzzleHttp\\Psr7\\Request;\n")) == [
        (2, "layer 'views' must not import the package 'GuzzleHttp' (imported as 'GuzzleHttp\\Psr7\\Request')")]


def test_a_php_name_is_a_valid_forbidden_packages_item(tmp_path, caplog):
    """The names that are no PHP name make a refusal of the rules file (design K1, line A1), which names each as
    written, where they were dropped; the PHP names are kept"""
    import logging
    from headrace.config import ConfigManager
    rules = "forbidden_packages: ['Illuminate\\Support', Symfony, '\\Lead', 'Ünicode\\Pkg']\n"
    _write(tmp_path / "valid", {".headrace/rules.yaml": rules})
    # One leading \ is dropped (\Lead is kept as Lead)
    assert ConfigManager(tmp_path / "valid").config["forbidden_packages"] == ["Illuminate\\Support", "Symfony", "Lead",
                                                                              "Ünicode\\Pkg"]
    rules = ("forbidden_packages: ['Illuminate\\Support', Symfony, 'App\\', '\\Lead', 'A\\\\B', 'A/B\\C', "
             "'A\\B.C', 'A\\B::C', 'A\\*', 'Ünicode\\Pkg', '1A\\B']\n")
    _write(tmp_path / "invalid", {".headrace/rules.yaml": rules})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(tmp_path / "invalid")
        manager.config
    refused = [r.getMessage() for r in caplog.records if "a mistake in it would loosen the gate" in r.getMessage()]
    assert manager.loaded_from is None and len(refused) == 1, refused
    assert ("which holds what names no package: 'App\\', 'A\\\\B', 'A/B\\C', 'A\\B.C', 'A\\B::C', 'A\\*', '1A\\B'; "
            in refused[0]), refused


# ---------- The check_dependency tool ----------

def _tool():
    from headrace.tools import get_all_tools
    return next(t for t in get_all_tools() if t.get_name() == "check_dependency")


def test_check_dependency_tool_accepts_php_names(tmp_path):
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES})
    for target, layer, forbidden in (("App\\services\\Mailer", "services", True),
                                     ("\\App\\services\\Mailer", "services", True),
                                     ("function:App\\services\\send", "services", True),
                                     ("App\\views\\Layout", "views", False),
                                     ("App\\services\\Missing", "unknown", False),
                                     ("Illuminate\\Support\\Str", "unknown", True),
                                     ("\\Illuminate\\Support\\Str", "unknown", True),
                                     ("Monolog\\Logger", "unknown", False),
                                     ("src/services/Mailer.php", "services", True),
                                     ("src\\services\\Mailer.php", "services", True)):
        result = _tool().execute_tool(guard, {"source": VIEW, "target": target})
        assert (result["target_layer"], result["is_forbidden"]) == (layer, forbidden), target
    result = _tool().execute_tool(guard, {"source": VIEW, "target": "Illuminate\\Support\\Str"})
    assert result["target"] == "Illuminate\\Support\\Str"
    assert result["recommendation"] == ("no file may import the package 'Illuminate\\Support' (imported as "
                                        "'Illuminate\\Support\\Str')")


# ---------- Scope ----------

SCOPED = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + 'scope: ["src/views/**"]\n'}


def test_imports_of_files_outside_scope_resolve(tmp_path):
    guard = _guard(tmp_path, SCOPED)
    assert {entry["path"] for entry in guard.project_map["files"]} == {VIEW, "src/views/Layout.php"}
    assert _dependency(guard.check_file(VIEW)) == EXPECTED
    assert _dependency(guard.check_new_code("src/views/New.php", "<?php\nuse App\\services\\Queue;\n")) == [
        (2, _forbidden("App\\services\\Queue"))]


def _touch(path: Path) -> None:
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def test_files_and_manifests_outside_scope_are_read_again_when_they_change(tmp_path):
    guard = _guard(tmp_path, SCOPED)
    code = "<?php\nuse App\\services\\Queue;\nuse Engine\\Run;\n"
    assert _dependency(guard.check_new_code("src/views/New.php", code)) == [(2, _forbidden("App\\services\\Queue"))]
    # Queue moves to another namespace (its path no longer declares it) ...
    queue = tmp_path / "src/services/Queue.php"
    queue.write_text("<?php\nnamespace App\\moved;\n\nclass Queue {}\n", encoding="utf-8")
    _touch(queue)
    assert _dependency(guard.check_new_code("src/views/New.php", code)) == []
    # ... and a nested package appears whose composer.json maps Engine\ into the services layer: only once its
    # manifest names the prefix (the root declares it as a path repository: multi-language design, section 6)
    root_manifest = json.loads(COMPOSER)
    root_manifest["repositories"] = [{"type": "path", "url": "src/services/engine"}]
    _write(tmp_path, {"src/services/engine/composer.json": json.dumps({"autoload": {"psr-4": {"Engin\\": "src/"}}}),
                      "src/services/engine/src/Run.php": "<?php\nnamespace Engine;\n\nclass Run {}\n",
                      "composer.json": json.dumps(root_manifest)})
    _touch(tmp_path / "composer.json")
    assert _dependency(guard.check_new_code("src/views/New.php", code)) == []
    manifest = tmp_path / "src/services/engine/composer.json"
    manifest.write_text(json.dumps({"autoload": {"psr-4": {"Engine\\": "src/"}}}), encoding="utf-8")
    _touch(manifest)
    assert _dependency(guard.check_new_code("src/views/New.php", code)) == [(3, _forbidden("Engine\\Run"))]


def test_the_disk_fallback_of_a_scoped_project_follows_the_rule_of_a_full_scan(tmp_path):
    code = ("<?php\nuse App\\services\\Missing;\nuse App\\services\\Queue;\nuse function App\\services\\send;\n"
            "use Monolog\\Logger;\n")
    expected = [(3, _forbidden("App\\services\\Queue")), (4, _forbidden("function:App\\services\\send"))]
    for rules, where in ((LAYER_RULES + 'scope: ["src/views/**"]\n', "scoped"), (LAYER_RULES, "full")):
        guard = _guard(tmp_path / where, {**LAYERED, ".headrace/rules.yaml": rules})
        assert _dependency(guard.check_new_code("src/views/New.php", code)) == expected, where


# ---------- skipped_checks ----------

def _layer_notes(result):
    return [note for note in result.skipped_checks if note.startswith("layer dependencies")]


def test_php_file_in_a_layer_has_no_layer_note(tmp_path):
    assert _layer_notes(_guard(tmp_path, LAYERED).check_file(VIEW)) == []


def test_php_file_in_no_layer_has_the_no_match_note(tmp_path):
    files = {**LAYERED, "src/Kernel.php": "<?php\nnamespace App;\n\nclass Kernel {}\n"}
    assert _layer_notes(_guard(tmp_path, files).check_file("src/Kernel.php")) == [
        "layer dependencies (the file matches no layer)"]


# ---------- The disk-index families ----------

def test_every_disk_index_family_has_an_index_and_its_build_files():
    from headrace.checkers.dependency import DISK_INDEX_FAMILIES
    from headrace.sync import FAMILY_INDEXES
    assert set(DISK_INDEX_FAMILIES) == set(FAMILY_INDEXES) == {"jvm", "rust", "php", "csharp", "swift", "cpp", "r"}
    assert FAMILY_INDEXES["php"].field == "php_packages" and FAMILY_INDEXES["php"].manifests == ("composer.json",)
    assert FAMILY_INDEXES["rust"].manifests == ("Cargo.toml",)
    assert FAMILY_INDEXES["swift"].manifests == ("Package.swift", "Package@swift-*.swift", "project.pbxproj")
    assert set(FAMILY_INDEXES["jvm"].manifests) == {"settings.gradle", "settings.gradle.kts", "build.gradle",
                                                    "build.gradle.kts", "pom.xml"}


def test_the_scoped_family_files_hold_the_build_files_of_the_family(tmp_path):
    guard = _guard(tmp_path, {**SCOPED, "vendor/acme/lib/composer.json": "{}", "vendor/acme/lib/src/X.php": "<?php\n",
                              "src/services/mycomposer.json": "{}", "pom.xml": "<project/>\n"})
    assert guard._checker._family_files("php") == [
        "composer.json", "src/services/Mailer.php", "src/services/Queue.php", "src/services/boot.php",
        "src/views/Layout.php", "src/views/Page.php", "tests/views/PageTest.php"]


def test_a_scoped_java_project_follows_a_build_file_added_outside_the_scope(tmp_path):
    """A new Gradle settings file outside the scope makes the web package a separate build: the domain's import of
    it then resolves to no file, without any Java file changing"""
    java = "src/main/java/com/x/"
    rules = ('layers:\n  - name: web\n    pattern: "src/main/java/com/x/web/**"\n  - name: domain\n'
             '    pattern: "src/main/java/com/x/domain/**"\n    forbidden_dependencies: [web]\n'
             'scope: ["src/main/java/com/x/domain/**"]\n')
    files = {"pom.xml": "<project/>\n", ".headrace/rules.yaml": rules,
             java + "web/Form.java": "package com.x.web;\n\npublic class Form {}\n",
             java + "domain/User.java": "package com.x.domain;\n\npublic class User {}\n"}
    guard = Headrace(str(_write(tmp_path, files)), language="java")
    code = "package com.x.domain;\n\nimport com.x.web.Form;\n"
    assert len(_dependency(guard.check_new_code(java + "domain/New.java", code))) == 1
    _write(tmp_path, {java + "web/settings.gradle": "rootProject.name = 'web'\n"})
    assert _dependency(guard.check_new_code(java + "domain/New.java", code)) == []


# ---------- The project's own and external names ----------

SHARED_PREFIX = {
    "composer.json": json.dumps({"name": "composer/composer", "autoload": {"psr-4": {"Composer\\": "src/Composer/"}}}),
    ".headrace/rules.yaml": "forbidden_packages: ['Composer\\Pcre', 'React\\Promise', 'Composer\\Util', TwigBridge]\n",
    "src/Composer/Command/Run.php": ("<?php\nnamespace Composer\\Command;\n\nuse Composer\\Pcre\\Preg;\n"
                                     "use React\\Promise\\Promise;\nuse Composer\\Util\\Missing;\n"
                                     "use TwigBridge\\Foo;\n\nclass Run {}\n"),
    "src/Composer/Util/Http.php": "<?php\nnamespace Composer\\Util;\n\nclass Http {}\n",
}


def test_forbidden_packages_see_a_vendor_package_under_the_project_prefix(tmp_path):
    files = {**SHARED_PREFIX, "composer.json": SHARED_PREFIX["composer.json"].replace(
        '"src/Composer/"}', '"src/Composer/"}, "psr-0": {"Twig": "legacy0/"}'),
        "legacy0/Twig/Environment.php": "<?php\nclass Twig_Environment {}\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/Composer/Command/Run.php")) == [
        (4, "no file may import the package 'Composer\\Pcre' (imported as 'Composer\\Pcre\\Preg')"),
        (5, "no file may import the package 'React\\Promise' (imported as 'React\\Promise\\Promise')"),
        (7, "no file may import the package 'TwigBridge' (imported as 'TwigBridge\\Foo')"),
    ]


# ---------- A leading \ of a forbidden_packages entry ----------

LEADING_RULES = LAYER_RULES.replace(
    "    forbidden_dependencies: [services]\n",
    "    forbidden_dependencies: [services]\n    forbidden_packages: ['\\GuzzleHttp\\Psr7']\n",
) + "forbidden_packages: ['\\Illuminate\\Support', '\\Symfony']\n"


def test_a_leading_separator_of_a_forbidden_packages_entry_is_dropped(tmp_path):
    from headrace.config import ConfigManager
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": LEADING_RULES})
    config = ConfigManager(tmp_path)
    assert config.config["forbidden_packages"] == ["Illuminate\\Support", "Symfony"]
    assert config.get_layers_config()[0]["forbidden_packages"] == ["GuzzleHttp\\Psr7"]
    code = ("<?php\nnamespace App\\views;\n\nuse Illuminate\\Support\\Str;\nuse Symfony\\Yaml\\Yaml;\n"
            "use GuzzleHttp\\Psr7\\Request;\n")
    assert _dependency(guard.check_new_code("src/views/New.php", code)) == [
        (4, "no file may import the package 'Illuminate\\Support' (imported as 'Illuminate\\Support\\Str')"),
        (5, "no file may import the package 'Symfony' (imported as 'Symfony\\Yaml\\Yaml')"),
        (6, "layer 'views' must not import the package 'GuzzleHttp\\Psr7' (imported as 'GuzzleHttp\\Psr7\\Request')"),
    ]


def test_two_leading_separators_or_a_lone_separator_are_a_refusal_and_are_shown_as_written(tmp_path, caplog):
    """They name no package: a refusal of the rules file (design K1, line A1), where they were dropped; the reason
    names each item as written, in the layer's place and at the top level alike"""
    import logging
    from headrace.config import ConfigManager
    layer = "layers:\n  - name: views\n    pattern: 'src/views/**'\n    forbidden_packages: ['\\\\X', '\\', '\\Lead\\']\n"
    top = "forbidden_packages: ['\\\\Y', '\\', 'Illuminate\\', Symfony]\n"
    for name, rules, place, items in (
            ("layer", layer, "(layers[1].forbidden_packages at line 4 is ", "'\\\\X', '\\', '\\Lead\\'"),
            ("top", top, "(forbidden_packages at line 1 is ", "'\\\\Y', '\\', 'Illuminate\\'")):
        _write(tmp_path / name, {".headrace/rules.yaml": rules})
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="headrace"):
            config = ConfigManager(tmp_path / name)
            config.config
        warned = [r.getMessage() for r in caplog.records if "a mistake in it would loosen the gate" in r.getMessage()]
        assert config.loaded_from is None and len(warned) == 1, warned
        assert place in warned[0] and f"which holds what names no package: {items}; " in warned[0], warned


# ---------- Includes resolve to the exact relative path ----------

INCLUDES = {
    "composer.json": COMPOSER,
    ".headrace/rules.yaml": ('layers:\n  - name: php\n    pattern: "src/php/**"\n    forbidden_dependencies: [js]\n'
                           '  - name: js\n    pattern: "src/js/**"\n'),
    "src/php/M.php": ("<?php\nnamespace App\\php;\n\nrequire __DIR__ . '/../js/thing';\nrequire '../js/other';\n"
                      "require_once __DIR__ . '/../js/real.php';\n\nclass M {}\n"),
    "src/js/thing.js": "import m from '../php/M.php';\nexport default m;\n",
    "src/js/other.ts": "export const x = 1;\n",
    "src/js/real.php": "<?php\n$real = true;\n",
}


def test_an_extensionless_include_reaches_no_js_or_ts_file(tmp_path):
    guard = _guard(tmp_path, INCLUDES)
    assert _dependency(guard.check_file("src/php/M.php")) == [(6, _forbidden("../js/real.php", "php", "js"))]
    assert _dependency(guard.check_new_code("src/php/N.php", "<?php\nrequire __DIR__ . '/../js/thing';\n")) == []
