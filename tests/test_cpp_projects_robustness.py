"""Linear time of the C++ project model after the round-1 robustness review (Addendum 9, R2): one long POSIX
command token, a deep -I path, includes resolved through many roots (plain, missing and written with ./), per-file
database roots beside many CMake-directory roots, and the cycle rule over many includes of one gated pair. Four times
the input in at most eight times the time, the fastest of five runs, the baseline counted as at least 100
milliseconds."""
import json

from headrace import cpp_projects
from headrace.cpp_projects import CppProjectIndex, exclusive_include_pairs, read_compile_database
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


# ---------- the database reader (robustness round 1, findings 2 and 11) ----------

def test_one_long_posix_token_splits_in_linear_time():
    """robustness round 1, finding 2: shlex builds a token by string concatenation (quadratic in its length); the
    POSIX split is linear in a token plain, quoted, escaped, and in an unclosed quote. Mutant: shlex.split"""
    def make(count):
        return ["c++ -I" + "a" * count + " -c x.cpp", 'c++ "-I' + "b c" * (count // 3) + '" -c x.cpp',
                "c++ -I" + "d\\ e" * (count // 4) + " -c x.cpp", "c++ '-I" + "f" * count]

    def run(commands):
        return [cpp_projects.split_command(command) for command in commands]

    def check(found, count):
        assert [len(item) for item in found] == [4, 4, 4, 0] and len(found[0][1]) == count + 2

    _linear(make, run, check, "long tokens", 100_000)


def test_deep_include_paths_read_in_linear_time(tmp_path):
    """robustness round 1, finding 11: the skip test per component of an -I path that does not exist joined an ever
    longer path; below two missing levels the path is no longer extended (nothing can lie under it). Mutant: the
    path extended for every component"""
    def make(count):
        root = tmp_path / f"n{count}"
        root.mkdir()
        deep = "/".join(f"d{k}" for k in range(count))
        (root / "compile_commands.json").write_text(json.dumps(
            [{"directory": str(root), "file": "a.cpp", "arguments": ["c++", "-I" + deep, "-I.hidden/" + deep]}]),
            encoding="utf-8")
        return root

    def check(found, count):
        assert len(found["roots"]) == 1 and found["roots"][0].count("/") == count - 1

    _linear(make, lambda root: read_compile_database(root, "compile_commands.json"), check, "deep -I paths", 4000)


# ---------- robustness round 1, findings 6 and 7 ----------

def _resolve_all(made):
    model, paths, imports = made
    index = CppProjectIndex(model, paths, imports)
    return [index.targets(include, importer) for importer, includes in imports.items() for include in includes]


def _roots_and_includes(kind):
    def make(count):
        paths = [f"r{k}/x{k}.h" for k in range(count)] + [f"src/m{k}.cc" for k in range(count)]
        model = {"include_roots": [f"r{k}" for k in range(count)], "cmake_roots": [f"c{k}" for k in range(count)],
                 "files": {}, "databases": {}}
        includes = {"plain": [f"local:x{k}.h" for k in range(count)],
                    "missing": [f"system:nope/q{k}.h" for k in range(count)],
                    "dotted": [f"local:./nope/q{k}.h" for k in range(count)]}[kind]
        return model, paths, {f"src/m{k}.cc": includes[k::max(1, count // 50)] for k in range(count)}
    return make


def test_includes_resolve_in_time_linear_in_the_includes_with_many_roots():
    """robustness round 1, finding 6: the root list is no longer hashed on every include (plain and missing), and
    an include written with ./ is normalized first and found through the suffix index instead of joined with every
    root. Mutant: the per-root loop for a ./ include"""
    def check(found, count):
        assert len(found) >= count

    for kind in ("plain", "missing", "dotted"):
        _linear(_roots_and_includes(kind), _resolve_all, check, kind, 500)


def test_per_file_database_roots_resolve_in_linear_time():
    """robustness round 1, finding 6: each file with roots of its own beside many CMake-directory roots; the shared
    tail of the root list is not copied per file. Mutant: the shared ranks built again for every file"""
    def make(count):
        paths = [f"src/m{k}.cc" for k in range(count)] + ["c0/x.h", "y.h"]
        model = {"include_roots": ["include", "src", "."], "cmake_roots": [f"c{k}" for k in range(count)],
                 "databases": {}, "files": {f"src/m{k}.cc": [f"own{k}_{j}" for j in range(20)] for k in range(count)}}
        return model, paths, {f"src/m{k}.cc": ["local:../x.h", "local:y.h", "local:x.h"] for k in range(count)}

    def check(found, count):
        assert found[:3] == [[], ["y.h"], ["c0/x.h"]] and len(found) == 3 * count

    _linear(make, _resolve_all, check, "per-file roots", 600)


def test_the_cycle_rule_compares_each_distinct_gate_stack_once():
    """robustness round 1, finding 7: n includes of b.h in a.h under defined(X) and n of a.h in b.h under
    !defined(X) compare one stack against one, not n x n (mutant: no deduplication)"""
    def make(count):
        files = [{"path": "a.h", "include_kinds": [["local", 1, [[1, 0, "defined(X)"]]]] * count},
                 {"path": "b.h", "include_kinds": [["local", 1, [[1, 0, "!defined(X)"]]]] * count}]
        return {"files": files, "imports": {"a.h": ["local:b.h"] * count, "b.h": ["local:a.h"] * count}}

    def run(project_map):
        return exclusive_include_pairs(project_map, lambda importer, include: ["b.h" if importer == "a.h" else "a.h"])

    def check(found, count):
        assert found == {("a.h", "b.h"), ("b.h", "a.h")}

    _linear(make, run, check, "gate stacks", 300)
