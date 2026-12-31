"""Java and Kotlin dependencies: forbidden packages, files outside scope, and a project whose packages lie
under a prefix of the standard library (split out of tests/test_jvm_dependency.py, whose docstring describes the
layer dependencies and the forbidden packages)."""
import pytest

from test_jvm_dependency import (JAVA, KOTLIN, LAYER_RULES, DOMAIN_KOTLIN, LAYERED, _write, _guard, _dependency,
                                 _forbidden)


# ---------- Forbidden packages ----------

PACKAGE_RULES = LAYER_RULES.replace(
    "    forbidden_dependencies: [web, service]\n",
    "    forbidden_dependencies: [web, service]\n    forbidden_packages: [org.springframework]\n",
) + "forbidden_packages: [org.hibernate, java.sql, com.x]\n"

PACKAGE_CODE = (
    "package com.x.domain;\n"
    "\n"
    "import org.hibernate.Session;\n"
    "import org.hibernate.*;\n"
    "import static org.hibernate.Hibernate.initialize;\n"
    "import java.sql.Connection;\n"
    "import java.sql.*;\n"
    "import org.hibernatex.Other;\n"
    "import org.springframework.stereotype.Service;\n"
    "import java.util.List;\n"
    "import com.x.domain.Account;\n"
    "import com.x.domain.Missing;\n"
    "import com.x.unknown.Thing;\n"
)


def test_forbidden_packages_match_jvm_imports_on_dot_segments(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES, JAVA + "domain/Repo.java": PACKAGE_CODE}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file(JAVA + "domain/Repo.java")) == [
        (3, "no file may import the package 'org.hibernate' (imported as 'org.hibernate.Session')"),
        (4, "no file may import the package 'org.hibernate' (imported as 'org.hibernate.*')"),
        (5, "no file may import the package 'org.hibernate' (imported as 'org.hibernate.Hibernate.initialize')"),
        (6, "no file may import the package 'java.sql' (imported as 'java.sql.Connection')"),
        (7, "no file may import the package 'java.sql' (imported as 'java.sql.*')"),
        (9, "layer 'domain' must not import the package 'org.springframework' "
            "(imported as 'org.springframework.stereotype.Service')"),
        # com.x is no project package: an import under it that names no project package is external
        (13, "no file may import the package 'com.x' (imported as 'com.x.unknown.Thing')"),
    ]


def test_forbidden_packages_apply_to_kotlin_imports_with_an_alias(tmp_path):
    code = "package com.x.domain\n\nimport org.hibernate.Session as HibernateSession\nimport java.sql.*\n"
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES}
    guard = _guard(tmp_path, files, "kotlin")
    assert _dependency(guard.check_new_code(KOTLIN + "domain/Repo.kt", code)) == [
        (3, "no file may import the package 'org.hibernate' (imported as 'org.hibernate.Session')"),
        (4, "no file may import the package 'java.sql' (imported as 'java.sql.*')"),
    ]


def test_top_level_forbidden_packages_apply_to_jvm_files_in_no_layer(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES,
             "src/main/java/tools/Gen.java": "package tools;\n\nimport java.sql.Connection;\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/main/java/tools/Gen.java")) == [
        (3, "no file may import the package 'java.sql' (imported as 'java.sql.Connection')")]


def test_the_file_s_own_package_counts_as_a_project_package(tmp_path):
    """The file being written may be the first of its package: an import of its own package is not external"""
    rules = "layers: []\nforbidden_packages: [com.y]\n"
    files = {**LAYERED, ".headrace/rules.yaml": rules}
    guard = _guard(tmp_path, files)
    code = "package com.y.tools;\n\nimport com.y.tools.Gen;\nimport com.y.other.Lib;\n"
    assert _dependency(guard.check_new_code("src/main/java/com/y/tools/Main.java", code)) == [
        (4, "no file may import the package 'com.y' (imported as 'com.y.other.Lib')")]


LIBRARY_PACKAGE_RULES = """layers:
  - name: web
    pattern: "src/main/*/com/acme/web/**"
    forbidden_packages: [org.hibernate]
forbidden_packages: [org.apache.kafka]
"""

LIBRARY_PACKAGE_CODE = (
    "package com.acme.web;\n"
    "\n"
    "import org.hibernate.Session;\n"
    "import org.hibernate.query.Query;\n"
    "import org.apache.kafka.clients.KafkaClient;\n"
)


def test_packages_only_test_files_declare_stay_external_for_main_code(tmp_path):
    """Tests in a library's package (reaching its package-private members) do not make the library the project's
    own for main code, which can never see them; for a test file it is"""
    files = {"pom.xml": "<project/>\n", ".headrace/rules.yaml": LIBRARY_PACKAGE_RULES,
             "src/main/java/com/acme/web/Controller.java": LIBRARY_PACKAGE_CODE,
             "src/test/java/org/hibernate/SessionAccessTest.java": "package org.hibernate;\n\nclass SessionAccessTest {}\n",
             "src/test/java/org/apache/kafka/clients/ClientAccessTest.java": (
                 "package org.apache.kafka.clients;\n\nclass ClientAccessTest {}\n")}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/main/java/com/acme/web/Controller.java")) == [
        (3, "layer 'web' must not import the package 'org.hibernate' (imported as 'org.hibernate.Session')"),
        (4, "layer 'web' must not import the package 'org.hibernate' (imported as 'org.hibernate.query.Query')"),
        (5, "no file may import the package 'org.apache.kafka' (imported as 'org.apache.kafka.clients.KafkaClient')"),
    ]
    test_code = "package com.acme.web;\n\nimport org.apache.kafka.clients.ClientAccessTest;\n"
    assert _dependency(guard.check_new_code("src/test/java/com/acme/web/ControllerTest.java", test_code)) == []


# ---------- Scope ----------

def test_imports_of_files_outside_scope_resolve(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + 'scope: ["src/main/*/com/x/domain/**"]\n'}
    guard = _guard(tmp_path, files)
    assert {entry["path"] for entry in guard.project_map["files"]} == {
        JAVA + "domain/Account.java", JAVA + "domain/User.java", KOTLIN + "domain/Order.kt"}
    assert _dependency(guard.check_file(JAVA + "domain/User.java")) == [
        (4, _forbidden("service", "com.x.service.UserService")),
        (5, _forbidden("web", "com.x.web.UserController")),
    ]
    assert _dependency(guard.check_new_code(KOTLIN + "domain/New.kt", DOMAIN_KOTLIN)) == [
        (4, _forbidden("service", "com.x.service.normalize")),
        (5, _forbidden("web", "com.x.web.UserController")),
    ]


def test_files_outside_scope_are_read_again_when_they_change(tmp_path, monkeypatch):
    import os
    from headrace.scanner import ProjectScanner
    files = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + 'scope: ["src/main/*/com/x/domain/**"]\n'}
    guard = _guard(tmp_path, files)
    assert len(_dependency(guard.check_file(JAVA + "domain/User.java"))) == 2
    parsed = []
    original = ProjectScanner.parse_path
    monkeypatch.setattr(ProjectScanner, "parse_path", lambda self, rel: parsed.append(rel) or original(self, rel))
    # UserService moves to another package (outside scope), and a file in scope changes so the scan is refreshed
    service = tmp_path / JAVA / "service/UserService.java"
    service.write_text("package com.x.elsewhere;\n\npublic class UserService {}\n", encoding="utf-8")
    os.utime(service, ns=(service.stat().st_atime_ns, service.stat().st_mtime_ns + 5_000_000_000))
    (tmp_path / JAVA / "domain/Account.java").write_text("package com.x.domain;\n\nclass Account {}\n",
                                                         encoding="utf-8")
    assert _dependency(guard.check_file(JAVA + "domain/User.java")) == [
        (5, _forbidden("web", "com.x.web.UserController"))]
    # The package index reads again only the files that changed
    assert sorted(set(parsed) - {JAVA + "domain/Account.java"}) == [JAVA + "service/UserService.java"]


@pytest.mark.parametrize("added, code", [
    (JAVA + "web/Added.java", "package com.x.web;\n\npublic class Added {}\n"),
    (KOTLIN + "web/Added.kt", "package com.x.web\n\nclass Added\n"),
], ids=["java", "kotlin"])
def test_a_file_added_or_moved_outside_scope_is_seen_without_a_change_in_scope(tmp_path, added, code):
    import os
    files = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + 'scope: ["src/main/*/com/x/domain/**"]\n'}
    guard = _guard(tmp_path, files)
    new = "package com.x.domain;\n\nimport com.x.web.Added;\nimport com.x.service.UserService;\n"
    assert _dependency(guard.check_new_code(JAVA + "domain/New.java", new)) == [
        (4, _forbidden("service", "com.x.service.UserService"))]
    # Only files outside the scope change: first a file is added
    _write(tmp_path, {added: code})
    assert _dependency(guard.check_new_code(JAVA + "domain/New.java", new)) == [
        (3, _forbidden("web", "com.x.web.Added")), (4, _forbidden("service", "com.x.service.UserService"))]
    # ... then UserService moves to another package of a name of the same length: the file keeps its size, and its
    # mtime tells
    service = tmp_path / JAVA / "service/UserService.java"
    size = service.stat().st_size
    service.write_text(LAYERED[JAVA + "service/UserService.java"].replace("com.x.service", "com.x.moved_a"),
                       encoding="utf-8")
    os.utime(service, ns=(service.stat().st_atime_ns, service.stat().st_mtime_ns + 5_000_000_000))
    assert service.stat().st_size == size
    assert _dependency(guard.check_new_code(JAVA + "domain/New.java", new)) == [
        (3, _forbidden("web", "com.x.web.Added"))]
    assert _dependency(guard.check_file(JAVA + "domain/User.java")) == [
        (5, _forbidden("web", "com.x.web.UserController"))]


def test_a_nested_gradle_settings_file_added_outside_scope_is_seen_by_the_same_instance(tmp_path):
    """A settings.gradle.kts written into b/ makes b a build of its own: a's import of com.y.B then resolves to no
    file of a's build, on the next scoped check of the same Headrace instance, without any Java file changing"""
    rules = ('layers:\n  - name: a\n    pattern: "a/**"\n    forbidden_dependencies: [b]\n'
             '  - name: b\n    pattern: "b/**"\nscope: ["a/**"]\n')
    files = {"settings.gradle.kts": 'rootProject.name = "root"\ninclude("a", "b")\n',
             "a/build.gradle.kts": "plugins { java }\n", "b/build.gradle.kts": "plugins { java }\n",
             ".headrace/rules.yaml": rules,
             "a/src/main/java/com/y/A.java": "package com.y;\n\nimport com.y.B;\n\npublic class A {}\n",
             "b/src/main/java/com/y/B.java": "package com.y;\n\npublic class B {}\n"}
    guard = _guard(tmp_path, files)
    message = "dependency from the 'a' layer on the 'b' layer is forbidden (com.y.B)"
    assert _dependency(guard.check_file("a/src/main/java/com/y/A.java")) == [(3, message)]
    _write(tmp_path, {"b/settings.gradle.kts": 'rootProject.name = "b"\n'})
    assert _dependency(guard.check_file("a/src/main/java/com/y/A.java")) == []


# ---------- a project whose packages lie under a prefix of the standard library ----------

KOTLINX_RULES = """forbidden_packages: [kotlinx]
layers:
  - name: ui
    pattern: "src/main/kotlin/kotlinx/widgets/ui/**"
  - name: core
    pattern: "src/main/kotlin/kotlinx/widgets/core/**"
    forbidden_dependencies: [ui]
"""

KOTLINX_CORE = (
    "package kotlinx.widgets.core\n"
    "\n"
    "import kotlinx.widgets.ui.Panel\n"
    "import kotlinx.coroutines.Job\n"
    "\n"
    "class Widget(val panel: Panel?, val job: Job?)\n"
)

KOTLINX_LIBRARY = {
    "build.gradle.kts": "plugins {\n    kotlin(\"jvm\")\n}\n",
    ".headrace/rules.yaml": KOTLINX_RULES,
    "src/main/kotlin/kotlinx/widgets/ui/Panel.kt": "package kotlinx.widgets.ui\n\nclass Panel\n",
    "src/main/kotlin/kotlinx/widgets/core/Widget.kt": KOTLINX_CORE,
}


def test_the_layers_of_a_project_under_a_standard_prefix_are_checked(tmp_path):
    """The project's own kotlinx packages are layers like any other, and forbidden_packages: [kotlinx] reaches only
    the kotlinx packages outside the project"""
    guard = _guard(tmp_path, KOTLINX_LIBRARY, "kotlin")
    assert _dependency(guard.check_file("src/main/kotlin/kotlinx/widgets/core/Widget.kt")) == [
        (3, "dependency from the 'core' layer on the 'ui' layer is forbidden (kotlinx.widgets.ui.Panel)"),
        (4, "no file may import the package 'kotlinx' (imported as 'kotlinx.coroutines.Job')"),
    ]


def test_a_new_file_of_a_library_under_a_standard_prefix_imports_its_own_package(tmp_path):
    """A pre-write check of the first file of a new package: its imports of that package are the project's own, also
    under kotlinx"""
    guard = _guard(tmp_path, KOTLINX_LIBRARY, "kotlin")
    code = ("package kotlinx.widgets.fresh\n\nimport kotlinx.widgets.fresh.Sibling\nimport kotlinx.coroutines.Job\n"
            "\nclass Fresh\n")
    assert _dependency(guard.check_new_code("src/main/kotlin/kotlinx/widgets/fresh/Fresh.kt", code)) == [
        (4, "no file may import the package 'kotlinx' (imported as 'kotlinx.coroutines.Job')")]


def test_kotlin_imports_on_one_line_are_all_checked(tmp_path):
    """Kotlin allows two imports on one line, separated by a semicolon: both are dependencies"""
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES}
    guard = _guard(tmp_path, files, "kotlin")
    code = ("package com.x.domain; import com.x.web.UserController\n"
            "import kotlin.math.max; import java.sql.Connection\n")
    assert _dependency(guard.check_new_code(KOTLIN + "domain/Repo.kt", code)) == [
        (1, _forbidden("web", "com.x.web.UserController")),
        (2, "no file may import the package 'java.sql' (imported as 'java.sql.Connection')"),
    ]
