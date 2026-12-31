"""The samples of the kinds of function queue row KN-1 names (rows of language_checks.UNMEASURED_SHAPES added after the
shapes of SR-1), for tests/test_shape_readers.py: per row its marker files, the path of the one file and its samples,
positive, broken-line ("next line", "comment between") and negative (the look-alikes "string", "comment",
"identifier", "call"), each a (form, code) pair. A family whose rows are read by an exact reader of its own (Python's
ast, Headrace's own R reader, the tree of the parse that measures the file) names that reader in READ_EXACTLY; every other
row has its grammar's reading in conformance.shape_pairs.GRAMMAR."""
from typing import Dict, List, Tuple

from conformance.kind_samples_csharp import CSHARP_MATRIX, CSHARP_SAMPLES
from conformance.kind_samples_go_jvm import GO_JVM_MATRIX, GO_JVM_SAMPLES
from conformance.kind_samples_js import JS_MATRIX, JS_SAMPLES
from conformance.kind_samples_python import PYTHON_MATRIX, PYTHON_SAMPLES
from conformance.kind_samples_rust_php_cpp import RUST_PHP_CPP_MATRIX, RUST_PHP_CPP_SAMPLES
from conformance.kind_samples_swift import SWIFT_MATRIX, SWIFT_SAMPLES

Samples = Dict[str, List[Tuple[str, str]]]

KIND_SAMPLES: Dict[Tuple[str, str], Tuple[dict, str, Samples]] = {**PYTHON_SAMPLES, **GO_JVM_SAMPLES,
                                                                  **RUST_PHP_CPP_SAMPLES, **SWIFT_SAMPLES,
                                                                  **CSHARP_SAMPLES, **JS_SAMPLES}
# The rows read from the tree of the parse that measures the file (headrace.ts_kinds; the lead's rulings of 2026-12-04,
# the second for Swift's and C#'s kinds after the review's H2 and H3):
# named where tree-sitter reads the file, the extra's note otherwise
# JavaScript's and TypeScript's twelve: the stream js-kinds (queue row AZ14-1)
TREE_READ = {**GO_JVM_SAMPLES, **RUST_PHP_CPP_SAMPLES, **SWIFT_SAMPLES, **CSHARP_SAMPLES,  # Swift, C#: review H2, H3
             **JS_SAMPLES}

# (language, shape) -> the exact reader of a row without a grammar to compare it with
READ_EXACTLY: Dict[Tuple[str, str], str] = {
    **{key: "Python's ast" for key in PYTHON_SAMPLES},
    **{key: "the tree of the parse that measures the file" for key in TREE_READ}}

# (language, shape) -> (marker files, path, code): the matrix's samples (tests/test_core_language_matrix_runs.py)
KIND_MATRIX_SAMPLES: Dict[Tuple[str, str], Tuple[dict, str, str]] = {**PYTHON_MATRIX, **GO_JVM_MATRIX,
                                                                     **RUST_PHP_CPP_MATRIX, **SWIFT_MATRIX, **CSHARP_MATRIX,
                                                                     **JS_MATRIX}
