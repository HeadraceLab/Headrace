"""Java and Kotlin dependencies.

Layer dependencies: an import is resolved through the project's package index (see test_jvm_packages.py) to the files
that declare what it names, and its layer is the layer of the first of those files (in path order) that belongs to a
layer; the violation reads as for the other languages. forbidden_packages entries match JVM imports by package prefix
on "." segments, only for imports that lie outside the project's packages (the standard library included); imports
of the project's own packages are governed by forbidden_dependencies instead. The single-file paths resolve against
the project's package index too, and take the file's own package from its content."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checker import DependencyChecker
from headrace.sync import JvmPackageIndex, ResolutionContext

JAVA = "src/main/java/com/x/"
KOTLIN = "src/main/kotlin/com/x/"

LAYER_RULES = """layers:
  - name: web
    pattern: "src/main/*/com/x/web/**"
  - name: service
    pattern: "src/main/*/com/x/service/**"
  - name: domain
    pattern: "src/main/*/com/x/domain/**"
    forbidden_dependencies: [web, service]
"""

DOMAIN_JAVA = (
    "package com.x.domain;\n"
    "\n"
    "import java.util.List;\n"
    "import com.x.service.UserService;\n"
    "import com.x.web.UserController;\n"
    "import com.x.domain.Account;\n"
    "\n"
    "public class User {}\n"
)

DOMAIN_KOTLIN = (
    "package com.x.domain\n"
    "\n"
    "import kotlinx.coroutines.flow.Flow\n"
    "import com.x.service.normalize\n"
    "import com.x.web.UserController as Controller\n"
    "\n"
    "class Order\n"
)

LAYERED = {
    "pom.xml": "<project/>\n",
    ".headrace/rules.yaml": LAYER_RULES,
    JAVA + "web/UserController.java": ("package com.x.web;\n\npublic class UserController {\n"
                                       "    public static class Form {}\n}\n"),
    JAVA + "service/UserService.java": ("package com.x.service;\n\npublic class UserService {\n"
                                        "    public static UserService create() { return null; }\n}\n"),
    KOTLIN + "service/Normalize.kt": "package com.x.service\n\nfun normalize(text: String) = text.trim()\n",
    JAVA + "domain/Account.java": "package com.x.domain;\n\npublic class Account {}\n",
    JAVA + "domain/User.java": DOMAIN_JAVA,
    KOTLIN + "domain/Order.kt": DOMAIN_KOTLIN,
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files, language="java") -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language=language)


def _dependency(result):
    return [(v.line, v.message) for v in result.violations if v.type == "dependency"]


def _forbidden(layer: str, imported: str) -> str:
    return f"dependency from the 'domain' layer on the '{layer}' layer is forbidden ({imported})"


# ---------- Layer dependencies ----------

def test_java_file_importing_forbidden_layers_is_reported(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_file(JAVA + "domain/User.java")) == [
        (4, _forbidden("service", "com.x.service.UserService")),
        (5, _forbidden("web", "com.x.web.UserController")),
    ]


@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_kotlin_file_importing_a_top_level_function_and_a_java_type_is_reported(tmp_path, language):
    guard = _guard(tmp_path, LAYERED, language)
    assert _dependency(guard.check_file(KOTLIN + "domain/Order.kt")) == [
        (4, _forbidden("service", "com.x.service.normalize")),
        (5, _forbidden("web", "com.x.web.UserController")),
    ]


def test_static_wildcard_and_nested_imports_are_classified(tmp_path):
    code = ("package com.x.domain;\n\nimport static com.x.service.UserService.create;\nimport com.x.web.*;\n"
            "import com.x.web.UserController.Form;\n")
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_new_code(JAVA + "domain/Other.java", code)) == [
        (3, _forbidden("service", "com.x.service.UserService.create")),
        (4, _forbidden("web", "com.x.web.*")),
        (5, _forbidden("web", "com.x.web.UserController.Form")),
    ]


def test_a_java_file_importing_a_kotlin_top_level_function_through_its_facade(tmp_path):
    code = "package com.x.domain;\n\nimport static com.x.service.NormalizeKt.normalize;\n"
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_new_code(JAVA + "domain/Other.java", code)) == [
        (3, _forbidden("service", "com.x.service.NormalizeKt.normalize"))]


def test_imports_of_allowed_layers_external_packages_and_unknown_names_are_not_reported(tmp_path):
    code = ("package com.x.domain;\n\nimport java.util.List;\nimport org.springframework.stereotype.Service;\n"
            "import com.x.domain.Account;\nimport com.x.service.Missing;\nimport com.x.web.Missing.Inner;\n"
            "import com.x.unknown.Thing;\n")
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_new_code(JAVA + "domain/Other.java", code)) == []


def test_same_package_references_without_an_import_are_not_dependencies(tmp_path):
    files = {**LAYERED, JAVA + "web/Page.java": "package com.x.web;\n\npublic class Page { UserController c; }\n"}
    guard = _guard(tmp_path, files)
    assert guard._checker.file_import_edges(guard.project_map) == [
        (JAVA + "domain/User.java", JAVA + "service/UserService.java"),
        (JAVA + "domain/User.java", JAVA + "web/UserController.java"),
        (JAVA + "domain/User.java", JAVA + "domain/Account.java"),
        (KOTLIN + "domain/Order.kt", KOTLIN + "service/Normalize.kt"),
        (KOTLIN + "domain/Order.kt", JAVA + "web/UserController.java"),
    ]


def test_without_scan_results_the_project_files_are_read(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard._checker.check_new_code(JAVA + "domain/Other.java", DOMAIN_JAVA, {})) == [
        (4, _forbidden("service", "com.x.service.UserService")),
        (5, _forbidden("web", "com.x.web.UserController")),
    ]
    assert _dependency(guard._checker.check_new_code(KOTLIN + "domain/Other.kt", DOMAIN_KOTLIN, {})) == [
        (4, _forbidden("service", "com.x.service.normalize")),
        (5, _forbidden("web", "com.x.web.UserController")),
    ]


def test_dependency_checker_on_its_own_takes_a_resolution_context():
    layers = [{"name": "web", "pattern": "web/**"}, {"name": "domain", "pattern": "domain/**",
                                                     "forbidden_dependencies": ["web"]}]
    entries = [{"path": "web/C.java", "language": "java", "package": "com.x.web", "top_level_types": ["C"]}]
    code = "package com.x.domain;\n\nimport com.x.web.C;\n"
    message = "dependency from the 'domain' layer on the 'web' layer is forbidden (com.x.web.C)"
    context = ResolutionContext(jvm_packages=JvmPackageIndex(entries))
    for resolution in (context, lambda: context):
        checker = DependencyChecker(layers, "java", resolution=resolution)
        assert [(v.line, v.message) for v in checker.check("domain/D.java", code, {})] == [(3, message)]
    assert DependencyChecker(layers, "java").check("domain/D.java", code, {}) == []
    # A Kotlin file is read as Kotlin by the checker of a Java project too
    kotlin = "package com.x.domain\n\nimport com.x.web.C as Controller\n"
    assert [(v.line, v.message) for v in DependencyChecker(layers, "java", resolution=context).check(
        "domain/D.kt", kotlin, {})] == [(3, message)]
    # Scan results with files take precedence over the context given
    assert DependencyChecker(layers, "java", resolution=context).check(
        "domain/D.java", code, {"files": [{"path": "domain/D.java", "package": "com.x.domain"}]}) == []


@pytest.mark.parametrize("language, rel, code", [
    ("java", "domain/D.java", "package com.x.domain;\n\nimport com.x.web.C;\n"),
    ("kotlin", "domain/D.kt", "package com.x.domain\n\nimport com.x.web.C\n"),
])
def test_project_files_without_a_resolution_keep_the_index_of_the_scan_results(language, rel, code):
    """docs/API.md: project_files resolves imports against more files; for Java and Kotlin, without a resolution the
    package index stays the one of project_map"""
    layers = [{"name": "web", "pattern": "web/**"}, {"name": "domain", "pattern": "domain/**",
                                                     "forbidden_dependencies": ["web"]}]
    project_map = {"files": [{"path": "web/C.java", "language": "java", "package": "com.x.web",
                              "top_level_types": ["C"]}]}
    checker = DependencyChecker(layers, language, forbidden_packages=["com.x"])
    checker.project_files = lambda: ["web/C.java", "web/Other.java"]
    # The layer violation is reported, and the project's own import is not taken for an external package
    assert [(v.line, v.message) for v in checker.check(rel, code, project_map)] == [
        (3, "dependency from the 'domain' layer on the 'web' layer is forbidden (com.x.web.C)")]


FIRST_IN_A_LAYER = """layers:
  - name: service
    pattern: "src/main/*/com/x/service/**"
  - name: domain
    pattern: "src/main/*/com/x/domain/**"
    forbidden_dependencies: [service]
"""


def test_the_first_target_file_that_belongs_to_a_layer_decides(tmp_path):
    """normalize is declared in a file in no layer (sorting first) and in a file of the service layer"""
    files = {"pom.xml": "", ".headrace/rules.yaml": FIRST_IN_A_LAYER,
             "src/main/kotlin/aaa/Normalize.kt": "package com.x.service\n\nfun normalize(a: Int) = a\n",
             KOTLIN + "service/Normalize.kt": "package com.x.service\n\nfun normalize(text: String) = text\n",
             KOTLIN + "domain/Order.kt": DOMAIN_KOTLIN}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file(KOTLIN + "domain/Order.kt")) == [
        (4, _forbidden("service", "com.x.service.normalize"))]
    assert guard.dep_checker.layer_of_import(KOTLIN + "domain/Order.kt", "com.x.service.normalize",
                                             guard.project_map) == "service"


def test_layer_of_import_and_layer_cycles_for_jvm(tmp_path):
    files = {**LAYERED, JAVA + "service/UserService.java": ("package com.x.service;\n\nimport com.x.domain.User;\n\n"
                                                          "public class UserService {}\n")}
    guard = _guard(tmp_path, files)
    checker = guard.dep_checker
    importer = JAVA + "domain/User.java"
    assert checker.layer_of_import(importer, "com.x.service.UserService", guard.project_map) == "service"
    assert checker.layer_of_import(importer, "com.x.web.*", guard.project_map) == "web"
    assert checker.layer_of_import(importer, "java.util.List", guard.project_map) == "unknown"
    assert checker.layer_of_import("", "com.x.service.UserService", guard.project_map) == "service"
    assert ("service", "domain") in checker.layer_edges(guard.project_map)
    assert ["domain", "service"] in guard.get_dependency_report()["layer_cycles"]


def test_check_dependency_tool_accepts_a_dotted_jvm_target(tmp_path):
    from headrace.tools import get_all_tools
    guard = _guard(tmp_path, LAYERED)
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    source = JAVA + "domain/User.java"
    for target, layer, forbidden in (("com.x.service.UserService", "service", True),
                                     ("com.x.service.normalize", "service", True),
                                     ("com.x.web.*", "web", True),
                                     ("com.x.domain.Account", "domain", False),
                                     ("org.hibernate.Session", "unknown", False),
                                     (JAVA + "web/UserController.java", "web", True)):
        result = tool.execute_tool(guard, {"source": source, "target": target})
        assert (result["target"], result["target_layer"], result["is_forbidden"]) == (target, layer, forbidden)


def test_check_dependency_tool_builds_no_package_index_of_its_own(tmp_path, monkeypatch):
    """The tool reads Go modules only for a .go source; for a Java or Kotlin source it builds no resolution context
    (the dependency checker keeps its own cached one)"""
    from headrace import sync
    from headrace.tools import get_all_tools
    guard = _guard(tmp_path, LAYERED)
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    source = JAVA + "domain/User.java"
    tool.execute_tool(guard, {"source": source, "target": "com.x.web.UserController"})
    built = []
    original = sync.JvmPackageIndex.__init__
    monkeypatch.setattr(sync.JvmPackageIndex, "__init__",
                        lambda self, entries=(): built.append(1) or original(self, entries))
    for target in ("com.x.service.UserService", JAVA + "web/UserController.java"):
        assert tool.execute_tool(guard, {"source": source, "target": target})["is_forbidden"] is True
    assert built == []


# Main classes named like tests (JavaPoet TypeSpec, KotlinPoet FunSpec) and a package named test below src/main are
# main code: imports of them are layer dependencies
NAMED_LIKE_TESTS = {
    **LAYERED,
    JAVA + "web/TypeSpec.java": "package com.x.web;\n\npublic class TypeSpec {}\n",
    KOTLIN + "web/test/Fixtures.kt": "package com.x.web.test\n\nclass FunSpec\n",
    JAVA + "domain/Gen.java": ("package com.x.domain;\n\nimport com.x.web.TypeSpec;\nimport com.x.web.test.FunSpec;\n"
                               "\npublic class Gen {}\n"),
}


def test_imports_of_main_classes_named_like_tests_are_layer_dependencies(tmp_path):
    guard = _guard(tmp_path, NAMED_LIKE_TESTS)
    assert _dependency(guard.check_file(JAVA + "domain/Gen.java")) == [
        (3, _forbidden("web", "com.x.web.TypeSpec")),
        (4, _forbidden("web", "com.x.web.test.FunSpec")),
    ]


# ---------- skipped_checks ----------

def _layer_notes(result):
    return [note for note in result.skipped_checks if note.startswith("layer dependencies")]


@pytest.mark.parametrize("rel", [JAVA + "domain/User.java", KOTLIN + "domain/Order.kt"])
def test_jvm_file_in_a_layer_has_no_layer_note(tmp_path, rel):
    guard = _guard(tmp_path, LAYERED)
    assert _layer_notes(guard.check_file(rel)) == []


def test_jvm_file_without_layers_has_the_no_layers_note(tmp_path):
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": "naming: {}\n"})
    assert _layer_notes(guard.check_file(JAVA + "domain/User.java")) == ["layer dependencies (no layers configured)"]


def test_jvm_file_in_no_layer_has_the_no_match_note(tmp_path):
    guard = _guard(tmp_path, {**LAYERED, "src/main/java/tools/Gen.java": "package tools;\n"})
    assert _layer_notes(guard.check_file("src/main/java/tools/Gen.java")) == [
        "layer dependencies (the file matches no layer)"]


def test_the_layer_check_supports_java_and_kotlin():
    assert DependencyChecker.supports("java") and DependencyChecker.supports("kotlin")
