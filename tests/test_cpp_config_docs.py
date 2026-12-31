"""CONFIG.md describes the C++ support the way the code behaves (design 2.13, the "CONFIG.md" bullet; decisions
Addenda 3-6; the follow-up pass F1).

- Section 1: the C++ layer names and the naming inference of `headrace init`, and the `rules check` warning about a
  member of a `|` style value that is no style name.
- Section 2: include resolution (the includer's directory, the include roots and their order, the CMake roots for
  quoted includes alone, the per-file database roots followed by the conventional roots, the database search and its
  16 MB cap, the suffix match, standard header names, vendored files, main code never reaching test code), the
  layer message, `forbidden_packages` (first `/` component or bare header name, compared exactly, shown as written),
  the project's own includes, and the disk index.
- Section 3: the `classes`, `functions`, `constants`, `macros` and `namespaces` fields for C++, the `|` form and its
  rendering, the C++ defaults, the `init` inference (80 %, an explicit style wins), the exemptions, NOLINT and
  `naming.ignore`.
- Section 4: `max_file_lines` and the C++ function length rules (test heads as `Suite.Name`, unread functions).
- Section 5: duplicates by qualified name and parameter count, linkage, `#if` exclusivity (the De Morgan rule and
  F1's any-frame rule, include guards), entry points and the untested directories, alias keys, the cost sentence.
- Section 6: the C++ test names, test directories and the content rule, the pair rule, parts lending bodies,
  needs-no-test, the suggested name, the observed rates.
- Sections 10 and 11: the C++ build files of the index; the five kinds of dangerous calls, the built-text rule, the
  own-definition rule, `GetProcAddress`/`dlsym`, literal formats, vendored files, custom patterns and `languages`.

Each statement is pinned literally and run against the code it describes. The statements marked [F1] describe
the behavior after the follow-up pass F1, merged on the integration branch.

Sections 3, 4 to 6 and 11 are pinned in the parts split out of this file, tests/test_cpp_config_docs_naming.py,
tests/test_cpp_config_docs_checks.py and tests/test_cpp_config_docs_patterns.py; their shared header is
tests/_cpp_config_docs.py.
"""
import pytest

import headrace.cpp_projects
from headrace import Headrace
from headrace.config import ConfigManager
from headrace.cpp_projects import (CONVENTIONAL_ROOTS, CPP_STANDARD_HEADERS, cpp_manifest_signature, cpp_project_model,
                                 database_candidates)
from headrace.source_walk import CPP_BUILD_FILES, CPP_VENDORED_DIRS
from _cpp_config_docs import CONFIG, NO_TESTS, _config_section, _cpp_project, _index, _messages, _write


def _line(text, start):
    """The line (a list item, a table row or a paragraph) that starts with the given text"""
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def _resolution():
    return _line(_config_section(2), "   - C++ `#include` lines name a file")


# ---------- section 1: init and rules check ----------

def test_init_paragraph_gives_the_cpp_layer_names(tmp_path):
    paragraph = _line(_config_section(1), "The inferred `layers` come from directory names")
    assert ("In a C++ project, `gui` and `app` make the layer `presentation` as well, and `core` and `engine` the "
            "layer `services`, and a layer directory below `include/<project>/` gives the pattern "
            "`include/**/<directory>/**` to a layer also found outside `include` (the directory directly below "
            "`include` is the project's own and makes no layer), so the headers in `include/mylib/views/` join the "
            "layer of `src/views/`; for a C++ project, the written "
            "`naming` also takes the styles the project's own code uses (section 3).") in paragraph
    root = _write(tmp_path / "cpp", {"CMakeLists.txt": "", "src/views/a.cc": "", "include/mylib/views/a.h": "",
                                     "gui/w.cc": "", "engine/e.cc": "", "core/c.cc": "",
                                     "include/mylib/models/m.h": "", "include/app/x.h": ""})
    layers = {layer["name"]: layer["pattern"] for layer in ConfigManager(root, language="cpp").infer_layers(gitignore=None)}
    assert layers == {"presentation": "gui/**, include/**/views/**, src/views/**", "services": "core/**, engine/**"}
    # The names are read for C++ projects alone
    root = _write(tmp_path / "py", {"pyproject.toml": "", "gui/a.py": "", "core/b.py": ""})
    assert ConfigManager(root, language="python").infer_layers(gitignore=None) == []


def test_rules_check_warns_about_a_member_that_is_no_style(tmp_path):
    from headrace.cli_commands import _lint_naming_styles
    warning = _line(_config_section(1), "- `warning`:")
    assert ("(the keys of sections 3 to 6, 11, 12, and 16, `naming.macros` and `naming.namespaces` among them)"
            in warning)
    assert ("; a member of a `naming` style value that is no style name, beside one that is (`naming.functions: "
            "camelCase|snakecase`), reported as `naming.<key>: '<member>' is not a known style and constrains nothing "
            "(known styles: ...)` (a value with no style name the check knows at all is a refusal, section 3).") in warning  # AZL-21 (brief cfg of 2026-11-23, item 8)
    found = []
    _lint_naming_styles({"naming": {"functions": "camelCase|snakecase", "macros": "UPPER_SNAKE_CASE",
                                    "namespaces": "snake_case|kPascalCase"}}, lambda level, text: found.append(
        (level, text)))
    assert len(found) == 1 and found[0][0] == "warning"
    assert found[0][1].startswith("naming.functions: 'snakecase' is not a known style and constrains nothing "
                                  "(known styles: ")
    found = []
    _lint_naming_styles({"naming": {"functions": "|"}}, lambda level, text: found.append((level, text)))
    assert found == []  # the loader's error since AZL-21
    from headrace.config import NAMING_STYLE_KEYS
    assert {"macros", "namespaces"} <= set(NAMING_STYLE_KEYS)


# ---------- section 2: resolution ----------

def test_the_resolution_bullet_states_the_order_and_the_roots():
    bullet = _resolution()
    for phrase in ("A quoted include is looked up in the includer's directory first (`./` and `../` follow the path, "
                   "never above the project root), then under each include root in order, and an angle include "
                   "under the include roots; the first candidate that is a scanned file wins",
                   "The include roots are, in order, the include directories of the compilation database (its `-I`, "
                   "`-isystem`, `-iquote`, and `/I` flags that lie inside the project root, in flag order), then "
                   "those of `include`, `src`, `source`, and `lib` that exist, then the project root; a quoted "
                   "include then tries the CMake roots, the other directories that hold a `CMakeLists.txt` on the way "
                   "from a scanned C++ file up to the project root, which serve quoted includes alone.",
                   "When no root holds the file, a quoted include, and an angle include whose path holds a `/`, "
                   "resolves by its suffix: to the one scanned file whose path ends in the include's path on whole "
                   "path components (`app/widget.h` matches `include/app/widget.h`, never `myapp/widget.h`), while "
                   "several such files give none.",
                   "An angle include of a standard header name (`<vector>`, `<cstdio>`, `<time.h>`) is always "
                   "external, whatever files the project holds",
                   "so an include of a test header from main code points to no file and keeps the path it is written "
                   "with, as every include that resolves to no file does."):
        assert phrase in bullet, phrase
    assert CONVENTIONAL_ROOTS == ("include", "src", "source", "lib", ".")
    # The includer's directory first, then the roots in order
    index = _index(["src/app/widget.h", "include/widget.h", "src/widget.h", "src/app/main.cpp", "tools/gen.h",
                    "lib/x/app/w2.h", "lib/x/myapp/w3.h"])
    assert index.targets("local:widget.h", "src/app/main.cpp") == ["src/app/widget.h"]
    assert index.targets("local:widget.h", "other/main.cpp") == ["include/widget.h"]
    assert index.targets("system:widget.h", "src/app/main.cpp") == ["include/widget.h"]
    # The CMake roots serve quoted includes alone
    assert index.targets("local:gen.h", "a.cpp") == ["tools/gen.h"]
    assert index.targets("system:gen.h", "a.cpp") == []
    # The suffix match: whole components, a quoted include and an angle include with a /
    assert index.targets("local:app/w2.h", "a.cpp") == ["lib/x/app/w2.h"]
    assert index.targets("system:app/w2.h", "a.cpp") == ["lib/x/app/w2.h"]
    assert index.targets("system:w2.h", "a.cpp") == []
    assert index.targets("local:p/w3.h", "a.cpp") == []
    # Standard header names stay external
    assert "time.h" in CPP_STANDARD_HEADERS and "cstdio" in CPP_STANDARD_HEADERS and "vector" in CPP_STANDARD_HEADERS
    index = _index(["time/time.h", "a.cpp"], {"include_roots": ["."], "cmake_roots": ["time"], "databases": {},
                                               "files": {}})
    assert index.targets("system:time.h", "a.cpp") == [] and index.is_external("system:time.h", "a.cpp")
    assert index.targets("system:time/time.h", "a.cpp") == ["time/time.h"]


def test_the_roots_come_from_the_project_on_disk(tmp_path):
    root = _write(tmp_path, {"CMakeLists.txt": "", "include/a.h": "", "lib/b.h": "", "src/c.cpp": "",
                             "tools/gen/CMakeLists.txt": "", "tools/gen/g.cpp": "", "docs/CMakeLists.txt": ""})
    model = cpp_project_model(root, ["include/a.h", "lib/b.h", "src/c.cpp", "tools/gen/g.cpp"])
    assert model["include_roots"] == ["include", "src", "lib", "."]
    # The other CMakeLists.txt directories on the way from a C++ file up to the root (docs holds no C++ file)
    assert model["cmake_roots"] == ["tools/gen"]


def test_the_database_search_and_its_cap(tmp_path):
    bullet = _resolution()
    assert ("The compilation database is the first `compile_commands.json` found at the project root, in `build/`, "
            "in `out/build/`, in each directory directly below the project root (in name order), and then in each "
            "directory below `build/` and below `out/build/` (in name order); the first one found is read and the "
            "others are not, and a database larger than 16 MB is not read (a warning is logged once). CMake, Meson, "
            "Bazel, and MSBuild files are not evaluated.") in bullet
    _write(tmp_path, {"build/x/f": "", "out/build/y/f": "", "b/f": "", "a/f": ""})
    candidates = database_candidates(tmp_path)
    assert candidates[:3] == ["compile_commands.json", "build/compile_commands.json",
                              "out/build/compile_commands.json"]
    assert candidates.index("a/compile_commands.json") < candidates.index("b/compile_commands.json") \
        < candidates.index("build/x/compile_commands.json") < candidates.index("out/build/y/compile_commands.json")
    assert headrace.cpp_projects._MAX_DATABASE_BYTES == 16 << 20
    # The first found is read: a/ before b/, and its -I flags lead the roots
    _write(tmp_path, {"inc_a/x.h": "", "inc_b/y.h": "", "src/m.cpp": "",
                      "a/compile_commands.json": '[{"directory": "..", "file": "src/m.cpp", "command": '
                                                 '"c++ -Iinc_a -c src/m.cpp"}]',
                      "b/compile_commands.json": '[{"directory": "..", "file": "src/m.cpp", "command": '
                                                 '"c++ -Iinc_b -c src/m.cpp"}]'})
    model = cpp_project_model(tmp_path, ["src/m.cpp", "inc_a/x.h", "inc_b/y.h"])
    assert list(model["databases"]) == ["a/compile_commands.json"]
    assert model["include_roots"][0] == "inc_a" and "inc_b" not in model["include_roots"]


def test_the_per_file_roots_are_stated():
    assert ("A file that the database gives include directories of its own looks up its includes under those first, "
            "followed by the conventional roots (`include`, `src`, `source`, `lib`, and the project root, those that "
            "exist) and, for a quoted include, the CMake roots.") in _resolution()


def test_the_conventional_roots_follow_a_files_own_database_roots():
    """Addendum 6 item 6 [F1]: the conventional roots follow a file's own database roots"""
    model = {"include_roots": ["include", "src", "."], "cmake_roots": ["tools"], "databases": {},
             "files": {"src/a.cpp": ["gen"]}}
    index = _index(["gen/x.h", "include/y.h", "src/a.cpp"], model)
    assert index.roots("src/a.cpp", "system") == ["gen", "include", "src", "."]
    assert index.targets("system:y.h", "src/a.cpp") == ["include/y.h"]


def test_vendored_files_and_main_code_including_test_code(tmp_path):
    bullet = _resolution()
    assert ("A vendored file, one below `third_party`, `third-party`, `thirdparty`, `external`, `extern`, `deps`, "
            "`vendor`, or `subprojects` at the project root, or an amalgamation (below `single_include` at the "
            "project root, or named `*_amalgamated.*`, `*-all.cc`, `*-all.cpp`, `*-all.h`, or `*-all.hpp`), is "
            "scanned and an include of it points to it, with its layer, but it is no code of the project's own") \
        in bullet
    assert CPP_VENDORED_DIRS == ("third_party", "third-party", "thirdparty", "external", "extern", "deps", "vendor",
                                 "subprojects")
    index = _index(["third_party/lib/x.h", "single_include/j.hpp", "src/a.cpp", "tests/helper.h",
                    "tests/a_test.cpp", "src/fmt-all.h"])
    assert index.targets("local:third_party/lib/x.h", "src/a.cpp") == ["third_party/lib/x.h"]
    assert index.is_external("local:third_party/lib/x.h", "src/a.cpp")
    assert index.is_external("local:single_include/j.hpp", "src/a.cpp")
    assert index.is_external("local:fmt-all.h", "src/a.cpp")
    # Main code never reaches test code; test code does
    assert index.targets("local:tests/helper.h", "src/a.cpp") == []
    assert index.targets("local:helper.h", "tests/a_test.cpp") == ["tests/helper.h"]


def test_the_cpp_dependency_message_is_real(tmp_path):
    block = _config_section(2)
    assert ("For C++ files, it is the include as written, with its quotes or angle brackets "
            "(`\"repositories/user_repository.h\"`, `<QtWidgets/QWidget>`).") in block
    assert ("dependency from the 'views' layer on the 'repositories' layer is forbidden "
            "(\"repositories/user_repository.h\")") in block
    assert ("The ninth comes from a C++ file of the `views` layer whose `#include \"repositories/user_repository.h\"` "
            "resolves to a file of the `repositories` layer.") in block
    assert ("In C++, an include that resolves to no scanned file (a standard header name such as `<vector>`, or a "
            "header of a library outside the project) belongs to no layer.") in block
    rules = ("layers:\n  - name: views\n    pattern: \"src/views/**\"\n    forbidden_dependencies: [repositories]\n"
             "  - name: repositories\n    pattern: \"src/repositories/**\"\n" + NO_TESTS)
    root = _cpp_project(tmp_path, {"src/repositories/user_repository.h": "struct UserRepository {};\n",
                                   "src/views/home.cpp": ('#include "repositories/user_repository.h"\n'
                                                          "#include <vector>\n")}, rules)
    assert _messages(Headrace(str(root)), "src/views/home.cpp", "dependency") == [
        (1, "dependency from the 'views' layer on the 'repositories' layer is forbidden "
            "(\"repositories/user_repository.h\")")]


def test_forbidden_packages_cover_cpp(tmp_path):
    block = _config_section(2)
    bullet = _line(block, "- C++: the entry is the first `/` component")
    for phrase in ("or, for a path without `/`, the header's name without its extension, compared exactly and "
                   "case-sensitively",
                   "`boost` matches `#include <boost/asio.hpp>`, `QtCore` matches `#include <QtCore/QObject>` and "
                   "leaves `#include <QtWidgets/QWidget>` to the entry `QtWidgets`",
                   "`windows` matches `#include <windows.h>`, `cstdio` matches `#include <cstdio>`, and `sqlite3` "
                   "matches `#include \"sqlite3.h\"`",
                   "the message shows the include as written, with its quotes or angle brackets "
                   "(`imported as '<boost/asio.hpp>'`, `imported as '\"sqlite3.h\"'`)",
                   "so a missing generated `config.h` is matched by the entry `config`",
                   "and an include of a vendored file (`third_party` matches `#include \"third_party/lib/x.h\"`) are "
                   "external."):
        assert phrase in bullet, phrase
    assert "layer 'views' must not import the package 'QtWidgets' (imported as '<QtWidgets/QWidget>')" in block
    assert "no file may import the package 'boost' (imported as '<boost/asio.hpp>')" in block
    assert ("The eleventh and the twelfth come from a C++ file, whose `#include <QtWidgets/QWidget>` the `views` "
            "layer forbids and whose `#include <boost/asio.hpp>` the top-level `boost` entry forbids.") in block
    rules = ("forbidden_packages: [boost, windows, config, sqlite3, cstdio, third_party, own]\nlayers:\n"
             "  - name: views\n    pattern: \"src/views/**\"\n    forbidden_packages: [QtWidgets, QtCore]\n" + NO_TESTS)
    root = _cpp_project(tmp_path, {
        "third_party/lib/x.h": "int x();\n", "own/a.h": "int a();\n",
        "src/views/home.cpp": ('#include <QtWidgets/QWidget>\n#include <boost/asio.hpp>\n#include <windows.h>\n'
                               '#include "config.h"\n#include "sqlite3.h"\n#include <cstdio>\n'
                               '#include "third_party/lib/x.h"\n#include "own/a.h"\n#include <QtCoreX/a.h>\n'
                               '#include <Boost/x.hpp>\n')}, rules)
    assert _messages(Headrace(str(root)), "src/views/home.cpp", "dependency") == [
        (1, "layer 'views' must not import the package 'QtWidgets' (imported as '<QtWidgets/QWidget>')"),
        (2, "no file may import the package 'boost' (imported as '<boost/asio.hpp>')"),
        (3, "no file may import the package 'windows' (imported as '<windows.h>')"),
        (4, "no file may import the package 'config' (imported as '\"config.h\"')"),
        (5, "no file may import the package 'sqlite3' (imported as '\"sqlite3.h\"')"),
        (6, "no file may import the package 'cstdio' (imported as '<cstdio>')"),
        (7, "no file may import the package 'third_party' (imported as '\"third_party/lib/x.h\"')")]
    from headrace.config import _valid_package_name
    assert _valid_package_name("windows") and _valid_package_name("boost")


def test_the_own_code_paragraph_and_the_disk_index_cover_cpp(tmp_path):
    own = _line(_config_section(2), "The check covers imports that resolve outside the project")
    assert ("In C++, an include counts as the project's own when it resolves to a scanned file that is not vendored, "
            "and every other include, the standard header names, the headers of libraries outside the project, an "
            "include that resolves to no file, and an include of a vendored file included, is checked.") in own
    assert ("For C++, `Headrace` reads the project's C++ files, its compilation database, and its `CMakeLists.txt` "
            "files from disk when the project's files are unknown, so an include is the project's own by the rules "
            "above without a scan.") in own
    from headrace.checkers.dependency import DISK_INDEX_FAMILIES
    assert "cpp" in DISK_INDEX_FAMILIES
    root = _cpp_project(tmp_path, {".headrace/rules.yaml": "forbidden_packages: [app, gtest]\n" + NO_TESTS,
                                   "include/app/a.h": "int a();\n", "src/b.cpp": "int b();\n"})
    guard = Headrace(str(root))
    found = guard.check_new_code("src/new.cpp", '#include <app/a.h>\n#include <gtest/gtest.h>\n').violations
    assert [v.message for v in found if v.type == "dependency"] == [
        "no file may import the package 'gtest' (imported as '<gtest/gtest.h>')"]


# ---------- section 10: the build files ----------

def test_the_build_files_of_the_cpp_index(tmp_path):
    scope = _config_section(10)
    assert ("For C++, these build files are every `compile_commands.json` at a place where section 2 looks for the "
            "compilation database, the build files at the project root (`CMakeLists.txt`, `meson.build`, "
            "`vcpkg.json`, `conanfile.txt`, `conanfile.py`, `compile_commands.json`, `*.vcxproj`, `*.sln`, `*.slnx`, "
            "`Makefile`, `GNUmakefile`, `BUILD`, `BUILD.bazel`, `WORKSPACE`, and `MODULE.bazel`), and the "
            "`CMakeLists.txt` of each directory on the way from a C++ file up to the project root.") in scope
    assert CPP_BUILD_FILES == ("CMakeLists.txt", "meson.build", "vcpkg.json", "conanfile.txt", "conanfile.py",
                               "compile_commands.json", "*.vcxproj", "*.sln", "*.slnx", "Makefile", "GNUmakefile",
                               "BUILD", "BUILD.bazel", "WORKSPACE", "MODULE.bazel")
    _write(tmp_path, {"CMakeLists.txt": "", "Makefile": "", "app.sln": "", "src/x/CMakeLists.txt": "",
                      "src/x/a.cpp": "", "build/b/compile_commands.json": "[]", "docs/CMakeLists.txt": ""})
    names = [item[0] for item in cpp_manifest_signature(tmp_path, ["src/x/a.cpp"])]
    assert names == ["CMakeLists.txt", "Makefile", "app.sln", "build/b/compile_commands.json", "src/x/CMakeLists.txt"]


# ---------- wrong variants ----------

@pytest.mark.parametrize("wrong", [
    "`patterns.ignore`", "forbidden_patterns.ignore", "C++ files are not checked", "the first component of a quoted",
    "`QtCore` matches `#include <QtWidgets", "a key inside `naming` that is not read, such as `macros`",
    "`naming.style`", "functions: camelCase or snake_case"])
def test_wrong_variants_are_absent(wrong):
    """forbidden_patterns.ignore_names (follow-up item 24) is a real key; no other forbidden_patterns.ignore is"""
    assert wrong not in CONFIG.replace("forbidden_patterns.ignore_names", "")
