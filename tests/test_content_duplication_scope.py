"""Which files take part in the duplicate body check by their directory (decisions, Addendum 3: design D10 narrowed)

A benchmark, examples, fuzz or samples directory takes its files out of the check only when it is a top-level
directory of the project or a direct child of one; a deeper match, such as the Java package path
org/springframework/samples of spring-petclinic, is ordinary source. The names are compared case-sensitively.
"""
import pytest

from headrace.content_hash import NO_PART_DIRECTORIES, takes_no_part


@pytest.mark.parametrize("path", [
    "examples/demo.py",
    "examples/nested/deeper/demo.py",
    "src/examples/demo.py",
    "src/examples/nested/demo.py",
    "benchmarks/run.go",
    "crates/bench/main.rs",
    "fuzz/fuzz_targets/parse.rs",
    "samples/App.java",
    "lib/samples/App.java",
])
def test_top_level_and_second_level_directories_take_no_part(path):
    assert takes_no_part(path, False, False)


@pytest.mark.parametrize("path", [
    "src/main/java/org/springframework/samples/petclinic/owner/Owner.java",
    "src/main/kotlin/com/acme/examples/Widget.kt",
    "a/b/examples/demo.py",
    "pkg/sub/fuzz/x.go",
    "examples.py",
    "src/examples.py",
])
def test_deeper_directories_and_file_names_are_ordinary_source(path):
    assert not takes_no_part(path, False, False)


def test_spring_petclinic_shape_takes_part():
    owner = "src/main/java/org/springframework/samples/petclinic/owner/OwnerController.java"
    assert not takes_no_part(owner, None, None)
    assert not takes_no_part(owner.replace("\\", "/"), False, False)


def test_names_are_compared_case_sensitively():
    assert not takes_no_part("Examples/Counter.swift", False, False)
    assert not takes_no_part("Sources/Samples/Counter.swift", False, False)
    assert takes_no_part("Sources/samples/Counter.swift", False, False)


def test_windows_separators_count_like_slashes():
    assert takes_no_part("src\\examples\\demo.py", False, False)
    assert not takes_no_part("a\\b\\examples\\demo.py", False, False)


def test_generated_vendored_and_declaration_files_still_take_no_part():
    assert takes_no_part("src/a.py", True, False)
    assert takes_no_part("third_party/x.cc", False, True)
    assert takes_no_part("src/types.d.ts", False, False)
    assert takes_no_part("src/a.pyi", False, False)
    assert "samples" in NO_PART_DIRECTORIES


# ---------- Addendum 5 (b): docs and doc join the directory names ----------

@pytest.mark.parametrize("path", [
    "docs/js/typeahead.jquery.js",
    "docs/docsets/Alamofire.docset/Contents/Resources/Documents/js/typeahead.jquery.js",
    "doc/example.go",
    "site/docs/snippet.kt",
    "lib/doc/sample.py",
])
def test_docs_and_doc_directories_take_no_part(path):
    assert takes_no_part(path, False, False)


@pytest.mark.parametrize("path", [
    "a/b/docs/x.js",
    "src/main/java/org/acme/doc/Renderer.java",
    "Docs/x.swift",
    "docs.py",
    "src/docs.ts",
])
def test_deeper_or_other_case_docs_are_ordinary_source(path):
    assert not takes_no_part(path, False, False)


# ---------- Addendum 5 (c): benchmark file names take no part, in any language and at any depth ----------

@pytest.mark.parametrize("path", [
    "absl/log/internal/vlog_config_benchmark.cc",
    "src/parser_bench.rs",
    "tools/bench_parse.py",
    "bench_main.go",
    "lib/codec_perf.ts",
    "Sources/Core/Encoder_perf.swift",
    "a/b/c/d/hash_benchmark.test.js",
])
def test_benchmark_file_names_take_no_part(path):
    assert takes_no_part(path, False, False)


@pytest.mark.parametrize("path", [
    "src/benchmark.py",
    "src/bench.rs",
    "src/perf.go",
    "src/benchmarks_util.py",
    "src/workbench_view.ts",
    "src/superbench_x.py",
    "src/Bench_main.go",
    "src/x_Benchmark.cc",
    "src/x_perf",
    "src/performance.py",
])
def test_other_file_names_are_ordinary_source(path):
    assert not takes_no_part(path, False, False)
