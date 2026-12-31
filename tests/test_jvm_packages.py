"""The package index of a project's Java and Kotlin files (sync.JvmPackageIndex) and the scan entry fields it is built
from.

The index maps each package name to the files that declare it, with each file's top-level types, its Kotlin
top-level functions and properties, and the class Kotlin generates for those (the file facade, <FileName>Kt or the
name @file:JvmName gives). The directory layout is not used: a Kotlin file need not sit in its package's directory.
"""
import os
import time
from pathlib import Path

import pytest

from headrace.scanner import FileInfo, ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.sync import JvmPackageIndex, ResolutionContext

import _cache_tokens


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _entries(root: Path, language: str = "java") -> dict:
    return {entry["path"]: entry for entry in ProjectScanner(root, language, gitignore=None).scan()["files"]}


# ---------- the scan entry: top-level types and the Kotlin file facade ----------

JAVA_TYPES = """package com.x.model;

public class User {
    public static class Builder {}
    enum Role { ADMIN }
    interface Visitor {}
}

interface Named {}

enum Status { ACTIVE }

record Pair(int a, int b) {}

@interface Marker {}
"""

KOTLIN_TYPES = """package com.x.model

typealias UserId = String

data class Account(val id: UserId) {
    companion object {
        fun empty() = Account("")
    }
    class Nested
}

object Registry {
    object Inner
}

interface Repo

fun account(id: String) = Account(id)
"""


def test_java_entries_record_their_top_level_types(tmp_path):
    entry = _entries(_write(tmp_path, {"src/main/java/com/x/model/User.java": JAVA_TYPES}))[
        "src/main/java/com/x/model/User.java"]
    assert entry["top_level_types"] == ["User", "Named", "Status", "Pair", "Marker"]
    assert entry["file_facade"] == ""


def test_kotlin_entries_record_their_top_level_types_and_file_facade(tmp_path):
    entry = _entries(_write(tmp_path, {"src/main/kotlin/Accounts.kt": KOTLIN_TYPES}), "kotlin")[
        "src/main/kotlin/Accounts.kt"]
    assert entry["top_level_types"] == ["UserId", "Account", "Registry", "Repo"]
    assert entry["file_facade"] == "AccountsKt"


@pytest.mark.parametrize("name, code, facade", [
    ("Strings.kt", "package a\n\nfun shout() = 1\n", "StringsKt"),
    ("strings.kt", "package a\n\nval limit = 1\n", "StringsKt"),
    ("string-utils.kt", "package a\n\nfun f() = 1\n", "String_utilsKt"),
    ("Named.kt", '@file:JvmName("StringUtils")\n\npackage a\n\nfun f() = 1\n', "StringUtils"),
    ("Named.kt", '@file : kotlin.jvm.JvmName(name = "Utils")\npackage a\n\nfun f() = 1\n', "Utils"),
    ("Multi.kt", '@file:JvmName("Shared")\n@file:JvmMultifileClass\npackage a\n\nfun f() = 1\n', "Shared"),
    ("Types.kt", "package a\n\nclass A\n\nobject B {\n    fun f() = 1\n}\n", ""),
    ("Script.kt", '// @file:JvmName("NotThis")\npackage a\n\nfun f() = "@file:JvmName(\\"NorThis\\")"\n',
     "ScriptKt"),
])
def test_the_file_facade_of_a_kotlin_file(tmp_path, name, code, facade):
    assert _entries(_write(tmp_path, {name: code}), "kotlin")[name]["file_facade"] == facade


def test_entries_of_other_languages_record_neither_field(tmp_path):
    root = _write(tmp_path, {"a.py": "def f():\n    return 1\n", "b.go": "package b\n\nfunc G() {}\n"})
    for entry in _entries(root, "go").values():
        assert "top_level_types" not in entry and "file_facade" not in entry, entry


def _old_file(path: Path, text: str) -> None:
    """Only a file whose mtime lies well in the past is reused from the scan caches"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))


def test_scan_caches_keep_the_top_level_types_and_the_file_facade(tmp_path):
    _old_file(tmp_path / "App.kt", "package a\n\nclass App {\n    class Inner\n}\n\nfun main() {}\n")
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                            ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
            entry = project_map["files"][0]
            assert entry["top_level_types"] == ["App"] and entry["file_facade"] == "AppKt"


def test_entries_without_the_top_level_types_are_parsed_again(tmp_path):
    _old_file(tmp_path / "App.kt", "package a\n\nclass App\n\nfun main() {}\n")
    original = FileInfo.to_entry

    def typeless(self):
        entry = original(self)
        entry.pop("top_level_types", None)
        entry.pop("file_facade", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", typeless)
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["top_level_types"] == ["App"] and entry["file_facade"] == "AppKt"


# ---------- the index ----------

MIXED = {
    "pom.xml": "<project/>\n",
    "src/main/java/com/x/model/User.java": "package com.x.model;\n\npublic class User {}\n",
    "src/main/java/com/x/model/Role.java": "package com.x.model;\n\npublic enum Role { ADMIN }\n",
    # A Kotlin file of com.x.model outside the package's directory
    "src/main/kotlin/Extensions.kt": "package com.x.model\n\nfun User.display() = \"\"\n",
    "src/main/kotlin/com/x/util/Strings.kt": "package com.x.util\n\nval limit = 1\n",
    "src/main/java/Default.java": "public class Default {}\n",
    "scripts/tool.py": "def main():\n    return 1\n",
}


def test_the_index_maps_each_package_to_the_files_that_declare_it(tmp_path):
    project_map = ProjectScanner(_write(tmp_path, MIXED), "java", gitignore=None).scan()
    index = JvmPackageIndex(project_map["files"])
    assert index.packages == {
        "com.x.model": ["src/main/java/com/x/model/Role.java", "src/main/java/com/x/model/User.java",
                        "src/main/kotlin/Extensions.kt"],
        "com.x.util": ["src/main/kotlin/com/x/util/Strings.kt"],
    }
    assert ResolutionContext.from_project_map(project_map).jvm_packages.packages == index.packages


def test_entries_without_a_package_or_symbols_are_left_out():
    entries = [
        {"path": "A.java", "language": "java", "package": "", "top_level_types": ["A"]},
        {"path": "B.java", "language": "java", "parse_error": "cannot read"},
        {"path": "c.py", "language": "python", "package": "c"},
        {"path": "d/D.kt", "language": "kotlin", "package": "d", "top_level_types": ["D"]},
        {"path": "d\\E.KT", "language": "kotlin", "package": "d", "top_level_types": ["E"]},
        "not an entry",
    ]
    assert JvmPackageIndex(entries).packages == {"d": ["d/D.kt", "d/E.KT"]}


# ---------- the resolution rules ----------

MODEL = "src/main/java/com/x/model/"
UTIL = "src/main/kotlin/com/x/util/"

RULES_PROJECT = {
    "pom.xml": "<project/>\n",
    MODEL + "User.java": ("package com.x.model;\n\npublic class User {\n    public static class Builder {}\n"
                          "    public static final int MAX = 1;\n    public static User of() { return null; }\n}\n"),
    MODEL + "Role.java": "package com.x.model;\n\npublic enum Role { ADMIN, GUEST }\n",
    # Two files of com.x.model declare a top-level display (Kotlin overloads in two files)
    "src/main/kotlin/com/x/model/Extensions.kt": ("package com.x.model\n\nfun User.display() = \"\"\n\n"
                                                  "val defaultRole = Role.GUEST\n"),
    "src/main/kotlin/More.kt": "package com.x.model\n\nfun User.display(width: Int) = \"\"\n",
    MODEL + "sub/Thing.java": "package com.x.model.sub;\n\npublic class Thing {}\n",
    UTIL + "Strings.kt": ("package com.x.util\n\nfun shout(text: String) = text.uppercase()\n\n"
                         "fun shout(text: String, times: Int) = text.repeat(times)\n\nclass Formatter\n"),
    UTIL + "Named.kt": '@file:JvmName("StringUtils")\n\npackage com.x.util\n\nfun whisper(text: String) = text\n',
    UTIL + "PartA.kt": '@file:JvmName("Shared")\n@file:JvmMultifileClass\n\npackage com.x.util\n\nfun a() = 1\n',
    UTIL + "PartB.kt": '@file:JvmName("Shared")\n@file:JvmMultifileClass\n\npackage com.x.util\n\nfun b() = 2\n',
    # A type and a function of the same name in two files: the type comes first
    UTIL + "Box.kt": "package com.x.util\n\nclass Box\n",
    UTIL + "Boxes.kt": "package com.x.util\n\nfun Box(size: Int) = Box()\n",
    "src/main/java/com/x/service/UserService.java": "package com.x.service;\n\npublic class UserService {}\n",
    "src/test/java/com/x/model/UserTest.java": "package com.x.model;\n\nclass UserTest {}\n",
    # A file that declares a package under a prefix of the standard library (kotlin): a project package like any other
    "src/main/kotlin/kotlin/collections/Fake.kt": "package kotlin.collections\n\nclass List\n",
}

SERVICE = "src/main/java/com/x/service/UserService.java"
TEST = "src/test/java/com/x/model/UserTest.java"


@pytest.fixture(scope="module")
def rules_index(tmp_path_factory):
    root = _write(tmp_path_factory.mktemp("rules"), RULES_PROJECT)
    return JvmPackageIndex(ProjectScanner(root, "java", gitignore=None).scan()["files"])


@pytest.mark.parametrize("name, targets", [
    # 1. a top-level type of a project package
    ("com.x.model.User", [MODEL + "User.java"]),
    ("com.x.model.Role", [MODEL + "Role.java"]),
    ("com.x.util.Formatter", [UTIL + "Strings.kt"]),
    # 2. a Kotlin top-level function or property: every file that declares it
    ("com.x.model.display", ["src/main/kotlin/More.kt", "src/main/kotlin/com/x/model/Extensions.kt"]),
    ("com.x.model.defaultRole", ["src/main/kotlin/com/x/model/Extensions.kt"]),
    ("com.x.util.shout", [UTIL + "Strings.kt"]),
    # 1 before 2: an import that names a type and a function names the type's file
    ("com.x.util.Box", [UTIL + "Box.kt"]),
    # 3. a nested type or a static member (static is dropped in the scan): its top-level type
    ("com.x.model.User.Builder", [MODEL + "User.java"]),
    ("com.x.model.User.MAX", [MODEL + "User.java"]),
    ("com.x.model.Role.ADMIN", [MODEL + "Role.java"]),
    ("com.x.util.Box.Inner.Deeper", [UTIL + "Box.kt"]),
    # ... the Kotlin file facade a Java file imports a Kotlin top-level function through
    ("com.x.util.StringsKt.shout", [UTIL + "Strings.kt"]),
    ("com.x.util.StringsKt", [UTIL + "Strings.kt"]),
    ("com.x.util.StringUtils.whisper", [UTIL + "Named.kt"]),
    ("com.x.util.Shared.a", [UTIL + "PartA.kt", UTIL + "PartB.kt"]),
    # 4. a wildcard: every file of the package (test files only for a test file)
    ("com.x.model.*", [MODEL + "Role.java", MODEL + "User.java", "src/main/kotlin/More.kt",
                       "src/main/kotlin/com/x/model/Extensions.kt"]),
    ("com.x.model.sub.*", [MODEL + "sub/Thing.java"]),
    # ... and a wildcard under a type: its nested types or members
    ("com.x.model.User.*", [MODEL + "User.java"]),
    # The longest prefix that is a project package decides
    ("com.x.model.sub.Thing", [MODEL + "sub/Thing.java"]),
    # ... whatever its first segment: a project package under kotlin, java, javax or kotlinx resolves as any other
    ("kotlin.collections.List", ["src/main/kotlin/kotlin/collections/Fake.kt"]),
    ("kotlin.collections.*", ["src/main/kotlin/kotlin/collections/Fake.kt"]),
])
def test_an_import_resolves_to_the_files_that_declare_it(rules_index, name, targets):
    assert rules_index.targets(name, SERVICE) == targets
    assert rules_index.is_external(name) is False


@pytest.mark.parametrize("name", [
    "com.x.model.Missing", "com.x.model.User2", "com.x.model.sub.User", "com.x.model.display.Inner",
    "com.x.service.Missing.*", "com.x.model.UserTest",
    # a package named as if it were a type, and a wildcard under a function
    "com.x.model.sub", "com.x.model.display.*",
])
def test_an_import_of_a_project_package_that_names_nothing_found_resolves_to_nothing(rules_index, name):
    assert rules_index.targets(name, SERVICE) == []
    assert rules_index.is_external(name) is False


@pytest.mark.parametrize("name", [
    "org.hibernate.Session", "org.hibernate.*", "com.y.Other", "com.x.Other", "com.Other", "Default", "com.x.*",
    "java.util.List", "java.util.*", "javax.inject.Inject", "kotlin.io.println", "kotlin.*",
    "kotlinx.coroutines.flow.Flow",
])
def test_an_import_under_no_project_package_and_the_standard_library_are_external(rules_index, name):
    assert rules_index.targets(name, SERVICE) == []
    assert rules_index.is_external(name) is True


# A library whose own packages lie under a prefix of the standard library (kotlinx)
KOTLINX_LIBRARY = [
    {"path": "src/main/kotlin/kotlinx/widgets/core/Widget.kt", "language": "kotlin", "package": "kotlinx.widgets.core",
     "top_level_types": ["Widget"]},
    {"path": "src/main/kotlin/kotlinx/widgets/ui/Panel.kt", "language": "kotlin", "package": "kotlinx.widgets.ui",
     "top_level_types": ["Panel"], "top_level_functions": ["panelOf"], "file_facade": "PanelKt"},
]


@pytest.mark.parametrize("name, targets", [
    ("kotlinx.widgets.core.Widget", ["src/main/kotlin/kotlinx/widgets/core/Widget.kt"]),
    ("kotlinx.widgets.ui.panelOf", ["src/main/kotlin/kotlinx/widgets/ui/Panel.kt"]),
    ("kotlinx.widgets.ui.*", ["src/main/kotlin/kotlinx/widgets/ui/Panel.kt"]),
    ("kotlinx.widgets.ui.Panel.Inner", ["src/main/kotlin/kotlinx/widgets/ui/Panel.kt"]),
])
def test_a_project_package_under_a_standard_prefix_resolves_as_usual(name, targets):
    index = JvmPackageIndex(KOTLINX_LIBRARY)
    assert index.targets(name, "src/main/kotlin/kotlinx/widgets/App.kt") == targets
    assert index.is_external(name) is False


@pytest.mark.parametrize("name", ["kotlinx.widgets.core.Missing", "kotlinx.widgets.ui.Missing.Inner"])
def test_a_project_package_under_a_standard_prefix_that_names_nothing_is_not_external(name):
    index = JvmPackageIndex(KOTLINX_LIBRARY)
    assert index.targets(name) == [] and index.is_external(name) is False


@pytest.mark.parametrize("name", ["kotlinx.coroutines.Job", "kotlinx.widgets.Other", "kotlinx.*", "java.util.List"])
def test_the_standard_library_beside_such_a_project_package_stays_external(name):
    index = JvmPackageIndex(KOTLINX_LIBRARY)
    assert index.targets(name) == [] and index.is_external(name) is True


def test_the_importer_is_left_out(rules_index):
    assert rules_index.targets("com.x.model.*", MODEL + "User.java") == [
        MODEL + "Role.java", "src/main/kotlin/More.kt", "src/main/kotlin/com/x/model/Extensions.kt"]
    assert rules_index.targets("com.x.model.User", MODEL + "User.java") == []


def test_only_a_test_file_resolves_to_test_files(rules_index):
    assert TEST not in rules_index.targets("com.x.model.*", SERVICE)
    assert TEST in rules_index.targets("com.x.model.*", "src/test/java/com/x/service/UserServiceTest.java")
    assert rules_index.targets("com.x.model.UserTest", "src/test/java/com/x/AllTests.java") == [TEST]
    assert rules_index.targets("com.x.model.User", TEST) == [MODEL + "User.java"]


# Main code named like tests: below a main source set, neither the file name nor a package named test or spec makes a
# file a test file, so main code reaches it; a test source set still hides its files from main code
MAIN_NAMED_LIKE_TESTS = [
    {"path": "src/main/java/com/squareup/javapoet/TypeSpec.java", "language": "java",
     "package": "com.squareup.javapoet", "top_level_types": ["TypeSpec"]},
    {"path": "src/main/kotlin/com/x/test/Fixtures.kt", "language": "kotlin", "package": "com.x.test",
     "top_level_types": ["Fixtures"], "top_level_functions": ["fixture"]},
    {"path": "src/main/java/com/x/spec/Schema.java", "language": "java", "package": "com.x.spec",
     "top_level_types": ["Schema"]},
    {"path": "src/test/java/com/x/test/FixturesTest.java", "language": "java", "package": "com.x.test",
     "top_level_types": ["FixturesTest"]},
]


@pytest.mark.parametrize("name, targets", [
    ("com.squareup.javapoet.TypeSpec", ["src/main/java/com/squareup/javapoet/TypeSpec.java"]),
    ("com.x.test.Fixtures", ["src/main/kotlin/com/x/test/Fixtures.kt"]),
    ("com.x.test.fixture", ["src/main/kotlin/com/x/test/Fixtures.kt"]),
    ("com.x.test.*", ["src/main/kotlin/com/x/test/Fixtures.kt"]),
    ("com.x.spec.Schema", ["src/main/java/com/x/spec/Schema.java"]),
    ("com.x.test.FixturesTest", []),
])
def test_main_files_named_like_tests_resolve_for_main_code(name, targets):
    index = JvmPackageIndex(MAIN_NAMED_LIKE_TESTS)
    assert index.targets(name, "src/main/java/com/x/app/App.java") == targets
    # A main file named like a test is main code as an importer too: it does not reach the test source set
    assert index.targets("com.x.test.*", "src/main/java/com/x/app/AppTest.java") == [
        "src/main/kotlin/com/x/test/Fixtures.kt"]


def test_a_wildcard_links_to_the_files_that_declare_a_top_level_type_or_member():
    """A wildcard imports types and members, so a file that declares none (package-info.java) is no target"""
    index = JvmPackageIndex([
        {"path": "api/package-info.java", "language": "java", "package": "com.acme.api", "top_level_types": []},
        {"path": "api/Plugin.java", "language": "java", "package": "com.acme.api", "top_level_types": ["Plugin"]},
        {"path": "api/Funcs.kt", "language": "kotlin", "package": "com.acme.api", "top_level_types": [],
         "top_level_functions": ["plug"]},
        {"path": "api/Props.kt", "language": "kotlin", "package": "com.acme.api", "top_level_types": [],
         "top_level_properties": ["version"]},
        {"path": "doc/package-info.java", "language": "java", "package": "com.acme.doc", "top_level_types": []},
    ])
    assert index.targets("com.acme.api.*", "app/App.java") == ["api/Funcs.kt", "api/Plugin.java", "api/Props.kt"]
    # A package whose files declare nothing is still a project package: the import names nothing found
    assert index.targets("com.acme.doc.*", "app/App.java") == [] and index.is_external("com.acme.doc.*") is False
    assert index.packages["com.acme.api"][0] == "api/Funcs.kt" and "api/package-info.java" in index.packages[
        "com.acme.api"]


def test_the_importer_s_own_package_is_a_project_package(rules_index):
    """A file being written may declare a package no scanned file declares yet"""
    assert rules_index.is_external("com.x.fresh.Helper") is True
    assert rules_index.is_external("com.x.fresh.Helper", own_package="com.x.fresh") is False
    assert rules_index.is_external("com.x.fresh.*", own_package="com.x.fresh") is False
    assert rules_index.is_external("com.x.freshness.Helper", own_package="com.x.fresh") is True
    # The importer's own package comes before the standard prefixes: a new file of a library under kotlinx or java
    assert rules_index.is_external("kotlinx.fresh.Helper", own_package="kotlinx.fresh") is False
    assert rules_index.is_external("java.sql.Driver", own_package="java.sql") is False
    assert rules_index.is_external("kotlinx.other.Helper", own_package="kotlinx.fresh") is True


# A test file (and only a test file) declares packages of a third-party library, as tests that reach package-private
# members do
LIBRARY_PACKAGE_TESTS = [
    {"path": "src/main/java/com/acme/web/Controller.java", "language": "java", "package": "com.acme.web",
     "top_level_types": ["Controller"]},
    {"path": "src/test/java/org/hibernate/SessionAccessTest.java", "language": "java", "package": "org.hibernate",
     "top_level_types": ["SessionAccessTest"]},
    {"path": "src/test/kotlin/org/apache/kafka/clients/ClientAccessTest.kt", "language": "kotlin",
     "package": "org.apache.kafka.clients", "top_level_types": ["ClientAccessTest"]},
]


@pytest.mark.parametrize("name", ["org.hibernate.Session", "org.hibernate.query.Query", "org.hibernate.*",
                                  "org.apache.kafka.clients.KafkaClient"])
def test_a_package_only_test_files_declare_is_the_project_s_own_only_for_test_files(name):
    index = JvmPackageIndex(LIBRARY_PACKAGE_TESTS)
    assert index.is_external(name, importer="src/main/java/com/acme/web/Controller.java") is True
    assert index.is_external(name) is True
    assert index.is_external(name, importer="src/test/java/com/acme/web/ControllerTest.java") is False
    # ... and the importer's own package stays the project's own
    assert index.is_external(name, own_package=name.rsplit(".", 1)[0],
                             importer="src/main/java/com/acme/web/Controller.java") is False


def test_a_package_main_files_declare_is_the_project_s_own_for_every_importer():
    index = JvmPackageIndex(LIBRARY_PACKAGE_TESTS + [
        {"path": "src/main/java/org/hibernate/Helper.java", "language": "java", "package": "org.hibernate",
         "top_level_types": ["Helper"]}])
    assert index.is_external("org.hibernate.Session", importer="src/main/java/com/acme/web/Controller.java") is False
    assert index.targets("org.hibernate.*", "src/main/java/com/acme/web/Controller.java") == [
        "src/main/java/org/hibernate/Helper.java"]


def test_entries_without_top_level_types_resolve_through_their_classes():
    index = JvmPackageIndex([{"path": "d/D.kt", "language": "kotlin", "package": "d", "classes": ["D", "Inner"]}])
    assert index.targets("d.D", "e/E.kt") == ["d/D.kt"]


def test_the_import_resolver_resolves_jvm_imports_through_the_index(tmp_path):
    root = _write(tmp_path, RULES_PROJECT)
    project_map = ProjectScanner(root, "java", gitignore=None).scan()
    from headrace.sync import ImportResolver
    resolver = ImportResolver([entry["path"] for entry in project_map["files"]],
                              context=ResolutionContext.from_project_map(project_map))
    assert resolver.resolve_targets(SERVICE, "com.x.model.User") == [MODEL + "User.java"]
    assert resolver.resolve(SERVICE, "com.x.model.User") == MODEL + "User.java"
    assert resolver.resolve_targets(UTIL + "Named.kt", "com.x.model.User.Builder") == [MODEL + "User.java"]
    assert resolver.resolve_targets(SERVICE, "org.hibernate.Session") == []
    assert resolver.resolve(SERVICE, "org.hibernate.Session") == "org.hibernate.Session"
    assert resolver.resolve_targets("src/main/java/com/x/service/Upper.JAVA", "com.x.model.Role") == [
        MODEL + "Role.java"]


def test_targets_are_sorted_by_path_whatever_the_order_of_the_entries():
    entries = [{"path": f"{name}.kt", "language": "kotlin", "package": "p", "top_level_types": ["T"],
                "top_level_functions": ["f"]} for name in ("c", "a", "b")]
    index = JvmPackageIndex(entries)
    assert index.targets("p.T", "q/Q.kt") == index.targets("p.f", "q/Q.kt") == ["a.kt", "b.kt", "c.kt"]
    assert index.packages == {"p": ["a.kt", "b.kt", "c.kt"]}


def test_resolution_takes_linear_time_in_the_length_of_the_names():
    """A regression guard rather than a red-first case: the longest project package is found one segment at a time
    down a trie of the package names, so neither a deep package nor a long import is compared prefix by prefix
    (which takes quadratic time: several seconds for these sizes)"""
    deep = ".".join(f"p{i}" for i in range(20000))
    index = JvmPackageIndex([{"path": "a/A.kt", "language": "kotlin", "package": deep, "top_level_types": ["A"]}])
    names = [deep + ".A", deep + ".A" + ".x" * 100000, deep + ".q" * 100000 + ".*", deep[:-1] + ".A"]
    best = None
    for _ in range(3):
        started = time.perf_counter()
        found = [index.targets(name, "b/B.kt") for name in names]
        took = time.perf_counter() - started
        best = took if best is None else min(best, took)
    assert found == [["a/A.kt"], ["a/A.kt"], [], []]
    assert best < 1.0, f"{best:.2f}s"
