"""Linear time of the C++ project model and its resolution (design section 4, superlinear shapes, R34): the database
reader on thousands of entries, an entry with thousands of include flags, long Windows command lines and commands
shlex rejects; resolution with a root per directory and thousands of includes (the memoized roots step), one base
name in thousands of directories with thousands of distinct includes ending in it (the whole-component suffix
index), includes with a thousand ../ segments; pair_of over thousands of sources (the stem index); the cycle rule
over thousands of gated parts. Four times the input in at most eight times the time, the fastest of five runs, the
baseline counted as at least 100 milliseconds. A database of 16 MB and one byte is refused without reading it."""
import json
import time

from headrace import cpp_projects
from headrace.cpp_projects import CppProjectIndex, cpp_project_model, exclusive_include_pairs, read_compile_database
from _timing import fastest_and_result as _best


def _ratio(small: float, large: float, what: str) -> None:
    assert large < 8 * max(small, 0.1), f"{what}: {large:.3f}s for four times the input, {small:.3f}s"


def _linear(make, run, check, what: str, base: int) -> None:
    small_input, large_input = make(base), make(4 * base)
    small, found = _best(lambda: run(small_input))
    check(found, base)
    large, found = _best(lambda: run(large_input))
    check(found, 4 * base)
    _ratio(small, large, what)


# ---------- the database reader ----------

def test_thousands_of_entries_read_in_linear_time(tmp_path):
    def make(count):
        root = tmp_path / f"n{count}"
        root.mkdir()
        entries = [{"directory": str(root), "file": f"src/f{i}.cpp",
                    "command": f"c++ -DX=1 -Iinclude -Isrc/d{i % 50} -O2 -c src/f{i}.cpp"} for i in range(count)]
        (root / "compile_commands.json").write_text(json.dumps(entries), encoding="utf-8")
        return root

    def check(found, count):
        assert found["entries"] == count and len(found["roots"]) == 51 and len(found["files"]) == count

    _linear(make, lambda root: read_compile_database(root, "compile_commands.json"), check, "entries", 3000)


def test_an_entry_with_thousands_of_include_flags_reads_in_linear_time(tmp_path):
    """Mutant: deduplicate the roots with a list (quadratic in the flags)"""
    def make(count):
        root = tmp_path / f"n{count}"
        root.mkdir()
        flags = [f"-Iinc/d{i}" for i in range(count)]
        (root / "compile_commands.json").write_text(json.dumps(
            [{"directory": str(root), "file": "a.cpp", "arguments": ["c++", *flags, "-c", "a.cpp"]}] * 3),
            encoding="utf-8")
        return root

    def check(found, count):
        assert len(found["roots"]) == count

    _linear(make, lambda root: read_compile_database(root, "compile_commands.json"), check, "include flags", 4000)


def test_windows_command_lines_and_rejected_commands_split_in_linear_time():
    def make(count):
        return [r'cl.exe /nologo "/IC:\proj dir\include" /I src\x /c src\a' + str(i) + ".cpp" for i in range(count)] \
            + ['c++ "-Iunclosed -c a.cpp'] * count

    def run(commands):
        return [cpp_projects.split_command(command) for command in commands]

    def check(found, count):
        assert found[0][2] == r"/IC:\proj dir\include" and found[-1] == []

    _linear(make, run, check, "Windows command lines", 3000)


def test_a_long_command_line_splits_in_linear_time():
    def make(count):
        return "c++ " + " ".join(f"-Isrc\\d{i} -DNAME{i}=v{i}" for i in range(count)) + " -c a.cpp"

    def check(found, count):
        assert len(found) == 2 * count + 3

    _linear(make, cpp_projects.split_command, check, "one long command", 5000)


def test_a_database_above_the_cap_is_refused_without_reading_it(tmp_path):
    root = tmp_path / "big"
    root.mkdir()
    with open(root / "compile_commands.json", "wb") as handle:
        handle.write(b"[" + b" " * ((16 << 20) - 1) + b"]")
    started = time.perf_counter()
    found = read_compile_database(root, "compile_commands.json")
    assert found["too_large"] and found["entries"] == 0
    assert time.perf_counter() - started < 2


# ---------- resolution ----------

def _model(cmake_roots=()):
    return {"include_roots": ["include", "."], "cmake_roots": list(cmake_roots), "databases": {}, "files": {}}


def test_many_roots_with_thousands_of_includes_resolve_in_linear_time():
    """A CMakeLists.txt per directory, each importer including a header of its own directory's sibling and one common
    header (mutant: try every root for every include, quadratic)"""
    def make(count):
        paths = [f"mod{i}/h{i}.h" for i in range(count)] + [f"app{i}/main{i}.cpp" for i in range(count)]
        paths.append("mod0/common.h")
        includes = [(f"app{i}/main{i}.cpp", inc) for i in range(count)
                    for inc in (f"local:h{i}.h", "local:common.h", f"system:h{i}.h")]
        return _model(f"mod{i}" for i in range(count)), paths, includes

    def run(made):
        model, paths, includes = made
        index = CppProjectIndex(model, paths)
        return [index.targets(include, importer) for importer, include in includes]

    def check(found, count):
        assert found[0] == ["mod0/h0.h"] and found[1] == ["mod0/common.h"] and found[2] == []
        assert found[-3] == [f"mod{count - 1}/h{count - 1}.h"]

    _linear(make, run, check, "roots", 1000)


def test_one_base_name_in_thousands_of_directories_resolves_in_linear_time():
    """Thousands of distinct includes ending in common.h (mutant: the suffix match scans every file with that base
    name)"""
    def make(count):
        paths = [f"lib/d{i}/common.h" for i in range(count)] + ["src/main.cpp"]
        includes = [f"local:d{i}/common.h" for i in range(count)] + ["local:common.h"] * count
        return paths, includes

    def run(made):
        paths, includes = made
        index = CppProjectIndex(_model(), paths)
        return [index.targets(include, "src/main.cpp") for include in includes]

    def check(found, count):
        assert found[0] == ["lib/d0/common.h"] and found[count - 1] == [f"lib/d{count - 1}/common.h"]
        assert found[-1] == []

    _linear(make, run, check, "one base name", 3000)


def test_includes_with_a_thousand_parent_segments_resolve_in_linear_time():
    def make(count):
        return [f"local:{'../' * 1000}x{i}.h" for i in range(count)]

    def run(includes):
        index = CppProjectIndex(_model(), ["a/b/main.cpp", "x0.h"])
        return [index.targets(include, "a/b/main.cpp") for include in includes]

    def check(found, count):
        assert found == [[]] * count

    _linear(make, run, check, "parent segments", 500)


def test_pair_of_over_thousands_of_sources_takes_linear_time():
    """The stem index (mutant: scan every header for each source)"""
    def make(count):
        return [f"include/p/f{i}.h" for i in range(count)] + [f"src/f{i}.cc" for i in range(count)]

    def run(paths):
        index = CppProjectIndex(_model(), paths)
        return [index.pair_of(path) for path in paths]

    def check(found, count):
        assert found[0] == "src/f0.cc" and found[-1] == f"include/p/f{count - 1}.h"

    _linear(make, run, check, "pair_of", 2000)


def test_the_model_takes_linear_time_in_the_files(tmp_path):
    def make(count):
        root = tmp_path / f"m{count}"
        (root / "include").mkdir(parents=True)
        return root, [f"src/a{i % 40}/b{i % 7}/f{i}.cpp" for i in range(count)]

    def check(found, count):
        assert found["include_roots"] == ["include", "."]

    _linear(make, lambda made: cpp_project_model(*made), check, "the model", 5000)


# ---------- the cycle rule ----------

def test_the_gated_pairs_of_thousands_of_parts_take_linear_time():
    """spdlog's shape a thousand times over: each header includes its part under #ifdef H, each part its header
    back under #ifndef H"""
    def make(count):
        files, imports = [], {}
        for i in range(count):
            header, part = f"include/p/f{i}.h", f"include/p/f{i}-inl.h"
            files.append({"path": header, "include_kinds": [["local", 9, [[8, 0, "defined(H)"]]]]})
            files.append({"path": part, "include_kinds": [["system", 3, [[2, 0, "!defined(H)"]]]]})
            imports[header], imports[part] = [f"local:f{i}-inl.h"], [f"system:p/f{i}.h"]
        return {"files": files, "imports": imports}

    def run(project_map):
        index = CppProjectIndex(_model(), project_map["files"], project_map["imports"])
        return exclusive_include_pairs(project_map, lambda importer, include: index.targets(include, importer))

    def check(found, count):
        assert len(found) == 2 * count

    _linear(make, run, check, "gated pairs", 2000)
